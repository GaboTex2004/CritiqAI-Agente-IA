# Implementación de Integración FastAPI, Trazabilidad y Persistencia — CritiqAI Agent

**Fecha:** 2026-12-06  
**Rama:** `feature/trazas-validaciones`  
**Modelo ML original:** `artifacts/modelo_sentimientos.joblib` (SHA-256 `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9`, sin modificaciones)

---

## 1. Objetivo

Integrar el núcleo agéntico (`OrquestadorCritiqAI`, Patrón 7 Router y especialistas + Patrón 1 Tool Use) en la aplicación FastAPI existente de CritiqAI mediante un `APIRouter` dedicado (`/api/agent/*`), persistir las ejecuciones y trazas sanitizadas en SQLite (`ejecuciones_agente`) sobre un volumen persistente de Docker (`./data:/app/data`), y exponer contratos HTTP estables listos para ser consumidos por el frontend React en la siguiente fase.

> **Alcance:** La interfaz web React **no se modifica en esta fase** y queda pendiente para la Fase 6 (Integración Frontend).

---

## 2. Arquitectura de integración con FastAPI

- **Desacoplamiento por `APIRouter`:** Todas las rutas nuevas viven en `api/rutas_agente.py` (`prefix="/api/agent"`) y sus esquemas HTTP en `api/esquemas_agente.py`, montados en `api/main.py` antes de los archivos estáticos de `frontend/dist` sin modificar ninguno de los 9 endpoints del primer parcial.
- **Reutilización de `ServicioModelo`:** `api/main.py` inyecta su única instancia `servicio` mediante `configurar_servicio_agente(servicio)` y `Depends(obtener_servicio_modelo)`. No se carga una segunda copia del modelo entrenado.
- **Arranque resiliente sin `GEMINI_API_KEY`:** Ni el arranque (`lifespan`), ni `/api/health`, ni `/api/agent/status` realizan llamadas externas a Gemini. Si falta `GEMINI_API_KEY` o existe un error de configuración del agente, el proyecto base arranca normalmente y solo se deshabilitan las consultas del agente (`HTTP 503`).
- **Concurrencia y no bloqueo:** Los endpoints del agente están definidos como funciones síncronas `def` que FastAPI ejecuta en su threadpool de trabajo, evitando bloquear el event loop de asyncio con las llamadas HTTP síncronas de `google-genai` y SQLite. Cada llamada a `POST /api/agent/consult` crea su propio `ClienteGemini`, `PresupuestoEjecucion`, `TrazaEjecucion` e historial de mensajes, aislando completamente solicitudes concurrentes.

### Diagrama Mermaid del flujo completo

```mermaid
flowchart TD
    C["Cliente HTTP / PowerShell /<br/>Futuro Frontend React"] --> EP{"Endpoint /api/agent/*"}

    EP -->|GET /status| ST["agent_status()<br/>solo lectura de config local<br/>sin llamadas a Gemini"]
    EP -->|GET /logs y /logs/id| LG["agent_logs() / agent_log_detail()<br/>SQLite solo lectura parametrizado"]
    EP -->|POST /consult| VAL["ConsultaAgenteEntrada<br/>Pydantic extra=forbid<br/>1..12000 chars"]

    VAL -->|422 si inválida| C
    VAL --> CHK{"¿Agente habilitado<br/>y config válida?"}
    CHK -- No --> E503["HTTP 503<br/>Agente deshabilitado<br/>primer parcial intacto"]
    CHK -- Sí --> ORQ["OrquestadorCritiqAI<br/>instancia por solicitud<br/>PresupuestoEjecucion único"]

    ORQ --> RTR["Patrón 7 · Enrutador<br/>Gemini estructurado (Ruta)"]
    RTR --> ESP["Especialista autorizado<br/>subconjunto estricto de tools"]
    ESP --> TU["Patrón 1 · EjecutorToolUse<br/>ServicioModelo compartido / SQLite"]
    TU --> RESP["RespuestaAgente<br/>clasificaciones reales + traza sanitizada"]

    RESP --> DBW[("SQLite persistente<br/>./data/historial.db<br/>tabla ejecuciones_agente")]
    DBW -->|ok o advertencia explícita| HTTP["Respuesta JSON<br/>200 · 502 (Router/LLM) · 504 (Timeout)"]
    HTTP --> C
```

---

## 3. Endpoints implementados y contratos HTTP

| Método | Ruta | Entrada | Salida | Códigos HTTP |
|---|---|---|---|---|
| `GET` | `/api/agent/status` | — | `EstadoAgenteRespuesta` | `200` |
| `POST` | `/api/agent/consult` | `ConsultaAgenteEntrada` (`{"solicitud": "..."}`, `extra="forbid"`) | `RespuestaAgente` (reutilizado directamente de `agente/orquestador.py`) | `200`, `422`, `502`, `503`, `504` |
| `GET` | `/api/agent/logs` | Query: `limit` (`1..100`, defecto `20`), `offset` (`>=0`), `estado` (opcional), `especialista` (opcional) | `ListadoEjecucionesAgente` (resúmenes paginados sin `traza` completa) | `200`, `422`, `503` |
| `GET` | `/api/agent/logs/{id_ejecucion}` | Path: `id_ejecucion` | `DetalleEjecucionAgente` (detalle completo + `traza`) | `200`, `404`, `422`, `503` |

### Política de códigos HTTP en `POST /api/agent/consult`
- **`200 OK` (`RespuestaAgente`):** estados controlados `ok`, `requiere_aclaracion`, `fuera_de_alcance`, `resultado_parcial`, `sin_datos`, `error_herramienta` (fallo controlado de `ServicioModelo` sin clasificaciones inventadas), `limite_alcanzado` y `error_validacion`.
- **`422 Unprocessable Entity` (`Error`):** validación Pydantic de entrada (solicitud vacía, tipo incorrecto, > 12 000 caracteres o campos extra no autorizados como `herramientas`, `sistema`, `simular_fallo`).
- **`503 Service Unavailable` (`Error`):** `GEMINI_API_KEY` ausente o configuración del agente inválida.
- **`502 Bad Gateway` (`RespuestaAgente`):** fallo de Gemini (`error_llm` por cuota/autenticación/conexión/proveedor) o respuesta estructurada inválida del Router (`error_router`), conservando `id_ejecucion` y la traza persistida.
- **`504 Gateway Timeout` (`RespuestaAgente`):** tiempo de espera agotado al consultar Gemini (`error_llm`), conservando `id_ejecucion` y la traza persistida.

---

## 4. Estructura de `ejecuciones_agente` y persistencia en SQLite

Se añadió de forma idempotente la tabla `ejecuciones_agente` en `data/historial.db` (conservando intacta la tabla `predicciones` del primer parcial) junto con tres índices (`idx_ejecuciones_agente_fecha_inicio`, `idx_ejecuciones_agente_estado`, `idx_ejecuciones_agente_especialista`):

- **Identificación y tiempos:** `id_ejecucion` (`TEXT PRIMARY KEY`, previene duplicados), `fecha_inicio`, `fecha_fin`.
- **Decisión y respuesta:** `estado`, `solicitud`, `especialista`, `confianza_router`, `motivo_router`, `respuesta`, `borrador_respuesta_cliente`.
- **Evidencia estructurada JSON sanitizada:** `herramientas_ejecutadas_json`, `clasificaciones_json`, `estadisticas_json`, `registros_historial_json`, `errores_json`, `traza_json`.
- **Métricas cuantitativas:** `llamadas_llm`, `llamadas_router`, `herramientas_solicitadas`, `herramientas_ejecutadas`, `tokens_entrada`, `tokens_salida`, `duracion_ms`.

### Comportamiento ante errores de persistencia
- `guardar_ejecucion_agente` utiliza transacciones explícitas (`with closing(obtener_conexion(...)) as conn: with conn:`) y cierre garantizado de conexión; nunca produce escrituras parciales.
- Si el `id_ejecucion` ya existe, lanza `ErrorEjecucionDuplicada`.
- Si SQLite falla durante `POST /api/agent/consult`, el error **nunca se oculta ni se afirma que fue persistido**: se registra en el logger, se marca `metricas_ejecucion["traza_persistida"] = False` y se añade el aviso sanitizado a `respuesta.errores`.

---

## 5. Respaldo, migración y volumen persistente en Docker

Antes de añadir `- ./data:/app/data` en `compose.yaml`:
1. Se inspeccionó `/app/data/historial.db` en el contenedor activo (`1` registro histórico en `predicciones`, `id=1`) y se verificó que `data/historial.db` no existía aún en el host (sin conflicto de bases).
2. Se ejecutó un respaldo en línea consistente con la API oficial `sqlite3.Connection.backup()` hacia `data/backups/historial_pre_fase5.db` y se migró a `data/historial.db`.
3. Se excluyeron `*.db`, `*.db-wal`, `*.db-shm`, `*.db-journal`, `*.bak` y `data/backups/` en `.gitignore` y `.dockerignore` (verificado con `git check-ignore -v`).
4. Se verificó la persistencia real tras recrear el contenedor con `docker compose up -d --force-recreate app` (sin usar `down -v`): tanto el registro de prueba etiquetado (`ag-prueba-persistencia-fase5`) como la predicción histórica previa (`id=1`) se recuperaron íntegros.

---

## 6. Seguridad y aviso sobre control de acceso

- **Sanitización previa a respuesta y persistencia:** se redactan claves API (`GEMINI_API_KEY`, patrones `AIza...`, `key=...`, `x-goog-api-key`, `Authorization: Bearer`) y se excluyen `thought_signature`, `thought` y cabeceras sensibles.
- **SQL parametrizado:** todas las consultas en `db/database.py` utilizan placeholders `?` y los filtros HTTP (`estado`, `especialista`, `limit`, `offset`) se validan estrictamente con Pydantic/FastAPI.
- **Endpoints de solo lectura:** `/api/agent/logs` y `/api/agent/logs/{id}` no permiten modificar ni eliminar registros.
- **Sin fallo simulado en producción:** `ConsultaAgenteEntrada` usa `extra="forbid"`, bloqueando cualquier intento de inyectar herramientas, instrucciones o fallos simulados por HTTP.
- **Control de acceso (entorno académico local):** El proyecto base de CritiqAI no cuenta con autenticación de usuarios. Por tanto, los endpoints `/api/history` y `/api/agent/logs*` están destinados exclusivamente a demostración académica local (`http://localhost:8001`) y **no deben exponerse públicamente en internet sin añadir autenticación y autorización**.

---

## 7. Cumplimiento de requisitos del examen

Los nuevos endpoints y la tabla `ejecuciones_agente` satisfacen directamente el apartado 2 (*Integración*, *Límites y registro*) y el apartado 5 (*Pruebas y evidencias*) de `Enunciado_Parcial_Final_Agente_IA_Actualizado.pdf`:
- Exponen el agente desde la API web reutilizando el servicio original `ServicioModelo`.
- Persisten de forma duradera y consultable por ID (`GET /api/agent/logs/{id_ejecucion}`) la ruta seleccionada, herramientas ejecutadas, argumentos, resultados reales, errores y consumo para reproducir los escenarios `CP-01` a `CP-05`.

---

## 8. Resultados reales de las pruebas automatizadas (offline, sin red ni API Key)

Ejecutadas dentro del contenedor Python `3.11.18` con `GEMINI_API_KEY=` vacío y el modelo entrenado **real** `artifacts/modelo_sentimientos.joblib`:
- **Pruebas nuevas (`tests/agente/test_persistencia_trazas.py` + `tests/agente/test_api_agente.py`):** **`21 passed, 2 warnings in 9.84s`** (exit code `0`).
- **Suite completa de regresión (`pytest -q`):** **`355 passed, 2 warnings in 23.19s`** (exit code `0`: 234 primer parcial + 43 cliente Gemini + 28 Tool Use + 29 Router/Especialistas + 21 API/Persistencia).
- **Arranque sin `GEMINI_API_KEY`:** `/api/health` → `ok` (`modelo_cargado=True`), `/api/agent/status` → `agente_habilitado=False`, `/api/agent/consult` → `HTTP 503`.
- **Pruebas funcionales reales vía HTTP con Gemini (`Casos 1–6`):** **`PENDIENTES DE EJECUCIÓN MANUAL`** por el usuario.

---

## 9. Comandos PowerShell para probar los endpoints

```powershell
# 1. Consultar estado del agente (no llama a Gemini ni expone claves)
Invoke-RestMethod -Method Get -Uri "http://localhost:8001/api/agent/status" | ConvertTo-Json -Depth 10

# Helper para invocar POST /api/agent/consult con UTF-8 seguro en PowerShell 5.1:
function Consultar-Agente($texto) {
    $body = @{ solicitud = $texto } | ConvertTo-Json -Compress
    Invoke-RestMethod `
        -Method Post `
        -Uri "http://localhost:8001/api/agent/consult" `
        -ContentType "application/json; charset=utf-8" `
        -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
}

# Caso 1 — Análisis individual
$r1 = Consultar-Agente "Analiza esta reseña y dime qué debería mejorar: El producto llegó roto y nadie respondió mis mensajes."
$r1 | ConvertTo-Json -Depth 30

# Caso 2 — Atención al cliente
$r2 = Consultar-Agente "Un cliente escribió: El pedido llegó tarde y estoy decepcionado. Redacta una respuesta profesional para él."
$r2 | ConvertTo-Json -Depth 30

# Caso 3 — Análisis grupal
$r3 = Consultar-Agente "Analiza estas tres reseñas: Excelente producto; El pedido llegó roto; Muy buena atención."
$r3 | ConvertTo-Json -Depth 30

# Caso 4 — Consulta histórica
$r4 = Consultar-Agente "Consulta las últimas cinco reseñas analizadas."
$r4 | ConvertTo-Json -Depth 30

# Caso 5 — Solicitud incompleta
$r5 = Consultar-Agente "Quiero analizar una reseña."
$r5 | ConvertTo-Json -Depth 30

# Caso 6 — Fuera de alcance
$r6 = Consultar-Agente "Resuelve una ecuación matemática."
$r6 | ConvertTo-Json -Depth 30

# Caso 7 — Fallo controlado del clasificador (solo vía script explícito de diagnóstico, nunca en endpoint público)
docker compose exec app python scripts/demo_agente.py --caso 7 --json-traza

# Consultar listado paginado de trazas persistidas
Invoke-RestMethod -Uri "http://localhost:8001/api/agent/logs?limit=10" | ConvertTo-Json -Depth 30

# Consultar detalle completo de una ejecución específica
$id = $r1.id_ejecucion
Invoke-RestMethod -Uri "http://localhost:8001/api/agent/logs/$id" | ConvertTo-Json -Depth 30
```

---

## 10. Contratos disponibles para el Frontend React (Fase 6)

El frontend consumirá exclusivamente estos 4 endpoints relativos (`/api/agent/*`):
1. `GET /api/agent/status` → habilita/deshabilita la pestaña **Asistente IA** y muestra modelos/límites sin llamadas externas.
2. `POST /api/agent/consult` con `{"solicitud": "..."}` → recibe `RespuestaAgente` (`id_ejecucion`, `estado`, `especialista`, `confianza_router`, `motivo_router`, `respuesta`, `clasificaciones`, `estadisticas`, `borrador_respuesta_cliente`, `registros_historial`, `herramientas_ejecutadas`, `errores`, `traza`, `metricas_ejecucion`).
3. `GET /api/agent/logs?limit=20&offset=0&estado=...&especialista=...` → tabla paginada de historial de ejecuciones del agente.
4. `GET /api/agent/logs/{id_ejecucion}` → visor detallado de traza cronológica y evidencia real para la defensa.
