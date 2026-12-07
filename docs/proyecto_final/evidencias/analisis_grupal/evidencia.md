# Evidencia CP-06 — Análisis grupal de múltiples reseñas (`analisis_grupal`)

- **Escenario:** Prueba adicional prioritaria — `CP-06` (`analisis_grupal` + `clasificar_lote_resenas` + estadísticas deterministas en Python).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite` + `artifacts/modelo_sentimientos.joblib`).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(bloqueado temporalmente por error externo `HTTP 503` de alta demanda en Google Gemini API)*.
- **Estado de validación automatizada offline (`ClienteGuion` + `ServicioModelo` real):** **`APROBADO`** (`tests/agente/test_herramientas.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Solicitud exacta

```json
{
  "solicitud": "Analiza estas tres reseñas: Excelente producto; El pedido llegó roto; Muy buena atención."
}
```

## 2. Referencia directa del modelo original (`ServicioModelo.predecir`) y estadísticas deterministas esperadas

- `"Excelente producto"` → `positivo` (`confianza: 0.9968`, `neg: 0.0032`, `pos: 0.9968`)
- `"El pedido llegó roto"` → `negativo` (`confianza: 0.9463`, `neg: 0.9463`, `pos: 0.0537`)
- `"Muy buena atención"` → `positivo` (`confianza: 0.9819`, `neg: 0.0181`, `pos: 0.9819`)
- **Estadísticas exactas en Python:** `total_recibidas=3`, `total_procesadas=3`, `total_omitidas=0`, `conteos={"negativo": 1, "positivo": 2}`, `porcentajes={"negativo": 33.33, "positivo": 66.67}`, `confianza_media=0.975`.
- **Archivo JSON:** [`predicciones_modelo_original.json`](./predicciones_modelo_original.json)

## 3. Resultado esperado

1. HTTP `200`, `estado == "ok"`.
2. `Enrutador` selecciona `analisis_grupal` (`tipo_operacion == "clasificacion_grupal"`).
3. El especialista ejecuta `clasificar_lote_resenas` con las 3 reseñas.
4. `estadisticas` y `clasificaciones` coinciden exactamente con los valores deterministas calculados sobre `ServicioModelo`.

## 4. Resultado observado real

- **Fecha y hora (UTC):** `2026-12-07T17:37:55Z` (fin `17:38:01Z`)
- **Código HTTP observado:** `502 Bad Gateway`
- **Identificador real (`id_ejecucion`):** `ag-20261207-173755-21da9c`
- **Estado final:** `error_llm`
- **Especialista:** `ninguno`
- **Confianza del Router:** `null`
- **Herramientas solicitadas / ejecutadas:** `0` / `[]`
- **Clasificaciones / Estadísticas:** `[]` / `null`
- **Respuesta final:** `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Métricas:** `llamadas_router=1`, `llamadas_llm=1`, `tokens_entrada=0`, `tokens_salida=0`, `duracion_total_ms=5822.02`, `traza_persistida=true`
- **Persistencia (`GET /api/agent/logs/ag-20261207-173755-21da9c`):** `HTTP 200` verificado.
- **Traza JSON sanitizada:** [`traza_real.json`](./traza_real.json)
- **Captura de pantalla:** Pendiente de captura manual por el usuario (ver [`../README.md`](../README.md)).
