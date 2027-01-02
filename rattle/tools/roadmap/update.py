#!/usr/bin/env python3
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Refresh or check the two repository views. Only the compiler reads source attributes."""

import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def legacy(folder, root, match_titles=False):
    """Read approved goal crates as data. Never evaluate a BUILD or a test."""
    if not (folder / "SETTINGS").is_file():
        raise ValueError(f"no legacy settings at {folder}")
    for crate in sorted(folder.iterdir()):
        if not crate.is_dir():
            continue
        build = crate / "BUILD.bazel"
        parsed = ast.parse(build.read_text(encoding="utf-8"), filename=str(build))
        lists = [kw.value for node in ast.walk(parsed) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == "rattle_library"
                 for kw in node.keywords if kw.arg == "unproved"]
        if len(lists) != 1 or not isinstance(lists[0], ast.List):
            raise ValueError(f"expected one literal unproved list in {build}")
        names = ast.literal_eval(lists[0])
        if any(not isinstance(name, str) or not name.isidentifier() for name in names) or len(names) != len(set(names)):
            raise ValueError(f"invalid parts in {build}")
        src = crate / "src"
        lib = (src / "lib.rt").read_text(encoding="utf-8")
        priority = re.search(r"^pub const PRIORITY: u32 = (\d+);( // not read)?[ \t]*$", lib, re.M)
        if not priority and re.search(r"^pub const PRIORITY", lib, re.M):
            raise ValueError(f"review priority and goal gate in {src}/lib.rt")
        excluded = bool(priority and priority[2])
        mods = dict(re.findall(r"^pub mod (\w+);[ \t]*(?://[ \t]*(.*))?$", lib, re.M))
        files = {name: (src / f"{name}.rt").read_text(encoding="utf-8") for name in mods}
        if set(names) != {name for name, text in files.items() if re.search(r"^\s*todo!\(", text, re.M)}:
            raise ValueError(f"unproved and todo! disagree in {crate}")
        for name in names:
            key = f"{crate.name}.{name}"
            text, mark = files[name], mods[name].strip()
            needs = []
            if mark.startswith("needs "):
                for dep in mark[6:].split(", "):
                    if dep not in mods:
                        raise ValueError(f"{key} needs unknown {dep}")
                    if dep in names:
                        needs.append(f"{crate.name}.{dep}")
                mark = ""
            if mark not in ("a person", "paused", ""):
                raise ValueError(f"review gate for {key}")
            scope = re.findall(r"^//! Scope: (.+)$", text, re.M)
            size = re.findall(r"^//! Size: (.+)$", text, re.M)
            if len(scope) > 1 or (not scope and not excluded) or len(size) > 1:
                raise ValueError(f"review scope and size for {key}")
            gate = "excluded" if excluded else {"a person": "person"}.get(mark, mark or "open")
            fields = dict(priority=int(priority[1]) if priority else None, gate=gate,
                          scope=[item.strip() for value in scope for item in value.split(",")], needs=needs,
                          size=size[0] if size else "", claim=f"claim.{key}")
            if match_titles:
                # Projects that display the first sentence from the approved module
                # must also catch title changes before their claim reader sees them.
                docs = " ".join(it.strip() for it in re.findall(r"^//! ?(.*)$", text, re.M))
                fields["title"] = re.split(r"(?<=[.!?]) ", docs)[0].removesuffix(".")
            if "pub fn tested()" in text:
                tests = re.findall(r'^\s*todo!\(("(?:[^"\\]|\\.)*")\)', text, re.M)
                if len(tests) != 1:
                    raise ValueError(f"review test for {key}")
                fields.update(kind="test", evidence=json.loads(tests[0]))
            else:
                # Keep the original proof module. Check the reference to every obligation,
                # never infer proof equivalence from names or accept an unmarked stub.
                functions = re.findall(r"^pub fn (\w+)\b", text, re.M)
                if not functions or "ensures" not in text:
                    raise ValueError(f"{key} needs a reviewed contract comparison before cutover")
                path = (src / f"{name}.rt").relative_to(root).as_posix()
                fields.update(kind="contract", evidence=f"{path}#{','.join(functions)}")
            yield key, fields


def small_parts(path):
    for section in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
        match = re.match(r"(G-\d+): (.+)", section)
        status = re.search(r"^- status: (.+)$", section, re.M)
        check = re.search(r"^- check: `(.+)`$", section, re.M)
        scope = re.search(r"^- scope: (.+)$", section, re.M)
        if match and status and status[1] == "done":
            continue
        if not (match and check and scope and status and status[1] in ("paused", "open")):
            raise ValueError(f"review small goal {section.splitlines()[0]}")
        key = "small." + match[1]
        yield key, dict(title=match[2], gate=status[1], kind="test", evidence=check[1],
                        scope=scope[1].split(", "), claim="claim." + key, size="small")


def compare(root, folder, parts, small_list=None, match_titles=False):
    expected = dict(legacy(folder, root, match_titles))
    if small_list:
        for key, record in small_parts(small_list):
            if key in expected:
                raise ValueError(f"duplicate small goal {key}")
            expected[key] = record
    # A checkout without a separate small list cannot quietly add arbitrary jobs.
    skip_small = not small_list and folder == root / "rattle/goals"
    found = {part["id"]: part for part in parts if not (skip_small and part["id"].startswith("small."))}
    if expected.keys() != found.keys():
        raise ValueError(f"IDs differ, missing {sorted(expected.keys() - found.keys())}, "
                         f"extra {sorted(found.keys() - expected.keys())}")
    for key, fields in expected.items():
        for field, value in fields.items():
            actual = found[key].get(field)
            if field == "title" and match_titles and not key.startswith("small."):
                actual = actual.removesuffix(".")
            if actual != value:
                raise ValueError(f"{key} differs in {field}")


def update(root, compiler, check, compare_legacy, small_list=None, match_titles=False):
    def generate(option):
        return subprocess.run([compiler, "goals", option, root], stdout=subprocess.PIPE, check=True).stdout

    data = generate("--json")
    index = json.loads(data)
    if index.get("version") != 1 or not isinstance(index.get("parts"), list):
        raise ValueError("unsupported goals index")
    if compare_legacy or small_list or match_titles:
        folders = [root / path for path in ("rattle/goals", "goals") if (root / path / "SETTINGS").is_file()]
        if len(folders) != 1:
            raise ValueError("expected one legacy goals folder with SETTINGS")
        compare(root, folders[0], index["parts"], small_list, match_titles)
    markdown = generate("--markdown")
    if data != generate("--json"):
        raise ValueError("the goal sources changed during generation")
    views = {"ROADMAP.md": markdown, "roadmap.json": (json.dumps(index, ensure_ascii=False, indent=2) + "\n").encode()}
    if check:
        stale = [name for name, body in views.items()
                 if (root / name).is_symlink() or not (root / name).is_file() or (root / name).read_bytes() != body]
        if stale:
            raise ValueError("regenerate " + ", ".join(stale))
        return
    # A failed compiler invocation cannot truncate the previous snapshot.
    with tempfile.TemporaryDirectory(dir=root) as temporary:
        for name, body in views.items():
            (Path(temporary) / name).write_bytes(body)
        for name in views:
            (Path(temporary) / name).replace(root / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=ROOT / "rattle/build/rattle")
    parser.add_argument("--root", type=Path, default=ROOT, help="project to read and update")
    parser.add_argument("--small-list", type=Path, help="also compare with GOALS.md from the goals branch")
    parser.add_argument("--check", action="store_true", help="fail on stale output, write nothing")
    parser.add_argument("--compare-legacy", action="store_true", help="require parity with approved open parts")
    parser.add_argument("--match-titles", action="store_true", help="also compare titles with approved first sentences")
    args = parser.parse_args()
    try:
        update(args.root.resolve(), args.compiler.resolve(), args.check, args.compare_legacy,
               args.small_list, args.match_titles)
    except (OSError, SyntaxError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"roadmap: {error}")


if __name__ == "__main__":
    main()
