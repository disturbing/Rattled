#!/bin/bash
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0

# test_intel_macos.sh ARCHIVES: run after package.py finish on an Intel Mac.
# Copy only hello's source from the checkout. Build it with the installed library.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH

fail() {
  echo "FAILED: $*" >&2
  exit 1
}

[[ $# == 1 ]] || fail "usage: test_intel_macos.sh ARCHIVES"
[[ $(uname -s) == Darwin && $(uname -m) == x86_64 && $(sysctl -n sysctl.proc_translated 2>/dev/null) != 1 ]] ||
  fail "needs a native Intel Mac"
[[ $(sysctl -n hw.optional.avx2_0) == 1 ]] || fail "needs AVX2"

archives=$(cd "$1" && pwd -P)
work=$(mktemp -d /tmp/rattle-intel.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
cp "$(dirname "$0")/../../tests/programs/hello/src/main.rt" "$work/hello.rt"
cd "$work"
mkdir home tmp damaged
ln -s "$archives" dist
clean() {
  env -i HOME="$work/home" TMPDIR="$work/tmp" PATH="$work/home/.local/bin:$PATH" \
    XDG_CACHE_HOME="$work/home/.cache" ANTT_CACHE_DIR="$work/home/.cache/antt" "$@"
}

# The other platforms' files need not be present.
compiler=(dist/rattle-*-x86_64-macos.tar.xz)
[[ ${#compiler[@]} == 1 && -f ${compiler[0]} ]] || fail "expected one x86_64-macos compiler archive"
archive=${compiler[0]#dist/}
(cd dist && clean shasum -a 256 install.sh "$archive") > sums
while IFS= read -r sum; do
  grep -Fxq "$sum" dist/SHA256SUMS || fail "missing or incorrect checksum for ${sum##* }"
done < sums

# Change a private copy. A failed install must leave the same home usable.
cp "dist/$archive" "damaged/$archive"
printf x >> "damaged/$archive"
if clean RATTLE_DOWNLOADS="file://$work/damaged" sh dist/install.sh > log 2>&1; then
  fail "installed a damaged archive"
fi
grep -Fq "$archive has the wrong checksum" log || { cat log >&2; fail "expected a checksum error"; }
[[ ! -e home/.local/bin/rattle && ! -L home/.local/bin/rattle ]] || fail "left a rattle command"
if [[ -d home/.rattle ]]; then
  rmdir home/.rattle || fail "left files after the checksum error"
fi
echo "ok: rejects a damaged archive"

clean RATTLE_DOWNLOADS="file://$work/dist" sh dist/install.sh
folder=$work/home/.rattle/${archive%.tar.xz}
read -ra std < "$folder/lib/x86_64-macos/std.crates"
clean rattle build --unproved --target x86_64-macos --crate-name hello --output hello \
  "${std[@]}" hello=hello.rt,core,std
for binary in "$folder/bin/rattle" "$folder/bin/libantt_facade.dylib" hello; do
  [[ $(file -b "$binary") == "Mach-O 64-bit "*"x86_64"* ]] || fail "$binary is not an Intel Mach-O file"
done
clean ./hello > output
echo hello > expected
diff -u expected output
echo "ok: hello on an Intel Mac"
