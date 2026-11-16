# ESTADO DEL TRABAJO — YACHAYBOT_IA / Hito II

> **Este archivo es la bitácora viva del proyecto.** Si una sesión termina o
> se acaban los tokens, la siguiente sesión empieza por leer este archivo.
> Se actualiza al cerrar cada rebanada.

**Proyecto:** YACHAYBOT — agente de apoyo docente integrado al robot educativo
**Ruta:** `/home/saminillayuq/Downloads/8voCICLO/IA/bot/PROYECTO_YACHAYBOT/yachaybot_ia`
**Curso:** Inteligencia Artificial — UNH, VIII ciclo, Sección B, 2026-II
**Metodología:** Matt Pocock (grill → PRD → Kanban → AFK → QA). Ver `matt/matt.txt`
**Última actualización:** 2026-11-16 (sesión T3 + T4, luego sesión de
planificación de Unidad III)

> **Para retomar el trabajo:** leer este archivo completo, luego
> `git log --oneline` y `git status`. Todo el avance está commiteado.
>
> `AGENTS.md` (en la raíz) le dice al agente que lea esta bitácora al iniciar
> sesión. Por eso basta con escribir **"continuar yachaybot"** en un chat nuevo:
> el contexto está aquí, no en la conversación anterior.

---

## 1. Estado en una frase

La v1 está congelada en git; PostgreSQL es el almacén único con Alembic y los 51
registros ya migrados; el clasificador EX05 está corregido con tests; **T3
(panel + agente sobre PG), T4 (`/talk` escribiendo en PG) y T7 (entrega en
Windows) están cerrados**; el bug `import io` de `server.py` está arreglado con
tests. Falta T8 (reescribir el informe) para poder cerrar el hito.

---

## 1b. Contexto del robot físico (decidido por Giordan, 2026-11-16)

- El **ESP32-S ya está armado y funcionando**, con su propia carpeta, sus
  pines y su propia lógica. **No se toca nada de ahí** en el Hito II.
- Esta carpeta (`yachaybot_ia`) es **la capa de administración de la
  información**: qué se registra, cómo se consulta y qué uso docente se le
  da (panel + agente + PostgreSQL).
- **La conexión con el robot físico se resuelve después**, cuando esta parte
  funcione. No antes.
- Consecuencia práctica: el **contrato HTTP con el ESP32 no puede cambiar**
  en el Hito II. `/wake` devuelve `"0"/"1"/"2"`, `/talk` devuelve PCM mono a
  8 kHz, el ESP32 reenvía el mismo PCM, puerto 8000, cabecera opcional
  `X-Yachay-Token`. El refactor interno es libre; el borde con el robot es fijo.

---

## 2. Progreso del Kanban

| Issue | Estado | Commit | Qué entregó |
|-------|--------|--------|-------------|
| T0 Congelar v1 | ✅ | `24cde9f` | Commit inicial + tag `v1.0-sqlite` |
| T1/T2 Estructura + esquema PG | ✅ | `fdb19d1` | Paquetes `almacen/ voz/ robot/ web/`, Alembic, migración de datos |
| T6 Fix EX05 | ✅ | `100428d` | `robot/cerebro.py`, comparación por palabra completa |
| T3 Panel + agente sobre PG | ✅ | `1e535c1` | Rutas del panel sobre `app` (sin blueprint); 11/11 en `test_web.py` |
| T4 `/talk` escribe en PG | ✅ | `db3507c` | `registrar_interaccion()` en el almacén; `server.py` = composition root; `test_ciclo.py` (9 casos) |
| T7 Scripts Windows + README + requirements | ✅ | `9c411df` | `scripts/preparar_base.py`, `1b_PREPARAR_BASE.bat`, `.bat` en CRLF/ASCII, `requirements.txt` v2, `README.md` |
| T8 Actualizar `YACHAYBOT_IA.docx` | ⬜ | — | Cap. 9, 15, 16 + evidencias + arquitectura v2 |
| T9 Remoto GitHub + tag `v2.0-postgres` | 🟡 | `c9096c0` | Remoto configurado, rama `main` + tag `v1.0-sqlite` subidos. Falta el tag `v2.0-postgres` |
| T5 Migrar 51 registros | ✅ (hecho en T2) | `fdb19d1` | `scripts/migrar_sqlite_a_postgres.py` |

---

## 3. Estado técnico actual (sin bloqueos)

**No hay bloqueo.** T3 y T4 están cerrados y commiteados.

Lo que se resolvió en la sesión del 2026-11-16:

| Qué | Por qué rompía | Cómo se corrigió |
|-----|----------------|-------------------|
| `BuildError: Could not build url for endpoint 'dashboard'` | El `Blueprint("panel", ...)` de Flask 3.1 antepone `panel.` a los endpoints; el template usa `url_for('dashboard')` | Rutas registradas sobre `app` con `@app.get`, como la v1. `test_01b` fija los nombres de endpoint |
| `/talk` no llegaba al panel | `server.py` escribía en SQLite con su propio SQL mientras el panel leía de PostgreSQL | `almacen/repositorio.py` expone `registrar_interaccion()`; `server.py` dejó de hablar SQL |
| Dos rutas `/ping` en dos módulos | El servidor y el panel definían la suya | `/ping` vive en `web/panel.py`; el servidor aporta datos con `app.config["PING_EXTRA"]` |
| `NameError: IDIAMA_STT` al importar `server.py` | bytecode antiguo en `__pycache__` | `find . -name __pycache__ -not -path './.venv/*' -exec rm -rf {} +` y volver a importar |

**Lección operativa:** si un `NameError` no cuadra con el código en disco,
mira el `__pycache__` antes que el archivo. Borra los `.pyc` del proyecto
(nunca los de `.venv/`).

**Lección de datos:** `datos/yachaybot.db` es **evidencia del informe** (su
SHA-256 está citado). Ninguna prueba debe abrirla en escritura: el script de
migración ya usa `file:...?mode=ro`, y `test_integracion.py` la abre en solo
lectura. Durante el desarrollo se escribieron 12 filas de prueba ahí; se
restauró desde `cursoIA/Semana_04/yachaybot_ia.zip` y el SHA volvió a ser
`54fbc3d4...`. **Verificar el SHA antes de commitear.**

---

## 4. Decisiones tomadas (no re-litigar)

| # | Decisión | Motivo |
|---|----------|--------|
| 1 | Destino: base sólida para el Hito II | Bugs + módulos + git + Postgres |
| 2 | PostgreSQL es el almacén **único** | SQLite queda solo como histórico/respaldo |
| 3 | SQLAlchemy 2.0 Core + Alembic | SQL explícito y visible en la defensa |
| 4 | 4 paquetes: `almacen/ voz/ robot/ web/` | Deep modules (Ousterhout) |
| 5 | El agente **no cambia de comportamiento** | Protege las 27 pruebas y la evidencia del informe |
| 6 | Se corrige EX05 con TDD | Desbloquea la regresión 15/15 |
| 7 | Git local ahora, remoto GitHub al final | `gh` no está instalado |
| 8 | `server.py` original → `server.py.old` | El informe cita su SHA-256 |
| 9 | Despliegue: Linux (dev) + Windows (entrega) | Docker sin acceso al socket |

**Fuera de alcance (decisiones negativas):** RAG · algoritmos genéticos ·
diagnóstico de aprendizaje por estudiante · campo de sesión · corrección del
74,5 % que cae en "Otros" · envío de actividades al robot · inferencia real
(no hay Ollama instalado) · Docker.

---

## 5. Reglas de la iteración

- **Vertical slices**: cada rebanada cruza esquema + servicio + ruta + UI + test.
- **TDD**: test rojo primero, luego implementación, luego refactor.
- **1 commit atómico** por rebanada; nunca `git add -A` con trabajo mezclado.
- El agente NO cambia de contratos: misma herramienta, mismos códigos de error.
- Verificar con output real, nunca con "debería funcionar".

---

## 6. Entorno verificado en esta máquina

```
Python 3.14.9 · .venv/ con: flask 3.1.3, requests 2.34.2, numpy 2.5.5,
pytest 9.2.0, sqlalchemy 2.1.8, alembic 1.20.1, psycopg 3.3.9 (v3, no psycopg2)
PostgreSQL 18.6 en 127.0.0.1:5432 · rol `postgres` (superusuario)
Bases: yachaybot (producción), yachaybot_test (pruebas)
NO hay: Ollama instalado · gh CLI · acceso al socket de Docker
```

**Comandos que funcionan aquí:**

```bash
cd /home/saminillayuq/Downloads/8voCICLO/IA/bot/PROYECTO_YACHAYBOT/yachaybot_ia
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion test_web
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.migrar_sqlite_a_postgres
```

---

## 7. Estado de las pruebas

```bash
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion test_web test_ciclo
```

| Suite | Casos | Estado |
|-------|-------|--------|
| `test_almacen.py` | 20 | ✅ verdes |
| `test_robot.py` | 22 | ✅ verdes |
| `test_agente.py` (v1, agente sobre SQLite) | 27 | ✅ verdes |
| `test_integracion.py` (ahora migra a PG de verdad) | 5 | ✅ verdes |
| `test_web.py` | 11 | ✅ verdes |
| `test_ciclo.py` (nuevo, T4) | 9 | ✅ verdes |
| `test_audio.py` (nuevo, fix `import io`) | 2 | ✅ verdes |
| **Total** | **96** | **96 verdes** |

---

## 8. Verificaciones ya hechas (no repetirlas sin motivo)

- **Migración**: 51 registros movidos de SQLite a PostgreSQL. Idempotente
  (la segunda ejecución omite). Verifica conteos origen vs destino.
- **Agregados en PG coinciden con el informe**: total 51, respondidas 51,
  incidencias 0, 100 %, promedio 6,09 s, 41 del 18 y 10 del 20 de agosto.
  Distribución: Otros 38 · Matemática 5 · Conversación 3 · Lenguas y quechua 3 ·
  Comunicación 1 · Tecnología 1.
- **EX05 corregido**: "restaurante" → Otros (antes Matemática); "resta" →
  Matemática; "robot" → Tecnología.
- **Trazabilidad**: `recientes` y `exportar.csv` ahora incluyen el `id`, que es
  lo que el agente cita como `[ID n]`. En la v1 ese campo faltaba.

---

## 9. Valores del informe .docx que deben seguir cuadrando

El informe cita estos números como evidencia. Si cambian, hay que actualizar el
capítulo 11 y el 16:

- 51 interacciones, 18–20 de agosto de 2026
- 14/15 casos de regresión aprobados, 1 fallido (EX05) → **con el fix pasa a 15/15**
- 27 pruebas del agente + 5 de integración (modelo simulado)
- Promedio 6,09 s · 100 % de registros con respuesta · 0 incidencias
- SHA-256 de `server.py` v1: `f61e63c8720328920c2eba899e10a9960a9e18d9eb01ad2bd370bcd8015f973d`
- SHA-256 de la base v1: `54fbc3d464a353402ef78bcb40542ede9963690cf3033284fcfeaab630e9c03e`

---

## 9b. Unidad III (semana 10) — sesión de planificación del 2026-11-16

> **Decisión PENDIENTE de Giordan.** No se ha escrito código de la Unidad III.
> Esta sección existe para que la próxima sesión no vuelva a Investigar lo
> mismo. El detalle largo está en `docs/PLAN_UNIDAD_III.md`.

### Diagnóstico: 3 semanas de atraso

El integrador exige por semana: 8 → Hito II, 9 → base de conocimiento,
10 → embeddings, 11 → búsqueda semántica, 12 → Hito III (RAG), 13–15 →
algoritmo genético, 16 → Hito IV.

**`cursoIA/Semana_08/` está VACÍA**: el Hito II del integrador nunca se
entregó, aunque el código sí existe (94 pruebas verdes). Es el hueco más
urgente y el más barato de cerrar.

### Dónde encaja el RAG sin rediseñar

El agente docente ya tiene la herramienta `resumir_historial`, pero **filtra
por tema y fecha; no busca por significado**. El hueco exacto de la Unidad
III es ese interior: pasarlo de "filtrar" a "recuperar por similitud" +
una segunda herramienta `buscar_documentos` + corpus propio del dominio.

### Restricciones del entorno (verificadas, no reintentar)

| Recurso | Estado |
|---|---|
| `pgvector` en PostgreSQL 18.6 | ❌ NO disponible (sin sudo, sin paquete apt) |
| Búsqueda vectorial | → NumPy en Python (defendible: corpus pequeño, exhaustiva, sin dependencia extra) |
| `fastembed` 0.9.1 | ✅ instalable en Py3.14 (exige `onnxruntime>=1.24.2`) |
| `scikit-learn` 1.9.1 | ✅ tiene cp314 → línea base TF-IDF que pide la guía S10 |
| `torch` / `sentence-transformers` | ⚠️ torch 2.15 tiene cp314 pero ~2.5 GB; `transformers` más frágil |
| Groq | ✅ **SÍ tiene embeddings** (`nomic-embed-text-v1.5`) → misma clave |
| Ollama | ❌ no instalado (instalador OK; RTX 3050 4 GB puede correr `nomic-embed-text`/`bge-m3`) |
| Red → HuggingFace | ✅ 200 |

### Tres planes propuestos (elegir uno)

- **A — Material MINEDU + RAG docente** (recomendado): corpus curricular
  real; cumple "información propia del dominio" del §10 del integrador;
  reutiliza el agente ya construido.
- **B — RAG sobre el historial del robot** (el más rápido): 51 interacciones
  como corpus; cero fricción, pero corpus pequeño y argumento más débil
  frente al requisito de dominio propio.
- **C — El robot pregunta al curriculum** (el más ambicioso): el pipeline
  `/talk` recupera del corpus antes de responder; toca `server.py` y pisa
  el Hito II.

### Bug real detectado — ARREGLADO (2026-11-16, commit `9f7f478`)

**`server.py:179` y `server.py:382` usaban `io.BytesIO()` pero `server.py` NO
tenía `import io`.** La v1 sí lo tenía (`git show v1.0-sqlite:server.py`
línea 16). Era un **NameError en runtime** con audio real en `/talk`. Los
tests no lo detectaban porque mockeaban `transcribir` y `sintetizar`.

**Arreglado con test rojo primero.** Se agregó `test_audio.py` (2 casos) que
ejercita la ruta real de audio sin ningún doble de prueba: ambos tests
fallaban con `NameError` (no con error de aserción) en las líneas exactas
del bug. `pyflakes` confirma que `io` era el **único** nombre indefinido en
todo el proyecto. Verificado: 96/96 verdes.

**Lección:** al reescribir un módulo como composition root, comparar la
lista de imports del monolito con la del módulo nuevo. `pyflakes` es la
herramienta barata para eso: `python -m pyflakes server.py`.

### Bug encontrado en T7 — ARREGLADO (commit `9c411df`)

**`alembic/env.py` siempre sobrescribe la URL con `url_datos()`.** Pasar la
URL destino solo por la configuración de Alembic aplicaba el esquema en la
**base equivocada** y el script reportaba OK en falso. Ahora la base destino
se fija por variable de entorno (`YACHAYBOT_DB_URL`) y `preparar_base.py`
**verifica que la tabla `interacciones` exista** antes de dar el visto bueno.

### Preguntas abiertas para Giordan (pendientes de respuesta)

1. ¿Material curricular del MINEDU propio o hay que buscarlo en fuentes
   públicas? (decide Plan A vs B)
2. ¿Se instala Ollama para embeddings 100 % locales?
3. ¿Se recupera la Semana 8 (Hito II)?
4. ¿El corpus es material oficial o propio de Tayacaja / YRACJA?

### Refactor pendiente (priorizado)

| Qué | Prioridad |
|---|---|
| `import io` ausente en `server.py` | P0 — bug de runtime |
| `agente_docente.py` (v1 SQLite) vs `web/agente.py` (v2 PG) | P1 — decidir si la v1 se queda como test congelado |
| `voz/` vacío; la voz sigue en `server.py` (657 líneas) | P2 — mover en T7/T8 |
| `server.py` → `server.py.old` (SHA `f61e63c8...` del ZIP) | P2 — al reescribir el informe en T8 |
| `requirements.txt` sin sqlalchemy/alembic/psycopg | P2 — parte de T7 |

---

## 10. Próximos pasos, en orden

1. **T8 — reescribir `YACHAYBOT_IA.docx`**: cap. 9 (arquitectura v2), 15, 16,
   evidencias y los números nuevos (**96 pruebas**, no 94). Hay skill
   `word-desde-markdown`. **Atención al SHA:** el informe cita
   `f61e63c8...`, que es el `server.py` **del ZIP original**
   (`cursoIA/Semana_04/yachaybot_ia.zip`), no el del tag `v1.0-sqlite`
   (`4aa5a41f...`); difieren en 4 líneas (el ZIP no importa
   `agente_docente`). Decidir y dejar constancia de cuál se cita.
2. **T9 — tag `v2.0-postgres`**: `gh` no está instalado; se puede usar
   `git tag` + `git push` si el remoto sigue accesible.
3. **Decisión de Unidad III** (semanas 9-12 del integrador): corpus (A MINEDU
   / B historial / C `/talk` / D reescribir la capa web), Ollama sí/no, y
   si se recupera la Semana 8 (`cursoIA/Semana_08/` está vacía).
4. **Conexión con el robot físico** (fuera del Hito II, por decisión de
   Giordan): primero debe funcionar todo lo de arriba.

### Pendientes menores, sin urgencia

| Qué | Por qué | Prioridad |
|---|---|---|
| `server.py` → `server.py.old` | Decisión de T0 tomada, no ejecutada; el SHA `f61e63c8...` es del ZIP | P2 (T8) |
| `agente_docente.py` (v1, SQLite) vs `web/agente.py` (v2, PG) | Dos implementaciones del agente; la v1 solo alimenta `test_agente.py` | P2 (T8) |
| `voz/` vacío | La lógica de voz sigue en `server.py` (658 líneas) | P2 (T8) |
| Base `yachaybot_demo_t7` en PostgreSQL | Residuo de la verificación de T7; se puede borrar con `DROP DATABASE` | P3 (limpieza) |

---

## 10b. Comandos verificados en esta sesión

```bash
cd /home/saminillayuq/Downloads/8voCICLO/IA/bot/PROYECTO_YACHAYBOT/yachaybot_ia
.venv/bin/python -m unittest test_robot test_almacen test_agente test_integracion test_web test_ciclo
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.migrar_sqlite_a_postgres
psql -h 127.0.0.1 -U postgres -d yachaybot -c "select count(*) from interacciones;"
sha256sum datos/yachaybot.db   # debe ser 54fbc3d4... (evidencia del informe)
```

---

## 11. Archivos clave

| Ruta | Qué es |
|------|--------|
| `almacen/` | Frontera de datos: `config.py`, `esquema.py`, `repositorio.py` (incluye `registrar_interaccion()`), `sesiones.py` |
| `robot/cerebro.py` | Wake word, clasificación temática, idioma, respuestas locales |
| `voz/` | Pendiente de poblar (STT/TTS siguen en `server.py`) |
| `web/panel.py` | Panel docente: dashboard, API, CSV, `/ping`; crea la app Flask |
| `web/agente.py` | Agente docente migrado a PostgreSQL (funciona) |
| `server.py` | **Composition root**: cablea voz + panel + agente. No habla SQL |
| `scripts/migrar_sqlite_a_postgres.py` | Migración idempotente con verificación |
| `alembic/` + `alembic.ini` | Versionado del esquema |
| `test_ciclo.py` | Ciclo escribir→leer: `/talk` → PG → panel → agente (T4) |
| `datos/yachaybot.db` | **Evidencia del informe.** Solo lectura. SHA `54fbc3d4...` |
| `.hermes/plans/` | PRD + Kanban (transitorios, se borran al cerrar el hito) |
| `matt/matt.txt` | Transcripción del taller de Matt Pocock |
