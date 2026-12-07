"""Pruebas unitarias de `ClienteGemini` y `ClienteGuion` (100 % offline, sin red ni API Key)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Literal

import httpx
import pytest
from google import genai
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
from agente.enrutador import Enrutador, Ruta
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
from agente.herramientas import (
    ArgsClasificarLoteResenas,
    ArgsClasificarResena,
    ArgsConsultarHistorial,
    _limpiar_json_schema_gemini,
)
from agente.pruebas_doble import (
    ClienteGuion,
    respuesta_herramienta,
    respuesta_herramientas,
    respuesta_texto,
)
from agente.traza import PresupuestoEjecucion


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
    assert sdk.llamadas[0]["config"].response_json_schema == RutaPrueba.model_json_schema()
    assert sdk.llamadas[0]["config"].response_schema is None
    assert sdk.llamadas[0]["config"].automatic_function_calling.disable is True


def test_respuesta_estructurada_no_depende_de_parsed_y_valida_json_estricto():
    ruta_obj = RutaPrueba(especialista="general", confianza=0.4, motivo="Falta la reseña")
    # Incluso cuando `parsed` viene como None o dict crudo (comportamiento real con response_json_schema),
    # ClienteGemini debe validar estrictamente el texto JSON con model_validate_json().
    sdk = SDKFalso([_respuesta_sdk_texto(ruta_obj.model_dump_json(), parsed=None)])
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


# --------------------------------------------------------------------------- #
# Regresión crítica: contrato `Ruta` real + payload HTTP real del SDK `google-genai`
# (reproduce y previene googleapis/python-genai#1815: `additional_properties`)
# --------------------------------------------------------------------------- #
def _cliente_sdk_con_transporte(respuestas_http: list[dict], capturas: list[dict]) -> ClienteGemini:
    cola = list(respuestas_http)

    def _handler(request: httpx.Request) -> httpx.Response:
        cuerpo = json.loads(request.content.decode("utf-8"))
        capturas.append({"url": str(request.url), "body": cuerpo})
        if not cola:
            raise AssertionError("Transporte HTTP simulado sin respuestas pendientes.")
        siguiente = cola.pop(0)
        return httpx.Response(siguiente.get("status", 200), json=siguiente["json"])

    http_client = httpx.Client(transport=httpx.MockTransport(_handler))
    sdk_real = genai.Client(
        api_key="clave-falsa-no-red",
        http_options=types.HttpOptions(httpx_client=http_client),
    )
    cfg = ConfigAgente(
        api_key="clave-falsa-no-red",
        modelo="gemini-3.1-flash-lite",
        modelo_router="gemini-3.1-flash-lite",
    )
    return ClienteGemini(cfg, sdk_client=sdk_real)


def test_regresion_sdk_real_ruta_usa_response_json_schema_sin_additional_properties():
    capturas: list[dict] = []
    json_ruta_valida = json.dumps(
        {
            "especialista": "analisis_individual",
            "confianza": 0.95,
            "motivo": "El usuario solicita analizar una reseña individual.",
            "requiere_aclaracion": False,
            "pregunta_aclaracion": None,
            "requiere_clasificacion": True,
            "tipo_operacion": "clasificacion_individual",
        },
        ensure_ascii=False,
    )
    cliente = _cliente_sdk_con_transporte(
        [
            {
                "status": 200,
                "json": {
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [{"text": json_ruta_valida}]},
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 680,
                        "candidatesTokenCount": 85,
                        "totalTokenCount": 765,
                    },
                },
            }
        ],
        capturas,
    )

    enrutador = Enrutador(
        cliente,
        {
            "analisis_individual": "analiza una reseña individual",
            "atencion_cliente": "redacta respuesta al cliente",
            "analisis_grupal": "analiza lotes o historial",
            "general": "aclaración o fuera de alcance",
        },
        cliente.config,
    )
    presupuesto = PresupuestoEjecucion.desde_config(cliente.config)

    ruta = enrutador.clasificar(
        "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes.",
        presupuesto=presupuesto,
    )

    # 1. Validación del contrato Ruta real y métricas
    assert isinstance(ruta, Ruta)
    assert ruta.especialista == "analisis_individual"
    assert ruta.confianza == 0.95
    assert ruta.requiere_clasificacion is True
    assert ruta.tipo_operacion == "clasificacion_individual"
    assert presupuesto.llamadas_router == 1
    assert presupuesto.llamadas_llm == 1
    assert cliente.uso.llamadas == 1
    assert cliente.uso.tokens_entrada == 680
    assert cliente.uso.tokens_salida == 85

    # 2. Inspección del payload HTTP real serializado por `google-genai`
    assert len(capturas) == 1
    body = capturas[0]["body"]
    gen_cfg = body["generationConfig"]
    assert gen_cfg["responseMimeType"] == "application/json"
    assert "responseJsonSchema" in gen_cfg
    assert "responseSchema" not in gen_cfg
    assert Ruta.model_config.get("extra") == "forbid"
    assert gen_cfg["responseJsonSchema"] == Ruta.model_json_schema()
    assert gen_cfg["responseJsonSchema"].get("additionalProperties") is False

    # Garantía crítica: jamás debe serializarse el campo incompatible `additional_properties`
    payload_serializado = json.dumps(body)
    assert '"additional_properties"' not in payload_serializado


@pytest.mark.parametrize(
    "json_invalido, descripcion",
    [
        (
            '{"especialista": "especialista_inventado", "confianza": 0.9, "motivo": "x", "tipo_operacion": "clasificacion_individual"}',
            "especialista inexistente",
        ),
        (
            '{"especialista": "analisis_individual", "confianza": 0.9, "motivo": "x", "tipo_operacion": "clasificacion_individual", "campo_extra": true}',
            "campo adicional prohibido (extra=forbid)",
        ),
        (
            '{"especialista": "analisis_individual", "confianza": 1.25, "motivo": "x", "tipo_operacion": "clasificacion_individual"}',
            "confianza > 1.0",
        ),
        (
            '{"especialista": "analisis_individual", "confianza": -0.1, "motivo": "x", "tipo_operacion": "clasificacion_individual"}',
            "confianza < 0.0",
        ),
        (
            '{"especialista": "analisis_individual", "confianza": 0.9}',
            "campos obligatorios faltantes",
        ),
        (
            "{no es json valido",
            "JSON malformado",
        ),
    ],
)
def test_regresion_ruta_real_rechaza_respuestas_invalidas_desde_transporte_sdk(
    json_invalido, descripcion
):
    capturas: list[dict] = []
    cliente = _cliente_sdk_con_transporte(
        [
            {
                "status": 200,
                "json": {
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [{"text": json_invalido}]},
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20},
                },
            }
        ],
        capturas,
    )

    with pytest.raises(ErrorRespuestaEstructuradaLLM):
        cliente.estructurado(Ruta, "Solicitud de prueba", sistema="Router")

    assert len(capturas) == 1
    assert "responseSchema" not in capturas[0]["body"]["generationConfig"]


def test_regresion_ruta_real_maneja_respuesta_vacia_desde_transporte_sdk():
    capturas: list[dict] = []
    cliente = _cliente_sdk_con_transporte(
        [
            {
                "status": 200,
                "json": {
                    "candidates": [{"content": {"role": "model", "parts": [{"text": "   "}]}}],
                    "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 0},
                },
            }
        ],
        capturas,
    )

    with pytest.raises(ErrorRespuestaVaciaLLM):
        cliente.estructurado(Ruta, "Solicitud de prueba", sistema="Router")


def test_regresion_sdk_real_herramientas_usan_parameters_json_schema_sin_mezclar_formatos():
    capturas: list[dict] = []
    cliente = _cliente_sdk_con_transporte(
        [
            {
                "status": 200,
                "json": {
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    {
                                        "functionCall": {
                                            "id": "call_1",
                                            "name": "clasificar_resena",
                                            "args": {"texto": "El producto llegó roto."},
                                        }
                                    }
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 250, "candidatesTokenCount": 30},
                },
            }
        ],
        capturas,
    )

    declaraciones = [
        DeclaracionHerramienta(
            nombre="clasificar_resena",
            descripcion="Clasifica una reseña.",
            parametros_json_schema=_limpiar_json_schema_gemini(ArgsClasificarResena),
        ),
        DeclaracionHerramienta(
            nombre="clasificar_lote_resenas",
            descripcion="Clasifica varias reseñas.",
            parametros_json_schema=_limpiar_json_schema_gemini(ArgsClasificarLoteResenas),
        ),
        DeclaracionHerramienta(
            nombre="consultar_historial_resenas",
            descripcion="Consulta el historial en SQLite.",
            parametros_json_schema=_limpiar_json_schema_gemini(ArgsConsultarHistorial),
        ),
    ]

    resp = cliente.completar("Analiza: El producto llegó roto.", herramientas=declaraciones)
    assert resp.solicita_herramientas is True
    assert resp.llamadas_herramienta[0].nombre == "clasificar_resena"

    assert len(capturas) == 1
    body = capturas[0]["body"]
    fn_decls = body["tools"][0]["functionDeclarations"]
    assert len(fn_decls) == 3

    for fd in fn_decls:
        # Solo `parameters_json_schema` (o `parametersJsonSchema`), nunca `parameters` simultáneo
        tiene_json_schema = "parameters_json_schema" in fd or "parametersJsonSchema" in fd
        assert tiene_json_schema is True
        assert "parameters" not in fd

    payload_tools = json.dumps(body["tools"])
    assert '"additional_properties"' not in payload_tools
    assert '"additionalProperties"' not in payload_tools


def test_regresion_sdk_real_error_http_400_y_503_sanitizados():
    secreto = "AIzaSySecretoHttpMockNoFiltrar12345"
    capturas: list[dict] = []
    respuestas = [
        {
            "status": 400,
            "json": {
                "error": {
                    "code": 400,
                    "message": (
                        f'Invalid JSON payload received. Unknown name "additional_properties" '
                        f"at generation_config.response_schema (key={secreto})"
                    ),
                    "status": "INVALID_ARGUMENT",
                }
            },
        },
        {
            "status": 503,
            "json": {
                "error": {
                    "code": 503,
                    "message": "This model is currently experiencing high demand.",
                    "status": "UNAVAILABLE",
                }
            },
        },
    ]

    cola = list(respuestas)

    def _handler(request: httpx.Request) -> httpx.Response:
        capturas.append({"url": str(request.url), "body": json.loads(request.content.decode("utf-8"))})
        siguiente = cola.pop(0)
        return httpx.Response(siguiente["status"], json=siguiente["json"])

    http_client = httpx.Client(transport=httpx.MockTransport(_handler))
    sdk_real = genai.Client(
        api_key=secreto,
        http_options=types.HttpOptions(
            httpx_client=http_client,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    cfg = ConfigAgente(
        api_key=secreto,
        modelo="gemini-3.1-flash-lite",
        modelo_router="gemini-3.1-flash-lite",
        max_reintentos_http=1,
    )
    cliente = ClienteGemini(cfg, sdk_client=sdk_real)

    with pytest.raises(ErrorProveedorLLM) as exc_400:
        cliente.estructurado(Ruta, "Analiza esta reseña", sistema="Router")
    assert "400" in str(exc_400.value)
    assert secreto not in str(exc_400.value)
    assert "[REDACTADO]" in str(exc_400.value)

    with pytest.raises(ErrorProveedorLLM) as exc_503:
        cliente.estructurado(Ruta, "Analiza esta reseña", sistema="Router")
    assert "503" in str(exc_503.value)
    assert "high demand" in str(exc_503.value).lower()
    assert len(capturas) == 2


def test_regresion_sdk_real_function_calling_preserva_id_en_dos_turnos():
    capturas: list[dict] = []
    cliente = _cliente_sdk_con_transporte(
        [
            {
                "status": 200,
                "json": {
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    {
                                        "functionCall": {
                                            "id": "call_fc_id_98765",
                                            "name": "clasificar_resena",
                                            "args": {"texto": "El producto llegó roto."},
                                        }
                                    }
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 25},
                },
            },
            {
                "status": 200,
                "json": {
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [{"text": "El clasificador indicó sentimiento negativo."}],
                            },
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 320, "candidatesTokenCount": 18},
                },
            },
        ],
        capturas,
    )

    declaracion = DeclaracionHerramienta(
        nombre="clasificar_resena",
        descripcion="Clasifica una reseña.",
        parametros_json_schema=_limpiar_json_schema_gemini(ArgsClasificarResena),
    )
    historial = [crear_mensaje_usuario("Analiza: El producto llegó roto.")]

    r1 = cliente.completar(historial, herramientas=[declaracion])
    assert r1.solicita_herramientas is True
    assert r1.llamadas_herramienta[0].id_llamada == "call_fc_id_98765"

    agregar_turno_modelo(historial, r1)
    historial.append(
        construir_turno_resultados_herramientas(
            [
                ResultadoHerramientaParaModelo(
                    nombre="clasificar_resena",
                    id_llamada=r1.llamadas_herramienta[0].id_llamada,
                    respuesta={"sentimiento": "negativo", "confianza": 0.979},
                )
            ]
        )
    )

    r2 = cliente.completar(historial, herramientas=[declaracion])
    assert r2.solicita_herramientas is False
    assert "negativo" in r2.texto

    # Verificar el payload HTTP real enviado en el turno 2
    assert len(capturas) == 2
    contenidos_t2 = capturas[1]["body"]["contents"]
    assert len(contenidos_t2) == 3
    assert contenidos_t2[1]["parts"][0]["functionCall"]["id"] == "call_fc_id_98765"
    assert contenidos_t2[2]["parts"][0]["functionResponse"]["id"] == "call_fc_id_98765"
    assert contenidos_t2[2]["parts"][0]["functionResponse"]["name"] == "clasificar_resena"
