$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
Write-Host "GPRO - SETUP USR-DR164 STANDALONE" -ForegroundColor Cyan
$launcher = Get-Command py -ErrorAction SilentlyContinue
if ($launcher) {
    & py -3 -m venv .venv
} else {
    & python -m venv .venv
}
if ($LASTEXITCODE -ne 0) { throw 'Python/venv gagal; instal Python 3.10+ terlebih dahulu' }
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Gagal upgrade pip' }
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Gagal install requirements' }
& $python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Unit test gagal, setup dihentikan' }
& $python -m gpro_dr164 init
if ($LASTEXITCODE -ne 0) { throw 'Inisialisasi DB gagal' }
Write-Host 'SETUP BERHASIL. Buka RUN_DASHBOARD.ps1' -ForegroundColor Green
