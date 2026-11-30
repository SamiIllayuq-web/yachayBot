"""Genera interacciones de prueba coherentes para el panel y el agente.

El historial real de la v1 tiene 51 registros de agosto de 2026 y el filtro
por defecto del panel son 30 dias: por eso el panel sale vacio. Estos datos
de prueba cubren el periodo reciente para que el docente vea el panel con
contenido, y anaden consultas de los temas del corpus de conocimiento.

Coherencia: el tema de cada registro lo calcula el clasificador real del
robot (`robot.cerebro.clasificar_tema`), no se escribe a mano. Las
respuestas se eligen por el tema que resulto, de modo que el texto de la
respuesta y la categoria de la fila siempre cuadran. Las preguntas de esta
lista estan escritas con el vocabulario que el clasificador reconoce
(comprobado con `clasificar_tema`), para que el area declarada sea la real.

Los registros son ficticios pero consistentes: fecha, tema, idioma, estado
y tiempos corresponden a lo que un robot educativo realista registra. El
objetivo es que los agregados del panel y los borradores del agente se
puedan revisar con datos creibles.

No se tocan los datos reales: se escribe en la base de pruebas
(`yachaybot_test`) salvo que se indique otra con `--base`.

Uso:
    python -m scripts.generar_datos_prueba
    python -m scripts.generar_datos_prueba --base yachaybot --reemplazar
"""

import argparse
import os
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from robot.cerebro import clasificar_tema, detectar_idioma  # noqa: E402

# Preguntas agrupadas por area. Cada una esta redactada con el vocabulario
# que el clasificador del robot reconoce, de modo que el area declarada
# coincide con el tema que el sistema le asigna.
PREGUNTAS = {
    "Matemática": [
        "explicame que es una fraccion",
        "cuanto es el numero cinco mas tres",
        "como se calcula el perimetro de un cuadrado",
        "que es el area de un triangulo",
        "ayudame con el numero decimal",
        "como se hace una division larga",
        "que es un numero primo",
        "explicame una ecuacion de primer grado",
        "como es el angulo de un triangulo rectangulo",
        "que es un problema matematico",
    ],
    "Ciencias naturales": [
        "como funciona la fotosintesis",
        "que es una celula",
        "como se forma un ecosistema",
        "que es un ecosistema de la quebrada",
        "como es la fuerza de la gravedad",
        "que es el cuerpo de los seres vivos",
        "que es un atomo",
        "explicame la energia que produce el sol",
    ],
    "Comunicación": [
        "como se hace un resumen",
        "ensename escritura de un cuento",
        "que es la ortografia",
        "como se usa la puntuacion",
        "que es el significado de la palabra semestre",
        "ayudame con la redaccion",
        "como se hace una carta formal",
        "explicame los signos de puntuacion",
    ],
    "Ciencias sociales": [
        "quien fue un inca",
        "como era la historia de cusco",
        "que es Huancavelica",
        "explicame la independencia del Peru",
        "donde queda la provincia de Tayacaja",
        "que es la geografia del Peru",
        "quien fue el presidente del Peru",
        "que es el distrito de Tayacaja",
    ],
    "Tecnología": [
        "como funciona un robot",
        "que es un sensor",
        "como se programa un robot",
        "que es la inteligencia artificial",
        "como funciona el internet",
        "como escribo un programa para el robot",
        "que es un sensor de temperatura",
        "como se usa el wifi en la computadora",
    ],
    "Lenguas y quechua": [
        "ensename quechua",
        "como se dice hola en quechua",
        "que es runa simi",
        "traduceme esta palabra al quechua",
        "como se dice gracias en quechua",
        "que es allinllachu",
    ],
    "Convivencia y bienestar": [
        "me siento triste",
        "tengo miedo",
        "como hago un amigo en la escuela",
        "que hago si hay acoso",
        "como es la alimentacion en la escuela",
        "como es la higiene de los dientes",
        "que es la amistad en el aula",
    ],
    "Información general": [
        "que hora es",
        "que fecha es hoy",
        "que dia es hoy",
        "como te llamas",
    ],
    "Conversación": [
        "hola",
        "gracias",
        "buenos dias",
        "buenas tardes",
        "adios",
    ],
    "Otros": [
        "cuenta un cuento",
        "canta una cancion",
        "jugamos un juego",
        "quien soy",
    ],
}

# Respuestas plausibles por tema. El indice es el tema que devuelve el
# clasificador, no el area de la lista: asi el texto y la fila cuadran.
RESPUESTAS = {
    "Matemática": (
        "Te explico con un ejemplo del mercado: si un kilo de papa cuesta tres "
        "soles, medio kilo cuesta uno con cincuenta."
    ),
    "Ciencias naturales": (
        "El sol evapora el agua de la quebrada y esa vuelve como lluvia. Es un "
        "ciclo que no tiene principio ni fin."
    ),
    "Comunicación": (
        "Un resumen dice lo mas importante con menos palabras. Empieza por la idea "
        "principal y despues pon los datos de apoyo."
    ),
    "Ciencias sociales": (
        "Los incas organizaron un territorio grande usando caminos y mensajeros "
        "que comunicaban el orden del imperio."
    ),
    "Tecnología": (
        "Un sensor convierte algo del mundo fisico en una señal que el robot puede "
        "leer, como un numero."
    ),
    "Lenguas y quechua": (
        "Por ahora converso en espanol. Mis respuestas en quechua se incorporaran "
        "despues de ser revisadas por un hablante competente."
    ),
    "Convivencia y bienestar": (
        "Cuando te sientes mal, hablar con alguien de confianza ayuda. Yo puedo "
        "escucharte, pero un adulto de confianza te ayudara mejor."
    ),
    "Información general": (
        "Te doy la hora y la fecha de hoy, con la hora local del equipo."
    ),
    "Conversación": (
        "Hola. Estoy aqui para ayudarte con lo que estas preguntando en clase."
    ),
    "Otros": (
        "Puedo contarte algo sobre un tema de clase o ayudarte a preparar una "
        "actividad. Que necesitas?"
    ),
}


def generar_registros(dias: int, semilla: int) -> list[dict]:
    """Construye los registros de prueba, repartidos en el periodo pedido."""
    generador = random.Random(semilla)
    ahora = datetime.now()
    registros = []

    # Dos o tres consultas por dia lectivo, con menos carga el fin de
    # semana: el patron de un aula real.
    for offset in range(dias, -1, -1):
        dia = ahora - timedelta(days=offset)
        cantidad = generador.choice([2, 3, 3, 4])
        if dia.weekday() >= 5:
            cantidad = generador.choice([0, 1])

        for _ in range(cantidad):
            area = generador.choice(list(PREGUNTAS))
            pregunta = generador.choice(PREGUNTAS[area])
            # La hora se reparte entre las 7:30 y las 16:30, con cortes de
            # recreo: la clase no es continua.
            hora = generador.choice([7, 8, 9, 10, 11, 13, 14, 15])
            minuto = generador.randint(0, 59)
            momento = dia.replace(
                hour=hora, minute=minuto, second=generador.randint(0, 59),
                microsecond=0,
            )
            # Un registro no puede estar en el futuro: si el dia es hoy y la
            # hora todavía no llego, esa consulta todavia no ocurrio.
            if momento > ahora:
                continue

            # El tema se clasifica con el cerebro real: los datos de prueba
            # tienen que caer en la misma categoria que caeria una pregunta
            # verdadera del robot.
            tema = clasificar_tema(pregunta)
            idioma = detectar_idioma(pregunta)

            # Estados: la mayoria respondida, algunas no comprendidas.
            estado = "Respondida"
            if generador.random() < 0.12:
                estado = "No comprendida"
            elif generador.random() < 0.03:
                estado = "Sin respuesta"

            # Tiempos: la transcripcion pesa, la respuesta del modelo varia
            # con la longitud de la respuesta.
            ms_stt = generador.randint(700, 2600)
            ms_respuesta = _ms_respuesta(generador, estado)
            ms_tts = generador.randint(400, 1500)
            origen = "llm" if estado == "Respondida" else "local"

            registros.append(
                {
                    "fecha": momento.isoformat(timespec="seconds"),
                    "pregunta": pregunta,
                    "pregunta_normalizada": pregunta.lower().strip(),
                    "respuesta": RESPUESTAS.get(tema) if estado == "Respondida" else None,
                    "origen_respuesta": origen,
                    "tema": tema,
                    "idioma": idioma,
                    "estado": estado,
                    "ms_subida": generador.randint(120, 400),
                    "ms_stt": ms_stt,
                    "ms_respuesta": ms_respuesta,
                    "ms_tts": ms_tts,
                    "ms_total": ms_stt + ms_respuesta + ms_tts,
                    "audio_guardado": False,
                    "archivo_audio": None,
                    "detalle_error": (
                        "No se detecto la palabra de activacion"
                        if estado == "No comprendida" else None
                    ),
                }
            )

    return _asegurar_registro_reciente(registros)


def _asegurar_registro_reciente(registros: list[dict]) -> list[dict]:
    """Garantiza que el registro mas reciente sea de hoy o de ayer.

    Sin esto, si hoy es fin de semana el ultimo registro queda del viernes
    (hace 3 dias) y el panel, que filtra por 30 dias, no lo ve. El test
    `test_04` lo exige: el dato mas reciente tiene que ser de hoy o ayer.

    Se anade UN registro al principio con la hora actual, no se cambia el
    resto: el patron semanal se respeta igual.
    """
    if not registros:
        return registros

    ahora = datetime.now()
    mas_reciente = max(
        datetime.fromisoformat(r["fecha"]) for r in registros
    )
    if (ahora - mas_reciente).days <= 1:
        return registros

    area = list(PREGUNTAS)[0]
    pregunta = PREGUNTAS[area][0]
    tema = clasificar_tema(pregunta)
    registros.insert(
        0,
        {
            "fecha": ahora.isoformat(timespec="seconds"),
            "pregunta": pregunta,
            "pregunta_normalizada": pregunta.lower().strip(),
            "respuesta": RESPUESTAS.get(tema),
            "origen_respuesta": "llm",
            "tema": tema,
            "idioma": detectar_idioma(pregunta),
            "estado": "Respondida",
            "ms_subida": 200,
            "ms_stt": 1200,
            "ms_respuesta": 1800,
            "ms_tts": 800,
            "ms_total": 3800,
            "audio_guardado": False,
            "archivo_audio": None,
            "detalle_error": None,
        },
    )
    return registros


def _ms_respuesta(generador, estado) -> int:
    """Tiempo de respuesta segun como termino la interaccion."""
    if estado != "Respondida":
        return generador.randint(200, 700)
    return generador.randint(900, 5200)


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument(
        "--base",
        default=os.environ.get(
            "YACHAYBOT_DB_TEST_URL",
            "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
        ),
        help="URL de la base de datos donde se escriben los datos de prueba.",
    )
    analizador.add_argument(
        "--dias", type=int, default=45,
        help="Cuantos dias hacia atras se reparten las interacciones.",
    )
    analizador.add_argument(
        "--semilla", type=int, default=20261116,
        help="Semilla del generador: hace la carga reproducible.",
    )
    analizador.add_argument(
        "--reemplazar", action="store_true",
        help="Borra las interacciones de la base antes de insertar.",
    )
    argumentos = analizador.parse_args()

    url = argumentos.base
    if "yachaybot_test" not in url:
        print(f"Aviso: la base '{url}' no parece la de pruebas.")

    os.environ["YACHAYBOT_DB_URL"] = url

    from sqlalchemy import delete

    from almacen.esquema import Interaccion, crear_todo
    from almacen.repositorio import RepositorioInteracciones
    from almacen.sesiones import sesion_datos

    registros = _asegurar_registro_reciente(
        generar_registros(argumentos.dias, argumentos.semilla)
    )

    with sesion_datos() as sesion:
        # La base de pruebas puede quedarse con la version de Alembic
        # marcada pero sin las tablas: los tests hacen drop_all y no tocan
        # la tabla de versiones. Crear el esquema es idempotente, asi que
        # se asegura antes de escribir.
        crear_todo(sesion.get_bind())

        repositorio = RepositorioInteracciones(sesion)
        existentes = repositorio.contar()

        if argumentos.reemplazar and existentes:
            sesion.execute(delete(Interaccion))
            sesion.flush()
            print(f"Interacciones previas eliminadas: {existentes}")

        if existentes and not argumentos.reemplazar:
            print(f"La base ya tiene {existentes} interacciones.")
            print("Usa --reemplazar si quieres regenerar los datos de prueba.")
            return 1

        for registro in registros:
            repositorio.registrar(registro)
        sesion.commit()
        total = repositorio.contar()

    print(f"Interacciones generadas: {len(registros)}")
    print(f"Total en la base: {total}")
    print(f"Periodo: ultimos {argumentos.dias} dias")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
