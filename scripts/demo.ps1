# Demonstração local da Fake Gom (docs/DEMO.md). Usa um banco separado (demo.sqlite3); o db.sqlite3 não é tocado.
#
#   .\scripts\demo.ps1 -Reset     # apaga a demo, monta tudo do zero e sobe o site
#   .\scripts\demo.ps1            # só sobe o site com a demo que já existe
#   .\scripts\demo.ps1 -Rede      # aceita celulares no mesmo Wi-Fi (mostra o endereço)
param([switch]$Reset, [switch]$Rede, [int]$Porta = 8000)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$env:DEBUG = 'True'
$env:DEMO_MODE = '1'
$env:DATABASE_URL = 'sqlite:///demo.sqlite3'

$hostEndereco = '127.0.0.1'
if ($Rede) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
        $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown'
    } | Select-Object -First 1).IPAddress
    $env:ALLOWED_HOSTS = "localhost,127.0.0.1,$ip"
    $hostEndereco = '0.0.0.0'
    Write-Host "Celulares no mesmo Wi-Fi: http://${ip}:$Porta/" -ForegroundColor Cyan
}

if ($Reset -or -not (Test-Path 'demo.sqlite3')) {
    Remove-Item 'demo.sqlite3', 'demo.sqlite3-journal' -ErrorAction SilentlyContinue
    foreach ($pasta in 'media/demo', 'media/thumbs/640/demo') {
        if (Test-Path $pasta) { Remove-Item $pasta -Recurse -Force }
    }
    python manage.py migrate -v 0
    if ($LASTEXITCODE -ne 0) { throw 'migrate falhou' }
    python manage.py seed_demo
    if ($LASTEXITCODE -ne 0) { throw 'seed_demo falhou' }
}

Write-Host "Troca de conta: http://127.0.0.1:$Porta/demo/" -ForegroundColor Green
python manage.py runserver "${hostEndereco}:$Porta"
