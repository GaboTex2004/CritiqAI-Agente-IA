"""Orquestador principal de CritiqAI Agent (Patrón 7: Router + Patrón 1: Tool Use).

Integra ambos patrones en un único flujo de ejecución verificable:
    solicitud -> validación -> Enrutador (Gemini estructurado) -> validación de Ruta
              -> Especialista autorizado -> EjecutorToolUse -> ServicioModelo / SQLite
              -> RespuestaAgente estructurada + TrazaEjecucion unificada

Comparte un único `PresupuestoEjecucion` y una única `TrazaEjecucion` entre el Router
y el especialista, sin reiniciar contadores ni usar reglas de palabras clave.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from agente.config import ConfigAgente
from agente.enrutador import (
    ESPECIALISTAS_AUTORIZADOS,
    Enrutador,
    ErrorPresupuestoAgotado,
    Ruta,
)
from agente.errores import (
    ErrorClienteLLM,
    ErrorRespuestaEstructuradaLLM,
    ErrorRespuestaVaciaLLM,
    sanitizar_mensaje_error,
)
from agente.especialistas import (
    INDICACION_ACLARACION,
    INDICACION_FUERA_DE_ALCANCE,
    Especialista,
    crear_especialistas,
)
from agente.herramientas import RegistroHerramientas, crear_registro_herramientas
from agente.traza import PresupuestoEjecucion, TrazaEjecucion
from api.servicio import ServicioModelo

MAX_CARACTERES_SOLICITUD = 12_000

EstadoAgente = Literal[
    "ok",
    "requiere_aclaracion",
    "fuera_de_alcance",
    "resultado_parcial",
    "sin_datos",
    "error_router",
    "error_llm",
    "error_herramienta",
    "error_validacion",
    "limite_alcanzado",
]


class RespuestaAgente(BaseModel):
    """Contrato estructurado y verificable de salida del agente (reutilizable en FastAPI/React)."""

    id_ejecucion: str
    estado: EstadoAgente
    solicitud: str
    especialista: str
    confianza_router: float | None = None
    motivo_router: str | None = None
    respuesta: str
    clasificaciones: list[dict[str, Any]] = Field(default_factory=list)
    estadisticas: dict[str, Any] | None = None
    borrador_respuesta_cliente: str | None = None
    registros_historial: list[dict[str, Any]] = Field(default_factory=list)
    herramientas_ejecutadas: list[str] = Field(default_factory=list)
    errores: list[str] = Field(default_factory=list)
    traza: dict[str, Any] = Field(default_factory=dict)
    metricas_ejecucion: dict[str, Any] = Field(default_factory=dict)


class OrquestadorCritiqAI:
    """Coordina Enrutador, especialistas, presupuesto compartido y trazabilidad unificada."""

    def __init__(
        self,
        *,
        cliente: Any,
        enrutador: Enrutador,
        especialistas: dict[str, Especialista],
        config: ConfigAgente | None = None,
        herramientas_globales: list[str] | None = None,
    ) -> None:
        self.cliente = cliente
        self.enrutador = enrutador
        self.especialistas = especialistas
        self.config = config or cliente.config
        self._herramientas_globales = list(herramientas_globales or [])

    @classmethod
    def crear(
        cls,
        *,
        cliente: Any,
        servicio: ServicioModelo,
        config: ConfigAgente | None = None,
        ruta_db: Path | None = None,
        obtener_historial_fn: Callable[[int], list[dict[str, Any]]] | None = None,
        registro_base: RegistroHerramientas | None = None,
    ) -> "OrquestadorCritiqAI":
        """Fábrica principal con inyección de dependencias compartidas."""
        cfg = config or cliente.config
        registro = registro_base or crear_registro_herramientas(
            servicio,
            ruta_db=ruta_db,
            obtener_historial_fn=obtener_historial_fn,
        )
        especialistas = crear_especialistas(cliente, registro, cfg)
        catalogo = {nombre: esp.descripcion for nombre, esp in especialistas.items()}
        enrutador = Enrutador(cliente, catalogo, cfg)
        return cls(
            cliente=cliente,
            enrutador=enrutador,
            especialistas=especialistas,
            config=cfg,
            herramientas_globales=registro.nombres(),
        )

    def _validar_solicitud(self, solicitud: Any) -> tuple[str | None, str | None]:
        if not isinstance(solicitud, str):
            return None, "La solicitud debe ser una cadena de texto."
        limpia = solicitud.strip()
        if not limpia:
            return None, "La solicitud está vacía. Escribe qué necesitas analizar o consultar."
        if len(limpia) > MAX_CARACTERES_SOLICITUD:
            return (
                None,
                f"La solicitud tiene {len(limpia)} caracteres; el máximo permitido es "
                f"{MAX_CARACTERES_SOLICITUD}.",
            )
        return limpia, None

    def _metricas(self, traza: TrazaEjecucion) -> dict[str, Any]:
        return {
            "llamadas_router": traza.llamadas_router,
            "llamadas_llm": traza.llamadas_llm,
            "iteraciones": traza.iteraciones,
            "solicitudes_herramienta_recibidas": traza.solicitudes_herramienta_recibidas,
            "llamadas_herramienta_ejecutadas": traza.llamadas_herramienta_ejecutadas,
            "tokens_entrada": traza.tokens_entrada,
            "tokens_salida": traza.tokens_salida,
            "duracion_total_ms": traza.duracion_total_ms,
            "timeout_por_solicitud_s": self.config.timeout_segundos,
            "max_reintentos_http_sdk": self.config.max_reintentos_http,
        }

    @staticmethod
    def _herramientas_ejecutadas_de(traza: TrazaEjecucion) -> list[str]:
        return [
            e.herramienta
            for e in traza.eventos
            if e.tipo in ("herramienta_ejecutada", "herramienta_error") and e.herramienta
        ]

    def atender(
        self,
        solicitud: str,
        *,
        presupuesto: PresupuestoEjecucion | None = None,
    ) -> RespuestaAgente:
        """Ejecuta el flujo completo Router -> Especialista -> Tool Use -> RespuestaAgente."""
        inicio_total = time.perf_counter()
        secretos = (getattr(self.config, "api_key", None),)
        presupuesto_activo = presupuesto or PresupuestoEjecucion.desde_config(self.config)

        traza = TrazaEjecucion(
            modelo_llm=self.config.modelo,
            modelo_router=self.enrutador.modelo,
            herramientas_disponibles=list(self._herramientas_globales),
            _secretos=secretos,
        )
        traza.agregar_evento("inicio", detalle="Inicio de atención en OrquestadorCritiqAI.")

        # 1. Validación determinista de la solicitud de entrada.
        solicitud_limpia, err_val = self._validar_solicitud(solicitud)
        if err_val or solicitud_limpia is None:
            traza.sincronizar_presupuesto(presupuesto_activo)
            traza.finalizar(
                estado_final="error_validacion",
                motivo=err_val or "Solicitud inválida",
                duracion_total_ms=(time.perf_counter() - inicio_total) * 1000,
            )
            return RespuestaAgente(
                id_ejecucion=traza.execution_id,
                estado="error_validacion",
                solicitud=str(solicitud or ""),
                especialista="ninguno",
                respuesta=err_val or "La solicitud no es válida.",
                errores=[err_val or "Solicitud inválida"],
                traza=traza.a_dict(),
                metricas_ejecucion=self._metricas(traza),
            )

        traza.agregar_evento(
            "solicitud_validada",
            estado="ok",
            detalle=f"Solicitud validada ({len(solicitud_limpia)} caracteres).",
        )

        # 2. Fase Patrón 7 — Invocación del Enrutador con presupuesto compartido.
        traza.agregar_evento(
            "inicio_router",
            estado="ok",
            detalle=f"modelo_router={self.enrutador.modelo}, umbral={self.enrutador.umbral}",
        )
        inicio_router = time.perf_counter()
        tokens_in_antes = getattr(getattr(self.cliente, "uso", None), "tokens_entrada", 0)
        tokens_out_antes = getattr(getattr(self.cliente, "uso", None), "tokens_salida", 0)

        try:
            ruta = self.enrutador.clasificar(solicitud_limpia, presupuesto=presupuesto_activo)
        except ErrorPresupuestoAgotado as exc:
            msg = sanitizar_mensaje_error(str(exc), secretos=secretos)
            traza.agregar_evento(
                "limite_alcanzado",
                estado="limite_alcanzado",
                error=msg,
                duracion_ms=(time.perf_counter() - inicio_router) * 1000,
            )
            traza.sincronizar_presupuesto(presupuesto_activo)
            traza.finalizar(
                estado_final="limite_alcanzado",
                motivo="limite_llamadas_llm_router",
                duracion_total_ms=(time.perf_counter() - inicio_total) * 1000,
            )
            return RespuestaAgente(
                id_ejecucion=traza.execution_id,
                estado="limite_alcanzado",
                solicitud=solicitud_limpia,
                especialista="ninguno",
                respuesta=msg,
                errores=[msg],
                traza=traza.a_dict(),
                metricas_ejecucion=self._metricas(traza),
            )
        except (ErrorRespuestaEstructuradaLLM, ErrorRespuestaVaciaLLM) as exc:
            # Si el Router produce una respuesta estructurada inválida, NO se recurre a palabras clave
            # ni a un especialista aleatorio ni se ejecutan herramientas.
            msg = sanitizar_mensaje_error(str(exc), secretos=secretos)
            dur_r = (time.perf_counter() - inicio_router) * 1000
            traza.agregar_evento("error_proveedor", estado="error_router", error=msg, duracion_ms=dur_r)
            traza.sincronizar_presupuesto(presupuesto_activo)
            traza.finalizar(
                estado_final="error_router",
                motivo=f"Error estructurado del Enrutador: {type(exc).__name__}",
                duracion_total_ms=(time.perf_counter() - inicio_total) * 1000,
            )
            return RespuestaAgente(
                id_ejecucion=traza.execution_id,
                estado="error_router",
                solicitud=solicitud_limpia,
                especialista="ninguno",
                respuesta=(
                    "No se pudo determinar de forma segura qué especialista debe atender tu "
                    "solicitud debido a una respuesta inválida del enrutador. Por favor, "
                    "reformula tu petición indicando si deseas analizar una reseña, redactar "
                    "una respuesta o analizar varias reseñas."
                ),
                errores=[msg],
                traza=traza.a_dict(),
                metricas_ejecucion=self._metricas(traza),
            )
        except ErrorClienteLLM as exc:
            msg = sanitizar_mensaje_error(str(exc), secretos=secretos)
            dur_r = (time.perf_counter() - inicio_router) * 1000
            traza.agregar_evento("error_proveedor", estado="error_llm", error=msg, duracion_ms=dur_r)
            traza.sincronizar_presupuesto(presupuesto_activo)
            traza.finalizar(
                estado_final="error_llm",
                motivo=f"Error del proveedor LLM en Enrutador: {type(exc).__name__}",
                duracion_total_ms=(time.perf_counter() - inicio_total) * 1000,
            )
            return RespuestaAgente(
                id_ejecucion=traza.execution_id,
                estado="error_llm",
                solicitud=solicitud_limpia,
                especialista="ninguno",
                respuesta=f"No fue posible procesar tu solicitud en este momento: {msg}",
                errores=[msg],
                traza=traza.a_dict(),
                metricas_ejecucion=self._metricas(traza),
            )

        duracion_router = (time.perf_counter() - inicio_router) * 1000
        tokens_in_despues = getattr(getattr(self.cliente, "uso", None), "tokens_entrada", tokens_in_antes)
        tokens_out_despues = getattr(getattr(self.cliente, "uso", None), "tokens_salida", tokens_out_antes)
        traza.registrar_tokens(
            max(0, tokens_in_despues - tokens_in_antes),
            max(0, tokens_out_despues - tokens_out_antes),
        )
        traza.especialista_sugerido = ruta.especialista
        traza.confianza_router = ruta.confianza
        traza.motivo_router = ruta.motivo
        traza.agregar_evento(
            "resultado_router",
            estado="ok",
            resultado={
                "especialista": ruta.especialista,
                "confianza": ruta.confianza,
                "motivo": ruta.motivo,
                "requiere_aclaracion": ruta.requiere_aclaracion,
                "requiere_clasificacion": ruta.requiere_clasificacion,
                "tipo_operacion": ruta.tipo_operacion,
            },
            duracion_ms=duracion_router,
        )

        # 3. Validación y derivación determinista basada exclusivamente en `Ruta` y umbral.
        nombre_elegido, indicacion_extra, estado_objetivo = self._resolver_destino(ruta)
        if nombre_elegido not in self.especialistas or nombre_elegido not in ESPECIALISTAS_AUTORIZADOS:
            msg = f"Especialista '{nombre_elegido}' no autorizado o no registrado."
            traza.agregar_evento("error_proveedor", estado="error_router", error=msg)
            traza.sincronizar_presupuesto(presupuesto_activo)
            traza.finalizar(
                estado_final="error_router",
                motivo=msg,
                duracion_total_ms=(time.perf_counter() - inicio_total) * 1000,
            )
            return RespuestaAgente(
                id_ejecucion=traza.execution_id,
                estado="error_router",
                solicitud=solicitud_limpia,
                especialista="ninguno",
                confianza_router=ruta.confianza,
                motivo_router=ruta.motivo,
                respuesta="No se pudo derivar la solicitud a un especialista autorizado.",
                errores=[msg],
                traza=traza.a_dict(),
                metricas_ejecucion=self._metricas(traza),
            )

        especialista = self.especialistas[nombre_elegido]
        traza.especialista_ejecutado = especialista.nombre
        traza.herramientas_autorizadas = list(especialista.herramientas_autorizadas)
        traza.agregar_evento(
            "especialista_seleccionado",
            estado="ok",
            detalle=(
                f"elegido={especialista.nombre} (sugerido={ruta.especialista}, "
                f"confianza={ruta.confianza:.2f}, motivo={ruta.motivo})"
            ),
        )

        # 4. Ejecución del especialista (integra Patrón 1: Tool Use con el mismo presupuesto y traza).
        res_esp = especialista.atender(
            solicitud_limpia,
            ruta=ruta,
            presupuesto=presupuesto_activo,
            traza=traza,
            indicacion_extra=indicacion_extra,
        )

        # 5. Consolidación del estado final y salvaguarda de resultados verificados.
        estado_final = self._mapear_estado_final(
            estado_tool_use=res_esp.estado_tool_use,
            estado_objetivo=estado_objetivo,
            especialista=especialista.nombre,
            ruta=ruta,
            tiene_clasificaciones=bool(res_esp.clasificaciones),
        )

        errores: list[str] = []
        if res_esp.error:
            errores.append(sanitizar_mensaje_error(res_esp.error, secretos=secretos))

        respuesta_texto = res_esp.respuesta
        borrador = res_esp.borrador_respuesta_cliente
        if estado_final == "error_herramienta" and borrador is not None:
            borrador = None

        traza.sincronizar_presupuesto(presupuesto_activo)
        motivo_fin = traza.motivo_finalizacion or f"Atención completada por {especialista.nombre}"
        traza.finalizar(
            estado_final=estado_final,
            motivo=motivo_fin,
            duracion_total_ms=(time.perf_counter() - inicio_total) * 1000,
        )

        return RespuestaAgente(
            id_ejecucion=traza.execution_id,
            estado=estado_final,
            solicitud=solicitud_limpia,
            especialista=especialista.nombre,
            confianza_router=ruta.confianza,
            motivo_router=ruta.motivo,
            respuesta=respuesta_texto,
            clasificaciones=res_esp.clasificaciones,
            estadisticas=res_esp.estadisticas_lote,
            borrador_respuesta_cliente=borrador,
            registros_historial=res_esp.registros_historial,
            herramientas_ejecutadas=self._herramientas_ejecutadas_de(traza),
            errores=errores,
            traza=traza.a_dict(),
            metricas_ejecucion=self._metricas(traza),
        )

    def _resolver_destino(self, ruta: Ruta) -> tuple[str, str | None, EstadoAgente]:
        """Aplica la política determinista sobre la `Ruta` devuelta por Gemini (cero keywords)."""
        if ruta.tipo_operacion == "fuera_de_alcance":
            return "general", INDICACION_FUERA_DE_ALCANCE, "fuera_de_alcance"

        if ruta.requiere_aclaracion or ruta.tipo_operacion == "aclaracion":
            return "general", INDICACION_ACLARACION, "requiere_aclaracion"

        if not self.enrutador.es_confiable(ruta):
            return "general", INDICACION_ACLARACION, "requiere_aclaracion"

        return ruta.especialista, None, "ok"

    @staticmethod
    def _mapear_estado_final(
        *,
        estado_tool_use: str,
        estado_objetivo: EstadoAgente,
        especialista: str,
        ruta: Ruta,
        tiene_clasificaciones: bool,
    ) -> EstadoAgente:
        if estado_tool_use == "limite_alcanzado":
            return "limite_alcanzado"
        if estado_tool_use == "error_proveedor":
            return "error_llm"
        if estado_tool_use == "error_herramienta":
            return "error_herramienta"
        if estado_tool_use == "error_validacion":
            return "error_validacion"
        if estado_tool_use == "parcial":
            return "resultado_parcial"
        if estado_tool_use == "sin_datos":
            return "sin_datos"

        # Garantía adicional: no reportar como "ok" una tarea de clasificación sin resultados reales.
        if (
            estado_objetivo == "ok"
            and especialista in ("analisis_individual", "atencion_cliente")
            and ruta.requiere_clasificacion
            and not tiene_clasificaciones
        ):
            return "error_herramienta"

        return estado_objetivo
