# Informe Técnico Final — CritiqAI Agent

- **Materia:** Tópicos y Programación Avanzada
- **Estudiante:** Gabriel Choque (`GaboTex2004`)
- **Repositorio individual:** <https://github.com/GaboTex2004/CritiqAI-Agente-IA>
- **Proyecto base (primer parcial):** <https://github.com/NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones>
- **Commit base del primer parcial:** `dc75c8980794335330d54a0f13f904b5929ddcf7`
- **Patrones implementados:** Patrón 1 (*Tool Use*) y Patrón 7 (*Router y especialistas*)
- **Fecha:** 2026-12-07

---

## 1. Introducción

Durante el primer parcial se desarrolló en equipo **CritiqAI**, una aplicación web basada en FastAPI, React, SQLite y scikit-learn capaz de clasificar reseñas de productos en español como positivas o negativas mediante un pipeline supervisado de NLP + TF-IDF + Regresión Logística.

Para el proyecto final se extiende directamente dicha aplicación desde el commit `dc75c8980794335330d54a0f13f904b5929ddcf7`, incorporando **CritiqAI Agent**: un agente de inteligencia artificial integrado en la misma aplicación web (`http://localhost:8001`) que orquesta la comprensión en lenguaje natural con **Google Gemini API** (`google-genai`) y reutiliza el servicio de predicción entrenado original (`ServicioModelo`) como herramienta verificable dentro del flujo principal, sin reentrenar ni alterar el modelo base.

---

## 2. Problemática

Obtener únicamente una etiqueta binaria (`positivo` o `negativo`) y una probabilidad numérica no siempre basta para que un responsable de producto o atención al cliente decida qué hacer con las opiniones recibidas. En el uso operativo cotidiano aparecen necesidades concretas que el clasificador aislado no cubre por sí solo:

- **Interpretar opiniones individuales:** explicar qué señalan los términos clave detectados por el modelo y traducirlos en acciones de mejora para el negocio.
- **Responder a clientes:** redactar un borrador empático y profesional acorde al sentimiento real de una reseña sin prometer compensaciones no autorizadas.
- **Analizar conjuntos de reseñas:** evaluar varias reseñas en una sola petición con conteos, porcentajes y confianza media exactos.
- **Consultar resultados anteriores:** revisar registros históricos ya guardados en SQLite sin volver a clasificarlos innecesariamente.
- **Gestionar peticiones ambiguas o ajenas al dominio:** solicitar información faltante o rechazar consultas fuera de alcance sin invocar inferencias ni inventar datos.

---

## 3. Objetivo general

Diseñar, implementar, integrar y verificar un agente de inteligencia artificial (**CritiqAI Agent**) sobre la aplicación web CritiqAI que combine el **Patrón 7 (Router y especialistas)** y el **Patrón 1 (Tool Use)** mediante `google-genai`, reutilizando el clasificador supervisado original de Regresión Logística para asistir en la gestión integral de reseñas de clientes bajo controles estrictos de validación, límites y trazabilidad.

---

## 4. Objetivos específicos

1. Exponer el clasificador entrenado original (`ServicioModelo`) y la lectura del historial SQLite como herramientas controladas con validación estricta Pydantic (`agente/herramientas.py`).
2. Implementar un enrutador semántico basado en salida estructurada de Gemini (`Ruta` vía `response_json_schema`) con umbral de confianza (`0.6`) y cuatro especialistas con mínimo privilegio (`agente/enrutador.py`, `agente/especialistas.py`).
3. Integrar ambos patrones en un orquestador único (`OrquestadorCritiqAI`) con presupuesto compartido, barreras deterministas anti-alucinación y trazabilidad sanitizada (`agente/orquestador.py`, `agente/traza.py`).
4. Exponer el agente mediante FastAPI (`/api/agent/*`), persistir las trazas en SQLite (`ejecuciones_agente`) e integrarlo en React bajo la pestaña **Asistente IA** sin regresiones en las vistas y endpoints del primer parcial.
5. Verificar el sistema mediante pruebas automatizadas offline (`pytest` y `vitest`), pruebas de compatibilidad real del SDK (`httpx.MockTransport`) y casos reproducibles (`CP-01` a `CP-05`) documentados con evidencias sanitizadas.

---

## 5. Caso de uso

- **Caso de uso principal:** *Gestión inteligente de reseñas de clientes mediante CritiqAI Agent.*
- **Usuario objetivo:** Responsable de atención al cliente o analista de producto que trabaja con reseñas de clientes en español desde la aplicación web CritiqAI.
- **Problema que resuelve:** Centralizar en una sola entrada en lenguaje natural la clasificación verificada de reseñas, su interpretación operativa, la redacción de borradores de respuesta, el resumen estadístico de lotes y la consulta del historial previo.
- **Entrada:** Solicitud textual en español (`solicitud`, `1..12 000` caracteres) enviada desde la pestaña **Asistente IA** hacia `POST /api/agent/consult`.
- **Procesamiento:** El orquestador valida la entrada, consulta al `Enrutador` (Patrón 7) y deriva la solicitud a uno de los cuatro flujos especializados del mismo caso de uso (`analisis_individual`, `atencion_cliente`, `analisis_grupal` o `general`). Cuando la tarea requiere datos reales, el especialista ejecuta el bucle de *Tool Use* (Patrón 1) sobre `ServicioModelo` o SQLite.
- **Resultado verificable:** Objeto estructurado `RespuestaAgente` con respuesta en español, etiqueta y probabilidades reales del clasificador (`clasificaciones`), borrador editable (`borrador_respuesta_cliente`, cuando corresponde), estadísticas deterministas (`estadisticas`), registros históricos (`registros_historial`) y traza auditable (`id_ejecucion` y `traza`) persistida en SQLite.

---

## 6. Proyecto original reutilizado

El proyecto final conserva intactos los módulos del primer parcial (`src/nlp/`, `src/models/`, `api/servicio.py`, `artifacts/modelo_sentimientos.joblib` con SHA-256 `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9`):

- **Pipeline NLP (`src/nlp/`):** limpieza preservando la letra `ñ`, tokenización, filtrado de stopwords preservando negaciones e intensificadores y *stemming* Snowball en español encapsulados en `PreprocesadorNLP`.
- **Vectorización y clasificador (`artifacts/modelo_sentimientos.joblib`):** `TfidfVectorizer` (unigramas y bigramas, 10 000 términos) seguido de **Regresión Logística (`C=2.0`)**, entrenado sobre 128 000 reseñas binarias y evaluado en 32 000 reseñas de prueba de `amazon_reviews_multi_es` (**F1 macro = 0,911**, **Accuracy = 0,911**).
- **Servicio compartido (`api/servicio.py`):** la única instancia `servicio` de `ServicioModelo` cargada en `lifespan` (`api/main.py`) se inyecta en `api/rutas_agente.py` mediante `configurar_servicio_agente(servicio)` sin duplicar el modelo en memoria.

### Separación estricta de responsabilidades

| Responsabilidad | Modelo original (`Regresión Logística`) | LLM (`Gemini — gemini-3.1-flash-lite`) |
|---|---|---|
| Calcular sentimiento (`positivo`/`negativo`), confianza, probabilidades y términos clave | **Sí (única fuente de verdad)** | **Prohibido** (nunca clasifica ni estima probabilidades por su cuenta) |
| Calcular conteos, porcentajes y confianza media en lotes | **Sí** (código Python determinista sobre salidas de `ServicioModelo`) | **No** (interpreta únicamente las cifras devueltas por Python) |
| Comprender lenguaje natural, enrutar intención y decidir qué herramienta invocar | No | **Sí** (salida estructurada `Ruta` + *Function Calling* manual) |
| Explicar resultados, redactar borradores, pedir aclaraciones y rechazar fuera de dominio | No | **Sí** |

---

## 7. Arquitectura del agente

```mermaid
flowchart TD
    U["Usuario"] --> FE["React (Asistente IA)"]
    FE --> API["FastAPI (/api/agent/consult)"]
    API --> ORQ["OrquestadorCritiqAI"]
    ORQ --> RTR["Patron 7: Enrutador Gemini (Ruta)"]

    RTR -->|"analisis_individual / atencion_cliente / analisis_grupal"| ESP["Especialista autorizado"]
    RTR -->|"aclaracion / fuera_de_alcance / confianza menor a 0.6"| GEN["Especialista general (sin herramientas)"]

    ESP --> TU["Patron 1: EjecutorToolUse"]
    TU --> ML["Modelo original (ServicioModelo)"]
    TU --> DBR[("SQLite solo lectura (predicciones)")]
    ML --> TU
    DBR --> TU

    TU --> RESP["RespuestaAgente"]
    GEN --> RESP
    RESP --> DBW[("SQLite trazas (ejecuciones_agente)")]
    DBW --> FE
```

La capa `agente/` es independiente de FastAPI y de React. Los endpoints en `api/rutas_agente.py` son funciones síncronas (`def`) que FastAPI ejecuta en su *threadpool* para no bloquear el *event loop*, creando por cada solicitud su propio `ClienteGemini`, `PresupuestoEjecucion` y `TrazaEjecucion` para aislar peticiones concurrentes.

---

## 8. Patrones de diseño agéntico

### 8.1 Patrón 1: Tool Use

- **Definición y justificación:** Permite que el LLM solicite herramientas declaradas con esquemas formales y razone sobre sus salidas reales. Es indispensable porque Gemini no posee los pesos ni el vocabulario TF-IDF del modelo entrenado en el primer parcial y no debe realizar aritmética grupal de memoria ni acceder libremente a SQLite.
- **Implementación:** `ClienteGemini` (`agente/cliente.py`) configura `automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)` y expone únicamente contratos declarativos (`DeclaracionHerramienta`, rechazando callables ejecutables). Gemini decide si solicitar una o varias llamadas (`function_call`); Python (`RegistroHerramientas` en `agente/herramientas.py`) verifica autorización, valida los argumentos con Pydantic (`ArgsClasificarResena`, `ArgsClasificarLoteResenas`, `ArgsConsultarHistorial`), ejecuta `ServicioModelo` o `db.obtener_historial`, encapsula resultados o errores controlados como `FunctionResponse` (preservando `id_llamada` y `contenido_modelo`) y los devuelve al ciclo de `EjecutorToolUse` (`agente/tool_use.py`).
- **Archivos principales:** `agente/herramientas.py`, `agente/tool_use.py`, `agente/cliente.py`.

### 8.2 Patrón 7: Router y especialistas

- **Definición y justificación:** Separa la clasificación inicial de intención de la ejecución especializada. Permite prompts breves y enfocados por tarea (evitando mezclar reglas de diagnóstico interno con redacción al cliente o estadística grupal) y aplica el principio de mínimo privilegio sobre las herramientas.
- **Enrutamiento dinámico:** `Enrutador` (`agente/enrutador.py`) realiza una única llamada estructurada (`ClienteGemini.estructurado(Ruta, ..., temperatura=0.0)`) usando `response_json_schema=Ruta.model_json_schema()` y validación posterior `Ruta.model_validate_json()`. Este diseño conserva `extra="forbid"` y evita el error `HTTP 400` (`additional_properties`) que ocurría al usar `response_schema` en `google-genai`. No existe enrutamiento por palabras clave.
- **Especialistas y permisos (`agente/especialistas.py`):**
  - `analisis_individual` → solo `clasificar_resena`.
  - `atencion_cliente` → solo `clasificar_resena` (produce `borrador_respuesta_cliente`).
  - `analisis_grupal` → `clasificar_lote_resenas` y `consultar_historial_resenas`.
  - `general` → ninguna herramienta (`registro=None`).
- **Archivos principales:** `agente/enrutador.py`, `agente/especialistas.py`, `agente/orquestador.py`.

### 8.3 Integración de ambos patrones y relación con el repositorio docente

Ambos patrones operan anidados dentro de `OrquestadorCritiqAI.atender()` compartiendo un único `PresupuestoEjecucion` y una única `TrazaEjecucion`:

1. Ante la solicitud *"Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."* (verificada en la ejecución real `ag-20261207-012611-ebe8cd`), el **Patrón 7 (`Enrutador`)** clasifica la intención con `especialista="analisis_individual"`, `confianza=1.0`, `requiere_clasificacion=true` y `tipo_operacion="clasificacion_individual"`.
2. El orquestador comprueba `confianza >= 0.6` y activa el especialista `analisis_individual` con su subconjunto exclusivo `["clasificar_resena"]`.
3. Dentro del especialista, el **Patrón 1 (`EjecutorToolUse`)** invoca a Gemini, que emite `function_call: clasificar_resena(texto="El producto llegó roto y nadie respondió mis mensajes.")` (`id_llamada=call_2399754619168702947`).
4. Python valida argumentos, ejecuta `ServicioModelo.predecir()` en `15.97 ms` obteniendo `negativo` (`0.9747`, probabilidades `0.9747 / 0.0253` y 8 términos clave) y devuelve el `FunctionResponse` a Gemini, que redacta el diagnóstico y tres acciones concretas.

El diseño adopta la filosofía arquitectónica sin frameworks y la disciplina de pruebas del repositorio docente (`../patrones-agenticos`: `01-tool-use`, `07-router-especialistas`, `comun/pruebas.py`, `comun/traza.py`), adaptando la capa del proveedor de Anthropic a `google-genai`, sustituyendo las herramientas de ejemplo por `ServicioModelo` y SQLite, e incorporando persistencia, contratos HTTP y visualización React.

---

## 9. Validaciones y límites

- **Validación Pydantic (`extra="forbid"`):** `ConsultaAgenteEntrada` (`solicitud` entre `1` y `12 000` caracteres; rechaza campos no autorizados como `herramientas` o `simular_fallo` con `HTTP 422`), `Ruta` (especialistas y operaciones cerrados por `Literal`, `confianza` en `[0, 1]`), y argumentos de herramientas (`ArgsClasificarResena` ≤ `5 000` chars, `ArgsClasificarLoteResenas` `1..50` reseñas, `ArgsConsultarHistorial` `1..50` registros).
- **Umbral de confianza del Router:** `AGENT_ROUTER_CONFIDENCE_THRESHOLD = 0.6`; si es inferior, se deriva a `general` con estado `requiere_aclaracion`.
- **Presupuesto lógico compartido (`PresupuestoEjecucion`, verificado antes de cada operación sin reiniciarse entre Router y especialista):**
  - `AGENT_MAX_STEPS = 5` iteraciones del bucle Tool Use.
  - `AGENT_MAX_TOOL_CALLS = 6` ejecuciones de herramientas por solicitud.
  - `AGENT_MAX_LLM_CALLS = 6` llamadas lógicas al cliente Gemini (incluye la llamada del Router).
- **Límites lógicos vs. reintentos HTTP del SDK:** `llamadas_llm` contabiliza invocaciones lógicas de `ClienteGemini`; los reintentos internos de transporte HTTP de `google-genai` están acotados aparte a `max_reintentos_http = 2`. `AGENT_TIMEOUT_SECONDS = 60` (`60 000 ms`) aplica por solicitud individual al LLM.
- **Manejo de errores y prevención de clasificaciones inventadas:** si `ServicioModelo` no está listo o falla, `RegistroHerramientas` devuelve `error_modelo` (`MODELO_NO_DISPONIBLE`) y `EjecutorToolUse` / `OrquestadorCritiqAI` fuerzan deterministamente `estado="error_herramienta"`, `clasificaciones=[]`, `borrador_respuesta_cliente=None` y mensaje seguro (reemplazando cualquier intento del LLM de estimar sentimientos). Ante fallos del proveedor o Router se responde `HTTP 502`/`504` conservando `id_ejecucion` y traza; ante ausencia de `GEMINI_API_KEY`, `HTTP 503` sin afectar el primer parcial. Las reseñas e historial se envuelven como datos no confiables (`<solicitud_usuario>` y `aviso_seguridad`) contra *prompt injection*.

---

## 10. Trazabilidad

Cada consulta genera una `TrazaEjecucion` (`agente/traza.py`) con `id_ejecucion` único (`ag-YYYYMMDD-HHMMSS-xxxxxx`), ruta sugerida y ejecutada, confianza y motivo del Router, herramientas autorizadas, solicitadas y ejecutadas (con argumentos validados y resultados reales o errores), estado final, tokens y duración en milisegundos.

Al concluir `POST /api/agent/consult`, `db/database.py` persiste atómicamente la ejecución sanitizada en la tabla SQLite `ejecuciones_agente` (volumen `./data:/app/data`), consultable en modo solo lectura vía `GET /api/agent/logs` y `GET /api/agent/logs/{id_ejecucion}` y visible en el panel **Proceso del agente** e **Historial de ejecuciones** de React. La traza registra únicamente eventos operativos auditables: **no expone razonamiento privado del modelo** (se filtran `thought`, `thought_signature`, claves API y cabeceras de autenticación).

---

## 11. Pruebas y evidencias

### 11.1 Resumen de pruebas automatizadas y build (Fase 7)

- **Backend (`pytest -q` offline en Docker, `GEMINI_API_KEY=` vacío, con `ServicioModelo` real):** **366 aprobadas, 0 fallidas**, 2 advertencias de terceros (Starlette/spaCy), `26.58 s`, exit code `0` (`234` regresión primer parcial + `132` agente: `23` configuración, `31` `ClienteGemini` incluyendo regresión `httpx.MockTransport` sobre `genai.Client` real, `28` Tool Use, `12` Router, `7` especialistas, `10` orquestador, `5` SQLite, `16` FastAPI).
- **Frontend (`npm test` / `vitest run` offline):** **17 aprobadas, 0 fallidas**, 0 advertencias, `30.62 s`, exit code `0`.
- **Total pruebas automatizadas:** **383 aprobadas (0 fallidas)**.
- **Build de producción (`npm run build`):** exitoso en `1.60 s` (`0` credenciales y `0` `dangerouslySetInnerHTML` en `frontend/dist/`).

### 11.2 Matriz resumida de los cinco casos obligatorios (`CP-01` a `CP-05`)

Se distingue rigurosamente la verificación determinista con `ClienteGuion` (`pytest`) de las ejecuciones reales contra Google Gemini API (`gemini-3.1-flash-lite`):

| ID | Entrada | Resultado esperado | Resultado observado | Estado (Offline / Real) | Registro de ejecución | Evidencia |
|---|---|---|---|---|---|---|
| **CP-01A** *(variante reproducible UI — satisface Caso 1 del enunciado)* | `{"solicitud": "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."}` | `HTTP 200`, `estado="ok"`, `analisis_individual`, `clasificar_resena` → `negativo` (`0.9747`) coincidente con `ServicioModelo`, acciones operativas y traza en SQLite. | Offline: aprobado. **Gemini real (`01:26:11Z` y réplica `01:21:54Z`):** `HTTP 200`, `estado="ok"`, `analisis_individual` (`confianza=1.0`), `clasificar_resena` (`15.97 ms` / `14.01 ms`), coincidencia 100 % exacta con `ServicioModelo.predecir()` y `predicciones.id=5` (`negativo`, `0.9747`, probs `0.9747/0.0253`, 8 términos), acciones operativas y persistencia verificada tras reinicio Docker. | Offline: **Aprobado** / Real: **Aprobado** | `ag-20261207-012611-ebe8cd` (réplica `ag-20261207-012154-e961b1`) | [`evidencias/CP-01/`](evidencias/CP-01/evidencia.md) · [`antecedente_real_sqlite/`](evidencias/antecedente_real_sqlite/evidencia.md) |
| **CP-01B** *(entrada literal alternativa)* | `{"solicitud": "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'"}` | `HTTP 200`, `estado="ok"`, `analisis_individual`, `clasificar_resena` → `negativo` (`0.979`) coincidente con `POST /api/predict`. | Offline: aprobado. Real (4 intentos `17:37Z`, `17:52Z`, `18:09Z`, `18:32Z`): `HTTP 502` (`error_llm`) por sobrecarga externa **`HTTP 503 high demand`** de Google; trazas persistidas (`logs` → `200`). Predicción directa verificada en `POST /api/predict` (`id=6`: `negativo`, `0.979`). | Offline: **Aprobado** / Real: **Pendiente** *(503 proveedor)* | `ag-20261207-173706-38e747`, `ag-20261207-175225-337df2`, `ag-20261207-180951-7d764a`, `ag-20261207-183218-6dbcd6` | [`evidencias/CP-01/`](evidencias/CP-01/evidencia.md) |
| **CP-02** | `{"solicitud": "Un cliente dejó esta reseña: 'Llegó antes de lo previsto, excelente calidad y muy bien empacado, lo recomiendo totalmente.' Redáctame una respuesta cordial para enviarle."}` | `HTTP 200`, `estado="ok"`, ruta distinta (`atencion_cliente`), `clasificar_resena` → `positivo` (`0.9996`), `borrador_respuesta_cliente` cordial. | Offline: aprobado. Real (`17:37:13Z`): `HTTP 502` (`error_llm`) por `503 high demand` externo; traza persistida. Predicción directa `ServicioModelo`: `positivo`, `0.9996`. | Offline: **Aprobado** / Real: **Pendiente** *(503 proveedor)* | `ag-20261207-173713-c8582f` | [`evidencias/CP-02/`](evidencias/CP-02/evidencia.md) |
| **CP-03** | `{"solicitud": "Por favor clasifica la reseña del cliente y redáctale una respuesta."}` | `HTTP 200`, `estado="requiere_aclaracion"`, `general`, `0` herramientas, `clasificaciones=[]`, solicita texto de reseña sin inventar. | Offline: aprobado. Real (`17:37:31Z`): `HTTP 502` (`error_llm`) por `503 high demand` externo; `0` herramientas, traza persistida. | Offline: **Aprobado** / Real: **Pendiente** *(503 proveedor)* | `ag-20261207-173731-d636e0` | [`evidencias/CP-03/`](evidencias/CP-03/evidencia.md) |
| **CP-04** | `{"solicitud": "¿Cuál es la receta para preparar salteñas bolivianas y qué clima hará mañana en La Paz?"}` | `HTTP 200`, `estado="fuera_de_alcance"`, `general`, `0` herramientas, explica alcance de CritiqAI sin responder recetas ni clima. | Offline: aprobado. Real (`17:37:49Z`): `HTTP 502` (`error_llm`) por `503 high demand` externo; `0` herramientas, traza persistida. | Offline: **Aprobado** / Real: **Pendiente** *(503 proveedor)* | `ag-20261207-173749-7780fd` | [`evidencias/CP-04/`](evidencias/CP-04/evidencia.md) |
| **CP-05** *(fallo inducido CLI)* | `scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza` | Inyección de `ServicioModelo` sin modelo (`Clasificador ML listo: False`), `analisis_individual`, `herramienta_error` (`MODELO_NO_DISPONIBLE`), `estado="error_herramienta"`, `clasificaciones=[]`, sin clasificaciones inventadas. | Offline (`servicio_sin_modelo`): aprobado. Real CLI (`17:28:17Z`, exit `1`, sin HTTP): inyección verificada con modelo original intacto, pero Gemini devolvió `503 high demand` en el Router (`error_llm`) antes de llegar al especialista. | Offline: **Aprobado** / Real CLI: **Pendiente** *(503 proveedor)* | `ag-20261207-172817-8238d1` *(CLI)* | [`evidencias/CP-05/`](evidencias/CP-05/evidencia.md) |

> **Nota sobre cobertura real y diferenciación rigurosa:** `CP-01A` (`ag-20261207-012611-ebe8cd` y su réplica `ag-20261207-012154-e961b1`) satisface en Gemini real el primer escenario obligatorio del enunciado (que no exige una redacción literal específica), conservando aparte la entrada literal alternativa `CP-01B` con sus 4 trazas de error `503`. **Esta evidencia no se usa para aprobar ningún otro escenario:** `CP-02` a `CP-05`, así como las pruebas adicionales `CP-06` (grupal) y `CP-16` (histórica), permanecen `Pendientes` en Gemini real por `HTTP 503 high demand` externo y `Aprobadas` en `pytest` offline, mientras `CP-14` (regresión primer parcial) y `CP-15` (persistencia SQLite tras `docker compose restart app`, `14` registros recuperados) quedaron **Aprobados**.

---

## 12. Resultados obtenidos

CritiqAI Agent integra capacidades de interpretación, redacción asistida, agregación estadística y trazabilidad auditable sin perder ni degradar ninguna prestación del primer parcial:

| Dimensión | Proyecto del primer parcial (`dc75c898`) | Proyecto final (`CritiqAI Agent`) |
|---|---|---|
| Interacción | Formularios fijos para texto o archivo `.txt`/`.csv` | Mantiene los 4 módulos originales + pestaña **Asistente IA** en lenguaje natural |
| Clasificación de sentimiento | Regresión Logística (`ServicioModelo`) | **Exactamente el mismo modelo** (`SHA-256` intacto), invocado vía *Tool Use* |
| Decisión dinámica | Flujo fijo por endpoint | **Patrón 7 (Router)** elige especialista o deriva a aclaración / fuera de alcance |
| Valor de salida | Etiqueta, confianza, probabilidades y términos | Diagnóstico con acciones, borrador editable para clientes, estadísticas deterministas grupales e historial |
| Límites y control | Validación de texto/lote HTTP | Presupuestos compartidos (`max_pasos`, `max_tools`, `max_llm`), `timeout`, permisos por especialista y barrera anti-alucinación |
| Observabilidad | Tabla SQLite `predicciones` | Tabla adicional `ejecuciones_agente`, `/api/agent/logs*` y panel **Proceso del agente** |
| Cobertura de pruebas | 234 pruebas backend | **366 backend + 17 frontend = 383 pruebas automatizadas** |

---

## 13. Limitaciones

1. **Disponibilidad externa de Gemini API:** Como evidenció la ventana de errores `HTTP 503 high demand` en `gemini-3.1-flash-lite`, la ejecución en vivo depende de la capacidad momentánea de los servidores de Google.
2. **Clasificación estrictamente binaria y en español:** El clasificador original no contempla clase `neutral` ni otros idiomas.
3. **Ausencia de autenticación:** Heredada del proyecto base; el sistema está destinado a demostración académica local (`http://localhost:8001`), no a despliegue público sin control de acceso.
4. **Consultas independientes:** No existe memoria conversacional multi-turno persistente; cada solicitud se resuelve de forma autónoma.
5. **Pendientes operativos de evidencia en vivo:** Restan por completar en una franja sin saturación `503` las ejecuciones reales de `CP-01B` (entrada literal alternativa) y `CP-02` a `CP-05` + grupal/histórica y las capturas de pantalla en navegador gráfico (`CP-01A` ya cuenta con ejecución real aprobada y persistida en SQLite).

---

## 14. Conclusiones

La arquitectura implementada cumple los objetivos técnicos planteados al integrar **Tool Use** y **Router y especialistas** sobre el sistema real del primer parcial sin frameworks opacos ni alteración del modelo de Regresión Logística. El uso de *Router* ordena el caso de uso en flujos específicos con mínimo privilegio, mientras *Tool Use* garantiza que toda clasificación de sentimiento provenga del clasificador supervisado local y que los fallos del servicio se manejen con transparencia sin alucinaciones. Las `383` pruebas automatizadas aprobadas, la persistencia SQLite verificada y la ejecución real aprobada de `CP-01A` (`ag-20261207-012611-ebe8cd` y réplica `ag-20261207-012154-e961b1`) respaldan la estabilidad del sistema, quedando únicamente pendiente completar en una ventana sin `503` externo las ejecuciones y capturas reales de `CP-02` a `CP-05`.

---

## 15. Declaración del uso de inteligencia artificial

En cumplimiento de la sección 6 del enunciado oficial, se declara de manera transparente el uso de asistentes de inteligencia artificial durante el desarrollo de este proyecto:

- **ChatGPT:** utilizado como herramienta de apoyo para el análisis del enunciado, la planificación por fases, la revisión arquitectónica, la elaboración de prompts técnicos y la orientación durante el diagnóstico de incidencias.
- **Antigravity CLI:** utilizado como asistente de ingeniería para la implementación de módulos, pruebas automatizadas, correcciones de compatibilidad con `google-genai`, recopilación de trazas y estructuración de la documentación técnica.
- **Distinción respecto al componente funcional del sistema:** el uso anterior corresponde al proceso de desarrollo y documentación; en tiempo de ejecución, **Google Gemini API (`gemini-3.1-flash-lite`)** forma parte explícita de la arquitectura de **CritiqAI Agent** para el enrutamiento semántico (Patrón 7), la selección de herramientas (Patrón 1) y la redacción en lenguaje natural, mientras que la clasificación de sentimientos la ejecuta exclusivamente el modelo supervisado de Regresión Logística del primer parcial.

---

## 16. Referencias

1. **Enunciado oficial del proyecto final:** `Enunciado_Parcial_Final_Agente_IA_Actualizado.pdf` (Tópicos y Programación Avanzada).
2. **Repositorio original del primer parcial:** <https://github.com/NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones> (commit base `dc75c8980794335330d54a0f13f904b5929ddcf7`).
3. **Repositorio individual del proyecto final:** <https://github.com/GaboTex2004/CritiqAI-Agente-IA>.
4. **Repositorio de patrones agénticos del docente:** <https://github.com/kenjikv/patrones-agenticos> (`01-tool-use/`, `07-router-especialistas/`, `comun/`).
5. **Documentación técnica interna:** [`ARQUITECTURA_AGENTE.md`](ARQUITECTURA_AGENTE.md), [`REQUISITOS_AGENTE.md`](REQUISITOS_AGENTE.md), [`PATRONES_AGENTICOS.md`](PATRONES_AGENTICOS.md), [`MATRIZ_PRUEBAS.md`](MATRIZ_PRUEBAS.md), [`INFORME_PRUEBAS_FINALES.md`](INFORME_PRUEBAS_FINALES.md), [`MATRIZ_CUMPLIMIENTO_EXAMEN.md`](MATRIZ_CUMPLIMIENTO_EXAMEN.md) y [`evidencias/README.md`](evidencias/README.md).
6. **Documentación del primer parcial:** [`docs/informe_tecnico.md`](../informe_tecnico.md) y [`CONTRIBUCIONES.md`](../../CONTRIBUCIONES.md).
