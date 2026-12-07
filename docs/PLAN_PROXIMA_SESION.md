# PLAN — próxima sesión (sustentación)

> **Cómo usar este archivo:** es el plan, no el trabajo. Leerlo al empezar,
> elegir una rebanada, ejecutarla, y al cerrarla actualizar `ESTADO.md`.
> Cuando una rebanada esté hecha, **borrarla de aquí** (los planes rancios
> engañan a la próxima sesión).
>
> **Orden de lectura al empezar:** este archivo → `ESTADO.md` §0l → la skill
> `ai-driven-development-workflow`. **NO releer `matt.txt` completo** (25K
> tokens): el digest de las 18 reglas ya está en la skill, en
> `references/metodologia-matt.md`. Leerlo entero gastó ~70 KB de contexto
> en la sesión del 07-dic para nada.

---

## 0. Lo que se decidió (Giordan, 2026-12-07) — no re-litigar

| # | Decisión | Consecuencia |
|---|---|---|
| 1 | **El agente docente SÍ se usa en la sustentación** | El 502 `sin_citas` es **bloqueante**. Es la rebanada 1. |
| 2 | **El robot debe escuchar, entender y responder en quechua** | Ningún modelo local lo hace hoy (medido). Es la rebanada 3, la más cara. |
| 3 | **El RAG quechua SÍ entra** | La rebanada 2 mide si el recuperador sirve; la 4 lo alimenta. |
| 4 | **Los niños son de primaria** | El corpus actual es de **secundaria**: hay que conseguir material de primaria. |
| 5 | **Mejorar iterativamente, no de golpe** | Cada rebanada deja un número medido; el siguiente paso se decide con ese número. |
| 6 | **Giordan habla quechua chanka** | Desbloquea el camino B: el audio real lo aporta él (§4.1). |
| 7 | **Se instalará `transformers`** | Es lo que hace falta para afinar Whisper y para convertir un fine-tune a CTranslate2 (§4.2). |

### 4.2 `transformers`: qué es y para qué sirve

Es la librería de HuggingFace que da acceso a los modelos de lenguaje
modernos **con sus pesos y su código de entrenamiento**, no solo a
inferencia. Lo que aporta aquí, en orden de para qué se usa:

1. **Cargar un Whisper ya afinado en quechua** desde HuggingFace. Los
   fine-tunes existentes están en formato Transformers (`model.safetensors`);
   `faster-whisper` busca `model.bin` en formato CTranslate2 y por eso hoy
   falla con `RuntimeError`.
2. **Afinar Whisper con las grabaciones de Giordan** (camino B): `transformers`
   trae el bucle de entrenamiento y el optimizador. Sin ella no se puede
   entrenar, solo inferir.
3. **Convertir el resultado a CTranslate2**, que es el formato que
   `faster-whisper` usa para ser rápido en CPU.

**Lo que NO hace:** no mejora el quechua por sí sola. Es la herramienta; el
quechua lo pone el audio de Giordan y el corpus de primaria. Instalarla sin
tener el audio no cambia ningún número.

**Pendiente al empezar:** instalarla en el `.venv` y comprobar que no rompe
la suite (297/297). Es una dependencia pesada; medir el tiempo de instalación
y el tamaño en disco antes de darla por hecha.

---

## 1. Punto de partida MEDIDO (no heredado)

Todo lo de esta sección se midió el 07-dic. Si algo no está aquí, **no se
sabe**: no lo asumas.

| Qué | Valor | Cómo se reproduce |
|---|---|---|
| Suite | **297/297 verdes** | el comando largo de `AGENTS.md` |
| Base de producción | **25 filas**, 159-183, 20 quechua + 5 español | `psql ... count(*)` |
| Defaults | `MOTOR_STT=local`, `PROVEEDOR_AGENTE=ollama`, `qwen2.5:3b` | sin variables de entorno |
| Ciclo del robot | `/talk` HTTP 200, 108 482 bytes de audio | `scripts/probar_ciclo_local.py` |
| **`/api/agente` en local** | **HTTP 502 `sin_citas`** | ver §2 |
| RAG quechua, preguntas reales | **4/16 = 25 %** (embeddings) | `scripts/medir_embeddings_quechua.py` |
| TF-IDF con preguntas reales | **NO MEDIDO** | ver §3 |
| 3b y 7b en quechua | **los dos fallan** | `scripts/medir_modelo_local.py` |
| `transformers` | **NO instalado** | `.venv/bin/python -c "import transformers"` |

---

## 2. Rebanada 1 — El agente docente cita (BLOQUEANTE)

**Por qué primero:** se usa en la sustentación y hoy **devuelve 502**. Es lo
único de la lista que rompe algo que se va a mostrar.

**Verificado el 07-dic** con la petición correcta (campo `solicitud`):

```
POST /api/agente {"solicitud": "Resume las consultas...", "tarea": "informe", ...}
HTTP 502   codigo: sin_citas
```

**Causa ya medida** (`scripts/medir_citas_3b.py`, 6 variantes × 3 muestras):

| Variante | Con citas | Citas totales |
|---|---|---|
| A: la real (30 registros) | **0/3** | 0 |
| B: sin `fecha` | 1/3 | 30 |
| C: solo 5 registros | 0/3 | 0 |
| **D: `[ID n]` ya formateado delante** | **2/3** | **45** |
| E: sin fecha + 8 + referencia | 2/3 | 28 |
| F: sin fecha + 8 (id plano) | 0/3 | 0 |

El volumen no es la causa (C falla con 5 y F con 8). Lo que hace citar es
**entregar la referencia ya escrita** delante de cada registro.

**Qué hacer:** en `almacen/repositorio.py:288-300`, la función `muestra()`
devuelve `{"id", "fecha", "pregunta", "tema"}`. Añadir un campo
`"referencia": f"[ID {f.id}]"` y medir. **El contrato del agente no cambia**
(`web/agente.py:533-542` sigue validando igual): es la forma del dato, no la
regla.

**Ojo — 2/3 no es fiable.** La variante D fue la mejor, pero no es 3/3.
Puede hacer falta una segunda ronda: acortar `pregunta` (hoy se recorta a 400
caracteres en `muestra()`), o bajar de 30 a 8 registros **más** la
referencia (E fue 2/3 con 28 citas).

**Criterio de terminado:** `POST /api/agente` en local devuelve **HTTP 200**
con `estado: "borrador"` y citas `[ID n]` que existen en la muestra, en
**3 de 3** ejecuciones seguidas. Con un test que lo fije.

**Coste estimado:** bajo. Es una línea + un test + medir 3 veces.

---

## 3. Rebanada 2 — ¿TF-IDF sirve con preguntas reales? (medir antes de construir)

**Por qué existe:** en la sesión del 07-dic se afirmó que "TF-IDF le gana a
los embeddings (100 %)". **Eso era una lectura equivocada de la que hay que
desconfiar.** El 100 % corresponde a una prueba donde la consulta **es un
fragmento del propio corpus** (`medir_embeddings_quechua.py:181`: usa
`fragmentos[indices_de_esta[1]]`). Buscar una copia con coincidencia de 3-5
letras es trivial y no dice nada del uso real.

La prueba con **preguntas reales de niños** (`:228`, `PREGUNTAS_BASE` de
`robot/frases_quechua.py`) solo se corrió con embeddings: 25 %. **TF-IDF
nunca se midió ahí.**

**Qué hacer:** añadir a `medir_consultas_reales` una rama TF-IDF que use los
mismos fragmentos y la misma verdad de referencia (el área temática del
clasificador). Son unas 15 líneas: `medir_tfidf` ya existe, solo hay que
aplicarlo a `PREGUNTAS_BASE` en vez de a copias del corpus.

**Por qué TF-IDF es candidato:** está configurado con
`analyzer="char_wb", ngram_range=(3,5)` (`conocimiento/nucleo.py:400-401`),
es decir compara **secuencias de 3 a 5 letras**, no palabras. La flexión
quechua (`qillqana` / `qillqasqa` / `qillqaq`) comparte raíces, así que la
flexión deja de ser un problema. Además **no necesita GPU ni modelo
descargado**.

**Criterio de terminado:** un número. Si TF-IDF con preguntas reales supera
claramente el 25 % de los embeddings, es el recuperador del RAG quechua. Si
no, ninguna de las dos opciones locales sirve y hay que ir a la rebanada 4.

**Coste estimado:** bajo. Es medición, no construcción.

---

## 4. Rebanada 3 — El oído quechua del robot (la más cara)

> **Giordan habla quechua chanka** (2026-12-07). Eso desbloquea el camino B:
> el audio real que faltaba para entrenar y medir **lo aporta él**. Ver §4.1.

**Lo que hay hoy:** el robot reconoce **10 frases cerradas por AUDIO** (DTW
sobre la envolvente de energía), no por texto. Medido: **10/10** con la
misma voz y 5 degradaciones; **7/10** con otro timbre.

**Por qué no se puede ir a preguntas libres:** Whisper no tiene quechua entre
sus 100 idiomas. Medido con la voz quechua de Piper:

```
"Kaypi papata mikhuykunan"      -> "¡Que en pipa pata mi cunan!"
"Hayka ruraykuna kunan"         -> "Reit carru, reit, kum na kum na"
"Chirim qichura qichkaman riyta" -> "Quieren el chocachaman Vita"
```

**Lo que la sustentación necesita decidir.** Aquí hay un conflicto real
entre dos cosas que pidió Giordan, y hay que nombrarlo:

- El robot debe **responder en quechua** → necesita un LLM que escriba
  quechua. **Medido: ni el 3b ni el 7b lo hacen** (hausa mezclado,
  repetición, o responden en inglés). El único que lo hizo fue MiniMax, que
  ya no es el default.
- El robot debe **escuchar quechua libre** → necesita un STT que entienda
  quechua. **Medido: no existe en local.** Los fine-tunes de HuggingFace
  están en formato Transformers y faster-whisper busca `model.bin`
  (CTranslate2); además son de Cuzco/Puno, no de chanka.

**Dos caminos, y la elección es de Giordan:**

**A) Preguntas cerradas ampliadas (barato, seguro para la demo).** Ampliar el
reconocedor por audio de 10 a 40-60 frases de primaria, con vocabulario
simple. El robot "entiende" lo que reconoce. Se puede mostrar en la
sustentación con 10/10 medido. **Riesgo: un niño que se salga del guion no
obtiene respuesta.**

**B) Whisper afinado en quechua chanka (caro).** Requiere `transformers`
(no instalado), conversión a CTranslate2, y audio quechua real. **El audio
ya no es el bloqueo: lo aporta Giordan (§4.1).** Lo que sigue siendo caro es
el tiempo: grabar, afinar, convertir y medir WER no cabe en una sesión.

**Recomendación:** A para la sustentación, B como trabajo posterior. Los dos
son compatibles: A es el plan de la demo y B mejora el producto después.

### 4.1 Lo que se necesita de Giordan (él habla quechua chanka)

Es lo único que falta para el camino B, y **no se puede producir sin él**: el
audio sintético de Piper no sirve para medir, porque es el mismo audio que
produce el robot (se estaría midiendo contra sí mismo).

**Grabaciones — de la voz de él, no de los niños:**

| Qué | Cuánto | Por qué |
|---|---|---|
| Frases de primaria en chanka | 60-100 frases | Un fine-tune necesita volumen; con 10 no aprende |
| Cada frase | 3-4 segundos | Que quepa la frase completa con margen |
| Silencio al inicio y al final | ~0,5 s | El reconocedor ya lidia con silencio inicial, pero ayuda |
| Formato | lo que dé el celular | `ffmpeg` está instalado y convierte a 16 kHz mono |

**De dónde sacar las frases:** las 20 de `PREGUNTAS_BASE`
(`robot/frases_quechua.py:59`) son de 2do de primaria y ya están validadas
contra el corpus del MINEDU. **Giordan puede corregir las que estén mal
escritas o sonar poco naturales** — eso es justo el valor de un hablante: el
vocabulario del corpus es oficial, pero la frase puede no ser como la diría
un niño de Tayacaja.

**Videos de cursos de quechua chanka:** sirven como **material de consulta
para el vocabulario**, y eso alimenta el corpus (rebanada 4). **No sirven como
audio de entrenamiento**: es habla de adulto, con ritmo de clase y a veces con
música de fondo, y el robot tiene que entender a un niño. Si un video trae
subtítulos o transcripción en quechua, esa transcripción sí es útil para el
corpus; el audio, no.

**Lo que NO hace falta:** grabar a los niños (dato de menores, y además no
hace falta para el fine-tune), ni pronunciar las frases en español.

---

## 5. Rebanada 4 — Corpus de primaria para el RAG

> **Decidido (2026-12-07):** el corpus se amplía con material de
> **primaria**. Giordan consigue los documentos; los videos de cursos de
> quechua chanka sirven como consulta de vocabulario, y si traen
> transcripción en quechua esa transcripción también alimenta el corpus.

**El problema:** el corpus actual (`corpus_quechua_minedu.json`, 190 páginas,
213 640 caracteres) es material de **secundaria** — los 5 Rimana descargados.
`ESTADO.md` ya lo tenía anotado (§2c) y sigue sin resolverse. Para niños de
primaria el vocabulario y la sintaxis son más simples.

**Dónde está el material:** el índice EIB
(`sites.google.com/view/recursoseib`) tiene las EDA/FDA **por nivel**. Los
PDF de secundaria ya se bajó de ahí, así que los de primaria están en el
mismo índice. `ESTADO.md` §2c advierte de una trampa: `minedu.gob.pe` y
`repositorio.minedu.gob.pe` devuelven **403 de CloudFront** a `curl` (es un
WAF, no la red); los mismos archivos sí bajan por `cdn.www.gob.pe` o por
los enlaces de Drive del índice.

**Qué hacer:** descargar 3-5 documentos de primaria en quechua chanka,
extraerlos con el mismo script, y medir el RAG con el corpus ampliado.

**Aviso medido:** el texto extraído tiene **ruido de tracking** (`huq ar iy`
en vez de `huqariy`) que ni las tres reglas de limpieza ni los tres modos de
`pdftotext` quitan (medido el 07-dic). Reextraer no lo arregla: es del
diseño del PDF. Habrá que decidir si se acepta ese ruido o se busca otra
fuente.

---

## 6. Orden y dependencias

```
Rebanada 1 (agente cita)          ── sin dependencias ── BLOQUEANTE para la demo
Rebanada 2 (TF-IDF real)          ── sin dependencias ── decide si el RAG es viable
Rebanada 3A (frases cerradas)     ── sin dependencias ── seguro para la demo
Rebanada 4 (corpus primaria)      ── depende de 2 ────── solo si el RAG es viable
Rebanada 3B (Whisper afinado)     ── depende de un hablante ── fuera de la demo
```

Las rebanadas 1, 2 y 3A son independientes: se pueden tomar en paralelo o en
cualquier orden. **Empezar por la 1** porque es lo único que hoy devuelve un
error en algo que se va a mostrar.

---

## 7. Fuera de alcance (no hacer, aunque parezca buena idea)

- **No instalar modelos grandes** (el 7b ya se descartó: medido, no mejora
  el quechua y es 2-4× más lento).
- **No tocar el firmware del ESP32.** El contrato HTTP está intacto y
  funciona.
- **No reconstruir el `.docx` del informe** (borrado por decisión de Giordan
  el 2026-11-30).
- **No volver a poner la nube como default.** Los defaults son locales desde
  `6f67926`; la nube es opción explícita.
- **No releer `matt.txt` completo.** El digest está en la skill.

---

## 8. Reglas de trabajo para esta sesión (de `matt.txt`, vía la skill)

- **TDD:** test rojo primero. Sin suite verde no se avanza.
- **Rebanadas verticales:** cada una cruza lo que tenga que cruzar y deja
  algo funcionando, no una capa a medias.
- **Un commit atómico por rebanada**, con el mensaje que diga qué se rompe,
  por qué (mecanismo), cómo se corrige y cómo se verifica.
- **Verificar con output real.** "Debería funcionar" no es evidencia.
- **Una muestra no prueba nada:** medir N veces y contar.
- **Guardar el estado ANTES de que se acabe el contexto** (`ESTADO.md`).
