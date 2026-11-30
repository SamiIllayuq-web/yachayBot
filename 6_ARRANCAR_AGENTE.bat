@echo off
title YACHAYBOT - Agente docente
cd /d "%~dp0"
setlocal

REM Proveedor del agente docente.
REM
REM Por defecto: MiniMax. Ya funciona (la clave esta en clave.txt) y no
REM necesita instalar nada. Antes el default era Ollama, que no esta
REM instalado en esta maquina: el agente respondia 503 con "Ollama no
REM esta instalado" aunque la clave de MiniMax estaba disponible.
REM
REM Para usar Ollama (opcional, requiere instalarlo y levantar el servicio):
REM   set YACHAYBOT_AGENT_PROVIDER=ollama
REM   set YACHAYBOT_AGENT_MODEL=qwen3:4b
set YACHAYBOT_AGENT_PROVIDER=minimax
set YACHAYBOT_AGENT_MODEL=MiniMax-M3

if exist clave.txt (
    echo Clave de MiniMax leida de clave.txt.
) else (
    echo No encuentro clave.txt.
    echo Copia la clave con: python -m scripts.configurar_clave minimax
    pause
    exit /b 1
)

echo.
echo PostgreSQL debe estar arrancado: el agente lee el historial de alli.
echo Agente: http://127.0.0.1:8000/agente
echo Panel: http://127.0.0.1:8000/dashboard?dias=0
echo ------------------------------------------------------------
python server.py
pause
endlocal
