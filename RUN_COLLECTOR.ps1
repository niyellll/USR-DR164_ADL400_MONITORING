$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Jalankan SETUP_WINDOWS.ps1 terlebih dahulu' }
& $python -m gpro_dr164 poll-loop --interval 60 --level energy
