@echo off
net session >nul 2>&1
if %ERRORLEVEL% neq 0 (
    powershell -Command "Start-Process powershell.exe -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0WAKE_ON_LAN_DUZELT.ps1\"' -Verb RunAs"
    exit /b
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0WAKE_ON_LAN_DUZELT.ps1"

