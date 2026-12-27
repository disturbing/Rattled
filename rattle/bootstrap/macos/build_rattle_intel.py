#!/usr/bin/env python3
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Builds the compiler for Intel Macs. No theorem covers it, and every link here is --unproved.

    build_rattle_intel.py cross --compiler FILE OUT       # on a Mac with Apple silicon, or on x86-64 Linux
    build_rattle_intel.py facade --shims OUT/antt.shims OUT                     # on an Intel Mac
    build_rattle_intel.py self-host --compiler OUT/rattle [--dylib FILE] OUT2   # on an Intel Mac
    build_rattle_intel.py check OUT2                                           # on an Intel Mac

`cross` has FILE, a compiler of this tree, build the program `link_macos` for the system that it runs on, compile the
compiler for Intel Macs, and link that. OUT gets `rattle` and `antt.shims`. `facade` has Cargo make the library that
`rattle` needs beside it, AnTT with those shims. `self-host` builds the compiler twice, first with the given one and
then with the result, and the two have to be equal. An Intel Mac's compiler links for its own system. `check`
tests the result of `self-host` on native hardware and leaves the program test results in OUT2/programs.json.

A crate's `x86_64-macos.deps` names what only its files for this target use. The code is the baseline's, as in
../../bootstrap.sh, and needs a processor with AVX2. The optional self-host experiment requests -O3 for the interpreter
in both native stages. The cross-built seed and native acceptance checks stay the same.
"""
from pathlib import Path
import argparse
import filecmp
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_rattle as br  # noqa: E402
import generate_sources as gs  # noqa: E402

TARGET = "x86_64-macos"
IMAGE = "@loader_path/libantt_facade.dylib"
OBJECT = ("object", "--baseline")


def link(linker, target, crates, folder, name, image=None):
    output = folder / name
    words = [linker, "link", "--unproved", "--target", target, "--library-crates", br.LIBRARY_CRATES, "--crate-name", name]
    words += ["--image", image] if image else []
    words += ["--output", output, *(folder / f"{br.crate_name(it)}.object" for it in crates)]
    subprocess.run([str(it) for it in words], check=True, cwd=br.RATTLE_DIR)
    output.chmod(0o755)
    print(f"[link] {output}: {output.stat().st_size:,} bytes, sha256 {br.sha256_file(output)}", flush=True)
    return output


def build_linker(compiler, folder, jobs):
    """`link_macos` for this machine. A compiler that isn't an Intel Mac's refuses the link, and names that program."""
    if platform.system() == "Darwin":
        crates = br.compile_graph(compiler, "compiler/cli/link_macos", folder, jobs=jobs)
        return br.link_stage(compiler, folder, crates, "link_macos", folder / "link_macos")
    crates = br.compile_graph(compiler, "compiler/cli/link_macos", folder, jobs=jobs, target="x86_64-linux", code=OBJECT)
    return link(compiler, "x86_64-linux", crates, folder, "link_macos")


def interpreter_objects(compiler, folder, parts):
    """Keep the dependency body hashes the linker checks, using the baseline generator below the interpreter."""
    for crate in parts:
        name = br.crate_name(crate)
        # The dev object step takes no target. Its input bodies already selected the Intel Mac sources.
        mode = ["--fuel", "0"]
        if crate == "compiler/interpreter":
            mode = ["-O3", "--target", TARGET, "--profile", "compiler/cli/rattle/profile.txt"]
        below = gs.all_crates(crate, TARGET)[:-1]
        bodies = [folder / f"{br.crate_name(dep)}.bodies" for dep in [crate, *below]]
        words = [compiler, "object", *mode, "--threads", "1", "--library-crates", br.LIBRARY_CRATES,
                 "--crate-name", name, "--output", folder / f"{name}.object", *bodies]
        print(f"[object] {name} {' '.join(mode)}", flush=True)
        subprocess.run([str(it) for it in words], check=True, cwd=br.RATTLE_DIR)


def build_stage(compiler, linker, folder, jobs, *, optimize_interpreter=False):
    parts = gs.all_crates("compiler/interpreter", TARGET) if optimize_interpreter else []
    steps = {crate: ("bodies", "--threads", "1") for crate in parts}
    crates = br.compile_graph(compiler, "compiler/cli/rattle", folder, jobs=jobs, target=TARGET, code=OBJECT,
                              code_by_crate=steps)
    interpreter_objects(compiler, folder, parts)
    br.run_step(compiler, folder, "compiler/antt", "shims", [str(gs.crate_root("compiler/antt"))],
                gs.deps_of("compiler/antt", TARGET), TARGET).replace(folder / "antt.shims")
    return link(linker, TARGET, crates, folder, "rattle", IMAGE)


def require_intel():
    """A translated process can report x86_64. Only a native Intel Mac can validate the host."""
    if platform.system() != "Darwin" or platform.machine() != "x86_64":
        sys.exit("this step needs a native Intel Mac")
    if subprocess.check_output(["/usr/sbin/sysctl", "-in", "sysctl.proc_translated"], text=True).strip() == "1":
        sys.exit("Rosetta can run the smoke tests but cannot validate the Intel host")
    if int(platform.mac_ver()[0].split(".")[0]) < 15:
        sys.exit("this step needs macOS 15 or later")
    if subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.optional.avx2_0"], text=True).strip() != "1":
        sys.exit("this step needs AVX2")


def check_host(output, jobs):
    compiler = output / "rattle"
    if not (filecmp.cmp(output / "stage1/rattle", output / "stage2/rattle", shallow=False)
            and filecmp.cmp(output / "stage2/rattle", compiler, shallow=False)):
        sys.exit("the compiler must match both self-hosted stages")
    for binary in (compiler, output / "libantt_facade.dylib"):
        if subprocess.check_output(["lipo", "-archs", binary], text=True).strip() != "x86_64":
            sys.exit(f"{binary} is not an Intel Mac binary")

    with tempfile.TemporaryDirectory(prefix="rattle-intel-") as temporary:
        folder = Path(temporary).resolve()
        env = dict(os.environ, HOME=temporary, TMPDIR=temporary, ANTT_CACHE_DIR=str(folder / "antt"),
                   XDG_CACHE_HOME=str(folder / "xdg"), RATTLE_CACHE=str(folder / "cache"))
        runner = br.RATTLE_DIR / "tests/unproved/x86_64_macos/run.sh"
        subprocess.run([runner, folder / "smoke"], check=True, cwd=folder,
                       env=env | {"RATTLE": str(compiler), "LINK_MACOS": str(compiler)})

        # Build from source with the host's default target before testing explicit --target and prebuilt crates.
        sources = []
        for crate in gs.all_crates("tests/programs/hello", TARGET):
            below = [br.crate_name(dep) for dep in gs.deps_of(crate, TARGET)]
            sources.append(",".join([f"{br.crate_name(crate)}={gs.crate_root(crate)}", *below]))
        hello = folder / "hello"
        subprocess.run([compiler, "build", "--unproved", "--crate-name", "hello", "--output", hello,
                        "--library-crates", br.LIBRARY_CRATES, *sources], check=True, cwd=folder, env=env, timeout=600)
        if subprocess.check_output([hello], cwd=folder, env=env, timeout=60) != b"hello\n":
            sys.exit("hello from the self-hosted compiler printed the wrong output")

        report = folder / "programs.json"
        checks = Path(__file__).with_name("check_programs.py").resolve()
        result = subprocess.run([sys.executable, "-B", checks, "--compiler", compiler, "--target", TARGET,
                                 "--cache", folder / "programs", "--jobs", str(jobs), "--report", report,
                                 "library/...", "tests/programs/..."], cwd=folder, env=env)
        if report.is_file():
            shutil.copyfile(report, output / report.name)
        result.check_returncode()
        check_report(json.loads(report.read_text()))


def check_report(results):
    """A missing, skipped or excepted interpreter test cannot close the host goal."""
    required = "//library/std/tests/collections/loose_collections:loose_collections_interpreter_test"
    matches = [it for it in results if it["name"] == required]
    if len(matches) != 1 or matches[0]["result"] != "ok":
        sys.exit(f"missing a pass for {required}")
    print(f"ok {required} {matches[0]['note']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    for name in ("cross", "facade", "self-host"):
        step = steps.add_parser(name)
        if name == "facade":
            step.add_argument("--shims", required=True, type=Path)
        else:
            step.add_argument("--compiler", required=True, type=Path)
            step.add_argument("--antt", type=Path, help="writes the three generated crates with it first")
            step.add_argument("--jobs", type=int, default=4)
        if name == "self-host":
            step.add_argument("--optimize-interpreter", action="store_true",
                              help="experiment with -O3 for the interpreter in both native stages")
            step.add_argument("--dylib", type=Path, help="AnTT's library, if the shims are those that it was made from")
        step.add_argument("output", type=Path)
    check = steps.add_parser("check")
    check.add_argument("output", type=Path, help="the folder from self-host")
    check.add_argument("--jobs", type=int, default=1, help="parallel program checks, one by default to avoid contention")
    given = parser.parse_args()
    output = given.output.resolve()
    if given.step != "cross":
        require_intel()
    if given.step == "check":
        check_host(output, given.jobs)
        return
    output.mkdir(parents=True, exist_ok=True)

    if given.step == "facade":
        br.build_facade_dylib(given.shims.resolve(), output / "libantt_facade.dylib")
        return
    if given.antt:
        antt = given.antt.resolve()
        gs.generate_table_listings(antt)
        gs.generate_logic_hashes()
        gs.generate_source_hash()
    compiler = given.compiler.resolve()
    if given.step == "cross":
        linker = build_linker(compiler, output / "linker", given.jobs)
        rattle = build_stage(compiler, linker, output / "objects", given.jobs)
    else:
        first = build_stage(compiler, compiler, output / "stage1", given.jobs,
                            optimize_interpreter=given.optimize_interpreter)
        library = output / "stage1/libantt_facade.dylib"
        if given.dylib:
            shutil.copyfile(given.dylib, library)
        else:
            br.build_facade_dylib(output / "stage1/antt.shims", library)
        rattle = build_stage(first, first, output / "stage2", given.jobs,
                             optimize_interpreter=given.optimize_interpreter)
        if not filecmp.cmp(first, rattle, shallow=False):
            sys.exit("the two stages differ")
        print("the two stages are equal", flush=True)
        shutil.copyfile(library, output / library.name)
    shutil.copyfile(rattle, output / "rattle")
    (output / "rattle").chmod(0o755)
    shutil.copyfile(rattle.parent / "antt.shims", output / "antt.shims")


if __name__ == "__main__":
    main()
