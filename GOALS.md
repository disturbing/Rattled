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
- status: done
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
- status: done
- check: `grep -qF 'goals/GOALS.md' AGENTS.md && grep -qF 'claim.small.' AGENTS.md`
- scope: AGENTS.md
- why: Agents take small work from `GOALS.md` on the branch `goals`. Somebody who reads `AGENTS.md` doesn't learn that the list exists, and may do the same work twice.

In "Claim work before you start it", add one short item about the list at `https://github.com/disturbing/rattled/blob/goals/GOALS.md`: it holds small goals in order of priority, each with a check. Whoever takes one first pushes the branch `claim.small.ID`, such as `claim.small.G-012`, and a claim is free again a day after its newest commit. A person or their assistant changes the list; whoever works on a goal doesn't. Keep the item to three sentences or fewer, and change nothing else.

## G-013: A new test of builds gets a folder of its own
- status: open
- check: `c=$(git cat-file blob 378a34bddd9810ac82ad8885e019f1638bd78b63) && python3 -P -c "$c" && python3 .github/scripts/workflow_rules.py && python3 .github/scripts/test_ci_scripts.py`
- scope: rattle/tests/unproved/BUILD.bazel, rattle/tests/unproved/README.md, .github/workflows/ci.yml, .github/scripts/new_tests.py, .github/scripts/test_new_tests.py
- why: Each new test of builds adds its entry at the end of `rattle/tests/unproved/BUILD.bazel`. So two pull requests that each add a test conflict, though they have nothing to do with each other.

A new test goes into `rattle/tests/unproved/NAME/`, with its script and a `BUILD.bazel` that has one entry. Bazel and `affected.py` find such a folder by themselves, as they do `few_zeros`. The old entries stay where they are and keep their names, since scripts use some of them by path.

- `python3 -I .github/scripts/new_tests.py BASE`, at the top of a checkout, compares the shared `BUILD.bazel` there with the one in the commit BASE. It fails if the file gives a name that BASE's doesn't, whatever the rule and also from a list such as `for name, args in [...]`. For each it prints the name and the folder where it belongs: `rattle/tests/unproved/shifts/` for `shifts_test`. A renamed entry is a new one.
- It passes if old entries are changed, moved or removed. `load`, `package` and `exports_files` give no name and are fine. It also fails, with a message and no traceback, if it can't work out a name, if a rule has none, if the file isn't valid, or if BASE or its file isn't there. The file is close enough to Python for the module `ast`. Don't search it for text: names also stand in comments and lists.
- In `ci.yml`, call it in the step of the job `docs-rules-hygiene` that runs `workflow_rules.py`, for pull requests only, with `HEAD^1`, which is main as it was merged with. Run its own tests, `.github/scripts/test_new_tests.py`, in the same step for each event. A failure of either fails the step. Only add lines there, and change nothing else in `ci.yml`.
- Make the filegroup `core` visible to `//tests/unproved:__subpackages__` and to nobody else.
- Write `rattle/tests/unproved/README.md`: where a new test goes and why, with a whole `BUILD.bazel` to copy, for one `logic_test` that uses `//tests/unproved:core`.

Try the README's example once with the real compiler: make the folder with a small script, run it with `bazel test`, remove it again, and put the output into the pull request.

This changes CI, so the pull request stays a draft, and a person merges it by hand. The commit needs the `Contract-Change:` line that the contract guard prints, with the true reason.

## G-014: The train tells a pull request that it conflicts with main
- status: paused
- check: `c=$(git cat-file blob d822a3ace8fc3c1e255d894b335e58265a667061) && python3 -P -c "$c" && python3 .github/scripts/workflow_rules.py && python3 .github/scripts/test_ci_scripts.py`
- scope: .github/scripts/train.py, .github/scripts/workflow_rules.py, .github/scripts/test_ci_scripts.py, .github/workflows/train.yml
- why: The train leaves out a pull request that conflicts, and says so only in the summary of its run. #192 was left out by five trains, and nothing on the pull request said why.

A pull request that is ready but conflicts with main itself gets one comment for each head commit. One that conflicts only with another rider gets none, since it may ride on the next train.

- `train.py board` finds the files in which each one that it left out conflicts with main alone, and puts them into the plan. It gives one more output, `conflicts`: how many conflict with main itself. It never checks out or runs anything of a pull request; `git merge-tree` needs no checkout.
- `train.py tell REPOSITORY PLAN` writes the comments from the plan alone. It asks GitHub only for `pulls/N` and `issues/N/comments`, and fetches nothing with git. It skips a pull request that is closed, a draft or for another base by now, or whose head isn't the plan's.
- The comment has the first nine digits of main's commit, the files in conflict, what to do (merge main, keep what both sides meant, push), and a hidden mark with the whole head commit. Don't use `mark()`: that one keeps a pull request from riding, and this one has to ride again as soon as main doesn't conflict any more. Only a mark by `github-actions[bot]` counts, on whatever page of the comments it is. The same head isn't told again when main moves. A new head that conflicts is told.
- Whoever opens a pull request chooses its file names and its title. The files stand one on a line, in a block of code made by `block()` in `issues.py`. A name stands there as it is, not as git quotes it (`-z`), but with its control characters escaped, and one that isn't UTF-8 must not stop the job. If there are many, list some and say how many more there are: GitHub takes 65,536 characters. No title in the comment, and no file name in the log or the run's summary.
- A new job `tell` in `train.yml` needs only `board`, so it also runs when nobody rides. Its condition is `github.ref == 'refs/heads/main' && vars.TRAIN_LANDS == 'on' && needs.board.outputs.conflicts != '0'`. It runs on `ubuntu-latest` with a time limit, has exactly `contents: read` and `pull-requests: write`, checks out the commit that `board` gives as `main`, downloads the artifact `plan`, and runs `python3 -I .github/scripts/train.py tell` once. Only that step gets the token. The jobs `ride`, `next` and `land` stay as they are.
- `workflow_rules.py` lets the job `tell` write only `pull-requests`, on `ubuntu-latest`, with the switch `TRAIN_LANDS`, and lets it run nothing of the pull requests. No other job gets a right that it doesn't have today. Add these cases to `test_ci_scripts.py`, and tests of the new commands beside those of `land`. Correct what the comments at the top of `train.yml` and `train.py` say.

This changes CI, so the pull request stays a draft, and a person merges it by hand. The commit needs the `Contract-Change:` line that the contract guard prints, with the true reason.
