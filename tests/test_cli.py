import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile
import unittest

BINARY = Path(os.environ.get("BLOOD_EXPAC", Path(__file__).resolve().parents[1] / "blood-expac")).absolute()
LOCAL = Path("/var/lib/pacman/local")
ENV = dict(os.environ, LC_ALL="C")
nonroot = unittest.skipIf(os.geteuid() == 0, "root bypasses permission checks")


def field(key, value):
    return f"%{key}%\n{value}\n\n".encode() if value is not None else b""


def largest(rows, n):
    return sorted(rows, key=lambda row: (-row[2], row[0]))[:n]


class CLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name)

    def record(self, name, version="1-1", size=0, extra=b"", directory=None):
        path = self.db / (directory or f"{name}-{version}")
        path.mkdir()
        desc = path / "desc"
        desc.write_bytes(field("NAME", name) + extra + field("VERSION", version) + field("SIZE", size))
        return desc

    def invoke(self, *args, status=0):
        result = subprocess.run([BINARY, *args], capture_output=True, env=ENV, timeout=15)
        self.assertEqual(result.returncode, status, (args, result.stderr[:500]))
        if status:
            self.assertTrue(result.stderr.strip(), args)
        else:
            self.assertEqual(result.stderr, b"")
        return result

    def check_rows(self, rows, *args):
        output = self.invoke(*args).stdout
        if "--json" not in args:
            expected = "".join(f"{n} {v} {s}\n" for n, v, s in rows)
            self.assertEqual(output, expected.encode())
            return
        self.assertTrue(output.endswith(b"\n"))
        data = json.loads(output)
        self.assertEqual(data, [dict(name=n, version=v, size=s) for n, v, s in rows])
        for row in data:
            self.assertIs(type(row["size"]), int)

    def test_listing(self):
        rows = [("Zoo", "1-1", 100), ("app", "2:3.4-1", 1),
                ("app-a", "1-1", 9), ("app-b", "2-2", 9), ("apple", "1-1", 5)]
        for row in reversed(rows):
            self.record(*row)
        db = f"--db={self.db}"
        self.check_rows(rows, db)
        self.check_rows(rows, "--json", db)
        self.check_rows(rows[1:], "--prefix=app", db)
        self.check_rows([], db, "--prefix", "zoo")
        self.check_rows([], "--json", db, "--prefix=none")
        self.check_rows(largest(rows, 20), db, "--largest", "20")
        self.check_rows(rows[2:3], "--largest=1", "--db", self.db, "--prefix", "app")
        self.check_rows(rows[2:4], "--largest", "2", "--json", db, "--prefix=app")

    def test_prefix_matches_the_name_not_the_directory(self):
        self.record("foo", "1.0-1", 90)
        self.record("foo-bar", "1.0-1", 5)
        self.record("foo-baz", "2:1-1", 7)
        db = f"--db={self.db}"
        rows = [("foo-bar", "1.0-1", 5), ("foo-baz", "2:1-1", 7)]
        for output in ((), ("--json",)):
            self.check_rows(rows, db, "--prefix=foo-", *output)
            self.check_rows(rows[1:], db, "--prefix=foo-", "--largest=1", *output)
            self.check_rows(rows[::-1], db, "--prefix=foo-", "--largest=9", *output)
            self.check_rows([], db, "--prefix=foo-1.0", *output)

    def test_many_records_keep_their_order(self):
        # Enough records for several readers. Names share long beginnings and sizes repeat.
        rows = [(f"package-{'x' * (i % 5)}{i}", f"{i % 3}-1", i % 7) for i in range(300)]
        for row in rows:
            self.record(*row)
        broken = [f"package-{i:03}-broken" for i in range(0, 300, 7)]
        for directory in reversed(broken):
            (self.db / directory).mkdir()
        db = f"--db={self.db}"
        for args, expected in ([], sorted(rows)), (["--largest=100"], largest(rows, 100)):
            result = self.invoke(db, *args, status=1)
            self.assertEqual(result.stdout.decode(), "".join(f"{n} {v} {s}\n" for n, v, s in expected))
            self.assertEqual([line.split(b": ")[1] for line in result.stderr.splitlines()],
                             [os.fsencode(self.db / d / "desc") for d in broken])

    def test_readers_split_the_directory_without_loss(self):
        # Many chunks of directory entries, listed by one reader and by several.
        rows = sorted((f"{'lib' if i % 3 else 'app'}{i * 7919 % 2000:04}-{'n' * (i % 40)}", "1-1", i % 11)
                      for i in range(2000))
        for row in rows:
            self.record(*row)
        libs = [row for row in rows if row[0].startswith("lib")]
        cpus = os.sched_getaffinity(0)
        self.addCleanup(os.sched_setaffinity, 0, cpus)
        for allowed in {min(cpus)}, cpus:
            os.sched_setaffinity(0, allowed)
            for json_args in [], ["--json"]:
                self.check_rows(rows, "--db", self.db, *json_args)
                self.check_rows(libs, "--db", self.db, "--prefix=lib", *json_args)
                self.check_rows(largest(rows, 700), "--db", self.db, "--largest=700", *json_args)
                self.check_rows(largest(rows, 2000), "--db", self.db, "--largest=9999", *json_args)

    @nonroot
    def test_no_threads_available(self):
        rows = [(f"package{i:03}", "1-1", i) for i in range(300)]
        for row in rows:
            self.record(*row)
        limit = resource.getrlimit(resource.RLIMIT_NPROC)
        result = subprocess.run([BINARY, "--db", self.db], capture_output=True, env=ENV, timeout=15,
                                preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NPROC, (1, limit[1])))
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(result.stdout.decode(), "".join(f"{n} {v} {s}\n" for n, v, s in rows))

    def test_names_that_are_not_utf8_keep_the_directory_order(self):
        self.record("good", size=4)
        for i in range(200):
            os.mkdir(os.fsencode(self.db) + b"/bad%d\xff-1-1" % (i * 37 % 200))
        listed = [name for name in os.listdir(os.fsencode(self.db)) if b"\xff" in name]
        for args, expected in ([], listed), (["--prefix=bad1"], [n for n in listed if n.startswith(b"bad1")]):
            result = self.invoke("--db", self.db, *args, status=1)
            self.assertEqual(result.stdout, b"" if args else b"good 1-1 4\n")
            self.assertEqual(result.stderr.splitlines(),
                             [b"blood-expac: " + os.fsencode(self.db) + b"/" + name.replace(b"\xff", "\ufffd".encode())
                              + b": directory name is not UTF-8" for name in expected])

    def test_empty_and_non_directories(self):
        self.check_rows([], "--db", self.db)
        (self.db / "ALPM_DB_VERSION").write_bytes(b"9\n")
        self.check_rows([], "--db", self.db)
        self.check_rows([], "--db", self.db, "--json")

    def test_sections(self):
        self.record("meta", size=None, extra=b"%DESC%\n%SIZE%\n\n%FILES%\nx\n\xff\n\n")
        self.record("big", size=2**63 - 1)
        rows = [("big", "1-1", 2**63 - 1), ("meta", "1-1", 0)]
        self.check_rows(rows, "--db", self.db)
        self.check_rows(rows, "--json", "--db", self.db)

    def check_bad_records(self, directories, *args):
        result = self.invoke("--db", self.db, *args, status=1)
        self.assertEqual(result.stdout, b"good 1-1 4\n")
        lines = result.stderr.splitlines()
        self.assertEqual(len(lines), len(directories))
        for directory in directories:
            matches = [line for line in lines if directory.encode() in line]
            self.assertEqual(len(matches), 1, (directory, lines))
            line = matches[0]
            self.assertTrue(line.startswith(b"blood-expac: "), line)
            reason = line.removeprefix(b"blood-expac: ").replace(os.fsencode(self.db), b"")
            reason = reason.replace(directory.encode(), b"")
            self.assertTrue(any(c.isalpha() for c in reason.decode(errors="replace")), line)

    def test_malformed(self):
        self.record("good", size=4)
        (self.db / "missing-1-1").mkdir()
        self.record("wrong", directory="other-1-1")
        for key in ("NAME", "VERSION", "SIZE"):
            name = "repeat-" + key.lower()
            value = {"NAME": name, "VERSION": "1-1", "SIZE": 0}[key]
            self.record(name, extra=field(key, value))
        for i, value in enumerate((None, "")):
            self.record(value, directory=f"noname{i}-1-1")
            self.record(f"nover{i}", version=value, directory=f"nover{i}-1-1")
        for i, value in enumerate(("", "abc", "12x", "-1", 2**63)):
            self.record(f"badsize{i}", size=value)
        self.check_bad_records([p.name for p in self.db.iterdir() if p.name != "good-1-1"])
        self.check_rows([("good", "1-1", 4)], "--db", self.db, "--prefix=good")
        (self.db / "good-broken-1-1").mkdir()
        self.check_bad_records(["good-broken-1-1"], "--prefix=good")

    @nonroot
    def test_unreadable_desc(self):
        self.record("good", size=4)
        self.record("blocked").chmod(0)
        self.check_bad_records(["blocked-1-1"])

    def check_bad_db(self, path):
        result = self.invoke("--db", path, status=1)
        self.assertEqual(result.stdout, b"")
        self.assertIn(os.fsencode(path), result.stderr)

    def test_bad_db(self):
        path = self.db / "absent"
        self.check_bad_db(path)
        path.touch()
        self.check_bad_db(path)

    def test_parent_db_hint(self):
        local = self.db / "local"
        local.mkdir()
        result = self.invoke("--db", self.db, status=1)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"--db " + os.fsencode(local), result.stderr)

    @nonroot
    def test_unreadable_db(self):
        self.addCleanup(self.db.chmod, 0o700)
        self.db.chmod(0)
        self.check_bad_db(self.db)

    def test_usage_errors(self):
        for args in [("--unknown",), ("positional",), ("--db",), ("--prefix",),
                     ("--largest",), ("--largest=0",), ("--largest", "-2"),
                     ("--largest=abc",), ("--largest", "1x")]:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args, status=2).stdout, b"")

    def test_help(self):
        for arg in ("-h", "--help"):
            output = self.invoke(arg).stdout
            self.assertIn(b"blood-expac", output)
            for option in (b"--db", b"--prefix", b"--largest", b"--json", b"--help"):
                self.assertIn(option, output)
            self.assertRegex(output, rb"(?<!-)-h\b")

    def test_read_only(self):
        self.record("pkg", size=7)
        (self.db / "ALPM_DB_VERSION").write_bytes(b"9\n")

        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                    for p in [self.db, *self.db.rglob("*")]}

        before = snapshot()
        self.check_rows([("pkg", "1-1", 7)], "--db", self.db)
        self.assertEqual(snapshot(), before)

    def test_closed_pipe(self):
        self.record("pkg")
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, "wb") as pipe:
            result = subprocess.run([BINARY, "--db", self.db], stdout=pipe,
                                    stderr=subprocess.PIPE, env=ENV, timeout=10)
        self.assertEqual(result.stderr, b"")

    @unittest.skipUnless(shutil.which("expac") and LOCAL.is_dir(), "requires expac and local database")
    def test_live(self):
        reference = subprocess.check_output(["expac", "-Q", "%n %v %m"], env=ENV, timeout=30)
        lines = sorted(reference.splitlines())
        self.assertEqual(sorted(self.invoke().stdout.splitlines()), lines)
        rows = [(n, v, int(s)) for n, v, s in (line.decode().split() for line in lines)]
        self.check_rows(rows, "--json")
        self.check_rows(largest(rows, 20), "--largest", "20")
        for prefix in ("python-", "lib", "a"):
            named = [row for row in rows if row[0].startswith(prefix)]
            self.check_rows(named, "--prefix", prefix)
            self.check_rows(named, "--prefix", prefix, "--json")
            self.check_rows(largest(named, 5), "--prefix", prefix, "--largest", "5")


if __name__ == "__main__":
    if not BINARY.is_file():
        raise SystemExit(f"Missing blood-expac binary at {BINARY}. Build it or set BLOOD_EXPAC.")
    unittest.main()
