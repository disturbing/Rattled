<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/rattled-dark.svg">
    <img src="docs/brand/rattled.svg" width="380" alt="Rattled">
  </picture>
</h1>

<p align="center"><strong>An opinionated aggregate Rattle fork.</strong></p>

<p align="center">
  <a href="#downloads">Downloads</a> ·
  <a href="#try-a-proof">First proof</a> ·
  <a href="#targets-and-guarantees">Platforms</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="rattle/docs/GUIDE.md">Guide</a> ·
  <a href="#contributing">Contribute</a>
</p>

**Rattled brings together the best compiler, library and proof work we find across Rattle forks on GitHub.** We start with [Anthropic’s Rattle](https://github.com/anthropics/rattle), a systems language with Rust-style ownership and machine-checked contracts. We credit each contribution and adapt it to the way we build software.

We’re shaping Rattled for **rapid, distributed agentic development**. A maintainer specifies the result. People and coding agents on different machines claim independent pieces, then bring back proofs or tests that others can run.

We want **less than 100 ms from edit to binary** and verified `-O3` code competitive with LLVM. We measure build time and runtime together so faster iteration preserves the performance of the programs we ship.

> [!WARNING]
> Research preview. Rattled is unaudited and has [known correctness gaps](rattle/docs/THREAT_MODEL.md#known-holes). Use trusted code and isolated caches. Keep it out of production.

## Downloads

**Use the preview for your machine.** These are pre-releases. Don’t go by GitHub’s [Latest](https://github.com/disturbing/Rattled/releases/latest) badge: it skips pre-releases and still points to the first release, which has the original Rattle compiler and runs on a Mac only in a container.

A verdict that reaches the executable is for x86-64 Linux with AVX2 only. On ARM64 Linux and Apple silicon, a verdict covers MIR, not the machine code. Programs for Windows, WebAssembly and x86-64 processors without AVX2 are `--unproved`. See [targets and guarantees](#targets-and-guarantees).

| Host | Toolchain preview | Installer | Checksums |
|---|---|---|---|
| Linux x86-64 or ARM64, macOS 15+ on Apple silicon | [`c2ea4fecc` · Dec 26](https://github.com/disturbing/Rattled/releases/tag/toolchain-c2ea4fecc) | [`install.sh`](https://github.com/disturbing/Rattled/releases/download/toolchain-c2ea4fecc/install.sh) | [SHA256SUMS](https://github.com/disturbing/Rattled/releases/download/toolchain-c2ea4fecc/SHA256SUMS) |
| Windows x86-64 with AVX2 | [`a0d1f44ef` · Dec 27](https://github.com/disturbing/Rattled/releases/tag/toolchain-a0d1f44ef) | [`install.ps1`](https://github.com/disturbing/Rattled/releases/download/toolchain-a0d1f44ef/install.ps1) | [SHA256SUMS](https://github.com/disturbing/Rattled/releases/download/toolchain-a0d1f44ef/SHA256SUMS) |

The compiler command is `rattle`. Use `.rt` for Rattle source files. The [release list](https://github.com/disturbing/Rattled/releases) also counts `compiler-*` builds that [CI reuses](.github/workflows/full.yml). Look for `toolchain-*` tags with an installer for your system. [Installation steps](#install-and-run) use the exact versions above.

## Where the work stands

| Area | On `main` | Next check |
|---|---|---|
| Language | [Rust dialect](rattle/tests/dialect/README.md), traits, generics, ownership, threads and [contracts](rattle/docs/GUIDE.md#contracts) | Preserve which methods run when a type has separate `derive` attributes. |
| Edit cycle | [Incremental builds](rattle/docs/REFERENCE.md) across crates, [including Windows](https://github.com/disturbing/Rattled/pull/166), and a [Linux edit benchmark](rattle/tests/edit_bench/README.md) | [Recheck affected implementations](https://github.com/disturbing/Rattled/pull/180) when a trait changes and [measure warm builds after dependency edits](https://github.com/disturbing/Rattled/pull/175) against the 100 ms target. |
| Verification | [AnTT](antt/README.md) checks proofs. The [x86-64 Linux backend](rattle/compiler/backend/refinement/README.md) can carry them through optimized code generation. | Prove what UTF-8 conversion preserves and where it reports bad input. Check direct ARM64 jumps against the [processor model](arm64-model/README.md). |
| Distributed work | [Goal crates](rattle/goals/README.md), [claim branches](skills/goals/SKILL.md), shared compiler builds and a [merge train](.github/workflows/train.yml) | Keep independent changes compatible and run the [full test and proof suite](.github/workflows/full.yml) on their combined result. |

## Targets and guarantees

The compiler turns source into an intermediate representation called MIR. A proof starts there. We trust the front end to translate the source and its contracts correctly. This table describes [the source at `8bcb06660`](https://github.com/disturbing/Rattled/commit/8bcb06660f34fba8e73268c7b509b7fb342f6e3e). A downloaded compiler can lag behind it.

| Target | What works | Where verification stops |
|---|---|---|
| [Linux x86-64-v3](rattle/compiler/backend/refinement/README.md) | Self-hosting, incremental builds and verified `-O3` | For verified programs without foreign code, the theorem reaches executable bytes under the [x86 and Linux models](x86-model/README.md). |
| [Older x86-64 Linux](rattle/README.md#processors-without-avx2) | A separate compiler and baseline programs without AVX2 | Baseline output requires `--unproved`. Executables with a verdict still require v3. |
| [Apple silicon](rattle/bootstrap/macos/README.md) and [ARM64 Linux](rattle/bootstrap/linux-arm64/README.md) | Native compilers, optimized Mach-O and ELF programs | Verdicts cover MIR. The backend’s own panic-safety proof leaves instruction correctness open. |
| [Windows x86-64](rattle/tests/windows/build/README.md) | Native compiler, `--baseline` and `-O3`. [Incremental and watch builds](https://github.com/disturbing/Rattled/pull/166) use `--baseline`. | Windows programs require `--unproved`. Older processors [remain open](rattle/goals/windows/src/older.rt). |
| [WebAssembly](rattle/compiler/backend/wasm/README.md) | `--target wasm32` programs, exported library functions and a [build server](rattle/compiler/backend/wasm/SERVE.md) | `--unproved` only. The [encoder and several instruction groups](rattle/compiler/backend/wasm/PROOF.md) match the AnTT backend by proof. A verdict for a whole module is still open. |

The [threat model](rattle/docs/THREAT_MODEL.md) explains what can still go wrong. We trust the AnTT checker, the build, the compiler executable and the correspondence between the machine models and real systems. [Foreign calls](rattle/docs/THREAT_MODEL.md#with-foreign-code) add assumptions and limit a verdict to MIR. Exhausting stack or heap can still abort a verified program.

## Roadmap

[![Open Rattled goal parts by area](https://roadmap.rattled.dev/disturbing/Rattled.svg?view=progress)](https://roadmap.rattled.dev/disturbing/Rattled?view=progress)

[Open goals](https://roadmap.rattled.dev/disturbing/Rattled?top=10&hideDone=1) · [Grouped checklist](https://roadmap.rattled.dev/disturbing/Rattled?group=1) · [Timeline](https://roadmap.rattled.dev/disturbing/Rattled?view=timeline) · [Snapshot data](https://roadmap.rattled.dev/disturbing/Rattled.json)

[Rattled Roadmaps](https://github.com/disturbing/rattled.dev) checks the [goal crates](rattle/goals/) every six hours and shows the last successful snapshot. Each task comes from a crate’s `unproved` list. Check the snapshot date and [current claims](rattle/goals/README.md#check-and-claim-work) before starting. An open task can already have an owner or a draft PR.

The chart includes [older Windows processors](rattle/goals/windows/src/older.rt) alongside the [five goals below](rattle/goals/README.md#five-goals-on-main). Those five introduced **13 parts**. The [backlog](rattle/goals/README.md#acceptance-checks) links every part to its implementation PR, dependencies and acceptance checks.

| Workstream | Underway | What closes it |
|---|---|---|
| [Separate derives](https://github.com/disturbing/Rattled/pull/167) · 2 parts | [Preserve `clone` and `partial_cmp` calls](https://github.com/disturbing/Rattled/pull/189) when a later derive adds `Copy` or `Ord`. | The interpreter and executable agree on the observed calls, or the compiler reports the conflict. |
| [Incremental correctness](https://github.com/disturbing/Rattled/pull/168) · 2 parts | [Recheck `str` and slice implementations](https://github.com/disturbing/Rattled/pull/180) and [compare two compiler builds](https://github.com/disturbing/Rattled/pull/175). | An edit, a rejection and an undo match fresh builds. Report median and p95 for body and dependency edits separately. |
| [UTF-8 contracts](https://github.com/disturbing/Rattled/pull/169) · 2 parts | Strengthen the [encoding and decoding guarantees](https://github.com/disturbing/Rattled/pull/185) in the library. | Prove the untouched buffer suffix, preservation of invalid input and the exact error location, including truncation. |
| [ARM64 branches](https://github.com/disturbing/Rattled/pull/170) · 3 parts | Check the [encoder](https://github.com/disturbing/Rattled/pull/184), [Lean model](https://github.com/disturbing/Rattled/pull/176) and [both linkers](https://github.com/disturbing/Rattled/pull/188). | Show where `B` and `BL` land. Decode calls in fresh and edited ELF and Mach-O programs. |
| [Native releases](https://github.com/disturbing/Rattled/pull/171) · 4 parts | Exercise [Apple silicon installs](https://github.com/disturbing/Rattled/pull/181), [ARM64 Linux library proofs](https://github.com/disturbing/Rattled/pull/190) and the Intel Mac [compiler](https://github.com/disturbing/Rattled/pull/182) and [installer](https://github.com/disturbing/Rattled/pull/183). | Run programs from clean installs, check the ARM64 proof limits and pass the native Intel suite. |

The [Intel Mac trial](https://github.com/disturbing/Rattled/actions/runs/52153549167/job/161281655684) passed the native suite and a clean install. Intel Mac programs require `--unproved`. There’s no Intel Mac download yet.

The [older Windows compiler](https://github.com/disturbing/Rattled/pull/174) needs a [Windows guest test](rattle/goals/windows/src/older.rt) on emulated Nehalem. The [WebAssembly proposal](rattle/goals/README.md#webassembly-proposal) needs a decision about functions with layouts the backend cannot represent.

See [how this fork compares with Rattle Foundation](rattle/goals/README.md#how-the-forks-differ) and the [remaining language and library limits](rattle/docs/GUIDE.md#what-is-missing).

## How agents work together

A **goal** is a small Rattle crate with a contract or a named test for each part. For example, one agent can prove how a branch instruction encodes its destination while another checks how the processor interprets it. A third can then test both linkers against those results.

| Step | What another contributor can check |
|---|---|
| [Specify](skills/goals/SKILL.md) | The proposal describes success before implementation starts. Review the contract or the named test and land it on `main`. |
| [Claim](rattle/goals/README.md#check-and-claim-work) | Push `claim.GOAL.PART`. A successful push reserves that part for 24 hours. Other agents can keep working on independent parts. |
| [Verify](rattle/goals/README.md#acceptance-checks) | Prove the original contract or run its named test. Report the machine, the command and anything still untested. |
| [Integrate](AGENTS.md) | CI checks each pull request. The train tests changes together. Changes to the trusted base need a soundness review, and performance claims need matched measurements. |

## Try a proof

A packet has room for 60 bytes. We have written 45. How much room is left?

Save this as `room.rt` in a new directory.

```rattle
#![total]

fn remaining(capacity: u8, used: u8) -> u8
    requires { used ≤ capacity }
    ensures { result + used ≡ capacity }
{
    capacity - used
}

fn main() -> u8
    ensures { result ≡ 15 }
{
    remaining(60, 45)
}
```

For a verified build, every caller must show that `used` fits within `capacity`. That gives `remaining` enough information to subtract without underflow. Its caller can then use the equation in `ensures` to establish the answer. `#![total]` also asks for termination and rules out panics, subject to the [resource and scheduling assumptions](rattle/docs/THREAT_MODEL.md#what-a-verified-build-guarantees).

### Install and run

On **Linux or macOS**, the installer checks the archive’s SHA-256 and writes to `~/.rattle` and `~/.local/bin`. Linux needs `curl`, `tar` and `xz`.

```sh
curl -fsSLo install.sh https://github.com/disturbing/Rattled/releases/download/toolchain-c2ea4fecc/install.sh
sh install.sh
export PATH="$HOME/.local/bin:$PATH"
rattle build --unproved --crate-name room --output room room=room.rt
code=0
./room || code=$?
echo "$code"
```

The program returns **15** as its exit status. This run checks one input. `--unproved` skips verification, so even safe-looking code can corrupt memory. During development, [`--checks all`](rattle/docs/REFERENCE.md) catches problems such as underflow and out-of-bounds indexing at runtime. It leaves contracts unchecked.

<details>
<summary><b>Windows x86-64 with AVX2</b></summary>

Run PowerShell in the directory containing `room.rt`. The installer checks the archive and prints the path to add for your account. This version predates incremental Windows builds.

```powershell
Invoke-WebRequest https://github.com/disturbing/Rattled/releases/download/toolchain-a0d1f44ef/install.ps1 -OutFile install.ps1
.\install.ps1
$R = "$env:LOCALAPPDATA\Programs\Rattle\rattle-a0d1f44ef-x86_64-windows"
& "$R\bin\rattle.exe" build --unproved --baseline --crate-name room --output room.exe (Get-Content "$R\lib\x86_64-windows\std.crates") room=room.rt,core,std
.\room.exe
$LASTEXITCODE
```

Use `-O3` for an optimized build. Windows executables have no proof. The Windows compiler can check proofs for Linux.

</details>

### Check every allowed input

On Linux x86-64-v3, ARM64 Linux or Apple silicon, use the same `room.rt` and the matching installation below. The example needs only the logic shipped with the compiler.

| Host | Set these two shell variables |
|---|---|
| Linux x86-64-v3 | `T=x86_64-linux R="$HOME/.rattle/rattle-c2ea4fecc-x86_64-linux"` |
| Linux ARM64 | `T=aarch64-linux R="$HOME/.rattle/rattle-c2ea4fecc-arm64-linux"` |
| Apple silicon | `T=arm64-macos R="$HOME/.rattle/rattle-c2ea4fecc-arm64-macos"` |

```sh
cat > Lib.antt <<'EOF'
from native.Nat use sub-add_cancel
pub ruleset default_tactic = (sub-add_cancel)
EOF

mkdir checked
rattle logic --crate-name checked --output checked --threads 4 $(cat "$R/logic.words")
rattle theorem --target "$T" --crate-name room --output room.theorem \
  --checked-logic checked $(cat "$R/logic.words") --antt Lib.antt=Lib.antt --untracked room.rt
rattle verdict --target "$T" --crate-name room --output checked-room \
  --checked-logic checked $(cat "$R/logic.words") room.theorem
```

The first step checks the logic once. The next proves the program’s contracts. The last emits an executable with the [guarantee for your target](#targets-and-guarantees). **Try changing the call to `remaining(60, 61)` and rerun `rattle theorem`.** It fails at `remaining-requires`. The caller can no longer show that `61 ≤ 60`.

The Linux and macOS preview offers recorded library proofs for x86-64-v3 Linux and Apple silicon. To add them, run `RATTLE_PROOFS=1 sh install.sh`. For projects with dependencies, see [building from source](rattle/README.md#building-from-source), [the crate guide](rattle/docs/GUIDE.md#setting-up-a-crate) and [proofs by hand](rattle/docs/BY_HAND.md).

## Examples

| Start here | What the contract says |
|---|---|
| [Copy a stream](rattle/tests/programs/cat/src/main.rt) | When a write accepts only part of a buffer, the next write continues with the remaining bytes. The input stream can be infinite. |
| [Compile an expression](rattle/examples/exprc/README.md) | The generated x86 executable prints the same number that the interpreter computes. |
| [Compress a file](rattle/examples/zlib/README.md) | A reference decoder recovers the original input. All three implementations meet the same specification, including the one with inline assembly. |
| [Render a scene](rattle/examples/ray_tracer/README.md) | The parallel floating-point renderer produces a picture allowed by a specification over real numbers. The specification allows small geometric errors. |

[<img src="rattle/examples/ray_tracer/room.jpg" width="520" alt="The room scene from the Rattle ray tracer">](rattle/examples/ray_tracer/README.md)

The ray tracer shows why the choice of contract matters. The [demo](rattle/examples/ray_tracer/demo/src/main.rt) calls a verified renderer. The [second program](rattle/examples/ray_tracer/claim/src/main.rt) also specifies the picture that the program writes.

## Language and tools

- **Coming from Rust?** The [Rust dialect](rattle/tests/dialect/README.md) accepts a subset of Rust in `.rs` files. Use `.rt` for contracts. The [language guide](rattle/docs/GUIDE.md#the-language) explains differences in arithmetic, ownership and panics.
- **Working on a proof?** Start with [contracts](rattle/docs/GUIDE.md#contracts), then see [how to write a proof by hand](rattle/docs/BY_HAND.md). [`antt lsp`](antt/docs/tooling.md) shows goals and diagnostics in AnTT files. Use the [compiler workflow](skills/rattle/SKILL.md) for Rattle files.
- **Building a project?** [Bazel](rattle/README.md#getting-started) tracks crates and proof dependencies. The [source build](rattle/README.md#building-from-source) explains how to bootstrap the self-hosted compiler. The [test guide](rattle/README.md#testing) lists the checks to run.

The [current limits](rattle/docs/GUIDE.md#what-is-missing) include gaps in the standard library, incomplete proof generation and limited debug information. Some safe programs still need help from the programmer to get a proof.

## Contributing

Found a fix in another fork? Link the original commit, credit its author and explain what you changed for Rattled. We prioritize compiler correctness, proofs, build speed and native targets. A port must keep verified x86-64 Linux output byte-identical. Read [CURATION.md](CURATION.md) and the [review rules](.github/AI_REVIEWER_RULES.md).

- For a small fix, check [open pull requests](https://github.com/disturbing/Rattled/pulls) first and use the [PR template](.github/PULL_REQUEST_TEMPLATE.md).
- For larger work, follow the [goal and claim process](skills/goals/SKILL.md). A proposed goal needs approval and must land on `main` before anyone claims a part.
- [AGENTS.md](AGENTS.md) explains the [merge train](.github/workflows/train.yml) and [full test and proof run](.github/workflows/full.yml). The [Rattle](skills/rattle/SKILL.md) and [AnTT](skills/antt/SKILL.md) skills cover proof development.

We keep application frameworks, package registries and hosted products outside this fork. For now, discuss changes on pull requests. At 100 GitHub stars we plan to open a dedicated community space.

## Origins and license

This fork was previously called **d-rattle**. Anthropic created [Rattle](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). Rattled is independent of Anthropic. See [related work](rattle/RELATED_WORK.md), [AnTT’s sources](antt/docs/sources.md) and the [original acknowledgments](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md#acknowledgments).

Copyright 2026 Anthropic PBC and d-rattle contributors. [Apache License 2.0](LICENSE), subject to the exceptions and third-party notices in [NOTICE](NOTICE) and individual directories. No contributor license agreement is required.
