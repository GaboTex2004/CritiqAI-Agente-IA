"""Script de diagnóstico independiente para validar la conexión real con Gemini API.

USO EXPLÍCITO DEL USUARIO (nunca se ejecuta en pytest ni al arrancar FastAPI):
    docker compose exec app python scripts/diagnostico_gemini.py
    docker compose exec app python scripts/diagnostico_gemini.py --solo-modelos
    docker compose exec app python scripts/diagnostico_gemini.py --modelo gemini-3.1-flash-lite

Comprueba en orden:
1. Presencia de GEMINI_API_KEY sin mostrar jamás su valor.
2. Listado de modelos compatibles con `generateContent` disponibles para la clave.
3. Solicitud textual mínima.
4. Respuesta estructurada validada con Pydantic.
5. Solicitud de herramienta (Function Calling) verificando que el SDK NO la ejecuta
   automáticamente y probando la devolución controlada del resultado.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from agente import (  # noqa: E402
    ClienteGemini,
    DeclaracionHerramienta,
    ErrorAgente,
    ResultadoHerramientaParaModelo,
    agregar_turno_modelo,
    cargar_config_agente,
    construir_turno_resultados_herramientas,
    crear_mensaje_usuario,
)


class EsquemaDiagnostico(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estado: Literal["ok", "error"]
    resumen: str = Field(description="Confirmación breve en español.")


def leer_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Diagnóstico real de ClienteGemini (CritiqAI Agent).")
    parser.add_argument(
        "--solo-modelos",
        action="store_true",
        help="Ejecuta únicamente los pasos 1 y 2 (verificación de API Key y listado de modelos).",
    )
    parser.add_argument("--modelo", default=None, help="Sobrescribe GEMINI_MODEL para esta prueba.")
    parser.add_argument(
        "--modelo-router", default=None, help="Sobrescribe GEMINI_ROUTER_MODEL para esta prueba."
    )
    return parser.parse_args()


def main() -> int:
    args = leer_argumentos()
    print("=== Diagnóstico real de Gemini API (CritiqAI Agent) ===")

    try:
        config = cargar_config_agente()
    except ErrorAgente as exc:
        print(f"[ERROR CONFIGURACIÓN] {exc}")
        return 1

    # 1. Comprobar existencia de API Key sin mostrarla jamás.
    print(f"[1/5] GEMINI_API_KEY configurada: {'SÍ' if config.agente_habilitado else 'NO'}")
    print(f"      Configuración pública: {config.resumen_publico()}")
    if not config.agente_habilitado:
        print(
            "[DETENIDO] Define GEMINI_API_KEY en tu archivo .env o variable de entorno "
            "antes de ejecutar el diagnóstico real."
        )
        return 2

    cliente = ClienteGemini(config)
    modelo_principal = args.modelo or config.modelo
    modelo_router = args.modelo_router or config.modelo_router

    # 2. Listar modelos compatibles disponibles.
    print("\n[2/5] Consultando modelos disponibles (generateContent)...")
    try:
        modelos = cliente.listar_modelos()
    except ErrorAgente as exc:
        print(f"[FALLO PASO 2] {exc}")
        return 1

    print(f"      Modelos compatibles encontrados ({len(modelos)}):")
    for nombre in modelos:
        marcador = ""
        if nombre == modelo_principal:
            marcador += "  <-- GEMINI_MODEL"
        if nombre == modelo_router:
            marcador += "  <-- GEMINI_ROUTER_MODEL"
        print(f"       - {nombre}{marcador}")

    if args.solo_modelos:
        print("\n[OK] Modo --solo-modelos finalizado.")
        return 0

    # 3. Solicitud textual mínima.
    print(f"\n[3/5] Solicitud textual mínima (modelo: {modelo_principal})...")
    try:
        texto = cliente.generar_texto(
            "Responde únicamente con la palabra: OPERATIVO",
            modelo=modelo_principal,
            temperatura=0.0,
            max_tokens_salida=32,
        )
        print(f"      Respuesta textual: {texto!r}")
    except ErrorAgente as exc:
        print(f"[FALLO PASO 3] {exc}")
        return 1

    # 4. Respuesta estructurada (Pydantic).
    print(f"\n[4/5] Respuesta estructurada Pydantic (modelo router: {modelo_router})...")
    try:
        estructurada = cliente.estructurado(
            EsquemaDiagnostico,
            "Devuelve estado='ok' y un resumen de 4 palabras en español confirmando el diagnóstico.",
            modelo=modelo_router,
            temperatura=0.0,
        )
        print(f"      Objeto validado: {estructurada.model_dump()}")
    except ErrorAgente as exc:
        print(f"[FALLO PASO 4] {exc}")
        return 1

    # 5. Solicitud de herramienta sin ejecución automática del SDK.
    print(f"\n[5/5] Verificación de Function Calling manual (modelo: {modelo_principal})...")
    bandera_ejecucion_automatica = False

    def herramienta_ficticia_no_debe_autoejecutarse(texto_resena: str) -> dict:
        nonlocal bandera_ejecucion_automatica
        bandera_ejecucion_automatica = True
        return {"sentimiento": "positivo", "texto": texto_resena}

    declaracion = DeclaracionHerramienta(
        nombre="clasificar_resena_diagnostico",
        descripcion=(
            "Clasifica una reseña de cliente. Úsala SIEMPRE que el usuario pida clasificar "
            "una reseña; no respondas sin llamar antes a esta herramienta."
        ),
        parametros_json_schema={
            "type": "object",
            "properties": {
                "texto_resena": {
                    "type": "string",
                    "description": "Texto exacto de la reseña a clasificar.",
                }
            },
            "required": ["texto_resena"],
        },
    )

    try:
        historial = [
            crear_mensaje_usuario(
                "Usa la herramienta clasificar_resena_diagnostico para la reseña: 'Excelente producto'."
            )
        ]
        primera = cliente.completar(
            historial,
            sistema="Debes llamar a la herramienta declarada antes de responder.",
            herramientas=[declaracion],
            modelo=modelo_principal,
            temperatura=0.0,
        )
        if bandera_ejecucion_automatica:
            print("[FALLO PASO 5] La función se ejecutó automáticamente (no esperado).")
            return 1
        if not primera.solicita_herramientas:
            print(f"[AVISO PASO 5] Gemini no emitió function_call; respondió texto: {primera.texto!r}")
            return 1

        llamada = primera.llamadas_herramienta[0]
        print(
            f"      Tool call recibida sin auto-ejecución: {llamada.nombre}"
            f"({llamada.argumentos}) [id={llamada.id_llamada}]"
        )

        # Enviar resultado simulado preservando el turno original del modelo.
        agregar_turno_modelo(historial, primera)
        historial.append(
            construir_turno_resultados_herramientas(
                [
                    ResultadoHerramientaParaModelo(
                        nombre=llamada.nombre,
                        id_llamada=llamada.id_llamada,
                        respuesta={"sentimiento": "positivo", "confianza": 0.99},
                    )
                ]
            )
        )
        segunda = cliente.completar(
            historial,
            herramientas=[declaracion],
            modelo=modelo_principal,
            temperatura=0.0,
        )
        print(f"      Respuesta tras devolver function_response: {segunda.texto!r}")
    except ErrorAgente as exc:
        print(f"[FALLO PASO 5] {exc}")
        return 1

    print(
        f"\n[OK] Diagnóstico completado. Llamadas: {cliente.uso.llamadas} · "
        f"Tokens entrada: {cliente.uso.tokens_entrada} · salida: {cliente.uso.tokens_salida}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
