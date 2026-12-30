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


def legacy(folder):
    """Compare the existing Rattled goal crates as data. Never evaluate a BUILD or a test."""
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
        priority = re.search(r"^pub const PRIORITY: u32 = (\d+);[ \t]*$", lib, re.M)
        if not priority:
            raise ValueError(f"review priority and goal gate in {src}/lib.rt")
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
            if len(scope) != 1 or len(size) > 1:
                raise ValueError(f"review scope and size for {key}")
            fields = dict(priority=int(priority[1]), gate={"a person": "person"}.get(mark, mark or "open"),
                          scope=[item.strip() for item in scope[0].split(",")], needs=needs,
                          size=size[0] if size else "", claim=f"claim.{key}")
            if "pub fn tested()" in text:
                tests = re.findall(r'^\s*todo!\(("(?:[^"\\]|\\.)*")\)', text, re.M)
                if len(tests) != 1:
                    raise ValueError(f"review test for {key}")
                fields.update(kind="test", evidence=json.loads(tests[0]).strip(chr(96)))
            else:
                # A matching ID alone cannot establish equivalence of proof statements.
                raise ValueError(f"{key} needs a reviewed contract comparison before cutover")
            yield key, fields


def compare(folder, parts):
    expected = dict(legacy(folder))
    found = {part["id"]: part for part in parts if not part["id"].startswith("small.")}
    if expected.keys() != found.keys():
        raise ValueError(f"IDs differ, missing {sorted(expected.keys() - found.keys())}, "
                         f"extra {sorted(found.keys() - expected.keys())}")
    for key, fields in expected.items():
        for field, value in fields.items():
            if found[key].get(field) != value:
                raise ValueError(f"{key} differs in {field}")


def update(root, compiler, check, compare_legacy):
    def generate(option):
        return subprocess.run([compiler, "goals", option, root], stdout=subprocess.PIPE, check=True).stdout

    data = generate("--json")
    index = json.loads(data)
    if index.get("version") != 1 or not isinstance(index.get("parts"), list):
        raise ValueError("unsupported goals index")
    if compare_legacy:
        compare(root / "rattle/goals", index["parts"])
    markdown = generate("--markdown")
    if data != generate("--json"):
        raise ValueError("the goal sources changed during generation")
    views = {"ROADMAP.md": markdown, "roadmap.json": (json.dumps(index, ensure_ascii=False, indent=2) + "\n").encode()}
    if check:
        stale = [name for name, body in views.items()
                 if not (root / name).is_file() or (root / name).read_bytes() != body]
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
    parser.add_argument("--check", action="store_true", help="fail on stale output, write nothing")
    parser.add_argument("--compare-legacy", action="store_true", help="require parity with Rattled's open test parts")
    args = parser.parse_args()
    try:
        update(ROOT, args.compiler.resolve(), args.check, args.compare_legacy)
    except (OSError, SyntaxError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"roadmap: {error}")


if __name__ == "__main__":
    main()
