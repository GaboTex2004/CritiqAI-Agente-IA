"""Pruebas automatizadas de los 4 especialistas (`agente/especialistas.py`) con modelo ML REAL."""

from __future__ import annotations

import dataclasses

import pytest

from agente.config import ConfigAgente
from agente.enrutador import Ruta
from agente.especialistas import INDICACION_FUERA_DE_ALCANCE, crear_especialistas
from agente.herramientas import crear_registro_herramientas
from agente.pruebas_doble import ClienteGuion, respuesta_herramienta, respuesta_texto
from agente.traza import PresupuestoEjecucion, TrazaEjecucion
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
def db_temporal(tmp_path):
    ruta = tmp_path / "esp_hist.db"
    inicializar_bd(ruta)
    return ruta


def _traza_y_presupuesto(cfg: ConfigAgente):
    pres = PresupuestoEjecucion.desde_config(cfg)
    traza = TrazaEjecucion(modelo_llm=cfg.modelo, herramientas_disponibles=[])
    return pres, traza


# --------------------------------------------------------------------------- #
# 1. Matriz de autorización de herramientas por especialista
# --------------------------------------------------------------------------- #
def test_herramientas_autorizadas_por_cada_especialista(servicio_real, db_temporal):
    cfg = ConfigAgente()
    cliente = ClienteGuion([], config=cfg)
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    especialistas = crear_especialistas(cliente, registro, cfg)

    assert especialistas["analisis_individual"].herramientas_autorizadas == ("clasificar_resena",)
    assert especialistas["atencion_cliente"].herramientas_autorizadas == ("clasificar_resena",)
    assert especialistas["analisis_grupal"].herramientas_autorizadas == (
        "clasificar_lote_resenas",
        "consultar_historial_resenas",
    )
    assert especialistas["general"].herramientas_autorizadas == ()
    assert especialistas["general"].registro is None


def test_rechazo_determinista_de_herramientas_no_autorizadas(servicio_real, db_temporal):
    cfg = ConfigAgente()
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    # analisis_individual intenta llamar consultar_historial_resenas -> bloqueado.
    cliente_ind = ClienteGuion(
        [
            respuesta_herramienta("consultar_historial_resenas", {"limite": 5}, "t1"),
            respuesta_texto("No tengo permiso para consultar el historial."),
        ],
        config=cfg,
    )
    esp_ind = crear_especialistas(cliente_ind, registro, cfg)["analisis_individual"]
    ruta = Ruta(
        especialista="analisis_individual",
        confianza=0.9,
        motivo="Análisis individual",
        requiere_clasificacion=False,
        tipo_operacion="clasificacion_individual",
    )
    pres, traza = _traza_y_presupuesto(cfg)
    res = esp_ind.atender("Consulta el historial", ruta=ruta, presupuesto=pres, traza=traza)

    assert res.estado_tool_use == "error_herramienta"
    assert any(
        e.tipo == "herramienta_rechazada" and e.herramienta == "consultar_historial_resenas"
        for e in traza.eventos
    )
    assert pres.llamadas_herramienta_ejecutadas == 0

    # general intenta llamar clasificar_resena -> bloqueado sin herramientas.
    cliente_gen = ClienteGuion(
        [
            respuesta_herramienta("clasificar_resena", {"texto": "Bueno"}, "t2"),
            respuesta_texto("No cuento con herramientas."),
        ],
        config=cfg,
    )
    esp_gen = crear_especialistas(cliente_gen, registro, cfg)["general"]
    ruta_gen = Ruta(
        especialista="general",
        confianza=0.9,
        motivo="Consulta general",
        tipo_operacion="fuera_de_alcance",
    )
    pres_g, traza_g = _traza_y_presupuesto(cfg)
    res_g = esp_gen.atender("Clasifica esto", ruta=ruta_gen, presupuesto=pres_g, traza=traza_g)
    assert res_g.estado_tool_use == "error_herramienta"
    assert res_g.clasificaciones == []
    assert cliente_gen.llamadas[0]["herramientas"] is None


# --------------------------------------------------------------------------- #
# 2. Comportamiento individual de cada especialista con modelo REAL
# --------------------------------------------------------------------------- #
def test_especialista_analisis_individual_con_modelo_real(servicio_real, db_temporal):
    cfg = ConfigAgente()
    resena = "El pedido llegó tarde y nadie respondió mis mensajes."
    cliente = ClienteGuion(
        [
            respuesta_herramienta("clasificar_resena", {"texto": resena}, "c1"),
            respuesta_texto("Diagnóstico: reseña negativa. Mejora tiempos de entrega y soporte."),
        ],
        config=cfg,
    )
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    esp = crear_especialistas(cliente, registro, cfg)["analisis_individual"]
    ruta = Ruta(
        especialista="analisis_individual",
        confianza=0.95,
        motivo="Análisis de mejora del negocio",
        requiere_clasificacion=True,
        tipo_operacion="clasificacion_individual",
    )
    pres, traza = _traza_y_presupuesto(cfg)
    res = esp.atender(f"Analiza: {resena}", ruta=ruta, presupuesto=pres, traza=traza)

    assert res.estado_tool_use == "ok"
    assert len(res.clasificaciones) == 1
    assert res.clasificaciones[0]["sentimiento"] == "negativo"
    assert res.borrador_respuesta_cliente is None
    assert [h.nombre for h in cliente.llamadas[0]["herramientas"]] == ["clasificar_resena"]


def test_especialista_atencion_cliente_genera_borrador_tras_clasificar(servicio_real, db_temporal):
    cfg = ConfigAgente()
    resena = "El producto llegó roto y estoy decepcionado."
    borrador_esperado = (
        "Borrador sugerido: Lamentamos sinceramente que tu producto haya llegado dañado. "
        "Por favor compártenos tu número de pedido para revisarlo contigo."
    )
    cliente = ClienteGuion(
        [
            respuesta_herramienta("clasificar_resena", {"texto": resena}, "c2"),
            respuesta_texto(borrador_esperado),
        ],
        config=cfg,
    )
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    esp = crear_especialistas(cliente, registro, cfg)["atencion_cliente"]
    ruta = Ruta(
        especialista="atencion_cliente",
        confianza=0.96,
        motivo="Redacción de respuesta al cliente",
        requiere_clasificacion=True,
        tipo_operacion="clasificacion_individual",
    )
    pres, traza = _traza_y_presupuesto(cfg)
    res = esp.atender(f"Ayúdame a responder: {resena}", ruta=ruta, presupuesto=pres, traza=traza)

    assert res.estado_tool_use == "ok"
    assert res.clasificaciones[0]["sentimiento"] == "negativo"
    assert res.borrador_respuesta_cliente == borrador_esperado
    assert "borrador" in cliente.llamadas[0]["sistema"].lower()


def test_especialista_analisis_grupal_lote_e_historial(servicio_real, db_temporal):
    guardar_prediccion("Muy buen producto", "positivo", 0.94, 0.94, 0.06, ruta_db=db_temporal)
    cfg = ConfigAgente()
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    # Caso lote de reseñas nuevas
    cliente_lote = ClienteGuion(
        [
            respuesta_herramienta(
                "clasificar_lote_resenas",
                {"textos": ["Excelente atención", "El pedido llegó roto", "Muy buen producto"]},
                "l1",
            ),
            respuesta_texto("Resumen grupal: 66.67 % positivas, 33.33 % negativas."),
        ],
        config=cfg,
    )
    esp_lote = crear_especialistas(cliente_lote, registro, cfg)["analisis_grupal"]
    ruta_lote = Ruta(
        especialista="analisis_grupal",
        confianza=0.95,
        motivo="Análisis de varias reseñas",
        requiere_clasificacion=True,
        tipo_operacion="clasificacion_grupal",
    )
    pres1, traza1 = _traza_y_presupuesto(cfg)
    res_lote = esp_lote.atender("Analiza estas 3 reseñas", ruta=ruta_lote, presupuesto=pres1, traza=traza1)

    assert res_lote.estado_tool_use == "ok"
    assert len(res_lote.clasificaciones) == 3
    assert res_lote.estadisticas_lote["total_procesadas"] == 3
    assert set(h.nombre for h in cliente_lote.llamadas[0]["herramientas"]) == {
        "clasificar_lote_resenas",
        "consultar_historial_resenas",
    }

    # Caso consulta histórica (NO exige reclasificar)
    cliente_hist = ClienteGuion(
        [
            respuesta_herramienta("consultar_historial_resenas", {"limite": 5}, "h1"),
            respuesta_texto("En el historial SQLite hay 1 reseña previa positiva."),
        ],
        config=cfg,
    )
    esp_hist = crear_especialistas(cliente_hist, registro, cfg)["analisis_grupal"]
    ruta_hist = Ruta(
        especialista="analisis_grupal",
        confianza=0.93,
        motivo="Consulta de historial",
        requiere_clasificacion=False,
        tipo_operacion="consulta_historica",
    )
    pres2, traza2 = _traza_y_presupuesto(cfg)
    res_hist = esp_hist.atender("Consulta las últimas cinco", ruta=ruta_hist, presupuesto=pres2, traza=traza2)

    assert res_hist.estado_tool_use == "ok"
    assert len(res_hist.registros_historial) == 1
    assert res_hist.clasificaciones == []


def test_especialista_general_reutiliza_pregunta_router_y_rechaza_fuera_de_alcance(
    servicio_real, db_temporal
):
    cfg = ConfigAgente()
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    # Reutilización de pregunta_aclaracion sin llamada LLM adicional.
    cliente_vacio = ClienteGuion([], config=cfg)
    esp_gen = crear_especialistas(cliente_vacio, registro, cfg)["general"]
    ruta_inc = Ruta(
        especialista="general",
        confianza=0.92,
        motivo="Falta el texto de la reseña",
        requiere_aclaracion=True,
        pregunta_aclaracion="¿Cuál es el texto de la reseña que deseas analizar?",
        tipo_operacion="aclaracion",
    )
    pres1, traza1 = _traza_y_presupuesto(cfg)
    res_inc = esp_gen.atender("Quiero analizar una reseña.", ruta=ruta_inc, presupuesto=pres1, traza=traza1)

    assert res_inc.reutilizo_pregunta_router is True
    assert res_inc.respuesta == "¿Cuál es el texto de la reseña que deseas analizar?"
    assert len(cliente_vacio.llamadas) == 0

    # Fuera de alcance -> responde sin herramientas.
    cliente_oos = ClienteGuion(
        [respuesta_texto("CritiqAI está especializado en reseñas de clientes y no resuelve ecuaciones.")],
        config=cfg,
    )
    esp_gen2 = crear_especialistas(cliente_oos, registro, cfg)["general"]
    ruta_oos = Ruta(
        especialista="general",
        confianza=0.97,
        motivo="Consulta matemática",
        tipo_operacion="fuera_de_alcance",
    )
    pres2, traza2 = _traza_y_presupuesto(cfg)
    res_oos = esp_gen2.atender(
        "Resuelve 2x + 3 = 7",
        ruta=ruta_oos,
        presupuesto=pres2,
        traza=traza2,
        indicacion_extra=INDICACION_FUERA_DE_ALCANCE,
    )
    assert res_oos.estado_tool_use == "ok"
    assert cliente_oos.llamadas[0]["herramientas"] is None


def test_especialista_fallo_controlado_del_clasificador(servicio_sin_modelo, db_temporal):
    cfg = ConfigAgente()
    cliente = ClienteGuion(
        [
            respuesta_herramienta("clasificar_resena", {"texto": "Llegó roto"}, "c_err"),
            respuesta_texto("Parece negativa con 90 %."),
        ],
        config=cfg,
    )
    registro = crear_registro_herramientas(servicio_sin_modelo, ruta_db=db_temporal)
    esp = crear_especialistas(cliente, registro, cfg)["atencion_cliente"]
    ruta = Ruta(
        especialista="atencion_cliente",
        confianza=0.95,
        motivo="Respuesta al cliente",
        requiere_clasificacion=True,
        tipo_operacion="clasificacion_individual",
    )
    pres, traza = _traza_y_presupuesto(cfg)
    res = esp.atender("Responde a: Llegó roto", ruta=ruta, presupuesto=pres, traza=traza)

    assert res.estado_tool_use == "error_herramienta"
    assert res.clasificaciones == []
    assert res.borrador_respuesta_cliente is None
    assert "90 %" not in res.respuesta
