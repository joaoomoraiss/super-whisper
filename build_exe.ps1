# Gera o executável do Super Whisper em dist\SuperWhisper\SuperWhisper.exe
# Uso:  .\build_exe.ps1
$ErrorActionPreference = "Stop"

$python = ".\venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "venv nao encontrado. Crie com: python -m venv venv" -ForegroundColor Red
    exit 1
}

Write-Host "==> Instalando dependencias..." -ForegroundColor Cyan
& $python -m pip install -r requirements.txt
& $python -m pip install pyinstaller

Write-Host "==> Gerando executavel (pode levar alguns minutos)..." -ForegroundColor Cyan
& $python -m PyInstaller super-whisper.spec --noconfirm

Write-Host ""
Write-Host "==> Pronto! Executavel em: dist\SuperWhisper\SuperWhisper.exe" -ForegroundColor Green
