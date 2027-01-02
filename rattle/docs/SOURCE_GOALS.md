# Goals in package source

Write an outstanding part on the function, method or package test that owns it. The compiler checks the attribute when resolving the item. The `goals` command reads the same syntax and validates the whole repository. It builds the [roadmap](../../ROADMAP.md) and [JSON index](../../roadmap.json) without running package code.

**Package source defines the roadmap.** The [goal crates](../goals/) and the separate [small-goal list](https://github.com/disturbing/rattled/blob/goals/GOALS.md) retain their existing approval and completion rules. CI rejects a mismatch between those records and the declarations. The roadmap covers source declarations only. A row gives no permission to start.

## Declare a part

For example, a package might already have a parser for decimal digits. Its author can attach a regression goal to that function.

```rattle
#[goal(
    id = "decimal.boundary",
    title = "Reject bytes just outside the digit range",
    priority = 3,
    size = "small",
    test = "decimal_boundary",
    scope = "parser/src/digit.rt, parser/tests/**",
)]
pub fn digit(byte: u8) -> bool {
    byte >= b'0' && byte <= b'9'
}
```

For a proof, replace `test = "decimal_boundary"` with a pointer such as `contract = "digit.result"`. Write the actual contract and proof using the [ordinary rules](REFERENCE.md). A goal adds no theorem, waiver, dependency on an executable or change to `unproved`. Its evidence string is a reference for review. The compiler never runs it, checks that it exists or treats it as evidence of success.

| Field | Rule |
|---|---|
| `id` | Required. Use `GOAL.PART` with two ASCII identifiers, or `small.G-012` with a numeric small-goal ID. Unique per repository. Keep the ID when moving the item. |
| `title` | Required. Describe the outcome in one line. |
| `test` or `contract` | Exactly one. Name the acceptance test or identify the contract to prove. |
| `priority` | Optional integer from 0 to 99. Lower values appear first. Unspecified priorities sort last. |
| `gate` | `open` by default. `person` reserves the work for a human decision. `paused` suspends it. `excluded` preserves a legacy `// not read` exclusion and never supplies a scheduling candidate. |
| `needs` | Optional comma-separated IDs of outstanding prerequisites, such as `"decimal.read, input.bytes"`. Use full IDs even in the same package. |
| `scope` | Optional comma-separated repository-relative paths or patterns. Defaults to the declaring file. An excluded part without a reviewed scope keeps an empty list. Preserve the full reviewed scope for overlap checks. |
| `size` | Optional `small`, `medium` or `large`. |

String fields take nonempty single-line literals. Unknown or repeated fields, duplicate list entries, parent paths and absolute paths are errors. Several parts can annotate one item. Keep a single declaration for each part, even if its scope crosses packages.

### Standalone package declarations

The [Windows package](../compiler/backend/windows/goals.rt) and [compiler command](../compiler/cli/rattle/goals.rt) use method declarations on a trait in `goals.rt`. These methods have no bodies. The goal index reads the files independently of the program's module graph, so a package can still build with an older pinned compiler. A package can split declarations by area using names such as `parser.goals.rt`. Keep the real test or proof target at its reviewed location. Never call a declaration or include a placeholder implementation.

## Generate and check

Run from the repository root with a [compiler built from this source](../README.md#building-from-source).

```sh
rattle/build/rattle goals
rattle/build/rattle goals --json --package rattle/compiler/driver/tests
rattle/build/rattle goals --check
python3 -I rattle/tools/roadmap/update.py --compare-legacy
python3 -I rattle/tools/roadmap/update.py --compare-legacy --check
```

`rattle goals [ROOT] [--package PATH] [--markdown | --json | --check]` defaults to the current directory and Markdown. Use the same repository root for all consumers. Paths and links are relative to that root. The package is the directory immediately above the nearest `src`, or `.` for a top-level `src`. The package filter matches the exact relative path.

- The scanner visits `src/**/*.rt` throughout the tree, including platform-specific sources and tests. It also reads `goals.rt` and `*.goals.rt` beside a package’s build files. Outside `src` the owning package is the containing directory. It skips symlinks, hidden entries, `bazel-*`, `node_modules` and the output directories `build`, `rattle/build`, `target` and `antt/target` under the scan root. Untracked source files are visible. Generate release snapshots from a clean checkout.
- Declare goals directly on module-level functions or methods. The scanner reads item syntax, including inline modules, impls and traits. It does not expand macros, follow build manifests, evaluate `cfg` or search function bodies. Put a portable declaration in one place even if implementations vary by target.
- `--check` validates the declarations and the full dependency graph, including other packages. Duplicate IDs, unknown prerequisites and cycles fail before output. Build and test the package separately.
- JSON version 1 has a `parts` array in priority then ID order. Each record includes the fields above, `kind` and `evidence` for the chosen acceptance reference, `package`, `file`, `item`, the one-based attribute `line` and a `claim` branch **base**. Missing priority is `null` and absent size is an empty string. Display order does not change scheduling.
- [The refresh script](../tools/roadmap/update.py) calls the compiler for both views. Its `--check` also compares the checked-in files byte for byte. `--compare-legacy` compares open Rattled test parts against the approved `unproved` lists, `todo!` bodies, priorities, gates, pending prerequisites, scope, size, test text and claim names. For a contract it checks the reference to the original module and its functions. Review the actual statements separately. The approved proof modules and proof commands stay in place.

Use the same tool for an external checkout. Run `python3 -I rattle/tools/roadmap/update.py --root /path/to/project --compare-legacy --check`. Supply `--compiler PATH` to choose the binary. The tool finds `goals/SETTINGS` or `rattle/goals/SETTINGS`. For a small-list comparison, also pass `--small-list PATH` with a copy of `git show origin/goals:GOALS.md`. Keep superseded records paused until the list owner resolves them.

### Keeping the roadmap in sync

On x86-64 Linux with AVX2, run the same check as CI without bootstrapping the entire compiler.

```sh
git fetch origin refs/heads/goals:refs/remotes/origin/goals
bash rattle/tools/roadmap/ci.sh
```

The check builds a temporary command with the pinned release, using this checkout's parser, goal decoder and output code. Its tests cover changes to the approval record, package source and each generated file. The hygiene job runs this for PRs, train commits and main, including Markdown-only edits. A daily check also catches edits to the separate small list between landings. The compiler job independently checks both views with the full CLI it built.

To regenerate locally with the small reader, build it outside the source tree. First edit the declaration in its package and preserve its acceptance record.

```sh
work=$(mktemp -d)
bash rattle/tools/roadmap/build-reader.sh "$work/reader"
git show origin/goals:GOALS.md > "$work/small.md"
python3 -I -B rattle/tools/roadmap/update.py --compiler "$work/reader" --small-list "$work/small.md" --compare-legacy
```

Consumer projects can pin this reader to a reviewed Git revision independently of their production toolchains. A project using the first sentence of the approved module as the claim title can pass `--match-titles`. The reader never executes an acceptance command. A passing comparison says nothing about the truth of a contract or whether a claim is available.

## Ownership and completion

Follow the [Goals skill](../../skills/goals/SKILL.md). A new large goal still needs a draft proposal, human approval and landing on `main`. Check the newest remote claims, prerequisites, overlapping work and open pull requests. A person or their assistant maintains the small list.

Push `claim.GOAL.PART` or `claim.small.G-012` with the existing create-only lease. The first successful push wins. A rejected push gives no claim. Keep the 24-hour renewal and explicit `Release` rules. After an older claim, use `.2`, `.3` and so on. Preserve the old branches. Never put a claimant or an expiry in a source file.

To close a part, supply its original test result or proof for review. In that same change, remove the attribute, remove its ID from the `needs` of consumers that it satisfies and regenerate both views. Keep the test or proved contract. Finish the approved crate part in the same change and run the comparison. Review removals against the base revision so deleting both records alone cannot count as acceptance. Git preserves completed history.

## Rollout and rollback

1. **Ship the reader first.** Review the resolver and CLI as trusted-base changes. Run the language tests, affected package tests, contract checks and normal bootstrap and proof gates. Upgrade pinned compilers before using the syntax in a package built by an older seed. The standalone declaration files stay outside the compiler bootstrap.
2. **Compare in parallel.** At `761405035`, [wasm32.verdict](../goals/wasm32/src/verdict.rt) still needs the whole-program proof and its named acceptance test. The driver test checks the current refusal only. [windows.older](../goals/windows/src/older.rt) still needs a real Windows guest with Nehalem emulation. The linker regression alone cannot close it. Both keep `person`. Run the comparison on every proposed change during this stage.
3. **Reconcile the small list with its owner.** At `goals@fa9799c98`, leave the ten completed entries in history. G-002 and G-005 point to work already landed under `own_checks`. Ask the list owner to reconcile them without reopening work. Keep G-010 paused for threat-model review and G-011 paused for the library contract decision. Carry forward each retained ID, gate, scope and check unchanged.
4. **Switch readers by repository.** Have the scheduler and [hosted roadmap](https://github.com/disturbing/rattled.dev) consume a versioned index from the same revision. Adapt their existing formats explicitly. Compare IDs, prerequisites, evidence, order, scope conflicts and eligibility against the old readers with the same live branch data. Keep [SETTINGS](../goals/SETTINGS), proof commands, guarded paths, branch leases and review rules outside the generated data.
5. **Make package source authoritative** after the owner approves parity, all readers support the format and a completion and a reclaim have both been rehearsed. Update contributor instructions together. Retire a legacy record only after preserving its acceptance evidence, contract checks and history. If a reader disagrees or an index is stale, suspend new assignments, restore the last matching legacy reader and records, then regenerate and compare. Existing claims remain in force.
