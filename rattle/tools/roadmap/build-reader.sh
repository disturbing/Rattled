#!/usr/bin/env bash
# Copyright 2027 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# Build just the goals subcommand on x86-64 Linux. The pinned bootstrap compiler
# is separate from the compiler a project uses for builds and proofs.
set -euo pipefail
out=${1:?usage: build-reader.sh OUTPUT}
here=$(cd "$(dirname "$0")" && pwd)
compiler=$here/../../compiler
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
version=c2ea4fecc
installer=e6f0e37e27a23f680352c2cf2d8a56d96c969bdcf69e5766f655ce4ca23cd114
home=${RATTLE_HOME:-$HOME/.rattle}
release=$home/rattle-$version-x86_64-linux
if [[ ! -f "$release/installed" ]]; then
    curl --retry 3 --fail --silent --show-error --location \
        "https://github.com/disturbing/Rattled/releases/download/toolchain-$version/install.sh" -o "$work/install.sh"
    echo "$installer  $work/install.sh" | sha256sum --check --quiet
    RATTLE_HOME=$home RATTLE_BIN=$work/bin RATTLE_PROOFS=0 sh "$work/install.sh"
fi
# The installer verifies its archive. Also check an existing compiler before running it.
echo "a8cdc6a9381bcd019341205ac5bf4885286debe4fb3bdce3b2f1f90e38202094  $release/bin/rattle" | sha256sum --check --quiet
read -ra library < "$release/lib/x86_64-linux/std.crates"
cp "$here/reader.rt" "$compiler/cli/src/goals.rt" "$work/"
# Only the JSON string writer is needed from the diagnostic renderer.
sed -n '/^pub fn json_string(/,/^}/p' "$compiler/cli/src/render.rt" > "$work/render.rt"
# Like other host tools this is a checked build, with no proof claim. The actual CLI
# and its contracts still go through the ordinary compiler proof and test jobs.
"$release/bin/rattle" build --unproved --checks all --crate-name roadmap --output "$out" "${library[@]}" \
    std_lemmas="$compiler/lemmas/std/src/lib.rt",core,std \
    goal_lemmas="$compiler/lemmas/goals/src/lib.rt",core,std,std_lemmas \
    limits="$compiler/limits/src/lib.rt",core,std,goal_lemmas \
    base="$compiler/base/src/lib.rt",core,std,limits,goal_lemmas,std_lemmas \
    syntax="$compiler/syntax/src/lib.rt",core,std,limits,base,goal_lemmas,std_lemmas \
    resolve="$compiler/resolve/src/goal.rt",core,std,syntax \
    roadmap="$work/reader.rt",core,std,syntax,resolve
