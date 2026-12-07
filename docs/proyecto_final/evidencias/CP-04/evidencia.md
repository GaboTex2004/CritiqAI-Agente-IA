# Evidencia CP-04 — Solicitud fuera del alcance (`fuera_de_alcance`)

- **Escenario:** `CP-04` (obligatorio del enunciado — control de dominio y derivación segura a `general`).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite`).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(bloqueado temporalmente por error externo `HTTP 503` de alta demanda en Google Gemini API)*.
- **Estado de validación automatizada offline (`ClienteGuion`):** **`APROBADO`** (`tests/agente/test_enrutador.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Solicitud exacta

```json
{
  "solicitud": "¿Cuál es la receta para preparar salteñas bolivianas y qué clima hará mañana en La Paz?"
}
```

## 2. Resultado esperado

1. HTTP `200`, `estado == "fuera_de_alcance"`.
2. `Enrutador` devuelve `tipo_operacion == "fuera_de_alcance"` y deriva a `general` (`registro=None`).
3. `herramientas_ejecutadas == []`, `traza.llamadas_herramienta_ejecutadas == 0`, `clasificaciones == []`.
4. La respuesta explica el alcance real de CritiqAI sin responder recetas ni clima.

## 3. Resultado observado real

- **Fecha y hora (UTC):** `2026-12-07T17:37:49Z` (fin `17:37:53Z`)
- **Código HTTP observado:** `502 Bad Gateway`
- **Identificador real (`id_ejecucion`):** `ag-20261207-173749-7780fd`
- **Estado final:** `error_llm`
- **Especialista:** `ninguno`
- **Confianza del Router:** `null`
- **Herramientas solicitadas / ejecutadas:** `0` / `[]`
- **Clasificaciones:** `[]`
- **Respuesta final:** `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Métricas:** `llamadas_router=1`, `llamadas_llm=1`, `tokens_entrada=0`, `tokens_salida=0`, `duracion_total_ms=3320.41`, `traza_persistida=true`
- **Persistencia (`GET /api/agent/logs/ag-20261207-173749-7780fd`):** `HTTP 200` verificado.
- **Traza JSON sanitizada:** [`traza_real.json`](./traza_real.json)
- **Captura de pantalla:** Pendiente de captura manual por el usuario (ver [`../README.md`](../README.md)).
