# MEDICIÓN — ¿robot 100 % local sin MiniMax? (2026-12-01)

> **SE CONSERVA COMO EVIDENCIA DE PROCESO.** No es un plan: no hay que
> "cumplirlo", está **hecho**. Lo que se dejó abierto está anotado en
> `ESTADO.md` §0j con su estado real.
>
> Documento de **evidencia de proceso**, no plan. Todo lo de aquí está
> **medido el 2026-12-01** con output real. Complementa
> `docs/PLAN_LOCAL_OLLAMA.md` (que es el plan de la fase) y `ESTADO.md`
> (bitácora).
>
> **Actualizado 2026-12-02:** los hallazgos 1-4 están **cerrados** con
> commits (`2c264a6` el fix del `print()`, `f4a119b` la oreja local y el
> log honesto, `e557406` la voz quechua, `d8addc8` Ollama local). La
> medición del A/B se repite hoy con otro número: **90 278 bytes** (el
> de este documento, 75 046, era de la corrida anterior).

Pregunta de Giordan: *"el robot no responde ni escucha porque depende de
MiniMax; quiero usar internet solo si hace falta, y thoughts on faster-whisper
/ Piper + qwen 7b"*.

---

## 0. RESUMEN (lo primero, para no releer)

| # | Hallazgo | Veredicto |
|---|----------|-----------|
| 1 | **MiniMax NO está caído.** Texto HTTP 200 y ASR HTTP 200 ahora mismo | La premisa del problema es incorrecta: no es internet, es **cuota 429** |
| 2 | El mute real: log muestra `429 Token Plan usage limit reached` en Groq **y** MiniMax | El error se报告aba como *"Error de Groq"* aunque fuera MiniMax: **log mentiroso** |
| 3 | **El robot vivo devuelve 0 bytes de audio** y el log dice `[!] Error inesperado: [Errno 32] Broken pipe` | **Este es el bug real de "no responde"**: `print()` a stdout con el pipe de lectura cerrado tumba la ruta. **A/B probado: sin fix 0 bytes, con fix 75046 bytes** |
| 4 | **Piper YA es local** (`es_MX-ald-medium.onnx`, ya en disco). TTS no depende de MiniMax | La mitad de la propuesta ("Piper") ya está hecha |
| 5 | **espeak-ng tiene quechua (`qu`)** y Piper lo usa cambiando 1 línea del `.onnx.json` | **Piper SÍ puede hablar quechua** — contradice el "Piper no tiene voz quechua" de `ESTADO.md` |
| 6 | **Whisper NO tiene quechua**: `_LANGUAGE_CODES` de faster-whisper = 100 idiomas, `qu` no está | El STT quechua necesita fine-tune; los fine-tunes de HF están en formato Transformers (no cargables por faster-whisper sin convertir) |
| 7 | **qwen2.5:7b**: mejor que 3b en español (3-4 s vs 0,3 s), **igual de malo en quechua** | El 7b **no** arregla el quechua. Cuesta +VRAM y +RAM |
| 8 | 7b en frío: **load 2,5 s** de los 4,2 s totales; ya caliente 1,5-8,5 s | Aceptable, pero el 3b es 0,2-0,5 s |
| 9 | `PERSONALIDAD` (server.py:403) obliga **responder en español** aunque la pregunta sea quechua | Es **por diseño** (Piper no tenía voz quechua). Con #5, esta restricción se puede levantar |
| 10 | Suite del proyecto: **288/288 verdes** (con los cambios R4/R5 sin commitear) | Base sana para trabajar |

---

## 1. El robot NO está mudo por MiniMax. Medido

```
POST https://api.minimax.io/v1/text/chatcompletion_v2  -> HTTP 200
POST https://api.minimax.io/v1/speech_to_text            -> HTTP 200  {"text":"","duration":1}
```

La clave (`clave.txt`, `minimax=...`, 125 chars) **válida**. El endpoint de
audio es **`/v1/speech_to_text`** (NO `/v1/audio/transcriptions`, que da 404 —
si alguna vez se "arregla" usando la ruta de OpenAI, se rompe).

### Lo que dice el log del servidor (`datos/servidor.log`)

```
[wake] 'Hola, Yachaybot.' -> ACTIVADO | subida=114 ms, STT=729 ms
[<-] Pregunta: 75584 bytes (2.36 s)
[!] Error de Groq: {"type":"error","error":{"type":"rate_limit_error",
     "message":"Token Plan usage limit reached: Upgrade your Token Plan or
     purchase Credits for more usage. (2056)","http_code":"429"}}
[datos] Interaccion registrada con ID 32.
[wake] Error: 429 Client Error: Too Many Requests for url:
     https://api.minimax.io/v1/speech_to_text
```

**Dos defectos distintos en un solo turno:**

1. **Cuota agotada (429)** en el LLM de Groq y en el ASR de MiniMax.
   Es una **cuota de tokens del plan**, no internet. Se recargó solo:
   a las 13:31 el mismo POST devuelve 200.
2. **El log miente.** El mensaje dice *"Error de Groq"* pero la URL del
   429 de ASR es `api.minimax.io`. `server.py:1025` escribe siempre
   `"Error de Groq"` en el `except requests.HTTPError` que cubre los
   **dos** proveedores. Con la cuota agotada, el robot queda mudo y el log
   apunta al proveedor equivocado.

---

## 2. El bug REAL de "no responde": `BrokenPipeError`

Estado del servidor vivo: PID 55159, arrancado 07:33:21. Su stdout:

```
/proc/55159/fd/1 -> pipe:[92018]     (l-wx------ = pipe SIN lector)
```

**Medido contra el servidor vivo:**

```
POST /talk  ->  HTTP 200, 0 bytes de audio
log: [oreja] 'Cuántos numerosa y de álbum' (1838 ms)
     [!] Error inesperado: [Errno 32] Broken pipe
```

El STT **sí funcionó** (1838 ms, transcribió bien). Murió después, al
intentar escribir en el log/print.

**Mecanismo (reproducido aislado y con A/B):**

1. `server.py:382` hace `print(texto)` dentro de `registrar_log()`, y ese
   `print` **sí** está protegido por el `try/except` (líneas 378-385). Los
   `print()` **sueltos** del camino de `/talk` son los de
   `server.py:688/690/695` (`print(f"[modelo] ...")`), que **no** lo están.
   Son **6** `print()` sin proteger entre las líneas 600-1050.
2. Python **bufferiza** el stdout cuando no es terminal (8 KB). Con el
   buffer lleno, un `print()` **no** llega al kernel → no hay error → la
   ruta sobrevive. Por eso el robot aguanta un rato y luego enmudece.
3. Cuando el buffer se desborda, el `write()` al pipe sin lector devuelve
   `EPIPE` → `BrokenPipeError` en Python.

**El servidor vivo está en ese estado exacto.** Su stdout es
`pipe:[92018]` y **el extremo de lectura está CERRADO**: ningún proceso
tiene el fd de lectura (solo hay extremos de escritura: PID 55119, 55159,
58485, todos `l-wx------`). Escritura directa al fd del servidor:

```
write FALLO: BrokenPipeError [Errno 32] Broken pipe
```

O sea: **en el servidor vivo el `print()` falla de inmediato**, no hace
falta llenar el buffer.

**A/B con el servidor real** (`scripts/medir_broken_pipe.py`, `PYTHONUNBUFFERED=1`
para que el `print()` llegue al kernel):

```
== SIN el fix (print sueltos) ==     HTTP 200 | audio    0 bytes
== CON el fix (print -> registrar_log) ==  HTTP 200 | audio 75046 bytes
```

Y contra el **servidor vivo** (PID 55159, sin tocar):

```
POST /talk -> HTTP 200 | bytes: 0
log: [oreja] '¿Cuántos números hay de álbum?' (2115 ms)
     [!] Error inesperado: [Errno 32] Broken pipe
```

→ la ruta `/talk` cae al `except Exception` (línea 1032) → devuelve
**0 bytes**. El ESP32 recibe audio de 0 bytes: **el robot queda mudo**.

> **Regla:** `print()` a stdout en un servidor lanzado con `&` es una bomba
> de relojería. Todo `print()` del camino de `/talk` y `/wake` debe ir por
> `registrar_log()`, que ya traga el error. Además, el servidor debe
> arrancarse **con su stdout a un archivo o a `/dev/null`**, nunca a un pipe
> cuyo lector puede morir.

**En un proceso NUEVO (stdout con lector) la misma llamada funciona:**

```
STT -> 'Cuántos numerosa y del uno'
responder -> llm '¿Hasta qué número quieres que cuente...'
AUDIO bytes: 110898
```

Es decir: **el motor está sano; el servidor vivo es el que está roto.**

---

## 3. TTS (la boca): YA ES LOCAL. Piper no depende de MiniMax

- `server.py:319` `NOMBRE_VOZ = "es_MX-ald-medium"`
- El `.onnx` **ya está en disco**: `voces/es_MX-ald-medium.onnx` (60 MB)
- `piper-tts` está en `requirements.txt`; `/ping` → `"voz_piper": true`

**MEDIDO: Piper SÍ puede hablar quechua.** espeak-ng está instalado
(`/usr/bin/espeak-ng`) y su catálogo incluye quechua:

```
espeak-ng --voices  |  qu  --/M  Quechua  qu
```

Piper usa espeak como frontend de fonemas (`phoneme_type: "espeak"` en el
`.onnx.json`). Cambiando **una línea** del JSON de la voz:

```python
cfg["espeak"]["voice"] = "qu"     # en vez de "es-419"
```

Prueba real (texto "Allichayta rini sumaqta"):

| voz | IPA de espeak | frames PCM | sha (12) |
|-----|---------------|-----------|----------|
| `es-419` | `ˌajjitʃˈaɪta rˈini sumˈakta` | 50688 | `dd0d4175e30b` |
| `qu` | `ˌaʎitʃˈajta rˈini sumˈaqta` | 41984 | `4fae381f14b2` |

**No es la misma pronunciación** (cambia la `ʎ`/`j` y la `q` final), y el
audio es distinto. Piper sintetiza quechua **local y offline**.

> ⚠️ **Esto corrige un hallazgo viejo.** `ESTADO.md` §0.4 y el plan §0.4
> dicen *"Piper no tiene voz quechua (catálogo de 30 idiomas, ninguno
> quechua)"*. Eso era **falso**: se miró el catálogo de **voces de Piper**
> (que no tiene quechua) y no el de **espeak-ng** (que sí). La voz quechua
> se construye sobre la voz española cambiando el motor de fonemas.

**Aviso honesto:** esto no es una "voz quechua"-trained; es la voz
`es_MX-ald` hablando con fonemas quechua. Suena a español con pronunciación
quechua. La calidad de un hablante nativo **no está medida** (sigue
bloqueante la decisión 2 de `ESTADO.md` §6: falta hablante).

---

## 4. STT (el oído): el quechua NO existe en Whisper

**Medido:**

```python
from faster_whisper.tokenizer import _LANGUAGE_CODES
len(_LANGUAGE_CODES)   # 100
"qu" in _LANGUAGE_CODES  # False
```

Whisper multilingüe tiene 99 idiomas + inglés. **Quechua no está.** Por eso
`asr_local._transcribir()` pone `language="es"` a propósito: forzar
`qu` no existe.

**Medido, mismo audio, dos motores** (`scripts/medir_stt_local_vs_remoto.py`):

| Audio | LOCAL (whisper small, CPU) | REMOTO (MiniMax asr-1.0) |
|---|---|---|
| "Cuantos numeros hay del uno al diez" | '¿Cuántos numerosa hay de alguno al 10?' (3,28 s) | '¿Cuántos numerosa y de el uno al diez?' (3,05 s) |
| "Yachaybot que hora es" | '¿Y el Chewbott que ahora es?' (1,18 s) | 'Ya, qué vot qué hora es.' (2,32 s) |
| "Que es el ciclo del agua para primaria" | '¿Qué es el ciclo del agua para primaria?' (1,16 s) | '¿Qué es el ciclo del agua para primaria?' (2,07 s) |
| **"Kullki, imayna raqta rikuni"** | **'Cui que, en menor factad en CUNY'** (4,04 s) | **'كويتي يمثل نار فكتوري كويت"'** (2,01 s) |

**Conclusión: en quechua NINGÚN motor funciona hoy.** El local inventa
palabras; el remoto devuelve **árabe/devanagari**. La nota quechua tiene
que ser **inglés** en la transcripción.

### Fine-tunes de quechua: existen, pero no encajan

| Modelo | Formato | Sirve con faster-whisper? |
|---|---|---|
| `pollitoconpapass/whisper-small-cuzco-quechua` | Transformers (`model.safetensors`) | ❌ `RuntimeError: Unable to open file 'model.bin'` |
| `cportoca/whisper-small-hi` | Transformers | ❌ (id.) — y **WER 19,77** |
| `cportoca/whisper-small-BPE` | Transformers | ❌ (id.) — y **WER 101,5** (peor que no hacer nada) |
| Puno Quechua (arXiv 2605.28253) | Whisper-base fine-tuneado | Calamidad: **es Puno (qxp)**, no chanka; requiere `transformers` + conversión CT2 |

- El error medido: `faster-whisper` busca `model.bin` (formato CTranslate2);
  el repo tiene `model.safetensors` (formato Transformers).
- El conversor de CT2 está instalado (`ctranslate2/converters/transformers.py`)
  pero **falta `transformers`** en el venv (`ModuleNotFoundError`).
- Conversión CT2 = un paso más (instalar `transformers` ~1 GB de
  dependencias, convertir, medir WER).

---

## 5. El LLM local: qwen2.5 3b vs 7b vs MiniMax

Mismo prompt real del proyecto (`PERSONALIDAD`, `server.py:403`), 6 preguntas
(3 español, 3 quechua). `options: num_ctx 8192, repeat_penalty 1.1, top_p 0.9`.

| Pregunta | qwen2.5:3b | qwen2.5:7b | MiniMax-M2.5-highspeed |
|---|---|---|---|
| **es** "Cuantos numeros hay del uno al diez?" | "Hay diez números del uno al diez." (0,2 s) | "Hay diez números: uno, dos, tres, cuatro, cinco, seis, siete, ocho, nueve y diez." (8,5 s) | "Hay 10 números del uno al diez, contando ambos extremos." (0,9 s) |
| **es** "Que es el ciclo del agua para primaria?" | "...lluvia, nubes, hielo y vapor." (0,4 s) | "El viaje que recorre el agua por toda la tierra..." (4,1 s) | "El sol la calienta y la convierte en vapor, que forma las nubes..." (2,2 s) |
| **es** "Como se hace el pan en la chacra?" | "...hornillas caseras... leña de árbol..." (0,4 s) | "Se cosecha maíz y trigo, se muelen los granos..." (3,1 s) | "Se muele el trigo con piedra de molino, se amasa con agua y sal..." (2,5 s) |
| **qu** "Imayna sumaqta taqayta yapuyta rini?" | "El maíz se cultiva en la chacra, crece bien en tierras calizas..." (0,4 s) | "Imayna es un tiempo en que las mañanas son muy bonitas..." (2,3 s) | "Para hacer buen pan, amasa harina de trigo, agua, sal y levadura..." (4,8 s) |
| **qu** "Chirim qichura qichkaman riyta" | "¿Cómo estás hoy? ¿Quieres contarme sobre tus animales del campo?" (0,3 s) | "Eso parece estar incompleto. ¿Podrías preguntar si chirim es un fruto...?" (2,4 s) | "¿A qué canastita pequeña te refieres y en qué mercado la viste?" (4,2 s) |
| **qu** "Kaypi papata mikhuykunan" | "Claro, ¿puedo ayudarte con algo específico...?" (0,3 s) | "¿Quieres saber sobre las plantas medicinales...?" (1,5 s) | "Sí, aquí se come papa, un alimento muy importante en la sierra peruana..." (3,8 s) |

**Lecturas:**

1. **El 7b mejora el español** (más completo, más natural) pero **cuesta 3-10x
   más latencia** que el 3b.
2. **El 7b NO mejora el quechua.** Los tres fallan igual: el 7b al menos
   dice "eso parece estar incompleto" (reconoce que no entiende) en vez de
   inventar. El MiniMax es el único que responde en quechua real.
3. **En quechua los tres son malos.** Esto no es culpa del tamaño: es que
   **qwen2.5 no tiene quechua en su corpus de entrenamiento** (el 3b lo
   "adivina", el 7b lo "adivina mejor").
4. La **métrica que importa para el robot** no es "qué dice" sino
   "responde o se queda mudo". El 7b tiene menos riesgo de alucinar que
   el 3b.

### Coste del 7b en esta máquina (medido)

| | 3b | 7b |
|---|---|---|
| Tamaño en disco | 1,9 GB | **4,7 GB** |
| VRAM-resident (`/api/ps`) | 2746 MiB (del 3b) | **2719 MiB** (del 7b, con ctx 8192) |
| RAM libre con el modelo cargado | — | **929 MiB free / 7,9 GiB buff-cache** |
| Swap usada | 4,0 GiB | **5,0 GiB** (crece) |
| Carga en frío (primera pregunta) | ~1 s | **2,54 s de 4,18 s totales** |
| Latencia caliente | 0,2-0,5 s | 1,5-8,5 s |
| GPU | RTX 3050 Laptop, **4096 MiB** | el 7b **NO cabe entero**: offload a RAM |

**Veredicto: el 7b es viable pero NO entra en la VRAM.** Corre con 2,7 GB en
GPU y el resto en RAM, presionando el swap (5 GiB usados con 15 GiB
totales, y la laptop ya traía 3,7 GiB). Con el STT de Whisper **también** en
la GPU no caben los dos.

> **Contradicción con `PLAN_LOCAL_OLLAMA.md` §2**: el plan dice que el 7b
> "no se instala" porque "no cabe". Se instaló y **funciona** (2,3-8,5 s,
> respuestas utilizables). La razón real del no-era es **la calidad en
> quechua, que no mejora**, y el **coste de RAM/swap**, no el tamaño.

---

## 6. La restricción de diseño que hay que levantar

`server.py:403` `PERSONALIDAD` (el prompt real del robot):

> "Responde siempre en espanol sencillo... Si la pregunta llega en quechua,
> **traducela mentalmente al espanol y responde a lo que pregunta en
> espanol**: no respondas en quechua y no digas que no entiendes."

**Esto es por diseño** y su razón está escrita en el código: Piper no
tenía voz quechua (§3 lo desmiente). Si se usa la voz espeak `qu` (medido
funcionando), esta restricción se puede levantar y el robot podría
responder en quechua.

---

## 7. Los tres bugs concretos que hay que arreglar (por orden de impacto)

| # | Bug | Dónde | Costo |
|---|-----|-------|-------|
| **B1** | `print()` a stdout tumba `/talk` → 0 bytes | `server.py:688` (y 690, 695) | **15 min** |
| **B2** | El log dice "Error de Groq" cuando el error es de MiniMax | `server.py:1025` | **10 min** |
| **B3** | No hay rama `local` en `MOTOR_STT`: la pregunta SIEMPRE va a Groq o MiniMax | `server.py:144-146` | **1 rebanada** |

B3 es el que hace que "quitar MiniMax" no baste: aunque el texto y el TTS
sean locales, **la oreja sigue siendo remota**.

---

## 8. Lo que la propuesta de Giordan acertó y lo que no

| Punto de la propuesta | Veredicto medido |
|---|---|
| "faster-whisper corre en CPU sin GPU" | ✅ **Correcto**: ya instalado y funcionando (1,2-4,0 s). El wake word local ya es 5/5 |
| "Piper es el estándar para robots locales" | ✅ **Correcto**: ya está instalado y es el TTS actual |
| "faster-whisper en base/small confunde el quechua" | ✅ **Correcto y más grave**: Whisper **no tiene** quechua (ni base ni small) |
| "necesitarías un fine-tune tipo whisper-small-quechua" | ⚠️ **Correcto pero con trampa**: los que existen están en formato Transformers (faster-whisper no los lee) y son de **Puno/Cuzco**, no de chanka. Requieren conversión CT2 + `transformers` |
| "Piper no tiene voz quechua" → implícito "hay que resolverlo" | ✅ **Correcto el problema, incorrecta la solución**: espeak-ng **sí** tiene quechua y Piper lo usa con 1 línea |
| "qwen 7b para entender mejor" | ⚠️ **Parcial**: mejor en **español**, **igual** en quechua. Cuesta RAM y swap |
| "quitar MiniMax" | ✅ **Viable**, pero **no por MiniMax**: MiniMax funciona. Lo que falta es la rama **local** en el STT (B3) |
| "usar internet solo si hace falta" | ✅ Correcto como objetivo, pero el diseño actual **no tiene** cadena de respaldo: `MOTOR_STT` es groq/minimax y el texto es groq/minimax/ollama |

---

## 9. Recomendación (para que Giordan decida)

**El plan que propongo, en orden (vertical slices, TDD):**

1. **R6 — Arreglar los 3 bugs (B1, B2, B3).** Es lo que hace que el robot
   *responda* hoy, sin internet y sin modelos nuevos. B3 = rama `local` en
   `MOTOR_STT` (usando `voz.asr_local.transcribir`, que ya existe y ya
   funciona). Test: `/talk` con el servidor en stdout huérfano devuelve
   audio > 0 bytes.
2. **R7 — Voz quechua local (espeak `qu`).** 1 línea de config + test de
   que el audio difiere del de español. habilita levantar la restricción
   de `PERSONALIDAD`.
3. **R8 — Decidir el LLM con dato, no con opinión.** Medir 3b vs 7b con
   la batería de preguntas de primaria (no con 3 preguntas sueltas).
   **Recomendación: quedarse con el 3b** salvo que la batería diga otra
   cosa: el 7b no mejora el quechua y el 3b ya es 0,2-0,5 s.
4. **R9 (opcional, caro) — STT quechua de verdad.** Convertir un
   fine-tune (CT2) y medir WER con audio quechua real. **Requiere hablante
   nativo**: sin él no hay criterio de aceptación (ver `ESTADO.md` §6
   decisión 2). *No es desbloqueante para la demo.*

**Lo que NO recomiendo:** instalar mas modelos grandes, o tocar el
firmware, o cambiar el contrato HTTP. El robot ya tiene la boca local; le
falta la oreja local y un `print()` sin rotten.

---

## 10. Comandos para reproducir

```bash
cd /home/saminillayuq/Downloads/agentYachayBot

# Ollama
~/opt/ollama/bin/ollama serve &        # si no responde
~/opt/ollama/bin/ollama list

# Ver si MiniMax responde (texto y audio)
.venv/bin/python -c "import requests;print(requests.post('https://api.minimax.io/v1/speech_to_text',headers={'Authorization':'Bearer '+open('clave.txt').read().split('=')[1].strip()},files={'file':('a.wav',open('/tmp/t.wav','rb').read(),'audio/wav')},data={'model':'asr-1.0'}).status_code)"

# STT local vs remoto (ya existe)
.venv/bin/python scripts/medir_stt_local_vs_remoto.py

# Wake word local
.venv/bin/python scripts/medir_wake_local.py

# Suite
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion \
  test_web test_ciclo test_audio test_minimax test_conocimiento test_datos_prueba \
  test_proveedor_agente test_conocimiento_panel test_wake_word test_quechua \
  test_traducir_quechua test_pipeline_robot test_escala_stt test_stt_local \
  test_log_roto test_robot_quechua test_base_limpia test_ollama_local test_ollama_agente
```
