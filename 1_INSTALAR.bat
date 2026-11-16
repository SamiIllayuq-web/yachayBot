@echo off
title YACHAYBOT - Instalacion actualizada
cd /d "%~dp0"
setlocal

echo ============================================================
echo   YACHAYBOT - INSTALACION DEL SERVIDOR
echo ============================================================
echo.

python --version
if errorlevel 1 (
    echo ERROR: instala Python y marca Add Python to PATH.
    pause
    exit /b 1
)

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR instalando dependencias.
    pause
    exit /b 1
)

python descargar_voz.py
if errorlevel 1 (
    echo ERROR descargando la voz.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   YACHAYBOT - BASE DE DATOS POSTGRESQL
echo ============================================================
echo.
echo El servidor ahora usa PostgreSQL como almacen unico.
echo Antes de arrancar el servidor por primera vez:
echo   1. Instala PostgreSQL 16 o superior en Windows.
echo   2. Deja el servicio arrancado (servicios de Windows).
echo   3. Ejecuta 1b_PREPARAR_BASE.bat
echo.
echo Si PostgreSQL corre en otra maquina o con otro puerto,
echo define YACHAYBOT_DB_URL antes de continuar.
echo Valor de desarrollo por defecto:
echo   postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot
echo.
echo LISTO. Ahora abre 1b_PREPARAR_BASE.bat y despues 2_ARRANCAR.bat
pause
endlocal
