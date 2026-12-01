"""Cerebro de YACHAYBOT: comprension del texto y respuestas.

Contiene la logica que no necesita base de datos ni audio: normalizacion,
wake word, clasificacion tematica, deteccion de idioma y las respuestas
exactas que nunca deben ser inventadas por el modelo de lenguaje.
"""

import re
import unicodedata
from datetime import datetime

# ----------------------------- Normalizacion -----------------------------


def normalizar_texto(texto: str) -> str:
    """Minúsculas, sin tildes, sin puntuacion y con espacios colapsados."""
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9 ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# ----------------------------- Wake word -----------------------------

# Variantes que ya se aceptaban (coincidencia literal).
VARIANTES_WAKE = (
    "yachaybot",
    "yachay bot",
    "yachaibot",
    "yachai bot",
    "yachay pod",
)

# Formas que Whisper produce cuando parte el nombre en dos o tres palabras.
# "ya chai bot" -> "ya" + "chai" + "bot" -> "yachaibot".
VARIANTES_WAKE_PARTIDAS = (
    "yachay bot",
    "yacha bot",
    "ya chai bot",
    "ya cha y bot",
    "ya chay bot",
    "ya chai b o t",
    # El ASR de MiniMax (asr-1.0) parte "Yachaybot" como "ya" + "che" + "vot".
    # Medido hoy: "Yachaybot que hora es" -> "Ya che vot que hora es", y el
    # filtro NO lo aceptaba, asi que /wake respondia "0" y el robot no
    # despertaba. Sin esto no hay demo.
    "ya che vot",
    "ya cha vot",
    "ya che bot",
    "ya chai vot",
)

# El nombre tal como se pronuncia: "ya-cha-y-bot".
#
# Whisper no transcribe "Yachaybot" de forma estable en audio real con ruido
# de sala. En el arranque del 16-11-2026 hubo 71 "frase ignorada" frente a 5
# detecciones correctas, y el microfono SI oia voz (pico de amplitud de las
# ignoradas: 1350 en mediana). El fallo estaba en este filtro.
#
# Por eso el nombre se acepta si la palabra cumple estas reglas:
#   1. Empieza por "yacha" (el nucleo del nombre, el que mas sobrevive).
#   2. Mide entre 5 y 11 letras (cubre "yacha", "yachay", "yachaybot").
#   3. NO es una palabra corriente que empiece por "yacha".
#
# La regla 3 evita que "yacha" suelto (que en el log salia como parte de
# "yacha de que") dispare el robot.
_EXCEPCIONES_NOMBRE = frozenset({
    "yachas",
    "yachan",
    "yachao",
    "yachar",
    "yache",
    "yachi",
    "yacho",
    "yachu",
    "yachanama",
    "yachancho",
})


def _es_nombre_robot(palabra: str) -> bool:
    """True si una palabra individual tiene la forma del nombre del robot."""
    if not palabra.startswith("yacha"):
        return False
    if palabra in _EXCEPCIONES_NOMBRE:
        return False
    return 5 <= len(palabra) <= 11


def _nombre_por_palabra(palabras: list[str], indice: int) -> int:
    """Largo en caracteres del nombre a partir de la palabra `indice`.

    Devuelve 0 si la palabra no es el nombre. Si la palabra siguiente tambien
    es parte del nombre ("yacha bot"), las dos cuentan.
    """
    palabra = palabras[indice]
    if not _es_nombre_robot(palabra):
        return 0
    largo = len(palabra)
    if indice + 1 < len(palabras) and palabras[indice + 1] == "bot":
        largo += 1 + len("bot")
    return largo


def contiene_wake_word(texto: str) -> bool:
    """Acepta variantes frecuentes de transcripcion del nombre Yachaybot."""
    limpio = normalizar_texto(texto)
    if len(limpio.split()) > 20:
        return False
    if any(variante in limpio for variante in VARIANTES_WAKE):
        return True
    if any(variante in limpio for variante in VARIANTES_WAKE_PARTIDAS):
        return True

    # Fallback por palabra: cubre las formas que Whisper produce en audio con
    # ruido ("yachaypot", "yachai", "yachaby").
    palabras = limpio.split()
    for indice, palabra in enumerate(palabras):
        if not _es_nombre_robot(palabra):
            continue
        # "yacha bot": el nombre partido en dos palabras.
        if indice + 1 < len(palabras) and palabras[indice + 1] == "bot":
            return True
        # Forma larga (6+ letras): "yachaypot", "yachaibot", "yachaby".
        if len(palabra) >= 6:
            return True
    return False


def extraer_pregunta_con_wake(texto: str) -> str:
    """Extrae lo dicho junto al nombre del robot, si existe una pregunta."""
    limpio = normalizar_texto(texto)
    for variante in sorted(VARIANTES_WAKE + VARIANTES_WAKE_PARTIDAS, key=len, reverse=True):
        posicion = limpio.find(variante)
        if posicion >= 0:
            return _resto_como_pregunta(limpio, posicion, len(variante))

    # Fallback: busca la palabra que hace de nombre y quita esa parte.
    palabras = limpio.split()
    for indice in range(len(palabras)):
        largo = _nombre_por_palabra(palabras, indice)
        if largo == 0:
            continue
        posicion = limpio.find(palabras[indice])
        return _resto_como_pregunta(limpio, posicion, largo)
    return ""


def _resto_como_pregunta(limpio: str, posicion: int, largo: int) -> str:
    """Quita el nombre del texto normalizado y devuelve lo que queda."""
    resto = (limpio[:posicion] + " " + limpio[posicion + largo:]).strip()
    resto = re.sub(r"\s+", " ", resto)
    # "hola", "oye" o "por favor" no constituyen por si solos una consulta.
    palabras_vacias = {"hola", "oye", "por", "favor", "robot"}
    utiles = [p for p in resto.split() if p not in palabras_vacias]
    return resto if len(utiles) >= 2 else ""


# ----------------------------- Clasificacion tematica -----------------------------

CATEGORIAS_TEMATICAS = {
    "Matemática": (
        "matematica", "numero", "suma", "resta", "multiplicacion", "division",
        "fraccion", "decimal", "geometria", "triangulo", "cuadrado",
        "algebra", "ecuacion", "porcentaje", "raiz", "potencia", "logaritmo",
        "angulo", "perimetro", "area", "volumen", "estadistica", "promedio",
        "figura", "materia", "sustantivo", "adjetivo", "verbo",
        "problema matematico",
    ),
    "Comunicación": (
        "comunicacion", "expresion", "lenguaje", "redaccion", "ortografia",
        "lectura", "escritura", "carta", "resumen", "exposicion", "discurso",
        "significado", "signos", "puntuacion", "diccionario",
    ),
    "Ciencias naturales": (
        "ciencia", "biologia", "quimica", "fisica", "celula", "planta",
        "animal", "ecosistema", "agua", "aire", "cuerpo", "seres vivos",
        "fotosintesis", "atomo", "energia", "fuerza", "gravedad",
    ),
    "Ciencias sociales": (
        "historia", "geografia", "peru", "huancavelica", "tayacaja", "inca",
        "independencia", "guerra", "presidente", "departamento", "provincia",
        "distrito", "mapa", "pais", "continente", "cultura",
    ),
    "Tecnología": (
        "tecnologia", "robot", "computadora", "internet", "programacion",
        "codigo", "inteligencia artificial", "celular", "wifi", "sensor",
    ),
    "Lenguas y quechua": (
        "quechua", "qichwa", "runa simi", "allinllachu", "imaynalla",
        "sulpayki", "idioma", "traducir", "traduccion",
    ),
    "Convivencia y bienestar": (
        "amistad", "amigo", "familia", "respeto", "violencia", "bullying",
        "acoso", "miedo", "triste", "tristeza", "enojado", "salud",
        "higiene", "alimentacion", "emocion", "convivencia",
    ),
}

# ----------------------------- Vocabulario quechua -----------------------------

# Las areas escolares, en quechua chanka de Huancavelica.
#
# La fuente es el CORPUS OFICIAL del MINEDU
# (`corpus_quechua_minedu.json`): cada palabra de estas listas esta
# verificada contra el corpus por `scripts/extraer_vocabulario_quechua.py`, y
# `test_robot_quechua.py` falla si se cuela una que no este.
#
# Las entradas pueden ser RAICES: en quechua las palabras se flexionan
# ("qillqana", "qillqasqa", "qillqaq"), asi que la raiz "qillqa" cubre las
# tres. La coincidencia es por prefijo de palabra, y eso es seguro porque
# esta lista SOLO se aplica a texto que ya se detecto como quechua: el
# español nunca se clasifica con ella.
#
# No entran las palabras genericas ("kay" = ese, "allin" = bueno, "runa" =
# persona, "pacha" = mundo) ni las que colisionan con el espanol ("papa" =
# patata, "inti" = sol, "mama" = madre).
CATEGORIAS_QUECHUA = {
    "Matemática": (
        "hayka", "wata", "nispa", "iskay", "kimsa",
    ),
    "Comunicación": (
        "rimay", "rimaq", "qillqa", "qillqaq", "qillqana", "qillqasqa",
        "suti", "yuraq", "nawichay", "qatipanay", "yachayniy",
    ),
    "Ciencias naturales": (
        "yaku", "qucha", "hawa", "chiri", "allpa", "uywa", "misi", "aycha",
        "mikuy", "sara", "wayra",
    ),
    "Ciencias sociales": (
        "nawpa pacha", "chiqa", "qullqi", "llamkay",
    ),
    "Convivencia y bienestar": (
        "ayllu", "munay",
    ),
    "Lenguas y quechua": (
        "qichwa", "simi", "qichwa simi",
    ),
}

# Palabras sueltas que no bastan para clasificar. Son tan comunes en
# cualquier frase que producirian falsos positivos: "area" (la de una
# figura o de un terreno), "agua" (el recurso o el tema), "mapa", "pais",
# "robot" (el propio nombre del dispositivo que el estudiante menciona al
# preguntarle a Yachaybot), "codigo", "cultura", "idioma".
# Se comparan por palabra completa, no por prefijo: ver _coincide_palabra.
PALABRAS_CORTAS_EXCLUIDAS = frozenset(
    {"area", "agua", "aire", "mapa", "pais", "cultura", "codigo", "idioma"}
)


def _coincide_palabra(termino: str, tokens: set, limpio: str) -> bool:
    """Indica si un termino aparece en el texto.

    La coincidencia es por palabra completa. La v1 comparaba por prefijo, lo
    que hacia que 'restaurante' contenga 'resta' y se clasificara como
    matematica (regresion EX05).
    """
    if " " in termino:
        return termino in limpio
    if termino in PALABRAS_CORTAS_EXCLUIDAS:
        return False
    return termino in tokens


def _coincide_raiz(termino: str, limpio: str) -> bool:
    """Indica si una RAIZ quechua aparece al inicio de alguna palabra.

    En quechua las palabras se flexionan: "qillqana", "qillqasqa",
    "qillqaq" son la misma raiz. La coincidencia por prefijo de palabra
    cubre las tres, a diferencia de la coincidencia exacta.

    Se usa SOLO sobre texto ya detectado como quechua: en espanol, "simi"
    esta dentro de "similar" y "inti" dentro de "intimo", y el prefijo
    equivocaria.
    """
    return re.search(rf"\b{re.escape(termino)}", limpio) is not None


def clasificar_tema(texto: str) -> str:
    """Devuelve la categoria tematica de una consulta.

    Dos caminos:

    - Texto en espanol: se usa `CATEGORIAS_TEMATICAS` con coincidencia por
      palabra completa (el fix EX05).
    - Texto en quechua: se usa `CATEGORIAS_QUECHUA` con coincidencia por
      raiz, porque el quechua flexiona. Si ninguna area quechua encaja, se
      vuelve al catalogo espanol, que tambien tiene su seccion de
      quechua.
    """
    limpio = normalizar_texto(texto)
    tokens = set(limpio.split())

    if detectar_idioma(texto) == "Quechua":
        mejor_tema = "Otros"
        mejor_puntaje = 0
        for tema, palabras in CATEGORIAS_QUECHUA.items():
            puntaje = 0
            for palabra in palabras:
                termino = normalizar_texto(palabra)
                if " " in termino:
                    coincide = termino in limpio
                else:
                    coincide = _coincide_raiz(termino, limpio)
                if coincide:
                    puntaje += 2 if " " in termino else 1
            if puntaje > mejor_puntaje:
                mejor_tema = tema
                mejor_puntaje = puntaje
        if mejor_puntaje > 0:
            return mejor_tema

    mejor_tema = "Otros"
    mejor_puntaje = 0

    for tema, palabras in CATEGORIAS_TEMATICAS.items():
        puntaje = 0
        for palabra in palabras:
            termino = normalizar_texto(palabra)
            if _coincide_palabra(termino, tokens, limpio):
                puntaje += 2 if " " in termino else 1
        if puntaje > mejor_puntaje:
            mejor_tema = tema
            mejor_puntaje = puntaje

    if mejor_puntaje == 0 and any(
        frase in limpio for frase in ("que hora", "que fecha", "que dia", "como te llamas")
    ):
        return "Información general"
    if mejor_puntaje == 0 and any(
        palabra in tokens for palabra in ("hola", "gracias", "adios", "buenos", "buenas")
    ):
        return "Conversación"
    return mejor_tema


# Marcas del quechua (chanka/huancavelica) para DETERMINAR el idioma.
#
# Dos listas porque las reglas de coincidencia no pueden ser las mismas:
#
# - MARCAS_EXACTAS: coinciden solo si la palabra ES esa. Son las cortas o
#   ambiguas, en las que el prefijo daria falsos positivos en espanol
#   ("mana" -> "manantial", "hina" -> "hinchado", "para" -> "parado").
#
# - MARCAS_RAIZ: coinciden por prefijo de palabra, para que las formas
#   flexivas del quechua se detecten: "mikhuy" cubre "mikhuyanqui" y
#   "mikhuyani", "llaqta" cubre "llaqtanchik", "yachaq" cubre
#   "yachaqkunata".
#
# Verificadas contra el corpus oficial del MINEDU (quechua chanka) y contra
# el diccionario. La lista NO incluye palabras del espanol corriente: por
# ejemplo "nieve" y "para" sequitaron porque son espanol.
MARCAS_EXACTAS = (
    "man", "pi", "kay", "inti", "mayu", "rumi", "mana", "hina", "chiri",
    "yacu", "ukhu", "hawa", "sipas", "wawa", "huri", "yuraq", "wasi",
    "allin", "puka", "runa", "warmi", "qhari", "chay", "kunan", "sacha",
    # Los numeros quechuas: no existen en espanol y son la marca de una
    # pregunta de matematica en quechua ("hayka wata" = cuantos anos).
    "iskay", "kimsa", "hayka", "nispa",
)

MARCAS_RAIZ = (
    "mikhuy", "pukuy", "yachay", "yachaq", "llamk", "qhawa", "rikun",
    "munay", "sinqira", "hayna", "llap", "aswan", "rayku", "hinaspa",
    "chaymanta", "maypi", "imayna", "riku", "yuraq", "llapan", "kunan",
    "ukhu", "hawa", "wawa", "sipas", "wasi", "llaqta", "runa", "huchuy",
    "hatun", "ñawpa", "qhipa", "killa", "wata", "pacha", "wayra", "oqsha",
    "ruway", "puriny", "rimay", "qillay", "uyariy", "ruray", "mayllay",
    "yachakuy", "tarpuy", "ruran", "kawsay", "sipas", "runa", "yuraq",
)

# Cuantas marcas hacen falta para decir "esto es quechua". Con una sola, una
# frase en espanol que menciona "inti" o "kay" se clasificaria como quechua.
UMBRAL_MARCAS_QUECHUA = 2


def _cuantas_marcas_quechua(limpio: str) -> int:
    """Cuenta las marcas de quechua en un texto ya normalizado."""
    exactas = sum(1 for marca in MARCAS_EXACTAS if re.search(rf"\b{marca}\b", limpio))
    raices = sum(
        1 for raiz in MARCAS_RAIZ
        if re.search(rf"\b{raiz}", limpio)
    )
    return exactas + raices


def detectar_idioma(texto: str) -> str:
    """Detecta el idioma del texto.

    Tres salidas, y la diferencia importa:
    - "Quechua solicitado": el nino pide que se le hable en quechua. Es una
      INTENCION, no una prueba de que la frase sea en quechua.
    - "Quechua": la frase misma es quechua.
    - "Español": la frase es espanol.

    Antes solo habia "Quechua solicitado" y "Español", asi que un nino que
    hablaba quechua sin pedirlo quedaba como "Español". Con esa columna no
    se puede responder "en que idioma preguntan mas", que es una de las
    cosas que el docente quiere saber.

    El detector usa palabras funcionales del quechua (chanka): aparecen en
    cualquier frase y casi nunca en espanol. Se exige un minimo de varias
    para no clasificar como quechua una frase en espanol quementiona una
    palabra quechua suelta.
    """
    limpio = normalizar_texto(texto)

    if any(x in limpio for x in ("quechua", "runa simi", "allinllachu",
                                 "imaynalla", "sulpayki")):
        return "Quechua solicitado"

    marcas = _cuantas_marcas_quechua(limpio)
    return "Quechua" if marcas >= UMBRAL_MARCAS_QUECHUA else "Español"


# ----------------------------- Respuestas locales -----------------------------

DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

# Agregar aqui solo respuestas revisadas por una persona competente en la
# variedad de quechua que se usara en Tayacaja. Se deja vacio intencionalmente.
# Ejemplo de estructura (NO copiar como traduccion):
# RESPUESTAS_QUECHUA_VALIDADAS["clave normalizada"] = "respuesta validada"
RESPUESTAS_QUECHUA_VALIDADAS = {}


def buscar_respuesta_quechua_validada(texto: str):
    """Respuesta en quechua validada por un hablante, si existe."""
    return RESPUESTAS_QUECHUA_VALIDADAS.get(normalizar_texto(texto))


def respuesta_hora(ahora: datetime) -> str:
    hora_12 = ahora.hour % 12 or 12
    periodo = (
        "de la manana" if ahora.hour < 12 else ("de la tarde" if ahora.hour < 19 else "de la noche")
    )
    if ahora.minute == 0:
        minuto_texto = "en punto"
    elif ahora.minute == 1:
        minuto_texto = "y un minuto"
    else:
        minuto_texto = f"y {ahora.minute} minutos"
    inicio = "Es la" if hora_12 == 1 else "Son las"
    return f"{inicio} {hora_12} {minuto_texto} {periodo}."


def respuesta_fecha(ahora: datetime) -> str:
    return (
        f"Hoy es {DIAS[ahora.weekday()]}, {ahora.day} de "
        f"{MESES[ahora.month - 1]} de {ahora.year}."
    )


def responder_localmente(texto: str):
    """Respuestas exactas que nunca deben ser inventadas por el LLM."""
    limpio = normalizar_texto(texto)
    ahora = datetime.now()  # La laptop debe tener configurada la hora de Peru.

    frases_hora = ("que hora", "dime la hora", "hora actual", "cual es la hora")
    if any(frase in limpio for frase in frases_hora):
        return respuesta_hora(ahora)

    frases_fecha = (
        "que fecha", "fecha de hoy", "que dia es", "dime la fecha", "dia de hoy"
    )
    if any(frase in limpio for frase in frases_fecha):
        return respuesta_fecha(ahora)

    if "como te llamas" in limpio or "cual es tu nombre" in limpio:
        return "Me llamo Yachaybot, y estoy aqui para aprender contigo."

    if "quechua" in limpio and any(
        palabra in limpio for palabra in ("hablar", "responder", "sabes", "puedes")
    ):
        return (
            "Por ahora converso en espanol. Mis respuestas en quechua se "
            "incorporaran despues de ser revisadas por un hablante competente."
        )

    return None
