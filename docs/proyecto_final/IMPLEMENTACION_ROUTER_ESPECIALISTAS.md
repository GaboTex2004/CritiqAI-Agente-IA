# Implementación del Patrón 7: Router y Especialistas — CritiqAI Agent

**Fecha:** 2026-12-06  
**Rama:** `feature/router-especialistas`  
**Modelo ML original:** `artifacts/modelo_sentimientos.joblib` (Regresión Logística, SHA-256 verificado sin cambios)  
**SDK LLM:** `google-genai==3.7.0` (`gemini-3.1-flash-lite`, timeout `60 s`, `automatic_function_calling` deshabilitado)

---

## 1. Objetivo

Implementar el **Patrón 7 (Router y especialistas)** e integrarlo directamente con el **Patrón 1 (Tool Use)** dentro de un **único flujo de ejecución** (`OrquestadorCritiqAI`), logrando que:
- **Gemini (Router)** clasifique semánticamente la intención del usuario mediante salida estructurada (`Ruta`), sin reglas de palabras clave ni expresiones regulares.
- **Python (Orquestador)** valide la `Ruta`, aplique el umbral de confianza (`AGENT_ROUTER_CONFIDENCE_THRESHOLD=0.6`) y derive determinísticamente al especialista autorizado.
- **Cada Especialista** reciba únicamente su subconjunto de herramientas permitidas (`RegistroHerramientas.subconjunto()`) y reutilice `EjecutorToolUse` para ejecutar el clasificador real del primer parcial (`ServicioModelo`) o consultar el historial SQLite.

> **Estado de integración web:** Los endpoints HTTP de FastAPI (`/api/agent/*`), la persistencia definitiva de trazas en SQLite y la pestaña React **no forman parte de esta fase** y permanecen pendientes para las siguientes fases.

---

## 2. Referencia al Patrón 7 del docente (`../patrones-agenticos/07-router-especialistas`)

| Componente docente (`patrones-agenticos`) | Implementación en CritiqAI Agent | Qué se conserva / Qué se adapta |
|---|---|---|
| `enrutador.py` (`Ruta`, `Enrutador`, `umbral=0.6`) | `agente/enrutador.py` (`Ruta`, `Enrutador`, `umbral=0.6`) | Conserva clasificación semántica por salida estructurada sobre el catálogo de descripciones y validación de umbral. Se adapta a `ClienteGemini.estructurado()` con `Ruta` (`extra="forbid"`, `requiere_aclaracion`, `pregunta_aclaracion`, `requiere_clasificacion`, `tipo_operacion`) y presupuesto compartido. |
| `especialista.py` + `equipo_fibrasur.py` | `agente/especialistas.py` (`Especialista`, `crear_especialistas`) | Conserva prompts cortos e independientes por área y herramientas aisladas. Evita duplicar el bucle Tool Use delegando directamente en `EjecutorToolUse` y `RegistroHerramientas.subconjunto()`. |
| `mesa_de_ayuda.py` (`MesaDeAyuda`, `Atencion`) | `agente/orquestador.py` (`OrquestadorCritiqAI`, `RespuestaAgente`) | Conserva el patrón `clasificar -> derivar -> atender` en un único punto de entrada, añadiendo presupuesto compartido, salvaguardas anti-alucinación y contrato `RespuestaAgente` listo para FastAPI. |
| `pruebas/test_router.py` | `tests/agente/test_enrutador.py`, `test_especialistas.py`, `test_orquestador.py` | Pruebas 100 % offline con `ClienteGuion` integradas con el modelo real `artifacts/modelo_sentimientos.joblib`. |
| `main.py` | `scripts/demo_agente.py` | Demo ejecutable en terminal/Docker con 7 casos (incluyendo fallo inducido controlado del modelo en Caso 7) y `--json-traza`. |

---

## 3. Arquitectura implementada y separación de responsabilidades

### ¿Qué decide Gemini y qué controla Python?

| Decisión / Operación | Responsable | Mecanismo |
|---|---|---|
| Comprensión semántica de intención y selección de especialista | **Gemini (Router)** | `ClienteGemini.estructurado(Ruta, ...)` con `GEMINI_ROUTER_MODEL` (`temperature=0.0`). |
| Validación de `Ruta`, umbral de confianza y mapa de especialistas | **Python (`OrquestadorCritiqAI`)** | Validación Pydantic `extra="forbid"`, `confianza >= 0.6` y lookup determinista sobre `ESPECIALISTAS_AUTORIZADOS`. |
| Autorización de herramientas por especialista | **Python (`RegistroHerramientas`)** | `registro_base.subconjunto([...])`; la salida del Router nunca puede ampliar permisos. |
| Selección dinámica de herramienta dentro del especialista | **Gemini (Especialista)** | *Function Calling* manual (`automatic_function_calling=disable`). |
| Validación de argumentos y clasificación de sentimientos | **Python + `ServicioModelo`** | Esquemas Pydantic + modelo original `artifacts/modelo_sentimientos.joblib` + estadísticas deterministas en Python. |
| Presupuesto, topes, sanitización y barrera anti-alucinación | **Python (`PresupuestoEjecucion`, `EjecutorToolUse`, `OrquestadorCritiqAI`)** | Comprobación previa a cada llamada, sanitización de secretos y bloqueo determinista si falla el clasificador. |

---

## 4. Contrato estructurado `Ruta` (`agente/enrutador.py`)

```python
NombreEspecialista = Literal["analisis_individual", "atencion_cliente", "analisis_grupal", "general"]
TipoOperacion = Literal[
    "clasificacion_individual",
    "clasificacion_grupal",
    "consulta_historica",
    "aclaracion",
    "fuera_de_alcance",
]
```

Campos validados (`ConfigDict(extra="forbid")`):
- `especialista`: uno de los 4 especialistas autorizados.
- `confianza`: decimal en `[0.0, 1.0]`.
- `motivo`: justificación breve en una sola frase (`1..240` chars, sin razonamiento interno privado).
- `requiere_aclaracion`: `bool` (indica ausencia de reseña o datos indispensables).
- `pregunta_aclaracion`: `str | None` (reutilizada por `general` cuando es válida para evitar una llamada extra al LLM).
- `requiere_clasificacion`: `bool` (exige ejecución verificada del clasificador en `analisis_individual`, `atencion_cliente` y `clasificacion_grupal`).
- `tipo_operacion`: categoría operativa que guía la política determinista del orquestador.

---

## 5. Especialistas disponibles y matriz de autorización de herramientas

| Especialista | Responsabilidad | `clasificar_resena` | `clasificar_lote_resenas` | `consultar_historial_resenas` | Notas clave |
|---|---|---:|---:|---:|---|
| **`analisis_individual`** | Diagnóstico e interpretación de 1 reseña para mejoras internas del negocio. | **Sí** | No | No | Exige clasificación verificada; expone sentimiento, confianza, términos clave y acciones. |
| **`atencion_cliente`** | Clasificar 1 reseña y redactar borrador empático dirigido al cliente. | **Sí** | No | No | Misma herramienta que `analisis_individual`, instrucciones distintas; puebla `borrador_respuesta_cliente` solo si clasificó con éxito; no promete reembolsos ni envía mensajes. |
| **`analisis_grupal`** | Clasificar lotes (hasta 50) o resumir historial SQLite (hasta 50). | No | **Sí** | **Sí** | En `consulta_historica` no obliga a reclasificar; diferencia datos nuevos de históricos; estadísticas en Python. |
| **`general`** | Pedir información faltante, explicar alcance y rechazar fuera de dominio. | No | No | No | `registro=None`. Reutiliza `ruta.pregunta_aclaracion` cuando aplica para ahorrar 1 llamada LLM. |

---

## 6. Orquestador principal (`OrquestadorCritiqAI`), presupuesto compartido y manejo de errores

### Flujo unificado (Patrón 7 + Patrón 1)

```mermaid
flowchart TD
    U["Solicitud en lenguaje natural"] --> VAL["OrquestadorCritiqAI<br/>1) Valida entrada<br/>2) Crea PresupuestoEjecucion y TrazaEjecucion"]
    VAL --> BUD1{"¿Presupuesto LLM<br/>disponible?"}
    BUD1 -- No --> LIM["Estado: limite_alcanzado"]
    BUD1 -- Sí --> RTR["Patrón 7 · Enrutador<br/>ClienteGemini.estructurado(Ruta)<br/>consume 1 llamada LLM"]

    RTR --> ERR_R{"¿Error Router o<br/>error proveedor?"}
    ERR_R -- "Estructurado inválido" --> ER["Estado: error_router<br/>0 herramientas · sin fallback keywords"]
    ERR_R -- "Error API/Timeout/Key" --> EL["Estado: error_llm<br/>mensaje sanitizado"]
    ERR_R -- "OK" --> POL{"Política determinista<br/>sobre Ruta y umbral >= 0.6"}

    POL -- "fuera_de_alcance" --> GEN_OOS["Especialista: general<br/>sin herramientas"]
    POL -- "aclaracion o confianza < 0.6" --> GEN_INC["Especialista: general<br/>reutiliza pregunta_aclaracion<br/>o pregunta sin herramientas"]
    POL -- "especialista autorizado" --> ESP["Especialista elegido<br/>analisis_individual / atencion_cliente /<br/>analisis_grupal"]

    ESP --> TU["Patrón 1 · EjecutorToolUse<br/>comparte PresupuestoEjecucion y TrazaEjecucion<br/>subconjunto estricto de herramientas"]
    TU --> ML["ServicioModelo real<br/>artifacts/modelo_sentimientos.joblib"]
    TU --> DB[("SQLite solo lectura<br/>obtener_historial")]
    ML & DB --> TU

    TU & GEN_OOS & GEN_INC --> OUT["RespuestaAgente<br/>estado + clasificaciones verificadas +<br/>estadisticas + borrador + traza + metricas"]
```

### Presupuesto compartido (`PresupuestoEjecucion`)
- **Un único presupuesto por consulta:** `AGENT_MAX_LLM_CALLS = 6` incluye la llamada del Router (`llamadas_router = 1`) y las llamadas restantes del especialista (hasta `5`). Los contadores **nunca se reinician** al entrar al especialista.
- **Separación de llamadas lógicas vs reintentos HTTP internos:** `llamadas_llm` mide llamadas lógicas al cliente (`ClienteGemini`); los reintentos HTTP internos de transporte en el SDK están acotados a `max_reintentos_http = 2`. `AGENT_TIMEOUT_SECONDS = 60` es el tiempo límite **por solicitud individual al LLM**, no un límite global de duración de toda la conversación.

### Estados controlados de `RespuestaAgente`
`ok`, `requiere_aclaracion`, `fuera_de_alcance`, `resultado_parcial`, `sin_datos`, `error_router`, `error_llm`, `error_herramienta`, `error_validacion`, `limite_alcanzado`.

- Si el Router falla (`ErrorRespuestaEstructuradaLLM`), devuelve `error_router` **sin recurrir a palabras clave ni a un especialista aleatorio ni ejecutar herramientas**.
- Si `ServicioModelo` falla, devuelve `error_herramienta` con `clasificaciones = []` y `borrador_respuesta_cliente = None`, bloqueando cualquier intento del LLM de inventar sentimientos.
- Si existen clasificaciones válidas antes de un error parcial o en un lote mixto, conserva únicamente los resultados reales obtenidos (`resultado_parcial`).

---

## 7. Resultados reales de pruebas automatizadas (offline, sin red ni API Key)

Ejecutadas dentro del contenedor Python `3.11.18` (`google-genai==3.7.0`) con `GEMINI_API_KEY=` vacío y el modelo entrenado **real** `artifacts/modelo_sentimientos.joblib`:

- **Pruebas nuevas de esta fase (`test_enrutador.py`, `test_especialistas.py`, `test_orquestador.py`):**
  - **`29 passed, 1 warning in 5.06s`** (exit code `0`).
- **Suite completa de regresión (`pytest -q`):**
  - **`334 passed, 2 warnings in 20.48s`** (exit code `0`: 234 primer parcial + 43 cliente Gemini + 28 Tool Use + 29 Router/Especialistas/Orquestador).
- **Verificación del proyecto base en `http://localhost:8001`:**
  - `GET /api/health` → `estado="ok"`, `modelo_cargado=true`, `modelo="Regresión Logística"`.
  - `POST /api/predict` → predicción real operativa (`positivo`, `0.9991`).
  - SHA-256 de `artifacts/modelo_sentimientos.joblib` intacto (`AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9`).
- **Pruebas funcionales reales con Gemini (`scripts/demo_agente.py`, Casos 1–7):** **`PENDIENTES DE EJECUCIÓN MANUAL`** por el usuario.

---

## 8. Comandos PowerShell para demostración real de ambos patrones

```powershell
# Caso 1 — Análisis individual
docker compose exec app python scripts/demo_agente.py --caso 1

# Caso 2 — Atención al cliente
docker compose exec app python scripts/demo_agente.py --caso 2

# Caso 3 — Análisis grupal (3 reseñas)
docker compose exec app python scripts/demo_agente.py --caso 3

# Caso 4 — Consulta histórica (SQLite solo lectura)
docker compose exec app python scripts/demo_agente.py --caso 4

# Caso 5 — Solicitud incompleta (aclaración)
docker compose exec app python scripts/demo_agente.py --caso 5

# Caso 6 — Fuera de alcance
docker compose exec app python scripts/demo_agente.py --caso 6

# Caso 7 — Fallo controlado del clasificador (FALLO INDUCIDO DE PRUEBA por inyección; no altera el modelo)
docker compose exec app python scripts/demo_agente.py --caso 7 --json-traza

# Solicitud libre con traza JSON completa
docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: El envío fue rapidísimo." --json-traza
```

---

## 9. Limitaciones y pendientes

- **Pendiente de ejecución real manual:** Los 7 casos de `scripts/demo_agente.py` contra Gemini real aún no se han ejecutado para evitar consumir cuota automáticamente.
- **Pendiente para próximas fases:**
  1. Endpoints HTTP en FastAPI (`/api/agent/consult`, `/api/agent/status`, `/api/agent/logs`) reutilizando `OrquestadorCritiqAI` y `RespuestaAgente`.
  2. Persistencia definitiva de trazas en SQLite (`ejecuciones_agente`) y volumen persistente `./data:/app/data` en Docker.
  3. Pestaña **Asistente IA** en React + Vite y registro de evidencias reales `CP-01` a `CP-05`.
