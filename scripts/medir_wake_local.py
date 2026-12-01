"""Mide el wake word LOCAL: escala y volumen, con audio FIJO.

Por que "audio fijo": Piper mete ruido aleatorio en cada sintesis (el mismo
texto produce un audio distinto cada vez, verificado con SHA-256). Medir
comparando dos sintetizaciones distintas confunde dos variables: el audio y
la escala. Aqui el audio se sintetiza UNA vez y se reutiliza: la unica
variable que cambia es la escala (o el volumen).

Por que N frases y no una: una muestra no prueba nada. Whisper es
estocastico en los bordes (la misma senal puede salir "Yachaybot, que hora
es" o "Ya, que hora, ¿que hora es?"), asi que lo que se reporta es una
TASA de deteccion, no un texto.

Uso:
    .venv/bin/python scripts/medir_wake_local.py
"""

import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

VOZ = RAIZ / "voces" / "es_MX-ald-medium.onnx"
CARPETA = Path("/tmp/medir_wake_fijo")

# Frases cortas con el nombre del robot: lo que dice el nino para despertarlo.
FRASES = (
    "Yachaybot que hora es",
    "Yachaybot dime la hora",
    "Yachaybot que dia es hoy",
    "Yachaybot hailay",
    "Yachaybot cuanta agua hay",
)

# El pico real medido del microfono del ESP32 fue 3480 de 32768.
# Piper al 100 % da ~32400. Se miden los dos extremos y el medio.
PICOS = (3480, 12000, 32400)


def sintetizar(texto: str, destino: Path) -> bytes:
    """Sintetiza una vez y guarda el PCM. El archivo es la muestra fija."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-m", "piper", "-m", str(VOZ), "-f", str(destino)],
        input=texto.encode("utf-8"),
        check=True,
        capture_output=True,
    )
    with wave.open(str(destino)) as audio:
        return audio.readframes(audio.getnframes())


def a_16k(pcm: bytes) -> np.ndarray:
    """Remuestrea a 16 kHz como lo hace el servidor (server.remuestrear)."""
    import server

    return np.frombuffer(server.remuestrear(pcm, 22050, 16000), dtype=np.int16)


def transcribe(muestras: np.ndarray, prompt: str | None) -> str:
    """Transcribe pasando el array YA escalado (como hace `modelo.transcribe`)."""
    from voz import asr_local

    return asr_local._transcribir(muestras.astype(np.float32), prompt=prompt)


def main() -> int:
    from robot.cerebro import contiene_wake_word
    from voz import asr_local

    import server

    print(f"Modelo local: {asr_local.MODELO_POR_DEFECTO} (device=cpu, int8)")
    print(f"Prompt del nombre: {asr_local.HINT_NOMBRE!r}")
    print()

    # ---- Parte 1: el FIX. La cadena real del servidor, con N frases. ----
    print("=== PARTE 1: la cadena real del servidor (detectar_nombre) ===")
    print("    con el fix: _a_muestras normaliza por pico")
    detectados = 0
    for indice, frase in enumerate(FRASES):
        pcm = sintetizar(frase, CARPETA / f"frase{indice}.wav")
        muestras = a_16k(pcm)
        pico = int(np.max(np.abs(muestras)))
        texto = asr_local.detectar_nombre(muestras.astype(np.int16).tobytes())
        ok = contiene_wake_word(texto)
        detectados += ok
        print(
            f"  pico {pico:>5}  {frase!r}\n"
            f"      -> {texto!r}  wake={ok}"
        )
    print(f"  Deteccion local con el fix: {detectados}/{len(FRASES)}")
    print()

    # ---- Parte 2: la ESCALA, con el MISMO audio. ----
    print("=== PARTE 2: escala, sobre el MISMO audio (una sola variable) ===")
    pcm = sintetizar(FRASES[0], CARPETA / "escala.wav")
    base = a_16k(pcm)
    pico_base = float(np.max(np.abs(base)))
    print(f"  Audio: {FRASES[0]!r}  pico {int(pico_base)}")
    print()

    from voz import asr_local as _m

    for pico_objetivo in PICOS:
        factor = pico_objetivo / pico_base
        escalado = np.clip(base * factor, -32768, 32767).astype(np.int16)
        pico = float(np.max(np.abs(escalado)))
        print(f"  --- volumen x{factor:.3f} (pico {int(pico)}) ---")
        for modo in ("crudo", "div32768", "pico"):
            if modo == "crudo":
                muestras = escalado.astype(np.float32)
            elif modo == "div32768":
                muestras = escalado.astype(np.float32) / 32768.0
            else:
                muestras = escalado.astype(np.float32) / pico
            texto = transcribe(muestras, _m.HINT_NOMBRE)
            print(
                f"      {modo:>10}: {texto!r}  wake={contiene_wake_word(texto)}"
            )
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
