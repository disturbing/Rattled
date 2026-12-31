#!/bin/sh
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# test.sh TOOLCHAIN: builds rattle-run with the compiler of an unpacked release archive, in a folder of its own, and
# runs scripts with it. No proof step and no network. It needs what build.sh needs.
set -eu
[ $# = 1 ] || { echo "usage: test.sh TOOLCHAIN" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd -P)
# A short path: a socket's may not be long.
work=$(mktemp -d /tmp/rattle-run.XXXXXXXX)
work=$(cd "$work" && pwd -P)
trap 'pkill -f "$work/" 2>/dev/null || true; rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
mkdir "$work/top" "$work/scripts" "$work/lib" "$work/lib/src"
toolchain=$(cd "$1" && pwd -P)
for part in "$toolchain"/*; do
  [ "$(basename "$part")" = bin ] || ln -s "$part" "$work/top/"
done
mkdir "$work/top/bin"
cp -R "$toolchain"/bin/* "$work/top/bin/"
# within SECONDS WHAT COMMAND...: a command that has not ended after SECONDS is killed, and WHAT is named. macOS has no
# `timeout`. The command's output goes to a file, never a pipe, which a process that it leaves behind would hold open.
within() {
  seconds=$1 what=$2
  shift 2
  "$@" > "$work/said" 2>&1 &
  command_pid=$!
  (
    left=$((seconds * 10))
    while kill -0 "$command_pid" 2> /dev/null; do
      if [ "$left" = 0 ]; then
        echo "FAILED: still waiting after $seconds s for: $what" >&2
        kill -9 "$command_pid" 2> /dev/null
        break
      fi
      left=$((left - 1))
      sleep 0.1
    done
  ) &
  watch_pid=$!
  ended=0
  wait "$command_pid" || ended=$?
  wait "$watch_pid"
  return "$ended"
}
within 600 "build.sh" "$here/build.sh" "$toolchain" "$work/top/bin/rattle-run" || { cat "$work/said" >&2; exit 1; }
run=$work/top/bin/rattle-run
export RATTLE_RUN_CACHE="$work/cache"

failed=0
# expect NAME STATUS OUTPUT COMMAND...: the command ends with STATUS and prints exactly OUTPUT, errors included.
expect() {
  name=$1 status=$2 output=$3
  shift 3
  got=0
  within 120 "$name" "$@" || got=$?
  said=$(cat "$work/said")
  if [ "$got" != "$status" ] || [ "$said" != "$output" ]; then
    echo "FAILED: $name: status $got, expected $status; printed:" >&2
    printf '%s\n' "$said" >&2
    failed=1
  fi
}
# contains NAME STATUS PART COMMAND...: the same, but the output only has to contain PART.
contains() {
  name=$1 status=$2 part=$3
  shift 3
  got=0
  within 120 "$name" "$@" || got=$?
  said=$(cat "$work/said")
  case $said in *"$part"*) [ "$got" = "$status" ] && return ;; esac
  echo "FAILED: $name: status $got, expected $status and \"$part\"; printed:" >&2
  printf '%s\n' "$said" >&2
  failed=1
}

cd "$work/scripts"
cat > tool.rt <<END
#!$run
#![dialect(Rust)]
mod helper;
fn main() {
    let words: Vec<String> = std::env::args().skip(1).collect();
    println!("{} {:?}", helper::number(), words);
    std::process::exit(3);
}
END
chmod +x tool.rt
echo 'pub fn number() -> u32 { 7 }' > helper.rt

export RATTLE_RUN_SESSION=0
expect "shebang, module, words, status" 3 '7 ["one", "two words"]' ./tool.rt one "two words"
expect "from the cache" 3 '7 ["-x", "--library"]' "$run" tool.rt -x --library
echo 'pub fn number() -> u32 { 8 }' > helper.rt
expect "an edited module" 3 '8 []' "$run" tool.rt
echo 'pub fn number() -> u32 { "x" }' > helper.rt
contains "a compile error" 125 'helper.rt:1:' "$run" tool.rt
echo 'pub fn number() -> u32 { 9 }' > helper.rt
for program in "$work"/cache/programs/*; do
  case $program in *.sum) ;; *) echo damaged > "$program" ;; esac
done
expect "a damaged program is built again" 3 '9 []' "$run" tool.rt

cat > panic.rt <<'END'
#![dialect(Rust)]
fn main() {
    let list = vec![1, 2, 3];
    let at = std::env::args().count() + 8;
    println!("{}", list[at]);
}
END
got=0
within 120 "a panic" "$run" panic.rt || got=$?
cp "$work/said" panic.out
[ "$got" != 0 ] || { echo "FAILED: a panic ends with status 0" >&2; failed=1; }
contains "a panic names its place" 0 'panic.rt:5:' cat panic.out

cat > local.rt <<'END'
#![dialect(Rust)]
use std::cell::Cell;
thread_local! { static COUNT: Cell<u32> = Cell::new(4); }
fn main() {
    println!("{}", COUNT.with(|count| count.get()));
}
END
expect "a thread local" 0 4 "$run" local.rt

printf '#![dialect(Rust)]\npub fn twice(n: u32) -> u32 { 2 * n }\n' > "$work/lib/src/lib.rt"
printf '#![dialect(Rust)]\nfn main() { println!("{}", double::twice(21)); }\n' > uses.rt
expect "a library folder" 0 42 "$run" --library double="$work/lib" uses.rt

# The libraries that a script names itself. `top` needs `double`, which stands above it.
mkdir -p "$work/named/libs/double/src" "$work/named/libs/top" "$work/other/src"
cp "$work/lib/src/lib.rt" "$work/named/libs/double/src/lib.rt"
printf '#![dialect(Rust)]\npub fn four() -> u32 { double::twice(2) }\n' > "$work/named/libs/top/lib.rt"
printf '#![dialect(Rust)]\npub fn twice(n: u32) -> u32 { 3 * n }\n' > "$work/other/src/lib.rt"
header() {
  printf '#!%s\n// A licence.\n\n//! Words for people, and a colon: here.\n' "$run"
  printf '//! rattle-run: %s\n' "$@"
  printf '#![dialect(Rust)]\nfn main() { println!("{} {}", double::twice(21), top::four()); }\n'
}
header 'library double=libs/double' 'library top=libs/top' > "$work/named/uses.rt"
expect "libraries that the script names, from another folder" 0 '42 4' "$run" "$work/named/uses.rt"
expect "the same program with the words" 0 '42 4' "$run" --library double="$work/named/libs/double" --library top="$work/named/libs/top" "$work/named/uses.rt"
expect "--library stands in for a line" 0 '63 6' "$run" --library double="$work/other" "$work/named/uses.rt"
echo 'pub fn four() -> u32 { 5 }' >> "$work/named/libs/top/lib.rt"
contains "an edit of a named library is seen" 125 'four' "$run" "$work/named/uses.rt"
printf '#![dialect(Rust)]\npub fn four() -> u32 { 5 }\n' > "$work/named/libs/top/lib.rt"
expect "and its new text is run" 0 '42 5' "$run" "$work/named/uses.rt"
header 'library double=libs/double' 'libary top=libs/top' > "$work/named/key.rt"
contains "an unknown word" 125 'key.rt:6: rattle-run knows no `libary`' "$run" "$work/named/key.rt"
header 'library double=libs/double' 'library double=libs/top' > "$work/named/twice.rt"
contains "a name given twice" 125 'twice.rt:6: the library double is named twice' "$run" "$work/named/twice.rt"
header 'library double=libs/double' 'library top=libs/nowhere' > "$work/named/gone.rt"
contains "a folder that is not there" 125 'gone.rt:6: ' "$run" "$work/named/gone.rt"
printf '#![dialect(Rust)]\n//! rattle-run: library double=nowhere\nfn main() {}\n' > "$work/named/below.rt"
expect "a line below the header is words" 0 '' "$run" "$work/named/below.rt"

mkdir -m 0777 "$work/open"
chmod 0777 "$work/open"
contains "a folder that others can write" 125 'only you can write' env RATTLE_RUN_CACHE="$work/open" "$run" uses.rt

# A script that calls C, and one of its own that becomes one. On Linux the first needs no C compiler: only a PATH with
# nothing in it shows that.
printf '#![dialect(Rust)]\nunsafe extern "C" { fn getpid() -> i32; fn getppid() -> i32; }\nfn main() { println!("{}", unsafe { getpid() != getppid() }); }\n' > calls.rt
expect "a script that calls C" 0 true env PATH=/nonexistent RATTLE_RUN_CACHE="$work/cache" "$run" calls.rt
if [ "$(uname -s)-$(uname -m)" = Linux-x86_64 ]; then
  printf '#![dialect(Rust)]\nunsafe extern "C" { fn no_such_thing() -> i32; }\nfn main() { println!("{}", unsafe { no_such_thing() }); }\n' > lacks.rt
  contains "a C function that is not offered" 125 "doesn't offer this C function" "$run" lacks.rt
fi

# The files of one system. `pick` says which of its three files was taken, and in `two` there is no file for the
# system alone.
system=$(uname -s | sed 's/Darwin/macos/;s/Linux/linux/')
arch=$(uname -m | sed "s/amd64/x86_64/")
mkdir -p per/src
printf 'mod pick;\nmod two;\npub fn said() -> (u32, u32) { (pick::N, two::N) }\n' > per/src/lib.rt
echo 'pub const N: u32 = 1;' > per/src/pick.rt
echo 'pub const N: u32 = 2;' > "per/src/pick.$system.rt"
echo 'pub const N: u32 = 3;' > "per/src/pick.$arch-$system.rt"
echo 'pub const N: u32 = 1;' > per/src/two.rt
echo 'pub const N: u32 = 2;' > "per/src/two.$system.rt"
printf '#![dialect(Rust)]\nfn main() { println!("{:?}", per::said()); }\n' > systems.rt
expect "the file of this system" 0 '(3, 2)' "$run" --library per=per systems.rt
echo 'pub const N: u32 = "x";' > "per/src/two.$system.rt"
contains "an error in the file of a system" 125 "two.$system.rt:1:" "$run" --library per=per systems.rt
rm "per/src/pick.$arch-$system.rt" "per/src/two.$system.rt"
expect "without the narrower files" 0 '(2, 1)' "$run" --library per=per systems.rt
rm "per/src/pick.$system.rt"
expect "with NAME.rt alone" 0 '(1, 1)' "$run" --library per=per systems.rt

# The session. Its first caller only starts it, so wait until it listens.
export RATTLE_RUN_SESSION=60
echo 'pub fn number() -> u32 { 10 }' > helper.rt
expect "the run that starts a session" 3 '10 []' "$run" tool.rt
tries=0
while [ ! -S "$work/cache/session.2.socket" ]; do
  tries=$((tries + 1))
  [ "$tries" -lt 600 ] || { echo "FAILED: still waiting after 30 s for: the session's socket" >&2; exit 1; }
  sleep 0.05
done
for number in 11 12; do
  echo "pub fn number() -> u32 { $number }" > helper.rt
  expect "an edit through the session" 3 "$number []" "$run" tool.rt
done
[ -n "$(ls "$work/cache/kept")" ] || { echo "FAILED: the session built nothing" >&2; failed=1; }
echo 'pub fn number() -> u32 { "x" }' > helper.rt
contains "a compile error through the session" 125 'helper.rt:1:' "$run" tool.rt
printf 'unsafe extern "C" { fn getppid() -> i32; }\npub fn number() -> u32 { if unsafe { getppid() } > 0 { 12 } else { 0 } }\n' > helper.rt
expect "a script that begins to call C, through the session" 3 '12 []' "$run" tool.rt
printf 'mod more;\npub fn number() -> u32 { more::THIRTEEN }\n' > helper.rt
mkdir helper
echo 'pub const THIRTEEN: u32 = 13;' > helper/more.rt
expect "a new module through the session" 3 '13 []' "$run" tool.rt
pkill -f "$work/top/bin/rattle-run --session" || { echo "FAILED: no session to end" >&2; failed=1; }
echo 'pub fn number() -> u32 { 14 }' > helper.rt
expect "after the session died" 3 '14 []' "$run" tool.rt

[ "$failed" = 0 ] && echo "rattle-run: all passed"
exit "$failed"
