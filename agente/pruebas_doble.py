"""Doble de prueba determinista para `ClienteGemini` (sin red ni API Key).

Equivalente conceptual a `patrones-agenticos/comun/pruebas.py` (`ClienteGuion`),
permitiendo probar la lógica de Tool Use y Router y especialistas de forma reproducible
y sin consumir cuota de Gemini API.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence, TypeVar

from pydantic import BaseModel, ValidationError

from agente.cliente import (
    DeclaracionHerramienta,
    LlamadaHerramienta,
    MensajesEntrada,
    RespuestaModelo,
    ResultadoHerramientaParaModelo,
    UsoTokens,
)
from agente.config import ConfigAgente
from agente.errores import ErrorRespuestaEstructuradaLLM

T = TypeVar("T", bound=BaseModel)


def respuesta_texto(texto: str, modelo: str = "modelo-simulado") -> RespuestaModelo:
    """Construye una respuesta final textual del doble de prueba."""
    return RespuestaModelo(
        texto=texto,
        llamadas_herramienta=[],
        modelo=modelo,
        razon_parada="end_turn",
        contenido_modelo={"role": "model", "parts": [{"text": texto}]},
    )


def respuesta_herramienta(
    nombre: str,
    argumentos: dict[str, Any],
    id_llamada: str = "call_prueba_1",
    modelo: str = "modelo-simulado",
) -> RespuestaModelo:
    """Construye una respuesta en la que el modelo solicita una herramienta."""
    return respuesta_herramientas([(nombre, argumentos, id_llamada)], modelo=modelo)


def respuesta_herramientas(
    llamadas: Sequence[tuple[str, dict[str, Any], str]],
    modelo: str = "modelo-simulado",
) -> RespuestaModelo:
    """Construye una respuesta con una o varias solicitudes de herramientas en el mismo turno."""
    items = [
        LlamadaHerramienta(nombre=nombre, argumentos=dict(args), id_llamada=id_llamada)
        for nombre, args, id_llamada in llamadas
    ]
    partes = [
        {"function_call": {"id": item.id_llamada, "name": item.nombre, "args": item.argumentos}}
        for item in items
    ]
    return RespuestaModelo(
        texto="",
        llamadas_herramienta=items,
        modelo=modelo,
        razon_parada="tool_use",
        contenido_modelo={"role": "model", "parts": partes},
    )


class ClienteGuion:
    """Imita la interfaz pública de `ClienteGemini` devolviendo respuestas guionizadas."""

    def __init__(
        self,
        respuestas: Sequence[Any] | None = None,
        *,
        responder: Callable[[str, Any, dict[str, Any]], Any] | None = None,
        config: ConfigAgente | None = None,
    ) -> None:
        self._respuestas = list(respuestas or [])
        self._responder = responder
        self.config = config or ConfigAgente(
            api_key=None,
            modelo="modelo-simulado",
            modelo_router="modelo-router-simulado",
        )
        self.uso = UsoTokens()
        self.llamadas: list[dict[str, Any]] = []

    def _siguiente(self, tipo: str, mensajes: Any, opciones: dict[str, Any]) -> Any:
        self.llamadas.append({"tipo": tipo, "mensajes": mensajes, **opciones})
        modelo_usado = opciones.get("modelo") or (
            self.config.modelo_router if tipo == "estructurado" else self.config.modelo
        )
        self.uso.registrar(modelo_usado, None)

        if self._responder is not None:
            siguiente = self._responder(tipo, mensajes, opciones)
        else:
            if not self._respuestas:
                raise AssertionError("ClienteGuion se quedó sin respuestas preparadas.")
            siguiente = self._respuestas.pop(0)

        if isinstance(siguiente, BaseException):
            raise siguiente
        return siguiente

    def completar(
        self,
        mensajes: MensajesEntrada,
        *,
        sistema: str | None = None,
        herramientas: Sequence[DeclaracionHerramienta] | None = None,
        modelo: str | None = None,
        temperatura: float | None = 0.2,
        max_tokens_salida: int | None = None,
        timeout_segundos: float | None = None,
    ) -> RespuestaModelo:
        respuesta = self._siguiente(
            "completar",
            mensajes,
            {
                "sistema": sistema,
                "herramientas": list(herramientas) if herramientas else None,
                "modelo": modelo or self.config.modelo,
                "temperatura": temperatura,
                "max_tokens_salida": max_tokens_salida,
                "timeout_segundos": timeout_segundos,
            },
        )
        if not isinstance(respuesta, RespuestaModelo):
            raise AssertionError(
                f"ClienteGuion esperaba RespuestaModelo en 'completar', recibió {type(respuesta).__name__}."
            )
        return respuesta

    def generar_texto(
        self,
        mensajes: MensajesEntrada,
        *,
        sistema: str | None = None,
        modelo: str | None = None,
        temperatura: float | None = 0.2,
        max_tokens_salida: int | None = None,
        timeout_segundos: float | None = None,
    ) -> str:
        return self.completar(
            mensajes,
            sistema=sistema,
            herramientas=None,
            modelo=modelo,
            temperatura=temperatura,
            max_tokens_salida=max_tokens_salida,
            timeout_segundos=timeout_segundos,
        ).texto

    def estructurado(
        self,
        esquema: type[T],
        mensajes: MensajesEntrada,
        *,
        sistema: str | None = None,
        modelo: str | None = None,
        temperatura: float | None = 0.0,
        max_tokens_salida: int | None = None,
        timeout_segundos: float | None = None,
    ) -> T:
        respuesta = self._siguiente(
            "estructurado",
            mensajes,
            {
                "esquema": esquema,
                "sistema": sistema,
                "modelo": modelo or self.config.modelo_router,
                "temperatura": temperatura,
                "max_tokens_salida": max_tokens_salida,
                "timeout_segundos": timeout_segundos,
            },
        )
        if isinstance(respuesta, esquema):
            return respuesta
        try:
            return esquema.model_validate(respuesta)
        except ValidationError as exc:
            raise ErrorRespuestaEstructuradaLLM(
                f"La respuesta simulada no cumple {esquema.__name__}: {exc.error_count()} error(es)."
            ) from None

    @staticmethod
    def crear_mensaje_usuario(texto: str) -> dict[str, Any]:
        return {"role": "user", "parts": [{"text": texto}]}

    @staticmethod
    def agregar_turno_modelo(historial: list[Any], respuesta: RespuestaModelo) -> list[Any]:
        historial.append(respuesta.contenido_modelo)
        return historial

    @staticmethod
    def construir_turno_resultados_herramientas(
        resultados: Sequence[ResultadoHerramientaParaModelo],
    ) -> dict[str, Any]:
        return {
            "role": "user",
            "parts": [
                {
                    "function_response": {
                        "id": r.id_llamada,
                        "name": r.nombre,
                        "response": r.respuesta,
                        "es_error": r.es_error,
                    }
                }
                for r in resultados
            ],
        }
