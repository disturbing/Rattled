# Compiler and proof backlog

[Project overview](../../README.md) · [Goal checklist](https://roadmap.rattled.dev/disturbing/Rattled?group=1) · [Goal specification](../../skills/goals/SKILL.md) · [Review policy](../../CURATION.md)

The source baseline is [Rattled `45062730b`](https://github.com/disturbing/Rattled/commit/45062730bcf4dd5ee70f352ceeef9b29d6b6962e). Its [full run](https://github.com/disturbing/Rattled/actions/runs/52069998354) passed. The [five goals added since then](https://github.com/disturbing/Rattled/compare/45062730b...8bcb06660) specify the next work. The authoritative list of **approved** goals is the one on `origin/main`. Each crate’s `BUILD.bazel` lists its open parts under `unproved`.

## Recent progress

The [128 commits since `4b0cc8e3f`](https://github.com/disturbing/Rattled/compare/4b0cc8e3f86f27590098074653e1a6bc5e5d2c9b...45062730bcf4dd5ee70f352ceeef9b29d6b6962e) changed what a contributor can do with this fork.

| Landed | Next question |
|---|---|
| [Warnings for weak contracts](https://github.com/disturbing/Rattled/pull/39) flag some promises that every result satisfies. | Which useful facts are still missing from otherwise valid contracts? The UTF-8 parts give two examples. |
| Incremental builds handle [new items](https://github.com/disturbing/Rattled/pull/136) and [constant changes](https://github.com/disturbing/Rattled/pull/137) in place. | Do edits to a trait invalidate every dependent implementation? What is the cost of a correct rebuild? |
| Native tooling reached [Apple silicon](https://github.com/disturbing/Rattled/pull/43), [ARM64 Linux](https://github.com/disturbing/Rattled/pull/86) and [Windows](https://github.com/disturbing/Rattled/pull/161). [Older Linux processors](https://github.com/disturbing/Rattled/pull/78) have a separate compiler. | Can each archive reproduce its advertised build and proof results? Can Windows run on the same older processors? |
| The [ARM64 backend passed its own safety checks](https://github.com/disturbing/Rattled/pull/125). The [wasm32 encoder](https://github.com/disturbing/Rattled/pull/139) and [instruction selection](https://github.com/disturbing/Rattled/pull/160) have agreement proofs. | Can we show where an ARM64 branch lands and connect the wasm32 pieces to a whole program? |

## Windows

**[Windows on older x86-64 processors](windows/src/older.rt)** is the last open part of [the Windows goal](windows/src/lib.rt). The native compiler, release tooling, stack fix, optimized builds and [incremental and watch builds](https://github.com/disturbing/Rattled/pull/166) have landed.

- **Processor support.** [Draft #174](https://github.com/disturbing/Rattled/pull/174) adds an optional compiler for machines without AVX2. It applies the [instruction rewriter](../compiler/backend/x64_v1/) after the Windows stack check and before PE linking. Under Wine on emulated Nehalem, the compiler built and ran hello and the thread test. **The remaining test** is to [run the compiler and hello.exe in a Windows guest](https://github.com/disturbing/Rattled/tree/claim.windows.older/rattle/tests/windows/older) with the same emulated processor. Check the [claim branch](https://github.com/disturbing/Rattled/tree/claim.windows.older) before taking work.
- **Release check.** The [Windows preview](https://github.com/disturbing/Rattled/releases/tag/toolchain-a0d1f44ef) predates incremental builds. A [later test](https://github.com/disturbing/Rattled/actions/runs/52085051407) passed a byte order mark to the compiler as part of the first flag. With [the reader fix in #172](https://github.com/disturbing/Rattled/pull/172), the installed compiler passed [both incremental and watch tests on Windows](https://github.com/disturbing/Rattled/actions/runs/52119339066/job/161189225780). That run produced a test archive only.

## WebAssembly proposal

[Draft #157](https://github.com/disturbing/Rattled/pull/157) tracks a **wasm32 verdict for a freshly built program**. The [proof inventory](../compiler/backend/wasm/PROOF.md#in-this-order) already records agreement for encoding, helpers, word operations and instruction selection. The remaining work has three paths.

- `commands` feeds `bodies`. Those two join `resume`, `sinking`, `checks` and `data` in `file`, which must cover the whole module.
- `claim` brings the AnTT backend theorem into scope. `input` must connect the program before and after optimization to that claim.
- `verdict` needs `file`, `input` and `claim`. It must emit a module only under the specified host and fuel assumptions.

**Where `layout` gives up, the whole function is refused.** When it cannot describe a type, for example one with more than 65,536 parts, the two backends could emit different bytes. A maintainer has decided that such a function becomes a stub, which `file` allows. `commands`, `bodies` and `data` build on that.

Library modules, reuse between builds and threads are outside this proposal. [Draft #151](https://github.com/disturbing/Rattled/pull/151) separately tracks keeping proofs cached across optimizer changes.

## Five goals on main

The [first train](https://github.com/disturbing/Rattled/actions/runs/52115078081) landed four goals. The [second](https://github.com/disturbing/Rattled/actions/runs/52115307687) added native releases. Together they introduced **13 parts**, three with formal contracts and ten with named tests. The [full run](https://github.com/disturbing/Rattled/actions/runs/52116395229) passed with all five definitions on main. The table puts compiler errors that can survive ordinary testing first.

All 13 parts have claims and [implementation PRs](#acceptance-checks). A claim lasts 24 hours after the latest push. Check the [claim branches](#check-and-claim-work) and each crate’s current `unproved` list before starting work.

| Priority | Goal | Why it matters now |
|---|---|---|
| 1 · [#167](https://github.com/disturbing/Rattled/pull/167) | [Separate derives](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/split_derives/src/lib.rt) | The [front end](../docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) can silently select a different method. A proof over the resulting MIR cannot detect that choice. |
| 2 · [#168](https://github.com/disturbing/Rattled/pull/168) | [Incremental builds](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/edit_cycle/src/lib.rt) | [A session can miss a trait edit](../docs/REFERENCE.md). Establish correctness before comparing warm rebuilds with the 100 ms target. |
| 3 · [#169](https://github.com/disturbing/Rattled/pull/169) | [UTF-8 contracts](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/utf8_contracts/src/lib.rt) | Callers need the bytes that an encoder leaves alone and the error position that a conversion returns. |
| 4 · [#170](https://github.com/disturbing/Rattled/pull/170) | [ARM64 direct branches](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/arm64_branches/src/lib.rt) | A concrete instruction can be checked against its destination in both linkers while the full machine-code theorem remains open. |
| 5 · [#171](https://github.com/disturbing/Rattled/pull/171) | [Native releases](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/native_release/src/lib.rt) | Reproduce the Apple silicon release checks, close the ARM64 Linux proof archive gap and finish the Intel Mac trial. |

### Acceptance checks

A **contract** part closes when the production implementation and its proof land and the goal calls it under the original contract. A **test** part closes on the named evidence in its module. Some tests below are deliverables that the part must add. A passing goal theorem with `todo!` bodies still listed under `unproved` leaves those parts open.

Each part links to the original requirement. Follow its PR for test results, review and any remaining work. The two derive fixes share a PR, as do the two UTF-8 contracts.

| Part | PR | Evidence required | Depends on |
|---|---|---|---|
| [`split_derives.clone_fields`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/split_derives/src/clone_fields.rt) | [#189](https://github.com/disturbing/Rattled/pull/189) | Test that deriving `Copy` later preserves the field’s observable `clone` call, or diagnose the conflict. | — |
| [`split_derives.partial_order`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/split_derives/src/partial_order.rt) | [#189](https://github.com/disturbing/Rattled/pull/189) | Test that deriving `Ord` later preserves `partial_cmp`, or diagnose the conflict. | — |
| [`edit_cycle.trait_edits`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/edit_cycle/src/trait_edits.rt) | [#180](https://github.com/disturbing/Rattled/pull/180) | Compare a session with a fresh build before, during and after an invalid trait edit for `str` and `[T]`. | — |
| [`edit_cycle.latency`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/edit_cycle/src/latency.rt) | [#175](https://github.com/disturbing/Rattled/pull/175) | Replay identical edits on two builds, check every answer and report median and p95 separately for body and dependency edits. Elapsed time is a benchmark, never a test assertion. | — |
| [`utf8_contracts.encode_tail`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/utf8_contracts/src/encode_tail.rt) | [#185](https://github.com/disturbing/Rattled/pull/185) | Prove the encoded prefix and the preservation of every byte after it. | — |
| [`utf8_contracts.decode_error`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/utf8_contracts/src/decode_error.rt) | [#185](https://github.com/disturbing/Rattled/pull/185) | Prove that rejection preserves the input and reports the valid prefix length and the invalid sequence length, including truncation. | — |
| [`arm64_branches.branch`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/arm64_branches/src/branch.rt) | [#184](https://github.com/disturbing/Rattled/pull/184) | Prove the opcode, displacement, alignment and acceptance range of direct `B` and `BL` instructions. | — |
| [`arm64_branches.model`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/arm64_branches/src/model.rt) | [#176](https://github.com/disturbing/Rattled/pull/176) | Check the matching Lean result for the PC and link register in the [A64 model](../../arm64-model/README.md). Model changes require Coop’s review. | — |
| [`arm64_branches.linkers`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/arm64_branches/src/linkers.rt) | [#188](https://github.com/disturbing/Rattled/pull/188) | Test both range boundaries and decode call destinations after fresh and incremental ELF and Mach-O links. | `branch` |
| [`native_release.apple`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/native_release/src/apple.rt) | [#181](https://github.com/disturbing/Rattled/pull/181) | Test a clean install on Apple silicon, native builds, a library proof, the MIR-only notice and a rejected claim. | — |
| [`native_release.linux_proofs`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/native_release/src/linux_proofs.rt) | [#190](https://github.com/disturbing/Rattled/pull/190) | Repeat the [ARM64 Linux install test](https://github.com/disturbing/Rattled/actions/runs/52119150478/job/161187423411) with a matching proof archive and compiler. Prove and run a program using `std`. | — |
| [`native_release.intel_host`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/native_release/src/intel_host.rt) | [#182](https://github.com/disturbing/Rattled/pull/182) | Build two identical compilers and pass the native suite. The [Intel run](https://github.com/disturbing/Rattled/actions/runs/52153549167/job/161281655684) passed `loose_collections` in the interpreter under the original 300-second limit. | — |
| [`native_release.intel_archive`](https://github.com/disturbing/Rattled/blob/8bcb06660f34fba8e73268c7b509b7fb342f6e3e/rattle/goals/native_release/src/intel_archive.rt) | [#183](https://github.com/disturbing/Rattled/pull/183) | The [installer test](https://github.com/disturbing/Rattled/actions/runs/52153549167/job/161281655684) must reject a damaged archive, install into a clean home, run hello and select Apple silicon under Rosetta. | `intel_host` |

The two derive cases are observable even when the values compare equal. With the [Mac preview](https://github.com/disturbing/Rattled/releases/tag/toolchain-c2ea4fecc), a split `Clone`/`Copy` derive printed just `1` where Rust also printed `clone`. A split `PartialOrd`/`Ord` derive printed `total` where Rust printed `partial`. Both returned `Some(Less)` for the comparison. The relevant derive code is unchanged at the source baseline.

## How the forks differ

This comparison uses Rattle Foundation’s [README](https://github.com/rattle-foundation/rattle/blob/1c196b8dfe54861b4f76dbd15b1201effd4efe9b/README.md), [roadmap](https://github.com/rattle-foundation/rattle/blob/1c196b8dfe54861b4f76dbd15b1201effd4efe9b/ROADMAP.md) and [platform notes](https://github.com/rattle-foundation/rattle/blob/1c196b8dfe54861b4f76dbd15b1201effd4efe9b/docs/platforms.md) at `1c196b8df`. The two forks share an origin. Their release names, proof boundaries and priorities differ.

| Area | Rattle Foundation at that revision | Rattled at the source baseline |
|---|---|---|
| First proof | Linux preview with `cargo rattle`, a project generator and an installed proof command | [Standalone compiler commands](../../README.md#try-a-proof) for a small proof. [Bazel](../README.md#getting-started) manages crates and proof dependencies. |
| Editor support | A [Rattle language server](https://github.com/rattle-foundation/rattle/tree/1c196b8dfe54861b4f76dbd15b1201effd4efe9b/stack/lsp) built from source can show open goals. | [`antt lsp`](../../antt/docs/tooling.md) serves AnTT files. For Rattle code the [proof workflow](../../skills/rattle/SKILL.md) reports goals on the command line. |
| Compiler correctness | Tracks known faults, source validation and a second checker | Trusts source lowering. Has [weak-contract checks](../../skills/rattle/SKILL.md#weak-contracts) and an [independent backend recheck](../bootstrap/recheck/README.md). Neither validates the source translation. |
| Linux and Mac | Linux x86-64 compiler, AnTT packages on Apple silicon and work underway on native ARM64 targets | [Native downloads](https://github.com/disturbing/Rattled/releases/tag/toolchain-c2ea4fecc) for both ARM64 hosts and two x86-64 Linux variants. Only regular x86-64 Linux and Apple silicon have recorded library proofs in this release. |
| Windows and WebAssembly | Windows preview and a [WebAssembly build of AnTT](https://github.com/rattle-foundation/rattle/blob/1c196b8dfe54861b4f76dbd15b1201effd4efe9b/.github/workflows/wasm.yml) | A native [Windows compiler](../tests/windows/build/README.md) and a [compiler target that emits WebAssembly](../compiler/backend/wasm/README.md). Both kinds of output require `--unproved`. |
| Landing changes | Targeted checks on changes, with a full landing check on the roadmap | A [light check](../../.github/workflows/ci.yml), a [train](../../.github/workflows/train.yml) that tests ready changes together and a [full run](../../.github/workflows/full.yml) on `main`. |
| Project scope | [Tooling and application libraries](https://github.com/rattle-foundation/rattle/tree/1c196b8dfe54861b4f76dbd15b1201effd4efe9b/stack) live alongside the language. | [Curation](../../CURATION.md) keeps package managers, web stacks and hosted products outside this backlog. |

Further research includes source-to-MIR validation, machine-code proofs beyond x86-64 Linux, verified foreign calls and [unsupported proof generation](../compiler/proving/proof-terms/README.md#what-is-unsupported). These remain open questions until there is a specific contract or test to review.

## Check and claim work

The [roadmap](https://roadmap.rattled.dev/disturbing/Rattled?view=progress) reads each goal’s `BUILD.bazel` on the default branch. Follow a task on the [grouped checklist](https://roadmap.rattled.dev/disturbing/Rattled?group=1) to see its contract or test at the indexed commit. Finished crates leave the tree, so the chart counts the work that remains. The [claim branches](../../skills/goals/SKILL.md#claim-a-part) show who has reserved it.

From the repository root, check the fork explicitly. GitHub CLI can default to the upstream project in a fork.

```sh
git fetch --prune origin
git ls-tree -d --name-only origin/main rattle/goals/
git for-each-ref 'refs/remotes/origin/claim.*' --format='%(refname:lstrip=3) %(committerdate:iso) %(contents:subject)'
gh pr list -R disturbing/Rattled --limit 100
```

[SETTINGS](SETTINGS) says how a program reads these goals: their order, how a contract is proved, and the marks behind a module in lib.rt. A part marked `// a person` is not for a program that works by itself. Its test passes already and can't tell whether the work is done, or it needs a special machine or a person's review.

[`.battleship/loop.json`](../../.battleship/loop.json) tells such a program where the goals are, how to set up a new worktree and how long each step may take. [`setup.py`](../../.battleship/setup.py) fetches the published compiler and needs no login. The first `prove` line on a machine takes about 13 minutes on 8 processors, and 23 GB. Later worktrees take the results from `~/.cache/rattled`, which needs under a minute as long as the compiler is the same.

Follow [the goal skill](../../skills/goals/SKILL.md) for leases, numbered reclaims, releases and closing parts. Only a successful claim push assigns work. For a new goal, open a separate draft and acknowledge its [contract guard](../tools/contract-guard/README.md) report. Changes to `unproved` require trusted-base review. Wait for approval and landing before claiming a new part.

With a [built compiler](../README.md#building-from-source) on Linux, run these from `rattle/` on the branch under review. The query includes the weak-contract tests, which Bazel marks `manual`. A plain `bazel test //goals/...` skips them.

```sh
bazel test $(bazel query 'tests(//goals/...)')
bazel test //compiler:proved //compiler:verdicts
```

Check the log for each `//goals/NAME:NAME_goal_test` and `//goals/NAME:NAME_goal.weak_contracts_test`. Run the part’s own test as well. Remove a tested module once its evidence passes. For a contract, keep the wrapper and take the module off `unproved`. Remove the crate after the last part and retire its name.
