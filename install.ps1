# Aegis o'rnatuvchisi (Windows 10 va 11). PowerShell'da:
#
#   irm https://raw.githubusercontent.com/imxumoyun/aegis/main/install.ps1 | iex
#
# Administrator huquqi kerak emas. uv (Python boshqaruvchisi), Aegis, keyin "aegis setup":
# Google API kaliti oynasi, "Hey Aegis" modeli, kompyuter yonganda ishga tushish.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$repo = if ($env:AEGIS_REPO) { $env:AEGIS_REPO } else { "https://github.com/imxumoyun/aegis" }
$ref = if ($env:AEGIS_REF) { $env:AEGIS_REF } else { "main" }
$src = if ($env:AEGIS_SOURCE) { "aegis @ $env:AEGIS_SOURCE" } else { "aegis @ $repo/archive/$ref.zip" }

function Say($m) { Write-Host "==> $m" -ForegroundColor Green }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Say "uv o'rnatilmoqda (Python boshqaruvchisi)"
    powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Null
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

# A running Aegis keeps its files open; stop it before replacing them.
$old = Get-Command aegis -ErrorAction SilentlyContinue
if ($old) { & $old.Source stop 2>$null | Out-Null }

Say "Aegis o'rnatilmoqda (birinchi marta 1-3 daqiqa)"
uv tool install --quiet --python 3.11 --force --reinstall-package aegis $src
if ($LASTEXITCODE -ne 0) { throw "Aegis o'rnatilmadi" }

$bin = (uv tool dir --bin).Trim()
uv tool update-shell 2>$null | Out-Null

if ($env:AEGIS_NO_SETUP) {
    Say "O'rnatildi. Sozlash: aegis setup"
    return
}
Say "Sozlash"
& "$bin\aegis.exe" setup
