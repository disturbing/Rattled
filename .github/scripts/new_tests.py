#!/usr/bin/env python3
"""new_tests.py BASE, at the top of a checkout: fails if the shared BUILD.bazel of the tests without proofs has a new name.

A new test goes into a folder of its own (rattle/tests/unproved/README.md). Entries at the end of one file make two pull
requests conflict that have nothing to do with each other. It compares the file in the checkout with the one in the
commit BASE. Old entries may be changed, moved or removed. It only reads the file, and fails on what it can't work out.
"""

import ast
import subprocess
import sys
from pathlib import Path

FOLDER = "rattle/tests/unproved"
SHARED = f"{FOLDER}/BUILD.bazel"
# These are no rules, so they give no name.
NAMELESS = {"load", "package", "exports_files"}


class Unknown(Exception):
    """What keeps it from telling which names a file gives."""


def unknown(node, message):
    return Unknown(f"line {node.lineno}: {message}")


def bindings(comprehension):
    """What the variables of a list of rules stand for, one dictionary for each element of the list."""
    if len(comprehension.generators) != 1:
        raise unknown(comprehension, "a list of rules may have only one `for`")
    loop = comprehension.generators[0]
    if loop.ifs:
        raise unknown(comprehension, "a list of rules may have no `if`")
    if not isinstance(loop.iter, (ast.List, ast.Tuple)):
        raise unknown(comprehension, "the list after `in` has to be written out")
    targets = loop.target.elts if isinstance(loop.target, ast.Tuple) else [loop.target]
    if not all(isinstance(it, ast.Name) for it in targets):
        raise unknown(comprehension, "`for` may only bind plain variables")
    for element in loop.iter.elts:
        if isinstance(loop.target, ast.Name):
            values = [element]
        elif isinstance(element, (ast.List, ast.Tuple)) and len(element.elts) == len(targets):
            values = element.elts
        else:
            raise unknown(element, "this element doesn't fit the variables after `for`")
        yield {target.id: value for target, value in zip(targets, values)}


def name_of(call, variables):
    """The name that this call of a rule gives, or None for a call that is no rule."""
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        raise unknown(call, "only a call of a rule, or a list of such calls, can be read here")
    if call.func.id in NAMELESS:
        return None
    for keyword in call.keywords:
        if keyword.arg == "name":
            value = keyword.value
            if isinstance(value, ast.Name):
                value = variables.get(value.id, value)
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                return value.value
            raise unknown(value, f"the name of this {call.func.id} has to be a text that is written out")
    raise unknown(call, f"this {call.func.id} has no name")


def is_literal(node):
    try:
        ast.literal_eval(node)
    except (ValueError, TypeError):
        return False
    return True


def names(source):
    """The names that the text of a BUILD.bazel gives, in their order."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError) as error:
        raise Unknown(f"it isn't valid: {error}") from None
    found = []
    for statement in tree.body:
        # A constant that is written out, such as `TAGS = ["runs_program"]`, can't call a rule.
        if isinstance(statement, ast.Assign) and is_literal(statement.value):
            continue
        if not isinstance(statement, ast.Expr):
            raise unknown(statement, "only calls of rules, lists of them and constants can be read here")
        value = statement.value
        if isinstance(value, ast.Constant):
            continue
        if isinstance(value, ast.ListComp):
            found += [name_of(value.elt, variables) for variables in bindings(value)]
        else:
            found.append(name_of(value, {}))
    return [it for it in found if it is not None]


def git(*words):
    done = subprocess.run(["git", *words], capture_output=True)
    if done.returncode:
        raise Unknown(done.stderr.decode("utf-8", "replace").strip())
    return done.stdout


def names_of(where, read):
    try:
        return names(read().decode("utf-8"))
    except (Unknown, OSError, UnicodeDecodeError) as error:
        raise Unknown(f"{where}: {error}") from None


def at_base(base):
    commit = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode("ascii").strip()
    return git("cat-file", "blob", f"{commit}:{SHARED}")


def main(words):
    if len(words) != 1:
        print("usage: new_tests.py BASE", file=sys.stderr)
        return 2
    try:
        now = names_of(SHARED, Path(SHARED).read_bytes)
        old = set(names_of(f"{SHARED} in {words[0]}", lambda: at_base(words[0])))
    except Unknown as error:
        print(f"new_tests.py can't tell whether there is a new test. {error}", file=sys.stderr)
        return 1
    new = [it for it in dict.fromkeys(now) if it not in old]
    for name in new:
        print(f"new in {SHARED}: {name} belongs in {FOLDER}/{name.removesuffix('_test')}/ with a BUILD.bazel of its own")
    if new:
        print(f"{FOLDER}/README.md says how.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
