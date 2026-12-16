# Shared helpers for the Windows scripts. Works in Windows PowerShell 5.1 (built into Windows) and PowerShell 7.

$ErrorActionPreference = "Stop"

function Invoke-Native {
    # Run an external program and stop if it fails. PowerShell 5.1 does not stop on a non-zero exit code by itself.
    # Plain function with $args on purpose: an advanced function would try to bind "-n" or "--timeout" to itself.
    $exe = $args[0]
    $rest = @($args | Select-Object -Skip 1)
    & $exe @rest
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed (exit code $LASTEXITCODE): $exe $($rest -join ' ')"
    }
}

function Test-Native {
    # Run an external program quietly and return $true if it succeeded. Never throws.
    $exe = $args[0]
    $rest = @($args | Select-Object -Skip 1)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"   # in 5.1, redirected stderr would otherwise become a terminating error
    try {
        & $exe @rest *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Assert-Tool {
    param([string]$Name, [string]$InstallHint)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "'$Name' was not found. $InstallHint Then close and reopen PowerShell."
    }
}

function Assert-DockerRunning {
    Assert-Tool "docker" "Install Docker Desktop: winget install -e --id Docker.DockerDesktop"
    if (-not (Test-Native docker info)) {
        throw "Docker is installed but not running. Open Docker Desktop, wait until it says 'Engine running', then retry."
    }
}
