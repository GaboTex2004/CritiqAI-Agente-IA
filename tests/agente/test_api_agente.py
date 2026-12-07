"""Pruebas de integración HTTP del agente (`/api/agent/*`) con FastAPI TestClient.

Características:
- 100 % offline (usa `ClienteGuion` inyectado por dependencias, sin llamadas a Gemini).
- Utiliza el modelo entrenado REAL (`artifacts/modelo_sentimientos.joblib`) vía `ServicioModelo`.
- Aísla SQLite en `tmp_path` sin modificar bases de datos reales.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import dataclasses

from fastapi.testclient import TestClient
import pytest

import api.main as api_main
from api.rutas_agente import (
    obtener_config_y_error,
    obtener_fabrica_cliente,
    obtener_ruta_db_agente,
    obtener_servicio_modelo,
)
from agente.config import ConfigAgente
from agente.errores import (
    ErrorCuotaLLM,
    ErrorRespuestaEstructuradaLLM,
    ErrorTimeoutLLM,
)
from agente.orquestador import MAX_CARACTERES_SOLICITUD
from agente.pruebas_doble import (
    ClienteGuion,
    respuesta_herramienta,
    respuesta_texto,
)
from api.servicio import ServicioModelo
from db.database import guardar_prediccion, inicializar_bd
from src.models.config import load_config


@pytest.fixture(scope="module")
def servicio_real() -> ServicioModelo:
    srv = ServicioModelo()
    srv.cargar()
    assert srv.listo is True
    return srv


@pytest.fixture()
def servicio_sin_modelo(tmp_path) -> ServicioModelo:
    real = load_config()
    cfg = dataclasses.replace(
        real, artifacts=dataclasses.replace(real.artifacts, directory=tmp_path / "sin_modelo")
    )
    srv = ServicioModelo(config=cfg)
    srv.cargar()
    assert srv.listo is False
    return srv


@pytest.fixture()
def entorno_api(tmp_path, servicio_real):
    """Configura `TestClient` con SQLite temporal, modelo real y limpieza de overrides."""
    ruta_db = tmp_path / "api_agente_test.db"
    inicializar_bd(ruta_db)

    def _construir_cliente_http(
        *,
        config: ConfigAgente | None = None,
        error_config: str | None = None,
        fabrica_cliente=None,
        servicio: ServicioModelo | None = None,
        ruta_db_override=None,
    ):
        cfg = config if config is not None else ConfigAgente(api_key="clave-falsa-test")
        srv = servicio if servicio is not None else servicio_real
        db_target = ruta_db_override if ruta_db_override is not None else ruta_db

        api_main.app.dependency_overrides[obtener_servicio_modelo] = lambda: srv
        api_main.app.dependency_overrides[obtener_config_y_error] = lambda: (
            None if error_config else cfg,
            error_config,
        )
        api_main.app.dependency_overrides[obtener_ruta_db_agente] = lambda: db_target
        if fabrica_cliente is not None:
            api_main.app.dependency_overrides[obtener_fabrica_cliente] = lambda: fabrica_cliente
        else:
            api_main.app.dependency_overrides.pop(obtener_fabrica_cliente, None)

        return TestClient(api_main.app)

    yield _construir_cliente_http, ruta_db
    api_main.app.dependency_overrides.clear()


# --------------------------------------------------------------------------- #
# 1. GET /api/agent/status
# --------------------------------------------------------------------------- #
def test_status_con_agente_habilitado_y_sin_exponer_secretos(entorno_api):
    construir, _ = entorno_api
    secreto = "AIzaSyClaveFalsaStatusNoExponer12345"
    client = construir(config=ConfigAgente(api_key=secreto))

    r = client.get("/api/agent/status")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["agente_habilitado"] is True
    assert cuerpo["api_key_configurada"] is True
    assert cuerpo["conectividad_gemini_verificada"] is False
    assert cuerpo["clasificador_original_disponible"] is True
    assert cuerpo["modelo_gemini"] == "gemini-3.1-flash-lite"
    assert cuerpo["modelo_router"] == "gemini-3.1-flash-lite"
    assert set(cuerpo["especialistas_disponibles"]) == {
        "analisis_individual",
        "atencion_cliente",
        "analisis_grupal",
        "general",
    }
    assert set(cuerpo["herramientas_disponibles"]) == {
        "clasificar_resena",
        "clasificar_lote_resenas",
        "consultar_historial_resenas",
    }
    assert secreto not in r.text


def test_status_y_consult_sin_api_key_no_rompen_primer_parcial(entorno_api):
    construir, _ = entorno_api
    client = construir(config=ConfigAgente(api_key=None))

    r_status = client.get("/api/agent/status")
    assert r_status.status_code == 200
    assert r_status.json()["agente_habilitado"] is False
    assert r_status.json()["api_key_configurada"] is False

    r_consult = client.post("/api/agent/consult", json={"solicitud": "Analiza: Buen producto"})
    assert r_consult.status_code == 503
    assert "GEMINI_API_KEY" in r_consult.json()["error"]

    # El proyecto base (/api/health) continúa funcionando sin API Key.
    assert client.get("/api/health").status_code == 200


def test_status_y_consult_con_error_de_configuracion_no_rompen_app(entorno_api):
    construir, _ = entorno_api
    client = construir(error_config="AGENT_MAX_STEPS inválido")

    r_status = client.get("/api/agent/status")
    assert r_status.status_code == 200
    assert r_status.json()["agente_habilitado"] is False
    assert "AGENT_MAX_STEPS" in r_status.json()["error_configuracion"]

    r_consult = client.post("/api/agent/consult", json={"solicitud": "Analiza: Buen producto"})
    assert r_consult.status_code == 503


# --------------------------------------------------------------------------- #
# 2. Validación HTTP de POST /api/agent/consult (422)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"solicitud": ""},
        {"solicitud": "    "},
        {"solicitud": 12345},
        {"solicitud": "a" * (MAX_CARACTERES_SOLICITUD + 1)},
        {"solicitud": "Analiza esto", "herramientas": ["sql_arbitrario"]},
        {"solicitud": "Analiza esto", "simular_fallo": True},
        {"solicitud": "Analiza esto", "max_pasos": 999},
    ],
)
def test_consult_rechaza_entradas_invalidas_y_campos_extra(entorno_api, payload):
    construir, _ = entorno_api
    client = construir(fabrica_cliente=lambda cfg: ClienteGuion([], config=cfg))
    r = client.post("/api/agent/consult", json=payload)
    assert r.status_code == 422


# --------------------------------------------------------------------------- #
# 3. Flujos completos HTTP (Router + Tool Use + Modelo REAL + Persistencia)
# --------------------------------------------------------------------------- #
def test_consult_clasificacion_individual_y_consulta_logs(entorno_api):
    construir, _ = entorno_api
    resena = "El producto llegó roto y nadie respondió mis mensajes."

    def fabrica(cfg):
        return ClienteGuion(
            [
                {
                    "especialista": "analisis_individual",
                    "confianza": 0.96,
                    "motivo": "Solicitud de análisis individual",
                    "requiere_clasificacion": True,
                    "tipo_operacion": "clasificacion_individual",
                },
                respuesta_herramienta("clasificar_resena", {"texto": resena}, "c1"),
                respuesta_texto("La reseña fue clasificada como negativa por el modelo original."),
            ],
            config=cfg,
        )

    client = construir(fabrica_cliente=fabrica)
    r = client.post("/api/agent/consult", json={"solicitud": f"Analiza esta reseña: {resena}"})

    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "ok"
    assert cuerpo["especialista"] == "analisis_individual"
    assert cuerpo["clasificaciones"][0]["sentimiento"] == "negativo"
    assert cuerpo["herramientas_ejecutadas"] == ["clasificar_resena"]
    assert cuerpo["metricas_ejecucion"]["traza_persistida"] is True

    # Consultar listado paginado y detalle por ID en /api/agent/logs.
    id_ej = cuerpo["id_ejecucion"]
    r_logs = client.get("/api/agent/logs?limit=10&especialista=analisis_individual&estado=ok")
    assert r_logs.status_code == 200
    assert r_logs.json()["total"] == 1
    assert r_logs.json()["items"][0]["id_ejecucion"] == id_ej
    assert "traza" not in r_logs.json()["items"][0]

    r_det = client.get(f"/api/agent/logs/{id_ej}")
    assert r_det.status_code == 200
    assert r_det.json()["id_ejecucion"] == id_ej
    assert r_det.json()["traza"]["especialista_ejecutado"] == "analisis_individual"

    # Solo lectura: DELETE no está permitido.
    assert client.delete("/api/agent/logs").status_code == 405
    # ID inexistente -> 404.
    assert client.get("/api/agent/logs/ag-inexistente").status_code == 404


def test_consult_atencion_cliente_grupal_historial_incompleta_y_fuera_alcance(entorno_api):
    construir, ruta_db = entorno_api
    guardar_prediccion("Producto excelente previo", "positivo", 0.96, 0.96, 0.04, ruta_db=ruta_db)

    # Atención al cliente
    c_atc = construir(
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "atencion_cliente",
                    "confianza": 0.95,
                    "motivo": "Redacción de respuesta",
                    "requiere_clasificacion": True,
                    "tipo_operacion": "clasificacion_individual",
                },
                respuesta_herramienta("clasificar_resena", {"texto": "Llegó tarde y roto"}, "a1"),
                respuesta_texto("Borrador sugerido: Lamentamos la demora y el daño."),
            ],
            config=cfg,
        )
    )
    r_atc = c_atc.post("/api/agent/consult", json={"solicitud": "Responde a: Llegó tarde y roto"})
    assert r_atc.status_code == 200
    assert r_atc.json()["especialista"] == "atencion_cliente"
    assert r_atc.json()["borrador_respuesta_cliente"] is not None

    # Clasificación grupal
    c_grp = construir(
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "analisis_grupal",
                    "confianza": 0.94,
                    "motivo": "Varias reseñas",
                    "requiere_clasificacion": True,
                    "tipo_operacion": "clasificacion_grupal",
                },
                respuesta_herramienta(
                    "clasificar_lote_resenas",
                    {"textos": ["Excelente producto", "Llegó roto"]},
                    "g1",
                ),
                respuesta_texto("50 % positivas y 50 % negativas."),
            ],
            config=cfg,
        )
    )
    r_grp = c_grp.post("/api/agent/consult", json={"solicitud": "Analiza dos reseñas"})
    assert r_grp.status_code == 200
    assert r_grp.json()["estadisticas"]["total_procesadas"] == 2

    # Consulta histórica
    c_hist = construir(
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "analisis_grupal",
                    "confianza": 0.93,
                    "motivo": "Consulta historial",
                    "requiere_clasificacion": False,
                    "tipo_operacion": "consulta_historica",
                },
                respuesta_herramienta("consultar_historial_resenas", {"limite": 5}, "h1"),
                respuesta_texto("Se consultó 1 registro histórico previo."),
            ],
            config=cfg,
        )
    )
    r_hist = c_hist.post("/api/agent/consult", json={"solicitud": "Consulta las últimas cinco"})
    assert r_hist.status_code == 200
    assert len(r_hist.json()["registros_historial"]) == 1

    # Solicitud incompleta
    c_inc = construir(
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "general",
                    "confianza": 0.92,
                    "motivo": "Falta texto",
                    "requiere_aclaracion": True,
                    "pregunta_aclaracion": "¿Qué reseña deseas analizar?",
                    "requiere_clasificacion": False,
                    "tipo_operacion": "aclaracion",
                }
            ],
            config=cfg,
        )
    )
    r_inc = c_inc.post("/api/agent/consult", json={"solicitud": "Quiero analizar una reseña."})
    assert r_inc.status_code == 200
    assert r_inc.json()["estado"] == "requiere_aclaracion"

    # Fuera de alcance
    c_oos = construir(
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "general",
                    "confianza": 0.98,
                    "motivo": "Matemáticas fuera de dominio",
                    "requiere_clasificacion": False,
                    "tipo_operacion": "fuera_de_alcance",
                },
                respuesta_texto("CritiqAI solo atiende análisis y gestión de reseñas."),
            ],
            config=cfg,
        )
    )
    r_oos = c_oos.post("/api/agent/consult", json={"solicitud": "Resuelve 2x + 4 = 10"})
    assert r_oos.status_code == 200
    assert r_oos.json()["estado"] == "fuera_de_alcance"


# --------------------------------------------------------------------------- #
# 4. Errores controlados (Router, LLM, ServicioModelo, Límite, Persistencia)
# --------------------------------------------------------------------------- #
def test_errores_router_llm_timeout_modelo_y_limite(entorno_api, servicio_sin_modelo):
    construir, _ = entorno_api
    secreto = "AIzaSyNoFiltrarEnHttp50250499999"

    # Error del Router -> HTTP 502 con id_ejecucion persistido.
    c_rtr = construir(
        fabrica_cliente=lambda cfg: ClienteGuion(
            [ErrorRespuestaEstructuradaLLM("JSON inválido del Router")], config=cfg
        )
    )
    r_rtr = c_rtr.post("/api/agent/consult", json={"solicitud": "Analiza: Buen producto"})
    assert r_rtr.status_code == 502
    assert r_rtr.json()["estado"] == "error_router"
    assert c_rtr.get(f"/api/agent/logs/{r_rtr.json()['id_ejecucion']}").status_code == 200

    # Timeout de Gemini -> HTTP 504 sanitizado.
    c_to = construir(
        config=ConfigAgente(api_key=secreto),
        fabrica_cliente=lambda cfg: ClienteGuion(
            [ErrorTimeoutLLM(f"Tiempo de espera agotado con {secreto}")], config=cfg
        ),
    )
    r_to = c_to.post("/api/agent/consult", json={"solicitud": "Analiza: Buen producto"})
    assert r_to.status_code == 504
    assert r_to.json()["estado"] == "error_llm"
    assert secreto not in r_to.text
    assert "Traceback" not in r_to.text

    # Error de cuota Gemini -> HTTP 502.
    c_q = construir(
        fabrica_cliente=lambda cfg: ClienteGuion([ErrorCuotaLLM("Límite de cuota")], config=cfg)
    )
    r_q = c_q.post("/api/agent/consult", json={"solicitud": "Analiza: Buen producto"})
    assert r_q.status_code == 502
    assert r_q.json()["estado"] == "error_llm"

    # Fallo controlado de ServicioModelo (CP-05) -> HTTP 200, sin clasificaciones inventadas.
    c_ml = construir(
        servicio=servicio_sin_modelo,
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "analisis_individual",
                    "confianza": 0.95,
                    "motivo": "Análisis individual",
                    "requiere_clasificacion": True,
                    "tipo_operacion": "clasificacion_individual",
                },
                respuesta_herramienta("clasificar_resena", {"texto": "Llegó roto"}, "m1"),
                respuesta_texto("Creo que es negativo con 99 %."),
            ],
            config=cfg,
        ),
    )
    r_ml = c_ml.post("/api/agent/consult", json={"solicitud": "Analiza: Llegó roto"})
    assert r_ml.status_code == 200
    assert r_ml.json()["estado"] == "error_herramienta"
    assert r_ml.json()["clasificaciones"] == []
    assert "99 %" not in r_ml.json()["respuesta"]

    # Límite alcanzado -> HTTP 200, estado='limite_alcanzado'.
    cfg_lim = ConfigAgente(api_key="clave-falsa", max_llamadas_llm=2)
    c_lim = construir(
        config=cfg_lim,
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "analisis_individual",
                    "confianza": 0.95,
                    "motivo": "Análisis",
                    "requiere_clasificacion": True,
                    "tipo_operacion": "clasificacion_individual",
                },
                respuesta_herramienta("clasificar_resena", {"texto": "Excelente"}, "l1"),
                respuesta_texto("No alcanza presupuesto"),
            ],
            config=cfg,
        ),
    )
    r_lim = c_lim.post("/api/agent/consult", json={"solicitud": "Analiza: Excelente"})
    assert r_lim.status_code == 200
    assert r_lim.json()["estado"] == "limite_alcanzado"


def test_error_de_persistencia_sqlite_no_se_oculta_en_consult(entorno_api, tmp_path):
    construir, _ = entorno_api
    db_corrupta = tmp_path / "corrupta_consult.db"
    db_corrupta.write_bytes(b"no es sqlite")

    client = construir(
        ruta_db_override=db_corrupta,
        fabrica_cliente=lambda cfg: ClienteGuion(
            [
                {
                    "especialista": "general",
                    "confianza": 0.95,
                    "motivo": "Aclaración",
                    "requiere_aclaracion": True,
                    "pregunta_aclaracion": "¿Qué reseña quieres analizar?",
                    "requiere_clasificacion": False,
                    "tipo_operacion": "aclaracion",
                }
            ],
            config=cfg,
        ),
    )
    r = client.post("/api/agent/consult", json={"solicitud": "Analiza una reseña"})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["metricas_ejecucion"]["traza_persistida"] is False
    assert any("persistencia" in err.lower() for err in cuerpo["errores"])


# --------------------------------------------------------------------------- #
# 5. Aislamiento entre solicitudes concurrentes
# --------------------------------------------------------------------------- #
def test_aislamiento_de_trazas_y_presupuestos_en_consultas_concurrentes(entorno_api):
    construir, _ = entorno_api

    def fabrica_por_solicitud(cfg):
        def responder(tipo, mensajes, opciones):
            texto_msg = str(mensajes)
            if tipo == "estructurado":
                if "POS_CONC" in texto_msg:
                    return {
                        "especialista": "analisis_individual",
                        "confianza": 0.95,
                        "motivo": "Positiva concurrente",
                        "requiere_clasificacion": True,
                        "tipo_operacion": "clasificacion_individual",
                    }
                return {
                    "especialista": "atencion_cliente",
                    "confianza": 0.95,
                    "motivo": "Negativa concurrente",
                    "requiere_clasificacion": True,
                    "tipo_operacion": "clasificacion_individual",
                }
            if len(mensajes) == 1:
                if "POS_CONC" in texto_msg:
                    return respuesta_herramienta(
                        "clasificar_resena", {"texto": "Excelente producto, me encantó."}, "c_pos"
                    )
                return respuesta_herramienta(
                    "clasificar_resena", {"texto": "Pésimo producto, llegó roto."}, "c_neg"
                )
            return respuesta_texto("Respuesta aislada completada.")

        return ClienteGuion(responder=responder, config=cfg)

    client = construir(fabrica_cliente=fabrica_por_solicitud)

    def lanzar(solicitud: str):
        resp = client.post("/api/agent/consult", json={"solicitud": solicitud})
        assert resp.status_code == 200
        return resp.json()

    solicitudes = [
        "POS_CONC Analiza: Excelente producto, me encantó.",
        "NEG_CONC Responde: Pésimo producto, llegó roto.",
        "POS_CONC Analiza: Excelente producto, me encantó.",
        "NEG_CONC Responde: Pésimo producto, llegó roto.",
    ]

    with ThreadPoolExecutor(max_workers=4) as pool:
        resultados = list(pool.map(lanzar, solicitudes))

    ids = [r["id_ejecucion"] for r in resultados]
    assert len(set(ids)) == 4  # Todos los IDs son únicos.

    for sol, res in zip(solicitudes, resultados):
        assert res["metricas_ejecucion"]["llamadas_router"] == 1
        assert res["metricas_ejecucion"]["llamadas_llm"] == 3
        if "POS_CONC" in sol:
            assert res["especialista"] == "analisis_individual"
            assert res["clasificaciones"][0]["sentimiento"] == "positivo"
        else:
            assert res["especialista"] == "atencion_cliente"
            assert res["clasificaciones"][0]["sentimiento"] == "negativo"
