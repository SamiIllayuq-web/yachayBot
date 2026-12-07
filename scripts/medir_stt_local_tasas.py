#!/usr/bin/env python3
"""Mide el STT local con la voz de Piper, en las dos tasas de muestreo.

POR QUE
  El ciclo local pasa (HTTP 200, audio > 0) pero la transcripcion de la
  pregunta salio `'¡Déjame!'` para "que hora es". Antes de culpar al
  modelo hay que descartar el instrumento:

    - `sintetizar_en_memoria()` devuelve el PCM a la tasa de Piper
      (22050 Hz) y `remuestrear()` lo lleva a 8000 Hz, que es lo que
      manda el ESP32.
    - `voz/asr_local._a_muestras()` asume 16 kHz: docstring dice "PCM de
      16 kHz a float32". Si se le pasan 8 kHz, el audio se estira y el
      modelo oye otra cosa.

  Este script transcribe la MISMA frase a 8 kHz y a 16 kHz, N veces cada
  una, y cuenta cuantos textos salen correctos. Una muestra no prueba
  nada: el defecto medido es intermitente.

COMO SE USA
  .venv/bin/python scripts/medir_stt_local_tasas.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")

FRASES = ["que hora es", "cuanto es dos mas dos", "como se llama el sol"]
MUESTRAS = 3


def main() -> int:
    import numpy as np

    import server
    from voz import asr_local

    print(f"modelo whisper: {os.environ.get('YACHAYBOT_MODELO_WHISPER', asr_local.MODELO_POR_DEFECTO)}")
    print(f"muestras por variante: {MUESTRAS}\n")

    # Piper mete ruido aleatorio en cada sintesis: el mismo texto produce un
    # audio distinto. Por eso se mide N veces y se cuenta, no se compara un
    # hash.
    for frase in FRASES:
        print(f"--- {frase!r} ---")
        for etiqueta, rate_destino in (("8 kHz (lo que manda el ESP32)", 8000), ("16 kHz (lo que asume _a_muestras)", 16000)):
            aciertos = 0
            textos = []
            for _ in range(MUESTRAS):
                pcm, rate = server.sintetizar_en_memoria(frase)
                pcm_destino = server.remuestrear(pcm, rate) if rate_destino == 8000 else _a_16k(pcm, rate)
                texto = asr_local.transcribir(pcm_destino)
                textos.append(texto)
                if _normalizar(frase) in _normalizar(texto):
                    aciertos += 1
            print(f"  {etiqueta:38s} {aciertos}/{MUESTRAS}  {textos}")
        print()

    return 0


def _a_16k(pcm_bytes: bytes, rate_origen: int) -> bytes:
    """Remuestrea a 16 kHz con numpy (lo que `_a_muestras` espera)."""
    import numpy as np

    muestras = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    if rate_origen == 16000:
        return pcm_bytes
    n_destino = int(len(muestras) * 16000 / rate_origen)
    indices = np.linspace(0, len(muestras) - 1, n_destino)
    interpolado = np.interp(indices, np.arange(len(muestras)), muestras)
    return interpolado.astype(np.int16).tobytes()


def _normalizar(texto: str) -> str:
    import unicodedata

    plano = unicodedata.normalize("NFD", texto.lower())
    sin_tildes = "".join(c for c in plano if unicodedata.category(c) != "Mn")
    return "".join(c for c in sin_tildes if c.isalnum() or c.isspace()).strip()


if __name__ == "__main__":
    raise SystemExit(main())
