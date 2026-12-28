# Warm edit latency

Run from `rattle/` on one x86-64 Linux machine in a sandbox. The benchmark runs both compilers and the programs they build. Each input is a trusted, unpacked [codegen benchmark package](../codegen_bench/README.md) containing `rattle` and its own built `std/`, including `std/core.rti` and the matching objects.

```sh
python3 tests/unproved/edit_latency.py BASE CANDIDATE
```

This writes `edit_latency.json` in the current directory. Give the commits and a file name to label a comparison.

```sh
python3 tests/unproved/edit_latency.py BASE CANDIDATE \
    --base-revision "$OLD_COMMIT" --candidate-revision "$NEW_COMMIT" --save "$RESULT"
```

The JSON records the host, flags, compiler thread count, revisions, compiler SHA-256 hashes and every sample in nanoseconds. Without a revision label the binary hash identifies that compiler. The table gives the median and p95 in milliseconds for each edit. It uses linear interpolation at 95% of the way from the first sorted sample to the last.

Both compilers start one `build --unproved --incremental` session with one thread, each in a private copy of the three crates in [by_item.sh](by_item.sh). After the initial build, each of 50 rounds edits the body of `app::read` and then the constant `mid::BASE`. Every other round undoes those edits. Starting at 25, the expected exit statuses cycle through 26, 28, 27 and 25. The compiler that goes first switches each round.

Only the interval from sending a newline to receiving `ok` counts. After startup and each edit, the benchmark runs the incremental program, builds afresh with the same compiler and runs that program too. A bad reply, failed build or unexpected status invalidates the run. The command exits with status 2 and writes no new result. A valid run exits with status 0 regardless of the 100 ms target.

These builds check no proof. A speed claim also needs matched [codegen benchmarks](../codegen_bench/README.md) and unchanged verified Linux x86-64 bytes.

Bazel runs the nine harness tests with `bazel test //tests/unproved:edit_latency_test`. They use fixed clock readings and a stand-in compiler. To run them directly with Python, use

```sh
python3 -B -m unittest discover -s tests/unproved -v
```
