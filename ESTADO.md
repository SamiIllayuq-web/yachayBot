# ESTADO — YACHAYBOT (servidor, carpeta limpia)

> **Bitácora viva.** Si se acaba el contexto o se cierra la sesión, la próxima
> sesión empieza leyendo **este archivo**, luego
> `docs/PLAN_LOCAL_OLLAMA.md` (fase actual: 100 % local con Ollama).
> Actualizar al cerrar cada fase.

**Proyecto:** servidor de YACHAYBOT + firmware del robot
**Carpeta de trabajo:** `/home/saminillayuq/Downloads/agentYachayBot`
**Última actualización:** 2026-12-07 (9ª tanda — lo que dejó la sesión que se apagó)

> **Cómo retomar sin gastar tokens:** lee esta §0l, luego la skill
> `ai-driven-development-workflow`, y **NO** releas `matt.txt` completo
> (son ~25K tokens; el digest de las 18 reglas ya está en la skill
> → `references/metodologia-matt.md`). Leer `matt.txt` antes que este
> archivo gastó ~70 KB de contexto en la sesión del 07-dic para nada.

---

## 0l. ESTADO 2026-12-07: sesión interrumpida + dos bugs reales (9ª tanda)

**Suite: 268/268 verdes** (medido 07-dic, 53,9 s). La §0k decía 263: hay
5 tests nuevos sin documentar.

### Lo que se commitó en esta tanda (WIP, a propósito)

La sesión del 05-dic se apagó a las 01:48 con 7 scripts de medición sin
commitear. **Lo no commiteado es lo único que se pierde**, así que se
commitean etiquetados como WIP, separados por incremento:

| Commit | Qué | Estado |
|---|---|---|
| `0eb2537` | Batería del modelo local: `medir_modelo_local.py`, `diagnostico_citas_locales.py`, `medir_citas_3b.py` | WIP: **nunca ejecutados**, resultados no escritos |
| `074716f` | RAG quechua contra quechua: `medir_embeddings_quechua.py`, `medir_limpieza_quechua.py`, `comparar_extraccion_minedu.py`, `medir_rag_quechua.py` | WIP: **nunca ejecutados**, resultados no escritos |

Los 7 compilan (`py_compile`) y **ninguno escribe en producción** (los que
tocan el repositorio solo llaman `muestra()` / `conteo_por_tema()` /
`resumen()`).

### ⚠️ Los 4 scripts del 05-dic NO se ejecutaron: sus resultados se perdieron

Su docstring explica el método, pero **la conclusión que buscaban no
existe en ningún archivo**. No re-descubrirlos: ejecutarlos es el trabajo
pendiente (R9 del kanban).

### BUG A — `VOZ_CARGADA_QUECHUA` nunca se inicializa (`NameError`)

**Mecanismo:** `server.py:957` define `VOZ_CARGADA = None`, pero
`VOZ_CARGADA_QUECHUA` **no se inicializa en ninguna parte**. Se usa en
`server.py:1038` (`global`), `:1041` (`if VOZ_CARGADA_QUECHUA is None`) y
`:1044`. La primera síntesis **en quechua** lanza `NameError`.

**Consecuencia medida en el log del 12-06:**
`Piper en memoria fallo (name 'VOZ_CARGADA_QUECHUA' is not defined). Se
usara el modo compatible.` → ese `except` (`:1166-1168`) pone
`PIPER_LIB_OK = False` **de forma permanente**: a partir de ahí TODA
síntesis (también en español) cae a `sintetizar_lento()`.

**Fix:** una línea junto a `server.py:957`:
`VOZ_CARGADA_QUECHUA = None`. Con TDD: el test debe sintetizar quechua
**dos veces** y afirmar que la segunda no repite el `NameError`.

### BUG B — el robot "despertaba pero no respondía": el STT de la pregunta daba 402

**No es el firmware: build y flash estaban bien.** Evidencia del log del
12-06 (5 intentos, filas 187-191):

```
[wake] 'Hola, Yachaybot.' -> ACTIVADO | subida=115 ms, STT=2227 ms
[<-] Pregunta: 122880 bytes (3.84 s)
[oreja] El STT fallo: 402 Client Error: Payment Required .../v1/speech_to_text
[oreja] '' (1536 ms)
[silencio] No se encontro una pregunta valida.
[datos] Interaccion registrada con ID 187.
```

El **wake word es local** y funciona (`'Yachaybot.' -> ACTIVADO`), por eso
el robot despierta. La **pregunta** va a MiniMax, que devuelve **402 Payment
Required** (cuota agotada) → transcripción vacía → `[silencio]`. El robot
oía el nombre y luego callaba.

**Fix, sin código:** `YACHAYBOT_STT_PROVIDER=local` (ya existe la rama,
`server.py:631`). `faster_whisper 1.2.1` está instalado. **Ojo:** el log
del 12-06 trae `[wake] El STT local fallo (sin whisper); se usa el
remoto.` en la línea 3775 — hay que verificar por qué el modo local falló
esa vez antes de darlo por bueno.

### Base de producción: 30 filas, no 25 (5 de basura del 12-06)

`select count(*), min(id), max(id)` → `30 | 159 | 191`. Las 25 buenas
(159-183) están **intactas**. Las 5 sobrantes (187-191) son del 12-06
14:39-14:40, todas `(sin transcripcion)`, `Español/Otros`: son los 5
intentos fallidos del BUG B.

`scripts/limpiar_demo.py` conserva las 25 más antiguas por fecha, así que
borraría exactamente esas 5. **NO se ejecutó: es destructivo sobre
producción y la decisión es de Giordan.**

### Lo que YA NO está bloqueado

**El driver de NVIDIA carga.** `/dev/nvidia0`, `/dev/nvidiactl`,
`/dev/nvidia-modeset` presentes; `nvidia-smi` → `RTX 3050 Laptop GPU,
4096 MiB, 0 MiB usados`. El bloqueo §0k/§0j (módulo compilado para otro
kernel) **está resuelto**. Ollama responde (`0.40.19`).

### ❌ Corrección a Giordan: el RAG NO está conectado al robot ni al agente

Giordan reportó el 07-dic que "todo ya funciona en local con ayuda del RAG
y embeddings". **Medido, eso no es cierto todavía:**

| Dónde | ¿Usa embeddings? | Qué usa de verdad |
|---|---|---|
| `/talk` (robot) | ❌ | `buscar_respuesta_quechua_validada` (`robot/cerebro.py:432`) = **diccionario de 10 frases fijas** por texto normalizado. No hay vectores. |
| `/api/agente` (docente) | ❌ | `web/agente.py` **no importa `conocimiento` en absoluto** (grep vacío). Solo `resumir_historial` sobre la base. |
| Panel `/conocimiento` | ✅ | `web/panel.py` sí usa `conocimiento.servicio` → búsqueda semántica real. |

Además, el corpus que carga `conocimiento/nucleo.py:39` es
`conocimiento/datos/corpus_prueba.json` (**14 KB de contenido de prueba,
con su propio aviso de "no es material oficial"**), **no** el corpus
MINEDU de 213 640 caracteres (`corpus_quechua_minedu.json`, 190 páginas de
quechua chanka) ni sus embeddings.

Es decir: **lo local y el motor de embeddings existen y están verificados
por separado, pero el cable de `/talk` y `/api/agente` al RAG no está
tendido.** Los 4 scripts WIP del commit `074716f` son precisamente los que
miden si ese cable puede tenderse.

### Sobre reemplazar el 7b → MEDIDO: quedarse con el 3b

Los dos siguen instalados (`qwen2.5:7b` 4,7 GB, `qwen2.5:3b` 1,9 GB). La
batería del commit `0eb2537` **ya se ejecutó** (07-dic, GPU libre):

| | 3b | 7b |
|---|---|---|
| Español (agente) | 5,5-7,5 s · 15-20 tok/s | 20 s · 9 tok/s |
| Español (matemática) | **correcto**, paso a paso | correcto, más verboso |
| **Quechua (robot)** | ❌ mezcla hausa/árabe | ❌ **igual de roto**, y con REPETICIÓN |
| **Quechua (matemática)** | ❌ responde en inglés: "I don't understand the language" | ❌ hausa + repetición |

**Los dos fallan en quechua y el 7b es 2-4× más lento.** El 7b NO mejora
la comprensión del quechua: lo que hace es producir más texto roto. La
decisión de §0i se confirma con la GPU ya funcionando: **seguir con el
3b**.

### ❌ El RAG quechua NO funciona con embeddings (medido)

Los 4 scripts del commit `074716f` se ejecutaron el 07-dic. Resultado
contundente:

| Medición | Embeddings | TF-IDF |
|---|---|---|
| Intra-quechua, consultas del corpus (96 fragmentos) | top1 33 | **top1 33 (100 %)** |
| **Consultas reales de niños** (16 evaluables) | **top1 4 (25 %)** | — |
| RAG por LECTURA (237 fragmentos, tolerancia ±1 página) | **top1 28 %**, top3 49 | — |
| Cross quechua↔español | media 0,344 · mín 0,188 | control es-es 0,814 |

**Lectura:** los embeddings recuperan bien cuando la consulta es un
fragmento del propio corpus, y **fallan con preguntas reales de niños**
(25 %). TF-IDF le gana en este corpus. La conclusión del script es
explícita: *"La recuperacion quechua NO funciona: hace falta la capa de
traduccion antes de recuperar (el Plan B)"*.

**Consecuencia para el plan:** la Fase A (ningún modelo alinea quechua) se
extiende: tampoco funciona quechua contra quechua con preguntas reales. El
RAG quechua **no es viable hoy** con el modelo de embeddings actual
(`paraphrase-multilingual-MiniLM-L12-v2`). Tender el cable del RAG a
`/talk` y `/api/agente` **no serviría de nada** mientras el recuperador
acierte el 25 % de las preguntas.

### Limpieza del corpus: las reglas medidas NO limpian

`medir_limpieza_quechua.py` (40 de 190 páginas): el texto crudo da 8,62
marcas de quechua por 100 palabras, y las tres reglas de limpieza la suben
a 9,11-9,33. **Los ejemplos del propio script muestran que el ruido NO se
quita:** `'huq ar iy'` aparece igual en las cuatro variantes. La mejora de
la cifra es marginal y el defecto sigue ahí.

`comparar_extraccion_minedu.py`: los tres modos de `pdftotext` dan
6,35-6,66 marcas/100 palabras; el modo por defecto empata con `-layout`
(6,66) y `-raw` es peor (6,35). **Ninguno extrae limpio.** El ruido de
tracking ("huq ar iy") es del diseño del PDF, no del modo de extracción:
reextraer no lo arregla.

### El agente local: el 502 `sin_citas` — MEDIDO, y la forma del contenido manda

`diagnostico_citas_locales.py` (3b, 30 filas, muestra de 5): el modelo **sí**
llama a la herramienta y **sí** cita (`[ID 191]`, `[ID 190]`, …, 5 citas).
Ojo con la lectura del script: su mensaje final dice "El modelo NO llamo a
la herramienta" porque cuenta `llamadas` de una variable que no se llena en
esa rama — **el diagnóstico impreso contradice su propia traza**. Lo que
manda es la traza: 1 `tool_call` en la ronda 1, 5 citas en la ronda 2.

`medir_citas_3b.py` (3b, 6 variantes × 3 muestras, con la base ya limpia)
aisla **la forma del contenido de la herramienta**:

| Variante | Muestras con citas | Citas totales |
|---|---|---|
| A: la real (30 registros) | **0/3** | 0 |
| B: sin el campo `fecha` | 1/3 | 30 |
| C: solo 5 registros | **0/3** | 0 |
| **D: IDs al principio de la línea** | **2/3** | **45** |
| E: sin fecha + 8 registros + referencia | 2/3 | 28 |
| F: sin fecha + 8 registros (id plano) | **0/3** | 0 |

**Lectura:** el volumen NO es la causa (C falla con 5 registros y F con 8).
Lo que hace citar es **poner la referencia `[ID n]` ya formateada delante
del registro** (D, la mejor: 2/3 y 45 citas). Un `id` plano no basta
(F: 0/3), aunque el modelo lo tenga delante.

**Consecuencia:** si se quiere que el agente local cite, el contenido de la
herramienta debe entregar la referencia ya escrita, no el id suelto. Es un
cambio de una línea en la forma del contenido, no del prompt ni del
contrato. **No se aplicó: es alcance nuevo y la decisión es de Giordan.**

**Hallazgo colateral:** el modelo **inventa argumentos** para la herramienta
(`resumir_historial({})`, que es parameterless). Es el defecto que la skill
describe: el modelo copia contexto al slot equivocado.

### Próximos pasos, en orden

1. **Arranque local sin variables** — HECHO (`6f67926`): `MOTOR_STT=local`,
   `PROVEEDOR_AGENTE=ollama`. Ciclo verificado sin ninguna variable de
   entorno: transcripción local, `/talk` HTTP 200 con 108 482 bytes.
2. **Limpiar las 5 filas** de producción (187-191): **HECHO** el 07-dic.
   Respaldo previo en `/tmp/yachaybot_antes_de_limpiar_5filas.sql`, y
   **verificado restaurable** en una base temporal (30 filas antes de
   borrar). `scripts/limpiar_demo.py --simular` confirmó que preservaba
   159-183 y borraba 5; el borrado real dejó **25 filas: 20 quechua + 5
   español, 0 en "Otros", 0 con "(sin transcripcion)"**. La base temporal
   de verificación se borró después.
   Era necesario además de por el conteo: **las 5 filas basura
   contaminaban al agente** — el 3b las resumía como si fueran preguntas
   de niños ("30 preguntas sin transcripción").
3. **El RAG quechua no es viable hoy** (25 % con preguntas reales). Antes de
   tender ningún cable hay que decidir: (a) traducir antes de recuperar
   (Plan B), o (b) usar TF-IDF, que gana en este corpus, o (c) dejarlo
   fuera del robot. **Es decisión de Giordan.**
4. **El 7b queda descartado** para quechua: medido, no mejora y es 2-4×
   más lento.
5. **Hacer que el agente local cite** (opcional, una línea): entregar la
   referencia `[ID n]` ya formateada en el contenido de la herramienta, que
   es lo que mide la variante D. Hoy el agente con Ollama devuelve
   `sin_citas` con la forma actual del contenido. **Decisión de Giordan.**

### Corrección: el "100 % de TF-IDF" NO era con preguntas reales

En la sesión del 07-dic se afirmó que "TF-IDF le gana a los embeddings en
este corpus (100 %)". **Era una lectura equivocada.** El 100 % corresponde
a una prueba donde la consulta **es un fragmento del propio corpus**
(`medir_embeddings_quechua.py:181` usa `fragmentos[indices_de_esta[1]]`):
buscar una copia con coincidencia de 3-5 letras es trivial y no dice nada del
uso real.

La prueba con **preguntas reales de niños** (`:228`, `PREGUNTAS_BASE` de
`robot/frases_quechua.py`) solo se corrió con embeddings: 4/16 = 25 %.
**TF-IDF nunca se midió con preguntas reales.**

**Lo que sí es sólido:** embeddings con copia del corpus 33/33; TF-IDF con
copia del corpus 33/33; embeddings con preguntas reales 25 %. No hay ningún
recuperador validado con preguntas reales. Está en el plan
(`docs/PLAN_PROXIMA_SESION.md` §3) como medición pendiente.

**Sobre TF-IDF y el quechua:** está configurado con `analyzer="char_wb",
ngram_range=(3,5)` (`conocimiento/nucleo.py:400-401`), o sea compara
**secuencias de 3 a 5 letras**, no palabras. La flexión quechua
(`qillqana` / `qillqasqa` / `qillqaq`) comparte raíces, así que deja de ser
un problema. No necesita GPU ni modelo descargado. Es candidato, **no
ganador**: falta medirlo.

### Decisiones de Giordan (2026-12-07) — no re-litigar

1. **El agente docente SÍ se usa en la sustentación** → el 502 `sin_citas`
   es **bloqueante** y es la primera rebanada del plan.
2. **El robot debe escuchar, entender y responder en quechua** → medido: ni
   el 3b ni el 7b escriben quechua, y no hay STT quechua libre en local. El
   plan separa el camino barato (ampliar las frases cerradas por audio) del
   caro (Whisper afinado, bloqueado por falta de hablante).
3. **El RAG quechua SÍ entra** → primero se mide si el recuperador sirve,
   después se alimenta con corpus de primaria.
4. **Los niños son de primaria** → el corpus actual es de **secundaria**.
5. **Mejorar iterativamente:** cada rebanada deja un número y el siguiente
   paso se decide con ese número.

### Plan de la próxima sesión

`docs/PLAN_PROXIMA_SESION.md` — 4 rebanadas con dependencias, criterio de
terminado y coste. Resumen del orden:

1. **El agente cita** (bloqueante, barato): añadir `referencia: "[ID n]"` a
   `muestra()`. Criterio: HTTP 200 con citas válidas en 3 de 3.
2. **TF-IDF con preguntas reales** (medición, barato): decide si el RAG es
   viable. Son unas 15 líneas.
3. **El oído quechua** — camino A (ampliar frases cerradas por audio, seguro
   para la demo) vs camino B (Whisper afinado, bloqueado por falta de
   hablante). **La elección es de Giordan.**
4. **Corpus de primaria** (depende de 2): el material de primaria está en el
   mismo índice EIB del que se bajó el de secundaria.

Las rebanadas 1, 2 y 3A son independientes.

### Lo que YA se cerró en esta tanda

- **BUG A** (`4419419`): `VOZ_CARGADA_QUECHUA` inicializada + 4 tests.
- **BUG B** (`6f67926`): el robot ya no depende de la cuota de MiniMax. Los
  defaults son locales, sin variable de entorno.
- **Los 7 scripts WIP** (`0eb2537`, `074716f`) ejecutados y con resultados
  arriba. Seis terminaron; `medir_citas_3b.py` quedó corriendo en segundo
  plano (`/tmp/citas_3b.txt`).

---

## 0k. ESTADO 2026-12-02: la clave fuera del firmware y la base restaurada (8ª tanda)

**Suite: 263/263 verdes.** Base de producción: **25 filas** (20 quechua + 5 español, 0 en "Otros").

### Lo que se hizo

| # | Qué | Mecanismo | Cómo se verifica |
|---|---|---|---|
| 1 | **La contraseña del WiFi salió del código del firmware** | `main/config.h` ahora hace `#include "config_local.h"` si existe (`__has_include`) y usa valores vacíos si no. El archivo real está en `.gitignore`; el `.ejemplo` sí se versiona | Build OK **con** y **sin** el archivo. Binario sin el archivo: **no contiene** ni SSID ni contraseña (`strings`, coincidencia exacta) |
| 2 | **Aviso al arrancar** si falta la configuración | El composition root (`app_main.c`) llama `config_red_para_conectar()` y loguea el remedy | Log en el flash (`ESP_LOGE`) |
| 3 | **Verificador de paridad automático** | `CONF_ESP32_ROBOT/scripts/verificar_paridad.py` compara contra el baseline por **mensaje** (no por SHA) y falla si cambian pines, contrato HTTP o se pierde un log | MEDIDO: 14 pines idénticos, 2 endpoints intactos, 62 logs sin pérdida |
| 4 | **Base de producción restaurada a 25 filas** | Estaba en **131** (106 de demos). Las 25 originales (ids 1-25) estaban intactas | `scripts/preparar_base.py` → 25 filas, 0 en "Otros". Respaldo previo **verificado restaurable** (131 filas en base temporal) |
| 5 | **El criterio de limpieza de la demo era un error** | `delete from interacciones where id > 25` (documentado en el firmware) borraba **las 25 filas buenas**: los ids de la base limpia **no son 1-25**, quedaron **159-183** (la secuencia de PostgreSQL no se resetea) | `scripts/limpiar_demo.py` (nuevo) usa las **25 más antiguas por fecha**. MEDIDO con 25+3 filas: borró 3, quedaron 25. El criterio viejo habría borrado 28 |

### Decisiones de Giordan (2026-12-02) — no re-litigar

1. **La contraseña de casa "es cosa del pasado"**: no se rota y **no se reescribe el historial**
   del firmware. El repo del firmware es **local y sin remoto**, y
   `CONF_ESP32_ROBOT/` está en `.gitignore` del repo del servidor → **la
   clave nunca estuvo en GitHub**. Solo queda en el historial local y en el
   ZIP original de entrega.
2. El historial del firmware **no se reescribe**. (El intento con
   `git filter-repo --replace-text` **corrompió 35 archivos**: su
   reemplazo por defecto es `***REMOVED***` y sustituyó de más. Se
   restauró desde un bundle. Si alguna vez hay que hacerlo, usar
   `--blob-callback` con sustitución EXACTA, y probar antes en un repo
   aislado.)

### Lo que sigue bloqueado

| # | Qué | Detalle | Quién lo resuelve |
|---|---|---|---|
| 1 | **El driver de NVIDIA no carga** | Sin `/dev/nvidia*`. **Ollama sí arranca** (tarda ~57 s en "discovering available GPUs" y después responde), pero el 3b corre en CPU y **degenera en repetición en quechua** | `sudo dkms autoinstall -k 7.3.6-zen1-2-zen` → `sudo mkinitcpio -P` → `sudo modprobe nvidia nvidia_uvm nvidia_drm` |
| 2 | **El 7b está descargado pero no es viable** | 4.4 GB de pesos contra 4.09 GB de VRAM: se offloadea a RAM. Con Dota 2 corriendo hay 3.5 GB disponibles → no entra | Requiere el driver (1) |

> **Corrección a §0j:** no es que "Ollama se queda colgado" — arranca en
> CPU puro y responde. Lo que se midió como "no responde" fue una
> comprobación antes de los 30 s.

### Detectado, no tocado

- La secuencia `interacciones_id_seq` quedó en 183 (los ids de la base
  limpia son 159-183). Se reseteó para que siga a `max(id)`, pero **no se
  reinicia a 1**: los ids absolutos no importan, y el criterio de limpieza
  ya no depende de ellos.
- `git filter-repo --replace-text` **no se puede usar** para sustituir un
  secreto en un repo con código C (ver decisión 2).

---

## 0j. ESTADO 2026-12-02: el robot ya es 100 % local (7ª tanda)

> **Commits de esta tanda** (rama `principal`):

| Commit | Qué |
|---|---|
| `2c264a6` | **El robot mudo: un `print()` al stdout tumba `/talk`** (0 bytes de audio) |
| `d8addc8` | **Ollama local**: la boca del robot y el agente docente ya hablan sin internet |
| `f4a119b` | **La oreja local**: la pregunta deja de depender de internet |
| `e557406` | **Voz quechua**: Piper sí puede hablar quechua (y el robot responde en quechua) |

**Suite: 313/313 verdes.** Todo verificado con output real (abajo).

### Lo que se corrigió, con la evidencia

| # | Qué | Mecanismo | Cómo se verifica |
|---|---|---|---|
| 1 | **`print()` tumba `/talk`** | El stdout en un pipe sin lector → `BrokenPipeError` en cada `print()` → HTTP 200 con **0 bytes** | `scripts/medir_broken_pipe.py`: sin fix **0 bytes** / con fix **90 278 bytes**. El script ahora *deshace* el fix para reproducir el defecto |
| 2 | **La oreja era remota** | `MOTOR_STT` solo aceptaba "groq" y "minimax" (los dos de la nube) | `YACHAYBOT_STT_PROVIDER=local` → faster-whisper, sin internet |
| 3 | **El log señalaba al proveedor equivocado** | El mismo `except` cubría Groq y MiniMax y escribía siempre "Error de Groq" | El log dice Groq / MiniMax / remoto según la URL real |
| 4 | **Piper "no tenía voz quechua"** (FALSO) | Se miró el catálogo de *voces* de Piper, no el de **espeak-ng** (su frontend de fonemas) | `espeak-ng --voices` → `qu --/M Quechua qu`. Con 1 línea del `.onnx.json` (`espeak.voice` = `qu`), IPA y audio medidos **distintos** del español |
| 5 | **`responder()` nunca devolvía "quechua"** | Su docstring lo prometía pero no llamaba a `detectar_idioma` | El origen ahora decide la voz |
| 6 | **El piper equivocado** | `shutil.which("piper")` → `/usr/bin/piper` (otro CLI, no acepta `-m`) → "Unknown option -m" → la voz se caía | `test_piper_cli.py` (3 casos, uno ejecuta el comando de verdad) |
| 7 | **Ollama no arrancaba solo** | La unit de systemd está `disabled` → al reiniciar la laptop el robot se quedaba sin cerebro | `asegurar_ollama()` en `server.py`. MEDIDO: el servicio vacío pesa **15,6 MB** (el modelo de 1,9 GB se carga al usarlo) |
| 8 | **El modelo se descargaba a los 5 min** | `keep_alive: "5m"` → la pregunta siguiente pagaba los ~70 s de carga otra vez | `keep_alive="-1"` en `server.py` y `web/agente.py` |

### Decisiones de Giordan (2026-12-01/02) — no re-litigar

1. **Si la pregunta llega en quechua, la respuesta va en quechua** (y con la voz
   quechua). Antes la personalidad pedía "traducela mentalmente al español"
   porque se creía que Piper no tenía voz quechua.
2. **Ollama arranca con el servidor**, no con el sistema. Así no hay 15 MB
   residentes cuando no se trabaja en el proyecto, y no hay que recordar
   ningún `systemctl enable`.
3. **El wifi del robot va a ser un hotspot fijo** y el servidor se busca por
   **hostname/mDNS**, para que la IP de la laptop deje de importar.

### Lo que SIGUE bloqueado

| # | Qué | Detalle | Quién lo resuelve |
|---|---|---|---|
| 1 | **El driver de NVIDIA no carga** | El módulo está compilado para el kernel `7.2.14-zen1-1-zen` pero se arrancó con `7.3.6-zen1-2-zen`. Sin `/dev/nvidia*`, **Ollama se queda colgado** en "discovering available GPUs": el socket escucha en 11434 pero no responde. | `sudo dkms autoinstall -k 7.3.6-zen1-2-zen` → `sudo mkinitcpio -P` → `sudo modprobe nvidia nvidia_uvm nvidia_drm` |
| 2 | **La clave del wifi está versionada** | `CONF_ESP32_ROBOT/main/config.h` tiene `WIFI_SSID`/`WIFI_PASS` en texto plano, y la IP del servidor compilada. | Sacar a `config.local.h` (ignorado por git) + **rotar la clave** |
| 3 | **La IP del servidor está compilada** | `SERVER_BASE_URL "http://192.168.12.1:8000"` en el firmware. Con hotspot la IP del host no cambia, pero el nombre es más robusto. | mDNS / hostname (R7 del firmware) |

> **Ojo con lo del driver:** mientras no cargue, el 3b corre en CPU y es
> **inusable en quechua** (ya medido: degenera en repetición). Para la demo
> offline hay que arreglarlo primero.

---

## 0i. MEDICIÓN 2026-12-01: ¿robot 100 % local sin MiniMax?

> Evidencia completa (con A/B, mediciones y tablas): 
> **`docs/MEDICION_LOCAL_SIN_INTERNET.md`**. Script reproducible:
> `scripts/medir_broken_pipe.py`.

**Respuesta corta a la pregunta de Giordan:** *quitar MiniMax es viable,
pero MiniMax NO era el motivo de que el robot no respondiera.* Tres
hallazgos, en orden de impacto:

### 1. El robot mudo por un `print()` (NO por MiniMax)

**Medido contra el servidor vivo**: `POST /talk` → **HTTP 200 con 0 bytes
de audio**, y en el log `[!] Error inesperado: [Errno 32] Broken pipe`.

El stdout del servidor (`pipe:[92018]`) tiene **el extremo de lectura
cerrado**: escribir a él da `BrokenPipeError` de inmediato. Hay **6
`print()` sin proteger** entre las líneas 600-1050 de `server.py` (los
`[modelo] ...`); `registrar_log()` sí está protegido, esos no.

**A/B medido** (`scripts/medir_broken_pipe.py`, con `PYTHONUNBUFFERED=1`):

| | `POST /talk` |
|---|---|
| sin el fix | **0 bytes** de audio |
| con el fix (`print` → `registrar_log`) | **75 046 bytes** de audio |

Además, el log miente: `server.py:1025` escribe siempre `"Error de Groq"`
en un `except` que cubre Groq **y** MiniMax. Con la cuota de MiniMax
agotada (429 "Token Plan usage limit reached") el robot enmudecía y el log
señalaba al proveedor equivocado.

### 2. MiniMax NO estaba caído: era cuota, y se recarga sola

Medido el 2026-12-01: texto → **HTTP 200**, ASR → **HTTP 200**. La cuota
que a las 08:56 daba 429 a las 13:31 daba 200. El endpoint de audio es
**`/v1/speech_to_text`** (NO `/v1/audio/transcriptions`, que da 404).

### 3. Piper YA es local, y **SÍ puede hablar quechua**

- La boca **ya** es local (`voces/es_MX-ald-medium.onnx` en disco). TTS no
  depende de MiniMax.
- **CORRECCIÓN a §0.4 y §0 de más abajo:** *"Piper no tiene voz quechua"*
  es **FALSO**. Se miró el catálogo de *voces de Piper* y no el de
  **espeak-ng**, que es el frontend de fonemas que Piper usa.
  `espeak-ng --voices` → `qu  --/M  Quechua  qu`. Con **1 línea** del
  `.onnx.json` (`espeak.voice` = `qu`) la voz `es_MX-ald` sintetiza
  quechua: IPA y audio medidos **distintos** del de español.
  Lo que **no** está medido es la calidad frente a un hablante nativo.
- **Consecuencia:** `PERSONALIDAD` (`server.py:403`) obliga a responder en
  español *"traducela mentalmente al espanol"* **porque Piper no tenía
  voz quechua**. Esa restricción se puede levantar.
  → **YA SE LEVANTÓ** (commit `e557406`, decisión de Giordan): la
  personalidad pide responder en quechua y la voz quechua se usa.

### Lo que NO tiene quechua: Whisper

`faster_whisper.tokenizer._LANGUAGE_CODES` = 100 idiomas, **`qu` no está**.
En quechua **ningún motor funciona hoy**: el local inventa palabras
("Cui que, en menor factad en CUNY") y el remoto devuelve árabe/devanagari.

> **Actualización 2026-12-02 (commit `e557406`):** para las **10 frases
> de la demo** esto ya no bloquea: se reconocen **por AUDIO** (DTW sobre
> la envolvente de energía, contra referencias sintetizadas con la voz
> quechua). MEDIDO: 10/10 con la misma voz y con ruido 30 %, recorte,
> volumen 5 %, habla 20 % más lenta y silencio inicial; 7/10 con otro
> timbre. Para preguntas **libres** en quechua sigue bloqueado (hace
> falta un Whisper afinado en quechua chanka).

Los fine-tunes de quechua de HF están en formato **Transformers**
(`model.safetensors`); faster-whisper busca `model.bin` (CTranslate2) →
`RuntimeError`. Además son de **Cuzco/Puno**, no de chanka. Convertirlo
exige `transformers` (no está en el venv) + conversión CT2 + medir WER con
audio quechua real → **sigue bloqueado por falta de hablante nativo**.

### qwen2.5:7b — viable, pero NO arregla el quechua

| | 3b | 7b | MiniMax |
|---|---|---|---|
| Español | 0,2-0,5 s | 1,5-8,5 s (mejor texto) | 0,9-2,5 s |
| **Quechua** | **falla** | **falla igual** | **responde en quechua** |

El 7b **funciona** (corrige lo que decía `PLAN_LOCAL_OLLAMA.md` §2 de que
"no cabe"): 4,7 GB en disco, 2,7 GB en VRAM, el resto en RAM (swap 4,0 →
5,0 GiB), carga en frío 2,5 s. La razón real del no-era es la **calidad
en quechua (que no mejora)** y el **coste de RAM/swap**, no el tamaño.

**Recomendación: quedarse con el 3b** salvo que una batería de preguntas
de primaria diga otra cosa.

### Los 3 bugs que hacen que el robot no responda (por orden)

| # | Bug | Dónde | Costo | Estado |
|---|-----|-------|-------|--------|
| **B1** | `print()` a stdout tumba `/talk` → 0 bytes | `server.py` (5 sitios) | 15 min | ✅ `2c264a6` |
| **B2** | El log dice "Error de Groq" cuando falla MiniMax | `server.py` (`talk()`) | 10 min | ✅ `f4a119b` |
| **B3** | No hay rama `local` en `MOTOR_STT`: la pregunta **siempre** va a Groq o MiniMax | `server.py` (`MOTOR_STT`) | 1 rebanada | ✅ `f4a119b` |

B3 es el que hace que "quitar MiniMax" **no baste**: aunque texto y TTS
sean locales, **la oreja sigue siendo remota**. El wake word ya es local;
la pregunta no.

### Rebanadas: estado

1. **R6** — B1 + B2 + B3 (con TDD). Es lo que hace que el robot
   *responda* hoy, sin internet y sin modelos nuevos. → **HECHA**
   (`2c264a6` + `f4a119b`).
2. **R7** — Voz quechua local (espeak `qu`): 1 línea de config + test.
   → **HECHA** (`e557406`), y además el reconocedor por AUDIO de las 10
   frases de la demo.
3. **R4/R5** — Ollama en la boca del robot y en el agente docente.
   → **HECHAS** (`d8addc8`).
4. **R8** — Decidir el LLM con una batería de preguntas de primaria.
   **Rec: el 3b.** → **PENDIENTE, y bloqueada por el driver de la GPU**
   (ver §0j): sin GPU el 3b corre en CPU y degenera en quechua.
5. **R9** (opcional, caro) — STT quechua de verdad (convertir un
   fine-tune CT2 + medir WER). Requiere hablante nativo.

**Lo que NO recomiendo:** instalar más modelos grandes, tocar el
firmware, cambiar el contrato HTTP.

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

- **Quechua de verdad de punta a punta.** ~~Piper no tiene voz quechua
  (catálogo de 30 idiomas, ninguno quechua)~~ → **CORREGIDO el
  2026-12-01**: se miró el catálogo de *voces de Piper* y no el de
  **espeak-ng**, que es el frontend de fonemas que Piper usa. espeak-ng
  **sí tiene quechua (`qu`)**: con 1 línea del `.onnx.json`
  (`espeak.voice` = `qu`) la voz `es_MX-ald` sintetiza quechua local
  (IPA y audio medidos distintos del de español). Lo que **no** está
  medido es la calidad frente a un hablante nativo.
  Así que el audio sintetizado de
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
| 0.4 | ~~**Piper no tiene voz quechua** (30 idiomas, ninguno quechua)~~ **CORREGIDO el 2026-12-01: FALSO** | Piper usa **espeak-ng** como frontend de fonemas, y espeak-ng **sí tiene quechua (`qu`)**. Cambiando 1 línea del `.onnx.json` (`espeak.voice` = `qu`) la voz `es_MX-ald` sintetiza quechua local. Medido: IPA y audio distintos del de español. Ver `docs/MEDICION_LOCAL_SIN_INTERNET.md` §3 |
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
