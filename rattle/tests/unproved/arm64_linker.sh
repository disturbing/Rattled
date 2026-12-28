#!/bin/bash
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Checks that the ARM64 linker writes the same bytes however it was compiled itself. $RATTLE has it at O3, and the last
# argument is the same linker at the dev level. An `as` whose number doesn't fit has no fixed value in a program that isn't
# proved: at O3, `-3 as u32` gave the bits of -1, so each function saved X19 to X24 on top of its caller's FP, and
# the program died at its first return. No ARM64 machine is needed.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
dev_linker=$(realpath -s "${@: -1}")
core=$(realpath -s "$(dirname "$0")/../../library/core/src/lib.rt")
mkdir -p "$1"
cd "$1"

# It has what the linker encodes with a negative number or with half of a wide one: saved registers, locals more
# than 256 bytes below FP, calls and loops that jump back, and constants of 128 bits.
cat > app.rt << 'END_OF_APP'
use core::hint::black_box;

mod calls;

const WIDE: u128 = 0xFEDC_BA98_7654_3210_8123_4567_89AB_CDEF;

#[inline(never)]
fn mix(a: u64, b: u64) -> u64 { a.rotate_left(7) ^ b }

#[inline(never)]
fn busy(n: u64) -> u64 {
    let mut a = n;
    let mut b = n ^ 1;
    let mut c = n ^ 2;
    let mut d = n ^ 3;
    let mut e = n ^ 4;
    let mut f = n ^ 5;
    let mut g = n ^ 6;
    let mut i = 0u64;
    while i < n {
        a = mix(a, b);
        b = mix(b, c);
        c = mix(c, d);
        d = mix(d, e);
        e = mix(e, f);
        f = mix(f, g);
        g = mix(g, a);
        i = i.wrapping_add(1);
    }
    a ^ b ^ c ^ d ^ e ^ f ^ g
}

#[inline(never)]
fn deep(n: u8) -> u8 {
    let mut large = [n; 600];
    let after = black_box(n);
    if let Some(first) = black_box(&mut large).get_mut(599) { *first = after.wrapping_add(1); }
    large.get(599).copied().unwrap_or(0)
}

#[inline(never)]
fn wide(x: u128) -> u8 {
    match x {
        0xFFFF_0000_0000_0000_FFFF_0000_0000_0001 => 1,
        WIDE => 2,
        _ => 3,
    }
}

fn main() -> u8 {
    if black_box(busy(black_box(9))) == 0 { return 1; }
    if deep(black_box(4)) != 5 { return 2; }
    if wide(black_box(WIDE)) != 2 { return 3; }
    calls::main()
}
END_OF_APP

# This module also builds on its own so incremental rounds need no library.
cat > calls.rt << 'END_OF_CALLS'
#[inline(never)]
fn pad(x: u64) -> u64 { x }

#[inline(never)]
fn marked(x: u64) -> u64 { x ^ 0xCAFE }

pub fn main() -> u8 {
    if pad(42) != 42 { return 4; }
    if marked(0xC0DE) != 0x0A20 { return 5; }
    0
}
END_OF_CALLS

names=(--library-crates core)
"$rattle" interface --crate-name core "${names[@]}" --output core.rti --codegen-output core.rtc "$core"
"$rattle" mir --crate-name core "${names[@]}" --output core.mir "$core"
"$rattle" mir --crate-name app "${names[@]}" --interface core.rti --codegen-interface core.rtc --output app.mir app.rt

for target in arm64-macos aarch64-linux; do
    "$rattle" arm64-link --unproved --target $target "${names[@]}" --crate-name app --output app.$target core.mir app.mir
done
"$dev_linker" app app.dev none core.mir app.mir
cmp app.arm64-macos app.dev

# A function keeps its caller's FP and LR at [FP, #0] to [FP, #16], where only `stp x29, x30, [sp, #-16]!` may write.
# This finds each STP, STUR and STR of 64 bits that has FP as its base and reaches into them.
for image in app.arm64-macos app.aarch64-linux app.dev; do
    size=$(($(wc -c < $image) / 4 * 4))
    head -c $size $image | od -An -v -t u4 -w4 | awk -v image=$image '
        int($1 / 32) % 32 != 29 { next }
        int($1 / 4194304) == 676 {
            offset = int($1 / 32768) % 128
            offset = 8 * (offset > 63 ? offset - 128 : offset)
            if (offset == -24 && $1 % 32 == 19) saves++
            if (offset > -16 && offset < 16) bad++
        }
        int($1 / 2097152) == 1984 && int($1 / 1024) % 4 == 0 {
            offset = int($1 / 4096) % 512
            offset = offset > 255 ? offset - 512 : offset
            if (offset > -8 && offset < 16) bad++
        }
        int($1 / 4194304) == 996 && int($1 / 1024) % 4096 < 2 { bad++ }
        END {
            if (!saves) { print image ": no function saves X19 and X20, so this test checks nothing"; exit 1 }
            if (bad) { print image ": " bad " stores overwrite the FP or LR of their caller"; exit 1 }
        }'
done

# Grow pad, which lies between main and marked. The call in main stays put and must be patched again.
for target in arm64-macos aarch64-linux; do
    cp calls.rt edit.rt
    export RATTLE_CACHE="$PWD/cache.$target"
    coproc timeout 120 "$rattle" build --unproved --incremental --target "$target" \
        --crate-name calls --output again calls=edit.rt
    server=$COPROC_PID
    read -r -t 60 answer <&"${COPROC[0]}"
    [[ $answer == ok ]] || { echo "$target: initial build failed"; exit 1; }
    cp again before
    sed 's/{ x }/{ if x == 0 { return 0; } x }/' calls.rt > edit.rt
    echo >&"${COPROC[1]}"
    read -r -t 60 answer <&"${COPROC[0]}"
    [[ $answer == ok ]] || { echo "$target: rebuild failed"; exit 1; }
    input=${COPROC[1]}
    exec {input}>&-
    wait "$server"

    python3 - "$target" <<'END_OF_CHECK'
import sys
from pathlib import Path
from struct import unpack_from

target = sys.argv[1]

# Read only instructions. File offsets differ from addresses by a constant throughout the text.
def text(data):
    if target == 'aarch64-linux' and data[:4] == b'\x7fELF':
        headers, = unpack_from('<Q', data, 32)
        stride, count = unpack_from('<HH', data, 54)
        for i in range(count):
            kind, flags, offset, _, _, size = unpack_from('<IIQQQQ', data, headers + i * stride)
            if kind == 1 and flags & 1:  # Executable PT_LOAD
                return offset, size
    if target == 'arm64-macos' and data[:4] == b'\xcf\xfa\xed\xfe':
        count, = unpack_from('<I', data, 16)
        pos = 32
        for _ in range(count):
            command, length = unpack_from('<II', data, pos)
            if command == 0x19:  # LC_SEGMENT_64
                sections, = unpack_from('<I', data, pos + 64)
                for i in range(sections):
                    section = pos + 72 + 80 * i
                    if data[section:section+7] == b'__text\0':
                        size, offset = unpack_from('<QI', data, section + 40)
                        return offset, size
            pos += length
    sys.exit(f'{target}: no text in image')

def check(image):
    data = Path(image).read_bytes()
    offset, size = text(data)
    words = unpack_from(f'<{size // 4}I', data, offset)

    def branch(pc, opcode, expected):
        word = words[pc]
        steps = word & 0x03FFFFFF
        if steps >= 1 << 25:
            steps -= 1 << 26
        if word >> 26 != opcode or pc + steps != expected:
            sys.exit(f'{target} {image}: word {word:#x} at {pc:#x} should branch to {expected:#x}')

    # These images have no function symbols. Find the call by its argument and the callee by its
    # own literal (MOVZ), independently of either branch. The stack check starts one instruction
    # before CMP X9, X28 followed by B.HS +8, and jumps to the overflow stub (BRK #2 after UDF).
    argument = 0xD2800000 | (0xC0DE << 5)  # MOVZ X0, #0xC0DE
    mask = 0xD2800000 | (0xCAFE << 5)      # MOVZ Xn, #0xCAFE
    call, = (i + 1 for i, w in enumerate(words) if w == argument)
    literal, = (i for i, w in enumerate(words) if w & ~31 == mask)
    marked = max(i - 1 for i in range(1, literal) if words[i:i+2] == (0xEB1C013F, 0x54000042))
    overflow, = (i for i in range(1, len(words)) if words[i-1:i+1] == (0, 0xD4200040))
    branch(call, 37, marked)           # BL marked
    branch(marked + 3, 5, overflow)    # B overflow
    return offset + 4 * call, offset + 4 * marked

check('app.' + target)
call, marked = check('before')
new_call, new_marked = check('again')
if new_call != call or new_marked == marked:
    sys.exit(f'{target}: the edit must move marked and leave its caller in place')
END_OF_CHECK
done
