# Guion de Defensa Individual — CritiqAI Agent

> **Regla del examen:** la defensa completa dura **máximo 2 minutos incluyendo las preguntas del docente**.  
> **Estrategia recomendada:** usar la **Versión de 60 segundos** para dejar al menos **1 minuto completo** a las preguntas y a la inspección rápida de la traza.

---

## 1. Versión recomendada — Exposición de 60 segundos *(~140 palabras)*

> *(Abre la pestaña **Asistente IA** en `http://localhost:8001` y deja lista la consulta o el resultado visible).*

«En el primer parcial construimos **CritiqAI**, una app que clasifica reseñas de clientes en español como positivas o negativas con un modelo de **Regresión Logística** (F1 de 0,911). Pero saber solo si una reseña es negativa no alcanza para actuar: un negocio necesita interpretarla, responder al cliente o analizar varias reseñas a la vez.

Para resolverlo construí **CritiqAI Agent** integrando dos patrones agénticos en el mismo flujo.

Primero interviene el **Patrón 7 — Router y especialistas**: una llamada estructurada a **Gemini** identifica la intención del usuario —sin palabras clave— y deriva a uno de cuatro especialistas: análisis individual, atención al cliente, análisis grupal o asistente general, cada uno con instrucciones propias y solo las herramientas autorizadas para su tarea.

Segundo interviene el **Patrón 1 — Tool Use**: Gemini nunca clasifica el sentimiento por su cuenta; solicita mediante *Function Calling* nuestras herramientas (`clasificar_resena`, `clasificar_lote_resenas` o `consultar_historial_resenas`), y nuestro código Python valida argumentos y ejecuta el **modelo original de Regresión Logística** sin reentrenarlo. Si el clasificador falla, una barrera determinista impide inventar resultados.

Aquí en la interfaz y en el panel **Proceso del agente** se ve la ruta elegida, la herramienta ejecutada, la clasificación real del modelo y la traza guardada.»

### Reparto de tiempos (60 s)
- **0:00 – 0:12:** Continuidad del primer parcial + problema real.
- **0:12 – 0:28:** Patrón 7 (Router y especialistas) + mínimo privilegio.
- **0:28 – 0:48:** Patrón 1 (Tool Use) + rol de Gemini vs. Regresión Logística original + barrera anti-alucinación.
- **0:48 – 1:00:** Señalar en pantalla el especialista, el resultado del modelo original y **Proceso del agente**.
- **1:00 – 2:00:** Preguntas del docente.

---

## 2. Versión extendida — Exposición de 90 segundos *(~210 palabras)*

> *(Úsala solo si el docente indica que expliques con más detalle antes de hacer preguntas).*

«En el primer parcial nuestro equipo desarrolló **CritiqAI**, un clasificador supervisado de reseñas en español basado en TF-IDF y **Regresión Logística** con F1 macro de 0,911. Sin embargo, recibir una etiqueta positiva o negativa no le dice al negocio qué acciones tomar, cómo responder a un cliente molesto ni qué patrón aparece en un lote de opiniones.

Con **CritiqAI Agent** extendí la aplicación sobre el commit base del primer parcial usando dos patrones agénticos sin frameworks externos.

En primer lugar, el **Patrón 7 — Router y especialistas**: el `OrquestadorCritiqAI` envía la solicitud a un `Enrutador` en Gemini que devuelve una salida estructurada Pydantic (`Ruta`). Si la solicitud está incompleta o fuera de alcance, o si la confianza del Router es menor a 0,6, la deriva al especialista `general`, que no tiene herramientas. Si es válida, la deriva a `analisis_individual`, `atencion_cliente` o `analisis_grupal`, cada uno con su prompt corto y su subconjunto estricto de herramientas.

En segundo lugar, el **Patrón 1 — Tool Use**: dentro del especialista, Gemini decide qué herramienta solicitar con *Function Calling* manual —con ejecución automática deshabilitada—. Python valida argumentos y ejecuta el **modelo original de Regresión Logística** (`ServicioModelo`) o lee el historial SQLite. Así garantizamos que toda probabilidad y estadística sea real y nunca inventada por el LLM.

Finalmente, todo el flujo respeta presupuestos compartidos de pasos y llamadas, y registra una traza auditable visible aquí en **Proceso del agente** y en el **Historial de ejecuciones**.»

---

## 3. Versión de emergencia — Resumen de 30 segundos *(~70 palabras)*

> *(Úsala si el docente pide ir directo al grano o pregunta inmediatamente).*

«**CritiqAI Agent** extiende el clasificador de reseñas del primer parcial combinando dos patrones agénticos sobre un mismo caso de uso: el **Patrón 7 (Router y especialistas)** usa Gemini con salida estructurada para derivar cada petición al especialista adecuado —análisis individual, atención al cliente, análisis grupal o general— restringiendo sus permisos; y el **Patrón 1 (Tool Use)** permite que el especialista invoque mediante *Function Calling* nuestro **modelo original de Regresión Logística**, evitando clasificaciones inventadas y registrando cada paso en la traza visible.»

---

## 4. Recomendaciones rápidas para hablar con seguridad

1. **No recites infraestructura:** no pierdas segundos explicando Dockerfile, CSS o tablas SQL salvo que el docente pregunte. El foco del examen son **caso de uso, Patrón 7, Patrón 1, reutilización del modelo original y límites/traza**.
2. **Distingue siempre ambos modelos:** dilo claro: *«Gemini entiende, enruta y redacta; la Regresión Logística del primer parcial es la única que clasifica el sentimiento»*.
3. **Usa tus propias palabras:** no memorices sílaba por sílaba; apóyate en las 4 piezas visibles en pantalla: **Especialista seleccionado**, **Respuesta del asistente**, **Resultado del modelo original** y **Proceso del agente**.
