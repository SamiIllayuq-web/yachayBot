"""STT local para el wake word: faster-whisper con el nombre del robot.

Por que existe: el ASR remoto de MiniMax (`asr-1.0`) NO reconoce
"Yachaybot" como palabra. Medido con el audio real del robot (5/5 veces):
la frase "Yachaybot que hora es" sale como "Ya es que vot que hora es", e
incluso con el audio a amplitud maxima sigue losing el nombre. El filtro del
wake word no puede aceptar un nombre que no esta en la transcripcion.

Ademas el ASR de MiniMax IGNORA el parametro `prompt` (verificado: mandar
"Yachaybot" como prompt no cambia nada). El Whisper local si lo usa, y con
el nombre en el prompt transcribe "Yachaybot" correctamente.

EL TRAP importante: si el prompt es largo ("El nombre del robot es
Yachaybot. Yachaybot, Yachaybot."), Whisper lo REPETE como si fuera la frase
que el nino dijo: la transcripcion sale "El nombre del robot es Yachaybot"
en 5 de 6 preguntas medidas. Ese eco se guardaba como si fuera la pregunta
del nino.

Por eso aqui hay DOS funciones con propositos distintos:

- `detectar_nombre`: usa el prompt para RECONOCER el nombre. Solo importa
  si el nombre esta en el texto; que repita el prompt da igual.
- `transcribir`: transcribe la pregunta SIN prompt, para que no contamine.

El wake word se resuelve en LOCAL y la pregunta en REMOTO: el ASR remoto
transcribe las preguntas mucho mejor ("Cuantos numeros hay del uno al
diez" -> "¿Cuántos números hay del uno al diez?"), pero no oye el nombre.

El modelo se carga la primera vez (descarga de HuggingFace) y se queda en
memoria. Se puede cambiar con YACHAYBOT_MODELO_WHISPER.
"""

import os
import threading

import numpy as np

# El nombre en el prompt es lo que hace que Whisper lo escriba bien.
# Se repite porque con una sola vez el modelo lo trata como una palabra suelta.
HINT_NOMBRE = "Yachaybot, Yachaybot."

MODELO_POR_DEFECTO = "small"

CANDADO = threading.Lock()
MODELO = None


def disponible() -> bool:
    """True si faster-whisper esta instalado (no carga el modelo)."""
    import importlib.util

    return importlib.util.find_spec("faster_whisper") is not None


def _cargar_modelo():
    """Carga (una sola vez) el modelo de Whisper local."""
    global MODELO
    if MODELO is not None:
        return MODELO
    with CANDADO:
        if MODELO is not None:
            return MODELO
        from faster_whisper import WhisperModel

        nombre = os.environ.get("YACHAYBOT_MODELO_WHISPER", MODELO_POR_DEFECTO).strip()
        MODELO = WhisperModel(nombre, device="cpu", compute_type="int8")
        return MODELO


def _a_muestras(pcm_bytes):
    """PCM de 16 kHz a float32 NORMALIZADO por pico, en el rango [-1, 1].

    Por que se normaliza y no se divide por 32768: el ESP32 manda el audio a
    volumen variable (el pico medido del microfono fue 3480 de 32768, pero
    sube y baja). Dividir por 32768 deja el audio en un rango que depende
    del volumen; normalizar por pico da SIEMPRE la misma senal para el
    mismo sonido, sin importar a que volumen se grabo.

    Por que hace falta: la division por 32768 de `faster_whisper/audio.py:69`
    solo ocurre en `decode_audio()`, que NO se ejecuta cuando se le pasa un
    array numpy directo a `modelo.transcribe()` (que es lo que hace este
    modulo). Sin escalar, el modelo recibe valores de miles y devuelve
    basura: medido, el float crudo transcribia "y no te lo dices" en vez de
    "Yachaybot, que hora es", y el wake word local NO se detectaba.
    """
    muestras = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    if muestras.size == 0:
        return muestras
    pico = float(np.max(np.abs(muestras)))
    if pico <= 0.0:
        return muestras
    return muestras / pico


def _transcribir(muestras, prompt=None):
    """Transcribe muestras float32 con el modelo local."""
    modelo = _cargar_modelo()
    segmentos, _ = modelo.transcribe(
        muestras,
        language="es",
        beam_size=1,
        initial_prompt=prompt,
        vad_filter=False,
    )
    return " ".join(segmento.text for segmento in segmentos).strip()


def transcribir(pcm_bytes, rate=16000):
    """Transcribe el audio SIN prompt (para la pregunta).

    Sin prompt el modelo no inventa el nombre ni repite el hint: lo que
    sale es lo que dijo el nino.
    """
    if not pcm_bytes:
        return ""
    return _transcribir(_a_muestras(pcm_bytes))


def detectar_nombre(pcm_bytes, rate=16000):
    """Transcribe CON el prompt del nombre y devuelve lo que oyo.

    Solo se usa para decidir si el robot despierta. Como el prompt puede
    aparecer en el texto, el que decide es el filtro del wake word, que
    busca el nombre dentro de la frase.
    """
    if not pcm_bytes:
        return ""
    return _transcribir(_a_muestras(pcm_bytes), prompt=HINT_NOMBRE)
