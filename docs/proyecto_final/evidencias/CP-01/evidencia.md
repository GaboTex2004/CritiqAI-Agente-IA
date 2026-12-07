# Evidencia CP-01 — Solicitud válida que utiliza el modelo original (`analisis_individual`)

- **Escenario:** `CP-01` (obligatorio del enunciado — Patrón 7 Router + Patrón 1 Tool Use + modelo original).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite` + `artifacts/modelo_sentimientos.joblib`).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(bloqueado temporalmente por error externo `HTTP 503` de alta demanda en Google Gemini API; no se inventaron resultados ni se sustituyeron por `ClienteGuion`)*.
- **Estado de validación automatizada offline (`ClienteGuion` + `ServicioModelo` real):** **`APROBADO`** (`tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Solicitud exacta

```json
{
  "solicitud": "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'"
}
```

## 2. Referencia directa del modelo original (`POST /api/predict`)

Para contrastar cualquier clasificación futura del agente contra la fuente única de verdad (`artifacts/modelo_sentimientos.joblib`, SHA-256 `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9`), se ejecutó la predicción directa en vivo (`POST http://localhost:8001/api/predict`, registro SQLite `predicciones.id = 6`):

- **Sentimiento:** `negativo`
- **Confianza:** `0.979` (`97.9 %`)
- **Probabilidades:** `{"negativo": 0.979, "positivo": 0.021}`
- **Texto procesado:** `product lleg rot caj veni abiert vendedor nunc respondi mensaj`
- **Términos clave principales:** `rot` (`-1.2487`), `abiert` (`-0.5094`), `lleg` (`-0.4570`), `veni abiert` (`-0.4532`), `veni` (`-0.3726`), `nunc` (`-0.2612`), `respondi` (`-0.2302`).
- **Archivo JSON:** [`prediccion_modelo_original.json`](./prediccion_modelo_original.json)

## 3. Resultado esperado

1. HTTP `200`, `estado == "ok"`.
2. `Enrutador` selecciona `analisis_individual` con `confianza >= 0.6`.
3. El especialista solicita y Python ejecuta `clasificar_resena` sobre `ServicioModelo`.
4. `clasificaciones[0]` coincide exactamente con `negativo`, confianza `0.979` y probabilidades `{"negativo": 0.979, "positivo": 0.021}`.
5. Respuesta final fundamentada en el clasificador con acciones operativas para el negocio.
6. Persistencia verificable vía `GET /api/agent/logs/{id_ejecucion}`.

## 4. Resultado observado real (3 intentos controlados)

| Campo | Intento 1 (ronda inicial) | Intento 2 (sonda autorizada) | Intento 3 (recuperación Fase 7) |
|---|---|---|---|
| **Fecha y hora (UTC)** | `2026-12-07T17:37:06Z` | `2026-12-07T17:52:25Z` | `2026-12-07T18:09:51Z` |
| **Código HTTP observado** | `502 Bad Gateway` | `502 Bad Gateway` | `502 Bad Gateway` |
| **Identificador real (`id_ejecucion`)** | `ag-20261207-173706-38e747` | `ag-20261207-175225-337df2` | `ag-20261207-180951-7d764a` |
| **Estado final** | `error_llm` | `error_llm` | `error_llm` |
| **Especialista** | `ninguno` | `ninguno` | `ninguno` |
| **Confianza del Router** | `null` | `null` | `null` |
| **Herramientas solicitadas / ejecutadas** | `0` / `[]` | `0` / `[]` | `0` / `[]` |
| **Clasificaciones devueltas** | `[]` *(cero alucinaciones)* | `[]` *(cero alucinaciones)* | `[]` *(cero alucinaciones)* |
| **Métricas** | `llamadas_router=1`, `llamadas_llm=1`, `tokens=0/0`, `duracion=4463.33 ms`, `traza_persistida=true` | `llamadas_router=1`, `llamadas_llm=1`, `tokens=0/0`, `duracion=6779.13 ms`, `traza_persistida=true` | `llamadas_router=1`, `llamadas_llm=1`, `tokens=0/0`, `duracion=3628.15 ms`, `traza_persistida=true` |
| **Persistencia (`GET /api/agent/logs/{id}`)** | `HTTP 200` verificado | `HTTP 200` verificado | `HTTP 200` verificado |
| **Traza JSON sanitizada** | [`traza_real_intento_1.json`](./traza_real_intento_1.json) | [`traza_real_intento_2.json`](./traza_real_intento_2.json) | [`traza_real_intento_3.json`](./traza_real_intento_3.json) |

### Respuesta final observada

> `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`

## 5. Diagnóstico y observaciones

- **Causa raíz confirmada:** Sobrecarga temporal externa de Google Gemini API (`503 UNAVAILABLE — high demand`) en `gemini-3.1-flash-lite` sostenida entre `17:28 UTC` y `18:09 UTC`. Tras el fallo del intento 3 (`ag-20261207-180951-7d764a`), se detuvieron de inmediato las llamadas reales sin ejecutar los 6 escenarios restantes, respetando la política de no realizar reintentos ilimitados.
- **No es un error de esquema ni de credenciales:** No apareció ningún error `400` (`additional_properties`) ni `401/403`. Además, existen dos ejecuciones reales previas persistidas en SQLite del mismo día (`2026-12-07T01:21:54Z` y `2026-12-07T01:26:11Z`, ver [`../antecedente_real_sqlite/evidencia.md`](../antecedente_real_sqlite/evidencia.md)) que completaron exitosamente el flujo `analisis_individual` + `clasificar_resena` con `gemini-3.1-flash-lite`.
- **Comportamiento seguro verificado:** El orquestador mantuvo `especialista="ninguno"`, `clasificaciones=[]`, `herramientas_ejecutadas=[]`, sanitizó el mensaje y persistió la traza completa en SQLite.
- **Captura de pantalla:** Pendiente de captura manual por el usuario en `http://localhost:8001` (ver [`../README.md`](../README.md)).
