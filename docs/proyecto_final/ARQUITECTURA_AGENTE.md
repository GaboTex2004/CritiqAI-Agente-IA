# Arquitectura del Agente — CritiqAI Agent

Este documento define el diseño técnico de **CritiqAI Agent** integrado sobre la aplicación web CritiqAI existente, combinando el **Patrón 7 (Router y especialistas)** y el **Patrón 1 (Tool Use)** mediante el SDK oficial **Google Gen AI (`google-genai`)** sin frameworks agénticos externos.

---

## 1. Visión general de la arquitectura propuesta

La arquitectura conserva intactas las capas del primer parcial (`src/nlp/`, `src/models/`, `artifacts/`, `api/servicio.py`, endpoints base y vistas React previas) y añade un paquete modular `agente/` desacoplado de FastAPI, expuesto mediante un `APIRouter` dedicado (`/api/agent/*`) y una nueva pestaña en React (`Agente.jsx`).

```
Proyecto CritiqAI
├── agente/                          # Nuevo módulo agéntico (Python puro + google-genai + pydantic)
│   ├── __init__.py
│   ├── errores.py                   # Excepciones controladas del agente y sanitización de secretos
│   ├── config.py                    # Carga segura de variables de entorno (GEMINI_API_KEY, modelos, límites)
│   ├── cliente.py                   # ClienteGemini + tipos normalizados (RespuestaModelo, LlamadaHerramienta, UsoTokens)
│   ├── herramientas.py              # Herramienta, RegistroHerramientas y herramientas reales sobre ServicioModelo/SQLite
│   ├── tool_use.py                  # EjecutorToolUse reutilizable (Patrón 1: Tool Use, presupuestos y salvaguardas)
│   ├── enrutador.py                 # (Siguiente fase) Ruta (Pydantic) + Enrutador (llamada estructurada a Gemini)
│   ├── especialista.py              # (Siguiente fase) Especialista (envuelve EjecutorToolUse con prompt y subconjunto de tools)
│   ├── equipo.py                    # (Siguiente fase) Definición de los 4 especialistas
│   ├── orquestador.py               # (Siguiente fase) OrquestadorCritiqAI (clasificar -> derivar -> atender -> auditar)
│   ├── traza.py                     # PresupuestoEjecucion + TrazaEjecucion provisional en memoria (persistencia SQLite en fase posterior)
│   └── pruebas_doble.py             # ClienteGuion y helpers para pruebas offline (equivalente a comun/pruebas.py)
├── api/
│   ├── main.py                      # (Fase integración) Monta router_agente e inyecta la instancia `servicio` existente
│   ├── rutas_agente.py              # Endpoints /api/agent/consult, /api/agent/status, /api/agent/logs
│   └── esquemas_agente.py           # Contratos Pydantic HTTP de entrada, respuesta y trazas del agente
└── frontend/src/
    ├── api.js                       # Métodos consultarAgente, estadoAgente, trazasAgente
    ├── App.jsx                      # Agrega pestaña "Asistente IA" conservando las 4 pestañas originales
    └── componentes/Agente.jsx       # UI del agente con respuesta, evidencia del modelo ML y visor de traza
```

---

## 2. Diagramas de flujo y arquitectura

### 2.1 Flujo principal de ejecución (Patrón 7 + Patrón 1)

```mermaid
flowchart TD
    U["Usuario en Frontend React<br/>Pestaña Asistente IA"] -->|POST /api/agent/consult| API["FastAPI APIRouter<br/>Validación Pydantic"]
    API --> ORQ["OrquestadorCritiqAI"]
    ORQ --> ENR["Patrón 7 · Enrutador<br/>Gemini salida estructurada Ruta"]
    ENR --> R["Ruta(especialista, confianza, motivo,<br/>requiere_informacion, fuera_de_alcance)"]

    R --> D1{"fuera_de_alcance?"}
    D1 -- Sí --> G_OOS["Especialista: general<br/>sin herramientas · rechazo cortés"]
    D1 -- No --> D2{"requiere_informacion o<br/>confianza menor que umbral?"}
    D2 -- Sí --> G_INC["Especialista: general<br/>sin herramientas · pide datos faltantes"]
    D2 -- No --> D3{"especialista elegido"}

    D3 -- analisis_individual --> E1["Especialista: analisis_individual<br/>Tool: clasificar_resena"]
    D3 -- atencion_cliente --> E2["Especialista: atencion_cliente<br/>Tool: clasificar_resena"]
    D3 -- analisis_grupal --> E3["Especialista: analisis_grupal<br/>Tools: clasificar_lote_resenas,<br/>consultar_historial_resenas"]
    D3 -- general --> G_GEN["Especialista: general<br/>sin herramientas · ayuda de dominio"]

    E1 & E2 & E3 --> LOOP["Patrón 1 · Bucle Tool Use<br/>máx. pasos y máx. tool calls"]
    LOOP -->|function_call| REG["RegistroHerramientas<br/>valida esquema y ejecuta"]
    REG --> SRV["ServicioModelo original<br/>modelo_sentimientos.joblib"]
    REG --> DB_R[("SQLite lectura<br/>obtener_historial")]
    SRV -->|resultado real o error controlado| LOOP
    DB_R -->|registros reales| LOOP

    LOOP --> GUARD{"¿Falló herramienta<br/>de clasificación?"}
    GUARD -- Sí --> ERR["Estado: error_herramienta<br/>clasificaciones vacías · sin inventar"]
    GUARD -- No --> OK["Respuesta fundamentada +<br/>evidencia real del clasificador"]

    G_OOS & G_INC & G_GEN & ERR & OK --> LOG[("Registro TrazaEjecucion<br/>SQLite ejecuciones_agente")]
    LOG --> RESP["RespuestaAgente JSON<br/>respuesta + clasificaciones + traza"]
    RESP --> U
```

### 2.2 Diagrama de clases de `agente/`

```mermaid
classDiagram
    class OrquestadorCritiqAI {
        +enrutador: Enrutador
        +especialistas: dict
        +repositorio_trazas: RepositorioTrazas
        +atender(mensaje, resenas) ResultadoAtencion
    }
    class Enrutador {
        +cliente: ClienteBase
        +umbral: float
        +modelo: str
        +clasificar(mensaje, total_resenas) Ruta
        +es_confiable(ruta) bool
    }
    class Ruta {
        +especialista: Literal
        +confianza: float
        +motivo: str
        +requiere_informacion: bool
        +fuera_de_alcance: bool
    }
    class Especialista {
        +nombre: str
        +descripcion: str
        +instrucciones: str
        +modelo: str
        +registro: RegistroHerramientas
        +max_pasos: int
        +max_llamadas_herramienta: int
        +atender(mensaje, traza, indicacion) ResultadoEspecialista
    }
    class RegistroHerramientas {
        +a_declaraciones_gemini() list
        +ejecutar(nombre, argumentos) ResultadoEjecucionHerramienta
    }
    class Herramienta {
        +nombre: str
        +descripcion: str
        +esquema_parametros: type
        +funcion: Callable
        +ejecutar(argumentos) dict
    }
    class ClienteGemini {
        +config: ConfigAgente
        +completar(mensajes, sistema, herramientas, modelo) RespuestaModelo
        +estructurado(esquema, mensaje, sistema, modelo) BaseModel
    }
    class ServicioModelo {
        +listo: bool
        +predecir(texto) dict
        +predecir_lote(textos) dict
    }
    OrquestadorCritiqAI --> Enrutador
    OrquestadorCritiqAI --> Especialista
    Enrutador ..> Ruta
    Enrutador --> ClienteGemini
    Especialista --> ClienteGemini
    Especialista --> RegistroHerramientas
    RegistroHerramientas o-- Herramienta
    Herramienta ..> ServicioModelo : invoca modelo real
```

---

## 3. Responsabilidades de cada componente

| Componente | Archivo | Responsabilidad principal |
|---|---|---|
| `ConfigAgente` | `agente/config.py` | Carga y valida variables de entorno (`.env` opcional en desarrollo + entorno del contenedor), sin valores secretos hardcodeados y con límites numéricos acotados. |
| `ClienteGemini` | `agente/cliente.py` | Envoltura mínima sobre `google.genai.Client`. Aísla el SDK de Google y normaliza las respuestas en dataclasses internos (`RespuestaModelo`, `LlamadaHerramienta`, `UsoTokens`). Maneja timeouts y errores del proveedor (`ErrorClienteLLM`). |
| `Herramienta` / `RegistroHerramientas` | `agente/herramientas.py` | Define cada herramienta con nombre, descripción clara, **esquema Pydantic de argumentos** y función Python ejecutable. Valida los argumentos antes de invocar la función y captura excepciones en resultados estructurados (`es_error=True`, `codigo`, `mensaje`). |
| `Enrutador` / `Ruta` | `agente/enrutador.py` | Ejecuta una llamada estructurada (`response_schema=Ruta`) sobre el modelo rápido de Gemini para decidir dinámicamente el especialista, la confianza, el motivo y si faltan datos o la consulta está fuera de alcance. |
| `Especialista` | `agente/especialista.py` | Implementa el bucle de **Tool Use** para un área específica con su prompt de sistema, su subconjunto exclusivo de herramientas, su modelo asignado, límite de pasos (`max_pasos`) y límite total de llamadas a herramientas (`max_llamadas_herramienta`). |
| `equipo.py` | `agente/equipo.py` | Fábrica `crear_especialistas(...)` que ensambla los 4 especialistas (`analisis_individual`, `atencion_cliente`, `analisis_grupal`, `general`) con instrucciones breves, anti-alucinación y herramientas acotadas por área. |
| `OrquestadorCritiqAI` | `agente/orquestador.py` | Coordina el ciclo completo: inicializa `TrazaEjecucion`, invoca `Enrutador`, aplica reglas de derivación segura (`fuera_de_alcance`, `requiere_informacion`, `confianza < umbral`), invoca al `Especialista`, aplica la barrera anti-alucinación ante fallos del clasificador y persiste la traza. |
| `TrazaEjecucion` / `RepositorioTrazas` | `agente/traza.py` | Recolecta cada evento (ruta, llamadas a herramientas, argumentos, salidas/errores, tokens, latencias) y persiste un resumen auditable en SQLite (`ejecuciones_agente`). |
| `ClienteGuion` | `agente/pruebas_doble.py` | Doble de prueba determinista que implementa el mismo protocolo que `ClienteGemini` (`completar` y `estructurado`), permitiendo probar todos los escenarios y límites sin red ni cuota de API. |

---

## 4. Integración con `ServicioModelo` (modelo original)

El principio rector es **no duplicar ni reemplazar nunca el clasificador del primer parcial**:

1. **Inyección de la instancia existente:** `api/main.py` ya crea `servicio = ServicioModelo()` y ejecuta `servicio.cargar()` en `ciclo_de_vida` (`lifespan`). El router del agente recibe esa **misma instancia `servicio`** (vía inyección de dependencias de FastAPI o inicialización en `lifespan`), garantizando que:
   - El pipeline `artifacts/modelo_sentimientos.joblib` se carga **una sola vez** en memoria.
   - Si el modelo falla o se simula su indisponibilidad en pruebas (por ejemplo `servicio.clasificador = None`, análogo a `cliente_sin_modelo` en `tests/api/test_api.py`), el agente detecta el fallo en tiempo real y responde de forma controlada (CP-05).

2. **Herramientas concretas expuestas sobre `ServicioModelo` y `db`:**

| Herramienta | Especialistas con acceso | Esquema de argumentos (Pydantic) | Operación real ejecutada |
|---|---|---|---|
| `clasificar_resena` | `analisis_individual`, `atencion_cliente` | `texto: str` (1 a 5 000 caracteres, no vacío) | Verifica `servicio.listo` (si no, lanza `ServicioPrediccionNoDisponible`), llama `servicio.predecir(texto)` y devuelve `sentimiento`, `confianza`, `probabilidades`, `texto_procesado` y `terminos_clave`. |
| `clasificar_lote_resenas` | `analisis_grupal` | `textos: list[str]` (1 a 50 reseñas, cada una 1 a 5 000 caracteres) | Verifica `servicio.listo`, clasifica cada reseña vía `servicio.predecir(t)` (capturando `TextoSinContenido` individualmente para no abortar todo el lote por una línea vacía/inválida) y calcula **en Python** el resumen exacto: `total_recibidas`, `total_clasificadas`, `omitidas`, `positivas`, `negativas`, `porcentaje_positivo`, `porcentaje_negativo`, `confianza_promedio`, `terminos_positivos_frecuentes`, `terminos_negativos_frecuentes` y el detalle de `predicciones`. |
| `consultar_historial_resenas` | `analisis_grupal` | `limite: int` (1 a 50, por defecto 20) | Llama a `db.database.obtener_historial(limite)` (solo lectura) y calcula estadísticas exactas del historial reciente en Python para solicitudes que pregunten por tendencias sobre reseñas ya registradas. |

> **Nota sobre persistencia en tabla `predicciones`:** Para evitar contaminar el historial clásico del usuario durante reintentos o pruebas del agente, `clasificar_resena` y `clasificar_lote_resenas` invocan `ServicioModelo` en modo de inferencia pura; toda la evidencia del agente se persiste en su propia tabla auditable `ejecuciones_agente` (opcionalmente se puede ofrecer un flag explícito `guardar_en_historial: bool = False` si se deseara en el futuro, sin complicar la primera versión).

---

## 5. Contratos de API propuestos

Todos los endpoints nuevos vivirán bajo el prefijo `/api/agent` para mantener una separación limpia respecto a los endpoints del primer parcial.

### 5.1 `POST /api/agent/consult`

**Entrada (`ConsultaAgenteEntrada`):**
```json
{
  "mensaje": "Analiza esta reseña y dime qué acciones tomar: El producto llegó roto y nadie respondió mis mensajes.",
  "resenas": null
}
```
- `mensaje`: `str` obligatorio, `1..12000` caracteres (trim aplicado, no vacío).
- `resenas`: `Optional[List[str]]` opcional, hasta `50` reseñas (`1..5000` caracteres cada una). Si el usuario envía `resenas`, el orquestador las adjunta explícitamente al contexto del mensaje para que el enrutador y el especialista operen sobre ellas sin pérdida de formato.

**Salida (`RespuestaAgente`, HTTP `200`):**
```json
{
  "execution_id": "ag-20261206-143012-9f8a2c",
  "timestamp": "2026-12-06T18:30:12Z",
  "estado": "ok",
  "respuesta": "La reseña fue clasificada como NEGATIVA con 96.4 % de confianza...",
  "ruta": {
    "especialista_sugerido": "analisis_individual",
    "especialista_ejecutado": "analisis_individual",
    "confianza": 0.96,
    "motivo": "Solicitud de análisis e interpretación de una reseña individual",
    "requiere_informacion": false,
    "fuera_de_alcance": false,
    "delegacion_forzada": false
  },
  "clasificaciones": [
    {
      "texto": "El producto llegó roto y nadie respondió mis mensajes.",
      "sentimiento": "negativo",
      "confianza": 0.9642,
      "probabilidades": { "positivo": 0.0358, "negativo": 0.9642 },
      "terminos_clave": [
        { "termino": "rot", "aporte": -1.8421 },
        { "termino": "nadi", "aporte": -0.9210 }
      ]
    }
  ],
  "estadisticas_lote": null,
  "traza": {
    "modelo_router": "gemini-2.5-flash-lite",
    "modelo_especialista": "gemini-2.5-flash",
    "pasos": [
      {
        "orden": 1,
        "tipo": "enrutamiento",
        "detalle": "analisis_individual (confianza=0.96)",
        "duracion_ms": 420,
        "es_error": false
      },
      {
        "orden": 2,
        "tipo": "tool_call",
        "herramienta": "clasificar_resena",
        "argumentos": { "texto": "El producto llegó roto y nadie respondió mis mensajes." },
        "resultado_resumen": "sentimiento=negativo, confianza=0.9642",
        "duracion_ms": 14,
        "es_error": false
      }
    ],
    "llamadas_llm": 3,
    "llamadas_herramientas": 1,
    "tokens_entrada": 840,
    "tokens_salida": 215,
    "duracion_total_ms": 1850
  }
}
```

**Valores permitidos de `estado`:**
- `"ok"`: solicitud atendida exitosamente por el especialista.
- `"aclaracion"`: solicitud incompleta o ambigua; el agente pidió información adicional (CP-03).
- `"fuera_de_alcance"`: solicitud ajena al dominio; rechazada cortésmente (CP-04).
- `"error_herramienta"`: fallo controlado del servicio de predicción original; respuesta clara sin clasificaciones inventadas (CP-05).
- `"tope_alcanzado"`: se alcanzó el límite máximo de vueltas o herramientas.
- `"error_llm"`: error o timeout en la comunicación con Gemini (devuelve HTTP `502` o `504` con mensaje claro en español, o respuesta controlada con `estado="error_llm"`).

**Códigos HTTP:**
- `200`: respuesta controlada del agente (incluye `ok`, `aclaracion`, `fuera_de_alcance`, `error_herramienta`, `tope_alcanzado`).
- `422`: error de validación de entrada (mensaje vacío, demasiado largo, más de 50 reseñas, JSON mal formado).
- `503`: `GEMINI_API_KEY` no configurada en el entorno.
- `502` / `504`: fallo de conectividad o timeout agotado al contactar Gemini.

### 5.2 `GET /api/agent/status`

Devuelve el estado operativo del subsistema agéntico **sin exponer jamás la clave API**:
```json
{
  "agente_disponible": true,
  "gemini_configurado": true,
  "modelo_clasificador_listo": true,
  "modelo_clasificador": "Regresión Logística",
  "modelo_llm": "gemini-3.1-flash-lite",
  "modelo_router": "gemini-3.1-flash-lite",
  "umbral_enrutamiento": 0.6,
  "max_pasos": 5,
  "max_llamadas_herramienta": 6,
  "especialistas": ["analisis_individual", "atencion_cliente", "analisis_grupal", "general"]
}
```

### 5.3 `GET /api/agent/logs?limite=20`

Devuelve las últimas ejecuciones registradas en SQLite (`1 <= limite <= 100`) para auditoría, depuración y reproducción inmediata de evidencias durante la defensa.

---

## 6. Configuración de Gemini (`google-genai`)

### SDK oficial
- Paquete: **`google-genai`** (SDK oficial vigente de Google Gen AI para Python 3.11; reemplaza al antiguo `google-generativeai`).
- Uso principal:
  - `client = genai.Client(api_key=config.api_key)`
  - Salida estructurada (Enrutador): `client.models.generate_content(..., config=types.GenerateContentConfig(system_instruction=..., response_mime_type="application/json", response_schema=Ruta, temperature=0.0))`
  - Function Calling (Especialistas): `client.models.generate_content(..., config=types.GenerateContentConfig(system_instruction=..., tools=[types.Tool(function_declarations=...)], automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True), temperature=0.2))`
  - **Decisión clave de diseño:** se desactiva `automatic_function_calling` del SDK para que **nuestro código (`Especialista` + `RegistroHerramientas`) controle explícitamente cada llamada**, valide argumentos, aplique límites (`max_pasos`, `max_llamadas_herramienta`), capture errores del modelo ML y registre la traza exacta de cada paso — exactamente igual que en `01-tool-use` y `07-router-especialistas` del docente.

### Variables de entorno

| Variable | Obligatoria | Valor por defecto | Propósito |
|---|---|---|---|
| `GEMINI_API_KEY` | Sí (para uso real) | *(ninguno)* | Clave de autenticación de Google Gemini API. Nunca se versiona ni se expone. Si falta, solo se deshabilita el agente. |
| `GEMINI_MODEL` | No | `gemini-3.1-flash-lite` *(validado en diagnóstico real)* | Modelo estable configurable usado por los especialistas con herramientas. |
| `GEMINI_ROUTER_MODEL` | No | `gemini-3.1-flash-lite` *(validado en diagnóstico real)* | Modelo estable rápido y económico configurable para el `Enrutador` y el especialista `general`. |
| `AGENT_MAX_STEPS` | No | `5` | Máximo de iteraciones del bucle modelo ↔ herramientas dentro de un especialista. |
| `AGENT_MAX_TOOL_CALLS` | No | `6` | Máximo acumulado de ejecuciones de herramientas por consulta. |
| `AGENT_MAX_LLM_CALLS` | No | `6` | Máximo acumulado de solicitudes al LLM por consulta (incluye enrutador + turnos del especialista). |
| `AGENT_TIMEOUT_SECONDS` | No | `60` | Tiempo límite en segundos por llamada al modelo Gemini (convertido a milisegundos para `HttpOptions`). |
| `AGENT_ROUTER_CONFIDENCE_THRESHOLD` | No | `0.6` | Umbral mínimo de confianza `[0.0, 1.0]` para derivar a un especialista sin pedir aclaración. |

### Protección de credenciales
1. Añadir `.env` y `.env.*` (con excepción de `!.env.example`) a `.gitignore` y `.dockerignore` antes de crear cualquier archivo de entorno.
2. Incluir únicamente `.env.example` en el repositorio con placeholders (`GEMINI_API_KEY=tu_clave_aqui`).
3. Enmascarar o excluir `api_key` en `__repr__` de `ConfigAgente`, en logs de Python y en cualquier excepción devuelta al cliente HTTP.

---

## 7. Validaciones, límites y manejo de errores

### Validación de entradas y salidas
1. **Nivel HTTP (FastAPI / Pydantic):** rechaza `mensaje` vacío o > 12 000 caracteres, listas `resenas` con > 50 elementos o reseñas vacías / > 5 000 caracteres (`HTTP 422`).
2. **Nivel Enrutador:** valida la salida JSON de Gemini contra `Ruta` (Pydantic). Si falla el parseo o los valores violan restricciones (`confianza` fuera de `[0, 1]` o especialista desconocido), realiza a lo sumo 1 manejo controlado devolviendo una derivación segura a `general` o `error_llm`.
3. **Nivel Herramientas:** cada argumento devuelto por Gemini en `function_call` se valida contra su modelo Pydantic (`ArgsClasificarResena`, `ArgsClasificarLote`, `ArgsConsultarHistorial`) antes de ejecutar la función real. Argumentos inválidos se devuelven como observación de error controlada (`es_error=True`).

### Límites operativos
- `max_pasos = 5` por consulta (evita bucles infinitos de Tool Use).
- `max_llamadas_herramienta = 6` por consulta (acota cómputo y latencia incluso si Gemini emitiera múltiples `function_call` en un mismo turno).
- `max_llamadas_llm = 6` por consulta (límite global de solicitudes al LLM por consulta, incluyendo enrutador y turnos del especialista).
- `timeout = 60s` por llamada al cliente Gemini (configurado vía `types.HttpOptions(timeout=timeout_ms)` en `google-genai`, equivalente a `60_000` ms).

### Política de manejo de errores y barrera anti-alucinación

| Escenario de fallo | Detección | Comportamiento garantizado |
|---|---|---|
| **Modelo ML no cargado o fallo interno en `ServicioModelo` (CP-05)** | `not servicio.listo` o excepción en `servicio.predecir` / `predecir_lote` | `RegistroHerramientas` captura el error y devuelve `{"error": true, "codigo": "MODELO_NO_DISPONIBLE", "mensaje": ...}`. Además, el `OrquestadorCritiqAI` detecta `hubo_error_modelo=True` con `len(clasificaciones) == 0`, fija `estado="error_herramienta"`, deja `clasificaciones=[]` y garantiza una respuesta clara al usuario **sin ninguna clasificación inventada** (sobrescribiendo con mensaje seguro determinista si fuese necesario). |
| **Texto sin palabras analizables (`TextoSinContenido`)** | Excepción `TextoSinContenido` en `ServicioModelo` | Se devuelve como error de validación de herramienta (`codigo="TEXTO_SIN_CONTENIDO"`). El especialista informa claramente que la reseña no contiene palabras analizables (ej. solo números o signos) y pide una reseña válida. |
| **`GEMINI_API_KEY` ausente** | `ConfigAgente` al invocar `/api/agent/consult` | Devuelve `HTTP 503` con mensaje claro indicando que falta configurar `GEMINI_API_KEY`. Los endpoints del primer parcial (`/api/predict`, `/api/health`, etc.) siguen funcionando al 100 %. |
| **Timeout o fallo de red/cuota de Gemini (429/500/Timeout)** | Captura en `ClienteGemini` (`ErrorTimeoutLLM` / `ErrorProveedorLLM`) | Se registra el error en la traza y se devuelve `HTTP 504` (timeout) o `HTTP 502` (error del proveedor) con mensaje legible en español, sin filtrar trazas internas ni claves API. |
| **Tope de pasos o llamadas alcanzado** | Contadores en `Especialista` | Detiene el bucle limpiamente, fija `estado="tope_alcanzado"` y devuelve un mensaje claro sugiriendo acotar la solicitud. |

---

## 8. Estrategia de registro de ejecuciones (Observabilidad)

Para cumplir con *"Registrar la ruta seleccionada, las herramientas ejecutadas, sus resultados y los errores para reproducir la demostración"*, se combinan tres salidas coherentes a partir del mismo modelo `TrazaEjecucion`:

1. **Respuesta estructurada en API (`traza` dentro de `RespuestaAgente`):** permite que el frontend muestre en tiempo real (panel desplegable "Traza del agente") la ruta elegida, la confianza del enrutador, las herramientas ejecutadas con sus argumentos y resultados reales, y eventuales errores.
2. **Persistencia en SQLite (`data/historial.db`, nueva tabla `ejecuciones_agente`):**
   - Columnas: `id` (TEXT PK = `execution_id`), `timestamp` (TEXT UTC), `mensaje` (TEXT), `especialista_sugerido` (TEXT), `especialista_ejecutado` (TEXT), `confianza_router` (REAL), `motivo_router` (TEXT), `estado` (TEXT), `herramientas_json` (TEXT), `clasificaciones_json` (TEXT), `error` (TEXT nullable), `llamadas_llm` (INTEGER), `tokens_entrada` (INTEGER), `tokens_salida` (INTEGER), `duracion_ms` (INTEGER).
   - Consultable vía `GET /api/agent/logs` para evidenciar y exportar los 5 casos obligatorios (CP-01 a CP-05).
3. **Logging estándar de Python (`logging.getLogger("critiqai.agente")`):** emite logs estructurados por consola (visibles en `docker compose logs -f app`) con `execution_id`, ruta, herramientas, estado y errores, garantizando que **nunca** se imprima `GEMINI_API_KEY`.
