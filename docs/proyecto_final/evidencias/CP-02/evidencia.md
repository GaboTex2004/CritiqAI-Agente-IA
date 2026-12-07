# Evidencia CP-02 — Solicitud válida que activa otro especialista (`atencion_cliente`)

- **Escenario:** `CP-02` (obligatorio del enunciado — evidencia el efecto del Patrón 7 Router y especialistas con distinta ruta respecto a CP-01).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite` + `artifacts/modelo_sentimientos.joblib`).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(bloqueado temporalmente por error externo `HTTP 503` de alta demanda en Google Gemini API)*.
- **Estado de validación automatizada offline (`ClienteGuion` + `ServicioModelo` real):** **`APROBADO`** (`tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Solicitud exacta

```json
{
  "solicitud": "Un cliente dejó esta reseña: 'Llegó antes de lo previsto, excelente calidad y muy bien empacado, lo recomiendo totalmente.' Redáctame una respuesta cordial para enviarle."
}
```

## 2. Referencia directa del modelo original (`ServicioModelo.predecir`)

- **Sentimiento:** `positivo`
- **Confianza:** `0.9996` (`99.96 %`)
- **Probabilidades:** `{"negativo": 0.0004, "positivo": 0.9996}`
- **Términos clave principales:** `excelent` (`+2.3777`), `recom` (`+1.6182`), `muy bien` (`+1.1978`), `previst` (`+0.9337`), `bien` (`+0.7974`).
- **Archivo JSON:** [`prediccion_modelo_original.json`](./prediccion_modelo_original.json)

## 3. Resultado esperado

1. HTTP `200`, `estado == "ok"`.
2. `Enrutador` selecciona `atencion_cliente` (ruta distinta de `analisis_individual`) con `confianza >= 0.6`.
3. El especialista ejecuta `clasificar_resena` obteniendo `positivo` (`0.9996`).
4. Se genera `borrador_respuesta_cliente` cordial y empático dirigido al cliente, con propósito distinto al diagnóstico interno de CP-01.

## 4. Resultado observado real

- **Fecha y hora (UTC):** `2026-12-07T17:37:13Z` (fin `17:37:28Z`)
- **Código HTTP observado:** `502 Bad Gateway`
- **Identificador real (`id_ejecucion`):** `ag-20261207-173713-c8582f`
- **Estado final:** `error_llm`
- **Especialista:** `ninguno`
- **Confianza del Router:** `null`
- **Herramientas solicitadas / ejecutadas:** `0` / `[]`
- **Clasificaciones / Borrador:** `[]` / `null`
- **Respuesta final:** `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Métricas:** `llamadas_router=1`, `llamadas_llm=1`, `tokens_entrada=0`, `tokens_salida=0`, `duracion_total_ms=15332.83`, `traza_persistida=true`
- **Persistencia (`GET /api/agent/logs/ag-20261207-173713-c8582f`):** `HTTP 200` verificado.
- **Traza JSON sanitizada:** [`traza_real.json`](./traza_real.json)
- **Captura de pantalla:** Pendiente de captura manual por el usuario (ver [`../README.md`](../README.md)).
