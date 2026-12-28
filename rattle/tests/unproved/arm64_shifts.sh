#!/bin/bash
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Checks that ARM64 code shifts and rotates integers of 32 and 64 bits by a constant with one instruction: no count in a
# register, no mask of it, and no other instruction than the same function without the shift has. It reads the
# instructions, so no ARM64 machine is needed. The program returns 0 if each result is also the one of the same operation
# with a count that isn't constant, for narrower types too. Nothing here runs it.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/src/lib.rt")
mkdir -p "$1"
cd "$1"

declare -A value=(
    [u8]=0x96 [i8]=-0x5B [u16]=0x9ABC [i16]=-0x1234
    [u32]=0x9234_5678 [i32]=-0x1234_5678 [u64]=0x9234_5678_9ABC_DEF1 [i64]=-0x1234_5678_9ABC_DEF1
    [usize]=0x9234_5678_9ABC_DEF1 [isize]=-0x1234_5678_9ABC_DEF1)

functions=
checks=
# Lines of `marker word name`. The word is the instruction that the function has to have, with X0 or W0 as each of its
# registers, or 0 for a function that shifts nothing, or that may need no instruction at all.
expected=
number=0

# add TYPE OPERATION COUNT
add() {
    local type=$1 operation=$2 count=$3 bits word=0 k marker body variable
    number=$((number + 1))
    marker=$((0x5A00 + 2 * number))
    case $type in
        *8) bits=8 ;;
        *16) bits=16 ;;
        *32) bits=32 ;;
        *) bits=64 ;;
    esac
    k=$((count % bits))
    # A narrower type has no room for a marker, and nothing reads its instructions.
    ((bits >= 32)) || marker=0
    case $operation in
        none) body="x" variable="v" ;;
        shl) body="x << $count" variable="v << black_box(${count}u32)" ;;
        shr) body="x >> $count" variable="v >> black_box(${count}u32)" ;;
        *) body="x.$operation($count)" variable="v.$operation(black_box(${count}u32))" ;;
    esac
    local top=$((bits - 1)) left=$(((bits - k) % bits))
    if ((bits == 32)); then
        case $operation in
            shl | wrapping_shl) word=$((0x53000000 | left << 16 | (top - k) << 10)) ;;
            shr | wrapping_shr)
                if [[ $type == i* ]]; then word=$((0x13000000 | k << 16 | top << 10))
                else word=$((0x53000000 | k << 16 | top << 10)); fi ;;
            rotate_left) word=$((0x13800000 | left << 10)) ;;
            rotate_right) word=$((0x13800000 | k << 10)) ;;
        esac
    elif ((bits == 64)); then
        case $operation in
            shl | wrapping_shl) ((k == 0)) || word=$((0xD3400000 | left << 16 | (top - k) << 10)) ;;
            shr | wrapping_shr)
                if ((k != 0)); then
                    if [[ $type == i* ]]; then word=$((0x93400000 | k << 16 | top << 10))
                    else word=$((0xD3400000 | k << 16 | top << 10)); fi
                fi ;;
            rotate_left) word=$((0x93C00000 | left << 10)) ;;
            rotate_right) word=$((0x93C00000 | k << 10)) ;;
        esac
    fi
    functions+="
#[inline(never)]
fn f$number(x: $type) -> $type { ($body) ^ $marker }
"
    # The marker is one more here, so that only the function has its own.
    checks+="
    {
        let v: $type = black_box(${value[$type]});
        if (f$number(black_box(v)) ^ ($variable)).wrapping_add(1) != $((marker + 1)) { return $((number % 255 + 1)); }
    }"
    if ((bits >= 32)); then
        expected+="$marker $word $type:$operation:$count"$'\n'
    fi
}

for type in u32 i32 u64 i64 usize isize; do
    add $type none 0
    top=31
    [[ $type == *32 ]] || top=63
    for count in 0 1 13 $top; do
        add $type shl $count
        add $type shr $count
        add $type rotate_left $count
        add $type rotate_right $count
    done
    add $type wrapping_shl $((top + 6))
    add $type wrapping_shr $((top + 6))
done
for type in u8 i8 u16 i16; do
    for count in 0 1 7; do
        add $type shl $count
        add $type shr $count
        add $type rotate_left $count
        add $type rotate_right $count
    done
    add $type wrapping_shl 21
    add $type wrapping_shr 21
done

cat > app.rt << END_OF_APP
use core::hint::black_box;
$functions
fn main() -> u8 {$checks
    0
}
END_OF_APP

"$rattle" build --unproved --target aarch64-linux -O3 --library-crates core --crate-name app --output app \
    "core=$core" app=app.rt,core

# The function with `movz _, #marker` is the marker's. Its length is compared with that of the
# function of the same type that shifts nothing, which comes first.
size=$(($(wc -c < app) / 4 * 4))
head -c $size app | od -An -v -t u4 -w4 | awk -v expected="$expected" '
    BEGIN {
        lines = split(expected, line, "\n")
        for (i = 1; i <= lines; i++) {
            if (split(line[i], field, " ") != 3) continue
            order[++count] = field[1]
            word[field[1]] = field[2]
            name[field[1]] = field[3]
        }
    }
    # A function starts its frame with `stp x29, x30, [sp, #-16]!`, and ends with RET.
    $1 == 2847898621 { n = 0 }
    { code[++n] = $1 }
    $1 == 3596551104 {
        for (i = 1; i <= n; i++) {
            marker = int(code[i] / 32) % 65536
            if (int(code[i] / 2097152) != 1684 || !(marker in word)) continue
            found[marker]++
            instructions[marker] = n
            for (j = 1; j <= n; j++) {
                w = code[j]
                # LSLV, LSRV, ASRV and RORV, of 32 or 64 bits.
                if (int(w / 2097152) % 1024 == 214 && int(w / 4096) % 16 == 2) variable[marker] = 1
                # Rm, Rn and Rd may be any registers. EXTR has two sources.
                bare = w - w % 1024
                if (int(w / 8388608) % 256 == 39) bare -= int(w / 65536) % 32 * 65536
                if (bare == word[marker]) has[marker]++
            }
        }
        n = 0
    }
    END {
        for (i = 1; i <= count; i++) {
            m = order[i]
            split(name[m], part, ":")
            if (found[m] != 1) { print name[m] ": " found[m] + 0 " functions have its marker"; bad = 1; continue }
            if (part[2] == "none") { plain[part[1]] = instructions[m]; continue }
            printf "%s: %d instructions, %d without the shift\n", name[m], instructions[m], plain[part[1]]
            if (variable[m]) { print name[m] ": the count is in a register"; bad = 1 }
            if (word[m] && has[m] != 1) { printf "%s: no instruction %08x\n", name[m], word[m]; bad = 1 }
            if (instructions[m] > plain[part[1]] + 1) { print name[m] ": takes more than one instruction"; bad = 1 }
        }
        if (!count) { print "no function to check"; bad = 1 }
        exit bad
    }'
