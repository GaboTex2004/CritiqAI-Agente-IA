# Patrones Agénticos en CritiqAI Agent

Este documento justifica la selección del **Patrón 1 (Tool Use)** y del **Patrón 7 (Router y especialistas)**, explica cómo cooperan dentro de un mismo caso de uso, documenta su correspondencia exacta con el repositorio de referencia del docente (`../patrones-agenticos`) y delimita rigurosamente el rol del LLM (Gemini) frente al modelo de Machine Learning entrenado en el primer parcial.

---

## 1. Justificación de los patrones elegidos

El enunciado exige implementar **al menos dos de los nueve patrones estudiados dentro de un mismo caso de uso**. Para CritiqAI Agent se eligen:

### 1.1 Patrón 1: Tool Use (Uso de herramientas)

**¿Por qué es indispensable en CritiqAI Agent?**
1. **Requisito central de integración con el primer parcial:** Gemini no fue entrenado ni evaluado sobre el dataset `amazon_reviews_multi_es` ni conoce las probabilidades exactas, los coeficientes de la Regresión Logística (`C=2.0`) ni los términos clave (`terminos_clave`) de `artifacts/modelo_sentimientos.joblib`. Sin Tool Use, el LLM estaría "adivinando" el sentimiento de memoria, incumpliendo el enunciado.
2. **Cálculo determinista sin aritmética mental:** En el análisis grupal, contar cuántas reseñas son positivas/negativas, calcular porcentajes exactos y promedios de confianza debe ocurrir en código Python determinista (análogo a la herramienta `calcular` en `01-tool-use/herramientas_viaje.py`).
3. **Acceso controlado a datos locales reales:** Permite consultar el historial persistido en SQLite (`db/database.py`) de forma acotada y verificable sin exponer acceso arbitrario al sistema.
4. **Control de errores explícito:** Como demuestra el docente en `01-tool-use`, el modelo **nunca ejecuta nada**: solicita una función mediante un esquema de argumentos, nuestro código valida y ejecuta, y si `ServicioModelo` falla, devolvemos un resultado de error controlado para que el agente responda sin inventar datos.

### 1.2 Patrón 7: Router y especialistas (Enrutador y especialistas)

**¿Por qué aporta valor arquitectónico real frente a un único agente monolítico?**
1. **Intenciones claramente diferenciables dentro del mismo dominio:** Una usuaria de CritiqAI puede pedir:
   - Un **diagnóstico técnico/operativo** de una reseña individual (interpretando términos clave y acciones internas),
   - Un **borrador de comunicación externa** para responder a un cliente (tono empático, protocolo de servicio),
   - Un **análisis estadístico grupal** sobre múltiples reseñas o el historial (conteos, proporciones, tendencias),
   - O enviar una solicitud **incompleta** o **fuera del dominio** que no debe invocar ninguna herramienta.
2. **Prompts cortos, especializados y mantenibles:** Como se explica en `07-router-especialistas/README.md`, separar las instrucciones evita que las reglas de redacción al cliente contaminen el análisis técnico o el análisis grupal. Mejorar un especialista no degrada a los demás.
3. **Principio de mínimo privilegio en herramientas:** Cada especialista ve **únicamente** las herramientas de su área:
   - `analisis_individual` y `atencion_cliente` solo ven `clasificar_resena`.
   - `analisis_grupal` solo ve `clasificar_lote_resenas` y `consultar_historial_resenas`.
   - `general` tiene **cero herramientas** (`registro=None`), impidiendo por diseño que una solicitud ambigua o fuera de dominio dispare inferencias innecesarias.
4. **Optimización de costo/latencia y evaluabilidad independiente:** El `Enrutador` usa un modelo más ligero (`GEMINI_ROUTER_MODEL`, salida estructurada `Ruta` con `temperature=0.0`) y un umbral de confianza explícito (`0.6`), permitiendo evaluar la exactitud del enrutamiento de forma aislada (exactamente como `07-router-especialistas/evaluar_enrutador.py`).

### 1.3 ¿Por qué NO otros patrones (y por qué NO frameworks)?
- No se incorpora **ReAct multi-etapa complejo**, **CodeAct** ni **Human-in-the-loop** porque CritiqAI Agent no ejecuta acciones destructivas (como emitir reembolsos o enviar correos reales) ni necesita ejecutar código arbitrario; introducirlos violaría el principio de evitar complejidad innecesaria.
- No se usa **LangChain** ni frameworks similares, siguiendo la filosofía explícita del repositorio docente (*"sin frameworks: el patrón se ve completo en el código"*), lo que facilita la trazabilidad, las pruebas deterministas y la defensa individual en 2 minutos.

---

## 2. Cómo intervienen ambos patrones en un mismo caso de uso

Ambos patrones operan de forma **anidada y complementaria** (como ilustra `docs/diagramas/10-sistema-combinado.png` del repositorio docente): el **Patrón 7 (Router)** gobierna la **decisión macro** de *quién atiende* y el **Patrón 1 (Tool Use)** gobierna la **ejecución micro** dentro del especialista elegido.

### Recorrido concreto de ejemplo

**Solicitud del usuario:** *"Un cliente escribió: 'Pésimo producto, se rompió al primer día y nadie responde'. Redáctale una respuesta cordial."*

1. **Intervención del Patrón 7 (Router y especialistas):**
   - `OrquestadorCritiqAI` envía la solicitud al `Enrutador` (Gemini modelo rápido, salida estructurada `Ruta`).
   - El `Enrutador` analiza la intención semántica y responde:
     `Ruta(especialista="atencion_cliente", confianza=0.95, motivo="Solicitud de redacción de respuesta a un cliente basada en su reseña", requiere_informacion=False, fuera_de_alcance=False)`.
   - `OrquestadorCritiqAI` comprueba `confianza (0.95) >= umbral (0.60)` y deriva el control al especialista `atencion_cliente`, cuyo prompt está diseñado exclusivamente para redacción al cliente y cuyo catálogo solo expone `clasificar_resena`.

2. **Intervención del Patrón 1 (Tool Use):**
   - `Especialista("atencion_cliente")` llama a Gemini (`GEMINI_MODEL`) enviando las instrucciones de atención al cliente, el mensaje del usuario y el contrato de `clasificar_resena`.
   - **Vuelta 1:** Gemini decide que primero necesita conocer el sentimiento real de la reseña y emite `function_call: clasificar_resena(texto="Pésimo producto, se rompió al primer día y nadie responde")`.
   - Nuestro código (`RegistroHerramientas`) valida el argumento, ejecuta `ServicioModelo.predecir(...)` sobre `artifacts/modelo_sentimientos.joblib` y obtiene el resultado real (`sentimiento="negativo"`, `confianza=0.98`, `terminos_clave=[{"termino": "pesim", ...}, {"termino": "rot", ...}]`).
   - El resultado real se devuelve a Gemini como respuesta de función (`function_response`).
   - **Vuelta 2:** Gemini lee la clasificación real y redacta una propuesta de respuesta empática dirigida al cliente, abordando el defecto y la falta de atención previa, sin inventar políticas de reembolso no provistas.

3. **Contraste cuando interviene otra ruta (CP-02, CP-03, CP-04):**
   - Si el usuario pide **analizar un lote de 4 reseñas**, el **Patrón 7** enruta a `analisis_grupal` y el **Patrón 1** activa `clasificar_lote_resenas`, produciendo estadísticas exactas y tendencias.
   - Si el usuario escribe *"Analiza esta reseña"* sin texto (**CP-03**) o *"¿Cuál es la capital de Francia?"* (**CP-04**), el **Patrón 7** deriva a `general` (`registro=None`) y el **Patrón 1** no realiza ninguna llamada a herramientas.

---

## 3. Correspondencia con los ejemplos del docente (`../patrones-agenticos`)

El diseño de CritiqAI Agent adopta la estructura modular, nomenclatura y disciplinas de ingeniería del repositorio de referencia `../patrones-agenticos`, adaptando únicamente la capa de cliente LLM de Anthropic (`anthropic`) a Google Gemini (`google-genai`) y el medio de interacción de CLI a FastAPI + React.

| Componente en `../patrones-agenticos` | Equivalente en CritiqAI Agent | Qué se conserva / Qué se adapta |
|---|---|---|
| `comun/config.py` (`Config`, `cargar_config`) | `agente/config.py` (`ConfigAgente`, `cargar_config_agente`) | Se conserva carga jerárquica `.env` + variables de entorno y validación clara sin secretos en código. Se adapta a `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_ROUTER_MODEL` y límites (`AGENT_*`). |
| `comun/cliente.py` (`ClienteLLM`, `Uso`) | `agente/cliente.py` (`ClienteGemini`, `UsoTokens`) | Se conserva la interfaz limpia con dos operaciones fundamentales: `completar(...)` (con herramientas) y `estructurado(esquema, ...)` (salida Pydantic validada), más acumulación de uso de tokens. Se adapta al SDK `google-genai` con normalización interna y timeouts explícitos. |
| `comun/herramientas.py` (`Herramienta`, `RegistroHerramientas`) | `agente/herramientas.py` (`Herramienta`, `RegistroHerramientas`) | Se conserva la separación contrato-que-ve-el-modelo vs función-que-ejecuta-Python y la conversión de excepciones a observaciones de error (`es_error=True`). Se refuerza con validación Pydantic de argumentos antes de ejecutar. |
| `01-tool-use/asistente_viaje.py` (`AsistenteViaje`, `max_vueltas`) | `agente/especialista.py` (`Especialista`, `max_pasos`) | Se conserva el bucle acotado `modelo -> tool_call -> ejecutar todas las llamadas del turno -> devolver resultados -> repetir` con corte limpio por tope. Se añade tope adicional de `max_llamadas_herramienta`. |
| `01-tool-use/herramientas_viaje.py` (`crear_registro`) | `agente/herramientas.py` (`crear_herramientas_critiqai`) | En vez de APIs de viaje y `ast` aritmético, envuelve `ServicioModelo` (`predecir`, `predecir_lote` + estadísticas deterministas) y `db.obtener_historial`. |
| `07-router-especialistas/enrutador.py` (`Ruta`, `Enrutador`, `umbral=0.6`) | `agente/enrutador.py` (`Ruta`, `Enrutador`, `umbral=0.6`) | Se conserva `NombreEspecialista = Literal[...]`, llamada estructurada al modelo rápido y método `es_confiable(ruta)`. Se añaden banderas explícitas `requiere_informacion` y `fuera_de_alcance` para cubrir CP-03 y CP-04 con precisión auditable. |
| `07-router-especialistas/especialista.py` (`Especialista`) | `agente/especialista.py` (`Especialista`) | Se conserva prompt propio (`instrucciones`), descripción para el enrutador (`descripcion`), modelo propio, herramientas exclusivas y parámetro `indicacion` para derivaciones controladas. |
| `07-router-especialistas/equipo_fibrasur.py` (`crear_especialistas`) | `agente/equipo.py` (`crear_especialistas`) | Equivalente directo que arma los 4 especialistas de CritiqAI (`analisis_individual`, `atencion_cliente`, `analisis_grupal`, `general`). |
| `07-router-especialistas/mesa_de_ayuda.py` (`MesaDeAyuda`, `Atencion`) | `agente/orquestador.py` (`OrquestadorCritiqAI`, `ResultadoAtencion`) | Mismo flujo `clasificar -> derivar -> atender`, extendido con captura estructurada de `clasificaciones` reales, barrera anti-alucinación ante fallos del clasificador y persistencia de traza. |
| `comun/traza.py` (`Traza` en consola con `rich`) | `agente/traza.py` (`TrazaEjecucion`, `RepositorioTrazas`) | En lugar de solo imprimir en consola CLI, produce objetos JSON serializables para la API/UI React y los persiste en SQLite para auditoría y defensa. |
| `comun/pruebas.py` (`ClienteGuion`, `respuesta_herramienta`, `respuesta_texto`) | `agente/pruebas_doble.py` (`ClienteGuion`, `respuesta_herramienta`, `respuesta_texto`) | Misma estrategia exacta de pruebas deterministas sin red ni API key, replicando la filosofía de `01-tool-use/pruebas/test_tool_use.py` y `07-router-especialistas/pruebas/test_router.py`. |

---

## 4. Diferencias entre el LLM (Gemini) y el modelo original (Regresión Logística)

Una distinción central para el diseño y la defensa oral es que **Gemini y el clasificador entrenado cumplen roles complementarios y no intercambiables**:

| Dimensión | Modelo original de CritiqAI (`modelo_sentimientos.joblib`) | LLM (`Gemini` vía `google-genai`) |
|---|---|---|
| **Naturaleza** | Modelo lineal supervisado (Regresión Logística `C=2.0`) sobre pipeline determinista NLP + TF-IDF (unigramas y bigramas, 10 000 términos). | Modelo de lenguaje grande generativo de propósito general con soporte de salida estructurada y Function Calling. |
| **Función en CritiqAI Agent** | **Fuente única de verdad para la clasificación de sentimiento:** produce la etiqueta (`positivo` / `negativo`), probabilidades calibradas, confianza y aportes por término (`terminos_clave`). | **Orquestación, comprensión e interpretación:** entiende lenguaje natural libre, enruta al especialista correcto, decide qué herramienta llamar, detecta solicitudes incompletas o fuera de alcance, explica resultados, redacta respuestas y sintetiza tendencias. |
| **Determinismo y explicabilidad** | **100 % determinista** y localmente auditable (`F1 macro = 0.911` medido en 32 000 reseñas de prueba); explica qué raíces/bigramas pesaron mediante coeficientes lineales. | Estocástico (mitigado con baja temperatura); no posee los pesos ni métricas del modelo local. |
| **Ejecución y costo** | Local (en memoria del proceso FastAPI), latencia en milisegundos (~5–20 ms), costo marginal cero, funciona sin internet. | Remoto vía HTTPS a la API de Google, latencia en segundos (~0.5–4 s), sujeto a cuota/red y timeout. |
| **Qué tiene PROHIBIDO hacer** | No comprende instrucciones abiertas ni redacta respuestas en lenguaje natural. | **Tiene terminantemente prohibido inventar o sustituir clasificaciones de sentimiento** si el clasificador local falla o no fue invocado. |
