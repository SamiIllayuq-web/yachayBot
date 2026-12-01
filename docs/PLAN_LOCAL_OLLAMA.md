# PLAN — 100 % LOCAL: Ollama + Whisper local + base limpia

> **Este archivo es la bitácora de la fase actual.** Cuando Giordan diga
> **"continuar yachaybot"**, hay que leerlo PRIMERO, junto con `ESTADO.md`.
> No hace falta que el humano vuelva a explicar el estado.
>
> Estado de la fase: **instalación hecha, calidad del 3b medida, 2 bugs
> encontrados**. Lo siguiente: corregir los 2 bugs y medir el modelo local
> en la boca del robot.

---

## 0. La pregunta que Giordan hizo y la respuesta

> *"¿Lo que ya funcionaba del robot (que me escuchaba y respondía) sigue
> funcionando bien?"*

**Respuesta corta: SÍ, no se toca.** El contrato HTTP con el ESP32
(`/wake` → `"0"/"1"/"2"`, `/talk` → PCM 8 kHz, puerto 8000) **no se
modifica**. La pipeline de audio no cambia de orden ni de formato.

Pero hay **un riesgo real** que sí toca, y por eso la respuesta tiene matiz:

| Capa | Estado hoy | Qué pasa al hacer todo local |
|---|---|---|
| Wake word | **LOCAL** (faster-whisper) | Igual, pero con un **bug de escala** medido (ver §3) |
| STT de la pregunta | **REMOTO** (MiniMax `asr-1.0`) | Pasa a LOCAL si se quiere quitar internet |
| Cerebro (texto) | **REMOTO** (MiniMax M2.5-highspeed) | Puede pasar a local (qwen2.5:3b) → **hay un costo medido** (§2) |
| TTS | **LOCAL** (Piper `es_MX-ald-medium`) | Igual |

El matiz: **el 3b en quechua es notablemente peor que MiniMax** (medido,
§2). Por eso el orden correcto NO es "todo local ya". Es: **arreglar el bug
de escala del STT local → medir el 3b con el prompt real del proyecto →
decidir con datos**. MiniMax sigue siendo el proveedor por defecto hasta
que el local gane en las métricas.

---

## 1. Lo que YA está hecho y verificado (2026-11-30)

| # | Qué | Evidencia |
|---|---|---|
| 1 | **Ollama v0.40.19 instalado SIN sudo** en `~/opt/ollama` | `~/opt/ollama/bin/ollama` existe, 45 MB. El tarball trae `lib/ollama/cuda_v12/` (libcudart, cublas, cublasLt, ggml-cuda) → **no hace falta CUDA del sistema** (`ldconfig` no encuentra ni cudnn ni cublas) ni root |
| 2 | **Servicio levantado** | `curl http://127.0.0.1:11434/api/version` → 200. Log en `~/.ollama/serve.log` |
| 3 | **`qwen2.5:3b` descargado** | `ollama list` → `qwen2.5:3b  1.9 GB`. Ocupa **2746 MiB / 4096 MiB** de VRAM |
| 4 | **Script de instalación reproducible** | `scripts/instalar_ollama_local.sh` (idempotente, sin sudo, `OLLAMA_MODELS` en el home) |
| 5 | **Suite del proyecto verde** | `Ran 208 tests ... OK` (antes de tocar nada) |
| 6 | **Base de producción intacta** | `yachaybot` tiene 64 filas, id máx 92 (52 originales + 12 de la demo del 30-11). `bd/datos_yachaybot.sql` es la fuente de verdad |
| 7 | **Scripts de medición creados** | `scripts/medir_stt_local_vs_remoto.py`, `scripts/medir_whisper_dispositivo.py` |

---

## 2. MEDICIÓN CLAVE: el 3b en quechua es peor que MiniMax

Comparación con el **mismo prompt**, misma pregunta, un solo turno:

| Pregunta (quechua chanka) | Ollama qwen2.5:3b | MiniMax M2.5-highspeed |
|---|---|---|
| "Imayna sumaqta taqayta yapuyta rini?" | `Kulli! Yapuyta rini kawsay, kawsayta imayna sumaqta. Yapuyta rini kawsay, kawsayta imayna sumaqta.` (**se repite literal**) | `Chaymanta, k'oya chakrapi mayllata qhaway, chaypaq wakinchayta allichay.` |
| "3 papatas + 5 papatas, ¿imaqta hatun?" | `Imaqta hatun 8 papatas.` (**correcto, 0,4 s, pero sin explicar**) | `Ch'aqta papata hatun. Ch'iqta papata uchuy. Ch'aqta papata ch'iqta papatataq rinan.` |
| "Chirim qichura qichkaman riyta" | `Chirim chinkuy, chayta chinkuy, qhawayta chinkuy.` (**se repite**) | `Qhawaspuni waqaycha rini: "Sumaq kawsay, sumaq kawsay!"` |

**Lectura:** el 3b **entiende** el quechua (entiende la pregunta y calcula
bien "3+5=8"), pero **degenera en repetición** y no explica. MiniMax no
repite. Repetir es peor que callar: el niño oye la misma frase dos veces y
el audio es largo.

**Por qué:** modelo de 3B con contexto de 4 k. Mitigaciones a probar
(baratas, en este orden):

1. `num_ctx: 8192` en vez de 4096 (el contexto corto es lo que hace que un
   3B entre en bucle).
2. `repeat_penalty: 1.1` + `top_p: 0.9` (penalización de repetición).
3. Prompt con **un ejemplo** (few-shot) de respuesta buena en quechua.
4. Si nada: **el 3b clasifica** (JSON) y **MiniMax redacta** (texto). El 3b
   es rápido (0,4-1,3 s) y bueno con `format:"json"`; la redacción de
   calidad la hace quien ya la hace bien.

**Ojo con la latencia:** la primera llamada tardó **69,6 s** (carga del
modelo en VRAM). Con `keep_alive: "5m"` la segunda es 1,3 s. El primer turno
tras 5 min de inactividad paga esa carga: **es un coste real para el niño
en el aula**. Decisión pendiente (§6, pregunta 2).

### El modelo grande no cabe

| Modelo | Tamaño | Veredicto |
|---|---|---|
| qwen2.5:3b | 1,93 GB | ✅ entra entero (2746 MiB medidos) |
| qwen2.5:7b | 4,68 GB | ❌ > 4096 MiB de VRAM → offload a RAM, y la RAM ya tiene **3,7 GiB en swap** |
| gemma2:9b | 5,44 GB | ❌ igual |
| qwen2.5:1.5b | 0,99 GB | opción de respaldo (aún peor en quechua) |

Con 15 GiB de RAM y 3,7 GiB ya en swap, un 7b es la decisión más cara del
plan. **No se instala.**

---

## 3. BUG #1 (CRÍTICO, ya medido): la escala del audio en el STT local

`voz/asr_local.py:_a_muestras()` convierte el PCM a float32 **sin dividir**,
y el docstring lo justifica con un motivo **incorrecto**:

> *"faster-whisper normaliza el audio por su cuenta. Dividir aqui por 32768
> lo deja en silencio y el modelo devuelve alucinaciones"*

**Eso es falso, y el comportamiento está invertido.** Medido con el mismo
audio de Piper remuestreado a 16 kHz:

| Escalado | Transcripción |
|---|---|
| `float32` CRUDO (hoy) | `'¡Muchas gracias!'` ← **basura** |
| `float32 / 32768` | `'¿Cuántos números hay del 1 al 10?'` ← **correcto** |

Y es **independiente de la amplitud**: con el pico a 100 %, 25 %, 10 % y 3 %
del original, la versión **cruda** falla en 3 de 4 casos; la versión
**dividida** acierta en 4 de 4. La normalización por pico (`a/max|a|`) da el
mismo resultado correcto que `/32768`, y además es **invariante al volumen
del micrófono**: esa es la forma robusta, porque el ESP32 manda el audio a
volumen variable.

**Efecto en el wake word** (esto es lo que hace que el robot no despierte):

| Audio | Escala | Transcripción | Wake detected |
|---|---|---|---|
| "Yachaybot que hora es" | CRUDO | `'¿Cómo?'` | **NO** |
| "Yachaybot que hora es" | `/32768` | `'Yachaybot, que hora es?'` | **SÍ** |
| "Yachaybot quantos numeros hay del uno al diez" | CRUDO | `'¿Qué es esto?'` | **NO** |
| "Yachaybot quantos numeros hay del uno al diez" | `/32768` | `'Yachaybot, ¿cuántos números hay del 1 al 10?'` | **SÍ** |

### 3.1 El wake word funciona hoy por otra vía

El wake word local **sí funciona en la demo** (5/5 con audio real) porque
`/wake` **intenta el local y, si no reconoce el nombre, cae al remoto**
(`transcribir_wake()`), y el remoto (MiniMax) transcribe "Ya, che vot" → el
filtro acepta esa variante. O sea: **hoy el wake word depende de MiniMax
aunque el filtro local exista**. Si se corta internet, el wake word se
cae. Por eso este bug pertenece a la fase "todo local".

### 3.2 Bonus medido: Whisper en CUDA

`faster-whisper` usa `ctranslate2`, que ve la GPU. Con
`LD_LIBRARY_PATH=~/opt/ollama/lib/ollama/cuda_v12` funciona:

| Dispositivo | Latencia (mismo audio) |
|---|---|
| cpu / int8 | 5,86 s |
| cuda / int8 | **1,35 s** |

**Pero:** son 4x más rápidos y **transcriben igual de mal** (mismo
"¡Muchas gracias!") → confirma que el defecto es la **escala del audio**,
no el dispositivo ni el modelo. La GPU sí sirve: es la opción si se quiere
STT local rápido (y no se puede tener LLM y Whisper en GPU a la vez con
4 GB).

---

## 4. BUG #2: el corpus quechua tiene 635 palabras partidas

`corpus_quechua_minedu.json`: **635 casos / 381 formas distintas** del
patrón "letra mayúscula suelta + espacio + palabra en minúscula".

**Mecanismo:** al extraer el PDF del MINEDU, la primera letra de la palabra
va en un *span* aparte ("Ñ awpa", "Y achayniykipi", "S imipi", "U malliq").
El español legítimo ("de Educación") **no** se rompe, porque ahí la letra
suelta va en minúscula.

**El regex que lo arregla** (no toca el español):

```python
re.sub(r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ])([A-ZÁÉÍÓÚÑ]) ([a-záéíóúñ]{3,})", r"\1\2", texto)
```

**Medido:** 635 casos, 0 falsos positivos sobre texto español legítimo.

**Estado actual:** el corpus quechua **no alimenta los embeddings** (el
que se indexa es `conocimiento/datos/corpus_prueba.json`, 12 docs en
español). Así que **este bug no está bloqueando nada hoy** → entra como
prerequisito de la Fase C, no como urgencia.

---

## 5. El plan (5 rebanadas verticales)

Cada rebanada cruza esquema + servicio + ruta + UI + su test. TDD: test
rojo → implementación → refactor. 1 commit atómico por rebanada.

### R1 — Corregir la escala del STT local (el bug que rompe el wake word)

| | |
|---|---|
| **Qué** | `voz/asr_local.py:_a_muestras()` normaliza por pico en vez de dejar el float crudo |
| **Por qué** | Medido: crudo → `'¡Muchas gracias!'`; normalizado → `'¿Cuántos números hay del 1 al 10?'` |
| **Test** | `test_wake_word.py`: PCM con pico bajo (volumen real del robot) debe transcribir con el nombre; y el resto de `test_wake_word.py` sigue verde |
| **Verificador** | `.venv/bin/python scripts/medir_stt_local_vs_remoto.py` → la línea LOCAL debe parecerse al remoto |
| **Fuera de alcance** | Cambiar el motor de STT por defecto, cambiar el contrato HTTP, tocar el firmware |
| **Riesgo** | Bajo. El remoto es el respaldo y no se toca |

### R2 — Base de datos desde cero con 25 preguntas de prueba

| | |
|---|---|
| **Qué** | Esquema limpio (mismas tablas y atributos) + 25 filas: **20 quechua chanka de Huancavelica** + 5 español, de tema escolar de primaria |
| **Por qué** | Hoy `tema` es "Otros" en el 72 % de las filas (46 de 64): el clasificador local es débil y no sirve para analítica |
| **Detalle 1** | `tema` debe salir de `clasificar_tema()` (regla del proyecto: *el campo que el sistema calcula, se calcula con el sistema*), **ampliando `CATEGORIAS_TEMATICAS` con vocabulario quechua** |
| **Detalle 2** | Las 20 preguntas en quechua **redactadas con vocabulario del corpus oficial** (del `corpus_quechua_minedu.json`, no de memoria). Frecuencias medidas del corpus: pacha (69), hatun (76), qillqay (57), ruray (37), rimay (36), llaqta (36), yaku (30), wasi (29), warmi (18), hawa (17), llamkay (17), kawsay (33), yachay (33), ruray (37), allin (44) |
| **Detalle 3** | Las 5 en español: tema escolar de primaria, de las áreas de `CATEGORIAS_TEMATICAS` |
| **Test** | `test_datos_prueba.py`: 25 filas, 20 con `idioma == "Quechua"`, 20 con `tema` ≠ "Otros", 5 con `idioma == "Español"` |
| **Verificador** | `psql -d yachaybot -c "select idioma, tema, count(*) from interacciones group by 1,2"` |
| **Decisión abierta** | ¿Se borra `yachaybot` y se recrea, o se hace una migración que trunque? (ver §6, pregunta 3) |

### R3 — Clasificador temático que entienda quechua

| | |
|---|---|
| **Qué** | Ampliar `CATEGORIAS_TEMATICAS` en `robot/cerebro.py` con vocabulario quechua chanka, por área |
| **Por qué** | Medido: `"maypi llaqta"` → "Otros"; `"kaypi papata mikhuykunan"` → "Otros" |
| **Test** | `test_robot.py`: las 20 preguntas quechua de R2 clasifican bien y `detectar_idioma` dice "Quechua" |
| **Verificador** | `.venv/bin/python -c "from robot.cerebro import clasificar_tema; ..."` con las 25 preguntas |
| **Ojo** | No romper el fix EX05 (coincidencia por palabra completa) ni `PALABRAS_CORTAS_EXCLUIDAS` |

### R4 — El cerebro del robot puede hablar con Ollama (sin cambiar de comportamiento)

| | |
|---|---|
| **Qué** | `server.py`: rama `ollama` en `_base_y_modelos()` y `modelo_texto_disponible()`, como Groq/MiniMax |
| **Por qué** | Hoy la boca del robot **solo** habla con Groq/MiniMax: no hay rama `ollama` en `server.py` (verificado: `grep ollama server.py` → vacío) |
| **Decisión de diseño** | Usar `/v1/chat/completions` (compatible con OpenAI) y **no** `/api/chat`: la ruta `/api/chat` de Ollama usa `tool_name` en el resultado de herramienta, y el proyecto exige `tool_call_id` (MiniMax 400 sin él). La ruta `/v1` reutiliza la rama ya probada |
| **Opciones** | `options:{"num_ctx":4096, "repeat_penalty":1.1}`, `keep_alive:"5m"` |
| **Test** | `test_quechua.py`: la rama ollama devuelve texto usable; el default sigue siendo MiniMax |
| **Verificador** | `/talk` contra el servidor real con `YACHAYBOT_PROVEEDOR_TEXTO=ollama` → audio no vacío |
| **Fuera de alcance** | Cambiar el proveedor por defecto, tocar el firmware, cambiar el contrato HTTP |

### R5 — El agente docente puede hablar con Ollama

| | |
|---|---|
| **Qué** | `web/agente.py`: la rama `ollama` ya existe pero usa `/api/chat` con `tools` → cambiar a `/v1/chat/completions` |
| **Por qué** | Mismo mecanismo que R4: `tool_call_id` vs `tool_name`. La ruta `/v1` reutiliza la rama de MiniMax, que ya funciona (HTTP 200 con citas `[ID n]`) |
| **Cuidado** | El contrato del agente NO cambia: misma herramienta (`resumir_historial`), mismos códigos de error, mismo máximo de 4 rondas, mismas citas `[ID n]` |
| **Test** | `test_proveedor_agente.py`: la rama ollama usa `/v1/chat/completions` y el `tool_call_id` se manda |
| **Verificador** | `POST /api/agente` con `YACHAYBOT_AGENT_PROVIDER=ollama` → HTTP 200 con `estado: "borrador"` |

---

## 6. Decisiones abiertas (Giordan)

| # | Decisión | Recomendación |
|---|---|---|
| 1 | **¿Cuándo se corta internet?** | **Primero R1+R2+R3** (arreglar el STT, base limpia, clasificador). Son las que no dependen de un modelo y valen igual en local y en nube. R4/R5 (Ollama en el cerebro) solo si el 3b gana en calidad tras las mitigaciones de §2 |
| 2 | **¿Qué pasa con la carga de 69,6 s del modelo?** | `keep_alive` alto (30 min) para que la carga solo pase una vez por sesión de clase. Alternativa: `keep_alive` bajo y aceptar el primer turno lento |
| 3 | **¿Cómo se limpia la base?** | **Opción A (recomendada):** migración Alembic que **trunca** `interacciones` y deja el esquema igual (mismas tablas y atributos), y un script que genera las 25 filas. Opción B: borrar la base y recrear con `scripts/preparar_base`. A es más reversible y deja el historial de Alembic intacto. **Lo que NO se hace:** tocar `bd/datos_yachaybot.sql` (es la evidencia de las 52 filas originales) |
| 4 | **¿Se añade `tema_detectado` / `area_curricular` como columnas nuevas?** | **No, por ahora.** `tema` ya existe y es lo que usa el panel y el agente. Añadir columnas es solo si R3 demuestra que un área y un tema son cosas distintas. `id_sesion` y `grado` están **explícitamente fuera de alcance** en el proyecto ("campo de sesión por estudiante") |
| 5 | **¿Se guarda el audio?** | **No**, ya decidido. `YACHAYBOT_GUARDAR_AUDIO=0` |

---

## 7. Lo que NO se hace (y por qué)

| No se hace | Por qué |
|---|---|
| Instalar qwen2.5:7b / gemma2:9b | No caben en 4096 MiB de VRAM; con 3,7 GiB de swap activo serían más lentos que MiniMax |
| Cambiar el contrato HTTP con el ESP32 | El borde es fijo (`/wake`, `/talk`, puerto 8000, PCM 8 kHz) |
| Tocar el firmware | Otro repositorio, otro ritmo, ya terminado |
| Reescribir `server.py` | Es el composition root; solo cablea. La lógica va en los paquetes |
| Regenerar los embeddings del corpus quechua | El bug de §4 no bloquea nada hoy (el corpus quechua no alimenta los embeddings). Se hace en la Fase C |
| Un segundo agente (el "pipeline de dos fases" de la idea original) | La fase B ya existe: `web/agente.py` es "SQL agregado → el código calcula → el modelo redacta con citas". Construirlo otra vez sería duplicar |
| Etiquetado con LLM en tiempo real | `clasificar_tema()` ya calcula el tema en local y sin coste de latencia. Ampliarlo (R3) es más barato que un LLM por turno |
| Scripts de Windows | Fuera de alcance desde el 2026-11-30 |
| Reconstruir el informe `.docx` | Borrado por decisión; no se reconstruye |

---

## 8. Tabla de blockers y de lo ya descartado

| Hipótesis | Estado |
|---|---|
| "El STT local no oye porque el micrófono está mal" | **Descartado**: el remoto (MiniMax) transcribe el mismo audio perfectamente |
| "El STT local va lento por CPU" | **Descartado**: en CUDA es 1,35 s vs 5,86 s, y sigue transcribiendo igual de mal → el defecto es la escala, no la velocidad |
| "Whisper necesita el audio crudo porque normaliza solo" | **Descartado (era el docstring equivocado)**: crudo → basura; normalizado → correcto, en 4 de 4 amplitudes |
| "El wake word local no funciona" | **Falso**: funciona 5/5 con audio real, porque `/wake` cae al remoto (MiniMax) cuando el local no reconoce el nombre |
| "El modelo grande entra en la GPU" | **Descartado**: 4,68 GB de pesos > 4,09 GB de VRAM |
| "El corpus quechua tiene palabras rotas" | **Confirmado**: 635 casos, con regex que los arregla sin tocar el español |
| "`tema` sirve para analítica hoy" | **Falso**: 72 % "Otros" |

---

## 9. Comandos que funcionan en esta máquina

```bash
cd /home/saminillayuq/Downloads/agentYachayBot

# Ollama (ya instalado en ~/opt/ollama)
~/opt/ollama/bin/ollama list
curl -s http://127.0.0.1:11434/api/version
# Si el servicio no está:
#   nohup ~/opt/ollama/bin/ollama serve > ~/.ollama/serve.log 2>&1 &

# Mediciones de esta fase
.venv/bin/python scripts/medir_stt_local_vs_remoto.py
LD_LIBRARY_PATH=$HOME/opt/ollama/lib/ollama/cuda_v12 \
  .venv/bin/python scripts/medir_whisper_dispositivo.py

# Suite del proyecto
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion test_web \
  test_ciclo test_audio test_minimax test_conocimiento test_datos_prueba test_proveedor_agente \
  test_conocimiento_panel test_wake_word test_quechua test_traducir_quechua test_pipeline_robot

# Base
psql -h 127.0.0.1 -U postgres -d yachaybot -c "select idioma, tema, count(*) from interacciones group by 1,2;"
```

---

## 10. Cómo retomar

1. Leer este archivo y `ESTADO.md`.
2. `git log --oneline` y `git status` (el árbol estaba limpio en
   `3ca48cb`; los scripts de esta fase están **sin commitear**).
3. Empezar por **R1** (test rojo → fix → verde → commit).
4. Preguntar por las decisiones abiertas de §6 solo si cambian la forma de
   una rebanada. El resto: defaults ya recommendations.

> **Recordatorio de la metodología (matt.txt):** las decisiones de alcance
> son del humano; "recomiendo A" no es "haz A". Si una decisión de §6 no
> está contestada, se toma el mínimo y se dice en el reporte.
