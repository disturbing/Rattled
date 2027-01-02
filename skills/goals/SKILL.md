---
name: goals
description: Share larger work on Rattle among several people and agents without doing it twice. Use before you start work that takes more than an hour or so, to find what others have claimed, claim an open part, propose a goal, or finish a part. Not for a small fix, which is a normal pull request.
---

# Goals

A **goal** is work that a person has approved. It is a Rattle crate, `rattle/goals/NAME/`, and stands on main before anybody begins. A **part** is one module of it: a contract with `todo!()` for a body. One person or agent claims a part, by a branch.

A small fix needs none of this. Look at the open pull requests, then open one.

## Package declarations

The [generated roadmap](../../ROADMAP.md) lists open crate parts and paused small goals from package source. See [the migration guide](../../rattle/docs/SOURCE_GOALS.md) before editing an annotation. Keep the approved crate and its source declaration in sync and run `python3 -I rattle/tools/roadmap/update.py --compare-legacy` at the repository root. Fetch the latest goals branch and run `bash rattle/tools/roadmap/ci.sh` to check both views and the small list. A generated entry grants no approval or claim. Keep using the proposal, branch and completion rules below.

## Before any work

```sh
git fetch --prune origin
git ls-tree -d --name-only origin/main rattle/goals/  # approved goal directories only
git for-each-ref 'refs/remotes/origin/claim.*' --format='%(refname:lstrip=3) %(committerdate:iso) %(contents:subject)'
gh pr list -R disturbing/Rattled --limit 100
```

The open parts of a goal are the modules that its `BUILD.bazel` lists in `unproved`. A part is taken if its newest claim is less than 24 hours old and doesn't end with `Release`. If what you want to do has no goal, propose one.

## Claim a part

```sh
B=claim.GOAL.PART
git switch -c $B origin/main
git commit --allow-empty -m "Claim $B" -m "By NAME, at $(date -u +%FT%TZ)"
git push origin HEAD --force-with-lease=$B:
```

The last line works only if there is no such branch yet, so the first one wins. **If the push is refused, the part isn't yours:** take another one, and never push to somebody else's claim.

- Work on that branch, and push at least once a day. A claim ends 24 hours after its last push.
- To stop, push an empty commit `Release claim.GOAL.PART`. The work stays there for the next one.
- A part that was claimed before gets `claim.GOAL.PART.2`, then `.3`. Never delete the older branch.

## Propose a goal

`rattle/goals/tidy/BUILD.bazel`:

```python
load("//bazel:rules.bzl", "rattle_library")
load("//tests:defs.bzl", "theorem_test")

rattle_library(
    name = "tidy",
    unproved = ["clamp"],
    deps = ["//library/std"],
)

theorem_test(
    name = "tidy_test",
    size = "small",
    crate = ":tidy",
)
```

**The `theorem_test` is needed.** CI only asks for tests, so without one it is green and has proved nothing of the goal. Look for `//goals/tidy:tidy_test` in the log of `bazel-test`.

From `rattle/`, `bazel test //goals/tidy:tidy_test //goals/tidy:tidy.weak_contracts_test` checks the declaration and asks whether its contracts say anything. **Run it before the pull request, also if the part is only a `tested` one:** a test's command that works in a shell can still be text that the compiler refuses. Name the weak-contract test explicitly because it has the `manual` tag. Passing both checks still leaves the parts in `unproved` open.

`rattle/goals/tidy/src/lib.rt` says in one sentence what is true in the end, and has a `pub mod` for each part:

```rattle
//! Every number that a player can set stays in its range.
pub mod clamp;
```

`rattle/goals/tidy/src/clamp.rt` is a part. Say what it is for, where its code goes and which other parts it uses:

```rattle
//! Keeps a number at or below an end. Goes into library/core. Uses no other part.
#[total]
pub fn clamp(x: u64, high: u64) -> u64
    ensures { result ≤ high }
    ensures same { x ≤ high → result ≡ x }
{
    todo!("clamp")
}
```

`rattle/goals/tidy/proofs/Lib.antt` turns the usual tactic on:

```antt
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic
```

- **`#[total]` is needed.** Without it a function may panic, and `todo!()` would keep any contract.
- **What no contract can say,** such as "this crate has no open goals", speed or CI, is a module with one function `pub fn tested()`. Its `todo!` names the test that shows it, such as `todo!("//compiler/backend/arm64:arm64_macos_test")`. Call such a part tested, never proved.
- **For programs that take goals by themselves,** each open part has one line `//! Scope: PATH, PATH`, where its work happens. In lib.rt, `pub const PRIORITY: u32 = N;` gives the goal its place, and an empty line stands between two modules, so that two finished parts merge. [SETTINGS](../../rattle/goals/SETTINGS) explains the marks behind a module. A `tested` part that has no mark `// a person` names its test as a whole command between backticks, and it has to fail before the work. **The text of `todo!` is a format string,** so a `{` or `}` in that command doesn't compile. In a shell, `( … )` does what `{ …; }` does there.
- **If a function may give up,** as with `None` or an `Err`, a contract that only speaks of the other results holds of one that always does. Say when it has to succeed. If no contract can say that, write the call of the real function behind the `todo!("NAME");`, so that a part is done when only that line has gone. Then name the test that fails if the real function gives up.
- Cut along crates, so that two parts can be proved in any order. Code and its proof stay in one part.
- Open a **draft** pull request with nothing else in it. A person approves the goal. Don't claim or begin before it is on main.

## Finish a part

1. Put the code, its contract and its proof into the crate where they belong.
2. In the goal, replace `todo!()` by a call of the finished function, and take the module off `unproved`. **Leave the contract as it is.** Rattle now proves that the code keeps what the goal promised. For a `tested` part, run its test and remove the module instead.
3. Commit everything, and run `python3 -I rattle/tools/contract-guard/guard.py check` at the top of the repository. CI runs it too, and is red without the line that it asks for. It lists each contract, signature and proof switch that you changed. Undo what you didn't mean. If you meant the rest, put the line that it prints, `Contract-Change: DIGITS REASON`, into **the message of a commit**, since CI doesn't read the text of the pull request. `git commit --allow-empty` can add it. The digits are of this exact list, so do this last, and again if the list has changed since.
   Say truthfully in the reason what changed and what the proof needs it for. A reviewer reads each such change before it lands. The line only makes it visible, and is no way to get a weaker contract in.
4. Open a normal pull request. Say what was proved, what was only tested and what wasn't run.
5. The last part removes `rattle/goals/NAME/`. Don't use the name again.

If a contract is wrong or can't be kept, don't weaken it on the way. Propose the change of the goal by itself, with the reason, as a draft.
