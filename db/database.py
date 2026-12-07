"""Módulo de base de datos local SQLite para historial de predicciones, feedback y trazas del agente.

Permite:
- Almacenar las reseñas analizadas y el feedback del primer parcial (tabla `predicciones`).
- Persistir y consultar en modo solo lectura las ejecuciones y trazas sanitizadas de
  CritiqAI Agent (tabla `ejecuciones_agente`), sin modificar ni reemplazar los datos previos.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, List, Optional, Sequence

RUTA_DB_DEFAULT = Path(__file__).resolve().parents[1] / "data" / "historial.db"

_PATRON_CLAVE_GOOGLE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")
_PATRON_PARAMETRO_KEY = re.compile(r"(?i)([?&](?:api_)?key=)[^&\s\"']+")
_PATRON_CABECERA_KEY = re.compile(r"(?i)(x-goog-api-key\s*[:=]\s*)[^\s,;\"']+")
_PATRON_BEARER = re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;\"']+")


def _sanitizar_secreto(texto: str, secretos: Sequence[Optional[str]] = ()) -> str:
    limpio = str(texto or "")
    for secreto in secretos:
        if secreto:
            valor = secreto.strip()
            if valor:
                limpio = limpio.replace(valor, "[REDACTADO]")
    limpio = _PATRON_CLAVE_GOOGLE.sub("[REDACTADO]", limpio)
    limpio = _PATRON_PARAMETRO_KEY.sub(r"\1[REDACTADO]", limpio)
    limpio = _PATRON_CABECERA_KEY.sub(r"\1[REDACTADO]", limpio)
    limpio = _PATRON_BEARER.sub(r"\1[REDACTADO]", limpio)
    return limpio

MAX_LIMIT_LOGS_AGENTE = 100
MAX_CHARS_CAMPO_TEXTO_BD = 16_000
MAX_CHARS_JSON_BD = 120_000
_CLAVES_PROHIBIDAS_TRAZA = {"thought_signature", "thought", "api_key", "authorization", "x-goog-api-key"}


class ErrorPersistenciaAgente(RuntimeError):
    """Error controlado al persistir o consultar ejecuciones del agente en SQLite."""


class ErrorEjecucionDuplicada(ErrorPersistenciaAgente):
    """Se intentó almacenar una ejecución con un `id_ejecucion` ya existente."""


def obtener_conexion(ruta_db: Optional[Path] = None) -> sqlite3.Connection:
    """Abre conexión con la base de datos SQLite con timeout y busy_timeout seguros."""
    ruta = ruta_db or RUTA_DB_DEFAULT
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(ruta), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


def inicializar_bd_agente(ruta_db: Optional[Path] = None) -> None:
    """Crea de forma idempotente la tabla `ejecuciones_agente` y sus índices."""
    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ejecuciones_agente (
                        id_ejecucion TEXT PRIMARY KEY,
                        fecha_inicio TEXT NOT NULL,
                        fecha_fin TEXT NOT NULL,
                        estado TEXT NOT NULL,
                        solicitud TEXT NOT NULL,
                        especialista TEXT NOT NULL,
                        confianza_router REAL,
                        motivo_router TEXT,
                        respuesta TEXT NOT NULL,
                        borrador_respuesta_cliente TEXT,
                        herramientas_ejecutadas_json TEXT NOT NULL,
                        clasificaciones_json TEXT NOT NULL,
                        estadisticas_json TEXT,
                        registros_historial_json TEXT NOT NULL,
                        errores_json TEXT NOT NULL,
                        traza_json TEXT NOT NULL,
                        llamadas_llm INTEGER NOT NULL DEFAULT 0,
                        llamadas_router INTEGER NOT NULL DEFAULT 0,
                        herramientas_solicitadas INTEGER NOT NULL DEFAULT 0,
                        herramientas_ejecutadas INTEGER NOT NULL DEFAULT 0,
                        tokens_entrada INTEGER NOT NULL DEFAULT 0,
                        tokens_salida INTEGER NOT NULL DEFAULT 0,
                        duracion_ms REAL NOT NULL DEFAULT 0.0
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_ejecuciones_agente_fecha_inicio
                    ON ejecuciones_agente (fecha_inicio DESC);
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_ejecuciones_agente_estado
                    ON ejecuciones_agente (estado);
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_ejecuciones_agente_especialista
                    ON ejecuciones_agente (especialista);
                    """
                )
    except Exception as exc:
        raise ErrorPersistenciaAgente(
            f"No se pudo inicializar la tabla ejecuciones_agente en SQLite: {exc}"
        ) from exc


def inicializar_bd(ruta_db: Optional[Path] = None) -> None:
    """Crea las tablas de predicciones (primer parcial) y ejecuciones del agente si no existen."""
    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS predicciones (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        fecha TEXT NOT NULL,
                        texto TEXT NOT NULL,
                        sentimiento TEXT NOT NULL,
                        confianza REAL NOT NULL,
                        prob_positivo REAL NOT NULL,
                        prob_negativo REAL NOT NULL,
                        feedback INTEGER DEFAULT NULL
                    );
                    """
                )
    except Exception as e:
        print(f"[DB Warning] Error inicializando tabla predicciones en SQLite: {e}")

    try:
        inicializar_bd_agente(ruta_db)
    except ErrorPersistenciaAgente as e:
        print(f"[DB Warning] {e}")


# --------------------------------------------------------------------------- #
# Operaciones del primer parcial (conservadas sin cambios de contrato)
# --------------------------------------------------------------------------- #
def guardar_prediccion(
    texto: str,
    sentimiento: str,
    confianza: float,
    prob_positivo: float,
    prob_negativo: float,
    ruta_db: Optional[Path] = None,
) -> Optional[int]:
    """Guarda una predicción en SQLite y devuelve su ID autogenerado."""
    try:
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with closing(obtener_conexion(ruta_db)) as conn:
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO predicciones (fecha, texto, sentimiento, confianza, prob_positivo, prob_negativo)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (fecha_actual, texto, sentimiento, confianza, prob_positivo, prob_negativo),
                )
                return cur.lastrowid
    except Exception as e:
        print(f"[DB Warning] No se pudo guardar la predicción: {e}")
        return None


def registrar_feedback(id_prediccion: int, es_correcto: bool, ruta_db: Optional[Path] = None) -> bool:
    """Actualiza si la predicción fue acertada (1) o errónea (0)."""
    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            with conn:
                valor = 1 if es_correcto else 0
                cur = conn.execute(
                    "UPDATE predicciones SET feedback = ? WHERE id = ?",
                    (valor, id_prediccion),
                )
                return cur.rowcount > 0
    except Exception as e:
        print(f"[DB Warning] No se pudo registrar feedback: {e}")
        return False


def obtener_historial(limite: int = 50, ruta_db: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Devuelve las últimas predicciones almacenadas ordenadas de más reciente a más antigua."""
    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            cur = conn.execute(
                """
                SELECT id, fecha, texto, sentimiento, confianza, prob_positivo, prob_negativo, feedback
                FROM predicciones
                ORDER BY id DESC
                LIMIT ?
                """,
                (limite,),
            )
            filas = cur.fetchall()
            return [dict(f) for f in filas]
    except Exception as e:
        print(f"[DB Warning] Error consultando historial: {e}")
        return []


def limpiar_historial(ruta_db: Optional[Path] = None) -> bool:
    """Elimina todos los registros de la tabla de predicciones."""
    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            with conn:
                conn.execute("DELETE FROM predicciones")
                return True
    except Exception as e:
        print(f"[DB Warning] Error limpiando historial: {e}")
        return False


# --------------------------------------------------------------------------- #
# Persistencia de ejecuciones y trazas del agente (Fase 5)
# --------------------------------------------------------------------------- #
def _utc_ahora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _limpiar_texto_bd(texto: Optional[str], secretos: Sequence[Optional[str]]) -> Optional[str]:
    if texto is None:
        return None
    limpio = _sanitizar_secreto(str(texto), secretos=secretos)
    if len(limpio) > MAX_CHARS_CAMPO_TEXTO_BD:
        return limpio[:MAX_CHARS_CAMPO_TEXTO_BD] + " …[truncado]"
    return limpio


def _limpiar_estructura_bd(valor: Any, secretos: Sequence[Optional[str]]) -> Any:
    if isinstance(valor, str):
        return _limpiar_texto_bd(valor, secretos)
    if isinstance(valor, dict):
        return {
            str(k): _limpiar_estructura_bd(v, secretos)
            for k, v in valor.items()
            if str(k).lower() not in _CLAVES_PROHIBIDAS_TRAZA
        }
    if isinstance(valor, (list, tuple)):
        return [_limpiar_estructura_bd(v, secretos) for v in valor]
    return valor


def _serializar_json_acotado(valor: Any, secretos: Sequence[Optional[str]]) -> str:
    limpio = _limpiar_estructura_bd(valor, secretos)
    serializado = json.dumps(limpio, ensure_ascii=False, default=str)
    if len(serializado) > MAX_CHARS_JSON_BD:
        resumen = {
            "truncado": True,
            "longitud_original": len(serializado),
            "vista_previa": serializado[:4000],
        }
        return json.dumps(resumen, ensure_ascii=False)
    return serializado


def guardar_ejecucion_agente(
    respuesta_agente: Dict[str, Any],
    *,
    fecha_inicio: Optional[str] = None,
    fecha_fin: Optional[str] = None,
    secretos: Sequence[Optional[str]] = (),
    ruta_db: Optional[Path] = None,
) -> str:
    """Persiste de forma atómica una ejecución del agente en `ejecuciones_agente`.

    Lanza `ErrorEjecucionDuplicada` si el `id_ejecucion` ya existe y
    `ErrorPersistenciaAgente` ante cualquier otro fallo de SQLite (nunca lo oculta).
    """
    id_ejecucion = str(respuesta_agente.get("id_ejecucion") or "").strip()
    if not id_ejecucion:
        raise ErrorPersistenciaAgente("No se puede persistir una ejecución sin id_ejecucion.")

    traza = respuesta_agente.get("traza") or {}
    metricas = respuesta_agente.get("metricas_ejecucion") or {}

    inicio_iso = fecha_inicio or str(traza.get("timestamp_utc") or _utc_ahora_iso())
    fin_iso = fecha_fin or _utc_ahora_iso()

    estado = str(respuesta_agente.get("estado") or "desconocido")
    solicitud = _limpiar_texto_bd(str(respuesta_agente.get("solicitud") or ""), secretos) or ""
    especialista = str(respuesta_agente.get("especialista") or "ninguno")
    confianza_router = respuesta_agente.get("confianza_router")
    motivo_router = _limpiar_texto_bd(respuesta_agente.get("motivo_router"), secretos)
    respuesta_txt = _limpiar_texto_bd(str(respuesta_agente.get("respuesta") or ""), secretos) or ""
    borrador = _limpiar_texto_bd(respuesta_agente.get("borrador_respuesta_cliente"), secretos)

    herramientas_json = _serializar_json_acotado(
        respuesta_agente.get("herramientas_ejecutadas") or [], secretos
    )
    clasificaciones_json = _serializar_json_acotado(
        respuesta_agente.get("clasificaciones") or [], secretos
    )
    estadisticas = respuesta_agente.get("estadisticas")
    estadisticas_json = (
        _serializar_json_acotado(estadisticas, secretos) if estadisticas is not None else None
    )
    registros_hist_json = _serializar_json_acotado(
        respuesta_agente.get("registros_historial") or [], secretos
    )
    errores_json = _serializar_json_acotado(respuesta_agente.get("errores") or [], secretos)
    traza_json = _serializar_json_acotado(traza, secretos)

    llamadas_llm = int(metricas.get("llamadas_llm", traza.get("llamadas_llm", 0)) or 0)
    llamadas_router = int(metricas.get("llamadas_router", traza.get("llamadas_router", 0)) or 0)
    herr_solicitadas = int(
        metricas.get(
            "solicitudes_herramienta_recibidas",
            traza.get("solicitudes_herramienta_recibidas", 0),
        )
        or 0
    )
    herr_ejecutadas = int(
        metricas.get(
            "llamadas_herramienta_ejecutadas",
            traza.get("llamadas_herramienta_ejecutadas", 0),
        )
        or 0
    )
    tokens_entrada = int(metricas.get("tokens_entrada", traza.get("tokens_entrada", 0)) or 0)
    tokens_salida = int(metricas.get("tokens_salida", traza.get("tokens_salida", 0)) or 0)
    duracion_ms = float(metricas.get("duracion_total_ms", traza.get("duracion_total_ms", 0.0)) or 0.0)

    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO ejecuciones_agente (
                        id_ejecucion, fecha_inicio, fecha_fin, estado, solicitud, especialista,
                        confianza_router, motivo_router, respuesta, borrador_respuesta_cliente,
                        herramientas_ejecutadas_json, clasificaciones_json, estadisticas_json,
                        registros_historial_json, errores_json, traza_json,
                        llamadas_llm, llamadas_router, herramientas_solicitadas,
                        herramientas_ejecutadas, tokens_entrada, tokens_salida, duracion_ms
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        id_ejecucion,
                        inicio_iso,
                        fin_iso,
                        estado,
                        solicitud,
                        especialista,
                        confianza_router,
                        motivo_router,
                        respuesta_txt,
                        borrador,
                        herramientas_json,
                        clasificaciones_json,
                        estadisticas_json,
                        registros_hist_json,
                        errores_json,
                        traza_json,
                        llamadas_llm,
                        llamadas_router,
                        herr_solicitadas,
                        herr_ejecutadas,
                        tokens_entrada,
                        tokens_salida,
                        round(duracion_ms, 2),
                    ),
                )
        return id_ejecucion
    except sqlite3.IntegrityError as exc:
        raise ErrorEjecucionDuplicada(
            f"Ya existe una ejecución registrada con id_ejecucion='{id_ejecucion}'."
        ) from exc
    except Exception as exc:
        raise ErrorPersistenciaAgente(
            f"No se pudo guardar la ejecución '{id_ejecucion}' en SQLite: {exc}"
        ) from exc


def _decodificar_json_seguro(crudo: Optional[str], defecto: Any) -> Any:
    if not crudo:
        return defecto
    try:
        return json.loads(crudo)
    except json.JSONDecodeError:
        return defecto


def listar_ejecuciones_agente(
    *,
    limit: int = 20,
    offset: int = 0,
    estado: Optional[str] = None,
    especialista: Optional[str] = None,
    ruta_db: Optional[Path] = None,
) -> Dict[str, Any]:
    """Consulta paginada de solo lectura de resúmenes (sin cargar `traza_json` completo)."""
    if not 1 <= limit <= MAX_LIMIT_LOGS_AGENTE:
        raise ValueError(f"limit debe estar entre 1 y {MAX_LIMIT_LOGS_AGENTE}.")
    if offset < 0:
        raise ValueError("offset no puede ser negativo.")

    condiciones: List[str] = []
    parametros: List[Any] = []
    if estado is not None:
        condiciones.append("estado = ?")
        parametros.append(estado)
    if especialista is not None:
        condiciones.append("especialista = ?")
        parametros.append(especialista)

    clausula_where = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""

    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) AS total FROM ejecuciones_agente {clausula_where}",
                    tuple(parametros),
                ).fetchone()["total"]
            )
            filas = conn.execute(
                f"""
                SELECT
                    id_ejecucion, fecha_inicio, fecha_fin, estado, solicitud, especialista,
                    confianza_router, motivo_router, herramientas_ejecutadas_json, errores_json,
                    llamadas_llm, llamadas_router, herramientas_solicitadas,
                    herramientas_ejecutadas, tokens_entrada, tokens_salida, duracion_ms
                FROM ejecuciones_agente
                {clausula_where}
                ORDER BY fecha_inicio DESC, rowid DESC
                LIMIT ? OFFSET ?
                """,
                (*parametros, limit, offset),
            ).fetchall()

        items: List[Dict[str, Any]] = []
        for f in filas:
            errores = _decodificar_json_seguro(f["errores_json"], [])
            items.append(
                {
                    "id_ejecucion": f["id_ejecucion"],
                    "fecha_inicio": f["fecha_inicio"],
                    "fecha_fin": f["fecha_fin"],
                    "estado": f["estado"],
                    "solicitud": f["solicitud"],
                    "especialista": f["especialista"],
                    "confianza_router": f["confianza_router"],
                    "motivo_router": f["motivo_router"],
                    "herramientas_ejecutadas": _decodificar_json_seguro(
                        f["herramientas_ejecutadas_json"], []
                    ),
                    "llamadas_llm": f["llamadas_llm"],
                    "llamadas_router": f["llamadas_router"],
                    "herramientas_solicitadas": f["herramientas_solicitadas"],
                    "herramientas_ejecutadas_total": f["herramientas_ejecutadas"],
                    "tokens_entrada": f["tokens_entrada"],
                    "tokens_salida": f["tokens_salida"],
                    "duracion_ms": f["duracion_ms"],
                    "tiene_errores": bool(errores),
                }
            )
        return {"total": total, "limit": limit, "offset": offset, "items": items}
    except Exception as exc:
        raise ErrorPersistenciaAgente(
            f"No se pudo consultar el historial de ejecuciones del agente: {exc}"
        ) from exc


def obtener_ejecucion_agente(
    id_ejecucion: str,
    *,
    ruta_db: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Obtiene el detalle completo (incluyendo `traza`) de una ejecución específica."""
    try:
        with closing(obtener_conexion(ruta_db)) as conn:
            fila = conn.execute(
                """
                SELECT
                    id_ejecucion, fecha_inicio, fecha_fin, estado, solicitud, especialista,
                    confianza_router, motivo_router, respuesta, borrador_respuesta_cliente,
                    herramientas_ejecutadas_json, clasificaciones_json, estadisticas_json,
                    registros_historial_json, errores_json, traza_json,
                    llamadas_llm, llamadas_router, herramientas_solicitadas,
                    herramientas_ejecutadas, tokens_entrada, tokens_salida, duracion_ms
                FROM ejecuciones_agente
                WHERE id_ejecucion = ?
                """,
                (id_ejecucion,),
            ).fetchone()

        if fila is None:
            return None

        traza = _decodificar_json_seguro(fila["traza_json"], {})
        return {
            "id_ejecucion": fila["id_ejecucion"],
            "fecha_inicio": fila["fecha_inicio"],
            "fecha_fin": fila["fecha_fin"],
            "estado": fila["estado"],
            "solicitud": fila["solicitud"],
            "especialista": fila["especialista"],
            "confianza_router": fila["confianza_router"],
            "motivo_router": fila["motivo_router"],
            "respuesta": fila["respuesta"],
            "borrador_respuesta_cliente": fila["borrador_respuesta_cliente"],
            "herramientas_ejecutadas": _decodificar_json_seguro(
                fila["herramientas_ejecutadas_json"], []
            ),
            "clasificaciones": _decodificar_json_seguro(fila["clasificaciones_json"], []),
            "estadisticas": _decodificar_json_seguro(fila["estadisticas_json"], None),
            "registros_historial": _decodificar_json_seguro(
                fila["registros_historial_json"], []
            ),
            "errores": _decodificar_json_seguro(fila["errores_json"], []),
            "traza": traza,
            "metricas_ejecucion": {
                "llamadas_llm": fila["llamadas_llm"],
                "llamadas_router": fila["llamadas_router"],
                "herramientas_solicitadas": fila["herramientas_solicitadas"],
                "herramientas_ejecutadas": fila["herramientas_ejecutadas"],
                "tokens_entrada": fila["tokens_entrada"],
                "tokens_salida": fila["tokens_salida"],
                "duracion_ms": fila["duracion_ms"],
            },
        }
    except Exception as exc:
        raise ErrorPersistenciaAgente(
            f"No se pudo consultar el detalle de la ejecución '{id_ejecucion}': {exc}"
        ) from exc
