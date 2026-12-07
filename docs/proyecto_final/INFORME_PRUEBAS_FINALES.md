# Informe de Auditoría y Pruebas Finales (Fase 7) — CritiqAI Agent

> **Alcance:** Este documento consolida los resultados de la **Fase 7 (Auditoría final, pruebas funcionales y recopilación de evidencias)**. No sustituye al informe técnico definitivo del examen ni a la declaración de uso de IA, los cuales corresponden a la **Fase 8**.

- **Fecha de auditoría:** `2026-12-07`
- **Rama auditada:** `test/agente-ia`
- **Commit base del primer parcial:** `dc75c8980794335330d54a0f13f904b5929ddcf7`
- **Último commit integrado revisado:** `49361e3` (*Integrar interfaz y asistente inteligente*, fusión de `70b2790`)
- **Modelo original:** `artifacts/modelo_sentimientos.joblib` — SHA-256 `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9` (**sin cambios**)
- **Aplicación verificada en vivo:** `http://localhost:8001` (Docker Compose, servicio `app`, imagen `critiqai:1.0`)

---

## 1. Resumen de la auditoría

La auditoría verificó de forma integral el código fuente real (`agente/`, `api/`, `db/`, `frontend/`, `scripts/`, `tests/`), la documentación de `docs/proyecto_final/`, la compatibilidad real del SDK `google-genai==3.7.0` con el contrato Pydantic `Ruta`, la seguridad, la persistencia SQLite y la ausencia de regresiones respecto al primer parcial.

**Conclusión ejecutiva:** La implementación técnica del agente (**Patrón 7 — Router y especialistas** + **Patrón 1 — Tool Use** sobre el clasificador original `ServicioModelo`) es estable, coherente y cumple todos los requisitos de ingeniería del enunciado (`366/366` pruebas backend, `17/17` pruebas frontend, build de producción limpio y `0` regresiones). Sin embargo, tanto en la ventana inicial (`17:28–17:52Z`) como en la prueba de recuperación inicial de `CP-01` (`18:09:51Z`, `ag-20261207-180951-7d764a`), **Google Gemini API devolvió el error temporal externo `HTTP 503` de sobrecarga (`high demand`)** sobre `gemini-3.1-flash-lite`. Siguiendo la política de detener las llamadas reales ante persistencia del `503`, los escenarios `CP-01` (entrada literal) a `CP-05`, `CP-06` y `CP-16` permanecen en estado **`PENDIENTE`** (conservando todas las trazas sanitizadas), mientras que la auditoría programática de los dos antecedentes reales exitosos persistidos en SQLite (`ag-20261207-012154-e961b1` y `ag-20261207-012611-ebe8cd`) confirmó coincidencia 100 % exacta con el modelo de Regresión Logística original y cumplimiento funcional del Caso 1 del examen.

---

## 2. Estado inicial verificado

1. **Git y continuidad:** Rama `test/agente-ia` limpia al inicio; remotos `origin` (`GaboTex2004/CritiqAI-Agente-IA.git`) y `upstream` (`NowIose/Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones.git`) intactos; Fase 6 integrada en `49361e3` / `70b2790`.
2. **Corrección de Gemini verificada en código real (`agente/cliente.py`):**
   - `_construir_config_generacion()` convierte subclases `BaseModel` mediante `esquema_salida.model_json_schema()` y asigna exclusivamente `opciones["response_json_schema"]` (nunca `response_schema`).
   - `Ruta` (`agente/enrutador.py`) conserva `model_config = ConfigDict(extra="forbid")` → `Ruta.model_json_schema()` emite `"additionalProperties": false` dentro de `responseJsonSchema`, evitando el campo incompatible `additional_properties` rechazado con `HTTP 400` por Gemini API.
   - `ClienteGemini.estructurado()` valida estrictamente el JSON crudo mediante `esquema.model_validate_json(texto_json)`.
   - `automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)` está activo en todas las llamadas.
   - `FunctionCall.id`, `FunctionResponse.id` y `contenido_modelo` (incluyendo `thought_signature`) se preservan entre turnos.
3. **Variables públicas del contenedor `app`:** `GEMINI_MODEL=gemini-3.1-flash-lite`, `GEMINI_ROUTER_MODEL=gemini-3.1-flash-lite`, `AGENT_MAX_STEPS=5`, `AGENT_MAX_TOOL_CALLS=6`, `AGENT_MAX_LLM_CALLS=6`, `AGENT_TIMEOUT_SECONDS=60`, `AGENT_ROUTER_CONFIDENCE_THRESHOLD=0.6`, `GEMINI_API_KEY` presente (sin exponerla ni modificar `.env`).
4. **Verificación visual/código del frontend (`frontend/src/componentes/agente/`):**
   - Navegación, 4 acciones rápidas (rellenan sin auto-enviar), bloqueo de envíos duplicados (`enviandoRef`), espera cancelable (`AbortController`), atajo `Ctrl+Enter` y accesibilidad (`role="tablist"`, `aria-expanded`, `aria-live`, `role="alert"`).
   - `TrazaAgente.jsx` representa `inicio_router` con estado neutro `Iniciado` (jamás como selección completada) y marca `Router falló antes de seleccionar especialista` ante `error_proveedor`/`limite_alcanzado`.
   - `ResultadosClasificacion` retorna `null` si `clasificaciones` está vacío, impidiendo tarjetas ficticias en ejecuciones fallidas.
   - `TextoSeguro.jsx` renderiza únicamente nodos React escapados sin `dangerouslySetInnerHTML`.

---

## 3. Problemas detectados

| # | Severidad | Problema detectado | Origen | Acción tomada |
|---|---|---|---|---|
| **1** | Media | Contratos desactualizados en `MATRIZ_PRUEBAS.md` (y remanentes de Fase 0 en `ARQUITECTURA_AGENTE.md` y `REQUISITOS_AGENTE.md`): `mensaje` en lugar de `solicitud`, `agente_disponible` en lugar de `agente_habilitado`, `execution_id` en lugar de `id_ejecucion`, `aclaracion` en lugar de `requiere_aclaracion`, `tope_alcanzado` en lugar de `limite_alcanzado`, campos antiguos de `Ruta`, rutas antiguas de archivos de prueba, ejemplos en `curl` en lugar de PowerShell y referencia a `response_schema`. | Documentación redactada en Fase 0 antes de consolidar Fases 4–6. | **Corregido** en `MATRIZ_PRUEBAS.md`, `ARQUITECTURA_AGENTE.md` y `REQUISITOS_AGENTE.md` sin alterar código funcional. |
| **2** | Baja | Faltaban dos pruebas de regresión explícitas sobre transporte real `httpx.MockTransport` en `tests/agente/test_cliente_gemini.py`: (a) traducción sanitizada de errores HTTP `400` (`additional_properties`) y `503` (`high demand`) pasando por el SDK real `genai.Client`, y (b) verificación en 2 turnos de preservación de `functionCall.id` → `functionResponse.id` en el JSON HTTP enviado por el SDK. | Cobertura de regresión del SDK (`Section 5`). | **Corregido** añadiendo 2 pruebas + aserciones explícitas sobre `extra="forbid"` y `additionalProperties: false` en `tests/agente/test_cliente_gemini.py` (`31 passed`). |
| **3** | Alta (externa) | Error temporal externo `HTTP 503 UNAVAILABLE` (`This model is currently experiencing high demand`) en Google Gemini API para `gemini-3.1-flash-lite` sostenido entre `17:28Z` y `18:09Z`, bloqueando la ronda inicial (7 escenarios), la sonda de `CP-01` (`17:52Z`) y el intento de recuperación de `CP-01` (`18:09Z`). | Proveedor externo Google Gemini API (no es defecto del código local; confirmado por 2 ejecuciones reales `ok` del mismo día en SQLite). | **Documentado honestamente**: llamadas detenidas tras el `503` del intento 3 de `CP-01`, todas las trazas anteriores y la nueva (`ag-20261207-180951-7d764a`) conservadas sanitizadas, escenarios marcados como `PENDIENTE` en `MATRIZ_PRUEBAS.md`. |
| **4** | Baja | `README.md` raíz todavía conserva únicamente las instrucciones del primer parcial (puerto `8000`, `234` pruebas, sin sección de CritiqAI Agent ni `.env.example`). | Planificado para Fase 8 (`PLAN_IMPLEMENTACION.md`). | **Registrado** en `MATRIZ_CUMPLIMIENTO_EXAMEN.md` como pendiente de cierre para Fase 8. |
| **5** | Baja (conocida) | Ausencia de autenticación en endpoints locales (`/api/history`, `/api/agent/*`), heredada del proyecto base académico. | Fuera de alcance de Fase 7 (`REQUISITOS_AGENTE.md`). | **Documentado explícitamente** como limitación de entorno académico local (`http://localhost:8001`). |

---

## 4. Correcciones realizadas

1. **`tests/agente/test_cliente_gemini.py`:**
   - Refuerzo de aserciones en `test_regresion_sdk_real_ruta_usa_response_json_schema_sin_additional_properties` verificando `Ruta.model_config.get("extra") == "forbid"` y `gen_cfg["responseJsonSchema"].get("additionalProperties") is False`.
   - Nueva prueba `test_regresion_sdk_real_error_http_400_y_503_sanitizados` sobre `genai.Client` + `httpx.MockTransport`.
   - Nueva prueba `test_regresion_sdk_real_function_calling_preserva_id_en_dos_turnos` sobre `genai.Client` + `httpx.MockTransport`.
2. **`docs/proyecto_final/MATRIZ_PRUEBAS.md`:** Actualización integral de todos los contratos, nombres de campos de `Ruta`, estados, métricas, rutas de pruebas, comandos PowerShell 5.1, procedimiento CLI de fallo inducido `CP-05`, resultados observados reales e identificadores/evidencias.
3. **`docs/proyecto_final/ARQUITECTURA_AGENTE.md` y `docs/proyecto_final/REQUISITOS_AGENTE.md`:** Alineación de contratos desactualizados (`response_json_schema`, `solicitud`, `limite_alcanzado`, `AGENT_ROUTER_CONFIDENCE_THRESHOLD`, columnas reales de `ejecuciones_agente`, `17` pruebas frontend).
4. **Cero cambios en código productivo** (`agente/`, `api/`, `db/`, `src/`, `frontend/src/`), evitando cualquier riesgo de regresión.

---

## 5. Resultados de pruebas automatizadas y build

### 5.1 Backend (`pytest` en contenedor Python `3.11.18`, `pytest==8.3.3`, `google-genai==3.7.0`, `GEMINI_API_KEY=` vacío)

| Suite / Comando ejecutado | Total | Aprobadas | Fallidas | Advertencias | Duración | Código de salida |
|---|---:|---:|---:|---:|---:|---:|
| **Suite completa (`pytest -q`)** *(post-regresión Fase 7)* | **366** | **366** | **0** | **2** *(deprecation Starlette/AnyIO y spaCy/Click)* | **26.58 s** | **0** |
| Configuración (`pytest -q tests/agente/test_config_agente.py`) | 23 | 23 | 0 | 0 | 2.22 s | 0 |
| ClienteGemini + SDK (`pytest -v tests/agente/test_cliente_gemini.py`) | 31 | 31 | 0 | 0 | 2.81 s | 0 |
| Tool Use y herramientas (`pytest -q tests/agente/test_herramientas.py tests/agente/test_tool_use.py`) | 28 | 28 | 0 | 1 *(spaCy/Click)* | 52.80 s | 0 |
| Router (`pytest -q tests/agente/test_enrutador.py`) | 12 | 12 | 0 | 0 | 1.98 s | 0 |
| Especialistas (`pytest -q tests/agente/test_especialistas.py`) | 7 | 7 | 0 | 1 *(spaCy/Click)* | 13.44 s | 0 |
| Orquestador (`pytest -q tests/agente/test_orquestador.py`) | 10 | 10 | 0 | 1 *(spaCy/Click)* | 5.65 s | 0 |
| Persistencia SQLite (`pytest -q tests/agente/test_persistencia_trazas.py`) | 5 | 5 | 0 | 0 | 0.74 s | 0 |
| FastAPI Agente (`pytest -q tests/agente/test_api_agente.py`) | 16 | 16 | 0 | 2 *(Starlette/spaCy)* | 8.13 s | 0 |
| FastAPI Primer Parcial (`pytest -q tests/api/test_api.py`) | 21 | 21 | 0 | 2 *(Starlette/spaCy)* | 5.83 s | 0 |
| NLP y ML Primer Parcial (`pytest -q tests/test_nlp.py tests/test_preprocesador.py tests/ml`) | 213 | 213 | 0 | 1 *(spaCy/Click)* | 12.58 s | 0 |

### 5.2 Frontend y Build (`frontend/`, Node `v24.12.0`, npm `11.6.2`)

| Verificación | Comando ejecutado | Total | Aprobadas | Fallidas | Advertencias | Duración | Código de salida |
|---|---|---:|---:|---:|---:|---:|---:|
| Suite frontend offline | `npm test` (`vitest run`) | **17** | **17** | **0** | **0** | **30.62 s** | **0** |
| Build de producción | `npm run build` (`vite build`) | — | Éxito (`index.html` 1.09 kB, CSS 35.34 kB, JS 224.61 kB) | 0 | 0 | **1.60 s** | **0** |
| Linter | No existe linter configurado en `frontend/package.json` ni `ruff`/`flake8` instalado | — | N/A | — | — | — | — |

---

## 6. Resultados funcionales reales con Gemini API

### 6.1 Cinco escenarios obligatorios (`CP-01` a `CP-05`)

| ID | Modalidad | ID de ejecución real | Estado observado | Causa / Resultado | Contraste modelo original | Estado en matriz (real) |
|---|---|---|---|---|---|---|
| **CP-01A** *(variante reproducible UI — satisface Caso 1)* | HTTP `POST /api/agent/consult` (`01:21–01:26Z`) | `ag-20261207-012611-ebe8cd`, `ag-20261207-012154-e961b1` | `HTTP 200` · `ok` | `analisis_individual` (`1.0`), `clasificar_resena` (`15.97 ms` / `14.01 ms`), respuesta con acciones y traza en SQLite. | 100 % exacto vs. `ServicioModelo` y `predicciones.id=5`: `negativo`, `0.9747`, 8 términos. | **`APROBADO`** |
| **CP-01B** *(entrada literal alternativa)* | HTTP `POST /api/agent/consult` (4 intentos: `17:37Z`, `17:52Z`, `18:09Z`, `18:32Z`) | `ag-20261207-173706-38e747`, `ag-20261207-175225-337df2`, `ag-20261207-180951-7d764a`, `ag-20261207-183218-6dbcd6` | `HTTP 502` · `error_llm` | Error externo `503 high demand` persistente en `gemini-3.1-flash-lite`; `especialista="ninguno"`, `clasificaciones=[]`, trazas persistidas (`logs` → `200`). Llamadas detenidas tras el 4.º intento. | Directo `POST /api/predict` (`id=6`): `negativo`, `0.979` (`neg=0.979`, `pos=0.021`). | **`PENDIENTE`** |
| **CP-02** | HTTP `POST /api/agent/consult` | `ag-20261207-173713-c8582f` | `HTTP 502` · `error_llm` | Error externo `503 high demand`; `especialista="ninguno"`, `borrador=null`, traza persistida (`logs` → `200`). | Directo `ServicioModelo`: `positivo`, `0.9996` (`neg=0.0004`, `pos=0.9996`). | **`PENDIENTE`** |
| **CP-03** | HTTP `POST /api/agent/consult` | `ag-20261207-173731-d636e0` | `HTTP 502` · `error_llm` | Error externo `503 high demand`; `0` herramientas, `clasificaciones=[]`, traza persistida (`logs` → `200`). | No requiere clasificación. | **`PENDIENTE`** |
| **CP-04** | HTTP `POST /api/agent/consult` | `ag-20261207-173749-7780fd` | `HTTP 502` · `error_llm` | Error externo `503 high demand`; `0` herramientas, `clasificaciones=[]`, traza persistida (`logs` → `200`). | No requiere clasificación. | **`PENDIENTE`** |
| **CP-05** *(FALLO INDUCIDO)* | CLI `scripts/demo_agente.py --caso 7 --json-traza` *(no aplica HTTP)* | `ag-20261207-172817-8238d1` | CLI exit `1` · `error_llm` | Inyección de `ServicioModelo` vacío funcionó (`Clasificador ML listo: False`, modelo real intacto), pero Gemini devolvió `503 high demand` en el Router antes de invocar `clasificar_resena`. | Modelo original intacto (SHA-256 verificado). | **`PENDIENTE`** |

### 6.2 Escenarios adicionales y antecedente real persistido

| Escenario | Modalidad | ID de ejecución real | Resultado observado | Estado |
|---|---|---|---|---|
| **Análisis grupal (`CP-06`)** | HTTP `POST /api/agent/consult` | `ag-20261207-173755-21da9c` | `HTTP 502` (`503 high demand`); traza persistida (`logs` → `200`). Estadísticas deterministas esperadas sobre `ServicioModelo`: `2` pos (`66.67 %`), `1` neg (`33.33 %`), media `0.975`. | **`PENDIENTE`** *(real)* · **`APROBADO`** *(offline)* |
| **Consulta histórica (`CP-16`)** | HTTP `POST /api/agent/consult` | `ag-20261207-173803-54de6b` | `HTTP 502` (`503 high demand`, `62069 ms` con 2 intentos HTTP del SDK); traza persistida (`logs` → `200`). | **`PENDIENTE`** *(real)* · **`APROBADO`** *(offline)* |
| **Persistencia SQLite + reinicio Docker (`CP-15`)** | `docker compose restart app` + `GET /api/agent/logs` + `GET /api/agent/logs/{id}` | `14` registros totales recuperados (`ag-20261207-012611-ebe8cd` .. `ag-20261207-183218-6dbcd6`, más `ag-prueba-persistencia-fase5`) | Persistencia 100 % verificada tras reiniciar el contenedor sin `-v` ni pérdida de datos (`6` predicciones y `14` ejecuciones del agente). | **`APROBADO`** |
| **Antecedente real en SQLite (mismo día `01:21–01:26Z`)** | HTTP persistido (`gemini-3.1-flash-lite`) | `ag-20261207-012154-e961b1`, `ag-20261207-012611-ebe8cd` | `estado="ok"`, `analisis_individual` (`confianza=1.0`), `clasificar_resena` ejecutada en `14.01 ms` / `15.97 ms`, coincidencia exacta bit a bit contra `ServicioModelo.predecir()` (`negativo`, `0.9747`, probabilidades `0.9747/0.0253` y los `8` términos clave), `3` llamadas LLM, `2081/526` y `2081/524` tokens. Cumplen todos los criterios funcionales del Caso 1 del examen, pero usaron la plantilla rápida de UI y no la cadena literal de `CP-01`. | **`VERIFICADO`** *(cumple criterios funcionales Caso 1; distinta entrada literal a CP-01)* |

---

## 7. Evidencias recopiladas

Todas las evidencias sanitizadas se encuentran en [`docs/proyecto_final/evidencias/`](./evidencias/README.md):
- `CP-01/`, `CP-02/`, `CP-03/`, `CP-04/`, `CP-05/`, `analisis_grupal/`, `consulta_historica/` y `antecedente_real_sqlite/`.
- Auditoría automática sobre `docs/proyecto_final/evidencias/`: **0 claves API**, **0 cabeceras de autenticación**, **0 bases `.db`/`.sqlite`**, **0 bloques `thought_signature`**.
- **Capturas de pantalla manuales pendientes:** al ejecutarse esta auditoría desde un entorno CLI sin navegador gráfico, no se generaron capturas ficticias; la lista exacta de 9 capturas manuales que debe tomar el usuario figura en [`evidencias/README.md`](./evidencias/README.md).

---

## 8. Seguridad, estabilidad y regresión del primer parcial

| Control auditado | Resultado | Evidencia |
|---|---|---|
| `GEMINI_API_KEY` solo en backend y `.env` excluido de Git/Docker | **Aprobado** | `git check-ignore -v .env` → `.gitignore:43`, `.dockerignore:19` |
| Bases SQLite y respaldos excluidos | **Aprobado** | `git check-ignore -v data/historial.db data/backups/historial_pre_fase5.db` |
| Cero credenciales y cero `dangerouslySetInnerHTML` en bundle React | **Aprobado** | Escaneo sobre `frontend/src/` y `frontend/dist/` (`0` coincidencias ejecutables) |
| Validación de entradas (`extra="forbid"`, límites de tamaño) | **Aprobado** | `ConsultaAgenteEntrada`, `Ruta`, `Args*` (`test_api_agente.py`, `test_herramientas.py`) |
| Herramientas autorizadas por especialista (mínimo privilegio) | **Aprobado** | `RegistroHerramientas.subconjunto()` (`test_especialistas.py`) |
| Presupuestos compartidos sin reinicio | **Aprobado** | `PresupuestoEjecucion` (`test_orquestador.py`) |
| Protección SQL injection y solo lectura en `/api/agent/logs*` | **Aprobado** | Consultas parametrizadas `?`, `DELETE /api/agent/logs` → `405` (`test_persistencia_trazas.py`, `test_api_agente.py`) |
| Protección prompt injection y anti-XSS | **Aprobado** | Etiquetas `<solicitud_usuario>`, `aviso_seguridad`, `TextoSeguro.jsx` (`test_orquestador.py`, `Agente.test.jsx`) |
| Trazas sanitizadas | **Aprobado** | `sanitizar_mensaje_error` y `_CLAVES_PROHIBIDAS_TRAZA` en `agente/traza.py` y `db/database.py` |
| Regresión del primer parcial | **Aprobado** | `234/234` pruebas previas aprobadas; SHA-256 intacto; `GET /`, `/api/health`, `/api/metrics`, `/api/history`, `POST /api/preprocess`, `POST /api/predict` (`id=6`) devolviendo `HTTP 200` |
| Autenticación / acceso local | **Limitación documentada** | Sin autenticación de usuarios (heredado del primer parcial); uso restringido a demostración académica local en `http://localhost:8001`. |

---

## 9. Limitaciones

1. **Dependencia de disponibilidad externa de Gemini API:** Como evidenció el error `503 high demand` en `gemini-3.1-flash-lite`, la ejecución en vivo depende de la capacidad momentánea de los servidores de Google. Para la defensa oral de 2 minutos conviene mantener trazas reales exitosas persistidas en SQLite (`Historial de ejecuciones`) como respaldo auditable ante cualquier pico externo.
2. **Sin autenticación de usuarios:** Los endpoints `/api/history` y `/api/agent/logs*` no requieren login; no deben exponerse en internet público sin añadir autenticación.
3. **Capturas gráficas y verificación visual manual:** Realizada sobre DOM `jsdom` (`17` pruebas Vitest) y compilación Vite; requiere confirmación visual breve en navegador real (`1440 px`, `768 px`, `375 px` y modo claro/oscuro).
4. **Sin memoria conversacional multi-turno ni RAG:** Decisiones de alcance explícitas del diseño (`REQUISITOS_AGENTE.md`).

---

## 10. Recomendación técnica

- **Desarrollo de código (backend, agente, persistencia, frontend, Docker):** **COMPLETADO — se recomienda detener el desarrollo de código.** No se requieren nuevas funcionalidades, ni cambios de arquitectura, ni reconstrucción de imagen Docker.
- **Paso a la Fase 8 (Documentación e informe técnico definitivo):** **SÍ se puede iniciar la Fase 8 de documentación y redacción del informe técnico**, ya que la arquitectura, el código, las `366` + `17` pruebas automatizadas, la corrección de Gemini (`response_json_schema`), la persistencia SQLite y los diagramas son definitivos y no requieren cambios de desarrollo.
- **Condición operativa pendiente antes de la entrega definitiva / defensa:** completar la captura en vivo de `CP-01` (entrada literal) a `CP-05` (más grupal/historial) y sus capturas de navegador en una ventana sin congestión `503` de Google en `gemini-3.1-flash-lite`, para incrustar esas evidencias reales finales en la versión definitiva del informe técnico y actualizar `README.md`.
