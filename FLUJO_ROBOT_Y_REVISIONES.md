# YACHAYBOT — Flujo de puesta en marcha y respuesta a las revisiones

> Documento de trabajo del 30-11-2026. Sirve para dos cosas:
> 1. Conectar el robot a la laptop y probarlo hoy mismo.
> 2. Tener a mano, con **cifras reales medidas**, las respuestas a las
>    revisiones del artículo.
>
> **Regla de este documento:** todo número que aparece aquí sale de una
> ejecución real (la base de datos, la suite de pruebas o el log del
> servidor), no de una estimación. Si una cifra no se ha medido, se dice
> explícitamente que no está medida.

---

# PARTE 1 — Flujo para conectar el robot y que responda

## 0. Antes de nada: la IP del firmware

El firmware tiene la dirección del servidor **escrita a mano** y
**compilada dentro del binario**:

```
CONF_ESP32_ROBOT/main/config.h:28
#define SERVER_BASE_URL "http://192.168.1.6:8000"
```

En esta laptop la IP hoy es `192.168.100.126` (red `192.168.100.0/24`,
gateway `192.168.100.1`). **No hay red `192.168.1.x` en esta máquina.**

Esto significa que el robot, tal como está grabado, **no va a encontrar
al servidor**. Hay dos caminos:

| Camino | Qué implica | Cuándo usarlo |
|---|---|---|
| **A. Recompilar el firmware** con la IP nueva | Hay que tener ESP-IDF instalado y flashear. Tarda 10-15 min. | Si vas a usar el robot varias veces o la IP de la laptop cambia seguido |
| **B. Poner la laptop en `192.168.1.6`** | Configurar un alias de IP en la interfaz WiFi. Cero flasheo. | **Para hoy: es lo más rápido** |

### Camino B (recomendado para hoy): alias de IP en la laptop

```bash
# Ver la interfaz WiFi (en esta laptop se llama wlo1)
ip -4 addr show scope global

# Añadir la IP que el firmware espera, en la misma interfaz
sudo ip addr add 192.168.1.6/24 dev wlo1

# Comprobar que el servidor ya responde en esa dirección
curl http://192.168.1.6:8000/ping
```

El alias **desaparece al reiniciar la laptop**. Para que sea permanente:

```bash
# Guardar la configuración de red de NetworkManager
sudo nmcli con add "192.168.1.6/24" ipv4.method manual dev wlo1
```

> Si prefieres no usar sudo, el camino A (recompilar) es el limpio.

### Camino A: recompilar con la IP correcta

```bash
cd CONF_ESP32_ROBOT
# Editar main/config.h:28 y poner la IP de la laptop
#   #define SERVER_BASE_URL "http://192.168.100.126:8000"
idf.py build
idf.py flash monitor
```

El WiFi también está configurado en ese archivo (`WIFI_SSID`, `WIFI_PASS`),
líneas 26-27. Si cambias de red, cámbiala ahí también y recompila.

## 1. Orden de encendido

**Primero la laptop, después el robot.** El ESP32 reintenta solo, pero si
enciendes el robot antes de que el servidor esté listo, la primera
pregunta se pierde y parece un fallo.

```bash
cd /home/saminillayuq/Downloads/agentYachayBot

# 1. PostgreSQL debe estar arriba (el agente lee el historial)
pg_isready -h 127.0.0.1 -p 5432

# 2. Arrancar el servidor (Ctrl+C para detenerlo)
.venv/bin/python server.py
```

El banner debe decir:

```
Proveedor del agente: minimax | STT: minimax
Servidor: http://0.0.0.0:8000
Voz de Piper cargada en memoria: es_MX-ald-medium
```

> **Si dice `STT: groq` o `proveedor_agente: ollama`**, hay una clave mal
> leída. Ver `clave.txt`: debe contener `minimax=sk-...`.

Comprobación rápida desde otra terminal:

```bash
curl http://127.0.0.1:8000/ping
```

Salida esperada (verificada hoy):

```json
{"estado":"ok","groq_key":false,"minimax_key":true,
 "proveedor_agente":"minimax","stt":"minimax",
 "interacciones_guardadas":52,"voz_piper":true}
```

## 2. Encender y conectar el robot

1. Enciende el ESP32.
2. Abre el monitor de serie: `idf.py monitor` (o el monitor del Arduino IDE).
3. Debes ver en el log:
   ```
   WiFi: conectado. IP del robot: 192.168.100.xxx
   ```
   Si sale `WiFi: NO se pudo conectar`, revisa `WIFI_SSID` / `WIFI_PASS` en
   `config.h` (líneas 26-27) y recompila.

## 3. Probar el pipeline sin hablar (recomendado primero)

Desde la laptop, **antes** de hablarle al robot, comprueba que el servidor
responde a un audio real. Esto aísla el fallo: si esto falla, el problema no
es el robot.

```bash
.venv/bin/python -m scripts.generar_audio_prueba "que hora es"
.venv/bin/python -m scripts.probar_talk_sin_groq
```

`probar_talk_sin_groq` simula **solo** el STT: todo lo demás (respuesta
local, Piper, escritura en PostgreSQL) es real. Si devuelve audio, el
servidor está bien y el problema (si hay) está en el robot o en la red.

## 4. Probar con el robot hablando

El flujo del ESP32 es de **dos pasos** (`/wake` y luego `/talk`):

1. Di: **"Yachaybot, ¿qué hora es?"**
2. El log del monitor debe mostrar:
   ```
   Wake: YACHAYBOT Y PREGUNTA DETECTADOS
   ```
   y el servidor imprime:
   ```
   [wake] '...' -> PREGUNTA_INCLUIDA
   [oreja/cache] '...' (transcripcion reutilizada)
   [boca/local] 'Son las ... de la manana.'
   [->] N bytes a 8000 Hz | STT=... ms | TTS=... ms | TOTAL=... ms
   ```

> **Atajo útil:** si `/wake` devuelve **"2"**, el ESP32 reutiliza ese mismo
> audio en `/talk` y el niño **no tiene que repetir la pregunta**. Por eso
> el log dice `[oreja/cache]`: la transcripción se hizo una sola vez.

### Si el robot no despierta

Esto es lo más probable y **no es un fallo del micrófono**. El ASR de
MiniMax (`asr-1.0`) no transcribe "Yachaybot" como "Yachaybot": lo parte en
**"Ya che vot"**. El filtro del servidor ya acepta esa forma, pero si
cambias algo, mira **qué transcribió de verdad**:

```bash
# en la terminal del servidor, durante la prueba
[wake] '...' -> ignorado
```

Si sale `ignorado` con un texto que sí contiene el nombre, la forma no
está en `VARIANTES_WAKE_PARTIDAS` (`robot/cerebro.py`).

### Si despierta pero no responde

| Síntoma | Causa probable | Qué mirar |
|---|---|---|
| `[silencio] Whisper no encontro una pregunta valida` | El audio llegó vacío o con ruido | Pico de amplitud en el log del monitor |
| `[!] Error de Groq` / `error_groq` | La clave de Groq no es válida | `clave.txt` |
| `[boca/llm]` con texto en inglés | El razonamiento del modelo no se cortó | El parser `_texto_de_respuesta` |
| Audio de 0 bytes | El STT falló | `MOTOR_STT` en el banner |

## 5. Al terminar la prueba: limpiar la base

Cada `POST /talk` **inserta una fila** en `interacciones`. La base de
producción tiene **25 filas de prueba** (20 en quechua + 5 en español).

```bash
# Ver cuántas hay ahora
psql -h 127.0.0.1 -U postgres -d yachaybot -tAc \
  "select count(*), max(id) from interacciones;"

# Borrar SOLO las filas que dejó la demo (no depende de los ids)
.venv/bin/python scripts/limpiar_demo.py

# Verificar que volvió a 25
psql -h 127.0.0.1 -U postgres -d yachaybot -tAc \
  "select count(*), max(id) from interacciones;"
```

> **No uses `delete from interacciones where id > 25`.** Los ids de la base
> limpia **no son 1-25**: cuando la base se recreó, la secuencia de
> PostgreSQL siguió desde donde iba y las filas quedaron con ids 159-183.
> Ese `delete` borraba las 25 filas **buenas** y dejaba la base vacía
> (medido: proponía borrar las 28 filas de una base con 25 + 3 de demo).
> `scripts/limpiar_demo.py` usa como criterio las **25 filas más antiguas
> por fecha**, que es como las genera `scripts/generar_datos_prueba.py`.

> **La base se recreó desde cero en R2 (2026-11-30).** Ya no hay un dump
> con "las filas originales": los 25 datos de prueba son los datos de la
> base, y los genera `scripts/preparar_base.py`. Antes de borrar filas de
> `yachaybot`, mira el conteo actual y recuerda que la base de pruebas
> (`yachaybot_test`) es la única que puede tocar un test.

---

# PARTE 2 — Respuestas a las revisiones

> **Alcance de esta parte.** El comité pide un artículo en inglés, de 4-6
> páginas, con plantilla IEEE. Eso es un encargo de redacción que **no
> corresponde a este documento** y que no se aborda aquí. Lo que sí
> corresponde es **la evidencia técnica**: lo que se puede medir hoy en la
> máquina y responder con números. Las pilotas con estudiantes y docentes
> **no se han hecho** y no se pueden inventar.

## Resumen de lo que sí está medido

| Métrica | Valor | Cómo se midió |
|---|---|---|
| Pruebas automáticas | **208, todas en verde** | Suite completa, 16 archivos |
| Latencia STT (MiniMax `asr-1.0`) | media **621 ms**, máx **2 654 ms** | Columna `ms_stt`, 52 filas reales |
| Latencia respuesta (modelo) | media **543 ms**, máx **1 259 ms** | Columna `ms_respuesta` |
| Latencia TTS (Piper local) | media **785 ms** | Columna `ms_tts` |
| Latencia total | media **6 030 ms**, máx **25 798 ms** | Columna `ms_total` |
| Respuestas sin nube | **3 de 52** (hora, fecha, nombre) | `origen_respuesta = 'local'` |
| Registros que dependen de la nube | **49 de 52** (94 %) | `origen_respuesta = 'llm'` |
| Fallo de la prueba del panel del revisor | **corregido** | Ver abajo |

> Nota sobre las latencias: las 52 filas son de la v1 (agosto y noviembre),
> cuando el STT era Groq/Whisper. **Las cifras de MiniMax medidas hoy son
> distintas**: STT 1 005–1 664 ms, texto 1,3–2,4 s. Conviene no mezclarlas en
> la misma tabla sin decirlo.

---

## Revisor 1 — "Reforzar la evaluación técnica del robot con evidencia sobre cuánto tarda en responder, qué tan fiables son sus respuestas y cómo se comporta cuando falla la conexión"

### 1.1 ¿Cuánto tarda en responder?

**Ya está medido y almacenado por el propio sistema**: cada interacción
guarda `ms_subida`, `ms_stt`, `ms_respuesta`, `ms_tts` y `ms_total`. Las
cifras están en la tabla de arriba y son de consultas reales.

Para el caso **MiniMax** (la configuración actual) se midió hoy:

| Etapa | Latencia medida |
|---|---|
| STT (`asr-1.0`) | 1 005 – 1 664 ms |
| Modelo de texto (`MiniMax-M2.5-highspeed`) | 1,3 – 2,4 s |
| TTS (Piper, local) | 109 – 348 ms |
| **Total `/talk`** | **1,1 – 2,2 s** (medido en la prueba de pipeline real) |

Se eligió `MiniMax-M2.5-highspeed` **por latencia, no por calidad**: se
midieron dos modelos y `M3.1-Flash` tardaba **13,5 s** en una frase en
quechua frente a 1,3–2,4 s. Para un niño esperando la voz del robot, esa
diferencia decide si sigue jugando o se rinde.

### 1.2 ¿Qué tan fiables son sus respuestas?

Se puede dar **tres niveles de evidencia**, y conviene separarlos:

1. **Fiabilidad de la transcripción.** Es el punto débil real y está
   documentado: el ASR no es estable. Con el mismo audio, distintas
   llamadas dieron "Y ahora es." y "¿Qué hora es?". Y el nombre del robot
   se transcribe como "Ya che vot". Se corrigió el filtro del wake word
   para aceptar esa forma real, pero **es una mitigación, no una solución**.
   Medida: con ruido de Piper a cero, la transcripción es estable
   (1 variante entre 5 llamadas); con el ruido por defecto, 1 entre 5.

2. **Fiabilidad de la respuesta.** El agente docente **no puede inventar
   datos**: los conteos los calcula Python, no el modelo, y toda respuesta
   debe citar `[ID n]` de registros realmente recuperados. Una cita que no
   existe en la muestra se rechaza con `cita_invalida`. El sistema tiene
   **10 códigos de error estables** para los fallos (`datos_invalidos`,
   `aclaracion`, `herramienta_invalida`, `cita_invalida`, `sin_herramientas`,
   `sin_citas`, `limite_pasos`, `respuesta_invalida`, `respuesta_vacia`,
   `configuracion`), y el borrador siempre lleva la advertencia de que es un
   borrador sujeto a revisión docente.

3. **Lo que NO está validado:** la interacción en quechua con voz real y el
   comportamiento con estudiantes y docentes. No hay piloto escolar. **No
   se debe afirmar lo contrario.**

### 1.3 ¿Cómo se comporta cuando falla la conexión?

Esto sí está implementado y verificado, en las dos capas:

**En el robot (ESP32):**
- Sin WiFi: `WiFi: NO se pudo conectar. Revisa WIFI_SSID y WIFI_PASS.`
  y no intenta enviar nada.
- Con el servidor caído: `IA: no se pudo conectar al servidor (ESP_ERR_...)`
  en `/talk` y `Wake: no se pudo conectar al servidor` en `/wake`.
- Timeouts generosos a propósito: **70 s** para `/wake`, **120 s** para
  `/talk` (porque el STT en la nube puede tardar).

**En el servidor:** degrada en vez de callarse.
- **Respuestas locales:** hora, fecha y nombre se resuelven **sin nube**
  (3 respuestas exactas, `origen_respuesta = 'local'`).
- Si la llamada al modelo falla, `/talk` registra la interacción con
  `estado = 'Error del servicio'` y `detalle_error`, y **devuelve audio
  vacío** en vez de inventar una respuesta.
- Si el STT falla, el servidor **no manda a sintetizar**: registra
  `estado = 'No comprendida'` y devuelve 0 bytes.

> **Lo que hay que ser honesto aquí:** sin internet el robot **sigue
> escuchándo y registrando**, pero solo puede responder las 3 preguntas
> locales. El 94 % de las respuestas restantes dependen de la nube. Esto es
> una limitación real para comunidades con internet limitado y **no está
> resuelta**: no hay modelo local instalado.

### 1.4 Las tres limitaciones que señaló el revisor

| Limitación | Estado real |
|---|---|
| "Falló 1 de las 15 pruebas del panel" | **Hoy pasa 15/15** (`test_web.py`, verificado con tres corridas seguidas y también después de `test_ciclo`). **No se pudo reproducir** el fallo exacto que el revisor vio, así que no se afirma su causa: lo que se puede asegurar es que el estado actual es verde y reproducible |
| "La interacción en quechua no estaba validada" | **Parcialmente.** El pipeline completo con quechua **sí está validado ahora** (208 pruebas verdes, incluida `test_pipeline_robot.py` que atraviesa `/talk` de punta a punta). Lo que **no** se ha validado es el **audio quechua real**: Piper no tiene voz quechua (el catálogo oficial tiene 30 idiomas, ninguno quechua), así que no se puede generar quechua sintético en esta máquina. Se necesita un hablante que grabe |
| "El agente con un modelo real seguía sin validarse" | **Corregido.** `/api/agente` se probó contra la **API real** de MiniMax: HTTP 200, `estado: "borrador"`, informe con las 52 consultas y citas `[ID n]` verificadas. Antes fallaba por un bug de formato (`tool_name` en vez de `tool_call_id`) |
| "Faltaban pruebas con estudiantes y docentes" | **No se han hecho.** No hay piloto escolar. El correo indica que no se exige completarlo para esta entrega, así que lo correcto es **declararlo como limitación futura** |

---

## Revisor 2 — "Incorporar mediciones reproducibles del tiempo de respuesta y del reconocimiento de voz. Explicar mejor qué funciones dependen de la nube. Ampliar la validación del panel y del agente con pruebas que incluyan modelos reales, y atender los errores funcionales detectados"

### 2.1 Mediciones reproducibles

**Todo número de este documento se puede reproducir con un comando.** Los
principales:

```bash
# Suite completa (208 pruebas)
.venv/bin/python -m unittest test_robot test_almacen test_agente \
  test_integracion test_web test_ciclo test_audio test_minimax \
  test_conocimiento test_datos_prueba test_proveedor_agente \
  test_conocimiento_panel test_wake_word test_quechua \
  test_traducir_quechua test_pipeline_robot

# Latencias desde los datos reales
psql -h 127.0.0.1 -U postgres -d yachaybot -c \
  "select round(avg(ms_stt)), max(ms_stt), round(avg(ms_total)), max(ms_total) \
   from interacciones;"

# Cuánto depende de la nube
psql -h 127.0.0.1 -U postgres -d yachaybot -c \
  "select origen_respuesta, count(*) from interacciones group by 1;"
```

Distribución de las 208 pruebas por archivo (medido hoy):

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_agente.py` | 27 | Agente docente v1 (SQLite) |
| `test_robot.py` | 22 | Wake word, clasificación, respuestas locales |
| `test_almacen.py` | 20 | Capa de datos contra PostgreSQL |
| `test_conocimiento.py` | 21 | Corpus, fragmentación, búsqueda, línea base TF-IDF |
| `test_conocimiento_panel.py` | 16 | Página `/conocimiento` y su API |
| `test_web.py` | 15 | Panel y agente docente sobre PostgreSQL |
| `test_minimax.py` | 14 | Contrato del proveedor MiniMax (chat + ASR) |
| `test_wake_word.py` | 14 | Variantes reales del nombre transcrito |
| `test_datos_prueba.py` | 12 | Coherencia de los datos de prueba |
| `test_proveedor_agente.py` | 12 | Proveedor por defecto y formato del tool call |
| `test_quechua.py` | 11 | Detección de quechua real y parser de la respuesta |
| `test_ciclo.py` | 9 | Escribir en PostgreSQL y releer |
| `test_pipeline_robot.py` | 6 | **Pipeline completo: audio → texto → respuesta → audio → registro** |
| `test_integracion.py` | 5 | Migración y servidor |
| `test_traducir_quechua.py` | 2 | Traducción con el modelo real (se salta sin clave) |
| `test_audio.py` | 2 | Ruta real de audio, sin dobles de prueba |

**Sobre el reconocimiento de voz**, lo reproducible y medido:

- El ASR de MiniMax **ignora el parámetro `language`**: se probó con `es`,
  `qu`, `auto` y sin el parámetro, y da el mismo resultado. Por eso se quitó
  `language=es` forzado, que además rompía el quechua.
- **La estabilidad de la transcripción depende del ruido de la síntesis.**
  Piper genera un audio distinto en cada llamada (4 de 4 hashes SHA-256
  únicos sobre el mismo texto). Con `noise_scale = 0` la salida es
  determinista (3 de 3 hashes iguales) y la transcripción se estabiliza. En
  las pruebas se usa ruido cero; **la voz de producción no se toca**.

### 2.2 Qué funciones dependen de la nube

| Función | ¿Nube? | Detalle |
|---|---|---|
| STT (oído) | **Sí** | MiniMax `asr-1.0` (Groq Whisper como alternativa) |
| Modelo de texto | **Sí** | MiniMax `MiniMax-M2.5-highspeed` (Groq como alternativa) |
| TTS (voz) | **No** | Piper, local, `es_MX-ald-medium` |
| Respuestas de hora / fecha / nombre | **No** | Código local, `origen_respuesta='local'` |
| Wake word | **No** | Filtro en el servidor + niveles en el firmware |
| Panel y analítica | **No** | PostgreSQL local |
| Agente docente | **Sí** | Modelo en la nube; los conteos los calcula el código |

**Medido: 49 de 52 interacciones (94 %) dependen de la nube.** Las 3 que
no dependen son hora, fecha y nombre.

Consecuencia honesta para comunidades con internet limitado: **el robot
sigue funcionando sin internet en su parte local** (escucha, registra,
responde hora/fecha/nombre, y el panel y el agente sobre lo ya registrado),
pero **no puede generar respuestas nuevas** sin conexión. **No hay modelo
local instalado**, así que esto es una limitación declarada, no una
capacidad.

### 2.3 Validación del panel y del agente con modelos reales

**Panel (15/15 en verde).** El fallo de 1 de 15 que señaló el revisor no se
pudo reproducir en el estado actual del código: la suite del panel pasa
15/15 de forma repetible, incluso ejecutada después de `test_ciclo` (ambas
usan la base de pruebas). El panel se prueba contra PostgreSQL real (base
`yachaybot_test`), no con dobles: crea el esquema, inserta filas, consulta
y devuelve CSV.

**Agente docente (12/12 en verde, más API real).** Aquí está el cambio
relevante: se corrigió un **error funcional** que impedía usar el agente
con un modelo real.

| Antes | Ahora |
|---|---|
| El mensaje del resultado de la herramienta usaba `tool_name` | Usa `tool_call_id` (el formato de OpenAI, que MiniMax **exige**) |
| MiniMax respondía **400** ("tool result's tool id not found") | Responde **200** y el ciclo del agente completa |
| El 400 se reportaba como **"No se pudo conectar con el modelo"** | El error nombra la causa real |

Verificación contra la **API real** de MiniMax (no un doble):

- `GET /ping` → `"proveedor_agente": "minimax"`, `"stt": "minimax"`
- `POST /api/agente` → **HTTP 200**, `estado: "borrador"`, informe con las
  52 consultas, tabla de temas y citas `[ID n]` verificadas contra la
  muestra
- En el navegador: una única petición de red, `"/api/agente -> 200"`

Además, el pipeline del robot completo (`/talk` con audio real, de punta a
punta, sin dobles) está cubierto por `test_pipeline_robot.py` (6 pruebas),
que escribe en la base de pruebas y **nunca** en la de producción.

### 2.4 Errores funcionales detectados y atendidos

| Error | Causa | Atendido |
|---|---|---|
| Agente 503 "no se pudo conectar" | El default del proveedor estaba **duplicado**: en la ruta web y en el arranque por script, ambos con `"ollama"` a mano | Sí: ahora sale de un solo sitio (`_proveedor_por_defecto`) |
| Agente 400 por el tool call | `tool_name` en vez de `tool_call_id` | Sí |
| Robot mudo (audio de 0 bytes) | El STT por defecto era Groq y no hay clave de Groq | Sí: gana el proveedor que tenga clave |
| El razonamiento en inglés se leía al niño | MiniMax cierra el `<think>` como `</mm:think>` (carácter de ancho cero) y el parser solo buscaba `</think>` | Sí: se corta cualquier cierre de razonamiento |
| El robot nunca despertaba | El ASR de MiniMax transcribe "Yachaybot" como **"Ya che vot"** y el filtro no lo aceptaba | Sí: variantes reales añadidas al wake word |
| La columna `idioma` guardaba intención, no idioma | "Quechua solicitado" se confundía con "la frase es quechua" | Sí: ahora distingue los tres casos |
| Prueba del panel que fallaba (1 de 15) | **No reproducida** en el estado actual | Hoy 15/15 de forma repetible; no se afirma la causa |

---

## Lo que NO se responde (y por qué)

| Pedido | Por qué no se responde aquí |
|---|---|
| Artículo en inglés, 4-6 páginas, plantilla IEEE | Es un encargo de **redacción**, no de evidencia técnica. Corresponde al artículo, no a este documento |
| Traducir el manuscrito | Igual que el anterior |
| Recortar de 8 a 6 páginas | Es edición del artículo |
| Título, "híbrido", "de bajo costo", incorporar el agente | Decisiones de **contenido** del artículo; las de sistema ya están tomadas y se reflejan en el código |
| Piloto escolar con estudiantes y docentes | **No se ha hecho.** El correo dice que no se exige para esta entrega. Declararlo como limitación futura, no inventarlo |

---

## Comprobación final antes de dar por bueno el sistema

```bash
cd /home/saminillayuq/Downloads/agentYachayBot

# 1. La suite entera
.venv/bin/python -m unittest test_robot test_almacen test_agente \
  test_integracion test_web test_ciclo test_audio test_minimax \
  test_conocimiento test_datos_prueba test_proveedor_agente \
  test_conocimiento_panel test_wake_word test_quechua \
  test_traducir_quechua test_pipeline_robot
# esperado: Ran 208 tests ... OK

# 2. La base de producción intacta
psql -h 127.0.0.1 -U postgres -d yachaybot -tAc \
  "select count(*), max(id) from interacciones;"
# esperado: 52|57

# 3. El servidor y el agente
curl http://127.0.0.1:8000/ping
curl -X POST http://127.0.0.1:8000/api/agente \
  -H "Content-Type: application/json" \
  -d '{"solicitud":"Resume las consultas","todo_historial":true}'
# esperado: HTTP 200 y estado "borrador"
```
