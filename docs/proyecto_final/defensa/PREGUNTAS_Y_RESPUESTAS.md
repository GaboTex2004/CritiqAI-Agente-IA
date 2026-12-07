# Banco de Preguntas y Respuestas para la Defensa — CritiqAI Agent

Respuestas breves, técnicas y directamente respaldadas por el código real del proyecto, organizadas por tema para repasar antes de la defensa oral de 2 minutos.

---

## 1. Conceptos fundamentales

### ¿Qué es un agente de inteligencia artificial?
Es un sistema donde un modelo de lenguaje decide dinámicamente qué acciones tomar en tiempo de ejecución —como elegir un flujo especializado, pedir información faltante o invocar herramientas externas— y usa los resultados observados para producir una respuesta verificable, en lugar de seguir un flujo rígido preprogramado.

### ¿Cuál es la diferencia entre un chatbot y un agente?
Un chatbot clásico solo conversa generando texto a partir de su entrenamiento. Un agente puede **decidir rutas**, **invocar herramientas reales** con argumentos estructurados (aquí nuestro clasificador supervisado y SQLite), **observar sus salidas o errores** y ajustar su respuesta final dentro de límites controlados.

### ¿Cuál es la diferencia entre el modelo de lenguaje y el modelo del primer parcial?
- **Modelo del primer parcial (`artifacts/modelo_sentimientos.joblib`):** Regresión Logística sobre TF-IDF, local, determinista (~15 ms), entrenado en 128 000 reseñas de Amazon en español (`F1 macro = 0.911`). Es la **única fuente de verdad** para clasificar sentimiento, probabilidades y términos clave.
- **Modelo de lenguaje (`gemini-3.1-flash-lite`):** modelo generativo remoto vía `google-genai` que comprende lenguaje natural, decide el especialista (Router), solicita herramientas (Tool Use) y redacta explicaciones o borradores. **Nunca** calcula el sentimiento.

### ¿Por qué este proyecto puede considerarse un agente?
Porque Gemini toma decisiones reales en dos niveles durante la ejecución: primero decide semánticamente qué especialista atiende o si faltan datos (`agente/enrutador.py`), y luego decide qué herramienta invocar y con qué argumentos (`agente/tool_use.py`), iterando sobre resultados reales de `ServicioModelo` o SQLite bajo presupuestos y trazabilidad (`OrquestadorCritiqAI`).

---

## 2. Tool Use (Patrón 1)

### ¿Qué es Tool Use?
Es el patrón agéntico donde el LLM recibe contratos declarativos de herramientas disponibles, solicita su ejecución con argumentos JSON estructurados y construye su respuesta final a partir de los resultados reales que le devuelve nuestro código.

### ¿Dónde está implementado?
En tres módulos principales:
- `agente/herramientas.py`: define `Herramienta`, `RegistroHerramientas` y las 3 herramientas reales (`crear_registro_herramientas`).
- `agente/tool_use.py`: implementa el bucle controlado `EjecutorToolUse.ejecutar()`.
- `agente/cliente.py`: gestiona *Function Calling* manual en `ClienteGemini.completar()` con `automatic_function_calling` deshabilitado.

### ¿Quién decide qué herramienta ejecutar?
**Gemini**, en tiempo de ejecución, analizando la solicitud del usuario, las instrucciones del especialista y únicamente las declaraciones de herramientas autorizadas para ese especialista.

### ¿Quién ejecuta realmente la herramienta?
**Nuestro código Python** (`RegistroHerramientas.ejecutar()` en `agente/herramientas.py`). El SDK tiene `automatic_function_calling` explícitamente desactivado (`agente/cliente.py`, línea 317) y `ClienteGemini` rechaza cualquier función Python ejecutable pasada directamente.

### ¿Cuáles son las tres herramientas disponibles?
Definidas en `crear_registro_herramientas()` (`agente/herramientas.py`, línea 599):
1. `clasificar_resena(texto)`: clasifica 1 reseña individual con `ServicioModelo.predecir()`.
2. `clasificar_lote_resenas(textos)`: clasifica entre 1 y 50 reseñas con `ServicioModelo.predecir()` y calcula en Python conteos, porcentajes y confianza media.
3. `consultar_historial_resenas(limite)`: lee en modo solo lectura hasta 50 registros previos desde SQLite (`db.database.obtener_historial`).

### ¿Qué ocurre cuando una herramienta falla?
`RegistroHerramientas.ejecutar()` captura la excepción sin derribar la API y devuelve un `ResultadoHerramienta` con `es_error=True` y código tipado (`MODELO_NO_DISPONIBLE`, `TEXTO_SIN_CONTENIDO`, `ERROR_BASE_DATOS`, `HERRAMIENTA_NO_AUTORIZADA`), registrando `herramienta_error` o `herramienta_rechazada` en la traza.

### ¿Cómo se evita que Gemini invente una clasificación?
Con una **doble barrera**: primero, reglas explícitas en los prompts y en `FunctionResponse`; segundo, **salvaguardas deterministas en Python** (`EjecutorToolUse._construir_resultado_final()`, `agente/tool_use.py`, líneas 470–519, y `OrquestadorCritiqAI._mapear_estado_final()`): si el modelo original falló o no se ejecutó una clasificación obligatoria, Python fuerza `estado="error_herramienta"`, `clasificaciones=[]`, `borrador_respuesta_cliente=None` y sobrescribe la respuesta con un mensaje seguro determinista.

### ¿Qué es Function Calling?
Es la capacidad del protocolo de Gemini (`types.FunctionDeclaration`, `function_call` y `function_response`) para que el modelo emita solicitudes estructuradas de funciones con nombre, argumentos JSON e identificador (`id`) en lugar de texto libre, y reciba de vuelta sus resultados en el siguiente turno del historial.

---

## 3. Router y especialistas (Patrón 7)

### ¿Qué es el Router?
Es un clasificador de intención previo (`Enrutador` en `agente/enrutador.py`) que realiza una sola llamada estructurada a Gemini (`temperatura=0.0`) para decidir qué especialista debe atender la consulta, con qué confianza y si faltan datos o está fuera de dominio, sin responder al usuario ni ejecutar herramientas.

### ¿Por qué utilizaste este patrón?
Porque dentro de la gestión de reseñas existen tareas con tono, reglas y permisos muy distintos (diagnóstico interno, redacción al cliente, estadística grupal/histórica y aclaración/rechazo). Separarlas mantiene prompts cortos, evita mezclar responsabilidades y restringe herramientas por principio de mínimo privilegio.

### ¿Cuáles son los cuatro especialistas?
Definidos en `crear_especialistas()` (`agente/especialistas.py`, línea 240):
1. `analisis_individual`: diagnostica una reseña y propone mejoras internas.
2. `atencion_cliente`: clasifica una reseña y redacta un borrador empático para el cliente.
3. `analisis_grupal`: analiza lotes (hasta 50 reseñas) o resume el historial SQLite.
4. `general`: solicita información faltante, explica el alcance y rechaza temas fuera de dominio.

### ¿Cómo se selecciona un especialista?
`Enrutador.clasificar()` invoca `ClienteGemini.estructurado(Ruta, ...)` usando `response_json_schema=Ruta.model_json_schema()`. Pydantic valida la salida estrictamente (`extra="forbid"`, `Literal` cerrado) y `OrquestadorCritiqAI._resolver_destino()` (`agente/orquestador.py`, línea 404) aplica de forma determinista el umbral y las banderas de `Ruta`.

### ¿La selección se basa en palabras clave?
**No.** Está prohibido usar `if palabra in texto` o expresiones regulares para enrutar. Toda la clasificación de intención es semántica mediante Gemini con salida estructurada `Ruta`; si el Router devuelve una salida inválida, el sistema retorna `error_router` (`HTTP 502`) sin fallback por palabras clave.

### ¿Qué ocurre si la confianza del Router es baja?
`Enrutador.es_confiable(ruta)` verifica `ruta.confianza >= 0.6` (`AGENT_ROUTER_CONFIDENCE_THRESHOLD`). Si es inferior a `0.6`, `OrquestadorCritiqAI._resolver_destino()` deriva automáticamente a `general` con estado `requiere_aclaracion` y cero herramientas ejecutadas.

### ¿Por qué dos especialistas pueden utilizar la misma herramienta?
`analisis_individual` y `atencion_cliente` usan `clasificar_resena` porque ambos necesitan el sentimiento real del modelo original, pero sus prompts y salidas son completamente distintos: uno produce análisis técnico interno (`borrador_respuesta_cliente=None`) y el otro redacta un borrador empático dirigido al cliente (`borrador_respuesta_cliente` editable).

### ¿Cómo se restringen las herramientas de cada especialista?
Mediante `registro_base.subconjunto([...])` (`RegistroHerramientas.subconjunto()`, `agente/herramientas.py`, línea 222) en `crear_especialistas()`. Cada especialista solo ve y puede ejecutar su subconjunto autorizado (`general` recibe `registro=None`); si Gemini llegara a solicitar otra herramienta, Python la bloquea con `HERRAMIENTA_NO_AUTORIZADA`.

---

## 4. Integración

### ¿Cómo trabajan juntos ambos patrones?
De forma **anidada en la misma consulta**: el **Patrón 7 (Router)** toma la decisión macro de *quién atiende* y qué herramientas quedan autorizadas; inmediatamente después, ese especialista ejecuta el **Patrón 1 (Tool Use)** para decidir *qué herramienta invocar* y razonar sobre la salida real del clasificador o SQLite, compartiendo un único presupuesto y una única traza.

### ¿Dónde interviene el orquestador?
En `OrquestadorCritiqAI.atender()` (`agente/orquestador.py`, línea 162): valida la entrada, crea `PresupuestoEjecucion` y `TrazaEjecucion`, invoca `Enrutador.clasificar()`, resuelve el destino con `_resolver_destino()`, delega en `especialista.atender()`, consolida el estado final con `_mapear_estado_final()` y devuelve `RespuestaAgente`.

### ¿Cuál es el caso de uso principal?
**Gestión inteligente de reseñas de clientes en español** desde CritiqAI: permitir que un responsable de producto o soporte analice una reseña, prepare una respuesta a un cliente, evalúe lotes de opiniones o consulte el historial previo desde una sola interfaz en lenguaje natural.

### ¿Qué recibe y qué devuelve el agente?
- **Recibe (`POST /api/agent/consult`):** `{"solicitud": "..."}` (`ConsultaAgenteEntrada`, `1..12 000` caracteres, `extra="forbid"`).
- **Devuelve (`RespuestaAgente`):** `id_ejecucion`, `estado`, `especialista`, `confianza_router`, `motivo_router`, `respuesta`, `clasificaciones` reales del modelo original, `estadisticas` deterministas, `borrador_respuesta_cliente`, `registros_historial`, `herramientas_ejecutadas`, `errores`, `traza` y `metricas_ejecucion`.

### ¿Por qué no utilizaste otro patrón?
Porque los demás patrones añadían complejidad innecesaria al dominio: no ejecutamos código arbitrario (CodeAct), no hacemos acciones destructivas como emitir reembolsos o enviar correos reales (Human-in-the-loop) y no necesitamos planificación multi-etapa compleja (Planning/Plan-and-Execute). Router + Tool Use resuelven el problema con claridad y bajo costo.

### ¿Por qué no utilizaste RAG?
Porque el ejemplo con RAG del enunciado es orientativo y CritiqAI no depende de manuales documentales externos: su fuente de verdad son el **clasificador supervisado entrenado del primer parcial** (`ServicioModelo`) y el **historial estructurado en SQLite**, accesibles de forma directa y exacta mediante *Tool Use*.

---

## 5. Validaciones y errores

### ¿Cómo limitas las llamadas a herramientas?
Mediante `PresupuestoEjecucion` (`agente/traza.py`, línea 73), inicializado desde `ConfigAgente`: `AGENT_MAX_TOOL_CALLS=6` ejecuciones máximas de herramientas por consulta, comprobado con `puede_ejecutar_herramienta()` **antes** de cada ejecución en `EjecutorToolUse.ejecutar()` (línea 270).

### ¿Cómo evitas ciclos infinitos?
Con tres topes complementarios verificados antes de cada paso en `PresupuestoEjecucion`: `AGENT_MAX_STEPS=5` iteraciones del bucle, `AGENT_MAX_LLM_CALLS=6` llamadas lógicas acumuladas al LLM (compartidas entre Router y especialista sin reinicio) y `AGENT_MAX_TOOL_CALLS=6`. Si alguno se agota, `_cerrar_por_limite()` corta limpiamente devolviendo `estado="limite_alcanzado"`.

### ¿Qué validaciones implementaste?
1. **HTTP (`api/esquemas_agente.py`):** `ConsultaAgenteEntrada` con `extra="forbid"` (`1..12 000` chars; rechaza campos extra con `422`).
2. **Router (`agente/enrutador.py`):** `Ruta` con `extra="forbid"`, `Literal` cerrado y `confianza` en `[0, 1]`.
3. **Herramientas (`agente/herramientas.py`):** `ArgsClasificarResena` (≤ `5 000` chars), `ArgsClasificarLoteResenas` (`1..50` reseñas), `ArgsConsultarHistorial` (`1..50` registros) y `TextoSinContenido`.
4. **Seguridad:** consultas SQL parametrizadas (`?`), renderizado React sin `dangerouslySetInnerHTML` (`TextoSeguro.jsx`) y sanitización de secretos (`sanitizar_mensaje_error`).

### ¿Qué ocurre si Gemini no está disponible?
- Si falta `GEMINI_API_KEY`: el primer parcial sigue operativo al 100 % y `POST /api/agent/consult` devuelve `HTTP 503` claro.
- Si Gemini falla por red, cuota o `503 high demand` o timeout (`60 s`): `ClienteGemini._traducir_error()` captura la excepción sin exponer secretos, `OrquestadorCritiqAI` fija `estado="error_llm"`, `especialista="ninguno"`, `clasificaciones=[]`, FastAPI persiste la traza y responde `HTTP 502` (o `504` por timeout).

### ¿Qué ocurre si el clasificador original falla?
`ServicioModelo.listo` es `False` (o lanza excepción) → `RegistroHerramientas` devuelve `error_modelo` (`MODELO_NO_DISPONIBLE`) → las salvaguardas deterministas fijan `estado="error_herramienta"`, `clasificaciones=[]`, `borrador_respuesta_cliente=None` y devuelven un aviso claro sin ninguna clasificación inventada (verificado en `pytest` y en `scripts/demo_agente.py --caso 7`).

### ¿Qué información se almacena en las trazas?
En `TrazaEjecucion` y en SQLite (`ejecuciones_agente`, `db/database.py`): `id_ejecucion`, timestamps UTC, solicitud sanitizada, especialista sugerido/ejecutado, confianza y motivo del Router, herramientas autorizadas/solicitadas/ejecutadas con argumentos y salidas reales, errores, tokens, duración y eventos cronológicos. Nunca se guardan claves API, cabeceras, `thought` ni `thought_signature`.

### ¿Cómo diferencias la confianza del Router de la confianza del clasificador?
La **confianza del Router** es un número autodeclarado por Gemini (`0.0–1.0`) que solo indica seguridad al elegir especialista (para aplicar el umbral `0.6`). La **confianza del clasificador** es la probabilidad real calculada por la Regresión Logística entrenada (`predict_proba`). En la interfaz React (`VisualizacionesAgente.jsx`) se muestran en tarjetas separadas con una nota explícita aclarando que no equivalen.

---

## 6. Pruebas y autoría

### ¿Cómo verificaste que utilizas realmente el modelo original?
De cuatro maneras: (1) `api/main.py` inyecta la única instancia `servicio` de `ServicioModelo` en `api/rutas_agente.py`; (2) el SHA-256 de `artifacts/modelo_sentimientos.joblib` sigue intacto (`AD703159...CAA9`); (3) las pruebas de `tests/agente/` ejecutan `ServicioModelo` real; y (4) las ejecuciones reales en SQLite (`ag-20261207-012611-ebe8cd` y `ag-20261207-012154-e961b1`) coinciden bit a bit con `ServicioModelo.predecir()` en sentimiento (`negativo`), confianza (`0.9747`), probabilidades (`0.9747 / 0.0253`) y los `8` términos clave.

### ¿Qué pruebas realizaste?
- **366 pruebas backend (`pytest` offline en Docker, `0` fallidas):** `234` de regresión del primer parcial + `132` del agente (configuración, `ClienteGemini` con `httpx.MockTransport` validando `responseJsonSchema` sin `additional_properties`, Tool Use, Router, especialistas, orquestador, SQLite y FastAPI).
- **17 pruebas frontend (`vitest run`, `0` fallidas)** + build de producción Vite (`1.60 s`).
- **Verificaciones reales:** diagnóstico Gemini (`5/5`), dos ejecuciones reales `ok` persistidas en SQLite (`CP-01A`) y pruebas en vivo de persistencia SQLite tras reinicio Docker y regresión de endpoints originales.

### ¿Cuál es la diferencia entre `ClienteGuion` y Gemini real?
`ClienteGuion` (`agente/pruebas_doble.py`, análogo a `patrones-agenticos/comun/pruebas.py`) es un doble determinista con respuestas guionizadas en memoria para probar lógica, límites, barreras anti-alucinación y contratos HTTP en `pytest` sin red ni cuota. **Gemini real** (`ClienteGemini` sobre `google-genai`) prueba comprensión semántica real, salida estructurada y *Function Calling* vivo. Nunca se confunden ni se sustituye una evidencia real por `ClienteGuion`.

### ¿Qué cambios hiciste respecto al primer parcial?
Partiendo del commit base `dc75c898` (sin tocar `src/nlp/`, `src/models/`, `artifacts/` ni los endpoints originales), añadí el paquete `agente/`, el router `/api/agent/*` (`api/rutas_agente.py`, `api/esquemas_agente.py`), la tabla `ejecuciones_agente` y volumen `./data:/app/data`, la pestaña React **Asistente IA** (`frontend/src/componentes/agente/`), `scripts/diagnostico_gemini.py` y `demo_agente.py`, 132 pruebas backend + 17 frontend y la documentación en `docs/proyecto_final/`.

### ¿Cómo utilizaste asistentes de inteligencia artificial durante el desarrollo?
De forma transparente (declarado en la sección 15 de `INFORME_TECNICO_FINAL.md`): **ChatGPT** apoyó en el análisis del enunciado, planificación, revisión arquitectónica y orientación técnica; **Antigravity CLI** asistió en implementación, correcciones, pruebas automatizadas y documentación. Esto es independiente de **Gemini API**, que forma parte funcional del agente en tiempo de ejecución.
