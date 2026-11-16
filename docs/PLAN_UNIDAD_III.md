# Plan — Unidad III (semanas 9 a 12) de YACHAYBOT

> **Estado: PLAN PROPUESTO, NO DECIDIDO.** Giordan debe elegir un plan.
> Documento de planificación de la Unidad III, escrito el 2026-11-16 antes de
> entrar a la semana 10. No hay código de la Unidad III todavía.

## Contexto

El curso *Inteligencia Artificial* (UNH, 2026-II) tiene un **Proyecto
Integrador** que evoluciona por unidades sobre el mismo problema:

| Unidad | Qué incorpora | Hito |
|---|---|---|
| I | Definir el problema, primer prototipo | Semana 4 |
| II | Agente inteligente (PEAS, LLM) | Semana 8 |
| **III** | **Embeddings, búsqueda semántica, RAG** | **Semana 12** |
| IV | Optimización con algoritmos genéticos | Semana 16 |

Fuente: `Proyecto_Integrador_IA (1).pdf` (ruta del curso) y
`co.lab/IA_Semana10_CFQR.pdf` (guía de la semana 10).

## Diagnóstico: dónde estamos

### Lo entregado

`cursoIA/Semana_01..07/` tienen su documento. `Semana_08/` **está vacía**:
el Hito II del integrador nunca se entregó, aunque el código sí existe
(94 pruebas verdes). Es el hueco más urgente y el más barato de cerrar.

### Calendario vs. realidad

| Semana | Entregable del integrador | Estado |
|---|---|---|
| 8 | Hito II: agente funcional, arquitectura v2 | ❌ no entregado (el código sí está) |
| 9 | Base de conocimiento: documentos, criterio, limpieza | ⬜ no existe |
| 10 | Embeddings: representación vectorial + primeras similitudes | ⬜ no existe |
| 11 | Búsqueda semántica: consultas, recuperados, pertinencia | ⬜ no existe |
| 12 | Hito III: RAG funcional, arquitectura v3, **sin RAG vs con RAG** | ⬜ no existe |
| 13–15 | Algoritmo genético | ⬜ no existe |
| 16 | Hito IV + sustentación | ⬜ no existe |

**Tres semanas de atraso.** S9–S12 caben en unas dos semanas de trabajo si
se ejecutan en paralelo, pero S8 es un hueco que el docente puede pedir.

## Dónde encaja el RAG en lo que ya existe

El sistema ya tiene la mitad de la Unidad III montada:

- **Robot → PostgreSQL**: 51 interacciones con `pregunta`, `tema`, `idioma`,
  `respuesta` y tiempos técnicos. Es un almacén real, con su esquema en
  Alembic.
- **Agente docente con una herramienta**: `resumir_historial` (sin parámetros
  libres; los filtros vienen del formulario). Códigos de error estables,
  máximo 4 rondas, citas `[ID n]` verificadas.
- **El hueco exacto**: la herramienta **filtra por tema y fecha; no busca por
  significado**. Si el docente pregunta *"¿qué les cuesta más a los niños?"*,
  la herramienta trae lo que hay, no lo que se parece a la pregunta.

**El RAG entra sin rediseñar nada**: se cambia el interior de
`resumir_historial` de "filtrar por tema" a "recuperar por similitud", se le
añade una segunda herramienta (`buscar_documentos`) y se le da un corpus
propio del dominio.

El contrato HTTP con el ESP32 no se toca: `/wake` → `"0"/"1"/"2"`, `/talk` →
PCM mono a 8 kHz, puerto 8000, cabecera opcional `X-Yachay-Token`.

## Restricciones del entorno (verificadas el 2026-11-16)

| Recurso | Estado | Consecuencia |
|---|---|---|
| `pgvector` en PostgreSQL 18.6 | ❌ no disponible (sin sudo, sin paquete apt) | La búsqueda vectorial va en NumPy |
| `fastembed` 0.9.1 | ✅ instalable en Py3.14 (exige `onnxruntime>=1.24.2`) | Embeddings neuronales sin torch |
| `scikit-learn` 1.9.1 | ✅ tiene cp314 | Línea base TF-IDF que pide la guía S10 |
| `torch` 2.15 / `sentence-transformers` | ⚠️ torch sí tiene cp314 (~2.5 GB), transformers más frágil | Solo si fastembed no basta |
| Groq | ✅ **sí tiene endpoint de embeddings** (`nomic-embed-text-v1.5`) | Misma clave para texto y vectores |
| Ollama | ❌ no instalado (instalador descargable; RTX 3050 4 GB) | embeddings 100 % locales si se instala |
| Red → HuggingFace | ✅ 200 | Modelos descargables |
| Disco libre | 161 GB | Sin restricción |
| `datos/yachaybot.db` | ⚠️ **evidencia del informe** (SHA `54fbc3d4...`) | Nunca abrir en escritura |

**Sobre la búsqueda vectorial sin pgvector**: para un corpus de 100–500
fragmentos, la búsqueda exhaustiva con NumPy es *más rápida* que un índice
aproximado y es defendible en la defensa ("corpus pequeño, búsqueda
exhaustiva, sin dependencia extra"). Los embeddings se guardan como
`float8[]` en PostgreSQL o en un `.npy`.

## Los tres planes

### Plan A — Material MINEDU + RAG docente *(recomendado)*

**Qué:** el corpus es material curricular real (fichas de lectura, guías de
matemática por grado). El agente docente deja de contar y empieza a
**recuperar y citar** contenido concreto.

| Semana | Trabajo | Evidencia |
|---|---|---|
| 9 | Inventario de fichas por grado y área; criterio de inclusión; limpieza | Inventario + criterio + muestra limpia |
| 10 | TF-IDF (sklearn) como línea base + embeddings (fastembed) + pruebas de similitud | Comparación de rankings con sinónimos ("precio" vs "costo") |
| 11 | Búsqueda semántica real; tabla de consultas → fragmentos → pertinencia | Tabla de consultas y recuperados |
| 12 | Herramienta `buscar_documentos`; comparación **sin RAG vs con RAG** | Misma pregunta, dos respuestas, análisis de alucinaciones |

**Por qué:** cumple el requisito de "información propia del dominio" (§10 del
integrador), da material para las 12 preguntas del Hito III, y **reutiliza el
agente ya construido** en vez de crear un sistema paralelo que luego haya
que pegar.

**Riesgo:** conseguir las fichas. Depende de la respuesta a la pregunta 1.

### Plan B — RAG sobre el historial del robot *(el más rápido)*

**Qué:** los embeddings se hacen de las 51 interacciones. El agente recupera
"preguntas parecidas a la que hago el docente" y las usa para fundamentar.

- **S10**: embedding de las 51 preguntas; similitud entre preguntas.
- **S11**: ranking de preguntas por tema vs. por significado.
- **S12**: el agente responde con las preguntas similares como evidencia.

**Ventaja:** cero fricción, todo con datos que ya existen, imposible que se
bloquee por una descarga.

**Riesgo honesto:** es RAG sobre el propio historial. El Hito III pide
"información propia del dominio" y se puede argumentar (las preguntas de
los alumnos SÍ son el dominio), pero es más débil frente a un corpus
curricular. Además **51 documentos es un corpus muy pequeño** y el hitazo se
nota.

### Plan C — El robot pregunta al curriculum *(el más ambicioso)*

**Qué:** el pipeline `/talk` recupera del corpus antes de responder. Cuando
un alumno pregunta *"¿qué es una fracción?"*, el robot fundamenta en el
material del curso y el LLM explica.

- Toca `server.py` (el composition root) → requiere TDD.
- El contrato HTTP con el ESP32 no cambia.

**Ventaja:** es lo que hace que "la conexión con el robot" tenga sentido; el
Hito III queda dentro del robot y no en un panel aparte.

**Riesgo:** más trabajo por delante y **pisa el Hito II**, que aún no está
entregado.

## Refactor pendiente (priorizado)

| Qué | Por qué | Prioridad |
|---|---|---|
| `import io` ausente en `server.py` | **NameError en runtime** con audio real en `/talk`; los tests lo tapan porque mockean `transcribir`/`sintetizar` | **P0** |
| `agente_docente.py` (v1, SQLite) vs `web/agente.py` (v2, PG) | Dos implementaciones del agente; la v1 solo alimenta `test_agente.py` (27 casos) | P1 |
| `voz/` vacío | La lógica de voz sigue en `server.py` (657 líneas) | P2 (T7/T8) |
| `server.py` → `server.py.old` | Decisión de T0 tomada pero no ejecutada; el SHA `f61e63c8...` del informe es del ZIP original | P2 (T8) |
| `requirements.txt` incompleto | Faltan `sqlalchemy`, `alembic`, `psycopg[binary]` | P2 (T7) |

### La idea de "empezar de nuevo con los dashboards"

Giordan dipertuló esta possibility: rehacer el sistema **desde el punto donde
ya se tienen los datos de interacción con el robot**, conservando los
dashboards. Es viable y se anota como **Plan D** para decidir:

- **Plan D — Reconstruir la capa de aplicación sobre los datos existentes.**
  La base PostgreSQL y la tabla `interacciones` se conservan; se reescribe
  la capa web/agente con el diseño de la Unidad III en mente, en vez de
  parcheando la v2. Ventaja: el código queda alineado con el diseño final
  (arquitectura v3) y no arrastra las decisiones de la v1. Coste: se
  retrasa T7/T8 y hay que reescribir tests que hoy están verdes.

  **Nota:** si se elige D, la decisión `import io` sigue siendo obligatoria
  (es un bug), y el tag `v2.0-postgres` y el informe `.docx` quedan en pausa
  hasta que haya un sistema coherente que documentar.

## Preguntas abiertas (Giordan debe responder)

1. ¿Material curricular del MINEDU propio o hay que buscarlo en fuentes
   públicas? → decide Plan A vs B.
2. ¿Se instala Ollama para embeddings 100 % locales?
3. ¿Se recupera la Semana 8 (Hito II)? El código ya existe.
4. ¿El corpus es material oficial del MINEDU o propio de Tayacaja / YRACJA?
5. ¿Plan D (reconstruir la capa web) o seguir parcheando la v2?

## Requisitos que fija el integrador para el Hito III

Los 12 puntos del §10 del PDF del proyecto, que el documento del Hito III
debe cubrir:

1. Inventario de documentos, datos o información utilizada como base de
   conocimiento.
2. Criterio de selección y organización de la información.
3. Descripción de la preparación o fragmentación del contenido.
4. Generación de embeddings o representación vectorial.
5. Pruebas de similitud y búsqueda semántica.
6. Conjunto de consultas de prueba.
7. Evidencia de documentos o fragmentos recuperados.
8. Integración del flujo RAG.
9. Comparación entre una respuesta sin RAG y una respuesta con RAG.
10. Análisis de pertinencia, posibles errores o alucinaciones.
11. Arquitectura versión 3.
12. Demostración funcional.

## Criterios de la guía de la semana 10 que el plan debe respetar

La guía de la semana 10 (`IA_Semana10_CFQR.pdf`) insiste en:

- **TF-IDF vs embedding neuronal** como líneas base comparables, no
  confundibles → el plan de la S10 debe producir los dos rankings.
- **Coseno ≠ distancia euclidiana**: documentar qué métrica se usa y por qué.
- **Vector nulo**: la fórmula de coseno no está definida para el vector cero;
  hay que explicitar la convención en vez de devolver 0 en silencio.
- **Ranking ≠ respuesta**, y **mayor similitud ≠ documento vigente**: el
  agente debe poder decir "esto es parecido, pero no sé si está vigente".
- **Un embedding no es una cita**: los fragmentos recuperados deben conservar
  su procedencia (documento, página, fecha) para que la cita sea verificable.
- **Modelo, versión y condiciones de uso documentados**.
- **Límites conocidos y comprobados**: "una evaluación con tres fichas no
  prueba el rendimiento real".
