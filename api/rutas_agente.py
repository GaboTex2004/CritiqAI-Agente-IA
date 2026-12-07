"""Endpoints FastAPI del subsistema CritiqAI Agent (`/api/agent/*`).

Diseño:
- Separado de los endpoints del primer parcial mediante `APIRouter`.
- Reutiliza la instancia compartida `ServicioModelo` sin recargar el modelo.
- Endpoints síncronos (`def`) ejecutados en el threadpool de FastAPI para no bloquear
  el event loop con las llamadas síncronas de Gemini y SQLite.
- Cada consulta crea su propio cliente/presupuesto/traza para garantizar aislamiento
  entre solicitudes concurrentes.
- Nunca realiza llamadas externas a Gemini durante el arranque ni en `/api/agent/status`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from agente.cliente import ClienteGemini
from agente.config import ConfigAgente, cargar_config_agente
from agente.enrutador import ESPECIALISTAS_AUTORIZADOS
from agente.errores import ErrorConfiguracionAgente, sanitizar_mensaje_error
from agente.herramientas import MAX_REGISTROS_HISTORIAL_AGENTE, MAX_RESENAS_LOTE_AGENTE
from agente.orquestador import (
    MAX_CARACTERES_SOLICITUD,
    EstadoAgente,
    OrquestadorCritiqAI,
    RespuestaAgente,
)
from api.esquemas import Error
from api.esquemas_agente import (
    ConsultaAgenteEntrada,
    DetalleEjecucionAgente,
    EspecialistaFiltro,
    EstadoAgenteRespuesta,
    ListadoEjecucionesAgente,
)
from api.servicio import ServicioModelo
from db.database import (
    MAX_LIMIT_LOGS_AGENTE,
    ErrorPersistenciaAgente,
    guardar_ejecucion_agente,
    listar_ejecuciones_agente,
    obtener_ejecucion_agente,
)

logger = logging.getLogger("critiqai.api.agente")

HERRAMIENTAS_PUBLICAS = [
    "clasificar_resena",
    "clasificar_lote_resenas",
    "consultar_historial_resenas",
]

NOTA_CONECTIVIDAD_STATUS = (
    "Este endpoint reporta únicamente la configuración local sin realizar llamadas externas "
    "a Gemini. La conectividad real con el proveedor se verifica al ejecutar una consulta "
    "o mediante scripts/diagnostico_gemini.py."
)

# Referencia al servicio original compartido (inyectada desde api/main.py en lifespan).
_servicio_modelo_compartido: Optional[ServicioModelo] = None


def configurar_servicio_agente(servicio: ServicioModelo) -> None:
    """Registra la instancia compartida de `ServicioModelo` para inyección en las rutas."""
    global _servicio_modelo_compartido
    _servicio_modelo_compartido = servicio


def obtener_servicio_modelo() -> ServicioModelo:
    """Dependencia FastAPI que entrega la instancia compartida del clasificador original."""
    if _servicio_modelo_compartido is None:
        raise HTTPException(503, "Servicio del modelo no inicializado.")
    return _servicio_modelo_compartido


def obtener_config_y_error() -> tuple[Optional[ConfigAgente], Optional[str]]:
    """Carga la configuración del agente de forma segura sin interrumpir nunca el arranque."""
    try:
        return cargar_config_agente(), None
    except ErrorConfiguracionAgente as exc:
        return None, sanitizar_mensaje_error(str(exc))


def obtener_fabrica_cliente() -> Callable[[ConfigAgente], Any]:
    """Dependencia sobreescribible en pruebas para inyectar `ClienteGuion` sin red."""
    return lambda cfg: ClienteGemini(cfg)


def obtener_ruta_db_agente() -> Optional[Path]:
    """Dependencia sobreescribible en pruebas para aislar SQLite en `tmp_path`."""
    return None


router_agente = APIRouter(prefix="/api/agent", tags=["Agente IA"])


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _limites_publicos(cfg: Optional[ConfigAgente]) -> dict[str, Any]:
    if cfg is None:
        return {
            "max_caracteres_solicitud": MAX_CARACTERES_SOLICITUD,
            "max_resenas_lote_agente": MAX_RESENAS_LOTE_AGENTE,
            "max_registros_historial_agente": MAX_REGISTROS_HISTORIAL_AGENTE,
        }
    return {
        "max_pasos": cfg.max_pasos,
        "max_llamadas_herramienta": cfg.max_llamadas_herramienta,
        "max_llamadas_llm": cfg.max_llamadas_llm,
        "timeout_segundos": cfg.timeout_segundos,
        "umbral_confianza_router": cfg.umbral_confianza_router,
        "max_caracteres_solicitud": MAX_CARACTERES_SOLICITUD,
        "max_resenas_lote_agente": MAX_RESENAS_LOTE_AGENTE,
        "max_registros_historial_agente": MAX_REGISTROS_HISTORIAL_AGENTE,
    }


@router_agente.get(
    "/status",
    response_model=EstadoAgenteRespuesta,
    summary="Estado de configuración del agente IA (sin llamadas externas)",
)
def agent_status(
    servicio: ServicioModelo = Depends(obtener_servicio_modelo),
    estado_cfg: tuple[Optional[ConfigAgente], Optional[str]] = Depends(obtener_config_y_error),
):
    cfg, error_cfg = estado_cfg
    habilitado = bool(cfg is not None and cfg.agente_habilitado and error_cfg is None)
    return EstadoAgenteRespuesta(
        agente_habilitado=habilitado,
        api_key_configurada=bool(cfg is not None and cfg.agente_habilitado),
        conectividad_gemini_verificada=False,
        nota_conectividad=NOTA_CONECTIVIDAD_STATUS,
        error_configuracion=error_cfg,
        modelo_gemini=cfg.modelo if cfg else None,
        modelo_router=cfg.modelo_router if cfg else None,
        clasificador_original_disponible=servicio.listo,
        modelo_clasificador=servicio.nombre_modelo,
        especialistas_disponibles=list(ESPECIALISTAS_AUTORIZADOS),
        herramientas_disponibles=list(HERRAMIENTAS_PUBLICAS),
        limites=_limites_publicos(cfg),
    )


@router_agente.post(
    "/consult",
    response_model=RespuestaAgente,
    responses={
        422: {"model": Error, "description": "Solicitud inválida"},
        502: {"model": RespuestaAgente, "description": "Error controlado del proveedor Gemini o del Router"},
        503: {"model": Error, "description": "Agente deshabilitado (sin API Key o configuración inválida)"},
        504: {"model": RespuestaAgente, "description": "Tiempo de espera agotado al consultar Gemini"},
    },
    summary="Ejecuta una solicitud en lenguaje natural mediante CritiqAI Agent",
)
def agent_consult(
    entrada: ConsultaAgenteEntrada,
    servicio: ServicioModelo = Depends(obtener_servicio_modelo),
    estado_cfg: tuple[Optional[ConfigAgente], Optional[str]] = Depends(obtener_config_y_error),
    crear_cliente: Callable[[ConfigAgente], Any] = Depends(obtener_fabrica_cliente),
    ruta_db: Optional[Path] = Depends(obtener_ruta_db_agente),
):
    cfg, error_cfg = estado_cfg
    if error_cfg is not None or cfg is None:
        raise HTTPException(
            503,
            f"CritiqAI Agent está deshabilitado por configuración inválida: {error_cfg}",
        )

    # Si se usa el cliente real (producción) sin GEMINI_API_KEY, responder 503 claro
    # sin afectar los endpoints del primer parcial.
    cliente = crear_cliente(cfg)
    if isinstance(cliente, ClienteGemini) and not cfg.agente_habilitado:
        raise HTTPException(
            503,
            "CritiqAI Agent no está habilitado porque GEMINI_API_KEY no está configurada. "
            "El clasificador original del primer parcial sigue funcionando normalmente.",
        )

    fecha_inicio = _utc_iso()
    try:
        orquestador = OrquestadorCritiqAI.crear(
            cliente=cliente,
            servicio=servicio,
            config=cfg,
            ruta_db=ruta_db,
        )
        respuesta = orquestador.atender(entrada.solicitud)
    except Exception as exc:
        # Nunca devolver stack traces ni secretos al cliente HTTP.
        mensaje_seguro = sanitizar_mensaje_error(str(exc), secretos=(cfg.api_key,))
        logger.error("Error inesperado atendiendo /api/agent/consult: %s", mensaje_seguro)
        raise HTTPException(
            500,
            "Ocurrió un error interno controlado al procesar la solicitud del agente.",
        ) from None

    fecha_fin = _utc_iso()

    # Persistencia honesta en SQLite: si falla, nunca se oculta ni se afirma éxito.
    try:
        guardar_ejecucion_agente(
            respuesta.model_dump(),
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            secretos=(cfg.api_key,),
            ruta_db=ruta_db,
        )
        respuesta.metricas_ejecucion["traza_persistida"] = True
    except ErrorPersistenciaAgente as exc:
        aviso = sanitizar_mensaje_error(
            f"Error de persistencia en SQLite: la ejecución no pudo guardarse ({exc}).",
            secretos=(cfg.api_key,),
        )
        logger.error("Fallo persistiendo ejecución %s: %s", respuesta.id_ejecucion, aviso)
        respuesta.metricas_ejecucion["traza_persistida"] = False
        respuesta.errores.append(aviso)

    # Códigos HTTP diferenciados conservando siempre el contrato RespuestaAgente e id_ejecucion.
    if respuesta.estado == "error_llm":
        texto_err = " ".join(respuesta.errores).lower()
        codigo_http = 504 if ("tiempo de espera" in texto_err or "timeout" in texto_err) else 502
        return JSONResponse(status_code=codigo_http, content=respuesta.model_dump())

    if respuesta.estado == "error_router":
        return JSONResponse(status_code=502, content=respuesta.model_dump())

    return respuesta


@router_agente.get(
    "/logs",
    response_model=ListadoEjecucionesAgente,
    summary="Lista paginada de ejecuciones del agente (solo lectura)",
)
def agent_logs(
    limit: int = Query(default=20, ge=1, le=MAX_LIMIT_LOGS_AGENTE),
    offset: int = Query(default=0, ge=0),
    estado: Optional[EstadoAgente] = Query(default=None),
    especialista: Optional[EspecialistaFiltro] = Query(default=None),
    ruta_db: Optional[Path] = Depends(obtener_ruta_db_agente),
):
    try:
        return listar_ejecuciones_agente(
            limit=limit,
            offset=offset,
            estado=estado,
            especialista=especialista,
            ruta_db=ruta_db,
        )
    except ErrorPersistenciaAgente as exc:
        logger.error("Error consultando /api/agent/logs: %s", exc)
        raise HTTPException(
            503,
            "No fue posible consultar el registro de ejecuciones del agente en SQLite.",
        ) from None


@router_agente.get(
    "/logs/{id_ejecucion}",
    response_model=DetalleEjecucionAgente,
    responses={404: {"model": Error, "description": "Ejecución no encontrada"}},
    summary="Detalle completo y traza de una ejecución específica (solo lectura)",
)
def agent_log_detail(
    id_ejecucion: str,
    ruta_db: Optional[Path] = Depends(obtener_ruta_db_agente),
):
    limpio = id_ejecucion.strip()
    if not limpio or len(limpio) > 80:
        raise HTTPException(422, "El identificador de ejecución no tiene un formato válido.")
    try:
        detalle = obtener_ejecucion_agente(limpio, ruta_db=ruta_db)
    except ErrorPersistenciaAgente as exc:
        logger.error("Error consultando /api/agent/logs/%s: %s", limpio, exc)
        raise HTTPException(
            503,
            "No fue posible consultar el detalle de la ejecución en SQLite.",
        ) from None

    if detalle is None:
        raise HTTPException(404, f"No se encontró la ejecución del agente con ID '{limpio}'.")
    return detalle
