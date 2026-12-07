"""Servidor puente de YACHAYBOT: el composition root del sistema.

Flujo:
1. /wake recibe una frase y solo confirma si contiene "Yachaybot".
2. El ESP32 gira, emite un beep y luego envia la pregunta a /talk.
3. /talk responde hora/fecha localmente y usa Groq para preguntas educativas.
4. Piper genera la voz en espanol y la devuelve como PCM mono a 8 kHz.
5. PostgreSQL guarda la pregunta anonimizada, el tema y los tiempos tecnicos.
6. /dashboard presenta estadisticas para apoyar la planificacion docente.

Este modulo solo cablea. La logica de voz vive aqui porque depende de Piper y
de Groq; la de datos vive en `almacen/`; la del panel y el agente docente, en
`web/`. Si este archivo crece, es una señal de que falta un modulo.

La futura funcion de quechua queda preparada para incorporar unicamente
respuestas revisadas por un hablante/docente de la variedad local.
"""

import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from datetime import datetime

import numpy as np
import requests
from flask import Response, jsonify, request

# Modulos del proyecto. El servidor es el composition root: solo cablea.
from almacen.config import url_datos
from almacen.repositorio import RepositorioInteracciones, registrar_interaccion
from almacen.sesiones import sesion_datos
from robot.cerebro import (
    buscar_respuesta_quechua_validada,
    clasificar_tema,
    contiene_wake_word,
    detectar_idioma,
    extraer_pregunta_con_wake,
    normalizar_texto,
    responder_localmente,
)
from web.agente import ModeloHTTP
from web.panel import crear_panel


# ----------------------------- Configuracion -----------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _leer_clave_de_archivo(nombre_variable: str) -> str:
    """Lee la clave del archivo `clave.txt` del proyecto.

    El archivo admite dos formatos:
    - `clave` a secas (la v1: la clave de Groq).
    - `proveedor=clave`, para guardar varias claves y saber a quien
      pertenece cada una (Groq y MiniMax pueden convivir).
    """
    ruta = os.path.join(BASE_DIR, "clave.txt")
    if not os.path.exists(ruta):
        return ""
    with open(ruta, "r", encoding="utf-8") as archivo:
        contenido = archivo.read().strip()
    if "=" in contenido:
        proveedor, _, valor = contenido.partition("=")
        if proveedor.strip().lower() == nombre_variable.split("_")[0].lower():
            return valor.strip()
        return ""
    return contenido


def leer_clave_groq():
    """Busca la clave en una variable de entorno o en clave.txt."""
    clave = os.environ.get("GROQ_API_KEY", "").strip()
    if clave:
        return clave
    return _leer_clave_de_archivo("GROQ_API_KEY")


def leer_clave_minimax():
    """Busca la clave de MiniMax en una variable de entorno o en clave.txt.

    MiniMax expone una API compatible con OpenAI y tambien un motor de
    transcripcion (ASR), asi que sirve tanto para el agente docente como
    para el oido del robot.
    """
    clave = os.environ.get("MINIMAX_API_KEY", "").strip()
    if clave:
        return clave
    return _leer_clave_de_archivo("MINIMAX_API_KEY")


def leer_clave_del_proveedor():
    """Entrega la clave del proveedor configurado para el agente.

    El agente usa la misma clave sea cual sea el proveedor: Groq o
    MiniMax. La clave equivocada produciria un error 401 confuso, asi que
    aqui se decide segun `YACHAYBOT_AGENT_PROVIDER`.

    Si la variable no esta definida, se aplica la misma prioridad que usa
    el agente: Groq si hay clave, MiniMax si hay clave, y Ollama si esta
    instalado. Asi el servidor y el agente nunca eligen proveedores
    distintos por el mismo entorno.
    """
    from web.agente import ModeloHTTP

    proveedor = os.environ.get("YACHAYBOT_AGENT_PROVIDER", "").strip().lower()
    if not proveedor:
        proveedor = ModeloHTTP._proveedor_por_defecto()

    if proveedor == "minimax":
        return leer_clave_minimax()
    if proveedor == "groq":
        return leer_clave_groq()
    # Ollama es local: no necesita clave.
    return ""


GROQ_API_KEY = leer_clave_groq()
GROQ_BASE = "https://api.groq.com/openai/v1"
GROQ_SESSION = requests.Session()
MODELO_STT = "whisper-large-v3-turbo"

# MiniMax: proveedor de texto y de transcripcion.
MINIMAX_API_KEY = leer_clave_minimax()
MINIMAX_BASE = os.environ.get(
    "YACHAYBOT_MINIMAX_BASE_URL", "https://api.minimax.io"
)
MODELO_STT_MINIMAX = "asr-1.0"

# Motor de transcripcion: "groq" (Whisper), "minimax" (asr-1.0) o "local".
#
# "local" es faster-whisper en la propia maquina: NO necesita internet ni
# clave. Es el motor que hace que el robot funcione sin conexion.
#
# Si no se dice nada, el motor es `local` (faster-whisper). La nube es una
# OPCION explicita, no un default: el 12-06 el robot se quedo mudo porque
# habia clave de MiniMax y el default mandaba la pregunta a MiniMax, que
# devolvia 402 Payment Required. El wake word (local) despertaba y la
# pregunta (remota) no respondia: el robot oia el nombre y callaba.
#
# Para volver a la nube: `YACHAYBOT_STT_PROVIDER=minimax` (o `groq`).
MOTOR_STT = os.environ.get("YACHAYBOT_STT_PROVIDER", "").strip().lower()
if MOTOR_STT not in ("groq", "minimax", "local"):
    MOTOR_STT = "local"

# Groq retiro llama-3.3-70b-versatile para las capas gratuita y developer el
# 16/08/2026. Se permite forzar otro modelo con GROQ_LLM_MODEL, pero por defecto
# se usan los reemplazos de produccion recomendados por Groq.
MODELO_LLM_FORZADO = os.environ.get("GROQ_LLM_MODEL", "").strip()
MODELOS_LLM = (
    (MODELO_LLM_FORZADO,)
    if MODELO_LLM_FORZADO
    else ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
)

# MiniMax como proveedor de TEXTO del robot (ademas de STT). Antes el robot
# solo hablaba con Groq: sin clave de Groq no respondia nada. Los dos
# proveedores exponen una API compatible con OpenAI, asi que el cuerpo de
# la peticion es el mismo y solo cambia la URL y el modelo.
#
# M2.5-highspeed y no M3.1-Flash: medido hoy, con la personalidad que pide
# traducir el quechua, M2.5-highspeed responde en 1,3-2,4 s y M3.1-Flash
# llega a 13,5 s en una frase en quechua. Para un nino esperando la voz
# del robot, la latencia es la diferencia entre jugar y rendirse.
MODELOS_MINIMAX = (os.environ.get("MINIMAX_MODELO", "MiniMax-M2.5-highspeed"),)

# Ollama: proveedor LOCAL (R4). Es el unico que funciona sin internet y
# sin clave, asi que es el ultimo recurso de la cadena: si hay Groq o
# MiniMax, mandan ellos (siguen siendo mas fiables en quechua).
#
# El modelo por defecto es el que esta INSTALADO en esta maquina
# (`ollama list` -> qwen2.5:3b, 1.9 GB). El 7b no cabe: 4.68 GB de pesos
# contra 4.09 GB de VRAM, y se offloadea a RAM con swap.
MODELOS_OLLAMA = (os.environ.get("OLLAMA_MODELO", "qwen2.5:3b"),)

# Host de Ollama. El servicio corre en local, sin token.
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")

# El ejecutable de Ollama. En esta maquina NO esta en el PATH: se instala
# en `~/opt/ollama` (sin sudo) y su binario queda en `~/opt/ollama/bin`.
# La unit de systemd que lo levanta ya usa esa ruta.
RUTA_OLLAMA = os.path.expanduser(
    os.environ.get("OLLAMA_BIN", "~/opt/ollama/bin/ollama")
)

# Cuanto se espera a que el servicio responda al levantarlo. El arranque
# en frio es rapido: lo lento es cargar el MODELO, y eso pasa en la
# primera pregunta, no aqui.
#
# MEDIDO: si el driver de la GPU NO esta disponible, Ollama se queda
# colgado en "discovering available GPUs" y el socket escucha pero no
# contesta. Por eso la espera es generosa: si no responde, se avisa y se
# sigue con MiniMax o Groq, pero no se espera indefinidamente.
ESPERA_OLLAMA_S = int(os.environ.get("YACHAYBOT_ESPERA_OLLAMA", "60"))

# Las librerias de CUDA que trae el propio paquete de Ollama. Sin esto el
# servicio arranca pero no encuentra la GPU. Es lo mismo que pone la unit
# de systemd (`~/.config/systemd/user/ollama.service`).
LIBRERIAS_OLLAMA = os.path.expanduser(
    os.environ.get("OLLAMA_LIB", "~/opt/ollama/lib/ollama/cuda_v12")
)


def ollama_disponible() -> bool:
    """Indica si el servicio local de Ollama responde.

    Es una comprobacion de vida, no de version: se pregunta al endpoint de
    tags con un timeout corto. Si el servicio no esta, el robot sigue
    hablando con Groq o MiniMax (que son los que tienen clave), asi que
    este fallo NO debe tumbar nada: solo cambia la cadena de proveedores.
    """
    try:
        respuesta = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=2)
    except requests.RequestException:
        return False
    return respuesta.ok


def asegurar_ollama() -> bool:
    """Levanta el servicio local de Ollama si no esta respondiendo.

    POR QUE NO ES systemd
    ---------------------
    MEDIDO: la unit `~/.config/systemd/user/ollama.service` existe pero
    esta `disabled`, asi que al reiniciar la laptop el servicio NO
    arranca solo y el robot se queda sin cerebro (cae a MiniMax y gasta
    cuota sin que nadie lo note).

    Con esta funcion el servicio existe SOLO mientras el servidor existe:
    no hay que recordar ningun `systemctl enable`, y no queda nada
    consumingiendo RAM cuando no se esta trabajando en el proyecto.

    MEDIDO: el servicio vacio pesa **15,6 MB** de RAM (los 1,9 GB del
    modelo se cargan al usarlo, no antes). Es irrelevante.

    Que no tumbe al servidor: si Ollama no se puede levantar, se avisa y
    se sigue con MiniMax o Groq. Un fallo aqui NO puede impedir que el
    robot hable.
    """
    if ollama_disponible():
        return True

    if os.environ.get("YACHAYBOT_NO_LEVANTAR_OLLAMA", "") == "1":
        registrar_log("[ollama] No se levanta (YACHAYBOT_NO_LEVANTAR_OLLAMA=1).")
        return False

    if not os.path.exists(RUTA_OLLAMA):
        registrar_log(
            f"[ollama] No esta instalado en {RUTA_OLLAMA}: "
            "se usa MiniMax o Groq."
        )
        return False

    registrar_log("[ollama] El servicio no responde; se levanta.")
    try:
        # El entorno del proceso: las librerias de CUDA las trae el propio
        # paquete de Ollama. Sin `LD_LIBRARY_PATH` el servicio arranca pero
        # no encuentra la GPU (y se queda colgado buscando GPUs).
        entorno = dict(os.environ)
        if os.path.isdir(LIBRERIAS_OLLAMA):
            entorno["LD_LIBRARY_PATH"] = LIBRERIAS_OLLAMA + os.pathsep + (
                entorno.get("LD_LIBRARY_PATH", "")
            )

        # `start_new_session=True` lo independiza de la terminal: si el
        # servidor se cierra, el servicio sigue (y viceversa: si el
        # servidor muere, el servicio no se lleva por delante).
        proceso = subprocess.Popen(
            [RUTA_OLLAMA, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=entorno,
        )
    except OSError as error:
        registrar_log(f"[ollama] No se pudo levantar: {error}")
        return False

    limite = time.time() + ESPERA_OLLAMA_S
    while time.time() < limite:
        time.sleep(1)
        if ollama_disponible():
            registrar_log(f"[ollama] Servicio listo (pid {proceso.pid}).")
            return True

    registrar_log(
        f"[ollama] No respondio en {ESPERA_OLLAMA_S} s: se usa MiniMax o Groq."
    )
    return False


def ollama_disponible() -> bool:
    """Indica si el servicio local de Ollama responde.

    Es una comprobacion de vida, no de version: se pregunta al endpoint de
    tags con un timeout corto. Si el servicio no esta, el robot sigue
    hablando con Groq o MiniMax (que son los que tienen clave), asi que
    este fallo NO debe tumbar nada: solo cambia la cadena de proveedores.
    """
    try:
        respuesta = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=2)
    except requests.RequestException:
        return False
    return respuesta.ok


MODELOS_POR_PROVEEDOR = {
    "groq": MODELOS_LLM,
    "minimax": MODELOS_MINIMAX,
}


def modelo_texto_disponible(claves: dict) -> str:
    """Dice con que proveedor puede hablar el robot.

    El sistema es LOCAL por defecto (decision de Giordan, 2026-12-07): si
    Ollama esta levantado, habla Ollama, aunque haya claves de Groq o
    MiniMax en el entorno o en `clave.txt`. Tener clave ya no implica
    usarla.

    Por que: el 12-06 el robot se quedo mudo porque habia clave de MiniMax
    y el default mandaba la pregunta a MiniMax, que devolvia 402 Payment
    Required. La nube es una OPCION explicita
    (`YACHAYBOT_TEXTO_PROVIDER=minimax`), no un default.

    Si Ollama no responde se devuelve None y quien llama da el error
    `modelo_no_disponible`: NO se cae a la nube en silencio, porque eso es
    lo que dejo al robot mudo sin que nadie lo notara.

    `claves` se recibe como parametro (no se lee del entorno) para que la
    decision sea testeable sin tocar las variables del proceso. La clave
    `ollama` no es una clave: vale `True` cuando el servicio local esta
    levantado.
    """
    if claves.get("ollama"):
        return "ollama"
    return None


def _base_y_modelos(proveedor: str):
    """Devuelve (url_base, modelos, cabeceras) del proveedor de texto."""
    if proveedor == "minimax":
        return (
            f"{MINIMAX_BASE}/v1",
            MODELOS_MINIMAX,
            {"Authorization": f"Bearer {MINIMAX_API_KEY}",
             "Content-Type": "application/json"},
        )
    if proveedor == "ollama":
        return (
            OLLAMA_HOST,
            MODELOS_OLLAMA,
            {"Content-Type": "application/json"},
        )
    return (
        GROQ_BASE,
        MODELOS_LLM,
        {"Authorization": f"Bearer {GROQ_API_KEY}",
         "Content-Type": "application/json"},
    )

IDIOMA_STT = "es"
SAMPLE_RATE_ENTRADA = 16000
SAMPLE_RATE_SALIDA = 8000  # Debe coincidir con SPK_SAMPLE_RATE del ESP32.
PUERTO = 8000

NOMBRE_VOZ = "es_MX-ald-medium"
VELOCIDAD_VOZ = 0.95

# La voz quechua es la MISMA voz de español con el motor de fonemas de
# espeak-ng cambiado a `qu`. Piper usa espeak como frontend (asi lo dice
# el "phoneme_type": "espeak" de su .onnx.json), y espeak-ng SI tiene
# quechua: `espeak-ng --voices` -> "qu  --/M  Quechua  qu".
#
# MEDIDO: con voz `es-419` el IPA es "ajjitʃˈaɪta rˈini sumˈakta" y con
# voz `qu` es "aʎitʃˈajta rˈini sumˈaqta": cambian la j/ʎ y la q final, y
# el audio es distinto (sha y numero de frames diferentes).
#
# La config se copia de la voz de espanol y se le cambia una sola linea.
# Se genera sola si no existe.
NOMBRE_VOZ_QUECHUA = "es_MX-ald-medium-qu"

# Si se define YACHAYBOT_TOKEN en Windows, se puede exigir el mismo valor en
# las peticiones. Se deja vacio por compatibilidad con el firmware entregado.
SERVER_TOKEN = os.environ.get("YACHAYBOT_TOKEN", "").strip()

BASE_VOCES = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
RUTAS_VOCES = {
    "es_MX-claude-high": "es/es_MX/claude/high/es_MX-claude-high",
    "es_MX-ald-medium": "es/es_MX/ald/medium/es_MX-ald-medium",
    "es_ES-davefx-medium": "es/es_ES/davefx/medium/es_ES-davefx-medium",
    "es_ES-sharvard-medium": "es/es_ES/sharvard/medium/es_ES-sharvard-medium",
    "es_AR-daniela-high": "es/es_AR/daniela/high/es_AR-daniela-high",
}

DICCIONARIO_PRONUNCIACION = {
    "Yachaybot": "Yachaibot",
    "YACHAYBOT": "Yachaibot",
}

CARPETA_DATOS = os.environ.get(
    "YACHAYBOT_DATA_DIR", os.path.join(BASE_DIR, "datos")
)
os.makedirs(CARPETA_DATOS, exist_ok=True)

# ----------------------------- Log del servidor -----------------------------
#
# El log NUNCA puede tumbar una ruta del robot.
#
# Lo que pasó en la demo del 30-11-2026: el stdout del proceso apuntaba a un
# pipe SIN lector (lo dejo una sesion anterior al arrancar el servidor). Cada
# `print()` de `/wake` lanzaba `BrokenPipeError`, la ruta devolvia 500 y el
# firmware, que solo mira el codigo HTTP, lo traducía como "frase ignorada".
# El log del monitor MENTIA sobre el motivo real.
#
# Por eso el servidor escribe en SU PROPIO archivo y, si algo falla al
# escribir, se traga el error: perder el log puede doler, pero tumbar la
# deteccion del nombre deja al robot mudo.
RUTA_LOG = os.environ.get(
    "YACHAYBOT_LOG_FILE", os.path.join(CARPETA_DATOS, "servidor.log")
)
SALIDA_LOG = None
try:
    SALIDA_LOG = open(RUTA_LOG, "a", encoding="utf-8", buffering=1)
except OSError:
    # Sin archivo, se cae al stdout del proceso: puede estar roto, y por eso
    # `registrar_log` nunca deja escapar el error.
    SALIDA_LOG = None


def registrar_log(mensaje, *args):
    """Escribe una linea de log sin poder tumbar la ruta que la escribio.

    Sustituye a `print` en las rutas del robot (`/wake` y `/talk`). La
    diferencia: si la salida esta rota, el mensaje se pierde y la ruta
    sigue respondiendo.
    """
    texto = mensaje % args if args else str(mensaje)
    try:
        if SALIDA_LOG is not None:
            SALIDA_LOG.write(texto + "\n")
            return
        print(texto)
    except Exception:
        # Un log roto no es un fallo del robot: se ignora y se sigue.
        pass


def _cerrar_log():
    """Cierra el archivo de log (lo usa el apagado ordenado)."""
    if SALIDA_LOG is not None:
        try:
            SALIDA_LOG.close()
        except Exception:
            pass

# PostgreSQL es el almacen unico: la URL la resuelve `almacen/`.
# SQLite solo queda como historico y respaldo, y ya no se escribe.
GUARDAR_AUDIO = os.environ.get("YACHAYBOT_GUARDAR_AUDIO", "0").strip() == "1"
CARPETA_AUDIO = os.path.join(CARPETA_DATOS, "audio")
if GUARDAR_AUDIO:
    os.makedirs(CARPETA_AUDIO, exist_ok=True)

PERSONALIDAD = (
    "Eres YACHAYBOT, un robot educativo para ninos y ninas de escuelas rurales "
    "de Huancavelica, Peru. Responde siempre en espanol sencillo, respetuoso y "
    "amable. Usa como maximo dos oraciones y 35 palabras. No uses listas, emojis, "
    "asteriscos ni parentesis porque tu texto se convertira en voz. Escribe TODO en "
    "espanol: no escribas ni una palabra en ingles, que tu texto se convertira en "
    "voz y se oira raro. Si la pregunta es educativa, explicala con ejemplos del "
    "campo, la chacra, los animales o la sierra peruana cuando sea apropiado. No "
    "inventes datos actuales. Si una pregunta llega incompleta o no tiene sentido, "
    "pide que la repitan en una sola oracion corta. Nunca menciones modelos, "
    "empresas ni que eres una IA. "
    "Si la pregunta llega en quechua, responde en quechua: usa palabras quechuas "
    "de la vida del campo y de la escuela (ruray, wata, papata, allpa, yaku, "
    "suti, rimay, qillqa) y mantén la respuesta en una o dos frases cortas. "
    "No escribas la pregunta en español ni la traduzcas: responde directo en "
    "quechua."

)

HISTORIAL = []
MAX_TURNOS = 6
HISTORIAL_LOCK = threading.Lock()

# Cuando el usuario dice "Yachaybot, que hora es", /wake ya obtuvo una
# transcripcion correcta. El ESP32 vuelve a enviar exactamente el mismo PCM a
# /talk; esta cache evita transcribirlo por segunda vez y obtener otro texto.
WAKE_CACHE = {}
WAKE_CACHE_LOCK = threading.Lock()
WAKE_CACHE_TTL_S = 120

app = crear_panel(leer_clave_del_proveedor)


# ----------------------------- Texto y wake word -----------------------------


def clave_audio(pcm):
    return hashlib.sha256(pcm).hexdigest()


def guardar_pregunta_wake(pcm, pregunta):
    ahora = time.monotonic()
    with WAKE_CACHE_LOCK:
        vencidas = [
            clave for clave, (marca, _) in WAKE_CACHE.items()
            if ahora - marca > WAKE_CACHE_TTL_S
        ]
        for clave in vencidas:
            WAKE_CACHE.pop(clave, None)
        WAKE_CACHE[clave_audio(pcm)] = (ahora, pregunta)


def recuperar_pregunta_wake(pcm):
    with WAKE_CACHE_LOCK:
        elemento = WAKE_CACHE.pop(clave_audio(pcm), None)
    if not elemento:
        return ""
    marca, pregunta = elemento
    return pregunta if time.monotonic() - marca <= WAKE_CACHE_TTL_S else ""




# ----------------------------- Audio -----------------------------


def pcm_a_wav(pcm_bytes, rate=SAMPLE_RATE_ENTRADA):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm_bytes)
    return buffer.getvalue()


def remuestrear(pcm_bytes, rate_origen, rate_destino=SAMPLE_RATE_SALIDA):
    if rate_origen == rate_destino:
        return pcm_bytes
    datos = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    if len(datos) == 0:
        return b""

    if rate_destino < rate_origen and len(datos) > 8:
        factor = rate_origen / float(rate_destino)
        n = max(3, int(2 * factor) | 1)
        ventana = np.hanning(n)
        ventana /= ventana.sum()
        datos = np.convolve(datos, ventana, mode="same")

    n_destino = max(1, int(len(datos) * rate_destino / rate_origen))
    x_viejo = np.linspace(0.0, 1.0, num=len(datos), endpoint=False)
    x_nuevo = np.linspace(0.0, 1.0, num=n_destino, endpoint=False)
    salida = np.interp(x_nuevo, x_viejo, datos)
    return np.clip(salida, -32768, 32767).astype(np.int16).tobytes()


# ----------------------------- Groq -----------------------------


def transcribir_minimax(pcm_bytes, modo_wake=False):
    """Transcribe con el ASR de MiniMax (POST /v1/speech_to_text).

    Acepta WAV, MP3 y otros contenedores con cabecera; el PCM crudo no
    sirve, por eso se envuelve el audio en un WAV antes de enviarlo.

    NO se manda `language`: verificado hoy que el ASR de MiniMax acepta
    `es`, `qu` y `auto` y transcribe igual, asi que forzar el espanol solo
    servia para quitarle la oportunidad de detectar el quechua. La
    deteccion la hace el modelo y despues `detectar_idioma` la confirma en
    el texto.
    """
    if not MINIMAX_API_KEY:
        raise RuntimeError(
            "Falta la clave de MiniMax para transcribir (MINIMAX_API_KEY)."
        )

    wav = pcm_a_wav(pcm_bytes)
    datos = {
        "model": MODELO_STT_MINIMAX,
        "response_format": "json",
    }

    respuesta = GROQ_SESSION.post(
        f"{MINIMAX_BASE}/v1/speech_to_text",
        headers={"Authorization": f"Bearer {MINIMAX_API_KEY}"},
        files={"file": ("audio.wav", wav, "audio/wav")},
        data=datos,
        timeout=60,
    )
    respuesta.raise_for_status()
    return (respuesta.json().get("text") or "").strip()


def transcribir_groq(pcm_bytes, modo_wake=False):
    """Transcribe con Groq (Whisper `whisper-large-v3-turbo`)."""
    wav = pcm_a_wav(pcm_bytes)
    datos = {
        "model": MODELO_STT,
        "language": IDIOMA_STT,
        "temperature": "0",
    }
    if modo_wake:
        datos["prompt"] = "El nombre del robot es Yachaybot."

    respuesta = GROQ_SESSION.post(
        f"{GROQ_BASE}/audio/transcriptions",
        headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
        files={"file": ("audio.wav", wav, "audio/wav")},
        data=datos,
        timeout=60,
    )
    respuesta.raise_for_status()
    return respuesta.json().get("text", "").strip()


def transcribir(pcm_bytes, modo_wake=False):
    """Transcribe el audio del robot con el motor configurado.

    Motores: "minimax" (asr-1.0), "groq" (Whisper) y "local"
    (faster-whisper en esta maquina, sin internet).
    """
    if MOTOR_STT == "minimax":
        return transcribir_minimax(pcm_bytes, modo_wake)
    if MOTOR_STT == "local":
        return transcribir_pregunta_local(pcm_bytes, modo_wake)
    return transcribir_groq(pcm_bytes, modo_wake)


def transcribir_local(pcm_bytes):
    """Transcribe en LOCAL con faster-whisper (para RECONOCER el nombre).

    El ASR remoto de MiniMax NO transcribe "Yachaybot": la frase sale como
    "Ya, che vot" (medido 8/8 con el audio real del robot) e ignora el
    parametro `prompt`. El Whisper local si usa el prompt y escribe el
    nombre bien (medido 5/5 al volumen real del robot).

    Por eso el wake word se resuelve en local y la pregunta en remoto: el
    remoto transcribe las preguntas mucho mejor, pero no oye el nombre.

    Aqui el prompt puede aparecer en el texto (Whisper lo repite). Da igual:
    lo que decide es el filtro del wake word, que busca el nombre dentro.

    Si faster-whisper no esta instalado, se avisa y se devuelve texto
    vacio: quien decide es `/wake`, que cae al motor remoto.
    """
    from voz import asr_local

    if not asr_local.disponible():
        registrar_log("[wake] Sin faster-whisper: el nombre se busca en el STT remoto.")
        return ""

    try:
        return asr_local.detectar_nombre(pcm_bytes, SAMPLE_RATE_ENTRADA)
    except Exception as error:
        registrar_log(f"[wake] El STT local fallo ({error}); se usa el remoto.")
        return ""


def transcribir_pregunta_local(pcm_bytes, modo_wake=False):
    """Transcribe la PREGUNTA en local, sin internet.

    Es la pieza que hace que el robot funcione sin conexion: con
    `YACHAYBOT_STT_PROVIDER=local` la pregunta se transcribe con
    faster-whisper en esta maquina.

    Para la pregunta NO se usa el prompt del nombre: Whisper lo repite
    como si el nino lo hubiera dicho ("El nombre del robot es Yachaybot"
    en 5 de 6 preguntas medidas) y eso se guardaria como la pregunta.
    Por eso `voz.asr_local` tiene dos funciones: `detectar_nombre` (con
    prompt, para despertar) y `transcribir` (sin prompt, para la pregunta).

    Limitacion medida: en quechua el Whisper local NO transcribe bien
    (Whisper no tiene quechua entre sus 100 idiomas: el audio quechua sale
    como "Cui que, en menor factad en CUNY"). En espanol funciona. Por eso
    el wake word es local SIEMPRE, pero la pregunta solo se pone en local
    cuando se acepta ese nivel de error.
    """
    from voz import asr_local

    if not asr_local.disponible():
        raise RuntimeError(
            "El motor STT local necesita faster-whisper, que no esta instalado."
        )

    if modo_wake:
        return asr_local.detectar_nombre(pcm_bytes, SAMPLE_RATE_ENTRADA)
    return asr_local.transcribir(pcm_bytes, SAMPLE_RATE_ENTRADA)


def transcribir_wake(pcm_bytes):
    """Transcribe para el wake word: local primero, remoto de respaldo.

    Es lo unico que decide si el robot despierta, asi que se prueban los
    dos motores: el local (que oye el nombre) y el remoto (que transcribe
    las preguntas mejor y tambien sirve para el nombre cuando el ASR
    remoto lo reconoce).

    El texto que se devuelve es el del motor que SI reconocio el nombre.
    """
    try:
        texto_local = transcribir_local(pcm_bytes)
    except Exception as error:
        registrar_log(f"[wake] El STT local fallo ({error}); se usa el remoto.")
        texto_local = ""
    if texto_local and contiene_wake_word(texto_local):
        return texto_local

    texto_remoto = transcribir(pcm_bytes, modo_wake=True)
    if not texto_remoto:
        return texto_local or ""
    if texto_local and contiene_wake_word(texto_remoto):
        return texto_remoto
    return texto_local or texto_remoto


def _texto_de_respuesta(contenido, razonamiento=None) -> str:
    """Saca el texto util de la respuesta de un modelo.

    Hay dos formas segun el proveedor:
    - MiniMax-M3 razonamiento dentro de `content`, entre `<think>` y `</think>`,
      y la respuesta despues.
    - MiniMax-M3.1-Flash trae `content` y `reasoning_content` separados, y
      `content` puede faltar si el modelo se queda sin tokens.

    Sin esto, la respuesta salia vacia y el robot se quedaba mudo.

    El cierre del razonamiento NO siempre es `</think>`: MiniMax a veces
    responde `</mm:think>` (con un caracter de ancho cero). Si no se
    reconoce, el razonamiento en ingles llega al altavoz y el nino oye
    "Let's answer...". Por eso se corta en CUALQUIER cierre de razonamiento.
    """
    texto = (contenido or "").strip()
    if not texto and razonamiento:
        texto = (razonamiento or "").strip()
    # Cualquier cierre de razonamiento: </think>, </mm:think>, etc.
    partes = re.split(r"</[^<>]*think>", texto, flags=re.IGNORECASE)
    texto = partes[-1].strip()
    if not texto and len(partes) > 1:
        texto = partes[0].strip()
    lineas = [linea.strip() for linea in texto.splitlines() if linea.strip()]
    return lineas[-1] if lineas else texto


def _preparar_llamada(proveedor: str, modelo: str, mensajes):
    """Arma (url, cabeceras, cuerpo, timeout) de la peticion al modelo.

    Cada proveedor tiene su endpoint y su forma de leer la respuesta, pero
    el cuerpo de la peticion es casi el mismo. Aqui se decide UNA vez por
    proveedor y el resto del codigo no vuelve a preguntar.

    Ollama usa el endpoint NATIVO `/api/chat` y no el shim
    `/v1/chat/completions`. MEDIDO: el shim ignora el bloque `options`
    (con `num_predict: 5` genero 319 tokens), y las mitigaciones de la
    repeticion dependen de `options`. El nativo las honra, y ademas
    acepta `tool_call_id` en el mensaje de la herramienta (el shim tambien,
    pero a cambio de perder `options`).
    """
    base, _, cabeceras = _base_y_modelos(proveedor)

    cuerpo = {
        "model": modelo,
        "messages": mensajes,
        "temperature": 0.35,
    }
    if proveedor == "ollama":
        cuerpo.update(
            stream=False,
            options={
                # num_ctx 8192: con el contexto corto (4096) el 3b entra
                # en bucle. MEDIDO: con estas opciones no repitio ninguna
                # frase en 4 muestras; sin ellas repetia literal.
                "num_ctx": int(os.environ.get("OLLAMA_NUM_CTX", "8192")),
                "repeat_penalty": float(os.environ.get("OLLAMA_REPEAT_PENALTY", "1.1")),
                "top_p": 0.9,
                "num_predict": 400,
            },
            # La carga del modelo en VRAM cuesta ~70 s: sin esto, cada
            # pregunta del nino paga la recarga.
            #
            # keep_alive "-1s" = el modelo se queda cargado PARA SIEMPRE
            # mientras el servicio viva. Antes era "5m": tras 5 minutos
            # sin preguntas los 1,9 GB se devolvian a la RAM y la
            # siguiente pregunta pagaba los ~70 s otra vez. MEDIDO: con
            # "5m" la primera respuesta tras un rato tarda 8,4 s (en CPU,
            # sin GPU) y con "-1s" es de inmediato.
            #
            # OJO: la unidad importa. MEDIDO: con `keep_alive: "-1"` Ollama
            # responde 400 `{"error":"time: missing unit in duration
            # \"-1\""}`. La ruta `/api/chat` exige una duracion con
            # unidad ("-1s", "30m", "2h").
            keep_alive=os.environ.get("OLLAMA_KEEP_ALIVE", "-1s"),
        )
    elif proveedor == "groq":
        cuerpo["max_completion_tokens"] = 256
        cuerpo["reasoning_effort"] = "low"
        cuerpo["include_reasoning"] = False
    else:
        # MiniMax razonamiento dentro de `content`: con un tope bajo la
        # respuesta llega vacia. 2048 deja margen de sobra.
        cuerpo["max_completion_tokens"] = 2048
    return f"{base}/chat/completions" if proveedor != "ollama" else f"{base}/api/chat", cabeceras, cuerpo, 120


def _texto_de_json(proveedor: str, datos: dict) -> str:
    """Saca el texto de la respuesta segun donde lo pone cada endpoint.

    OpenAI (Groq, MiniMax): `choices[0].message.content`.
    Ollama nativo: `message.content`.

    Si no hay `content` pero si `reasoning_content` (MiniMax M3.1-Flash),
    se devuelve ese: es el unico texto que hay.
    """
    if proveedor == "ollama":
        mensaje = datos.get("message") or {}
    else:
        elecciones = datos.get("choices") or []
        if not elecciones:
            return ""
        mensaje = elecciones[0].get("message") or {}
    return mensaje.get("content") or mensaje.get("reasoning_content") or ""


def pensar(texto_usuario):
    with HISTORIAL_LOCK:
        memoria = list(HISTORIAL[-(MAX_TURNOS * 2):])

    # El entorno puede forzar el proveedor. Por defecto manda el que tenga
    # clave: Groq > MiniMax > Ollama (local, sin clave ni internet).
    forzado = os.environ.get("YACHAYBOT_TEXTO_PROVIDER", "").strip().lower()
    if forzado:
        proveedor = forzado
    else:
        proveedor = modelo_texto_disponible({
            "groq": GROQ_API_KEY,
            "minimax": MINIMAX_API_KEY,
            "ollama": ollama_disponible(),
        })
    if proveedor is None:
        raise RuntimeError(
            "No hay ningun proveedor de texto disponible: ni clave de Groq "
            "ni de MiniMax, ni Ollama local levantado."
        )


    base, modelos, cabeceras = _base_y_modelos(proveedor)

    mensajes = [{"role": "system", "content": PERSONALIDAD}]
    mensajes.extend(memoria)
    mensajes.append({"role": "user", "content": texto_usuario})

    respuesta_http = None
    texto_respuesta = ""
    for modelo in modelos:
        url, cabeceras, cuerpo, timeout = _preparar_llamada(
            proveedor, modelo, mensajes
        )

        candidato = GROQ_SESSION.post(
            url,
            headers=cabeceras,
            json=cuerpo,
            timeout=timeout,
        )
        if candidato.ok:
            respuesta_http = candidato
            mensaje = _texto_de_json(proveedor, candidato.json())
            texto_respuesta = _texto_de_respuesta(mensaje)

            if texto_respuesta:
                registrar_log(f"[modelo] {proveedor}/{modelo}")
                break
            registrar_log(
                f"[modelo] {proveedor}/{modelo} devolvio texto vacio; probando respaldo..."
            )
            continue

        detalle = candidato.text.lower()
        if "model_not_found" in detalle or "does not exist" in detalle:
            registrar_log(
                f"[modelo] {proveedor}/{modelo} no disponible; probando respaldo..."
            )
            respuesta_http = candidato
            continue

        candidato.raise_for_status()

    if respuesta_http is None or not respuesta_http.ok:
        if respuesta_http is not None:
            respuesta_http.raise_for_status()
        raise RuntimeError(f"No hay un modelo de texto disponible en {proveedor}")

    if not texto_respuesta:
        texto_respuesta = "No pude formar una respuesta. Por favor, pregunta nuevamente."

    with HISTORIAL_LOCK:
        HISTORIAL.append({"role": "user", "content": texto_usuario})
        HISTORIAL.append({"role": "assistant", "content": texto_respuesta})
        del HISTORIAL[:max(0, len(HISTORIAL) - MAX_TURNOS * 2)]

    return texto_respuesta


def responder(texto):
    respuesta = responder_localmente(texto)
    if respuesta:
        return respuesta, "local"

    respuesta = buscar_respuesta_quechua_validada(texto)
    if respuesta:
        return respuesta, "quechua_validado"

    if detectar_idioma(texto) == "Quechua":
        return pensar(texto), "quechua"

    return pensar(texto), "llm"


# ----------------------------- Piper TTS -----------------------------


def asegurar_voz(nombre):
    carpeta = os.path.join(BASE_DIR, "voces")
    os.makedirs(carpeta, exist_ok=True)
    modelo = os.path.join(carpeta, nombre + ".onnx")
    if os.path.exists(modelo) and os.path.getsize(modelo) > 1000:
        return modelo
    if os.environ.get("YACHAYBOT_NO_DESCARGAR_VOZ", "0") == "1":
        return modelo

    ruta_remota = RUTAS_VOCES.get(nombre)
    if not ruta_remota:
        return modelo

    registrar_log(f"Falta la voz {nombre}. Descargando una sola vez...")
    for extension in (".onnx", ".onnx.json"):
        destino = os.path.join(carpeta, nombre + extension)
        if os.path.exists(destino) and os.path.getsize(destino) > 1000:
            continue
        descarga = requests.get(
            f"{BASE_VOCES}/{ruta_remota}{extension}", stream=True, timeout=600
        )
        descarga.raise_for_status()
        with open(destino, "wb") as archivo:
            for bloque in descarga.iter_content(1 << 16):
                archivo.write(bloque)
    return modelo


VOZ_PIPER = asegurar_voz(NOMBRE_VOZ)
VOZ_CARGADA = None
# La voz de quechua tiene su propio `.onnx.json` (con `espeak.voice` = `qu`),
# asi que se guarda aparte. Esta global DEBE existir antes de que
# `cargar_voz_en_memoria(quechua=True)` la lea: sin ella la primera sintesis
# en quechua lanza `NameError`, y el `except` de `sintetizar()` lo atrapaba
# poniendo `PIPER_LIB_OK = False` para siempre (toda la sesion en modo lento,
# incluido espanol). Medido en `datos/servidor.log` del 12-06.
VOZ_CARGADA_QUECHUA = None
PIPER_LIB_OK = True


def corregir_pronunciacion(texto):
    for original, pronunciacion in DICCIONARIO_PRONUNCIACION.items():
        texto = texto.replace(original, pronunciacion)
    return texto


def asegurar_voz_quechua():
    """Prepara la voz quechua: copia la de espanol y cambia el motor a `qu`.

    Es la misma voz `es_MX-ald` con el motor de fonemas de espeak-ng en
    quechua. Se generan DOS archivos en `voces/`:
    - `es_MX-ald-medium-qu.onnx`      (copia binaria de la de espanol)
    - `es_MX-ald-medium-qu.onnx.json` (la config con `espeak.voice` = "qu")

    No hace falta descargar nada: el `.onnx` es el mismo. Lo que cambia es
    una linea del `.json`.

    MEDIDO: el espeak que trae Piper en su paquete (`piper/espeak-ng-data`)
    tiene `qu_dict`, asi que no hace falta el espeak del sistema.
    """
    import json

    carpeta = os.path.join(BASE_DIR, "voces")
    os.makedirs(carpeta, exist_ok=True)
    modelo = os.path.join(carpeta, NOMBRE_VOZ_QUECHUA + ".onnx")
    config = os.path.join(carpeta, NOMBRE_VOZ_QUECHUA + ".onnx.json")

    origen_modelo = os.path.join(carpeta, NOMBRE_VOZ + ".onnx")
    origen_config = os.path.join(carpeta, NOMBRE_VOZ + ".onnx.json")
    if not os.path.exists(origen_modelo) or not os.path.exists(origen_config):
        asegurar_voz(NOMBRE_VOZ)
    if not os.path.exists(origen_modelo) or not os.path.exists(origen_config):
        return modelo

    if not (os.path.exists(modelo) and os.path.getsize(modelo) > 1000):
        shutil.copyfile(origen_modelo, modelo)

    if not (os.path.exists(config) and os.path.getsize(config) > 100):
        with open(origen_config, encoding="utf-8") as archivo:
            datos = json.load(archivo)
        datos.setdefault("espeak", {})["voice"] = "qu"
        with open(config, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=2)
    return modelo

# Ahora que la funcion existe, se prepara la voz quechua (copia el `.onnx`
# de la de espanol y genera el `.json` con el motor `qu`).
VOZ_PIPER_QUECHUA = asegurar_voz_quechua()


# Las 10 preguntas quechua de la demo (2do grado de primaria) y sus
# respuestas revisadas.
#
# Por que el reconocimiento es POR AUDIO y no por texto: Whisper no tiene
# quechua entre sus 100 idiomas, asi que su transcripcion llega manglada
# ("Kaypi papata mikhuykunan" -> "¡Que en pipa pata mi cunan!"). El
# reconocedor compara el audio que entra con referencias sintetizadas con
# la voz quechua, usando DTW sobre la envolvente de energia.
#
# MEDIDO: 10/10 con la misma voz y con ruido 30 %, recorte, volumen 5 %,
# habla 20 % mas lenta y silencio inicial. 7/10 con otro timbre.
from robot.frases_quechua import (  # noqa: E402
    PREGUNTAS_DEMO,
    RESPUESTAS_DEMO,
    ReconocedorQuechua,
)

RECONOCEDOR_QUECHUA = None


def cargar_voz_en_memoria(quechua=False):
    """Carga (una sola vez) la voz de Piper.

    Hay dos voces en memoria: la de espanol y la de quechua. Se guardan
    aparte porque la de quechua tiene su propio `.onnx.json`.
    """
    global VOZ_CARGADA
    global VOZ_CARGADA_QUECHUA

    if quechua:
        if VOZ_CARGADA_QUECHUA is None:
            from piper import PiperVoice

            VOZ_CARGADA_QUECHUA = PiperVoice.load(VOZ_PIPER_QUECHUA)
            try:
                VOZ_CARGADA_QUECHUA.config.length_scale = float(VELOCIDAD_VOZ)
            except Exception:
                pass
            registrar_log(f"Voz de Piper cargada en memoria: {NOMBRE_VOZ_QUECHUA}")
        return VOZ_CARGADA_QUECHUA

    if VOZ_CARGADA is None:
        from piper import PiperVoice

        VOZ_CARGADA = PiperVoice.load(VOZ_PIPER)
        try:
            VOZ_CARGADA.config.length_scale = float(VELOCIDAD_VOZ)
        except Exception:
            pass
        registrar_log(f"Voz de Piper cargada en memoria: {NOMBRE_VOZ}")
    return VOZ_CARGADA


def sintetizar_en_memoria(texto, quechua=False):
    voz = cargar_voz_en_memoria(quechua)

    try:
        trozos = []
        rate = None
        for fragmento in voz.synthesize(texto):
            if not hasattr(fragmento, "audio_int16_bytes"):
                raise TypeError("API antigua de Piper")
            trozos.append(fragmento.audio_int16_bytes)
            rate = fragmento.sample_rate
        if trozos:
            return b"".join(trozos), rate
    except TypeError:
        pass

    if hasattr(voz, "synthesize_stream_raw"):
        pcm = b"".join(voz.synthesize_stream_raw(texto))
        return pcm, voz.config.sample_rate

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        voz.synthesize(texto, wav)
    buffer.seek(0)
    with wave.open(buffer, "rb") as wav:
        return wav.readframes(wav.getnframes()), wav.getframerate()


def comando_piper(modelo, salida_wav):
    """El comando para sintetizar con el CLI de Piper.

    Se prefiere SIEMPRE el ejecutable del venv (o `sys.executable -m
    piper`), que es el que esta instalado junto al proyecto y con el que
    se instalo la voz.

    MEDIDO: `shutil.which("piper")` en esta maquina devuelve
    `/usr/bin/piper`, que es OTRO CLI (el de piper-tts del sistema): no
    acepta la opcion `-m` y falla con "Unknown option -m". Como el
    proceso devuelve codigo de error, `sintetizar_lento()` lanzaba
    RuntimeError y la voz del robot se caia.
    """
    piper_venv = os.path.join(BASE_DIR, ".venv", "bin", "piper")
    if os.path.exists(piper_venv):
        return [piper_venv, "-m", modelo, "-f", salida_wav]
    return [sys.executable, "-m", "piper", "-m", modelo, "-f", salida_wav]


def sintetizar_lento(texto, quechua=False):
    temporal = os.path.join(
        tempfile.gettempdir(), f"yachaybot_{int(time.time() * 1000)}.wav"
    )
    modelo = VOZ_PIPER_QUECHUA if quechua else VOZ_PIPER
    try:
        proceso = subprocess.run(
            comando_piper(modelo, temporal),
            input=texto.encode("utf-8"),
            capture_output=True,
            timeout=120,
        )
        if proceso.returncode != 0 or not os.path.exists(temporal):
            raise RuntimeError(proceso.stderr.decode("utf-8", "ignore")[:400])

        with wave.open(temporal, "rb") as wav:
            rate = wav.getframerate()
            canales = wav.getnchannels()
            pcm = wav.readframes(wav.getnframes())

        if canales == 2:
            pcm = np.frombuffer(pcm, dtype=np.int16)[::2].tobytes()
        return remuestrear(pcm, rate)
    finally:
        if os.path.exists(temporal):
            os.remove(temporal)


def sintetizar(texto, quechua=False):
    """Sintetiza la respuesta con Piper (local, sin internet).

    `quechua=True` usa la voz quechua (la misma voz de espanol con el
    motor de fonemas de espeak-ng en `qu`).
    """
    global PIPER_LIB_OK
    texto = (texto or "").strip()
    if not texto:
        texto = "No pude formar una respuesta. Por favor, pregunta nuevamente."
    texto = corregir_pronunciacion(texto)

    if quechua:
        global VOZ_PIPER_QUECHUA
        if not VOZ_PIPER_QUECHUA:
            VOZ_PIPER_QUECHUA = asegurar_voz_quechua()
        modelo = VOZ_PIPER_QUECHUA
    else:
        modelo = VOZ_PIPER

    if not os.path.exists(modelo):
        raise FileNotFoundError(f"No encuentro la voz de Piper: {modelo}")

    if PIPER_LIB_OK:
        try:
            pcm, rate = sintetizar_en_memoria(texto, quechua)
            return remuestrear(pcm, rate)
        except Exception as error:
            registrar_log(f"Piper en memoria fallo ({error}). Se usara el modo compatible.")
            PIPER_LIB_OK = False
    return sintetizar_lento(texto, quechua)


# ----------------------------- Datos de investigacion -----------------------------


def anonimizar_texto(texto):
    """Oculta datos personales evidentes antes de guardar la transcripcion."""
    texto = (texto or "").strip()
    texto = re.sub(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        "[correo omitido]",
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(r"\b\d{8}\b", "[numero omitido]", texto)
    texto = re.sub(r"(?<!\d)(?:\+?51[ -]?)?9\d{8}(?!\d)", "[telefono omitido]", texto)
    return texto[:1000]


def guardar_interaccion(
    pcm, transcripcion, respuesta, origen, tiempos, estado="Respondida", detalle_error=None
):
    """Registra la interaccion en PostgreSQL sin impedir que el robot responda.

    El guardado nunca debe impedir la respuesta del robot: si la base no
    esta disponible, se avisa por consola y el robot sigue hablando.
    """
    try:
        pregunta = anonimizar_texto(transcripcion)
        if not pregunta:
            pregunta = "(sin transcripcion)"
        respuesta_segura = anonimizar_texto(respuesta)
        nombre_wav = None

        if GUARDAR_AUDIO and pcm:
            marca = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            nombre_wav = f"{marca}_entrada.wav"
            with open(os.path.join(CARPETA_AUDIO, nombre_wav), "wb") as archivo:
                archivo.write(pcm_a_wav(pcm))

        registro = {
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "duracion_audio_s": round(len(pcm) / 2 / SAMPLE_RATE_ENTRADA, 2) if pcm else 0,
            "pregunta": pregunta,
            "pregunta_normalizada": normalizar_texto(pregunta),
            "respuesta": respuesta_segura,
            "origen_respuesta": origen,
            "tema": clasificar_tema(pregunta),
            "idioma": detectar_idioma(pregunta),
            "estado": estado,
            "ms_subida": tiempos.get("subida"),
            "ms_stt": tiempos.get("stt"),
            "ms_respuesta": tiempos.get("respuesta"),
            "ms_tts": tiempos.get("tts"),
            "ms_total": tiempos.get("total"),
            "audio_guardado": bool(nombre_wav),
            "archivo_audio": nombre_wav,
            "detalle_error": anonimizar_texto(detalle_error),
        }
        identificador = registrar_interaccion(registro)
        registrar_log(f"[datos] Interaccion registrada con ID {identificador}.")
        return identificador
    except Exception as error:
        registrar_log(f"[datos] No se pudo guardar la interaccion: {error}")
        return None


def peticion_autorizada():
    if not SERVER_TOKEN:
        return True
    return request.headers.get("X-Yachay-Token", "") == SERVER_TOKEN


# ----------------------------- Endpoints -----------------------------


@app.route("/wake", methods=["POST"])
def wake():
    if not peticion_autorizada():
        return Response("0", status=401, mimetype="text/plain")

    inicio = time.time()
    pcm = request.get_data()
    subida_ms = int((time.time() - inicio) * 1000)
    if len(pcm) < 4000:
        return Response("0", mimetype="text/plain")

    try:
        etapa = time.time()
        texto = transcribir_wake(pcm)
        stt_ms = int((time.time() - etapa) * 1000)
        detectado = contiene_wake_word(texto)
        pregunta_incluida = extraer_pregunta_con_wake(texto) if detectado else ""
        if pregunta_incluida:
            guardar_pregunta_wake(pcm, pregunta_incluida)
        estado = "PREGUNTA_INCLUIDA" if pregunta_incluida else (
            "ACTIVADO" if detectado else "ignorado"
        )
        registrar_log(f"[wake] '{texto}' -> {estado} | subida={subida_ms} ms, STT={stt_ms} ms")
        # 2 permite al ESP32 reutilizar el mismo audio en /talk, evitando que
        # el estudiante tenga que repetir la pregunta tras la latencia de STT.
        return Response(
            "2" if pregunta_incluida else ("1" if detectado else "0"),
            mimetype="text/plain",
        )
    except Exception as error:
        registrar_log(f"[wake] Error: {error}")
        return Response("0", mimetype="text/plain")


@app.route("/talk", methods=["POST"])
def talk():
    if not peticion_autorizada():
        return Response(b"", status=401, mimetype="application/octet-stream")

    inicio = time.time()
    pcm = request.get_data()
    subida_ms = int((time.time() - inicio) * 1000)
    registrar_log(f"[<-] Pregunta: {len(pcm)} bytes ({len(pcm)/2/SAMPLE_RATE_ENTRADA:.2f} s)")
    if len(pcm) < 4000:
        return Response(b"", mimetype="application/octet-stream")

    tiempos = {"subida": subida_ms}
    texto = ""
    proveedor_error = "servidor"
    try:
        # 1) La PREGUNTA en quechua se reconoce por AUDIO, no por texto.
        #    Whisper no tiene quechua, asi que su transcripcion llega
        #    manglada; el reconocedor compara el audio con las referencias
        #    de las frases conocidas (DTW sobre la envolvente de energia).
        frase_quechua = ""
        if RECONOCEDOR_QUECHUA is not None:
            etapa = time.time()
            frase_quechua, margen = RECONOCEDOR_QUECHUA.reconocer(
                np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
            )
            if frase_quechua:
                registrar_log(
                    f"[oreja/quechua] '{frase_quechua}' "
                    f"(por audio, margen {margen:.3f}, {int((time.time()-etapa)*1000)} ms)"
                )

        texto = recuperar_pregunta_wake(pcm)
        if texto:
            tiempos["stt"] = 0
            registrar_log(f"[oreja/cache] '{texto}' (transcripcion reutilizada)")
        else:
            etapa = time.time()
            # El STT no puede tumbar la ruta: si el motor local o el
            # remoto fallan, se sigue con la frase quechua reconocida (si
            # la hubo) o con una pregunta vacia.
            try:
                texto = transcribir(pcm)
            except Exception as error:
                texto = ""
                registrar_log(f"[oreja] El STT fallo: {error}")
            tiempos["stt"] = int((time.time() - etapa) * 1000)
            registrar_log(f"[oreja] '{texto}' ({tiempos['stt']} ms)")

        if not frase_quechua and (not texto or len(normalizar_texto(texto)) < 2):
            registrar_log("[silencio] No se encontro una pregunta valida.")
            tiempos["total"] = int((time.time() - inicio) * 1000)
            guardar_interaccion(
                pcm, texto, "", "sin_respuesta", tiempos, estado="No comprendida"
            )
            return Response(b"", mimetype="application/octet-stream")

        # 2) La RESPUESTA. Si la pregunta es una frase conocida de la
        #    demo, se usa la respuesta revisada (es segura y siempre es la
        #    misma, y NO necesita ningun modelo). Si no, contesta el modelo.
        etapa = time.time()
        if frase_quechua:
            texto_respuesta = RESPUESTAS_DEMO.get(frase_quechua, "")
            if texto_respuesta:
                origen = "quechua_demo"
            else:
                texto_respuesta = pensar(frase_quechua)
                origen = "llm"
        else:
            texto_respuesta, origen = responder(texto)
        tiempos["respuesta"] = int((time.time() - etapa) * 1000)
        registrar_log(f"[boca/{origen}] '{texto_respuesta}' ({tiempos['respuesta']} ms)")

        # 3) La VOZ. En quechua se usa la voz quechua (espeak `qu`).
        etapa = time.time()
        audio = sintetizar(texto_respuesta, quechua=bool(frase_quechua))
        tiempos["tts"] = int((time.time() - etapa) * 1000)
        tiempos["total"] = int((time.time() - inicio) * 1000)

        guardar_interaccion(pcm, frase_quechua or texto, texto_respuesta, origen, tiempos)
        registrar_log(
            f"[->] {len(audio)} bytes a {SAMPLE_RATE_SALIDA} Hz | "
            f"SUBIDA={tiempos['subida']} ms | STT={tiempos['stt']} ms | "
            f"TTS={tiempos['tts']} ms | TOTAL={tiempos['total']} ms"
        )
        return Response(audio, mimetype="application/octet-stream")
    except requests.HTTPError as error:
        detalle = error.response.text[:300] if error.response is not None else str(error)
        # El error dice QUE proveedor fallo: el mismo `except` cubre a
        # Groq y a MiniMax, asi que escribir siempre "Error de Groq"
        # señalaba al proveedor equivocado. Con la cuota de MiniMax
        # agotada (429 "Token Plan usage limit reached") el robot
        # enmudecía y el log senalaba a Groq.
        url_error = str(getattr(error.response, "url", "") or "").lower()
        if "groq" in url_error:
            proveedor_error = "Groq"
        elif "minimax" in url_error:
            proveedor_error = "MiniMax"
        else:
            # Si la URL no lo dice (un error de red sin URL), no se inventa:
            # se dice "remoto", que es lo que se sabe.
            proveedor_error = "remoto"
        registrar_log(f"[!] Error de {proveedor_error}: {detalle}")
        tiempos["total"] = int((time.time() - inicio) * 1000)
        guardar_interaccion(
            pcm, texto, "", f"error_{proveedor_error.lower()}", tiempos,
            estado="Error del servicio", detalle_error=detalle,
        )
        return Response(b"", mimetype="application/octet-stream")
    except Exception as error:
        registrar_log(f"[!] Error inesperado: {error}")
        tiempos["total"] = int((time.time() - inicio) * 1000)
        guardar_interaccion(
            pcm, texto, "", f"error_{proveedor_error}", tiempos,
            estado="Error del servidor", detalle_error=str(error),
        )
        return Response(b"", mimetype="application/octet-stream")


# El servidor aporta a /ping los datos de voz que solo el conoce.
# El proveedor del agente se resuelve una sola vez y se comparte: el ping
# informa lo que el agente va a usar de verdad, no lo que dice la variable
# de entorno.
PROVEEDOR_AGENTE = os.environ.get(
    "YACHAYBOT_AGENT_PROVIDER", ""
).strip().lower() or ModeloHTTP._proveedor_por_defecto()
app.config["PING_EXTRA"] = {
    "wake_word": "Yachaybot",
    "idioma": IDIOMA_STT,
    "modelos_llm": MODELOS_LLM,
    "proveedor_agente": PROVEEDOR_AGENTE,
    "stt": MOTOR_STT,
    "groq_key": bool(GROQ_API_KEY),
    "minimax_key": bool(MINIMAX_API_KEY),
    "voz": NOMBRE_VOZ,
    "voz_piper": os.path.exists(VOZ_PIPER),
    "analitica": True,
    "guardar_audio": GUARDAR_AUDIO,
    "hora_laptop": datetime.now().isoformat(timespec="seconds"),
}


if __name__ == "__main__":
    print("=" * 64)
    print("YACHAYBOT - servidor con wake word y analitica educativa")
    print("=" * 64)
    if not GROQ_API_KEY and not MINIMAX_API_KEY:
        print("[!] Falta GROQ_API_KEY o MINIMAX_API_KEY (o clave.txt).")
    print(f"Proveedor del agente: {PROVEEDOR_AGENTE} | STT: {MOTOR_STT}")
    # El servicio local de Ollama se levanta aqui: asi el robot tiene
    # cerebro sin internet en cuanto el servidor arranca, sin depender de
    # que alguien se acuerde de levantar Ollama a mano.
    if asegurar_ollama():
        print(f"Ollama local listo en {OLLAMA_HOST} (modelo: {MODELOS_OLLAMA[0]}).")
    else:
        print("[!] Ollama local no disponible: el robot usara MiniMax o Groq.")
    try:
        etapa_calentamiento = time.time()
        sintetizar("Yachaybot esta listo.")
        print(
            "Piper precargado en "
            f"{int((time.time() - etapa_calentamiento) * 1000)} ms."
        )
    except Exception as error:
        print(f"[!] No se pudo precargar Piper: {error}")
    # El reconocedor de quechua compara el AUDIO con referencias
    # sintetizadas. Se prepara al arrancar (tarda unos segundos: son 10
    # frases por sintetizar). Si falla, el robot sigue funcionando: solo
    # pierde el reconocimiento de las frases quechua de la demo.
    try:
        etapa_frases = time.time()
        RECONOCEDOR_QUECHUA = ReconocedorQuechua(PREGUNTAS_DEMO).preparar()
        print(
            f"Frases quechua listas en {int((time.time() - etapa_frases) * 1000)} ms "
            f"({len(PREGUNTAS_DEMO)} frases)."
        )
    except Exception as error:
        RECONOCEDOR_QUECHUA = None
        print(f"[!] No se pudieron preparar las frases quechua: {error}")
    print(f"Servidor: http://0.0.0.0:{PUERTO}")
    print(f"Dashboard: http://127.0.0.1:{PUERTO}/dashboard")
    print(f"Agente docente: http://127.0.0.1:{PUERTO}/agente")
    print(f"Modelos de texto: {', '.join(MODELOS_LLM)}")
    print("Wake word: POST /wake | Preguntas: POST /talk | Prueba: GET /ping")
    print(f"Base de datos: {url_datos()}")
    print(f"Guardar audio: {'SI' if GUARDAR_AUDIO else 'NO (recomendado)'}")
    print(f"Log del servidor: {RUTA_LOG}")
    print("=" * 64)
    app.run(host="0.0.0.0", port=PUERTO, threaded=True)
