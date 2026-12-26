@echo off
rem Installs, updates or removes Incognito on Windows 10 and 11. Double-click it: a window opens and explains each step.
title Incognito
if not exist "%~dp0system\setup.ps1" (
  echo.
  echo   Incognito is still inside the .zip file.
  echo.
  echo   1. Close this window.
  echo   2. Right-click the .zip file and choose "Extract All".
  echo   3. Open the new folder and double-click install-windows there.
  echo.
  pause
  exit /b 1
)
echo.
echo   Windows now asks if this may make changes. Choose Yes, and the Incognito window opens.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0system\setup.ps1" %*
if errorlevel 1 pause
