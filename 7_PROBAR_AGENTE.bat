@echo off
title YACHAYBOT - Pruebas completas
cd /d "%~dp0"
setlocal

echo ============================================================
echo   YACHAYBOT - SUITE DE PRUEBAS
echo ============================================================
echo.
echo Las pruebas de almacen, integracion, web y ciclo necesitan
echo PostgreSQL arrancado (base yachaybot_test).
echo.

python -m unittest -v test_robot test_almacen test_agente test_integracion test_web test_ciclo test_audio
if errorlevel 1 (
    echo.
    echo ERROR: hay pruebas en rojo.
    pause
    exit /b 1
)

echo.
echo Todas las pruebas pasaron.
pause
endlocal
