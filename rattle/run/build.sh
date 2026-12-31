#!/bin/sh
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# build.sh TOOLCHAIN OUT: builds rattle-run with the compiler of an unpacked release archive.
# On Linux it also needs `cc`, for the empty library through which the program reaches the C library.
set -eu
[ $# = 2 ] || { echo "usage: build.sh TOOLCHAIN OUT" >&2; exit 2; }
top=$(cd "$1" && pwd -P)
out=$2
source=$(cd "$(dirname "$0")" && pwd -P)/src/main.rt
image=
case $(uname -s)-$(uname -m) in
  Darwin-arm64) target=arm64-macos ;;
  Darwin-x86_64) target=x86_64-macos ;;
  Linux-x86_64) target=x86_64-linux ;;
  Linux-aarch64 | Linux-arm64) target=aarch64-linux ;;
  *) echo "build.sh: no rattle run for this system yet" >&2; exit 1 ;;
esac
if [ "$(uname -s)" = Linux ]; then
  library=$(cd "$(dirname "$out")" && pwd -P)/$(basename "$out").libraries.so
  cc -shared -o "$library" -Wl,--no-as-needed -lc "-Wl,-soname,\$ORIGIN/$(basename "$library")"
  image="--image $library"
fi
lib=$top/lib/$target
# shellcheck disable=SC2086
"$top/bin/rattle" build --unproved -O3 --checks all --library-crates core,os,global,access,alloc,heap,std $image \
  --crate-name rattle_run --output "$out" \
  "core=$lib/core.rti" "os=$lib/os.rti,core" "global=$lib/global.rti,core" "access=$lib/access.rti,core,os" \
  "alloc=$lib/alloc.rti,core,global" "heap=$lib/heap.rti,core,os,access,alloc" \
  "std=$lib/std.rti,core,os,access,heap,global,alloc" "rattle_run=$source,core,std"
