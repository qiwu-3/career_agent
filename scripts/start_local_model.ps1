$ErrorActionPreference = "Stop"

$projectDir = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectDir ".venv\Scripts\python.exe"
$runtimeDir = Join-Path $projectDir "runtime"
$env:OLLAMA_NUM_PARALLEL = "5"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:OLLAMA_CONTEXT_LENGTH = "8192"
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_KV_CACHE_TYPE = "q8_0"

$ngrokPath = "C:\Program Files\WindowsApps\ngrok.ngrok_3.39.11.0_x64__1g87z0zv29zzc\ngrok.exe"

Set-Location -LiteralPath $projectDir

function Test-LocalPort {
    param([int]$Port)

    return [bool](Get-NetTCPConnection `
        -LocalPort $Port `
        -State Listen `
        -ErrorAction SilentlyContinue)
}

function Wait-LocalPort {
    param([int]$Port)

    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (Test-LocalPort -Port $Port) {
            return
        }

        Start-Sleep -Seconds 1
    }

    throw "Port $Port did not become available. Check runtime logs."
}

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Project Python was not found: $pythonPath"
}

if (-not (Test-Path -LiteralPath $ngrokPath)) {
    throw "ngrok was not found. Update ngrokPath in this script."
}

if (-not (Test-Path -LiteralPath (Join-Path $projectDir ".env.ollama"))) {
    throw ".env.ollama was not found."
}

New-Item -ItemType Directory -Path $runtimeDir -Force |
    Out-Null

# Start Ollama only if its port is not already listening.
if (-not (Test-LocalPort -Port 11434)) {
    $ollamaCommand = Get-Command ollama -ErrorAction Stop

    Start-Process `
        -FilePath $ollamaCommand.Source `
        -ArgumentList "serve" `
        -WorkingDirectory $projectDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $runtimeDir "ollama.stdout.log") `
        -RedirectStandardError (Join-Path $runtimeDir "ollama.stderr.log") |
        Out-Null

    Wait-LocalPort -Port 11434
}

Write-Host "[OK] Ollama port 11434 is listening."

# Start the gateway only if its port is not already listening.
if (-not (Test-LocalPort -Port 11435)) {
    Start-Process `
        -FilePath $pythonPath `
        -ArgumentList @(
            "-m",
            "uvicorn",
            "scripts.ollama_gateway:app",
            "--host",
            "127.0.0.1",
            "--port",
            "11435",
            "--no-access-log"
        ) `
        -WorkingDirectory $projectDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $runtimeDir "gateway.stdout.log") `
        -RedirectStandardError (Join-Path $runtimeDir "gateway.stderr.log") |
        Out-Null

    Wait-LocalPort -Port 11435
}

$health = Invoke-RestMethod `
    -Uri "http://127.0.0.1:11435/health" `
    -TimeoutSec 10

if ($health.status -ne "ok") {
    throw "Gateway health check failed."
}

Write-Host "[OK] Local gateway is available."
Write-Host ""
Write-Host "Starting ngrok. Keep this window open."
Write-Host "If ngrok is already running elsewhere, press Ctrl+C here."
Write-Host ""

& $ngrokPath http http://127.0.0.1:11435 --inspect=false