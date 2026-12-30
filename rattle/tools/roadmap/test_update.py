# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Exercise the checked-in views and the pilot comparison with the actual compiler."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

module = runpy.run_path(str(Path(__file__).with_name("update.py")))
update = module["update"]
compiler = Path(os.environ.get("RATTLE", module["ROOT"] / "rattle/build/rattle")).resolve()


class Roadmap(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.mark = self.root / "parser/src/lib.rt"
        self.mark.parent.mkdir(parents=True)
        self.mark.write_text('''#[goal(id="parse.span", title="Report span", gate="person", priority=9,
       scope="parser/**", test="span_error")]
fn report() {}
''')
        self.crate = self.root / "rattle/goals/parse"
        src = self.crate / "src"
        src.mkdir(parents=True)
        (self.crate.parent / "SETTINGS").write_text("order: priority\n")
        (self.crate / "BUILD.bazel").write_text('rattle_library(unproved=["span"])\n')
        (src / "lib.rt").write_text("pub const PRIORITY: u32 = 9;\npub mod span; // a person\n")
        (src / "span.rt").write_text('//! Scope: parser/**\npub fn tested() {\n    todo!("span_error")\n}\n')
        self.roadmap = self.root / "ROADMAP.md"
        self.index = self.root / "roadmap.json"
        update(self.root, compiler, check=False, compare_legacy=True)

    def test_check_is_read_only_and_generation_is_repeatable(self):
        expected = self.index.read_bytes()
        self.assertEqual(json.loads(expected)["parts"][0]["claim"], "claim.parse.span")
        self.assertIn("parse.span", self.roadmap.read_text())
        self.index.write_text("old")
        with self.assertRaisesRegex(ValueError, "roadmap.json"):
            update(self.root, compiler, check=True, compare_legacy=True)
        self.assertEqual(self.index.read_text(), "old")
        update(self.root, compiler, check=False, compare_legacy=True)
        self.assertEqual(self.index.read_bytes(), expected)
        update(self.root, compiler, check=True, compare_legacy=True)

    def test_reject_drift_and_keep_both_views(self):
        original = self.mark.read_text()
        before = self.index.read_bytes(), self.roadmap.read_bytes()
        for old, new, error in [
            ("person", "open", "gate"), ("parse.span", "parse.another", "IDs differ"),
            ("span_error", "other_test", "evidence"), ("priority=9", "priority=0", "priority"),
            ("parser/**", "other/**", "scope"), ("test=", "contract=", "kind"),
        ]:
            with self.subTest(field=error):
                self.mark.write_text(original.replace(old, new))
                with self.assertRaisesRegex(ValueError, error):
                    update(self.root, compiler, check=False, compare_legacy=True)
                self.assertEqual((self.index.read_bytes(), self.roadmap.read_bytes()), before)
        self.mark.write_text("#[goal]\nfn report() {}")
        with self.assertRaises(subprocess.CalledProcessError):
            update(self.root, compiler, check=False, compare_legacy=False)
        self.assertEqual((self.index.read_bytes(), self.roadmap.read_bytes()), before)

    def test_refuse_unreviewed_legacy_changes(self):
        (self.crate / "BUILD.bazel").write_text("rattle_library(unproved=[])\n")
        with self.assertRaisesRegex(ValueError, "disagree"):
            update(self.root, compiler, check=True, compare_legacy=True)
        (self.crate / "BUILD.bazel").write_text('rattle_library(unproved=["span"])\n')
        (self.crate / "src/span.rt").write_text('//! Scope: parser/**\npub fn span() {\n    todo!()\n}\n')
        with self.assertRaisesRegex(ValueError, "contract comparison"):
            update(self.root, compiler, check=True, compare_legacy=True)

    def test_repository_goals_and_excluded_contract(self):
        (self.root / "rattle/goals").rename(self.root / "goals")
        src = self.root / "goals/parse/src"
        (src / "lib.rt").write_text("pub const PRIORITY: u32 = 9; // not read\npub mod span;\n")
        (src / "span.rt").write_text('pub fn span()\n    ensures { True }\n{\n    todo!("span")\n}\n')
        self.mark.write_text('''#[goal(id="parse.span", title="Span", gate="excluded", priority=9,
       contract="goals/parse/src/span.rt#span")]
fn report() {}
''')
        update(self.root, compiler, check=False, compare_legacy=True)
        self.mark.write_text(self.mark.read_text().replace("#span", "#other"))
        with self.assertRaisesRegex(ValueError, "evidence"):
            update(self.root, compiler, check=False, compare_legacy=True)

    def test_small_list_is_compared_when_supplied(self):
        small = self.root / "small.goals.rt"
        small.write_text('''#[goal(id="small.G-012", title="Coverage", test="tests/check", scope="tests/**",
       gate="paused", size="small")]
fn coverage() {}
''')
        source = self.root / "GOALS.md"
        source.write_text("## G-012: Coverage\n- status: paused\n- check: `tests/check`\n- scope: tests/**\n")
        update(self.root, compiler, check=False, compare_legacy=True, small_list=source)
        source.write_text(source.read_text().replace("paused", "done"))
        with self.assertRaisesRegex(ValueError, "IDs differ"):
            update(self.root, compiler, check=False, compare_legacy=True, small_list=source)


if __name__ == "__main__":
    unittest.main()
