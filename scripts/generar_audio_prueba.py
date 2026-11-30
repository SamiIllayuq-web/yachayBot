"""Genera audio de voz real con Piper para probar /talk de punta a punta.

Whisper (STT) necesita voz humana real: un silencio no transcribe nada y
/talk responde con audio vacio por la rama de "silencio". Este script
sintetiza una pregunta con la voz de Piper y la deja en /tmp para
mandarla a /talk.

Uso: python -m scripts.generar_audio_prueba "que hora es"
"""

import sys
import wave
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
VOZ = BASE_DIR / "voces" / "es_MX-ald-medium.onnx"
SALIDA = Path("/tmp/pregunta_prueba.wav")


def remuestrear_a_16k(ruta_origen: Path, ruta_destino: Path) -> int:
    """Convierte el audio a PCM mono 16 kHz, que es lo que manda el ESP32."""
    import numpy as np

    with wave.open(str(ruta_origen), "rb") as wav:
        cuadros = wav.getnframes()
        freq = wav.getframerate()
        datos = np.frombuffer(wav.readframes(cuadros), dtype=np.int16)

    if freq == 16000:
        muestras = datos
    else:
        nuevos = int(len(datos) * 16000 / freq)
        indices = np.linspace(0, len(datos) - 1, nuevos)
        muestras = np.interp(indices, np.arange(len(datos)), datos).astype(np.int16)

    with wave.open(str(ruta_destino), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(muestras.tobytes())
    return len(muestras) * 2


def main() -> int:
    texto = " ".join(sys.argv[1:]) or "que hora es"

    if not VOZ.exists():
        print(f"No encuentro la voz: {VOZ}")
        print("Ejecuta descargar_voz.py primero.")
        return 1

    from piper import PiperVoice

    voz = PiperVoice.load(str(VOZ))
    # piper 1.8: synthesize_wav(texto, archivo) escribe el WAV completo.
    with wave.open(str(SALIDA), "wb") as wav:
        voz.synthesize_wav(texto, wav)

    with wave.open(str(SALIDA), "rb") as wav:
        canales = wav.getnchannels()
        freq = wav.getframerate()
        cuadros = wav.getnframes()

    print(f"Audio generado: {SALIDA}")
    print(
        f"  {cuadros / freq:.2f} s | {canales} canal(es) | {freq} Hz | "
        f"{SALIDA.stat().st_size} bytes"
    )

    destino = Path("/tmp/pregunta_16k.wav")
    bytes_pcm = remuestrear_a_16k(SALIDA, destino)
    print(f"PCM para el ESP32: {destino} ({bytes_pcm} bytes, 16 kHz mono)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
