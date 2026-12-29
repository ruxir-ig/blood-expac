# blood-expac

Which installed packages take up the most space? On Arch Linux, `blood-expac` reads the name, version and installed size directly from pacman’s local records. It never invokes pacman or changes the database.

## Try it

Build on Linux with Blood 0.0.25, Clang 16 or later and Make. The build uses full link-time optimization when `ld.lld` is available. Run `make build LTO=off` to disable it. Run the commands from the repository root. For a CPU without AVX2, try `BLOOD_CPU=generic make build`.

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

![blood-expac. 35.2% less time to list 1,839 Arch packages. Median elapsed time. Current Blood 2.20 ms, Previous Blood 3.40 ms. All 55,081 bytes matched expac, which took 22.79 ms. 60 pairs  /  warm cache.](docs/benchmark.png)

Listing 1,839 installed packages took **35.2% less time** than the previous Blood build. All 55,081 output bytes matched expac. Each row gives the median time in milliseconds, including startup, with a warm filesystem cache.

| Workload | Stock | Before | After | Rounds |
|---|---:|---:|---:|---:|
| All packages | 22.788 | 3.397 | 2.200 | 60 |
| Largest 20 | 30.906 | 3.600 | 2.105 | 36 |
| One match | 15.681 | 1.799 | 1.663 | 36 |

Stock is expac 10. For the largest 20 it runs with GNU `sort` and `head`. The single result compares an exact lookup of `blood-lang` with a prefix that returned only that package.

Up to six readers share the directory scan, sort their own results and merge them for output. Prefix queries use up to four readers. In a separate comparison, the updated build took 3.22 ms alongside a six-thread C program that only listed, opened and read the same files in 3.08 ms. Its scheduling differs, so this gives a rough estimate of how much time goes to file access.

All 20 live JSON comparisons and 96 queries on a synthetic 4,098-record database passed. Prefixes match package names. For example, `--prefix python-` excludes `python` even if the directory starts with `python-`.

Measurements include the [starting build](https://github.com/ruxir-ig/blood-expac/tree/53bed94097c42452be1a58953beb0589394650f5) and the updated build on a Core i7-13620H running CachyOS and Blood 0.0.25. See [five optimization rounds](bench/rounds.md) for the changes and rejected experiments.

## Check your own system

```sh
make test
diff -u <(LC_ALL=C expac -Q '%n %v %m' | LC_ALL=C sort) <(./blood-expac | LC_ALL=C sort)
```

The comparison uses Bash or Zsh. The tests use Python 3 and temporary databases. They also check live output if expac and the local database are available.

An empty result succeeds. A damaged record produces a diagnostic on stderr and exit code 1, while usable rows still go to stdout. A missing size counts as zero, as it does for metapackages. Invalid arguments exit with code 2. A prefix filter skips directories that cannot match.

[Measurement details](docs/measurements.json) · [Blood compiler](https://github.com/anomalyco/blood)
