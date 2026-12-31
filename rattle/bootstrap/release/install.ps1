# Copyright 2026 d-rattle contributors
# SPDX-License-Identifier: Apache-2.0
#
# Installs a prebuilt, native Rattle compiler with its standard library on 64-bit Windows, for this account alone.
#
#   irm https://github.com/disturbing/rattle/releases/download/toolchain-VERSION/install.ps1 | iex
#
# RATTLE_HOME       the folder to install into (default: %LOCALAPPDATA%\Programs\Rattle)
# RATTLE_DOWNLOADS  another place to download from: an address, or a folder that has the archive
#
# It needs Windows PowerShell 5.1 or PowerShell 7, and no administrator. It changes no setting: it prints how to put the
# compiler on the Path. bootstrap/release/package.py fills in the version and the checksums below. This file stays ASCII,
# since Windows PowerShell may read it in the system's own encoding.

& {
    Set-StrictMode -Version 2
    $ErrorActionPreference = 'Stop'
    # Windows PowerShell draws a bar that makes a download many times slower.
    $ProgressPreference = 'SilentlyContinue'

    $version = '@VERSION@'
    $checksums = @{
@CHECKSUMS@
    }
    $released = '@SYSTEMS@'

    # `throw` and not `exit`, which would close the window of someone who pasted the line above.
    function Stop-Install([string]$why) { throw "rattle: $why" }

    if ($env:OS -ne 'Windows_NT') { Stop-Install 'this script is for Windows. The other systems have install.sh' }
    # Not from the environment: on ARM64, a PowerShell for x86-64 is told that it runs on one.
    $processor = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment').PROCESSOR_ARCHITECTURE
    if ($processor -eq 'ARM64') { Stop-Install 'there is no Rattle for Windows on ARM64 yet, only for x86-64. Nothing was installed' }
    if ($processor -ne 'AMD64') { Stop-Install "Rattle needs 64-bit Windows on x86-64, and this one is for $processor. Nothing was installed" }
    $system = 'x86_64-windows'
    if (-not $checksums.ContainsKey($system)) { Stop-Install "there is no Rattle $version for $system. It is released for: $released" }

    $home_ = if ($env:RATTLE_HOME) { $env:RATTLE_HOME } else { Join-Path $env:LOCALAPPDATA 'Programs\Rattle' }
    if ($home_ -notmatch '^[A-Za-z]:[\\/]') { Stop-Install 'RATTLE_HOME has to be a whole path, such as C:\rattle' }
    # The compiler takes a comma for the end of a path.
    if ($home_.Contains(',')) { Stop-Install "the folder $home_ has a comma in its path. Set RATTLE_HOME to another one" }
    $home_ = [IO.Path]::GetFullPath($home_)
    $name = "rattle-$version-$system"
    # A processor without AVX2 got the other build the first time, and keeps it.
    if (Test-Path -LiteralPath (Join-Path $home_ "$name-baseline\installed")) {
        $system = "$system-baseline"
        $name = "$name-baseline"
    }
    $folder = Join-Path $home_ $name
    $downloads = if ($env:RATTLE_DOWNLOADS) { $env:RATTLE_DOWNLOADS.TrimEnd('/', '\') } else { "https://github.com/disturbing/rattle/releases/download/toolchain-$version" }

    # Writes the words that give a build the compiled standard library, and those that give a proof its logic. One word a
    # line, since a folder may have a space in its name, and with a byte order mark, without which Windows PowerShell
    # misreads other letters than ASCII. $at is where the files are now. A crate comes after its dependencies.
    function Write-Words([string]$at) {
        $utf8 = New-Object Text.UTF8Encoding $true
        $final = $folder.Replace('\', '/')
        $crates = 'core', 'os', 'access', 'global', 'alloc', 'heap', 'std'
        foreach ($target in Get-ChildItem -LiteralPath (Join-Path $at 'lib') -Directory) {
            $words = @('--library-crates', ($crates -join ','))
            foreach ($crate in $crates) { $words += "$crate=$final/lib/$($target.Name)/$crate.rti" }
            [IO.File]::WriteAllText((Join-Path $target.FullName 'std.crates'), ($words -join "`n") + "`n", $utf8)
        }

        $words = @('--logic-hashes', "$final/logic.hashes")
        foreach ($line in [IO.File]::ReadAllLines((Join-Path $at 'logic.hashes'))) {
            $library = $line.Split(' ')[0]
            $words += '--logic', "$library=$final/logic/$library"
        }
        [IO.File]::WriteAllText((Join-Path $at 'logic.words'), ($words -join "`n") + "`n", $utf8)
    }

    # What an install left that was stopped from outside. A younger folder may belong to one that still runs, and one with
    # another name than those made below is the user's own.
    if (Test-Path -LiteralPath $home_) {
        Get-ChildItem -LiteralPath $home_ -Directory -Filter 'new.*' | Where-Object { $_.Name -cmatch '^new\.[0-9a-f]{6}$' -and $_.LastWriteTime -lt (Get-Date).AddDays(-1) } |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    }

    if (Test-Path -LiteralPath (Join-Path $folder 'installed')) {
        Write-Host "Rattle $version is already in $folder"
    } elseif (Test-Path -LiteralPath $folder) {
        Stop-Install "$folder exists but isn't a finished install. Move it away and try again"
    } else {
        # Everything happens in here, and the last step gives it its name. The name is short, since a path may have 259 characters.
        $new = Join-Path $home_ ('new.' + [Guid]::NewGuid().ToString('N').Substring(0, 6))
        New-Item -ItemType Directory -Force -Path $new | Out-Null
        try {
            # Twice for a processor without AVX2: the first build says what it lacks, and then the other one is taken.
            while ($true) {
                $file = Join-Path $new 'archive.zip'
                Write-Host "Downloading $name.zip"
                if (Test-Path -LiteralPath $downloads -PathType Container) {
                    Copy-Item -LiteralPath (Join-Path $downloads "$name.zip") -Destination $file
                } else {
                    Invoke-WebRequest -UseBasicParsing -Uri "$downloads/$name.zip" -OutFile $file
                }
                if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $checksums[$system]) {
                    Stop-Install "$name.zip has the wrong checksum, so nothing was installed"
                }
                Write-Host 'Unpacking it'
                Add-Type -AssemblyName System.IO.Compression.FileSystem
                [IO.Compression.ZipFile]::ExtractToDirectory($file, $new)

                # Before anything else, rattle.exe looks for what it needs of the processor, and names what is missing.
                $program = Join-Path $new "$name\bin\rattle.exe"
                $ErrorActionPreference = 'Continue'
                $said = (& $program --help 2>&1 | ForEach-Object { "$_" }) -join ' '
                $status = $LASTEXITCODE
                $ErrorActionPreference = 'Stop'
                if ($status -eq 0) { break }
                if ($said -notmatch 'this processor, or the system on it, lacks ([^.]+(\.\d[^.]*)*)\.') {
                    Stop-Install "the compiler doesn't start here (exit status $status), so nothing was installed. $said"
                }
                $lacks = $Matches[1]
                if ($system.EndsWith('-baseline') -or -not $checksums.ContainsKey("$system-baseline")) {
                    Stop-Install ("this processor lacks $lacks. Rattle for Windows needs a processor with AVX2, as most have since 2015, " +
                        'and a build for older ones is not published yet. A virtual machine may also be hiding it. Nothing was installed')
                }
                Write-Host "This processor lacks $lacks. Installing the build that doesn't use them. A virtual machine may be hiding them."
                Remove-Item -LiteralPath $file, (Join-Path $new $name) -Recurse -Force
                $system = "$system-baseline"
                $name = "$name-baseline"
                $folder = Join-Path $home_ $name
                if (Test-Path -LiteralPath $folder) { Stop-Install "$folder exists but isn't a finished install. Move it away and try again" }
            }

            Write-Words (Join-Path $new $name)
            [IO.File]::WriteAllText((Join-Path $new "$name\installed"), '')
            # A virus scanner may still hold a new file open.
            for ($try = 1; ; $try++) {
                try { [IO.Directory]::Move((Join-Path $new $name), $folder); break }
                catch { if ($try -eq 20) { throw }; Start-Sleep -Milliseconds 500 }
            }
        } finally {
            Remove-Item -LiteralPath $new -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    $bin = Join-Path $folder 'bin'
    $quoted = $folder.Replace("'", "''")
    Write-Host ''
    Write-Host "Rattle $version is ready: $(Join-Path $bin 'rattle.exe')"
    if (($env:Path -split ';') -notcontains $bin) {
        Write-Host 'To use it in this window:'
        Write-Host "  `$env:Path = '$quoted\bin;' + `$env:Path"
        Write-Host 'To use it in every new one, press the Windows key, type "environment variables", choose "Edit environment'
        Write-Host "variables for your account`", and add this folder to Path:  $bin"
    }
    Write-Host 'To build hello.rt with the standard library, for Windows and as WebAssembly:'
    # The build for older processors has no -O3 for the programs that run on them.
    $level = if ($system.EndsWith('-baseline')) { '--baseline' } else { '-O3' }
    Write-Host "  rattle build --unproved $level --crate-name hello --output hello.exe (Get-Content '$quoted\lib\x86_64-windows\std.crates') hello=hello.rt,core,std"
    Write-Host "  rattle build --unproved --target wasm32 --crate-name hello --output hello.wasm (Get-Content '$quoted\lib\wasm32\std.crates') hello=hello.rt,core,std"
    Write-Host 'Nothing about this compiler, or about a program that it builds for Windows, is proved.'
}
