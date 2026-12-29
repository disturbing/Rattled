#!/bin/bash
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0

# compiles.sh RATTLE PROGRAM/main.rt...: builds each program for wasm32, without -O3 and with it.
#
# The contracts of `commands`, `bodies`, `data` and `file` hold of a `codegen` that gives up. This fails then: a build
# refuses a program that reaches a function without code. It says nothing about what the modules do.
set -euo pipefail

rattle=$(realpath "$1")
shift
library=$(realpath library)
work=$(mktemp -d "$TEST_TMPDIR/compiles.XXXXXX")
export RATTLE_CACHE=$work/kept

names=core,os,access,heap,global,alloc,std
listed=() below=
for name in core os access heap global alloc std; do
    listed+=("$name=$library/$name/src/lib.rt$below")
    below+=",$name"
done

failed=0 built=0
for root; do
    program=$(basename "$(dirname "$root")")
    for level in "" -O3; do
        # shellcheck disable=SC2086
        if "$rattle" build --unproved --target wasm32 $level --library-crates $names --crate-name "$program" \
            --output "$work/$program.wasm" "${listed[@]}" "$program=$root$below" 2> "$work/errors"; then
            built=$((built + 1))
        else
            echo "FAILED: $program $level"
            cat "$work/errors"
            failed=1
        fi
    done
done
echo "$built modules"
# Without a program, this would show nothing.
[ "$built" -gt 0 ] || failed=1
exit $failed
