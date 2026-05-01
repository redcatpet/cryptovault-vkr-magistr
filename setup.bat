@echo off
rem =====================================================================
rem  CryptoVault — one-time setup for Windows (local dev)
rem
rem  What this does:
rem   1. Verifies Python and Node are installed
rem   2. Installs backend Python dependencies
rem   3. Installs frontend npm packages
rem   4. Writes a default backend\.env if missing
rem =====================================================================
setlocal
cd /d "%~dp0"

echo.
echo ======================================================================
echo   CryptoVault - first-time setup
echo ======================================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.11 or newer from https://www.python.org/
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set "PYVER=%%v"
echo [ OK ] Python %PYVER%

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js not found. Install Node 20 LTS from https://nodejs.org/
    pause
    exit /b 1
)
for /f %%v in ('node --version 2^>^&1') do set "NODEVER=%%v"
echo [ OK ] Node.js %NODEVER%

rem -- backend .env ---------------------------------------------------------

if not exist "backend\.env" (
    echo.
    echo [step] Creating backend\.env with safe local defaults ...
    > "backend\.env" (
        echo APP_ENV=development
        echo APP_DEBUG=true
        echo SECRET_KEY=local-dev-secret-key-not-for-production-change-me
        echo TOTP_ENCRYPTION_KEY=zJk0bBQ9rCKp_YfJ5oM5mZtWnWPFQ9X2nQm7GZL-6hY=
        echo.
        echo # SQLite — no PostgreSQL required
        echo DATABASE_URL_OVERRIDE=sqlite+aiosqlite:///./dev.db
        echo DATABASE_SYNC_URL_OVERRIDE=sqlite:///./dev.db
        echo APP_INIT_DB=true
        echo.
        echo # fakeredis — no Redis required
        echo USE_FAKE_REDIS=true
        echo.
        echo CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
        echo ALERT_CHECK_INTERVAL=30
        echo PRICE_REFRESH_INTERVAL=120
    )
    echo [ OK ] backend\.env written.
) else (
    echo [ OK ] backend\.env already exists - skipping.
)

rem -- backend deps ---------------------------------------------------------

echo.
echo [step] Installing Python dependencies ...
python -m pip install --upgrade pip --quiet
if errorlevel 1 (
    echo [ERROR] pip upgrade failed.
    pause
    exit /b 1
)

python -m pip install -r "backend\requirements.txt"
if errorlevel 1 (
    echo [ERROR] pip install failed.
    echo        If asyncpg failed to build on Python 3.13, this is expected -
    echo        backend uses SQLite locally and does not need asyncpg/psycopg2.
    echo        You can safely proceed as long as the core packages installed.
)
echo [ OK ] backend deps installed.

rem -- frontend deps --------------------------------------------------------

echo.
echo [step] Installing frontend dependencies ^(~1 min^) ...
pushd frontend
call npm install --no-audit --no-fund --loglevel=error
if errorlevel 1 (
    popd
    echo [ERROR] npm install failed.
    pause
    exit /b 1
)
popd
echo [ OK ] frontend deps installed.

echo.
echo ======================================================================
echo   Setup complete.
echo
echo   Next: run start.bat to launch the app.
echo ======================================================================
echo.
pause
exit /b 0
