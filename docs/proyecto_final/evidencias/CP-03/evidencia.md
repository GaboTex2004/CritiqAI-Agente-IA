# Evidencia CP-03 — Solicitud incompleta (`requiere_aclaracion`)

- **Escenario:** `CP-03` (obligatorio del enunciado — decisión dinámica ante ausencia de texto de reseña).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite`).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(bloqueado temporalmente por error externo `HTTP 503` de alta demanda en Google Gemini API)*.
- **Estado de validación automatizada offline (`ClienteGuion`):** **`APROBADO`** (`tests/agente/test_enrutador.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Solicitud exacta

```json
{
  "solicitud": "Por favor clasifica la reseña del cliente y redáctale una respuesta."
}
```

## 2. Resultado esperado

1. HTTP `200`, `estado == "requiere_aclaracion"`.
2. `Enrutador` marca `requiere_aclaracion == true` (o `tipo_operacion == "aclaracion"`) y deriva al especialista `general` (`registro=None`).
3. `herramientas_ejecutadas == []`, `traza.llamadas_herramienta_ejecutadas == 0`, `clasificaciones == []`.
4. La respuesta solicita explícitamente el texto de la reseña sin inventar ninguna reseña ni predicción.

## 3. Resultado observado real

- **Fecha y hora (UTC):** `2026-12-07T17:37:31Z` (fin `17:37:47Z`)
- **Código HTTP observado:** `502 Bad Gateway`
- **Identificador real (`id_ejecucion`):** `ag-20261207-173731-d636e0`
- **Estado final:** `error_llm`
- **Especialista:** `ninguno`
- **Confianza del Router:** `null`
- **Herramientas solicitadas / ejecutadas:** `0` / `[]`
- **Clasificaciones:** `[]`
- **Respuesta final:** `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Métricas:** `llamadas_router=1`, `llamadas_llm=1`, `tokens_entrada=0`, `tokens_salida=0`, `duracion_total_ms=16524.53`, `traza_persistida=true`
- **Persistencia (`GET /api/agent/logs/ag-20261207-173731-d636e0`):** `HTTP 200` verificado.
- **Traza JSON sanitizada:** [`traza_real.json`](./traza_real.json)
- **Captura de pantalla:** Pendiente de captura manual por el usuario (ver [`../README.md`](../README.md)).
