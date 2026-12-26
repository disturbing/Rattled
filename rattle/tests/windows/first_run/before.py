#!/usr/bin/env python3
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""before.py REPOSITORY TAG FOLDER: prints the SHA-256 of the manifest of the published compiler TAG, for `toolchain.py fetch`.

`toolchain.py find` gives this tree's compiler once it is published. This asks it for another one, with the same check by GitHub that
full.yml published it on main, and refuses this tree's own."""

import importlib.util
import sys
from pathlib import Path

script = Path(__file__).resolve().parents[4] / ".github/scripts/toolchain.py"
about = importlib.util.spec_from_file_location("toolchain", script)
toolchain = importlib.util.module_from_spec(about)
about.loader.exec_module(toolchain)

repository, tag, folder = sys.argv[1], sys.argv[2], Path(sys.argv[3])
if tag == toolchain.tag_of(toolchain.compiler_key()):
    sys.exit(f"error: {tag} is this tree's own compiler")


def only_this(*arguments):
    """gh, but the list of releases has only TAG."""
    said = toolchain.gh(*arguments)
    if arguments[0] != "api":
        return said
    return "".join(line + "\n" for line in said.splitlines() if line.split("\t")[1] == tag)


try:
    if toolchain.find(repository, folder, "", run=only_this) != tag:
        sys.exit(f"error: there is no release {tag}")
except toolchain.Wrong as error:
    sys.exit(f"error: {error}")
print(toolchain.sum_of(folder / "manifest.json"))
