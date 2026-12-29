# Five optimization rounds, 2026-12-29

Each round starts from the best version so far. The start is `53bed94`, whose code is the "after"
version in [trials.md](trials.md).

## Protocol

i7-13620H (6 fast cores with 2 threads each, 4 slow cores, `powersave`), Linux 7.4 (CachyOS), btrfs,
1,839 packages, warm page cache, output to `/dev/null`. A C program ran one fresh process at a time,
in a new random order for every repeat. Wall time is from spawn to reaping; CPU time and peak memory
are from `wait4`. Ratios are medians of paired ratios within a repeat, new over old, so below 1 is
better. Two runs of identical binaries differed by up to 1.5%.

Other benchmarks and builds ran on the machine at the same time (load 1 to 7), and its clock speed
moved. Compare ratios, not milliseconds from different tables.

Before timing, output was compared with the old version's. Each kept version was also compared on a
synthetic database of 12,000 records, 1,631 of them malformed, over 10 sets of arguments and 9 error
and help cases: standard output, standard error and exit status were the same.

## Rounds

| Round | Bottleneck | Change | All: wall, CPU | `--prefix lib`: wall, CPU | Kept |
|---|---|---|---|---|---|
| 1 | The task pool starts an extra thread and reads about 40 cgroup files | Three plain threads, and the main thread reads too | 0.90, 0.90 | 0.85, 0.81 | Yes |
| 2 | 0.24 ms of listing before any record is read | Readers take turns at one open directory, and read what each turn names. No threads when few records match | 0.91, 0.99 | 0.82, 1.03 | Yes |
| 3 | The second `read` that confirms the end of each file | `lseek` to the end instead | 1.00, 0.99 | 1.00, 1.00 | No |
| 4 | 0.2 ms of sorting and formatting on one thread | Each reader sorts and formats its own packages; the main thread merges | 0.93, 0.99 | 0.98, 1.00 | Yes |
| 5 | Uneven finishes, startup, thread count | Six readers without a prefix, never more than the CPUs; smaller turns; link-time optimization | see below | see below | Yes |

Round 2 also took `--prefix zlib` (2 records) to 0.92. Round 4 took `--json` to 0.89 and
`--largest 20` to 0.94.

Round 5, one change at a time:

| Variant | Result | Kept |
|---|---|---|
| Six readers | All: 0.85 wall, 0.97 to 1.02 CPU | Without a prefix |
| Six readers with a prefix | Live: 0.92 wall, 1.05 to 1.08 CPU. 12,000 records: 0.96 wall, 1.23 CPU on btrfs, and over 1.5 CPU on tmpfs, waiting for the directory | No, four |
| Eight readers | `--prefix lib`: 1.2 CPU | No |
| Three readers | All: 1.21 wall | No |
| At most one reader per CPU | One CPU, against six readers there: 0.91 wall for all, 0.83 for `lib`. Four CPUs: no loss | Yes |
| 4 KiB turns instead of 8 KiB | All: 0.90 to 0.93 wall, same CPU. With a prefix: up to 1.05 wall | Without a prefix |
| `--lto full` | 0.92 to 0.96 wall and CPU everywhere | Yes, if `ld.lld` is there |
| `--lto thin` | Less gain than `full` | No |
| `--opt 3`, `--opt s`, 128 KiB stacks, `_exit` without cleanup | Within noise | No |

Two more ideas were only measured in C:

- Giving each thread its own credentials with a no-op `capset`, so that opens don't share a counter:
  7% less time per record, about 3% overall. Not worth so odd a call.
- `fstat` to learn a file's size costs more than the read it would save (0.16 against 0.12 µs).

## Result

Medians of 80 runs (expac: 25) in each of three rounds, in milliseconds:

| Command | expac | Start | End | End/start, wall | End/start, CPU |
|---|---|---|---|---|---|
| Every package | 20.8 / 19.8 / 19.6 | 3.02 / 3.01 / 2.97 | 1.85 / 1.91 / 1.85 | 0.62 / 0.65 / 0.63 | 0.90 / 0.94 / 0.91 |
| `--largest 20` (expac piped to sort and head) | 23.6 / 23.7 / 22.7 | 2.88 / 2.93 / 2.87 | 1.72 / 1.85 / 1.71 | 0.62 / 0.62 / 0.60 | 0.91 / 0.92 / 0.90 |
| `--json` | | 3.14 / 3.15 / 3.13 | 1.94 / 1.99 / 1.95 | 0.63 / 0.63 / 0.63 | 0.93 / 0.93 / 0.93 |
| `--prefix lib` (453 records) | | 1.96 / 2.02 / 1.97 | 1.27 / 1.33 / 1.28 | 0.65 / 0.65 / 0.65 | 0.81 / 0.82 / 0.82 |
| `--prefix zlib` (2 records) | | 1.10 / 1.12 / 1.09 | 0.94 / 0.99 / 0.95 | 0.86 / 0.87 / 0.87 | 0.86 / 0.86 / 0.87 |

- Every package: 90 to 91% less time than expac, and 1.5 to 1.6 times the throughput of the start.
- CPU time for every package is 5.8 to 6.0 ms, against 6.4 to 6.6 at the start and 19 to 21 for expac.
- Typical peak memory is 2.9 MB, against 3.2 MB at the start and 18.6 MB for expac.
- On one CPU: 0.85 of the start's time for every package, 0.72 for `--prefix lib`.
- 12,000 well-formed records on btrfs: 0.67 of the time and 1.10 of the CPU time for every package;
  0.66 and 1.00 for `--prefix lib`. On tmpfs, `--prefix lib` takes 0.65 and 1.15.

## What is left

In the same rounds, a C program that lists the directory and only opens, reads and closes the same
files, with six threads and private descriptor tables, took 1.60 to 1.68 ms. This version takes 11 to
16% longer, and also checks, sorts and prints. An empty C program took 0.43 to 0.45 ms, and `--help` at the
start 0.65 to 0.67 ms, which `--prefix zlib` can't get below without a smaller runtime. Going much
further needs fewer files opened, which means a cache, and that was ruled out.

These are the limits of this approach on this machine, not absolute ones.
