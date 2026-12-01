# ESTADO — YACHAYBOT (servidor, carpeta limpia)

> **Bitácora viva.** Si se acaba el contexto o se cierra la sesión, la próxima
> sesión empieza leyendo **este archivo**, luego
> `docs/PLAN_LOCAL_OLLAMA.md` (fase actual: 100 % local con Ollama).
> Actualizar al cerrar cada fase.

**Proyecto:** servidor de YACHAYBOT + firmware del robot
**Carpeta de trabajo:** `/home/saminillayuq/Downloads/agentYachayBot`
**Última actualización:** 2026-12-01 (6ª tanda — base limpia + vocabulario quechua)

---

## 0h. ESTADO ACTUAL (2026-12-01): R3 y R2 CERRADAS

> **Lo que sigue son R4 y R5** (la rama `ollama` de la boca del robot y
> del agente). Se leen en `docs/PLAN_LOCAL_OLLAMA.md` §5.

**Commits de esta tanda:**

| Commit | Qué |
|---|---|
| `bc8d548` | Vocabulario quechua del corpus del MINEDU en el clasificador (R3) |
| `5d53a00` | Base única: borrar y recrear con 25 filas (R2) |
| `fad99b9` | El agente responde: el tope de tokens cortaba la respuesta |

**R3 — clasificador temático que entienda quechua. ✅ CERRADA**

- `robot/cerebro.py` gana `CATEGORIAS_QUECHUA`: una lista por área escolar
  (Matemática, Comunicación, Ciencias naturales, Ciencias sociales,
  Convivencia, Lenguas y quechua) con **36 palabras verificadas contra el
  corpus oficial del MINEDU** (`corpus_quechua_minedu.json`).
- No se escriben de memoria: `scripts/extraer_vocabulario_quechua.py` valida
  contra el corpus y sale con exit 0; `test_robot_quechua.py` falla si se
  cuela una palabra inventada.
- El quechua flexiona (`qillqana` / `qillqasqa` / `qillqaq` son la misma
  raíz), así que para texto **ya detectado como quechua** la coincidencia es
  por raíz. En español sigue siendo por palabra completa (el fix EX05 no se
  rompe): "similar" e "intimo" no se colan.
- Los números quechuas (`hayka`, `iskay`, `kimsa`, `nispa`) son marcas de
  idioma: sin ellos, "iskay hayka rurayta" se guardaba como español.

**R2 — base única con 25 filas. ✅ CERRADA**

- Las bases `yachaybot` y `yachaybot_test` se **borraron y recrearon**.
- `yachaybot` tiene **25 filas: 20 en quechua + 5 en español, 0 en "Otros"**
  (antes: 64 filas con 46 en "Otros", el 72 %).
- **Una sola carpeta de datos: `datos/`.** Se borraron `bd/` (3 dumps) y la
  copia SQLite `datos/yachaybot.db` (SHA `54fbc3d4…`, recuperable del ZIP
  de entrega). Respaldo previo en `/tmp/yachaybot_antes_de_borrar.sql`.
- `scripts/preparar_base.py` ahora carga los 25 datos de prueba (ya no
  migra el histórico de la v1).
- El esquema de las tablas **no cambia**.

**El bug que apareció al verificar (arreglado en `fad99b9`):**

`/api/agente` devolvía **502 "respuesta_vacia"** con la base nueva. El
síntoma apuntaba a la clave, pero la API estaba sana:

- MiniMax-M3 usa **2324 tokens de razonamiento** antes de redactar.
- Con `max_tokens=2400` la respuesta llegaba truncada (`finish_reason:
  length`) y **sin cerrar el bloque de razonamiento**; el parser solo
  buscaba `</think>`, así que su segunda regla (descartar lo que quede) se
  comía la respuesta entera.
- Con `max_tokens=8000`: `finish_reason: stop` y respuesta completa.

El parser ahora corta en **cualquier** cierre (`</mm:think>` con ancho
cero también) y distingue "no hay razonamiento" de "razonamiento abierto sin
cerrar" (eso devuelve vacío a propósito: es preferible un 502 a que el
docente lea el razonamiento del modelo).

**Verificado con output real:**

| Qué | Resultado |
|---|---|
| `psql` en `yachaybot` | 25 filas · 20 Quechua + 5 Español · **0 en "Otros"** |
| `/ping` | HTTP 200, `interacciones_guardadas: 25` |
| `/dashboard?dias=0` | HTTP 200, 27 KB, los seis temas en el HTML |
| `POST /api/agente` | HTTP 200, `estado: "borrador"`, 25 consultas con citas `[ID n]` reales |
| Suite | **258/258 verdes** |

**Pendientes fáciles (hechos en esta tanda):** commits, bitácora, plan.

**Lo que NO se hizo (queda para la próxima sesión):**

| # | Qué | Nota |
|---|---|---|
| 1 | **R4** — rama `ollama` en la boca del robot (`server.py`) | `grep ollama server.py` → vacío. Usar `/v1/chat/completions` |
| 2 | **R5** — rama `ollama` en el agente (`web/agente.py`) | hoy usa `/api/chat`, que usa `tool_name` y el proyecto exige `tool_call_id` |
| 3 | Probar el robot **conectado** | `/wake` → `/talk` → audio; luego borrar las filas de la demo y dejar el conteo en 25 |
| 4 | `ESTADO.md` §0g y `docs/PLAN_LOCAL_OLLAMA.md` §5, marcar R2/R3 como hechas | pendiente |

> **Ojo con la demo:** cada `POST /talk` inserta una fila en
> `yachaybot`. Al terminar, borrar las de la demo y verificar que el
> conteo vuelve a **25** (no 52: la base se recreó).

---

## 0g. FASE ACTUAL: 100 % LOCAL con Ollama (2026-11-30, 5ª tanda)

> **El plan de esta fase está en `docs/PLAN_LOCAL_OLLAMA.md`.** Se lee
> PRIMERO. Resumen para no releer todo:

**Decisión de Giordan:** el robot y el agente docente deben funcionar **sin
internet y sin servidor externo**. Se acepta **qwen2.5:3b** como único
modelo local (el 7b no cabe en los 4 GB de VRAM).

**Lo que YA está hecho y verificado:**

| # | Qué | Evidencia |
|---|---|---|
| 1 | **Ollama v0.40.19 instalado SIN sudo** en `~/opt/ollama` | El tarball trae `lib/ollama/cuda_v12/` → no hace falta CUDA del sistema ni root |
| 2 | Servicio levantado | `curl http://127.0.0.1:11434/api/version` → 200 |
| 3 | **`qwen2.5:3b` descargado** | `ollama list` → 1.9 GB; ocupa **2746 MiB / 4096 MiB** de VRAM |
| 4 | Script reproducible | `scripts/instalar_ollama_local.sh` |
| 5 | Suite verde antes de tocar nada | `Ran 208 tests ... OK` |
| 6 | **BUG #1 medido: la escala del audio en el STT local** | ✅ **ARREGLADO (R1)** — `voz/asr_local.py:_a_muestras()` normaliza por **pico**. Mecanismo: la división por 32768 de `faster_whisper/audio.py:69` solo ocurre en `decode_audio()`, que no se ejecuta cuando se pasa un array numpy a `modelo.transcribe()`. El docstring afirmaba una falsedad ("faster-whisper normaliza por su cuenta"). Medido con audio fijo: sin escalar **1/3** detecciones del wake word; con el fix **5/5** frases y 3/3 volumenes. Test: `test_escala_stt.py`. Script: `scripts/medir_wake_local.py`. Detalle: `references/pitfall-escala-stt-local.md` |
| 7 | **El wake word local NO reconocía el nombre** con el audio crudamente escalado | ✅ **ARREGLADO (R1)** — con el fix el nombre transcribe bien ("Yachaybot, qué hora es?"). Antes dependía del rebote al STT remoto (MiniMax): sin internet se caía |
| 8 | **BUG #2 medido: 635 palabras partidas en el corpus quechua** | "S iminchikta" → "Siminchikta". El regex que lo arregla sin tocar el español está en el plan §4. **No bloquea nada hoy** (el corpus quechua no alimenta los embeddings) |
| 9 | **El 3b en quechua degenera en repetición** | `Kulli! Yapuyta rini kawsay, kawsayta imayna sumaqta. Yapuyta rini kawsay, kawsayta imayna sumaqta.` MiniMax no repite. Mitigaciones en el plan §2 |
| 10 | **Whisper en CUDA: 1,35 s vs 5,86 s en CPU** | Necesita `LD_LIBRARY_PATH=~/opt/ollama/lib/ollama/cuda_v12`. Transcribe igual de mal → confirma que el defecto es la escala, no el dispositivo |
| 11 | La boca del robot **no tiene rama `ollama`** | `grep ollama server.py` → vacío. Solo Groq/MiniMax |
| 12 | La rama `ollama` del agente usa `/api/chat` | La ruta `/api/chat` de Ollama usa `tool_name`; el proyecto exige `tool_call_id` (MiniMax da 400 sin él). La ruta `/v1/chat/completions` sí lo usa |

**Respuesta a la pregunta de Giordan ("¿el robot sigue funcionando?"):**
**SÍ.** El contrato HTTP con el ESP32 no se toca. El matiz: para que el
wake word sobreviva sin internet hay que arreglar el bug #1 (hoy el wake
word local está roto y el robot despierta por el respaldo remoto).

**Base de datos — DECIDIDO por Giordan (2026-11-30): una sola carpeta de BD.**
Se **borra y se recrea** la base entera (no se trunca), y **se quita `bd/`**:
`datos/` queda como la carpeta única (log del servidor, bitácora del agente
y respaldos). El plan exacto con el inventario de lo que se borra, las
dependencias que hay que arreglar y el orden de ejecución está en
`docs/PLAN_LOCAL_OLLAMA.md` §6.1. Puntos clave ya medidos:

- `datos/yachaybot.db` (SQLite de la v1, SHA `54fbc3d4…` citado por el
  informe) es **recuperable**: el ZIP de entrega
  `cursoIA/Semana_04/yachaybot_ia.zip` lo trae con **el mismo SHA**
  (verificado byte a byte).
- `bd/` solo tiene 3 dumps versionados; el esquema vive en
  `almacen/esquema.py` + `alembic/`.
- Dependencias que hay que arreglar: `RUTA_BASE_SQLITE`
  (`almacen/config.py:18`), `scripts/migrar_sqlite_a_postgres.py` (se
  borra) y `test_integracion.py` (migra la v1: hay que reescribirlo).
- Las 25 filas: **20 en quechua chanka de Huancavelica + 5 en español**,
  tema escolar de primaria, con el vocabulario del corpus oficial del
  MINEDU.

**Verificador de la base:** `psql -d yachaybot -c "select idioma, tema,
count(*) from interacciones group by 1,2"`

**Nota:** `yachaybot` tiene **64 filas, id máx 92** (52 originales de la v1
+ 12 de la demo del 30-11) hasta que se ejecute R2.

---

## 0e. El robot no despertaba: DOS defectos (2026-11-30, 3ª tanda)

**Síntoma:** el ESP32 decia `Wake: frase ignorada` y el log del monitor no
daba ninguna pista del motivo real.

| # | Qué | Mecanismo | Fix |
|---|---|---|---|
| 1 | `/wake` devolvía **500** | El stdout del servidor apuntaba a un pipe **sin lector** (lo dejó una sesión anterior). Cada `print()` lanzaba `BrokenPipeError`. El firmware, que solo mira el código HTTP, traducía cualquier "no es 200" como **"frase ignorada"**: **el log del monitor mentía** | `registrar_log()` escribe en `datos/servidor.log` y se traga el error. Un log roto no tumba una ruta |
| 2 | El nombre nunca estaba en la transcripción | El ASR de MiniMax (`asr-1.0`) **no reconoce "Yachaybot"**: da `"Ya, che vot"` (medido **8/8** con el audio real del robot) e **ignora el `prompt`**. El filtro no puede aceptar un nombre que no oye | Wake word en **LOCAL** con `faster-whisper` (**5/5** al volumen real del robot, pico 3480); la **pregunta** sigue en **remoto**, que transcribe mucho mejor |

**Verificado con output real:**
- `/wake` con el audio al nivel del robot (pico 3480) → **"2"** en 3/3.
- Ciclo completo: `/wake` → "2" → `/talk` → HTTP 200 con **75 KB** de audio.
- Peticiones reales del ESP32 (`192.168.100.172`): `/wake 200` → `/talk 200`.
- **Suite: 218/218 verdes.** Commit `05d3a77`.

**Dos trampas que casi cuestan la demo:**

1. **El prompt se repite como si fuera la frase del niño.** Con
   `initial_prompt="El nombre del robot es Yachaybot..."`, Whisper devuelve
   `"El nombre del robot es Yachaybot"` en **5 de 6** preguntas medidas, y
   eso se guardaba como si fuera la pregunta del alumno. Por eso
   `voz/asr_local.py` tiene **dos funciones**: `detectar_nombre()` (con
   prompt, solo para despertar) y `transcribir()` (sin prompt, para la
   pregunta).
2. **faster-whisper normaliza el audio solo.** Dividir el PCM por 32768 lo
   deja en silencio y el modelo devuelve alucinaciones (`"Aza que erni
   se"`) en vez del nombre. Se pasa **float32 crudo**.

> **Regla que sale de aquí:** cuando el firmware reporta "frase ignorada",
> puede ser un **500** disfrazado. Antes de culpar al filtro del wake word,
> comprobar el código HTTP real que devuelve el servidor.

---

## 0b. Decisiones de Giordan (2026-11-30) — no re-litigar

1. **El informe `.docx` se deja de lado y se BORRÓ** (`YACHAYBOT_IA.docx`
   fuera del repo y del disco, commit `fdaa1af`). Dejaba de ser útil y
   desviaba el trabajo hacia el documento en vez de hacia el sistema.
   **No se reconstruye ni se actualiza.** Si una tarea parece exigirlo, la
   tarea está mal planteada: preguntar.
2. **`matt.txt` es la fuente de verdad del CÓMO** (versionado, commit
   `a6eea62`). Es la transcripción del taller de Matt Pocock (100 KB ≈ 25K
   tokens: **no la releas completa**). AGENTS.md, MANUAL_SISTEMA.md y la
   skill apuntan a ella. El digest que sí se carga está en la skill
   `ai-driven-development-workflow` → `references/metodologia-matt.md`
   (las 18 reglas que cambian el COMO + la tabla de ahorro de tokens).
3. **El agente docente usa MiniMax. Ollama NO se instala** (decisión
   explícita del 2026-11-30, **REVERTIDA el mismo día por otra decisión**:
   ver §0g y `docs/PLAN_LOCAL_OLLAMA.md` — ahora Ollama SÍ se instala en
   `~/opt/ollama`, sin sudo, y se trabaja hacia 100 % local). MiniMax
   sigue siendo el proveedor por defecto hasta que el local gane en
   calidad. Ollama queda instalado como opción documentada.
4. **Ahorrar tokens**: no re-investigar lo que ya está en `ESTADO.md` o en
   la skill. No re-descubrir el entorno. Plan primero, implementación
   después, y **solo lo suficiente para que funcione**; lo perfecto se
   mejora después.

---

## 0c. Lo que se arregló en la 2ª tanda (2026-11-30)

**El agente docente estaba roto con MiniMax**, no faltaba Ollama:

| # | Qué | Mecanismo | Commit |
|---|---|---|---|
| 1 | El mensaje de la herramienta llevaba `tool_name` en vez de `tool_call_id` | MiniMax responde **400** ("tool id not found"), y el 400 se reportaba como "no se pudo conectar": el síntoma apuntaba a la clave cuando el problema era el formato | `86118ca` |
| 2 | El script de arranque de la v1 forzaba `YACHAYBOT_AGENT_PROVIDER=ollama` | Ollama no está instalado → 503 "Ollama no está instalado" aunque la clave de MiniMax estuviera disponible | `6545dc5` |
| 3 | El script de arranque copiaba `clave.txt` entero a `GROQ_API_KEY` | Con el formato `proveedor=clave` mandaba `minimax=sk-cp-...` como Bearer → **401**, y la variable de entorno anulaba la clave buena | `6545dc5` |
| 4 | `test_datos_prueba` fallaba (preexistente) | Hoy es lunes y el generador deja 0-1 registros los fines de semana: el más reciente quedaba de hace 2 días y el panel (filtro 30 días) no lo veía | `68de16b` |

**Verificado con la API real**, no con dobles:
- `/api/agente` → **HTTP 200**, `estado: "borrador"`, con las citas `[ID 57]`.
- Tool call con `tool_name` → HTTP 400. Con `tool_call_id` → HTTP 200.

**Suite: 206/206 verdes.**

### 0d. El agente fallaba en el navegador: dos bugs distintos (3ª tanda)

**Síntoma reportado:** en la consola del navegador, un 404 y luego varios
503 sobre `api/agente`.

| # | Qué | Mecanismo | Commit |
|---|---|---|---|
| 1 | `/api/agente` devolvía **503 "Ollama no está instalado"** | El default de la ruta estaba **fijado en `"ollama"`**, ignorando `_proveedor_por_defecto()`. Es el **mismo bug** que tenía el arranque por script de la v1: el default del proveedor estaba duplicado en dos sitios | `6f12b9f` |
| 2 | El **404** y los 503 en el navegador | El servidor llevaba **13 minutos corriendo con el código viejo** (arrancó a las 09:21; el commit fue a las 09:34). Los 503 eran del bug 1; el 404 era de esa versión, que no tenía la ruta bien registrada | reiniciar el servidor |

**Verificación con el servidor real** (arrancado en el 8000, no con el test
client):
- `GET /ping` → `"proveedor_agente": "minimax"`, `"stt": "minimax"`
- `POST /api/agente` por HTTP → **200**, `estado: "borrador"`, 5 consultas de
  matemática con las citas `[ID n]`
- En el navegador: única petición de red `"/api/agente -> 200"`. Sin 404, sin 503.

> **Regla que sale de aquí:** un error en el navegador puede ser el
> **servidor viejo**. Antes de buscar un bug en el código, comparar la
> hora de arranque del proceso con la del último commit
> (`ps -o lstart= -p <pid>` y `git log -1 --format=%cd`).

---

## 0f. Windows queda fuera: los `.bat` del servidor se BORRARON (4ª tanda)

**Decisión de Giordan (2026-11-30):** el desarrollo es **solo en Linux**.
"Que no nos confundamos y mantengamos mejor el contexto."

**Borrados (repo del servidor):** `1_INSTALAR.bat`,
`1b_PREPARAR_BASE.bat`, `2_ARRANCAR.bat`, `3_PROBAR.bat`,
`4_ABRIR_DASHBOARD.bat`, `5_ABRIR_FIREWALL.bat`, `6_ARRANCAR_AGENTE.bat`,
`7_PROBAR_AGENTE.bat` y `scripts/escribir_bat.py`.

**NO se tocaron los del firmware** (`CONF_ESP32_ROBOT/build.bat` y
`flash.bat`): ese repo tiene git propio y su propio ritmo. Siguen ahí.

**También se reescribieron** `README.md`, `MANUAL_SISTEMA.md` y
`README_AGENTE.md` con el flujo Linux real (venv, `.venv/bin/python`), y se
quitaron las referencias al firewall de Windows y a los `set VAR=valor`.

> **Regla:** no volver a proponer scripts de Windows, ni reconstruirlos, ni
> mencionarlos como alternativa. Todo el flujo va por comandos de Linux.

### `bd/` SE BORRA: ahora hay una sola carpeta de BD (decisión del 2026-11-30)

**La premisa de esta sección cambió.** Antes `bd/` y `datos/` eran
carpetas distintas con funciones distintas (`bd/` = dumps SQL versionados,
`datos/` = log + bitácora + SQLite). **Giordan decidió (2026-11-30,
5ª tanda): una sola carpeta de BD.** Se borra `bd/` y la base se borra y
se recrea. Ver `docs/PLAN_LOCAL_OLLAMA.md` §6.1 (inventario, dependencias
y orden de ejecución).

Lo que se conserva de la v1 y cómo se recupera:

| Se borra | Se recupera de |
|---|---|
| `datos/yachaybot.db` (SQLite, SHA `54fbc3d4…`) | El ZIP de entrega `cursoIA/Semana_04/yachaybot_ia.zip` lo trae con **el mismo SHA** (verificado) |
| `datos/yachaybot.db-shm`, `-wal` | con el `.db` |
| `bd/*.sql` (3 dumps) | El esquema vive en `almacen/esquema.py` + `alembic/`; los datos de la v1 ya no se necesitan |

Lo que se **conserva** y se muda a la carpeta única: `datos/servidor.log`
y `datos/agente_ejecuciones.jsonl`.

> **Regla:** antes de ejecutar R2, hacer `pg_dump -d yachaybot >
> /tmp/yachaybot_antes_de_borrar.sql` por si acaso (no se versiona). Y
> **parar el servidor** antes de borrar: el `server.py` estaba corriendo
> (PID 178579) y tiene la base abierta.

**Sí se borró** la base PostgreSQL muerta `yachaybot_demo_t7` (51 filas,
nadie la usaba; respaldo en `/tmp/demo_t7_respaldo.sql`).

---

## 0. Estado de la demo (2026-11-30, lo último)

**Suite: 203/203 verdes.** Árbol limpio, 3 commits nuevos (`af13347`,
`a88a616`, `cff6e72`).

**Lo que quedó arreglado para que la demo funcione:**

| # | Qué | Estado |
|---|---|---|
| 1 | El robot habla con **MiniMax** cuando no hay clave de Groq (antes: mudo) | ✅ `cff6e72` |
| 2 | El **STT** elige el proveedor que tenga clave (antes: 401 → audio de 0 bytes) | ✅ `cff6e72` |
| 3 | **Wake word**: MiniMax ASR transcribe "Yachaybot" como **"Ya che vot"** y el filtro no lo aceptaba → `/wake` devolvía "0" → **el robot nunca despertaba** | ✅ `af13347` |
| 4 | **El razonamiento en inglés se leía al niño**: MiniMax cierra el `<think>` como `</mm:think>` (ancho cero), el parser solo buscaba `</think>` → 827 KB de audio con "Let's answer..." | ✅ `a88a616` |
| 5 | `max_completion_tokens` 256 → 2048 para MiniMax (con 256 la respuesta llegaba vacía) | ✅ `a88a616` |
| 6 | `test_pipeline_robot.py`: pipeline real de punta a punta, **escribe en `yachaybot_test`** (nunca en producción) | ✅ `cff6e72` |

**Medido hoy (no heredado):**

- Latencia de texto: **M2.5-highspeed 1,3–2,4 s** vs **M3.1-Flash 13,5 s** en
  quechua. Default: M2.5-highspeed.
- El ASR de MiniMax (`asr-1.0`) **ignora `language`**: da lo mismo con `es`,
  `qu`, `auto` o sin el parámetro. Se quitó `language=es` forzado.
- Piper **mete ruido aleatorio** en cada síntesis: el mismo texto produce un
  audio distinto (4/4 hashes únicos). Con `noise_scale=0` la salida es
  determinista. Se pone a cero **solo en los tests**.
- Detección de quechua real (`detectar_idioma`): ahora distingue
  **"Quechua"** (la frase es quechua) de **"Quechua solicitado"** (la
  intención) de **"Español"**. Antes solo había intención.

**Lo que NO se pudo verificar en esta máquina (importante):**

- **Quechua de verdad de punta a punta.** Piper no tiene voz quechua
  (catálogo de 30 idiomas, ninguno quechua), así que el audio sintetizado de
  "Puka wasi rikuni" es español y el ASR devuelve basura en árabe o
  devanagari. Lo verificado es: la **detección** funciona, la **traducción**
  funciona (media 0,559 vs 0,287 del control) y el **pipeline** atraviesa
  completo. Lo que falta es **audio quechua real** → un hablante.
- El parámetro `language` del ASR no sirve para forzar quechua: se probó.

**Punto de riesgo conocido:** con el ASR de MiniMax, la transcripción de
"Yachaybot" es "Ya che vot" y la de una frase con voz quechua es arbitraria.
El wake word ya acepta la forma real; si en la demo el robot no despierta,
la primera pregunta es **qué transcribió el ASR** (sale en el log del
servidor: `[wake] '...' -> ...`).

---

## 1. Estado en una frase

El **firmware del ESP32 está terminado** (Fases 0-3 cerradas, commits
`c5698c0`…`f9a8102`). El **servidor se está reconstruyendo en esta carpeta**
desde cero: la carpeta anterior `yachaybot_ia` fue eliminada por decisión de
Giordan y su contenido está respaldado en `respaldo/`. La **Fase A del RAG**
(modelo de embeddings que entienda quechua) está en medición.

---

## 2. Qué se hizo en esta sesión (2026-11-29)

| # | Qué | Estado | Evidencia |
|---|---|---|---|
| 1 | **Restaurada la carpeta `yachaybot_ia`** desde la papelera | ✅ hecho, luego eliminada por decisión de Giordan | Estaba en `~/.local/share/Trash/files/yachaybot_ia (1)`, borrada 02:22 |
| 2 | **Verificada la suite del proyecto viejo**: 182 pruebas verdes | ✅ | `Ran 182 tests ... OK` |
| 3 | **Respaldada la BD**: 3 dumps SQL + bundle git + código no commiteado | ✅ | `bd/`, `respaldo/` |
| 4 | **Verificado que el dump restaura las 52 filas** | ✅ | restaurado en base temporal → 52 filas → base borrada |
| 5 | **Eliminada la carpeta vieja** (decisión de Giordan) | ✅ | `~/Downloads/8voCICLO/IA/bot/PROYECTO_YACHAYBOT/` ya solo tiene `cursoIA/` |
| 6 | **Medido el modelo de embeddings actual**: NO entiende quechua, ranking invertido | ✅ | §0.3 del plan |
| 7 | **Verificado que Piper no tiene voz quechua** | ✅ | §0.4 del plan (catálogo oficial, 30 idiomas) |
| 8 | **Auditado el corpus de prueba**: 4 textos rotos, 1 724 palabras | ✅ | §0.7 del plan |
| 9 | **Auditada la BD**: `estado` es 100 % "Respondida"; `idioma` guarda intención, no idioma | ✅ | §0.5 y §0.6 del plan |
| 10 | **Reconstruido el entorno Python** (`.venv` con fastembed 0.9.1, scikit-learn 1.9.1) | ✅ | `scripts_verificar_entorno.py` |
| 11 | **Escrito `scripts_medir_embeddings.py`** (batería de pares quechua↔español) | ✅ | 4 modelos medidos |
| 12 | **Plan reescrito** con los hallazgos verificados | ✅ | `docs/PLAN_RAG_QUECHUA.md` |
| 13 | **Reconstruido el servidor en esta carpeta** (proyecto commiteado + no commiteado del respaldo) | ✅ | **182 pruebas verdes**, 13 rutas, `/ping` 200 |
| 14 | **Restaurado `datos/yachaybot.db`** del ZIP original | ✅ | SHA-256 `54fbc3d4…` = el que cita el informe |
| 15 | **Fase A medida y CERRADA: ningún modelo entiende quechua** | ✅ | 4 modelos medidos, ver abajo |
| 16 | **Plan B medido: traducir antes de recuperar funciona** | ✅ | `scripts_medir_plan_b.py`, media 0,626 vs 0,210 |
| 17 | **Clave de MiniMax repuesta y verificada en vivo** | ✅ | `scripts/probar_minimax.py` → HTTP 200 |
| 18 | **Inventario de fuentes del corpus + material oficial descargado** | ✅ | 5 Rimana (quechua chanka, 240 pág. c/u) + PER Huancavelica |
| 19 | **190 páginas de quechua chanka oficial extraídas y validadas** | ✅ | `scripts_extraer_quechua.py` → `corpus_quechua_minedu.json` |
| 20 | **⚠️ La batería del Plan B tenía la verdad de referencia FALSA** | ✅ | `scripts_verificar_referencia.py` + Wiktionary |
| 21 | **Plan B re-medido con la referencia corregida** | ✅ | `scripts_medir_plan_b_final.py` → modelo 0,559 / dicc. 0,483 / control 0,287 |

---

## 2b. Fase A: resultado definitivo (2026-11-29)

**Ninguno de los 4 modelos de `fastembed` disponibles entiende quechua.**

| Modelo | Dim | gap cruzado | gap mono (es) | ratio | Veredicto |
|---|---|---|---|---|---|
| `multilingual-e5-large` | 1024 | **+0,015** | 0,150 | 0,10 | ❌ |
| `paraphrase-multilingual-mpnet-base-v2` | 768 | −0,002 | 0,730 | −0,00 | ❌ |
| `paraphrase-multilingual-MiniLM-L12-v2` (el actual) | 384 | −0,113 | 0,667 | −0,17 | ❌ |
| `potion-multilingual-128M` | 256 | −0,215 | 0,612 | −0,35 | ❌ |

**Conclusión:** se **mantiene** MiniLM. El problema no es la calidad del
embedding (los 4 son excelentes en español) sino que **"multilingüe" en la
ficha del modelo no significa "quechua"**. El quechua se resuelve en la capa
de idioma: **traducir antes de recuperar** (Plan B).

⚠️ **Trampa de la batería:** la primera versión comparaba `passage:` contra
`query:` y daba falsos rechazos (todas las similitudes entre 0,79 y 0,86).
En E5 los prefijos ocupan regiones distintas del espacio vectorial. La
batería correcta usa **prefijo simétrico** + control en español + criterio
escala-invariante (ranking + ratio), no umbral fijo.

**Plan B medido** (`scripts_medir_plan_b.py`, 10 pares revisados a mano):

| Estrategia | Media | Mínimo | Veredicto |
|---|---|---|---|
| Diccionario manual (~60 términos) | **0,626** | 0,233 | PARCIAL — viable |
| Alineación por raíz/sufijo | 0,315 | 0,208 | no viable |
| Control, sin traducir | 0,210 | 0,100 | (el problema) |

**Recomendación: B1 + B2.** El modelo de texto (MiniMax/Groq) traduce la
pregunta del niño y genera la respuesta en la misma llamada; el corpus se
hace **bilingüe** (es + qu) para que el material quechua exista sin depender
de una voz Piper quechua (que no existe).

---

## 2c. Corpus: el material oficial EXISTE y ya está descargado (2026-11-29)

**La decisión 1 ("¿de dónde sale el corpus?") estaba mal planteada: el
material estaba disponible y nadie lo había buscado.** Inventario real,
con acceso verificado:

| Fuente | Qué es | Acceso | Estado |
|---|---|---|---|
| **Rimana 1-5** (Comunicación, quechua chanka) | Texto oficial de lectura MINEDU, 240 pág. c/u | Drive (índice `recursoseib`) | ✅ **5 PDF descargados** (`fuentes_corpus/`) |
| **PER Huancavelica** | Proyecto Educativo Regional, 73 pág. | `cdn.www.gob.pe` | ✅ descargado |
| **Recursos EIB** (`sites.google.com/view/recursoseib`) | índice de EDA/FDA por nivel y lengua | Google Sites | ✅ accesible |
| **UGEL Tayacaja** (`gob.pe/institucion/ugeltayacaja`) | oficiales y publicaciones | `gob.pe` | ✅ accesible |
| **DRE Huancavelica** | banco de fichas de refuerzo (Drive) | `drehuancavelica.gob.pe` | ✅ accesible |
| Currículo Nacional 2016 | currículo base | `minedu.gob.pe/curriculo/pdf/` | ⚠️ **403 CloudFront** |
| Repositorio MINEDU | fichas, guías, diccionarios | `repositorio.minedu.gob.pe` | ⚠️ **403 CloudFront** |

> **Trampa:** `minedu.gob.pe` y `repositorio.minedu.gob.pe` devuelven **403 de
> CloudFront** a `curl` aun con User-Agent de navegador y todos los
> `Sec-Ch-Ua`. **No es la red: es un WAF.** Los mismos archivos sí bajan
> por `cdn.www.gob.pe` (que sí sirve) o por los enlaces de Drive del
> índice EIB.

**Extraído y validado:** `scripts_extraer_quechua.py` → **190 páginas de
lectura en quechua chanka, 213 640 caracteres**, en
`corpus_quechua_minedu.json`. Cada página conserva su procedencia
(archivo + número de página) para poder citarla. Contenido real, por
ejemplo: *"Kay R imana qillqana maytuqa, kikin llaqta imayna pacha
qawasqanpi hapipakuspan, kusisqalla llamkaspa yachayniyki…"* y las
lecturas clave del Currículo (*"Yachay haypana: S aramanta tikrasqa
mikuykuna llaqta"*, con sus competencias y contenidos).

**Lo que falta para la Fase B:** material de **primaria** (los Rimana
descargados son de secundaria) — está en el mismo índice EIB, en las
EDA/FDA por nivel.

---

## 2d. ⚠️ La batería del Plan B tenía la verdad de referencia FALSA

**Este hallazgo corrige una conclusión del plan.** Los 10 pares
quechua/español estaban "traducidos a mano" y **varios eran incorrectos**.
Verificados contra Wiktionary en español:

| Quechua | Referencia de la batería | Realidad |
|---|---|---|
| `mikhuyanqui` | "Como te lavas las manos" | **`mikhuy` = COMER** |
| `yachayta` | "Cuantos años tienes" | **`yachay` = SABER** (año = `wata`) |
| `simita` | "el camino bonito" | **`simi` = BOCA/LENGUA** (camino = `ñan`) |
| `pachaq` | "una manzana en el mercado" | **`pacha` ≠ manzana** |
| `wasi`/`puka`/`llaqta` | casa roja / pueblo | ✅ correctos |

**El diccionario manual ganaba porque estaba trucado a mano para encajar
con esas referencias** (mapeaba `simita → camino` siendo `simi` la nariz).
Media real del diccionario: **0,483**, no 0,626.

**Plan B re-medido con la referencia corregida**
(`scripts_medir_plan_b_final.py`, prompt corto para evitar el corte de
tokens de MiniMax):

| Estrategia | Media | Mínimo | Ventaja sobre el control |
|---|---|---|---|
| **B1 — modelo (MiniMax-M2.5-highspeed)** | **0,559** | 0,295 | **+0,272** |
| A — diccionario manual corregido | 0,483 | 0,176 | +0,195 |
| C — control, sin traducir | 0,287 | 0,146 | — |

**Tres consecuencias:**

1. **El modelo gana al diccionario.** B1 es la estrategia; el diccionario
   manual es prueba de concepto, como ya se sospechaba.
2. **La ventaja real es +0,272, no +0,416.** Casi la mitad del margen
   medido antes era artefacto de la batería.
3. **El modelo NO cumple el criterio del plan** (media ≥ 0,60, mín ≥ 0,40):
   0,559 / 0,295. **Pero el criterio es el que está mal**: la similitud
   coseno entre dos frases en español mide si se *parecen*, no si la
   traducción es *correcta*. "Ver un animal joven" puntúa 0,24 frente a
   "Quiero ver un animal pequeño" siendo una traducción **correcta**.
   Hace falta un criterio semántico real, o el juicio del hablante (§6.2).

**Regla que sale de aquí:** toda verdad de referencia de una batería debe
**verificarse contra una fuente externa** antes de usarse como criterio de
aceptación. `scripts_medir_plan_b2.py` ahora **falla** si una palabra de
la batería no tiene fuente verificada.

**PITFALL nuevo — MiniMax razonamiento:** `MiniMax-M3` mete su
razonamiento en `content` entre `<think>` y `</think>`, y con
`max_completion_tokens` bajo la respuesta sale **vacía**
(`finish_reason: length`). La primera medición dio 0,322 por leer el
razonamiento en vez de la respuesta. Con el parser correcto y el prompt
corto (`"Traduce del quechua (chanka, Peru) al espanol. Solo la
traduccion."`, `max_completion_tokens: 4096`): 0 respuestas vacías,
`finish_reason: stop` en todas.

---

## 3. Los hallazgos que cambian el plan

Todos medidos hoy, no heredados. Detalle en `docs/PLAN_RAG_QUECHUA.md` §0.

| # | Hallazgo | Consecuencia |
|---|---|---|
| 0.1 | La carpeta anterior **estaba en la papelera**, no borrada | Por eso "la BD no se encontraba" |
| 0.3 | `paraphrase-multilingual-MiniLM-L12-v2` **no alinea quechua con español**, y el ranking está **invertido** (correcto 0,036 < incorrecto 0,150) | **Fase A bloqueante** |
| 0.4 | **Piper no tiene voz quechua** (30 idiomas, ninguno quechua) | El robot no puede hablar quechua con Piper |
| 0.5 | `estado` = **100 % "Respondida"** (52/52) | **La dificultad NO se mide con `estado`** → usar `origen_respuesta`, `ms_stt`, evasivas |
| 0.6 | `idioma` guarda "Quechua solicitado" (3 filas), no un idioma | **"En qué idioma preguntan más" hoy es imposible** → separar idioma de intención |
| 0.7 | Corpus de prueba: 4 textos rotos (`actividadThrough`, `laFluid`, `losTankes`, `again`), 1 724 palabras | Corpus demasiado pequeño + texto que hay que arreglar |
| 0.8 | `IDIOMA_STT = "es"` | El quechua sale mal transcrito antes de llegar a ninguna parte |

---

## 4. Estructura de la carpeta

```
agentYachayBot/
├── bd/                    dumps SQL de la base (esquema / datos / completo)
├── respaldo/              respaldo del proyecto viejo (NO se versiona)
├── fuentes_corpus/        PDF oficiales del MINEDU, 198 MB (NO se versiona)
├── CONF_ESP32_ROBOT/      firmware (git propio, 8 commits, Fases 0-3 cerradas)
├── docs/PLAN_RAG_QUECHUA.md        plan de la fase actual
├── docs/PRD_HITO_II.md, docs/KANBAN_HITO_II.md, docs/PLAN_UNIDAD_III.md
├── registros/             binarios buenos + hash + log del monitor
├── MANUAL_SISTEMA.md      manual del sistema (qué es y cómo se levanta)
├── scripts_medir_embeddings.py      batería de pares quechua↔español
├── scripts_medir_plan_b*.py         Plan B: diccionario / modelo / final
├── scripts_verificar_referencia.py  comprueba la batería contra Wiktionary
├── scripts_extraer_quechua.py       extrae el corpus de los PDF del MINEDU
├── .venv/                 Python 3.14 + fastembed + scikit-learn
└── ESTADO.md              este archivo
```

> **Todo esto vive en la rama `principal`** del repositorio remoto
> `SamiIllayuq-web/yachayBot.git`. `main` es el Hito II y queda intacto
> (el informe cita su SHA-256).

**Falta reconstruir en el servidor:** `almacen/`, `web/`, `conocimiento/`,
`robot/`, `voz/`, `alembic/`, `server.py` y los tests (182). Todo está en
`respaldo/`. Ver §4 del plan.

---

## 5. Estado por fase

| Fase | Qué | Estado |
|---|---|---|
| **Firmware 0** | baseline, git, portabilidad | ✅ CERRADA (`c5698c0`) |
| **Firmware 1** | módulos por driver | ✅ CERRADA (`63a167e`) |
| **Firmware 2** | umbrales de voz + wake word del servidor | ✅ CERRADA (`10fea4f` + `1e67768`) |
| **Servidor** | reconstruido en esta carpeta, 182 pruebas verdes, 13 rutas | ✅ **ARMA Y VERIFICADO** |
| **A** | modelo de embeddings que entienda quechua | ❌ **CERRADA SIN SOLUCIÓN** — ningún modelo sirve; se mantiene MiniLM |
| **B** | corpus curricular bilingüe (es + qu) | ⬜ bloqueada: falta hablante (§6.2) |
| **C** | quechua en `/talk` (traducir → recuperar → responder) | ⬜ depende de B |
| **D** | analítica + segunda herramienta del agente | ⬜ mayormente independiente — **puede empezar ya** |
| **E** | firmware para quechua | ⬜ no hace falta (Piper no tiene voz quechua) |

---

## 6. Decisiones abiertas (Giordan)

| # | Decisión | Estado |
|---|---|---|
| 1 | **¿De dónde sale el corpus?** | ✅ **RESUELTO** — material oficial MINEDU (quechua chanka) ya descargado y extraído (§2c). Falta el de **primaria** |
| 2 | **¿Hay hablante de quechua?** | ⬜ **SIGUE BLOQUEANTE** — y ahora es **más urgente**: sin él no hay forma de validar ni el corpus ni las traducciones (§2d) |
| 3 | **¿El agente gana `buscar_documentos` + tarea `evaluaciones`?** | ⬜ abierto — recomendado sí |
| 4 | **¿Se guarda identidad del alumno?** | ✅ **DECIDIDO por Giordan: sí** ("guardaremos la identidad de los alumnos que interactuen"). Es dato de menores: se implementa como **alias anónimo**, no nombre real |
| 5 | **¿Se guarda el audio?** | ✅ **DECIDIDO por Giordan: no, solo texto.** Ya es el comportamiento actual (`YACHAYBOT_GUARDAR_AUDIO=0` por defecto) |
| 6 | **¿El robot responde en quechua o solo entiende?** | ⬜ abierto — sin voz Piper quechua, se recomienda entender sí y responder en español |
| 7 | **¿Se arregla la columna `idioma` aunque cambie lo que dice el informe?** | ⬜ abierto — recomendado sí |

---

## 7. Reglas de trabajo

- **No salir de esta carpeta.** El servidor se rehace aquí.
- **El ESP32 no se toca** en la fase del RAG. Contrato HTTP intacto.
- **Verificar con output real**: conteos de la BD, códigos HTTP, suite verde.
  "Debería funcionar" no es evidencia.
- **Guardar el estado ANTES de que se agote el contexto** (este archivo).
- **Una pregunta de diagnóstico pide una RESPUESTA, no código.**
- Si algo "no funciona" después de reiniciar: **Ctrl+Shift+R primero** (cache).

---

## 8. Cómo retomar

```bash
cd /home/saminillayuq/Downloads/agentYachayBot
python3 scripts_verificar_entorno.py     # qué está instalado
.venv/bin/python scripts_medir_embeddings.py   # Fase A: medir los 3 modelos
```

- Plan de la fase: `docs/PLAN_RAG_QUECHUA.md`
- Bitácora del firmware: `CONF_ESP32_ROBOT/ESTADO.md`
- Respaldo del proyecto viejo: `respaldo/`
