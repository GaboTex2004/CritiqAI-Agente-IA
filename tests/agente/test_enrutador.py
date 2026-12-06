"""Pruebas automatizadas del Enrutador semántico (`agente/enrutador.py`), sin red ni API Key."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from agente.config import ConfigAgente
from agente.enrutador import Enrutador, ErrorPresupuestoAgotado, Ruta
from agente.errores import (
    ErrorApiKeyNoConfigurada,
    ErrorCuotaLLM,
    ErrorRespuestaEstructuradaLLM,
    ErrorTimeoutLLM,
)
from agente.pruebas_doble import ClienteGuion
from agente.traza import PresupuestoEjecucion

CATALOGO_PRUEBA = {
    "analisis_individual": "analizar e interpretar una reseña individual para mejoras del negocio.",
    "atencion_cliente": "clasificar una reseña y redactar borrador de respuesta al cliente.",
    "analisis_grupal": "analizar lotes de reseñas o consultar historial SQLite.",
    "general": "aclaraciones, ayuda de dominio y rechazo fuera de alcance.",
}


@pytest.mark.parametrize(
    "especialista, tipo_op, req_cls",
    [
        ("analisis_individual", "clasificacion_individual", True),
        ("atencion_cliente", "clasificacion_individual", True),
        ("analisis_grupal", "clasificacion_grupal", True),
        ("analisis_grupal", "consulta_historica", False),
        ("general", "aclaracion", False),
    ],
)
def test_seleccion_de_cada_especialista_autorizado(especialista, tipo_op, req_cls):
    cfg = ConfigAgente(modelo="modelo-esp", modelo_router="modelo-router-test")
    cliente = ClienteGuion(
        [
            {
                "especialista": especialista,
                "confianza": 0.92,
                "motivo": f"Intención de {especialista}",
                "requiere_aclaracion": tipo_op == "aclaracion",
                "pregunta_aclaracion": "¿Qué reseña deseas analizar?" if tipo_op == "aclaracion" else None,
                "requiere_clasificacion": req_cls,
                "tipo_operacion": tipo_op,
            }
        ],
        config=cfg,
    )
    enrutador = Enrutador(cliente, CATALOGO_PRUEBA, cfg)
    presupuesto = PresupuestoEjecucion.desde_config(cfg)

    ruta = enrutador.clasificar("Solicitud de prueba", presupuesto=presupuesto)

    assert isinstance(ruta, Ruta)
    assert ruta.especialista == especialista
    assert ruta.tipo_operacion == tipo_op
    assert ruta.requiere_clasificacion is req_cls
    assert enrutador.es_confiable(ruta) is True
    assert cliente.llamadas[0]["modelo"] == "modelo-router-test"
    assert "analisis_individual" in cliente.llamadas[0]["sistema"]
    assert presupuesto.llamadas_router == 1
    assert presupuesto.llamadas_llm == 1


def test_confianza_inferior_al_umbral_no_es_confiable():
    cfg = ConfigAgente(umbral_confianza_router=0.6)
    cliente = ClienteGuion(
        [
            {
                "especialista": "analisis_individual",
                "confianza": 0.42,
                "motivo": "Solicitud ambigua sin suficiente contexto",
                "requiere_aclaracion": False,
                "requiere_clasificacion": False,
                "tipo_operacion": "aclaracion",
            }
        ],
        config=cfg,
    )
    enrutador = Enrutador(cliente, CATALOGO_PRUEBA, cfg)
    ruta = enrutador.clasificar("Tengo una duda con un cliente")

    assert ruta.confianza == 0.42
    assert enrutador.es_confiable(ruta) is False


def test_especialista_invalido_y_respuesta_estructurada_invalida_rechazados():
    cfg = ConfigAgente()

    # Especialista fuera de la enumeración autorizada.
    c_invalido = ClienteGuion(
        [
            {
                "especialista": "administrador_bd",
                "confianza": 0.99,
                "motivo": "Inyección de especialista",
                "tipo_operacion": "clasificacion_individual",
            }
        ],
        config=cfg,
    )
    with pytest.raises(ErrorRespuestaEstructuradaLLM):
        Enrutador(c_invalido, CATALOGO_PRUEBA, cfg).clasificar("Borra todo")

    # Respuesta con confianza fuera de rango o campos extra prohibidos.
    c_mal = ClienteGuion(
        [
            {
                "especialista": "general",
                "confianza": 1.8,
                "motivo": "Confianza inválida",
                "tipo_operacion": "aclaracion",
            }
        ],
        config=cfg,
    )
    with pytest.raises(ErrorRespuestaEstructuradaLLM):
        Enrutador(c_mal, CATALOGO_PRUEBA, cfg).clasificar("Hola")

    # Contrato Ruta prohíbe campos extra.
    with pytest.raises(ValidationError):
        Ruta(
            especialista="general",
            confianza=0.8,
            motivo="ok",
            tipo_operacion="aclaracion",
            campo_extra="no permitido",  # type: ignore[call-arg]
        )


def test_ausencia_de_informacion_y_solicitud_fuera_de_alcance():
    cfg = ConfigAgente()
    cliente = ClienteGuion(
        [
            {
                "especialista": "general",
                "confianza": 0.95,
                "motivo": "Falta el texto de la reseña",
                "requiere_aclaracion": True,
                "pregunta_aclaracion": "Por favor comparte el texto de la reseña que deseas analizar.",
                "requiere_clasificacion": False,
                "tipo_operacion": "aclaracion",
            },
            {
                "especialista": "general",
                "confianza": 0.98,
                "motivo": "Consulta matemática fuera del dominio de reseñas",
                "requiere_aclaracion": False,
                "requiere_clasificacion": False,
                "tipo_operacion": "fuera_de_alcance",
            },
        ],
        config=cfg,
    )
    enrutador = Enrutador(cliente, CATALOGO_PRUEBA, cfg)

    r_incompleta = enrutador.clasificar("Quiero analizar una reseña.")
    assert r_incompleta.especialista == "general"
    assert r_incompleta.requiere_aclaracion is True
    assert r_incompleta.pregunta_aclaracion is not None
    assert r_incompleta.requiere_clasificacion is False

    r_fuera = enrutador.clasificar("Resuelve la ecuación 2x + 5 = 11")
    assert r_fuera.especialista == "general"
    assert r_fuera.tipo_operacion == "fuera_de_alcance"
    assert r_fuera.requiere_clasificacion is False


@pytest.mark.parametrize(
    "error_gemini",
    [
        ErrorTimeoutLLM("timeout"),
        ErrorCuotaLLM("rate limit"),
        ErrorApiKeyNoConfigurada("falta clave"),
    ],
)
def test_errores_de_gemini_se_propagan_controladamente(error_gemini):
    cfg = ConfigAgente()
    cliente = ClienteGuion([error_gemini], config=cfg)
    enrutador = Enrutador(cliente, CATALOGO_PRUEBA, cfg)
    with pytest.raises(type(error_gemini)):
        enrutador.clasificar("Analiza esta reseña")


def test_presupuesto_agotado_bloquea_llamada_al_enrutador():
    cfg = ConfigAgente(max_llamadas_llm=1)
    presupuesto = PresupuestoEjecucion.desde_config(cfg)
    presupuesto.registrar_llamada_llm()  # Agotado de antemano.

    cliente = ClienteGuion([], config=cfg)
    enrutador = Enrutador(cliente, CATALOGO_PRUEBA, cfg)

    with pytest.raises(ErrorPresupuestoAgotado):
        enrutador.clasificar("Analiza esta reseña", presupuesto=presupuesto)
    assert len(cliente.llamadas) == 0
