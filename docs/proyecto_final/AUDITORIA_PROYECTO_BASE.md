# Auditoría del Proyecto Base — CritiqAI

**Fecha de auditoría:** 2026-12-06  
**Repositorio:** `Proyecto-Topicos-modelo-de-lenguaje-que-clasificador-de-emociones`  
**Commit base del primer parcial:** `dc75c8980794335330d54a0f13f904b5929ddcf7`  
**Estado actual de rama:** `docs/diseno-agente` (2 commits locales sobre el commit base: `6c07069` y `775414a`, que únicamente ajustan `compose.yaml` para exponer el servicio en el puerto local `8001:8000` y formatean el bloque `healthcheck`).

---

## 1. Resumen ejecutivo

CritiqAI es una aplicación web completa y operativa para la clasificación binaria de sentimientos (`positivo` / `negativo`) de reseñas de productos en español. Fue desarrollada durante el primer parcial de **Tópicos y Programación Avanzada** sobre Python 3.11, FastAPI, React + Vite, scikit-learn, NLTK, spaCy, SQLite y Docker Compose.

La auditoría confirma que el proyecto base presenta una arquitectura limpia, modular y bien desacoplada, con **separación estricta entre el pipeline de NLP/ML, el servicio de inferencia (`ServicioModelo`), la capa HTTP (FastAPI), la persistencia (SQLite) y el frontend (React)**. Esto hace viable integrar **CritiqAI Agent** directamente sobre el proyecto existente sin reentrenar el modelo ni duplicar lógica de clasificación.

Verificación de estado en vivo durante la auditoría (`GET http://localhost:8001/api/health`):
```json
{
  "estado": "ok",
  "modelo_cargado": true,
  "modelo": "Regresión Logística",
  "entrenado": "2026-11-01T22:47:30+00:00",
  "version_api": "1.0.0"
}
```

---

## 2. Arquitectura actual del sistema

El sistema sigue un despliegue de imagen única multi-etapa en Docker (`Dockerfile`): compila el frontend React/Vite en `frontend/dist` y lo monta desde FastAPI junto con los endpoints `/api/*` en el mismo puerto (`8000` interno, mapeado a `8001` en el host vía `compose.yaml`).

```mermaid
flowchart LR
    U[Usuario / Navegador] -->|HTTP :8001| FE[Frontend React + Vite<br/>servido desde frontend/dist]
    FE -->|fetch /api/*| API[Backend FastAPI<br/>api/main.py]
    API --> VAL[Validación Pydantic<br/>api/esquemas.py]
    API --> SRV[ServicioModelo<br/>api/servicio.py]
    API --> DB[(SQLite<br/>data/historial.db)]
    SRV --> INF[SentimentClassifier<br/>src/models/inference.py]
    INF --> ART[(artifacts/modelo_sentimientos.joblib<br/>Pipeline sklearn)]
    SRV --> MET[(artifacts/metricas_modelo.json)]
    ART -.-> NLP[PreprocesadorNLP + PipelineNLP<br/>src/nlp/]
```

### Estructura de módulos relevantes

| Directorio / Archivo | Responsabilidad |
|---|---|
| `api/main.py` | Instancia de FastAPI, ciclo de vida (`lifespan`), manejo global de errores (`422`, `400`, `404`, `503`), endpoints REST y montaje estático de `frontend/dist`. |
| `api/servicio.py` | Clase `ServicioModelo`: carga única del pipeline y métricas, predicción individual y por lote, extracción de términos clave (peso × TF-IDF) e inspección NLP paso a paso. |
| `api/esquemas.py` | Modelos Pydantic de entrada y salida; constantes `MAX_CARACTERES = 5000` y `MAX_TEXTOS_POR_LOTE = 500`. |
| `db/database.py` | Persistencia SQLite sin ORM (`data/historial.db`) para tabla `predicciones` (historial y feedback humano). |
| `src/nlp/` | Limpieza (preservando `ñ`), tokenización, stopwords (preservando negaciones e intensificadores), stemming (NLTK Snowball), lematización (spaCy), TF-IDF y `PreprocesadorNLP` (transformador sklearn). |
| `src/models/` | Configuración (`config/ml.yaml`), entrenamiento (`entrenar.py`), evaluación, experimentos e inferencia (`SentimentClassifier` en `inference.py`). |
| `artifacts/` | Modelo serializado `modelo_sentimientos.joblib` (191 858 bytes), `metricas_modelo.json` y `comparacion_modelos.csv`. |
| `frontend/src/` | SPA React 18 + Vite 5 con 4 pestañas: `Analizar`, `Archivo`, `Historial` y `Modelo`, consumiendo `src/api.js`. |
| `tests/` | Suite `pytest` con pruebas de NLP (`tests/test_nlp.py`, `tests/test_preprocesador.py`), ML (`tests/ml/*`) y API (`tests/api/test_api.py`). |

---

## 3. Componentes reutilizables para CritiqAI Agent

El análisis del código demuestra que varios componentes del primer parcial pueden reutilizarse directamente, evitando duplicación y garantizando fidelidad con el clasificador original:

| Componente | Ubicación | Cómo se reutilizará en el agente |
|---|---|---|
| `ServicioModelo` (instancia `servicio`) | `api/servicio.py` y `api/main.py` | **Dependencia central de las herramientas del agente.** Expone `listo`, `error_carga`, `nombre_modelo`, `predecir(texto)`, `predecir_lote(textos)` y `preprocesar(texto)`. Ya se carga una sola vez en `ciclo_de_vida` (`lifespan`). |
| `TextoSinContenido` | `api/servicio.py` | Excepción de dominio que permite detectar entradas sin palabras analizables (ej. solo emojis, signos o stopwords) y reportar un error claro al LLM sin romper la ejecución. |
| `_validar_texto`, `MAX_CARACTERES`, `MAX_TEXTOS_POR_LOTE` | `api/esquemas.py` | Reutilización directa de límites y validaciones de texto para los argumentos de las herramientas del agente. |
| `obtener_historial` y `obtener_conexion` | `db/database.py` | Reutilizables para consultar historial de reseñas en análisis grupal (solo lectura) y para alojar una tabla separada de trazas del agente (`ejecuciones_agente`) en la misma base SQLite sin alterar la tabla `predicciones`. |
| `api.js` (`pedir`, `json`, `porcentaje`) | `frontend/src/api.js` | Reutilizable para añadir los métodos del agente (`api.consultarAgente`, `api.estadoAgente`, `api.trazasAgente`) siguiendo el mismo manejo de errores y rutas relativas `/api/...`. |
| `App.jsx` (navegación por pestañas `VISTAS`) | `frontend/src/App.jsx` | Permite integrar una nueva pestaña (ej. `"Asistente IA"`) sin modificar el funcionamiento ni el estado de las 4 vistas existentes (`Analizar`, `Archivo`, `Historial`, `Modelo`). |
| Fixtures de `tests/api/test_api.py` | `tests/api/test_api.py` | El patrón de crear un pipeline pequeño entrenado al vuelo en `tmp_path` y `cliente_sin_modelo` (sin artefactos) permite probar tanto el flujo real con el clasificador como CP-05 (fallo controlado del modelo) en pruebas automatizadas rápidas. |

---

## 4. Endpoints existentes (conservación obligatoria)

Todos los endpoints actuales deben permanecer intactos en ruta, contrato de entrada/salida y códigos de estado HTTP:

| Método | Ruta | Entrada | Salida / Códigos | Persistencia SQLite |
|---|---|---|---|---|
| `GET` | `/api/health` | — | `200` `Estado` (`estado`, `modelo_cargado`, `modelo`, `entrenado`, `version_api`) | No |
| `POST` | `/api/predict` | `EntradaTexto` (`texto`) | `200` `Prediccion`, `422`, `503` | Sí (`guardar_prediccion`) |
| `POST` | `/api/predict/lote` | `EntradaLote` (`textos`, máx. 500) | `200` `ResultadoLote`, `422`, `503` | Sí (por cada reseña) |
| `POST` | `/api/predict/archivo` | `multipart/form-data` (`.txt` / `.csv`, máx. 1 MB) | `200` `ResultadoLote`, `422`, `503` | Sí (por cada reseña) |
| `POST` | `/api/preprocess` | `EntradaTexto` (`texto`) | `200` `Preprocesamiento`, `422`, `503` | No |
| `GET` | `/api/metrics` | — | `200` JSON de `metricas_modelo.json`, `503` | No |
| `GET` | `/api/history` | Query `limite` (default `50`) | `200` `List[ItemHistorial]` | Lectura |
| `POST` | `/api/feedback` | `FeedbackEntrada` (`id`, `acertado`) | `200` `FeedbackRespuesta`, `404` | Actualización |
| `DELETE` | `/api/history` | — | `200` mensaje de confirmación | Eliminación |
| `GET` | `/*` | — | Archivos estáticos de `frontend/dist` si existe | No |

---

## 5. Modelo de clasificación original

Datos verificados en `artifacts/metricas_modelo.json`, `config/ml.yaml` y `artifacts/modelo_sentimientos.joblib`:

| Aspecto | Detalle verificado |
|---|---|
| Artefacto serializado | `artifacts/modelo_sentimientos.joblib` (191 858 bytes). |
| Tipo de objeto | `sklearn.pipeline.Pipeline` de 3 pasos: `preprocessor` (`PreprocesadorNLP("stemming")`) → `vectorizer` (`TfidfVectorizer`) → `classifier` (`LogisticRegression`). |
| Modelo en producción | **Regresión Logística** (`C = 2.0`), seleccionado por CV de 5 pliegues (`f1_cv = 0.9083`) frente a Naive Bayes Multinomial (`0.8888`) y línea base (`0.3333`). |
| Configuración NLP/TF-IDF | Stemming Snowball en español (381 stopwords con preservación de negaciones/intensificadores), `ngram_range = [1, 2]` (unigramas + bigramas), `max_features = 10000`, `min_df = 2`, `max_df = 0.90`, `sublinear_tf = True`. |
| Dataset de entrenamiento | `SetFit/amazon_reviews_multi_es`: 160 000 reseñas binarias balanceadas (128 000 train / 32 000 test, semilla `42`). Estrellas 1–2 → `negativo`, 4–5 → `positivo`; estrellas 3 excluidas. |
| Métricas en test (32 000) | `Accuracy = 0.9110`, `Precision macro = 0.9111`, `Recall macro = 0.9110`, `F1 macro = 0.9110`. |
| Desempeño por clase | `positivo`: P=0.9188, R=0.9016, F1=0.9101. `negativo`: P=0.9034, R=0.9203, F1=0.9118. |
| Explicabilidad nativa | `ServicioModelo._terminos_clave()` calcula `signo * coef_[i] * tfidf[i]` devolviendo hasta 8 términos más influyentes (`aporte > 0` positivo, `aporte < 0` negativo). |
| Limitaciones conocidas | 1) No existe clase `neutral` (siempre predice `positivo` o `negativo`). 2) Dobles negaciones infrecuentes (*"nunca decepciona"*) y contraste (*"funciona bien pero..."*) pueden producir errores (2 849 errores en test, 8.9 %). 3) Entrenado únicamente en español. |

---

## 6. Estado del proyecto y riesgos detectados

### 6.1 Estado de las referencias obligatorias

Todas las referencias solicitadas fueron verificadas y estuvieron disponibles durante la auditoría:
1. Repositorio actual CritiqAI: completo y operativo en `http://localhost:8001`.
2. `../Enunciado_Parcial_Final_Agente_IA_Actualizado.pdf`: leído íntegramente (3 páginas).
3. `../patrones-agenticos`: leído íntegramente en los componentes solicitados (`comun/cliente.py`, `comun/config.py`, `comun/herramientas.py`, `comun/traza.py`, `comun/pruebas.py`, `01-tool-use/`, `07-router-especialistas/`, pruebas automatizadas y diagramas PNG/HTML).

### 6.2 Riesgos técnicos, operativos y de seguridad detectados

| ID | Riesgo | Severidad | Evidencia en el repositorio | Mitigación planificada para implementación |
|---|---|---|---|---|
| **R-01** | **Fuga potencial de claves API en Git o imagen Docker** | **Alta** | `.gitignore` y `.dockerignore` **no contienen `.env`** ni `.env.*`. | Antes de crear cualquier `.env`, añadir `.env` y `.env.*` (excepto `.env.example`) a `.gitignore` y `.dockerignore`. Proveer `.env.example` sin valores reales. |
| **R-02** | **Persistencia efímera de SQLite en Docker** | Media | `compose.yaml` solo monta `./artifacts:/app/artifacts`; `data/historial.db` queda dentro de la capa efímera del contenedor. | En la fase de integración Docker, evaluar montar un volumen para `./data` (o una carpeta dedicada `./logs`) para conservar historial y trazas del agente entre reinicios, manteniendo intacto `artifacts/`. |
| **R-03** | **Inconsistencia de puerto en documentación y Vite proxy** | Baja | `compose.yaml` mapea `8001:8000` (commit `6c07069`), mientras `frontend/vite.config.js` apunta a `127.0.0.1:8000` y `README.md` documenta `:8000`. | Documentar claramente el puerto local `8001` (Docker) vs `8000` (uvicorn local) y alinear instrucciones de ejecución en la fase final. |
| **R-04** | **Fallo atómico de `ServicioModelo.predecir_lote`** | Media | En `api/servicio.py` (líneas 99–105), si **una sola** reseña del lote lanza `TextoSinContenido`, todo el lote falla. | En la herramienta grupal del agente, validar/clasificar cada reseña mediante `ServicioModelo` capturando `TextoSinContenido` individualmente (reportando reseñas descartadas sin inventar su sentimiento) o manejando el error con transparencia. |
| **R-05** | **Latencia y bloqueos en FastAPI por llamadas a Gemini** | Media | Las llamadas a la API de Gemini tienen latencia de red (1–10 s) y posibles timeouts o errores 429/500. | Configurar timeout explícito por llamada al SDK `google-genai`, limitar el número máximo de vueltas/llamadas y ejecutar el endpoint del agente de forma que no bloquee el event loop de FastAPI (`def` en threadpool o `asyncio.to_thread`). |
| **R-06** | **Alucinación de clasificaciones cuando el modelo ML falla** | **Alta** | Si `ServicioModelo` no está cargado o lanza error, un LLM podría intentar clasificar la reseña "por su cuenta" en lugar de reportar el fallo (violando CP-05 y el enunciado). | Doble barrera: (1) política explícita en prompts y resultado `is_error=True`; (2) verificación programática en el orquestador: cuando falla una herramienta de clasificación obligatoria, devolver estado `error_herramienta`, lista `clasificaciones = []` y mensaje determinista si el LLM no reportó el fallo limpiamente. |
| **R-07** | **Diferencia de SDK frente al repositorio docente** | Media | `../patrones-agenticos` usa el SDK de Anthropic (`anthropic`); CritiqAI Agent usará el SDK oficial de Google (`google-genai`). | Mantener la misma arquitectura limpia del docente (`ClienteLLM`, `Herramienta`, `RegistroHerramientas`, `Enrutador`, `Especialista`, `ClienteGuion`) encapsulando las diferencias del SDK `google-genai` dentro de `agente/cliente.py`. |
| **R-08** | **Regresión en funcionalidades del primer parcial** | Media | Modificar `api/main.py` o `frontend/src/App.jsx` podría romper endpoints o vistas previas si se acoplan indebidamente. | Aislar toda la lógica agéntica en un paquete nuevo `agente/` y router FastAPI modular (`APIRouter` con prefijo `/api/agent`), manteniendo intactos los endpoints y la suite de pruebas existente (`pytest`). |
| **R-09** | **Limitación binaria del clasificador en reseñas ambiguas** | Baja | El modelo no posee clase `neutral` (excluyó 3 estrellas). Reseñas mixtas reciben una etiqueta con confianza cercana a 0.50–0.65. | Instruir a los especialistas a **respetar siempre la etiqueta devuelta por `ServicioModelo`** y utilizar la confianza numérica y `terminos_clave` para matizar la interpretación sin contradecir ni inventar resultados. |
| **R-10** | **Trazabilidad de versión base para la entrega** | Baja | La rama actual tiene 2 commits sobre `dc75c8980794335330d54a0f13f904b5929ddcf7`. | Documentar explícitamente el hash base del primer parcial y el historial de commits individuales del proyecto final según la sección 6 del enunciado. |
