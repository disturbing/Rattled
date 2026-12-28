<!-- Copyright 2026 Open Rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# `rattle.exe build` for Windows

Nothing here is proved. `rattle build --unproved` with `--baseline` or `-O3`, whose default target on Windows is `x86_64-windows`, compiles and links a program in one process, with no proof, and its note says that nothing models Windows, so nothing about the program is proved. Only a `rattle` that is built for Windows does it (`bootstrap/windows.sh`); one on Linux refuses and names `link_windows`.

Run it on a Windows machine, with the folder that `bootstrap/windows.sh` wrote and the eight programs that `tests/windows/compiler/reference.sh` wrote (`progs\`): `run.cmd -Build DIR -Programs DIR` (Windows PowerShell 5.1). The standard library is given as built crates, `std\NAME.interface`, `.codegen-interface` and `.object` copied to `NAME.rti`, `.rtc` and `.rto`. If the folder has `NAME.bodies` too, which is `NAME.rtb`, the eight programs are also built with `-O3`. `bootstrap/windows.sh` doesn't write those, and `bootstrap/release/test_release.ps1` does.

It prints one line for each of six steps: the eight programs built, run and compared with `expected.txt`, and the note printed; a second build of the same source writing the same bytes and no `.partial` file; a source with one line changed giving a program that prints the new line, with the built crates' files untouched; an error in the source giving exit 1 and its place, and no file left (every step removes its old output first); a program that is still running when it is built again (Windows will not remove it, so the build stops with a message that names the file, and the program, its file and every other file stay as they were); and the options that are refused for Windows (a dev build, `-O3 --watch`, and a build with no `--unproved`). The exit code is the number of the first step that failed. `-Plant expected|same|syntax|running` breaks one input on purpose, and the step it belongs to (1, 2, 4, 5) must then fail.

## Check an installed compiler across edits

A single `build` reuses the prebuilt standard library but compiles the program's sources again. Starting with [#166](https://github.com/disturbing/rattle/pull/166), Windows builds can keep state between edits with `--baseline --incremental` or `--baseline --watch`. The first rebuilds when you send a line on standard input. The second watches the sources for changes. Both require `--unproved`.

With Python 3.10 or later and the installed `rattle.exe` on your PATH, run these commands in PowerShell from the repository root. The installer writes `std.crates` with paths to that installation's own library.

```powershell
$compiler = (Get-Command rattle.exe).Source
$root = Split-Path -Parent (Split-Path -Parent $compiler)
$test = 'rattle\tests\windows\incremental\random_edits.py', $compiler, "$root\lib\x86_64-windows\std.crates", $env:TEMP
python @test
python @test --watch
```

[The test](../incremental/random_edits.py) prints the seed, then compares each build's diagnostics and executable bytes with a fresh build. A successful build must write a nonempty program. A broken source must leave no executable at the output path. Earlier programs keep running through some edits and must still print their original answers. Each run ends with `0 failed` on success. To replay a failure, pass the same mode and `--seed` followed by the printed number.
