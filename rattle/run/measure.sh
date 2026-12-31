#!/bin/sh
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
# measure.sh TOOLCHAIN: prints how long rattle-run takes from an edit of a small script to the end of its program, with
# and without the session, and from the cache. It only reports: it fails on no time. It needs python3.
set -eu
[ $# = 1 ] || { echo "usage: measure.sh TOOLCHAIN" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd -P)
work=$(mktemp -d /tmp/rattle-run.XXXXXXXX)
work=$(cd "$work" && pwd -P)
trap 'pkill -f "$work/" 2>/dev/null || true; rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
toolchain=$(cd "$1" && pwd -P)
"$here/build.sh" "$toolchain" "$work/rattle-run" > "$work/build.log" 2>&1 || { cat "$work/build.log" >&2; exit 1; }
python3 -I - "$work" "$toolchain/bin/rattle" <<'PY'
import os, subprocess, sys, time
work, compiler = sys.argv[1:]
script = work + "/count.rt"
source = """#![dialect(Rust)]
fn main() {
    for path in std::env::args().skip(1) {
        match std::fs::read_to_string(path.as_str()) {
            Ok(text) => println!("{}", text.lines().count()),
            Err(error) => eprintln!("{error}"),
        }
    }
}
"""


def measure(session, label):
    env = dict(os.environ, RATTLE=compiler, RATTLE_RUN_SESSION=session, RATTLE_RUN_CACHE=work + "/c" + session)

    def run():
        start = time.perf_counter()
        done = subprocess.run([work + "/rattle-run", script, script], capture_output=True, text=True, env=env)
        assert done.returncode == 0, done.stderr
        return (time.perf_counter() - start) * 1000

    open(script, "w").write(source)
    run()
    edits, hits = [], []
    for number in range(12):
        open(script, "w").write(source.replace('"{}"', '"{} %s %d"' % (session, number)))
        edits.append(run())
        hits.append(run())
    edits = sorted(edits[1:])
    hits.sort()
    print(f"{label}: from an edit {edits[5]:.0f} ms ({edits[0]:.0f} to {edits[-1]:.0f}), from the cache {hits[6]:.1f} ms")


measure("0", "one-shot build")
measure("60", "kept session")
PY
