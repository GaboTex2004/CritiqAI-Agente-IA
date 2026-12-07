# Guía de Estudio Integral — CritiqAI Agent

> **Propósito:** Material estructurado de estudio desde fundamentos hasta la implementación exacta de **CritiqAI Agent**, diseñado tanto para repasar en formato preguntas/respuestas como para cargarlo como fuente limpia en **NotebookLM**.

---

## 1. Agentes de inteligencia artificial

Un **agente de inteligencia artificial** es un sistema de software en el que un modelo de lenguaje (LLM) decide dinámicamente qué pasos seguir durante la ejecución para cumplir un objetivo dentro de un dominio concreto: puede elegir una ruta especializada, pedir información faltante, invocar herramientas reales y usar los resultados observados para elaborar una respuesta verificable.

- **En CritiqAI Agent:** ante una solicitud en lenguaje natural sobre reseñas de clientes, el sistema no ejecuta un camino rígido. Primero decide qué especialista corresponde (o si debe pedir aclaración / rechazar fuera de alcance) y luego decide qué herramienta local necesita ejecutar antes de responder.
- **Autoevaluación rápida:** *¿Por qué CritiqAI del primer parcial no era un agente y CritiqAI Agent sí lo es?* Porque en el primer parcial el usuario elegía manualmente un formulario fijo que siempre ejecutaba el mismo endpoint; en CritiqAI Agent, el LLM decide en tiempo de ejecución la ruta y las herramientas a invocar según la intención y los resultados observados.

---

## 2. Modelos de lenguaje (LLM)

Un **modelo de lenguaje grande (LLM)** como **Google Gemini (`gemini-3.1-flash-lite`)** comprende y genera texto en lenguaje natural, extrae intenciones y produce salidas estructuradas en JSON. Sin embargo, es estocástico y **no conoce los datos internos locales ni los pesos del modelo supervisado entrenado en nuestro proyecto**.

- **En CritiqAI Agent:** se consume a través del SDK oficial `google-genai==3.7.0` encapsulado en `ClienteGemini` (`agente/cliente.py`), ofreciendo dos capacidades clave:
  1. `estructurado(esquema, ...)`: devuelve JSON validado contra un contrato Pydantic (`Ruta`).
  2. `completar(mensajes, herramientas=...)`: genera texto o emite solicitudes de herramientas (`function_call`).
- **Autoevaluación rápida:** *¿Qué tarea tiene estrictamente prohibida Gemini en CritiqAI Agent?* Clasificar sentimientos por su cuenta o inventar probabilidades/estadísticas sin ejecutar las herramientas locales.

---

## 3. Function Calling

**Function Calling** es el mecanismo del protocolo de Gemini que permite declarar funciones externas mediante un esquema JSON (`types.FunctionDeclaration`) para que el modelo, en lugar de responder directamente con texto, devuelva una solicitud estructurada (`function_call`) indicando el nombre de la función, sus argumentos y un identificador de llamada (`id`).

- **En CritiqAI Agent:**
  - `ClienteGemini._construir_config_generacion()` fija `automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)`, de modo que el SDK **nunca ejecuta código automáticamente**.
  - Al recibir un `function_call`, `agregar_turno_modelo()` preserva intacto el turno del modelo (`contenido_modelo` y `thought_signature`), Python ejecuta la herramienta y `construir_turno_resultados_herramientas()` devuelve un `FunctionResponse` conservando el mismo `id_llamada`.
- **Autoevaluación rápida:** *¿Por qué deshabilitamos `automatic_function_calling` en `google-genai`?* Para que nuestro código Python valide permisos y esquemas Pydantic, aplique presupuestos, capture fallos del modelo ML y registre cada evento en la traza.

---

## 4. Patrón 1: Tool Use (Uso de herramientas)

**Tool Use** es el patrón agéntico que cierra el ciclo completo:
`Solicitud → LLM (con declaraciones de herramientas) → function_call → Python valida y ejecuta herramienta real → function_response → LLM interpreta resultados → Respuesta final`.

- **En CritiqAI Agent (`agente/herramientas.py` y `agente/tool_use.py`):**
  - `Herramienta` separa la declaración JSON que ve Gemini de la función Python ejecutable.
  - `RegistroHerramientas` controla la autorización, valida argumentos con Pydantic (`extra="forbid"`) y convierte cualquier excepción en un resultado de error estructurado (`es_error=True`).
  - Las **3 herramientas reales** son:
    1. `clasificar_resena(texto)` → llama a `ServicioModelo.predecir(texto)`.
    2. `clasificar_lote_resenas(textos)` → llama a `ServicioModelo.predecir()` (1..50 reseñas) y calcula conteos, porcentajes y confianza media **en Python**.
    3. `consultar_historial_resenas(limite)` → lee solo lectura (1..50 registros) de SQLite (`db.database.obtener_historial`).
  - `EjecutorToolUse` implementa el bucle acotado y las salvaguardas anti-alucinación.
- **Autoevaluación rápida:** *¿Qué sucede en Tool Use si `ServicioModelo` no está cargado?* `RegistroHerramientas` devuelve `estado="error_modelo"` (`MODELO_NO_DISPONIBLE`) y `EjecutorToolUse._construir_resultado_final()` fuerza `estado="error_herramienta"`, `clasificaciones=[]` y un mensaje claro, bloqueando cualquier estimación inventada por Gemini.

---

## 5. Patrón 7: Router y especialistas

**Router y especialistas** divide un problema en dos etapas: primero un **Enrutador** rápido clasifica la intención del usuario sin responderle; luego deriva el trabajo a un **Especialista** con prompt dedicado y permisos acotados.

- **En CritiqAI Agent (`agente/enrutador.py` y `agente/especialistas.py`):**
  - `Enrutador.clasificar()` invoca `ClienteGemini.estructurado(Ruta, ..., temperatura=0.0)`.
  - El contrato `Ruta` (`extra="forbid"`) contiene: `especialista`, `confianza` (`0..1`), `motivo`, `requiere_aclaracion`, `pregunta_aclaracion`, `requiere_clasificacion` y `tipo_operacion`.
  - Se envía mediante `response_json_schema=Ruta.model_json_schema()` (nunca `response_schema`, evitando el error HTTP `400` de `additional_properties` en `google-genai`) y se valida estrictamente con `Ruta.model_validate_json()`.
  - Los **4 especialistas** y sus permisos (asignados vía `registro_base.subconjunto([...])`):
    - `analisis_individual` → `["clasificar_resena"]` (diagnóstico y acciones internas).
    - `atencion_cliente` → `["clasificar_resena"]` (borrador empático para el cliente).
    - `analisis_grupal` → `["clasificar_lote_resenas", "consultar_historial_resenas"]` (estadísticas de lote o historial).
    - `general` → `None` (aclaración, alcance y rechazo fuera de dominio, cero herramientas).
  - Si `confianza < 0.6` (`AGENT_ROUTER_CONFIDENCE_THRESHOLD`), `requiere_aclaracion=True` o `tipo_operacion="fuera_de_alcance"`, el sistema deriva a `general`.
- **Autoevaluación rápida:** *¿Por qué es mejor usar `Router y especialistas` que un solo prompt gigante con todas las herramientas?* Porque cada especialista tiene instrucciones más cortas y enfocadas, no se mezclan tonos (informe interno vs. mensaje al cliente) y `general` jamás puede disparar el clasificador por error.

---

## 6. Orquestación

La **orquestación** coordina ambos patrones en una única ejecución auditable y segura.

- **En CritiqAI Agent (`OrquestadorCritiqAI.atender()` en `agente/orquestador.py`):**
  1. Valida la solicitud (`1..12 000` caracteres).
  2. Crea una sola `TrazaEjecucion` y un solo `PresupuestoEjecucion`.
  3. Invoca el **Patrón 7** (`Enrutador.clasificar`) consumiendo 1 llamada del presupuesto compartido.
  4. Resuelve el destino de forma determinista (`_resolver_destino`) sin reglas de palabras clave.
  5. Ejecuta el especialista elegido, que internamente corre el **Patrón 1** (`EjecutorToolUse`) compartiendo el mismo presupuesto y traza.
  6. Consolida el estado final (`_mapear_estado_final`) y devuelve `RespuestaAgente`.
- **Ejemplo real verificado (`ag-20261207-012611-ebe8cd`):** Solicitud *"Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."* → Router elige `analisis_individual` (`confianza=1.0`) → Especialista solicita `clasificar_resena` → `ServicioModelo` devuelve `negativo` (`0.9747`) en `15.97 ms` → Gemini redacta diagnóstico y 3 acciones → traza guardada en SQLite (`3` llamadas LLM: `1` Router + `2` Especialista).

---

## 7. Clasificador de Regresión Logística (primer parcial)

El modelo del primer parcial es un `Pipeline` serializado de `scikit-learn` (`artifacts/modelo_sentimientos.joblib`, SHA-256 `AD703159...CAA9`) compuesto por:
1. `PreprocesadorNLP("stemming")`: limpieza preservando `ñ`, tokenización, eliminación de stopwords conservando negaciones/intensificadores y *stemming* Snowball en español.
2. `TfidfVectorizer`: unigramas y bigramas, `max_features=10000`, `sublinear_tf=True`.
3. `LogisticRegression(C=2.0)`: entrenada en 128 000 reseñas y evaluada en 32 000 de prueba (`amazon_reviews_multi_es`), logrando **F1 macro = 0,911**.

Además, `ServicioModelo._terminos_clave()` calcula `signo * coef_[i] * tfidf[i]` para devolver los hasta 8 términos más influyentes (aporte negativo hacia `negativo`, positivo hacia `positivo`). Su principal limitación es que es estrictamente **binario** (sin clase `neutral`) y solo para español.

---

## 8. Integración entre LLM y Machine Learning

La integración sigue un principio de **especialización complementaria**:
- **Machine Learning supervisado (Regresión Logística):** determinista, auditable, rápido (~15 ms), entrenado en el dominio real. Produce la verdad numérica (`sentimiento`, `confianza`, `probabilidades`, `terminos_clave`).
- **LLM (Gemini):** interpreta esa verdad numérica en contexto, entiende la intención del usuario, redacta recomendaciones o borradores y solicita aclaraciones cuando faltan datos.
- **Reutilización limpia:** `api/main.py` carga `ServicioModelo` una sola vez en `lifespan` y lo inyecta en `api/rutas_agente.py` (`configurar_servicio_agente`), evitando duplicar memoria o divergir del primer parcial.

---

## 9. Validaciones

El sistema aplica validación defensiva en cuatro capas:
1. **Entrada HTTP (`api/esquemas_agente.py`):** `ConsultaAgenteEntrada` con `extra="forbid"` (`1..12 000` chars). Bloquea cualquier intento de enviar `herramientas`, `max_pasos` o `simular_fallo` por HTTP (`422`).
2. **Salida del Router (`agente/enrutador.py`):** `Ruta` con `extra="forbid"`, `Literal` cerrado y `confianza ∈ [0, 1]`.
3. **Argumentos de herramientas (`agente/herramientas.py`):** `ArgsClasificarResena` (`<= 5 000` chars), `ArgsClasificarLoteResenas` (`1..50` reseñas), `ArgsConsultarHistorial` (`1..50` registros) y captura de `TextoSinContenido`.
4. **Seguridad de datos y UI:** SQL parametrizado con `?` en `db/database.py`, etiquetas `<solicitud_usuario>` y `aviso_seguridad` contra *prompt injection*, sanitización de claves API (`sanitizar_mensaje_error`) y `TextoSeguro.jsx` sin `dangerouslySetInnerHTML` contra XSS.

---

## 10. Presupuestos y límites

Todos los límites provienen de `ConfigAgente` (`agente/config.py`) y se aplican **antes** de cada operación en `PresupuestoEjecucion`:
- `AGENT_MAX_STEPS = 5`: iteraciones máximas del bucle Tool Use.
- `AGENT_MAX_TOOL_CALLS = 6`: ejecuciones máximas de herramientas por consulta.
- `AGENT_MAX_LLM_CALLS = 6`: llamadas lógicas máximas acumuladas al LLM (incluye Router + turnos del especialista, sin reinicio).
- `AGENT_TIMEOUT_SECONDS = 60`: tiempo límite por solicitud individual a Gemini (`60 000 ms` en `HttpOptions`).
- `max_reintentos_http = 2`: límite separado para reintentos HTTP internos del SDK (distinto de `llamadas_llm` lógicas).
- `AGENT_ROUTER_CONFIDENCE_THRESHOLD = 0.6`: umbral mínimo de confianza del Router.

Si un límite se alcanza, la ejecución termina limpiamente con `estado="limite_alcanzado"` sin caer en bucles infinitos.

---

## 11. Trazabilidad

Cada consulta produce una `TrazaEjecucion` con `id_ejecucion` único (`ag-YYYYMMDD-HHMMSS-xxxxxx`), eventos ordenados (`inicio`, `solicitud_validada`, `inicio_router`, `resultado_router`, `especialista_seleccionado`, `inicio_especialista`, `llamada_llm`, `solicitud_herramienta`, `herramienta_ejecutada` / `herramienta_error` / `herramienta_rechazada`, `fin`), métricas de tokens/duración y persistencia atómica en SQLite (`ejecuciones_agente`, volumen `./data:/app/data`).

- **Consulta auditable:** endpoints de solo lectura `GET /api/agent/logs` y `GET /api/agent/logs/{id_ejecucion}`, más el panel **Proceso del agente** e **Historial de ejecuciones** en React.
- **No es razonamiento privado:** la traza almacena eventos verificables de decisión y ejecución, excluyendo explícitamente `thought`, `thought_signature` y credenciales.

---

## 12. Pruebas automatizadas y pruebas reales

El proyecto distingue tres niveles complementarios (inspirados en `../patrones-agenticos/comun/pruebas.py`):
1. **Pruebas automatizadas offline (`366` backend `pytest` + `17` frontend `vitest` = `383` aprobadas):** usan `ClienteGuion` (respuestas guionizadas) y `httpx.MockTransport` sobre `genai.Client` real (verificando que `responseJsonSchema` nunca emite `additional_properties` y que `FunctionCall.id` se correlaciona con `FunctionResponse.id`), combinados con `ServicioModelo` real (`artifacts/modelo_sentimientos.joblib`). No consumen cuota ni internet.
2. **Pruebas directas del modelo original:** contraste exacto de etiquetas, probabilidades y términos clave contra `POST /api/predict` y `ServicioModelo.predecir()`.
3. **Pruebas funcionales reales con Gemini API (`gemini-3.1-flash-lite`):**
   - Diagnóstico `scripts/diagnostico_gemini.py`: `5/5` aprobado.
   - `CP-01A` (`ag-20261207-012611-ebe8cd` y réplica `ag-20261207-012154-e961b1`): **Aprobado en Gemini real**, coincidencia 100 % exacta con Regresión Logística (`negativo`, `0.9747`, 8 términos clave).
   - `CP-01B` y `CP-02` a `CP-05` (más `CP-06` y `CP-16`): bloqueados temporalmente por error externo `HTTP 503 high demand` de Google y mantenidos transparentemente como **`PENDIENTE`** en vivo (aprobados en `pytest` offline), junto con el fallo inducido controlado `CP-05` vía CLI (`scripts/demo_agente.py --caso 7`) sin alterar el modelo original.
