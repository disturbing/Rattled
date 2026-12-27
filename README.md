# d-rattle

[Downloads](#downloads) · [Install](#install-and-run) · [First proof](#try-a-proof) · [Platforms](#targets-and-guarantees) · [Examples](#examples) · [Guide](rattle/docs/GUIDE.md) · [Roadmap](#roadmap) · [Contribute](#contributing)

**Rattle is a systems language for writing programs and proving what they do.** Its ownership and borrowing rules will look familiar if you know Rust. A function can also say what it needs from callers and what they get back. The compiler and [AnTT](antt/README.md) check whether the code keeps those promises.

[**d-rattle**](https://github.com/disturbing/rattle) is a caretaker fork of [Anthropic’s Rattle](https://github.com/anthropics/rattle). We maintain community changes to the compiler, proofs, standard library and native toolchains until an official maintainer takes them on.

**How far does a proof go?** On x86-64-v3 Linux it can reach the bytes you run. On Apple silicon and ARM64 Linux it reaches the compiler’s intermediate representation. You can also build Windows and WebAssembly programs with verification turned off.

> [!WARNING]
> This research preview is unaudited and has [known correctness gaps](rattle/docs/THREAT_MODEL.md#known-holes). Use trusted code and isolated build caches. Keep it out of production.

## Downloads

**Use the preview for your machine.** GitHub’s [Latest](https://github.com/disturbing/rattle/releases/latest) badge still points to the [December 23 build of the original Rattle compiler](https://github.com/disturbing/rattle/releases/tag/toolchain-3237c1496). GitHub excludes prereleases from that badge, so the newer native installers below have their own links.

| Host | Toolchain preview | Installer | Checksums |
|---|---|---|---|
| Linux x86-64 or ARM64, macOS 15+ on Apple silicon | [`c2ea4fecc` · Dec 26](https://github.com/disturbing/rattle/releases/tag/toolchain-c2ea4fecc) | [`install.sh`](https://github.com/disturbing/rattle/releases/download/toolchain-c2ea4fecc/install.sh) | [SHA256SUMS](https://github.com/disturbing/rattle/releases/download/toolchain-c2ea4fecc/SHA256SUMS) |
| Windows x86-64 with AVX2 | [`a0d1f44ef` · Dec 27](https://github.com/disturbing/rattle/releases/tag/toolchain-a0d1f44ef) | [`install.ps1`](https://github.com/disturbing/rattle/releases/download/toolchain-a0d1f44ef/install.ps1) | [SHA256SUMS](https://github.com/disturbing/rattle/releases/download/toolchain-a0d1f44ef/SHA256SUMS) |

The [release list](https://github.com/disturbing/rattle/releases) also counts `compiler-*` builds that [CI reuses](.github/workflows/full.yml). Look for `toolchain-*` tags with an installer for your system. [Installation steps](#install-and-run) use the exact versions above.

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
curl -fsSLo install.sh https://github.com/disturbing/rattle/releases/download/toolchain-c2ea4fecc/install.sh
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
Invoke-WebRequest https://github.com/disturbing/rattle/releases/download/toolchain-a0d1f44ef/install.ps1 -OutFile install.ps1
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

The first step checks the logic once. The next proves the program’s contracts. The last emits an executable with the target-specific guarantee below. **Try changing the call to `remaining(60, 61)` and rerun `rattle theorem`.** It fails at `remaining-requires`. The caller can no longer show that `61 ≤ 60`.

The Unix preview offers recorded library proofs for x86-64-v3 Linux and Apple silicon. To add them, run `RATTLE_PROOFS=1 sh install.sh`. For projects with dependencies, see [building from source](rattle/README.md#building-from-source), [the crate guide](rattle/docs/GUIDE.md#setting-up-a-crate) and [proofs by hand](rattle/docs/BY_HAND.md).

## Targets and guarantees

A proof starts at MIR, the compiler’s intermediate representation. We trust the front end to translate the source and its contracts correctly. This table describes [the source at `8bcb06660`](https://github.com/disturbing/rattle/commit/8bcb06660f34fba8e73268c7b509b7fb342f6e3e). A downloaded compiler can lag behind it.

| Target | What works | Where verification stops |
|---|---|---|
| [Linux x86-64-v3](rattle/compiler/backend/refinement/README.md) | Self-hosting, incremental builds and verified `-O3` | For verified programs without foreign code, the theorem reaches executable bytes under the [x86 and Linux models](x86-model/README.md). |
| [Older x86-64 Linux](rattle/README.md#processors-without-avx2) | A separate compiler and baseline programs without AVX2 | Baseline output requires `--unproved`. Executables with a verdict still require v3. |
| [Apple silicon](rattle/bootstrap/macos/README.md) and [ARM64 Linux](rattle/bootstrap/linux-arm64/README.md) | Native compilers, optimized Mach-O and ELF programs | Verdicts cover MIR. The backend’s own panic-safety proof leaves instruction correctness open. |
| [Windows x86-64](rattle/tests/windows/build/README.md) | Native compiler, `--baseline` and `-O3`. [Incremental and watch builds](https://github.com/disturbing/rattle/pull/166) use `--baseline`. | Windows programs require `--unproved`. Older processors [remain open](rattle/goals/windows/src/older.rt). |
| [WebAssembly](rattle/compiler/backend/wasm/README.md) | `--target wasm32` programs, exported library functions and a [build server](rattle/compiler/backend/wasm/SERVE.md) | `--unproved` only. The [encoder and several instruction groups](rattle/compiler/backend/wasm/PROOF.md) match the AnTT backend by proof. A verdict for a whole module is still open. |

The [threat model](rattle/docs/THREAT_MODEL.md) explains what can still go wrong. We trust the AnTT checker, the build, the compiler executable and the correspondence between the machine models and real systems. [Foreign calls](rattle/docs/THREAT_MODEL.md#with-foreign-code) add assumptions and limit a verdict to MIR. Exhausting stack or heap can still abort a verified program.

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

## Roadmap

[Five goals have landed on `main`](rattle/goals/README.md#five-goals-on-main). They define [13 parts and the evidence each needs](rattle/goals/README.md#acceptance-checks). The goals record work to do. Check the [open parts and current claims](rattle/goals/README.md#check-and-claim-work) before starting.

| Area | Work still open |
|---|---|
| [Separate derives](https://github.com/disturbing/rattle/pull/167) | Preserve the field’s `clone` and `partial_cmp` calls when a later derive adds `Copy` or `Ord`. A proof can miss a method selection error that happens before MIR. |
| [Edit and rebuild](https://github.com/disturbing/rattle/pull/168) | Catch invalid implementations after a trait edit. Compare fresh and incremental builds and measure progress toward **under 100 ms from edit to binary**. |
| [UTF-8](https://github.com/disturbing/rattle/pull/169) | Specify which bytes the encoder leaves untouched and where the decoder reports an error, including incomplete input. |
| [ARM64 branches](https://github.com/disturbing/rattle/pull/170) | Check where a direct branch lands in the encoder, the processor model and both native linkers. A proof for a whole ARM64 executable remains open. |
| [Native releases](https://github.com/disturbing/rattle/pull/171) | Test the Apple silicon installer, ship library proofs for ARM64 Linux and finish the Intel Mac compiler and installer. |

The [older Windows compiler](https://github.com/disturbing/rattle/pull/174) still needs [a Windows guest test](rattle/goals/windows/src/older.rt) on emulated Nehalem. A [whole-program WebAssembly verdict](rattle/goals/README.md#webassembly-proposal) is under discussion. See [how our priorities differ from Rattle Foundation’s](rattle/goals/README.md#how-the-forks-differ).

## Contributing

Read [CURATION.md](CURATION.md) and the [review rules](.github/AI_REVIEWER_RULES.md). Keep verified x86-64 Linux output byte-identical across ports and the trusted base small. Performance changes need matched measurements. Changes to the trusted base need a written soundness argument and review.

- For a small fix, check [open pull requests](https://github.com/disturbing/rattle/pulls) first and use the [PR template](.github/PULL_REQUEST_TEMPLATE.md).
- For larger work, follow the [goal and claim process](skills/goals/SKILL.md). A proposed goal needs approval and must land on `main` before anyone claims a part.
- [AGENTS.md](AGENTS.md) explains the [merge train](.github/workflows/train.yml) and [full test and proof run](.github/workflows/full.yml). The [Rattle](skills/rattle/SKILL.md) and [AnTT](skills/antt/SKILL.md) skills cover proof development.

We keep application frameworks, package registries and hosted products outside this fork. For now, discuss changes on pull requests. At 100 GitHub stars we plan to open a dedicated community space.

## Origins and license

Anthropic created [Rattle](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). This independent fork has no Anthropic affiliation or endorsement. See [related work](rattle/RELATED_WORK.md), [AnTT’s sources](antt/docs/sources.md) and the [original acknowledgments](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md#acknowledgments).

Copyright 2026 Anthropic PBC and d-rattle contributors. [Apache License 2.0](LICENSE), subject to the exceptions and third-party notices in [NOTICE](NOTICE) and individual directories. No contributor license agreement is required.
