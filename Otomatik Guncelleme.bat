@echo off
chcp 65001 >nul
title YapAiKupon otomatik güncelleme
cd /d "%~dp0"
echo Otomatik güncelleme salı ve cuma 21:00'de çalışır.
echo   A = Aç (klasörü taşıdıysan yeniden seç)
echo   K = Kapat
choice /c AK /n /m "Seçimin (A/K): "
if errorlevel 2 (
  powershell -NoProfile -ExecutionPolicy Bypass -File araclar\otomatik.ps1 -Kapat
  goto son
)
call araclar\ortam.bat
if errorlevel 1 goto son
powershell -NoProfile -ExecutionPolicy Bypass -File araclar\otomatik.ps1
:son
pause
