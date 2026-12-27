# d-rattle

[Try a proof](#try-a-proof) · [Targets](#targets-and-guarantees) · [Guide](rattle/docs/GUIDE.md) · [Backlog](rattle/goals/README.md) · [Contributing](#contributing)

Rattle is a systems language with ownership, borrowing and contracts. You write the program in Rattle and state what it must do in [AnTT](antt/README.md). The compiler asks AnTT to check the reasoning, including arithmetic, memory access and the promises made by callers.

[**d-rattle**](https://github.com/disturbing/rattle) is a caretaker fork of [Anthropic’s Rattle](https://github.com/anthropics/rattle). We maintain community changes to the compiler, proofs, standard library and native toolchains until an official maintainer takes them on.

You can build programs on Linux, macOS and Windows, and target WebAssembly. **How far does a proof go?** On x86-64-v3 Linux it can reach the bytes you run. On ARM64 it reaches the compiler’s intermediate representation. Windows and WebAssembly programs still require unproved builds.

> [!WARNING]
> This research preview is unaudited and has [known correctness gaps](rattle/docs/THREAT_MODEL.md#known-holes). Use trusted code and isolated build caches. Keep it out of production.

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

On **Linux** (x86-64 or ARM64) or **macOS 15+** (Apple silicon), use the [native preview](https://github.com/disturbing/rattle/releases/tag/toolchain-c2ea4fecc). The installer checks the archive’s SHA-256 and writes to `~/.rattle` and `~/.local/bin`. Linux needs `curl`, `tar` and `xz`.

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

Use the [Windows preview](https://github.com/disturbing/rattle/releases/tag/toolchain-a0d1f44ef) and run PowerShell in the directory containing `room.rt`. The installer checks the archive and prints the path to add for your account. This version predates incremental Windows builds.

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

A proof starts at MIR, the compiler’s intermediate representation. We trust the front end to translate the source and its contracts correctly. This table describes the [source at `45062730b`](https://github.com/disturbing/rattle/commit/45062730bcf4dd5ee70f352ceeef9b29d6b6962e). A downloaded compiler can lag behind it.

| Target | What works | Where verification stops |
|---|---|---|
| [Linux x86-64-v3](rattle/compiler/backend/refinement/README.md) | Self-hosting, incremental builds and verified `-O3` | For verified programs without foreign code, the theorem reaches executable bytes under the [x86 and Linux models](x86-model/README.md). |
| [Older x86-64 Linux](rattle/README.md#processors-without-avx2) | A separate compiler and baseline programs without AVX2 | Baseline output requires `--unproved`. Executables with a verdict still require v3. |
| [Apple silicon](rattle/bootstrap/macos/README.md) and [ARM64 Linux](rattle/bootstrap/linux-arm64/README.md) | Native compilers, optimized Mach-O and ELF programs | Verdicts cover MIR. The backend’s own panic-safety proof leaves instruction correctness open. |
| [Windows x86-64](rattle/tests/windows/build/README.md) | Native compiler, `--baseline` and `-O3`. [Incremental and watch builds](https://github.com/disturbing/rattle/pull/166) use `--baseline`. | Windows programs require `--unproved`. Older processors [remain open](rattle/goals/windows/src/older.rt). |
| [WebAssembly](rattle/compiler/backend/wasm/README.md) | `--target wasm32` programs, exported library functions and a [build server](rattle/compiler/backend/wasm/SERVE.md) | `--unproved` only. The [encoder and several instruction groups](rattle/compiler/backend/wasm/PROOF.md) match the AnTT backend by proof. A verdict for a whole module is still open. |

The [threat model](rattle/docs/THREAT_MODEL.md) explains what can still go wrong. We trust the AnTT checker, the build, the compiler executable and the correspondence between the machine models and real systems. [Foreign calls](rattle/docs/THREAT_MODEL.md#with-foreign-code) add assumptions and limit a verdict to MIR. Exhausting stack or heap can still abort a verified program.

## Work in progress

The [goal backlog](rattle/goals/README.md) lists acceptance checks for each part and [compares this fork with Rattle Foundation](rattle/goals/README.md#how-the-forks-differ).

- A later `derive` can [change which method gets called](https://github.com/disturbing/rattle/blob/05bbfe15b1c4f828fae44e69bba0bf7966a27672/rattle/goals/split_derives/src/lib.rt). An incremental build can [miss an invalid implementation](https://github.com/disturbing/rattle/blob/9ff045f8e2c56c9a701305afe7491294fb556b52/rattle/goals/edit_cycle/src/trait_edits.rt). Both problems can arise before a proof begins.
- The [standard library](rattle/library/std/BUILD.bazel) still has unproved modules. Proposed work covers [UTF-8 error locations](https://github.com/disturbing/rattle/blob/45691bfd598a2263f4daef6d69df7dfbe577c25a/rattle/goals/utf8_contracts/src/decode_error.rt) and [ARM64 branch destinations](https://github.com/disturbing/rattle/blob/815f8742f61e001bee0533c824c0cc794948a850/rattle/goals/arm64_branches/src/branch.rt). A [wasm32 verdict](https://github.com/disturbing/rattle/pull/157) is under discussion.
- We aim for **under 100 ms from edit to binary**. The [benchmark proposal](https://github.com/disturbing/rattle/blob/9ff045f8e2c56c9a701305afe7491294fb556b52/rattle/goals/edit_cycle/src/latency.rt) spells out how to measure it.
- [Intel Mac support and ARM64 Linux library proof downloads](https://github.com/disturbing/rattle/blob/12c74d2694c2e255c1bd14936136f77cf9a520f3/rattle/goals/native_release/src/lib.rt) remain open. The [older Windows compiler](https://github.com/disturbing/rattle/pull/174) still needs [a Windows guest test](rattle/goals/windows/src/older.rt) on emulated Nehalem.

To see what a larger claim looks like, follow [a partial write](rattle/tests/programs/cat/src/main.rt), [a compiler from expressions to x86](rattle/examples/exprc/README.md), [a decompressor](rattle/examples/zlib/README.md) or [a ray tracer](rattle/examples/ray_tracer/README.md).

## Contributing

Read [CURATION.md](CURATION.md) and the [review rules](.github/AI_REVIEWER_RULES.md). Keep verified x86-64 Linux output byte-identical across ports and the trusted base small. Performance changes need matched measurements. Changes to the trusted base need a written soundness argument and review.

- For a small fix, check [open pull requests](https://github.com/disturbing/rattle/pulls) first and use the [PR template](.github/PULL_REQUEST_TEMPLATE.md).
- For larger work, follow the [goal and claim process](skills/goals/SKILL.md). A proposed goal needs approval and must land on `main` before anyone claims a part.
- [AGENTS.md](AGENTS.md) explains the [merge train](.github/workflows/train.yml) and [full test and proof run](.github/workflows/full.yml). The [Rattle](skills/rattle/SKILL.md) and [AnTT](skills/antt/SKILL.md) skills cover proof development.

We keep application frameworks, package registries and hosted products outside this fork. For now, discuss changes on pull requests. At 100 GitHub stars we plan to open a dedicated community space.

## Origins and license

Anthropic created [Rattle](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). This independent fork has no Anthropic affiliation or endorsement. See [related work](rattle/RELATED_WORK.md), [AnTT’s sources](antt/docs/sources.md) and the [original acknowledgments](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md#acknowledgments).

Copyright 2026 Anthropic PBC and d-rattle contributors. [Apache License 2.0](LICENSE), subject to the exceptions and third-party notices in [NOTICE](NOTICE) and individual directories. No contributor license agreement is required.
