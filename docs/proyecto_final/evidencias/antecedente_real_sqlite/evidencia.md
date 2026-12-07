# Antecedente real verificado en SQLite — Ejecuciones exitosas con Gemini (`gemini-3.1-flash-lite`)

> **Aclaración metodológica:** Las dos ejecuciones registradas aquí fueron realizadas el **2026-12-07 entre `01:21:54Z` y `01:26:20Z`** (tras aplicar la corrección `response_json_schema` en commit `70b2790`) usando el texto de la acción rápida de la interfaz web (`"Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."`), el cual difiere ligeramente del enunciado exacto documentado para `CP-01` en `MATRIZ_PRUEBAS.md`. Por rigor probatorio, **no se usan para marcar `CP-01` como aprobado**, sino como evidencia real verificable de que el flujo completo **Router (`responseJsonSchema`) → Especialista → Tool Use (`clasificar_resena`) → `ServicioModelo` real → SQLite** funciona extremo a extremo con `gemini-3.1-flash-lite` cuando el proveedor no presenta saturación `503`.

## 1. Resumen de ejecuciones reales persistidas (`GET /api/agent/logs/{id_ejecucion}`)

| Campo | Ejecución 1 | Ejecución 2 |
|---|---|---|
| **`id_ejecucion`** | `ag-20261207-012154-e961b1` | `ag-20261207-012611-ebe8cd` |
| **Fecha inicio / fin (UTC)** | `2026-12-07T01:21:54Z` → `01:21:59Z` | `2026-12-07T01:26:11Z` → `01:26:20Z` |
| **Estado final** | `ok` | `ok` |
| **Modelo Router / Especialista** | `gemini-3.1-flash-lite` / `gemini-3.1-flash-lite` | `gemini-3.1-flash-lite` / `gemini-3.1-flash-lite` |
| **Especialista elegido** | `analisis_individual` (`confianza=1.0`) | `analisis_individual` (`confianza=1.0`) |
| **Herramientas solicitadas / ejecutadas** | `1` / `["clasificar_resena"]` | `1` / `["clasificar_resena"]` |
| **Clasificación real (`ServicioModelo`)** | `negativo` · confianza `0.9747` (`neg=0.9747`, `pos=0.0253`) | `negativo` · confianza `0.9747` (`neg=0.9747`, `pos=0.0253`) |
| **Contraste con `POST /api/predict` (`predicciones.id=5`)** | Coincidencia exacta (`negativo`, `0.9747`, `0.0253/0.9747`) | Coincidencia exacta (`negativo`, `0.9747`, `0.0253/0.9747`) |
| **Llamadas LLM / Router** | `3` / `1` | `3` / `1` |
| **Tokens (entrada / salida)** | `2081` / `526` | `2081` / `524` |
| **Duración total** | `4701.73 ms` | `9225.54 ms` |
| **Persistencia tras reinicio Docker** | Verificada (`HTTP 200` en `/api/agent/logs/{id}`) | Verificada (`HTTP 200` en `/api/agent/logs/{id}`) |
| **Traza JSON sanitizada** | [`traza_ag-20261207-012154-e961b1.json`](./traza_ag-20261207-012154-e961b1.json) | [`traza_ag-20261207-012611-ebe8cd.json`](./traza_ag-20261207-012611-ebe8cd.json) |

## 2. Evaluación rigurosa frente a los requisitos de `CP-01`

Se verificaron programáticamente ambos registros en el contenedor Docker contra la inferencia directa de `ServicioModelo.predecir("El producto llegó roto y nadie respondió mis mensajes.")` sobre `artifacts/modelo_sentimientos.joblib`:

| Criterio de `CP-01` | `ag-20261207-012154-e961b1` | `ag-20261207-012611-ebe8cd` |
|---|---|---|
| Router real selecciona `analisis_individual` (`confianza >= 0.6`) | **Cumple** (`1.0`) | **Cumple** (`1.0`) |
| Gemini solicita `clasificar_resena` con `id_llamada` real | **Cumple** (`call_3982164053779496520`) | **Cumple** (`call_2399754619168702947`) |
| Python ejecuta `ServicioModelo` real (`Regresión Logística`) | **Cumple** (`14.01 ms`) | **Cumple** (`15.97 ms`) |
| Coincidencia exacta de `sentimiento` (`negativo`) | **Cumple** (`true`) | **Cumple** (`true`) |
| Coincidencia exacta de `confianza` (`0.9747`) | **Cumple** (`true`) | **Cumple** (`true`) |
| Coincidencia exacta de `probabilidades` (`neg=0.9747`, `pos=0.0253`) | **Cumple** (`true`) | **Cumple** (`true`) |
| Coincidencia exacta de los `8` `terminos_clave` y sus aportes | **Cumple** (`true`) | **Cumple** (`true`) |
| Respuesta cita sentimiento, confianza (`97.47 %`) y propone acciones | **Cumple** (`true`) | **Cumple** (`true`) |
| Persistencia verificable en `GET /api/agent/logs/{id}` tras reinicio Docker | **Cumple** (`HTTP 200`) | **Cumple** (`HTTP 200`) |
| **Coincidencia literal con la entrada exacta de `CP-01` en `MATRIZ_PRUEBAS.md`** | **No coincide literalmente** *(usó la plantilla rápida de UI)* | **No coincide literalmente** *(usó la plantilla rápida de UI)* |

### Dictamen técnico
- **Frente al enunciado oficial del examen (Sección 5, Caso 1: *"Solicitud válida que utiliza el modelo del primer parcial"*):** ambos registros **cumplen al 100 % todos los requisitos funcionales y de verificación contra Regresión Logística** (ejecución real con Gemini + Tool Use + coincidencia exacta campo por campo + traza persistida).
- **Frente a la entrada literal definida para `CP-01` en `MATRIZ_PRUEBAS.md`:** difieren en el texto de la reseña (*"El producto llegó roto y nadie respondió mis mensajes."* vs *"El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes."*). Por rigor documental, **`CP-01` con la entrada literal de la matriz se mantiene `PENDIENTE`** hasta que Gemini deje de responder `503`, mientras estos dos antecedentes se conservan como **evidencia real verificada equivalente del requisito funcional #1**.
