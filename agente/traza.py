"""Trazabilidad provisional y presupuestos compartibles para CritiqAI Agent.

Registra eventos en memoria (sin persistencia definitiva en SQLite en esta fase)
y provee `PresupuestoEjecucion`, diseñado para compartirse entre el futuro Router
(Patrón 7) y los especialistas (Patrón 1: Tool Use) sin reiniciar contadores.

Nunca almacena claves API, credenciales ni razonamiento privado interno del modelo.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal, Sequence

from agente.config import ConfigAgente
from agente.errores import sanitizar_mensaje_error

TipoEvento = Literal[
    "inicio",
    "llamada_llm",
    "solicitud_herramienta",
    "herramienta_ejecutada",
    "herramienta_rechazada",
    "herramienta_error",
    "limite_alcanzado",
    "error_proveedor",
    "fin",
]


def _utc_ahora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _nuevo_execution_id() -> str:
    marca = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    sufijo = uuid.uuid4().hex[:6]
    return f"ag-{marca}-{sufijo}"


def _sanitizar_valor(valor: Any, secretos: Sequence[str | None]) -> Any:
    """Limpia recursivamente cadenas para garantizar que ningún secreto llegue a la traza."""
    if isinstance(valor, str):
        return sanitizar_mensaje_error(valor, secretos=secretos)
    if isinstance(valor, dict):
        return {str(k): _sanitizar_valor(v, secretos) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_sanitizar_valor(v, secretos) for v in valor]
    if isinstance(valor, tuple):
        return [_sanitizar_valor(v, secretos) for v in valor]
    return valor


@dataclass
class PresupuestoEjecucion:
    """Contadores verificables de iteraciones, llamadas al LLM y ejecuciones de herramientas.

    Se comprueban siempre ANTES de realizar una nueva operación y pueden pasarse
    entre múltiples componentes (ej. Router + Especialista) para compartir presupuesto.
    """

    max_pasos: int
    max_llamadas_herramienta: int
    max_llamadas_llm: int
    iteraciones: int = 0
    llamadas_llm: int = 0
    solicitudes_herramienta_recibidas: int = 0
    llamadas_herramienta_ejecutadas: int = 0

    @classmethod
    def desde_config(cls, config: ConfigAgente) -> "PresupuestoEjecucion":
        return cls(
            max_pasos=config.max_pasos,
            max_llamadas_herramienta=config.max_llamadas_herramienta,
            max_llamadas_llm=config.max_llamadas_llm,
        )

    def puede_ejecutar_paso(self) -> bool:
        return self.iteraciones < self.max_pasos

    def puede_llamar_llm(self) -> bool:
        return self.llamadas_llm < self.max_llamadas_llm

    def puede_ejecutar_herramienta(self) -> bool:
        return self.llamadas_herramienta_ejecutadas < self.max_llamadas_herramienta

    def registrar_paso(self) -> None:
        self.iteraciones += 1

    def registrar_llamada_llm(self) -> None:
        self.llamadas_llm += 1

    def registrar_solicitud_herramienta(self) -> None:
        self.solicitudes_herramienta_recibidas += 1

    def registrar_ejecucion_herramienta(self) -> None:
        self.llamadas_herramienta_ejecutadas += 1


@dataclass
class EventoTraza:
    """Evento individual verificable dentro de una ejecución del agente."""

    orden: int
    timestamp_utc: str
    tipo: TipoEvento
    estado: str = "ok"
    herramienta: str | None = None
    argumentos: dict[str, Any] | None = None
    resultado: dict[str, Any] | None = None
    error: str | None = None
    duracion_ms: float = 0.0
    detalle: str | None = None

    def a_dict(self) -> dict[str, Any]:
        return {
            "orden": self.orden,
            "timestamp_utc": self.timestamp_utc,
            "tipo": self.tipo,
            "estado": self.estado,
            "herramienta": self.herramienta,
            "argumentos": self.argumentos,
            "resultado": self.resultado,
            "error": self.error,
            "duracion_ms": round(self.duracion_ms, 2),
            "detalle": self.detalle,
        }


@dataclass
class TrazaEjecucion:
    """Registro estructurado en memoria de una ejecución completa de Tool Use."""

    modelo_llm: str
    herramientas_disponibles: list[str]
    execution_id: str = field(default_factory=_nuevo_execution_id)
    timestamp_utc: str = field(default_factory=_utc_ahora_iso)
    eventos: list[EventoTraza] = field(default_factory=list)
    iteraciones: int = 0
    llamadas_llm: int = 0
    solicitudes_herramienta_recibidas: int = 0
    llamadas_herramienta_ejecutadas: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    duracion_total_ms: float = 0.0
    estado_final: str = "en_progreso"
    motivo_finalizacion: str = ""
    _secretos: tuple[str | None, ...] = field(default=(), repr=False)

    def agregar_evento(
        self,
        tipo: TipoEvento,
        *,
        estado: str = "ok",
        herramienta: str | None = None,
        argumentos: dict[str, Any] | None = None,
        resultado: dict[str, Any] | None = None,
        error: str | None = None,
        duracion_ms: float = 0.0,
        detalle: str | None = None,
    ) -> EventoTraza:
        """Agrega un evento sanitizado garantizando cero exposición de credenciales."""
        evento = EventoTraza(
            orden=len(self.eventos) + 1,
            timestamp_utc=_utc_ahora_iso(),
            tipo=tipo,
            estado=estado,
            herramienta=herramienta,
            argumentos=_sanitizar_valor(argumentos, self._secretos) if argumentos is not None else None,
            resultado=_sanitizar_valor(resultado, self._secretos) if resultado is not None else None,
            error=sanitizar_mensaje_error(error, secretos=self._secretos) if error else None,
            duracion_ms=round(float(duracion_ms), 2),
            detalle=sanitizar_mensaje_error(detalle, secretos=self._secretos) if detalle else None,
        )
        self.eventos.append(evento)
        return evento

    def sincronizar_presupuesto(self, presupuesto: PresupuestoEjecucion) -> None:
        self.iteraciones = presupuesto.iteraciones
        self.llamadas_llm = presupuesto.llamadas_llm
        self.solicitudes_herramienta_recibidas = presupuesto.solicitudes_herramienta_recibidas
        self.llamadas_herramienta_ejecutadas = presupuesto.llamadas_herramienta_ejecutadas

    def registrar_tokens(self, entrada: int, salida: int) -> None:
        self.tokens_entrada += int(entrada or 0)
        self.tokens_salida += int(salida or 0)

    def finalizar(self, *, estado_final: str, motivo: str, duracion_total_ms: float) -> None:
        self.estado_final = estado_final
        self.motivo_finalizacion = sanitizar_mensaje_error(motivo, secretos=self._secretos)
        self.duracion_total_ms = round(float(duracion_total_ms), 2)
        self.agregar_evento(
            "fin",
            estado=estado_final,
            duracion_ms=self.duracion_total_ms,
            detalle=self.motivo_finalizacion,
        )

    def a_dict(self) -> dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "timestamp_utc": self.timestamp_utc,
            "modelo_llm": self.modelo_llm,
            "herramientas_disponibles": list(self.herramientas_disponibles),
            "iteraciones": self.iteraciones,
            "llamadas_llm": self.llamadas_llm,
            "solicitudes_herramienta_recibidas": self.solicitudes_herramienta_recibidas,
            "llamadas_herramienta_ejecutadas": self.llamadas_herramienta_ejecutadas,
            "tokens_entrada": self.tokens_entrada,
            "tokens_salida": self.tokens_salida,
            "duracion_total_ms": round(self.duracion_total_ms, 2),
            "estado_final": self.estado_final,
            "motivo_finalizacion": self.motivo_finalizacion,
            "eventos": [e.a_dict() for e in self.eventos],
        }
