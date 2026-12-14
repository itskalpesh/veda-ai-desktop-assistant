param(
    [Parameter(Mandatory = $true)][string]$Python,
    [Parameter(Mandatory = $true)][string]$Project
)

$ErrorActionPreference = 'Stop'
$appUrl = 'http://127.0.0.1:8000/'
$healthUrl = 'http://127.0.0.1:8000/api/health'
$expectedBuild = 'veda-natural-language-20261214-r37'
$stdoutPath = Join-Path $Project 'data\veda-server.out.log'
$stderrPath = Join-Path $Project 'data\veda-server.err.log'
$pidPath = Join-Path $Project 'data\veda-server.pid'
$expectedDatabase = [System.IO.Path]::GetFullPath((Join-Path $Project 'data\veda.sqlite3'))
$expectedPython = [System.IO.Path]::GetFullPath($Python)
function Get-ManagedVedaServer([int]$ProcessId) {
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
    if (-not $process) { return $null }
    $commandLine = [string]$process.CommandLine
    $usesProjectPython = $commandLine.IndexOf($expectedPython, [System.StringComparison]::OrdinalIgnoreCase) -ge 0
    $runsVedaApi = $commandLine -match 'uvicorn\s+app\.app:app.*--port\s+8000'
    if ($usesProjectPython -and $runsVedaApi) { return $process }
    return $null
}

function Stop-ManagedVedaServer([int]$ProcessId) {
    $process = Get-ManagedVedaServer $ProcessId
    if ($process) {
        Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
        Wait-Process -Id $ProcessId -Timeout 5 -ErrorAction SilentlyContinue
    }
}

function Open-VedaWindow {
    $existingWindow = Get-Process msedge, chrome -ErrorAction SilentlyContinue |
        Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -like '*VEDA AI*' } |
        Select-Object -First 1
    if ($existingWindow) {
        try {
            $shell = New-Object -ComObject WScript.Shell
            [void]$shell.AppActivate([int]$existingWindow.Id)
        } catch {}
        return
    }
    $browserPaths = @(
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'),
        (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
        (Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\Application\msedge.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe'),
        (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
        (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
    )
    $browser = $browserPaths | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if ($browser) {
        Start-Process -FilePath $browser -ArgumentList "--app=$appUrl", '--new-window' | Out-Null
    } else {
        Start-Process $appUrl
    }
}

# Replace the server started by the previous VEDA launcher so code updates take effect.
if (Test-Path -LiteralPath $pidPath) {
    $oldPid = 0
    [void][int]::TryParse((Get-Content -Raw -LiteralPath $pidPath), [ref]$oldPid)
    if ($oldPid -gt 0) {
        Stop-ManagedVedaServer $oldPid
    }
    Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue
}

# Reuse a server already running for this project instead of failing on port 8000.
try {
    $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
    if ($health.status -eq 'ok' -and $health.build -eq $expectedBuild) {
        Open-VedaWindow
        exit 0
    }
    if ($health.status -eq 'ok' -and [System.IO.Path]::GetFullPath($health.database) -eq $expectedDatabase) {
        $listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
        foreach ($listener in $listeners) {
            Stop-ManagedVedaServer $listener.OwningProcess
        }
    }
} catch {}

$serverProcess = Start-Process -FilePath $Python `
    -ArgumentList @('-m', 'uvicorn', 'app.app:app', '--host', '127.0.0.1', '--port', '8000') `
    -WorkingDirectory $Project `
    -WindowStyle Hidden `
    -RedirectStandardOutput $stdoutPath `
    -RedirectStandardError $stderrPath -PassThru
$serverProcess.Id | Set-Content -LiteralPath $pidPath -Encoding ascii

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
        if ($health.status -eq 'ok') {
            Open-VedaWindow
            exit 0
        }
    } catch {}
}

$message = "VEDA did not start. Check these logs:`n$stdoutPath`n$stderrPath"
try { Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show($message, 'VEDA startup error', 'OK', 'Error') | Out-Null }
catch { Write-Output $message }
