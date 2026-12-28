# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Runs edit_bench.py with a real compiler for a few rounds, and checks what it makes of the result. No time
decides anything here.

    python3 -B edit_bench_test.py RATTLE
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import edit_bench
import programs

# Not resolved, as in edit_bench.py.
RATTLE = None
LIBRARY = Path(__file__).absolute().parents[2] / "library"
SAMPLES = 5


class CompilerTest(unittest.TestCase):
    def test_every_edit_is_measured_saved_and_compared(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = Path(folder) / "saved.json"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = edit_bench.main([str(RATTLE), "--library", str(LIBRARY), "--samples", str(SAMPLES),
                                          "--save", str(saved)])
            print(out.getvalue())
            self.assertEqual(status, 0)
            result = edit_bench.read_baseline(saved)
        self.assertEqual(set(result["workloads"]), {
            "%s/%s" % (program, edit)
            for program in ("small", "larger") for edit in ("constant", "body", "function", "fresh")})
        text, slower = edit_bench.report(result, result, 10)
        self.assertEqual((text.count("+0.0%, same"), slower), (8, []))

    def test_a_program_that_differs_from_a_fresh_build_is_not_timed(self):
        # The session is asked nothing after an edit, so its program is that of the files before it.
        with mock.patch.object(edit_bench.Session, "build", lambda self: 0.001):
            with self.assertRaisesRegex(edit_bench.Failed, "and a fresh build's gave"):
                edit_bench.measure(RATTLE, LIBRARY, ["small"], SAMPLES, 1)

    def test_a_failed_build_is_no_measurement(self):
        with mock.patch.dict(programs.PROGRAMS, small=lambda edit, turn: {"app.rt": "fn main() { no }\n"}):
            with self.assertRaisesRegex(edit_bench.Failed, "answered 'failed"):
                edit_bench.measure(RATTLE, LIBRARY, ["small"], SAMPLES, 1)


class ReportTest(unittest.TestCase):
    def result(self, median, **other):
        summary = {"median": median, "low": median, "high": median}
        return {"format": 1, "kind": "edit_bench", "machine": "one", "processors": 8, "system": "Linux x86_64",
                "compiler": "not named", "flags": edit_bench.FLAGS, "samples": 5,
                "workloads": {"small/body": summary}, **other}

    def test_slower_is_named_and_another_machine_is_not_compared(self):
        text, slower = edit_bench.report(self.result(12), self.result(10), 10)
        self.assertIn("+20.0%, slower", text)
        self.assertEqual(slower, ["small/body"])
        for other in ({"machine": "two"}, {"processors": 4}):
            text, slower = edit_bench.report(self.result(12), self.result(10, **other), 10)
            self.assertIn("nothing is compared", text)
            self.assertEqual(slower, [])

    def test_a_result_of_another_benchmark_is_no_baseline(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "other.json"
            other = self.result(1)
            del other["kind"]
            file.write_text(json.dumps(other), encoding="utf-8")
            with self.assertRaisesRegex(edit_bench.Failed, "not a result of edit_bench.py"):
                edit_bench.read_baseline(file)


if __name__ == "__main__":
    RATTLE = Path(sys.argv.pop(1)).absolute()
    unittest.main()
