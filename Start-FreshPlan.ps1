$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Invoke-FreshDocker {
    docker compose @args
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed. See the error above.' }
}
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop (Linux containers) first.' }
$addresses = @(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | ForEach-Object { $_.IPv4Address.IPAddress } | Where-Object { $_ -match '^(192\.168\.|10\.|172\.(1[6-9]|2[0-9]|3[01])\.)' })
if (!$addresses.Count) { throw 'Connect to your home Wi-Fi first.' }
$ip = $addresses[0]
if ($addresses.Count -gt 1) {
    Write-Host "Available addresses: $addresses"
    $ip = Read-Host 'Type the local Wi-Fi IPv4 address'
    if ($ip -notin $addresses) { throw 'Invalid address' }
}
Write-Host "Phone server: $ip port 8443"
$env:LAN_IP = $ip
$file = Join-Path $PSScriptRoot '.env'
$enc = New-Object System.Text.UTF8Encoding($false)
$local = ''
if (Test-Path $file) { $local = [IO.File]::ReadAllText($file) }
$local = $local -replace '(?m)^LAN_IP=.*$', ''
if ($local -notmatch '(?m)^FRESH_PORT=') {
    $port=8080
    if (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue) { $port=8081 }
    $local += "`r`nFRESH_PORT=$port"
}
[IO.File]::WriteAllText($file,$local.TrimEnd()+"`r`nLAN_IP=$ip`r`n",$enc)
Invoke-FreshDocker up -d --build
Invoke-FreshDocker ps
$port = (docker compose port frontend 80).Split(':')[-1]
Write-Host "FreshPlan: http://localhost:$port"
Start-Process "http://localhost:$port"
Write-Host 'Preparing local vision model. The first download takes several GB.'
$models = docker compose exec -T ollama list
if ($LASTEXITCODE -ne 0) { throw 'Ollama not running. Run docker compose logs ollama' }
if (($models -join " ") -notmatch 'qwen2[.]5vl:7b') { Invoke-FreshDocker exec -T ollama pull qwen2.5vl:7b }
Invoke-FreshDocker exec -T ollama list
Write-Host 'Ready. Open the phone menu in FreshPlan on your laptop.'
