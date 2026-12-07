# Checklist de Entrega Final — CritiqAI Agent

Lista de verificación actualizada al cierre de la **Fase 9** sobre la rama `docs/defensa-final` (base `4a9b9cd`). Únicamente se marcan como completadas (`[x]`) las actividades verificadas en el repositorio actual.

---

## 1. Repositorio, autoría y código

- [x] **Código del agente implementado y verificado:** paquete `agente/`, endpoints `/api/agent/*`, persistencia SQLite (`ejecuciones_agente`) y pestaña React **Asistente IA** (`366` pruebas backend + `17` pruebas frontend = `383` aprobadas; build Vite exitoso).
- [x] **Commit base del primer parcial identificado:** `dc75c8980794335330d54a0f13f904b5929ddcf7`, conservando intactas las contribuciones grupales en `CONTRIBUCIONES.md` y el modelo original `artifacts/modelo_sentimientos.joblib` (SHA-256 `AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9`).
- [x] **Historial de autoría individual trazable:** 8 ramas funcionales/de prueba integradas sobre `main` por `Gabriel Choque` (`6c07069` → `35e2fa3`) más rama documental actual `docs/entrega-final`.
- [x] **Configuración segura de Gemini:** `.env.example` documentado con `gemini-3.1-flash-lite` y `AGENT_TIMEOUT_SECONDS=60`; `.env`, `*.db` y `data/backups/` excluidos en `.gitignore` y `.dockerignore`; `0` credenciales en código, bundle React o evidencias.
- [ ] **Repositorio individual actualizado en remoto (`origin`):** falta que el estudiante realice el `commit`, la integración a `main` y el `push` de la rama `docs/defensa-final` (y de las capturas/evidencias reales finales cuando las incorpore).

## 2. Documentación e informe técnico

- [x] **README actualizado:** [`README.md`](../../README.md) renovado para CritiqAI Agent conservando atribución del primer parcial, patrones, contratos HTTP, pruebas, enlaces a evidencias y limitaciones.
- [x] **Instrucciones reproducibles verificadas:** comandos PowerShell 5.1 desde cero (`git clone`, `Copy-Item .env.example .env`, `docker compose up -d --build app`, `http://localhost:8001`), sin requerir reentrenamiento del modelo.
- [x] **Informe técnico definitivo creado:** [`INFORME_TECNICO_FINAL.md`](INFORME_TECNICO_FINAL.md) completo en 16 secciones breves y académicas.
- [x] **Diagrama del flujo incluido:** diagrama Mermaid coherente del recorrido completo `Usuario → React → FastAPI → Orquestador → Router → Especialista / general → Tool Use → Modelo original / SQLite → Respuesta` (en `README.md` y en `INFORME_TECNICO_FINAL.md`).
- [x] **Justificación de los patrones documentada:** Patrón 1 (*Tool Use*) y Patrón 7 (*Router y especialistas*) justificados e integrados en el mismo caso de uso con referencia a `patrones-agenticos`.
- [x] **Declaración del uso de IA incluida:** sección 15 de [`INFORME_TECNICO_FINAL.md`](INFORME_TECNICO_FINAL.md) declarando de forma transparente el apoyo de ChatGPT y Antigravity CLI, diferenciándolos del uso funcional de Gemini API.
- [x] **Índice documental y matriz de cumplimiento actualizados:** [`docs/proyecto_final/README.md`](README.md) y [`MATRIZ_CUMPLIMIENTO_EXAMEN.md`](MATRIZ_CUMPLIMIENTO_EXAMEN.md).

## 3. Pruebas, evidencias y capturas

- [x] **Cinco casos reproducibles definidos y verificados offline:** `CP-01` a `CP-05` aprobados en `pytest` con `ClienteGuion` y `ServicioModelo` real, más verificación directa contra Regresión Logística y diagnóstico real `5/5` de conectividad Gemini.
- [x] **Evidencias reales sanitizadas archivadas (incluyendo `CP-01A` aprobado y trazas `503`):** guardadas en [`evidencias/`](evidencias/README.md), con la variante reproducible `CP-01A` **aprobada en Gemini real** (`ag-20261207-012611-ebe8cd` y réplica `ag-20261207-012154-e961b1`, 100 % exactas frente a `ServicioModelo`) y todas las trazas de intentos `HTTP 502`/`503` conservadas sin eliminar.
- [ ] **Evidencias reales exitosas (`200 OK` / `error_herramienta`) de `CP-01B` (entrada literal alternativa) y `CP-02` a `CP-05` + grupal/histórica:** pendientes de re-ejecución en una ventana sin congestión `HTTP 503 high demand` de Google en `gemini-3.1-flash-lite` usando los comandos de [`evidencias/README.md`](evidencias/README.md).
- [ ] **Capturas de pantalla reales pendientes del usuario:** faltan las 9 capturas manuales de navegador y terminal listadas en [`evidencias/README.md`](evidencias/README.md#2-lista-exacta-de-capturas-de-pantalla-manuales-pendientes-del-usuario) (sin capturas ficticias).

## 4. Defensa oral

- [x] **Materiales personales de preparación de la defensa elaborados:** [`defensa/GUION_DEFENSA.md`](defensa/GUION_DEFENSA.md), [`DEMO_PASO_A_PASO.md`](defensa/DEMO_PASO_A_PASO.md), [`PREGUNTAS_Y_RESPUESTAS.md`](defensa/PREGUNTAS_Y_RESPUESTAS.md), [`MAPA_CODIGO.md`](defensa/MAPA_CODIGO.md), [`GUIA_ESTUDIO.md`](defensa/GUIA_ESTUDIO.md) y [`CHECKLIST_DEMOSTRACION.md`](defensa/CHECKLIST_DEMOSTRACION.md).
- [ ] **Ensayo cronometrado y realización de la defensa individual (≤ 2 minutos):** pendiente de ejecución por el estudiante en la evaluación oral.
