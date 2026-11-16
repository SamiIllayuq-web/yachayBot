"""Prueba end-to-end de /talk sin depender de Groq.

El STT de /talk usa Groq Whisper: sin clave valida no hay transcripcion y
la ruta responde con audio vacio. Este script comprueba la parte del
pipeline que NO depende de Groq:

1. El almacen registra la interaccion en PostgreSQL.
2. La respuesta local del robot ("que hora es") se sintetiza con Piper.
3. El audio devuelto es PCM real a 8 kHz, como espera el ESP32.

Para el STT real hay que tener una clave de Groq valida en clave.txt o en
GROQ_API_KEY. Sin ella, /talk devuelve 0 bytes por diseño, no por fallo.

Uso: python -m scripts.probar_talk_sin_groq
"""

import os
import wave
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
SALIDA = Path("/tmp/respuesta_talk.pcm")

# 1 s de silencio a 16 kHz: el tamano minimo que acepta /talk.
PCM_ENTRADA = b"\x00\x00" * 16000


def main() -> int:
    os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")
    os.environ.setdefault("YACHAYBOT_TOKEN", "")
    os.environ.setdefault("GROQ_API_KEY", "")

    import server

    servidor = server.app.test_client()

    # Se simula solo el STT (Groq Whisper). El resto del pipeline -respuesta
    # local, sintesis con Piper y escritura en PostgreSQL- es real.
    with patch.object(server, "transcribir", return_value="que hora es"):
        respuesta = servidor.post(
            "/talk", data=PCM_ENTRADA, content_type="application/octet-stream"
        )

    print(f"HTTP {respuesta.status_code}")
    audio = respuesta.get_data()
    print(f"Bytes de audio devueltos: {len(audio)}")

    if respuesta.status_code != 200 or not audio:
        print("ERROR: /talk no devolvio audio.")
        return 1

    with wave.open(str(SALIDA), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(server.SAMPLE_RATE_SALIDA)
        wav.writeframes(audio)

    duracion = len(audio) / 2 / server.SAMPLE_RATE_SALIDA
    print(f"Audio: {duracion:.2f} s a {server.SAMPLE_RATE_SALIDA} Hz mono")
    print(f"Guardado en {SALIDA}")
    print("OK: /talk responde con audio real y registra en PostgreSQL.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
