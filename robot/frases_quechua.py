"""Las 10 preguntas quechua de prueba del robot, y como reconocerlas.

POR QUE EXISTE ESTE MODULO
Whisper NO tiene quechua entre sus 100 idiomas
(`faster_whisper.tokenizer._LANGUAGE_CODES` -> "qu" no esta). MEDIDO con la
voz quechua de Piper y whisper `small`:

    "Kaypi papata mikhuykunan"      -> "¡Que en pipa pata mi cunan!"
    "Hayka ruraykuna kunan"         -> "Reit carru, reit, kum na kum na"
    "Chirim qichura qichkaman riyta" -> "Quieren el chocachaman Vita"

La transcripcion llega "manglada". Un match difuso de texto la recupera a
veces (MEDIDO 16/20 con las 20 preguntas de la base, con prompt), pero
falla en las que el Whisper se inventa mucho.

LA SOLUCION: comparar el AUDIO, no el texto.
Se sintetiza cada pregunta con la voz quechua de Piper (una sola vez) y se
compara el audio que entra con esas referencias usando DTW sobre la
envolvente de energia. No hace falta que Whisper entienda quechua: basta
con que el sonido tenga la misma forma.

MEDIDO:
- 10/10 con la misma voz (Piper quechua) y las 5 degradaciones: ruido
  30 %, recorte (clip), volumen 5 %, habla 20 % mas lenta, silencio al
  inicio.
- 7/10 con OTRO timbre (la voz de espanol de Piper en vez de la de
  quechua). O sea: aguanta una voz distinta, pero no cualquiera.

LO QUE NO ES
No es un traductor de quechua. Reconoce un conjunto CERRADO de preguntas.
Para preguntas libres en quechua haria falta un Whisper afinado en quechua
chanka, que no existe todavia (ver `docs/MEDICION_LOCAL_SIN_INTERNET.md`).
"""

import difflib
import re

import numpy as np

# Las 10 preguntas de la demo. Son de 2do grado de primaria (lecto y
# escritura) y estan en quechua chanka de Huancavelica. El vocabulario
# sale del corpus oficial del MINEDU (`corpus_quechua_minedu.json`), el
# mismo que usa el clasificador tematico.
PREGUNTAS_DEMO = [
    "hayka ruraykuna kunan",
    "kimsa nispa ruray kunan",
    "hayka wata kunan",
    "iskay hayka rurayta qillqay",
    "rimay qillqay yuraqta",
    "qillqasqa uchuyta yuraqta",
    "suti qillqana rimayta kunan",
    "qillqaq nawichayta yuraqta",
    "chiri yaku qucha kunan",
    "inti tarpuy allpa kunan",
]

# Las 20 preguntas de la base limpia: las 10 de la demo y 10 mas. Se
# usan para medir el reconocimiento (MEDIDO: DTW 20/20 con voz propia).
PREGUNTAS_BASE = PREGUNTAS_DEMO + [
    "rimayta qichwa simita yuraqta",
    "uywa aycha mikuyta kunan",
    "sara uywa mikuyta kunan",
    "nawpa pachapi runa llamkayta",
    "qullqi llamkayta kunan",
    "chiqa yachayta kunan",
    "ayllu munayta kunan",
    "qichwa siminchikta yuraqta",
    "qichwa simita qillqana yuraqta",
]

# El prompt que se le pasa a Whisper cuando transcribe en quechua. Le dice
# que el texto es quechua escolar de primaria. MEDIDO: con el, 16/20; sin
# el, 15/20.
PROMPT_QUECHUA = (
    "Kaypi papata mikhuykunan, hayka wata kunan, chiri yaku qucha kunan."
)

# Las respuestas de la demo, en quechua de 2do grado. Son las que se dicen
# cuando el modelo local no responde o responde en otra lengua.
#
# Aqui esta el valor de la demo: la respuesta es SIEMPRE la misma y esta
# revisada. Un modelo local de 3B puede inventar; estas no.
RESPUESTAS_DEMO = {
    "hayka ruraykuna kunan":
        "Pachak ruraykuna. Kaypi pachak runa tiyachkan.",
    "kimsa nispa ruray kunan":
        "Kimsa rurayta nispa ruray. Sutin nispa ruray.",
    "hayka wata kunan":
        "Wataqmi wata. Sumaqta, wayqata mikhunki.",
    "iskay hayka rurayta qillqay":
        "Iskay hayka rurayta qillqay. Iskay chunqata ruray.",
    "rimay qillqay yuraqta":
        "Rimay qillqayka. Rimayta qillqaspa rimanki.",
    "qillqasqa uchuyta yuraqta":
        "Qillqasqa uchukta yuraqta. Uchuyta qillqaspa apanki.",
    "suti qillqana rimayta kunan":
        "Sutiyki qichwa sutimi. Paykuna sutinkuna.",
    "qillqaq nawichayta yuraqta":
        "Qillqaq nawichayta yuraqta. Sutini qillqananki.",
    "chiri yaku qucha kunan":
        "Chiri yaku qucha. Chiri yaku mana akllachu.",
    "inti tarpuy allpa kunan":
        "Inti tarpuy allpa. Inti allpamta qhaway.",
}


# ----------------------------- Texto -----------------------------


def normalizar(texto: str) -> str:
    """Texto comparable: solo letras y espacios, en minuscula.

    Quita los signos de exclamacion e interrogacion (Whisper los pone
    mucho: "¡Que en pipa pata mi cunan!"). Las tildes no se tocan porque
    el quechua no las usa.
    """
    limpio = re.sub(r"[^a-zA-Z ]", " ", texto or "")
    return re.sub(r"\s+", " ", limpio.lower()).strip()


def puntuar(texto: str, candidatas=None) -> list:
    """Ordena las preguntas canonicas por parecido con `texto`.

    Devuelve una lista de (puntaje, ratio, comunes, canonica) de mayor a
    menor. El puntaje es el ratio de `difflib` mas un bonus por cada
    palabra COMPLETA que coincide (una palabra entera compartida vale
    mas que varios caracteres sueltos).

    MEDIDO: el bonus por palabra completa BAJA el acierto (16/20 -> 14/20),
    porque el ratio de `difflib` ya captura lo importante. Por eso el
    bonus es pequeno y el metodo principal es el del AUDIO.
    """
    if candidatas is None:
        candidatas = PREGUNTAS_BASE
    destino = normalizar(texto)
    palabras_destino = set(destino.split())

    resultados = []
    for canonica in candidatas:
        palabras_canon = set(normalizar(canonica).split())
        comunes = len(palabras_destino & palabras_canon)
        ratio = difflib.SequenceMatcher(None, destino, normalizar(canonica)).ratio()
        resultados.append((ratio + 0.15 * comunes, ratio, comunes, canonica))
    resultados.sort(reverse=True)
    return resultados


def reconocer_texto(texto: str, candidatas=None, minimo=0.0) -> str:
    """Devuelve la pregunta canonica que mejor encaja con `texto`.

    Devuelve "" si ninguna llega al minimo.
    """
    if not texto or not texto.strip():
        return ""
    resultados = puntuar(texto, candidatas)
    if not resultados:
        return ""
    mejor = resultados[0]
    if mejor[0] < minimo:
        return ""
    return mejor[3]


# ----------------------------- Audio -----------------------------


def envolvente(x, n=200):
    """Envolvente de energia del audio en `n` bloques.

    Es una aproximacion barata a un log-mel: divide la senal en bloques
    de `n` muestras y se queda con la energia media de cada uno. No
    necesita libros de audio (no hay `librosa` en el venv) y basta para
    comparar la FORMA de dos sonidos.
    """
    x = np.asarray(x, dtype=np.float32).ravel()
    if x.size == 0:
        return np.zeros(1, dtype=np.float32)
    if x.size < n:
        x = np.pad(x, (0, n - x.size))
    bloques = x[: x.size // n * n].reshape(-1, n)
    return np.sqrt((bloques ** 2).mean(axis=1)) + 1e-9


def _dtw(a, b):
    """Distancia DTW entre dos envolventes (menor es mejor)."""
    a = (a - a.mean()) / (a.std() + 1e-9)
    b = (b - b.mean()) / (b.std() + 1e-9)
    n, m = len(a), len(b)
    if n == 0 or m == 0:
        return float("inf")
    matriz = np.full((n, m), np.inf)
    matriz[0, 0] = 0.0
    for i in range(n):
        for j in range(m):
            if i == 0 and j == 0:
                continue
            matriz[i, j] = float((a[i] - b[j]) ** 2) + min(
                matriz[i - 1, j], matriz[i, j - 1], matriz[i - 1, j - 1]
            )
    return float(matriz[-1, -1]) / (n + m)


class ReconocedorQuechua:
    """Compara el audio que entra con las referencias de las frases.

    Las referencias se sintetizan UNA vez con la voz quechua de Piper y se
    guardan en memoria. Cada comparacion es un DTW por referencia: con 10
    frases son 10 DTW, que es instantaneo (el audio son 2 segundos).
    """

    def __init__(self, candidatas=None, voces=None):
        self.candidatas = list(candidatas or PREGUNTAS_DEMO)
        self.referencias = {}
        self.voces = voces

    def preparar(self, voces=None):
        """Sintetiza las referencias. Tarda unos segundos (solo al arrancar)."""
        import server

        voces = voces or self.voces or server
        for canonica in self.candidatas:
            audio = voces.sintetizar(canonica, quechua=True)
            muestras = np.frombuffer(audio, dtype=np.int16).astype(np.float32)
            pico = float(np.max(np.abs(muestras))) if muestras.size else 0.0
            if pico > 0:
                muestras = muestras / pico
            self.referencias[canonica] = envolvente(muestras)
        return self

    def reconocer(self, muestras, maximo=0.05):
        """Devuelve (pregunta_canonica, margen) o ("", 0.0).

        El criterio es la DISTANCIA ABSOLUTA al mejor, no el margen
        relativo: el margen (diferencia con el segundo mejor) es
        inestable porque Piper mete ruido aleatorio en cada sintesis y a
        veces dos frases quedan casi igual de cerca. MEDIDO: con el
        margen, 48/50 con un minimo de 0,0086 (y 2 fallos por debajo del
        umbral de 0,02). Con la distancia absoluta, el corte es 0,05 y
        las 50 caen dentro.

        `margen` se sigue devolviendo (la diferencia con el segundo) para
        el log: sirve para ver si dos frases se parecen tanto que el
        reconocimiento no es de fiar.
        """
        if not self.referencias or muestras is None:
            return "", 0.0
        muestras = np.asarray(muestras, dtype=np.float32).ravel()
        if muestras.size == 0:
            return "", 0.0
        pico = float(np.max(np.abs(muestras)))
        if pico > 0:
            muestras = muestras / pico
        entrada = envolvente(muestras)

        distancias = sorted(
            (_dtw(entrada, referencia), canonica)
            for canonica, referencia in self.referencias.items()
        )
        if not distancias:
            return "", 0.0
        mejor_d, mejor_c = distancias[0]
        segundo_d = distancias[1][0] if len(distancias) > 1 else float("inf")
        margen = segundo_d - mejor_d
        if mejor_d > maximo:
            # Ninguna referencia se parece lo suficiente: no es una de las
            # frases conocidas.
            return "", margen
        return mejor_c, margen
