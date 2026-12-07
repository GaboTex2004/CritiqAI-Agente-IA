import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";
import {
  ESPECIALISTAS_INFO,
  ESTADOS_INFO,
  esEjecucionPruebaSintetica,
  formatearDuracion,
  formatearFecha,
  infoEstado,
  nombreEspecialista,
} from "./constantesAgente.js";
import { IconoRefrescar, IconoVolver } from "./IconosAgente.jsx";
import ResultadoAgente from "./ResultadoAgente.jsx";

const POR_PAGINA = 10;

export default function HistorialAgente({ filtros, onCambiarFiltros }) {
  const [listado, setListado] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");

  const [detalleId, setDetalleId] = useState(null);
  const [detalle, setDetalle] = useState(null);
  const [cargandoDetalle, setCargandoDetalle] = useState(false);
  const [errorDetalle, setErrorDetalle] = useState("");

  const { especialidad = "", estado = "", offset = 0 } = filtros;

  const cargarListado = useCallback(async () => {
    setCargando(true);
    setError("");
    try {
      const res = await api.listarEjecucionesAgente({
        limit: POR_PAGINA,
        offset,
        especialista: especialidad,
        estado,
      });
      setListado(res);
    } catch (err) {
      if (!err?.esAbortado) {
        setError(err.message || "No se pudo cargar el historial de ejecuciones.");
      }
    } finally {
      setCargando(false);
    }
  }, [offset, especialidad, estado]);

  useEffect(() => {
    if (!detalleId) {
      cargarListado();
    }
  }, [cargarListado, detalleId]);

  async function abrirDetalle(idEjecucion) {
    setDetalleId(idEjecucion);
    setDetalle(null);
    setErrorDetalle("");
    setCargandoDetalle(true);
    try {
      const res = await api.obtenerDetalleEjecucionAgente(idEjecucion);
      setDetalle(res);
    } catch (err) {
      if (!err?.esAbortado) {
        setErrorDetalle(err.message || "No se pudo consultar el detalle de la ejecución.");
      }
    } finally {
      setCargandoDetalle(false);
    }
  }

  function volverAlListado() {
    setDetalleId(null);
    setDetalle(null);
    setErrorDetalle("");
  }

  // Vista de detalle de una ejecución histórica (reutiliza ResultadoAgente sin llamar a Gemini)
  if (detalleId) {
    return (
      <section className="ag-historial-detalle" aria-label="Detalle de ejecución histórica">
        <div className="ag-detalle-barra">
          <button
            type="button"
            className="boton boton--secundario ag-btn-sm"
            onClick={volverAlListado}
          >
            <IconoVolver size={15} />
            <span>Volver al historial</span>
          </button>
          <span className="ag-texto-suave ag-texto-sm ag-mono">
            Ejecución {detalleId} · Lectura desde SQLite (sin nuevas llamadas a Gemini)
          </span>
        </div>

        {cargandoDetalle && (
          <div className="ag-panel ag-cargando-simple" role="status">
            <span className="ag-spinner" aria-hidden="true" />
            <span>Cargando traza completa de la ejecución…</span>
          </div>
        )}

        {errorDetalle && (
          <div className="aviso aviso--error" role="alert">
            {errorDetalle}
          </div>
        )}

        {detalle && <ResultadoAgente datos={detalle} esHistorico />}
      </section>
    );
  }

  const total = listado?.total ?? 0;
  const items = listado?.items ?? [];
  const paginaActual = Math.floor(offset / POR_PAGINA) + 1;
  const totalPaginas = Math.max(1, Math.ceil(total / POR_PAGINA));

  return (
    <section className="ag-historial" aria-label="Historial de ejecuciones del agente">
      <div className="ag-historial__cabecera">
        <div>
          <h3 className="ag-panel__titulo">Historial de ejecuciones del agente</h3>
          <p className="ag-texto-suave ag-texto-sm">
            Registro persistente de solo lectura en SQLite (<code>ejecuciones_agente</code>),
            independiente del historial de predicciones directas del primer parcial.
          </p>
        </div>
        <button
          type="button"
          className="boton boton--secundario ag-btn-sm"
          onClick={cargarListado}
          disabled={cargando}
        >
          <IconoRefrescar size={15} />
          <span>{cargando ? "Actualizando…" : "Actualizar"}</span>
        </button>
      </div>

      {/* Filtros soportados por el backend */}
      <div className="ag-filtros" role="region" aria-label="Filtros del historial">
        <div className="ag-filtro">
          <label htmlFor="ag-filtro-especialista">Especialista</label>
          <select
            id="ag-filtro-especialista"
            value={especialidad}
            onChange={(e) =>
              onCambiarFiltros({ ...filtros, especialidad: e.target.value, offset: 0 })
            }
          >
            <option value="">Todos los especialistas</option>
            {Object.keys(ESPECIALISTAS_INFO).map((clave) => (
              <option key={clave} value={clave}>
                {nombreEspecialista(clave)}
              </option>
            ))}
          </select>
        </div>

        <div className="ag-filtro">
          <label htmlFor="ag-filtro-estado">Estado</label>
          <select
            id="ag-filtro-estado"
            value={estado}
            onChange={(e) =>
              onCambiarFiltros({ ...filtros, estado: e.target.value, offset: 0 })
            }
          >
            <option value="">Todos los estados</option>
            {Object.entries(ESTADOS_INFO).map(([clave, info]) => (
              <option key={clave} value={clave}>
                {info.etiqueta}
              </option>
            ))}
          </select>
        </div>

        {(especialidad || estado) && (
          <button
            type="button"
            className="boton boton--secundario ag-btn-sm ag-filtros__limpiar"
            onClick={() => onCambiarFiltros({ especialidad: "", estado: "", offset: 0 })}
          >
            Limpiar filtros
          </button>
        )}
      </div>

      {error && (
        <div className="aviso aviso--error" role="alert">
          {error}
        </div>
      )}

      {cargando && !listado && (
        <div className="ag-panel ag-cargando-simple" role="status">
          <span className="ag-spinner" aria-hidden="true" />
          <span>Cargando ejecuciones registradas…</span>
        </div>
      )}

      {!cargando && !error && items.length === 0 && (
        <div className="historial__vacio">
          <p>No se encontraron ejecuciones del agente con los criterios actuales.</p>
          <p className="paso__ayuda">
            Realiza una nueva consulta desde la pestaña «Nueva consulta» o ajusta los filtros.
          </p>
        </div>
      )}

      {items.length > 0 && (
        <>
          <div className="tabla-envoltura">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col">Fecha</th>
                  <th scope="col">Solicitud</th>
                  <th scope="col">Especialista</th>
                  <th scope="col">Estado</th>
                  <th scope="col" className="num">Duración</th>
                  <th scope="col" className="num">Detalle</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const est = infoEstado(item.estado);
                  const esPrueba = esEjecucionPruebaSintetica(item);
                  return (
                    <tr key={item.id_ejecucion}>
                      <td className="tabla__fecha">{formatearFecha(item.fecha_inicio)}</td>
                      <td className="tabla__texto">
                        <span className="ag-historial__solicitud">{item.solicitud}</span>
                        {esPrueba && (
                          <span className="ag-pill ag-pill--sm ag-pill--neutro ag-ml-6">
                            Prueba técnica
                          </span>
                        )}
                      </td>
                      <td>{nombreEspecialista(item.especialista)}</td>
                      <td>
                        <span className={`ag-pill ag-pill--sm ag-pill--${est.tono}`}>
                          {est.etiqueta}
                        </span>
                      </td>
                      <td className="num">{formatearDuracion(item.duracion_ms)}</td>
                      <td className="num">
                        <button
                          type="button"
                          className="boton boton--secundario ag-btn-sm"
                          onClick={() => abrirDetalle(item.id_ejecucion)}
                        >
                          Ver detalle
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="ag-paginacion" role="navigation" aria-label="Paginación de ejecuciones">
            <span className="ag-texto-suave ag-texto-sm num">
              Mostrando {offset + 1}–{Math.min(offset + items.length, total)} de {total} · Página{" "}
              {paginaActual} de {totalPaginas}
            </span>
            <div className="ag-paginacion__botones">
              <button
                type="button"
                className="boton boton--secundario ag-btn-sm"
                disabled={cargando || offset === 0}
                onClick={() =>
                  onCambiarFiltros({ ...filtros, offset: Math.max(0, offset - POR_PAGINA) })
                }
              >
                Anterior
              </button>
              <button
                type="button"
                className="boton boton--secundario ag-btn-sm"
                disabled={cargando || offset + POR_PAGINA >= total}
                onClick={() => onCambiarFiltros({ ...filtros, offset: offset + POR_PAGINA })}
              >
                Siguiente
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
