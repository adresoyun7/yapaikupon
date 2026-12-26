@echo off
rem Python paketlerini ayri bir klasore kurar. Tekrar calistirmak zararsizdir.
for %%I in ("%~dp0.") do set "KOK=%%~dpI"
set "ORTAM=%USERPROFILE%\.yapaikupon\ortam"
set "PY=%ORTAM%\Scripts\python.exe"
fc "%KOK%requirements.txt" "%ORTAM%\hazir.txt" >nul 2>&1 && exit /b 0
echo İlk kurulum yapılıyor. Paketler indiriliyor, birkaç dakika sürebilir...
if not exist "%PY%" python -m venv "%ORTAM%" 2>nul
if not exist "%PY%" py -3 -m venv "%ORTAM%" 2>nul
if not exist "%PY%" (
  echo Python bulunamadı. python.org adresinden Python 3.12 kurup tekrar dene.
  exit /b 1
)
"%PY%" -m pip install --disable-pip-version-check -q -r "%KOK%requirements.txt"
if errorlevel 1 (
  echo Paketler kurulamadı. İnternet bağlantını kontrol edip tekrar dene.
  exit /b 1
)
copy /y "%KOK%requirements.txt" "%ORTAM%\hazir.txt" >nul
echo Kurulum tamam.
exit /b 0
