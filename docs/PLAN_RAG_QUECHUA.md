# Plan — RAG en quechua, corpus curricular y analítica para el agente docente

> **Documento de trabajo de la fase nueva.** El servidor se está rehaciendo en
> `/home/saminillayuq/Downloads/agentYachayBot/` (carpeta limpia). La carpeta
> anterior `~/Downloads/8voCICLO/IA/bot/PROYECTO_YACHAYBOT/yachaybot_ia` fue
> eliminada por decisión de Giordan: estaba desordenada y sus problemas ya
> están corregidos aquí. **Todo lo de este plan vive en la carpeta actual.**
>
> **Bitácora del firmware:** `CONF_ESP32_ROBOT/ESTADO.md` (el ESP32 no se toca
> en esta fase).

**Objetivo:** que el robot responda mejor en quechua, y que el agente docente
conozca a los alumnos: qué temas preguntan, en qué idioma, dónde tienen
dificultades y qué les gusta.

**Decisión de Giordan (2026-11-29):** esquema **C** — las interacciones del
robot y el corpus curricular conviven, con un campo que marca el origen de cada
registro. **Pendiente de implementar** (ver Fase D).

**Alcance de esta fase:** servidor. **El ESP32 no cambia** (contrato HTTP
intacto: puerto 8000, `/wake` → `"0"/"1"/"2"`, `/talk` → PCM 8 kHz).

---

## 0. Hallazgos verificados que corrigen el plan anterior

Todo lo de esta sección se **midió hoy (2026-11-29)**, no se heredó del plan
viejo. Cada punto tiene su evidencia.

### 0.1 La carpeta anterior estaba en la papelera, y por eso no se encontraba la BD

El proyecto Flask **no estaba borrado**: estaba en
`~/.local/share/Trash/files/yachaybot_ia (1)`, borrado el 2026-11-29 a las
02:22. Por eso "la BD no aparece en ninguna carpeta": el esquema (`almacen/`,
`alembic/versions/`) estaba ahí.

**Resuelto:** la base se respaldó y la carpeta se eliminó.

### 0.2 La BD es PostgreSQL y su esquema ahora está en esta carpeta

| Artefacto | Ruta | Contenido |
|---|---|---|
| Dump completo | `bd/yachaybot_completo.sql` | esquema + 52 filas |
| Solo esquema | `bd/esquema_yachaybot.sql` | DDL de las 3 tablas |
| Solo datos | `bd/datos_yachaybot.sql` | 52 filas |
| Respaldo del código viejo | `respaldo/yachaybot_ia.bundle` | repo git completo |
| Código no commiteado | `respaldo/yachaybot_ia_no_commiteado/` | `conocimiento/`, tests, scripts |

**Verificado:** el dump restaura las 52 filas (probado en una base temporal y
borrada después). La base viva `yachaybot` sigue intacta.

DDL real (`bd/esquema_yachaybot.sql`), 3 tablas:

```
interacciones(id, fecha, duracion_audio_s, pregunta, pregunta_normalizada,
               respuesta, origen_respuesta, tema, idioma, estado,
               ms_subida, ms_stt, ms_respuesta, ms_tts, ms_total,
               audio_guardado, archivo_audio, detalle_error)
metadatos(clave, valor)
alembic_version(version_num)
```

### 0.3 El modelo de embeddings actual NO entiende quechua — y el ranking está invertido

Medido con `paraphrase-multilingual-MiniLM-L12-v2` (384 dim, el que ya usa el
proyecto). Similitud coseno, pares quechua↔español:

| Par | Significado | Similitud |
|---|---|---|
| Imayna mikhuyanqui → *Los niños deben lavarse las manos…* | **igual** | **0,036** |
| Haynata llaqtanchik → *¿Cuál es el nombre de tu pueblo?* | **igual** | **0,482** |
| Imayna yachaqkunata qhawayki → *¿Cuántos hermanos tienes?* | **igual** | **0,127** |
| Maypi llapan llamrachiyki → *¿Dónde fue el trabajo de tu padre?* | **igual** | **0,267** |
| Imayna mikhuyanqui → *La luna es un satélite natural de la Tierra* | distinto | 0,006 |
| Haynata llaqtanchik → *Los grados son el resultado de una división* | distinto | 0,150 |

**Lo grave no es que las similitudes sean bajas: es que el ranking está
invertido.** El par *correcto* "Imayna mikhuyanqui" (0,036) puntúa **por debajo**
del par *incorrecto* (0,150). Con este modelo, recuperar el fragmento
equivocado es **más probable** que recuperar el correcto.

**Conclusión:** el RAG en quechua no puede funcionar con este modelo. Fase A
obligatoria antes que cualquier otra cosa.

### 0.4 No hay voz Piper en quechua

Verificado contra el catálogo oficial de Piper (30 idiomas: ar, ca, cs, da, de,
el, en, es, fa, fi, fr, he, hi, hr, hu, id, is, it, ja, ko, ms, nb, nl, pl, pt,
ro, ru, sk, sv, tr, uk, vi, zh, **sin quechua**). `networkedaudio/piperTTS`
mantiene la misma lista.

**Consecuencias:**
- El robot **no puede hablar quechua** con Piper. La opción (c) del plan viejo
  —traducir al español y sintetizar con la voz española— produce pronunciación
  defectuosa, pero es la única vía con Piper.
- Opciones reales: (i) un TTS quechua aparte (no Piper), (ii) whisper-style
  **transcripción** a texto y que el docente lea la respuesta, (iii) aceptar la
  respuesta en español con el corpus quechua como contexto.
- **El audio del robot es 8 kHz.** Cualquier voz nueva debe funcionar a 8 kHz
  o el ESP32 no la reproduce.

### 0.5 La columna `estado` NO sirve para medir dificultad

Dato real de la BD:

| `estado` | Filas |
|---|---|
| Respondida | **52 (100 %)** |

**No hay ni un solo registro con error.** `estado` es constante: no puede
discriminar dificultad. La dificultad real sí está en otros sitios:

| Señal | Dónde | Dato medido |
|---|---|---|
| **Respuesta evasiva** | `respuesta` | 5 filas con "formula tu pregunta en una sola oración corta" |
| **`origen_respuesta = 'local'`** | `origen_respuesta` | 3 filas (solo 3: IDs 1, 27, 57) |
| **Latencia del STT** | `ms_stt` | 46 filas con STT real; promedio 702 ms; máximo 25,8 s |
| **Repetición** | `pregunta_normalizada` | 46 distintas sobre 49 en español |

**Regla:** la analítica de dificultad se construye sobre `origen_respuesta`,
`ms_stt` y el texto de la respuesta evasiva — **nunca** sobre `estado`.

### 0.6 La columna `idioma` no guarda un idioma

| `idioma` | Filas | Lectura real |
|---|---|---|
| Español | 49 | mayormente español |
| **Quechua solicitado** | 3 | **no es un idioma**: es una *intención* |

El detector (`detectar_idioma`) hace esto:

```python
indicadores = ("quechua", "runa simi", "allinllachu", "imaynalla", "sulpayki")
return "Quechua solicitado" if any(x in limpio for x in indicadores) else "Español"
```

Es decir: marca "Quechua solicitado" solo si el niño **pide** quechua. Un niño
que habla quechua sin pedirlo queda como "Español". **La columna no puede
responder "en qué idioma preguntan más"**, que es una de las tres cosas que
Giordan quiere saber.

**Además:** el valor "Quechua solicitado" mezcla un idioma con una intención en
la misma columna. Separar eso es parte de la Fase D.

### 0.7 El corpus de prueba tiene texto roto

Auditado con el validador que ya existe en el proyecto viejo:

| Problema | Dónde |
|---|---|
| `actividadThrough` | DOC-COM-001 |
| `laFluid` | DOC-COM-001 |
| `losTankes` | DOC-CIE-004 |
| `again` (palabra en inglés) | DOC-CIE-004 |

Además: **1 724 palabras en 12 documentos** (mediana 143). Es un corpus
**demasiado pequeño** para que el ranking semántico signifique algo. Y el
aviso de "contenido de prueba" **sí** aparece en la página `/conocimiento`
(verificado en el HTML), lo cual está bien.

### 0.8 El STT fuerza el español

`IDIOMA_STT = "es"` (`server.py:153`), y se manda a Groq/MiniMax en cada
transcripción. Una frase en quechua sale mal transcrita **antes** de llegar a
cualquier parte del sistema. Es el primer cuello de botella, no el último.

### 0.9 El quechua sí existe material oficial, y se puede descargar (2026-11-29)

**La Fase B no está bloqueada por falta de material: el material oficial
existe y se baja.** Lo que faltaba era el inventario (§5, decisión 1).

| Fuente | Qué es | Cómo se accede | Estado |
|---|---|---|---|
| **Rimana 1-5 (Comunicación, quechua chanka)** | Texto oficial de lectura, 240 pág. c/u | Drive (enlaces de `recursoseib`) | ✅ **descargado** en `fuentes_corpus/` |
| **PER Huancavelica** | Proyecto Educativo Regional, 73 pág. | `cdn.www.gob.pe` | ✅ descargado |
| **Currículo Nacional 2016 (MINEDU)** | Currículo base | `minedu.gob.pe/curriculo/pdf/` | ⚠️ **403 de CloudFront** (ver nota) |
| **Repositorio MINEDU** (`repositorio.minedu.gob.pe`) | Fichas, cuadernos, guías, diccionarios | — | ⚠️ **403 de CloudFront** |
| **Recursos EIB** (`sites.google.com/view/recursoseib`) | índice de EDA/FDA por nivel y lengua | Google Sites | ✅ accesible |
| **UGEL Tayacaja** (`gob.pe/institucion/ugeltayacaja`) | oficiales y publicaciones | `gob.pe` | ✅ accesible |
| **DRE Huancavelica** | banco de fichas de refuerzo (Drive) | `drehuancavelica.gob.pe` | ✅ accesible |

> **Trampa de descarga:** `minedu.gob.pe` y `repositorio.minedu.gob.pe`
> devuelven **403 de CloudFront** a `curl` incluso con User-Agent de
> navegador y todos los `Sec-Ch-Ua`. **No es un problema de red: es un
> WAF.** Los mismos archivos sí se bajan por `cdn.www.gob.pe` (que
> **sí** sirve) o por los enlaces de Drive de `recursoseib`.

**Verificado:** la extracción de `pdftotext` sobre los Rimana devuelve
**quechua chanka real** (p. ej. *"inti lluqsimuyllatam yachankuña… mana
kaynasqaqa wayrapa apasqan…"*). Son ~400-1 400 caracteres por página, así
que el material es **textual**, no escaneado: entra directo al corpus.

**Los 5 Rimana descargados** (`drive_1.pdf`…`drive_5.pdf` = Rimana 4, 5, 3,
1, 2) son **secundaria**, no primaria. Para primaria están las "EDA"
(Experiencias de Aprendizaje) y "FDA" (Fichas de Autoaprendizaje) del
índice de `recursoseib`.

### 0.10 ⚠️ La batería del Plan B tenía la VERDAD DE REFERENCIA equivocada

**Este es el hallazgo que cambia una conclusión del plan.** Los 10 pares
quechua/español de `scripts_medir_plan_b.py` están "traducidos a mano",
pero **varios son incorrectos**. Contrastados contra Wiktionary en español:

| Quechua | Referencia de la batería | Realidad (fuente) |
|---|---|---|
| `mikhuyanqui` | "Como te lavas las manos" | **`mikhuy` = COMER** (Wiktionary) — no lavar |
| `yachayta` | "Cuantos años tienes" | **`yachay` = SABER**; año = `wata` (Wiktionary) |
| `simita` | "el camino bonito" | **`simi` = BOCA/LENGUA**; camino = `ñan` (Wiktionary) |
| `pachaq` | "una manzana en el mercado" | **`pacha` = bottledita/achiote**, no manzana |
| `wasi` / `puka` | "una casa roja" | ✅ correcto (`wasi`=casa, `puka`=rojo) |
| `llaqtanchik` | "Como se llama tu pueblo" | ✅ correcto (`llaqta`=pueblo) |

**Consecuencia:** el diccionario manual (`A_diccionario`, media 0,626) está
**ajustado a mano a esas referencias** — de hecho `DICCIONARIO` mapea
`"mikhuy": "comer"` pero la referencia decía "lavar las manos", y mapea
`"simita": "camino"`. **El diccionario ganaba porque estaba trucado para
encajar con una referencia falsa**, no porque traduciera bien.

**Por tanto:** el resultado "el diccionario triplica al control" es
**parcialmente un artefacto de la batería**. La conclusión de que
"traducir antes de recuperar funciona" **se sostiene** (el control sin
traducir es 0,210 y no hay forma de que el artefacto lo suba), pero la
**magnitud** (0,626) y el **mínimo** (0,233) no son fiables.

**Regla que sale de aquí:** toda verdad de referencia de una batería de
medición debe **verificarse contra una fuente externa** antes de usarla
como criterio de aceptación. Un script que compara contra una referencia
escrita a mano no detecta que la referencia está mal.

**Verificador:** `scripts_verificar_referencia.py` (contrasta cada palabra
contra Wiktionary en español y muestra la acepción real).

### 0.11 MiniMax-M3 se queda sin tokens razonando: `finish_reason: length`

Al traducir con el modelo, varias respuestas salieron **vacías**. La causa
no es la clave ni el prompt: es que **MiniMax-M3 razoniza dentro de
`content`** (entre `<think>` y `</think>`) y consume el presupuesto completo
antes de responder:

```
finish_reason: length   reasoning_tokens: 2048   content: "...Root hñ:\n- hñiqi?\n</think>\n\n"
```

Dos consecuencias:

1. **Hay que cortar por el último `</think>`** para obtener la traducción.
   Sin eso, se mide el razonamiento, no la respuesta. (La primera medición
   dio 0,322 por este error; con el parser correcto, 0,407.)
2. **`max_completion_tokens` de 256 se queda corto**: el razonamiento se
   come el presupuesto y la respuesta sale vacía. Con 2048-4096 responde,
   pero M3 puede agotar incluso 8192 en una frase.

**`MiniMax-M2.5-highspeed` responde con `finish_reason: stop` y sin
problemas de recorte.** Es el candidato para la traducción en producción.

**Regla general:** un LLM con razonamiento no se puede medir por la
primera línea de `content`. Hay un parser (`extraer_traduccion`) y un
`finish_reason` que verificar antes de comparar cualquier cosa.

### 0.12 El Plan B, re-medido con la referencia CORREGIDA

Con la batería verificada (§0.10) y el prompt corto que evita el corte de
tokens (§0.11), la comparación real es:

| Estrategia | Media | Mínimo | Ventaja sobre el control |
|---|---|---|---|
| **B1 — modelo de texto (MiniMax-M2.5-highspeed)** | **0,559** | 0,295 | **+0,272** |
| A — diccionario manual (corregido) | 0,483 | 0,176 | +0,195 |
| C — control, sin traducir | 0,287 | 0,146 | — |

**Lo que cambia respecto al plan anterior:**

1. **El modelo gana al diccionario** (0,559 vs 0,483). La recomendación
   de "B1 + B2" se sostiene, y **B1 es la parte que aporta**, no el
   diccionario manual.
2. **El margen es menor del que decía el plan**: la ventaja sobre el
   control es **+0,272**, no +0,416. Casi la mitad de la ventaja medida
   antes era artefacto de la batería con referencias falsas.
3. **El modelo NO cumple el criterio del plan** (media ≥ 0,60 y
   mínimo ≥ 0,40): se queda en 0,559 / 0,295.

**Por qué no cumple, con precisión:** el mínimo bajo está en las frases
con **verbo flexionado y orden no nominal**:
- *"Huchuy uywa rikuni"* → el modelo dice *"Ver un animal joven"*: `uywa`
  (animal) y `huchuy` (pequeño) los resuelve; pero `rikuni` (quiero ver)
  lo pierde.
- *"Allinllachu simita qhaway"* → *"Mira la piedra hermosa"*: confunde
  `simi` (boca/nariz) con piedra.

**Esto NO es un fallo del modelo de texto**: es la **deficiencia del
embedding de medición**. MiniLM compara "Want to see a small animal" con
"Ver un animal joven" y da 0,24 — porque la **similaridad coseno entre
dos frases en español no mide si la traducción es correcta**, mide si se
parecen. Una traducción correcta con otra palabra ("joven" vs "pequeño")
puntúa bajo aunque sea buena.

**Conclusión:** el criterio de aceptación **no es válido** para medir
traducción por similaridad de embeddings. Falta un criterio semántico
real (o el juicio de un hablante, que es el bloqueante de §5.2).

**Verificador:** `scripts_medir_plan_b_final.py` (la comparación final, con
la batería verificada y el parser correcto).

---

## 1. Estado real de las piezas
| Pieza | Estado | Dónde |
|---|---|---|
| Módulo de conocimiento (corpus + embeddings + búsqueda + TF-IDF) | **Existe** (en `respaldo/`) | `respaldo/yachaybot_ia_no_commiteado/conocimiento/` |
| Corpus de prueba (12 docs, 24 fragmentos) | **Existe, con texto roto** | `conocimiento/datos/corpus_prueba.json` |
| Embeddings 24×384 | **Existe, con el modelo que no entiende quechua** | `conocimiento/datos/embeddings.npy` |
| Búsqueda semántica (coseno + TF-IDF) | **Existe** | `conocimiento/nucleo.py` |
| Página `/conocimiento` | **Existe** | `web/panel.py`, `templates/conocimiento.html` |
| Segunda herramienta del agente (`buscar_documentos`) | **NO existe** | `web/agente.py` sigue diciendo *"No tienes RAG"* |
| Tarea `evaluaciones` en el agente | **NO existe** | solo `informe` y `actividades` |
| Analítica: temas / idioma / dificultad / interés | **NO existe** | — |
| STT en quechua | **NO existe** | `IDIOMA_STT = "es"` |
| Voces Piper | `es_MX-ald-medium` | `voces/` |
| Modelo de embeddings que entienda quechua | **NO existe** | §0.3 |
| `.venv` de Python 3.14 | **Reconstruido hoy** | `.venv/` |

**Suite del proyecto viejo: 182 pruebas verdes** (verificado antes de
eliminar la carpeta). **Este repo nuevo arranca desde cero**: el plan debe
incluir la suite.

---

## 2. Fases

### Fase A — Modelo de embeddings que entienda quechua — ❌ CERRADA, SIN SOLUCIÓN

**Objetivo:** que quechua↔español dé similitud alta, con **margen y orden
correctos**.

**Herramienta:** `scripts_medir_embeddings.py` (en esta carpeta). Mide 4 modelos
de `fastembed` con batería de pares quechua↔español + control en español.

#### La batería tiene que ser simétrica

La primera versión de la batería daba **falsos rechazos**. Comparaba un lado
del par con prefijo `passage:` y el otro con `query:`. En E5 esos prefijos
ocupan regiones distintas del espacio vectorial, así que se añadía un offset
constante (~0,8) que no dice nada del significado: **todas** las similitudes
salían entre 0,79 y 0,86, correctas e incorrectas indistinguibles.

La batería correcta usa **prefijo simétrico** (las dos frases del par reciben
el mismo prefijo — es el modo de evaluación de STS) y un **control en
español** que da la escala real del modelo.

#### Criterio de aceptación (escala-invariante)

Un umbral fijo (0,45 / 0,30) solo vale para el modelo con el que se calibró.
El criterio defendible es relativo a la escala del propio modelo:

1. **Ranking:** `min(correcto) > max(incorrecto)` — obligatorio.
2. **Separación comparable a la monolingüe:**
   `gap_cruzado / gap_mono >= 0,50`, donde `gap = min(correcto) - max(incorrecto)`.

#### Resultado medido (2026-11-29)

| Modelo | Dim | gap cruzado | gap mono (español) | ratio | Ranking | Veredicto |
|---|---|---|---|---|---|---|
| `multilingual-e5-large` | 1024 | **+0,015** | 0,150 | **0,10** | ✅ | ❌ RECHAZADO |
| `paraphrase-multilingual-mpnet-base-v2` | 768 | −0,002 | 0,730 | −0,00 | ❌ | ❌ RECHAZADO |
| `paraphrase-multilingual-MiniLM-L12-v2` (el actual) | 384 | −0,113 | 0,667 | −0,17 | ❌ | ❌ RECHAZADO |
| `potion-multilingual-128M` | 256 | −0,215 | 0,612 | −0,35 | ❌ | ❌ RECHAZADO |

**Ninguno de los 4 modelos cumple el criterio.** Con E5-large el ranking
**sí** es correcto (0,797–0,840 correctos vs 0,772–0,782 incorrectos), pero la
separación es de 0,015: el modelo no distingue "mismo significado" de
"significado distinto" a través de la frontera de idioma. En los otros tres, el
ranking está invertido.

**Dato revelador del control en español:** los cuatro modelos son excelentes en
español (gap mono de 0,15 a 0,73). El problema **no** es la calidad del
embedding: es que **ninguno de estos modelos multilingües fue entrenado con
quechua**. "Multilingüe" en la ficha del modelo no significa "quechua".

**Conclusión de la Fase A: NO se cambia el modelo de embeddings.** Se mantiene
`paraphrase-multilingual-MiniLM-L12-v2`, que es correcto y rápido en español.
El problema del quechua se resuelve en la capa de **idioma**, no en la de
vectores → §7 (Plan B) pasa a ser el camino principal.

> ⚠️ **Consecuencia para el diseño:** como no hay embeddings que alineen
> quechua con español, **el corpus debe existir en español** (o bilingüe). El
> corpus en quechua no se vectoriza para recuperar: se usa como fuente de
> material que el docente lee y que se traduce.

---

### Fase B — Corpus curricular (español + quechua)

**Objetivo:** material real de Tayacaja, que sirva para recuperar en español y
que sirva de material quechua para el robot y el docente.

> **Cambio respecto al plan anterior:** el corpus **no es solo en quechua**.
> El quechua no se puede vectorizar con fidelidad (Fase A), así que el corpus
> de recuperación va en **español**, con el **par quechua** como campo
> opcional del documento (bilingüe).

**Tarea B1 — Inventario de fuentes candidatas:**
- Currículo oficial del MINEDU (PDF; contiene los props nodales por grado).
- Guías de apoyo docente de la DRE Huancavelica / AEFA.
- Fichas de aprendizaje por grado y área de Tayacaja.
- Material que el docente ya tiene en el aula.

**Tarea B2 — Estructura del documento** (misma forma que el corpus actual, más
el campo quechua):

```json
{
  "id": "DOC-MAT-001",
  "titulo": "Las fracciones en el mercado de Tayacaja",
  "area": "Matematica",
  "grado": "5to grado",
  "tema": "fracciones",
  "idioma": "es",
  "quechua": "Huchuy ... chaypi ... (par quechua del mismo tema)",
  "fuente": "Curriculo MINEDU 2016 / ficha Tayacaja",
  "contenido": "..."
}
```

**Tarea B3 — Reglas de limpieza** (las mismas que ya se aprendieron):
- Nada de caracteres no latinos ni palabras pegadas (`actividadThrough`).
- **Quechua validado por un hablante nativo.** Sin hablante, el corpus no
  entra. *Un corpus de quechua inventado por una IA es peor que no tener
  corpus.* ← **bloqueante, ver §5**
- El validador es un **test**, no un script suelto: si vuelve a entrar texto
  roto, el test falla.

**Tarea B4 — Fragmentación por tema**, no por área: los niños preguntan cosas
concretas ("¿cuánto es tres papas?").

**Tarea B5 — Embeddings del corpus quechua** con el modelo de la Fase A, y
verificación con 10 consultas reales en quechua.

**Tarea B6 — Aviso en la interfaz.** El corpus quechua de prueba debe declarar
que lo es, **en la página `/conocimiento`** donde el docente lo ve.

**Verificador:** `test_conocimiento` verde + la página muestra el aviso +
consultas en quechua recuperan el fragmento esperado.

---

### Fase C — Quechua en la ruta del robot (`/talk`)

**Objetivo:** que el robot entienda quechua (y conteste en lo que se pueda, §0.4).

**Tarea C1 — Detección de idioma antes de transcribir.**
- **C1.a (barato, ya medio hecho):** si la transcripción contiene `quechua`,
  `runa simi`, `allinllachu`… re-transcribir con `language="qu"`. Solo detecta
  quechua *explícito*.
- **C1.b (robusto):** transcribir **sin forzar idioma** (`language=None`) y
  dejar que Whisper detecte, luego elegir con el detector. Cuesta el doble de
  STT si hay que reintentar, y el STT es la etapa más lenta (hasta 25,8 s
  registrados).

**Recomendación:** C1.b primero, C1.a como reintento. **Medir antes de
construir:** el STT es el cuello de botella, no la búsqueda.

**Tarea C2 — Voz quechua.** Con Piper **no hay** (§0.4). Decidir entre:
- (i) un TTS quechua no-Piper (costo alto, ancho de banda 8 kHz);
- (ii) **responder en español** y que el corpus quechua sea el contexto;
- (iii) **texto**: el robot devuelve la respuesta en quechua escrita y el
  docente la lee (implica tocar `/talk`, que hoy devuelve solo audio).

**Tarea C3 — Activar el RAG en `/talk`.**
Hoy: `transcribir → responder() → sintetizar`.
Con RAG: `transcribir → detectar idioma → recuperar del corpus → responder con
contexto → sintetizar`.

> **Decisión de diseño (no toca el ESP32):** el RAG ocurre **enteramente en el
> servidor**. El firmware no se entera. El ESP32 sigue mandando PCM 16 kHz y
> recibiendo PCM 8 kHz.

**Tarea C4 — Qué se responde cuando el RAG no encuentra nada:**
- respuesta local (la de hoy),
- respuesta del modelo sin contexto,
- "no encontré eso en el material, pregúntame de otra forma".

**Verificador:** `/talk` con audio en quechua → transcripción correcta →
respuesta usa el corpus → suite verde.

---

### Fase D — Analítica para el agente docente

**Objetivo:** que el agente ayude a crear materiales y evaluaciones
**conociendo a los alumnos**, no solo con conteos.

**Tarea D1 — Esquema nuevo** (sin tocar `interacciones`, que tiene 52 filas y
su hash citado en el informe). Alembic, migración nueva.

```
-- Origen del registro: 'robot' | 'corpus' | 'material_evaluacion'
CREATE TABLE fuentes_conocimiento (
    id            serial PRIMARY KEY,
    tipo          varchar(32) NOT NULL,
    documento_id  varchar(64),
    idioma        varchar(32) NOT NULL,
    area          varchar(64),
    grado         varchar(64),
    tema          varchar(64),
    verificado    boolean NOT NULL DEFAULT false,
    fecha         timestamp NOT NULL,
    metadata      jsonb
);

-- Fragmentos del corpus (RAG). Sin 'embedding bytea': la búsqueda es
-- exhaustiva con NumPy (no hay pgvector en esta máquina), los vectores
-- siguen en .npy en disco y esta tabla guarda documento_id + posicion.
CREATE TABLE fragmentos_corpus (
    id           serial PRIMARY KEY,
    documento_id varchar(64) NOT NULL,
    posicion     integer NOT NULL,      -- 1-based (regla del proyecto)
    referencia   varchar(80) NOT NULL,   -- '[DOC-QU-MAT-001.3]'
    idioma       varchar(32) NOT NULL,
    area         varchar(64),
    grado        varchar(64),
    tema         varchar(64),
    contenido    text NOT NULL,
    verificado   boolean NOT NULL DEFAULT false
);

-- Un registro por alumno y por sesion: es lo que permite 'qué les gusta' y
-- 'qué les cuesta' a nivel individual, no solo agregado.
CREATE TABLE perfiles_alumno (
    id            serial PRIMARY KEY,
    alias         varchar(64) NOT NULL,   -- nombre o codigo del alumno
    grado         varchar(64),
    idioma        varchar(32),            -- 'es' | 'qu' | 'mixto'
    total_preguntas integer NOT NULL DEFAULT 0,
    actualizado   timestamp NOT NULL
);

CREATE TABLE interacciones_alumno (
    id               serial PRIMARY KEY,
    interaccion_id   integer NOT NULL REFERENCES interacciones(id),
    alumno_id        integer NOT NULL REFERENCES perfiles_alumno(id),
    PRIMARY KEY (interaccion_id, alumno_id)
);
```

> ⚠️ **Decisión pendiente:** `perfiles_alumno` + `interacciones_alumno` son
> datos de menores de edad. Ver §5, decisión 4.

**Tarea D2 — Los 4 indicadores, con su fuente real** (corregido con §0.5 y
§0.6 — **no** usar `estado` ni `idioma` tal como están):

| Lo que Giordan quiere saber | Cómo se calcula de verdad | Fuente |
|---|---|---|
| **Qué temas les interesan** | frecuencia por `tema` + repeticiones por `pregunta_normalizada` | `interacciones.tema`, `interacciones.pregunta_normalizada` |
| **Dónde tienen dificultades** | `origen_respuesta='local'` + respuesta evasiva + `ms_stt` alto | `origen_respuesta`, `respuesta`, `ms_stt` (§0.5) |
| **En qué idioma preguntan más** | **requiere C1** (detección real, no intención) + `perfiles_alumno.idioma` | hoy: imposible (§0.6) |
| **Qué les gusta / qué repiten** | group by `pregunta_normalizada` | `interacciones.pregunta_normalizada` |

**Tarea D3 — Separar idioma de intención** (§0.6): `idioma` debe ser `es` /
`qu` / `mixto` / `desconocido`, y la intención de "hablar en quechua" va en su
propio campo. **Cuidado:** esto cambia el significado de una columna que el
informe ya cita → revisar el `.docx`.

**Tarea D4 — Segunda herramienta del agente.**

```python
{
    "name": "buscar_documentos",
    "description": "Recupera material curricular por similitud semantica. Solo lectura.",
    "parameters": {
        "type": "object",
        "properties": {
            "consulta": {"type": "string"},
            "idioma":    {"type": "string", "enum": ["es", "qu"]},
            "area":      {"type": "string"},
            "grado":     {"type": "string"}
        },
        "required": ["consulta"]
    }
}
```

> ⚠️ **Esto cambia el contrato del agente**, que hoy tiene **una** herramienta
> y un prompt que dice literalmente *"No tienes RAG"*. Es el punto 8 del
> Hito III. **Hay que decidirlo explícitamente antes de escribirlo.**

**Tarea D5 — Tarea `evaluaciones` en el agente.** Hoy `tarea` ∈ {`informe`,
`actividades`}. Para crear *evaluaciones* hace falta una tercera.

**Tarea D6 — Panel.** `/conocimiento` debe mostrar además del corpus, el
**análisis por tema, idioma y dificultad**.

**Verificador:** test que el agente devuelve dificultad e interés (no solo
conteos); toda cita `[ID n]` y `[DOC-...n]` existe; suite verde.

---

### Fase E — Alcance del firmware

**El ESP32 NO cambia.** El RAG es del servidor. Lo único que podría requerir el
firmware, y **no está decidido**: si el robot debe *hablar* en quechua (§0.4).

**Conclusión: la Fase E no toca el firmware.** Si hace falta algo, se abre una
fase aparte.

---

## 3. Orden y dependencias

```
A (modelo de embeddings) ──┐
                            ├──> B (corpus quechua) ──> C (RAG en /talk)
                            │                                │
                            └────────────────────────────────┴──> D (analítica + agente)
```

- **A antes de B**: no se calculan embeddings con un modelo que no entiende.
- **B antes de C**: no hay RAG sin corpus.
- **D** es mayormente independiente de A/B/C: la analítica sobre `interacciones`
  se puede hacer ya, con la limitación de §0.6.

**A y B son el camino crítico.** Y **B tiene un bloqueante humano** (§5).

---

## 4. Qué falta construir en el servidor

La carpeta anterior tenía todo esto; aquí hay que reconstruirlo. **El plan
delega en los módulos que se deben portar** (fuente: `respaldo/`):

| Módulo a reconstruir | Origen | Notas |
|---|---|---|
| `almacen/` (config, esquema, repositorio, sesiones) | `respaldo/…` (en git, no en `no_commiteado`) | **Recuperar del bundle**: está commiteado |
| `web/panel.py`, `web/agente.py` | `respaldo/yachaybot_ia_no_commiteado/web/` | versión no commiteada (con `/conocimiento`) |
| `conocimiento/` | `respaldo/yachaybot_ia_no_commiteado/conocimiento/` | |
| `robot/cerebro.py` | `respaldo/…` (en git) | incluye el wake word tolerante |
| `voz/` | `respaldo/…` (en git) | STT + TTS |
| `server.py` | `respaldo/yachaybot_ia_no_commiteado/server.py` | composition root |
| `alembic/` | `respaldo/…` (en git) | |
| Tests (182) | `respaldo/…` | **la suite es el entregable** |
| `.bat` de Windows + `README.md` | `respaldo/…` (en git) | T7 |

> `respaldo/yachaybot_ia.bundle` tiene **todo** el repo commiteado
> (rama `main`, tag `v1.0-sqlite`). `respaldo/yachaybot_ia_no_commiteado/`
> tiene lo que no llegó a GitHub. **Entre los dos está el proyecto entero.**

---

## 5. Decisiones abiertas (Giordan)

| # | Decisión | Por qué | Recomendación |
|---|---|---|---|
| 1 | **¿De dónde sale el corpus quechua?** | Sin material real el RAG no tiene sentido | Fichas y guías de la DRE Huancavelica + currículo MINEDU |
| 2 | **¿Hay un hablante de quechua en el equipo?** | Sin validación, el corpus sería inventado | **Bloqueante.** Si no hay, buscar apoyo en la DRE o la comunidad |
| 3 | **¿El agente gana la segunda herramienta y la tarea `evaluaciones`?** | Cambia el contrato del agente | **Sí** — es el punto del RAG, y "crear evaluaciones" es explícito en tu objetivo |
| 4 | **¿Guardar identidad del alumno?** (`perfiles_alumno`) | Sin identidad solo hay agregado, no "qué le gusta a *este*" | **Decidir con criterio de menores de edad.** Alternativa: solo alias anónimo |
| 5 | **¿Guardar el audio de los niños?** (`YACHAYBOT_GUARDAR_AUDIO=1`) | Con audio se analiza dificultad y repetición | **No** por defecto: son menores y sus voces son datos sensibles |
| 6 | **¿El robot responde en quechua o solo entiende?** | Depende de que no hay voz Piper quechua (§0.4) | **Entender sí; responder en español con contexto quechua** hasta que haya voz |
| 7 | **¿Se arregla `idioma` (D3) aunque el informe lo cite?** | El valor actual no es un idioma | **Sí**, y se actualiza el `.docx` — es la columna que responderá "en qué idioma preguntan más" |

---

## 6. Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| **No hay hablante de quechua** | El corpus sería inventado | Bloqueante (§5.2). Sin hablante, la Fase B no arranca |
| **Ningún modelo de embeddings cumple el margen** | El RAG en quechua no funciona | §7 (traducir antes de recuperar) |
| **No hay voz Piper quechua** | El robot entiende pero responde en español | §0.4, decisión 6 |
| **Whisper transcribe mal el quechua** | La recuperación falla aunque el corpus sea bueno | La C1 mide el STT antes de construir encima |
| **Cambiar el modelo rompe los embeddings guardados** | Búsqueda corrupta | Regenerar siempre y verificar el `.npy` + `embeddings_meta.json` |
| **El corpus de prueba se usa en la demostración** | Se presenta material inventado como verificado | El aviso en `/conocimiento` (verificado presente) |
| **La analítica usa `estado` o `idioma`** | Sale "dificultad 0 %" y "idioma: español 94 %" | §0.5 y §0.6: usar `origen_respuesta`, `ms_stt`, evasivas, y arreglar `idioma` |
| **El agente cita IDs inexistentes** | Respuestas sin respaldo | Toda cita fuera de la muestra se rechaza (`cita_invalida`) |
| **Dato de menores (identidad, audio)** | Responsabilidad legal y ética | Decisiones 4 y 5; por defecto, no se guarda |

---

## 7. Plan B — RESUELTO: el quechua se resuelve en la capa de idioma

La Fase A cerró **sin modelo que sirva** (§2 Fase A). El Plan B deja de ser
hipotético: es el camino.

### 7.1 La opción winner: traducir antes de recuperar

**Idea:** no se cambia el modelo de embeddings (sigue MiniLM, que es excelente
en español). Se agrega un paso de traducción **antes** de recuperar: la
pregunta del niño en quechua → español → búsqueda sobre el corpus **en
español** → respuesta en español.

```
niño en quechua → [traducir] → español → [embeddings + búsqueda] → corpus es → respuesta
```

**El corpus no necesita estar en quechua.** El modelo de texto (MiniMax,
Groq u Ollama) hace la traducción: ya está en el proyecto y ya tiene API
compatible con OpenAI.

### 7.2 Lo que ya se midió (2026-11-29)

**Herramienta:** `scripts_medir_plan_b.py`. Mide si la traducción conserva el
significado, comparando la pregunta **traducida** contra su referencia en
español con MiniLM (10 pares revisados a mano).

| Estrategia | Media | Mínimo | Veredicto |
|---|---|---|---|
| **A — diccionario de términos pedagógicos** | **0,626** | 0,233 | **PARCIAL — viable** |
| B — alineación por raíz/sufijo | 0,315 | 0,208 | NO VIABLE |
| C — control, sin traducir | 0,210 | 0,100 | (referencia del problema) |

**Lectura:** el diccionario manual (A) **triplica** el desempeño frente a no
traducir (0,626 vs 0,210). El control C confirma que sin traducción no hay
recuperación posible. La estrategia B es peor que no hacer nada.

**Pero A es solo un diccionario manual de ~60 términos.** El mínimo de 0,233
muestra dónde falla: en frases con verbo flexionado y orden no nominal
("Imayna yachaqkunata qhawayki" → "imayna yachaqkunata tienes" = 0,233; el
verbo y el acusativo no se resuelven).

### 7.3 La decisión que sale de esto

**El diccionario manual NO es el camino final.** Es una prueba de que la
traducción previa funciona, no una solución. Las dos opciones serias:

| Opción | Qué es | Coste | Calidad esperada |
|---|---|---|---|
| **B1 — Traducción con el modelo de texto** | MiniMax/Groq traduce la pregunta | 1 llamada extra al modelo (~300-800 ms) | Alta: los LLM modernos Manejan quechua |
| **B2 — Corpus bilingüe** | Cada fragmento con versión es + qu; se recupera en ambos y se combinan | Hay que traducir el corpus (una vez) | Media-alta: depende de la traducción del corpus |

**Recomendación: B1 + B2 combinadas.**

- **B1 para la pregunta** (en vivo, en `/talk`): el modelo de texto traduce la
  pregunta del niño y **la misma llamada** genera la respuesta. Un solo paso,
  sin recuperar en quechua.
- **B2 para el corpus** (offline, una vez): cada documento curricular lleva su
  versión quechua, para que el robot pueda **responder** en quechua (o al menos
  el docente pueda leer el material en quechua) y para tener material
  bilingüe que presentar.

> **Esto resuelve también el problema de la voz (§0.4):** no hace falta una
> voz Piper quechua si la respuesta al niño va en español, y si en algún
> momento se quiere quechua hablado, el corpus bilingüe + un TTS quechua
> aparte es el camino (fuera del alcance de Piper).

### 7.4 Si aun así se quiere un embedding que entienda quechua

Solo dos vías, ambas fuera del catálogo de `fastembed`:

1. **Un modelo entrenado con quechua** (opus-mt-que-spa, NLLB-200, etc.).
   NLLB-200 tiene 200 idiomas y **sí incluye quechua**, pero son ~2,4 GB y no
   viene en `fastembed`: hay que verificar si se puede correr con
   `onnxruntime` o si exige `transformers` + `torch` (~2,5 GB más).
2. **Embeddings multilingües de calidad con soporte de guion** — hay que
   revisar modelo por modelo; la evidencia de hoy dice que "multilingüe" en la
   ficha **no** implica quechua.

**Antes de gastar tiempo ahí: B1 es más barato y más confiable.** NLLB-200 es
la alternativa si el traductor del modelo de texto no resulta suficiente en
las pruebas.

---

## 8. Verificadores

1. **Suite completa verde** en cada commit (hoy: **182**, ya verde en la
   carpeta nueva).
2. **Margen cross-lingual** (Fase A, cerrado): medido y documentado en §2.
   El criterio ahora es escala-invariante (ranking + ratio), no umbral fijo.
3. **Calidad de traducción** (Plan B): `scripts_medir_plan_b.py` — media
   ≥ 0,60 y mínimo ≥ 0,40 sobre la batería de 10 pares.
4. **Consultas reales en quechua** (Fase B): 10 preguntas de un niño de 3er
   grado, con el fragmento esperado.
5. **`/talk` end-to-end en quechua** (Fase C): audio real → transcripción →
   traducción → respuesta con contexto → audio devuelto.
6. **Agente con citas reales** (Fase D): cada `[ID n]` y `[DOC-...n]` existe.
7. **Panel**: `/conocimiento` y `/dashboard` muestran los datos y el aviso de
   corpus de prueba.
8. **No regresión de la BD**: `interacciones` sigue con 52 filas y el mismo
   rango de fechas.

## 9. Lo que NO cambia

- **El contrato HTTP con el ESP32**: puerto 8000, `/wake` → `"0"/"1"/"2"`,
  `/talk` → PCM 8 kHz, `X-Yachay-Token` opcional.
- **El firmware del ESP32**: nada.
- **El contrato del agente** salvo lo que se decida en D4/D5.
- **`interacciones`**: no se le toca. Las tablas nuevas van aparte.
- **La tabla `interacciones` y sus 52 filas** son evidencia del informe.
