# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Run from rattle/ with python3 -B -m unittest discover -s tests/unproved."""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import edit_latency as bench

HOST = {"name": "box", "system": "Linux-x86_64", "cpu": "processor"}


class MeasurementTests(unittest.TestCase):
    def test_report_uses_each_series_in_ms(self):
        def series(offset):
            return [(offset + i) * 1_000_000 for i in range(50, 0, -1)]

        text = bench.report({
            "host": HOST, "flags": ["--unproved", "--incremental"],
            "base": {"revision": "old", "samples_ns": {"body": series(0), "constant": series(10)}},
            "candidate": {"revision": "new", "samples_ns": {"body": series(100), "constant": series(200)}},
        })
        self.assertIn("| body | 50 | 25.500 ms | 47.550 ms | 125.500 ms | 147.550 ms | 100 ms |", text)
        self.assertIn("| constant | 50 | 35.500 ms | 57.550 ms | 225.500 ms | 247.550 ms | 100 ms |", text)

    def test_all_50_pairs_change_the_exit_status(self):
        files = bench.sources()
        plan = list(bench.edits(files))
        self.assertEqual(len(plan), 100)
        self.assertEqual([e[-1] for e in plan], [26, 28, 27, 25] * 25)
        for i, (turn, kind, name, text, _) in enumerate(plan):
            self.assertEqual(turn, i // 2)
            self.assertEqual((kind, name), [("body", "app.rt"), ("constant", "mid.rt")][i % 2])
            self.assertNotEqual(files[name], text)
            files[name] = text
        self.assertEqual(files, bench.sources())

    def test_clock_brackets_the_request_and_its_complete_reply(self):
        events = []
        ticks = iter([100, 153])

        def clock():
            events.append("clock")
            return next(ticks)

        server = mock.Mock()
        server.stdin.write.side_effect = events.append
        parts = iter([b"o", b"k\n"])

        def read(size):
            part = next(parts)
            events.append(part)
            return part

        server.stdout.read.side_effect = read
        with mock.patch.object(bench.time, "perf_counter_ns", clock), \
                mock.patch.object(bench.select, "select", return_value=([server.stdout], [], [])):
            self.assertEqual(bench.request(server, io.BytesIO()), 53)
        self.assertEqual(events, ["clock", b"\n", b"o", b"k\n", "clock"])

    def test_wait_is_bounded_even_for_a_partial_line(self):
        with mock.patch.object(bench.select, "select", side_effect=[([1], [], []), ([], [], [])]):
            with self.assertRaisesRegex(bench.Failed, "timeout"):
                bench.reply(io.BytesIO(b"ok"), io.BytesIO())

    def test_unsupported_host(self):
        for system, machine in (("Darwin", "x86_64"), ("Linux", "aarch64")):
            with self.subTest(system=system), mock.patch.object(bench.platform, "system", return_value=system), \
                    mock.patch.object(bench.platform, "machine", return_value=machine):
                with self.assertRaisesRegex(bench.Failed, "x86-64 Linux"):
                    bench.host()


# A stand-in compiler reads the real sources. It logs calls so the test can check the
# two sessions, fresh builds and command lines without depending on machine speed.
COMPILER = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

package = Path(__file__).parent
args = sys.argv[1:]
incremental = "--incremental" in args
output = Path(args[args.index("--output") + 1])
fault = (package / "fault").read_text() if package.name == "candidate" else ""
if incremental and fault == "startup":
    print("failed", flush=True)
    sys.exit(1)

def build():
    status = 25 + ("it.value + 1" in Path("app.rt").read_text()) + 2 * ("twice(3)" in Path("mid.rt").read_text())
    with (package.parent / "trace").open("a") as log:
        print(json.dumps([package.name, str(Path.cwd()), args, status, os.environ["RATTLE_CACHE"]]), file=log)
    if status == 26:
        if incremental and fault == "eof":
            sys.exit(0)
        if incremental and fault == "failed":
            print("bad edit", file=sys.stderr)
            print("failed", flush=True)
            sys.exit(1)
        if not incremental and fault == "build":
            sys.exit(7)
        if not incremental and fault == "missing":
            sys.exit(0)
        if fault in ("both", "warm" if incremental else "fresh"):
            status = 25
    output.write_text("#!/bin/sh\nexit %d\n" % status)
    output.chmod(0o700)
    if incremental:
        print("ok", flush=True)

build()
if incremental:
    for request in sys.stdin:
        assert request == "\n"
        build()
    if fault == "shutdown":
        sys.exit(8)
    if fault == "extra":
        print("ok")
"""


@unittest.skipIf(sys.platform == "win32", "the stand-in programs are shell scripts")
class HarnessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="two packages ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("base", "candidate"):
            folder = self.root / name
            (folder / "std").mkdir(parents=True)
            (folder / "std/core.rti").touch()
            (folder / "rattle").write_text(COMPILER)
            (folder / "rattle").chmod(0o700)
        self.saved = self.root / "result.json"

    def run_pair(self, fault="", code=0):
        # Two rounds visit all four states. Fixed ticks include samples above the target.
        ticks = [i * 1_000_000_000 + v for i in range(1, 9) for v in (0, i * 100_000_000)]
        out, err = io.StringIO(), io.StringIO()
        (self.root / "candidate/fault").write_text(fault)
        with mock.patch.object(bench, "ROUNDS", 2), \
                mock.patch.object(bench, "host", return_value=HOST), \
                mock.patch.object(bench.time, "perf_counter_ns", side_effect=ticks), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            actual = bench.main([str(self.root / "base"), str(self.root / "candidate"),
                                 "--base-revision", "old", "--candidate-revision", "new",
                                 "--save", str(self.saved)])
        self.assertEqual(actual, code, err.getvalue())
        if code:
            self.assertFalse(self.saved.exists())
            self.assertEqual(out.getvalue(), "")
        return out.getvalue(), err.getvalue()

    def test_matched_sessions_and_saved_samples_exclude_startup(self):
        out, _ = self.run_pair()
        result = json.loads(self.saved.read_text())
        self.assertEqual(out, bench.report(result) + "\n")
        self.assertEqual((result["host"], result["threads"]), (HOST, 1))
        self.assertEqual([result[s]["revision"] for s in ("base", "candidate")], ["old", "new"])
        self.assertEqual(result["base"]["samples_ns"], {
            "body": [100_000_000, 600_000_000], "constant": [300_000_000, 800_000_000]})
        self.assertEqual(result["candidate"]["samples_ns"], {
            "body": [200_000_000, 500_000_000], "constant": [400_000_000, 700_000_000]})
        flags = ["--unproved", "--target", "x86_64-linux", "--threads", "1", "--crate-name", "app"]
        self.assertEqual(result["flags"], [*flags, "--incremental", "--output", "app"])
        calls = [json.loads(line) for line in (self.root / "trace").read_text().splitlines()]
        self.assertEqual([c[0] for c in calls[::2]], ["base", "candidate"] * 3 + ["candidate", "base"] * 2)
        self.assertNotEqual(calls[0][1], calls[2][1])
        for side in ("base", "candidate"):
            rows = [c for c in calls if c[0] == side]
            folder = Path(rows[0][1])
            self.assertFalse(folder.exists())
            self.assertEqual([c[3] for c in rows], [25, 25, 26, 26, 28, 28, 27, 27, 25, 25])
            for i, (_, cwd, args, _, cache) in enumerate(rows):
                self.assertEqual((Path(cwd), Path(cache).resolve().parent), (folder, folder))
                crates = ["core=" + str(self.root / side / "std/core.rti"), "low=low.rt,core",
                          "mid=mid.rt,core,low", "app=app.rt,core,mid"]
                output = ["--output", "fresh"] if i % 2 else ["--incremental", "--output", "app"]
                self.assertEqual(args, ["build", *flags, *crates, *output])

    def test_unnamed_revision_is_the_compiler_digest(self):
        data = bench.compiler(self.root / "base", None)
        digest = hashlib.sha256(COMPILER.encode()).hexdigest()
        self.assertEqual((data["revision"], data["sha256"]), ("sha256 " + digest, digest))

    def test_no_report_or_samples_on_invalid_run(self):
        for fault, error in [("startup", "expected ok"), ("eof", "expected ok"), ("failed", "bad edit"),
                             ("build", "fresh build failed (7)"), ("missing", "fresh"),
                             ("warm", "incremental gave 25, fresh gave 26"),
                             ("fresh", "incremental gave 26, fresh gave 25"),
                             ("both", "expected exit status 26"), ("shutdown", "status 8"),
                             ("extra", "extra reply")]:
            with self.subTest(fault=fault):
                _, err = self.run_pair(fault, code=2)
                self.assertIn(error, err)

    def test_package_needs_its_own_library(self):
        (self.root / "candidate" / "std/core.rti").unlink()
        _, err = self.run_pair(code=2)
        self.assertIn("has no std/core.rti", err)
        self.assertFalse((self.root / "trace").exists())


if __name__ == "__main__":
    unittest.main()
