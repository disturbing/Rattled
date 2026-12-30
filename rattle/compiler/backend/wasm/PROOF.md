<!-- Copyright 2026 d-rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# What is left to prove about `--target wasm32`

`codegen` is a backend in Rattle. `backend` is by77er's backend in AnTT, which has a proof: `module_meets_claim`, and
`module_meets_claim_checked` for optimized programs, say that a module that `module_of` gives keeps what is proved of
the program's MIR. `codegen` proves that `compile` gives those bytes for some layout. The passes
before it and the verdict still need proofs. `rattle build --target wasm32` needs `--unproved`.

## What is trusted until then

- **Cached builds.** `rattle build` uses `compile_again`. For whole programs, `tests/compare.py` computes
  `backend` with `antt nf` and compares the bytes. `tests/all.sh` also compares the build with the fresh module
  from `compile_with_layout`. These tests cover only the programs they run.
- **`input` and `compiler/cli/rattle/src/build/wasm.rt`**, which pick the passes that run before, and refuse programs.
- **The compiler itself,** as in any `--unproved` build: the front end, and the passes as they were run.
- **What by77er's proof trusts too:** the model of WebAssembly, the runtime that runs the module, and the host
  (`README.md`, "What is trusted"). `portable/channel.mjs` isn't the host that `HostContract` was written beside: a
  read there may wait, and the program's stack is suspended meanwhile.

## The theorem that lets `--unproved` go

```
pub fn compile(source: &Source<'_>, rewrites: Rewrites, pool: &Pool) -> Result<Compiled, Error>
    ensures { IfOk result λ it. SameFile source.now rewrites it.module }
```

The `fresh` flag in `laid_out` separates `compile` and `compile_again`. The contract covers only the fresh path,
which `compile_with_layout` also takes. `compile` writes a stub for a function with an unproved system call.
`compile_again` can reuse earlier work and retry with `all_calls`.

`SameFile` in `codegen/specs/File.antt` gives a layout and a module that `module_of` returns for the rewritten
source. The file is `encoded_as true` of that module. The statics in layout order are the source's statics
followed by the loader's. A repeated static id, a collision with the loader or a key that differs from the
static's own id gives `Error::Static`.

By77er's theorem holds for every layout that `module_of` takes, so `survey.rt` can choose the order of the functions.
The layout also has `choices`, which say for each function which homes it keeps in locals, or that it is a stub. They are hints too:
`compiled_with` checks the homes, and a stub only overflows. So nothing has to be proved about how `bodies/choices.rt`
and `bodies/uses.rt` pick, and they can change without a change in `backend`.

The theorem doesn't say which functions are stubs, and never did: every claim allows an overflow at any call. With `choices`, even
a function that `backend` can compile may be one. That a program which reaches a stub is refused is up to `reachable_stubs` in `lib.rt` and to `build/wasm.rt`, which only tests cover.
From this, `module_meets_claim` (or `module_meets_claim_checked`, with what `optimize_mir` ensures as `ArePassed`)
gives the claim for the module, and a verdict can write one.

## In this order

Each step needs only those before it. In steps 1 to 9, "same" means that for all arguments the Rattle function gives
what the AnTT function gives, or `None` where that gives `none`. Step 4 proves agreement on success only, since
`layout` can give up on a type that the AnTT backend can still lay out.

- [ ] 0. **`codegen` never panics, and ends.** The first is done: the crate is `#![never_panics]`, as `arm64_macos` is,
      and all its goals are proved. So `write_executable` in `build/whole.rt`, which is `#[never_panics]` and calls this
      crate through `build/wasm.rt`, promises what it did before, and says nothing about what a module does. Left: the
      `#[partial]` where the proof needs a value.
- [x] 1. `syntax.rt`, `leb.rt`, `encoder.rt`: the same bytes for the same module. They need nothing else. What this
      says, what it asks of later steps, and what it can't say of library modules is under "What the encoder's proof
      says, and leaves".
- [x] 2. `helpers.rt`: the same three functions, for any numbers that the module gives its names.
- [x] 3. `mini/words.rt`, `mini/terms.rt`, `mini/arithmetic.rt`: the same words, on numbers below their bounds.
- [x] 4. `mini/program.rt`, `mini/operands.rt`, `mini/objects.rt`, `mini/scalars.rt`, `mini/simple.rt`: the same
      commands. When `Inside::simple` gives a command, it agrees with `RattleMini.Simple.simple` for any placement of the
      noted items. It keeps their numbers and checks that all addresses are noted and all spread sizes fit. A failed
      layout gives `None`. Which statements compile is still covered by tests.
- [x] 5. `mini/frames.rt`, `mini/calls.rt`, `calls.rt`: the same frames and call numbers, where they give any. A type
      without a layout that is known here gives `None`, and so does a sum past 2^64.
- [x] 6. `selecting.rt`, `words.rt`: the same instructions for a word and for a command.
- [x] 7. `bodies.rt`, `bodies/functions.rt` and the rest of `bodies/`: the same function, for the homes that `Choice` says.
      `None` stands for a stub and promises nothing. Which functions compile is still covered by tests.
      `bodies/uses.rt` and `bodies/choices.rt` pick the homes, and need nothing but step 0.
- [x] 8. `mini/data.rt`, `loading.rt`, `table.rt`, `survey.rt`, `program.rt`: the same data and the same module.
      The data of statics, tables and thread locals is proved, including the loader's statics. For each datum
      that codegen gives, the alignment, size and bytes agree at every placement of the items it names.
      The loader's arrays have their types inside, and ours name them by a term: other syntax, but the same data.
      For a fresh program, `survey` numbers the items and `module_of` proves that the bytes agree for that layout.
- [x] 9. `resume.rt`, `sinking.rt`, `checks.rt`: the same MIR.
- [x] 10. `lib.rt`: the theorem above. `goals/wasm32/src/file.rt` drops the error and proves `IsModuleOf` using
      `AreIndices` for the crates that the source lists. `goals/wasm32/specs/Claim.antt` proves that the claim follows.
      What that leaves to trust is under "What the claim says of a file".
- [ ] 11. `input` and `build/wasm.rt`: that what is pruned and optimized before stands for the program (`ArePassed`).
      `units` in `input/src/lib.rt` ensures it. `input/src/again.rt` has to give what `pruning` gives.
- [ ] 12. `verdict --target wasm32`, which writes a module only with the theorem. Then `--unproved` isn't needed.

What `mini` is the same as has a proof only about x86-64's use of it. That is no matter: only equality is asked here.

The contracts of steps 2 to 10 name AnTT's functions in the crate `wasm_theory` (`theory/`). It has `backend` and its
proof, what they use of `compiler`, `RattleMini` and `RattleMiniProof`, and the runtime's routines as data.
`theory/share.sh` writes these modules from the libraries' files, and changes only the names of modules. Bazel runs it; for other tools, run it by hand first. `codegen/proofs/Shared.antt`
shows that these definitions and the encoder's contracts meet.

## What the claim says of a file

`IsModuleOf` in `goals/wasm32/specs/Module.antt` says what a file of `codegen` is. `Claim.antt` there proves what follows:

| Rewrites | The claim is verified of | Theorem of by77er's |
|---|---|---|
| none | the crates that the source lists | `module_meets_claim` |
| none | crates that the passes made those of (`ArePassed`) | `module_meets_claim_optimized` |
| `Sinking` | crates that the passes made those of (`ArePassed`) | `module_meets_claim_sunk` |
| `SinkingAndChecks`, for `-O3` | the same | `module_meets_claim_checked` |

Each is about `made`, a module as a syntax tree, and the file is `encoded_as true made`. Rattle's proof tools check
by77er's proofs again, as the specs of `wasm_theory`. What stays trusted is in the README under "What is trusted":

- **The host keeps `HostContract`.** It is a premise. Nothing proves it of a host in `portable/`.
- **The engine, the model and the encoding.** That an engine that reads the file runs `made` as `Wasm.Interpreter` says.
- **The definitions that the statement names:** `WasmKeeps`, `WasmKeepsSoFar` and `HostContract`, and what they stand on.
  They are by77er's, and nothing checks that they say what a reader takes them to say.

These are premises that a build has to prove, and nothing does yet:

- **`IsVerified`** of the crates, for x86-64, the source's limits and Linux's table of calls.
- **`Lists`**: the source has all items of those crates, in their order.
- **`ArePassed`**, for all rows but the first. That is step 11.
- **`IsModuleOf`** of the file: steps 4 to 10.

The claim is the one for no arguments and no environment. That a run ends isn't promised. Of a run that runs out of fuel,
the first row only says that MIR may have run so far. The other two say that what it did so far keeps the claim too.

## Where the algorithm differs, though the result should not

These need a lemma of their own, not just an induction along both functions.

| Rattle | AnTT | Why the same |
|---|---|---|
| `checks.rt` keeps facts as a set, and what a body changes as a set | lists, looked through for each fact | Only membership is ever asked |
| `sinking.rt` goes on after a window | starts over without it | If the rest fails, both fail |
| `mini/data/scalars.rt` `scalar_bytes`, `restricted` | `by_semantics` encodes a value by the semantics | One case for each scalar type |
| `survey.rt` compiles a function once, with the numbers of functions, addresses and types left open, and `encoder.rt` `close` fills them in | `function_code` takes the places | The places are used only as numbers in the code (`number_code`, `call`), and every item that code names has one |
| `lib.rt` `compile_again` takes what an earlier build made of an item | makes all of them | The cached path compares the sources that `sources.rt` lists byte by byte. The proof uses the fresh path |
| `encoder.rt` `code` has a stack | recurs | The same steps in the same order |
| `table.rt` makes a type's steps of `mix` into one | goes through them all | Each step is `so_far * a + b` modulo a number. It only picks a layout |
| All of `codegen` adds and multiplies with `saturating_…` | natural numbers | A module's sizes are far below 2^64, and `module_of` refuses 2^31 |
| `program.rt` `pieces_of` goes from the first byte to the last | from the last to the first | Both split at just the runs of 16 or more zeros between two other bytes, and leave out those at both ends |
| `encoder.rt`, `words.rt`, `bodies.rt` append to one buffer | append lists | `◌++◌` is associative |

## What the encoder's proof says, and leaves

`Encoded::of` gives code with holes: for all addresses and numbers that the module may choose, the bytes with the holes
filled are those of `Wasm.Encoder` for the same instructions. `close` appends just those bytes, for the module's own
choice, after their length. `nested` in `codegen/proofs/Flat.antt` then says that they are the bytes of the nested code
that AnTT's encoder takes, if both have the same tokens. `codegen/proofs/Joining.antt` says the same of what `syntax.rt`
puts around code.

`encoded_as_importing` gives the whole file: for every AnTT module `it` that is the same as `m`, if the file has less
than 2^32 bytes, it is `encoded_as true it`. "The same" is `IsModule` in `codegen/specs/Whole.antt`. `gives` and
`all_given` in `codegen/proofs/Gives.antt` show that what `Encoded::of` ensures is what `IsModule` asks of each
function. `meets` in `codegen/proofs/Example.antt` is a small module that has all of it, with a hole of each kind, and
`file` there computes its bytes.

Each contract has premises, and whoever calls it owes them:

- **Nothing is missing.** `place_in` and `index_at` in `codegen/specs/Encoded.antt` give 0 for a name with no place and
  a type with no number, as the code does. The bytes are then equal, and wrong in both. `HasAllNumbers` there says that
  nothing is missing: each item of a hole is one of the piece's names, each name has a place, and each of the code's
  types is in the module's list. No contract of `encoder.rt` asks for it, since none needs it to be equal.
  Step 8 proves the first two for every piece of a fresh program. Nobody owes the third: `have_numbers` in
  `codegen/proofs/Functions.antt` proves it of every list that `Types::of` gives.
- **The module is the same** (`IsModule`). Step 8 proves that the imports, the table, the pages and the data are those of
  the module that `module_of` gives, that no global is there, and that each piece's code is what `Encoded::of` gave for
  a function with the same types, locals and tokens.
- **The file has less than 2^32 bytes.** `program.rt` checks the length of what `encoded_as_importing` gives and
  refuses the module if it isn't below 2^32. From it follow the bounds on the number of types, on the table and on the
  size of each section.
- **Data begins below 2^32** (`DataFit`). Step 8 uses the bound of 2^31 on the data in `module_of`.
- **Constants and sizes.** `fits` checks that each `i32` constant is below 2^32 (`Fits`) and that each function's
  code names fewer than 2^32 types (`TypesFit`).
- **Sums that stop.** `names_in` adds a place to the image's start, and to the first own function's number, and stops
  at 2^64 - 1, as the code does. AnTT's encoder adds natural numbers. Step 8 shows that no sum reaches that.

**A library module has no counterpart in AnTT**, whose encoder writes programs only. So `encoded_library` can't be
shown to be the same as anything. Its contract has the premises above about holes, data and the file's length, which
`library.rt` owes, and says what can be said without a counterpart: the file begins as every module does, with the list
of types that `distinct` gives; it ends with the code section and the data section, which are the same as in a program;
and between them are only whole sections, with ascending numbers from 2 to 9. **It doesn't say what those hold**: the
imports, the functions' types, the table, the memory, the global `frame`, the exports and the table's elements. Of
those, only tests say something, and they are `tests/library.mjs`, which someone has to run: neither `tests/all.sh` nor
the repository's CI does. It has Node make an instance of each module, and looks at:

- the import (`rattle.panic`, and no other), the names of the exports in two of its crates, that the memory can't grow,
  and in one crate how many pages it has;
- the types, the numbers behind the exports and the table by what they do: calls give the answers that the same
  functions give in a program, also through pointers;
- the address in `frame` by reading and writing there.

`tests/unproved/wasm32.sh` builds library modules too, but only compares them with each other.

## What the proofs of words and selects say, and leave

A contract of `mini` holds for every `Meaning` of the handles of types, and says what AnTT's `Word` a result stands for
(`word_of` in `codegen/specs/Held.antt`). A contract about code holds for every `Names`, and says that the list has the
tokens of AnTT's nested code (`IsCode` in `codegen/specs/Same.antt`).

- **A division by an address** traps if the address is 0. AnTT sees the number itself, and `codegen` doesn't know it yet.
  Where selects would depend on it, `select_code` gives up, and `compiled_in` compiles the function again with no home in
  a local: then no arm sets one, so there are no such selects. That costs speed, but makes no stub.
- **A system call without a proof** (`UNPROVED_CALLS` in `calls.rt`) has no number in AnTT, so `function_code` gives `None`
  for a function that makes one. `survey.rt` leaves it a stub on the fresh path. Only a cached build retries with
  `all_calls`.
- **A function numbers only the items that its own code names**, while AnTT's `Places` are the whole program's. So
  `Stands` speaks of numbered items, and each word and command has to name only those.
- **`selecting.rt` is proved in two steps**: it computes what `codegen/specs/Selecting.antt` says of lists, and
  `codegen/proofs/Selects.antt` proves that this is what `WasmBackend.Selecting` says of the code that they stand for.

- **`words.rt` walks a word and a command with a list of what is left to do**, where AnTT calls itself. `run` in
  `codegen/specs/Walk.antt` says which code such a list writes, and each step of a loop keeps that. An `if`'s first arm
  is written first and moved behind the second, and the proof says that this gives the same `if`.
- **If one gives no code, so does the other** (`SameCode` in `codegen/specs/Pushed.antt`): the contracts hold in both
  directions.
- **What asks for a type says less.** `scalar`, `as_elements`, `as_integer`, `as_int`, `get` and `set` in `mini` ensure
  that what they give is what AnTT gives, for every `Meaning` of the program's types. Where they give `None`, they ensure
  nothing, since `try_view` can fail for a handle from another table. For example, to skip a constant write, step 4
  first requires a view and then uses `integer_of` to show that the destination holds no number.

## What the proof of a fresh file discharges

The parts are proved one by one, and a contract may ask for something that only a later part can show. None of these may
stay as a condition for users: the theorem in step 10 has none of them.

| Premise | Who asks | Who has to show it | Why a real program meets it |
|---|---|---|---|
| An item that the function has numbered has the address that AnTT's `Places` give it, modulo 2^64 (`Stands`) | `word_code`, and all that writes words | step 8 | It is about this function's items only. The image and all places end below 2^31, so nothing wraps. |
| A word and a command name only items that the function has noted (`WordNoted`, `CommandNoted`) | the same | step 4 | Only `item_address` makes an `AddressOf`, and it notes the item before. A number stays until `take_noted`, which `compiled_in` and `function_code` call before a body is compiled, and `survey` after. |
| The thread pointer is 0 (`Stands`) | the same | step 8 | `module_of` gives 0 to every function's frame. |
| A frame has the homes that AnTT's has (`Stands`) | the same | step 7 | It is about one function, and both take the homes of the same choice. |
| The helpers have the numbers 6, 7 and 8, as in AnTT (`Stands`) | the same | step 8, for programs | It is about these three. `IN_A_PROGRAM` gives each its own number. |
| No sum reaches 2^64 | `padded`, `round_up`, `storage_at`, `spare_place`, `spill_place` | step 5, for the plan of a frame | It is about the sizes in one frame, and a type has at most 2^63 - 1 bytes. Two locals of that size go past it, but both backends refuse a frame of 2^30 bytes or more (`plan_with` in `RattleMini.Control`), and a sum that stops is far above that. Step 5 shows that the two then agree, so the premise stays inside `plan_for`. |
| A local's number is below 2^32 | `spare_depth`, `incoming`, `spare_place` | step 5 | It counts the words that one function passes, and its text is far shorter. |
| The first local that a command may use, and the two after it, have numbers below 2^64 | `command_code`, `copy_code` | step 7 | It counts one function's locals. |
| The bytes that a `Spread` fills are fewer than 2^64 (`SpreadsFit`) | `command_code` | step 4 | It is about one command. Only `fill_array` makes one, for an array that has a layout, and a layout bounds the size. |
| The host's functions have the numbers 0 to 5, as in AnTT | `stops` | step 8, for programs | It is about these six. `IN_A_PROGRAM` gives each its own number. |
| The keys and answers of a type's tags fit in a word (`RunsFit`) | `look_up` | step 4, for what `runs` gives | It is about one enum. A tag is a number of at most 8 bytes and a type has at most 65,536 parts, so no answer comes near 2^64. AnTT refuses the others. |
| Holes that name something, constants below 2^32, a file below 2^32 bytes, sums that stop | the encoder | see "What the encoder's proof says, and leaves" | Each is about one function's own names, holes and types, or about the one file. `meets` in `codegen/proofs/Example.antt` has them all. |

The contracts also hold for every `Meaning` of the handles of types. One fits every table that `layout` makes, for a
program whose target is `x86_64`, and that is the target that by77er's theorem asks for.

A premise that no real program meets would make a contract empty, and no later step would notice before step 8. So
`codegen/proofs/Standing.antt` builds `Stands` for a program in which another function has an item that
this one doesn't name, and takes from `word_code`'s contract the code of a word with an address.

A library build leaves out the helpers that it doesn't call, and gives the others new numbers. AnTT's theorem isn't about
libraries, so the last theorem may leave them out, if it says so.

## Each function, and what it has to equal

`tests/proof_list.py` checks that each function of `codegen` is here. A name with nothing after it is that of the
AnTT function too. Tick a file when all in it that equal something are proved. Of the three in `encoder.rt` that equal
nothing, `encoded_library` has the contract above, and `own_calls` and `calls_by_table` have none.
The functions of `bodies/choices.rt` and `bodies/uses.rt` were written after the AnTT functions given here, but
needn't give the same.

- [x] **`bodies.rt`**
  - as in `WasmBackend.Bodies`: `words`, `host_types`, `stops`, `trap_host`, `function_type`, `fits_two_words`, `first_half`, `second_half`, `part_width`, `part_of`, `spill_place`, `spare_place`, `to_float`, `from_float`, `float_whole`, `just_below_half`, `float_steps`, `float_unary_op`, `float_operation`, `float_change`, `sign_of`, `whole_code`, `int_to_float`, `float_to_int`, `cast_code`, `call_modulus`, `comparison`, `reads_home`, `store_flag`, `passed_code`, `keep`, `place_code`, `keep_words`
  - as in `WasmBackend.Words`: `word_code`, `command_code`
  - otherwise: `takes` (the types in `host_types`); `none` (the empty `Code`); `float_arithmetic` (cases of `float_code`); `float_comparison` (cases of `float_code`); `bounded` (at_most and at_least; `float_to_int` has the six ends in it, and to_int32); `flush_for_around` (the flush around a host call); `frame` (a record of `WasmBackend.Words`); `command_around` (the second way of `simply`); `checked` (a command whose items are all noted); `read_noted` (`read_word`, with its items noted)
  - proved: all; `spill_place` and `spare_place` where no sum reaches 2^64, and `stops` if the host's function has AnTT's number
- [x] **`bodies/entering.rt`**
  - as in `WasmBackend.Bodies`: `widest_part`, `receive_parts`, `receive_copy`, `receive_argument`, `prologue`, `begin_storage`, `return_code`
  - proved: all
- [x] **`bodies/passing.rt`**
  - as in `WasmBackend.Bodies`: `halves_of`, `argument_word`, `words_to_pass`, `is_passed`, `passed_homes`, `other_words`, `call_target`, `function_call`, `keep_pair`, `kept_call`
  - otherwise: `passed_to` (a store of `passed_code`); `spilled` (the words past the sixth in `function_call`); `spared` (the fifth and the sixth there); `padded_passed` (the first four, with zeros after them); `padded_words` (the same, as words); `all_passed` (`passed_code` of each); `spilled_words` (the first part of `other_words`); `spared_words` (its second part); `past_six` (all but the first six); `next_two` (the fifth and the sixth); `check_words` (words whose items are all noted); `word_to_pass` (one of `words_to_pass`); `has_room_for` (the room that a call checks); `calling` (what both ways to make a call need); `words_code` (`word_code` of each); `direct_call` (`kept_call`, for a choice of homes); `call_code` (the call in `run_statement`)
  - proved: all but `direct_call`, which only the choice of homes uses
- [x] **`bodies/running.rt`**
  - as in `WasmBackend.Bodies`: `compared_in`, `is_access`, `placed_code`, `simply`, `direct_code`, `run_statement`, `run_body`
  - otherwise: `pair_code` (`run_pair`); `is_late` (`late_method`); `command_of` (the command of `simple`, if a statement has one); `compared` (the first half of `run_pair`); `run_to_nested` (`run_body` up to a statement with others in it); `enter` (the start of such a statement); `next_arm` (an arm of `run_arms`); `leave` (the end of a body); `join` (the end of an `if`); `holds_others` (the statements with others in them); `begin_arms` (the arms of `run_statement`'s `if`)
  - proved: all but `direct_code`, which only the choice of homes uses
- [x] **`bodies/special.rt`**
  - as in `WasmBackend.Bodies`: `nan_constant`, `float_type`, `number_form`, `call_word`, `keep_mem`, `keep_in`, `passed_word`, `operand_pushed`, `float_pushed`, `keep_float`, `atomic_type`, `fetch_with`, `atomic`
  - otherwise: `hosted` (the host's calls in `special`); `scalar_of` (a type's scalar); `read_as_word` (an operand with its `as_word`); `casting` (the casts of `floating`); `floating` (what `float_code` and `special` both need); `is_float` (whether `float_type` gives one); `is_beyond_commands` (where `simple` has no command); `call_words` (`call_word` of each); `host_words` (the arguments of `host_call`); `hosted_code` (`host_call`, and the system call of `special`); `floating_around` (cases of `special`, with `number_cast`); `form_pushed` (cases of `number_cast_in`); `keep_form` (`cast_keep`); `floating_in` (`float_code`, with `number_cast_in`); `assign_code` (an assignment in `run_statement`); `intrinsic_code` (`atomic_code` and `special`)
  - proved: all
- [ ] **`bodies/choices.rt`**
  - as in `WasmBackend.Bodies`: `is_f64`, `code_locals`, `home_slots`, `number_apart`, `is_cold`, `depth_body`, `is_direct`, `kept_among`, `chosen_among`, `promoted_for`, `has_code_with`, `chosen_homes`, `all_direct`, `best_homes`, `keeps_address`, `with_address`, `keep_used`, `hottest`
  - as in `WasmBackend.Checks`: `inside`
  - otherwise: `push_inner` (the arms of a statement in `code_locals`); `new` (a constructor); `of` (`inside`); `add` (`with_address`); `has` (`kept_among`); `is_system_call` (a case of `is_cold`); `is_costly` (a case of `chosen_among`); `part_locals` (`code_locals`)
- [x] **`bodies/functions.rt`**
  - as in `WasmBackend.Bodies`: `entry_words`, `numbered_from`, `stub`, `compiled_with`, `compiled_in`, `function_code`
  - as in `RattleMini.Control`: `compiled`, `or_stub`
  - otherwise: `function_code_with` (`function_code`, also for a library and for calls without a proof)
  - proved: all, with `all_calls` off for a fresh program
- [ ] **`bodies/uses.rt`**
  - as in `WasmBackend.Bodies`: `local_uses`, `operand_uses`, `rvalue_uses`, `statement_uses`, `body_uses`, `parameter_uses`, `float_depths`, `kept_parts`
  - as in `RattleMini.Code`: `merged`
  - otherwise: `simple_command` (a step of `command`); `word` (`word_uses`); `range` (`range_uses`); `side` (`side_uses`); `command` (`command_uses`); `half` (`half_uses`); `home` (`home_uses`); `is_apart` (`apart` in `number_apart`)
- [x] **`calls.rt`**
  - as in `WasmBackend.Bodies`: `call_number`
  - proved: `call_number`, without `all_calls`: where it gives a number, AnTT gives that one
- [x] **`checks.rt`**
  - as in `WasmBackend.Checks`: `ignores`, `kill`, `keep`, `compare_of`, `by_order`, `is_bounded`, `decide_on`, `less_if`, `learned_on`, `inside`, `known`, `written`, `assigned`, `check_body`, `check_function`
  - otherwise: `check_to_nested` (`check_body` up to a statement with others in it); `next_arm` (`check_statement` of a `Switch`); `resume_after` (the rest of `check_body`); `unreached` (`check_body` with nothing known); `is_in` (whether a set has a local); `is_clear_of` (`ignores`, for a set of locals); `has` (`any` of the test for one fact); `is_word` (a case of `decide_on`); `learn` (`◌∷◌`, without a copy); `changed_in` (`frees`, for all facts at once); `is_plain` (`plain`); `with_body` (`checked_with`, `sunk_with`)
- [x] **`encoder.rt`**
  - as in `Wasm.Encoder`: `ty_code`, `tys`, `function_type`, `unary_code`, `binary_code`, `compare_code`, `base`, `load_code`, `store_code`, `float_unary_code`, `float_binary_code`, `float_compare_code`, `float_base`, `conversion`, `constant`, `type_index`, `runs_of`, `block_type`, `code`, `instr`, `vector`, `section`
  - otherwise: `by_sign` (`is_signed`, added); `add` (`distinct` and `is_among`, a type at a time); `with_number` (cases of `instr`); `of` (`function_body`, before its numbers are known); `type_number` (`code_names`, for one function); `hole` (`instr`, for a number that isn't known yet); `place_of` (the number that `instr` has); `close` (the rest of `function_body`); `closed` (`function_body`, for some functions); `decimal` (a number's digits, in the export section); `name` (as in the import and export sections); `data_entry` (the data section in `encoded_as`); `encoded_as_importing` (`encoded_as true`); `first_section` (the first section of `encoded_as`); `code_and_data` (the last two sections of `encoded_as`); `own_calls` (none: only a library module uses it); `calls_by_table` (none: only a library module uses it); `encoded_library` (none: only a library module uses it)
- [x] **`helpers.rt`**
  - as in `WasmBackend.Helpers`: `get`, `put`, `k`, `op`, `division_round`, `division_choice`, `compare_round`, `compare_next`, `compare_answer`, `multiply_high_helper`, `long_division_helper`, `compare_bytes_helper`, `helpers`
  - as in `Wasm.Syntax`: `compare`
  - otherwise: `helper` (the record of a function); `multiply_high_body` (`multiply_high_helper`)
- [x] **`leb.rt`**
  - as in `Wasm.Leb`: `unsigned_leb`, `signed_leb`, `u32`, `s32`, `s33`, `s64`
  - otherwise: `power` (`2 ^ n`)
- [x] **`lib.rt`**
  - otherwise: `rewritten` (`resumed`, which a coroutine's term applies, and then `swept`); `swept` (`sink_function` (Sinking), then `check_function` (Checks)); `starts_thread` (none: it only refuses); `builds_tables` (none: it only refuses); `has_all_tables` (none: it only refuses); `crate_statics` (the source's statics in order); `all_statics` (those statics followed by the loader's); `functions_of` (the first function for each id); `compile` (`SameFile`); `compile_with_layout` (the fresh path with a listing); `compile_again` (none: a cached build); `new` (a constructor); `laid_out` (`SameFile` for a fresh program); `answer` (none: it only refuses); `next_number` (none: a number for a new item); `number_at` (none: the number of a table's entry); `compile_library` (none: the way in to `library.rt`); `system_calls` (none: only a library module is refused for them)
- [ ] **`library.rt`**
  - otherwise: `check_slices` (none: only a library module uses it, and no proof of a program needs it); `compare` (the same); `element_size` (the same); `end` (the same); `float_type` (the same); `function_made` (the same); `functions` (the same); `give` (the same); `host_function` (the same); `int` (the same); `int_size` (the same); `is_not_empty` (the same); `map_code` (the same); `mode_of` (the same); `module_of` (the same); `number_passing` (the same); `op` (the same); `order_callees` (the same); `outside_of` (the same); `pages_for` (the same); `panics` (the same); `parameter` (the same); `passing` (the same); `reason_of` (the same); `refused` (the same); `signature_of` (the same); `store` (the same); `term_of` (the same); `types` (the same); `word` (the same); `wrapper` (the same)
- [ ] **`listing.rt`**
  - as in `RattleMini.Survey`: `int_name`, `format_name`, `scalar_text`, `arguments_text`, `callee_text`
  - otherwise: `type_texts` (`type_text`, for all types); `text_of` (`type_text`); `thing_text` (`item_text`); `choice_text` (none: only the comparison uses it); `layout_text` (none: only the comparison uses it)
- [x] **`loading.rt`**
  - otherwise: `read_only_array` (`input_statics` in `RattleLinuxInputs.Inputs`); `input_statics` (`input_statics no_inputs`, in the order of `with_inputs`)
- [x] **`mini/arithmetic.rt`**
  - as in `RattleMini.Arithmetic`: `is_long`, `is_word`, `with_sign`, `zero_extended`, `sign_extended`, `extended`, `reversed`, `is_negative`, `equal`, `less`, `negated_if`, `magnitude`, `signs_differ`, `quotient`, `rest`, `is_outside`, `add_overflows`, `sub_overflows`, `largest`, `mul_overflows`, `saturate`, `amount_of`, `moved_left`, `moved_right`, `rotated`, `opposite_amount`, `complement`, `subtracted`, `div_overflows`, `compared`, `binary`, `own_bits`, `zeros_above`, `zeros_below`, `ones`, `reverse`, `unary`, `high_half`, `halves`, `wide`, `funnel`, `saturating_cast`, `bool_not`, `bool_binary`
  - as in `WasmBackend.Words`: `width`
  - as in `Wasm.Floats`: `least`
  - as in `RattleMini.Arithmetic.Terms`: `each`
  - otherwise: `unsigned_of` (`unsigned` of `RattleLanguage.Value`); `power` (`2 ^ n`); `greatest` (`greatest`, by cases of the width); `extended_bits` (`literal ∘ from_bits`)
- [x] **`mini/calls.rt`**
  - as in `RattleMini.Statements.Calls`: `word_in`, `incoming`, `is_word`, `as_word`, `lay`
  - as in `RattleMini.Control`: `has_key`, `is_one_of`, `bits_of`
  - otherwise: `word_way` (`as_word`, or that it goes by its address); `lay_constant` (a constant in `lay`)
  - proved: all; `incoming`, for a number below 2^32
- [x] **`mini/data.rt`**
  - as in `RattleMini.Data`: `chunks_of`, `static_datum`
  - otherwise: `is_same` (`if_same`)
  - otherwise: `repeatable` (a discarded element of a repeat needs no places)
  - otherwise: `begin` (`chunks_of`, up to the first constant inside)
  - otherwise: `aggregate` (the aggregate case of `chunks_of`)
  - otherwise: `go_on` (`chunks_of`, from one constant inside to the next)
  - otherwise: `next_element` (`elements_of`, up to the next element)
  - otherwise: `byte_array` (`elements_of` for bytes, joined into one literal)
  - otherwise: `initializer` (`chunks_of`, allowing that join)
- [x] **`mini/data/chunks.rt`**
  - as in `RattleMini.Chunks`: `size_of`, `is_zero`, `repeated`, `sorted`, `lay`
  - as in `RattleMini.Data`: `digits`, `word`
  - otherwise: `exact_total` (`total` where it fits)
  - otherwise: `same_zeros` (`all is_zero`)
  - otherwise: `insert_piece` (`insert` with the list reversed)
- [x] **`mini/data/fields.rt`**
  - as in `RattleMini.Data`: `tag_pieces`
  - otherwise: `begin_fields` (`fields_of` with the tag and padding, up to the first field)
  - otherwise: `next_field` (the same, up to the next field)
- [x] **`mini/data/references.rt`**
  - as in `RattleMini.Data`: `points`
  - otherwise: `lookup_all` (`traverse` of `lookup`)
  - otherwise: `reference` (the pointer cases of `chunks_of`)
- [x] **`mini/data/scalars.rt`**
  - as in `RattleMini.Data`: `scalar_chunks`
  - otherwise: `is_over` (`n < 2 ^ (8 * size)`, negated)
  - otherwise: `canonical_nan` (`some_nan format 0`)
  - otherwise: `size_of_float` (`float_size`)
  - otherwise: `scalar_bytes` (`by_semantics` of a scalar)
  - otherwise: `restricted` (`by_semantics` of a restricted integer wrapper)
- [x] **`mini/data/tables.rt`**
  - as in `RattleMini.Data`: `method_word`, `part_word`, `rows`, `table_datum`
  - otherwise: `closed_environment` (`closed_context`)
  - otherwise: `local_datum` (`local_contents`)
  - otherwise: `type_table` (`table_chunks` of a type)
- [x] **`mini/frames.rt`**
  - as in `RattleMini.Frames`: `spare_depth`, `home`
  - as in `WasmBackend.Bodies`: `padded`
  - as in `RattleMini.Control`: `round_up`, `storage_at`, `most`, `homes_from`, `body_needs`, `plan_for`
  - otherwise: `size_of` (`size_for`); `alignment_of` (the alignment of `extent`); `padded_size` (`padded`, if it can be counted); `storage_end` (the depth of `storage_at`, if it can be counted); `whole_size` (the size in `plan_with`); `local_types` (the types in `plan_for`); `call_needs` (a call in `needs`); `statement_needs` (`needs` of a statement, without the bodies in it)
  - proved: all; `spare_depth`, `padded`, `round_up`, `storage_at`, `most` where no sum reaches 2^64.
- [x] **`mini/objects.rt`**
  - as in `RattleMini.Objects`: `plus`, `times`, `width_for`, `load_integer`, `store_integer`, `minus`, `look_up`, `as_integer`, `get`, `set`, `field`, `advance`, `element`, `add_entry`, `runs`, `get_variant`, `write_tag`, `set_tag`
  - otherwise: `bits_type` (`bits_type` of `RattleLanguage`); `move_object` (`move`); `integer_of` (`as_integer` on a known view); `read_variant` (`read_tag` followed by `look_up`); `all` (the sequence of commands in `write_fields`)
- [ ] **`mini/operands.rt`**
  - otherwise: `is_among` (`any` with `is_local` in `RattleMini.Operands`)
  - as in `RattleMini.Operands`: `word_at`, `code_behind`, `constant_number`, `item_address`, `local`, `source`, `type_of`, `read`, `read_word`, `write`, `place`, `table`, `known_callee`, `callee_pointer`, `callee_code`
  - otherwise: `constant_of` (`constant_number`); `nan_bits` (`nan_bits` of `RattleLanguage.Floats`); `method_of` (`method_of` of `RattleLanguage.Types`); `concrete` (`concrete` of `RattleDenotation.Context`); `read_known` (`read_known` of `RattleDenotation.Expressions`)
  - proved: all used for simple statements. `code_behind` and `callee_code` remain for calls.
- [ ] **`mini/program.rt`**
  - as in `RattleMini.Index`: `find`
  - as in `RattleMini.Data`: `as_elements`
  - as in `RattleMini.Objects`: `size`, `alignment`
  - as in `RattleMini.Layouts`: `find_field`
  - otherwise: `new` (a constructor); `note` (none: it numbers the items that a function names); `take_noted` (none: the same); `scalar` (the pattern `scalar ty`); `layout_of` (`layout_of` of `RattleLanguage`); `part_of` (`part_of` there); `argument_of` (`argument_of` there); `arguments_of` (the pattern `instance_of _ arguments`); `environment_of` (`Context` of a function's terms); `impl_of` (`impl_of` of `RattleLanguage.Types`); `concrete` (`concrete` of `RattleDenotation.Context`)
  - otherwise: `instance_shape` (the shape of an instance)
  - proved: `find`, `note`, and, on success, `scalar`, `as_elements`, `layout_of`, `part_of`, `size`, `alignment`, `instance_shape`, `find_field`, `argument_of`, `impl_of` and `concrete`
- [x] **`mini/scalars.rt`**
  - as in `RattleMini.Statements.Scalars`: `by_sign`, `without_sign`, `negated`, `absolute`, `apply_unary`, `apply_binary`, `as_int`, `resized`, `on_words`, `funneled`, `computed_intrinsic`, `computed`
  - as in `RattleMini.Statements.Vectors`: `as_bits`, `lane_of`, `top_bit`, `lane_number`, `convert`, `vector`
  - otherwise: `sign_bit` (`2 ^ (width - 1)`); `reader_type` (`Reader.type`); `reader_number` (`Reader.number`)
- [x] **`mini/simple.rt`**
  - as in `RattleMini.Simple`: `run_bulk`, `set_word`, `sized_place`, `run_intrinsic`, `evaluate`, `simple`
  - as in `RattleMini.Objects`: `build`, `fill_array`
  - otherwise: `as_const` (the pattern `a_const n`); `constant_of` (`constant_of` in `RattleDenotation.Constants`); `constant_at` (the indexed entry); `set_number` (`set`)
  - otherwise: `operands_of` (the same list); `as_parts` (operand writers); `write_part` (one step of `write_fields`); `read_numbers` (traverse with `read`); `read_words` (traverse with `read_word`)
  - otherwise: `statement_command` (`simple`); `check_command` (`CommandNoted` and `SpreadsFit`); `check_word` (`WordNoted`)
- [x] **`mini/terms.rt`**
  - as in `RattleMini.Arithmetic.Terms`: `is_zero`, `unless_zero`, `zero_with`, `plus`, `minus`, `times`, `both`, `either`, `differ`, `pick`, `opposite`, `pair`, `sum`, `difference`, `product`, `picked`, `are_equal`, `is_before`, `shifted_left`, `shifted_right`, `by_halves`, `product_is_long`
  - otherwise: `zero` (`number 0`); `all_ones` (the same); `half_of` (a half of `by_halves`); `is_nonzero` (in `product_is_long`)
- [x] **`mini/words.rt`**
  - as in `RattleMini.Words`: `load`, `unary`, `binary`, `choose`
  - as in `RattleMini.Arithmetic.Terms`: `both`
  - as in `RattleMini.Numbers`: `literal`, `of_word`
  - otherwise: `push_parts` (none: the parts, for a loop); `has_parts` (none: the same); `detach` (none: for `drop`); `take` (none: the same); `drop` (none: it frees memory); `byte_count` (`bytes`); `low_word` (a half in `literal`); `high_word` (a half in `literal`)
- [ ] **`names.rt`**
  - otherwise: `vector` (as in `encoder.rt`); `name_section` (none: only `--wasm-names` uses it, after the module)
- [ ] **`nans.rt`**
  - otherwise: `canonical` (none: only a library module with `--wasm-canonical-nans` uses it); `changed` (the same); `makes` (the same); `takes_any` (the same); `with_canonical_nans` (the same)
- [x] **`program.rt`**
  - as in `WasmBackend.Program`: `datum_of`, `laid`, `data_bytes`, `main_is_first`, `pieces_of` (whose steps are those of before), `module_of`, `entry`
  - otherwise: `text` (a message); `fmt` (a message); `describe` (a message); `size_of` (`total`); `fits` (checks `Fits` and `TypesFit`); `function_places` (`numbered_from` starting at zero); `function_table` (`table_of` starting at the first own function); `write_parts` (the bytes of the parts at their places); `set_place` (how `numbered` and `laid` add places); `place_of` (`find`); `mode_of` (the stack's end is a constant there)
- [x] **`resume.rt`**
  - otherwise: `from_label` (`or_abort` of `from_label` in `RattleDenotation.Coroutine`); `abort` (`or_abort none` there); `entries` (as there, without the last arm); `resumed` (as there); `seek` (the search in `from_label`, with a stack); `enter` (its step in `inside`); `enter_arms` (its step in `inside_arms`); `what_is_left` (what `from_label` gives); `held` (the end of `inside` there); `push_all` (`append` there)
  - proved: all of it, and that it ends
- [x] **`selecting.rt`**
  - as in `WasmBackend.Selecting`: `local_type`, `value_in`, `is_divisor`, `never_traps`, `effect`, `effects`, `all_set`, `select_code`, `branch_code`
  - otherwise: `selects` (`select_code`, for one answer to whether an address may be 0); `is_worth_it` (`cost`, up to `most_cost`); `type_of` (`Wasm.Step.ty_of`); `on_one` (cases of `effect`); `on_two` (cases of `effect`)
- [x] **`sinking.rt`**
  - as in `WasmBackend.Sinking`: `operand_ok`, `operands_ok`, `place_ok`, `argument_ok`, `arguments_ok`, `callee_ok`, `rvalue_ok`, `sink_body`, `sink_statement`, `built_in`, `sink_function`
  - otherwise: `head_ok` (what `sink_statement` asks before it goes into a statement); `leaves_alone` (what `window` asks of an assignment); `window_at` (the start of `window`, with `prefixed`); `sink_to_nested` (`sink_body` up to a statement with others in it); `begin_side` (the side in `window`); `after_side` (the rest of `window`); `next_arm` (`sink_statement` of a `Switch`); `go_on` (the rest of `sink_body`); `statement` (the statement that builds the value); `has` (the predicate `dead`)
- [ ] **`sources.rt`**
  - otherwise: `new` (a constructor); `now` (a field); `add` (none: this file only says what a later build can keep); `declaration` (none: the same); `function` (none: the same); `numbers_of` (none: the same); `function_at` (a lookup in the program); `is_full` (none: there are too many items to number); `take` (none: the same); `set_names` (none: the same); `take_declaration` (none: the same); `deepen` (none: the same); `note_shapes` (none: the same); `deep` (none: the same); `shape_stamp` (none: the same); `shapes_stamp` (none: the same); `stamp` (none: the same); `add_terms` (none: the same); `ids_of_function` (none: the same); `ids_of_declaration` (none: the same)
- [x] **`survey.rt`**
  - as in `RattleMini.Survey`: `survey`
  - otherwise: `function_at` (a lookup in the program); `function_of` (`function_code`, with its items by number); `owns` (checks that the handles belong to the program's types); `names_of` (the numbers of the named items); `renumber_parts` (moves each pointer to its number in the combined table); `datum_made` (`datum_of`, likewise); `batch_of` (some of both); `renumber` (none: from one table's numbers to another's); `items_of` (the program's `types` and `impls`); `is_good` (none: whether an earlier build's item will do); `new` (a constructor); `made` (a lookup); `put` (an insertion); `is_full` (none: `survey` then refuses the program); `make` (`function_code` and `datum_of`, on several threads); `reached_from` (none: it only decides what is refused); `is_empty_table` (none: it only refuses); `names_empty_table` (none: it only refuses); `mark` (an insertion in a set); `has` (a lookup)
- [x] **`syntax.rt`**
  - as in `Wasm.Syntax`: `plain`
  - as in `RattleMini.Words`: `then`
  - otherwise: `push_if` (a `W.if`); `push_block_loop` (`W.block` of a `W.loop`)
- [ ] **`table.rt`**
  - proved: the numbering and its meaning for fresh programs. Hashes only guide the choice of layout.
  - as in `RattleMini.Linker.Directory`: `scalar_number`, `hash`
  - otherwise: `and` (`mix`); `then` (two steps of `mix`); `from` (steps of `mix`); `times_plus` (a step of `mix`); `mix_of` (`mix_type`, looked up); `mix_all` (`mix_types`); `add_shape` (`mix_type`, a type at a time); `add_thing` (`hash`); `new` (a constructor); `shapes` (a field); `things` (a field); `shape` (a lookup); `thing` (a lookup); `is_full` (none: there are too many); `take_in` (none: from one table's numbers to another's); `renumbered` (none: the same); `all_renumbered` (none: the same); `arguments_of` (`layout`'s, and nothing for a foreign handle); `known_all` (none: the same); `number` (none: a type for its handle); `number_all` (none: the same); `value_of` (none: a handle for its type); `handle` (none: the same); `handles` (none: the same)
- [x] **`words.rt`**
  - as in `WasmBackend.Words`: `fits_in`, `to_word`, `of_word`, `number_code`, `gives`, `mask`, `unary_code`, `test_code`, `binary_code`, `most_by`, `at_most_code`, `half_kind`, `pieces`, `unless_none`, `misses`, `home_access`, `misses_all`, `apart_all`, `valid`, `inside_homes`, `indexed_below`, `access`, `is_framed`, `framed`, `framed_command`, `low_part`, `low_store`, `float_move`, `fill_code`, `flush_code`, `put_code`, `word_code`, `address_code`, `under_code`, `store_in`, `part_load`, `part_address`, `part_store`, `keeps_side`, `split_copy`, `whole_side`, `command_code`, `fits_side`
  - otherwise: `cut` (none: code is appended here, and joined there); `push_word` (a step of `word_code`); `push_all` (its parts); `one_command` (`command_code` of one with no others in it); `address_of` (`address_for`, left open); `load_word` (cases of `load_code`); `store_word` (cases of `store_code`); `below_code` (`word_code` under a store); `with` (the same record, with other homes); `load_below` (cases of `part_load`); `copy_code` (the copy in `command_code`); `bulk_copy` (the copy in `command_code`); `keep_word` (`store_in`); `needs_temporaries` (`split_copy`); `spread_code` (`doubled`, `copy_on` and `next_part`, in one loop)
