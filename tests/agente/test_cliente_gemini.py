"""Pruebas unitarias de `ClienteGemini` y `ClienteGuion` (100 % offline, sin red ni API Key)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Literal

import pytest
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from agente.cliente import (
    ClienteGemini,
    DeclaracionHerramienta,
    ResultadoHerramientaParaModelo,
    agregar_turno_modelo,
    construir_turno_resultados_herramientas,
    crear_mensaje_usuario,
)
from agente.config import ConfigAgente
from agente.errores import (
    ErrorApiKeyInvalida,
    ErrorApiKeyNoConfigurada,
    ErrorConexionLLM,
    ErrorCuotaLLM,
    ErrorModeloNoDisponible,
    ErrorProveedorLLM,
    ErrorRespuestaEstructuradaLLM,
    ErrorRespuestaVaciaLLM,
    ErrorTimeoutLLM,
    sanitizar_mensaje_error,
)
from agente.pruebas_doble import (
    ClienteGuion,
    respuesta_herramienta,
    respuesta_herramientas,
    respuesta_texto,
)


class RutaPrueba(BaseModel):
    especialista: Literal["analisis_individual", "atencion_cliente", "analisis_grupal", "general"]
    confianza: float = Field(ge=0.0, le=1.0)
    motivo: str


class SDKFalso:
    """Imita `genai.Client` registrando llamadas y devolviendo respuestas o lanzando errores."""

    def __init__(self, respuestas=None, modelos_disponibles=None):
        self._respuestas = list(respuestas or [])
        self._modelos = list(modelos_disponibles or [])
        self.llamadas: list[dict] = []
        self.models = SimpleNamespace(
            generate_content=self._generate_content,
            list=self._list,
        )

    def _generate_content(self, *, model, contents, config):
        self.llamadas.append({"model": model, "contents": contents, "config": config})
        if not self._respuestas:
            raise AssertionError("SDKFalso se quedó sin respuestas.")
        item = self._respuestas.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def _list(self):
        return self._modelos


def _uso_sdk(entrada: int = 120, salida: int = 35):
    return SimpleNamespace(
        prompt_token_count=entrada,
        candidates_token_count=salida,
        total_token_count=entrada + salida,
    )


def _respuesta_sdk_texto(texto: str, entrada: int = 100, salida: int = 25, parsed=None):
    contenido = types.Content(role="model", parts=[types.Part.from_text(text=texto)])
    candidato = SimpleNamespace(content=contenido, finish_reason="STOP")
    return SimpleNamespace(
        candidates=[candidato],
        text=texto,
        parsed=parsed,
        usage_metadata=_uso_sdk(entrada, salida),
    )


def _respuesta_sdk_tool(
    nombre: str,
    args: dict,
    call_id: str = "fc_001",
    thought_signature: bytes = b"firma-pensamiento-v1",
):
    parte = types.Part(
        function_call=types.FunctionCall(id=call_id, name=nombre, args=args),
        thought_signature=thought_signature,
    )
    contenido = types.Content(role="model", parts=[parte])
    candidato = SimpleNamespace(content=contenido, finish_reason="STOP")
    return SimpleNamespace(
        candidates=[candidato],
        text=None,
        parsed=None,
        usage_metadata=_uso_sdk(180, 40),
    )


def _crear_api_error(codigo: int, mensaje: str, status: str) -> genai_errors.APIError:
    payload = {"error": {"code": codigo, "message": mensaje, "status": status}}
    if 400 <= codigo < 500:
        return genai_errors.ClientError(codigo, payload, response=None)
    if 500 <= codigo < 600:
        return genai_errors.ServerError(codigo, payload, response=None)
    return genai_errors.APIError(codigo, payload, response=None)


# --------------------------------------------------------------------------- #
# Inicialización sin API Key y configuración HTTP
# --------------------------------------------------------------------------- #
def test_instancia_sin_api_key_no_rompe_y_falla_controladamente_al_invocar():
    cfg = ConfigAgente(api_key=None)
    cliente = ClienteGemini(cfg)
    assert cliente.config.agente_habilitado is False

    with pytest.raises(ErrorApiKeyNoConfigurada):
        cliente.generar_texto("Hola")


def test_http_options_convierte_timeout_a_milisegundos_y_acota_reintentos():
    cfg = ConfigAgente(api_key="clave-falsa", timeout_segundos=12.5, max_reintentos_http=2)
    cliente = ClienteGemini(cfg)
    opts = cliente._http_options()
    assert opts.timeout == 12_500
    assert opts.retry_options.attempts == 2


# --------------------------------------------------------------------------- #
# A. Generación textual
# --------------------------------------------------------------------------- #
def test_generacion_textual_y_conteo_de_uso():
    sdk = SDKFalso([_respuesta_sdk_texto("La reseña expresa insatisfacción.", entrada=90, salida=15)])
    cfg = ConfigAgente(api_key="clave-falsa", modelo="modelo-especialista")
    cliente = ClienteGemini(cfg, sdk_client=sdk)

    texto = cliente.generar_texto("Analiza esto", sistema="Sé conciso.")

    assert texto == "La reseña expresa insatisfacción."
    assert cliente.uso.llamadas == 1
    assert cliente.uso.tokens_entrada == 90
    assert cliente.uso.tokens_salida == 15
    assert cliente.uso.por_modelo == {"modelo-especialista": 1}

    llamada = sdk.llamadas[0]
    assert llamada["model"] == "modelo-especialista"
    assert llamada["config"].system_instruction == "Sé conciso."
    assert llamada["config"].automatic_function_calling.disable is True


def test_respuesta_vacia_lanza_error_controlado():
    vacia = SimpleNamespace(candidates=[], text="", parsed=None, usage_metadata=_uso_sdk(10, 0))
    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa"), sdk_client=SDKFalso([vacia]))

    with pytest.raises(ErrorRespuestaVaciaLLM):
        cliente.completar("Hola")


# --------------------------------------------------------------------------- #
# B. Respuestas estructuradas (para el Router)
# --------------------------------------------------------------------------- #
def test_respuesta_estructurada_valida_desde_json():
    json_valido = (
        '{"especialista": "atencion_cliente", "confianza": 0.94, '
        '"motivo": "Pide redactar una respuesta al cliente"}'
    )
    sdk = SDKFalso([_respuesta_sdk_texto(json_valido)])
    cfg = ConfigAgente(api_key="clave-falsa", modelo_router="modelo-router-test")
    cliente = ClienteGemini(cfg, sdk_client=sdk)

    ruta = cliente.estructurado(RutaPrueba, "Redáctale una respuesta", sistema="Clasifica.")

    assert isinstance(ruta, RutaPrueba)
    assert ruta.especialista == "atencion_cliente"
    assert ruta.confianza == 0.94
    assert sdk.llamadas[0]["model"] == "modelo-router-test"
    assert sdk.llamadas[0]["config"].response_mime_type == "application/json"
    assert sdk.llamadas[0]["config"].response_schema is RutaPrueba
    assert sdk.llamadas[0]["config"].automatic_function_calling.disable is True


def test_respuesta_estructurada_valida_desde_parsed():
    ruta_obj = RutaPrueba(especialista="general", confianza=0.4, motivo="Falta la reseña")
    sdk = SDKFalso([_respuesta_sdk_texto(ruta_obj.model_dump_json(), parsed=ruta_obj)])
    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa"), sdk_client=sdk)

    resultado = cliente.estructurado(RutaPrueba, "Analiza la reseña")
    assert resultado == ruta_obj


@pytest.mark.parametrize(
    "contenido_invalido",
    [
        "esto no es json",
        '{"especialista": "inexistente", "confianza": 0.9, "motivo": "x"}',
        '{"especialista": "general", "confianza": 5.0, "motivo": "fuera de rango"}',
    ],
)
def test_respuesta_estructurada_invalida_lanza_error_controlado(contenido_invalido):
    sdk = SDKFalso([_respuesta_sdk_texto(contenido_invalido)])
    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa"), sdk_client=sdk)

    with pytest.raises(ErrorRespuestaEstructuradaLLM):
        cliente.estructurado(RutaPrueba, "Clasifica")


# --------------------------------------------------------------------------- #
# C, D, E. Function Calling manual, desactivación automática y preservación de historial
# --------------------------------------------------------------------------- #
def test_recepcion_de_tool_call_desactiva_auto_ejecucion_y_preserva_historial():
    declaracion = DeclaracionHerramienta(
        nombre="clasificar_resena",
        descripcion="Clasifica una reseña usando el modelo entrenado.",
        parametros_json_schema={
            "type": "object",
            "properties": {"texto": {"type": "string"}},
            "required": ["texto"],
        },
    )
    sdk = SDKFalso(
        [
            _respuesta_sdk_tool(
                "clasificar_resena",
                {"texto": "Llegó roto y no enciende"},
                call_id="fc_abc123",
                thought_signature=b"sig-critica-modelo",
            ),
            _respuesta_sdk_texto("El clasificador indicó sentimiento negativo (97 %)."),
        ]
    )
    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa"), sdk_client=sdk)

    historial = [crear_mensaje_usuario("Analiza: Llegó roto y no enciende")]
    r1 = cliente.completar(historial, herramientas=[declaracion])

    assert r1.solicita_herramientas is True
    assert r1.razon_parada == "tool_use"
    assert len(r1.llamadas_herramienta) == 1
    llamada = r1.llamadas_herramienta[0]
    assert llamada.nombre == "clasificar_resena"
    assert llamada.argumentos == {"texto": "Llegó roto y no enciende"}
    assert llamada.id_llamada == "fc_abc123"

    # Verificar que automatic_function_calling está deshabilitado explícitamente.
    config_enviada = sdk.llamadas[0]["config"]
    assert config_enviada.automatic_function_calling.disable is True
    assert config_enviada.tools[0].function_declarations[0].name == "clasificar_resena"

    # Preservar el turno original del modelo (incluyendo thought_signature e id).
    agregar_turno_modelo(historial, r1)
    assert historial[1] is r1.contenido_modelo
    assert historial[1].parts[0].thought_signature == b"sig-critica-modelo"

    # Construir turno de resultado de herramienta compatible con el protocolo del SDK.
    turno_resultado = construir_turno_resultados_herramientas(
        [
            ResultadoHerramientaParaModelo(
                nombre=llamada.nombre,
                id_llamada=llamada.id_llamada,
                respuesta={"sentimiento": "negativo", "confianza": 0.97},
            )
        ]
    )
    assert isinstance(turno_resultado, types.Content)
    assert turno_resultado.parts[0].function_response.id == "fc_abc123"
    assert turno_resultado.parts[0].function_response.name == "clasificar_resena"
    assert turno_resultado.parts[0].function_response.response["sentimiento"] == "negativo"

    historial.append(turno_resultado)
    r2 = cliente.completar(historial, herramientas=[declaracion])

    assert r2.solicita_herramientas is False
    assert "negativo" in r2.texto
    assert len(sdk.llamadas[1]["contents"]) == 3


def test_rechaza_funcion_python_callable_directa_en_herramientas():
    ejecutada = False

    def funcion_negocio(texto: str) -> str:
        nonlocal ejecutada
        ejecutada = True
        return texto

    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa"), sdk_client=SDKFalso([]))
    with pytest.raises(TypeError, match="DeclaracionHerramienta"):
        cliente.completar("Hola", herramientas=[funcion_negocio])  # type: ignore[list-item]
    assert ejecutada is False


# --------------------------------------------------------------------------- #
# Manejo de errores y protección de secretos
# --------------------------------------------------------------------------- #
def test_manejo_de_timeout():
    sdk = SDKFalso([TimeoutError("read timed out")])
    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa", timeout_segundos=5), sdk_client=sdk)

    with pytest.raises(ErrorTimeoutLLM, match="Tiempo de espera agotado"):
        cliente.generar_texto("Hola")


def test_manejo_de_error_autenticacion_y_proteccion_de_secretos():
    secreto = "AIzaSySuperSecretoNoFiltrar1234567"
    error_sdk = _crear_api_error(
        400,
        f"API_KEY_INVALID: key={secreto} no es válida (x-goog-api-key: {secreto})",
        "INVALID_ARGUMENT",
    )
    cliente = ClienteGemini(ConfigAgente(api_key=secreto), sdk_client=SDKFalso([error_sdk]))

    with pytest.raises(ErrorApiKeyInvalida) as exc_info:
        cliente.generar_texto("Hola")

    assert secreto not in str(exc_info.value)


def test_manejo_de_error_cuota_rate_limit():
    error_sdk = _crear_api_error(429, "Quota exceeded for requests per minute", "RESOURCE_EXHAUSTED")
    cliente = ClienteGemini(ConfigAgente(api_key="clave-falsa"), sdk_client=SDKFalso([error_sdk]))

    with pytest.raises(ErrorCuotaLLM, match="cuota"):
        cliente.generar_texto("Hola")


def test_manejo_de_modelo_no_disponible():
    error_sdk = _crear_api_error(404, "models/no-existe is not found for API version", "NOT_FOUND")
    cliente = ClienteGemini(
        ConfigAgente(api_key="clave-falsa", modelo="no-existe"), sdk_client=SDKFalso([error_sdk])
    )

    with pytest.raises(ErrorModeloNoDisponible, match="no-existe"):
        cliente.generar_texto("Hola")


def test_manejo_de_error_conexion_y_sanitizacion_en_error_proveedor():
    secreto = "AIzaSySecretLeakTestABCDEF12345"

    cliente_red = ClienteGemini(
        ConfigAgente(api_key=secreto),
        sdk_client=SDKFalso([ConnectionError(f"fallo conectando con ?key={secreto}")]),
    )
    with pytest.raises(ErrorConexionLLM) as exc_red:
        cliente_red.generar_texto("Hola")
    assert secreto not in str(exc_red.value)
    assert "[REDACTADO]" in str(exc_red.value)

    error_500 = _crear_api_error(500, f"Internal error header x-goog-api-key: {secreto}", "INTERNAL")
    cliente_500 = ClienteGemini(ConfigAgente(api_key=secreto), sdk_client=SDKFalso([error_500]))
    with pytest.raises(ErrorProveedorLLM) as exc_500:
        cliente_500.generar_texto("Hola")
    assert secreto not in str(exc_500.value)


def test_sanitizar_mensaje_error_elimina_patrones_sensibles():
    bruto = "GET https://api.test/v1?key=mi_secreto_123 Authorization: Bearer tok999 AIzaSyAbCdEfGhIjKlMnOpQr"
    limpio = sanitizar_mensaje_error(bruto, secretos=("mi_secreto_123",))
    assert "mi_secreto_123" not in limpio
    assert "tok999" not in limpio
    assert "AIzaSyAbCdEfGhIjKlMnOpQr" not in limpio
    assert "[REDACTADO]" in limpio


def test_listar_modelos_filtra_generate_content():
    modelos = [
        SimpleNamespace(name="models/gemini-3.8-flash", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/text-embedding-004", supported_actions=["embedContent"]),
        SimpleNamespace(name="models/gemini-3.1-flash-lite", supported_actions=["generateContent"]),
    ]
    cliente = ClienteGemini(
        ConfigAgente(api_key="clave-falsa"),
        sdk_client=SDKFalso(modelos_disponibles=modelos),
    )
    assert cliente.listar_modelos() == ["gemini-3.1-flash-lite", "gemini-3.8-flash"]


# --------------------------------------------------------------------------- #
# Doble de prueba `ClienteGuion`
# --------------------------------------------------------------------------- #
def test_cliente_guion_soporta_estructurado_herramientas_texto_y_errores():
    guion = ClienteGuion(
        [
            {"especialista": "analisis_individual", "confianza": 0.91, "motivo": "Reseña individual"},
            respuesta_herramienta("clasificar_resena", {"texto": "Excelente"}, "c1"),
            respuesta_texto("Sentimiento positivo."),
            ErrorTimeoutLLM("timeout simulado"),
        ]
    )

    ruta = guion.estructurado(RutaPrueba, "Analiza esta reseña")
    assert ruta.especialista == "analisis_individual"

    r1 = guion.completar("Analiza: Excelente")
    assert r1.solicita_herramientas is True
    assert r1.llamadas_herramienta[0].nombre == "clasificar_resena"

    r2 = guion.generar_texto("Continúa")
    assert r2 == "Sentimiento positivo."

    with pytest.raises(ErrorTimeoutLLM):
        guion.generar_texto("Otra llamada")

    assert guion.uso.llamadas == 4
    assert len(guion.llamadas) == 4


def test_cliente_guion_soporta_multiples_herramientas_en_un_turno():
    guion = ClienteGuion(
        [
            respuesta_herramientas(
                [
                    ("clasificar_resena", {"texto": "Muy bueno"}, "t1"),
                    ("clasificar_resena", {"texto": "Pésimo"}, "t2"),
                ]
            )
        ]
    )
    r = guion.completar("Compara ambas")
    assert [ll.id_llamada for ll in r.llamadas_herramienta] == ["t1", "t2"]
