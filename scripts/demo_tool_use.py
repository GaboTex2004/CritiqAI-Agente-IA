"""Demostración real por terminal del Patrón 1: Tool Use (CritiqAI Agent).

Ejecuta UNA solicitud real en lenguaje natural conectando:
- ConfigAgente (.env / variables de entorno)
- ClienteGemini (SDK oficial google-genai, sin auto-ejecución)
- ServicioModelo (modelo real entrenado en artifacts/modelo_sentimientos.joblib)
- RegistroHerramientas (clasificar_resena, clasificar_lote_resenas, consultar_historial_resenas)
- EjecutorToolUse (bucle controlado, presupuestos y traza)

Uso (PowerShell, dentro del contenedor Docker):
    docker compose exec app python scripts/demo_tool_use.py "Analiza esta reseña: El producto llegó roto y no funciona."
    docker compose exec app python scripts/demo_tool_use.py --caso A

Este script solo se ejecuta mediante acción explícita del usuario.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from agente import (  # noqa: E402
    ClienteGemini,
    EjecutorToolUse,
    ErrorAgente,
    cargar_config_agente,
    crear_registro_herramientas,
)
from api.servicio import ServicioModelo  # noqa: E402
from db.database import inicializar_bd  # noqa: E402

CASOS_PREDEFINIDOS: dict[str, str] = {
    "A": "Analiza esta reseña: El producto llegó roto y no funciona.",
    "B": (
        "Analiza estas tres reseñas: Excelente producto. "
        "El pedido llegó roto. Muy buena atención."
    ),
    "C": "Analiza la reseña El pedido llegó tarde y redacta una respuesta para el cliente.",
    "D": "Consulta las últimas cinco reseñas analizadas.",
    "E": "Quiero analizar una reseña.",
}


def leer_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Demostración real del patrón Tool Use en CritiqAI Agent."
    )
    parser.add_argument(
        "solicitud",
        nargs="?",
        help="Solicitud en lenguaje natural del usuario.",
    )
    parser.add_argument(
        "--caso",
        choices=sorted(CASOS_PREDEFINIDOS.keys()),
        help="Ejecuta uno de los casos predefinidos (A, B, C, D o E).",
    )
    parser.add_argument(
        "--modelo",
        default=None,
        help="Sobrescribe GEMINI_MODEL para esta ejecución.",
    )
    parser.add_argument(
        "--json-traza",
        action="store_true",
        help="Imprime además la traza completa en formato JSON.",
    )
    return parser.parse_args()


def main() -> int:
    args = leer_argumentos()
    solicitud = args.solicitud or (CASOS_PREDEFINIDOS[args.caso] if args.caso else None)
    if not solicitud:
        print(
            "Uso: python scripts/demo_tool_use.py \"<solicitud>\"  o  "
            "python scripts/demo_tool_use.py --caso A|B|C|D|E"
        )
        return 2

    try:
        config = cargar_config_agente()
    except ErrorAgente as exc:
        print(f"[ERROR DE CONFIGURACIÓN] {exc}")
        return 1

    if not config.agente_habilitado:
        print(
            "[ERROR] GEMINI_API_KEY no está configurada. Configura tu archivo .env local "
            "antes de ejecutar la demostración real."
        )
        return 2

    # Cargar el modelo entrenado original (artifacts/modelo_sentimientos.joblib) e inicializar SQLite.
    inicializar_bd()
    servicio = ServicioModelo()
    servicio.cargar()

    cliente = ClienteGemini(config)
    registro = crear_registro_herramientas(servicio)
    modelo_usado = args.modelo or config.modelo
    ejecutor = EjecutorToolUse(cliente, registro, config, modelo=modelo_usado)

    print("=" * 72)
    print("CRITIQAI AGENT — DEMOSTRACIÓN REAL PATRÓN 1: TOOL USE")
    print("=" * 72)
    print(f"Solicitud original      : {solicitud}")
    print(f"Modelo Gemini utilizado : {modelo_usado}")
    print(f"Modelo ML original      : {servicio.nombre_modelo or 'NO CARGADO'} (listo={servicio.listo})")
    print(f"Herramientas disponibles: {', '.join(registro.nombres())}")
    print("-" * 72)

    resultado = ejecutor.ejecutar(solicitud)
    traza = resultado.traza

    # Mostrar herramientas seleccionadas y resultados reales observados.
    eventos_tool = [
        e
        for e in traza.eventos
        if e.tipo in ("solicitud_herramienta", "herramienta_ejecutada", "herramienta_rechazada", "herramienta_error")
    ]
    if not eventos_tool:
        print("Herramientas invocadas  : Ninguna (el modelo respondió directamente).")
    else:
        print("Detalle de Tool Use:")
        for ev in eventos_tool:
            if ev.tipo == "solicitud_herramienta":
                print(
                    f"  -> [Solicitada] {ev.herramienta} "
                    f"args={json.dumps(ev.argumentos, ensure_ascii=False)}"
                )
            elif ev.tipo == "herramienta_ejecutada":
                print(
                    f"  <- [Ejecutada ({ev.estado}, {ev.duracion_ms:.1f} ms)] {ev.herramienta}"
                )
            elif ev.tipo == "herramienta_rechazada":
                print(f"  !! [Rechazada] {ev.herramienta}: {ev.error}")
            elif ev.tipo == "herramienta_error":
                print(f"  !! [Error ({ev.estado})] {ev.herramienta}: {ev.error}")

    if resultado.clasificaciones:
        print("\nResultado(s) real(es) del clasificador original:")
        for i, cls in enumerate(resultado.clasificaciones, start=1):
            print(
                f"  {i}. [{cls['sentimiento'].upper()} · confianza={cls['confianza']:.4f}] "
                f"\"{cls['texto']}\""
            )

    if resultado.estadisticas_lote:
        est = resultado.estadisticas_lote
        print("\nEstadísticas deterministas del lote (calculadas en Python):")
        print(
            f"  Recibidas={est['total_recibidas']} · Procesadas={est['total_procesadas']} · "
            f"Omitidas={est['total_omitidas']} · Confianza media={est['confianza_media']}"
        )
        print(f"  Conteos={est['conteos_por_sentimiento']} · Porcentajes={est['porcentajes_por_sentimiento']}")

    if resultado.registros_historial:
        print(f"\nRegistros históricos consultados (SQLite): {len(resultado.registros_historial)}")

    print("\n" + "-" * 72)
    print("Respuesta final generada por Gemini:")
    print(resultado.respuesta)
    print("-" * 72)
    print(f"Estado final            : {resultado.estado} ({traza.motivo_finalizacion})")
    print(f"Llamadas al LLM         : {traza.llamadas_llm}")
    print(
        f"Herramientas            : {traza.llamadas_herramienta_ejecutadas} ejecutadas "
        f"({traza.solicitudes_herramienta_recibidas} solicitadas)"
    )
    print(f"Tokens consumidos       : entrada={traza.tokens_entrada} · salida={traza.tokens_salida}")
    print(f"Duración total          : {traza.duracion_total_ms:.1f} ms")
    print(f"Execution ID            : {traza.execution_id}")
    print("=" * 72)

    if args.json_traza:
        print("\nTraza JSON:")
        print(json.dumps(traza.a_dict(), ensure_ascii=False, indent=2))

    return 0 if resultado.estado in ("ok", "parcial", "sin_datos") else 1


if __name__ == "__main__":
    raise SystemExit(main())
