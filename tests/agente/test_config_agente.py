"""Pruebas unitarias de configuración tipada y validada (`agente/config.py`)."""

from __future__ import annotations

import pytest

from agente.config import (
    MAX_LLAMADAS_HERRAMIENTA_POR_DEFECTO,
    MAX_LLAMADAS_LLM_POR_DEFECTO,
    MAX_PASOS_POR_DEFECTO,
    MODELO_POR_DEFECTO,
    MODELO_ROUTER_POR_DEFECTO,
    TIMEOUT_SEGUNDOS_POR_DEFECTO,
    UMBRAL_CONFIANZA_ROUTER_POR_DEFECTO,
    ConfigAgente,
    cargar_config_agente,
)
from agente.errores import ErrorApiKeyNoConfigurada, ErrorConfiguracionAgente


def test_carga_valores_por_defecto_sin_env_ni_api_key(tmp_path):
    cfg = cargar_config_agente(ruta_env=tmp_path / "inexistente.env", entorno={})

    assert cfg.api_key is None
    assert cfg.agente_habilitado is False
    assert cfg.modelo == MODELO_POR_DEFECTO == "gemini-3.1-flash-lite"
    assert cfg.modelo_router == MODELO_ROUTER_POR_DEFECTO == "gemini-3.1-flash-lite"
    assert cfg.max_pasos == MAX_PASOS_POR_DEFECTO
    assert cfg.max_llamadas_herramienta == MAX_LLAMADAS_HERRAMIENTA_POR_DEFECTO
    assert cfg.max_llamadas_llm == MAX_LLAMADAS_LLM_POR_DEFECTO
    assert cfg.timeout_segundos == TIMEOUT_SEGUNDOS_POR_DEFECTO == 60.0
    assert cfg.timeout_milisegundos == 60_000
    assert cfg.umbral_confianza_router == UMBRAL_CONFIANZA_ROUTER_POR_DEFECTO


def test_ausencia_de_api_key_no_falla_al_cargar_pero_bloquea_requerir():
    cfg = cargar_config_agente(entorno={"GEMINI_API_KEY": "   "}, leer_dotenv=False)
    assert cfg.api_key is None
    assert cfg.agente_habilitado is False
    with pytest.raises(ErrorApiKeyNoConfigurada, match="GEMINI_API_KEY"):
        cfg.requerir_api_key()


def test_carga_desde_dotenv_y_prioridad_de_variables_de_entorno(tmp_path):
    archivo_env = tmp_path / ".env"
    archivo_env.write_text(
        "\n".join(
            [
                "GEMINI_API_KEY=clave-desde-dotenv-falsa",
                "GEMINI_MODEL=modelo-dotenv",
                "GEMINI_ROUTER_MODEL=router-dotenv",
                "AGENT_MAX_STEPS=4",
                "AGENT_MAX_TOOL_CALLS=7",
                "AGENT_MAX_LLM_CALLS=9",
                "AGENT_TIMEOUT_SECONDS=45",
                "AGENT_ROUTER_CONFIDENCE_THRESHOLD=0.75",
            ]
        ),
        encoding="utf-8",
    )

    cfg = cargar_config_agente(
        ruta_env=archivo_env,
        entorno={
            "GEMINI_MODEL": "modelo-desde-entorno",
            "AGENT_MAX_STEPS": "3",
        },
    )

    assert cfg.agente_habilitado is True
    assert cfg.requerir_api_key() == "clave-desde-dotenv-falsa"
    assert cfg.modelo == "modelo-desde-entorno"
    assert cfg.modelo_router == "router-dotenv"
    # Los tres límites se diferencian y conservan sus valores independientes.
    assert cfg.max_pasos == 3
    assert cfg.max_llamadas_herramienta == 7
    assert cfg.max_llamadas_llm == 9
    assert cfg.timeout_segundos == 45.0
    assert cfg.timeout_milisegundos == 45_000
    assert cfg.umbral_confianza_router == 0.75


def test_config_nunca_expone_api_key_en_repr_ni_resumen_publico():
    secreto = "AIzaSyFakeSecretValueParaPrueba99999"
    cfg = cargar_config_agente(entorno={"GEMINI_API_KEY": secreto}, leer_dotenv=False)

    assert secreto not in repr(cfg)
    assert secreto not in str(cfg)
    resumen = cfg.resumen_publico()
    assert resumen["api_key_configurada"] is True
    assert "api_key" not in resumen
    assert secreto not in str(resumen)


@pytest.mark.parametrize(
    "variable, valor",
    [
        ("AGENT_MAX_STEPS", "cinco"),
        ("AGENT_MAX_STEPS", "3.5"),
        ("AGENT_MAX_TOOL_CALLS", "muchas"),
        ("AGENT_MAX_LLM_CALLS", "NaN"),
        ("AGENT_TIMEOUT_SECONDS", "rapido"),
        ("AGENT_ROUTER_CONFIDENCE_THRESHOLD", "alto"),
    ],
)
def test_rechaza_variables_numericas_no_validas(variable, valor):
    with pytest.raises(ErrorConfiguracionAgente, match=variable):
        cargar_config_agente(entorno={variable: valor}, leer_dotenv=False)


@pytest.mark.parametrize(
    "variable, valor",
    [
        ("AGENT_MAX_STEPS", "0"),
        ("AGENT_MAX_STEPS", "-1"),
        ("AGENT_MAX_STEPS", "99"),
        ("AGENT_MAX_TOOL_CALLS", "0"),
        ("AGENT_MAX_TOOL_CALLS", "500"),
        ("AGENT_MAX_LLM_CALLS", "0"),
        ("AGENT_MAX_LLM_CALLS", "200"),
        ("AGENT_TIMEOUT_SECONDS", "0"),
        ("AGENT_TIMEOUT_SECONDS", "-5"),
        ("AGENT_TIMEOUT_SECONDS", "600"),
        ("AGENT_ROUTER_CONFIDENCE_THRESHOLD", "-0.1"),
        ("AGENT_ROUTER_CONFIDENCE_THRESHOLD", "1.2"),
    ],
)
def test_rechaza_limites_fuera_de_rango(variable, valor):
    with pytest.raises(ErrorConfiguracionAgente, match=variable):
        cargar_config_agente(entorno={variable: valor}, leer_dotenv=False)


def test_rechaza_modelos_invalidos_y_booleanos_en_constructor():
    with pytest.raises(ErrorConfiguracionAgente, match="GEMINI_MODEL"):
        ConfigAgente(modelo="   ")
    with pytest.raises(ErrorConfiguracionAgente, match="GEMINI_ROUTER_MODEL"):
        ConfigAgente(modelo_router="modelo con espacios")
    with pytest.raises(ErrorConfiguracionAgente, match="AGENT_MAX_STEPS"):
        ConfigAgente(max_pasos=True)  # type: ignore[arg-type]
    with pytest.raises(ErrorConfiguracionAgente, match="max_reintentos_http"):
        ConfigAgente(max_reintentos_http=10)
