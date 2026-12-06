"""Pruebas unitarias y de integración real (sin red) para `agente/herramientas.py`.

Utiliza el modelo entrenado real (`artifacts/modelo_sentimientos.joblib`) vía `ServicioModelo`
y bases SQLite temporales para verificar que las herramientas reutilizan fielmente el
proyecto base sin inventar clasificaciones ni modificar datos existentes.
"""

from __future__ import annotations

import dataclasses
import sqlite3

import pytest
from google.genai import types

from agente.herramientas import (
    MAX_REGISTROS_HISTORIAL_AGENTE,
    MAX_RESENAS_LOTE_AGENTE,
    crear_registro_herramientas,
)
from api.esquemas import MAX_CARACTERES, MAX_TEXTOS_POR_LOTE
from api.servicio import ServicioModelo
from db.database import guardar_prediccion, inicializar_bd, obtener_conexion
from src.models.config import load_config


@pytest.fixture(scope="module")
def servicio_real() -> ServicioModelo:
    """Carga una sola vez el modelo entrenado original (`artifacts/modelo_sentimientos.joblib`)."""
    srv = ServicioModelo()
    srv.cargar()
    assert srv.listo is True, f"El modelo original no cargó: {srv.error_carga}"
    return srv


@pytest.fixture()
def servicio_no_disponible(tmp_path) -> ServicioModelo:
    """Instancia de `ServicioModelo` sin artefacto cargado para simular fallo controlado."""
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
    ruta = tmp_path / "historial_test.db"
    inicializar_bd(ruta)
    return ruta


# --------------------------------------------------------------------------- #
# 1. Registro de herramientas y declaraciones Gemini
# --------------------------------------------------------------------------- #
def test_registro_correcto_y_declaraciones_compatibles_con_gemini(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    assert set(registro.nombres()) == {
        "clasificar_resena",
        "clasificar_lote_resenas",
        "consultar_historial_resenas",
    }

    declaraciones = registro.declaraciones_gemini()
    assert len(declaraciones) == 3
    for decl in declaraciones:
        assert decl.nombre
        assert decl.descripcion
        fd = decl.a_function_declaration()
        assert isinstance(fd, types.FunctionDeclaration)
        assert fd.name == decl.nombre
        assert fd.parameters_json_schema is not None


def test_herramienta_inexistente_y_herramienta_no_autorizada(servicio_real, db_temporal):
    registro_completo = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    res_inexistente = registro_completo.ejecutar("borrar_todo", {"tabla": "predicciones"})
    assert res_inexistente.es_error is True
    assert res_inexistente.estado == "herramienta_no_autorizada"
    assert res_inexistente.codigo_error == "HERRAMIENTA_INEXISTENTE"

    registro_restringido = registro_completo.subconjunto(["clasificar_resena"])
    assert registro_restringido.nombres() == ["clasificar_resena"]
    assert "consultar_historial_resenas" not in registro_restringido

    res_no_autorizada = registro_restringido.ejecutar("consultar_historial_resenas", {"limite": 5})
    assert res_no_autorizada.es_error is True
    assert res_no_autorizada.estado == "herramienta_no_autorizada"
    assert res_no_autorizada.codigo_error == "HERRAMIENTA_NO_AUTORIZADA"


def test_validacion_esquemas_y_argumentos_incorrectos(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    # Argumentos no dict
    r1 = registro.ejecutar("clasificar_resena", ["no-es-dict"])
    assert r1.es_error and r1.estado == "error_validacion"

    # Campo obligatorio faltante
    r2 = registro.ejecutar("clasificar_resena", {})
    assert r2.es_error and r2.estado == "error_validacion" and r2.codigo_error == "ARGUMENTOS_INVALIDOS"

    # Campo extra prohibido (extra="forbid")
    r3 = registro.ejecutar(
        "clasificar_resena", {"texto": "Excelente producto", "sql": "DROP TABLE predicciones"}
    )
    assert r3.es_error and r3.estado == "error_validacion"


# --------------------------------------------------------------------------- #
# 2. Herramienta 1: clasificar_resena (con el modelo entrenado REAL)
# --------------------------------------------------------------------------- #
def test_clasificar_resena_positiva_y_negativa_coinciden_con_servicio_original(
    servicio_real, db_temporal, monkeypatch
):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    llamadas_reales = []
    predecir_original = servicio_real.predecir

    def espia_predecir(texto: str):
        llamadas_reales.append(texto)
        return predecir_original(texto)

    monkeypatch.setattr(servicio_real, "predecir", espia_predecir)

    texto_pos = "Excelente producto, llegó rápido y la calidad es perfecta, lo recomiendo mucho."
    esperado_pos = predecir_original(texto_pos)
    res_pos = registro.ejecutar("clasificar_resena", {"texto": texto_pos})

    assert res_pos.es_error is False
    assert res_pos.estado == "exitosa"
    assert res_pos.datos["sentimiento"] == "positivo" == esperado_pos["sentimiento"]
    assert res_pos.datos["confianza"] == esperado_pos["confianza"]
    assert res_pos.datos["probabilidades"] == esperado_pos["probabilidades"]
    assert res_pos.datos["terminos_clave"] == esperado_pos["terminos_clave"]

    texto_neg = "El producto llegó roto, pésima calidad y el vendedor nunca respondió."
    esperado_neg = predecir_original(texto_neg)
    res_neg = registro.ejecutar("clasificar_resena", {"texto": texto_neg})

    assert res_neg.es_error is False
    assert res_neg.estado == "exitosa"
    assert res_neg.datos["sentimiento"] == "negativo" == esperado_neg["sentimiento"]
    assert res_neg.datos["confianza"] == esperado_neg["confianza"]
    assert res_neg.datos["probabilidades"] == esperado_neg["probabilidades"]
    assert llamadas_reales == [texto_pos, texto_neg]


@pytest.mark.parametrize("texto_invalido", ["", "   \n\t  "])
def test_clasificar_resena_rechaza_texto_vacio(servicio_real, db_temporal, texto_invalido):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    res = registro.ejecutar("clasificar_resena", {"texto": texto_invalido})
    assert res.es_error is True
    assert res.estado == "error_validacion"


def test_clasificar_resena_rechaza_texto_demasiado_largo_y_sin_contenido(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    res_largo = registro.ejecutar("clasificar_resena", {"texto": "a" * (MAX_CARACTERES + 1)})
    assert res_largo.es_error is True
    assert res_largo.estado == "error_validacion"

    res_sin_palabras = registro.ejecutar("clasificar_resena", {"texto": "!!! 12345 ???"})
    assert res_sin_palabras.es_error is True
    assert res_sin_palabras.estado == "error_validacion"
    assert res_sin_palabras.codigo_error == "TEXTO_SIN_CONTENIDO"


def test_clasificar_resena_fallo_controlado_del_modelo(servicio_no_disponible, db_temporal):
    registro = crear_registro_herramientas(servicio_no_disponible, ruta_db=db_temporal)
    res = registro.ejecutar("clasificar_resena", {"texto": "El pedido llegó roto."})

    assert res.es_error is True
    assert res.estado == "error_modelo"
    assert res.codigo_error == "MODELO_NO_DISPONIBLE"
    assert "sentimiento" not in res.datos


# --------------------------------------------------------------------------- #
# 3. Herramienta 2: clasificar_lote_resenas (con modelo REAL y stats Python)
# --------------------------------------------------------------------------- #
def test_clasificar_lote_valido_calcula_estadisticas_deterministas(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    textos = [
        "Excelente producto, funciona perfecto y llegó rápido.",
        "El pedido llegó roto, pésima calidad y no sirve.",
        "Muy buena atención, me encantó la compra.",
    ]

    res = registro.ejecutar("clasificar_lote_resenas", {"textos": textos})
    assert res.es_error is False
    assert res.estado == "exitosa"
    datos = res.datos

    assert datos["total_recibidas"] == 3
    assert datos["total_procesadas"] == 3
    assert datos["total_omitidas"] == 0
    assert datos["omitidas"] == []

    # Solo clases reales del modelo original (nunca inventa 'neutro').
    assert set(datos["conteos_por_sentimiento"]) == {"positivo", "negativo"}
    assert "neutro" not in datos["conteos_por_sentimiento"]
    assert datos["conteos_por_sentimiento"] == {"positivo": 2, "negativo": 1}
    assert datos["porcentajes_por_sentimiento"]["positivo"] == 66.67
    assert datos["porcentajes_por_sentimiento"]["negativo"] == 33.33

    # Verificar confianza media exacta contra las predicciones individuales reales.
    confianzas = [item["confianza"] for item in datos["resultados"]]
    assert datos["confianza_media"] == round(sum(confianzas) / len(confianzas), 4)


def test_clasificar_lote_con_resenas_invalidas_devuelve_parcial(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    textos = [
        "Excelente compra, muy recomendado.",
        "   ",
        "!!! 999 ???",
        "Pésimo, llegó dañado y no funciona.",
    ]

    res = registro.ejecutar("clasificar_lote_resenas", {"textos": textos})
    assert res.es_error is False
    assert res.estado == "parcial"
    datos = res.datos

    assert datos["total_recibidas"] == 4
    assert datos["total_procesadas"] == 2
    assert datos["total_omitidas"] == 2
    assert len(datos["resultados"]) == 2
    assert [o["indice"] for o in datos["omitidas"]] == [2, 3]
    assert datos["conteos_por_sentimiento"] == {"positivo": 1, "negativo": 1}
    assert datos["porcentajes_por_sentimiento"] == {"positivo": 50.0, "negativo": 50.0}


def test_clasificar_lote_todas_invalidas_no_se_confunde_con_fallo_global(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    res = registro.ejecutar("clasificar_lote_resenas", {"textos": ["   ", "!!! 123 ???"]})

    assert res.es_error is True
    assert res.estado == "error_validacion"
    assert res.codigo_error == "LOTE_SIN_TEXTOS_PROCESABLES"
    assert res.datos["total_procesadas"] == 0
    assert res.datos["total_omitidas"] == 2


def test_clasificar_lote_vacio_y_superior_a_50_rechazados_sin_alterar_endpoint_base(
    servicio_real, db_temporal
):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    # Confirmar que el límite original del primer parcial sigue intacto.
    assert MAX_RESENAS_LOTE_AGENTE == 50
    assert MAX_TEXTOS_POR_LOTE == 500

    res_vacio = registro.ejecutar("clasificar_lote_resenas", {"textos": []})
    assert res_vacio.es_error is True and res_vacio.estado == "error_validacion"

    res_exceso = registro.ejecutar(
        "clasificar_lote_resenas", {"textos": ["Buen producto"] * (MAX_RESENAS_LOTE_AGENTE + 1)}
    )
    assert res_exceso.es_error is True and res_exceso.estado == "error_validacion"


def test_clasificar_lote_fallo_global_del_modelo(servicio_no_disponible, db_temporal):
    registro = crear_registro_herramientas(servicio_no_disponible, ruta_db=db_temporal)
    res = registro.ejecutar(
        "clasificar_lote_resenas", {"textos": ["Excelente producto", "Llegó roto"]}
    )
    assert res.es_error is True
    assert res.estado == "error_modelo"
    assert res.codigo_error == "MODELO_NO_DISPONIBLE"


# --------------------------------------------------------------------------- #
# 4. Herramienta 3: consultar_historial_resenas (solo lectura sobre SQLite)
# --------------------------------------------------------------------------- #
def test_consultar_historial_vacio(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    res = registro.ejecutar("consultar_historial_resenas", {"limite": 5})

    assert res.es_error is False
    assert res.estado == "sin_datos"
    assert res.datos["total_registros"] == 0
    assert res.datos["registros"] == []
    assert res.datos["son_predicciones_historicas"] is True


def test_consultar_historial_con_registros_y_solo_lectura(servicio_real, db_temporal):
    guardar_prediccion("Excelente compra", "positivo", 0.96, 0.96, 0.04, ruta_db=db_temporal)
    guardar_prediccion("Llegó roto", "negativo", 0.94, 0.06, 0.94, ruta_db=db_temporal)
    guardar_prediccion("Muy buena calidad", "positivo", 0.91, 0.91, 0.09, ruta_db=db_temporal)

    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)
    res = registro.ejecutar("consultar_historial_resenas", {"limite": 2})

    assert res.es_error is False
    assert res.estado == "exitosa"
    assert res.datos["origen"] == "historial_sqlite"
    assert res.datos["son_predicciones_historicas"] is True
    assert res.datos["total_registros"] == 2
    assert len(res.datos["registros"]) == 2
    # Orden DESC en db/database.py (más reciente primero).
    assert res.datos["registros"][0]["texto"] == "Muy buena calidad"

    # Verificar que es estrictamente solo lectura (las 3 filas y feedback=NULL permanecen intactos).
    with obtener_conexion(db_temporal) as conn:
        filas = conn.execute("SELECT id, feedback FROM predicciones").fetchall()
    assert len(filas) == 3
    assert all(f["feedback"] is None for f in filas)


def test_consultar_historial_respeta_limite_maximo_de_50(servicio_real, db_temporal):
    registro = crear_registro_herramientas(servicio_real, ruta_db=db_temporal)

    res_exceso = registro.ejecutar(
        "consultar_historial_resenas", {"limite": MAX_REGISTROS_HISTORIAL_AGENTE + 1}
    )
    assert res_exceso.es_error is True and res_exceso.estado == "error_validacion"

    res_cero = registro.ejecutar("consultar_historial_resenas", {"limite": 0})
    assert res_cero.es_error is True and res_cero.estado == "error_validacion"


def test_consultar_historial_error_controlado_de_base_de_datos(servicio_real, tmp_path):
    # Caso 1: archivo corrupto no-SQLite.
    db_corrupta = tmp_path / "corrupta.db"
    db_corrupta.write_bytes(b"esto no es una base sqlite valida")
    registro_corrupto = crear_registro_herramientas(servicio_real, ruta_db=db_corrupta)
    res1 = registro_corrupto.ejecutar("consultar_historial_resenas", {"limite": 5})
    assert res1.es_error is True
    assert res1.estado == "error_base_datos"
    assert res1.codigo_error == "ERROR_BASE_DATOS"

    # Caso 2: error operacional lanzado desde el proveedor de lectura.
    def fallo_bd(_limite: int):
        raise sqlite3.OperationalError("database is locked")

    registro_fallo = crear_registro_herramientas(servicio_real, obtener_historial_fn=fallo_bd)
    res2 = registro_fallo.ejecutar("consultar_historial_resenas", {"limite": 5})
    assert res2.es_error is True
    assert res2.estado == "error_base_datos"
    assert "locked" in (res2.mensaje_error or "")
