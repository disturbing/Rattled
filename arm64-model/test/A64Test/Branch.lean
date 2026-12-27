-- Copyright 2026 d-rattle contributors
-- SPDX-License-Identifier: Apache-2.0

import A64

namespace A64Test

open A64

private theorem decodeBranch (w : BitVec 32) (link : Bool)
    (opcode : w.toNat / 2 ^ 26 = if link then 37 else 5) :
    decode w = some (if link then .bl (w.toNat % 2 ^ 26) else .b (w.toNat % 2 ^ 26)) := by
  have hi : field w.toNat 31 26 = if link then 37 else 5 := by
    unfold field
    rw [Nat.one_shiftLeft, Nat.and_two_pow_sub_one_eq_mod, Nat.shiftRight_eq_div_pow, opcode]
    cases link <;> decide
  have lo : field w.toNat 25 0 = w.toNat % 2 ^ 26 := by
    unfold field
    rw [Nat.one_shiftLeft, Nat.and_two_pow_sub_one_eq_mod, Nat.shiftRight_zero]
  unfold decode
  dsimp only
  rw [hi, lo]
  cases link <;> rfl

private theorem branchReaches (pc target : Word) (imm : Nat)
    (forward : imm < 2 ^ 25 → pc.toNat + 4 * imm = target.toNat)
    (backward : 2 ^ 25 ≤ imm → target.toNat + 4 * (2 ^ 26 - imm) = pc.toNat) :
    branchTarget pc imm = target := by
  -- In the backward case the contract adds the magnitude to the target.
  -- Convert that equation to words first, then cancel the displacement.
  have addSteps {base dest : Word} {n : Nat} (h : base.toNat + 4 * n = dest.toNat) :
      base + BitVec.ofNat 64 n * BitVec.ofNat 64 4 = dest := by
    rw [Nat.mul_comm] at h
    simpa only [BitVec.ofNat_add, BitVec.ofNat_mul, BitVec.ofNat_toNat, BitVec.setWidth_eq] using
      congrArg (BitVec.ofNat 64) h
  simp only [branchTarget, Nat.one_shiftLeft]
  split
  next h => exact addSteps (forward h)
  next h =>
    rw [BitVec.neg_mul, BitVec.add_neg_eq_sub, ← addSteps (backward (Nat.le_of_not_lt h)),
      BitVec.add_sub_cancel]

/-- The four clauses of the Rattle `branch` contract when it returns `Some w`.
The offsets in these equations are natural numbers. Only the machine
computes with words. Alignment is part of the contract, though neither
`decode` nor `exec` checks it. -/
theorem branchContract (s : State) (target : Word) (w : BitVec 32) (link : Bool)
    (_aligned : s.pc.toNat % 4 = 0 ∧ target.toNat % 4 = 0)
    (opcode : w.toNat / 2 ^ 26 = if link then 37 else 5)
    (forward : w.toNat % 2 ^ 26 < 2 ^ 25 → s.pc.toNat + 4 * (w.toNat % 2 ^ 26) = target.toNat)
    (backward : 2 ^ 25 ≤ w.toNat % 2 ^ 26 →
      target.toNat + 4 * (2 ^ 26 - w.toNat % 2 ^ 26) = s.pc.toNat) :
    let i : Instr := if link then .bl (w.toNat % 2 ^ 26) else .b (w.toNat % 2 ^ 26)
    decode w = some i ∧ (exec s i).pc = target ∧
      readReg (exec s i) 30 = if link then s.pc + 4 else readReg s 30 := by
  have reaches := branchReaches s.pc target _ forward backward
  refine ⟨decodeBranch w link opcode, ?_⟩
  cases link <;> exact ⟨reaches, rfl⟩

end A64Test
