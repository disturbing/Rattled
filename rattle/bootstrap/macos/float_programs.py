#!/usr/bin/env python3
"""Random programs of float code, for the ARM64 backend's float registers, which no theorem covers.

Each function is written twice: as it is, and with the address of every variable taken, which keeps them all in the
frame. The program folds the bits of every result, NaN payloads and signs of zero with them, and fails with the number
of the first function whose two forms differ. It prints each function's result, so that two builds can be compared.

A program depends only on its seed: `float_programs.py SEED` writes it.
"""
import random
import sys

# Payloads of quiet and signalling NaNs, both zeros, infinities, subnormals, and ordinary numbers.
SPECIAL64 = [0x7FF8000000000000, 0xFFF8000000000001, 0x7FF0000000000001, 0x7FFDEADBEEF12345, 0xFFF4000000000000,
             0x8000000000000000, 0x0000000000000000, 0x7FF0000000000000, 0xFFF0000000000000, 0x0000000000000001,
             0x800FFFFFFFFFFFFF, 0x3FF0000000000000, 0xBFF8000000000000, 0x4330000000000001, 0x7FEFFFFFFFFFFFFF,
             0x3FB999999999999A]
SPECIAL32 = [0x7FC00000, 0xFFC00001, 0x7F800001, 0x7FD5A5A5, 0xFFA00000, 0x80000000, 0x00000000, 0x7F800000,
             0xFF800000, 0x00000001, 0x807FFFFF, 0x3F800000, 0xBFC00000, 0x4B000001, 0x7F7FFFFF, 0x3DCCCCCD]
# More of each than the eight registers there are.
WIDE, NARROW = 12, 12


class Function:
    def __init__(self, rng, number, callees):
        self.rng = rng
        self.number = number
        self.callees = callees
        self.loops = 0

    def a(self):
        return f"a{self.rng.randrange(WIDE)}"

    def b(self):
        return f"b{self.rng.randrange(NARROW)}"

    def var(self):
        return self.rng.choice([self.a, self.b])

    def statement(self, depth, indent):
        rng = self.rng
        pad = "    " * indent
        kinds = ["binary"] * 8 + ["unary"] * 3 + ["copy", "convert", "special", "fold", "whole", "fused", "swap"]
        if depth < 3:
            kinds += ["if"] * 3 + ["loop"] * 2
        if self.callees:
            kinds += ["call"] * 3
        kind = rng.choice(kinds)
        of = self.var()
        x = of()
        if kind == "binary":
            return [f"{pad}{x} = {of()} {rng.choice('+-*/')} {of()};"]
        if kind == "unary":
            return [f"{pad}{x} = " + rng.choice([f"-{of()};", f"{of()}.abs();", f"{of()}.sqrt();"])]
        if kind == "copy":
            return [f"{pad}{x} = {of()};"]
        if kind == "swap":
            y = of()
            return [f"{pad}let t{indent} = {x};", f"{pad}{x} = {y};", f"{pad}{y} = t{indent};"]
        if kind == "convert":
            return [f"{pad}{self.a()} = {self.b()} as f64;" if rng.random() < 0.5 else f"{pad}{self.b()} = {self.a()} as f32;"]
        if kind == "special":
            if of == self.a:
                return [f"{pad}{x} = f64::from_bits({rng.choice(SPECIAL64):#x});"]
            return [f"{pad}{x} = f32::from_bits({rng.choice(SPECIAL32):#x});"]
        if kind == "fold":
            return [f"{pad}acc = mix(acc, {x}.to_bits() as u64);"]
        if kind == "whole":
            # To an integer and back, through integer registers.
            return [f"{pad}acc = mix(acc, ({x} as i32) as u64);", f"{pad}{x} = ((acc & 1023) as u32) as {'f64' if of == self.a else 'f32'};"]
        if kind == "fused":
            return [f"{pad}{x} = {of()}.mul_add({of()}, {of()});"]
        if kind == "call":
            name = rng.choice(self.callees)
            return [f"{pad}{x} = {name}_{'wide' if of == self.a else 'narrow'}({self.a()}, {self.b()}, {self.a()}, {self.b()}, "
                    f"{self.a()}, {self.b()}, {self.a()}, {self.b()});"]
        if kind == "if":
            lines = [f"{pad}if {of()} {rng.choice(['<', '<=', '==', '!=', '>', '>='])} {of()} {{"]
            lines += self.block(depth + 1, indent + 1)
            lines += [f"{pad}}} else {{"]
            lines += self.block(depth + 1, indent + 1)
            return lines + [f"{pad}}}"]
        self.loops += 1
        counter = f"i{self.loops}"
        lines = [f"{pad}let mut {counter} = 0u32;", f"{pad}while {counter} < {rng.randrange(1, 5)} {{"]
        lines += self.block(depth + 1, indent + 1)
        return lines + [f"{pad}    {counter} += 1;", f"{pad}}}"]

    def block(self, depth, indent):
        lines = []
        for _ in range(self.rng.randrange(1, 6 if depth else 14)):
            lines += self.statement(depth, indent)
        return lines

    def write(self):
        rng = self.rng
        start = []
        for i in range(WIDE):
            value = f"p{i}" if i < 4 else f"f64::from_bits({rng.choice(SPECIAL64):#x})"
            start.append(f"    let mut a{i}: f64 = {value};")
        for i in range(NARROW):
            value = f"q{i}" if i < 4 else f"f32::from_bits({rng.choice(SPECIAL32):#x})"
            start.append(f"    let mut b{i}: f32 = {value};")
        body = self.block(0, 1)
        end = [f"    acc = mix(acc, a{i}.to_bits());" for i in range(WIDE)]
        end += [f"    acc = mix(acc, b{i}.to_bits() as u64);" for i in range(NARROW)]
        head = ", ".join(f"p{i}: f64, q{i}: f32" for i in range(4))
        out = []
        for form in ("free", "held"):
            held = []
            if form == "held":
                held = [f"    hold_wide(&a{i});" for i in range(WIDE)] + [f"    hold_narrow(&b{i});" for i in range(NARROW)]
            out += ["#[inline(never)]", f"fn {form}_{self.number}({head}) -> u64 {{", "    let mut acc = 0u64;",
                    *start, *held, *body, *end, "    acc", "}", ""]
        # What other functions call, so that values are live across calls.
        for name, ty, pick in (("wide", "f64", "a"), ("narrow", "f32", "b")):
            count = WIDE if pick == "a" else NARROW
            out += ["#[inline(never)]", f"fn f{self.number}_{name}({head}) -> {ty} {{",
                    f"    let x = p0 {rng.choice('+-*/')} p1;", f"    let y = q0 {rng.choice('+-*/')} q1;",
                    f"    let z = p2 {rng.choice('+-*/')} (y as f64);", f"    let w = q2 {rng.choice('+-*/')} q3;",
                    f"    if x < z {{ {'z' if pick == 'a' else 'w'} }} else {{ {'x + p3' if pick == 'a' else 'y + w'} }}", "}", ""]
        return out


def program(seed, functions=12):
    rng = random.Random(seed)
    out = ["// Written by float_programs.py.", "use std::process::ExitCode;", "",
           "fn mix(acc: u64, bits: u64) -> u64 {", "    (acc ^ bits).wrapping_mul(0x100000001b3).rotate_left(17)", "}", "",
           "#[inline(never)]", "fn hold_wide(_at: &f64) {}", "", "#[inline(never)]", "fn hold_narrow(_at: &f32) {}", ""]
    for number in range(functions):
        callees = [f"f{other}" for other in range(max(0, number - 3), number)]
        out += Function(rng, number, callees).write()
    out += ["fn main() -> ExitCode {", "    let mut wrong = 0u8;"]
    for number in range(functions):
        for round_ in range(3):
            args = ", ".join(f"std::hint::black_box(f64::from_bits({rng.choice(SPECIAL64):#x})), "
                             f"std::hint::black_box(f32::from_bits({rng.choice(SPECIAL32):#x}))" for _ in range(4))
            out += ["    {", f"        let free = free_{number}({args});", f"        let held = held_{number}({args});",
                    f'        std::println!("{number} {round_} {{}}", free);',
                    f"        if free != held && wrong == 0 {{ wrong = {number + 1}; }}", "    }"]
    out += ["    ExitCode::from(wrong)", "}", ""]
    return "\n".join(out)


if __name__ == "__main__":
    sys.stdout.write(program(int(sys.argv[1])))
