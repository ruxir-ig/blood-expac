# blood-expac

Lists the packages installed on an Arch Linux system, with version and installed
size. It covers one query from [expac](https://man.archlinux.org/man/expac.1),
`expac -Q '%n %v %m'`, by reading pacman's local database directly. It is written
in [Blood](https://github.com/anomalyco/blood), needs neither expac nor pacman to
run, and only ever reads the database.

## Usage

```sh
blood-expac                                 # every package, sorted by name
blood-expac --largest 20                    # the 20 largest, biggest first
blood-expac --prefix python-                # names starting with "python-"
blood-expac --prefix lib --largest 5 --json # the 5 largest "lib" packages, as JSON
blood-expac --db ./fixture/local            # another database
```

Each line is `name version size`, separated by single spaces, with the size in
bytes:

```
$ blood-expac --prefix zlib
zlib-ng 2.3.3-4 284539
zlib-ng-compat 2.3.3-4 286716
```

`--json` prints one array of objects in the same order:

```
$ blood-expac --prefix zlib --json
[{"name":"zlib-ng","version":"2.3.3-4","size":284539},{"name":"zlib-ng-compat","version":"2.3.3-4","size":286716}]
```

`--db DIR` takes the directory that holds the `NAME-VERSION/desc` records. That
is `/var/lib/pacman/local` by default, one level below pacman's own `--dbpath`.

To add up the installed size of everything:

```sh
blood-expac | awk '{ total += $3 } END { print total }'
```

### Errors

| Exit status | Meaning |
|---|---|
| 0 | Every record was read. No match for `--prefix` is not an error. |
| 1 | The database couldn't be read, or some records are malformed. |
| 2 | The command line is wrong. |

A malformed record doesn't stop the listing. The other packages are still
printed, and each bad record gets a line on standard error:

```
blood-expac: ./fixture/local/foo-1.0-1/desc: missing %VERSION%
```

With `--prefix`, records outside the prefix are not opened, so problems in them
are not reported.

## Build and test

You need Linux, Blood 0.0.25, Clang 16 or newer, and make.

```sh
make build   # writes ./blood-expac
make test    # builds, then runs the unit and command-line tests
```

The command-line tests need Python 3. If expac is installed, they also compare
the output with expac's on your own packages. To do that by hand:

```sh
LC_ALL=C expac -Q '%n %v %m' | LC_ALL=C sort > expected.txt
./blood-expac | LC_ALL=C sort > actual.txt
diff -u expected.txt actual.txt
```

Blood targets x86-64-v3 by default, which needs AVX2. For an older processor, or
to copy the binary to one, build with `BLOOD_CPU=generic make build`.

## Limitations

- Only name, version and installed size. There are no format strings, other
  fields, sync databases or package files.
- `--prefix` is a plain, case-sensitive prefix, not a pattern.
- A package with no `%SIZE%` is listed as 0 bytes, as in expac. Pacman leaves the
  field out for metapackages, so a record that lost its size looks the same.
- It takes no lock. If pacman is changing packages at that moment, a record can
  vanish or be incomplete, and is then reported as malformed. Run it again.
- It doesn't read `pacman.conf`, so pass `--db` if yours sets a different
  `DBPath`.
