#!/usr/bin/env python3
"""Tests of new_tests.py."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# By path, since `python3 -I` doesn't search the folder of the script.
SPEC = importlib.util.spec_from_file_location("new_tests", HERE / "new_tests.py")
new_tests = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(new_tests)

OLD = """load("//bazel:logic.bzl", "logic_test")

package(default_visibility = ["//visibility:private"])

exports_files(["a.sh"])

filegroup(name = "core")

[
    logic_test(name = name, args = args)
    for name, args in [
        ("pair_test", []),
        ("pair.baseline_test", ["--baseline"]),
    ]
]

logic_test(name = "old_test", data = glob(["old/**"]))
"""


class Names(unittest.TestCase):
    def test_reads_calls_and_lists(self):
        self.assertEqual(new_tests.names(OLD), ["core", "pair_test", "pair.baseline_test", "old_test"])
        self.assertEqual(new_tests.names('[sh_test(name = it) for it in ["a", "b"]]'), ["a", "b"])

    def test_comments_texts_and_constants_give_no_name(self):
        self.assertEqual(new_tests.names('"""name = "a" """\n# logic_test(name = "b")\nTAGS = ["name"]\n'), [])

    def test_refuses_what_it_cant_work_out(self):
        for source in [
            'logic_test(name = "a" + "_test")',
            'logic_test(name = NAME)',
            'logic_test(program = "a.sh")',
            'logic_test(**{"name": "a"})',
            'native.sh_test(name = "a")',
            '[logic_test(name = it + "_test") for it in ["a"]]',
            '[logic_test(name = it) for it in MORE]',
            '[logic_test(name = it) for it in ["a"] if it]',
            '[logic_test(name = a) for it in ["a"] for a in [it]]',
            '[logic_test(name = a) for a, b in ["ab"]]',
            '[logic_test(name = "a")]',
            'A = logic_test(name = "a")',
            'def f():\n    pass',
            'logic_test(',
            'logic_test(name = "a")\0',
        ]:
            with self.subTest(source=source), self.assertRaises(new_tests.Unknown):
                new_tests.names(source)


class Script(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.env = {name: it for name, it in os.environ.items() if not name.startswith("GIT_")}
        self.env |= {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        self.git("init", "--quiet")
        self.write(OLD)
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--quiet", "-m", "c")

    def git(self, *words):
        subprocess.run(["git", *words], cwd=self.folder, env=self.env, check=True, capture_output=True)

    def write(self, text):
        path = self.folder / new_tests.SHARED
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_on(self, *words):
        words = [sys.executable, "-I", HERE / "new_tests.py", *words]
        done = subprocess.run(words, cwd=self.folder, env=self.env, capture_output=True, text=True)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def test_passes_if_old_entries_change_or_go(self):
        self.write(OLD.replace('["--baseline"]', "[]").replace('logic_test(name = "old_test", data = glob(["old/**"]))', ""))
        self.assertEqual(self.run_on("HEAD"), (0, ""))

    def test_names_the_folder_of_a_new_entry(self):
        self.write(OLD + 'logic_test(name = "shifts_test")\n')
        status, said = self.run_on("HEAD")
        self.assertEqual(status, 1)
        self.assertIn("shifts_test belongs in rattle/tests/unproved/shifts/", said)
        self.assertNotIn("old_test", said)

    def test_fails_without_the_base_or_its_file(self):
        for words in [(), ("0" * 40,), ("--all",)]:
            with self.subTest(words=words):
                self.assertNotEqual(self.run_on(*words)[0], 0)
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--quiet", "--allow-empty", "-m", "c")
        self.git("rm", "--quiet", "--cached", new_tests.SHARED)
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--quiet", "-m", "c")
        self.assertEqual(self.run_on("HEAD")[0], 1)

    def test_fails_without_the_file_in_the_checkout(self):
        (self.folder / new_tests.SHARED).unlink()
        self.assertEqual(self.run_on("HEAD")[0], 1)


if __name__ == "__main__":
    unittest.main()
