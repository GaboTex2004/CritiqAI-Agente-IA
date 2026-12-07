# Documentación del Proyecto Final — CritiqAI Agent

Este índice organiza toda la documentación generada en `docs/proyecto_final/`, distinguiendo los **entregables finales del examen** de los **antecedentes y registros técnicos por fase de desarrollo** (conservados íntegramente para trazabilidad académica).

---

## 1. Entregables finales del examen

| Documento | Propósito principal |
|---|---|
| [**Informe técnico definitivo**](INFORME_TECNICO_FINAL.md) | Documento principal de entrega académica: caso de uso, reutilización del modelo original, diagrama de flujo, justificación de los patrones Tool Use y Router, límites, matriz resumida de pruebas, declaración del uso de IA y conclusiones. |
| [**README raíz del repositorio**](../../README.md) | Guía principal del proyecto individual: continuidad desde `dc75c898`, instalación y ejecución en PowerShell con Docker (`http://localhost:8001`), contratos HTTP, pruebas y limitaciones. |
| [**Matriz de pruebas (`CP-01` a `CP-16`)**](MATRIZ_PRUEBAS.md) | Especificación reproducible y resultados reales/offline de los 5 escenarios obligatorios y las pruebas adicionales de robustez, seguridad y regresión. |
| [**Evidencias sanitizadas por escenario**](evidencias/README.md) | Trazas JSON reales sanitizadas, predicciones directas del modelo original, antecedentes exitosos en SQLite, lista de capturas manuales pendientes y comandos PowerShell reproducibles. |
| [**Matriz de cumplimiento del examen**](MATRIZ_CUMPLIMIENTO_EXAMEN.md) | Trazabilidad requisito por requisito frente a `Enunciado_Parcial_Final_Agente_IA_Actualizado.pdf`, diferenciando estado *Implementado*, *Verificado* y *Pendiente*. |
| [**Checklist de entrega final**](CHECKLIST_ENTREGA.md) | Lista de control honesta para verificar qué entregables están completados y qué acciones operativas restan antes de la entrega y la defensa oral. |

---

## 2. Documentos de auditoría y arquitectura vigente

| Documento | Contenido |
|---|---|
| [Informe de auditoría y pruebas finales (Fase 7)](INFORME_PRUEBAS_FINALES.md) | Auditoría QA completa, tabla de resultados de las `366` pruebas backend y `17` pruebas frontend, build de producción, seguridad y regresión del primer parcial. |
| [Arquitectura del agente](ARQUITECTURA_AGENTE.md) | Diseño modular de `agente/`, `api/` y `frontend/`, diagramas Mermaid, contratos HTTP y variables de entorno. |
| [Requisitos del agente](REQUISITOS_AGENTE.md) | Requisitos funcionales (`RF-01` a `RF-09`), no funcionales (`RNF-01` a `RNF-07`), alcance y criterios de aceptación. |
| [Patrones agénticos](PATRONES_AGENTICOS.md) | Justificación detallada de **Tool Use** y **Router y especialistas**, correspondencia con `../patrones-agenticos` y separación LLM vs. Regresión Logística. |

---

## 3. Antecedentes y registros históricos de desarrollo por fase

Estos documentos se conservan sin eliminar como respaldo cronológico del proceso de ingeniería:

| Documento | Fase / Propósito histórico |
|---|---|
| [Auditoría del proyecto base](AUDITORIA_PROYECTO_BASE.md) | Fase 0 — Análisis del repositorio base del primer parcial (`dc75c898`), componentes reutilizables y riesgos iniciales. |
| [Plan de implementación](PLAN_IMPLEMENTACION.md) | Fase 0 — Planificación por fases y estrategia de ramas Git. |
| [Evidencia de diagnóstico Gemini](EVIDENCIA_DIAGNOSTICO_GEMINI.md) | Fase 1/2 — Verificación inicial real (`5/5`) de `scripts/diagnostico_gemini.py` y selección empírica de `gemini-3.1-flash-lite` (timeout `60 s`). |
| [Implementación de Tool Use](IMPLEMENTACION_TOOL_USE.md) | Fase 3 — Implementación del Patrón 1 (`agente/herramientas.py`, `agente/tool_use.py`, `agente/traza.py`). |
| [Implementación de Router y especialistas](IMPLEMENTACION_ROUTER_ESPECIALISTAS.md) | Fase 4 — Implementación del Patrón 7 (`agente/enrutador.py`, `agente/especialistas.py`, `agente/orquestador.py`, `scripts/demo_agente.py`). |
| [Implementación de API y trazabilidad](IMPLEMENTACION_API_TRAZABILIDAD.md) | Fase 5 — Integración FastAPI (`/api/agent/*`), tabla SQLite `ejecuciones_agente` y volumen persistente `./data:/app/data`. |
| [Implementación del frontend](IMPLEMENTACION_FRONTEND_AGENTE.md) | Fase 6 — Pestaña **Asistente IA** en React + Vite (`frontend/src/componentes/agente/`) y suite Vitest. |
