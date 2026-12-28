#!/bin/bash
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Checks that the ARM64 backend keeps values in registers in a frame of 20 to 32 KB, where one instruction can't reach
# every slot from SP. A u32 more than 16 KB from there needs its address in X15 first. That alone must not count as
# escaping, but any other use of the address must. No ARM64 machine is needed, so this only reads the instructions.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/src/lib.rt")
mkdir -p "$1"
cd "$1"

# In both functions the arrays make the frame large, and the `u32`s are near FP, so far from SP. `busy` changes them in
# a loop. `escapes` passes two by their address. Each has a constant that finds it in the image.
cat > app.rt << 'END_OF_APP'
use core::hint::black_box;

#[inline(never)]
fn busy(n: u32) -> u32 {
    let mut before = [1u8; 1024];
    let mut x = n;
    let mut i = 0u32;
    while i < 100 {
        x = x.wrapping_mul(31).wrapping_add(i ^ 0xB0B1);
        i = i.wrapping_add(1);
    }
    let mut large = [2u64; 1500];
    if let Some(first) = black_box(&mut before).get_mut(1023) { *first = 3; }
    if let Some(last) = black_box(&mut large).get_mut(1499) { *last = 4; }
    x
}

#[derive(Clone, Copy)]
struct Two { a: u32, b: u64 }

#[inline(never)]
fn sum(two: Two) -> u64 { u64::from(two.a).wrapping_add(two.b) }

#[inline(never)]
fn escapes(_pad: [u64; 40], n: u32) -> u64 {
    let mut before = [1u8; 1024];
    let mut large = [2u64; 1500];
    if let Some(first) = black_box(&mut before).get_mut(1023) { *first = 3; }
    if let Some(last) = black_box(&mut large).get_mut(1499) { *last = 4; }
    let two = Two { a: n ^ 0xE5CA, b: 7 };
    let s = sum(two);
    u64::from(two.a).wrapping_add(s)
}

fn main() -> u8 {
    if black_box(busy(black_box(9))) != 1662845463 { return 1; }
    if black_box(escapes(black_box([0; 40]), black_box(9))) != 117645 { return 2; }
    0
}
END_OF_APP

names=(--library-crates core)
"$rattle" interface --crate-name core "${names[@]}" --output core.rti --codegen-output core.rtc "$core"
"$rattle" mir --crate-name core "${names[@]}" --output core.mir "$core"
"$rattle" mir --crate-name app "${names[@]}" --interface core.rti --codegen-interface core.rtc --output app.mir app.rt
"$rattle" arm64-link --unproved --target aarch64-linux "${names[@]}" --crate-name app --output app core.mir app.mir

# A function starts where `mov x29, sp` is. Its frame is what `sub sp, sp, #N` takes, in one or two instructions.
size=$(($(wc -c < app) / 4 * 4))
head -c $size app | od -An -v -t u4 -w4 | awk '
    function check(    name) {
        if (!marker) return
        name = marker == 45233 ? "busy" : "escapes"
        found[name]++
        if (frame < 20480 || frame > 32768) { print name ": a frame of " frame " bytes, not of 20 to 32 KB"; bad = 1 }
        if (name == "busy" && memory) { print name ": " memory " loads and stores of a u32"; bad = 1 }
        if (name == "escapes" && !far) { print name ": no load of a u32 from an address in X15"; bad = 1 }
    }
    $1 == 2432697341 { check(); frame = marker = memory = far = 0; next }
    int($1 / 4194304) == 836 && $1 % 1024 == 1023 { frame += int($1 / 1024) % 4096 }
    int($1 / 4194304) == 837 && $1 % 1024 == 1023 { frame += 4096 * (int($1 / 1024) % 4096) }
    # MOVZ of 0xB0B1 or 0xE5CA.
    int($1 / 2097152) == 1684 {
        value = int($1 / 32) % 65536
        if (value == 45233 || value == 58826) marker = value
    }
    # LDR, STR, LDUR and STUR of 32 bits, and last LDR from [X15].
    int($1 / 4194304) == 740 || int($1 / 4194304) == 741 { memory++ }
    (int($1 / 2097152) == 1472 || int($1 / 2097152) == 1474) && int($1 / 1024) % 4 == 0 { memory++ }
    int($1 / 32) == 97124367 { far++ }
    END {
        check()
        if (found["busy"] != 1 || found["escapes"] != 1) { print "busy or escapes is not in the image"; bad = 1 }
        exit bad
    }'
