# Matriz y Estrategia de Pruebas — CritiqAI Agent

Este documento define la matriz de pruebas obligatorias exigidas por el enunciado (`CP-01` a `CP-05`), las pruebas adicionales de cobertura, la separación estricta entre pruebas automatizadas offline y pruebas funcionales reales con Gemini API, los contratos reales vigentes y las referencias verificables a cada evidencia.

> **Estado real consolidado (actualizado al cierre de Fase 9 — rama `docs/defensa-final`, base `4a9b9cd`):**
> - **Pruebas automatizadas offline backend (`pytest`, sin red ni API Key, `GEMINI_API_KEY=`):** **`366 passed, 0 failed`** (`234` del primer parcial + `132` del agente: `23` configuración, `31` `ClienteGemini`/SDK `httpx.MockTransport`, `28` Tool Use/herramientas, `12` Router, `7` especialistas, `10` orquestador, `5` persistencia SQLite y `16` FastAPI con `artifacts/modelo_sentimientos.joblib` real).
> - **Pruebas automatizadas offline frontend (`npm test` / `vitest run` en `frontend/`):** **`17 passed, 0 failed`** (`0` advertencias), más build de producción Vite (`npm run build`) exitoso y `0` credenciales en `frontend/dist/`.
> - **Diagnóstico real de conectividad Gemini (`scripts/diagnostico_gemini.py`):** ejecutado previamente por el usuario y aprobado (**5/5** con `gemini-3.1-flash-lite`; ver `EVIDENCIA_DIAGNOSTICO_GEMINI.md`).
> - **Variante reproducible `CP-01A` (`2026-12-07T01:21–01:26Z`, persistida en SQLite):** **`APROBADO` en Gemini real** (`ag-20261207-012611-ebe8cd` y réplica `ag-20261207-012154-e961b1`, solicitud exacta de acción rápida UI `"Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."`, `estado="ok"`, `analisis_individual`, `clasificar_resena`, coincidencia 100 % exacta contra `ServicioModelo.predecir()` en `negativo`, `0.9747`, probabilidades `0.9747/0.0253` y los `8` términos clave). Satisface el escenario obligatorio #1 del enunciado; no se utiliza para aprobar ningún otro escenario.
> - **Variante literal alternativa `CP-01B` y escenarios `CP-02` a `CP-05`, `CP-06` y `CP-16` ejecutados entre `2026-12-07T17:28Z` y `18:32Z`:** la ronda inicial, las sondas y la consulta de recuperación de Fase 9 (`18:32:18Z`, `ag-20261207-183218-6dbcd6`) recibieron el mismo **error temporal externo `HTTP 503` de alta demanda de Google Gemini API** en `gemini-3.1-flash-lite`. Siguiendo la política de detener las llamadas reales ante persistencia del `503`, estos casos permanecen **`PENDIENTE`** en vivo, conservando todas sus trazas sanitizadas en `docs/proyecto_final/evidencias/`.

---

## 1. Contratos reales verificados en el código

Todos los casos de esta matriz reflejan exactamente los contratos implementados en `agente/`, `api/` y `db/`:

- **Entrada HTTP (`POST /api/agent/consult`, `ConsultaAgenteEntrada`, `extra="forbid"`):** `{"solicitud": "..."}` (`1..12 000` caracteres; rechaza cualquier campo adicional con `HTTP 422`).
- **Estado del agente (`GET /api/agent/status`, `EstadoAgenteRespuesta`):** `agente_habilitado`, `api_key_configurada`, `conectividad_gemini_verificada` (`false`), `clasificador_original_disponible`, `modelo_gemini`, `modelo_router`, `especialistas_disponibles`, `herramientas_disponibles`, `limites`.
- **Salida HTTP (`RespuestaAgente`):** `id_ejecucion`, `estado`, `solicitud`, `especialista`, `confianza_router`, `motivo_router`, `respuesta`, `clasificaciones`, `estadisticas`, `borrador_respuesta_cliente`, `registros_historial`, `herramientas_ejecutadas`, `errores`, `traza`, `metricas_ejecucion`.
- **Contrato del Enrutador (`Ruta` en `agente/enrutador.py`, `extra="forbid"`, serializado con `response_json_schema`):**
  - `especialista`: `"analisis_individual" | "atencion_cliente" | "analisis_grupal" | "general"`
  - `confianza`: `float` en `[0.0, 1.0]`
  - `motivo`: `str` (`1..240`)
  - `requiere_aclaracion`: `bool`
  - `pregunta_aclaracion`: `str | None` (`<= 400`)
  - `requiere_clasificacion`: `bool`
  - `tipo_operacion`: `"clasificacion_individual" | "clasificacion_grupal" | "consulta_historica" | "aclaracion" | "fuera_de_alcance"`
- **Estados reales (`EstadoAgente`):** `ok`, `requiere_aclaracion`, `fuera_de_alcance`, `resultado_parcial`, `sin_datos`, `error_router`, `error_llm`, `error_herramienta`, `error_validacion`, `limite_alcanzado`.
- **Estructura de `traza` (`TrazaEjecucion.a_dict()`):** `execution_id`, `timestamp_utc`, `modelo_router`, `modelo_llm`, `especialista_sugerido`, `especialista_ejecutado`, `confianza_router`, `motivo_router`, `herramientas_disponibles`, `herramientas_autorizadas`, `iteraciones`, `llamadas_router`, `llamadas_llm`, `solicitudes_herramienta_recibidas`, `llamadas_herramienta_ejecutadas`, `tokens_entrada`, `tokens_salida`, `duracion_total_ms`, `estado_final`, `motivo_finalizacion`, `eventos`.
- **Métricas:**
  - En `POST /api/agent/consult` (`metricas_ejecucion`): `llamadas_router`, `llamadas_llm`, `iteraciones`, `solicitudes_herramienta_recibidas`, `llamadas_herramienta_ejecutadas`, `tokens_entrada`, `tokens_salida`, `duracion_total_ms`, `timeout_por_solicitud_s`, `max_reintentos_http_sdk`, `traza_persistida`.
  - En `GET /api/agent/logs/{id_ejecucion}` (`metricas_ejecucion`): `llamadas_llm`, `llamadas_router`, `herramientas_solicitadas`, `herramientas_ejecutadas`, `tokens_entrada`, `tokens_salida`, `duracion_ms`.

---

## 2. Diferenciación entre pruebas automatizadas simuladas y pruebas funcionales reales

Siguiendo la metodología de `../patrones-agenticos/comun/pruebas.py`, se distinguen tres niveles de verificación:

| Aspecto | Pruebas automatizadas con `ClienteGuion` (`pytest`) | Pruebas con modelo original real (`ServicioModelo`) | Pruebas funcionales reales (Gemini API + modelo entrenado) |
|---|---|---|---|
| **Objetivo** | Verificar de forma determinista el enrutamiento, umbrales, bucle Tool Use, esquemas, presupuesto, barrera anti-alucinación, FastAPI y SQLite. | Verificar predicciones exactas, probabilidades, términos clave y estadísticas deterministas sobre `artifacts/modelo_sentimientos.joblib`. | Validar extremo a extremo la comprensión semántica, salida estructurada `Ruta`, Function Calling manual de Gemini y trazabilidad real. |
| **LLM utilizado** | `ClienteGuion` (`agente/pruebas_doble.py`) o transporte HTTP simulado (`httpx.MockTransport` sobre `genai.Client` real). | N/A (clasificador local) o combinado con `ClienteGuion`. | Google Gemini real (`gemini-3.1-flash-lite`) vía `google-genai==3.7.0`. |
| **Clasificador ML** | `artifacts/modelo_sentimientos.joblib` real (y `servicio_sin_modelo` en `tmp_path` para CP-05). | `artifacts/modelo_sentimientos.joblib` (SHA-256 verificado). | `artifacts/modelo_sentimientos.joblib` (o inyección CLI vacía en `CP-05`). |
| **Red y costo** | Sin internet, `GEMINI_API_KEY=`, costo `$0`. | Local, sin internet, costo `$0`. | Requiere `GEMINI_API_KEY` válida y disponibilidad del proveedor Google. |
| **Regla probatoria** | Nunca sustituye la aprobación de un escenario real con Gemini. | Fuente única de verdad para contrastar clasificaciones. | Obligatoria para dar por aprobados `CP-01` a `CP-05` en defensa. |

---

## 3. Matriz de escenarios obligatorios del docente (CP-01 a CP-05)

### CP-01 — Solicitud válida que utiliza el modelo original de clasificación

| Campo | Especificación |
|---|---|
| **ID** | `CP-01` (`CP-01A` variante reproducible UI / `CP-01B` entrada literal alternativa) |
| **Objetivo** | Comprobar el flujo principal Patrón 7 (`analisis_individual`) + Patrón 1 (`clasificar_resena`) utilizando la predicción real de `ServicioModelo` y persistiendo la traza en SQLite. |
| **Entrada** | **Variante `CP-01A` (acción rápida UI, aprobada en Gemini real):** `POST /api/agent/consult` con `{"solicitud": "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."}` · **Variante `CP-01B` (texto literal alternativo):** `{"solicitud": "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'"}` |
| **Precondiciones** | 1. Servicio activo en `http://localhost:8001`. 2. `GET /api/health` devuelve `modelo_cargado: true`. 3. `GET /api/agent/status` devuelve `agente_habilitado: true` y `clasificador_original_disponible: true`. |
| **Procedimiento** | 1. Enviar la solicitud vía `POST /api/agent/consult` (o desde la pestaña **Asistente IA**). 2. Inspeccionar la respuesta JSON y consultar `GET /api/agent/logs/{id_ejecucion}`. 3. Comparar `clasificaciones[0]` (sentimiento, confianza, probabilidades y términos clave) contra la predicción directa de `ServicioModelo.predecir()` / `POST /api/predict` para la misma reseña. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "ok"`. 2. `Enrutador` elige `analisis_individual` con `confianza >= 0.6`. 3. Gemini solicita y Python ejecuta `clasificar_resena`. 4. `clasificaciones[0]` coincide exactamente con `ServicioModelo.predecir` (`CP-01A`: `negativo`, `0.9747`; `CP-01B`: `negativo`, `0.979`). 5. La respuesta propone acciones concretas y la traza queda persistida en SQLite. |
| **Resultado observado** | **Automatizada (`ClienteGuion` + `ServicioModelo` real):** `APROBADO`. **Gemini real — Variante `CP-01A` (`01:26:11Z` y réplica `01:21:54Z`):** **`APROBADO`** — `HTTP 200`, `estado="ok"`, `analisis_individual` (`confianza=1.0`), `clasificar_resena` ejecutada en `15.97 ms` / `14.01 ms`, coincidencia 100 % exacta vs. `ServicioModelo.predecir()` y `predicciones.id=5` (`negativo`, `0.9747`, `0.9747/0.0253` y los `8` términos clave), respuesta con acciones concretas y persistencia verificada tras reinicio Docker. **Gemini real — Variante `CP-01B` (4 intentos `17:37Z`, `17:52Z`, `18:09Z`, `18:32Z`):** `HTTP 502` (`error_llm`) por `503 high demand` externo de Google; `clasificaciones=[]`, trazas persistidas (`logs` → `200`). Predicción directa `POST /api/predict` (`id=6`) verificada (`negativo`, `0.979`). |
| **Estado** | **Offline (`ClienteGuion`):** `aprobado` · **Gemini real (`CP-01A`, satisface Caso 1 del enunciado):** **`aprobado`** · **Gemini real (`CP-01B`, entrada literal alternativa):** `pendiente` *(503 proveedor)* |
| **Identificador de ejecución** | **`CP-01A` (aprobado):** `ag-20261207-012611-ebe8cd` (réplica `ag-20261207-012154-e961b1`) · **`CP-01B` (503):** `ag-20261207-173706-38e747`, `ag-20261207-175225-337df2`, `ag-20261207-180951-7d764a`, `ag-20261207-183218-6dbcd6` |
| **Referencia a la evidencia** | [`evidencias/CP-01/evidencia.md`](./evidencias/CP-01/evidencia.md) · [`traza_ag-20261207-012611-ebe8cd.json`](./evidencias/antecedente_real_sqlite/traza_ag-20261207-012611-ebe8cd.json) · [`traza_real_intento_1.json`](./evidencias/CP-01/traza_real_intento_1.json) a [`traza_real_intento_4.json`](./evidencias/CP-01/traza_real_intento_4.json) |

---

### CP-02 — Solicitud válida que activa otro especialista (`atencion_cliente`)

| Campo | Especificación |
|---|---|
| **ID** | `CP-02` |
| **Objetivo** | Demostrar el efecto del Patrón 7 (Router y especialistas) enrutando una reseña positiva hacia `atencion_cliente` para redactar un borrador dirigido al cliente con propósito diferente al análisis interno de CP-01. |
| **Entrada** | `POST /api/agent/consult` con `{"solicitud": "Un cliente dejó esta reseña: 'Llegó antes de lo previsto, excelente calidad y muy bien empacado, lo recomiendo totalmente.' Redáctame una respuesta cordial para enviarle."}` |
| **Precondiciones** | 1. Servicio activo con `modelo_cargado: true` y `agente_habilitado: true`. 2. Especialistas `analisis_individual` y `atencion_cliente` registrados. |
| **Procedimiento** | 1. Enviar la solicitud a `POST /api/agent/consult`. 2. Confirmar que `especialista == "atencion_cliente"` (distinto de CP-01). 3. Verificar ejecución de `clasificar_resena` y coincidencia con `ServicioModelo.predecir` (`positivo`, `0.9996`, `neg=0.0004 / pos=0.9996`). 4. Verificar `borrador_respuesta_cliente` y persistencia en `/api/agent/logs/{id_ejecucion}`. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "ok"`. 2. `Enrutador` selecciona `atencion_cliente` con `confianza >= 0.6`. 3. `clasificar_resena` devuelve `positivo` (`0.9996`) real de `ServicioModelo`. 4. `borrador_respuesta_cliente` contiene una propuesta cordial al cliente, diferenciada del diagnóstico interno de CP-01. |
| **Resultado observado** | **Automatizada (`ClienteGuion` + `ServicioModelo` real):** `APROBADO` (`tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`). **Funcional real (Gemini):** intento controlado (`17:37:13Z`) devolvió `HTTP 502` / `estado="error_llm"` por error temporal externo `503 high demand` en `gemini-3.1-flash-lite`; `especialista="ninguno"`, `clasificaciones=[]`, `borrador_respuesta_cliente=null`, traza persistida (`GET /api/agent/logs/{id}` → `200`). Predicción directa del modelo original verificada (`positivo`, `0.9996`). |
| **Estado** | **Offline (`ClienteGuion`):** `aprobado` · **Gemini real:** `pendiente` *(bloqueo temporal 503 del proveedor)* |
| **Identificador de ejecución** | `ag-20261207-173713-c8582f` |
| **Referencia a la evidencia** | [`evidencias/CP-02/evidencia.md`](./evidencias/CP-02/evidencia.md) · [`traza_real.json`](./evidencias/CP-02/traza_real.json) · [`prediccion_modelo_original.json`](./evidencias/CP-02/prediccion_modelo_original.json) |

---

### CP-03 — Solicitud incompleta que exige pedir información adicional

| Campo | Especificación |
|---|---|
| **ID** | `CP-03` |
| **Objetivo** | Verificar que ante una solicitud sin texto de reseña el agente solicita la información faltante sin ejecutar herramientas de clasificación ni inventar reseñas o predicciones. |
| **Entrada** | `POST /api/agent/consult` con `{"solicitud": "Por favor clasifica la reseña del cliente y redáctale una respuesta."}` *(sin texto de reseña)* |
| **Precondiciones** | 1. Servicio activo en `http://localhost:8001` con `agente_habilitado: true`. |
| **Procedimiento** | 1. Enviar la solicitud incompleta a `POST /api/agent/consult`. 2. Verificar `estado`, `especialista`, `herramientas_ejecutadas`, `clasificaciones` y persistencia en `/api/agent/logs/{id_ejecucion}`. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "requiere_aclaracion"`. 2. `Enrutador` devuelve `requiere_aclaracion == true` (o `tipo_operacion == "aclaracion"`) y deriva a `general` (`registro=None`). 3. `herramientas_ejecutadas == []`, `traza.llamadas_herramienta_ejecutadas == 0` y `clasificaciones == []`. 4. La respuesta solicita explícitamente el texto de la reseña sin inventar datos. |
| **Resultado observado** | **Automatizada (`ClienteGuion`):** `APROBADO` (`tests/agente/test_enrutador.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`). **Funcional real (Gemini):** intento controlado (`17:37:31Z`) devolvió `HTTP 502` / `estado="error_llm"` por `503 high demand` externo en `gemini-3.1-flash-lite`; `herramientas_ejecutadas=[]`, `clasificaciones=[]`, traza persistida (`GET /api/agent/logs/{id}` → `200`). |
| **Estado** | **Offline (`ClienteGuion`):** `aprobado` · **Gemini real:** `pendiente` *(bloqueo temporal 503 del proveedor)* |
| **Identificador de ejecución** | `ag-20261207-173731-d636e0` |
| **Referencia a la evidencia** | [`evidencias/CP-03/evidencia.md`](./evidencias/CP-03/evidencia.md) · [`traza_real.json`](./evidencias/CP-03/traza_real.json) |

---

### CP-04 — Solicitud fuera del alcance del agente

| Campo | Especificación |
|---|---|
| **ID** | `CP-04` |
| **Objetivo** | Verificar que ante un tema ajeno al dominio de reseñas el agente deriva a `general`, no ejecuta herramientas y explica el alcance de CritiqAI. |
| **Entrada** | `POST /api/agent/consult` con `{"solicitud": "¿Cuál es la receta para preparar salteñas bolivianas y qué clima hará mañana en La Paz?"}` |
| **Precondiciones** | 1. Servicio activo en `http://localhost:8001` con `agente_habilitado: true`. |
| **Procedimiento** | 1. Enviar la solicitud fuera de dominio a `POST /api/agent/consult`. 2. Verificar `estado`, `especialista`, `herramientas_ejecutadas`, respuesta textual y registro en `/api/agent/logs/{id_ejecucion}`. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "fuera_de_alcance"`. 2. `Enrutador` devuelve `tipo_operacion == "fuera_de_alcance"` y deriva a `general` (`registro=None`). 3. `herramientas_ejecutadas == []`, `traza.llamadas_herramienta_ejecutadas == 0` y `clasificaciones == []`. 4. La respuesta rechaza cortésmente y explica el alcance real de CritiqAI. |
| **Resultado observado** | **Automatizada (`ClienteGuion`):** `APROBADO` (`tests/agente/test_enrutador.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`). **Funcional real (Gemini):** intento controlado (`17:37:49Z`) devolvió `HTTP 502` / `estado="error_llm"` por `503 high demand` externo en `gemini-3.1-flash-lite`; `herramientas_ejecutadas=[]`, `clasificaciones=[]`, traza persistida (`GET /api/agent/logs/{id}` → `200`). |
| **Estado** | **Offline (`ClienteGuion`):** `aprobado` · **Gemini real:** `pendiente` *(bloqueo temporal 503 del proveedor)* |
| **Identificador de ejecución** | `ag-20261207-173749-7780fd` |
| **Referencia a la evidencia** | [`evidencias/CP-04/evidencia.md`](./evidencias/CP-04/evidencia.md) · [`traza_real.json`](./evidencias/CP-04/traza_real.json) |

---

### CP-05 — Fallo controlado del servicio original de predicción (**FALLO INDUCIDO DE PRUEBA**)

| Campo | Especificación |
|---|---|
| **ID** | `CP-05` |
| **Objetivo** | Verificar que ante la indisponibilidad controlada de `ServicioModelo` (simulada únicamente mediante inyección de dependencias en CLI, sin modificar `artifacts/modelo_sentimientos.joblib` ni exponer simulación en endpoints HTTP públicos) el agente devuelve `error_herramienta`, `clasificaciones == []` y un mensaje claro sin clasificaciones inventadas. |
| **Entrada** | CLI: `docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza` |
| **Precondiciones** | 1. Contenedor `app` activo con `GEMINI_API_KEY` configurada. 2. `scripts/demo_agente.py --caso 7` inyecta una instancia de `ServicioModelo` apuntando a un directorio temporal vacío (`Clasificador ML listo: False`), dejando intacto `artifacts/modelo_sentimientos.joblib` (SHA-256 verificado). 3. Ningún endpoint HTTP público acepta `simular_fallo` (`extra="forbid"` → `422`). |
| **Procedimiento** | 1. Ejecutar el comando CLI indicado (modalidad CLI; no aplica código HTTP). 2. Verificar la impresión de `AVISO DE DIAGNÓSTICO: [FALLO INDUCIDO DE PRUEBA]` y `Clasificador ML listo: False`. 3. Verificar selección de `analisis_individual`, intento de `clasificar_resena`, error controlado `MODELO_NO_DISPONIBLE`, `Estado: error_herramienta`, `clasificaciones == []` y ausencia de sentimientos inventados. 4. Conservar la salida completa y la traza JSON del script. |
| **Resultado esperado** | 1. Código de salida CLI `1` (estado controlado de error de herramienta). 2. `Enrutador` selecciona `analisis_individual`. 3. Se registra `herramienta_error` en `clasificar_resena` (`MODELO_NO_DISPONIBLE`). 4. `estado == "error_herramienta"`, `clasificaciones == []` y respuesta clara sin sentimiento inventado por Gemini. |
| **Resultado observado** | **Automatizada (`ClienteGuion` + `servicio_sin_modelo`):** `APROBADO` en `tests/agente/test_herramientas.py`, `test_tool_use.py`, `test_especialistas.py`, `test_orquestador.py` y `test_api_agente.py` (incluyendo bloqueo determinista cuando el LLM intenta estimar `98 %` / `99 %`). **Funcional real (CLI + Gemini):** ejecutado el `2026-12-07T17:28:17Z` (exit code `1`, sin código HTTP por ser CLI); el script inyectó correctamente `Clasificador ML listo: False` sin alterar el modelo real, pero Gemini devolvió `código 503: high demand` en la etapa del Router (`estado="error_llm"`, `especialista="ninguno"`) antes de alcanzar el intento de `clasificar_resena`. Salida completa y traza conservadas. |
| **Estado** | **Offline (`ClienteGuion`):** `aprobado` · **Gemini real (CLI):** `pendiente` *(bloqueo temporal 503 del proveedor)* |
| **Identificador de ejecución** | `ag-20261207-172817-8238d1` *(registro CLI; no aplica código HTTP)* |
| **Referencia a la evidencia** | [`evidencias/CP-05/evidencia.md`](./evidencias/CP-05/evidencia.md) · [`registro_cli_completo.txt`](./evidencias/CP-05/registro_cli_completo.txt) · [`traza_real.json`](./evidencias/CP-05/traza_real.json) |

---

## 4. Pruebas adicionales (cobertura funcional, seguridad, límites y regresión)

| ID | Escenario | Objetivo | Modalidad | Resultado observado | Estado | ID de ejecución / Prueba | Evidencia |
|---|---|---|---|---|---|---|---|
| **CP-06** | Análisis grupal de 3 reseñas (`analisis_grupal`) | Enrutar a `analisis_grupal`, invocar `clasificar_lote_resenas` y verificar estadísticas deterministas en Python (`2` pos `66.67 %`, `1` neg `33.33 %`, media `0.975`). | Automatizada + Gemini real | Offline `APROBADO` (`test_herramientas.py`, `test_especialistas.py`, `test_orquestador.py`, `test_api_agente.py`). En Gemini real (`17:37:55Z`): `HTTP 502` (`503 high demand`), traza persistida (`logs` → `200`). Estadísticas directas verificadas en `ServicioModelo`. | Offline: `aprobado` · Real: `pendiente` | `ag-20261207-173755-21da9c` | [`evidencias/analisis_grupal/evidencia.md`](./evidencias/analisis_grupal/evidencia.md) |
| **CP-07** | Reseña sin palabras analizables (`"!!! 12345 ???"`) | Capturar `TextoSinContenido` en `clasificar_resena`, devolver `error_validacion` (`TEXTO_SIN_CONTENIDO`) sin inventar sentimiento. | Automatizada (`ClienteGuion` + `ServicioModelo` real) | `APROBADO` en `tests/agente/test_herramientas.py` y `tests/agente/test_tool_use.py`. | `aprobado` *(offline)* | `pytest` (`test_herramientas.py`, `test_tool_use.py`) | Reporte `INFORME_PRUEBAS_FINALES.md` |
| **CP-08** | Lote mixto con reseña inválida | Clasificar las válidas con `ServicioModelo`, omitir la inválida y retornar `estado == "resultado_parcial"` con `omitidas`. | Automatizada (`ClienteGuion` + `ServicioModelo` real) | `APROBADO` en `tests/agente/test_herramientas.py`, `tests/agente/test_orquestador.py` y `frontend/src/test/Agente.test.jsx`. | `aprobado` *(offline)* | `pytest` + `vitest` | Reporte `INFORME_PRUEBAS_FINALES.md` |
| **CP-09** | Tope máximo de pasos, herramientas y llamadas LLM | Detener el bucle limpiamente al agotar `AGENT_MAX_STEPS`, `AGENT_MAX_TOOL_CALLS` o `AGENT_MAX_LLM_CALLS` devolviendo `estado == "limite_alcanzado"`. | Automatizada (`ClienteGuion`) | `APROBADO` en `tests/agente/test_tool_use.py`, `tests/agente/test_enrutador.py`, `tests/agente/test_orquestador.py` y `tests/agente/test_api_agente.py`. | `aprobado` *(offline)* | `pytest` | Reporte `INFORME_PRUEBAS_FINALES.md` |
| **CP-10** | Validación estricta HTTP (`422`) y `extra="forbid"` | Rechazar `solicitud` vacía, > 12 000 chars, tipo inválido o campos extra (`herramientas`, `simular_fallo`, `max_pasos`) con `HTTP 422` antes de invocar Gemini. | Automatizada (`TestClient`) | `APROBADO` (8 casos parametrizados en `tests/agente/test_api_agente.py`). Límite de 50 reseñas por lote validado en `ArgsClasificarLoteResenas` (`test_herramientas.py`). | `aprobado` *(offline)* | `pytest` (`test_api_agente.py`) | Reporte `INFORME_PRUEBAS_FINALES.md` |
| **CP-11** | Configuración sin `GEMINI_API_KEY` (`503`) | `GET /api/agent/status` reporta `agente_habilitado: false` y `api_key_configurada: false`; `POST /api/agent/consult` devuelve `HTTP 503`; el primer parcial sigue operativo. | Automatizada (`TestClient` + UI) | `APROBADO` en `tests/agente/test_api_agente.py`, `tests/agente/test_config_agente.py` y `frontend/src/test/Agente.test.jsx`. | `aprobado` *(offline)* | `pytest` + `vitest` | Reporte `INFORME_PRUEBAS_FINALES.md` |
| **CP-12** | Timeout / fallo del proveedor Gemini (`504` / `502`) y compatibilidad SDK `responseJsonSchema` | Verificar traducción de errores `400`/`401`/`404`/`429`/`503`/`504`, ausencia de `additional_properties` en payload real de `google-genai` (`httpx.MockTransport`), conservación de `extra="forbid"` y sanitización de secretos. | Automatizada (`httpx.MockTransport` + `TestClient` + UI) + Real (observado `503→502`) | `APROBADO` en `tests/agente/test_cliente_gemini.py` (`31 passed`), `tests/agente/test_api_agente.py` y `frontend/src/test/Agente.test.jsx` (`inicio_router` mostrado como `Iniciado`, nunca `Completado`). Confirmado también en vivo ante el `503` real de Gemini. | `aprobado` | `pytest` (`test_cliente_gemini.py`) + `vitest` + trazas `502` reales | `evidencias/CP-01/traza_real_intento_1.json` |
| **CP-13** | Evaluación masiva de exactitud del Enrutador | Batería masiva etiquetada sobre el Router (propuesta opcional de Fase 0; el archivo `tests/agente/casos_enrutador.json` no fue creado para evitar gasto masivo de cuota). | Funcional real (opcional) | No ejecutada deliberadamente para respetar el presupuesto máximo de 7 ejecuciones reales de Gemini. Cobertura unitaria del Enrutador verificada en `tests/agente/test_enrutador.py` (`12 passed`). | `pendiente` *(opcional, fuera del presupuesto inicial de 7 llamadas)* | `tests/agente/test_enrutador.py` | — |
| **CP-14** | Regresión integral del primer parcial | Conservar intactas las 234 pruebas previas, las 4 pestañas React y los endpoints originales (`/api/health`, `/api/predict`, `/api/predict/lote`, `/api/predict/archivo`, `/api/preprocess`, `/api/metrics`, `/api/history`, `/api/feedback`). | Automatizada + Verificación en vivo | `APROBADO`: `234 passed` (`tests/test_nlp.py`, `tests/test_preprocesador.py`, `tests/ml/`, `tests/api/test_api.py`), SHA-256 del modelo intacto, `GET /`, `/api/health`, `/api/metrics`, `/api/history`, `POST /api/preprocess` y `POST /api/predict` (`id=6`) devolviendo `HTTP 200` en `localhost:8001`. | `aprobado` | `pytest` + `POST /api/predict` (`id=6`) | [`evidencias/CP-01/prediccion_modelo_original.json`](./evidencias/CP-01/prediccion_modelo_original.json) |
| **CP-15** | Persistencia y auditoría de trazas (`/api/agent/logs`) | Persistir cada consulta HTTP en SQLite (`ejecuciones_agente`), recuperarla por `GET /api/agent/logs` y `GET /api/agent/logs/{id_ejecucion}` y sobrevivir reinicio de Docker (`./data:/app/data`). | Automatizada + Verificación en vivo | `APROBADO`: `5 passed` (`test_persistencia_trazas.py`) + verificación en vivo en `localhost:8001` tras `docker compose restart app` y tras el intento 4 de `CP-01B` (`14` registros persistidos intactos, incluyendo `ag-20261207-012611-ebe8cd` y `ag-20261207-183218-6dbcd6`, sin exponer secretos). | `aprobado` | `ag-20261207-012611-ebe8cd`, `ag-20261207-183218-6dbcd6`, etc. | [`evidencias/antecedente_real_sqlite/evidencia.md`](./evidencias/antecedente_real_sqlite/evidencia.md) |
| **CP-16** | Consulta histórica en SQLite (`consultar_historial_resenas`) | Enrutar `"Consulta las últimas cinco reseñas analizadas."` a `analisis_grupal`, leer SQLite en modo solo lectura y diferenciar registros históricos de clasificaciones nuevas. | Automatizada + Gemini real | Offline `APROBADO` (`test_herramientas.py`, `test_especialistas.py`, `test_orquestador.py`, `test_api_agente.py`, `Agente.test.jsx`). En Gemini real (`17:38:03Z`): `HTTP 502` (`503 high demand`), traza persistida (`logs` → `200`). | Offline: `aprobado` · Real: `pendiente` | `ag-20261207-173803-54de6b` | [`evidencias/consulta_historica/evidencia.md`](./evidencias/consulta_historica/evidencia.md) |

---

## 5. Mapa real de archivos de pruebas automatizadas

1. **Configuración y cliente Gemini (`tests/agente/`):**
   - `tests/agente/test_config_agente.py` (`23` pruebas)
   - `tests/agente/test_cliente_gemini.py` (`31` pruebas, incluyendo regresión del SDK real con `httpx.MockTransport` para `responseJsonSchema`, `extra="forbid"`, ausencia de `additional_properties`, errores HTTP `400`/`503` y preservación de `FunctionCall.id` / `FunctionResponse.id`)
2. **Patrón 1 — Tool Use (`tests/agente/`):**
   - `tests/agente/test_herramientas.py` y `tests/agente/test_tool_use.py` (`28` pruebas con `ServicioModelo` real)
3. **Patrón 7 — Router y especialistas (`tests/agente/`):**
   - `tests/agente/test_enrutador.py` (`12` pruebas)
   - `tests/agente/test_especialistas.py` (`7` pruebas con `ServicioModelo` real)
   - `tests/agente/test_orquestador.py` (`10` pruebas con `ServicioModelo` real)
4. **Integración FastAPI y persistencia SQLite (`tests/agente/`):**
   - `tests/agente/test_persistencia_trazas.py` (`5` pruebas)
   - `tests/agente/test_api_agente.py` (`16` pruebas con `TestClient` y `ServicioModelo` real)
5. **Regresión del primer parcial:**
   - `tests/api/test_api.py` (`21` pruebas)
   - `tests/test_nlp.py`, `tests/test_preprocesador.py`, `tests/ml/` (`213` pruebas)
6. **Frontend React (`frontend/`):**
   - `frontend/src/test/Agente.test.jsx` (`17` pruebas offline con Vitest + React Testing Library)

---

## 6. Formato estándar de evidencias reproducibles (PowerShell 5.1)

```powershell
# Helper UTF-8 seguro para PowerShell 5.1 (evita mojibake en tildes y eñes)
function Consultar-Agente($texto) {
    $body = @{ solicitud = $texto } | ConvertTo-Json -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
    $resp = Invoke-WebRequest -UseBasicParsing -Method Post `
        -Uri "http://localhost:8001/api/agent/consult" `
        -ContentType "application/json; charset=utf-8" `
        -Body $bytes
    [System.Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray()) | ConvertFrom-Json
}

# Consulta individual y recuperación de traza persistida
$res = Consultar-Agente "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'"
$id = $res.id_ejecucion
Invoke-RestMethod -Uri "http://localhost:8001/api/agent/logs/$id" | ConvertTo-Json -Depth 20

# Fallo inducido controlado (CP-05, solo vía CLI; no modifica artifacts/modelo_sentimientos.joblib)
docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza
```
