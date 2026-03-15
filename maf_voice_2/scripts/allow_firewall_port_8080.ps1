# Allow inbound TCP 8080 for WSS backend. Run as Administrator.

$ruleName = "MAF Voice Backend (WSS 8080)"
$port = 8080

$existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if ($existing) {
    Remove-NetFirewallRule -DisplayName $ruleName
    Write-Host "Removed old rule, adding with Profile Any..."
}

New-NetFirewallRule -DisplayName $ruleName `
    -Direction Inbound `
    -Protocol TCP `
    -LocalPort $port `
    -Action Allow `
    -Profile Any `
    -Description "WebSocket backend for MAF voice client from LAN"

Write-Host "OK: Rule added for port $port (Profile Any)"
Write-Host "URL: wss://YOUR_IP:8080/ws/voice"
Write-Host "To allow frontend from other devices, also allow port 3000."
