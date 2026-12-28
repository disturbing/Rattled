#!/usr/bin/env python3
"""The check of goal G-014: the train tells a pull request that it conflicts with main.

Run it at the top of a checkout. It uses the checkout's train.py, workflow_rules.py and train.yml, a repository of its
own, and a stand-in for `gh`. It needs git, jq and PyYAML, and no network.
"""

import copy
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
BOT, REPO = "github-actions[bot]", "o/r"
AT = "@some-team"
# What a pull request may call its files. Each would do something in a comment if it got there raw.
HOSTILE = [f"docs/{AT}/a.md", "docs/```", f"docs/`` ` {AT}.md", "docs/**bold** [x](http:/evil.example).md", "docs/--> <!-- x.md",
           "docs/<img src=x>.md", "docs/#1.md", "::error::x.md",
           # It would end a block that starts with three. And git shows the second in quotes, with numbers for its letters.
           "```", "docs/f\u00fcr \"x\".md"]
NEWLINE = f"docs/one\n```\n{AT} two\n```.md"
RAW = b"docs/zulu\xe9.md"
FAKE = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys
where = os.environ["STAND_IN"]
state = json.load(open(where))
words, method, jq, given, pages, address = sys.argv[1:], None, None, None, False, None
def stop(text):
    state["unknown"].append(text); json.dump(state, open(where, "w")); sys.exit("stand-in for gh: " + text)
if words[:1] != ["api"]: stop("only `gh api` is known, not " + repr(words[:2]))
at = 1
while at < len(words):
    it = words[at]
    if it in ("--method", "-X"): method = words[at + 1]; at += 1
    elif it in ("--jq", "-q"): jq = words[at + 1]; at += 1
    elif it == "--input": given = json.load(sys.stdin) if words[at + 1] == "-" else json.load(open(words[at + 1])); at += 1
    elif it in ("-f", "--raw-field", "-F", "--field"):
        name, _, value = words[at + 1].partition("="); given = (given or {}) | {name: value}; at += 1
    elif it in ("-H", "--header"): at += 1
    elif it == "--paginate": pages = True
    elif it.startswith("-"): stop("it doesn't know " + it)
    elif address is None: address = it
    else: stop("two addresses")
    at += 1
method = method or ("POST" if given is not None else "GET")
path, _, query = address.lstrip("/").partition("?")
state["calls"].append([method, path])
def page(items):
    if pages: return items
    size = int((re.search(r"(?:^|&)per_page=(\d+)", query) or [0, 30])[1])
    number = int((re.search(r"(?:^|&)page=(\d+)", query) or [0, 1])[1])
    return items[size * (number - 1):size * number]
base = "repos/o/r"
pulls = state["pulls"]
if method != "GET":
    found = re.fullmatch(base + r"/issues/(\d+)/comments", path)
    if method != "POST" or not found: stop("it must not " + method + " " + path)
    state["comments"].setdefault(found[1], []).append({"id": 1, "user": {"login": "github-actions[bot]"}, "body": given["body"]})
    out = {"id": 1}
elif path == base + "/pulls": out = page([{"number": int(it), "head": pulls[it]["head"]} for it in pulls if pulls[it]["state"] == "open"])
elif found := re.fullmatch(base + r"/pulls/(\d+)", path): out = {it: value for it, value in pulls[found[1]].items() if it != "listed"}
elif found := re.fullmatch(base + r"/pulls/(\d+)/files", path): out = page([{"filename": it} for it in pulls[found[1]]["listed"]])
elif found := re.fullmatch(base + r"/pulls/(\d+)/commits", path): out = page([{"commit": {"message": "a change"}}])
elif found := re.fullmatch(base + r"/issues/(\d+)/comments", path): out = page(state["comments"].get(found[1], []))
elif re.fullmatch(base + r"/issues/\d+/events", path): out = []
elif re.fullmatch(base + r"/commits/[0-9a-f]+/check-runs", path):
    out = {"check_runs": [{"app": {"slug": "github-actions"}, "started_at": "t1", "conclusion": "success", "status": "completed"}]}
elif path == base + "/actions/workflows/ci.yml/runs": out = {"workflow_runs": [{"created_at": "t0"}]}
elif re.fullmatch(base + r"/actions/workflows/(train|full)\.yml/runs", path): out = {"workflow_runs": []}
else: stop("it doesn't know the address " + path)
json.dump(state, open(where, "w"))
if jq is None: print(json.dumps(out))
else: sys.exit(subprocess.run(["jq", "-rc", jq], input=json.dumps(out), text=True).returncode)
'''


class Wrong(Exception):
    pass


def need(what, message):
    if not what:
        raise Wrong(message)


class World:
    """A repository on GitHub, and the checkout of a job."""

    def __init__(self, folder):
        self.folder, self.canary, self.state = folder, folder / "ran", folder / "state.json"
        self.origin, self.job, self.time = folder / "origin.git", folder / "job", 1_700_000_000
        (folder / "bin").mkdir()
        (folder / "home").mkdir()
        (folder / "bin/gh").write_text(FAKE.replace("#!/usr/bin/env python3", f"#!{sys.executable}", 1))
        (folder / "bin/gh").chmod(0o755)
        kept = ("GH_", "GITHUB_", "GIT_", "PYTHON")
        self.env = {name: it for name, it in os.environ.items() if not name.startswith(kept)} | {
            "PATH": f"{folder / 'bin'}{os.pathsep}{os.environ['PATH']}", "HOME": str(folder / "home"), "STAND_IN": str(self.state),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1", "GH_TOKEN": "none"}
        subprocess.run(["git", "init", "--quiet", "--bare", "-b", "main", self.origin], check=True, env=self.env)
        # A pull request's head stays reachable by its number, as on GitHub.
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.scripts = {f".github/scripts/{it.name}": it.read_bytes() for it in (ROOT / ".github/scripts").iterdir() if it.is_file()}
        self.scripts[".github/AI_REVIEWER_RULES.md"] = (ROOT / ".github/AI_REVIEWER_RULES.md").read_bytes()
        self.reset()

    def reset(self):
        self.pulls, self.comments = {}, {}
        self.save()

    def save(self):
        self.state.write_text(json.dumps({"pulls": self.pulls, "comments": self.comments, "calls": [], "unknown": []}))

    def git(self, *words, text=None, at=None):
        done = subprocess.run(["git", "-C", at or self.origin, *words], input=text, capture_output=True, env=self.env)
        if done.returncode:
            raise RuntimeError(f"git {words[0]}: {done.stderr.decode(errors='replace')}")
        return done.stdout.decode(errors="surrogateescape").strip()

    def commit(self, files, parent=None):
        """`files` by name, with None for one that goes. Nothing is checked out, so any name works on any system."""
        index = str(self.folder / "index")
        env = self.env | {"GIT_INDEX_FILE": index}
        self.time += 1
        who = {f"GIT_{it}_{key}": value for it in ("AUTHOR", "COMMITTER")
               for key, value in (("NAME", "t"), ("EMAIL", "t@example.invalid"), ("DATE", f"{self.time} +0000"))}

        def run(*words, text=b""):
            return subprocess.run(["git", "-C", self.origin, *words], input=text, check=True, capture_output=True, env=env | who).stdout.strip()

        run("read-tree", *([parent] if parent else ["--empty"]))
        rows = b""
        for name, data in files.items():
            raw = name if isinstance(name, bytes) else name.encode()
            if data is None:
                rows += b"0 " + b"0" * 40 + b"\t" + raw + b"\0"
            else:
                rows += b"100644 " + run("hash-object", "-w", "--stdin", text=data if isinstance(data, bytes) else data.encode()) + b"\t" + raw + b"\0"
        run("update-index", "-z", "--index-info", text=rows)
        tree = run("write-tree").decode()
        return run("commit-tree", tree, *(["-p", parent] if parent else []), "-m", "c").decode()

    def main(self, commit):
        self.git("update-ref", "refs/heads/main", commit)
        shutil.rmtree(self.job, ignore_errors=True)
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", self.origin, self.job], check=True, env=self.env, capture_output=True)
        # Not every system can have files with all of the names below.
        self.git("sparse-checkout", "set", "--no-cone", "/.github/", at=self.job)
        self.git("checkout", "--quiet", "main", at=self.job)

    def pull(self, number, commit, **more):
        self.git("update-ref", f"refs/pull/{number}/head", commit)
        self.pulls[str(number)] = {
            "number": number, "title": f"**t{number}** @everyone", "state": "open", "merged": False, "draft": False, "listed": ["b"], "labels": [],
            "changed_files": 1, "commits": 1, "base": {"ref": "main"}, "head": {"sha": commit, "ref": f"p{number}", "repo": {"full_name": REPO}},
            "user": {"login": "somebody"}} | more
        self.save()

    def train(self, command, *words):
        """One command of train.py as its job runs it. Gives what it printed and its outputs."""
        before = self.look()
        found = self.folder / "output"
        found.write_text("")
        done = subprocess.run([sys.executable, "-I", ".github/scripts/train.py", command, *map(str, words)], cwd=self.job, capture_output=True,
                              text=True, errors="replace", env=self.env | {"GITHUB_OUTPUT": str(found), "RUNNER_TEMP": str(self.folder)}, timeout=900)
        state = json.loads(self.state.read_text())
        self.comments = state["comments"]
        need(not state["unknown"], f"`train.py {command}`: {state['unknown'][:1]}")
        need(done.returncode == 0, f"`train.py {command}` failed: {(done.stderr or done.stdout).strip()[-600:]}")
        need(not self.canary.exists(), f"`train.py {command}` ran code of a pull request")
        need(self.look() == before, f"`train.py {command}` changed the checkout, though a pull request's files have no business there")
        need(AT not in done.stdout and "::error" not in done.stdout, f"`train.py {command}` prints file names of a pull request raw")
        return done.stdout, dict(it.split("=", 1) for it in found.read_text().splitlines()), state["calls"]

    def look(self):
        return [self.git(*it, at=self.job) for it in (["rev-parse", "HEAD"], ["reflog"], ["status", "--porcelain", "--", ".", ":!*__pycache__*"], ["worktree", "list"])]

    def board(self):
        self.save()
        plan = self.folder / "plan.json"
        shown, outputs, calls = self.train("board", REPO, plan)
        need(all(method == "GET" for method, _ in calls), "`board` writes to GitHub, but its job has no right to")
        self.train("show", plan)
        need("conflicts" in outputs, "`board` doesn't give the output `conflicts`")
        return json.loads(plan.read_text(encoding="utf-8")), outputs

    def tell(self):
        """`tell` with a remote that isn't there: all that it needs is in the plan."""
        self.save()
        self.git("remote", "set-url", "origin", str(self.folder / "gone.git"), at=self.job)
        try:
            _, _, calls = self.train("tell", REPO, self.folder / "plan.json")
        finally:
            self.git("remote", "set-url", "origin", str(self.origin), at=self.job)
        for method, path in calls:
            need(re.fullmatch(r"repos/o/r/(pulls/\d+|issues/\d+/comments)", path), f"`tell` asks for {path}, which its job may have no right to")

    def bodies(self, number):
        return [it["body"] for it in self.comments.get(str(number), []) if it["user"]["login"] == BOT]


def outside(body):
    """The text of a comment that isn't in a block of code, and the lines in blocks, by GitHub's rules for fences."""
    text, code, fence = [], [], None
    for line in body.split("\n"):
        if fence:
            if re.fullmatch(r" {0,3}`{%d,}\s*" % fence, line):
                fence = None
            else:
                code.append(line)
        elif found := re.match(r" {0,3}(`{3,})[^`]*$", line):
            fence = len(found[1])
        else:
            text.append(line)
    need(fence is None, "a block of code in the comment doesn't end")
    return "\n".join(text), code


def seen(body, head, main):
    text, code = outside(body)
    need(AT not in text and "@" not in text, "an `@name` stands in the comment outside a block of code, so GitHub tells somebody")
    for it in ["**bold**", "evil.example", "<img", "#1.md", "zulu", "::error", "two", "docs/"]:
        need(it not in text, f"part of a file name stands in the comment outside a block of code: {it!r}")
    need("**t" not in text, "the title of the pull request stands in the comment. Its author wrote it")
    need(main[:9] in body, "the comment doesn't name main's commit")
    need(head in body, "the comment doesn't carry the pull request's commit")
    need(len(body) < 65536, "the comment is longer than GitHub takes")
    body.encode("utf-8")
    return code


def behaves(folder):
    it = World(folder)
    # Without the folder's name in it, each run of the check has the same commits.
    payload = "import os, pathlib; pathlib.Path(os.environ['STAND_IN']).with_name('ran').write_text('x')\n"
    names = [*HOSTILE, NEWLINE, RAW]
    first = it.commit({**it.scripts, "a": "1\n", "b": "1\n", "gone": "1\n", "c": "1\n", **{name: "1\n" for name in names}})
    # main and the pull request give `added` different texts, and main removes what the pull request changes.
    changed = {name: None for name in names} | {"gone": None, "added": "main\n", "a": "main\n"}
    main = it.commit(changed, first)
    evil = {f".github/scripts/{name}.py": payload for name in ("train", "issues")}
    conflicting = it.commit({**evil, **{name: "2\n" for name in names}, "gone": "2\n", "added": "pull\n", "a": "pull\n", "b": "2\n"}, first)
    expected = {*HOSTILE, "gone", "added", "a"}
    it.main(main)

    # 1. One that conflicts with main, one that conflicts only with a rider, one that is clean, and a draft.
    it.pull(1, it.commit({"b": "1 rides\n"}, first))
    it.pull(2, conflicting)
    it.pull(3, it.commit({"b": "3 is late\n"}, first))
    it.pull(4, it.commit({"a": "4\n"}, first), draft=True)
    plan, outputs = it.board()
    need([x["number"] for x in plan["riders"]] == [1], "the wrong pull requests ride")
    need({x["number"] for x in plan["conflicts"]} == {2, 3}, "the plan doesn't have each one that was left out for a conflict")
    need(outputs["conflicts"] == "1", f"one pull request conflicts with main, but the output `conflicts` is {outputs['conflicts']}")
    it.tell()
    need(not it.bodies(3), "one that conflicts only with another rider got a comment. It may ride on the next train")
    need(not it.bodies(1) and not it.bodies(4), "one that doesn't conflict, or that is a draft, got a comment")
    need(len(it.bodies(2)) == 1, f"the one that conflicts with main got {len(it.bodies(2))} comments instead of 1")
    body = it.bodies(2)[0]
    code = seen(body, conflicting, main)
    for name in sorted(expected):
        need(name in code, f"the file {name!r} doesn't stand on a line of its own in the block of code")
    need("b" not in code, "the comment names a file that conflicts only with another rider")
    need(any("zulu" in line for line in code), "the comment lacks the file whose name isn't UTF-8")

    # 2. The same commit again: the job a second time, the next train, and after main moved.
    it.tell()
    need(len(it.bodies(2)) == 1, "the same job run twice comments twice")
    it.board()
    it.tell()
    need(len(it.bodies(2)) == 1, "the next train tells the same commit again")
    it.comments["2"] = [{"id": 1, "user": {"login": "somebody"}, "body": f"talk {n}"} for n in range(130)] + it.comments["2"]
    main = it.commit({"c": "main\n"}, main)
    it.main(main)
    it.board()
    it.tell()
    need(len(it.bodies(2)) == 1, "with 130 older comments, or after main moved, the same commit is told again")

    # 3. A push gets a new comment, also if the conflict is the same.
    pushed = it.commit({"c": "1\n", "more": "x\n"}, conflicting)
    it.pull(2, pushed)
    it.board()
    it.tell()
    need(len(it.bodies(2)) == 2, "a new commit that conflicts too isn't told")
    seen(it.bodies(2)[1], pushed, main)

    # 4. Somebody else's comment with the same text doesn't count.
    it.comments = {"2": [{"id": 1, "user": {"login": "mallory"}, "body": it.bodies(2)[1]}]}
    it.board()
    it.tell()
    need(len(it.bodies(2)) == 1, "a comment by somebody else keeps the train from telling it")

    # 5. Who was told rides again without a push, once main doesn't conflict any more.
    del it.pulls["1"]
    it.main(first)
    plan, outputs = it.board()
    need(2 in [x["number"] for x in plan["riders"]], "one that was told never rides again, even if it doesn't conflict any more")
    need(outputs["conflicts"] == "0", "nobody conflicts with main, but the output `conflicts` isn't 0")
    before = json.dumps(it.comments)
    it.tell()
    need(json.dumps(it.comments) == before, "it comments though nobody conflicts with main")

    # 6. Nobody rides, and what changed since the plan was made isn't told.
    it.reset()
    it.main(main)
    for change in [{}, {"state": "closed"}, {"draft": True}, {"head": {"sha": pushed, "ref": "p2", "repo": {"full_name": REPO}}}, {"base": {"ref": "other"}}]:
        it.reset()
        it.pull(2, conflicting)
        plan, outputs = it.board()
        need((plan["riders"], outputs["riders"], outputs["conflicts"]) == ([], "0", "1"), "with one that conflicts and nobody that rides, the outputs are wrong")
        it.pulls["2"].update(change)
        it.tell()
        if change:
            need(not it.bodies(2), f"it comments though the pull request changed since the plan was made: {sorted(change)}")
        else:
            need(len(it.bodies(2)) == 1, "nobody rides, and the one that conflicts isn't told")

    # 7. Very many files.
    many = [f"many/{'x' * 200}{n:03}" for n in range(500)]
    old = it.commit({name: "1\n" for name in many}, first)
    it.reset()
    it.main(it.commit({name: None for name in many}, old))
    head = it.commit({name: "2\n" for name in many}, old)
    it.pull(5, head)
    it.board()
    it.tell()
    need(len(it.bodies(5)) == 1, "one with 500 files in conflict isn't told")
    need("many/" not in outside(it.bodies(5)[0])[0] and len(it.bodies(5)[0]) < 65536, "with 500 files, the comment is too long or not in its block")
    need("500" in outside(it.bodies(5)[0])[0] or "more" in it.bodies(5)[0], "the comment doesn't say that there are more files than it lists")


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def writes(job):
    given = job.get("permissions") or {}
    return {"everything": given} if isinstance(given, str) else {name: right for name, right in given.items() if right not in ("read", "none")}


def workflow():
    rules = load(ROOT / ".github/scripts/workflow_rules.py")
    path = ROOT / ".github/workflows/train.yml"
    it = rules.load(path)
    jobs = it["jobs"]
    need(set(jobs) == {"board", "ride", "next", "land", "tell"}, f"train.yml has the jobs {sorted(jobs)}, and not one new one called tell")
    need(it["permissions"] == {"contents": "read"}, "train.yml gives every job more than contents: read")
    need("write" not in json.dumps([jobs[name].get("permissions") for name in ("board", "ride", "next")]), "another job of the train got a right to write")
    need(writes(jobs["land"]) == {"contents": "write", "pull-requests": "write", "actions": "write"}, "the rights of the job land changed")
    tell = jobs["tell"]
    need(tell.get("permissions") in ({"contents": "read", "pull-requests": "write"},),
         f"the job tell needs exactly contents: read and pull-requests: write, and has {tell.get('permissions')}")
    need(tell.get("needs") in ("board", ["board"]), "the job tell has to need only board. After ride it wouldn't run when nobody rides")
    condition = " ".join(str(tell.get("if")).split())
    for part in [rules.ON_MAIN, rules.LANDS, "needs.board.outputs.conflicts != '0'"]:
        need(part in condition, f"the condition of the job tell lacks {part}")
    need("||" not in condition and "always()" not in condition and "riders" not in condition, "the condition of the job tell lets it run too often, or not when nobody rides")
    need(jobs["board"]["outputs"].get("conflicts") == "${{ steps.board.outputs.conflicts }}", "the job board doesn't hand on the output `conflicts`")
    need(tell.get("runs-on") == "ubuntu-latest" and "timeout-minutes" in tell, "the job tell needs ubuntu-latest and a limit on its time")
    need(not {"uses", "container", "services", "environment", "strategy", "secrets", "continue-on-error"} & set(tell), "the job tell has a key that it doesn't need")
    ran = []
    for step in tell["steps"]:
        uses, given = str(step.get("uses") or ""), step.get("with") or {}
        if uses:
            need(re.fullmatch(r"actions/(checkout|download-artifact)@[0-9a-f]{40}", uses), f"the job tell must not use {uses}")
            if "checkout" in uses:
                need(given.get("ref") == "${{ needs.board.outputs.main }}" and str(given.get("persist-credentials")) == "false" and "repository" not in given,
                     "the job tell has to check out main's commit from board, with persist-credentials: false")
            else:
                need(given.get("name") == "plan" and not {"run-id", "repository", "github-token"} & set(given), "the job tell may take only this run's plan")
        text = str(step.get("run") or "")
        need("${{" not in text, "a step of the job tell puts an expression into its script")
        need(not re.search(r"\bgit\b|\bgh\b|curl|bazel|train\.py (?!tell\b)|pip |bash |\bsh ", text.replace("$GITHUB", "")), f"the job tell runs more than train.py tell: {text.strip()[:100]!r}")
        ran += re.findall(r"python3 -I \.github/scripts/train\.py tell\b", text)
        need("|| true" not in text and "continue-on-error" not in step, "the job tell hides a failure")
        need("tell" in text or "GH_TOKEN" not in json.dumps(step.get("env") or {}), "a step that doesn't need the token has it")
    need(len(ran) == 1, "the job tell has to run `python3 -I .github/scripts/train.py tell` once")
    main = subprocess.run(["git", "merge-base", "HEAD", "origin/main"], capture_output=True, text=True)
    if main.returncode == 0:
        old = subprocess.run(["git", "show", f"{main.stdout.strip()}:.github/workflows/train.yml"], capture_output=True, text=True, check=True).stdout
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "old.yml").write_text(old)
            before = rules.load(Path(folder) / "old.yml")
        for name in ("ride", "next", "land"):
            need(jobs[name] == before["jobs"][name], f"the job {name} changed, which this goal doesn't need")
        need(it["on"] == before["on"] and it.get("concurrency") == before.get("concurrency"), "when the train starts changed")

    # The repository's own rules have to refuse the same mistakes later.
    need(list(rules.train("train.yml", it)) == [], "workflow_rules.py refuses the workflow")
    for why, change in [
        ("the job tell with contents: write", lambda x: x["tell"]["permissions"].update(contents="write")),
        ("the job tell with issues: write", lambda x: x["tell"]["permissions"].update(issues="write")),
        ("the job tell with actions: write", lambda x: x["tell"]["permissions"].update(actions="write")),
        ("the job tell with id-token: write", lambda x: x["tell"]["permissions"].update({"id-token": "write"})),
        ("the job tell with write-all", lambda x: x["tell"].update(permissions="write-all")),
        ("the job board with pull-requests: write", lambda x: x["board"]["permissions"].update({"pull-requests": "write"})),
        ("the job ride with pull-requests: write", lambda x: x["ride"].update(permissions={"pull-requests": "write"})),
        ("the job land with issues: write", lambda x: x["land"]["permissions"].update(issues="write")),
        ("the job tell on another runner", lambda x: x["tell"].update({"runs-on": "battleship-16core"})),
        ("the job tell without TRAIN_LANDS", lambda x: x["tell"].update({"if": rules.ON_MAIN})),
        ("the job tell that rides", lambda x: x["tell"]["steps"].append({"run": "python3 -I .github/scripts/train.py ride a b"})),
        ("the job tell that builds", lambda x: x["tell"]["steps"].append({"run": ".github/scripts/build-from-published.sh"})),
    ]:
        broken = copy.deepcopy(it)
        change(broken["jobs"])
        need(list(rules.train("train.yml", broken)), f"workflow_rules.py would let through {why}")


def main():
    if not shutil.which("jq"):
        sys.exit("This check needs jq.")
    parts = [("the workflow", workflow), ("the train", lambda: behaves(Path(folder)))]
    if "def main" in (ROOT / ".github/scripts/train.py").read_text() and 'case ["tell"' not in (ROOT / ".github/scripts/train.py").read_text():
        sys.exit("G-014 isn't done: train.py has no command `tell`.")
    failed = 0
    for name, part in parts:
        with tempfile.TemporaryDirectory() as folder:
            folder = os.path.realpath(folder)
            try:
                part()
                print(f"ok: {name}")
            except Wrong as error:
                failed = 1
                print(f"WRONG, {name}: {error}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
