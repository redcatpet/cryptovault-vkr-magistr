@echo off
rem =====================================================================
rem  CryptoVault — reset demo data
rem
rem  Wipes the local SQLite DB and re-creates a demo account:
rem   email:    demo@cryptovault.ru
rem   password: super-secret-demo-12345
rem  with a portfolio containing BTC, ETH, SOL, USDT, ADA
rem  plus a watchlist and three price alerts.
rem
rem  Requires the backend to be RUNNING (start.bat).
rem =====================================================================
setlocal
cd /d "%~dp0"

echo.
echo ======================================================================
echo   Resetting CryptoVault demo data
echo ======================================================================
echo.

rem Check backend is up
curl -s -o nul -w "" "http://127.0.0.1:8000/health" 2>nul
if errorlevel 1 (
    echo [ERROR] Backend is not running on http://127.0.0.1:8000
    echo         Start it first via start.bat
    pause
    exit /b 1
)
echo [ OK ] Backend responding.

rem Stop backend so we can wipe dev.db (SQLite keeps the file locked)
echo.
echo [step] Stopping backend so we can wipe dev.db ...
call :kill_port 8000 "Backend"

timeout /t 2 /nobreak >nul

if exist "backend\dev.db" del /q "backend\dev.db"
echo [ OK ] dev.db wiped.

rem Relaunch backend
echo.
echo [step] Relaunching backend ...
start "CryptoVault Backend" cmd /k "cd /d %~dp0backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

rem Wait for readiness
set /a tries=0
:wait_loop
set /a tries+=1
timeout /t 2 /nobreak >nul
curl -s -o nul -w "" "http://127.0.0.1:8000/health" 2>nul
if errorlevel 1 (
    if %tries% lss 15 goto wait_loop
    echo [ERROR] Backend did not come back up.
    pause
    exit /b 1
)
echo [ OK ] Backend ready.

rem Seed demo data
echo.
echo [step] Seeding demo account + portfolio + alerts + watchlist ...
python "%~dp0scripts\seed_demo.py"
if errorlevel 1 (
    echo [ERROR] Seed script failed.
    pause
    exit /b 1
)

echo.
echo ======================================================================
echo   Demo data ready.
echo
echo   Login at http://127.0.0.1:5173/login
echo     email:    demo@cryptovault.ru
echo     password: super-secret-demo-12345
echo ======================================================================
echo.
pause
exit /b 0


rem ========== helpers ==========
:kill_port
set "port=%~1"
set "label=%~2"
set "found="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%port% .*LISTENING"') do (
    set "found=1"
    echo   [%label%] PID %%p on port %port% - stopping...
    taskkill /F /PID %%p >nul 2>nul
)
if not defined found echo   [%label%] not running on port %port%.
exit /b 0
