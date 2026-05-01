@echo off
rem =====================================================================
rem  CryptoVault — one-click launcher for Windows
rem
rem  Starts the FastAPI backend and the Vite frontend in separate console
rem  windows, then opens the app in the default browser.
rem
rem  Usage:   double-click start.bat
rem  Stop:    run stop.bat   (or close the console windows)
rem =====================================================================
setlocal

cd /d "%~dp0"

echo.
echo ======================================================================
echo   CryptoVault - starting local stack
echo ======================================================================
echo.

rem --- Pre-flight checks ----------------------------------------------------

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found on PATH. Install Python 3.11+ from python.org
    pause
    exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js not found on PATH. Install Node 20 LTS from nodejs.org
    pause
    exit /b 1
)

rem --- Check ports ---------------------------------------------------------

set "PORT_BACKEND=8000"
set "PORT_FRONTEND=5173"

call :check_port %PORT_BACKEND% && (
    echo [WARN] Port %PORT_BACKEND% already in use. Backend may already be running.
) || (
    echo [ OK ] Backend port %PORT_BACKEND% free.
)

call :check_port %PORT_FRONTEND% && (
    echo [WARN] Port %PORT_FRONTEND% already in use. Frontend may already be running.
) || (
    echo [ OK ] Frontend port %PORT_FRONTEND% free.
)

rem --- First-time setup hint -----------------------------------------------

if not exist "backend\.env" (
    echo.
    echo [ERROR] backend\.env missing. Run setup.bat first.
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo.
    echo [NOTE] Frontend dependencies not installed yet.
    echo        Running: npm install  (this takes ~1 minute^)
    pushd frontend
    call npm install --no-audit --no-fund --loglevel=error
    popd
)

rem --- Start services in separate windows ----------------------------------

echo.
echo Launching backend  (http://127.0.0.1:%PORT_BACKEND% , Swagger: /docs^) ...
start "CryptoVault Backend" cmd /k "cd /d %~dp0backend && python -m uvicorn app.main:app --host 127.0.0.1 --port %PORT_BACKEND%"

rem wait a moment so the backend banner appears first
timeout /t 2 /nobreak >nul

echo Launching frontend (http://127.0.0.1:%PORT_FRONTEND% ^) ...
start "CryptoVault Frontend" cmd /k "cd /d %~dp0frontend && npm run dev -- --host 127.0.0.1 --port %PORT_FRONTEND% --strictPort"

rem --- Wait for frontend then open browser ---------------------------------

echo.
echo Waiting for services to come up ...
set /a tries=0
:wait_loop
set /a tries+=1
timeout /t 2 /nobreak >nul
curl -s -o nul -w "" "http://127.0.0.1:%PORT_FRONTEND%/" 2>nul
if errorlevel 1 (
    if %tries% lss 20 goto wait_loop
    echo [WARN] Frontend still not responding after 40s. Opening browser anyway.
) else (
    echo [ OK ] Frontend reachable.
)

echo.
echo Opening browser ...
start "" "http://127.0.0.1:%PORT_FRONTEND%/"

echo.
echo ======================================================================
echo   CryptoVault is running.
echo
echo   Frontend: http://127.0.0.1:%PORT_FRONTEND%/
echo   Backend:  http://127.0.0.1:%PORT_BACKEND%/
echo   Swagger:  http://127.0.0.1:%PORT_BACKEND%/docs
echo
echo   To stop:  run stop.bat  or close the two "CryptoVault ..." console windows.
echo ======================================================================
echo.
pause
exit /b 0


rem ========== helpers ==========
:check_port
rem Returns 0 (success) if the port is IN USE; 1 if free.
netstat -an | findstr /r /c:":%~1 .*LISTENING" >nul 2>nul
exit /b %errorlevel%
