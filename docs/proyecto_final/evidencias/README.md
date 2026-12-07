# Índice de Evidencias — Fase 7 (CritiqAI Agent)

Esta carpeta almacena las evidencias reales sanitizadas recopiladas durante la auditoría final (Fase 7) en la rama `test/agente-ia` sobre el commit `49361e3`. Ningún archivo contiene `GEMINI_API_KEY`, cabeceras de autenticación, `thought_signature`, razonamiento privado ni bases SQLite completas.

## 1. Índice de escenarios y archivos

| Escenario | Modalidad | ID(s) de ejecución reales | Estado real (Gemini) | Estado offline (`ClienteGuion`) | Carpeta |
|---|---|---|---|---|---|
| **CP-01A** Análisis individual *(variante reproducible UI — satisface Caso 1 del enunciado)* | HTTP `POST /api/agent/consult` (`2026-12-07T01:21–01:26Z`) | `ag-20261207-012611-ebe8cd`, `ag-20261207-012154-e961b1` | **`APROBADO`** *(100 % exacto vs. `ServicioModelo`)* | `APROBADO` | [`CP-01/`](./CP-01/evidencia.md) · [`antecedente_real_sqlite/`](./antecedente_real_sqlite/evidencia.md) |
| **CP-01B** Análisis individual *(entrada literal alternativa)* | HTTP `POST /api/agent/consult` (`17:37Z–18:32Z`) | `ag-20261207-173706-38e747`, `ag-20261207-175225-337df2`, `ag-20261207-180951-7d764a`, `ag-20261207-183218-6dbcd6` | `PENDIENTE` *(503 proveedor en 4 intentos)* | `APROBADO` | [`CP-01/`](./CP-01/evidencia.md) |
| **CP-02** Atención al cliente | HTTP `POST /api/agent/consult` | `ag-20261207-173713-c8582f` | `PENDIENTE` *(503 proveedor)* | `APROBADO` | [`CP-02/`](./CP-02/evidencia.md) |
| **CP-03** Solicitud incompleta | HTTP `POST /api/agent/consult` | `ag-20261207-173731-d636e0` | `PENDIENTE` *(503 proveedor)* | `APROBADO` | [`CP-03/`](./CP-03/evidencia.md) |
| **CP-04** Fuera de alcance | HTTP `POST /api/agent/consult` | `ag-20261207-173749-7780fd` | `PENDIENTE` *(503 proveedor)* | `APROBADO` | [`CP-04/`](./CP-04/evidencia.md) |
| **CP-05** Fallo inducido del clasificador | CLI `scripts/demo_agente.py --caso 7` | `ag-20261207-172817-8238d1` | `PENDIENTE` *(503 proveedor)* | `APROBADO` | [`CP-05/`](./CP-05/evidencia.md) |
| **CP-06** Análisis grupal (3 reseñas) | HTTP `POST /api/agent/consult` | `ag-20261207-173755-21da9c` | `PENDIENTE` *(503 proveedor)* | `APROBADO` | [`analisis_grupal/`](./analisis_grupal/evidencia.md) |
| **CP-16** Consulta histórica SQLite | HTTP `POST /api/agent/consult` | `ag-20261207-173803-54de6b` | `PENDIENTE` *(503 proveedor)* | `APROBADO` | [`consulta_historica/`](./consulta_historica/evidencia.md) |
| **Antecedente SQLite** (flujo `ok` previo) | HTTP persistido (`2026-12-07T01:21–01:26Z`) | `ag-20261207-012154-e961b1`, `ag-20261207-012611-ebe8cd` | `VERIFICADO` *(cumple criterios funcionales Caso 1; distinta entrada literal a CP-01)* | — | [`antecedente_real_sqlite/`](./antecedente_real_sqlite/evidencia.md) |

> **Nota sobre la incidencia externa de Gemini:** Entre `2026-12-07T17:28Z` y `18:32Z` (incluyendo la consulta inicial de recuperación de Fase 9 a las `18:32:18Z`, `ag-20261207-183218-6dbcd6`), Google Gemini API mantuvo el error externo `503 UNAVAILABLE` (`This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.`) en `gemini-3.1-flash-lite`. Siguiendo la política de detener las llamadas reales ante persistencia del `503`, no se ejecutaron los escenarios restantes y se conservaron íntegras todas las trazas anteriores y la nueva traza `traza_real_intento_4.json`. Las ejecuciones previas `ag-20261207-012611-ebe8cd` y `ag-20261207-012154-e961b1` satisfacen de forma verificada el primer escenario obligatorio (`CP-01A`), sin utilizarlas para aprobar ningún otro escenario.

## 2. Lista exacta de capturas de pantalla manuales pendientes del usuario

El entorno CLI empleado en esta auditoría no cuenta con un navegador gráfico, por lo que **no se generaron capturas ficticias**. Cuando `gemini-3.1-flash-lite` responda con normalidad (`HTTP 200`), abre `http://localhost:8001` en el navegador y guarda las siguientes capturas reales en sus carpetas respectivas:

| # | Archivo sugerido | Qué mostrar en la captura (`http://localhost:8001`) |
|---|---|---|
| 1 | `evidencias/CP-01/captura_cp01_ui.png` | Pestaña **Asistente IA** con la solicitud exacta de CP-01, tarjeta `Análisis individual`, tarjeta `Resultado del modelo original — Regresión Logística` (`Negativo`, `97.9 %`, términos clave) y panel **Proceso del agente** expandido mostrando `Patrón 7` y `Patrón 1` (`clasificar_resena`). |
| 2 | `evidencias/CP-02/captura_cp02_ui.png` | Pestaña **Asistente IA** con la solicitud exacta de CP-02, tarjeta `Atención al cliente`, clasificación `Positivo` (`99.96 %`) y bloque editable `Respuesta sugerida para el cliente · No enviado al cliente`. |
| 3 | `evidencias/CP-03/captura_cp03_ui.png` | Pestaña **Asistente IA** con la solicitud exacta de CP-03, banner `Se necesita información adicional`, especialista `Asistente general`, traza con `Sin herramientas ejecutadas` y botón `Completar solicitud`. |
| 4 | `evidencias/CP-04/captura_cp04_ui.png` | Pestaña **Asistente IA** con la solicitud exacta de CP-04, banner `Solicitud fuera del dominio de CritiqAI Agent`, especialista `Asistente general` y `0` herramientas ejecutadas. |
| 5 | `evidencias/CP-05/captura_cp05_cli.png` | Terminal PowerShell mostrando la ejecución exitosa de `docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza` con `AVISO DE DIAGNÓSTICO: [FALLO INDUCIDO DE PRUEBA]`, `Estado: error_herramienta` y sin clasificaciones inventadas. |
| 6 | `evidencias/analisis_grupal/captura_grupal_ui.png` | Pestaña **Asistente IA** con las 3 reseñas, tarjeta `Análisis grupal`, 6 KPIs deterministas (`3/3/0`, `2` positivas `66.7 %`, `1` negativa `33.3 %`, confianza media `97.5 %`), dona SVG binaria y tarjetas verificadas. |
| 7 | `evidencias/consulta_historica/captura_historial_ui.png` | Pestaña **Asistente IA** con `"Consulta las últimas cinco reseñas analizadas."`, tabla `Registros históricos consultados` (`Solo lectura (no reclasificadas)`) y traza con `consultar_historial_resenas`. |
| 8 | `evidencias/captura_historial_ejecuciones.png` | Subvista **Historial de ejecuciones** tras recargar el navegador (`F5`), mostrando registros persistidos en SQLite y una vista `Ver detalle` abierta. |
| 9 | `evidencias/captura_primer_parcial_y_responsive.png` | Verificación rápida de las 4 pestañas originales (`Analizar una reseña`, `Analizar un archivo`, `Historial de análisis`, `Cómo se entrenó`) y vista responsiva móvil (`375 px`) / modo oscuro. |

## 3. Comandos PowerShell 5.1 reproducibles para re-ejecutar cuando Gemini normalice su demanda

```powershell
function Consultar-Agente($texto) {
    $body = @{ solicitud = $texto } | ConvertTo-Json -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
    $resp = Invoke-WebRequest -UseBasicParsing -Method Post `
        -Uri "http://localhost:8001/api/agent/consult" `
        -ContentType "application/json; charset=utf-8" `
        -Body $bytes
    [System.Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray()) | ConvertFrom-Json
}

# CP-01
Consultar-Agente "Analiza esta reseña de un cliente y dime qué acciones deberíamos tomar: 'El producto llegó roto, la caja venía abierta y el vendedor nunca respondió mis mensajes.'" | ConvertTo-Json -Depth 20

# CP-02
Consultar-Agente "Un cliente dejó esta reseña: 'Llegó antes de lo previsto, excelente calidad y muy bien empacado, lo recomiendo totalmente.' Redáctame una respuesta cordial para enviarle." | ConvertTo-Json -Depth 20

# CP-03
Consultar-Agente "Por favor clasifica la reseña del cliente y redáctale una respuesta." | ConvertTo-Json -Depth 20

# CP-04
Consultar-Agente "¿Cuál es la receta para preparar salteñas bolivianas y qué clima hará mañana en La Paz?" | ConvertTo-Json -Depth 20

# CP-05 (FALLO INDUCIDO DE PRUEBA vía CLI — no altera el modelo)
docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: 'El cargador dejó de funcionar a los tres días, mala compra.'" --caso 7 --json-traza

# Análisis grupal (CP-06)
Consultar-Agente "Analiza estas tres reseñas: Excelente producto; El pedido llegó roto; Muy buena atención." | ConvertTo-Json -Depth 20

# Consulta histórica (CP-16)
Consultar-Agente "Consulta las últimas cinco reseñas analizadas." | ConvertTo-Json -Depth 20
```
