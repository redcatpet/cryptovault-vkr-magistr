@echo off
rem =====================================================================
rem  CryptoVault — stops backend (port 8000) and frontend (port 5173).
rem =====================================================================
setlocal

echo.
echo Stopping CryptoVault services ...

call :kill_port 8000 "Backend"
call :kill_port 5173 "Frontend"

echo.
echo Done.
echo.
pause
exit /b 0


rem ========== helpers ==========
:kill_port
rem %1 = port, %2 = label
set "port=%~1"
set "label=%~2"
set "found="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%port% .*LISTENING"') do (
    set "found=1"
    echo   [%label%] PID %%p on port %port% - stopping...
    taskkill /F /PID %%p >nul 2>nul && (
        echo   [%label%] stopped.
    ) || (
        echo   [%label%] failed to stop PID %%p.
    )
)
if not defined found echo   [%label%] not running on port %port%.
exit /b 0
