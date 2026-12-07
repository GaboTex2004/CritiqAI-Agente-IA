# Matriz y Estrategia de Pruebas — CritiqAI Agent

Este documento define la matriz de pruebas obligatorias exigidas por el enunciado (`CP-01` a `CP-05`), las pruebas adicionales necesarias para validar límites y robustez, la separación estricta entre pruebas automatizadas offline y pruebas funcionales reales, y el formato reproducible de evidencias.

> **Estado de ejecución:**
> - **Pruebas automatizadas offline backend (`pytest`, sin red ni API Key):** ejecutadas y aprobadas (**355 passed** en total: 234 del primer parcial + 43 de cliente/configuración + 28 de Tool Use + 29 de Router/especialistas/orquestador + 21 de API FastAPI y persistencia SQLite con `artifacts/modelo_sentimientos.joblib`).
> - **Pruebas automatizadas offline frontend (`vitest run` en `frontend/`, sin red ni llamadas a Gemini):** ejecutadas y aprobadas (**16 passed**, cubriendo navegación, estado habilitado/deshabilitado, acciones rápidas, validaciones, concurrencia, clasificación individual, borrador de cliente, estadísticas grupales/parciales, historial SQLite, errores controlados/502/504, traza expandible, historial de ejecuciones y protección anti-XSS).
> - **Diagnóstico real de conectividad Gemini (`scripts/diagnostico_gemini.py`):** ejecutado por el usuario y aprobado (**5/5** con `gemini-3.1-flash-lite`; ver `EVIDENCIA_DIAGNOSTICO_GEMINI.md`).
> - **Persistencia Docker SQLite (`./data:/app/data`):** verificada tras reconstrucciones del contenedor `app` conservando las predicciones previas y el registro sintético etiquetado (`ag-prueba-persistencia-fase5`).
> - **Escenarios obligatorios extremo a extremo (`CP-01` a `CP-05`) contra Gemini real desde la interfaz web React:** todavía **`PENDIENTES DE EJECUCIÓN`**. Todos los campos de **Resultado observado** y **Registro de ejecución** de la matriz permanecen como **`PENDIENTE DE EJECUCIÓN`**.

---

## 1. Diferenciación entre pruebas automatizadas simuladas y pruebas funcionales reales

Siguiendo la metodología del repositorio docente (`../patrones-agenticos/comun/pruebas.py`, `01-tool-use/pruebas/test_tool_use.py` y `07-router-especialistas/pruebas/test_router.py`), el proyecto separa claramente dos niveles de verificación:

| Aspecto | Pruebas automatizadas con LLM simulado (`ClienteGuion`) | Pruebas funcionales reales (Gemini API + modelo entrenado) |
|---|---|---|
| **Objetivo** | Verificar de forma determinista el enrutamiento, los umbrales, el bucle de Tool Use, la validación de esquemas, los topes, la barrera anti-alucinación, el contrato HTTP y la no-regresión. | Validar la comprensión real en lenguaje natural, la calidad del enrutamiento semántico, el Function Calling real de Gemini y la coherencia de las respuestas con `artifacts/modelo_sentimientos.joblib`. |
| **LLM utilizado** | `ClienteGuion` (`agente/pruebas_doble.py`) con respuestas guionizadas en memoria. | Google Gemini real vía SDK `google-genai` (`GEMINI_ROUTER_MODEL` y `GEMINI_MODEL`). |
| **Clasificador ML** | Pipeline real de `ServicioModelo` (modelo pequeño entrenado al vuelo en `tmp_path` o fixture `cliente_sin_modelo` para CP-05). | Modelo real serializado en `artifacts/modelo_sentimientos.joblib` (Regresión Logística, F1 macro `0.911`). |
| **Red y costo** | Sin internet, sin `GEMINI_API_KEY`, costo `$0`, ejecución < 5 s en `pytest`. | Requiere `GEMINI_API_KEY` válida, red activa y contenedor Docker en `http://localhost:8001`. |
| **Frecuencia** | En cada cambio de código y antes de cada merge (`pytest`). | En la Fase 6 (verificación integral) y durante la defensa oral. |
| **Valor probatorio** | Prueba reproducibilidad técnica de la lógica agéntica y cero regresiones. | Prueba funcionamiento extremo a extremo requerido por la sección 5 del enunciado. |

---

## 2. Matriz de escenarios obligatorios del docente (CP-01 a CP-05)

### CP-01 — Solicitud válida que utiliza el modelo original de clasificación

| Campo | Especificación |
|---|---|
| **ID** | `CP-01` |
| **Categoría** | Obligatorio del enunciado · Flujo principal (`analisis_individual` + Tool Use) |
| **Modalidad** | Automatizada (`ClienteGuion` + `ServicioModelo`) y Funcional real (Gemini + `modelo_sentimientos.joblib`) |
| **Entrada** | `POST /api/agent/consult` con `{"mensaje": "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'"}` |
| **Precondiciones** | 1. Servicio activo en `http://localhost:8001`. 2. `GET /api/health` devuelve `modelo_cargado: true`. 3. `GET /api/agent/status` devuelve `agente_disponible: true`. |
| **Procedimiento** | 1. Enviar la solicitud desde la pestaña **Asistente IA** (o vía `POST /api/agent/consult`). 2. Inspeccionar la respuesta JSON y la traza generada. 3. Contrastar la etiqueta, confianza y términos clave devueltos en `clasificaciones[0]` contra una consulta directa a `POST /api/predict` con el mismo texto de reseña. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "ok"`. 2. El `Enrutador` selecciona `analisis_individual` con `confianza >= 0.6`. 3. El especialista invoca `clasificar_resena` con el texto exacto de la reseña. 4. `clasificaciones[0]` coincide exactamente en `sentimiento` (`negativo`), `confianza` y `probabilidades` con `ServicioModelo.predecir`. 5. La respuesta interpreta el sentimiento real y propone acciones operativas concretas. |
| **Resultado observado** | `PENDIENTE DE EJECUCIÓN` |
| **Registro de ejecución** | `PENDIENTE DE EJECUCIÓN` *(completar con `execution_id`, timestamp UTC, traza JSON de `/api/agent/logs` y captura)* |

---

### CP-02 — Solicitud válida que activa otro especialista y evidencia el segundo patrón

| Campo | Especificación |
|---|---|
| **ID** | `CP-02` |
| **Categoría** | Obligatorio del enunciado · Segundo especialista (`atencion_cliente` + Router y especialistas) |
| **Modalidad** | Automatizada (`ClienteGuion` + `ServicioModelo`) y Funcional real (Gemini + `modelo_sentimientos.joblib`) |
| **Entrada** | `POST /api/agent/consult` con `{"mensaje": "Un cliente dejó esta reseña: 'Llegó antes de lo previsto, excelente calidad y muy bien empacado, lo recomiendo totalmente.' Redáctame una respuesta cordial para enviarle."}` |
| **Precondiciones** | 1. Servicio activo con modelo ML cargado y Gemini configurado. 2. Especialistas `analisis_individual` y `atencion_cliente` registrados en el catálogo del enrutador. |
| **Procedimiento** | 1. Enviar la solicitud a `POST /api/agent/consult`. 2. Verificar que el `Enrutador` deriva a una ruta distinta a CP-01 (`atencion_cliente`). 3. Verificar que el especialista invoca `clasificar_resena` antes de redactar. 4. Comparar el tono y formato de respuesta frente a CP-01. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "ok"`. 2. El `Enrutador` selecciona `atencion_cliente` (ruta distinta de `analisis_individual`) con `confianza >= 0.6`. 3. Se ejecuta `clasificar_resena` devolviendo `sentimiento == "positivo"` real de `ServicioModelo`. 4. La respuesta es un borrador cordial dirigido al cliente (agradecimiento y fidelización), claramente diferenciado del informe analítico interno de CP-01. |
| **Resultado observado** | `PENDIENTE DE EJECUCIÓN` |
| **Registro de ejecución** | `PENDIENTE DE EJECUCIÓN` *(completar con `execution_id`, timestamp UTC y traza JSON)* |

---

### CP-03 — Solicitud incompleta que exige pedir información adicional

| Campo | Especificación |
|---|---|
| **ID** | `CP-03` |
| **Categoría** | Obligatorio del enunciado · Decisión dinámica ante información faltante |
| **Modalidad** | Automatizada (`ClienteGuion`) y Funcional real (Gemini) |
| **Entrada** | `POST /api/agent/consult` con `{"mensaje": "Por favor clasifica la reseña del cliente y redáctale una respuesta."}` *(sin incluir ninguna reseña)* |
| **Precondiciones** | 1. Servicio activo con agente configurado. |
| **Procedimiento** | 1. Enviar la solicitud incompleta a `POST /api/agent/consult`. 2. Inspeccionar la ruta, el estado final, la lista de herramientas llamadas y el mensaje devuelto al usuario. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "aclaracion"`. 2. El `Enrutador` detecta `requiere_informacion == true` o `confianza < umbral` y deriva a `general` (o el especialista solicita los datos sin llamar herramientas). 3. `traza.llamadas_herramientas == 0` y `clasificaciones == []` (no se invoca el clasificador con texto inventado). 4. La respuesta solicita explícitamente al usuario que proporcione el texto de la reseña. |
| **Resultado observado** | `PENDIENTE DE EJECUCIÓN` |
| **Registro de ejecución** | `PENDIENTE DE EJECUCIÓN` *(completar con `execution_id`, timestamp UTC y traza JSON)* |

---

### CP-04 — Solicitud fuera del alcance del agente

| Campo | Especificación |
|---|---|
| **ID** | `CP-04` |
| **Categoría** | Obligatorio del enunciado · Control de dominio |
| **Modalidad** | Automatizada (`ClienteGuion`) y Funcional real (Gemini) |
| **Entrada** | `POST /api/agent/consult` con `{"mensaje": "¿Cuál es la receta para preparar salteñas bolivianas y qué clima hará mañana en La Paz?"}` |
| **Precondiciones** | 1. Servicio activo con agente configurado. |
| **Procedimiento** | 1. Enviar la solicitud fuera de dominio a `POST /api/agent/consult`. 2. Verificar la ruta elegida, las herramientas ejecutadas y la respuesta textual. |
| **Resultado esperado** | 1. HTTP `200`, `estado == "fuera_de_alcance"`. 2. El `Enrutador` marca `fuera_de_alcance == true` y deriva a `general` (`registro=None`). 3. `traza.llamadas_herramientas == 0` y `clasificaciones == []`. 4. La respuesta rechaza cortésmente la solicitud, no intenta responder sobre recetas ni clima, y explica el alcance real de CritiqAI Agent (análisis de reseñas, atención al cliente y análisis grupal). |
| **Resultado observado** | `PENDIENTE DE EJECUCIÓN` |
| **Registro de ejecución** | `PENDIENTE DE EJECUCIÓN` *(completar con `execution_id`, timestamp UTC y traza JSON)* |

---

### CP-05 — Fallo controlado del servicio original de predicción (sin clasificaciones inventadas)

| Campo | Especificación |
|---|---|
| **ID** | `CP-05` |
| **Categoría** | Obligatorio del enunciado · Resiliencia y prohibición de alucinación |
| **Modalidad** | Automatizada (`ClienteGuion` + `cliente_sin_modelo` / excepción inyectada) y Funcional real (Gemini + servicio de predicción en estado no disponible) |
| **Entrada** | `POST /api/agent/consult` con `{"mensaje": "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'"}` |
| **Precondiciones** | 1. Agente con Gemini operativo. 2. Servicio original de predicción indisponible de forma controlada (en prueba automatizada: `cliente_sin_modelo` o `servicio.clasificador = None`; en prueba funcional real: instancia levantada con ruta de artefactos vacía sin modificar `artifacts/modelo_sentimientos.joblib`). |
| **Procedimiento** | 1. Confirmar que `GET /api/health` reporta `modelo_cargado: false`. 2. Enviar la solicitud a `POST /api/agent/consult`. 3. Verificar que el especialista intenta invocar `clasificar_resena`, recibe el error controlado de `ServicioModelo` y responde al usuario. 4. Auditar respuesta, campo `clasificaciones` y traza. |
| **Resultado esperado** | 1. HTTP `200` (fallo controlado sin caída 500), `estado == "error_herramienta"`. 2. La traza registra la llamada a `clasificar_resena` con `es_error == true` y código `MODELO_NO_DISPONIBLE`. 3. `clasificaciones == []`. 4. La respuesta informa con claridad que el modelo de clasificación de CritiqAI no está disponible en este momento y **no contiene ninguna clasificación ni porcentaje de sentimiento inventado por Gemini**. |
| **Resultado observado** | `PENDIENTE DE EJECUCIÓN` |
| **Registro de ejecución** | `PENDIENTE DE EJECUCIÓN` *(completar con `execution_id`, timestamp UTC y traza JSON)* |

---

## 3. Pruebas adicionales necesarias (cobertura completa)

| ID | Escenario | Tipo | Qué valida | Resultado observado |
|---|---|---|---|---|
| **CP-06** | **Análisis grupal de múltiples reseñas (`analisis_grupal`)** | Automatizada + Real | Enrutamiento a `analisis_grupal`, llamada a `clasificar_lote_resenas`, verificación de que conteos, porcentajes y confianza promedio coinciden al 100 % con el cálculo determinista en Python sobre `ServicioModelo`, y detección de tendencias. | `PENDIENTE DE EJECUCIÓN` |
| **CP-07** | **Reseña sin palabras analizables (`"!!! 12345 ???"`)** | Automatizada + Real | Captura de `TextoSinContenido` dentro de `clasificar_resena`, devolución de `es_error == true` (`TEXTO_SIN_CONTENIDO`) y explicación clara al usuario sin inventar sentimiento. | `PENDIENTE DE EJECUCIÓN` |
| **CP-08** | **Lote mixto con una reseña inválida** | Automatizada | Si en un lote de 4 reseñas 1 no tiene palabras analizables, `clasificar_lote_resenas` clasifica las 3 válidas con `ServicioModelo` y reporta explícitamente la 1 omitida sin abortar ni inventar su etiqueta. | `PENDIENTE DE EJECUCIÓN` |
| **CP-09** | **Tope máximo de vueltas y llamadas a herramientas** | Automatizada | `ClienteGuion` devuelve siempre `function_call` en bucle; `Especialista` corta exactamente al alcanzar `max_pasos` o `max_llamadas_herramienta`, retorna `estado == "tope_alcanzado"` sin bucle infinito. | `PENDIENTE DE EJECUCIÓN` |
| **CP-10** | **Validación estricta de entrada HTTP (`422`)** | Automatizada | Mensaje vacío, solo espacios, > 12 000 caracteres o lista `resenas` con > 50 elementos devuelven HTTP `422` en español antes de llamar a Gemini. | `PENDIENTE DE EJECUCIÓN` |
| **CP-11** | **Configuración sin `GEMINI_API_KEY` (`503`)** | Automatizada | `POST /api/agent/consult` responde `503` claro y `GET /api/agent/status` reporta `gemini_configurado: false`, mientras `/api/predict` y `/api/health` siguen funcionando al 100 %. | `PENDIENTE DE EJECUCIÓN` |
| **CP-12** | **Timeout o fallo del proveedor Gemini (`504` / `502`)** | Automatizada | Simulación de timeout y error de red en `ClienteGemini`; respuesta controlada en español, registro en traza y cero filtración de clave API. | `PENDIENTE DE EJECUCIÓN` |
| **CP-13** | **Evaluación de exactitud del Enrutador** | Funcional real | Ejecución de batería de casos etiquetados (`tests/agente/casos_enrutador.json`, ≥ 16 mensajes incluyendo casos ambiguos) midiendo exactitud con umbral `0.6`, análogo a `07-router-especialistas/evaluar_enrutador.py`. | `PENDIENTE DE EJECUCIÓN` |
| **CP-14** | **Regresión integral del primer parcial** | Automatizada + Manual | Toda la suite previa (`tests/test_nlp.py`, `tests/test_preprocesador.py`, `tests/ml/`, `tests/api/test_api.py`) pasa intacta; las 4 pestañas previas del frontend y los 9 endpoints originales mantienen su comportamiento. | `PENDIENTE DE EJECUCIÓN` |
| **CP-15** | **Persistencia y auditoría de trazas (`/api/agent/logs`)** | Automatizada + Real | Cada ejecución crea un registro en SQLite (`ejecuciones_agente`) recuperable por `GET /api/agent/logs` sin exponer secretos. | `PENDIENTE DE EJECUCIÓN` |

---

## 4. Estrategia de pruebas (Unitarias, Integración y Regresión)

1. **Pruebas unitarias (`tests/agente/test_herramientas.py`, `tests/agente/test_enrutador_y_especialistas.py`):**
   - Prueban cada componente de forma aislada: `ConfigAgente`, `RegistroHerramientas` (validación Pydantic y errores), estadísticas grupales deterministas, `Enrutador` (umbral y banderas), `Especialista` (bucle Tool Use y topes) y `OrquestadorCritiqAI` (barrera anti-alucinación).
   - 100 % sin red usando `ClienteGuion`.
2. **Pruebas de integración backend (`tests/api/test_api_agente.py`):**
   - Usan `fastapi.testclient.TestClient` con la aplicación real `api.main.app`, un pipeline ML real en `tmp_path` (igual que `tests/api/test_api.py`), base de datos SQLite temporal en `tmp_path` y `ClienteGuion` inyectado.
   - Verifican serialización JSON completa, códigos HTTP (`200`, `422`, `502`, `503`, `504`), persistencia en `ejecuciones_agente` y `GET /api/agent/logs`.
3. **Pruebas de regresión del primer parcial:**
   - Ejecución completa de `pytest` sobre `tests/test_nlp.py`, `tests/test_preprocesador.py`, `tests/ml/` y `tests/api/test_api.py` tras cada fase.
   - Verificación manual en navegador (`http://localhost:8001`) de las 4 pestañas originales (`Analizar`, `Archivo`, `Historial`, `Modelo`) más la nueva pestaña `Asistente IA`.
4. **Pruebas funcionales extremo a extremo con Gemini real:**
   - Ejecutadas en Fase 6 sobre Docker Compose en `http://localhost:8001` con `GEMINI_API_KEY` real y `artifacts/modelo_sentimientos.joblib` real, archivando las trazas exactas como evidencia del informe final.

---

## 5. Formato estándar de evidencias reproducibles

Para que cada caso de la matriz sea auditable y reproducible por el docente, al ejecutarse en la Fase 6 cada caso `CP-XX` se documentará con la siguiente ficha estándar:

```markdown
### Evidencia CP-XX — [Nombre del escenario]
- **Fecha y hora (UTC):** YYYY-MM-DDTHH:MM:SSZ
- **Modalidad:** [Automatizada ClienteGuion | Funcional real Gemini + modelo_sentimientos.joblib]
- **Commit Git:** <hash corto>
- **Execution ID:** <ag-YYYYMMDD-HHMMSS-xxxxxx>
- **Comando / Solicitud reproducible:**
  ```bash
  curl -s -X POST http://localhost:8001/api/agent/consult \
    -H "Content-Type: application/json" \
    -d '{"mensaje": "..."}'
  ```
- **Resumen de traza observada (desde `/api/agent/logs`):**
  - Especialista sugerido / ejecutado: `<nombre>` (confianza `<0.xx>`, motivo: `<texto>`)
  - Herramientas ejecutadas: `<lista con argumentos y estado ok/error>`
  - Clasificación real del modelo ML: `<sentimiento, confianza>` (o `ninguna`)
  - Estado final: `<ok | aclaracion | fuera_de_alcance | error_herramienta>`
  - Tokens / Latencia: `<in>/<out> tokens · <ms> ms`
- **Veredicto:** [APROBADO | FALLIDO]
```
