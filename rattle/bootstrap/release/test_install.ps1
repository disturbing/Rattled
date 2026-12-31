# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
#
# test_install.ps1: tests install.ps1 with a small stand-in for the archive, in the PowerShell that runs it: 5.1 or 7. It needs
# python for a server on this machine, and csc.exe of the .NET Framework, which Windows has, for the stand-in's rattle.exe.
#
# It writes into a new folder in %LOCALAPPDATA% (%TEMP% may have a short name, such as RUNNER~1) and, for the test of ARM64, into one key of its own below HKCU:\Software. Both go again.
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$shell = (Get-Process -Id $PID).Path
$work = (New-Item -ItemType Directory -Path (Join-Path $env:LOCALAPPDATA ('rattle-test-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)))).FullName
$version = '012345678'
$name = "rattle-$version-x86_64-windows"
$about = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment'
$script:failed = 0
function Check([string]$what, [bool]$holds, [string]$more = '') {
    if ($holds) { "ok: $what" } else { $script:failed++; "FAILED: $what. $more" }
}
"PowerShell $($PSVersionTable.PSVersion)"

# ---- The stand-ins

$source = @'
class Program {
    static int Main(string[] words) {
        if (words.Length != 1 || words[0] != "--help") return 3;
        string wait = System.Environment.GetEnvironmentVariable("STAND_IN_WAITS");
        if (!string.IsNullOrEmpty(wait)) { System.IO.File.WriteAllText(wait, "here"); System.Threading.Thread.Sleep(120000); }
        if (OLD) { System.Console.Error.WriteLine("error: this processor, or the system on it, lacks SSE4.2, AVX2, FMA. This build needs x86-64-v3."); return 1; }
        System.Console.WriteLine("usage: rattle STEP");
        return 0;
    }
    const bool OLD = @OLD@;
}
'@
Add-Type -AssemblyName System.IO.Compression.FileSystem
# Writes a folder like the one that `package.py finish` writes.
function New-Dist([string]$dist, [string]$old, [string]$system = 'x86_64-windows') {
    $name = "rattle-$version-$system"
    $root = "$work\made-$dist\$name"
    foreach ($folder in 'bin', 'lib\x86_64-windows', 'lib\wasm32') { New-Item -ItemType Directory -Force "$root\$folder" | Out-Null }
    [IO.File]::WriteAllText("$work\$dist.cs", $source.Replace('@OLD@', $old))
    $said = & "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /warn:0 "/out:$root\bin\rattle.exe" "$work\$dist.cs"
    if ($LASTEXITCODE -ne 0) { throw "csc: $said" }
    [IO.File]::WriteAllText("$root\logic.hashes", "std 01 Lib.antt`nnative 02 Lib.antt`n")
    foreach ($target in 'x86_64-windows', 'wasm32') { [IO.File]::WriteAllText("$root\lib\$target\core.rti", 'core') }
    New-Item -ItemType Directory "$work\$dist" | Out-Null
    [IO.Compression.ZipFile]::CreateFromDirectory("$work\made-$dist", "$work\$dist\$name.zip")
    $sum = (Get-FileHash "$work\$dist\$name.zip" -Algorithm SHA256).Hash.ToLower()
    $script = [IO.File]::ReadAllText("$PSScriptRoot\install.ps1")
    foreach ($pair in @('@VERSION@', $version), @('@CHECKSUMS@', "    '$system' = '$sum'"), @('@SYSTEMS@', $system)) {
        if (($script -split $pair[0]).Count -ne 2) { throw "install.ps1 has to have $($pair[0]) once" }
        $script = $script.Replace($pair[0], $pair[1])
    }
    [IO.File]::WriteAllText("$work\$dist\install.ps1", $script)
    "$work\$dist"
}

# The line that a user types, in a process of its own. An error comes without the breaks that a console puts into it.
[IO.File]::WriteAllText("$work\run.ps1", @'
param([string]$From)
try {
    if ($From -like 'http*') { irm $From | iex } else { Get-Content -Raw -LiteralPath $From | iex }
} catch { [Console]::Out.WriteLine("THROWN $($_.Exception.Message)"); exit 1 }
'@)
function Install([string]$from, [string]$at, [string]$downloads) {
    $env:RATTLE_HOME, $env:RATTLE_DOWNLOADS = $at, $downloads
    # Not with Out-String, which breaks long lines.
    $said = @(& $shell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$work\run.ps1" $from) -join "`n"
    @{ Code = $LASTEXITCODE; Said = $said }
}
function Names([string]$folder) { if (Test-Path -LiteralPath $folder) { (Get-ChildItem -LiteralPath $folder -Force | Sort-Object Name | ForEach-Object Name) -join ' ' } else { '' } }
function Settings {
    $all = foreach ($key in 'HKCU:\Environment', $about) {
        $it = Get-Item -LiteralPath $key
        foreach ($value in $it.GetValueNames() | Sort-Object) { "$key $value=$($it.GetValue($value, '', 'DoNotExpandEnvironmentNames'))" }
    }
    $all -join "`n"
}

$server = $null
$testKey = "HKCU:\Software\$(Split-Path -Leaf $work)"
$kept = $env:RATTLE_HOME, $env:RATTLE_DOWNLOADS
try {
    $dist = New-Dist 'dist' 'false'
    $forOld = New-Dist 'old' 'true'

    # ---- An install from an address, as from GitHub, into a folder whose name has a space and a letter that isn't ASCII

    $free = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), 0
    $free.Start(); $port = $free.LocalEndpoint.Port; $free.Stop()
    $server = Start-Process python -PassThru -WindowStyle Hidden -ArgumentList '-m', 'http.server', $port, '--bind', '127.0.0.1', '--directory', "`"$dist`""
    $address = "http://127.0.0.1:$port"
    for ($try = 1; ; $try++) {
        try { Invoke-WebRequest -UseBasicParsing "$address/install.ps1" | Out-Null; break }
        catch { if ($try -eq 40) { throw }; Start-Sleep -Milliseconds 500 }
    }
    $at = "$work\a h$([char]0xF6)me\Rattle"
    $folder = "$at\$name"
    $before = Settings
    $done = Install "$address/install.ps1" $at $address
    Check 'installs with irm | iex' ($done.Code -eq 0 -and (Test-Path -LiteralPath "$folder\bin\rattle.exe")) $done.Said
    Check 'leaves nothing else' ((Names $at) -eq $name) (Names $at)
    Check 'changes no setting' ((Settings) -ceq $before)
    Check 'says how to put it on the Path' ($done.Said.Contains('$env:Path = ') -and $done.Said.Contains('environment variables')) $done.Said
    $crates = 'core', 'os', 'access', 'global', 'alloc', 'heap', 'std'
    foreach ($target in 'x86_64-windows', 'wasm32') {
        $want = @('--library-crates', ($crates -join ',')) + @($crates | ForEach-Object { "$_=$($folder.Replace('\', '/'))/lib/$target/$_.rti" })
        $words = @(Get-Content -LiteralPath "$folder\lib\$target\std.crates")
        Check "names the library for $target" (($words -join '|') -ceq ($want -join '|')) ($words -join '|')
    }
    $words = @(Get-Content -LiteralPath "$folder\logic.words")
    Check 'names the logic' ($words.Count -eq 6 -and $words[5] -ceq "native=$($folder.Replace('\', '/'))/logic/native") ($words -join '|')

    # ---- A second run, which also clears what an old one left

    $time = (Get-Item -LiteralPath "$folder\installed").LastWriteTimeUtc
    foreach ($left in 'new.00000a', 'new.00000b', 'new.photos') { New-Item -ItemType Directory "$at\$left\part" | Out-Null }
    foreach ($left in 'new.00000a', 'new.photos') { (Get-Item -LiteralPath "$at\$left").LastWriteTime = (Get-Date).AddDays(-2) }
    $done = Install "$dist\install.ps1" $at "$work\nowhere"
    Check 'a second run says that it is there, and downloads nothing' ($done.Code -eq 0 -and $done.Said.Contains('already') -and -not $done.Said.Contains('Downloading')) $done.Said
    Check 'a second run changes nothing' ((Get-Item -LiteralPath "$folder\installed").LastWriteTimeUtc -eq $time)
    Check 'it removes what an install left days ago, and nothing younger or of another name' ((Names $at) -eq "new.00000b new.photos $name") (Names $at)

    # ---- An install that is stopped from outside, and the next one

    $at = "$work\stopped"
    $env:RATTLE_HOME, $env:RATTLE_DOWNLOADS, $env:STAND_IN_WAITS = $at, $dist, "$work\waits"
    $stopped = Start-Process $shell -PassThru -WindowStyle Hidden -ArgumentList '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "`"$work\run.ps1`"", "`"$dist\install.ps1`""
    $env:STAND_IN_WAITS = $null
    for ($i = 0; $i -lt 120 -and -not (Test-Path "$work\waits"); $i++) { Start-Sleep -Milliseconds 500 }
    $reached = Test-Path "$work\waits"
    Stop-Process -Id $stopped.Id -Force
    $stopped.WaitForExit()
    Get-Process rattle -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$at\*" } | ForEach-Object { Stop-Process -Id $_.Id -Force; $_.WaitForExit() }
    Check 'an install that is stopped leaves no finished one' ($reached -and -not (Test-Path "$at\$name") -and (Names $at) -like 'new.*') "reached: $reached, $(Names $at)"
    $done = Install "$dist\install.ps1" $at $dist
    Check 'the next one works' ($done.Code -eq 0 -and (Test-Path "$at\$name\installed")) $done.Said

    # ---- What it refuses. Each leaves nothing

    $damaged = (New-Item -ItemType Directory "$work\damaged").FullName
    $bytes = [IO.File]::ReadAllBytes("$dist\$name.zip")
    $middle = [int]($bytes.Length / 2)
    $bytes[$middle] = $bytes[$middle] -bxor 1
    [IO.File]::WriteAllBytes("$damaged\$name.zip", $bytes)
    $done = Install "$dist\install.ps1" "$work\refused-1" $damaged
    Check 'refuses an archive with a wrong checksum, before it unpacks it' ($done.Code -eq 1 -and $done.Said.Contains('wrong checksum') -and -not $done.Said.Contains('Unpacking') -and (Names "$work\refused-1") -eq '') $done.Said

    $done = Install "$dist\install.ps1" "$work\refused-2" "$address/nothing"
    Check 'ends if there is no such archive' ($done.Code -eq 1 -and (Names "$work\refused-2") -eq '') $done.Said

    $done = Install "$forOld\install.ps1" "$work\refused-3" $forOld
    Check 'refuses a processor without AVX2, and says what it lacks' ($done.Code -eq 1 -and $done.Said.Contains('this processor lacks SSE4.2, AVX2, FMA. ') -and (Names "$work\refused-3") -eq '') $done.Said

    # A release with both builds: the second is taken by itself, and again the next time.
    $both = (New-Item -ItemType Directory "$work\both").FullName
    $forBoth = New-Dist 'second' 'false' 'x86_64-windows-baseline'
    Copy-Item "$forOld\$name.zip", "$forBoth\$name-baseline.zip" $both
    $sums = @{}
    foreach ($file in Get-ChildItem $both -Filter *.zip) { $sums[$file.Name] = (Get-FileHash $file.FullName -Algorithm SHA256).Hash.ToLower() }
    $script = [IO.File]::ReadAllText("$PSScriptRoot\install.ps1")
    $rows = "    'x86_64-windows' = '$($sums["$name.zip"])'`r`n    'x86_64-windows-baseline' = '$($sums["$name-baseline.zip"])'"
    $script = $script.Replace('@VERSION@', $version).Replace('@CHECKSUMS@', $rows).Replace('@SYSTEMS@', 'x86_64-windows, x86_64-windows-baseline')
    [IO.File]::WriteAllText("$both\install.ps1", $script)
    $done = Install "$both\install.ps1" "$work\older" $both
    Check 'takes the other build on a processor without AVX2' ($done.Code -eq 0 -and (Test-Path "$work\older\$name-baseline\installed") -and (Names "$work\older") -eq "$name-baseline") $done.Said
    $done = Install "$both\install.ps1" "$work\older" $both
    Check 'and keeps it the next time, without a download' ($done.Code -eq 0 -and -not $done.Said.Contains('Downloading') -and (Names "$work\older") -eq "$name-baseline") $done.Said

    New-Item -Path $testKey | Out-Null
    $script = [IO.File]::ReadAllText("$dist\install.ps1")
    if (-not $script.Contains($about)) { throw 'install.ps1 no longer reads the processor where this test expects it' }
    [IO.File]::WriteAllText("$work\elsewhere.ps1", $script.Replace($about, $testKey))
    foreach ($case in @('ARM64', 'no Rattle for Windows on ARM64'), @('x86', '64-bit Windows')) {
        Set-ItemProperty -Path $testKey -Name PROCESSOR_ARCHITECTURE -Value $case[0]
        $done = Install "$work\elsewhere.ps1" "$work\refused-4" $dist
        Check "refuses Windows on $($case[0])" ($done.Code -eq 1 -and $done.Said.Contains($case[1]) -and -not (Test-Path "$work\refused-4")) $done.Said
    }

    New-Item -ItemType Directory "$work\other\$name" | Out-Null
    [IO.File]::WriteAllText("$work\other\$name\mine.txt", 'mine')
    $done = Install "$dist\install.ps1" "$work\other" $dist
    Check 'leaves a folder alone that it did not make' ($done.Code -eq 1 -and $done.Said.Contains("isn't a finished install") -and (Names "$work\other\$name") -eq 'mine.txt') $done.Said

    foreach ($case in @('some\folder', 'whole path'), @("$work\a,b", 'comma')) {
        $done = Install "$dist\install.ps1" $case[0] $dist
        Check "refuses a RATTLE_HOME for its $($case[1])" ($done.Code -eq 1 -and $done.Said.Contains($case[1])) $done.Said
    }
} finally {
    $env:RATTLE_HOME, $env:RATTLE_DOWNLOADS = $kept
    $env:STAND_IN_WAITS = $null
    if ($server -and -not $server.HasExited) { Stop-Process -Id $server.Id -Force; $server.WaitForExit() }
    Remove-Item -Path $testKey -Recurse -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
"$script:failed failed"
exit [Math]::Min($script:failed, 1)
