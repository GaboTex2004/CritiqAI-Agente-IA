"""Excepciones controladas y sanitización de secretos para CritiqAI Agent."""

from __future__ import annotations

import re
from typing import Iterable

_PATRON_CLAVE_GOOGLE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")
_PATRON_PARAMETRO_KEY = re.compile(r"(?i)([?&](?:api_)?key=)[^&\s\"']+")
_PATRON_CABECERA_KEY = re.compile(r"(?i)(x-goog-api-key\s*[:=]\s*)[^\s,;\"']+")
_PATRON_BEARER = re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;\"']+")


def sanitizar_mensaje_error(mensaje: str, secretos: Iterable[str | None] = ()) -> str:
    """Elimina cualquier valor de clave API o credencial antes de registrar o propagar un error."""
    texto = str(mensaje or "")
    for secreto in secretos:
        if secreto:
            limpio = secreto.strip()
            if limpio:
                texto = texto.replace(limpio, "[REDACTADO]")
    texto = _PATRON_CLAVE_GOOGLE.sub("[REDACTADO]", texto)
    texto = _PATRON_PARAMETRO_KEY.sub(r"\1[REDACTADO]", texto)
    texto = _PATRON_CABECERA_KEY.sub(r"\1[REDACTADO]", texto)
    texto = _PATRON_BEARER.sub(r"\1[REDACTADO]", texto)
    return texto


class ErrorAgente(Exception):
    """Error base del subsistema agéntico de CritiqAI."""


class ErrorConfiguracionAgente(ErrorAgente, ValueError):
    """Variables de entorno o límites del agente inválidos."""


class ErrorClienteLLM(ErrorAgente):
    """Error base para fallos al comunicarse con el proveedor LLM (Gemini)."""


class ErrorApiKeyNoConfigurada(ErrorClienteLLM):
    """GEMINI_API_KEY no está definida en el entorno."""


class ErrorApiKeyInvalida(ErrorClienteLLM):
    """La clave GEMINI_API_KEY fue rechazada por el proveedor."""


class ErrorModeloNoDisponible(ErrorClienteLLM):
    """El modelo configurado no existe o no está disponible para la cuenta."""


class ErrorTimeoutLLM(ErrorClienteLLM):
    """La solicitud a Gemini superó el tiempo límite configurado."""


class ErrorConexionLLM(ErrorClienteLLM):
    """No fue posible establecer conexión de red con la API de Gemini."""


class ErrorCuotaLLM(ErrorClienteLLM):
    """Se alcanzó el límite de cuota o rate limit de Gemini API."""


class ErrorRespuestaVaciaLLM(ErrorClienteLLM):
    """Gemini devolvió una respuesta sin texto ni solicitudes de herramientas."""


class ErrorRespuestaEstructuradaLLM(ErrorClienteLLM):
    """La salida estructurada no es JSON válido o no cumple el esquema Pydantic."""


class ErrorProveedorLLM(ErrorClienteLLM):
    """Error interno o respuesta inesperada del proveedor Gemini."""
