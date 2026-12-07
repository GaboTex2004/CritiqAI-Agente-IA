"""Pruebas unitarias de persistencia de trazas en SQLite (`db/database.py`)."""

from __future__ import annotations

import pytest

from db.database import (
    ErrorEjecucionDuplicada,
    ErrorPersistenciaAgente,
    guardar_ejecucion_agente,
    guardar_prediccion,
    inicializar_bd,
    inicializar_bd_agente,
    listar_ejecuciones_agente,
    obtener_ejecucion_agente,
    obtener_historial,
)


def _muestra_ejecucion(
    id_ejecucion: str,
    *,
    estado: str = "ok",
    especialista: str = "analisis_individual",
    solicitud: str = "Analiza: Excelente producto",
    errores: list[str] | None = None,
    clasificaciones: list[dict] | None = None,
    traza_extra: dict | None = None,
) -> dict:
    traza = {
        "execution_id": id_ejecucion,
        "timestamp_utc": "2026-12-06T20:00:00Z",
        "modelo_router": "gemini-3.1-flash-lite",
        "modelo_llm": "gemini-3.1-flash-lite",
        "eventos": [{"orden": 1, "tipo": "inicio", "estado": "ok"}],
        **(traza_extra or {}),
    }
    return {
        "id_ejecucion": id_ejecucion,
        "estado": estado,
        "solicitud": solicitud,
        "especialista": especialista,
        "confianza_router": 0.95,
        "motivo_router": "Intención detectada",
        "respuesta": "Respuesta verificada.",
        "borrador_respuesta_cliente": "Borrador cliente" if especialista == "atencion_cliente" else None,
        "herramientas_ejecutadas": ["clasificar_resena"] if estado == "ok" else [],
        "clasificaciones": clasificaciones if clasificaciones is not None else [],
        "estadisticas": None,
        "registros_historial": [],
        "errores": errores or [],
        "traza": traza,
        "metricas_ejecucion": {
            "llamadas_llm": 3,
            "llamadas_router": 1,
            "solicitudes_herramienta_recibidas": 1,
            "llamadas_herramienta_ejecutadas": 1,
            "tokens_entrada": 210,
            "tokens_salida": 65,
            "duracion_total_ms": 420.5,
        },
    }


def test_creacion_idempotente_y_conservacion_de_predicciones(tmp_path):
    ruta_db = tmp_path / "test.db"
    inicializar_bd(ruta_db)
    pred_id = guardar_prediccion("Excelente producto", "positivo", 0.98, 0.98, 0.02, ruta_db=ruta_db)
    assert pred_id is not None

    # Llamar repetidamente a inicialización no falla ni borra predicciones.
    inicializar_bd(ruta_db)
    inicializar_bd_agente(ruta_db)

    guardar_ejecucion_agente(_muestra_ejecucion("ag-001"), ruta_db=ruta_db)

    hist = obtener_historial(limite=10, ruta_db=ruta_db)
    assert len(hist) == 1
    assert hist[0]["id"] == pred_id
    assert hist[0]["texto"] == "Excelente producto"


def test_insercion_consulta_detalle_y_prevencion_duplicados(tmp_path):
    ruta_db = tmp_path / "dup.db"
    inicializar_bd(ruta_db)

    datos = _muestra_ejecucion(
        "ag-dup-1",
        clasificaciones=[{"texto": "Muy bueno", "sentimiento": "positivo", "confianza": 0.97}],
    )
    assert guardar_ejecucion_agente(datos, ruta_db=ruta_db) == "ag-dup-1"

    detalle = obtener_ejecucion_agente("ag-dup-1", ruta_db=ruta_db)
    assert detalle is not None
    assert detalle["id_ejecucion"] == "ag-dup-1"
    assert detalle["estado"] == "ok"
    assert detalle["clasificaciones"][0]["sentimiento"] == "positivo"
    assert detalle["traza"]["execution_id"] == "ag-dup-1"
    assert detalle["metricas_ejecucion"]["llamadas_llm"] == 3

    # Duplicado con mismo id_ejecucion lanza ErrorEjecucionDuplicada.
    with pytest.raises(ErrorEjecucionDuplicada):
        guardar_ejecucion_agente(datos, ruta_db=ruta_db)

    # Identificador inexistente devuelve None.
    assert obtener_ejecucion_agente("ag-no-existe", ruta_db=ruta_db) is None


def test_paginacion_orden_descendente_filtros_y_historial_vacio(tmp_path):
    ruta_db = tmp_path / "pag.db"
    inicializar_bd(ruta_db)

    vacio = listar_ejecuciones_agente(ruta_db=ruta_db)
    assert vacio == {"total": 0, "limit": 20, "offset": 0, "items": []}

    guardar_ejecucion_agente(
        _muestra_ejecucion("ag-1", estado="ok", especialista="analisis_individual"),
        fecha_inicio="2026-12-06T10:00:00Z",
        fecha_fin="2026-12-06T10:00:02Z",
        ruta_db=ruta_db,
    )
    guardar_ejecucion_agente(
        _muestra_ejecucion("ag-2", estado="resultado_parcial", especialista="analisis_grupal"),
        fecha_inicio="2026-12-06T11:00:00Z",
        fecha_fin="2026-12-06T11:00:03Z",
        ruta_db=ruta_db,
    )
    guardar_ejecucion_agente(
        _muestra_ejecucion(
            "ag-3", estado="error_herramienta", especialista="atencion_cliente", errores=["Modelo caído"]
        ),
        fecha_inicio="2026-12-06T12:00:00Z",
        fecha_fin="2026-12-06T12:00:01Z",
        ruta_db=ruta_db,
    )

    # Orden descendente + paginación + resumen ligero sin traza completa.
    pag1 = listar_ejecuciones_agente(limit=2, offset=0, ruta_db=ruta_db)
    assert pag1["total"] == 3
    assert [i["id_ejecucion"] for i in pag1["items"]] == ["ag-3", "ag-2"]
    assert "traza" not in pag1["items"][0]
    assert pag1["items"][0]["tiene_errores"] is True

    pag2 = listar_ejecuciones_agente(limit=2, offset=2, ruta_db=ruta_db)
    assert [i["id_ejecucion"] for i in pag2["items"]] == ["ag-1"]

    # Filtros por estado y especialista.
    solo_parcial = listar_ejecuciones_agente(estado="resultado_parcial", ruta_db=ruta_db)
    assert solo_parcial["total"] == 1
    assert solo_parcial["items"][0]["id_ejecucion"] == "ag-2"

    solo_atc = listar_ejecuciones_agente(especialista="atencion_cliente", ruta_db=ruta_db)
    assert solo_atc["total"] == 1
    assert solo_atc["items"][0]["id_ejecucion"] == "ag-3"


def test_sanitizacion_secretos_y_exclusiones_al_persistir_y_sql_injection(tmp_path):
    ruta_db = tmp_path / "sec.db"
    inicializar_bd(ruta_db)
    secreto = "AIzaSySecretoNoPersistir987654321"

    datos = _muestra_ejecucion(
        "ag-sec-1",
        solicitud="'; DROP TABLE ejecuciones_agente; --",
        errores=[f"Fallo con key={secreto}"],
        traza_extra={
            "thought_signature": "firma-privada-sdk",
            "thought": "razonamiento privado interno",
            "api_key": secreto,
        },
    )
    guardar_ejecucion_agente(datos, secretos=(secreto,), ruta_db=ruta_db)

    # SQL injection en filtros y detalle no rompe ni altera la tabla.
    res_inj = listar_ejecuciones_agente(
        estado="' OR '1'='1", especialista="'; DROP TABLE predicciones;--", ruta_db=ruta_db
    )
    assert res_inj["total"] == 0
    assert obtener_ejecucion_agente("' OR '1'='1", ruta_db=ruta_db) is None

    detalle = obtener_ejecucion_agente("ag-sec-1", ruta_db=ruta_db)
    assert detalle is not None
    assert secreto not in str(detalle)
    assert "thought_signature" not in str(detalle["traza"])
    assert "razonamiento privado interno" not in str(detalle["traza"])
    assert "api_key" not in detalle["traza"]


def test_error_controlado_de_sqlite_no_se_oculta(tmp_path):
    db_corrupta = tmp_path / "corrupta.db"
    db_corrupta.write_bytes(b"archivo corrupto no sqlite")

    with pytest.raises(ErrorPersistenciaAgente):
        guardar_ejecucion_agente(_muestra_ejecucion("ag-err-db"), ruta_db=db_corrupta)

    with pytest.raises(ErrorPersistenciaAgente):
        listar_ejecuciones_agente(ruta_db=db_corrupta)

    with pytest.raises(ErrorPersistenciaAgente):
        obtener_ejecucion_agente("ag-err-db", ruta_db=db_corrupta)
