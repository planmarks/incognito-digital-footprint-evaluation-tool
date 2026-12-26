@echo off
rem Installs or updates Incognito on Windows 10 and 11. Double-click it. Windows asks for administrator rights once.
rem   install-windows.cmd uninstall   removes the program. Your details stay unless you say otherwise
if not exist "%~dp0system\install.ps1" (
  echo Unzip the whole folder first: right-click the .zip file, choose Extract All, and start this file from there.
  pause
  exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0system\install.ps1" %*
if errorlevel 1 pause
