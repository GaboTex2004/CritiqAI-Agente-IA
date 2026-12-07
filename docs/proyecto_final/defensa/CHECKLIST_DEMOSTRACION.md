# Checklist Previo a la Demostración y Defensa — CritiqAI Agent

Verifica todos estos puntos **15 minutos antes de la defensa** utilizando PowerShell en la raíz del proyecto. Ningún comando muestra ni imprime `GEMINI_API_KEY`.

---

## 1. Verificación técnica del entorno (PowerShell 5.1)

### 1.1 Docker iniciado, contenedor `app` saludable y puerto `8001` activo
```powershell
docker compose ps
# Esperado: proyecto-topicos-...-app-1   critiqai:1.0   Up ... (healthy)   0.0.0.0:8001->8000/tcp
```
Si el contenedor está detenido, levantarlo **sin borrar datos** (nunca usar `down -v`):
```powershell
docker compose up -d app
```

### 1.2 Modelo original cargado e íntegro (SHA-256)
```powershell
Invoke-RestMethod -Uri "http://localhost:8001/api/health" | ConvertTo-Json
# Esperado: estado = "ok", modelo_cargado = true, modelo = "Regresión Logística"

(Get-FileHash artifacts\modelo_sentimientos.joblib -Algorithm SHA256).Hash
# Esperado: AD7031599A34CED74C6CF9A6268C8DD47BCECF2CC01CB13212117C8FB804CAA9
```

### 1.3 API Key configurada y modelos Gemini correctos (sin exponer credenciales)
```powershell
Invoke-RestMethod -Uri "http://localhost:8001/api/agent/status" | ConvertTo-Json -Depth 5
# Esperado:
# - agente_habilitado: true
# - api_key_configurada: true
# - clasificador_original_disponible: true
# - modelo_gemini: "gemini-3.1-flash-lite"
# - modelo_router: "gemini-3.1-flash-lite"
# - limites.timeout_segundos: 60.0
```

### 1.4 Prueba rápida de conectividad Gemini (1 llamada ligera de diagnóstico)
```powershell
docker compose exec app python scripts/diagnostico_gemini.py --solo-modelos
# Confirma conectividad de red y clave válida sin gastar cuota de generación.
# (Opcional si deseas probar generación completa antes de entrar):
# docker compose exec app python scripts/diagnostico_gemini.py
```

### 1.5 Verificar que las ejecuciones históricas exitosas están accesibles en SQLite
```powershell
Invoke-RestMethod -Uri "http://localhost:8001/api/agent/logs/ag-20261207-012611-ebe8cd" | Select-Object id_ejecucion, estado, especialista, herramientas_ejecutadas
# Esperado: ag-20261207-012611-ebe8cd | ok | analisis_individual | {clasificar_resena}
```

### 1.6 Verificar estado de GitHub y archivos privados protegidos
```powershell
git branch --show-current
git status --short
git log -n 5 --oneline
git check-ignore -v .env data/historial.db
```

---

## 2. Lista de verificación rápida antes de comenzar

- [ ] **Docker iniciado** y contenedor `app` en estado `healthy`.
- [ ] **Puerto `8001` disponible** y respondiendo en `http://localhost:8001`.
- [ ] **Modelo original cargado** (`modelo_cargado: true`, SHA-256 intacto).
- [ ] **API Key configurada** (`api_key_configurada: true`, nunca visible en pantalla ni consola).
- [ ] **Modelos Gemini correctos** (`gemini-3.1-flash-lite` y `timeout_segundos: 60`).
- [ ] **Prueba de conectividad realizada** (sabes de antemano si Gemini responde normal o tiene congestión `503`).
- [ ] **Navegador abierto** en `http://localhost:8001` con zoom legible (100 %–110 %).
- [ ] **Pestaña Asistente IA disponible** y con barra superior verde (`Agente configurado` + `Clasificador original disponible`).
- [ ] **Consulta principal preparada:** acción rápida *Analizar una reseña* (`"Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes."`).
- [ ] **Ejecuciones históricas exitosas accesibles:** `ag-20261207-012611-ebe8cd` y `ag-20261207-012154-e961b1` visibles en **Historial de ejecuciones**.
- [ ] **Evidencias disponibles** en `docs/proyecto_final/evidencias/` (y capturas manuales guardadas si ya las tomaste).
- [ ] **Informe técnico listo** (`docs/proyecto_final/INFORME_TECNICO_FINAL.md`) y `MAPA_CODIGO.md` a mano en el editor.
- [ ] **GitHub actualizado** con la rama final integrada en `main` y `push` verificado en `https://github.com/GaboTex2004/CritiqAI-Agente-IA`.
- [ ] **Plan B ante error `HTTP 503` ensayado:** si Gemini falla en vivo, explicar brevemente el manejo controlado (`Sin especialista asignado`, `0` clasificaciones inventadas) y abrir **Historial de ejecuciones → Ver detalle** de `ag-20261207-012611-ebe8cd` aclarando explícitamente que fue una ejecución real previa persistida en SQLite.
