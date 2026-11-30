"""Comprueba la sintesis de voz (Piper) sin depender de Groq.

El pipeline completo de /talk es: STT (Groq Whisper) -> respuesta ->
TTS (Piper). Si no hay clave de Groq, el STT falla y /talk devuelve audio
vacio aunque Piper este perfectamente instalado. Esta comprobacion
aisla el TTS para verificarlo por separado.

Uso: python -m scripts.probar_sintesis
"""

import os
import wave
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SALIDA = Path("/tmp/voz_sintetizada.wav")


def main() -> int:
    os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")
    import server

    texto = "Hola, soy Yachaybot. Que hora es?"
    pcm = server.sintetizar(texto)
    print(f"Texto sintetizado: {texto!r}")
    print(f"Bytes de audio: {len(pcm)}")

    if not pcm:
        print("ERROR: la sintesis devolvio audio vacio.")
        return 1

    # El servidor devuelve PCM crudo a 8 kHz, sin cabecera WAV.
    with wave.open(str(SALIDA), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(server.SAMPLE_RATE_SALIDA)
        wav.writeframes(pcm)

    print(f"Audio guardado en {SALIDA} ({SALIDA.stat().st_size} bytes)")
    print(f"Duracion: {len(pcm) / 2 / server.SAMPLE_RATE_SALIDA:.2f} s a 8 kHz")
    print("OK: la voz de Piper funciona.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
