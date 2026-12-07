# Evidencia CP-16 — Consulta histórica en SQLite (`analisis_grupal`)

- **Escenario:** Prueba adicional prioritaria — `CP-16` (`analisis_grupal` + `consultar_historial_resenas` en modo solo lectura sobre SQLite).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite` + `data/historial.db`).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(bloqueado temporalmente por error externo `HTTP 503` de alta demanda en Google Gemini API)*.
- **Estado de validación automatizada offline (`ClienteGuion` + SQLite temporal):** **`APROBADO`** (`tests/agente/test_herramientas.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Solicitud exacta

```json
{
  "solicitud": "Consulta las últimas cinco reseñas analizadas."
}
```

## 2. Resultado esperado

1. HTTP `200`, `estado == "ok"`.
2. `Enrutador` selecciona `analisis_grupal` (`tipo_operacion == "consulta_historica"`, `requiere_clasificacion == false`).
3. El especialista ejecuta únicamente `consultar_historial_resenas(limite=5)` sobre SQLite.
4. `registros_historial` contiene hasta 5 registros reales de `predicciones` (sin reclasificar) y `clasificaciones == []`, diferenciando explícitamente datos históricos de clasificaciones nuevas.

## 3. Resultado observado real

- **Fecha y hora (UTC):** `2026-12-07T17:38:03Z` (fin `17:39:05Z`)
- **Código HTTP observado:** `502 Bad Gateway`
- **Identificador real (`id_ejecucion`):** `ag-20261207-173803-54de6b`
- **Estado final:** `error_llm`
- **Especialista:** `ninguno`
- **Confianza del Router:** `null`
- **Herramientas solicitadas / ejecutadas:** `0` / `[]`
- **Registros históricos / Clasificaciones:** `[]` / `[]`
- **Respuesta final:** `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Métricas:** `llamadas_router=1`, `llamadas_llm=1`, `tokens_entrada=0`, `tokens_salida=0`, `duracion_total_ms=62069.07`, `traza_persistida=true`
- **Persistencia (`GET /api/agent/logs/ag-20261207-173803-54de6b`):** `HTTP 200` verificado.
- **Traza JSON sanitizada:** [`traza_real.json`](./traza_real.json)
- **Captura de pantalla:** Pendiente de captura manual por el usuario (ver [`../README.md`](../README.md)).
