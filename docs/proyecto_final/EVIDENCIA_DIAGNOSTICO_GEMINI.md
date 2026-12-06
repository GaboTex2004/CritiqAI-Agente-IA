# Evidencia del Diagnóstico Real de Gemini API — CritiqAI Agent

**Fecha de registro:** 2026-12-06  
**Rama:** `feature/cliente-gemini`  
**Script ejecutado manualmente por el usuario:** `scripts/diagnostico_gemini.py`  
**SDK utilizado:** `google-genai==3.7.0` (Python 3.11)

---

## 1. Propósito y alcance de esta evidencia

Este documento registra los **resultados reales** obtenidos al ejecutar manualmente el script independiente de diagnóstico contra la API real de Google Gemini, utilizando la clave `GEMINI_API_KEY` configurada localmente por el usuario (sin exponer ni registrar ninguna credencial).

> **Delimitación importante:** Este diagnóstico valida únicamente la capa de conectividad, configuración segura y protocolo del cliente `ClienteGemini` (texto, salida estructurada Pydantic y Function Calling manual con una herramienta ficticia de diagnóstico). **No demuestra todavía la integración con el clasificador entrenado original (`ServicioModelo` / `artifacts/modelo_sentimientos.joblib`) ni reemplaza los escenarios obligatorios `CP-01` a `CP-05`**, los cuales pertenecen a las fases posteriores de implementación.

---

## 2. Comparativa empírica de modelos probados por el usuario

Durante la verificación real con la clave del usuario se detectaron **26 modelos compatibles** con `generateContent` y se evaluaron tres candidatos:

| Modelo evaluado | Timeout probado | Resultado observado | Decisión técnica |
|---|---|---|---|
| `gemini-3.8-flash` | 30 s | Timeout al superar los 30 segundos. | Descartado como valor predeterminado para evitar latencias excesivas en demo y web. |
| `gemini-3.5-flash` | 60 s | Respuesta vacía (`ErrorRespuestaVaciaLLM`) dentro del timeout de 60 s. | Descartado como valor predeterminado. |
| **`gemini-3.1-flash-lite`** | **60 s** | **5/5 comprobaciones aprobadas** usando el mismo modelo para generación y Router. | **Adoptado como modelo predeterminado** en `GEMINI_MODEL` y `GEMINI_ROUTER_MODEL`, junto con `AGENT_TIMEOUT_SECONDS=60`. |

---

## 3. Resultados reales del diagnóstico con `gemini-3.1-flash-lite`

Configuración evaluada: `GEMINI_MODEL=gemini-3.1-flash-lite` y `GEMINI_ROUTER_MODEL=gemini-3.1-flash-lite` (con el mismo modelo tanto para generación/herramientas como para el Router estructurado).

| Paso | Comprobación | Resultado real observado | Estado |
|---|---|---|---|
| **1/5** | Presencia de `GEMINI_API_KEY` (sin exponerla) | `GEMINI_API_KEY configurada: SÍ` | APROBADO |
| **2/5** | Listado de modelos compatibles (`generateContent`) | `26 modelos compatibles` disponibles para la clave | APROBADO |
| **3/5** | Solicitud textual mínima (`generar_texto`) | Respuesta textual: `OPERATIVO` | APROBADO |
| **4/5** | Salida estructurada Pydantic (`estructurado`) | `estado="ok"`, `resumen="Diagnóstico confirmado con éxito"` | APROBADO |
| **5/5** | Function Calling manual (`completar` con `automatic_function_calling` deshabilitado) | Gemini emitió la solicitud `clasificar_resena_diagnostico` con `{"texto_resena": "Excelente producto"}` sin auto-ejecución del SDK; tras devolver el `function_response` simulado preservando el historial del modelo, devolvió una respuesta final exitosa. | APROBADO |

### Métricas observadas de la ejecución real
- **Comprobaciones aprobadas:** `5 / 5`
- **Llamadas totales al LLM:** `4` (1 textual + 1 estructurada + 2 turnos de Function Calling manual)
- **Tokens de entrada:** `346`
- **Tokens de salida:** `79`

---

## 4. Ajustes derivados en la configuración del proyecto

Con base en la evidencia empírica anterior se actualizaron los valores predeterminados en `agente/config.py`, `.env.example` y `compose.yaml` (manteniéndolos 100 % configurables mediante variables de entorno):
- `GEMINI_MODEL = "gemini-3.1-flash-lite"`
- `GEMINI_ROUTER_MODEL = "gemini-3.1-flash-lite"`
- `AGENT_TIMEOUT_SECONDS = 60` (`60_000` ms en `types.HttpOptions`)

---

## 5. Diferenciación explícita entre niveles de verificación

Para evitar ambigüedades en la evaluación técnica y en la defensa del proyecto, se distinguen tres niveles independientes de prueba:

| Nivel de verificación | Qué utiliza | Qué demuestra | Estado actual |
|---|---|---|---|
| **1. Pruebas automatizadas simuladas** (`tests/agente/`) | `SDKFalso` y `ClienteGuion` (`pytest`, sin red ni API Key). | Corrección determinista de validaciones, límites, errores controlados, sanitización de secretos y protocolo del cliente sin gastar cuota. | **EJECUTADO Y APROBADO** |
| **2. Diagnóstico real de Gemini** (`scripts/diagnostico_gemini.py`) | API real de Google Gemini (`gemini-3.1-flash-lite`) + herramienta ficticia `clasificar_resena_diagnostico` (sin `ServicioModelo`). | Conectividad real, clave válida, salida estructurada real y Function Calling manual real sin auto-ejecución del SDK. **NO prueba aún el clasificador original.** | **EJECUTADO Y APROBADO (5/5)** |
| **3. Pruebas de integración y funcionales con `ServicioModelo`** (`CP-01` a `CP-05`) | `agente/` completo (Tool Use + Router/especialistas) + `ServicioModelo` real (`artifacts/modelo_sentimientos.joblib`) + FastAPI + React + Gemini real. | Uso real del clasificador del primer parcial dentro del flujo principal, enrutamiento entre especialistas, solicitudes incompletas/fuera de alcance y fallo controlado sin clasificaciones inventadas. | **PENDIENTE (próximas fases)** |
