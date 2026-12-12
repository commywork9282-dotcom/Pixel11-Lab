@echo off
setlocal
pushd "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-pixel11.ps1" %*
set "code=%errorlevel%"
popd
if not "%code%"=="0" pause
exit /b %code%
