# Evidencia CP-01 — Solicitud válida que utiliza el modelo original (`analisis_individual`)

- **Escenario:** `CP-01` (escenario obligatorio #1 del enunciado: *"Solicitud válida que utiliza el modelo del primer parcial"* — Patrón 7 Router + Patrón 1 Tool Use + modelo original).
- **Modalidad:** Funcional real vía HTTP (`POST http://localhost:8001/api/agent/consult`, `gemini-3.1-flash-lite` + `artifacts/modelo_sentimientos.joblib`).
- **Estado de validación automatizada offline (`ClienteGuion` + `ServicioModelo` real):** **`APROBADO`** (`tests/agente/test_orquestador.py`, `tests/agente/test_api_agente.py`).
- **Estado de validación real (Gemini API):**
  - **Variante reproducible `CP-01A` (plantilla rápida de la UI — satisface el escenario obligatorio #1 del enunciado):** **`APROBADO`** (`ag-20261207-012611-ebe8cd`, replicado por `ag-20261207-012154-e961b1`).
  - **Variante literal alternativa `CP-01B` (enunciado redactado en Fase 0):** **`PENDIENTE`** *(4 intentos controlados bloqueados temporalmente por error externo `HTTP 503 high demand` de Google Gemini API; se conservan todas sus trazas)*.

---

## 1. Variante reproducible exitosa `CP-01A` (**APROBADO EN GEMINI REAL**)

El enunciado oficial exige una solicitud válida que utilice el modelo del primer parcial, sin imponer un texto literal fijo. Las dos ejecuciones reales persistidas en SQLite (`2026-12-07T01:21–01:26Z`) utilizaron la solicitud exacta de la acción rápida principal del Asistente IA y cumplieron el 100 % de los criterios de verificación:

### Solicitud exacta (`CP-01A`)
```json
{
  "solicitud": "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."
}
```

### Resultados observados y contraste con el modelo original (`ServicioModelo`)

| Campo | Ejecución principal (`CP-01A`) | Réplica verificada |
|---|---|---|
| **Identificador real (`id_ejecucion`)** | `ag-20261207-012611-ebe8cd` | `ag-20261207-012154-e961b1` |
| **Fecha y hora (UTC)** | `2026-12-07T01:26:11Z` → `01:26:20Z` | `2026-12-07T01:21:54Z` → `01:21:59Z` |
| **Estado final** | `ok` (`HTTP 200`) | `ok` (`HTTP 200`) |
| **Especialista elegido (Router)** | `analisis_individual` (`confianza=1.0`, `tipo_operacion="clasificacion_individual"`) | `analisis_individual` (`confianza=1.0`, `tipo_operacion="clasificacion_individual"`) |
| **Herramienta solicitada / ejecutada** | `clasificar_resena` (`id_llamada=call_2399754619168702947`, `15.97 ms`) | `clasificar_resena` (`id_llamada=call_3982164053779496520`, `14.01 ms`) |
| **Clasificación real (`ServicioModelo`)** | `negativo`, confianza `0.9747`, probs `{"negativo": 0.9747, "positivo": 0.0253}`, `8` términos clave (`rot`, `nadi`, `lleg`, `respondi`, ...) | `negativo`, confianza `0.9747`, probs `{"negativo": 0.9747, "positivo": 0.0253}`, `8` términos clave |
| **Coincidencia exacta vs. `ServicioModelo.predecir()` y `predicciones.id=5`** | **100 % exacta** (sentimiento, confianza, probabilidades y 8 términos clave) | **100 % exacta** |
| **Métricas** | `llamadas_router=1`, `llamadas_llm=3`, `tokens=2081/524`, `duracion=9225.54 ms` | `llamadas_router=1`, `llamadas_llm=3`, `tokens=2081/526`, `duracion=4701.73 ms` |
| **Persistencia SQLite (`GET /api/agent/logs/{id}`)** | `HTTP 200` verificado tras reinicio Docker | `HTTP 200` verificado tras reinicio Docker |
| **Traza JSON sanitizada** | [`../antecedente_real_sqlite/traza_ag-20261207-012611-ebe8cd.json`](../antecedente_real_sqlite/traza_ag-20261207-012611-ebe8cd.json) | [`../antecedente_real_sqlite/traza_ag-20261207-012154-e961b1.json`](../antecedente_real_sqlite/traza_ag-20261207-012154-e961b1.json) |

---

## 2. Variante literal alternativa `CP-01B` (**PENDIENTE por `HTTP 503` externo**)

### Solicitud exacta (`CP-01B`)
```json
{
  "solicitud": "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'"
}
```

### Referencia directa del modelo original (`POST /api/predict`, `predicciones.id = 6`)
- **Sentimiento:** `negativo` · **Confianza:** `0.979` (`97.9 %`) · **Probabilidades:** `{"negativo": 0.979, "positivo": 0.021}`
- **Términos clave:** `rot` (`-1.2487`), `abiert` (`-0.5094`), `lleg` (`-0.4570`), `veni abiert` (`-0.4532`), `veni` (`-0.3726`), `nunc` (`-0.2612`), `respondi` (`-0.2302`).
- **Archivo JSON:** [`prediccion_modelo_original.json`](./prediccion_modelo_original.json)

### Resultado observado real (4 intentos controlados conservados)

| Campo | Intento 1 (Fase 7) | Intento 2 (sonda Fase 7) | Intento 3 (cierre Fase 7) | Intento 4 (recuperación Fase 9) |
|---|---|---|---|---|
| **Fecha y hora (UTC)** | `2026-12-07T17:37:06Z` | `2026-12-07T17:52:25Z` | `2026-12-07T18:09:51Z` | `2026-12-07T18:32:18Z` |
| **Código HTTP observado** | `502 Bad Gateway` | `502 Bad Gateway` | `502 Bad Gateway` | `502 Bad Gateway` |
| **Identificador real (`id_ejecucion`)** | `ag-20261207-173706-38e747` | `ag-20261207-175225-337df2` | `ag-20261207-180951-7d764a` | `ag-20261207-183218-6dbcd6` |
| **Estado final** | `error_llm` | `error_llm` | `error_llm` | `error_llm` |
| **Especialista / Herramientas / Clasificaciones** | `ninguno` / `[]` / `[]` | `ninguno` / `[]` / `[]` | `ninguno` / `[]` / `[]` | `ninguno` / `[]` / `[]` |
| **Duración total** | `4463.33 ms` | `6779.13 ms` | `3628.15 ms` | `26187.66 ms` |
| **Persistencia (`GET /api/agent/logs/{id}`)** | `HTTP 200` | `HTTP 200` | `HTTP 200` | `HTTP 200` |
| **Traza JSON sanitizada** | [`traza_real_intento_1.json`](./traza_real_intento_1.json) | [`traza_real_intento_2.json`](./traza_real_intento_2.json) | [`traza_real_intento_3.json`](./traza_real_intento_3.json) | [`traza_real_intento_4.json`](./traza_real_intento_4.json) |

- **Error devuelto en los 4 intentos:** `Error del proveedor Gemini (código 503): This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`
- **Comportamiento seguro verificado:** cero errores `400` de esquema, cero clasificaciones inventadas (`clasificaciones=[]`), cero filtración de credenciales y trazas persistidas en SQLite.
- **Captura de pantalla:** Pendiente de captura manual por el usuario en `http://localhost:8001` (puede capturarse tanto el detalle histórico de `ag-20261207-012611-ebe8cd` como una nueva consulta en vivo al normalizarse Gemini; ver [`../README.md`](../README.md)).
