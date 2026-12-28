#!/usr/bin/env python3
# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Run the compiler built by windows.sh --cpu x86-64 and its hello.exe inside a Windows guest."""

import argparse
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check_processor():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        sys.exit("Run this test with 64-bit Python inside a Windows guest with -cpu Nehalem")
    import winreg

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        identifier = winreg.QueryValueEx(key, "Identifier")[0]
    # Westmere's QEMU name also mentions Nehalem, but that CPU has model 44.
    if "Nehalem" not in name or "Family 6 Model 26 " not in identifier:
        sys.exit(f"Expected QEMU -cpu Nehalem, got {name} ({identifier})")
    # PF_SSE4_2_INSTRUCTIONS_AVAILABLE is a positive control. Before Windows 10 version 2004
    # even a processor with AVX could give false for all three of these feature queries.
    present = ctypes.windll.kernel32.IsProcessorFeaturePresent
    if not present(38) or present(39) or present(40):
        sys.exit("Nehalem needs SSE4.2 and neither AVX nor AVX2. Check the CPU and Windows version")
    print(f"ok: {name} ({identifier}), SSE4.2, no AVX or AVX2", flush=True)


def test_compiler(build, work):
    compiler = build / "rattle.exe"
    env = dict(os.environ, ANTT_CACHE_DIR=str(work / "antt"), XDG_CACHE_HOME=str(work / "xdg"),
               RATTLE_CACHE=str(work / "cache"), TEMP=str(work), TMP=str(work))

    def run(program, *args, expected=0):
        done = subprocess.run([program, *args], cwd=work, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=600)
        if done.returncode != expected:
            sys.exit(f"{program.name} {' '.join(args)} exited with {done.returncode}, expected {expected}: "
                     f"{done.stdout!r} {done.stderr!r}")
        return done

    if not run(compiler, "--help").stdout.startswith(b"usage: rattle STEP"):
        sys.exit("rattle.exe --help did not print its usage")
    print("ok: rattle.exe --help", flush=True)

    names = ("core", "os", "access", "heap", "global", "alloc", "std")
    for name in names:
        for kind, suffix in (("interface", "rti"), ("codegen-interface", "rtc"), ("object", "rto")):
            shutil.copyfile(build / "std" / f"{name}.{kind}", work / f"{name}.{suffix}")
    shutil.copyfile(Path(__file__).resolve().parents[2] / "programs/hello/src/main.rt", work / "hello.rt")
    inputs = ["--library-crates", ",".join(names), "--crate-name", "hello",
              *(f"{name}={name}.rti" for name in names), "hello=hello.rt,core,std"]
    built = run(compiler, "build", "--unproved", "--baseline", "--output", "hello.exe", *inputs)
    if b"nothing models Windows, so nothing about this program is proved" not in built.stderr:
        sys.exit(f"Missing Windows proof warning: {built.stderr!r}")
    ran = run(work / "hello.exe")
    if ran.stdout != b"hello\n" or ran.stderr:
        sys.exit(f"Wrong output from hello.exe: {ran.stdout!r} {ran.stderr!r}")
    print("ok: rattle.exe built hello.exe and it printed hello", flush=True)

    refused = run(compiler, "build", "--unproved", "-O3", "--output", "optimized.exe", *inputs, expected=1)
    if b"without AVX2" not in refused.stderr or b"--baseline" not in refused.stderr or (work / "optimized.exe").exists():
        sys.exit(f"Expected an explicit refusal of -O3 on this CPU and no executable: {refused.stderr!r}")
    print("ok: the older compiler refused -O3")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="folder containing rattle.exe, rattle_host.dll and std/")
    options = parser.parse_args()
    check_processor()
    with tempfile.TemporaryDirectory(prefix="rattle-nehalem-") as folder:
        test_compiler(options.build.resolve(strict=True), Path(folder))
