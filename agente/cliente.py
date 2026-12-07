"""Cliente mínimo sobre el SDK oficial Google Gen AI (`google-genai`).

Centraliza toda la comunicación con Gemini siguiendo la separación de responsabilidades
de `patrones-agenticos/comun/cliente.py`, adaptada al protocolo oficial de Gemini:

- `generar_texto` / `completar` -> generación textual y Function Calling manual.
- `estructurado` -> salida validada con esquema Pydantic (para el Router).
- `crear_mensaje_usuario`, `agregar_turno_modelo` y
  `construir_turno_resultados_herramientas` -> preservan el historial nativo del SDK
  (incluyendo `thought_signature` e `id` de llamadas a herramientas).

El cliente deshabilita `automatic_function_calling` y nunca ejecuta funciones de negocio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from agente.config import ConfigAgente
from agente.errores import (
    ErrorApiKeyInvalida,
    ErrorClienteLLM,
    ErrorConexionLLM,
    ErrorCuotaLLM,
    ErrorModeloNoDisponible,
    ErrorProveedorLLM,
    ErrorRespuestaEstructuradaLLM,
    ErrorRespuestaVaciaLLM,
    ErrorTimeoutLLM,
    sanitizar_mensaje_error,
)

T = TypeVar("T", bound=BaseModel)

MensajesEntrada = str | Sequence[Any]


@dataclass
class UsoTokens:
    """Contador acumulado de solicitudes y tokens consumidos en la sesión del cliente."""

    llamadas: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    tokens_totales: int = 0
    por_modelo: dict[str, int] = field(default_factory=dict)

    def registrar(self, modelo: str, usage_metadata: Any | None) -> tuple[int, int]:
        """Registra una llamada y extrae tokens de `usage_metadata` si está presente."""
        entrada = int(getattr(usage_metadata, "prompt_token_count", 0) or 0)
        salida = int(getattr(usage_metadata, "candidates_token_count", 0) or 0)
        total = int(getattr(usage_metadata, "total_token_count", 0) or (entrada + salida))
        self.llamadas += 1
        self.tokens_entrada += entrada
        self.tokens_salida += salida
        self.tokens_totales += total
        self.por_modelo[modelo] = self.por_modelo.get(modelo, 0) + 1
        return entrada, salida


@dataclass(frozen=True)
class DeclaracionHerramienta:
    """Contrato declarativo de una herramienta para Function Calling (sin código ejecutable)."""

    nombre: str
    descripcion: str
    parametros_json_schema: dict[str, Any] = field(
        default_factory=lambda: {"type": "object", "properties": {}, "required": []}
    )

    def a_function_declaration(self) -> types.FunctionDeclaration:
        """Convierte la declaración al objeto oficial `types.FunctionDeclaration` del SDK."""
        return types.FunctionDeclaration(
            name=self.nombre,
            description=self.descripcion,
            parameters_json_schema=self.parametros_json_schema,
        )


@dataclass(frozen=True)
class LlamadaHerramienta:
    """Solicitud de herramienta emitida por Gemini para que nuestro código la ejecute."""

    nombre: str
    argumentos: dict[str, Any]
    id_llamada: str | None = None


@dataclass(frozen=True)
class ResultadoHerramientaParaModelo:
    """Resultado de una ejecución local listo para devolverse a Gemini."""

    nombre: str
    respuesta: dict[str, Any]
    id_llamada: str | None = None
    es_error: bool = False


@dataclass
class RespuestaModelo:
    """Respuesta normalizada de una llamada a Gemini, conservando metadatos nativos del SDK."""

    texto: str
    llamadas_herramienta: list[LlamadaHerramienta] = field(default_factory=list)
    modelo: str = ""
    razon_parada: str = "end_turn"
    contenido_modelo: Any = None
    tokens_entrada: int = 0
    tokens_salida: int = 0

    @property
    def solicita_herramientas(self) -> bool:
        """True cuando Gemini pidió ejecutar al menos una herramienta."""
        return bool(self.llamadas_herramienta)


# --------------------------------------------------------------------------- #
# Helpers de historial compatibles con el protocolo oficial de Gemini
# --------------------------------------------------------------------------- #
def crear_mensaje_usuario(texto: str) -> types.Content:
    """Crea un turno `user` oficial para la lista `contents` del SDK."""
    return types.Content(role="user", parts=[types.Part.from_text(text=texto)])


def agregar_turno_modelo(historial: list[Any], respuesta: RespuestaModelo) -> list[Any]:
    """Agrega el turno del modelo preservando el `types.Content` original del SDK.

    Conservar `respuesta.contenido_modelo` intacto mantiene `thought_signature`,
    `function_call.id` y el orden exacto de partes exigido por Gemini.
    """
    if respuesta.contenido_modelo is not None:
        historial.append(respuesta.contenido_modelo)
    elif respuesta.texto:
        historial.append(
            types.Content(role="model", parts=[types.Part.from_text(text=respuesta.texto)])
        )
    return historial


def _crear_parte_respuesta_herramienta(resultado: ResultadoHerramientaParaModelo) -> types.Part:
    """Construye un `types.Part` con `FunctionResponse` preservando `id` si existe."""
    payload = dict(resultado.respuesta)
    if resultado.es_error and "error" not in payload:
        payload = {"error": True, **payload}

    if resultado.id_llamada is not None:
        # `FunctionResponse` acepta `id` explícito en el protocolo oficial para correlacionar llamadas.
        return types.Part(
            function_response=types.FunctionResponse(
                id=resultado.id_llamada,
                name=resultado.nombre,
                response=payload,
            )
        )
    return types.Part.from_function_response(name=resultado.nombre, response=payload)


def construir_turno_resultados_herramientas(
    resultados: Sequence[ResultadoHerramientaParaModelo],
) -> types.Content:
    """Empaqueta todos los resultados de herramientas de un turno en un único `Content`."""
    if not resultados:
        raise ValueError("Se requiere al menos un resultado de herramienta.")
    partes = [_crear_parte_respuesta_herramienta(r) for r in resultados]
    return types.Content(role="user", parts=partes)


def _normalizar_contenidos(mensajes: MensajesEntrada) -> list[Any]:
    """Convierte texto plano o lista de turnos en una lista compatible con `contents`."""
    if isinstance(mensajes, str):
        return [crear_mensaje_usuario(mensajes)]
    contenidos: list[Any] = []
    for item in mensajes:
        if isinstance(item, str):
            contenidos.append(crear_mensaje_usuario(item))
        else:
            contenidos.append(item)
    return contenidos


def _construir_herramientas_sdk(
    herramientas: Sequence[DeclaracionHerramienta] | None,
) -> list[types.Tool] | None:
    """Convierte declaraciones a `types.Tool` rechazando callables ejecutables directos."""
    if not herramientas:
        return None
    declaraciones: list[types.FunctionDeclaration] = []
    for h in herramientas:
        if callable(h):
            raise TypeError(
                "ClienteGemini no acepta funciones Python ejecutables directamente. "
                "Usa DeclaracionHerramienta para mantener control explícito de la ejecución."
            )
        if not isinstance(h, DeclaracionHerramienta):
            raise TypeError(
                f"Se esperaba DeclaracionHerramienta, se recibió {type(h).__name__}."
            )
        declaraciones.append(h.a_function_declaration())
    return [types.Tool(function_declarations=declaraciones)]


class ClienteGemini:
    """Envoltura delgada y controlada del SDK oficial `google-genai`."""

    def __init__(self, config: ConfigAgente, *, sdk_client: Any | None = None) -> None:
        self.config = config
        self.uso = UsoTokens()
        self._sdk_client = sdk_client

    # ------------------------------------------------------------------ #
    # Gestión segura del cliente SDK y opciones HTTP
    # ------------------------------------------------------------------ #
    def _http_options(self, timeout_segundos: float | None = None) -> types.HttpOptions:
        segundos = self.config.timeout_segundos if timeout_segundos is None else timeout_segundos
        if isinstance(segundos, bool) or not isinstance(segundos, (int, float)) or segundos <= 0:
            raise ValueError("timeout_segundos debe ser un número mayor que 0.")
        timeout_ms = int(round(float(segundos) * 1000))
        return types.HttpOptions(
            timeout=timeout_ms,
            retry_options=types.HttpRetryOptions(
                attempts=self.config.max_reintentos_http,
                initial_delay=0.5,
                max_delay=2.0,
            ),
        )

    def _obtener_cliente_sdk(self) -> Any:
        """Inicializa `genai.Client` de forma diferida al realizar una llamada real."""
        if self._sdk_client is not None:
            return self._sdk_client
        api_key = self.config.requerir_api_key()
        self._sdk_client = genai.Client(
            api_key=api_key,
            http_options=self._http_options(),
        )
        return self._sdk_client

    def _sanitizar(self, texto: Any) -> str:
        return sanitizar_mensaje_error(str(texto or ""), secretos=(self.config.api_key,))

    def _traducir_error(self, exc: Exception, modelo: str) -> ErrorClienteLLM:
        """Convierte excepciones del SDK o de red en errores controlados sin exponer secretos."""
        if isinstance(exc, ErrorClienteLLM):
            return exc

        nombre_tipo = type(exc).__name__.lower()
        mensaje_raw = getattr(exc, "message", None) or str(exc)
        mensaje_limpio = self._sanitizar(mensaje_raw)
        mensaje_lower = mensaje_limpio.lower()

        if isinstance(exc, TimeoutError) or "timeout" in nombre_tipo or "timed out" in mensaje_lower:
            return ErrorTimeoutLLM(
                f"Tiempo de espera agotado al consultar Gemini ({self.config.timeout_segundos:g} s)."
            )

        if isinstance(exc, genai_errors.APIError):
            codigo = getattr(exc, "code", None)
            estado = str(getattr(exc, "status", "") or "").upper()

            if codigo in (401, 403) or estado in ("UNAUTHENTICATED", "PERMISSION_DENIED") or (
                codigo == 400
                and ("api key" in mensaje_lower or "api_key_invalid" in mensaje_lower)
            ):
                return ErrorApiKeyInvalida(
                    "La clave de Gemini API es inválida o no tiene permisos para esta operación."
                )

            if codigo == 404 or estado == "NOT_FOUND" or (
                "not found" in mensaje_lower and "model" in mensaje_lower
            ):
                return ErrorModeloNoDisponible(
                    f"El modelo '{modelo}' no existe o no está disponible para la API Key configurada."
                )

            if codigo == 429 or estado == "RESOURCE_EXHAUSTED" or "quota" in mensaje_lower or "rate limit" in mensaje_lower:
                return ErrorCuotaLLM(
                    "Se alcanzó el límite de cuota o velocidad (rate limit) de Gemini API. Intenta nuevamente más tarde."
                )

            if codigo == 504 or estado == "DEADLINE_EXCEEDED":
                return ErrorTimeoutLLM(
                    f"Gemini superó el tiempo límite al procesar la solicitud (modelo '{modelo}')."
                )

            return ErrorProveedorLLM(
                f"Error del proveedor Gemini (código {codigo or 'desconocido'}): {mensaje_limpio}"
            )

        if isinstance(exc, (ConnectionError, OSError)) or "connect" in nombre_tipo or "network" in nombre_tipo:
            return ErrorConexionLLM(
                f"Error de conexión al comunicarse con Gemini API: {mensaje_limpio}"
            )

        return ErrorProveedorLLM(f"Error inesperado al consultar Gemini API: {mensaje_limpio}")

    # ------------------------------------------------------------------ #
    # Construcción de configuración y extracción segura de respuestas
    # ------------------------------------------------------------------ #
    def _construir_config_generacion(
        self,
        *,
        sistema: str | None,
        herramientas: Sequence[DeclaracionHerramienta] | None,
        temperatura: float | None,
        max_tokens_salida: int | None,
        esquema_salida: type[BaseModel] | dict[str, Any] | None,
        timeout_segundos: float | None,
    ) -> types.GenerateContentConfig:
        opciones: dict[str, Any] = {
            # Control explícito: el SDK nunca debe ejecutar funciones por su cuenta.
            "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
        }
        if sistema:
            opciones["system_instruction"] = sistema
        if temperatura is not None:
            opciones["temperature"] = temperatura
        if max_tokens_salida is not None:
            opciones["max_output_tokens"] = max_tokens_salida
        if herramientas:
            opciones["tools"] = _construir_herramientas_sdk(herramientas)
        if esquema_salida is not None:
            opciones["response_mime_type"] = "application/json"
            if isinstance(esquema_salida, dict):
                esquema_json = esquema_salida
            elif isinstance(esquema_salida, type) and issubclass(esquema_salida, BaseModel):
                esquema_json = esquema_salida.model_json_schema()
            else:
                raise TypeError(
                    "esquema_salida debe ser una subclase de pydantic.BaseModel o un dict JSON Schema."
                )
            # Usar exclusivamente `response_json_schema` (JSON Schema estándar) y nunca
            # `response_schema`: evita que google-genai serialice `additional_properties`
            # para contratos Pydantic con `extra="forbid"` (rechazado con 400 por Gemini API).
            opciones["response_json_schema"] = esquema_json
        if timeout_segundos is not None:
            opciones["http_options"] = self._http_options(timeout_segundos)
        return types.GenerateContentConfig(**opciones)

    @staticmethod
    def _extraer_candidato_y_partes(respuesta_sdk: Any) -> tuple[Any, list[str], list[LlamadaHerramienta], str]:
        candidatos = getattr(respuesta_sdk, "candidates", None) or []
        if not candidatos:
            return None, [], [], "empty"

        candidato = candidatos[0]
        contenido = getattr(candidato, "content", None)
        partes = getattr(contenido, "parts", None) or []

        textos: list[str] = []
        llamadas: list[LlamadaHerramienta] = []
        for parte in partes:
            # Ignorar partes de pensamiento interno en el texto visible si existieran.
            if getattr(parte, "thought", False):
                continue
            fc = getattr(parte, "function_call", None)
            if fc is not None:
                nombre = getattr(fc, "name", None)
                if not nombre:
                    raise ErrorProveedorLLM("Gemini devolvió una solicitud de herramienta sin nombre.")
                raw_args = getattr(fc, "args", None) or {}
                if not isinstance(raw_args, dict):
                    try:
                        raw_args = dict(raw_args)
                    except (TypeError, ValueError) as exc:
                        raise ErrorProveedorLLM(
                            f"Argumentos inválidos en function_call '{nombre}'."
                        ) from exc
                llamadas.append(
                    LlamadaHerramienta(
                        nombre=str(nombre),
                        argumentos=raw_args,
                        id_llamada=getattr(fc, "id", None),
                    )
                )
                continue

            texto_parte = getattr(parte, "text", None)
            if isinstance(texto_parte, str) and texto_parte:
                textos.append(texto_parte)

        finish_reason = getattr(candidato, "finish_reason", None)
        razon = "tool_use" if llamadas else (str(finish_reason) if finish_reason else "end_turn")
        return contenido, textos, llamadas, razon

    # ------------------------------------------------------------------ #
    # Interfaces públicas: A) texto, B) estructurado, C/D) Function Calling
    # ------------------------------------------------------------------ #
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
        """Ejecuta una llamada a Gemini (texto o solicitud de herramientas sin auto-ejecución)."""
        modelo_efectivo = modelo or self.config.modelo
        cliente_sdk = self._obtener_cliente_sdk()
        contenidos = _normalizar_contenidos(mensajes)
        config_gen = self._construir_config_generacion(
            sistema=sistema,
            herramientas=herramientas,
            temperatura=temperatura,
            max_tokens_salida=max_tokens_salida,
            esquema_salida=None,
            timeout_segundos=timeout_segundos,
        )

        try:
            respuesta_sdk = cliente_sdk.models.generate_content(
                model=modelo_efectivo,
                contents=contenidos,
                config=config_gen,
            )
        except Exception as exc:
            raise self._traducir_error(exc, modelo_efectivo) from None

        entrada, salida = self.uso.registrar(
            modelo_efectivo, getattr(respuesta_sdk, "usage_metadata", None)
        )
        contenido_modelo, textos, llamadas, razon = self._extraer_candidato_y_partes(respuesta_sdk)

        texto_final = "\n".join(textos).strip()
        if not texto_final and not llamadas:
            # Respaldo seguro solo si el objeto simulado expone `.text` sin `candidates`.
            texto_directo = getattr(respuesta_sdk, "text", None)
            if isinstance(texto_directo, str) and texto_directo.strip():
                texto_final = texto_directo.strip()

        if not texto_final and not llamadas:
            raise ErrorRespuestaVaciaLLM(
                f"Gemini devolvió una respuesta vacía sin texto ni herramientas (modelo '{modelo_efectivo}')."
            )

        return RespuestaModelo(
            texto=texto_final,
            llamadas_herramienta=llamadas,
            modelo=modelo_efectivo,
            razon_parada=razon,
            contenido_modelo=contenido_modelo,
            tokens_entrada=entrada,
            tokens_salida=salida,
        )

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
        """Atajo para generación textual pura sin herramientas."""
        respuesta = self.completar(
            mensajes,
            sistema=sistema,
            herramientas=None,
            modelo=modelo,
            temperatura=temperatura,
            max_tokens_salida=max_tokens_salida,
            timeout_segundos=timeout_segundos,
        )
        return respuesta.texto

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
        """Solicita una salida estructurada validada estrictamente contra un esquema Pydantic."""
        if not (isinstance(esquema, type) and issubclass(esquema, BaseModel)):
            raise TypeError("esquema debe ser una subclase de pydantic.BaseModel.")

        modelo_efectivo = modelo or self.config.modelo_router
        cliente_sdk = self._obtener_cliente_sdk()
        contenidos = _normalizar_contenidos(mensajes)
        config_gen = self._construir_config_generacion(
            sistema=sistema,
            herramientas=None,
            temperatura=temperatura,
            max_tokens_salida=max_tokens_salida,
            esquema_salida=esquema,
            timeout_segundos=timeout_segundos,
        )

        try:
            respuesta_sdk = cliente_sdk.models.generate_content(
                model=modelo_efectivo,
                contents=contenidos,
                config=config_gen,
            )
        except Exception as exc:
            raise self._traducir_error(exc, modelo_efectivo) from None

        self.uso.registrar(modelo_efectivo, getattr(respuesta_sdk, "usage_metadata", None))

        # Con `response_json_schema`, el SDK no garantiza una instancia Pydantic en `parsed`,
        # por lo que siempre extraemos el texto JSON crudo y validamos estrictamente con Pydantic.
        _, textos, _, _ = self._extraer_candidato_y_partes(respuesta_sdk)
        texto_json = "\n".join(textos).strip()
        if not texto_json:
            texto_directo = getattr(respuesta_sdk, "text", None)
            if isinstance(texto_directo, str):
                texto_json = texto_directo.strip()

        if not texto_json:
            raise ErrorRespuestaVaciaLLM(
                f"Gemini devolvió una respuesta estructurada vacía para {esquema.__name__}."
            )

        try:
            return esquema.model_validate_json(texto_json)
        except ValidationError as exc:
            es_json_invalido = any(err.get("type") == "json_invalid" for err in exc.errors())
            if es_json_invalido:
                raise ErrorRespuestaEstructuradaLLM(
                    f"La respuesta estructurada no es JSON válido para {esquema.__name__}."
                ) from None
            raise ErrorRespuestaEstructuradaLLM(
                f"La respuesta JSON no cumple el esquema {esquema.__name__}: {exc.error_count()} error(es)."
            ) from None

    # ------------------------------------------------------------------ #
    # Helpers de protocolo expuestos como métodos para polimorfismo con dobles
    # ------------------------------------------------------------------ #
    @staticmethod
    def crear_mensaje_usuario(texto: str) -> types.Content:
        return crear_mensaje_usuario(texto)

    @staticmethod
    def agregar_turno_modelo(historial: list[Any], respuesta: RespuestaModelo) -> list[Any]:
        return agregar_turno_modelo(historial, respuesta)

    @staticmethod
    def construir_turno_resultados_herramientas(
        resultados: Sequence[ResultadoHerramientaParaModelo],
    ) -> types.Content:
        return construir_turno_resultados_herramientas(resultados)

    def listar_modelos(self) -> list[str]:
        """Lista los modelos disponibles para la API Key que admiten `generateContent`."""
        cliente_sdk = self._obtener_cliente_sdk()
        try:
            modelos = cliente_sdk.models.list()
            compatibles: list[str] = []
            for m in modelos:
                acciones = getattr(m, "supported_actions", None) or []
                nombre = str(getattr(m, "name", "") or "")
                if not nombre:
                    continue
                if not acciones or "generateContent" in acciones:
                    compatibles.append(nombre.removeprefix("models/"))
            return sorted(set(compatibles))
        except Exception as exc:
            raise self._traducir_error(exc, "models.list") from None
