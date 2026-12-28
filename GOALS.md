# Goals

Order is priority: the first open goal is next.

## G-001: The READMEs name the systems and installers that we have now
- status: done
- check: `! grep -Eq 'Docker Desktop|releases/latest/download/install[.]sh|toolchain-3237c1496' README.md && ! grep -q 'Rattle only supports x86-64 Linux' rattle/README.md && grep -Eq 'releases/download/toolchain-[0-9a-f]{9}/install[.]sh' README.md && grep -Eq 'releases/download/toolchain-[0-9a-f]{9}/install[.]ps1' README.md`
- scope: README.md, rattle/README.md
- why: The install section still gives the first release, which has upstream's compiler and needs Docker on a Mac. Newer pre-releases run natively on Macs, Linux and Windows.

Take the newest `toolchain-*` pre-release that has each system's archive, and check each link. Say that they are pre-releases, and which systems have proofs: a verdict is for x86-64 Linux only, and programs for the other targets are `--unproved`. `rattle/docs/REFERENCE.md` has the targets. Leave Anthropic's original text in `README.md`, below its heading, as it is.

## G-002: The contract guard reports a change of the script that writes specs
- status: paused
- check: `python3 -I -B rattle/tools/contract-guard/test_guard.py TableTest.test_script_that_writes_specs && python3 -I -B rattle/tools/contract-guard/test_guard.py`
- scope: rattle/tools/contract-guard/**
- why: `rattle/compiler/backend/wasm/theory/share.sh` writes definitions that theorems are stated with. The guard says nothing when it changes, so a reviewer could miss it.

Add `test_script_that_writes_specs`: a change of `share.sh` needs an acknowledgement. The guard may only get stricter. Look for other scripts whose output ends up in statements without being in Git, and list in the pull request what you found. The commit needs the `Contract-Change:` line that the guard prints, with the true reason.

Paused: the guard judges every pull request, including the agents' own, so the owner decides whether agents may change it.

## G-003: Four tests of the build steps run in CI
- status: done
- check: `cd rattle && m=$(bazel query 'attr(tags, manual, kind(logic_test, //tests/unproved:all))') && [ -z "$m" ] && bazel test //tests/unproved:racing_test //tests/unproved:damaged_test //tests/unproved:dependency_order_test //tests/unproved:swapped_test`
- scope: rattle/tests/unproved/**
- why: `racing_test`, `damaged_test`, `dependency_order_test` and `swapped_test` are tagged `manual`, and no workflow or suite names them. So nothing checks that a damaged file is refused, or that builds that race leave a whole program.

Nobody has recorded whether they pass today. If one fails because the compiler is wrong, don't weaken the test and don't change the compiler here: stop, and report what it shows.

## G-004: CI compares WebAssembly builds after edits with fresh ones
- status: done
- check: `cd rattle && bazel test //tests/wasm32_sessions:incremental_test //tests/wasm32_sessions:serve_test`
- scope: rattle/tests/wasm32_sessions/**, rattle/compiler/backend/wasm/tests/**, rattle/compiler/BUILD.bazel
- why: `incremental.py` and `serve.py` in `rattle/compiler/backend/wasm/tests` compare rebuilt modules with fresh builds. No workflow runs the first, and only releases run the second, so a wrong rebuild can land unseen.

Make both targets, which run those two scripts with the compiler of `//bazel:rattle`. Use fixed seeds, and keep each under 10 minutes on 8 processors. A module that differs has to fail the test: show that once with a planted error, and don't commit it. Don't tag them `manual`.

## G-005: CI runs the tests of the contract guard and of the installer
- status: paused
- check: `grep -Eq '^ *python3 .*contract-guard/test_guard[.]py' .github/workflows/ci.yml && grep -Eq '^ *python3 .*release/test_install[.]py' .github/workflows/ci.yml && python3 .github/scripts/workflow_rules.py && python3 .github/scripts/test_ci_scripts.py && python3 -I -B rattle/tools/contract-guard/test_guard.py && python3 -B rattle/bootstrap/release/test_install.py`
- scope: .github/workflows/ci.yml, rattle/tools/contract-guard/README.md
- why: The guard judges every pull request, but nothing runs its own 109 tests. The installer's tests run only during a release, when a mistake is found late.

Put both into the job `docs-rules-hygiene`, so that a failure fails the job. They need no compiler. The guard's README says that CI doesn't run them, so correct that. A person merges a change of CI by hand, and the commit needs the guard's `Contract-Change:` line.

Paused: this changes the CI that judges the agents' own work, and a person merges such a change by hand.

## G-006: One command measures the time from an edit to a program
- status: done
- check: `cd rattle && bazel test //tests/edit_bench:edit_bench_test`
- scope: rattle/tests/edit_bench/**
- why: Builds under 100 ms after an edit are a main aim of this project, but no benchmark in the repository measures them for x86-64 Linux. `tests/codegen_bench` times only the code that comes out.

Write a benchmark of `rattle build --unproved --incremental`, with one small and one larger program and three edits: a constant, a function's body and a new function. It prints medians, and can save and compare results as `tests/codegen_bench/bench.py` does. The test runs it with the real compiler for a few rounds, and compares each program's behavior with a fresh build's. It has no limit on time, since machines differ. Put measured numbers and the machine into its README. Don't change the compiler.

## G-007: ARM64 shifts and rotates by a constant take one instruction
- status: done
- check: `(cd rattle && bazel query //tests/unproved:arm64_shifts_test) && install rattle/build/seed/rattle rattle/build/rattle && (cd rattle && bazel test //compiler/backend/arm64:arm64_macos_test) && .github/scripts/build-from-published.sh && cd rattle && bazel test //tests/unproved:arm64_shifts_test //tests/unproved:arm64_linker_test`
- scope: rattle/compiler/backend/arm64/**, rattle/tests/unproved/**
- why: `ops.rt` loads the count into a register and masks it, even if it is a constant. Hashes and codecs are full of such shifts.

Do it for integers of 32 and 64 bits, and keep the result right for narrower ones, signed ones and counts of 0. The new test builds a small program for `aarch64-linux`, as `arm64_linker.sh` does, and reads its instructions. It needs no ARM64 machine, so say in the pull request that the program wasn't run, or how it was. The crate's proof has to pass with no contract weakened. No byte for x86-64 may change. Give instruction counts before and after.

## G-008: The formatter takes a file that starts with a byte order mark
- status: done
- check: `cd rattle && bazel test //tools/format/cli:byte_order_mark_test //tools/format/tests:format_tests_run`
- scope: rattle/tools/format/cli/**, rattle/tools/format/README.md
- why: Some Windows editors write this mark first. The compiler skips it, but the formatter refuses the file.

Take the mark off before `format::format` and put it back after, so the crate's spec stays as it is. The new test formats a file with a mark and the same file without one: the results differ only by the mark, and a second run changes nothing. Correct the known limit in the README. Files with a `#!` line aren't part of this.

## G-009: ARM64 keeps values in registers in functions with a large frame
- status: open
- check: `(cd rattle && bazel query //tests/unproved:arm64_large_frame_test) && install rattle/build/seed/rattle rattle/build/rattle && (cd rattle && bazel test //compiler/backend/arm64:arm64_macos_test) && .github/scripts/build-from-published.sh && cd rattle && bazel test //tests/unproved:arm64_large_frame_test //tests/unproved:arm64_linker_test`
- scope: rattle/compiler/backend/arm64/**, rattle/tests/unproved/**
- why: `buf/promote.rt` moves variables into registers only where one instruction reaches their place in the frame. In a large function the others stay in memory, which makes it slow.

Let `promote` also understand a load or store whose address is computed first. The new test builds a function with a frame of 20 to 32 KB for `aarch64-linux`, and checks that a busy `u32` more than 16 KB from the stack pointer is in a register. An address that is used for anything else still has to count as escaping. The notes of G-007 on proofs, x86-64 and what was run hold here too.

## G-010: The threat model says what holds for each target
- status: paused
- check: `for t in x86_64-linux aarch64-linux arm64-macos x86_64-windows wasm32; do grep -q -- "$t" rattle/docs/THREAT_MODEL.md || exit 1; done`
- scope: rattle/docs/THREAT_MODEL.md, rattle/docs/THREAT_MODEL_DETAILS.md
- why: The threat model describes x86-64 Linux only, while releases also build for ARM64, Windows and WebAssembly. A reader can't see there that no theorem covers those executables.

Paused: this needs the owner, since it changes what we say is trusted. The check finds only that each target is named, so a person has to read the claims.

## G-011: Contracts for `is_sorted_by` and `is_sorted_by_key` of a slice
- status: paused
- check: `cd rattle && bazel test //library/core/tests/sequences/sorted_by:sorted_by_test //library/core:core_test`
- scope: rattle/library/core/src/slice/sortedness.rt, rattle/library/core/specs/**, rattle/library/core/proofs/**, rattle/library/core/tests/sequences/sorted_by/**, rattle/library/core/README.md
- why: `is_sorted` says exactly what its answer means, and these two say nothing. A program that uses them can't prove anything from the result.

Paused: this needs the owner, since the standard library's contracts are trusted. The new `theorem_test` proves a small caller that learns from the result that neighbors are in order, for a closure that changes nothing. State what holds for other closures, and don't add an axiom or a stronger `requires`.

## G-012: AGENTS.md says that small work is listed in GOALS.md
- status: open
- check: `grep -qF 'goals/GOALS.md' AGENTS.md && grep -qF 'claim.small.' AGENTS.md`
- scope: AGENTS.md
- why: Agents take small work from `GOALS.md` on the branch `goals`. Somebody who reads `AGENTS.md` doesn't learn that the list exists, and may do the same work twice.

In "Claim work before you start it", add one short item about the list at `https://github.com/disturbing/rattled/blob/goals/GOALS.md`: it holds small goals in order of priority, each with a check. Whoever takes one first pushes the branch `claim.small.ID`, such as `claim.small.G-012`, and a claim is free again a day after its newest commit. A person or their assistant changes the list; whoever works on a goal doesn't. Keep the item to three sentences or fewer, and change nothing else.
