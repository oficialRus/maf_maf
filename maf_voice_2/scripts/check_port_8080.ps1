# Check port 8080: is backend listening and is firewall rule present?
$port = 8080
Write-Host "Checking port $port..."

$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    Write-Host "ERROR: Port $port is not listening. Start backend: python -m backend.main" -ForegroundColor Red
    exit 1
}
Write-Host "OK: Port $port is listening" -ForegroundColor Green

$rule = Get-NetFirewallRule -DisplayName "MAF Voice Backend*" -ErrorAction SilentlyContinue
if (-not $rule) {
    Write-Host ""
    Write-Host "WARNING: No firewall rule for port $port. Other devices may not connect." -ForegroundColor Yellow
    Write-Host "Run as Administrator: .\allow_firewall_port_8080.ps1" -ForegroundColor Cyan
} else {
    Write-Host "OK: Firewall rule for port $port exists" -ForegroundColor Green
}

Write-Host ""
Write-Host "URL: wss://192.168.8.3:$port/ws/voice"
