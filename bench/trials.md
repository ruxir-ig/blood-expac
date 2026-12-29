# Performance trials, 2026-12-29

These compare the listing at `6a0ad4b` ("before") with the version that added this file ("after").

Setup: i7-13620H (16 threads, `powersave` governor), Linux 7.4 (CachyOS), btrfs, 1,839 packages, warm
page cache, output to `/dev/null`. A small C program spawned one fresh process at a time, in rotating
and reversed order, and read CPU time and peak memory from `wait4`. The machine was in light use and
its clock speed moved a lot, so compare columns within a round, not between rounds.

## Results

Median milliseconds of 100 runs in each of three rounds:

| Command | expac | Before | After |
|---|---|---|---|
| Every package | 28.3 / 21.3 / 25.6 | 8.0 / 6.9 / 7.6 | 3.6 / 3.7 / 3.7 |
| `--largest 20` (expac piped to sort and head) | 31.3 / 24.3 / 27.5 | 10.6 / 7.5 / 9.8 | 4.3 / 3.5 / 3.7 |
| `--json` | | 9.7 / 7.0 / 7.7 | 4.4 / 3.8 / 3.9 |
| `--prefix lib` (453 records) | | 4.2 / 3.5 / 3.8 | 3.0 / 2.3 / 2.4 |
| `--prefix zlib` (2 records) | | 2.2 / 1.7 / 1.8 | 1.6 / 1.3 / 1.4 |

- Every package: 83–87% less time than expac, and 1.9–2.2 times the throughput of before.
- `--prefix`: only 1.3–1.6 times the throughput of before. Starting a process and listing the
  directory take most of that time.
- CPU time for every package was 7.7–7.9 ms, against 6.7–7.9 ms before and 21–28 ms for expac. On one
  pinned core it is 11% lower than before (4.14 against 4.64 ms). Spread over cores it can be higher.
- Peak memory was usually 3.3 MB and at times 5.1 MB, against 3.0 MB before and 18.7 MB for expac.
- A synthetic database of 12,000 records took 13.1 ms, against 33.1 ms before.

## What was tried

| Variant | Outcome |
|---|---|
| Four tasks around the old per-file read | Kept in part. 0.65 times the time, but 1.4 times the CPU time |
| Open relative to the directory, no `fstat`, reused buffers | Kept |
| Private descriptor table per reader (`unshare(CLONE_FILES)`) | Kept. 6% less time and 11% less CPU time than sharing one |
| Sort on the first eight name bytes, or on size, before whole names | Kept. The old sort took 0.26–0.8 ms on one thread |
| Jump from field to field instead of line to line | Kept. Parsing a record takes 33–49% less time |
| 2, 3, 4, 5, 6 or 8 readers | Kept 4. Six saved about 7% more time for 7% more CPU time |
| One reader with all the other changes | 1.25 times the throughput of before, so not enough alone |
| `io_uring` with linked open and read, in C | Dropped. No faster than plain calls when the files are cached |
| Whole-program LTO | Dropped. About 2% faster, and needs `ld.lld` |
| Skipping the read that confirms the end of a file | Dropped. It would save about 10% of the kernel's work, but a short read doesn't always mean the end |

A bare C loop that only opens, reads and closes the same files, with four threads and private
descriptor tables, took 60% of the time of this version in the same run. That is roughly the floor
for reading every record without a cache.
