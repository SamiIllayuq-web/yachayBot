"""Mide faster-whisper en CPU vs CUDA sobre el MISMO audio, con la tasa de
muestreo correcta.

Por que existe este script: la primera medicion paso el audio de Piper
(22 050 Hz) a Whisper como si fuera 16 kHz, y por eso devolvio basura
("!Suscribete!"). El robot recibe 16 kHz de verdad (el ESP32 los manda
asi), asi que hay que remuestrear antes de medir.

Compara:
- device cpu/int8  (lo que hace hoy voz/asr_local.py)
- device cuda/int8 (requiere libcublas.so.12, que esta en el tarball de
  Ollama: ~/opt/ollama/lib/ollama/cuda_v12/)

Uso:
    .venv/bin/python scripts/medir_whisper_dispositivo.py
"""

import os
import subprocess
import sys
import time
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

PREGUNTAS = [
    "Cuantos numeros hay del uno al diez",
    "Que es el ciclo del agua para primaria",
    "Kullki, imayna raqta rikuni",
]

VOZ = RAIZ / "voces" / "es_MX-ald-medium.onnx"
TEMPORAL = Path("/tmp/medir_whisper_prueba.wav")
RATE_ESPERADO = 16000


def sintetizar(texto: str) -> bytes:
    """Sintetiza con Piper y devuelve el PCM remuestreado a 16 kHz."""
    subprocess.run(
        [sys.executable, "-m", "piper", "-m", str(VOZ), "-f", str(TEMPORAL)],
        input=texto.encode("utf-8"),
        check=True,
        capture_output=True,
    )
    with wave.open(str(TEMPORAL)) as audio:
        rate = audio.getframerate()
        pcm = audio.readframes(audio.getnframes())
    if rate != RATE_ESPERADO:
        from server import remuestrear

        pcm = remuestrear(pcm, rate, RATE_ESPERADO)
    return pcm


def medir(device: str, compute_type: str, modelo_nombre: str, vad: bool) -> None:
    import numpy as np
    from faster_whisper import WhisperModel

    try:
        modelo = WhisperModel(modelo_nombre, device=device, compute_type=compute_type)
    except Exception as error:  # noqa: BLE001
        print(f"[{device}/{compute_type}] no se pudo cargar: {error}")
        return

    print(f"--- device={device} compute={compute_type} modelo={modelo_nombre} vad={vad} ---")
    for pregunta in PREGUNTAS:
        pcm = sintetizar(pregunta)
        muestras = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        inicio = time.time()
        segmentos, _ = modelo.transcribe(
            muestras,
            language="es",
            beam_size=1,
            vad_filter=vad,
            initial_prompt=None,
        )
        texto = " ".join(s.text for s in segmentos).strip()
        print(f"  {(time.time()-inicio):5.2f}s  {pregunta!r} -> {texto!r}")
    print()


def main() -> int:
    import ctranslate2

    print(f"ctranslate2 {ctranslate2.__version__}, GPUs visibles: {ctranslate2.get_cuda_device_count()}")

    cuda_lib = RAIZ.parent / "opt" / "ollama" / "lib" / "ollama" / "cuda_v12"
    if cuda_lib.is_dir():
        actual = os.environ.get("LD_LIBRARY_PATH", "")
        os.environ["LD_LIBRARY_PATH"] = f"{cuda_lib}:{actual}".strip(":")
        print(f"LD_LIBRARY_PATH += {cuda_lib}")
    print()

    medir("cpu", "int8", "small", False)
    if ctranslate2.get_cuda_device_count() > 0:
        medir("cuda", "int8", "small", False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
