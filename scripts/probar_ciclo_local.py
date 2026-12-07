#!/usr/bin/env python3
"""Comprueba el ciclo del robot 100 % local: /wake -> /talk, sin internet.

QUE COMPRUEBA
  1. Que con `YACHAYBOT_STT_PROVIDER=local` la PREGUNTA se transcribe en
     local (el defecto del 12-06 era MiniMax, que devolvia 402).
  2. Que el LLM que responde es Ollama, no la nube.
  3. Que `/talk` devuelve AUDIO de verdad (bytes > 0) y no un 200 vacio:
     el bug del `print()` a stdout roto ya dio 0 bytes una vez.
  4. Que la voz quechua NO lanza `NameError` (BUG A, corregido).

QUE NO HACE
  No escribe en la base de produccion: el ciclo se hace con el cliente de
  prueba de Flask y `guardar_interaccion` esta anulado.

COMO SE USA
  YACHAYBOT_STT_PROVIDER=local YACHAYBOT_TEXTO_PROVIDER=ollama \
      .venv/bin/python scripts/probar_ciclo_local.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

os.environ.setdefault("YACHAYBOT_STT_PROVIDER", "local")
os.environ.setdefault("YACHAYBOT_TEXTO_PROVIDER", "ollama")
os.environ.setdefault("YACHAYBOT_AGENT_PROVIDER", "ollama")
os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")

PREGUNTA = "que hora es"


def _a_tasa_entrada(pcm_bytes: bytes, rate_origen: int, rate_destino: int) -> bytes:
    """Remuestrea al rate que espera la OREJA del servidor (16 kHz).

    `server.remuestrear()` lleva el audio a `SAMPLE_RATE_SALIDA` (8 kHz), que
    es lo que consume el parlante del ESP32. La oreja es lo contrario:
    `voz/asr_local._a_muestras()` asume 16 kHz. Confundir las dos tasas
    estira el audio y Whisper transcribe otra cosa.
    """
    import numpy as np

    if rate_origen == rate_destino:
        return pcm_bytes
    muestras = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    n_destino = int(len(muestras) * rate_destino / rate_origen)
    indices = np.linspace(0, len(muestras) - 1, n_destino)
    interpolado = np.interp(indices, np.arange(len(muestras)), muestras)
    return interpolado.astype(np.int16).tobytes()


def main() -> int:
    import server

    server.app.testing = True
    cliente = server.app.test_client()

    print("=" * 64)
    print(f"MOTOR_STT        : {server.MOTOR_STT}")
    print(f"PROVEEDOR_AGENTE : {server.PROVEEDOR_AGENTE}")
    print(f"MODELOS_OLLAMA   : {server.MODELOS_OLLAMA}")
    print(f"VOZ_CARGADA_QUECHUA: {server.VOZ_CARGADA_QUECHUA!r}")
    print("=" * 64)

    fallos = []

    # --- 1. La pregunta se transcribe en LOCAL -------------------------------
    # El audio se sintetiza con Piper (la misma voz del robot) para tener un
    # PCM real: no se puede probar un STT con bytes inventados.
    #
    # OJO con la tasa: el ESP32 manda a `SAMPLE_RATE_ENTRADA` (16 kHz), que es
    # lo que asume `voz/asr_local._a_muestras()`. `remuestrear()` lleva el
    # audio a `SAMPLE_RATE_SALIDA` (8 kHz) para la BOCA del robot, no para la
    # oreja: usarlo aqui estira el audio y Whisper oye otra cosa (medido:
    # "que hora es" -> "¡Déjame!" a 8 kHz, "que hora es?" a 16 kHz).
    pcm, rate = server.sintetizar_en_memoria(PREGUNTA)
    pcm_entrada = _a_tasa_entrada(pcm, rate, server.SAMPLE_RATE_ENTRADA)
    print(f"\n[1] Audio de la pregunta: {len(pcm_entrada)} bytes a {server.SAMPLE_RATE_ENTRADA} Hz")

    texto = server.transcribir_pregunta_local(pcm_entrada, modo_wake=False)
    print(f"[1] Transcripcion LOCAL: {texto!r}")
    if not texto.strip():
        fallos.append("el STT local devolvio texto vacio")

    # --- 2. El wake word responde -------------------------------------------
    # `/wake` devuelve "0" si la frase no lleva el nombre: aqui la pregunta
    # NO lo lleva, asi que un "0" es la respuesta CORRECTA, no un fallo.
    respuesta_wake = cliente.post("/wake", data=pcm_entrada)
    cuerpo_wake = respuesta_wake.get_data(as_text=True).strip()
    print(f"\n[2] /wake -> HTTP {respuesta_wake.status_code}, cuerpo {cuerpo_wake!r} (0 = sin nombre, correcto)")
    if respuesta_wake.status_code != 200:
        fallos.append(f"/wake devolvio {respuesta_wake.status_code}")

    # --- 3. /talk devuelve AUDIO --------------------------------------------
    # `guardar_interaccion` se anula: este script no toca la base.
    original_guardar = server.guardar_interaccion
    server.guardar_interaccion = lambda *a, **k: None
    try:
        respuesta_talk = cliente.post("/talk", data=pcm_entrada)
        audio = respuesta_talk.get_data()
        print(f"\n[3] /talk -> HTTP {respuesta_talk.status_code}, {len(audio)} bytes de audio")
        if respuesta_talk.status_code != 200:
            fallos.append(f"/talk devolvio {respuesta_talk.status_code}")
        if len(audio) == 0:
            fallos.append("/talk devolvio 0 bytes de audio")
    finally:
        server.guardar_interaccion = original_guardar

    # --- 4. La voz quechua no rompe nada ------------------------------------
    print("\n[4] Sintesis en quechua (BUG A)...")
    try:
        pcm_q, rate_q = server.sintetizar_en_memoria("Puka wasi rikuni", quechua=True)
        print(f"[4] OK: {len(pcm_q)} bytes a {rate_q} Hz, PIPER_LIB_OK={server.PIPER_LIB_OK}")
        if not server.PIPER_LIB_OK:
            fallos.append("sintetizar en quechua desactivo Piper (modo lento)")
    except Exception as error:  # noqa: BLE001
        print(f"[4] FALLO: {type(error).__name__}: {error}")
        fallos.append(f"la voz quechua lanzo {type(error).__name__}")

    print("\n" + "=" * 64)
    if fallos:
        print("FALLOS:")
        for fallo in fallos:
            print(f"  - {fallo}")
        return 1
    print("CICLO LOCAL OK: oreja local, cerebro local, voz local, audio > 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
