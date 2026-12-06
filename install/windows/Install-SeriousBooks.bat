@echo off
setlocal EnableExtensions
title SeriousBooks Toolkit installer
color 07

echo.
echo   SeriousBooks Toolkit installer
echo   ------------------------------
echo   You can close this window to cancel.
echo.

REM This file is safe to double-click. It starts the real installer with
REM -ExecutionPolicy Bypass, which does NOT change your computer's script
REM policy; it only lets this one installer run. You do not need Git.

where powershell.exe >nul 2>&1
if errorlevel 1 (
  echo   Windows PowerShell was not found. This installer needs it.
  echo   PowerShell comes with Windows; if you have turned it off, please
  echo   turn it back on and try again.
  echo.
  pause
  exit /b 1
)

set "HERE=%~dp0"
set "PS1=%HERE%install.ps1"
set "URL=https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/windows/install.ps1"

if not exist "%PS1%" (
  echo   Downloading the installer script...
  set "PS1=%TEMP%\SeriousBooks-install.ps1"
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/windows/install.ps1' -OutFile ($env:TEMP + '\SeriousBooks-install.ps1') } catch { Write-Host $_; exit 1 }"
  if errorlevel 1 (
    echo.
    echo   Could not download the installer. Please check your internet
    echo   connection and try again.
    echo.
    pause
    exit /b 1
  )
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
set "ERR=%ERRORLEVEL%"
exit /b %ERR%
