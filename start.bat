@echo off
chcp 65001 >nul
title Gomoku Server

cd /d "%~dp0"

set PORT=5000

echo.
echo ========================================================
echo   Gomoku Server
echo ========================================================
echo.

REM --- Get LAN IP ---
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
    set LAN_IP=%%a
    goto :found_ip
)
:found_ip
set LAN_IP=%LAN_IP: =%
if "%LAN_IP%"=="" set LAN_IP=127.0.0.1

echo   Local:     http://localhost:%PORT%
echo   LAN:       http://%LAN_IP%:%PORT%
echo.
echo   Same WiFi - open LAN address on other devices.
echo.
echo   Internet:  double-click tunnel.bat (no registration)
echo.

REM --- Firewall ---
netsh advfirewall firewall add rule name="Gomoku Server" dir=in action=allow protocol=tcp localport=%PORT% >nul 2>&1

echo ========================================================
echo   Starting server...
echo ========================================================
echo.

python server.py %PORT%

echo.
echo   Server stopped.
pause
