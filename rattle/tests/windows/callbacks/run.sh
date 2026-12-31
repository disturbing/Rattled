#!/usr/bin/env bash
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# run.sh TOOLCHAIN WORK: on Windows, in Git Bash, builds callbacks.dll with rustc and the programs own.rt and foreign.rt
# with the compiler of TOOLCHAIN (an unpacked release), runs them in the folder WORK, and checks what they print.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
toolchain=$(cd "$1" && pwd)
mkdir -p "$2"
cd "$2"
# The paths that Windows programs get.
windows() { cygpath -m "$1"; }

rustc --edition 2024 --crate-type cdylib --crate-name callbacks -O -o callbacks.dll "$(windows "$here/callbacks.rs")"
crates=(--library-crates core,os,access,global,alloc,heap,std)
for crate in core os access global alloc heap std; do crates+=("$crate=$(windows "$toolchain/lib/x86_64-windows/$crate.rti")"); done
for name in own foreign; do
  "$toolchain/bin/rattle.exe" build --unproved --baseline --image callbacks.dll --crate-name "$name" --output "$name.exe" \
    "${crates[@]}" "$name=$(windows "$here/$name.rt"),core,std"
done

# 412220: the digits of what `call_here` passes, summed over its 1000 rounds. 0 would say that the callbacks changed a
# register that the DLL keeps.
printf 'first thread: 412220 173711.75\nspawned thread: 412220 173711.75\n' > own.expected
timeout 60 ./own.exe > own.out
diff own.expected own.out
echo "OK   own: callbacks on the first thread and on a spawned one"

code=0
timeout 60 ./foreign.exe > foreign.out 2> foreign.err || code=$?
cat foreign.out foreign.err
[ "$code" = 1 ] || { echo "FAIL: foreign.exe ended with $code, not 1"; exit 1; }
grep -qx calling foreign.out
! grep -q 'not reached' foreign.out
grep -q "was called on a thread that the program didn't start" foreign.err
echo "OK   foreign: a callback on a thread of the DLL's ends the program, which says why"
