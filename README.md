# YACHAYBOT — instalación y uso (Linux)

Robot educativo con agente de apoyo docente. El ESP32 manda audio al
servidor Flask por HTTP; el servidor transcribe, responde y sintetiza con
Piper; PostgreSQL guarda el historial; el panel web muestra la analitica y
el agente docente consulta ese historial.

Esta es la **versión 2**: el almacén único es PostgreSQL. La base SQLite de
la v1 queda como histórico y respaldo (el sistema ya no escribe en ella).

> **¿Primera vez con el sistema?** Lee **[`MANUAL_SISTEMA.md`](MANUAL_SISTEMA.md)**:
> qué es, qué hace cada carpeta y cómo se levanta el robot y el dashboard.
> Este README es la guía de instalación paso a paso.

> **Rama de trabajo:** `principal`. `main` conserva el Hito II congelado
> (el informe cita su SHA-256).

> **El desarrollo es solo en Linux.** Windows quedó fuera de alcance: por eso
> no hay scripts `.bat`. Todo se hace con los comandos de este README.

## Requisitos

| Componente | Versión | Nota |
|---|---|---|
| Python | 3.10 o superior | 3.14 verificado |
| PostgreSQL | 16 o superior | 18.6 verificado en desarrollo |
| Piper TTS | vía `piper-tts` | la voz se descarga sola |
| faster-whisper | vía `faster-whisper` | STT local: reconoce el nombre del robot |

## Puesta en marcha (5 pasos)

1. **Entorno y dependencias** — crea el venv e instala lo que dice
   `requirements.txt`:

   ```bash
   cd /home/saminillayuq/Downloads/agentYachayBot
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/python descargar_voz.py
   ```

2. **PostgreSQL arrancado.** Verifica que responde:

   ```bash
   psql -h 127.0.0.1 -U postgres -c "select version();"
   ```

   Si no conecta, arranca el servicio: `sudo systemctl start postgresql`.

3. **Prepara la base** — crea `yachaybot`, aplica el esquema con Alembic e
   importa el histórico de la v1. Es idempotente: se puede repetir sin
   romper nada.

   ```bash
   .venv/bin/python -m scripts.preparar_base
   ```

4. **Arranca el servidor** (robot + panel + agente):

   ```bash
   .venv/bin/python server.py
   ```

   Deja esa terminal abierta. El **log** queda en `datos/servidor.log`:

   ```bash
   tail -f datos/servidor.log
   ```

5. **Abre el panel:** <http://127.0.0.1:8000/dashboard?dias=0&tema=Todos>
   (`dias=0` es "ver todo el historial"; el filtro por defecto son los
   últimos 30 días y puede mostrar 0 registros aunque la base tenga datos).

### Verificación de que todo está arriba

Con el servidor corriendo, en otra terminal:

```bash
curl http://127.0.0.1:8000/ping
```

 Debe responder `"almacen": "postgresql"`. Si responde otra cosa, el
servidor está leyendo otro sitio: revisa `YACHAYBOT_DB_URL`.

## Los demás scripts

| Script | Qué hace |
|---|---|
| `descargar_voz.py` | descarga la voz de Piper (solo si falta) |
| `probar_sin_robot.py` | prueba `/wake` y `/talk` con el micrófono de la laptop, sin ESP32 |
| `scripts/preparar_base.py` | crea la base, aplica el esquema, migra el histórico |
| `scripts/generar_datos_prueba.py` | interacciones de prueba en `yachaybot_test` |
| `scripts/probar_minimax.py` | ¿la clave de MiniMax responde? |
| `scripts/probar_sintesis.py` | solo el TTS, sin STT |
| `scripts/generar_audio_prueba.py` | sintetiza una pregunta real a 16 kHz (formato del ESP32) |

## Configuración

| Variable | Para qué | Valor por defecto |
|---|---|---|
| `YACHAYBOT_DB_URL` | base de PostgreSQL del robot y el panel | `postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot` |
| `YACHAYBOT_DB_RO_URL` | base de solo lectura del agente docente | la misma que la anterior |
| `YACHAYBOT_TOKEN` | cabecera `X-Yachay-Token` del ESP32 | vacío (sin autenticación) |
| `YACHAYBOT_AGENT_PROVIDER` | `minimax` o `groq` | el que tenga clave |
| `YACHAYBOT_STT_PROVIDER` | `minimax` o `groq` | el que tenga clave |
| `YACHAYBOT_MODELO_WHISPER` | modelo de faster-whisper para el nombre | `small` |
| `YACHAYBOT_LOG_FILE` | dónde escribe el log el servidor | `datos/servidor.log` |
| `GROQ_API_KEY` | clave de Groq | se lee de `clave.txt` |

La clave se lee sola de `clave.txt`, que admite dos formatos: la clave a
secas, o `proveedor=clave`. **No la copies a una variable de entorno**: si
copias el archivo entero y el formato es `proveedor=clave`, el servidor
manda `minimax=sk-...` como token y la API responde 401.

Si PostgreSQL corre en otra máquina o con otro puerto, define
`YACHAYBOT_DB_URL` antes de preparar la base y arrancar el servidor.

## Pruebas

Las pruebas de almacén, integración, panel y ciclo **necesitan PostgreSQL
arrancado**. La base de pruebas se crea y se limpia sola: es
`yachaybot_test`. **Ningún test escribe en `yachaybot`**.

```bash
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion test_web test_ciclo test_audio test_minimax test_conocimiento test_datos_prueba test_proveedor_agente test_conocimiento_panel test_wake_word test_quechua test_traducir_quechua test_pipeline_robot test_log_roto test_stt_local
```

Estado actual: **218 pruebas, todas en verde**.

## Estructura del proyecto

```
almacen/    Almacén de datos. Único punto de acceso a PostgreSQL.
robot/      Cerebro del robot: wake word, clasificación temática, respuestas.
voz/        STT local (faster-whisper) para reconocer el nombre del robot.
web/        Panel docente y agente docente (rutas Flask).
conocimiento/ Corpus, embeddings y búsqueda semántica (Unidad III).
alembic/    Versionado del esquema de la base.
scripts/    Utilidades: migrar, preparar la base, diagnosticar.
server.py   Composition root: solo cablea voz + panel + agente.
```

## Contrato con el robot físico

No cambia respecto a la v1. El ESP32-S habla con el servidor por HTTP:

- `/wake` devuelve `"0"`, `"1"` o `"2"`. Recibe PCM mono a **16 kHz**.
- `/talk` recibe PCM mono a **16 kHz** y devuelve PCM mono a **8 kHz**.
- Puerto `8000`. Cabecera opcional `X-Yachay-Token`.

> **El firmware no manda `X-Yachay-Token`.** Si activas `YACHAYBOT_TOKEN` en
> el servidor, el robot empieza a recibir 401 y deja de responder.

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `connection failed` al arrancar | PostgreSQL no está arrancado: `sudo systemctl start postgresql` |
| `relation "interacciones" does not exist` | No se aplicó el esquema: `.venv/bin/python -m scripts.preparar_base` |
| El robot dice "frase ignorada" | Puede ser un **500** disfrazado. Mira el log del servidor: `tail -f datos/servidor.log` |
| El robot no oye su nombre | El ASR remoto no reconoce "Yachaybot"; el STT local (`faster-whisper`) sí. Verifica que `faster-whisper` esté instalado |
| El agente responde `modelo_no_disponible` | Falta la clave del proveedor: revisa `clave.txt` con `.venv/bin/python -m scripts.configurar_clave --verificar` |
