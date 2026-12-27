# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0

"""Host checks that are independent of the Mac that runs them. See build_rattle_intel.py check for the native suite."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_rattle_intel as intel
import check_programs as programs


class IntelHost(unittest.TestCase):
    def host(self, machine="x86_64", translated="", avx2="1", version="15.0"):
        sysctls = {"sysctl.proc_translated": translated, "hw.optional.avx2_0": avx2}
        with patch.object(intel.platform, "system", return_value="Darwin"), \
             patch.object(intel.platform, "machine", return_value=machine), \
             patch.object(intel.platform, "mac_ver", return_value=(version, (), machine)), \
             patch.object(subprocess, "check_output", side_effect=lambda words, **kw: sysctls[words[-1]]):
            intel.require_intel()

    def test_native_host(self):
        self.host()
        self.host(translated="0\n", version="26.0")
        for options in ({"machine": "arm64"}, {"translated": "1\n"}, {"avx2": "0"}, {"version": "14.9"}):
            with self.subTest(options=options), self.assertRaises(SystemExit):
                self.host(**options)

    def test_rejects_different_compilers(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            (out / "stage1").mkdir()
            (out / "stage2").mkdir()
            for compiler in ("stage1/rattle", "stage2/rattle", "rattle"):
                (out / compiler).write_bytes(b"one")
            for compiler in ("stage1/rattle", "stage2/rattle", "rattle"):
                (out / compiler).write_bytes(b"two")
                with self.subTest(compiler=compiler), self.assertRaisesRegex(SystemExit, "both self-hosted stages"):
                    intel.check_host(out, 1)
                (out / compiler).write_bytes(b"one")

    def test_linker_is_only_in_the_intel_host(self):
        compiler, linker = "compiler/cli/rattle", "compiler/backend/x64_macos"
        for target in (None, "x86_64-linux", "arm64-macos", "aarch64-linux"):
            self.assertNotIn(linker, intel.gs.all_crates(compiler, target))
        crates = intel.gs.all_crates(compiler, intel.TARGET)
        self.assertLess(crates.index(linker), crates.index("compiler/cli"))
        self.assertIn("compiler/backend/arm64:arm64_macos", crates)

    def test_interpreter_optimization_is_optional(self):
        # Include a transitive dependency. Its body hash must be available to the linker too.
        deps = {"compiler/cli/rattle": ["compiler/interpreter"], "compiler/interpreter": ["compiler/base"],
                "compiler/base": ["library/core"]}
        commands = {}
        fail = False

        def option(words, flag):
            return words[words.index(flag) + 1]

        def run(words, check=False, **kw):
            commands[words[1], option(words, "--crate-name")] = words
            result = subprocess.CompletedProcess(words, 1 if fail and "-O3" in words else 0)
            if check:
                result.check_returncode()
            Path(option(words, "--output")).touch()
            return result

        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()), \
             patch.object(intel.gs, "deps_of", lambda crate, target: deps.get(crate, [])), \
             patch.object(intel.br, "lossy_casts", return_value=True), patch.object(subprocess, "run", side_effect=run):
            out = Path(folder)
            intel.build_stage("compiler", "linker", out / "default", 1)
            for name in ("core", "base", "interpreter", "rattle"):
                self.assertIn("--baseline", commands["object", name])
                self.assertNotIn(("bodies", name), commands)

            commands.clear()
            intel.build_stage("compiler", "linker", out / "optimized", 1, optimize_interpreter=True)
            self.assertIn(("link", "rattle"), commands)
            self.assertIn("--baseline", commands["object", "rattle"])
            self.assertEqual({name for step, name in commands if step == "bodies"}, {"core", "base", "interpreter"})
            for name in ("core", "base", "interpreter"):
                self.assertEqual(option(commands["bodies", name], "--target"), intel.TARGET)
            for name in ("core", "base"):
                words = commands["object", name]
                self.assertEqual(option(words, "--fuel"), "0")
                self.assertNotIn("--target", words)
            words = commands["object", "interpreter"]
            self.assertIn("-O3", words)
            self.assertIn("--profile", words)
            self.assertEqual(option(words, "--target"), intel.TARGET)
            self.assertEqual([Path(it).name for it in words if it.endswith(".bodies")],
                             ["interpreter.bodies", "core.bodies", "base.bodies"])

            commands.clear()
            fail = True
            with self.assertRaises(subprocess.CalledProcessError):
                intel.build_stage("compiler", "linker", out / "failed", 1, optimize_interpreter=True)
            self.assertNotIn(("link", "rattle"), commands)

    def test_cache_key_includes_target(self):
        with tempfile.TemporaryDirectory() as folder:
            compiler = Path(__file__)
            arm = programs.Builder(compiler, Path(folder), 1)
            mac = programs.Builder(compiler, Path(folder), 1, target=intel.TARGET)
            self.assertNotEqual(arm.identity, mac.identity)

    def test_interpreter_must_run(self):
        label = "//library/std/tests/collections/loose_collections:loose_collections"
        graph = programs.Graph()
        graph.read(label[2:].partition(":")[0])
        checks = programs.checks_of(None, graph.tests[label])
        name = f"{label}_interpreter_test"
        self.assertTrue(callable(checks[name]))
        self.assertIsNone(programs.reason_against(name))
        passed = {"name": name, "result": "ok", "note": "returned 42"}
        with redirect_stdout(StringIO()):
            intel.check_report([passed])
        for report in ([], [passed, passed], [{"name": "another", "result": "ok"}]):
            with self.assertRaises(SystemExit):
                intel.check_report(report)
        for status in ("FAILED", "skipped", "excepted", "stale"):
            with self.subTest(status=status), self.assertRaises(SystemExit):
                intel.check_report([passed | {"result": status}])

    def test_a_timeout_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            builder = programs.Builder(Path(__file__), root, 1, target=intel.TARGET, serial=True)
            test = programs.Test("//app:app", "program_test", {"status": 42})
            crate = programs.Crate(test.label, "//app:main.rt", True, {})
            built = programs.Built(crate, root / "app", "key", [], [])
            with patch.object(builder, "source_step", return_value=root / "app.rtm"), \
                 patch.object(programs, "run_limited", side_effect=subprocess.TimeoutExpired("interpret", 300)) as run:
                with self.assertRaisesRegex(programs.Failure, "300 seconds"):
                    programs.check_interpreter(builder, built, test, root)
                self.assertEqual(run.call_args.args[1], 300)


if __name__ == "__main__":
    unittest.main()
