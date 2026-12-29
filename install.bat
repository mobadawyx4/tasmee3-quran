@echo off
setlocal
if exist "%~dp0install.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/mobadawyx4/tasmee3-quran/main/install.ps1 | iex"
)
if errorlevel 1 (
  echo.
  echo Installation failed. See the message above and try again.
  pause
  exit /b 1
)
echo.
pause
