# Working with this repository

This tree is the **Rattled** aggregate fork of Anthropic Rattle (`disturbing/Rattled`). Before sending or reviewing a change, read [CURATION.md](CURATION.md) and [`.github/AI_REVIEWER_RULES.md`](.github/AI_REVIEWER_RULES.md). Core Language work stays; Extensions (web apps, package managers, kitchen-sink ports) are rejected.

Rattle is a Rust-like language whose contracts and proofs are written in AnTT, a proof assistant. Neither is Rust, Lean or Agda, so read the matching skill before you write any.

| To write | Read |
|---|---|
| Rattle code, contracts or proofs (`.rt` files, `specs/`, `proofs/`) | [skills/rattle/SKILL.md](skills/rattle/SKILL.md), then the one below |
| AnTT definitions or proofs (`.antt` files) | [skills/antt/SKILL.md](skills/antt/SKILL.md) |

The compiler has to be [built from source](rattle/README.md#building-from-source) first, which takes hours. Check for `rattle/build/rattle` before you start that.

## Claim work before you start it

Several people and agents work here at once, and they can't all see each other's sessions.

- **Work that takes more than an hour or so belongs to a goal:** a crate in `rattle/goals/`, whose open parts are contracts in Rattle with `todo!()` for a body. [skills/goals/SKILL.md](skills/goals/SKILL.md) shows how to propose, claim and finish one.
- **Claim a part before you write any of it,** by pushing the branch `claim.GOAL.PART`. The first push wins. If yours is refused, take another part.
- **No goal for it yet?** Propose one as a draft pull request, and wait until a person has approved it.
- A small fix needs no claim. Look at the open pull requests first, then open one.
- **Small goals are listed in [GOALS.md](https://github.com/disturbing/rattled/blob/goals/GOALS.md),** in order of priority and each with a check. Whoever takes one first pushes the branch `claim.small.ID`, such as `claim.small.G-012`, and a claim is free again a day after its newest commit. A person or their assistant changes the list; whoever works on a goal doesn't.

## How changes land

- `main` takes a pull request only after its check `ci` has passed. That check is light, and takes about 10 minutes, or about an hour if the change touches `antt/`.
- **Leave a ready pull request to [the train](.github/workflows/train.yml), and don't merge it by hand.** It starts when a check ends, tests all that are ready as one group, lands them, and starts one light check of main for all of them. A draft doesn't ride, so open one while you still work on it.
- The train leaves some to a person. One from a fork, or by an author who may not write to this repository, is merged by hand (of apps, only the one that the repository variable `TRAIN_APP` names may ride), and so is a change of a workflow, which GitHub doesn't let the train merge. Any other change of `.github/` rides, tested by the scripts of `main`. One that asks for a review, such as with `NEEDS_TRUSTED_BASE_REVIEW` in its title, rides once it has the label `reviewed`, put on after its last push.
- After a landing, [`full.yml`](.github/workflows/full.yml) publishes the compiler of `main` if that changed, and runs a light check, which also fills the shared cache. **Every test and proof runs only for a release,** so `main` can have a failure that nobody has seen yet. If you change `antt/` or `rattle/logic/`, which every proof depends on, say in the pull request what you ran yourself.
- **To make a release, first start `full.yml` by hand on `main`,** and then the release workflows with the commit that it ran at. It takes about 3 hours after a change of the compiler. Don't cancel it, even if `main` has moved on: the release is of its commit. The release workflows run everything themselves if you skip this, which takes each of them as long.
- If a check of `main` fails, fix that first. The train takes only pull requests with the label `fixes-main` until a later check passes.
