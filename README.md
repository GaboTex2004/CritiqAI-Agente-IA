# CritiqAI Agent — Asistente inteligente para el análisis y gestión de reseñas

Aplicación web y agente de inteligencia artificial para el análisis operativo y la gestión asistida de reseñas de clientes en español, desarrollado para el proyecto final de **Tópicos y Programación Avanzada**.

**CritiqAI Agent** evoluciona la aplicación del primer parcial (**CritiqAI**, clasificador supervisado de sentimientos `positivo` / `negativo`) incorporando orquestación agéntica con **Google Gemini API** (`google-genai`) mediante el **Patrón 7 (Router y especialistas)** y el **Patrón 1 (Tool Use)**, reutilizando directamente el modelo original de Regresión Logística entrenado (`artifacts/modelo_sentimientos.joblib`) como fuente única de verdad para la clasificación.

| Capa | Tecnología | Ubicación |
|---|---|---|
| Pipeline NLP y ML (1.er parcial) | Python 3.11, NLTK (Snowball), spaCy, scikit-learn (TF-IDF + Regresión Logística) | `src/nlp/`, `src/models/`, `artifacts/` |
| Núcleo agéntico (Proyecto final) | Python 3.11, `google-genai==3.7.0`, Pydantic v2 (sin frameworks externos) | `agente/` |
| Backend REST | FastAPI, Uvicorn | `api/` (`main.py`, `rutas_agente.py`, `esquemas_agente.py`) |
| Persistencia local | SQLite (`predicciones` y `ejecuciones_agente`) | `db/database.py`, volumen `./data:/app/data` |
| Frontend web | React 18, Vite 5, Vitest | `frontend/` (`componentes/agente/`) |
| Despliegue reproducible | Docker Compose (imagen multi-etapa `critiqai:1.0`, puerto `8001`) | `Dockerfile`, `compose.yaml` |

---

## 1. Proyecto base y continuidad del primer parcial

Este repositorio individual extiende directamente el proyecto grupal del primer parcial sin reentrenar ni modificar el clasificador original:

- **Repositorio original del primer parcial:** <https://github.com/NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones>
- **Repositorio individual del proyecto final:** <https://github.com/GaboTex2004/CritiqAI-Agente-IA>
- **Commit base del primer parcial:** `dc75c8980794335330d54a0f13f904b5929ddcf7`
- **Video demostrativo del primer parcial:** <https://youtu.be/CrAsPT7CyQQ>
- **Modelo original reutilizado (sin cambios):** `artifacts/modelo_sentimientos.joblib` — Pipeline de `scikit-learn` (`PreprocesadorNLP("stemming")` → `TfidfVectorizer` unigramas/bigramas 10 000 términos → `LogisticRegression(C=2.0)`), evaluado en 32 000 reseñas de prueba de `amazon_reviews_multi_es` con **F1 macro = 0,911** (ver [`docs/informe_tecnico.md`](docs/informe_tecnico.md)).
  - **SHA-256 verificado:** `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9`
- **Autoría y atribución transparente:**
  - **Primer parcial (trabajo grupal, 50 commits hasta `dc75c898`):** desarrollado colaborativamente por **José (`NowIose`)** (Módulo 1 Datos/NLP, historial SQLite y feedback), **Gabriel (`GaboTex2004`)** (Módulo 2 Modelado, validación cruzada e inferencia) y **Santiago Arteaga (`santiagoarteaga0704`)** (Módulos 3 y 4 integración, FastAPI, React, Docker y documentación base). El detalle completo se conserva en [`CONTRIBUCIONES.md`](CONTRIBUCIONES.md).
  - **Proyecto final (desarrollo individual sobre `dc75c898`):** diseño, implementación, pruebas y documentación de **CritiqAI Agent** realizados por **Gabriel Choque (`GaboTex2004`)** a través de ramas incrementales integradas en `main` (`chore/configuracion-local`, `docs/diseno-agente`, `feature/cliente-gemini`, `feature/tool-use`, `feature/router-especialistas`, `feature/trazas-validaciones`, `feature/interfaz-agente`, `test/agente-ia` y `docs/entrega-final`).

---

## 2. Funcionalidades: primer parcial vs. proyecto final

### Funcionalidades originales conservadas (primer parcial)
- **Analizar una reseña:** clasificación binaria (`positivo` / `negativo`), probabilidades, términos clave influyentes y visualización paso a paso del preprocesamiento NLP.
- **Analizar un archivo:** procesamiento por lote de archivos `.txt` y `.csv` (hasta 500 reseñas / 1 MB) con exportación CSV enriquecida.
- **Historial de análisis:** registro persistente en SQLite (`predicciones`) y retroalimentación humana (`feedback`).
- **Cómo se entrenó:** panel de métricas, comparación de modelos, matriz de confusión y análisis de errores.

### Funcionalidades incorporadas en CritiqAI Agent (proyecto final)
- **Clasificación individual asistida e interpretación:** clasifica una reseña mediante `ServicioModelo`, interpreta sus términos clave y sugiere acciones concretas de mejora para el negocio.
- **Generación de borradores para atención al cliente:** clasifica la reseña real y redacta un borrador profesional y empático editable localmente (sin envío automático a clientes ni promesas no autorizadas).
- **Análisis grupal de múltiples reseñas:** procesa hasta 50 reseñas por consulta agéntica mediante `ServicioModelo` y calcula en Python (deterministamente) conteos, porcentajes, confianza media y reseñas omitidas, acompañados de gráfico de dona binario.
- **Consulta histórica en solo lectura:** consulta hasta 50 registros previos almacenados en SQLite (`predicciones`) diferenciando explícitamente datos históricos de clasificaciones nuevas.
- **Aclaración y control de dominio:** solicita información faltante ante peticiones incompletas (`requiere_aclaracion`) y rechaza temas ajenos al dominio (`fuera_de_alcance`) sin invocar herramientas ni inventar reseñas.
- **Trazabilidad y visualización de patrones agénticos:** registra cada ejecución HTTP en SQLite (`ejecuciones_agente`), expone `GET /api/agent/logs` y muestra en la interfaz React el panel expandible **Proceso del agente** identificando las etapas del Patrón 7 y del Patrón 1, junto con el **Historial de ejecuciones**.

---

## 3. Patrones agénticos implementados

Siguiendo la referencia académica del docente (<https://github.com/kenjikv/patrones-agenticos>) y sin frameworks agénticos externos (sin LangChain ni RAG), CritiqAI Agent combina dos patrones complementarios dentro de un mismo flujo (`OrquestadorCritiqAI`):

1. **Patrón 7 — Router y especialistas (`agente/enrutador.py`, `agente/especialistas.py`, `agente/orquestador.py`):** una llamada estructurada a Gemini (`response_json_schema`, contrato Pydantic `Ruta` con `extra="forbid"`) clasifica la intención semántica sin reglas de palabras clave, aplica el umbral de confianza (`0.6`) y deriva al especialista correspondiente.
2. **Patrón 1 — Tool Use (`agente/tool_use.py`, `agente/herramientas.py`, `agente/cliente.py`):** el especialista seleccionado decide dinámicamente qué herramienta autorizada invocar mediante *Function Calling* manual (`automatic_function_calling` deshabilitado); Python valida argumentos con Pydantic, ejecuta el clasificador original o SQLite, aplica límites compartidos y bloquea cualquier clasificación inventada si el modelo falla.

```mermaid
flowchart TD
    U["Usuario en React (Asistente IA)"] --> API["FastAPI POST /api/agent/consult"]
    API --> ORQ["OrquestadorCritiqAI (Presupuesto y Traza compartidos)"]
    ORQ --> RTR["Patron 7: Enrutador Gemini (salida estructurada Ruta)"]

    RTR --> D1{"fuera_de_alcance o requiere_aclaracion o confianza menor a 0.6?"}
    D1 -- Si --> GEN["Especialista: general (sin herramientas)"]
    D1 -- No --> ESP["Especialista autorizado: analisis_individual / atencion_cliente / analisis_grupal"]

    ESP --> TU["Patron 1: EjecutorToolUse (Function Calling manual)"]
    TU --> REG["RegistroHerramientas (validacion Pydantic y permisos)"]
    REG --> ML["ServicioModelo original (modelo_sentimientos.joblib)"]
    REG --> DB_R[("SQLite solo lectura (predicciones)")]
    ML --> TU
    DB_R --> TU

    TU --> RESP["RespuestaAgente + barrera anti-alucinacion"]
    GEN --> RESP
    RESP --> DB_W[("SQLite trazas sanitizadas (ejecuciones_agente)")]
    DB_W --> U
```

### Especialistas y herramientas autorizadas (principio de mínimo privilegio)

| Especialista | Responsabilidad | Herramientas autorizadas |
|---|---|---|
| `analisis_individual` | Clasifica 1 reseña real, interpreta términos clave y propone acciones internas. | `clasificar_resena` |
| `atencion_cliente` | Clasifica 1 reseña real y genera `borrador_respuesta_cliente` empático. | `clasificar_resena` |
| `analisis_grupal` | Analiza lotes de hasta 50 reseñas con estadísticas en Python o consulta historial SQLite. | `clasificar_lote_resenas`, `consultar_historial_resenas` |
| `general` | Pide información faltante, explica alcance de CritiqAI y rechaza fuera de dominio. | Ninguna (`registro=None`) |

---

## 4. Instalación y puesta en marcha (PowerShell)

Requisitos: **Docker Desktop** (recomendado para ejecución completa reproducible) o **Python 3.11 + Node.js 18+** para ejecución local. El modelo entrenado (`artifacts/modelo_sentimientos.joblib`) **ya está incluido en el repositorio**, por lo que **no es necesario volver a entrenarlo**.

### Opción recomendada: Docker Compose (todo en `http://localhost:8001`)

```powershell
# 1. Clonar el repositorio individual
git clone https://github.com/GaboTex2004/CritiqAI-Agente-IA.git
cd CritiqAI-Agente-IA

# 2. Crear el archivo local de configuración a partir de la plantilla
Copy-Item .env.example .env
```

Edita `.env` (excluido automáticamente por `.gitignore` y `.dockerignore`) y asigna tu clave personal de Google AI Studio en `GEMINI_API_KEY`. **Nunca subas `.env` ni compartas tu clave API.** Los valores predeterminados verificados del proyecto son:

```dotenv
GEMINI_API_KEY=<tu_clave_personal_de_google_ai_studio>
GEMINI_MODEL=gemini-3.1-flash-lite
GEMINI_ROUTER_MODEL=gemini-3.1-flash-lite
AGENT_MAX_STEPS=5
AGENT_MAX_TOOL_CALLS=6
AGENT_MAX_LLM_CALLS=6
AGENT_TIMEOUT_SECONDS=60
AGENT_ROUTER_CONFIDENCE_THRESHOLD=0.6
```

> Si `GEMINI_API_KEY` se deja vacía, CritiqAI arranca igualmente con todas las vistas y endpoints del primer parcial operativos y únicamente deshabilita las consultas del agente (`HTTP 503` controlado).

```powershell
# 3. Construir y levantar el servicio en http://localhost:8001
docker compose up -d --build app

# 4. Verificar que el contenedor esté activo y saludable
docker compose ps
```

Abre **<http://localhost:8001>** en el navegador (documentación interactiva OpenAPI en **<http://localhost:8001/docs>**).

### Opción alternativa: ejecución local sin Docker

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd frontend
npm ci
npm run build
cd ..

uvicorn api.main:app --port 8001
```

---

## 5. Uso de CritiqAI Agent

1. Abre **<http://localhost:8001>** y haz clic en la pestaña **Asistente IA**.
2. Comprueba en la barra superior que el asistente figura configurado (`Agente configurado (sin prueba de red)`) y que el clasificador original está disponible (`Regresión Logística`).
3. Selecciona una acción rápida o escribe una solicitud en lenguaje natural y pulsa **Consultar asistente** (o `Ctrl+Enter`). Expande **Proceso del agente** para inspeccionar la traza del Patrón 7 y del Patrón 1, o cambia a **Historial de ejecuciones** para consultar registros persistidos en SQLite.

### Ejemplos de solicitudes por especialista

| Objetivo / Especialista | Ejemplo de solicitud |
|---|---|
| Análisis individual (`analisis_individual`) | `Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'` |
| Atención al cliente (`atencion_cliente`) | `Un cliente dejó esta reseña: 'Llegó antes de lo previsto, excelente calidad y muy bien empacado, lo recomiendo totalmente.' Redáctame una respuesta cordial para enviarle.` |
| Análisis grupal (`analisis_grupal`) | `Analiza estas tres reseñas: Excelente producto; El pedido llegó roto; Muy buena atención.` |
| Consulta histórica (`analisis_grupal`) | `Consulta las últimas cinco reseñas analizadas.` |
| Solicitud incompleta (`general`) | `Por favor clasifica la reseña del cliente y redáctale una respuesta.` |
| Fuera de alcance (`general`) | `¿Cuál es la receta para preparar salteñas bolivianas y qué clima hará mañana en La Paz?` |

### Uso por PowerShell 5.1 (UTF-8 seguro) y scripts de diagnóstico

```powershell
# Consultar estado sin llamar a Gemini
Invoke-RestMethod -Uri "http://localhost:8001/api/agent/status" | ConvertTo-Json -Depth 10

# Enviar una consulta al agente preservando tildes y eñes
$body = @{ solicitud = "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes." } | ConvertTo-Json -Compress
$resp = Invoke-WebRequest -UseBasicParsing -Method Post `
  -Uri "http://localhost:8001/api/agent/consult" `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
[System.Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray()) | ConvertFrom-Json | ConvertTo-Json -Depth 15

# Diagnóstico de conectividad Gemini (sin alterar el clasificador)
docker compose exec app python scripts/diagnostico_gemini.py

# Demostración CLI de fallo inducido controlado del clasificador (CP-05; no altera artifacts/)
docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza
```

---

## 6. Endpoints de la API

### Endpoints del agente (proyecto final)

| Método | Ruta | Entrada / Parámetros | Respuesta y códigos HTTP |
|---|---|---|---|
| `GET` | `/api/agent/status` | — | `200`: `agente_habilitado`, `api_key_configurada`, `conectividad_gemini_verificada` (`false`), modelos, especialistas, herramientas y límites (sin llamadas a Gemini ni secretos). |
| `POST` | `/api/agent/consult` | `{"solicitud": "..."}` (`1..12 000` chars, `extra="forbid"`) | `200` (`RespuestaAgente`: `id_ejecucion`, `estado`, `especialista`, `respuesta`, `clasificaciones`, `estadisticas`, `borrador_respuesta_cliente`, `registros_historial`, `herramientas_ejecutadas`, `traza`, `metricas_ejecucion`), `422` (entrada/campos inválidos), `503` (sin API key o config inválida), `502` (`error_router` / `error_llm`), `504` (timeout). |
| `GET` | `/api/agent/logs` | Query: `limit` (`1..100`), `offset` (`>=0`), `estado`, `especialista` | `200`: listado paginado de solo lectura desde SQLite (`ejecuciones_agente`). |
| `GET` | `/api/agent/logs/{id_ejecucion}` | Path: `id_ejecucion` | `200`: detalle completo y traza sanitizada; `404` si no existe. |

### Endpoints originales conservados (primer parcial)

| Método | Ruta | Propósito |
|---|---|---|
| `GET` | `/api/health` | Estado del servicio y del modelo original cargado |
| `POST` | `/api/predict` | Clasificación individual (`{"texto": "..."}`) y registro en `predicciones` |
| `POST` | `/api/predict/lote` | Clasificación en lote hasta 500 reseñas (`{"textos": [...]}`) |
| `POST` | `/api/predict/archivo` | Clasificación de archivos `.txt` o `.csv` (máx. 1 MB) |
| `POST` | `/api/preprocess` | Inspección paso a paso del pipeline NLP |
| `GET` | `/api/metrics` | Métricas de evaluación, comparación de modelos y análisis de errores |
| `GET` / `DELETE` | `/api/history` | Consulta y limpieza del historial de predicciones directas |
| `POST` | `/api/feedback` | Registro de feedback humano (`acertado`) sobre una predicción |

---

## 7. Pruebas automatizadas y verificación

El proyecto separa estrictamente las **pruebas automatizadas offline** (`ClienteGuion` y `httpx.MockTransport` sobre `genai.Client` real, combinados con `ServicioModelo` real sin red ni cuota) de las **ejecuciones funcionales reales** contra Google Gemini API.

### Comandos reales de ejecución

```powershell
# Suite completa backend offline en contenedor Docker (sin consumir Gemini)
$pwdPath = (Get-Location).Path
docker run --rm -e GEMINI_API_KEY= `
  -v "${pwdPath}/tests:/app/tests:ro" `
  -v "${pwdPath}/pytest.ini:/app/pytest.ini:ro" `
  -v "${pwdPath}/agente:/app/agente:ro" `
  -v "${pwdPath}/api:/app/api:ro" `
  -v "${pwdPath}/db:/app/db:ro" `
  -v "${pwdPath}/artifacts:/app/artifacts:ro" `
  -v "${pwdPath}/data:/app/data:ro" `
  critiqai:1.0 pytest -q

# Suite offline y build de producción del frontend React
cd frontend
npm test
npm run build
cd ..
```

### Resultados más recientes verificados (Fase 7)

- **Backend (`pytest -q`):** **366 pruebas aprobadas, 0 fallidas** (`234` de regresión del primer parcial + `132` del agente: configuración, `ClienteGemini`/SDK `httpx.MockTransport`, Tool Use, Router, especialistas, orquestador, SQLite y FastAPI), en `26.58 s`.
- **Frontend (`npm test`):** **17 pruebas aprobadas, 0 fallidas** (`0` advertencias), en `30.62 s`.
- **Total pruebas automatizadas:** **383 pruebas aprobadas (0 fallidas)**.
- **Build de producción (`npm run build`):** exitoso en `1.60 s` (`0` credenciales en `frontend/dist/`).
- **Ejecuciones reales contra Gemini API:**
  - Diagnóstico de conectividad (`scripts/diagnostico_gemini.py`): **5/5 aprobadas** con `gemini-3.1-flash-lite`.
  - Antecedente real persistido en SQLite (`2026-12-07T01:21–01:26Z`): **2 ejecuciones exitosas (`ok`)** (`ag-20261207-012154-e961b1` y `ag-20261207-012611-ebe8cd`, `analisis_individual` + `clasificar_resena`) con coincidencia 100 % exacta frente a `ServicioModelo.predecir()` (`negativo`, `0.9747`, 8 términos clave).
  - Escenarios `CP-01` (entrada literal) a `CP-05`, `CP-06` y `CP-16` ejecutados el `2026-12-07` entre `17:28Z` y `18:09Z`: bloqueados temporalmente por error externo **`HTTP 503 high demand`** de Google en `gemini-3.1-flash-lite`; permanecen marcados como **`PENDIENTE`** en la matriz con todas sus trazas sanitizadas archivadas.

---

## 8. Documentación y evidencias del proyecto final

- [Informe técnico definitivo del examen](docs/proyecto_final/INFORME_TECNICO_FINAL.md)
- [Índice organizado de documentación (`docs/proyecto_final/`)](docs/proyecto_final/README.md)
- [Matriz de pruebas (`CP-01` a `CP-16`)](docs/proyecto_final/MATRIZ_PRUEBAS.md)
- [Informe de auditoría y pruebas finales (Fase 7)](docs/proyecto_final/INFORME_PRUEBAS_FINALES.md)
- [Matriz de cumplimiento del enunciado](docs/proyecto_final/MATRIZ_CUMPLIMIENTO_EXAMEN.md)
- [Evidencias sanitizadas por escenario (`evidencias/`)](docs/proyecto_final/evidencias/README.md)
- [Checklist de entrega final](docs/proyecto_final/CHECKLIST_ENTREGA.md)

---

## 9. Limitaciones conocidas

1. **Dependencia de disponibilidad externa de Gemini API:** la respuesta en vivo depende del servicio externo de Google y puede experimentar errores temporales `HTTP 503` por alta demanda (manejados de forma controlada sin inventar clasificaciones y persistidos en la traza).
2. **Clasificación binaria en español:** el modelo original solo predice `positivo` o `negativo` (no existe categoría `neutral`, ya que las reseñas de 3 estrellas fueron excluidas en el entrenamiento) y está entrenado exclusivamente sobre reseñas en español.
3. **Sin autenticación ni autorización:** heredado del proyecto base académico; los endpoints `/api/history` y `/api/agent/*` no deben exponerse públicamente en internet sin añadir control de acceso.
4. **Consultas independientes (sin memoria multi-turno):** cada envío a `POST /api/agent/consult` se procesa de forma autónoma para preservar auditabilidad y evitar deriva de contexto.
5. **Alcance acotado:** no incluye RAG externo, envío real de correos/mensajes a clientes ni reentrenamiento del clasificador base.
