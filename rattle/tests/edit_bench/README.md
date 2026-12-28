# Edit benchmarks

`edit_bench.py` times the way from an edit to a program with `rattle build --unproved --incremental`, and compares two results. It proves nothing. [codegen_bench](../codegen_bench/README.md) times the code that comes out; this times the build.

## Run it

```sh
python3 -B rattle/tests/edit_bench/edit_bench.py rattle/build/rattle --compiler COMMIT --save new.json
python3 -B rattle/tests/edit_bench/edit_bench.py rattle/build/rattle --baseline old.json
```

It needs Linux. The standard library is this repository's source, or `--library FOLDER`. Name `small` or `larger` at the end to build only that one. The exit status is 0 if nothing is slower, 1 if something is, and 2 if there is no measurement.

`bazel test //tests/edit_bench:edit_bench_test`, from `rattle/`, runs it with the compiler that Bazel builds, for 5 rounds. It has no limit on time, since machines differ. It fails if a build fails or a program differs from a fresh build's.

## Programs and edits

| Program | What it is |
|---|---|
| `small` | One file of about 15 lines |
| `larger` | 41 files and about 3300 lines: 40 modules with structs, enums, a trait, a generic function and a `Vec`, and a `main` that calls each |

| Edit | What changes, in `larger` in one of the 40 modules |
|---|---|
| `constant` | The value of a `const` that several functions use |
| `body` | The body of one function |
| `function` | A new function, and the call to it |

`programs.py` writes both programs.

## How a sample is taken

- One session per program builds it once. That first build, which compiles the standard library too, is not timed.
- A sample is the time from the request for a build (a newline) to the answer `ok`. Writing the file, and noticing that it changed (`--watch`), are not in it.
- After each timed build, a fresh build of the same files is made, and both programs have to end alike and print the same. They also have to print something else than before the edit, so an edit that a build misses can't pass.
- Then the edit is taken back, with a build that is not timed. Each round's edits are new, so no build repeats an earlier one.
- Each round makes the three edits in a new order. The first round is thrown away, and 25 count.
- The result is the median and the middle half, in milliseconds. `PROGRAM/fresh` is the whole process of the fresh builds, for comparison.

A result is slower, and results are compared, by the rules of [codegen_bench](../codegen_bench/README.md#when-it-is-slower). The number of processors has to be the same too.

## Measured

Compiler built from commit `781152457`, on 2026-12-27. AMD EPYC 9554, a virtual machine with 8 processors and 8 GB of memory, Linux 6.8, x86-64. 25 samples.

| Program and edit | Median ms | Middle half |
|---|---:|---|
| small/constant | 1.42 | 1.36 to 1.54 |
| small/body | 1.28 | 1.23 to 1.40 |
| small/function | 1.74 | 1.68 to 1.90 |
| small/fresh | 455.88 | 440.37 to 471.02 |
| larger/constant | 4.56 | 4.37 to 4.71 |
| larger/body | 3.66 | 3.50 to 3.77 |
| larger/function | 3.86 | 3.62 to 4.02 |
| larger/fresh | 450.44 | 424.63 to 471.55 |

A second run right after, of the same compiler, had medians of the incremental builds within 6% of these. Its fresh builds were 8% and 11% slower, and the latter counted as `slower`. So run a `slower` again before you believe it, above all for a fresh build.

These are two generated programs on one machine. They don't say how long an edit takes in another program, such as one with several crates or an edit to the standard library.
