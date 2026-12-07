import { useState } from "react";
import { EVENTOS_META, formatearDuracion } from "./constantesAgente.js";
import { IconoChevron, IconoHerramienta, IconoRouter } from "./IconosAgente.jsx";

const ESTADOS_ERROR = new Set([
  "error",
  "error_llm",
  "error_router",
  "error_herramienta",
  "error_proveedor",
  "error_validacion",
  "error_modelo",
  "error_base_datos",
  "herramienta_no_autorizada",
]);

function claseEstadoEvento(tipo, estado) {
  if (
    tipo === "herramienta_rechazada" ||
    tipo === "herramienta_error" ||
    tipo === "error_proveedor" ||
    ESTADOS_ERROR.has(estado)
  ) {
    return "error";
  }
  if (
    tipo === "limite_alcanzado" ||
    estado === "limite_alcanzado" ||
    estado === "parcial" ||
    estado === "resultado_parcial" ||
    estado === "requiere_aclaracion"
  ) {
    return "aviso";
  }
  // Eventos de inicio o solicitud solo indican el arranque de una etapa, no su finalización.
  if (
    tipo === "inicio" ||
    tipo === "inicio_router" ||
    tipo === "inicio_especialista" ||
    tipo === "solicitud_herramienta"
  ) {
    return "neutro";
  }
  if (tipo === "herramienta_ejecutada" || estado === "ok" || estado === "exitosa") {
    return "ok";
  }
  return "neutro";
}

function etiquetaEstadoEvento(tipo, estado) {
  if (tipo === "inicio") return "Recibida";
  if (tipo === "solicitud_validada") return "Validada";
  if (tipo === "inicio_router") return "Iniciado";
  if (tipo === "inicio_especialista") return "Iniciado";
  if (tipo === "solicitud_herramienta") return "Solicitada";
  if (tipo === "herramienta_rechazada") return "Rechazada";
  if (tipo === "herramienta_error") return "Error controlado";
  if (tipo === "error_proveedor") {
    return estado === "error_router" ? "Error en el Router" : "Error proveedor";
  }
  if (tipo === "limite_alcanzado" || estado === "limite_alcanzado") return "Límite alcanzado";
  if (tipo === "fin") {
    if (ESTADOS_ERROR.has(estado)) return "Finalizada con error";
    if (estado === "resultado_parcial" || estado === "parcial") return "Parcial";
    if (estado === "requiere_aclaracion") return "Requiere aclaración";
    if (estado === "fuera_de_alcance") return "Fuera de alcance";
    if (estado === "sin_datos") return "Sin datos";
    if (estado === "ok") return "Completada";
  }
  if (estado === "parcial" || estado === "resultado_parcial") return "Parcial";
  if (estado === "sin_datos") return "Sin datos";
  if (estado === "ok" || estado === "exitosa") return "Completado";
  return estado || "Registrado";
}

// ---------------------------------------------------------------------------
// Panel expandible "Proceso del agente" (Patrón 7 + Patrón 1 cronológico real)
// ---------------------------------------------------------------------------
export function ProcesoAgente({ traza, herramientasEjecutadas = [], metricas = {}, abiertoInicial = false }) {
  const [abierto, setAbierto] = useState(abiertoInicial);

  const eventos = Array.isArray(traza?.eventos) ? traza.eventos : [];
  const autorizadas = Array.isArray(traza?.herramientas_autorizadas) ? traza.herramientas_autorizadas : [];
  const persistida = metricas?.traza_persistida;

  const routerIniciado = eventos.some((e) => e.tipo === "inicio_router");
  const routerDecidio = eventos.some(
    (e) =>
      (e.tipo === "resultado_router" || e.tipo === "especialista_seleccionado") &&
      e.estado === "ok"
  );
  const routerFallo =
    routerIniciado &&
    !routerDecidio &&
    eventos.some((e) => e.tipo === "error_proveedor" || e.tipo === "limite_alcanzado");
  const intervinoRouter = routerIniciado || routerDecidio;
  const intervinoToolUse = eventos.some((e) =>
    ["solicitud_herramienta", "herramienta_ejecutada", "herramienta_rechazada", "herramienta_error"].includes(
      e.tipo
    )
  );

  return (
    <section className="ag-panel ag-traza" aria-label="Proceso del agente">
      <button
        type="button"
        className="ag-traza__toggle"
        aria-expanded={abierto}
        onClick={() => setAbierto((v) => !v)}
      >
        <div className="ag-traza__toggle-izq">
          <div className="ag-traza__badges-patrones">
            {intervinoRouter && (
              <span className="ag-patron-chip ag-patron-chip--router">
                <IconoRouter size={14} />
                Patrón 7 — Router y especialistas
              </span>
            )}
            {routerFallo && (
              <span className="ag-pill ag-pill--sm ag-pill--neg">
                Router falló antes de seleccionar especialista
              </span>
            )}
            {intervinoToolUse && (
              <span className="ag-patron-chip ag-patron-chip--tool">
                <IconoHerramienta size={14} />
                Patrón 1 — Tool Use
              </span>
            )}
          </div>
          <span className="ag-traza__titulo">Proceso del agente</span>
          <span className="ag-traza__resumen">
            {eventos.length} evento(s) registrados ·{" "}
            {herramientasEjecutadas.length > 0
              ? `Herramientas: ${herramientasEjecutadas.join(", ")}`
              : "Sin herramientas ejecutadas"}
          </span>
        </div>
        <IconoChevron abierto={abierto} size={18} />
      </button>

      {abierto && (
        <div className="ag-traza__cuerpo">
          <div className="ag-traza__permisos">
            <span>
              <strong>Herramientas autorizadas para esta ruta:</strong>{" "}
              {autorizadas.length > 0 ? autorizadas.join(", ") : "Ninguna"}
            </span>
            {typeof persistida === "boolean" && (
              <span className={`ag-pill ${persistida ? "ag-pill--pos" : "ag-pill--neg"}`}>
                {persistida ? "Traza persistida en SQLite" : "La traza no pudo guardarse en SQLite"}
              </span>
            )}
          </div>

          {eventos.length === 0 ? (
            <p className="ag-texto-suave">No hay eventos cronológicos disponibles para esta ejecución.</p>
          ) : (
            <ol className="ag-timeline">
              {eventos.map((ev, idx) => {
                const meta = EVENTOS_META[ev.tipo] || { titulo: ev.tipo, patron: null };
                const tono = claseEstadoEvento(ev.tipo, ev.estado);
                const tieneDetalles = Boolean(
                  ev.argumentos || ev.resultado || ev.error || ev.detalle
                );

                return (
                  <li key={`${ev.orden ?? idx}-${ev.tipo}`} className={`ag-evento ag-evento--${tono}`}>
                    <div className="ag-evento__punto" aria-hidden="true">
                      {ev.orden ?? idx + 1}
                    </div>
                    <div className="ag-evento__contenido">
                      <div className="ag-evento__cabecera">
                        <div className="ag-evento__titulos">
                          <span className="ag-evento__nombre">{meta.titulo}</span>
                          {ev.herramienta && (
                            <code className="agente-inline-code">{ev.herramienta}</code>
                          )}
                          {meta.patron && (
                            <span
                              className={`ag-patron-chip ag-patron-chip--sm ag-patron-chip--${meta.clasePatron}`}
                            >
                              {meta.patron}
                            </span>
                          )}
                        </div>
                        <div className="ag-evento__meta">
                          <span className={`ag-pill ag-pill--sm ag-pill--${tono === "error" ? "neg" : tono === "ok" ? "pos" : tono}`}>
                            {etiquetaEstadoEvento(ev.tipo, ev.estado)}
                          </span>
                          {typeof ev.duracion_ms === "number" && ev.duracion_ms > 0 && (
                            <span className="ag-evento__duracion num">
                              {formatearDuracion(ev.duracion_ms)}
                            </span>
                          )}
                        </div>
                      </div>

                      {ev.error && (
                        <p className="ag-evento__error" role="alert">
                          {ev.error}
                        </p>
                      )}

                      {tieneDetalles && (
                        <details className="ag-evento__detalles">
                          <summary>Ver detalle del evento</summary>
                          <div className="ag-evento__json-wrap">
                            {ev.detalle && (
                              <p className="ag-evento__detalle-texto">{ev.detalle}</p>
                            )}
                            {ev.argumentos && (
                              <div>
                                <span className="ag-evento__sublabel">Argumentos validados:</span>
                                <pre className="ag-pre">
                                  {JSON.stringify(ev.argumentos, null, 2)}
                                </pre>
                              </div>
                            )}
                            {ev.resultado && (
                              <div>
                                <span className="ag-evento__sublabel">Resultado real:</span>
                                <pre className="ag-pre">
                                  {JSON.stringify(ev.resultado, null, 2)}
                                </pre>
                              </div>
                            )}
                          </div>
                        </details>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Métricas técnicas discretas (sin inventar costos monetarios)
// ---------------------------------------------------------------------------
export function MetricasAgente({ idEjecucion, metricas = {}, traza = {} }) {
  const llamadasRouter = metricas.llamadas_router ?? traza.llamadas_router;
  const llamadasLlm = metricas.llamadas_llm ?? traza.llamadas_llm;
  const herrSolicitadas =
    metricas.solicitudes_herramienta_recibidas ??
    metricas.herramientas_solicitadas ??
    traza.solicitudes_herramienta_recibidas;
  const herrEjecutadas =
    metricas.llamadas_herramienta_ejecutadas ??
    metricas.herramientas_ejecutadas ??
    traza.llamadas_herramienta_ejecutadas;
  const tokensEntrada = metricas.tokens_entrada ?? traza.tokens_entrada;
  const tokensSalida = metricas.tokens_salida ?? traza.tokens_salida;
  const duracion = metricas.duracion_total_ms ?? metricas.duracion_ms ?? traza.duracion_total_ms;
  const persistida = metricas.traza_persistida;

  const mostrar = (v) => (v === undefined || v === null ? "No disponible" : String(v));

  return (
    <details className="ag-metricas">
      <summary className="ag-metricas__resumen">
        <span>Métricas técnicas de ejecución</span>
        <span className="ag-metricas__id num">{idEjecucion || "Sin ID"}</span>
      </summary>
      <div className="ag-metricas__grid">
        <div>
          <span className="ag-metricas__label">ID de ejecución</span>
          <strong className="ag-metricas__valor ag-mono">{idEjecucion || "No disponible"}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Duración total</span>
          <strong className="ag-metricas__valor num">{formatearDuracion(duracion)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Llamadas al Router</span>
          <strong className="ag-metricas__valor num">{mostrar(llamadasRouter)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Llamadas lógicas al LLM</span>
          <strong className="ag-metricas__valor num">{mostrar(llamadasLlm)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Herramientas solicitadas</span>
          <strong className="ag-metricas__valor num">{mostrar(herrSolicitadas)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Herramientas ejecutadas</span>
          <strong className="ag-metricas__valor num">{mostrar(herrEjecutadas)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Tokens de entrada</span>
          <strong className="ag-metricas__valor num">{mostrar(tokensEntrada)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Tokens de salida</span>
          <strong className="ag-metricas__valor num">{mostrar(tokensSalida)}</strong>
        </div>
        <div>
          <span className="ag-metricas__label">Persistencia SQLite</span>
          <strong className="ag-metricas__valor">
            {persistida === true
              ? "Guardada"
              : persistida === false
                ? "Error al guardar"
                : "Persistida en historial"}
          </strong>
        </div>
      </div>
      <p className="ag-nota-pequena">
        Las llamadas lógicas al LLM corresponden a invocaciones del cliente Gemini (Router +
        turnos del especialista) y no reflejan posibles reintentos HTTP internos acotados del SDK.
      </p>
    </details>
  );
}
