$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Jalankan SETUP_WINDOWS.ps1 terlebih dahulu' }
& $python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
