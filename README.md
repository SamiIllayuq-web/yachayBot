# YACHAYBOT — instalación y uso (Windows)

Robot educativo con agente de apoyo docente. El ESP32 manda audio al
servidor Flask por HTTP; el servidor transcribe, responde y sintetiza con
Piper; PostgreSQL guarda el historial; el panel web muestra la analitica y
el agente docente consulta ese historial.

Esta es la **versión 2**: el almacén único es PostgreSQL. La base SQLite de
la v1 queda como histórico y respaldo (el sistema ya no escribe en ella).

> **¿Primera vez con el sistema?** Lee **[`MANUAL_SISTEMA.md`](MANUAL_SISTEMA.md)**:
> qué es, qué hace cada carpeta y cómo se levanta el robot y el dashboard.
> Este README es la guía de instalación paso a paso para Windows.

> **Rama de trabajo:** `principal`. `main` conserva el Hito II congelado
> (el informe cita su SHA-256).

## Requisitos

| Componente | Versión | Nota |
|---|---|---|
| Python | 3.10 o superior | 3.14 verificado |
| PostgreSQL | 16 o superior | 18.6 verificado en desarrollo |
| Piper TTS | vía `piper-tts` | la voz se descarga sola |
| Microfono | el de la laptop | para `3_PROBAR.bat` |

## Puesta en marcha (5 pasos)

1. **`1_INSTALAR.bat`** — instala las dependencias de `requirements.txt` y
   descarga la voz.
2. **Instala PostgreSQL** en Windows (el instalador oficial) y **deja el
   servicio arrancado**. Verifica en *servicios de Windows* que
   `PostgreSQL 18` está en ejecución.
3. **`1b_PREPARAR_BASE.bat`** — crea la base `yachaybot`, aplica el esquema
   con Alembic e importa el histórico de la v1. Es idempotente: se puede
   repetir sin romper nada.
4. **`2_ARRANCAR.bat`** — arranca el servidor (robot + panel + agente).
5. **`4_ABRIR_DASHBOARD.bat`** — abre el panel en el navegador.

### Verificación de que todo está arriba

Con el servidor corriendo, en otra ventana:

```
curl http://127.0.0.1:8000/ping
```

Debe responder `"almacen": "postgresql"`. Si responde otra cosa, el
servidor está leyendo otro sitio: revisa `YACHAYBOT_DB_URL`.

## Los demás scripts

| Script | Qué hace |
|---|---|
| `1_INSTALAR.bat` | dependencias + voz |
| `1b_PREPARAR_BASE.bat` | crea la base, aplica el esquema, migra el histórico |
| `2_ARRANCAR.bat` | arranca el servidor completo |
| `3_PROBAR.bat` | prueba de voz con el micrófono, sin ESP32 |
| `4_ABRIR_DASHBOARD.bat` | abre el panel en el navegador |
| `5_ABRIR_FIREWALL.bat` | abre el puerto TCP 8000 en el firewall |
| `6_ARRANCAR_AGENTE.bat` | arranca el servidor eligiendo proveedor (Ollama o Groq) |
| `7_PROBAR_AGENTE.bat` | corre la suite completa de pruebas |

## Configuración

| Variable | Para qué | Valor por defecto |
|---|---|---|
| `YACHAYBOT_DB_URL` | base de PostgreSQL del robot y el panel | `postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot` |
| `YACHAYBOT_DB_RO_URL` | base de solo lectura del agente docente | la misma que la anterior |
| `YACHAYBOT_TOKEN` | cabecera `X-Yachay-Token` del ESP32 | vacío (sin autenticación) |
| `YACHAYBOT_AGENT_PROVIDER` | `ollama` o `groq` | `ollama` |
| `YACHAYBOT_AGENT_MODEL` | modelo del agente docente | `qwen3:4b` |
| `GROQ_API_KEY` | clave de Groq | se lee de `clave.txt` |

Si PostgreSQL corre en otra máquina o con otro puerto, define
`YACHAYBOT_DB_URL` antes de abrir `1b_PREPARAR_BASE.bat` y `2_ARRANCAR.bat`.

## Pruebas

Las pruebas de almacén, integración, panel y ciclo **necesitan PostgreSQL
arrancado**. La base de pruebas se crea y se limpia sola: es
`yachaybot_test`.

```
python -m unittest test_robot test_almacen test_agente test_integracion test_web test_ciclo test_audio
```

Estado actual: **96 pruebas, todas en verde**.

## Estructura del proyecto

```
almacen/    Almacén de datos. Único punto de acceso a PostgreSQL.
robot/      Cerebro del robot: wake word, clasificación temática, respuestas.
web/        Panel docente y agente docente (rutas Flask).
voz/        Reservado para la capa de voz (hoy la voz vive en server.py).
alembic/    Versionado del esquema de la base.
scripts/    Utilidades: migrar, preparar la base, escribir los .bat.
server.py   Composition root: solo cablea voz + panel + agente.
```

## Contrato con el robot físico

No cambia respecto a la v1. El ESP32-S habla con el servidor por HTTP:

- `/wake` devuelve `"0"`, `"1"` o `"2"`.
- `/talk` recibe PCM mono a 8 kHz y devuelve PCM mono a 8 kHz.
- Puerto `8000`. Cabecera opcional `X-Yachay-Token`.

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `connection failed` al arrancar | PostgreSQL no está arrancado. Ábrelo en servicios de Windows. |
| `relation "interacciones" does not exist` | No se aplicó el esquema. Abre `1b_PREPARAR_BASE.bat`. |
| `3_PROBAR.bat` no abre el micrófono | Dispositivo o permisos de Windows, no es el código. |
| El agente responde `modelo_no_disponible` | Ollama sin servicio o sin modelo, o falta `GROQ_API_KEY`. |
