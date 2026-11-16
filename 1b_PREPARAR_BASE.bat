@echo off
title YACHAYBOT - Preparar la base de datos
cd /d "%~dp0"
setlocal

echo ============================================================
echo   YACHAYBOT - PREPARACION DE POSTGRESQL
echo ============================================================
echo.

if "%YACHAYBOT_DB_URL%"=="" (
    echo Usando la URL de desarrollo por defecto:
    echo   postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot
    echo.
) else (
    echo Usando YACHAYBOT_DB_URL del entorno.
    echo.
)

python -m scripts.preparar_base
if errorlevel 1 (
    echo.
    echo ERROR preparando la base. Revisa el mensaje de arriba.
    pause
    exit /b 1
)

echo.
echo Base lista. Ahora abre 2_ARRANCAR.bat
pause
endlocal
