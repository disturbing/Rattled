#!/bin/sh
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# build.sh TOOLCHAIN OUT: builds rattle-run with the compiler of an unpacked release archive.
# On Linux it also needs `cc`, and writes the folder OUT.link, which has to stay beside OUT.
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

# On Linux a program that calls the C library is linked with a file that says so (`--image`): this one, and each script
# that does. It is made here, so that nobody who runs scripts needs a C compiler.
link=$out.link
case $target in
  x86_64-linux)
    # An executable with a jump for each function that image/imports.rt names, made from what the compiler's `imports`
    # step writes for that file. It asks for the glibc of 2022 (2.35) or newer.
    mkdir -p "$link"
    imports=$(cd "$(dirname "$0")" && pwd -P)/image/imports.rt
    set -- --checks all --lossy-casts rattle_run --interface "$lib/core.rti" --codegen-interface "$lib/core.rtc" \
      --interface "$lib/std.rti" --codegen-interface "$lib/std.rtc" "$imports"
    compiler interface --output "$work/i.rti" --codegen-output "$work/i.rtc" "$@"
    compiler bodies --output "$work/i.rtb" "$@"
    compiler object -O3 --whole-program --no-fallback --output "$work/i.rts" "$work/i.rtb" "$lib/std.rtb" \
      "$lib/heap.rtb" "$lib/alloc.rtb" "$lib/access.rtb" "$lib/global.rtb" "$lib/os.rtb" "$lib/core.rtb"
    compiler imports --output "$work/imports.o" "$work/i.rts"
    cc "$work/imports.o" -lm -o "$link/image"
    # This program is linked with it too. `build -O3` takes no C calls here, so these are its steps.
    set -- --checks all --lossy-casts rattle_run --interface "$lib/core.rti" --codegen-interface "$lib/core.rtc" \
      --interface "$lib/std.rti" --codegen-interface "$lib/std.rtc" "$source"
    compiler interface --output "$work/run.rti" --codegen-output "$work/run.rtc" "$@"
    compiler bodies --output "$work/run.rtb" "$@"
    compiler object -O3 --whole-program --no-fallback --output "$work/run.rts" "$work/run.rtb" "$lib/std.rtb" \
      "$lib/heap.rtb" "$lib/alloc.rtb" "$lib/access.rtb" "$lib/global.rtb" "$lib/os.rtb" "$lib/core.rtb"
    compiler link --unproved --image "$link/image" --output "$out" "$work/run.rts"
    exit 0
    ;;
  aarch64-linux)
    # An empty library with the name of the system's math library. A program linked with it asks for that one.
    mkdir -p "$link"
    cc -shared -o "$link/libm.so.6" -Wl,--no-as-needed -lm -lc
    set -- --image "$link/libm.so.6"
    ;;
  *) set -- ;;
esac
sources build --unproved -O3 --checks all "$@" --output "$out"
