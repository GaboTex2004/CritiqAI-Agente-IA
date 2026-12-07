# Requisitos del Agente — CritiqAI Agent

Este documento traduce las exigencias de `Enunciado_Parcial_Final_Agente_IA_Actualizado.pdf` y los objetivos del proyecto final a una especificación concreta, verificable y acotada para **CritiqAI Agent**.

---

## 1. Mapeo con los requisitos del enunciado oficial

| Sección del enunciado | Requisito obligatorio | Cómo lo cumple CritiqAI Agent |
|---|---|---|
| **1. Propósito y alcance** | Desarrollar un agente de IA para la aplicación del primer parcial que resuelva una tarea concreta del mismo dominio aprovechando el servicio de predicción existente. | **CritiqAI Agent** asiste en la gestión y análisis operativo de reseñas de clientes en español reutilizando `ServicioModelo` (`artifacts/modelo_sentimientos.joblib`). |
| **2. Caso de uso** | Definir la tarea, la información de entrada y el resultado verificable para el usuario. | Definido en la Sección 2 de este documento (actor, entradas, flujos por especialista y salidas verificables con datos reales del clasificador). |
| **2. Integración** | Acceso al agente desde la aplicación web; exponer el servicio original como herramienta y usar su resultado real en el flujo principal. | Nueva pestaña **Asistente IA** en el frontend React + endpoints `/api/agent/*` en FastAPI; herramientas conectadas directamente a `ServicioModelo.predecir` y `ServicioModelo.predecir_lote`. |
| **2. Decisión durante la ejecución** | Usar un LLM para decidir dinámicamente si pedir información, ejecutar una operación permitida o responder. | Gemini decide en dos niveles: (1) el **Enrutador** clasifica intención, completitud y alcance con salida estructurada; (2) cada **Especialista** decide dinámicamente qué herramientas invocar (Tool Use) y cómo responder según los resultados observados. Sin enrutamiento por palabras clave. |
| **2. Límites y registro** | Validar entradas, acotar llamadas a herramientas y registrar ruta, herramientas, argumentos, resultados y errores para reproducir la demostración. | Validación Pydantic en API y herramientas, límite de vueltas y llamadas (`AGENT_MAX_STEPS`, `AGENT_MAX_TOOL_CALLS`), timeouts por llamada y trazabilidad estructurada (`TrazaEjecucion`) devuelta en API y persistida en SQLite. |
| **3. Patrones de diseño agéntico** | Implementar al menos dos de los nueve patrones estudiados en un mismo caso de uso y justificar dónde interviene cada uno. | **Patrón 7 (Router y especialistas)** + **Patrón 1 (Tool Use)** operando conjuntamente sobre el mismo flujo de atención (detallado en `PATRONES_AGENTICOS.md`). |
| **5. Pruebas y evidencias** | Al menos 5 casos reproducibles (CP-01 a CP-05) con entrada, resultado esperado, resultado observado y registro de ejecución. | Matriz completa en `MATRIZ_PRUEBAS.md`, diferenciando pruebas automatizadas con `ClienteGuion` de pruebas funcionales reales con Gemini + modelo entrenado. |
| **6. Entrega y defensa** | Repositorio individual identificando versión base, historial de autoría, informe técnico breve con declaración de uso de IA y defensa individual ≤ 2 min. | Cubierto en `PLAN_IMPLEMENTACION.md` (estrategia Git, trazabilidad desde `dc75c898`, documentación reproducible y trazas visibles en UI para una demo ágil de ≤ 2 minutos). |

---

## 2. Caso de uso concreto

### Nombre
**Gestión y análisis asistido de reseñas de clientes mediante CritiqAI Agent.**

### Actor principal
- **Responsable de atención al cliente / analista de producto de un comercio electrónico** que recibe reseñas de clientes en español y necesita, desde una única interfaz en lenguaje natural:
  1. Evaluar una reseña individual, entender por qué fue clasificada así y obtener recomendaciones accionables.
  2. Redactar una respuesta profesional dirigida al cliente acorde al sentimiento real de su reseña.
  3. Analizar un conjunto de varias reseñas para conocer la distribución real de sentimientos y detectar tendencias/problemas recurrentes.

### Entradas del usuario
- **Entrada principal:** Solicitud en lenguaje natural en español (`solicitud: str`, entre 1 y 12 000 caracteres en `POST /api/agent/consult`, con `extra="forbid"` para impedir que el cliente inyecte herramientas, instrucciones del sistema o límites arbitrarios). Permite incluir una reseña individual, varias reseñas (hasta 50 por lote agéntico) o peticiones de consulta histórica en lenguaje natural.

### Resultados verificables para el usuario
Cada consulta produce una respuesta estructurada y verificable que incluye:
1. **Respuesta en lenguaje natural** redactada por el especialista correspondiente (diagnóstico + acciones, borrador de respuesta al cliente, resumen estadístico + tendencias, solicitud de datos faltantes o rechazo cortés fuera de dominio).
2. **Evidencia real del clasificador (`clasificaciones`)**: etiqueta exacta (`positivo` / `negativo`), confianza numérica, probabilidades y términos clave devueltos por `ServicioModelo` (vacía únicamente si la ruta no requirió clasificar o si ocurrió un fallo controlado).
3. **Estadísticas verificables (`estadisticas_lote`)**: en análisis grupal, totales, porcentajes y confianza promedio calculados determinísticamente en Python sobre las salidas reales de `ServicioModelo`.
4. **Traza auditable (`traza`)**: identificador de ejecución, ruta elegida por el Enrutador (especialista, confianza, motivo), especialista ejecutado, lista de herramientas invocadas con argumentos, resultados o errores, latencia y consumo de tokens.

---

## 3. Evaluación de viabilidad de los especialistas propuestos

Se evaluaron los cuatro especialistas propuestos frente al dominio de CritiqAI, los recursos disponibles y la restricción de no añadir funcionalidades innecesarias:

| Especialista | Objetivo | Herramientas requeridas | Evaluación de viabilidad |
|---|---|---|---|
| **1. `analisis_individual`** | Clasificar una reseña, interpretar sentimiento, confianza y términos clave, y recomendar acciones internas. | `clasificar_resena(texto)` (obligatoria sobre `ServicioModelo.predecir`). | **Altamente viable (núcleo).** Aprovecha al 100 % la explicabilidad (`terminos_clave` y `probabilidades`) que ya ofrece `ServicioModelo`. |
| **2. `atencion_cliente`** | Clasificar una reseña y redactar una propuesta de respuesta profesional, empática y coherente para el cliente. | `clasificar_resena(texto)` (obligatoria sobre `ServicioModelo.predecir`). | **Altamente viable y diferenciador claro.** Demuestra el valor de separar prompts: el mismo clasificador alimenta una tarea con tono, estructura y reglas completamente distintas a las de análisis interno. No requiere inventar sistemas de tickets ni reembolsos inexistentes. |
| **3. `analisis_grupal`** | Clasificar varias reseñas, presentar estadísticas reales (conteos, porcentajes, confianza media) e identificar tendencias/temas recurrentes. | `clasificar_lote_resenas(textos)` (sobre `ServicioModelo.predecir_lote` + agregación determinística en Python) y `consultar_historial_resenas(limite)` (lectura acotada sobre `db.database.obtener_historial`). | **Viable con límites acotados.** Se recomienda acotar a máximo **50 reseñas por consulta agéntica** (para evitar saturar el contexto del LLM) y calcular todos los porcentajes/promedios en código Python, evitando que Gemini haga aritmética de memoria. La lectura del historial existente en SQLite es opcional y solo lectura, reutilizando `db/database.py` sin agregar infraestructura nueva. |
| **4. `general`** | Pedir información faltante cuando la solicitud es incompleta o ambigua, rechazar solicitudes fuera del dominio y responder saludos o preguntas sobre el alcance del asistente. | **Ninguna** (`registro=None`). | **Esencial y obligatorio.** Replica fielmente la ruta `general` de `07-router-especialistas` del docente y resuelve limpiamente los escenarios obligatorios CP-03 y CP-04 con mínimo costo y cero llamadas a herramientas. |

### Conclusión sobre el alcance de especialistas
Los **4 especialistas son viables, complementarios y estrictamente necesarios**. No se propone ningún especialista adicional ni integraciones externas ajenas al dominio (no se agregan envíos de correo, bases de clientes ficticias, RAG externo ni sistemas de tickets), evitando sobreingeniería.

---

## 4. Requisitos funcionales (RF)

- **RF-01 (Enrutamiento semántico dinámico):** El sistema deberá usar Gemini con salida estructurada (`Ruta`) para decidir el especialista adecuado según la intención del usuario, sin reglas basadas en palabras clave como mecanismo principal.
- **RF-02 (Umbral de confianza y derivación segura):** Si la confianza del enrutador es inferior al umbral configurable (`AGENT_ROUTER_CONFIDENCE_THRESHOLD`, por defecto `0.6`), o si la solicitud requiere aclaración o está fuera de alcance, el orquestador deberá derivar la atención a `general` con la indicación correspondiente.
- **RF-03 (Uso real del clasificador original):** Toda clasificación de sentimiento de nuevas reseñas deberá obtenerse invocando a `ServicioModelo` mediante herramientas registradas (`clasificar_resena` o `clasificar_lote_resenas`).
- **RF-04 (Prohibición de clasificaciones inventadas):** Si `ServicioModelo` no está disponible o falla al predecir, el agente deberá informar el fallo con claridad y **nunca** sustituir la predicción con una clasificación generada por Gemini.
- **RF-05 (Manejo de solicitudes incompletas):** Ante una solicitud que omite la reseña o los datos indispensables (ej. *"Analiza la reseña"* sin texto), el agente solicitará explícitamente la información faltante sin invocar el clasificador con texto inventado.
- **RF-06 (Rechazo de solicitudes fuera de alcance):** Ante solicitudes ajenas a la gestión y análisis de reseñas de clientes (ej. clima, recetas, programación general), el agente rechazará educadamente la petición e indicará qué tareas sí atiende.
- **RF-07 (Estadísticas deterministas en análisis grupal):** En `analisis_grupal`, los conteos, porcentajes y confianza promedio deberán ser calculados por código Python a partir de las salidas reales de `ServicioModelo`, no estimados por el LLM.
- **RF-08 (Integración en la aplicación web):** El frontend React deberá ofrecer una pestaña dedicada (**Asistente IA**, implementada en `frontend/src/componentes/agente/`) para interactuar con CritiqAI Agent, visualizar la respuesta, las clasificaciones reales utilizadas, el borrador al cliente, las estadísticas grupales, el historial persistente de ejecuciones y la traza expandible de ejecución (Patrón 7 + Patrón 1).
- **RF-09 (Conservación del primer parcial):** Todas las vistas (`Analizar`, `Archivo`, `Historial`, `Modelo`) y los 9 endpoints existentes de CritiqAI deberán seguir funcionando sin cambios regresivos.

---

## 5. Requisitos no funcionales y restricciones (RNF)

- **RNF-01 (SDK y cero frameworks innecesarios):** Utilizar el SDK oficial **Google Gen AI para Python (`google-genai`)**. Prohibido introducir LangChain, LlamaIndex, CrewAI u otros frameworks agénticos.
- **RNF-02 (Seguridad de credenciales):** Configurar Gemini exclusivamente mediante variables de entorno (`GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_ROUTER_MODEL`). Prohibido hardcodear claves, subir `.env` al repositorio o exponer la clave en logs, trazas o respuestas HTTP.
- **RNF-03 (Validación estricta de entradas y salidas):** Validar solicitudes HTTP con Pydantic, argumentos de herramientas mediante esquemas JSON + validación en Python y salida del enrutador mediante esquema Pydantic (`Ruta`).
- **RNF-04 (Límites de ejecución y tiempos de espera):**
  - Máximo de vueltas por especialista (`AGENT_MAX_STEPS = 5`).
  - Máximo de invocaciones a herramientas por consulta (`AGENT_MAX_TOOL_CALLS = 6`).
  - Máximo de llamadas acumuladas al LLM por consulta (`AGENT_MAX_LLM_CALLS = 6`).
  - Máximo de reseñas por lote agéntico (`AGENT_MAX_BATCH_REVIEWS = 50`).
  - Tiempo de espera por llamada al LLM (`AGENT_TIMEOUT_SECONDS = 60`).
- **RNF-05 (Observabilidad y reproducibilidad):** Cada ejecución deberá registrar: `id_ejecucion` (y `traza.execution_id`), fecha/hora UTC, entrada sanitizada, decisión del enrutador, especialista efectivo, herramientas invocadas con argumentos y resultados/errores, uso de tokens, duración en milisegundos y estado final.
- **RNF-06 (Testabilidad sin red):** Toda la lógica agéntica (enrutador, especialistas, herramientas, límites y manejo de errores) deberá ser verificable mediante `pytest` sin conexión a internet ni consumo de API utilizando un doble de prueba (`ClienteGuion`).
- **RNF-07 (Intangibilidad del modelo base):** Prohibido reentrenar o alterar `artifacts/modelo_sentimientos.joblib` y `artifacts/metricas_modelo.json`.

---

## 6. Alcance y exclusiones explícitas

### Dentro del alcance
- Módulo `agente/` desacoplado en Python puro sobre `google-genai` y `pydantic`.
- Integración en FastAPI (`/api/agent/*`) consumiendo `api.servicio.ServicioModelo` y `db.database`.
- Interfaz web en React integrada como nueva pestaña en `frontend/src/App.jsx`.
- Registro persistente de trazas del agente para reproducir las pruebas y la defensa.
- Suite de pruebas automatizadas (unitarias, integración y regresión) + ejecución manual reproducible con Gemini real.

### Fuera del alcance
- Reentrenamiento del clasificador o incorporación de clase neutral/multiclase.
- Memoria conversacional multi-turno persistente entre sesiones (cada consulta se atiende de forma autónoma y reproducible, simplificando la auditoría y evitando deriva de contexto).
- Envío real de correos electrónicos o integración con CRM/ERP externos.
- Generación aumentada por recuperación (RAG) sobre manuales externos.
- Autenticación/autorización de usuarios (no existente en el proyecto base).

---

## 7. Criterios de aceptación

El proyecto final se considerará aceptable cuando se verifiquen simultáneamente todos estos criterios:

1. **Integración real verificable:** La aplicación levanta con Docker Compose en `http://localhost:8001`, `/api/health` confirma el modelo cargado y `/api/agent/status` confirma la configuración del agente sin exponer secretos.
2. **Cumplimiento de los 5 escenarios obligatorios (CP-01 a CP-05):** Ejecutables tanto en `pytest` (con `ClienteGuion`) como en pruebas funcionales reales con Gemini y el modelo entrenado, con evidencias y trazas reproducibles.
3. **Cero alucinaciones ante fallo del modelo:** Al desactivar o provocar un fallo controlado en `ServicioModelo`, el agente responde claramente que el servicio de clasificación no está disponible y no devuelve sentimientos inventados.
4. **Cero regresiones:** Las pruebas existentes del primer parcial (`tests/test_nlp.py`, `tests/test_preprocesador.py`, `tests/ml/`, `tests/api/test_api.py`) pasan al 100 % junto con las nuevas pruebas del agente.
5. **Demostración clara en ≤ 2 minutos:** La interfaz web permite mostrar en vivo la consulta, la ruta elegida por el Enrutador, la llamada a la herramienta del clasificador original y el resultado final.
