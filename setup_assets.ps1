param(
    [Parameter(Mandatory = $true)][string]$Project,
    [Parameter(Mandatory = $true)][string]$Python
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$projectRoot = [IO.Path]::GetFullPath($Project)
$runtimeDir = Join-Path $projectRoot 'llama-server'
$runtimeExe = Join-Path $runtimeDir 'llama-server.exe'
$modelsDir = Join-Path $projectRoot 'models'
$modelPath = Join-Path $modelsDir 'qwen3.5-2b-Q4_K_M.gguf'
$voiceDir = Join-Path $modelsDir 'piper'
$voicePath = Join-Path $voiceDir 'en_US-lessac-medium.onnx'
$voiceConfigPath = "$voicePath.json"
$hindiVoicePath = Join-Path $voiceDir 'hi_IN-pratham-medium.onnx'
$marathiVoicePath = Join-Path $voiceDir 'mr_IN-google-medium.onnx'
$whisperPath = Join-Path $modelsDir 'whisper-tiny'
$tempRoot = Join-Path $projectRoot '.setup-downloads'

New-Item -ItemType Directory -Force -Path $runtimeDir, $modelsDir, $voiceDir, $tempRoot | Out-Null

function Invoke-CurlDownload([string]$Url, [string]$OutputPath) {
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if (-not $curl) {
        throw 'Windows curl.exe was not found. Download the runtime and model manually; setup links are documented in llama-server/README.md and models/README.md.'
    }
    & $curl.Source '--fail' '--location' '--retry' '3' '--retry-delay' '2' '--output' $OutputPath $Url
    if ($LASTEXITCODE -ne 0) { throw "Download failed (curl exit $LASTEXITCODE): $Url" }
}

try {
if (-not (Test-Path -LiteralPath $runtimeExe)) {
    Write-Output 'Downloading the official llama.cpp Windows Vulkan runtime...'
    $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/ggml-org/llama.cpp/releases/latest' -Headers @{ 'User-Agent' = 'VEDA-setup' }
    $asset = $release.assets | Where-Object { $_.name -match 'win-vulkan-x64\.zip$' } | Select-Object -First 1
    if (-not $asset) {
        throw 'No Windows x64 Vulkan ZIP was found in the latest llama.cpp release. See https://github.com/ggml-org/llama.cpp/releases and extract a compatible bundle into llama-server/.'
    }

    $zipPath = Join-Path $tempRoot $asset.name
    $extractPath = Join-Path $tempRoot 'llama-server-extracted'
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    if (Test-Path -LiteralPath $extractPath) { Remove-Item -LiteralPath $extractPath -Recurse -Force }
    Invoke-CurlDownload $asset.browser_download_url $zipPath
    Expand-Archive -LiteralPath $zipPath -DestinationPath $extractPath -Force
    $server = Get-ChildItem -LiteralPath $extractPath -Filter 'llama-server.exe' -File -Recurse | Select-Object -First 1
    if (-not $server) { throw 'Downloaded llama.cpp archive did not contain llama-server.exe.' }
    Get-ChildItem -LiteralPath $server.DirectoryName -Force | Copy-Item -Destination $runtimeDir -Recurse -Force
    if (-not (Test-Path -LiteralPath $runtimeExe)) { throw 'Could not install llama-server.exe into the project runtime folder.' }
    Remove-Item -LiteralPath $zipPath -Force
    Remove-Item -LiteralPath $extractPath -Recurse -Force
}
} catch { Write-Warning "llama.cpp setup was skipped: $($_.Exception.Message)" }

try {
if (-not (Test-Path -LiteralPath $modelPath)) {
    Write-Output 'Downloading the default Qwen3.5 2B GGUF model (about 1.3 GB)...'
    $downloadPath = "$modelPath.download"
    if (Test-Path -LiteralPath $downloadPath) { Remove-Item -LiteralPath $downloadPath -Force }
    Invoke-CurlDownload 'https://huggingface.co/gguf/Qwen3.5-2B-GGUF/resolve/main/qwen3.5-2b-Q4_K_M.gguf' $downloadPath
    $actualHash = (Get-FileHash -LiteralPath $downloadPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $expectedHash = '9a3d0aa6c920f096441139b6a254542da855223fdad06855ea00c6c087fd713d'
    if ($actualHash -ne $expectedHash) {
        Remove-Item -LiteralPath $downloadPath -Force -ErrorAction SilentlyContinue
        throw 'The downloaded model failed SHA-256 verification; the unexpected file was removed.'
    }
    Move-Item -LiteralPath $downloadPath -Destination $modelPath
}
} catch { Write-Warning "Default chat model setup was skipped: $($_.Exception.Message)" }

try {
if (-not (Test-Path -LiteralPath $voicePath) -or -not (Test-Path -LiteralPath $voiceConfigPath)) {
    Write-Output 'Downloading VEDA offline read-aloud voice (Piper en_US-lessac-medium)...'
    $voiceBase = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium'
    if (-not (Test-Path -LiteralPath $voicePath)) {
        $voiceDownload = "$voicePath.download"
        Invoke-CurlDownload "$voiceBase/en_US-lessac-medium.onnx" $voiceDownload
        Move-Item -LiteralPath $voiceDownload -Destination $voicePath -Force
    }
    if (-not (Test-Path -LiteralPath $voiceConfigPath)) {
        $configDownload = "$voiceConfigPath.download"
        Invoke-CurlDownload "$voiceBase/en_US-lessac-medium.onnx.json" $configDownload
        Move-Item -LiteralPath $configDownload -Destination $voiceConfigPath -Force
    }
}
if (-not (Test-Path -LiteralPath $hindiVoicePath) -or -not (Test-Path -LiteralPath "$hindiVoicePath.json")) {
    Write-Output 'Downloading Piper Hindi voice...'
    $voiceBase = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/hi/hi_IN/pratham/medium'
    if (-not (Test-Path -LiteralPath $hindiVoicePath)) {
        Invoke-CurlDownload "$voiceBase/hi_IN-pratham-medium.onnx" "$hindiVoicePath.download"
        Move-Item -LiteralPath "$hindiVoicePath.download" -Destination $hindiVoicePath -Force
    }
    if (-not (Test-Path -LiteralPath "$hindiVoicePath.json")) {
        Invoke-CurlDownload "$voiceBase/hi_IN-pratham-medium.onnx.json" "$hindiVoicePath.json.download"
        Move-Item -LiteralPath "$hindiVoicePath.json.download" -Destination "$hindiVoicePath.json" -Force
    }
}
if (-not (Test-Path -LiteralPath $marathiVoicePath) -or -not (Test-Path -LiteralPath "$marathiVoicePath.json")) {
    Write-Output 'Downloading Piper Marathi voice...'
    # The Marathi model is present on the current repository branch, but is
    # absent from the older v1.0.0 snapshot used by the English and Hindi files.
    $voiceBase = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/mr/mr_IN/google/medium'
    if (-not (Test-Path -LiteralPath $marathiVoicePath)) {
        Invoke-CurlDownload "$voiceBase/mr_IN-google-medium.onnx" "$marathiVoicePath.download"
        Move-Item -LiteralPath "$marathiVoicePath.download" -Destination $marathiVoicePath -Force
    }
    if (-not (Test-Path -LiteralPath "$marathiVoicePath.json")) {
        Invoke-CurlDownload "$voiceBase/mr_IN-google-medium.onnx.json" "$marathiVoicePath.json.download"
        Move-Item -LiteralPath "$marathiVoicePath.json.download" -Destination "$marathiVoicePath.json" -Force
    }
}
} catch { Write-Warning "Piper voice setup was skipped: $($_.Exception.Message)" }

try {
if (-not (Test-Path -LiteralPath (Join-Path $whisperPath 'model.bin'))) {
    Write-Output 'Downloading Whisper multilingual tiny model for English, Hindi, and Marathi...'
    & $Python '-c' "from faster_whisper import download_model; import sys; download_model('tiny', output_dir=sys.argv[1])" $whisperPath
    if ($LASTEXITCODE -ne 0) { throw "Whisper download failed (Python exit $LASTEXITCODE)." }
}
} catch { Write-Warning "Whisper setup was skipped: $($_.Exception.Message)" }

if (Test-Path -LiteralPath $tempRoot) { Remove-Item -LiteralPath $tempRoot -Recurse -Force }
Write-Output 'Setup asset check finished. Any unavailable downloads can be retried by running start.bat again.'
