# Generate TLS cert for backend (WSS).
# Prefer mkcert — after "mkcert -install" the browser will trust the cert (no ERR_CERT_AUTHORITY_INVALID).
#
# Usage:
#   .\gen_local_certs.ps1                  # localhost + 127.0.0.1 only
#   .\gen_local_certs.ps1 -IP "192.168.8.3"   # + your IP for external devices
#
# One-time: mkcert -install   (installs local CA so browser trusts certs from this script when using mkcert)

param(
    [string]$IP = ""
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$OutDir = Join-Path $RepoRoot "backend\certificates"
$CertFile = Join-Path $OutDir "localhost.pem"
$KeyFile = Join-Path $OutDir "localhost-key.pem"

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

# 1) Prefer mkcert (trusted cert after mkcert -install)
$mkcert = Get-Command mkcert -ErrorAction SilentlyContinue
if ($mkcert) {
    $names = @("localhost", "127.0.0.1")
    if ($IP) {
        $names += $IP
        Write-Host "Including IP in certificate: $IP"
    }
    & mkcert -cert-file $CertFile -key-file $KeyFile $names
    Write-Host "Certificates written (mkcert, trusted): $CertFile, $KeyFile"
    if ($IP) {
        Write-Host "Frontend .env: NEXT_PUBLIC_WS_URL=wss://${IP}:8080/ws/voice"
    }
    exit 0
}

# 2) Fallback: OpenSSL self-signed (browser will show warning until you accept)
$openssl = $null
foreach ($p in @(
    "openssl",
    "C:\Program Files\Git\usr\bin\openssl.exe",
    "C:\Program Files (x86)\Git\usr\bin\openssl.exe"
)) {
    if ($p -eq "openssl") {
        $exe = Get-Command openssl -ErrorAction SilentlyContinue
        if ($exe) { $openssl = $exe.Source; break }
    } elseif (Test-Path $p) {
        $openssl = $p
        break
    }
}

if (-not $openssl) {
    Write-Host "Install mkcert (recommended): choco install mkcert"
    Write-Host "  Then: mkcert -install"
    Write-Host "  Then run this script again."
    Write-Host "Or install OpenSSL (e.g. Git for Windows) for self-signed cert."
    exit 1
}

$san = "DNS:localhost,IP:127.0.0.1"
if ($IP) {
    $san += ",IP:$IP"
    Write-Host "Including IP in certificate: $IP"
}

& $openssl req -nodes -x509 -sha256 -newkey rsa:2048 `
    -keyout $KeyFile `
    -out $CertFile `
    -days 365 `
    -subj "/CN=localhost" `
    -addext "subjectAltName=$san"

Write-Host "Certificates written (self-signed): $CertFile, $KeyFile"
Write-Host "For no browser warning, use mkcert: choco install mkcert; mkcert -install; then run this script again."
if ($IP) {
    Write-Host "Frontend .env: NEXT_PUBLIC_WS_URL=wss://${IP}:8080/ws/voice"
}
