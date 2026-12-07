"""Esquemas Pydantic HTTP para los endpoints del agente (`/api/agent/*`).

Reutiliza `agente.orquestador.RespuestaAgente` como contrato principal de salida de
`POST /api/agent/consult` para evitar contratos duplicados o incompatibles.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agente.orquestador import MAX_CARACTERES_SOLICITUD, EstadoAgente

EspecialistaFiltro = Literal[
    "analisis_individual",
    "atencion_cliente",
    "analisis_grupal",
    "general",
    "ninguno",
]


class ConsultaAgenteEntrada(BaseModel):
    """Entrada estricta para `POST /api/agent/consult` (prohíbe campos no autorizados)."""

    model_config = ConfigDict(extra="forbid")

    solicitud: str = Field(
        ...,
        description=(
            f"Solicitud en lenguaje natural para CritiqAI Agent "
            f"(1 a {MAX_CARACTERES_SOLICITUD} caracteres)."
        ),
        examples=["Analiza esta reseña: El producto llegó roto y no funciona."],
    )

    @field_validator("solicitud")
    @classmethod
    def validar_solicitud(cls, valor: str) -> str:
        limpia = valor.strip()
        if not limpia:
            raise ValueError("La solicitud está vacía. Escribe qué deseas analizar o consultar.")
        if len(limpia) > MAX_CARACTERES_SOLICITUD:
            raise ValueError(
                f"La solicitud tiene {len(limpia)} caracteres; el máximo permitido es "
                f"{MAX_CARACTERES_SOLICITUD}."
            )
        return limpia


class EstadoAgenteRespuesta(BaseModel):
    """Estado público del subsistema agéntico (nunca expone secretos ni verifica red en vivo)."""

    agente_habilitado: bool
    api_key_configurada: bool
    conectividad_gemini_verificada: bool = False
    nota_conectividad: str
    error_configuracion: Optional[str] = None
    modelo_gemini: Optional[str] = None
    modelo_router: Optional[str] = None
    clasificador_original_disponible: bool
    modelo_clasificador: Optional[str] = None
    especialistas_disponibles: List[str] = Field(default_factory=list)
    herramientas_disponibles: List[str] = Field(default_factory=list)
    limites: Dict[str, Any] = Field(default_factory=dict)


class ResumenEjecucionAgente(BaseModel):
    """Resumen ligero de una ejecución persistida (para listados paginados)."""

    id_ejecucion: str
    fecha_inicio: str
    fecha_fin: str
    estado: str
    solicitud: str
    especialista: str
    confianza_router: Optional[float] = None
    motivo_router: Optional[str] = None
    herramientas_ejecutadas: List[str] = Field(default_factory=list)
    llamadas_llm: int = 0
    llamadas_router: int = 0
    herramientas_solicitadas: int = 0
    herramientas_ejecutadas_total: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    duracion_ms: float = 0.0
    tiene_errores: bool = False


class ListadoEjecucionesAgente(BaseModel):
    """Respuesta paginada de `GET /api/agent/logs`."""

    total: int
    limit: int
    offset: int
    items: List[ResumenEjecucionAgente] = Field(default_factory=list)


class DetalleEjecucionAgente(BaseModel):
    """Detalle completo con traza sanitizada para `GET /api/agent/logs/{id_ejecucion}`."""

    id_ejecucion: str
    fecha_inicio: str
    fecha_fin: str
    estado: str
    solicitud: str
    especialista: str
    confianza_router: Optional[float] = None
    motivo_router: Optional[str] = None
    respuesta: str
    borrador_respuesta_cliente: Optional[str] = None
    herramientas_ejecutadas: List[str] = Field(default_factory=list)
    clasificaciones: List[Dict[str, Any]] = Field(default_factory=list)
    estadisticas: Optional[Dict[str, Any]] = None
    registros_historial: List[Dict[str, Any]] = Field(default_factory=list)
    errores: List[str] = Field(default_factory=list)
    traza: Dict[str, Any] = Field(default_factory=dict)
    metricas_ejecucion: Dict[str, Any] = Field(default_factory=dict)


__all__ = [
    "ConsultaAgenteEntrada",
    "DetalleEjecucionAgente",
    "EspecialistaFiltro",
    "EstadoAgente",
    "EstadoAgenteRespuesta",
    "ListadoEjecucionesAgente",
    "ResumenEjecucionAgente",
]
