<!-- Copyright 2026 d-rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# Run the Windows compiler and hello.exe on Nehalem

This is the guest test for `windows.older`. It checks an unproved Windows build.

1. On Linux, from `rattle/` after [bootstrapping](../../../README.md#building-from-source), build the older compiler.
   Pass the [Windows host DLL](../../../bootstrap/image/windows/build.ps1) for the same sources.

   ```sh
   bootstrap/windows.sh --cpu x86-64 /path/to/rattle_host.dll
   ```

2. Boot a 64-bit Windows 10 version 2004 or later VM with `qemu-system-x86_64 -accel tcg -cpu Nehalem` and the VM's usual
   disk, memory and other settings. Use QEMU's default [Nehalem model](https://github.com/qemu/qemu/blob/master/target/i386/cpu.c).
   The script checks the guest's processor name and model. It also uses
   [IsProcessorFeaturePresent](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent)
   to require SSE4.2 and reject AVX and AVX2. An unsuitable guest fails the test.
3. Copy `rattle.exe`, `rattle_host.dll` and `std\` from `build/windows-x64-v1/` to one local folder in the guest.
   Keep [nehalem.py](nehalem.py) and the [hello source](../../programs/hello/src/main.rt) at their checkout paths.
   With 64-bit Python 3.8 or later, run this from the repository root inside Windows.

   ```powershell
   python rattle\tests\windows\older\nehalem.py C:\rattle\windows-x64-v1
   ```

The script runs `rattle.exe --help`, builds hello with `--unproved --baseline` and the supplied library,
checks the Windows proof warning and runs the resulting `hello.exe`. The program must print exactly one line,
`hello`, and exit successfully. A second build with `-O3` must refuse the unsupported instruction set and leave no
binary. A successful run prints four `ok` lines and exits with zero. Each run uses its own temporary directory.
