"""Compara el STT local (faster-whisper) con el remoto (MiniMax) sobre el
mismo audio sintetico.

Responde a la pregunta que hace Giordan: "si lo paso a local, el robot
sigue oyendo igual?". Mismo audio, dos motores, misma metrica.

Uso:
    .venv/bin/python scripts/medir_stt_local_vs_remoto.py
"""

import subprocess
import sys
import time
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

PREGUNTAS = [
    "Cuantos numeros hay del uno al diez",
    "Yachaybot que hora es",
    "Que es el ciclo del agua para primaria",
    "Kullki, imayna raqta rikuni",
]

VOZ = RAIZ / "voces" / "es_MX-ald-medium.onnx"
TEMPORAL = Path("/tmp/medir_stt_prueba.wav")


def sintetizar(texto: str) -> bytes:
    """Sintetiza con Piper y devuelve el PCM crudo."""
    subprocess.run(
        [sys.executable, "-m", "piper", "-m", str(VOZ), "-f", str(TEMPORAL)],
        input=texto.encode("utf-8"),
        check=True,
        capture_output=True,
    )
    with wave.open(str(TEMPORAL)) as audio:
        return audio.readframes(audio.getnframes())


def main() -> int:
    from voz import asr_local

    print(f"Piper: {VOZ.name}")
    print(f"Modelo local: {asr_local.MODELO_POR_DEFECTO} (device=cpu, int8)")
    print()

    for pregunta in PREGUNTAS:
        print(f"Pregunta: {pregunta!r}")
        pcm = sintetizar(pregunta)

        inicio = time.time()
        local = asr_local.transcribir(pcm, 16000)
        print(f"  LOCAL  ({(time.time()-inicio):5.2f}s): {local!r}")

        inicio = time.time()
        try:
            import server

            remoto = server.transcribir_minimax(pcm)
        except Exception as error:  # noqa: BLE001 - es una medicion
            remoto = f"ERROR {error}"
        print(f"  REMOTO ({(time.time()-inicio):5.2f}s): {remoto!r}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
