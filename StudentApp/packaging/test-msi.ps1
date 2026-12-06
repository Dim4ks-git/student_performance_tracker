[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Msi
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$msiPath = (Resolve-Path -LiteralPath $Msi).Path
if (-not (Test-Path -LiteralPath $msiPath -PathType Leaf)) {
    throw "MSI file not found: $msiPath"
}

$installRoot = Join-Path $env:ProgramFiles 'StudentApp'
$exePath = Join-Path $installRoot 'StudentApp.exe'
$composePath = Join-Path $installRoot 'app\backend\compose.yaml'
$jvmPath = Join-Path $installRoot 'runtime\bin\server\jvm.dll'

$installed = $false
$origJavaHome = $env:JAVA_HOME
$origPath = $env:PATH
$tempWork = $null
$launchedProc = $null
$trackedPids = [System.Collections.Generic.HashSet[int]]::new()
$launchStartUtc = $null
$testError = $null

Write-Host "Installing MSI silently: $msiPath"
$installProc = Start-Process -FilePath 'msiexec.exe' `
    -ArgumentList @('/i', "`"$msiPath`"", '/qn', '/norestart') `
    -Wait -PassThru

if ($installProc.ExitCode -notin @(0, 3010)) {
    throw "MSI install failed with exit code $($installProc.ExitCode)"
}
$installed = $true
Write-Host "MSI install succeeded (exit code $($installProc.ExitCode))."

try {
    foreach ($required in @($exePath, $composePath, $jvmPath)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
            throw "Required installed file missing: $required"
        }
    }
    $resolvedExe = [System.IO.Path]::GetFullPath($exePath)
    $resolvedJvm = [System.IO.Path]::GetFullPath($jvmPath)
    Write-Host "Verified installed files: $resolvedExe, $composePath, $resolvedJvm"

    $tempWork = Join-Path ([System.IO.Path]::GetTempPath()) ("studentapp-msi-test-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $tempWork -Force | Out-Null

    # Remove JAVA_HOME and any JDK bin directories from PATH before launching
    Remove-Item -Path 'Env:JAVA_HOME' -ErrorAction SilentlyContinue
    $filteredPathEntries = @()
    $origJavaHomeTrimmed = if ($origJavaHome) { $origJavaHome.Trim().TrimEnd('\') } else { $null }
    $pathText = if ($origPath) { $origPath } else { '' }
    foreach ($entry in ($pathText -split ';')) {
        if ([string]::IsNullOrWhiteSpace($entry)) {
            continue
        }
        $trimmed = $entry.Trim().TrimEnd('\')
        if ($origJavaHomeTrimmed -and (
            $trimmed.Equals($origJavaHomeTrimmed, [System.StringComparison]::OrdinalIgnoreCase) -or
            $trimmed.StartsWith("$origJavaHomeTrimmed\", [System.StringComparison]::OrdinalIgnoreCase)
        )) {
            continue
        }
        if ((Test-Path -LiteralPath (Join-Path $trimmed 'java.exe') -PathType Leaf) -or
            (Test-Path -LiteralPath (Join-Path $trimmed 'javaw.exe') -PathType Leaf) -or
            (Test-Path -LiteralPath (Join-Path $trimmed 'jpackage.exe') -PathType Leaf)) {
            continue
        }
        $filteredPathEntries += $entry
    }
    $env:PATH = ($filteredPathEntries -join ';')

    $launchStartUtc = (Get-Date).ToUniversalTime().AddSeconds(-1)
    $launchedProc = Start-Process -FilePath $resolvedExe -WorkingDirectory $tempWork -PassThru
    [void]$trackedPids.Add($launchedProc.Id)
    Write-Host "Launched installed StudentApp.exe (PID $($launchedProc.Id)) from $tempWork"

    $deadline = (Get-Date).AddSeconds(60)
    $matchedProcess = $null

    while ((Get-Date) -lt $deadline) {
        $candidates = @()
        try {
            $candidates = @(Get-Process -Name 'StudentApp' -ErrorAction SilentlyContinue)
        } catch {
            $candidates = @()
        }

        $matchingAlive = $false
        foreach ($proc in $candidates) {
            try {
                $proc.Refresh()
                $procPath = $null
                try {
                    $procPath = $proc.MainModule.FileName
                } catch {
                    $procPath = $proc.Path
                }
                if (-not $procPath) {
                    continue
                }
                if ([System.IO.Path]::GetFullPath($procPath) -ine $resolvedExe) {
                    continue
                }
                if (-not $trackedPids.Contains($proc.Id)) {
                    if ($proc.StartTime.ToUniversalTime() -ge $launchStartUtc) {
                        [void]$trackedPids.Add($proc.Id)
                    } else {
                        continue
                    }
                }
                $matchingAlive = $true
                if ($proc.MainWindowTitle -eq 'Student Form') {
                    $matchedProcess = $proc
                    break
                }
            } catch {
                continue
            }
        }

        if ($matchedProcess) {
            break
        }

        $launchedProc.Refresh()
        if ($launchedProc.HasExited -and -not $matchingAlive) {
            throw "Installed StudentApp.exe exited before showing 'Student Form' (exit code $($launchedProc.ExitCode))"
        }

        Start-Sleep -Milliseconds 500
    }

    if (-not $matchedProcess) {
        throw "Timed out after 60s waiting for installed StudentApp.exe window titled 'Student Form'"
    }

    $loadedJvm = $null
    foreach ($module in $matchedProcess.Modules) {
        if ($module.ModuleName -ieq 'jvm.dll') {
            $loadedJvm = [System.IO.Path]::GetFullPath($module.FileName)
            break
        }
    }
    if (-not $loadedJvm) {
        throw "Could not find loaded jvm.dll module in StudentApp.exe (PID $($matchedProcess.Id))"
    }
    if ($loadedJvm -ine $resolvedJvm) {
        throw "Loaded jvm.dll ($loadedJvm) does not match private runtime ($resolvedJvm)"
    }

    Write-Host "Verified window title 'Student Form' on PID $($matchedProcess.Id) with private JVM: $loadedJvm"
}
catch {
    $testError = $_
}
finally {
    if ($null -ne $origJavaHome) {
        $env:JAVA_HOME = $origJavaHome
    } else {
        Remove-Item -Path 'Env:JAVA_HOME' -ErrorAction SilentlyContinue
    }
    $env:PATH = $origPath

    foreach ($pidToStop in $trackedPids) {
        $proc = Get-Process -Id $pidToStop -ErrorAction SilentlyContinue
        if ($proc) {
            try {
                Stop-Process -Id $pidToStop -Force -ErrorAction SilentlyContinue
                $proc.WaitForExit(10000) | Out-Null
            } catch {
                # Ignore already-exited processes
            }
        }
    }

    if ($tempWork -and (Test-Path -LiteralPath $tempWork)) {
        Remove-Item -LiteralPath $tempWork -Recurse -Force -ErrorAction SilentlyContinue
    }

    if ($installed) {
        Write-Host "Uninstalling MSI silently: $msiPath"
        $uninstallProc = Start-Process -FilePath 'msiexec.exe' `
            -ArgumentList @('/x', "`"$msiPath`"", '/qn', '/norestart') `
            -Wait -PassThru
        if ($uninstallProc.ExitCode -notin @(0, 3010)) {
            $uninstallErr = "MSI uninstall failed with exit code $($uninstallProc.ExitCode)"
            if ($testError) {
                Write-Warning $uninstallErr
            } else {
                $testError = [System.Exception]::new($uninstallErr)
            }
        } else {
            Write-Host "MSI uninstall succeeded (exit code $($uninstallProc.ExitCode))."
        }
    }
}

if ($testError) {
    throw $testError
}
