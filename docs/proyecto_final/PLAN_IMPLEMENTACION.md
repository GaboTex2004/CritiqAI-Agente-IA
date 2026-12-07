# Plan de Implementación — CritiqAI Agent

Este documento define las fases ordenadas de implementación para construir **CritiqAI Agent** sobre el repositorio base de CritiqAI (`dc75c8980794335330d54a0f13f904b5929ddcf7`), manteniendo cero regresiones en el primer parcial, sin frameworks agénticos innecesarios y con control estricto de credenciales y calidad.

> **Estado actual:** Fase 0 (Auditoría, análisis y diseño) en cierre. **No se iniciará la Fase 1 hasta contar con aprobación explícita.**

---

## 1. Mapa de fases y dependencias

```mermaid
flowchart LR
    F0["Fase 0<br/>Auditoría y diseño<br/>(actual)"] --> F1["Fase 1<br/>Entorno, seguridad<br/>y dependencias"]
    F1 --> F2["Fase 2<br/>Núcleo agéntico<br/>Patrón 1 + Patrón 7"]
    F2 --> F3["Fase 3<br/>Pruebas offline<br/>con ClienteGuion"]
    F2 --> F4["Fase 4<br/>Integración FastAPI<br/>y trazabilidad SQLite"]
    F3 --> F4
    F4 --> F5["Fase 5<br/>Integración Frontend<br/>React + Vite"]
    F5 --> F6["Fase 6<br/>Docker Compose y<br/>pruebas reales Gemini"]
    F6 --> F7["Fase 7<br/>Evidencias, informe<br/>y ensayo defensa"]
```

---

## 2. Detalle por fase

### Fase 1 — Seguridad de credenciales, configuración y dependencias
**Objetivo:** Blindar el repositorio frente a fugas de `GEMINI_API_KEY`, agregar las dependencias estrictamente necesarias y crear el cargador de configuración.  
**Depende de:** Aprobación de Fase 0.

- **Archivos a modificar:**
  - `.gitignore`: añadir `.env`, `.env.*`, `!.env.example`.
  - `.dockerignore`: añadir `.env`, `.env.*`, `!.env.example`.
  - `requirements.txt`: agregar `google-genai` y `python-dotenv` con versiones fijadas compatibles con Python 3.11 (sin tocar versiones existentes de scikit-learn/FastAPI/NLTK/spaCy).
- **Archivos a crear:**
  - `.env.example`: plantilla documentada con `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_ROUTER_MODEL`, `AGENT_MAX_STEPS`, `AGENT_MAX_TOOL_CALLS`, `AGENT_MAX_LLM_CALLS`, `AGENT_TIMEOUT_SECONDS`, `AGENT_ROUTER_CONFIDENCE_THRESHOLD`.
  - `agente/__init__.py`
  - `agente/errores.py`: jerarquía de excepciones controladas y `sanitizar_mensaje_error()`.
  - `agente/config.py`: dataclass `ConfigAgente` (con enmascaramiento de `api_key` en `__repr__`) y `cargar_config_agente()`.
  - `agente/cliente.py`: `ClienteGemini` sobre `google-genai` con `automatic_function_calling` deshabilitado.
  - `agente/pruebas_doble.py`: `ClienteGuion` y helpers para pruebas offline.
  - `scripts/diagnostico_gemini.py`: script independiente de verificación manual con Gemini real.
- **Criterios de completitud:**
  - `git status` confirma que un `.env` local de prueba es ignorado por Git.
  - `pip install -r requirements.txt` instala sin conflictos con las dependencias del primer parcial.
  - Pruebas unitarias de `ConfigAgente` pasan (carga de defaults, validación de rangos y detección de clave faltante).
  - La suite completa del primer parcial (`pytest`) sigue pasando al 100 %.

---

### Fase 2 — Núcleo agéntico (Tool Use + Router y especialistas)
**Objetivo:** Implementar la arquitectura limpia del agente en `agente/`, desacoplada de FastAPI y de React.  
**Depende de:** Fase 1.

- **Archivos creados en fase Tool Use (completados):**
  - `agente/traza.py`: `PresupuestoEjecucion` compartible, `EventoTraza` y `TrazaEjecucion` provisional en memoria.
  - `agente/herramientas.py`: `Herramienta`, `RegistroHerramientas` (con `subconjunto()`), esquemas Pydantic `extra="forbid"` y las 3 herramientas reales (`clasificar_resena`, `clasificar_lote_resenas`, `consultar_historial_resenas`).
  - `agente/tool_use.py`: `EjecutorToolUse` y `ResultadoToolUse` reutilizables con salvaguardas deterministas anti-alucinación.
  - `scripts/demo_tool_use.py`: demostración manual por terminal con Gemini + `ServicioModelo` real.
  - `tests/agente/test_herramientas.py` y `tests/agente/test_tool_use.py`: 28 pruebas automatizadas offline con `ClienteGuion` y el modelo real `artifacts/modelo_sentimientos.joblib`.
- **Archivos creados en fase Router y especialistas (completados):**
  - `agente/enrutador.py`: modelo `Ruta` (`extra="forbid"`) y clase `Enrutador` (llamada estructurada a `GEMINI_ROUTER_MODEL` + `es_confiable`).
  - `agente/especialistas.py`: clase `Especialista` y fábrica `crear_especialistas(...)` para los 4 especialistas reutilizando `EjecutorToolUse` y `RegistroHerramientas.subconjunto()`.
  - `agente/orquestador.py`: `OrquestadorCritiqAI` y `RespuestaAgente` integrando ambos patrones con `PresupuestoEjecucion` y `TrazaEjecucion` compartidos.
  - `scripts/demo_agente.py`: demostración real por terminal de ambos patrones (Casos 1–7, incluyendo fallo inducido controlado en Caso 7).
  - `tests/agente/test_enrutador.py`, `tests/agente/test_especialistas.py`, `tests/agente/test_orquestador.py`: 29 pruebas automatizadas offline con `ClienteGuion` y `ServicioModelo` real.
- **Archivos a modificar:** Ninguno del backend base ni del frontend.
- **Criterios de completitud:**
  - Todos los módulos de `agente/` importan limpiamente y cumplen con validación estricta de tipos y esquemas.
  - Ninguna decisión de enrutamiento depende de `if palabra in texto`.
  - Ninguna función de `agente/` modifica `artifacts/modelo_sentimientos.joblib`.

---

### Fase 3 — Pruebas automatizadas offline (unitarias e integración con `ClienteGuion`)
**Objetivo:** Garantizar determinismo y cobertura exhaustiva de los 5 escenarios obligatorios (CP-01 a CP-05) y casos límite sin consumir cuota de Gemini.  
**Depende de:** Fase 2.

- **Archivos a crear:**
  - `agente/pruebas_doble.py`: `ClienteGuion`, `respuesta_texto`, `respuesta_herramienta`, `respuesta_herramientas` (equivalente directo a `comun/pruebas.py` del docente).
  - `tests/agente/__init__.py`
  - `tests/agente/test_herramientas.py`: validación de esquemas, estadísticas deterministas en lotes, `TextoSinContenido`, fallo controlado cuando `ServicioModelo.listo` es `False`.
  - `tests/agente/test_enrutador_y_especialistas.py`: cobertura de CP-01, CP-02, CP-03, CP-04, CP-05, umbral de confianza, topes de pasos/llamadas y verificación de cero clasificaciones inventadas ante error del modelo.
  - `tests/agente/casos_enrutador.json`: conjunto etiquetado de mensajes (incluyendo casos límite) para evaluar el enrutador de forma reproducible.
- **Criterios de completitud:**
  - `pytest tests/agente` pasa al 100 % sin conexión a red ni `GEMINI_API_KEY`.
  - Verificación explícita de que en CP-05 `estado == "error_herramienta"` y `clasificaciones == []`.

---

### Fase 4 — Integración en Backend FastAPI y trazabilidad SQLite *(COMPLETADA)*
**Objetivo:** Exponer CritiqAI Agent mediante `/api/agent/*` reutilizando la instancia `servicio` existente en `api/main.py` sin alterar ningún endpoint del primer parcial y persistir las trazas en SQLite con volumen Docker `./data:/app/data`.  
**Depende de:** Fases 2 y 3.

- **Archivos creados:**
  - `api/esquemas_agente.py`: contratos Pydantic HTTP `ConsultaAgenteEntrada` (`extra="forbid"`), `EstadoAgenteRespuesta`, `ResumenEjecucionAgente`, `ListadoEjecucionesAgente`, `DetalleEjecucionAgente`.
  - `api/rutas_agente.py`: `APIRouter(prefix="/api/agent", tags=["Agente IA"])` con `POST /consult`, `GET /status`, `GET /logs` y `GET /logs/{id_ejecucion}`.
  - `tests/agente/test_persistencia_trazas.py` y `tests/agente/test_api_agente.py`: 21 pruebas de persistencia SQLite, endpoints HTTP, seguridad y concurrencia con `TestClient`, `ClienteGuion` y `ServicioModelo` real.
- **Archivos modificados:**
  - `db/database.py`: tabla idempotente `ejecuciones_agente`, índices, transacciones atómicas, `guardar_ejecucion_agente`, `listar_ejecuciones_agente` y `obtener_ejecucion_agente` (sin alterar `predicciones`).
  - `api/main.py`: inyección de `servicio` y montaje de `router_agente` (sin modificar endpoints previos).
  - `compose.yaml`, `.gitignore`, `.dockerignore`: montaje persistente `./data:/app/data` tras respaldo consistente en línea, y exclusión de `*.db` y `data/backups/`.
- **Estado de completitud:**
  - `pytest -q`: **355 passed, 0 failed**.
  - Persistencia verificada tras recrear contenedor `app` conservando registros históricos.

---

### Fase 5 — Integración en Frontend React + Vite *(COMPLETADA — rama `feature/interfaz-agente`)*
**Objetivo:** Incorporar una pestaña dedicada **Asistente IA** en la aplicación web existente sin afectar las 4 vistas previas.  
**Depende de:** Fase 4.

- **Archivos creados:**
  - `frontend/src/componentes/agente/`: `PaginaAgente.jsx`, `ResultadoAgente.jsx`, `VisualizacionesAgente.jsx`, `TrazaAgente.jsx`, `HistorialAgente.jsx`, `TextoSeguro.jsx`, `IconosAgente.jsx`, `constantesAgente.js`.
  - `frontend/src/test/setup.js` y `frontend/src/test/Agente.test.jsx` (16 pruebas automatizadas offline con Vitest + React Testing Library).
  - `docs/proyecto_final/IMPLEMENTACION_FRONTEND_AGENTE.md`.
- **Archivos modificados:**
  - `frontend/src/api.js`: agrega `ErrorApi`, `obtenerEstadoAgente`, `consultarAgente`, `listarEjecucionesAgente`, `obtenerDetalleEjecucionAgente`.
  - `frontend/src/App.jsx`: agrega la pestaña `{ id: "agente", nombre: "Asistente IA", destacada: true }` con estado persistente entre pestañas.
  - `frontend/src/styles.css`: estilos SaaS responsivos (claro y oscuro) sin alterar estilos del primer parcial.
  - `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.js`: soporte para `npm test` con Vitest (solo `devDependencies`).
- **Estado de completitud:**
  - `npm test`: **16 passed, 0 failed**.
  - `npm run build`: compilación limpia sin fugas de credenciales ni `dangerouslySetInnerHTML`.
  - `docker compose up -d --build app` y `pytest -q`: **355 passed, 0 failed**; las 4 pestañas originales y la persistencia SQLite siguen operando intactas en `http://localhost:8001`.

---

### Fase 6 — Docker Compose y pruebas funcionales reales con Gemini + modelo real
**Objetivo:** Integrar variables de entorno y paquete `agente/` en Docker Compose y ejecutar la matriz completa contra **Gemini real** y **`artifacts/modelo_sentimientos.joblib` real**.  
**Depende de:** Fase 5.

- **Archivos a modificar:**
  - `Dockerfile`: añadir `COPY agente ./agente` junto a `api/`, `src/`, `db/`.
  - `compose.yaml`: conservar `env_file` opcional y variables de entorno `${GEMINI_API_KEY}`, `${GEMINI_MODEL:-gemini-3.1-flash-lite}`, `${GEMINI_ROUTER_MODEL:-gemini-3.1-flash-lite}`, `${AGENT_TIMEOUT_SECONDS:-60}`, `AGENT_*`, y montar `./data:/app/data` para persistir SQLite y trazas (conservando puerto `8001:8000` y `./artifacts:/app/artifacts`).
- **Actividades de verificación real:**
  - Levantar con `docker compose up --build` en `http://localhost:8001`.
  - Confirmar `GET /api/health` y `GET /api/agent/status`.
  - Ejecutar manualmente y registrar los 5 casos obligatorios (**CP-01 a CP-05**) + casos adicionales contra Gemini real y el clasificador real.
  - Verificar CP-05 mediante fallo controlado del servicio de predicción sin modificar ni borrar `artifacts/modelo_sentimientos.joblib` (ej. entorno/variable de prueba controlada o instancia de prueba sin artefacto montado).
  - Ejecutar evaluación de exactitud del `Enrutador` sobre `tests/agente/casos_enrutador.json` con Gemini real.
- **Criterios de completitud:**
  - Todos los casos obligatorios CP-01 a CP-05 cuentan con resultado observado real y registro de ejecución reproducible capturado desde `/api/agent/logs`.
  - Cero regresiones en la app web en `http://localhost:8001`.

---

### Fase 7 — Cierre documental, evidencias e informe técnico final
**Objetivo:** Consolidar los entregables exigidos por la sección 6 del enunciado y preparar la defensa oral (≤ 2 minutos).  
**Depende de:** Fase 6.

- **Archivos a actualizar / crear:**
  - `docs/proyecto_final/MATRIZ_PRUEBAS.md`: completar las columnas `Resultado observado` y `Registro de ejecución` con las evidencias reales obtenidas en la Fase 6.
  - `docs/proyecto_final/INFORME_TECNICO_FINAL.md`: informe técnico breve de entrega (diagrama de flujo, justificación de patrones, matriz de pruebas con resultados reales, versión base `dc75c898` y declaración transparente del uso de asistentes de IA).
  - `README.md`: añadir sección de instalación, variables de entorno y ejecución de CritiqAI Agent (actualizando referencia al puerto `8001` en Docker).
- **Criterios de completitud:**
  - Documentación completa, sin datos inventados, lista para revisión del docente.
  - Guion de demostración ensayado en ≤ 2 minutos cubriendo caso de uso, Router, Tool Use con el modelo real y traza visible.

---

## 3. Estrategia de ramas Git

El repositorio ya parte del commit base del primer parcial `dc75c8980794335330d54a0f13f904b5929ddcf7`, con configuración local en `main` (`775414a`) y la rama actual `docs/diseno-agente`.

Se propone una estrategia lineal, limpia y con autoría individual trazable:

| Rama | Propósito | Fusión hacia |
|---|---|---|
| `main` | Rama principal estable. Mantiene trazabilidad directa desde `dc75c8980794335330d54a0f13f904b5929ddcf7`. | — |
| `docs/diseno-agente` *(actual)* | Fase 0: auditoría, requisitos, arquitectura, patrones, plan y matriz de pruebas. | `main` (tras aprobación) |
| `feat/agente-config-seguridad` | Fase 1: `.gitignore`, `.dockerignore`, `.env.example`, `requirements.txt`, `agente/config.py`. | `main` |
| `feat/agente-core-patrones` | Fases 2 y 3: núcleo `agente/` (Tool Use + Router/especialistas) y suite de pruebas offline con `ClienteGuion`. | `main` |
| `feat/agente-api-trazabilidad` | Fase 4: endpoints `/api/agent/*`, persistencia SQLite de trazas y `tests/api/test_api_agente.py`. | `main` |
| `feat/agente-frontend-ui` | Fase 5: pestaña `Asistente IA` en React + Vite y cliente `api.js`. | `main` |
| `chore/agente-docker-evidencias` | Fases 6 y 7: `Dockerfile`, `compose.yaml`, pruebas reales con Gemini, informe técnico final y `README.md`. | `main` |

### Buenas prácticas de commits
- Commits atómicos con mensajes descriptivos en español (estilo Conventional Commits: `docs:`, `feat:`, `test:`, `chore:`).
- Nunca realizar commits con archivos `.env` ni claves reales (verificar `git diff --cached` antes de cada commit).
- No ejecutar commits ni `push` automáticamente sin confirmación del estudiante.
