# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0

# first_run.ps1 -Build DIR -Expected FILE [-Work DIR]
#
# Do the programs of tests\windows print what expected.txt says? Does std on Windows answer as on Linux, but for what $stays
# lists? And how much stack does a spawned thread have? DIR holds rattle.exe, rattle_host.dll and std\
# (what bootstrap/windows.sh writes). FILE is what watch.rt prints on Linux. Needs rustc, for the DLL.
#
#   programs  tests\windows\src and exact, built with rattle.exe and run by run.cmd: with --baseline, and with -O3 if std\ has
#             the library's bodies (bootstrap/release/test_release.ps1 puts them there)
#   watch     files: under their own lock and another's, opened to append, made read-only, deleted
#   console   standard output and a copy of its descriptor in a real console
#   stack     code of a DLL that uses up a spawned thread's stack. The process has to end
#
# Every answer has to be Linux's, but for those in $stays, which have to be what stands there. The exit code is 1 if any answer is
# another one, if a stack was overrun and the program went on, or if something could not be built or run at all.
param([Parameter(Mandatory)][string]$Build, [Parameter(Mandatory)][string]$Expected, [string]$Work = "$env:TEMP\first-run")
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$rattle = (Resolve-Path "$Build\rattle.exe").Path
$std = (Resolve-Path "$Build\std").Path
$Expected = (Resolve-Path $Expected).Path
New-Item -ItemType Directory -Path $Work | Out-Null
$work = (Resolve-Path $Work).Path
$names = 'core', 'os', 'access', 'heap', 'global', 'alloc', 'std'
$libraries = $names -join ','
$failed = 0

# What stays different from Linux, as std's text says: a file opened only to append can't be locked, and write_at on a file
# created read-only is refused.
$stays = @{
    'append only, lock' = 'errno 13'
    'append only, unlock' = 'errno 13'
    'append only, try_lock' = 'errno 13'
    'append only, unlock again' = 'errno 13'
    'append only, lock_shared' = 'errno 13'
    'append only, unlock at last' = 'errno 13'
    'made read-only, write_at' = 'errno 13'
}

function Rattle([string[]]$arguments) {
    # Its notes are on standard error, which must not stop this script.
    $ErrorActionPreference = 'Continue'
    $text = & $rattle @arguments 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "rattle.exe $($arguments[0]) ended with ${LASTEXITCODE}: $text" }
}
function Compile([string]$name) {
    $below = @($names | ForEach-Object { '--interface', "$std\$_.interface", '--codegen-interface', "$std\$_.codegen-interface" })
    Rattle (@('object', '--target', 'x86_64-windows', '--baseline', '--library-crates', $libraries, '--crate-name', $name, '--output', "$work\$name.object") + $below + "$here\$name.rt")
}
function Link([string]$name, [string[]]$options) {
    Rattle (@('link', '--unproved', '--target', 'x86_64-windows', '--library-crates', $libraries, '--crate-name', $name, '--output', "$work\$name.exe") + $options + "$work\$name.object" + @($names | ForEach-Object { "$std\$_.object" }))
}
# Runs a program with its output in files, and stops it after a minute. Returns the exit code, or 'hangs', and the text.
function Run([string]$program, [string[]]$arguments, [string]$folder) {
    $options = @{ FilePath = $program; WorkingDirectory = $folder; PassThru = $true; NoNewWindow = $true
        RedirectStandardOutput = "$work\out.txt"; RedirectStandardError = "$work\err.txt" }
    if ($arguments) { $options.ArgumentList = $arguments }
    $process = Start-Process @options
    $null = $process.Handle  # Without this, PowerShell 5.1 loses the exit code.
    if ($process.WaitForExit(60000)) { $code = '0x{0:X8}' -f $process.ExitCode } else { $process.Kill(); $process.WaitForExit(); $code = 'hangs' }
    return @{ Code = $code; Text = [IO.File]::ReadAllText("$work\out.txt"); Error = [IO.File]::ReadAllText("$work\err.txt").Trim() }
}

# Compiles and links a program as tests\windows\build.sh does, or builds it with -O3. Returns the size of the .exe.
function Make([string]$source, [string]$exe, [string]$level) {
    if ($level -eq '-O3') {
        Rattle (@('build', '--unproved', '-O3', '--library-crates', $libraries, '--crate-name', 'app', '--output', $exe) + @($names | ForEach-Object { "$_=$work\library\$_.rti" }) + "app=$source,$libraries")
        return (Get-Item $exe).Length
    }
    $below = @($names | ForEach-Object { '--interface', "$std\$_.interface", '--codegen-interface', "$std\$_.codegen-interface" })
    Rattle (@('object', '--target', 'x86_64-windows', '--baseline', '--library-crates', $libraries, '--crate-name', 'app', '--output', "$work\app.object") + $below + $source)
    Rattle (@('link', '--unproved', '--target', 'x86_64-windows', '--library-crates', $libraries, '--crate-name', 'app', '--output', $exe, "$work\app.object") + @($names | ForEach-Object { "$std\$_.object" }))
    return (Get-Item $exe).Length
}
# Makes the program of `exact` with $bytes bytes of constants.
function Probe([int]$bytes, [string]$folder, [string]$level) {
    [IO.File]::WriteAllText("$work\exact.rt", [IO.File]::ReadAllText("$here\..\exact\main.rt.in").Replace('@N@', "$bytes"))
    return Make "$work\exact.rt" "$folder\exact.exe" $level
}
# The lines of each program in what run.cmd prints.
function Parts([string[]]$lines) {
    $parts = [ordered]@{}
    $name = ''
    foreach ($line in $lines) {
        $line = $line.TrimEnd()
        if ($line.StartsWith('== ')) { $name = $line.Substring(3); $parts[$name] = '' } else { $parts[$name] += "$line|" }
    }
    return $parts
}

$levels = @('--baseline')
if (Test-Path "$std\std.bodies") {
    $levels += '-O3'
    New-Item -ItemType Directory "$work\library" | Out-Null
    foreach ($name in $names) {
        foreach ($kind in @('interface', 'rti'), @('codegen-interface', 'rtc'), @('bodies', 'rtb')) {
            Copy-Item "$std\$name.$($kind[0])" "$work\library\$name.$($kind[1])"
        }
    }
}
foreach ($level in $levels) { "== programs, $level"
try {
    $folder = (New-Item -ItemType Directory "$work\programs$level").FullName
    foreach ($source in Get-ChildItem "$here\..\src\*.rt") { $null = Make $source.FullName "$folder\$($source.BaseName).exe" $level }
    # The length at which the constants just fill their pages, which is where the file grows by one (build.sh looks at .rdata).
    $low, $high, $base = 0, 4096, (Probe 0 $folder $level)
    if ((Probe $high $folder $level) -le $base) { throw '4,096 more bytes of constants did not add a page' }
    while ($high - $low -gt 1) {
        $middle = [Math]::Floor(($low + $high) / 2)
        if ((Probe $middle $folder $level) -gt $base) { $high = $middle } else { $low = $middle }
    }
    $null = Probe $high $folder $level
    $want = Parts ([IO.File]::ReadAllLines("$here\..\expected.txt"))
    $got = Parts @(cmd /d /c "$here\..\run.cmd" $folder)
    foreach ($name in $want.Keys) {
        if ($got.Contains($name) -and $got[$name] -ceq $want[$name]) { "ok       ${name}: $($want[$name])" }
        else { "WRONG    ${name}: $(if ($got.Contains($name)) { $got[$name] })   (has to be: $($want[$name]))"; $failed = 1 }
    }
    if ($want.Count -ne $got.Count -or $want.Count -lt 14) { "WRONG    $($got.Count) programs ran, and expected.txt has $($want.Count)"; $failed = 1 }
} catch { "FAILED: $_"; $failed = 1 }
}

'== files'
try {
    Compile 'watch'; Link 'watch' @()
    New-Item -ItemType Directory "$work\files" | Out-Null
    $r = Run "$work\watch.exe" @() "$work\files"
    $got = @($r.Text -split "`r?`n" | Where-Object { $_ })
    $want = @([IO.File]::ReadAllText($Expected) -split "`r?`n" | Where-Object { $_ })
    $found = 0
    for ($i = 0; $i -lt [Math]::Max($got.Count, $want.Count); $i++) {
        $what = "$($want[$i])" -replace ': [^:]*$', ''
        $wanted = $want[$i]
        $note = ''
        if ($stays.ContainsKey($what)) { $found++; $wanted = "${what}: $($stays[$what])"; $note = "   (stays different: Linux says `"$($want[$i])`")" }
        if ($null -ne $wanted -and $got[$i] -ceq $wanted) { "ok       $wanted$note" }
        else { "WRONG    $($got[$i])   (has to be: $wanted)"; $failed = 1 }
    }
    if ($found -ne $stays.Count) { "WRONG    Linux's answers have $found of the $($stays.Count) lines that stay different"; $failed = 1 }
    if ($r.Code -ne '0x00000000') { "watch.exe ended with $($r.Code): $($r.Error)"; $failed = 1 }
} catch { "FAILED: $_"; $failed = 1 }

'== console'
try {
    Compile 'console'; Link 'console' @()
    # A process of its own, since a step of CI has no console that can be read.
    $child = Start-Process powershell -PassThru -WindowStyle Hidden -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\console.ps1`"", "`"$work`""
    if (-not $child.WaitForExit(60000)) { $child.Kill(); throw 'console.ps1 hangs' }
    if (-not (Test-Path "$work\screen.txt")) { throw 'console.ps1 wrote nothing' }
    $letters = [string][char]0xE4 + [char]0xF6 + [char]0xFC + [char]0x20AC
    $screen = [IO.File]::ReadAllText("$work\screen.txt")
    foreach ($line in 'output', 'copy') {
        if ($screen.Contains("$line $letters")) { "ok       the console shows the letters of: $line" } else { "WRONG    the console doesn't show the letters of: $line"; $failed = 1 }
    }
    'the console, with each letter that is not ASCII as its number:'
    ($screen.Trim() -replace "`r", '') -split "`n" | ForEach-Object { '  ' + [regex]::Replace($_, '[^\x20-\x7E]', { param($m) '<{0:X4}>' -f [int][char]$m.Value }) }
    $answers = [IO.File]::ReadAllText("$work\answers.txt").Trim() -split "`r?`n"
    foreach ($line in 'output is a terminal: true', 'copy is a terminal: true', 'copy, write: true') {
        if ($answers -ccontains $line) { "ok       $line" } else { "WRONG    not said: $line. Said: $($answers -join '; ')"; $failed = 1 }
    }
} catch { "FAILED: $_"; $failed = 1 }

'== the stack of a spawned thread, used up by code of a DLL'
try {
    Push-Location $work
    $ErrorActionPreference = 'Continue'
    $text = rustc --edition 2021 -O --crate-type cdylib --crate-name first_run -o "$work\first_run.dll" "$here\stack.rs" 2>&1 | Out-String
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    Pop-Location
    if ($code -ne 0) { throw "rustc: $text" }
    Compile 'stack'; Link 'stack' @('--image', "$work\first_run.dll")
    $mib = 1048576
    foreach ($size in 0, (16 * $mib)) {
        # The default is as much as the first thread has, which is 8 MiB. `spawn` in compiler/backend/windows/src/routines.rt
        # commits 8 KiB less than the next whole MiB above such a size, and Windows reserves that MiB. So the DLL's code has
        # almost 1 MiB more than was asked, and past the reserve it has nothing.
        $has = if ($size -eq 0) { 8 * $mib } else { $size }
        $reserve = $has + $mib
        foreach ($kind in 'small', 'large') {
            $frame = if ($kind -eq 'small') { 1024 } else { 262144 }
            # It has room for these, so it has to come back. The large frames may use one frame more than was asked.
            $cases = @(foreach ($bytes in ($has / 2), ($has + 65536)) { @{ Bytes = $bytes; Returns = $true } })
            if ($kind -eq 'small') { $cases += @{ Bytes = $reserve - 8192 - 65536; Returns = $true } }
            foreach ($bytes in $reserve, ($has + 64 * $mib)) { $cases += @{ Bytes = $bytes; Returns = $false } }
            foreach ($case in $cases) {
                $r = Run "$work\stack.exe" @("$size", $kind, "$($case.Bytes)") $work
                $returned = $r.Text -match 'returned'
                $what = "stack $has, frames of $frame, uses $($case.Bytes): $($r.Code)$(if ($returned) { ', returned' })"
                if ($case.Returns) { $good = $returned -and $r.Code -eq '0x00000000' } else { $good = -not $returned -and $r.Code -notin '0x00000000', 'hangs' }
                if ($good) { "ok       $what" } else { "WRONG    $what $($r.Error)"; $failed = 1 }
            }
        }
    }
} catch { "FAILED: $_"; $failed = 1 }
exit $failed
