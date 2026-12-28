#!/usr/bin/env python3
"""The check of goal G-013: a new test of builds gets a folder of its own.

Run it at the top of a checkout. It runs the checkout's new_tests.py on repositories of its own, and the step of ci.yml
that calls it with a stand-in for `python3`. It needs git, bash and PyYAML, and no network.
"""

import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
SHARED = "rattle/tests/unproved/BUILD.bazel"
SCRIPT, TESTS = ".github/scripts/new_tests.py", ".github/scripts/test_new_tests.py"
SHIM = r'''#!/bin/sh
case "$*" in
*/test_new_tests.py*) echo "tests $*" >> "$CALLS"; exit "$TESTS_STATUS" ;;
*/new_tests.py*) echo "script $*" >> "$CALLS"; exit "$SCRIPT_STATUS" ;;
esac
[ "$1" != - ] || cat > /dev/null
exit 0
'''


class Wrong(Exception):
    pass


def need(what, message):
    if not what:
        raise Wrong(message)


def rule(name, more=""):
    return f'\nlogic_test(\n    name = "{name}",\n    size = "small",\n    compiler = "//bazel:rattle",\n    data = [":core"],\n    program = "x.sh",\n{more})\n'


def many(*rows):
    listed = "".join(f"        {it},\n" for it in rows)
    return ("\n[\n    logic_test(\n        name = name,\n        args = args,\n        compiler = \"//bazel:rattle\",\n        program = \"x.sh\",\n    )\n"
            f"    for name, args in [\n{listed}    ]\n]\n")


HEAD = 'load("//bazel:logic.bzl", "logic_test")\n\nfilegroup(\n    name = "core",\n    srcs = ["//library/core"],\n)\n'
ROWS = ['("pair_test", [])', '("pair.baseline_test", ["--baseline"])']
OLD = HEAD + many(*ROWS) + rule("old_test") + rule("other_test")
EXACT = [
    # What is refused, the file afterwards, and the names that the message has to give.
    ("a new entry at the end", OLD + rule("fresh_test"), ["fresh_test"]),
    ("a new entry in the middle", HEAD + rule("fresh_test") + OLD.removeprefix(HEAD), ["fresh_test"]),
    ("two new entries", OLD + rule("fresh_test") + rule("zebra_test"), ["fresh_test", "zebra_test"]),
    ("a new name in an old list", OLD.replace(ROWS[1] + ",\n", ROWS[1] + ',\n        ("pair.third_test", ["--x"]),\n'), ["pair.third_test"]),
    ("a new list", OLD + many('("fresh_test", [])'), ["fresh_test"]),
    ("a new entry in single quotes and on one line", OLD + "\nlogic_test(program = 'x.sh', name = 'fresh_test')\n", ["fresh_test"]),
    ("a new entry of another rule", OLD + '\nload("//tests:defs.bzl", "program_test")\n\nprogram_test(\n    name = "fresh",\n)\n', ["fresh"]),
    ("a new entry in place of an old one", OLD.replace(rule("old_test"), rule("fresh_test")), ["fresh_test"]),
]
REFUSED = [
    ("a name that is put together", OLD + '\nlogic_test(\n    name = "fresh" + "_test",\n    program = "x.sh",\n)\n'),
    ("names that a list puts together", OLD + '\n[logic_test(name = it + "_test", program = "x.sh") for it in ["fresh"]]\n'),
    ("names from a variable", OLD + '\nMORE = ["fresh_test"]\n\n[logic_test(name = it, program = "x.sh") for it in MORE]\n'),
    ("a call that gives no name", OLD + '\nlogic_test(**{"name": "fresh_test", "program": "x.sh"})\n'),
    ("a file that can't be read", OLD + "\nlogic_test(\n"),
]
PASSES = [
    ("nothing changed", OLD),
    ("an old entry changed", OLD.replace('"old_test",\n    size = "small"', '"old_test",\n    size = "large",\n    tags = ["runs_program"]')),
    ("an old entry in an old list changed", OLD.replace('["--baseline"]', '["--baseline", "--more"]')),
    ("an old entry went", OLD.replace(rule("old_test"), "")),
    ("the old entries in another order", HEAD + rule("other_test") + rule("old_test") + many(*ROWS)),
    ("an old entry written out of its list", HEAD + many(ROWS[0]) + rule("pair.baseline_test") + rule("old_test") + rule("other_test")),
    ("a comment and a text that look like an entry", OLD.replace('size = "small"', 'size = "small",\n    env = {"X": \'name = "text_test"\'}', 1) + '\n# name = "comment_test",\n# logic_test(name = "comment_test")\n'),
    ("a file for the folders below", OLD + '\nexports_files(["incremental.sh"])\n'),
    ("a right to see core", OLD.replace('srcs = ["//library/core"],', 'srcs = ["//library/core"],\n    visibility = ["//tests/unproved:__subpackages__"],')),
]


class Repository:
    def __init__(self, folder):
        self.folder = folder
        kept = ("GH_", "GITHUB_", "GIT_", "PYTHON")
        self.env = {name: it for name, it in os.environ.items() if not name.startswith(kept)} | {
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "HOME": str(folder), "LC_ALL": "C.UTF-8"}
        for it in ("AUTHOR", "COMMITTER"):
            self.env |= {f"GIT_{it}_NAME": "t", f"GIT_{it}_EMAIL": "t@example.invalid", f"GIT_{it}_DATE": "1700000000 +0000"}
        self.git("init", "--quiet", "-b", "main")
        self.put({SCRIPT: (ROOT / SCRIPT).read_text(encoding="utf-8"), SHARED: OLD, "rattle/tests/unproved/x.sh": "#!/bin/sh\n"})
        self.base = self.commit()

    def git(self, *words):
        return subprocess.run(["git", "-C", self.folder, *words], check=True, capture_output=True, text=True, env=self.env).stdout.strip()

    def put(self, files):
        for name, text in files.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def pull(self, files, base=None):
        """The commit that CI tests for a pull request, which has the base as its first parent. Then new_tests.py on it."""
        self.git("checkout", "--quiet", "--detach", base or self.base)
        self.put(files)
        self.commit()
        return self.run("HEAD^1")

    def run(self, *words):
        done = subprocess.run([sys.executable, "-I", SCRIPT, *words], cwd=self.folder, capture_output=True, text=True, env=self.env, timeout=900)
        return done.returncode, done.stdout + done.stderr


def behaves(folder):
    it = Repository(folder)
    for what, text, names in EXACT:
        status, said = it.pull({SHARED: text})
        need(status, f"it lets through {what}")
        for name in names:
            need(f"rattle/tests/unproved/{name.removesuffix('_test')}/" in said, f"for {what}, it doesn't say that the test belongs in rattle/tests/unproved/{name.removesuffix('_test')}/, but: {said[-300:]}")
            need(re.search(rf"(?<![\w.]){re.escape(name)}(?![\w.])", said), f"for {what}, it doesn't name {name}")
        for old in ("old_test", "other_test", "pair_test", "pair.baseline_test"):
            need(not re.search(rf"(?<![\w.]){re.escape(old)}(?![\w.])", said), f"for {what}, it also blames the old entry {old}")
        need("Traceback" not in said, f"for {what}, it ends in a traceback")
    for what, text in REFUSED:
        status, said = it.pull({SHARED: text})
        need(status, f"it lets through {what}")
        need("Traceback" not in said, f"for {what}, it ends in a traceback")
    for what, text in PASSES:
        status, said = it.pull({SHARED: text})
        need(status == 0, f"it refuses this: {what}. It says: {said[-300:]}")
    own = 'load("//bazel:logic.bzl", "logic_test")\n' + rule("fresh_test").replace(":core", "//tests/unproved:core")
    status, said = it.pull({"rattle/tests/unproved/fresh/BUILD.bazel": own, "rattle/tests/unproved/fresh/fresh.sh": "#!/bin/sh\n"})
    need(status == 0, f"it refuses a new test in a folder of its own: {said[-300:]}")

    # It compares with the commit that it is given. What the base has is old, also what landed a moment ago.
    status, _ = it.pull({SHARED: OLD + rule("landed_test")})
    landed = it.git("rev-parse", "HEAD")
    status, said = it.pull({SHARED: OLD + rule("landed_test", '    tags = ["x"],\n')}, base=landed)
    need(status == 0, f"it refuses a change of an entry that the base has: {said[-300:]}")
    status, said = it.pull({SHARED: OLD}, base=landed)
    need(status == 0, "it refuses that an entry goes")
    status, said = it.pull({SHARED: OLD + rule("landed_test")})
    need(status, "it doesn't compare with the commit that it is given")
    it.git("checkout", "--quiet", "--detach", it.base)
    status, _ = it.run("0" * 40)
    need(status, "with a base that doesn't exist, it says that all is well")
    status, _ = it.run()
    need(status, "without a base, it says that all is well")


def calls(node):
    return [it for it in ast.walk(node) if isinstance(it, ast.Call) and isinstance(it.func, ast.Name)]


def given(call):
    return {it.arg: it.value for it in call.keywords}


def files(folder):
    # The real file, on which it is meant to run.
    text = (ROOT / SHARED).read_text(encoding="utf-8")
    tree = ast.parse(text)
    core = [given(it) for it in calls(tree) if it.func.id == "filegroup" and "name" in given(it) and ast.literal_eval(given(it)["name"]) == "core"]
    need(len(core) == 1, f"{SHARED} doesn't have the filegroup core once")
    seen = ast.literal_eval(core[0]["visibility"]) if "visibility" in core[0] else []
    need(seen in (["//tests/unproved:__subpackages__"], [":__subpackages__"]), f"core has to be visible to the folders below and to nobody else, and is to {seen}")
    base = subprocess.run(["git", "merge-base", "HEAD", "origin/main"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    done = subprocess.run([sys.executable, "-I", SCRIPT, base], cwd=ROOT, capture_output=True, text=True, timeout=900)
    need(done.returncode == 0, f"it refuses this branch itself: {(done.stdout + done.stderr)[-300:]}")
    old = subprocess.run(["git", "show", f"{base}:{SHARED}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    names = re.compile(r'"([\w.]+_test)"')
    need(names.findall(text) == names.findall(old), f"an old entry of {SHARED} went, or moved. Scripts name some of them by path")

    # The example that a worker copies.
    guide = (ROOT / "rattle/tests/unproved/README.md").read_text(encoding="utf-8") if (ROOT / "rattle/tests/unproved/README.md").exists() else ""
    need(guide, "there is no rattle/tests/unproved/README.md")
    for block in re.findall(r"^```\w*\n(.*?)^```$", guide, re.MULTILINE | re.DOTALL):
        try:
            found = [it for it in calls(ast.parse(block)) if it.func.id == "logic_test"]
            loads = [ast.literal_eval(it.args[0]) for it in calls(ast.parse(block)) if it.func.id == "load"]
            if len(found) == 1 and "//bazel:logic.bzl" in loads:
                it = {name: ast.literal_eval(value) for name, value in given(found[0]).items()}
                if it.get("compiler") == "//bazel:rattle" and "//tests/unproved:core" in it.get("data", []) and it.get("program", "").endswith(".sh") and it.get("name", "").endswith("_test"):
                    break
        except (SyntaxError, ValueError):
            continue
    else:
        raise Wrong("the README has no block with a whole BUILD.bazel for one logic_test: load, name, compiler //bazel:rattle, data with //tests/unproved:core, and program")


def ci(folder):
    spec = importlib.util.spec_from_file_location("workflow_rules", ROOT / ".github/scripts/workflow_rules.py")
    rules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rules)
    path = ROOT / ".github/workflows/ci.yml"
    now = rules.load(path)
    old = subprocess.run("git show \"$(git merge-base HEAD origin/main):.github/workflows/ci.yml\"", shell=True, cwd=ROOT, capture_output=True, text=True, check=True).stdout
    (folder / "old.yml").write_text(old, encoding="utf-8")
    before = rules.load(folder / "old.yml")
    steps, old_steps = now["jobs"]["hygiene"]["steps"], before["jobs"]["hygiene"]["steps"]
    at = [n for n, it in enumerate(old_steps) if "workflow_rules.py" in str(it.get("run"))]
    need(len(steps) == len(old_steps) and len(at) == 1, "the job hygiene got or lost a step. The calls belong in the step that runs workflow_rules.py")
    step, old_step = steps[at[0]], old_steps[at[0]]
    script, old_script = step["run"].splitlines(), old_step["run"].splitlines()
    rest = iter(script)
    need(all(line in rest for line in old_script), "a line of the step went or changed. Only add to it")
    step["run"] = old_step["run"]
    need(now == before, "something else in ci.yml changed")

    (folder / "bin").mkdir()
    (folder / "bin/python3").write_text(SHIM)
    (folder / "bin/python3").chmod(0o755)
    (folder / "step.sh").write_text("\n".join(script) + "\n", encoding="utf-8")

    def run(event, script_status=0, tests_status=0):
        log = folder / "calls"
        log.write_text("")
        env = {name: it for name, it in os.environ.items() if not name.startswith("GITHUB_")} | {
            "PATH": f"{folder / 'bin'}{os.pathsep}{os.environ['PATH']}", "GITHUB_EVENT_NAME": event, "RUNNER_TEMP": str(folder), "CALLS": str(log),
            "SCRIPT_STATUS": str(script_status), "TESTS_STATUS": str(tests_status)}
        done = subprocess.run(["bash", "-e", folder / "step.sh"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
        lines = log.read_text().splitlines()
        return done.returncode, [it for it in lines if it.startswith("script")], [it for it in lines if it.startswith("tests")], (done.stdout + done.stderr)[-300:]

    status, script_calls, test_calls, said = run("pull_request")
    need(status == 0, f"the step fails though all is well: {said}")
    need(script_calls == [f"script -I {SCRIPT} HEAD^1"], f"for a pull request, the step has to run `python3 -I {SCRIPT} HEAD^1` once, and ran {script_calls}")
    need(len(test_calls) == 1, f"the step has to run {TESTS} once")
    need(run("pull_request", script_status=1)[0], "the step passes though new_tests.py refuses the change")
    need(run("pull_request", tests_status=1)[0], "the step passes though the script's own tests fail")
    status, script_calls, test_calls, said = run("push")
    need(status == 0 and not script_calls, "on main it has nothing to compare with, so the step must not run new_tests.py there")
    need(len(test_calls) == 1, f"on main too, the step has to run {TESTS}")
    done = subprocess.run([sys.executable, "-B", TESTS], cwd=ROOT, capture_output=True, text=True, timeout=900)
    need(done.returncode == 0 and re.search(r"Ran [1-9]\d* tests?", done.stderr), f"{TESTS} fails, or has no tests: {done.stderr[-300:]}")


def main():
    if not (ROOT / SCRIPT).exists():
        sys.exit(f"G-013 isn't done: there is no {SCRIPT}.")
    failed = 0
    for name, part in [("the script", behaves), ("the shared file and the README", files), ("ci.yml", ci)]:
        with tempfile.TemporaryDirectory() as folder:
            try:
                part(Path(os.path.realpath(folder)))
                print(f"ok: {name}")
            except Wrong as error:
                failed = 1
                print(f"WRONG, {name}: {error}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
