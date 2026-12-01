"""Pruebas del clasificador tematico con VOCABULARIO QUECHUA (R3).

El sintoma: el clasificador solo tenia quechua en la categoria "Lenguas y
quechua". Las areas escolares no reconocian nada en quechua, asi que el 72 %
de las filas caia en "Otros" (medido en la base de la v1) y el panel no
servia para analitica.

R2 depende de esto: el `tema` de las 20 filas quechua sale de
`clasificar_tema()`. Sin vocabulario quechua esas filas caen en "Otros" y la
base "limpia" seguiria sin servir para analitica.

Reglas que se fijan aqui:

1. Cada palabra quechua del clasificador existe en el CORPUS OFICIAL del
   MINEDU (`corpus_quechua_minedu.json`). No se escribe de memoria:
   `scripts/extraer_vocabulario_quechua.py` valida cada candidata y este
   test comprueba que no se colaron palabras inventadas.
2. Las palabras genericas ("kay" = ese, "allin" = bueno, "runa" = persona)
   NO pueden entrar: salen en cualquier frase.
3. Las que colisionan con el espanol ("papa", "inti", "mama") no entran.
4. El espanol no se rompe: es el idioma del panel hoy, y una palabra
   espanola que empieza como una quechua ("similar", "intimo") no puede
   colarse por prefijo.
"""

import json
import re
import unittest
from pathlib import Path

from robot.cerebro import (
    CATEGORIAS_QUECHUA,
    CATEGORIAS_TEMATICAS,
    clasificar_tema,
    detectar_idioma,
    normalizar_texto,
)

RAIZ = Path(__file__).resolve().parent
CORPUS = RAIZ / "corpus_quechua_minedu.json"

# Palabras que el corpus tiene y que NO pueden entrar: son genericas o
# colisionan con el espanol.
PALABRAS_PROHIBIDAS = {
    # Genericas: salen en cualquier frase.
    "kay", "chay", "ima", "man", "hinaspa", "pi", "rayku", "hatun",
    "killa", "huchuy", "mayu", "kikin", "huk", "mana", "allin", "allinta",
    "imayna", "kanman", "karqan", "wakin", "taqapi", "pacha", "runa",
    "kawsay", "yachay", "wasi", "llaqta", "llapan", "tarpuy", "tupuy",
    "sumaq", "mama", "tayta", "warmi", "yaya", "sipas", "chibi", "wawa",
    "wauqe", "panak", "mita", "tiyay", "yuyay", "tutay", "nina", "sallqa",
    "punchaw", "kunan", "mikhuy",
    # Colisionan con el espanol.
    "papa", "inti", "aqui", "casa", "agua", "aire", "mama",
}


def texto_corpus() -> str:
    """Texto del corpus oficial, con los encabezados de pagina fuera."""
    datos = json.loads(CORPUS.read_text(encoding="utf-8"))
    partes = []
    for documento in datos.get("documentos", []):
        for pagina in documento.get("paginas", []):
            for linea in pagina.get("texto", "").split("\n"):
                if ".indd" in linea.lower():
                    continue
                partes.append(linea)
    texto = "\n".join(partes)
    return re.sub(
        r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ])([A-ZÁÉÍÓÚÑ]) ([a-záéíóúñ]{3,})",
        r"\1\2",
        texto,
    ).lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))


class TestVocabularioQuechuaDelCorpusOficial(unittest.TestCase):
    """Cada palabra quechua del clasificador viene del corpus del MINEDU."""

    @classmethod
    def setUpClass(cls):
        cls.texto = texto_corpus()
        cls.palabras_corpus = set(re.findall(r"[a-z]{3,}", cls.texto))

    def test_01_toda_palabra_quechua_existe_en_el_corpus_oficial(self):
        """Ninguna palabra quechua inventada: el corpus es la fuente."""
        fuera = []
        for area, terminos in CATEGORIAS_QUECHUA.items():
            for termino in terminos:
                limpio = normalizar_texto(termino)
                piezas = limpio.split() if " " in limpio else [limpio]
                for pieza in piezas:
                    if pieza not in self.palabras_corpus:
                        fuera.append(f"{area}: {termino}")
                        break
        self.assertEqual(
            fuera, [], f"palabras que no estan en el corpus oficial: {fuera}"
        )

    def test_02_no_entraron_palabras_genericas_ni_colisiones(self):
        """'kay' (ese) o 'papa' (patata) no pueden clasificar por si solas."""
        entradas = []
        for area, terminos in CATEGORIAS_QUECHUA.items():
            for termino in terminos:
                limpio = normalizar_texto(termino)
                if limpio in PALABRAS_PROHIBIDAS:
                    entradas.append(f"{area}: {limpio}")
        self.assertEqual(
            entradas, [], f"entraron palabras genericas o ambiguas: {entradas}"
        )

    def test_03_las_areas_quechua_coinciden_con_las_espanolas(self):
        """Cada area quechua existe en el catalogo espanol: mismo panel."""
        areas_espanol = set(CATEGORIAS_TEMATICAS)
        for area in CATEGORIAS_QUECHUA:
            with self.subTest(area=area):
                self.assertIn(area, areas_espanol)


class TestClasificacionEnQuechua(unittest.TestCase):
    """Las preguntas de un nino quechuahablante se clasifican bien."""

    def test_01_matematica(self):
        for frase in (
            "hayka ruraykuna kunan",
            "kimsa nispa ruray kunan",
            "hayka wata kunan",
            "iskay hayka rurayta qillqay",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(clasificar_tema(frase), "Matemática")

    def test_02_comunicacion(self):
        for frase in (
            "rimay qillqay yuraqta",
            "qillqasqa uchuyta yuraqta",
            "suti qillqana rimayta kunan",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(clasificar_tema(frase), "Comunicación")

    def test_03_ciencias_naturales(self):
        for frase in (
            "chiri yaku qucha kunan",
            "inti tarpuy allpa kunan",
            "wayra hawa kunan",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(clasificar_tema(frase), "Ciencias naturales")

    def test_04_ciencias_sociales(self):
        for frase in (
            "nawpa pachapi runa llamkayta",
            "qullqi llamkayta kunan",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(clasificar_tema(frase), "Ciencias sociales")

    def test_05_convivencia(self):
        for frase in (
            "ayllu munayta kunan",
            "tayta ayllupa kunan",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(clasificar_tema(frase), "Convivencia y bienestar")

    def test_06_lenguas_y_quechua(self):
        for frase in (
            "qichwa siminchikta yuraqta",
            "qichwa simita qillqana yuraqta",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(clasificar_tema(frase), "Lenguas y quechua")

    def test_07_una_frase_generica_no_se_clasifica(self):
        """'kay chay' no dice nada: no puede inventar un tema."""
        self.assertEqual(clasificar_tema("kay chay"), "Otros")

    def test_08_una_papa_no_es_ciencias_naturales(self):
        """'papa' es espanol (patata) y quechua: manda el espanol."""
        self.assertNotEqual(clasificar_tema("quiero una papa"), "Ciencias naturales")

    def test_09_el_espanol_sigue_funcionando(self):
        """Ampliar el quechua no puede romper el espanol."""
        self.assertEqual(
            clasificar_tema("dame una definicion de matematica"), "Matemática"
        )
        self.assertEqual(clasificar_tema("como programo un robot"), "Tecnología")
        self.assertEqual(clasificar_tema("gracias"), "Conversación")
        self.assertEqual(clasificar_tema("xyzzy plugh"), "Otros")

    def test_10_la_coincidencia_sigue_siendo_por_palabra_completa(self):
        """El fix EX05 no se rompe: 'restaurante' no es matematica."""
        self.assertNotEqual(clasificar_tema("quiero ir a un restaurante"), "Matemática")

    def test_11_el_espanol_no_entra_por_prefijo_quechua(self):
        """'similar' o 'intimo' no son palabras de quechua."""
        for frase in (
            "explicame las similitudes del triangulo",
            "es un problema intimo de la familia",
        ):
            with self.subTest(frase=frase):
                self.assertNotEqual(
                    clasificar_tema(frase),
                    "Lenguas y quechua",
                    f"{frase!r} no debe caer en Lenguas y quechua",
                )


class TestDeteccionDeIdiomaEnQuechua(unittest.TestCase):
    """Las frases quechua del panel se detectan como quechua.

    R2 exige 20 filas con `idioma == "Quechua"`: sin esto, las filas
    quechua se guardarian como "Espanol" y el panel no podria responder
    "en que idioma preguntan mas".
    """

    def test_01_las_frases_quechua_se_detectan(self):
        for frase in (
            "hayka ruraykuna kunan",
            "rimay qillqay yuraqta",
            "chiri yaku qucha kunan",
            "nawpa pachapi runa llamkayta",
            "ayllu munayta kunan",
            "qichwa siminchikta yuraqta",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(detectar_idioma(frase), "Quechua")

    def test_02_el_espanol_no_se_confunde(self):
        for frase in (
            "que hora es",
            "cuantos hermanos tienes",
            "quiero ver una casa roja",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(detectar_idioma(frase), "Español")


if __name__ == "__main__":
    unittest.main(verbosity=2)
