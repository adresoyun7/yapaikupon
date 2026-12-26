@echo off
chcp 65001 >nul
title YapAiKupon güncelleme
cd /d "%~dp0"
call araclar\ortam.bat
if errorlevel 1 goto son
echo Maçlar indiriliyor ve model eğitiliyor. Yaklaşık yarım dakika sürer...
"%PY%" -X utf8 guncelle.py
if errorlevel 1 (
  echo Güncelleme tamamlanamadı. Eski veriler duruyor.
  goto son
)
start "" "YapAiKupon.html"
:son
pause
