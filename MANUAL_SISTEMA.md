# YACHAYBOT — Manual del sistema

Qué es, qué hace cada carpeta y cómo se levanta. Orientativo: suficiente
para entender el sistema, sin detalles de implementación.

---

## 1. Qué es el sistema

YACHAYBOT es un **robot educativo** para escuelas rurales de Tayacaja
(Huancavelica, Perú). El robot físico es un **ESP32** con micrófono y
altavoz; el "cerebro" es un **servidor Flask en una laptop**.

```
  Niño habla
      ↓ (audio, HTTP)
  ESP32  ──────►  Servidor Flask
                        │
                        ├─► STT: transcribe el audio (Groq o MiniMax)
                        ├─► Cerebro: clasifica el tema y responde
                        ├─► TTS: sintetiza la voz (Piper)
                        └─► PostgreSQL: guarda la interacción
                              ↓
                        Panel web (docente)  +  Agente docente (IA)
                              ↓
                        ESP32 reproduce el audio
```

El **agente docente** es una IA que consulta el historial de las
interacciones y redacta borradores (informes, actividades) para que el
docente revise. No da notas ni decide: redacta.

---

## 2. Las dos piezas del proyecto

| Pieza | Dónde vive | Qué es |
|---|---|---|
| **Servidor** (esta carpeta) | `agentYachayBot/` | Python + Flask + PostgreSQL. Cerebro, voz, datos, panel, agente |
| **Firmware** | `agentYachayBot/CONF_ESP32_ROBOT/` | C++ del ESP32-S3. Su propio repositorio git, sus propios commits |

Se comunican por un **contrato HTTP fijo**, documentado en
`CONF_ESP32_ROBOT/ESTADO.md`:

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/wake` | El robot pregunta "¿estás ahí?". Responde `"0"`, `"1"` o `"2"` |
| `POST` | `/talk` | El robot manda el audio del niño. Responde **audio PCM a 8 kHz** |
| — | Puerto | `8000` |
| — | Cabecera | `X-Yachay-Token` (opcional, para el agente) |

**El borde es fijo**: cambiar el servidor obliga a cambiar el cliente en el
mismo commit. Cambiar el interior de cada lado es libre.

---

## 3. Qué hace cada carpeta

```
agentYachayBot/
├── server.py            ← composition root: solo cablea. Arranca TODO.
├── almacen/             ← FRONTERA DE DATOS. Único acceso a PostgreSQL.
├── robot/               ← Cerebro del robot. Wake word, temas, respuestas.
├── voz/                 ← STT + TTS. (La voz vive hoy en server.py)
├── web/                 ← Rutas Flask: panel + agente docente.
├── conocimiento/        ← Corpus, embeddings y búsqueda semántica (RAG).
├── templates/           ← HTML del panel y del agente.
├── alembic/             ← Versionado del esquema de la base.
├── scripts/             ← Utilidades de línea de comandos.
├── docs/                ← PRD, Kanban y el plan del RAG en quechua.
├── evidencias/          │ 
├── bd/                  ← Dumps SQL de la base (respaldo).
├── fuentes_corpus/      ← PDF oficiales del MINEDU (no se versiona).
├── datos/               ← Base SQLite de la v1 + archivos locales (no se versiona).
├── voces/               ← Voz Piper (no se versiona).
├── CONF_ESP32_ROBOT/    ← Firmware del ESP32 (repositorio git propio).
├── respaldo/            ← Respaldo del proyecto anterior (no se versiona).
├── ESTADO.md            ← Bitácora viva: estado real y próximos pasos.
└── matt.txt             ← Metodología de trabajo (fuente de verdad).
```

### `almacen/` — la frontera de datos

Único lugar del proyecto que habla con PostgreSQL. Cuatro archivos:

| Archivo | Para qué |
|---|---|
| `config.py` | La URL de la base y el nombre de la aplicación |
| `esquema.py` | Las tablas (ORM + Core). `interacciones`, `metadatos` |
| `repositorio.py` | Las operaciones con significado: registrar, contar, agrupar |
| `sesiones.py` | Abre y cierra una sesión por petición |

**Regla:** si un módulo fuera de `almacen/` importa `sqlalchemy`, es un
error. Así el SQL es visible y está en un solo sitio.

### `robot/` — el cerebro

`cerebro.py`: detecta la palabra de activación ("Yachaybot", con
tolerancia a las variantes que el reconocimiento de voz produce),
**clasifica el tema** de la pregunta (Matemática, Comunicación, Ciencia,
Personal…) y devuelve **respuestas locales** para las preguntas frecuentes.

**No toca la base de datos.** Si un niño pregunta la hora, no hace falta
llamar a una IA: el robot contesta al instante.

### `voz/` — el audio

StT (transcripción) y TTS (sintetización). **Ahora mismo está vacío**: la
lógica de voz sigue en `server.py` y está pendiente de mover. La carpeta
existe para que la separación quede clara.

### `web/` — las rutas

| Archivo | Qué expone |
|---|---|
| `panel.py` | El panel del docente: `/`, `/dashboard`, `/conocimiento`, `/ping`, las APIs y el CSV |
| `agente.py` | El agente docente: `/agente` y `/api/agente`, con su herramienta `resumir_historial` |

`crear_panel()` construye la aplicación Flask y devuelve la app con sus
rutas ya registradas. `server.py` la usa y le añade `/wake` y `/talk`.

### `conocimiento/` — la base de conocimiento (RAG)

| Archivo | Qué hace |
|---|---|
| `nucleo.py` | Carga el corpus, lo fragmenta, calcula embeddings y busca por similitud |
| `servicio.py` | Cache y formato de datos para el panel |
| `datos/` | `corpus_prueba.json` (12 documentos) y `embeddings.npy` |

Sirve para que el agente recupere material curricular en lugar de
inventarlo. **Hoy el corpus es de prueba** y el panel lo dice con un aviso
visible.

### `alembic/` — el historial del esquema

Cada cambio en las tablas es una **migración** con número de versión.
Se aplican con `python -m alembic upgrade head`. Los datos nunca se
tocan a mano.

### `scripts/` — utilidades

| Script | Para qué |
|---|---|
| `configurar_clave.py` | Guarda la clave del proveedor (Groq / MiniMax) sin mostrarla |
| `preparar_base.py` | Crea la base y aplica el esquema |
| `migrar_sqlite_a_postgres.py` | Migra el histórico de la v1 (idempotente) |
| `generar_embeddings.py` | Calcula el `.npy` de los vectores del corpus |
| `generar_datos_prueba.py` | Genera interacciones coherentes para probar el panel |
| `probar_minimax.py` | Comprueba si la clave de MiniMax responde |
| `probar_sintesis.py` | Prueba solo el TTS, sin Groq |
| `probar_talk_sin_groq.py` | Prueba `/talk` completa simulando solo el STT |
| `diagnosticar_agente_minimax.py` | Muestra el error real del agente |
| `reparar_corpus.py` / `reescribir_corpus.py` | Limpian el corpus (el validador es un test) |

### Los documentos de trabajo

Los `docs/` del Hito II y los planes por fase **se borraron** (2026-11-30):
ya no describían el trabajo actual y solo añadían ruido. El estado real
vive en **`ESTADO.md`** (la bitácora) y en la skill del proyecto.

| Documento | Qué es |
|---|---|
| `ESTADO.md` | **La bitácora viva**: estado real, decisiones, bloqueos, próximos pasos |
| `MANUAL_SISTEMA.md` | Este manual: qué es el sistema y cómo se levanta |
| `FLUJO_ROBOT_Y_REVISIONES.md` | El flujo para conectar el robot + las respuestas a las revisiones |
| `matt.txt` | La metodología de trabajo (fuente de verdad del CÓMO) |

### `bd/` — el respaldo de la base

Dumps SQL: el esquema solo, los datos solo, y el completo. Sirven para
reconstruir la base en otra máquina. **No son la base viva**: la base
viva es PostgreSQL.

**Son la fuente de verdad de qué filas son originales** (52 filas, id
máximo **57**). Antes de borrar filas de `yachaybot`, comparar con
`bd/datos_yachaybot.sql`.

Para restaurar:

```bash
# El dump de datos es data-only: el esquema va PRIMERO.
psql -h 127.0.0.1 -U postgres -d yachaybot_prueba -f bd/esquema_yachaybot.sql
psql -h 127.0.0.1 -U postgres -d yachaybot_prueba -f bd/datos_yachaybot.sql

# O el dump completo, que ya trae las dos cosas:
psql -h 127.0.0.1 -U postgres -d yachaybot_prueba -f bd/yachaybot_completo.sql
```

> `datos/` **no** sustituye a `bd/`: es el log del servidor, la bitácora
> del agente y la SQLite de la v1 (`yachaybot.db`, el SHA `54fbc3d4…` que
> cita el informe). La base viva es PostgreSQL.

---

## 4. Cómo se levanta

### Linux (el único flujo soportado)

Windows quedó fuera de alcance: no hay scripts `.bat`, todo se hace con
comandos.

```bash
cd ~/Downloads/agentYachayBot

# 1. Dependencias (solo la primera vez)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python descargar_voz.py

# 2. PostgreSQL arrancado
sudo systemctl start postgresql        # si no responde

# 3. Base de datos: crea, aplica el esquema y migra el histórico.
#    Repetible.
.venv/bin/python -m scripts.preparar_base

# 4. Arranca el servidor. Deja esta terminal abierta.
.venv/bin/python server.py
```

El **log del servidor** queda en `datos/servidor.log`. Para seguirlo:

```bash
tail -f datos/servidor.log
```

> **El log va a un archivo, no a la terminal, a propósito.** Si el servidor
> se arranca con el stdout en un pipe sin lector, cada `print()` falla y
> las rutas devuelven 500: el firmware lo reporta como "frase ignorada".
> Por eso `registrar_log()` nunca deja escapar un error de escritura.

En otra terminal, para comprobar que está arriba:

```bash
curl http://127.0.0.1:8000/ping
# debe responder: {"almacen": "postgresql", ...}
```

### El panel (dashboard)

Con el servidor arriba:

```
http://127.0.0.1:8000/dashboard
```

> **Ojo con el filtro por defecto:** el panel muestra por defecto "Últimos
> 30 días". Si el historial es de otra fecha, se ve vacío. Para ver todo:
> `http://127.0.0.1:8000/dashboard?dias=0&tema=Todos`. Cuando el filtro
> oculta datos, el propio panel avisa y ofrece el atajo.

Otras pantallas:

| URL | Qué es |
|---|---|
| `/dashboard` | El panel del docente: estadísticas, temas, filtrado por fecha |
| `/conocimiento` | La base de conocimiento: el corpus, sus fragmentos y la búsqueda |
| `/agente` | El agente docente: le preguntas y redacta borradores |
| `/ping` | El chequeo de salud del servidor |

### Cómo se conecta el robot

1. El ESP32 y la laptop deben estar en la **misma red**.
2. La IP de la laptop debe coincidir con `SERVER_BASE_URL` en el
   firmware (`CONF_ESP32_ROBOT/main/`).
3. El puerto **8000** tiene que estar abierto en el firewall:
   `sudo ufw allow 8000/tcp` (si usas `ufw`).
4. Se enciende el robot. Debería oírse la palabra de activación y, tras
   hablar, el robot responde.

Si el robot no responde, el orden de diagnóstico es: **¿responde
`/ping`?** → ¿llega la petición a `/talk`? → ¿la transcripción es
correcta? → ¿se sintetizó el audio? El log del servidor dice en qué etapa
falló (`[oreja]`, `[boca]`, `[->]`, `[datos]`).

---

## 5. La base de datos

**PostgreSQL es el almacén único.** La base SQLite de la v1 queda como
histórico y respaldo; el sistema ya no escribe en ella.

| Elemento | Detalle |
|---|---|
| Servidor | `127.0.0.1:5432`, rol `postgres` |
| Base de desarrollo | `yachaybot` |
| Base de pruebas | `yachaybot_test` |
| Driver | **psycopg v3** (`psycopg[binary]`), no psycopg2 |
| Tablas | `interacciones`, `metadatos`, `alembic_version` |

Configurable con la variable `YACHAYBOT_DB_URL`.

### La tabla `interacciones`

Una fila por cada interacción del robot. Las columnas que importan:

| Columna | Qué guarda |
|---|---|
| `pregunta` / `pregunta_normalizada` | Lo que dijo el niño, y su forma normalizada |
| `respuesta` | Lo que respondió el robot |
| `origen_respuesta` | De dónde salió la respuesta: `local`, `modelo`, `agente`… |
| `tema` | El área (Matemática, Comunicación, Ciencia…) |
| `idioma` | El idioma detectado |
| `estado` | `Respondida` / error |
| `ms_stt`, `ms_respuesta`, `ms_tts`, `ms_total` | Las latencias de cada etapa |
| `audio_guardado` / `archivo_audio` | Si se guardó el audio (**por defecto NO**) |

> **Nota sobre el audio:** `YACHAYBOT_GUARDAR_AUDIO=1` lo activa. Por
> defecto está **apagado**: son menores de edad y sus voces son datos
> sensibles.

---

## 6. El agente docente

Un LLM que consulta el historial y redacta borradores.

**Reglas del contrato (no cambian sin decidirlo explícitamente):**

- **Una sola herramienta**: `resumir_historial`, sin parámetros libres.
  Los filtros vienen del formulario, no del modelo.
- **El modelo redacta; los conteos los calcula el código.** El texto es
  un borrador para revisión docente.
- Toda respuesta cita `[ID n]` de registros realmente recuperados. Una
  cita fuera de la muestra se rechaza (`cita_invalida`).
- Máximo 4 rondas.
- Códigos de error estables: `datos_invalidos`, `aclaracion`,
  `herramienta_invalida`, `cita_invalida`, `sin_herramientas`, `sin_citas`,
  `limite_pasos`, `modelo_no_disponible`, `tiempo_agotado`,
  `datos_no_disponibles`, `respuesta_invalida`.

**Proveedores:** Groq, MiniMax u Ollama (local), según
`YACHAYBOT_AGENT_PROVIDER`. La clave se lee de `clave.txt` con el formato
`proveedor=clave`.

---

## 7. Pruebas

218 pruebas, en la raíz del proyecto:

```bash
.venv/bin/python -m unittest test_robot test_almacen test_agente \
  test_integracion test_web test_ciclo test_audio test_minimax \
  test_conocimiento test_datos_prueba test_proveedor_agente \
  test_conocimiento_panel test_wake_word test_quechua \
  test_traducir_quechua test_pipeline_robot test_log_roto test_stt_local
```

Sin clave de Groq ni de Ollama las pruebas **siguen verdes**: los modelos
son dobles de prueba. La inferencia real no está validada en esta máquina.

Guardia contra errores de nombres indefinidos:

```bash
.venv/bin/python -m pyflakes server.py almacen/*.py robot/*.py web/*.py
```

---

## 8. Seguridad de los datos de los niños

Decisiones tomadas:

| Decisión | Estado |
|---|---|
| **Audio de los niños** | **NO se guarda.** Solo texto. Ya es el comportamiento por defecto |
| **Identidad** | Se guarda como **alias anónimo**, no el nombre real. Son menores de edad |
| **Contraseña del agente** | `YACHAYBOT_TOKEN` opcional → cabecera `X-Yachay-Token` |

**El firmware no manda `X-Yachay-Token`.** Si activas el token en el
servidor, el robot empieza a recibir 401 y deja de responder: hay que
cambiar los dos lados en el mismo commit.

---

## 9. Glosario rápido

| Palabra | Qué significa |
|---|---|
| **STT** | *Speech to Text*: convierte el audio en texto |
| **TTS** | *Text to Speech*: convierte el texto en audio |
| **Wake word** | La palabra que activa el robot ("Yachaybot") |
| **Embeddings** | Vectores que representan el significado de un texto |
| **RAG** | Recuperar material relevante y responder con ese material, en vez de inventar |
| **Corpus** | El conjunto de documentos que usa el RAG |
| **Fragmento** | La unidad que se vectoriza y se recupera (un párrafo con su título) |
| **LGTM / composition root** | El archivo que solo cablea y arranca (aquí, `server.py`) |

---

## 10. Dónde seguir

| Quiero… | Miro… |
|---|---|
| El estado real y los próximos pasos | `ESTADO.md` |
| La fase de RAG en quechua y el corpus | `docs/PLAN_RAG_QUECHUA.md` |
| Por qué el sistema está así | `AGENTS.md` |
| El firmware del robot | `CONF_ESP32_ROBOT/ESTADO.md` |
| El manual de uso del agente | `README_AGENTE.md` |
| La metodología de trabajo | `matt.txt` |
