# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Run with RATTLE pointing to the compiler under test. All project inputs are temporary."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


def mark(key="library.copy", extra="", evidence='contract="copy.result"'):
    return f'#[goal(id="{key}", title="Copy", {evidence}{extra})]'


class Goals(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "lib/src"
        self.src.mkdir(parents=True)
        self.file = self.src / "lib.rt"

    def invoke(self, *args, fails=False):
        command = [os.path.abspath(os.environ["RATTLE"]), *args]
        result = subprocess.run(command, cwd=self.root, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, int(fails), (command, result.stdout, result.stderr))
        if fails:
            self.assertEqual(result.stdout, "")
            return result.stderr
        return result.stdout

    def compile(self, *step, fails=False):
        # A self-contained crate with primitive types needs no standard library checkout.
        self.invoke(*step, "--crate-name", "core", "--library-crates", "core",
                    "--output", "out", self.file, fails=fails)
        if not fails:
            return (self.root / "out").read_bytes()

    def parts(self, *args):
        report = json.loads(self.invoke("goals", "--json", *args))
        self.assertEqual(report["version"], 1)
        return report["parts"]

    def test_erased_before_codegen(self):
        for step in [("interface",), ("object", "--baseline")]:
            method = "pub fn copy(x: u8) -> u8 { x }\n"
            self.file.write_text(method)
            plain = self.compile(*step)
            self.file.write_text(mark() + "\n" + method)
            self.assertEqual(self.compile(*step), plain)

    def test_keeps_real_test_and_method(self):
        test = "#[test]\nfn works() {}\n"
        self.file.write_text(test)
        plain = self.compile("test-list", "--tests")
        self.assertIn(b"core::works", plain)
        self.file.write_text(mark(evidence='test="works"') + "\n" + test)
        self.assertEqual(self.compile("test-list", "--tests"), plain)
        self.file.write_text("struct A;\nimpl A {\n" + mark() + "\nfn measure() {}\n}")
        self.compile("interface")
        part, = self.parts()
        self.assertEqual(part["item"], "measure")

    def test_root_package_and_ignored_outputs(self):
        for path in ("build", "rattle/build", "bazel-bin", "target", ".cache", "node_modules"):
            ignored = self.root / path / "src/lib.rt"
            ignored.parent.mkdir(parents=True)
            ignored.write_text("#[goal]")
        self.file.write_text(mark() + "\nfn copy() {}")
        part, = self.parts("lib", "--package", ".")
        self.assertEqual((part["file"], part["package"]), ("src/lib.rt", "."))
        self.assertEqual(self.parts()[0]["file"], "lib/src/lib.rt")

    def test_standalone_declarations_are_owned_by_the_package(self):
        pkg = self.root / "ui"
        pkg.mkdir()
        source = "pub trait Outstanding {\n" + mark(extra=', gate="excluded"') + "\nfn hold();\n}\n"
        (pkg / "goals.rt").write_text(source)
        (pkg / "menu.goals.rt").write_text(source.replace("library.copy", "menu.close"))
        (pkg / "unused.rt").write_text("#[goal]")
        (self.root / "goals.rt").write_text(source.replace("library.copy", "root.index"))
        parts = self.parts("--package", "ui")
        self.assertEqual([part["id"] for part in parts], ["library.copy", "menu.close"])
        self.assertTrue(all(p["gate"] == "excluded" and p["scope"] == [] for p in parts))
        self.assertEqual(self.parts("--package", ".")[0]["id"], "root.index")
        self.file.write_text(source)
        self.compile("interface")
        self.assertIn("duplicate goal", self.invoke("goals", "--check", fails=True))

    def test_invalid_marks_fail_both_readers(self):
        for form in [
            "#[goal]", '#[goal = "work"]', '#[goal(id="a.b", title="t")]',
            mark("no_part"), mark("a.b.2"), mark("small.other"), mark("a.$"),
            mark(extra=', title="twice"'), mark(extra=", priority=100"),
            mark(extra=', priority="1"'), mark(extra=', gate="done"'),
            mark(extra=', scope="../outside"'), mark(extra=', scope="/escape"'),
            mark(extra=', needs="a.b, a.b"'), mark(extra=', status="proved"'),
            mark(extra=', test="fake"'), mark(evidence='test=""'),
            mark(evidence="test=some_call()"),
        ]:
            with self.subTest(form=form):
                self.file.write_text(form + "\nfn sample() {}")
                self.compile("interface", fails=True)
                self.assertIn("lib/src/lib.rt:1", self.invoke("goals", "--check", fails=True))
        self.file.write_text(mark() + "\nstruct Wrong;")
        self.compile("interface", fails=True)
        self.assertIn("function", self.invoke("goals", fails=True))

    def test_syntax_not_text_search(self):
        self.file.write_text('''// #[goal(id="bad")]
/* #[goal] */
macro_rules! sample { () => { #[goal] fn f() {} }; }
fn quiet() { let s = r#"#[goal]"#; }
mod nested {
    struct A;
    impl A {
        #[goal(title=r#"Check "it" | <a>"#, id="a.b", priority=99,
               size="large", test="touch INJECTED", gate="person")]
        fn measure() {}
    }
}
''')
        (self.root / "alias").symlink_to(self.root)
        (self.src / "duplicate.rt").symlink_to(self.file)
        (self.src / "ignored.rs").write_text("#[goal]")
        part, = self.parts()
        self.assertEqual((part["item"], part["line"], part["title"]), ("measure", 8, 'Check "it" | <a>'))
        self.assertEqual(part["scope"], ["lib/src/lib.rt"])
        self.assertEqual(part["gate"], "person")
        self.assertEqual(part["size"], "large")
        self.assertEqual(part["kind"], "test")
        self.assertEqual(part["evidence"], "touch INJECTED")
        table = self.invoke("goals")
        self.assertIn(r'\| \<a\>', table)
        self.assertIn("./lib/src/lib.rt#L8", table)
        self.assertFalse((self.root / "INJECTED").exists())

    def test_priority_dependencies_filter_and_move(self):
        self.file.write_text(mark(extra=', priority=4, scope="lib/**, docs/file.md"') + "\nfn foo() {}")
        caller = self.root / "client/src/main.windows.rt"
        caller.parent.mkdir(parents=True)
        caller.write_text(mark("small.G-012", ', needs="library.copy", priority=0, gate="paused"')
                          + "\n" + mark("client.other") + "\nfn call() {}")
        before = self.parts()
        self.assertEqual([p["id"] for p in before], ["small.G-012", "library.copy", "client.other"])
        self.assertEqual(before[1]["scope"], ["lib/**", "docs/file.md"])
        self.assertEqual(before[0]["claim"], "claim.small.G-012")
        self.assertEqual(before[0]["needs"], ["library.copy"])
        self.assertEqual(self.parts("--package", "client"), [before[0], before[2]])
        self.assertEqual(self.invoke("goals", "--check"), "")
        self.assertEqual(self.invoke("goals"), self.invoke("goals", "--markdown"))
        self.assertEqual(self.parts(), before)
        self.file.rename(self.src / "new.rt")
        self.assertEqual(self.parts()[1]["claim"], "claim.library.copy")

    def test_reject_broken_graph_before_filtering(self):
        for other, error in [(mark(), "duplicate"), (mark("b.c"), "unknown"),
                             (mark("b.d", ', needs="library.copy"'), "cycle")]:
            self.file.write_text(mark(extra=', needs="b.d"') + "\nfn a() {}\n" + other + "\nfn b() {}")
            self.assertIn(error, self.invoke("goals", "--json", "--package", "elsewhere", fails=True))

    def test_empty_and_usage(self):
        self.assertEqual(self.parts(), [])
        self.invoke("goals", "--bad", fails=True)
        self.invoke("goals", "--package", fails=True)
        self.invoke("goals", "--markdown", "--json", fails=True)
        self.invoke("goals", "missing-root", fails=True)


if __name__ == "__main__":
    unittest.main()
