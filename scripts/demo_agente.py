"""Demostración real por terminal de CritiqAI Agent (Patrón 7: Router + Patrón 1: Tool Use).

Ejecuta el flujo completo en un único recorrido:
    Solicitud -> OrquestadorCritiqAI -> Enrutador (Gemini estructurado)
              -> Especialista autorizado -> EjecutorToolUse -> ServicioModelo / SQLite
              -> RespuestaAgente + TrazaEjecucion unificada

Uso (PowerShell, dentro del contenedor Docker):
    docker compose exec app python scripts/demo_agente.py --caso 1
    docker compose exec app python scripts/demo_agente.py "Analiza esta reseña: Llegó roto."
    docker compose exec app python scripts/demo_agente.py --caso 7 --json-traza

Este script solo se ejecuta mediante acción explícita del usuario.
El Caso 7 (o `--simular-fallo-modelo`) inyecta una instancia sin artefactos de `ServicioModelo`
exclusivamente para diagnóstico controlado, SIN eliminar, renombrar ni alterar
`artifacts/modelo_sentimientos.joblib`.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from agente import (  # noqa: E402
    ClienteGemini,
    ErrorAgente,
    OrquestadorCritiqAI,
    cargar_config_agente,
)
from api.servicio import ServicioModelo  # noqa: E402
from db.database import inicializar_bd  # noqa: E402
from src.models.config import load_config  # noqa: E402

CASOS_DEMO: dict[str, tuple[str, str]] = {
    "1": (
        "Análisis individual",
        "Analiza esta reseña y dime qué debería mejorar: El producto llegó roto y nadie respondió mis mensajes.",
    ),
    "2": (
        "Atención al cliente",
        "Un cliente escribió: El pedido llegó tarde y estoy decepcionado. Redacta una respuesta profesional para él.",
    ),
    "3": (
        "Análisis grupal",
        "Analiza estas tres reseñas: Excelente producto; El pedido llegó roto; Muy buena atención.",
    ),
    "4": (
        "Consulta histórica",
        "Consulta las últimas cinco reseñas analizadas.",
    ),
    "5": (
        "Solicitud incompleta",
        "Quiero analizar una reseña.",
    ),
    "6": (
        "Fuera de alcance",
        "Resuelve una ecuación matemática.",
    ),
    "7": (
        "Fallo controlado del clasificador (FALLO INDUCIDO DE PRUEBA)",
        "Analiza esta reseña: El cargador dejó de funcionar a los tres días, pésima compra.",
    ),
}


def leer_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Demostración real de CritiqAI Agent (Patrón 7 Router + Patrón 1 Tool Use)."
    )
    parser.add_argument("solicitud", nargs="?", help="Solicitud libre en lenguaje natural.")
    parser.add_argument(
        "--caso",
        choices=sorted(CASOS_DEMO.keys()),
        help="Ejecuta uno de los casos de demostración predefinidos (1 a 7).",
    )
    parser.add_argument(
        "--simular-fallo-modelo",
        action="store_true",
        help=(
            "FALLO INDUCIDO DE PRUEBA: inyecta un ServicioModelo sin artefactos cargados "
            "(no modifica artifacts/modelo_sentimientos.joblib)."
        ),
    )
    parser.add_argument(
        "--modelo",
        default=None,
        help="Sobrescribe GEMINI_MODEL y GEMINI_ROUTER_MODEL para esta ejecución.",
    )
    parser.add_argument(
        "--json-traza",
        action="store_true",
        help="Imprime la traza completa en formato JSON al finalizar.",
    )
    return parser.parse_args()


def _construir_servicio(simular_fallo: bool) -> ServicioModelo:
    if simular_fallo:
        real = load_config()
        carpeta_vacia = Path(tempfile.mkdtemp(prefix="critiqai_fallo_inducido_"))
        cfg_vacia = dataclasses.replace(
            real, artifacts=dataclasses.replace(real.artifacts, directory=carpeta_vacia)
        )
        srv = ServicioModelo(config=cfg_vacia)
        srv.cargar()
        return srv
    srv = ServicioModelo()
    srv.cargar()
    return srv


def main() -> int:
    args = leer_argumentos()
    simular_fallo = args.simular_fallo_modelo or args.caso == "7"

    etiqueta_caso = "Solicitud libre"
    if args.solicitud:
        solicitud = args.solicitud
    elif args.caso:
        etiqueta_caso, solicitud = CASOS_DEMO[args.caso]
    else:
        print(
            "Uso: python scripts/demo_agente.py \"<solicitud>\"  o  "
            "python scripts/demo_agente.py --caso 1|2|3|4|5|6|7 [--json-traza]"
        )
        return 2

    try:
        config = cargar_config_agente()
    except ErrorAgente as exc:
        print(f"[ERROR DE CONFIGURACIÓN] {exc}")
        return 1

    if args.modelo:
        config = dataclasses.replace(config, modelo=args.modelo, modelo_router=args.modelo)

    if not config.agente_habilitado:
        print(
            "[ERROR] GEMINI_API_KEY no está configurada. Configura tu archivo .env local "
            "antes de ejecutar la demostración real."
        )
        return 2

    inicializar_bd()
    servicio = _construir_servicio(simular_fallo)
    cliente = ClienteGemini(config)
    orquestador = OrquestadorCritiqAI.crear(cliente=cliente, servicio=servicio, config=config)

    print("=" * 76)
    print(f"CRITIQAI AGENT — DEMOSTRACIÓN COMPLETA (PATRÓN 7 ROUTER + PATRÓN 1 TOOL USE)")
    print(f"Escenario               : {etiqueta_caso}")
    if simular_fallo:
        print("AVISO DE DIAGNÓSTICO    : [FALLO INDUCIDO DE PRUEBA] ServicioModelo inyectado sin modelo.")
        print("                          El artefacto real artifacts/modelo_sentimientos.joblib NO fue alterado.")
    print("=" * 76)
    print(f"Solicitud original      : {solicitud}")
    print(f"Modelo Gemini (Router)  : {config.modelo_router}")
    print(f"Modelo Gemini (Espec.)  : {config.modelo}")
    print(f"Clasificador ML listo   : {servicio.listo} ({servicio.nombre_modelo or 'no disponible'})")
    print("-" * 76)

    respuesta = orquestador.atender(solicitud)
    traza = respuesta.traza
    metricas = respuesta.metricas_ejecucion

    print(f"Especialista seleccionado: {respuesta.especialista}")
    if respuesta.confianza_router is not None:
        print(f"Confianza del Router     : {respuesta.confianza_router:.2f}")
    if respuesta.motivo_router:
        print(f"Motivo del Router        : {respuesta.motivo_router}")
    print(
        f"Herramientas autorizadas : "
        f"{', '.join(traza.get('herramientas_autorizadas', [])) or 'ninguna'}"
    )

    solicitadas = [
        f"{e['herramienta']}({json.dumps(e.get('argumentos'), ensure_ascii=False)})"
        for e in traza.get("eventos", [])
        if e.get("tipo") == "solicitud_herramienta"
    ]
    print(f"Herramientas solicitadas : {', '.join(solicitadas) if solicitadas else 'ninguna'}")
    print(
        f"Herramientas ejecutadas  : "
        f"{', '.join(respuesta.herramientas_ejecutadas) if respuesta.herramientas_ejecutadas else 'ninguna'}"
    )

    if respuesta.clasificaciones:
        print("\nResultados reales del clasificador original:")
        for idx, c in enumerate(respuesta.clasificaciones, start=1):
            print(
                f"  {idx}. [{c['sentimiento'].upper()} · confianza={c['confianza']:.4f}] "
                f"\"{c['texto']}\""
            )

    if respuesta.estadisticas:
        est = respuesta.estadisticas
        print("\nEstadísticas reales (calculadas en Python):")
        print(
            f"  Recibidas={est.get('total_recibidas')} · Procesadas={est.get('total_procesadas')} · "
            f"Omitidas={est.get('total_omitidas')} · Confianza media={est.get('confianza_media')}"
        )
        print(
            f"  Conteos={est.get('conteos_por_sentimiento')} · "
            f"Porcentajes={est.get('porcentajes_por_sentimiento')}"
        )

    if respuesta.registros_historial:
        print(f"\nRegistros históricos consultados (SQLite): {len(respuesta.registros_historial)}")

    if respuesta.errores:
        print("\nErrores controlados registrados:")
        for err in respuesta.errores:
            print(f"  - {err}")

    print("\n" + "-" * 76)
    print("Respuesta final:")
    print(respuesta.respuesta)
    print("-" * 76)
    print(f"Estado                   : {respuesta.estado}")
    print(
        f"Llamadas al LLM          : {metricas.get('llamadas_llm')} "
        f"(Router={metricas.get('llamadas_router')}, "
        f"Especialista={metricas.get('llamadas_llm', 0) - metricas.get('llamadas_router', 0)})"
    )
    print(
        f"Tokens utilizados        : entrada={metricas.get('tokens_entrada')} · "
        f"salida={metricas.get('tokens_salida')}"
    )
    print(f"Duración total           : {metricas.get('duracion_total_ms', 0):.1f} ms")
    print(f"Execution ID             : {respuesta.id_ejecucion}")
    print("=" * 76)

    if args.json_traza:
        print("\nTraza completa (JSON):")
        print(json.dumps(traza, ensure_ascii=False, indent=2))

    return 0 if respuesta.estado in (
        "ok",
        "requiere_aclaracion",
        "fuera_de_alcance",
        "resultado_parcial",
        "sin_datos",
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
