#!/usr/bin/env python3
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Measure warm edits with two compiler packages on one x86-64 Linux host.

    python3 tests/unproved/edit_latency.py BASE CANDIDATE [--save FILE]

Each package contains rattle and std/ as for tests/codegen_bench/bench.py.
Run in a sandbox. The programs are built with --unproved and then executed.
"""

import argparse
import hashlib
import json
import os
import platform
import select
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import median, quantiles

ROUNDS = 50
THREADS = 1
FLAGS = ["--unproved", "--target", "x86_64-linux", "--threads", str(THREADS), "--crate-name", "app"]
INCREMENTAL = ["--incremental", "--output", "app"]
CRATES = ["low=low.rt,core", "mid=mid.rt,core,low", "app=app.rt,core,mid"]
BUILD_TIMEOUT = 1200
RUN_TIMEOUT = 120


class Failed(Exception):
    """No valid measurement."""


def host():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise Failed("run on x86-64 Linux")
    with open("/proc/cpuinfo", encoding="utf-8") as info:
        cpu = next((s.partition(":")[2].strip() for s in info if s.startswith("model name")), "unknown")
    return {"name": platform.node(), "system": platform.platform(), "cpu": cpu}


def compiler(package, revision):
    for file in ("rattle", "std/core.rti"):
        if not (package / file).is_file():
            raise Failed(f"{package} has no {file}")
    digest = hashlib.sha256()
    with (package / "rattle").open("rb") as binary:
        for block in iter(lambda: binary.read(1024 * 1024), b""):
            digest.update(block)
    return {"revision": revision or "sha256 " + digest.hexdigest(), "sha256": digest.hexdigest(),
            "samples_ns": {"body": [], "constant": []}}


def sources():
    """Copy the three literal here-documents without executing the test script."""
    script = Path(__file__).with_name("by_item.sh").read_text(encoding="utf-8")
    files = {}
    for name in ("low.rt", "mid.rt", "app.rt"):
        start = f"cat > {name} <<'END'\n"
        text, end, _ = script.partition(start)[2].partition("\nEND\n")
        if script.count(start) != 1 or not end:
            raise Failed(f"cannot find the source of {name} in by_item.sh")
        files[name] = text + "\n"
    return files


def edits(files):
    app = files["app.rt"].replace("{ it.value }", "{ it.value + 1 }")
    mid = files["mid.rt"].replace("low::twice(2)", "low::twice(3)")
    # Initially 25. The two changes add 1 and 2 respectively, then we undo each in turn.
    for turn in range(ROUNDS):
        if turn % 2 == 0:
            yield turn, "body", "app.rt", app, 26
            yield turn, "constant", "mid.rt", mid, 28
        else:
            yield turn, "body", "app.rt", files["app.rt"], 27
            yield turn, "constant", "mid.rt", files["mid.rt"], 25


def reply(stream, diagnostics):
    # Read from an unbuffered pipe. Even an incomplete line must not block forever.
    deadline = time.monotonic() + BUILD_TIMEOUT
    answer = b""
    while answer != b"ok\n":
        if not select.select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
            raise Failed(f"timeout waiting for ok, received {answer!r}")
        chunk = stream.read(80)
        if not chunk or not b"ok\n".startswith(answer + chunk):
            diagnostics.seek(0)
            detail = diagnostics.read()[-4000:].decode(errors="replace")
            raise Failed(f"expected ok, received {answer + chunk!r}\n{detail}")
        answer += chunk


def request(server, diagnostics):
    start = time.perf_counter_ns()
    server.stdin.write(b"\n")
    reply(server.stdout, diagnostics)
    return time.perf_counter_ns() - start


def check(command, options, expected):
    def status(program):
        return subprocess.run([f"./{program}"], **options, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, timeout=RUN_TIMEOUT).returncode

    warm = status("app")
    (options["cwd"] / "fresh").unlink(missing_ok=True)
    built = subprocess.run([*command, "--output", "fresh"], **options, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=BUILD_TIMEOUT)
    if built.returncode:
        raise Failed(f"fresh build failed ({built.returncode})\n{built.stderr[-4000:].decode(errors='replace')}")
    fresh = status("fresh")
    if (warm, fresh) != (expected, expected):
        raise Failed(f"expected exit status {expected}, incremental gave {warm}, fresh gave {fresh}")


@contextmanager
def session(package, files):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
        env = dict(os.environ, XDG_CACHE_HOME=tmp + "/xdg", ANTT_CACHE_DIR=tmp + "/antt",
                   RATTLE_CACHE=tmp + "/rattle-cache")
        options = dict(cwd=folder, env=env)
        command = [str(package / "rattle"), "build", *FLAGS, f"core={package}/std/core.rti", *CRATES]
        # A note is printed on every build. Keep diagnostics off the timed pipe.
        with tempfile.TemporaryFile(dir=folder) as log, subprocess.Popen(
                [*command, *INCREMENTAL], **options, bufsize=0,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log) as server:
            def edit(name, text, expected):
                (folder / name).write_text(text, encoding="utf-8")
                elapsed = request(server, log)
                check(command, options, expected)
                return elapsed

            try:
                try:
                    reply(server.stdout, log)
                    check(command, options, 25)
                except Failed as e:
                    raise Failed(f"{package} at startup: {e}") from e
                yield edit
                extra, _ = server.communicate(timeout=RUN_TIMEOUT)
                if extra:
                    raise Failed(f"{package} sent an extra reply")
                if server.returncode:
                    raise Failed(f"{package} exited with status {server.returncode}")
            finally:
                if server.poll() is None:
                    server.kill()


def measure(base, candidate, result):
    files = sources()
    with session(base, files) as first, session(candidate, files) as second:
        sessions = [("base", first), ("candidate", second)]
        for turn, kind, name, text, expected in edits(files):
            # Reverse the order every round so each compiler goes first equally often for both edits.
            for side, edit in (reversed(sessions) if turn % 2 else sessions):
                try:
                    elapsed = edit(name, text, expected)
                except Failed as e:
                    raise Failed(f"{side}, round {turn + 1}, {kind}: {e}") from e
                result[side]["samples_ns"][kind].append(elapsed)


def report(result):
    machine = result["host"]
    lines = [
        f"Warm rebuilds on {machine['name']} ({machine['system']}, {machine['cpu']})",
        f"Base {result['base']['revision']}, candidate {result['candidate']['revision']}",
        f"`build {' '.join(result['flags'])}` checks no proof.",
        "",
        "| Edit | Samples each | Base median | Base p95 | Candidate median | Candidate p95 | Target |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for kind in ("body", "constant"):
        cells = []
        for side in ("base", "candidate"):
            times = result[side]["samples_ns"][kind]
            p95 = quantiles(times, n=100, method="inclusive")[94]
            cells += [f"{ns / 1_000_000:.3f} ms" for ns in (median(times), p95)]
        lines.append(f"| {kind} | {len(times)} | " + " | ".join(cells) + " | 100 ms |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base", type=Path, help="a package with rattle and std/")
    parser.add_argument("candidate", type=Path, help="the second such package")
    for side in ("base", "candidate"):
        parser.add_argument(f"--{side}-revision", help="compiler revision (default: binary SHA-256)")
    parser.add_argument("--save", type=Path, default=Path("edit_latency.json"),
                        help="where to save the samples (default: edit_latency.json)")
    args = parser.parse_args(argv)
    try:
        result = {
            "host": host(), "flags": FLAGS + INCREMENTAL, "threads": THREADS,
            "base": compiler(args.base, args.base_revision),
            "candidate": compiler(args.candidate, args.candidate_revision),
        }
        measure(args.base.resolve(), args.candidate.resolve(), result)
        args.save.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (Failed, OSError, subprocess.TimeoutExpired) as e:
        print(f"edit_latency: {e}", file=sys.stderr)
        return 2
    print(report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
