# AGENTS.md — YACHAYBOT

Instrucciones para el agente que trabaja en este repositorio. Se cargan al
iniciar sesión en esta carpeta.

## Regla principal: lee el estado antes de actuar

**Al empezar cualquier sesión en este repositorio, lee `ESTADO.md` completo
antes de tocar nada.** Ese archivo contiene: el estado real con su evidencia,
las decisiones ya tomadas, el estado de cada suite de pruebas, los comandos
que funcionan en esta máquina y los próximos pasos en orden.

Si el usuario dice "continuar yachaybot", "seguimos" o cualquier frase de
reanudación, el contexto está en `ESTADO.md`: léelo y retoma desde ahí. No
pidas que repita el estado.

Después de leerlo, ejecuta `git log --oneline` y `git status` para confirmar
en qué commit y con qué cambios sin commitear está el árbol.

## Fuentes de verdad (en este orden)

| Archivo | Para qué sirve |
|--------|----------------|
| `matt.txt` | **La metodología de trabajo.** Fuente de verdad del CÓMO. Transcripción del taller de Matt Pocock. |
| `ESTADO.md` | **Bitácora viva.** Estado real, bloqueos, decisiones, próximos pasos. Actualizarla al cerrar cada rebanada. |
| `docs/PLAN_LOCAL_OLLAMA.md` | **Plan de la fase actual:** 100 % local (Ollama + Whisper local + base limpia). Se lee después de `ESTADO.md`. |
| `AGENTS.md` | Este archivo: reglas no negociables y estructura. |
| `MANUAL_SISTEMA.md` | Qué es el sistema, qué hace cada carpeta, cómo se levanta el robot y el dashboard. |
| `docs/PLAN_RAG_QUECHUA.md` | ⚠️ **BORRADO** (commit `2ba8a32`). Las referencias en `ESTADO.md` y `MANUAL_SISTEMA.md` a este archivo son **colgantes**: el plan vivo es ahora `docs/PLAN_LOCAL_OLLAMA.md`. No lo reconstruyas. |
| `README_AGENTE.md` | Instrucciones de uso del agente docente y sus límites. |

> **El informe `.docx` ya no existe.** Se borró por decisión de Giordan
> (2026-11-30): dejaba de ser útil y desviaba el trabajo hacia el documento en
> vez de hacia el sistema. **No lo reconstruyas, no lo cites, no lo actualices.**
> Si una tarea parecía exigirlo, la tarea está mal planteada: pregúntalo.

## Metodología de trabajo

La metodología es la de Matt Pocock, resumida en `matt.txt`:

1. **Grilling** (HITL, siempre humano): preguntar una cosa a la vez, cada
   pregunta con una respuesta recomendada, para alcanzar un diseño compartido.
2. **PRD** (HITL): documento de destino, no de camino. Incluye el
   **fuera de alcance**, que es lo que le da límite a "terminado".
3. **Kanban** (HITL): romper el PRD en issues independientes con bloqueos
   explícitos. Es un **DAG**, no una lista secuencial: los issues sin
   dependencias se pueden tomar en paralelo.
4. **Implementación** (AFK): rebanadas **verticales**, nunca horizontales.
   TDD obligatorio: test rojo → implementación → refactor. Módulos profundos
   (Ousterhout): interfaz pequeña, lógica densa detrás.
5. **QA** (HITL): el humano impone el criterio. La QA genera issues nuevos
   de vuelta al tablero.

### Reglas no negociables

- **Vertical slices.** Cada rebanada cruza esquema + servicio + ruta + UI + su
  test. Nada de "toda la base de datos, luego toda la API, luego todo el front".
- **TDD.** El test rojo primero. Si la suite no está verde, no se avanza.
- **1 commit atómico por rebanada.** El mensaje describe qué se rompe, por qué
  (mecanismo), cómo se corrige y cómo se verifica.
- **Nunca `git add -A`** cuando hay trabajo de más de un incremento mezclado:
  usa `git add <rutas explícitas>`.
- **Verificar con output real**, nunca con "debería funcionar". Un build que
  "debería pasar" no es un build que pasa.
- **El agente docente no cambia de comportamiento** sin que se decida
  explícitamente: misma herramienta, mismos códigos de error, mismos campos.
- **Ahorra tokens.** No investigates lo que ya está escrito en `ESTADO.md` o
  en la skill del proyecto. No re-descubras el entorno. Un plan primero, la
  implementación después, y solo lo suficiente para que **funcione**.
- **No inventes alcance.** Si el sistema ya funciona, el pedido "mejorarlo" no
  es un permiso para reconstruirlo.

## Estructura del proyecto

```
almacen/    Frontera de datos. Único punto de acceso a PostgreSQL.
            config.py (URLs) · esquema.py (ORM+Core) · repositorio.py
            (operaciones con significado) · sesiones.py (sesión por petición)
robot/      Cerebro del robot. cerebro.py: wake word, clasificación temática,
            idioma, respuestas locales. NO toca la base de datos.
voz/        Audio del robot (STT/TTS). Pendiente de poblar: la lógica de
            voz sigue en server.py.
web/        Rutas Flask. panel.py (dashboard, API, CSV) · agente.py
            (agente docente con herramientas de solo lectura).
conocimiento/ Base de conocimiento: corpus, embeddings, búsqueda.
scripts/    Utilidades: preparar_base.py, generar_datos_prueba.py.
alembic/    Versionado del esquema de la base.
evidencias/ Resultados de pruebas que respaldan el trabajo.
docs/       PRD, Kanban y plan de la fase actual.
```

`server.py` es el **composition root**: solo cablea. Si crece, es una señal de
que falta un módulo.

## Entorno

```bash
cd /home/saminillayuq/Downloads/agentYachayBot
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion test_web test_ciclo test_audio test_minimax test_conocimiento test_datos_prueba test_proveedor_agente test_conocimiento_panel test_wake_word test_quechua test_traducir_quechua test_pipeline_robot test_escala_stt test_stt_local test_log_roto test_robot_quechua test_base_limpia
.venv/bin/python -m scripts.preparar_base
```

PostgreSQL 18.6 en `127.0.0.1:5432`, rol `postgres`. Bases: `yachaybot`
(producción, 25 filas de prueba) y `yachaybot_test` (pruebas). El driver es
**psycopg v3**, no psycopg2.

**No hay** `gh` CLI ni acceso al socket de Docker. No prometas validaciones
que requieran esas herramientas.

**El proveedor por defecto es MiniMax** (texto y STT). Groq se usa solo si hay
clave de Groq. **Ollama SÍ está instalado** (en `~/opt/ollama`, sin sudo, con
`qwen2.5:3b`): es la ruta del plan de 100 % local, pero MiniMax sigue siendo
el default porque el 3b degenera en repetición en quechua.

## Git

- Rama de trabajo: **`principal`**. Remoto: `origin` →
  `https://github.com/SamiIllayuq-web/yachayBot.git`.
- `main` (commit `db002e7`) es el **Hito II** y queda **intacto**. `principal`
  tiene a `main` como ancestro.
- El **firmware tiene su propio repositorio git** en
  `CONF_ESP32_ROBOT/` (rama propia, 8 commits). Sus commits no se
  mezclan con los del servidor.
- `MANUAL_SISTEMA.md` = **manual del sistema**: qué es, qué hace cada
  carpeta y cómo se levanta el robot y el dashboard. Es la lectura de
  entrada para quien no conoce el proyecto.
- `clave.txt`, `datos/` y `voces/` nunca se versionan: están en `.gitignore`.
- `matt.txt` **sí se versiona**: es la fuente de verdad de la metodología.

## Cuidado con la base de producción

`yachaybot` se **borró y se recreó** en R2 (2026-11-30): tiene 25 filas de
prueba (20 en quechua + 5 en español), no datos reales de la v1. **Ningún
test escribe en ella.** Todo test que escriba apunta a `yachaybot_test` por
variable de entorno.

**Una sola carpeta de datos:** `datos/`. No hay `bd/` ni copia en SQLite:
el historial vive en PostgreSQL y los respaldos se hacen con `pg_dump`.
