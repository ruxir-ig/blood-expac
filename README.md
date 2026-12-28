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

![Full local package listing took 8.06 ms with blood-expac and 25.51 ms with expac.](docs/benchmark.png)

This covers one [expac](https://man.archlinux.org/man/expac.1) query, `expac -Q '%n %v %m'`. Use expac for custom fields, format strings, sync databases and package archives.

On a Core i7-13620H running CachyOS, the full listing was byte-for-byte identical across 1,839 packages. Median peak RSS was 2.71 MiB for this tool and 17.77 MiB for expac 10.

| Warm-cache query | blood-expac | expac |
|---|---:|---:|
| All packages | 8.06 ms | 25.51 ms |
| Largest 20 | 9.20 ms | 29.93 ms |

Each row uses 24 alternating pairs after three warmups. Times include startup. For the second row, the baseline also runs `sort -k3,3nr -k1,1 | head -20` in the C locale. Other machines and databases will give different timings.

## Check your own system

```sh
make test
diff -u <(LC_ALL=C expac -Q '%n %v %m' | LC_ALL=C sort) <(./blood-expac | LC_ALL=C sort)
```

The comparison uses Bash or Zsh. The tests use Python 3 and temporary databases. They also check live output if expac and the local database are available.

An empty result succeeds. A damaged record produces a diagnostic on stderr and exit code 1, while usable rows still go to stdout. A missing size counts as zero, as it does for metapackages. Invalid arguments exit with code 2. A prefix filter skips unrelated records entirely.

[Measurement details](docs/measurements.json) · [Blood compiler](https://github.com/anomalyco/blood)
