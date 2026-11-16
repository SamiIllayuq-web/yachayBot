# Kanban — Hito II YACHAYBOT

> **Tablero de trabajo** de la fase 3 de la metodología de Matt Pocock.
> Cada issue es una rebanada vertical: cruza esquema + servicio + ruta + UI + test.
> "bloqueado por" define qué debe estar verde antes de tomar el issue.
> Se conserva versionado como evidencia del proceso de planificación.

## T0 — Congelar la v1 (AFK)
- [x] T0 · Commit inicial + tag `v1.0-sqlite` con los 32 tests verdes — `24cde9f`
- [ ] T0 · `server.py` → `server.py.old` (preserva el SHA-256 citado en el informe)

## Fase 1 — Fundaciones (paralelo tras T0)
- [x] T1 · Git + estructura de paquetes `almacen/ voz/ robot/ web/` + config — `fdb19d1`
- [x] T2 · Esquema PostgreSQL con Alembic + `almacen/` como único punto de acceso — `fdb19d1`

## Fase 2 — Rebanadas verticales (paralelo tras T2)
- [x] T3 · Rebanada "leer historial": `almacen/` expone conteos; `/api/estadisticas` y `/dashboard`
      leen de Postgres; el agente consume `almacen/` en solo lectura. Test end-to-end del esquema al panel.
      **COMPLETADA** — `1e535c1`. Las rutas del panel se registran sobre `app`, sin blueprint:
      Flask 3.1 anteponía `panel.` a los endpoints y el template (que usa `url_for('dashboard')`)
      reventaba con `BuildError`. `test_web.py` 11/11. Test de regresión `test_01b` fija los
      nombres de endpoint.
- [x] T4 · Rebanada "registrar interacción": `/talk` persiste en Postgres vía `almacen/`; el `id` queda
      expuesto en "recientes" y en el CSV. Test del ciclo escribir→leer — `db3507c`.
      `almacen/repositorio.py` expone `registrar_interaccion()`; `server.py` deja de hablar SQL y
      queda como composition root (`app = crear_panel(clave)`); `/ping` unificado en `web/panel.py`.
      `test_ciclo.py` (9 casos) cubre: persistencia, clasificación, id en recientes y CSV, cita del
      agente, y que el robot siga respondiendo si la base cae.
- [x] T5 · Rebanada "migrar 51 registros": script SQLite→Postgres idempotente + verificación de conteos — `fdb19d1`
- [x] T6 · Rebanada "fix EX05": test rojo con `restaurante`→espera `Otros`; comparación por palabra
      completa. Sin cambio de comportamiento para los demás casos — `582936d`

## Fase 3 — Cierre
- [ ] T7 · Scripts Windows actualizados (.bat) + README + `requirements.txt` (bloqueado por T4)
- [ ] T8 · Actualizar `YACHAYBOT_IA.docx`: cap. 9, 15, 16, evidencias + arquitectura v2 (bloqueado por T7)
- [x] T9a · Remoto GitHub configurado; rama `master` y tag `v1.0-sqlite` subidos
- [ ] T9b · Tag `v2.0-postgres` al cerrar el hito (bloqueado por T8)

## Fase 4 — Unidad III (semanas 9-12 del Proyecto Integrador)

> **Bloqueada: esperando decisión de Giordan.** El plan está en
> `docs/PLAN_UNIDAD_III.md`. No se escribe código antes de que se elija entre
> los planes A (material MINEDU), B (historial del robot), C (RAG en `/talk`)
> o D (reconstruir la capa web sobre los datos existentes).

- [ ] U3-S8 · Recuperar el Hito II del integrador: `cursoIA/Semana_08/` está vacía (el código sí existe)
- [ ] U3-S9 · Base de conocimiento: inventario de documentos, criterio de inclusión, limpieza
- [ ] U3-S10 · Embeddings: representación vectorial + primeras pruebas de similitud (+ línea base TF-IDF)
- [ ] U3-S11 · Búsqueda semántica: consultas de prueba, fragmentos recuperados, análisis de pertinencia
- [ ] U3-S12 · Hito III: RAG funcional, arquitectura v3, comparación sin RAG vs con RAG
- [ ] U3-REF · Arreglar `import io` ausente en `server.py` (NameError en runtime con audio real)

## Notas de secuencia

- T3 es la rebanada que da feedback end-to-end pronto: si funciona, el resto son variaciones.
- T4 y T5 son paralelizables entre sí; T6 también es independiente de T3/T4.
- T6 no depende de Postgres a propósito: es un fix puro del clasificador.

## Notas del 2026-11-16

- El **ESP32-S ya está armado y funcionando**, con su propia carpeta y sus pines.
  No se toca en el Hito II. Esta carpeta es la capa de administración de la
  información. La conexión con el robot físico se resuelve **después**.
- Restricción que se deriva: el **contrato HTTP con el ESP32 no cambia**
  (`/wake` → `"0"/"1"/"2"`, `/talk` → PCM mono 8 kHz, puerto 8000,
  `X-Yachay-Token`). El refactor interno sí puede.

## Verificaciones ya ejecutadas (no repetirlas sin motivo)

- Migración de los 51 registros: idempotente, conteos origen vs destino coinciden.
- Agregados en PostgreSQL = valores del informe: total 51, respondidas 51, incidencias 0,
  100 %, promedio 6,09 s, 41 del 18 y 10 del 20 de agosto de 2026.
- EX05: "restaurante" → Otros; "resta" → Matemática; "robot" → Tecnología.
- Suite: **94/94 verdes** (`test_robot test_almacen test_agente test_integracion test_web test_ciclo`).
- `datos/yachaybot.db` (evidencia del informe) con SHA `54fbc3d4...`, intacto tras la suite.
  Se abre en solo lectura; nunca escribir en ella.
- SHA del `server.py` que cita el informe (`f61e63c8...`) = el del **ZIP original**,
  no el del tag `v1.0-sqlite` (`4aa5a41f...`); difieren en 4 líneas.
