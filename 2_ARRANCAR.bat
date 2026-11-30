@echo off
title YACHAYBOT - Servidor y analitica educativa
cd /d "%~dp0"
setlocal

echo ============================================================
echo   YACHAYBOT - ARRANCAR EL CEREBRO
echo ============================================================
echo.

REM La clave se lee sola de clave.txt: el archivo admite los dos formatos
REM (clave a secas, o proveedor=clave). NO la copies a una variable:
REM si copias el archivo entero y el formato es proveedor=clave, el
REM servidor manda "minimax=sk-..." como token y la API responde 401.
if not exist clave.txt (
    echo No encuentro clave.txt.
    echo Copia la clave con: python -m scripts.configurar_clave minimax
    pause
    exit /b 1
)

echo.
echo PostgreSQL debe estar arrancado. Compruebalo con 1b_PREPARAR_BASE.bat
echo La base de datos se crea y actualiza con Alembic, no a mano.
echo.
echo Direcciones IPv4 disponibles en esta laptop:
ipconfig | findstr /C:"IPv4"
echo La IP elegida debe coincidir con SERVER_BASE_URL del main.c.
echo Ejemplo: http://192.168.1.4:8000
echo.
echo No cierres esta ventana mientras uses el robot.
echo Para detener el servidor: Ctrl + C
echo Dashboard local: http://127.0.0.1:8000/dashboard
echo ------------------------------------------------------------

python server.py

echo.
echo El servidor se detuvo.
pause
endlocal
