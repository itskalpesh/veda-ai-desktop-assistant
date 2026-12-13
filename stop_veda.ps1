param([Parameter(Mandatory = $true)][string]$Project)
$ErrorActionPreference = 'Stop'
$pidPath = Join-Path $Project 'data\veda-server.pid'
$pythonPath = [System.IO.Path]::GetFullPath((Join-Path $Project '.venv\Scripts\python.exe'))
if (-not (Test-Path -LiteralPath $pidPath)) {
    Write-Output 'VEDA server PID file was not found.'
    exit 0
}
$serverPid = 0
if (-not [int]::TryParse((Get-Content -Raw -LiteralPath $pidPath), [ref]$serverPid) -or $serverPid -le 0) {
    Write-Error 'VEDA server PID file is invalid. No process was stopped.'
    exit 1
}
$server = Get-Process -Id $serverPid -ErrorAction SilentlyContinue
if (-not $server) {
    Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue
    Write-Output 'VEDA server was already stopped.'
    exit 0
}
if (-not $server.Path -or [System.IO.Path]::GetFullPath($server.Path) -ine $pythonPath) {
    Write-Error 'The saved PID does not belong to VEDA. No process was stopped.'
    exit 1
}
try {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/runtime/stop' -TimeoutSec 15 | Out-Null
    Stop-Process -Id $serverPid -Force -ErrorAction SilentlyContinue
} catch {
    Write-Output 'Could not reach the VEDA stop endpoint; stopping only the verified VEDA process tree.'
    & taskkill.exe /PID $serverPid /T /F | Out-Null
}
Wait-Process -Id $serverPid -Timeout 10 -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $pidPath -Force -ErrorAction SilentlyContinue
Write-Output 'VEDA server stopped.'
