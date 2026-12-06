# Implementación del Patrón 1: Tool Use — CritiqAI Agent

**Fecha:** 2026-12-06  
**Modelo ML original:** `artifacts/modelo_sentimientos.joblib` (Regresión Logística, SHA-256 verificado sin cambios)  
**SDK LLM:** `google-genai==3.7.0` (`automatic_function_calling` deshabilitado)

---

## 1. Objetivo del patrón

Implementar el **Patrón 1 (Tool Use)** para que Gemini decida dinámicamente, en tiempo de ejecución y mediante *Function Calling*, qué herramienta autorizada necesita invocar según la solicitud en lenguaje natural del usuario, delegando siempre la ejecución real a nuestro código Python sobre `ServicioModelo` y SQLite (`db/database.py`).

De esta manera, Gemini interpreta, explica y recomienda, pero **nunca sustituye al clasificador de sentimientos entrenado en el primer parcial ni realiza conteos estadísticos de memoria**.

---

## 2. Correspondencia con el ejemplo del docente (`../patrones-agenticos/01-tool-use`)

| Elemento del docente (`patrones-agenticos`) | Implementación en CritiqAI Agent | Adaptación realizada |
|---|---|---|
| `comun/herramientas.py` (`Herramienta`, `RegistroHerramientas`) | `agente/herramientas.py` (`Herramienta`, `RegistroHerramientas`, `ResultadoHerramienta`) | Separa contrato declarativo (`DeclaracionHerramienta`) de ejecución Python, añade validación estricta con Pydantic (`extra="forbid"`), lista blanca `autorizadas` + método `subconjunto()` para la futura fase de Router. |
| `01-tool-use/herramientas_viaje.py` (`crear_registro`) | `agente/herramientas.py` (`crear_registro_herramientas`) | Expone las 3 herramientas reales de CritiqAI: `clasificar_resena`, `clasificar_lote_resenas` (con estadísticas deterministas en Python, análogo a `calcular`) y `consultar_historial_resenas` (solo lectura en SQLite). |
| `01-tool-use/asistente_viaje.py` (`AsistenteViaje`) | `agente/tool_use.py` (`EjecutorToolUse`, `ResultadoToolUse`) | Bucle acotado con soporte de múltiples llamadas por turno, preservación nativa del turno del modelo (`contenido_modelo`, `thought_signature`, `id`), presupuestos compartibles y barreras deterministas anti-alucinación. |
| `comun/traza.py` (`Traza`) | `agente/traza.py` (`TrazaEjecucion`, `EventoTraza`, `PresupuestoEjecucion`) | Traza estructurada en memoria y JSON-serializable, con sanitización de secretos y contadores compartibles entre Router y especialistas. |
| `01-tool-use/main.py` | `scripts/demo_tool_use.py` | Demo ejecutable en terminal / Docker Compose aceptando solicitudes en lenguaje natural o casos predefinidos (`--caso A..E`). |
| `01-tool-use/pruebas/test_tool_use.py` | `tests/agente/test_herramientas.py`, `tests/agente/test_tool_use.py` | Pruebas 100 % offline con `ClienteGuion` y el modelo entrenado real (`artifacts/modelo_sentimientos.joblib`). |

---

## 3. Componentes implementados

| Archivo | Componentes principales | Responsabilidad |
|---|---|---|
| `agente/traza.py` | `PresupuestoEjecucion`, `EventoTraza`, `TrazaEjecucion` | Contadores verificables y compartibles (`iteraciones`, `llamadas_llm`, `solicitudes_herramienta_recibidas`, `llamadas_herramienta_ejecutadas`) y registro estructurado sanitizado (sin credenciales ni pensamientos internos). |
| `agente/herramientas.py` | `Herramienta`, `RegistroHerramientas`, `ResultadoHerramienta`, `ArgsClasificarResena`, `ArgsClasificarLoteResenas`, `ArgsConsultarHistorial`, `crear_registro_herramientas` | Catálogo autorizado, generación de `DeclaracionHerramienta` para Gemini, validación Pydantic y ejecución controlada sobre `ServicioModelo` y `db/database.py`. |
| `agente/tool_use.py` | `EjecutorToolUse`, `ResultadoToolUse`, `PROMPT_SISTEMA_TOOL_USE` | Ciclo Tool Use reutilizable para futuros especialistas, soporte multi-llamada en el mismo turno, preservación de historial SDK y salvaguardas deterministas contra clasificaciones inventadas. |
| `scripts/demo_tool_use.py` | CLI ejecutable en Docker | Demostración real en terminal con Gemini + `ServicioModelo` real (solo por acción explícita del usuario). |

---

## 4. Diagrama Mermaid del flujo real de Tool Use

```mermaid
flowchart TD
    U["Solicitud del usuario<br/>(lenguaje natural)"] --> INIT["EjecutorToolUse<br/>Inicializa TrazaEjecucion y<br/>PresupuestoEjecucion"]
    INIT --> LIM1{"¿Quedan pasos y<br/>llamadas LLM?"}
    LIM1 -- No --> TOP1["Estado: limite_alcanzado<br/>sin ciclo infinito"]
    LIM1 -- Sí --> LLM["ClienteGemini.completar<br/>(automatic_function_calling=disable)<br/>+ declaraciones autorizadas"]

    LLM --> ERR_LLM{"¿Error proveedor<br/>Gemini?"}
    ERR_LLM -- Sí --> EP["Estado: error_proveedor<br/>error sanitizado"]
    ERR_LLM -- No --> PRES["agregar_turno_modelo()<br/>preserva contenido_modelo,<br/>thought_signature e id"]

    PRES --> DEC{"¿Gemini emitió<br/>function_call?"}
    DEC -- No --> GUARD["Salvaguardas deterministas Python<br/>bloquea clasificaciones inventadas<br/>si falló ServicioModelo"]
    GUARD --> FIN["ResultadoToolUse +<br/>TrazaEjecucion"]

    DEC -- Sí --> LOOP["Para cada llamada del turno"]
    LOOP --> LIM2{"¿Queda presupuesto<br/>de herramientas?"}
    LIM2 -- No --> TOP2["Estado: limite_alcanzado<br/>no ejecuta herramienta"]
    LIM2 -- Sí --> REG["RegistroHerramientas.ejecutar<br/>1) Autorización · 2) Pydantic"]

    REG --> EXEC["Ejecución real controlada:<br/>ServicioModelo / SQLite solo lectura"]
    EXEC --> PACK["construir_turno_resultados_herramientas()<br/>FunctionResponse + aviso_seguridad"]
    PACK --> LIM1
```

---

## 5. Contratos de las tres herramientas

| Herramienta | Argumentos (Pydantic `extra="forbid"`) | Operación real | Salida estructurada clave |
|---|---|---|---|
| **`clasificar_resena`** | `texto: str` (`1..5000` caracteres, no vacío) | Reutiliza `ServicioModelo.predecir(texto)` sobre `artifacts/modelo_sentimientos.joblib`. | `estado`, `texto`, `sentimiento` (`positivo` / `negativo`), `confianza`, `probabilidades`, `terminos_clave`, `texto_procesado`, `modelo`. |
| **`clasificar_lote_resenas`** | `textos: list[str]` (`1..50` reseñas; no altera `MAX_TEXTOS_POR_LOTE=500` del endpoint base) | Valida cada reseña individualmente, clasifica con `ServicioModelo.predecir()` y calcula estadísticas deterministas en Python. | `estado` (`exitosa` / `parcial`), `total_recibidas`, `total_procesadas`, `total_omitidas`, `conteos_por_sentimiento` (solo clases reales del modelo, sin `neutro`), `porcentajes_por_sentimiento`, `confianza_media`, `resultados`, `omitidas`. |
| **`consultar_historial_resenas`** | `limite: int` (`1..50`, defecto `10`) | Solo lectura sobre `db.database.obtener_historial(limite)` + verificación de conectividad SQLite. Nunca inserta, actualiza ni borra. | `estado` (`exitosa` / `sin_datos`), `origen="historial_sqlite"`, `son_predicciones_historicas=True`, `total_registros`, `resumen_historico`, `registros`. |

---

## 6. Reutilización del modelo original y salvaguardas anti-alucinación

- **Reutilización sin duplicación:** `crear_registro_herramientas(servicio)` recibe la instancia `ServicioModelo` ya cargada y reutiliza directamente `servicio.predecir(...)` y `api.esquemas._validar_texto`.
- **Prohibición determinista de resultados inventados:**
  1. `ResultadoToolUse.clasificaciones` solo se llena a partir de ejecuciones exitosas reales de `clasificar_resena` o `clasificar_lote_resenas` (`clasificacion_verificada == bool(clasificaciones)`).
  2. Si `ServicioModelo` no está cargado o lanza error, `RegistroHerramientas` devuelve `estado="error_modelo"` (`MODELO_NO_DISPONIBLE`) y `EjecutorToolUse` fuerza determinísticamente `estado="error_herramienta"`, `clasificaciones=[]` y mensaje claro de fallo **incluso si el LLM intentase estimar un sentimiento**.
  3. En lotes con reseñas inválidas se separa claramente: ejecución parcial (`parcial`), todas las reseñas inválidas (`error_validacion`, nunca confundido con fallo global) y fallo del modelo (`error_modelo`).
  4. **Resistencia a inyección de instrucciones (*prompt injection*):** los textos de reseñas e historial se tratan como datos no confiables (tanto en instrucciones como mediante `aviso_seguridad` en el `function_response`), y cualquier intento de invocar herramientas no autorizadas o inexistentes es bloqueado determinísticamente por `RegistroHerramientas`.

---

## 7. Validaciones, límites, errores y trazabilidad

- **Límites comprobados ANTES de cada operación (desde `ConfigAgente`):**
  - `AGENT_MAX_STEPS = 5` (iteraciones).
  - `AGENT_MAX_TOOL_CALLS = 6` (ejecuciones reales de herramientas, distinguidas de `solicitudes_herramienta_recibidas`).
  - `AGENT_MAX_LLM_CALLS = 6` (solicitudes acumuladas al LLM; `PresupuestoEjecucion` compartible con el futuro Router).
  - `AGENT_TIMEOUT_SECONDS = 60` (`60_000` ms en `ClienteGemini`).
- **Clasificación diferenciada de estados finales:** `ok`, `parcial`, `sin_datos`, `error_herramienta`, `error_validacion`, `error_proveedor`, `limite_alcanzado`.
- **Trazabilidad provisional (`TrazaEjecucion`):** registra en memoria `execution_id`, `timestamp_utc`, eventos ordenados (`inicio`, `llamada_llm`, `solicitud_herramienta`, `herramienta_ejecutada`, `herramienta_rechazada`, `herramienta_error`, `limite_alcanzado`, `error_proveedor`, `fin`), contadores, tokens y duración total, sanitizando todo valor para nunca exponer `GEMINI_API_KEY` ni razonamientos internos privados.

---

## 8. Resultados de pruebas automatizadas (offline, sin red ni API Key)

Ejecutadas dentro del contenedor Python `3.11.18` (`google-genai==3.7.0`) con `GEMINI_API_KEY=` vacío:

- **Pruebas nuevas de esta fase (`tests/agente/test_herramientas.py` y `tests/agente/test_tool_use.py`):**
  - **`28 passed, 1 warning in 6.63s`** (exit code `0`) — utilizando `ClienteGuion` y el modelo entrenado **real** `artifacts/modelo_sentimientos.joblib`.
- **Suite completa de regresión (`pytest -q`):**
  - **`305 passed, 2 warnings in 16.92s`** (exit code `0`) — 234 pruebas del primer parcial + 43 de `feature/cliente-gemini` + 28 de Tool Use.
- **Pruebas funcionales reales con Gemini:** **`PENDIENTES DE EJECUCIÓN MANUAL`** por el usuario mediante `scripts/demo_tool_use.py`.

---

## 9. Comandos PowerShell para demostraciones reales con Gemini

> Requieren tener el contenedor `app` en ejecución y `GEMINI_API_KEY` configurada en tu archivo `.env` local.

```powershell
# Caso A — Clasificación individual
docker compose exec app python scripts/demo_tool_use.py "Analiza esta reseña: El producto llegó roto y no funciona."

# Caso B — Clasificación grupal (3 reseñas)
docker compose exec app python scripts/demo_tool_use.py "Analiza estas tres reseñas: Excelente producto. El pedido llegó roto. Muy buena atención."

# Caso C — Atención al cliente
docker compose exec app python scripts/demo_tool_use.py "Analiza la reseña El pedido llegó tarde y redacta una respuesta para el cliente."

# Caso D — Consulta de historial (solo lectura en SQLite)
docker compose exec app python scripts/demo_tool_use.py "Consulta las últimas cinco reseñas analizadas."

# Caso E — Solicitud incompleta (debe pedir el texto faltante sin inventar)
docker compose exec app python scripts/demo_tool_use.py "Quiero analizar una reseña."
```

También se admite el atajo `--caso A|B|C|D|E` y la bandera opcional `--json-traza` para inspeccionar la traza estructurada completa.
