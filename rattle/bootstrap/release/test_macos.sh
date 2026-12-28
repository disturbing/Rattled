#!/bin/bash
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0

# test_macos.sh ARCHIVES: test the arm64-macos release from package.py finish.
# Run on Apple silicon with macOS 15 or later. The script and the release are
# enough, including when the checkout and any previous install are unavailable.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH

fail() {
  echo "FAILED: $*" >&2
  exit 1
}

[[ $# == 1 ]] || fail "usage: test_macos.sh ARCHIVES"
[[ $(uname -s) == Darwin && $(sysctl -n hw.optional.arm64) == 1 ]] || fail "needs Apple silicon"
version=$(sw_vers -productVersion)
[[ ${version%%.*} -ge 15 ]] || fail "needs macOS 15 or later"
archives=$(cd "$1" && pwd -P)
work=$(mktemp -d /tmp/rattle-macos.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
cd "$work"
mkdir home tmp
ln -s "$archives" dist

clean() {
  env -i HOME="$work/home" TMPDIR="$work/tmp" PATH="$work/home/.local/bin:$PATH" \
    XDG_CACHE_HOME="$work/home/.cache" ANTT_CACHE_DIR="$work/home/.cache/antt" "$@"
}

# Other systems' archives can be absent. Check all three files that we use.
compiler=(dist/rattle-*-arm64-macos.tar.xz)
[[ ${#compiler[@]} == 1 && -f ${compiler[0]} ]] || fail "expected one arm64-macos compiler archive"
name=${compiler[0]#dist/}
name=${name%.tar.xz}
(cd dist && clean shasum -a 256 install.sh "$name.tar.xz" "$name-proofs.tar.xz") > sums
while IFS= read -r sum; do
  grep -Fxq "$sum" dist/SHA256SUMS || fail "missing or incorrect checksum for ${sum##* }"
done < sums

clean RATTLE_DOWNLOADS="file://$work/dist" sh dist/install.sh
folder=$work/home/.rattle/$name
[[ ! -e $folder/proofs && ! -e $folder/checked ]] || fail "the compiler alone installed proofs"
read -ra std < "$folder/lib/arm64-macos/std.crates"

# From tests/programs/hello/src/main.rt (Copyright 2026 Anthropic PBC).
cat > hello.rt <<'END'
#![dialect(Rust)]

use std::io::{self, Write};
use std::process::ExitCode;

fn main() -> io::Result<ExitCode> {
    let text = "hello\n";
    io::stdout().write_all(text.as_bytes())?;
    Ok(ExitCode::SUCCESS)
}
END
echo hello > expected

check_hello() {
  clean "./$1" > output
  diff -u expected output
  echo "ok: $1"
}
build() {
  clean rattle build --unproved --threads 1 --target arm64-macos --crate-name hello --output "$1" \
    "${@:2}" "${std[@]}" hello=hello.rt,core,std
  check_hello "$1"
}
build hello-dev
build hello-O3 -O3 --no-fallback

# Add proofs to the same install. Use its checked logic and its seven crates
# in dependency order, both to prove hello and to get the verdict.
clean RATTLE_DOWNLOADS="file://$work/dist" RATTLE_PROOFS=1 sh dist/install.sh
read -ra logic < "$folder/logic.words"
logic+=(--checked-logic "$folder/checked")
below=() theorems=()
for crate in core os access global alloc heap std; do
  below+=(--interface "$folder/lib/arm64-macos/$crate.rti" --contracts "$folder/proofs/$crate.contracts")
  theorems+=("$folder/proofs/$crate.theorem")
done
clean rattle theorem --target arm64-macos --crate-name hello --output hello.theorem \
  "${logic[@]}" "${below[@]}" --untracked hello.rt
clean rattle verdict --target arm64-macos --crate-name hello --output hello-verdict \
  "${logic[@]}" "${theorems[@]}" hello.theorem 2> notes || { cat notes >&2; fail "verdict"; }
cat notes
grep -Fq "the verdict covers this program's MIR, but no theorem covers the ARM64 code made from it" notes ||
  fail "missing MIR-only note"
check_hello hello-verdict

# From bootstrap/macos/tests/proved_demo. First check the unchanged program,
# then change only its postcondition and request a fresh theorem.
cat > proved_demo.rt <<'END'
#![total]

fn add_checked(a: u8, b: u8) -> u8
    requires { a + b < 256 }
    ensures { result ≡ a + b }
{
    a + b
}

fn main() -> u8
    ensures { result ≡ 42 }
{
    add_checked(19, 23)
}
END
cat > proofs.antt <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

from Rattle.proved_demo.crate.needs use
  add_checked-overflow_add-result-goal,
  add_checked-returns-goal,
  main-add_checked-requires-goal,
  main-returns-goal

pub add_checked-overflow_add-result {𝓁} : add_checked-overflow_add-result-goal {𝓁}
add_checked-overflow_add-result known = grind_qf

pub add_checked-returns {𝓁} : add_checked-returns-goal {𝓁}
add_checked-returns known = grind_qf

pub main-add_checked-requires {𝓁} : main-add_checked-requires-goal {𝓁}
main-add_checked-requires known = grind_qf

pub main-returns {𝓁} : main-returns-goal {𝓁}
main-returns known = grind_qf
END
prove_demo() {
  clean rattle theorem --target arm64-macos --crate-name proved_demo --output "$1.theorem" \
    "${logic[@]}" --antt Lib.antt=proofs.antt --untracked "$1.rt"
}
prove_demo proved_demo
[[ -s proved_demo.theorem ]] || fail "missing theorem for 42"
sed 's/result ≡ 42/result ≡ 43/' proved_demo.rt > false.rt
status=0
prove_demo false > notes 2>&1 || status=$?
[[ ! -e false.theorem ]] || fail "wrote a theorem for 43"
if [[ $status != 1 ]] || ! grep -Fq "the goal does not follow" notes; then
  cat notes >&2
  fail "expected a proof failure for 43, got exit $status"
fi
echo "ok: proved_demo proves 42 and rejects 43 without a theorem"
