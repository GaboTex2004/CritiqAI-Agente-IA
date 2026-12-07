# Implementación del Frontend — Asistente IA (CritiqAI Agent)

Este documento detalla el diseño, la arquitectura de componentes, la integración real con FastAPI, la estrategia de seguridad/accesibilidad y los resultados de verificación de la sección **Asistente IA** desarrollada en React y Vite para **CritiqAI Agent** (Fase 6 — rama `feature/interfaz-agente`).

---

## 1. Objetivo de la fase

Integrar una interfaz web moderna, intuitiva, segura y profesional para **CritiqAI Agent** dentro de la aplicación React existente en `http://localhost:8001`, permitiendo:

1. Consultar en lenguaje natural mediante los dos patrones agénticos implementados (**Patrón 7 — Router y especialistas** y **Patrón 1 — Tool Use**).
2. Diferenciar visualmente la interpretación generada por Gemini de las predicciones reales del **modelo original del primer parcial (Regresión Logística)**, los borradores para clientes, las estadísticas deterministas de lotes y las consultas de solo lectura al historial SQLite.
3. Inspeccionar de forma transparente el razonamiento operativo verificable mediante el panel expandible **Proceso del agente** y el **Historial de ejecuciones** persistido en SQLite (`ejecuciones_agente`).
4. Conservar al 100 % intactas las 4 vistas y funcionalidades originales del primer parcial (`Analizar una reseña`, `Analizar un archivo`, `Historial de análisis` y `Cómo se entrenó`).

---

## 2. Diseño visual y coherencia estética

La interfaz extiende el sistema editorial original de CritiqAI (`frontend/src/styles.css`) sin modificar ninguna clase ni estilo existente del primer parcial:

- **Paleta heredada y tokens complementarios:** reutiliza `--papel`, `--hoja`, `--tinta`, `--tinta-suave`, `--linea`, `--pos`/`--pos-fondo` (verde azulado), `--neg`/`--neg-fondo` (carmín) y `--resalte` (azul técnico), añadiendo `--aviso`/`--aviso-fondo`, `--resalte-fondo`, sombras discretas (`--ag-sombra`) y soporte completo para modo claro y oscuro (`@media (prefers-color-scheme: dark)`).
- **Tipografía:** `Literata` para títulos, citas de reseñas y cifras clave, combinada con `Public Sans` para controles, cuerpo analítico y trazas; `tabular-nums` en métricas y porcentajes.
- **Iconografía:** conjunto uniforme de iconos SVG vectoriales propios con trazo `1.75 px` (`IconosAgente.jsx`), sin emojis como iconos ni librerías pesadas externas.
- **Separación visual de responsabilidades:**
  - *Interpretación generada por Gemini*: panel con acento superior `--resalte` e insignia de especialista.
  - *Patrón 7 (Router)*: tarjeta dedicada `Especialista seleccionado` junto a la respuesta principal.
  - *Modelo original (Regresión Logística)*: tarjetas con etiqueta explícita `Resultado del modelo original — Regresión Logística`, barra de probabilidades y términos clave.
  - *Borrador de atención al cliente*: bloque editable localmente con acento lateral `--pos` y aviso explícito `No enviado al cliente`.
  - *Estadísticas grupales*: 6 KPIs deterministas + gráfico de dona SVG pura (exclusivamente binario: positivo / negativo, sin categorías neutras inventadas).

---

## 3. Arquitectura de componentes creados y reutilizados

### Archivos creados

| Archivo | Responsabilidad |
|---|---|
| `frontend/src/componentes/agente/IconosAgente.jsx` | Iconos SVG accesibles (`aria-hidden="true"`, trazo 1.75 px) y selector `iconoDeEspecialista`. |
| `frontend/src/componentes/agente/TextoSeguro.jsx` | Renderizador seguro de subconjunto Markdown (encabezados `#`–`###`, listas, negritas, cursivas, código inline) con nodos React puros y **cero** `dangerouslySetInnerHTML`. |
| `frontend/src/componentes/agente/constantesAgente.js` | Catálogo de especialistas, 10 estados del backend, 4 acciones rápidas, metadatos de eventos de traza (Patrón 7 / Patrón 1), detección de registros sintéticos y formateadores. |
| `frontend/src/componentes/agente/VisualizacionesAgente.jsx` | Componentes `TarjetaEspecialista`, `ResultadosClasificacion`, `BorradorAtencionCliente`, `EstadisticasGrupales` (dona SVG) y `TablaHistorialResenas`. |
| `frontend/src/componentes/agente/TrazaAgente.jsx` | Panel expandible `ProcesoAgente` (línea de tiempo cronológica real con detalles JSON) y bloque colapsable `MetricasAgente`. |
| `frontend/src/componentes/agente/ResultadoAgente.jsx` | Vista unificada de resultado reutilizada tanto en `Nueva consulta` como en el detalle histórico desde SQLite; gestiona los 10 estados del backend y errores HTTP 502/504. |
| `frontend/src/componentes/agente/HistorialAgente.jsx` | Subvista paginada de `GET /api/agent/logs` con filtros reales (`especialista`, `estado`), insignia `Prueba técnica` y vista detalle `GET /api/agent/logs/{id_ejecucion}`. |
| `frontend/src/componentes/agente/PaginaAgente.jsx` | Vista principal de la pestaña **Asistente IA**: cabecera SaaS, subnavegación (`Nueva consulta` / `Historial de ejecuciones`), barra de estado local (`EstadoAgenteBarra`), 4 acciones rápidas, formulario validado y espera honesta cancelable. |
| `frontend/src/test/setup.js` | Configuración de `@testing-library/jest-dom` y limpieza automática para Vitest. |
| `frontend/src/test/Agente.test.jsx` | Suite automatizada de 16 pruebas unitarias y de integración UI completamente offline (`fetch` simulado). |

### Archivos modificados y reutilizados

| Archivo | Cambios realizados |
|---|---|
| `frontend/src/api.js` | Conserva todos los métodos del primer parcial (`estado`, `predecir`, `preprocesar`, `metricas`, `predecirArchivo`, `historial`, `feedback`, `limpiarHistorial`, `porcentaje`) y añade `ErrorApi`, `obtenerEstadoAgente`, `consultarAgente`, `listarEjecucionesAgente` y `obtenerDetalleEjecucionAgente`. |
| `frontend/src/App.jsx` | Añade `{ id: "agente", nombre: "Asistente IA", destacada: true }` a `VISTAS` y eleva `estadoVistaAgente` para conservar la consulta, el resultado y los filtros al alternar entre pestañas. |
| `frontend/src/styles.css` | Añade la sección autocontenida `Asistente IA` al final del archivo sin modificar reglas previas. |
| `frontend/package.json` / `package-lock.json` | Añade script `test: "vitest run"` y únicamente `devDependencies` de pruebas (`vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`); cero dependencias nuevas de runtime. |
| `frontend/vite.config.js` | Añade bloque `test` para `jsdom` y `setupFiles` manteniendo intacto el proxy `/api`. |

---

## 4. Integración real con los endpoints FastAPI

Todas las rutas son relativas (`/api/...`) para funcionar tanto en Vite dev como servidas por FastAPI en Docker (`http://localhost:8001`):

1. **`GET /api/agent/status`:** invocado pasivamente al abrir la pestaña `Asistente IA`. Nunca dispara llamadas a Gemini. Muestra `Agente configurado (sin prueba de red)` o `Agente deshabilitado`, el estado del clasificador original y un bloque colapsable de `Configuración técnica` (modelos configurados, límites y nota de conectividad).
2. **`POST /api/agent/consult`:** envía estrictamente `{ "solicitud": "..." }` (cumpliendo `extra="forbid"`). Configura timeout de navegador de `190 s`, **cero reintentos automáticos** (para no duplicar cuota ni ejecuciones), bloqueo contra doble clic concurrente (`enviandoRef`) y `AbortController` para el botón **Dejar de esperar** (informando honestamente que la operación en el servidor puede continuar). Conserva y renderiza la `RespuestaAgente` estructurada (con `id_ejecucion` y `traza`) incluso ante respuestas HTTP `502` o `504`.
3. **`GET /api/agent/logs`:** consulta paginada (`limit=10`, `offset`, `especialista`, `estado`) en la subvista `Historial de ejecuciones`, de solo lectura sobre la tabla `ejecuciones_agente`.
4. **`GET /api/agent/logs/{id_ejecucion}`:** recupera el detalle completo y la traza sanitizada para mostrarlo con `ResultadoAgente` sin ejecutar nuevas llamadas a Gemini.

---

## 5. Manejo de estados, errores y transparencia

| Estado del backend / HTTP | Presentación en UI |
|---|---|
| `ok` | Respuesta principal + Tarjeta del Router + evidencia verificada (clasificaciones / borrador / estadísticas / historial) + traza colapsada. |
| `requiere_aclaracion` | Banner informativo + botón **Completar solicitud** que enfoca el campo de texto aclarando que cada consulta es independiente. |
| `fuera_de_alcance` | Banner de dominio con botones de ejemplo rápido del dominio CritiqAI. |
| `resultado_parcial` | Banner de advertencia + estadísticas reales calculadas sobre las válidas + bloque explícito de reseñas omitidas con índice y motivo. |
| `sin_datos` | Banner informativo `Sin datos registrados` sin gráficos vacíos artificiales. |
| `limite_alcanzado` | Banner de alerta indicando presupuesto agotado y sugerencia de acotar la solicitud. |
| `error_herramienta` | Banner de error controlado garantizando que **no se renderiza ninguna tarjeta de clasificación falsa** si `clasificaciones` está vacío. |
| `error_router` / HTTP `502` | Banner de error del enrutador + `Sin especialista asignado` + traza completa preservada. |
| `error_llm` / HTTP `502` o `504` | Banner diferenciado (`HTTP 504` timeout o error del proveedor) preservando `id_ejecucion` y eventos previos. |
| `error_validacion` / HTTP `422` | Aviso en formulario y validación preventiva en cliente (`1..12 000` caracteres). |
| Agente deshabilitado / HTTP `503` | Banner informativo sobre `GEMINI_API_KEY`, botón de consulta deshabilitado y aviso de continuidad del primer parcial. |
| `traza_persistida: false` | Insignia explícita `La traza no pudo guardarse en SQLite` dentro de **Proceso del agente** y **Métricas técnicas**. |

Durante la espera activa de `POST /api/agent/consult`, la UI **no finge pasos internos en tiempo real** (no hay SSE/WebSockets); muestra un estado honesto con la solicitud enviada, un contador de segundos transcurridos y el botón `Dejar de esperar`.

---

## 6. Visualización de los dos patrones agénticos y del modelo original

- **Patrón 7 — Router y especialistas:**
  - Visible en `TarjetaEspecialista`: muestra el especialista elegido, su descripción, el motivo textual devuelto por Gemini y la barra de *Confianza de enrutamiento declarada por el LLM*, acompañada de la aclaración explícita de que es un valor autodeclarado por el LLM para enrutar y no equivale a la precisión ni a la confianza del clasificador de sentimientos.
  - Etiquetado con la insignia `Patrón 7 — Router y especialistas` en los eventos `inicio_router`, `resultado_router`, `especialista_seleccionado` e `inicio_especialista` de la traza.
- **Patrón 1 — Tool Use:**
  - Visible en el panel expandible **Proceso del agente** (colapsado por defecto en `Nueva consulta` y abierto en detalle histórico): lista las herramientas autorizadas para la ruta y cada evento real (`solicitud_herramienta`, `herramienta_ejecutada`, `herramienta_rechazada`, `herramienta_error`) con `<details>` expandibles que muestran argumentos validados y resultados reales sanitizados.
- **Modelo original (Regresión Logística):**
  - Destacado con el encabezado `Resultado del modelo original — Regresión Logística`, balanza de probabilidades negativa/positiva, confianza numérica y chips de términos clave (`aporte > 0` en verde azulado, `aporte < 0` en carmín).
  - En lotes grupales, `EstadisticasGrupales` subraya `Cálculo determinista en Python sobre el modelo original`.
  - En consultas al historial, `TablaHistorialResenas` subraya `Predicciones históricas en SQLite · Solo lectura (no reclasificadas)`.

---

## 7. Accesibilidad, seguridad y diseño responsivo

- **Seguridad anti-XSS:** `TextoSeguro.jsx` parsea un subconjunto seguro de Markdown produciendo exclusivamente elementos React (`<p>`, `<h4>`, `<ul>`, `<ol>`, `<strong>`, `<em>`, `<code>`), por lo que cualquier etiqueta `<script>` o `<img onerror=...>` devuelta por Gemini o incluida en una reseña se renderiza escapada como texto literal. Verificado con prueba unitaria dedicada.
- **Seguridad de credenciales:** el frontend no lee `.env`, no define variables `VITE_*` sensibles ni expone `GEMINI_API_KEY`. La auditoría del bundle compilado (`frontend/dist/`) confirmó **0 coincidencias** de patrones de credenciales (`AIza`, `VITE_GEMINI`, claves privadas).
- **Accesibilidad:** navegación semántica (`role="tablist"`, `role="tab"`, `aria-selected`, `aria-expanded`, `aria-live="polite"`, `role="alert"`, `role="progressbar"`), atajo `Ctrl+Enter` en el formulario, foco visible (`:focus-visible`) y respeto a `@media (prefers-reduced-motion: reduce)`.
- **Responsividad:** rejillas adaptativas con `min-width: 0` y `overflow-wrap: anywhere` más breakpoints en `960 px`, `760 px` y `420 px` para adaptarse sin desbordamiento horizontal desde `1440 px` y `1024 px` hasta `768 px` y `375 px` (tablas y bloques JSON `<pre>` con scroll interno acotado).

---

## 8. Resultados reales de verificación ejecutada

| Verificación | Comando ejecutado | Resultado real |
|---|---|---|
| Pruebas unitarias frontend (offline) | `npm test` (`vitest run` en `frontend/`) | **16 passed, 0 failed** (5.52 s, 0 advertencias) |
| Compilación de producción Vite | `npm run build` en `frontend/` | **Éxito** (`index.html` 1.09 kB, CSS 35.34 kB, JS 223.08 kB, 1.57 s) |
| Auditoría de secretos y XSS | Inspección sobre `frontend/dist/` y `frontend/src/` | **0 credenciales** en `dist/`; **0 usos ejecutables** de `dangerouslySetInnerHTML` |
| Validación Docker Compose | `docker compose config --quiet` | **Exit code 0** |
| Reconstrucción contenedor | `docker compose up -d --build app` | Imagen `critiqai:1.0` reconstruida (`npm ci` + `vite build` en `node:22-alpine`) y contenedor activo en `8001:8000` |
| Regresión completa backend | `pytest -q` dentro de Docker (`GEMINI_API_KEY=`) | **355 passed, 0 failed** (42.30 s) |
| Endpoints en vivo (`localhost:8001`) | `GET /`, `/api/health`, `/api/preprocess`, `/api/agent/status`, `/api/agent/logs`, `/api/history` | **HTTP 200** en todos; `/api/agent/status` reporta `gemini-3.1-flash-lite` y `conectividad_gemini_verificada: false`; SQLite conserva los 4 registros de `predicciones` y `ag-prueba-persistencia-fase5` |
| Integridad modelo original | `Get-FileHash artifacts/modelo_sentimientos.joblib -Algorithm SHA256` | `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9` (**sin cambios**) |
| Protección Git | `git check-ignore -v .env data/historial.db` | Ambos ignorados por `.gitignore` |

---

## 9. Guía paso a paso para pruebas y demostración en la interfaz web (Casos 1 a 7)

Abra `http://localhost:8001`, verifique en la cabecera `Regresión Logística en línea` y haga clic en la pestaña **Asistente IA**. Confirme que la barra superior indica `Agente configurado (sin prueba de red)` y `Clasificador original disponible (Regresión Logística)`.

1. **Caso 1 — Análisis individual de reseña (`CP-01`):**
   - Haga clic en la tarjeta rápida **Analizar una reseña** (o escriba: *"Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."*) y pulse **Consultar asistente**.
   - **Qué observar:** Router elige `Análisis individual`; aparece la tarjeta `Resultado del modelo original — Regresión Logística` con sentimiento `Negativo`, confianza y términos clave reales; al expandir **Proceso del agente** se ven las etiquetas `Patrón 7 — Router y especialistas` y `Patrón 1 — Tool Use` junto a `clasificar_resena`.
2. **Caso 2 — Borrador de respuesta para atención al cliente (`CP-02`):**
   - Pulse **Nueva consulta**, seleccione **Responder a un cliente** (o escriba: *"Un cliente escribió: El pedido llegó tarde y estoy decepcionado. Ayúdame a responderle."*) y envíe.
   - **Qué observar:** Router cambia de especialista a `Atención al cliente`; aparece la clasificación verificada del modelo original y el bloque independiente **Respuesta sugerida para el cliente** (editable localmente y copiable, marcado como no enviado).
3. **Caso 3 — Análisis grupal de múltiples reseñas (`CP-06`):**
   - Pulse **Nueva consulta**, seleccione **Analizar varias reseñas** (o escriba: *"Analiza estas reseñas: Excelente producto; El pedido llegó roto; Muy buena atención."*) y envíe.
   - **Qué observar:** Router elige `Análisis grupal`; la herramienta `clasificar_lote_resenas` devuelve KPIs deterministas (Recibidas, Procesadas, Omitidas, Positivas, Negativas, Confianza media), gráfico de dona SVG binario y tarjetas individuales verificadas.
4. **Caso 4 — Consulta al historial de reseñas en SQLite:**
   - Pulse **Nueva consulta**, seleccione **Consultar historial** (*"Consulta las últimas cinco reseñas analizadas."*) y envíe.
   - **Qué observar:** `Análisis grupal` ejecuta `consultar_historial_resenas` y muestra la tabla `Registros históricos consultados` en modo solo lectura (sin reclasificar) junto con la interpretación del asistente.
5. **Caso 5 — Solicitud incompleta (`CP-03`):**
   - Escriba únicamente: *"Analiza esta reseña y dime qué responder"* (sin texto de reseña) y envíe.
   - **Qué observar:** Estado `Requiere información adicional`, especialista `Asistente general`, **0 herramientas ejecutadas** en la traza y botón **Completar solicitud**.
6. **Caso 6 — Solicitud fuera de alcance (`CP-04`):**
   - Escriba: *"¿Cuál es la receta para preparar salteñas bolivianas y el clima de mañana?"* y envíe.
   - **Qué observar:** Estado `Fuera de alcance`, especialista `Asistente general`, **0 herramientas ejecutadas** y sugerencias rápidas del dominio CritiqAI.
7. **Caso 7 — Fallo controlado del modelo original (`CP-05`, sin alterar `artifacts/modelo_sentimientos.joblib`):**
   - En la interfaz de producción no existe un interruptor artificial de fallos. Para demostrar `CP-05` de forma controlada y segura sin modificar el archivo del modelo, puede ejecutarse una instancia temporal de Docker apuntando `./artifacts` a un directorio vacío temporal (o ejecutando la prueba dedicada en `pytest` / `scripts/demo_agente.py --caso 7`):
     - Al consultar sobre una reseña, el estado devuelto será `Error en herramienta / modelo` (`error_herramienta`), **no aparecerá ninguna tarjeta de clasificación falsa**, y en **Proceso del agente** quedará registrado el evento `herramienta_error` de `clasificar_resena`.
8. **Verificación del Historial de ejecuciones:**
   - Cambie a la subvista **Historial de ejecuciones**: verifique la tabla paginada desde SQLite, aplique filtros por `Especialista` y `Estado`, compruebe la insignia `Prueba técnica` en `ag-prueba-persistencia-fase5` y pulse **Ver detalle** en cualquier fila para inspeccionar su traza completa sin consumir cuota de Gemini.

---

## 10. Limitaciones y próximos pasos

- **Inspección visual en navegador gráfico:** este entorno de ejecución por consola (CLI) no dispone de una herramienta de navegador gráfico con capturas de pantalla, por lo que la validación automatizada se realizó sobre DOM real simulado con `jsdom` + Vitest (16 pruebas), compilación de producción Vite y verificación HTTP en vivo; se recomienda una revisión visual rápida por parte del usuario en navegador (`1440 px`, `1024 px`, `768 px`, `375 px` y modo claro/oscuro) en `http://localhost:8001`.
- **Pruebas extremo a extremo con Gemini real (`CP-01` a `CP-05`):** no se ejecutaron automáticamente en esta fase para respetar el control de cuota y mantener la separación de fases; permanecen marcadas como `PENDIENTE DE EJECUCIÓN` en `MATRIZ_PRUEBAS.md` para ejecutarse y documentarse en la fase final de pruebas reales e informe técnico.
