@echo off
chcp 65001 >nul
title YapAiKupon
cd /d "%~dp0"
call araclar\ortam.bat
if errorlevel 1 goto son
echo YapAiKupon tarayıcıda açılıyor. Kapatmak için bu pencereyi kapat.
"%PY%" -X utf8 -m streamlit run main.py --server.address 127.0.0.1 --server.showEmailPrompt false --browser.gatherUsageStats false
:son
pause
