"""Configuración tipada y validada de CritiqAI Agent mediante variables de entorno.

Orden de prioridad al cargar:
1. Variables de entorno del proceso (o diccionario `entorno` pasado explícitamente).
2. Archivo `.env` local (si existe y `leer_dotenv=True`).
3. Valores por defecto seguros.

Si `GEMINI_API_KEY` no está definida, la carga NO falla ni detiene la aplicación:
solo marca `agente_habilitado = False` para deshabilitar exclusivamente el agente
mientras FastAPI y el clasificador original del primer parcial siguen operando.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from dotenv import dotenv_values

from agente.errores import ErrorApiKeyNoConfigurada, ErrorConfiguracionAgente

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent

# Valores por defecto configurables (validados empíricamente mediante
# `scripts/diagnostico_gemini.py` sobre Gemini API; siempre configurables por entorno).
MODELO_POR_DEFECTO = "gemini-3.1-flash-lite"
MODELO_ROUTER_POR_DEFECTO = "gemini-3.1-flash-lite"

# Límites diferenciados:
# - max_pasos: vueltas del bucle modelo <-> herramientas dentro de un especialista.
# - max_llamadas_herramienta: ejecuciones acumuladas de herramientas por consulta.
# - max_llamadas_llm: solicitudes acumuladas al modelo Gemini por consulta (router + especialista).
MAX_PASOS_POR_DEFECTO = 5
MAX_LLAMADAS_HERRAMIENTA_POR_DEFECTO = 6
MAX_LLAMADAS_LLM_POR_DEFECTO = 6
TIMEOUT_SEGUNDOS_POR_DEFECTO = 60.0
UMBRAL_CONFIANZA_ROUTER_POR_DEFECTO = 0.6
MAX_REINTENTOS_HTTP_POR_DEFECTO = 2

# Cotas de seguridad para evitar configuraciones abusivas o infinitas.
LIMITE_SUPERIOR_PASOS = 20
LIMITE_SUPERIOR_HERRAMIENTAS = 50
LIMITE_SUPERIOR_LLM = 50
LIMITE_INFERIOR_TIMEOUT_S = 1.0
LIMITE_SUPERIOR_TIMEOUT_S = 300.0
LIMITE_SUPERIOR_REINTENTOS_HTTP = 3


@dataclass(frozen=True)
class ConfigAgente:
    """Parámetros validados del cliente Gemini y de ejecución del agente."""

    api_key: str | None = field(default=None, repr=False)
    modelo: str = MODELO_POR_DEFECTO
    modelo_router: str = MODELO_ROUTER_POR_DEFECTO
    max_pasos: int = MAX_PASOS_POR_DEFECTO
    max_llamadas_herramienta: int = MAX_LLAMADAS_HERRAMIENTA_POR_DEFECTO
    max_llamadas_llm: int = MAX_LLAMADAS_LLM_POR_DEFECTO
    timeout_segundos: float = TIMEOUT_SEGUNDOS_POR_DEFECTO
    umbral_confianza_router: float = UMBRAL_CONFIANZA_ROUTER_POR_DEFECTO
    max_reintentos_http: int = MAX_REINTENTOS_HTTP_POR_DEFECTO

    def __post_init__(self) -> None:
        # Normalizar clave vacía a None sin exponer su contenido.
        if self.api_key is not None:
            if not isinstance(self.api_key, str):
                raise ErrorConfiguracionAgente("GEMINI_API_KEY debe ser una cadena de texto.")
            limpia = self.api_key.strip()
            object.__setattr__(self, "api_key", limpia or None)

        _validar_nombre_modelo(self.modelo, "GEMINI_MODEL")
        _validar_nombre_modelo(self.modelo_router, "GEMINI_ROUTER_MODEL")

        _validar_entero_en_rango(
            self.max_pasos, "AGENT_MAX_STEPS", 1, LIMITE_SUPERIOR_PASOS
        )
        _validar_entero_en_rango(
            self.max_llamadas_herramienta,
            "AGENT_MAX_TOOL_CALLS",
            1,
            LIMITE_SUPERIOR_HERRAMIENTAS,
        )
        _validar_entero_en_rango(
            self.max_llamadas_llm, "AGENT_MAX_LLM_CALLS", 1, LIMITE_SUPERIOR_LLM
        )
        _validar_flotante_en_rango(
            self.timeout_segundos,
            "AGENT_TIMEOUT_SECONDS",
            LIMITE_INFERIOR_TIMEOUT_S,
            LIMITE_SUPERIOR_TIMEOUT_S,
        )
        _validar_flotante_en_rango(
            self.umbral_confianza_router,
            "AGENT_ROUTER_CONFIDENCE_THRESHOLD",
            0.0,
            1.0,
        )
        _validar_entero_en_rango(
            self.max_reintentos_http,
            "max_reintentos_http",
            1,
            LIMITE_SUPERIOR_REINTENTOS_HTTP,
        )

    @property
    def agente_habilitado(self) -> bool:
        """Indica si hay una clave configurada para habilitar llamadas a Gemini."""
        return self.api_key is not None

    @property
    def timeout_milisegundos(self) -> int:
        """Tiempo límite convertido a milisegundos, unidad exigida por `google-genai` HttpOptions."""
        return int(round(self.timeout_segundos * 1000))

    def requerir_api_key(self) -> str:
        """Devuelve la clave API o lanza un error controlado si no está configurada."""
        if not self.api_key:
            raise ErrorApiKeyNoConfigurada(
                "GEMINI_API_KEY no está configurada. Define la variable de entorno o crea un "
                "archivo .env a partir de .env.example para habilitar CritiqAI Agent."
            )
        return self.api_key

    def resumen_publico(self) -> dict[str, Any]:
        """Devuelve la configuración segura para diagnósticos y estado (sin clave API)."""
        return {
            "agente_habilitado": self.agente_habilitado,
            "api_key_configurada": self.agente_habilitado,
            "modelo": self.modelo,
            "modelo_router": self.modelo_router,
            "max_pasos": self.max_pasos,
            "max_llamadas_herramienta": self.max_llamadas_herramienta,
            "max_llamadas_llm": self.max_llamadas_llm,
            "timeout_segundos": self.timeout_segundos,
            "umbral_confianza_router": self.umbral_confianza_router,
        }


def _validar_nombre_modelo(valor: Any, nombre_var: str) -> None:
    if not isinstance(valor, str) or not valor.strip() or any(c.isspace() for c in valor.strip()):
        raise ErrorConfiguracionAgente(
            f"{nombre_var} debe ser un identificador de modelo no vacío y sin espacios."
        )


def _validar_entero_en_rango(valor: Any, nombre_var: str, minimo: int, maximo: int) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ErrorConfiguracionAgente(f"{nombre_var} debe ser un número entero.")
    if not minimo <= valor <= maximo:
        raise ErrorConfiguracionAgente(
            f"{nombre_var} debe estar entre {minimo} y {maximo} (se recibió {valor})."
        )


def _validar_flotante_en_rango(
    valor: Any, nombre_var: str, minimo: float, maximo: float
) -> None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErrorConfiguracionAgente(f"{nombre_var} debe ser un valor numérico.")
    if not minimo <= float(valor) <= maximo:
        raise ErrorConfiguracionAgente(
            f"{nombre_var} debe estar entre {minimo} y {maximo} (se recibió {valor})."
        )


def _leer_env(ruta: Path) -> dict[str, str]:
    """Lee pares clave-valor no vacíos desde un archivo .env si existe."""
    if not ruta.is_file():
        return {}
    return {
        clave: valor.strip()
        for clave, valor in dotenv_values(ruta).items()
        if valor is not None and valor.strip() != ""
    }


def _parsear_entero(valores: Mapping[str, str], nombre_var: str, defecto: int) -> int:
    crudo = valores.get(nombre_var)
    if crudo is None or crudo == "":
        return defecto
    try:
        return int(crudo)
    except ValueError as exc:
        raise ErrorConfiguracionAgente(
            f"{nombre_var} debe ser un número entero válido (se recibió '{crudo}')."
        ) from exc


def _parsear_flotante(valores: Mapping[str, str], nombre_var: str, defecto: float) -> float:
    crudo = valores.get(nombre_var)
    if crudo is None or crudo == "":
        return defecto
    try:
        return float(crudo)
    except ValueError as exc:
        raise ErrorConfiguracionAgente(
            f"{nombre_var} debe ser un número decimal válido (se recibió '{crudo}')."
        ) from exc


def cargar_config_agente(
    ruta_env: str | Path | None = None,
    *,
    entorno: Mapping[str, str] | None = None,
    leer_dotenv: bool = True,
) -> ConfigAgente:
    """Carga y valida `ConfigAgente` desde `.env` (opcional) y variables de entorno.

    Nunca exige la existencia de `.env` ni de `GEMINI_API_KEY`; si faltan, devuelve una
    configuración válida con `agente_habilitado=False` para no afectar el proyecto base.
    """
    valores: dict[str, str] = {}
    if leer_dotenv:
        archivo_env = Path(ruta_env) if ruta_env is not None else RAIZ_PROYECTO / ".env"
        valores.update(_leer_env(archivo_env))

    fuente_env = os.environ if entorno is None else entorno
    for clave, valor in fuente_env.items():
        if valor is not None and str(valor).strip() != "":
            valores[clave] = str(valor).strip()

    api_key = valores.get("GEMINI_API_KEY") or None
    modelo = valores.get("GEMINI_MODEL", MODELO_POR_DEFECTO)
    modelo_router = valores.get("GEMINI_ROUTER_MODEL", MODELO_ROUTER_POR_DEFECTO)

    return ConfigAgente(
        api_key=api_key,
        modelo=modelo,
        modelo_router=modelo_router,
        max_pasos=_parsear_entero(valores, "AGENT_MAX_STEPS", MAX_PASOS_POR_DEFECTO),
        max_llamadas_herramienta=_parsear_entero(
            valores, "AGENT_MAX_TOOL_CALLS", MAX_LLAMADAS_HERRAMIENTA_POR_DEFECTO
        ),
        max_llamadas_llm=_parsear_entero(
            valores, "AGENT_MAX_LLM_CALLS", MAX_LLAMADAS_LLM_POR_DEFECTO
        ),
        timeout_segundos=_parsear_flotante(
            valores, "AGENT_TIMEOUT_SECONDS", TIMEOUT_SEGUNDOS_POR_DEFECTO
        ),
        umbral_confianza_router=_parsear_flotante(
            valores,
            "AGENT_ROUTER_CONFIDENCE_THRESHOLD",
            UMBRAL_CONFIANZA_ROUTER_POR_DEFECTO,
        ),
    )
