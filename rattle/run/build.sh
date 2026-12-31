#!/bin/sh
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# build.sh TOOLCHAIN OUT: builds rattle-run with the compiler of an unpacked release archive.
# On Linux it also needs `cc`, which links what the program takes of the C library. On ARM64 that is an empty library
# beside the program, OUT.libraries.so, which has to stay with it.
set -eu
[ $# = 2 ] || { echo "usage: build.sh TOOLCHAIN OUT" >&2; exit 2; }
top=$(cd "$1" && pwd -P)
out=$2
source=$(cd "$(dirname "$0")" && pwd -P)/src/main.rt
case $(uname -s)-$(uname -m) in
  Darwin-arm64) target=arm64-macos ;;
  Darwin-x86_64) target=x86_64-macos ;;
  Linux-x86_64) target=x86_64-linux ;;
  Linux-aarch64 | Linux-arm64) target=aarch64-linux ;;
  *) echo "build.sh: no rattle run for this system yet" >&2; exit 1 ;;
esac
lib=$top/lib/$target
crates=core,os,global,access,alloc,heap,std
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM

# compiler STEP WORD...: one step for this program.
compiler() {
  step=$1
  shift
  "$top/bin/rattle" "$step" --library-crates "$crates" --crate-name rattle_run "$@"
}
# The crates that the program is checked against, and its root.
sources() {
  compiler "$@" "core=$lib/core.rti" "os=$lib/os.rti,core" "global=$lib/global.rti,core" "access=$lib/access.rti,core,os" \
    "alloc=$lib/alloc.rti,core,global" "heap=$lib/heap.rti,core,os,access,alloc" \
    "std=$lib/std.rti,core,os,access,heap,global,alloc" "rattle_run=$source,core,std"
}

if [ "$(uname -s)" = Linux ]; then
  # The program calls the C library, which it reaches through a shared object that `cc` links.
  library=$(cd "$(dirname "$out")" && pwd -P)/$(basename "$out").libraries.so
fi
case $target in
  x86_64-linux)
    # Here the compiler wants that object linked with what its `imports` step writes from the finished code.
    set -- --checks all --lossy-casts rattle_run --interface "$lib/core.rti" --codegen-interface "$lib/core.rtc" \
      --interface "$lib/std.rti" --codegen-interface "$lib/std.rtc" "$source"
    compiler interface --output "$work/run.rti" --codegen-output "$work/run.rtc" "$@"
    compiler bodies --output "$work/run.rtb" "$@"
    compiler object -O3 --whole-program --no-fallback --output "$work/run.rts" "$work/run.rtb" "$lib/std.rtb" \
      "$lib/heap.rtb" "$lib/alloc.rtb" "$lib/access.rtb" "$lib/global.rtb" "$lib/os.rtb" "$lib/core.rtb"
    compiler imports --output "$work/imports.o" "$work/run.rts"
    cc "$work/imports.o" -o "$work/image"
    compiler link --unproved --image "$work/image" --output "$out" "$work/run.rts"
    ;;
  aarch64-linux)
    cc -shared -o "$library" -Wl,--no-as-needed -lc "-Wl,-soname,\$ORIGIN/$(basename "$library")"
    sources build --unproved -O3 --checks all --image "$library" --output "$out"
    ;;
  *)
    sources build --unproved -O3 --checks all --output "$out"
    ;;
esac
