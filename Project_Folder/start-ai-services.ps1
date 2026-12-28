$ErrorActionPreference = "Stop"

$Project = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $Project "logs"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# Load saved authentication token
$env:OLLAMA_API_KEY = [Environment]::GetEnvironmentVariable("OLLAMA_API_KEY", "User")

if (-not $env:OLLAMA_API_KEY) {
    throw "OLLAMA_API_KEY is missing from Windows user environment."
}

# Start Ollama if it is not already running
try {
    Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null
} catch {
    Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 5
}

# Start secure gateway
$gateway = Get-NetTCPConnection -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue

if (-not $gateway) {
    Start-Process "py" `
        -ArgumentList "-m uvicorn backend.llm.ollama_gateway:app --host 127.0.0.1 --port 8787" `
        -WorkingDirectory $Project `
        -WindowStyle Hidden `
        -RedirectStandardOutput "$LogDir\gateway.log" `
        -RedirectStandardError "$LogDir\gateway-error.log"
}

Write-Host "Ollama and gateway startup initiated."

# Start a named Cloudflare Tunnel when CLOUDFLARED_TUNNEL_NAME is configured.
# A named tunnel keeps a stable hostname. Without one, use a temporary Quick Tunnel.
$tunnelName = [Environment]::GetEnvironmentVariable("CLOUDFLARED_TUNNEL_NAME", "User")
$tunnel = Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -eq "cloudflared.exe" -and (
            ($tunnelName -and $_.CommandLine -match [regex]::Escape($tunnelName)) -or
            (-not $tunnelName -and $_.CommandLine -match "tunnel --url http://127.0.0.1:8787")
        )
    }

if (-not $tunnel) {
    if ($tunnelName) {
        Start-Process "cloudflared" `
            -ArgumentList "tunnel run $tunnelName" `
            -WindowStyle Hidden `
            -RedirectStandardOutput "$LogDir\tunnel.log" `
            -RedirectStandardError "$LogDir\tunnel-error.log"
    } else {
        Start-Process "cloudflared" `
            -ArgumentList "tunnel --url http://127.0.0.1:8787" `
            -WindowStyle Hidden `
            -RedirectStandardOutput "$LogDir\tunnel.log" `
            -RedirectStandardError "$LogDir\tunnel-error.log"
    }
}

Write-Host "Cloudflare Tunnel startup initiated."
