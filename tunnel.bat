@echo off
chcp 65001 >nul
title Gomoku - Internet Play

cd /d "%~dp0"

set PORT=5000

echo.
echo ========================================================
echo   Gomoku - Internet Play
echo ========================================================
echo.

REM --- Firewall ---
netsh advfirewall firewall add rule name="Gomoku Server" dir=in action=allow protocol=tcp localport=%PORT% >nul 2>&1

REM --- Try SSH tunnel first (no registration) ---
echo   [1] Trying SSH tunnel (no registration)...
python server.py --tunnel-ssh
if not errorlevel 1 goto :end

REM --- SSH failed, try ngrok ---
echo.
echo   [2] SSH failed, trying ngrok...
python server.py --tunnel
if not errorlevel 1 goto :end

REM --- Both failed ---
echo.
echo   ================================================
echo   Both tunnel methods failed.
echo.
echo   Manual option:
echo   1. python server.py 5000   (in this terminal)
echo   2. ngrok http 5000         (in another terminal)
echo   ================================================

:end
echo.
pause
