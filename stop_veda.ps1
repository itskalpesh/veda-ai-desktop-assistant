param([Parameter(Mandatory = $true)][string]$Project)
$ErrorActionPreference = 'Stop'
$pidPath = Join-Path $Project 'data\veda-server.pid'
$pythonPath = [System.IO.Path]::GetFullPath((Join-Path $Project '.venv\Scripts\python.exe'))
$stoppedApi = $false

if (Test-Path -LiteralPath $pidPath) {
    $serverPid = 0
    if ([int]::TryParse((Get-Content -Raw -LiteralPath $pidPath), [ref]$serverPid) -and $serverPid -gt 0) {
        $server = Get-Process -Id $serverPid -ErrorAction SilentlyContinue
        if ($server -and $server.Path -and [System.IO.Path]::GetFullPath($server.Path) -ieq $pythonPath) {
            try {
                Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/runtime/stop' -TimeoutSec 15 | Out-Null
                Stop-Process -Id $serverPid -Force -ErrorAction SilentlyContinue
            } catch {
                Write-Output 'Could not reach the VEDA stop endpoint; stopping only the verified VEDA process tree.'
                & taskkill.exe /PID $serverPid /T /F | Out-Null
            }
            Wait-Process -Id $serverPid -Timeout 10 -ErrorAction SilentlyContinue
            $stoppedApi = $true
        } elseif ($server) {
            Write-Warning 'The saved PID does not belong to VEDA; leaving that process untouched.'
        }
    } else {
        Write-Warning 'The VEDA API PID file is invalid; checking only for a verified VEDA model process.'
    }
    Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue
}

# A prior API crash or forced shutdown can leave its local llama-server alive.
# Stop only the configured executable running on VEDA's local model port with a
# model stored in VEDA's configured model directory.
$runtimeExecutable = $env:VEDA_LLAMA_SERVER
if ([string]::IsNullOrWhiteSpace($runtimeExecutable)) {
    $runtimeExecutable = Join-Path $Project 'llama-server\llama-server.exe'
}
$runtimeExecutable = [System.IO.Path]::GetFullPath($runtimeExecutable)
$modelsRoot = $env:VEDA_MODELS_DIR
if ([string]::IsNullOrWhiteSpace($modelsRoot)) { $modelsRoot = Join-Path $Project 'models' }
$modelsRoot = [System.IO.Path]::GetFullPath($modelsRoot).TrimEnd('\') + '\'
$runtimePort = 8081
if (-not [string]::IsNullOrWhiteSpace($env:VEDA_LLAMA_URL)) {
    $runtimeUri = $null
    if ([Uri]::TryCreate($env:VEDA_LLAMA_URL, [UriKind]::Absolute, [ref]$runtimeUri) -and $runtimeUri.IsLoopback) {
        $runtimePort = $runtimeUri.Port
    } else {
        $runtimePort = -1
    }
}

$stoppedModel = $false
if ($runtimePort -gt 0) {
    foreach ($process in (Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        $commandLine = [string]$process.CommandLine
        $executableMatches = [string]::Equals([string]$process.ExecutablePath, $runtimeExecutable, [System.StringComparison]::OrdinalIgnoreCase)
        $portMatches = $commandLine -match ('(?:^|\s)--port\s+' + $runtimePort + '(?:\s|$)')
        $modelMatches = $commandLine.IndexOf($modelsRoot, [System.StringComparison]::OrdinalIgnoreCase) -ge 0
        if ($executableMatches -and $portMatches -and $modelMatches) {
            Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
            Wait-Process -Id $process.ProcessId -Timeout 8 -ErrorAction SilentlyContinue
            $stoppedModel = $true
        }
    }
}

if ($stoppedApi -or $stoppedModel) {
    Write-Output 'VEDA API and its verified local model process have been stopped.'
} else {
    Write-Output 'No running VEDA API or verified VEDA model process was found.'
}
