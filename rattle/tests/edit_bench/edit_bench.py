#!/usr/bin/env python3
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Times the way from an edit to a program with `rattle build --unproved --incremental`, and compares it with
a baseline.

    edit_bench.py RATTLE [--library FOLDER] [--samples N] [--save FILE] [--baseline FILE]
                  [--threshold PERCENT] [--compiler NAME] [PROGRAM...]

RATTLE is the compiler. Every build is `--unproved`, so nothing here is a theorem. README.md says what the
programs and edits are, how a sample is taken and what was measured.

The exit status is 0 if nothing is slower, 1 if something is, and 2 if there is no measurement: a build
failed, a program does not behave like a fresh build's, or the arguments are wrong.
"""

import argparse
import json
import os
import platform
import random
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "codegen_bench"))

import bench  # noqa: E402  (the summary, the comparison and the baseline's form are its)
import programs  # noqa: E402

Failed = bench.Failed
FLAGS = ["--unproved", "--incremental"]
LIBRARIES = bench.LIBRARIES
KIND = "edit_bench"
SECONDS_BUILDING = 600
SECONDS_RUNNING = 60


def build_command(rattle, library, output, *flags):
    """A build of app.rt, in the current folder, with the standard library from source."""
    command = [str(rattle), "build", "--unproved", *flags, "--library-crates", ",".join(LIBRARIES),
               "--crate-name", "app", "--output", output]
    below = []
    for name in LIBRARIES:
        command.append("%s=%s" % (name, ",".join([str(library / name / "src" / "lib.rt"), *below])))
        below.append(name)
    return command + ["app=app.rt,core,std"]


def environment():
    # Nothing that an earlier run has kept may help this one.
    return dict(os.environ, RATTLE_CACHE="")


class Session:
    """A running `build --incremental` in `folder`. `build()` asks for one build and waits for the answer."""

    def __init__(self, rattle, library, folder):
        self.log = folder / "session.errors"
        with open(self.log, "wb") as log:
            try:
                self.process = subprocess.Popen(
                    build_command(rattle, library, "app", "--incremental"), cwd=folder, env=environment(),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, bufsize=0)
            except OSError as e:
                raise Failed("%s does not start: %s" % (rattle, e))

    def answer(self):
        """Waits for the `ok` of the build that is running."""
        deadline = time.monotonic() + SECONDS_BUILDING
        line = b""
        while not line.endswith(b"\n"):
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.process.stdout], [], [], left)[0]:
                self.fail("gave no answer in %d seconds" % SECONDS_BUILDING)
            more = os.read(self.process.stdout.fileno(), 64)
            if not more:
                self.fail("ended")
            line += more
        if line != b"ok\n":
            self.fail("answered %r" % line.decode(errors="replace"))

    def build(self):
        """The seconds from the request to the answer."""
        start = time.perf_counter()
        try:
            self.process.stdin.write(b"\n")
        except OSError:
            self.fail("takes no request")
        self.answer()
        return time.perf_counter() - start

    def fail(self, what):
        raise Failed("the incremental build %s\n%s" %
                     (what, self.log.read_text(encoding="utf-8", errors="replace")[-4000:]))

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(timeout=SECONDS_RUNNING)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


def behavior(program):
    """What a program does: its status and what it prints."""
    try:
        done = subprocess.run([str(program)], capture_output=True, timeout=SECONDS_RUNNING,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed("%s does not run: %s" % (program, e))
    return done.returncode, done.stdout, done.stderr


def fresh_build(rattle, library, folder):
    """Builds what is in `folder` from nothing, into `fresh`. Returns the seconds that it took."""
    (folder / "fresh").unlink(missing_ok=True)
    start = time.perf_counter()
    try:
        done = subprocess.run(build_command(rattle, library, "fresh"), cwd=folder, env=environment(),
                              capture_output=True, timeout=SECONDS_BUILDING, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed("the fresh build: %s" % e)
    seconds = time.perf_counter() - start
    if done.returncode != 0:
        raise Failed("the fresh build ended with status %d\n%s" %
                     (done.returncode, done.stderr.decode(errors="replace")[-4000:]))
    return seconds


def check(rattle, library, folder, what):
    """Compares the session's program with a fresh build of the same files. Returns what both do, and the
    seconds of the fresh build."""
    seconds = fresh_build(rattle, library, folder)
    got, expected = behavior(folder / "app"), behavior(folder / "fresh")
    if got != expected:
        raise Failed("%s: the incremental build's program gave status %d and %r, and a fresh build's gave "
                     "status %d and %r" % (what, got[0], got[1][-200:], expected[0], expected[1][-200:]))
    if got[0] != 0:
        raise Failed("%s: the program ended with status %d" % (what, got[0]))
    return got, seconds


def write(folder, files, old):
    """Writes the files that differ from `old`, as an editor saves only what was changed."""
    for name, text in files.items():
        if old.get(name) != text:
            (folder / name).write_text(text, encoding="utf-8", newline="\n")


def measure_program(rattle, library, folder, program, samples, chance):
    """{"PROGRAM/EDIT": [milliseconds]}, and under "PROGRAM/fresh" the fresh builds after those edits. One
    session serves all rounds, and the first round is thrown away."""
    base = programs.files(program)
    write(folder, base, {})
    times = {"%s/%s" % (program, edit): [] for edit in [*programs.EDITS, "fresh"]}
    session = Session(rattle, library, folder)
    try:
        session.answer()
        start, _ = check(rattle, library, folder, "%s as it starts" % program)
        for turn in range(samples + 1):
            order = list(programs.EDITS)
            chance.shuffle(order)
            for edit in order:
                what = "%s after the edit of a %s, round %d" % (program, edit, turn)
                changed = programs.files(program, edit, turn)
                write(folder, changed, base)
                seconds = session.build()
                got, fresh = check(rattle, library, folder, what)
                if got == start:
                    raise Failed("%s prints what it did before, so the edit shows nothing" % what)
                if turn > 0:
                    times["%s/%s" % (program, edit)].append(seconds * 1000)
                    times["%s/fresh" % program].append(fresh * 1000)
                # The way back is not timed.
                write(folder, base, changed)
                session.build()
                if behavior(folder / "app") != start:
                    raise Failed("%s: after taking the edit back the program does not do what it did" % what)
    finally:
        session.close()
    return times


def measure(rattle, library, names, samples, seed):
    chance = random.Random(seed)
    times = {}
    for name in names:
        with tempfile.TemporaryDirectory() as folder:
            times.update(measure_program(rattle, library, Path(folder), name, samples, chance))
    return times


def read_baseline(file):
    data = bench.read_baseline(file)
    if data.get("kind") != KIND:
        raise Failed("%s is not a result of edit_bench.py" % file)
    return data


def report(result, baseline, threshold):
    """The table, in Markdown, and what is slower."""
    lines = ["Machine: %s, %d processors, %s. Compiler: %s. Flags: `%s`. %d samples." % (
        result["machine"], result["processors"], result["system"], result["compiler"],
        " ".join(result["flags"]), result["samples"]), ""]
    keys = ("machine", "processors", "system", "flags")
    same_machine = baseline is not None and all(baseline.get(key) == result[key] for key in keys)
    if baseline is not None and not same_machine:
        lines += ["The baseline is of another machine or other flags (%s), so nothing is compared." %
                  ", ".join(str(baseline.get(key)) for key in keys), ""]
    lines += ["| Program and edit | Median ms | Middle half | Baseline | Change |", "|---|---:|---|---:|---|"]
    slower = []
    for name, new in result["workloads"].items():
        old = baseline["workloads"].get(name) if same_machine else None
        cells = ["", "not compared"]
        if old:
            change, verdict = bench.compare(new, old, threshold)
            cells = ["%.2f" % old["median"], "%+.1f%%, %s" % (change, verdict)]
            if verdict == "slower":
                slower.append(name)
        lines.append("| %s | %.2f | %.2f to %.2f | %s | %s |" % (
            name, new["median"], new["low"], new["high"], *cells))
    return "\n".join(lines), slower


def main(argv=None):
    parser = argparse.ArgumentParser(description="Times the way from an edit to a program.")
    parser.add_argument("rattle", type=Path, help="the compiler")
    parser.add_argument("program", nargs="*", help="the programs to build (default: all)")
    parser.add_argument("--library", type=Path, default=HERE.parents[1] / "library",
                        help="the standard library's source (default: this repository's)")
    parser.add_argument("--compiler", default="not named", help="what to call the compiler in the "
                        "result, such as its commit")
    parser.add_argument("--samples", type=int, default=25, help="samples per edit (default: 25)")
    parser.add_argument("--threshold", type=float, default=10.0, help="the percentage that a median may "
                        "move (default: 10)")
    parser.add_argument("--baseline", type=Path, help="a result to compare with")
    parser.add_argument("--save", type=Path, help="write the result to this file")
    parser.add_argument("--seed", type=int, default=1, help="of the order of the edits (default: 1)")
    args = parser.parse_intermixed_args(argv)
    names = list(dict.fromkeys(args.program)) or list(programs.PROGRAMS)
    unknown = sorted(set(names) - set(programs.PROGRAMS))
    if unknown:
        parser.error("no program %s; there are %s" % (", ".join(unknown), ", ".join(programs.PROGRAMS)))
    if args.samples < 5:
        parser.error("--samples has to be 5 or more")
    if not 0 < args.threshold:
        parser.error("--threshold has to be more than 0")
    try:
        # Not resolved: under Bazel these are links into its folders, which the compiler may not follow.
        rattle, library = args.rattle.absolute(), args.library.absolute()
        if not rattle.is_file():
            raise Failed("there is no compiler at %s" % rattle)
        if not (library / "std" / "src" / "lib.rt").is_file():
            raise Failed("%s has no std/src/lib.rt" % library)
        baseline = read_baseline(args.baseline) if args.baseline else None
        times = measure(rattle, library, names, args.samples, args.seed)
    except Failed as e:
        print("edit_bench: %s" % e, file=sys.stderr)
        return 2
    result = {
        "format": bench.FORMAT, "kind": KIND, "machine": bench.processor(),
        "processors": len(os.sched_getaffinity(0)),
        "system": "%s %s" % (platform.system(), platform.machine()), "compiler": args.compiler,
        "flags": FLAGS, "samples": args.samples,
        "workloads": {name: bench.summary(values) for name, values in times.items()}}
    text, slower = report(result, baseline, args.threshold)
    print(text)
    if args.save:
        args.save.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    if slower:
        print("edit_bench: slower than the baseline: %s" % ", ".join(slower), file=sys.stderr)
    return 1 if slower else 0


if __name__ == "__main__":
    sys.exit(main())
