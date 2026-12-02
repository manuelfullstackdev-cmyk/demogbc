@echo off
REM Compila y verifica este proyecto sin GNU Make: todo pasa por los scripts
REM de gbc. Uso:  build.bat            (compila)
REM                     build.bat verify     (compila + verificacion completa)
REM                     build.bat clean      (compilacion limpia)
REM                     build.bat verify --frames 90 --screenshot build\shot.png --brief
setlocal enabledelayedexpansion

set "HERE=%~dp0"
set "AGENT=%HERE%..\.."
if defined GBC_AGENT (
    set "AGENT=%GBC_AGENT%"
) else (
    if not exist "%AGENT%\scripts\build.py" if exist "%HERE%..\gbc\scripts\build.py" set "AGENT=%HERE%..\gbc"
)
if not exist "%AGENT%\scripts\build.py" (
    echo [error] No encuentro gbc\scripts. Define GBC_AGENT con la ruta del paquete.
    exit /b 1
)

set "PYTHON=python"
where py >nul 2>nul && set "PYTHON=py -3"

set "MODE=%~1"
if /i "%MODE%"=="verify" (
    %PYTHON% "%AGENT%\scripts\verify.py" "%HERE%." --frames 120 %2 %3 %4 %5 %6 %7 %8 %9
    exit /b !errorlevel!
)
if /i "%MODE%"=="clean" (
    %PYTHON% "%AGENT%\scripts\build.py" "%HERE%." --clean %2 %3 %4 %5 %6 %7 %8 %9
    exit /b !errorlevel!
)
%PYTHON% "%AGENT%\scripts\build.py" "%HERE%." %*
exit /b %errorlevel%
