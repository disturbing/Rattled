# Tests without proofs

## A new test

A new test goes into a folder of its own, `tests/unproved/NAME/`, with its script and a `BUILD.bazel` that has one entry. Don't add it to the `BUILD.bazel` beside this file: two pull requests that each add an entry at its end conflict, though they have nothing to do with each other. The check `ci` of a pull request refuses a new name there. The entries that it already has stay, since scripts use some of them by path.

For a test `NAME_test`, this is the whole of `tests/unproved/NAME/BUILD.bazel`:

```starlark
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

load("//bazel:logic.bzl", "logic_test")

logic_test(
    name = "NAME_test",
    size = "small",
    compiler = "//bazel:rattle",
    data = ["//tests/unproved:core"],
    program = "NAME.sh",
    tags = [
        "runs_program",
    ],
)
```

`runs_program` says that the test runs what it builds; leave it out if it only builds. The script, `tests/unproved/NAME/NAME.sh`, has to be executable. It finds the compiler in `$RATTLE` and gets a folder to work in as its first argument. `core` is three folders above its own:

```sh
#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Checks that a program's exit status is what `main` returns.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../../library/core/core")
mkdir -p "$1"
cd "$1"

echo 'fn main() -> u8 { 7 }' > app.rt
"$rattle" build --unproved --crate-name app --output app "core=$core.rti" app=app.rt,core
status=0
./app || status=$?
[[ $status == 7 ]]
```

Run it from `rattle/` with `bazel test //tests/unproved/NAME:NAME_test`.

## Warm edit latency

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
