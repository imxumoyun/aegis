# Jarvis o'rnatuvchisi (Windows 10 va 11). PowerShell'da:
#
#   irm https://raw.githubusercontent.com/imxumoyun/jarvis-uz/main/install.ps1 | iex
#
# Administrator huquqi kerak emas. uv (Python boshqaruvchisi), Jarvis, keyin "jarvis setup":
# Google API kaliti oynasi, "Hey Jarvis" modeli, kompyuter yonganda ishga tushish.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$repo = if ($env:JARVIS_REPO) { $env:JARVIS_REPO } else { "https://github.com/imxumoyun/jarvis-uz" }
$ref = if ($env:JARVIS_REF) { $env:JARVIS_REF } else { "main" }
$src = if ($env:JARVIS_SOURCE) { "jarvis-uz @ $env:JARVIS_SOURCE" } else { "jarvis-uz @ $repo/archive/$ref.zip" }

function Say($m) { Write-Host "==> $m" -ForegroundColor Green }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Say "uv o'rnatilmoqda (Python boshqaruvchisi)"
    powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Null
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

# A running Jarvis keeps its files open; stop it before replacing them.
$old = Get-Command jarvis -ErrorAction SilentlyContinue
if ($old) { & $old.Source stop 2>$null | Out-Null }

Say "Jarvis o'rnatilmoqda (birinchi marta 1-3 daqiqa)"
uv tool install --quiet --python 3.11 --force --reinstall-package jarvis-uz $src
if ($LASTEXITCODE -ne 0) { throw "Jarvis o'rnatilmadi" }

$bin = (uv tool dir --bin).Trim()
uv tool update-shell 2>$null | Out-Null

if ($env:JARVIS_NO_SETUP) {
    Say "O'rnatildi. Sozlash: jarvis setup"
    return
}
Say "Sozlash"
& "$bin\jarvis.exe" setup
