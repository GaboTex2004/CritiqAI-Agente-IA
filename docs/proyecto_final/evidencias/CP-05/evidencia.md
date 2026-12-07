# Evidencia CP-05 — Fallo controlado del servicio original de predicción (**FALLO INDUCIDO DE PRUEBA**)

> **AVISO EXPLÍCITO:** Esta prueba corresponde a un **fallo inducido mediante inyección de dependencias en CLI** (`scripts/demo_agente.py --caso 7 --json-traza`). No es un fallo espontáneo del sistema, no elimina ni modifica `artifacts/modelo_sentimientos.joblib` (SHA-256 intacto) y no habilita ninguna opción de simulación de fallos en los endpoints HTTP públicos.

- **Escenario:** `CP-05` (obligatorio del enunciado — resiliencia y prohibición de clasificaciones inventadas).
- **Modalidad:** CLI en contenedor Docker (`scripts/demo_agente.py`, sin código HTTP aplicable).
- **Commit Git auditado:** `49361e3` (rama `test/agente-ia`).
- **Estado de validación real (Gemini):** **`PENDIENTE`** *(Gemini devolvió `503 high demand` en la llamada del Enrutador antes de llegar al intento de invocación de `clasificar_resena`)*.
- **Estado de validación automatizada offline (`ClienteGuion` + `servicio_sin_modelo`):** **`APROBADO`** (`tests/agente/test_herramientas.py`, `tests/agente/test_tool_use.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).

## 1. Comando ejecutado y solicitud exacta

```powershell
docker compose exec -T app python scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza
```

- **Solicitud exacta:** `Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'`
- **Clasificador ML inyectado para la prueba:** `ServicioModelo` apuntando a un directorio temporal vacío (`Clasificador ML listo: False`).
- **Código HTTP observado:** *No aplica (ejecución vía CLI; no se inventa código HTTP).*

## 2. Resultado esperado

1. `Enrutador` (Gemini) selecciona `analisis_individual`.
2. El especialista intenta invocar `clasificar_resena`.
3. `RegistroHerramientas` captura la indisponibilidad y devuelve error controlado (`MODELO_NO_DISPONIBLE`).
4. `OrquestadorCritiqAI` fija `estado == "error_herramienta"`, `clasificaciones == []`, mensaje claro sin sentimiento inventado y traza completa.

## 3. Resultado observado real (CLI)

- **Fecha y hora (UTC):** `2026-12-07T17:28:17Z` (fin `17:28:19Z`)
- **Código de salida CLI:** `1`
- **Identificador real (`execution_id`):** `ag-20261207-172817-8238d1`
- **Estado final observado:** `error_llm` *(fallo externo 503 del proveedor en la etapa del Router, previo al especialista)*
- **Especialista:** `ninguno`
- **Confianza del Router:** `null`
- **Herramientas solicitadas / ejecutadas:** `0` / `ninguna`
- **Clasificaciones:** `[]`
- **Respuesta final:** `No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Métricas:** `llamadas_router=1`, `llamadas_llm=1`, `tokens_entrada=0`, `tokens_salida=0`, `duracion_total_ms=2686.62`
- **Registro completo del script:** [`registro_cli_completo.txt`](./registro_cli_completo.txt)
- **Traza JSON sanitizada:** [`traza_real.json`](./traza_real.json)
- **Nota sobre SQLite:** `scripts/demo_agente.py` ejecuta `OrquestadorCritiqAI` directamente por CLI y no escribe en `ejecuciones_agente` (la persistencia automática vive en `POST /api/agent/consult`); por ello el registro completo del script se conserva en `registro_cli_completo.txt`.
- **Captura de pantalla:** Pendiente de captura de terminal/evidencia tras re-ejecución exitosa cuando Gemini normalice su demanda (ver [`../README.md`](../README.md)).
