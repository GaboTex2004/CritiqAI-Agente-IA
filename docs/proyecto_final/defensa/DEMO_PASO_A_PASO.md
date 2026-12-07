# Demostración Paso a Paso en el Navegador — CritiqAI Agent

Esta guía define los clics exactos para demostrar **CritiqAI Agent** en `http://localhost:8001` dentro del límite de **2 minutos**, incluyendo una alternativa honesta en caso de error temporal `HTTP 503` de Google Gemini API.

---

## 1. Preparación previa (antes de que inicie el cronómetro)

1. Verifica que Docker esté corriendo (`docker compose ps` → `healthy` en puerto `8001`).
2. Abre el navegador en `http://localhost:8001` y confirma en la esquina superior derecha **`Regresión Logística en línea`**.
3. Haz clic en la pestaña **Asistente IA** y confirma la barra verde:
   - `Agente configurado (sin prueba de red)`
   - `Clasificador original disponible (Regresión Logística)`
4. Deja otra pestaña (o ventana de VS Code) lista en la raíz del repositorio por si el docente pide ver el código (ver [`MAPA_CODIGO.md`](MAPA_CODIGO.md)).

---

## 2. Demostración principal en vivo *(prioritaria — ~25 a 30 segundos)*

**Objetivo:** demostrar Patrón 7 + Patrón 1 + modelo original de Regresión Logística + traza en una sola consulta.

1. En **Asistente IA → Nueva consulta**, haz clic en la primera tarjeta rápida **Analizar una reseña**, que rellena automáticamente el campo con:
   > `Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes.`
2. Pulsa **Consultar asistente** (o `Ctrl+Enter`).
3. Mientras responde (unos 4–9 segundos), inicia los primeros 15 segundos de tu [guion de 60 segundos](GUION_DEFENSA.md).
4. En cuanto aparezca el resultado, señala **cuatro elementos en orden**:
   - **Tarjeta derecha (`Especialista seleccionado`):** muestra **`Patrón 7 · Router y especialistas`**, especialista **`Análisis individual`**, motivo y confianza autodeclarada por el LLM.
   - **Tarjeta azul/verde (`Resultado del modelo original — Regresión Logística`):** muestra **`Sentimiento: Negativo`**, **`Confianza: 97.5 %`**, barra de probabilidades y los términos clave reales (`rot`, `nadi`, `lleg`, `respondi`). Aclara: *«Esta predicción viene del modelo entrenado en el primer parcial, no de Gemini»*.
   - **Tarjeta izquierda (`Respuesta del asistente`):** muestra el diagnóstico y las acciones recomendadas basadas en el resultado real.
   - **Panel desplegable (`Proceso del agente`):** haz clic para expandirlo y señala las insignias **`Patrón 7 — Router y especialistas`** y **`Patrón 1 — Tool Use`** junto a la herramienta **`clasificar_resena`** (puedes abrir `Ver detalle del evento` en `herramienta_ejecutada` para mostrar el JSON real devuelto por `ServicioModelo`).

---

## 3. Segunda demostración opcional — Cambio de especialista (`atencion_cliente`)

**Cuándo ejecutarla:** únicamente si el docente pide ver otra ruta o te quedan al menos 35 segundos antes de preguntas.

1. Pulsa **Nueva consulta**.
2. Haz clic en la tarjeta rápida **Responder a un cliente**:
   > `Un cliente escribió: El pedido llegó tarde y estoy decepcionado. Ayúdame a responderle.`
3. Pulsa **Consultar asistente**.
4. Señala el contraste respecto a la primera consulta:
   - El Router cambió de ruta hacia **`Atención al cliente`**.
   - Aunque usa la misma herramienta (`clasificar_resena`) sobre el modelo original, ahora genera el bloque editable **`Respuesta sugerida para el cliente · No enviado al cliente`**, con un propósito y tono distintos al análisis interno.

> **Si no hay tiempo para esperar una segunda consulta en vivo:** prioriza siempre la **Demostración principal** (`Análisis individual`). Si el docente pregunta cómo se ve otra ejecución o el registro histórico, haz clic directamente en la subvista **Historial de ejecuciones** y abre **Ver detalle** de una ejecución persistida (no realiza llamadas a Gemini y carga al instante).

---

## 4. Plan B — Contingencia ante error temporal `HTTP 503` de Gemini

Si durante la demostración en vivo Google Gemini API presenta sobrecarga temporal (`HTTP 503 high demand`) y la interfaz muestra el banner rojo **`Error controlado al comunicarse con Gemini`**:

1. **No ocultes el error ni improvises resultados:** aprovecha 5 segundos para mostrar el manejo controlado de errores:
   - Señala el mensaje claro (`Error del proveedor Gemini (código 503)...`).
   - Señala que la tarjeta derecha dice **`Sin especialista asignado`**, que **no apareció ninguna clasificación ficticia** y que en **Proceso del agente** el evento `inicio_router` dice `Iniciado` (no `Completado`) junto a `Router falló antes de seleccionar especialista`.
2. **Pasa de inmediato al respaldo real persistido en SQLite:**
   - Haz clic en la subvista **Historial de ejecuciones** (parte superior derecha de **Asistente IA**).
   - Localiza la ejecución real exitosa **`ag-20261207-012611-ebe8cd`** (o `ag-20261207-012154-e961b1`) y pulsa **Ver detalle**.
3. **Aclara con total transparencia al docente:**
   > *«Esta ejecución corresponde a una consulta real ejecutada previamente con `gemini-3.1-flash-lite` y persistida en SQLite (se ve la fecha y el identificador `ag-20261207-012611-ebe8cd`), que abro como respaldo ante la congestión 503 actual del proveedor.»*
4. Señala en la vista de detalle (donde **Proceso del agente** ya se abre expandido por defecto):
   - Especialista elegido por el Router: **`Análisis individual`** (`confianza 100 %`).
   - Resultado real del modelo original: **`Negativo`** (`97.5 %` / `0.9747`) con términos clave (`rot`, `nadi`, `lleg`, `respondi`).
   - Eventos de la traza: `resultado_router` (`Patrón 7`), `solicitud_herramienta` (`clasificar_resena` con `id_llamada` real) y `herramienta_ejecutada` (`Patrón 1`, `15.97 ms`).

> **Regla estricta de integridad:** nunca presentes un registro del historial como si acabara de ejecutarse en vivo, ni uses respuestas simuladas de `ClienteGuion` como si fueran respuestas reales de Gemini.
