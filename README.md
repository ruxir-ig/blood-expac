# blood-expac

Which installed packages take up the most space? On Arch Linux, `blood-expac` reads the name, version and installed size directly from pacman’s local records. It never invokes pacman or changes the database.

## Try it

Build on Linux with Blood 0.0.25, Clang 16 or later and Make. Run the commands from the repository root. For a CPU without AVX2, try `BLOOD_CPU=generic make build`.

```sh
make build
./blood-expac --largest 10
./blood-expac --prefix python- --largest 5 --json
```

With no options you get one package per line, sorted by name. The last column is the installed size in bytes. It measures neither download size nor how much space removing the package would free.

```console
$ ./blood-expac --prefix blood-lang
blood-lang 0.0.25-1 266642611
```

| Option | Effect |
|---|---|
| `--prefix TEXT` | Match the beginning of a package name, case-sensitive. |
| `--largest N` | Return the N largest matches, breaking ties by name. N must be positive. |
| `--json` | Print an array of objects with `name`, `version` and numeric `size`. |
| `--db DIR` | Read the directory containing each package’s `desc` file. The default is `/var/lib/pacman/local`. |
| `--help` | Show the command reference. |

The database path is one level below pacman’s own `--dbpath`. For an offline copy, try `./blood-expac --db /mnt/var/lib/pacman/local`. The program does not read `pacman.conf` or acquire a lock. If a package changes during a scan, run it again after the transaction finishes.

## How it compares with expac

![Full listing took 4.02 ms with blood-expac and 27.87 ms with expac.](docs/benchmark.png)

This covers one [expac](https://man.archlinux.org/man/expac.1) query, `expac -Q '%n %v %m'`. Use expac for custom fields, format strings, sync databases and package archives.

The full listing took **85.6% less time than expac** and 57.4% less than the previous Blood build. Every name, version and installed size matched across all 1,839 packages. The new version won all 60 full-list rounds against both tools.

| Query | expac 10 | [Previous Blood](https://github.com/ruxir-ig/blood-expac/tree/6a0ad4bd205c41af39e8a06d14a2e861c02f57b8) | Current Blood | Rounds |
|---|---:|---:|---:|---:|
| All packages | 27.87 ms | 9.43 ms | 4.02 ms | 60 |
| Largest 20 | 27.60 ms | 9.45 ms | 3.74 ms | 36 |
| Single match | 10.80 ms | 1.90 ms | 1.43 ms | 36 |

These are median wall times including startup on CachyOS with a Core i7-13620H, warm filesystem cache and randomized order. The top 20 baseline also runs `LC_ALL=C sort -k3,3nr -k1,1 | head -20`. The single match compares an exact lookup for `blood-lang` to a prefix that returned just that package on this machine.

Four readers open records relative to the database directory and reuse buffers. Each reader requests its own file descriptor table through Linux `unshare(CLONE_FILES)`. If that call is denied, the readers can share a table. The full listing used 3.09 MiB peak RSS, up from 2.70 MiB in the previous build. Parallel reads may use more CPU on some systems. See [the alternatives and trial results](bench/trials.md).

The prefix check now uses the package name after parsing. For example, `--prefix python-` can return `python-pip` and excludes `python`, even though its database directory starts with `python-`. I checked all 20 live JSON queries and 96 listing queries against a separate synthetic database with 4,098 records.

## Check your own system

```sh
make test
diff -u <(LC_ALL=C expac -Q '%n %v %m' | LC_ALL=C sort) <(./blood-expac | LC_ALL=C sort)
```

The comparison uses Bash or Zsh. The tests use Python 3 and temporary databases. They also check live output if expac and the local database are available.

An empty result succeeds. A damaged record produces a diagnostic on stderr and exit code 1, while usable rows still go to stdout. A missing size counts as zero, as it does for metapackages. Invalid arguments exit with code 2. A prefix filter skips directories that cannot match.

[Measurement details](docs/measurements.json) · [Blood compiler](https://github.com/anomalyco/blood)
