import { useEffect, useState } from "react";
import { porcentaje } from "../../api.js";
import {
  ESPECIALISTAS_INFO,
  formatearFecha,
  nombreEspecialista,
} from "./constantesAgente.js";
import {
  IconoAlerta,
  IconoCheck,
  IconoCopiar,
  IconoEscudo,
  IconoHistorial,
  IconoRespuesta,
  IconoRouter,
  iconoDeEspecialista,
} from "./IconosAgente.jsx";

// ---------------------------------------------------------------------------
// 1. Tarjeta del Patrón 7: Especialista seleccionado por el Router
// ---------------------------------------------------------------------------
export function TarjetaEspecialista({ especialista, confianzaRouter, motivoRouter, estado }) {
  const sinEspecialista = !especialista || especialista === "ninguno";
  const info = ESPECIALISTAS_INFO[especialista] || ESPECIALISTAS_INFO.ninguno;
  const tieneConfianza = typeof confianzaRouter === "number" && !Number.isNaN(confianzaRouter);
  const pctConfianza = tieneConfianza ? Math.max(0, Math.min(100, confianzaRouter * 100)) : 0;

  return (
    <section className="ag-panel ag-router" aria-label="Especialista seleccionado por el Router">
      <div className="ag-panel__cabecera">
        <div className="ag-panel__titulo-fila">
          <span className="ag-icono-chip ag-icono-chip--router">
            <IconoRouter size={16} />
          </span>
          <div>
            <span className="ag-eyebrow">Patrón 7 · Router y especialistas</span>
            <h3 className="ag-panel__titulo">Especialista seleccionado</h3>
          </div>
        </div>
      </div>

      {sinEspecialista ? (
        <div className="ag-router__vacio">
          <p className="ag-router__nombre">Sin especialista asignado</p>
          <p className="ag-texto-suave">
            {estado === "error_router"
              ? "El enrutador devolvió una respuesta estructurada inválida y no se seleccionó ningún especialista ni se ejecutaron herramientas."
              : estado === "error_llm"
                ? "Ocurrió un error controlado al comunicarse con Gemini durante el enrutamiento; no se seleccionó ningún especialista ni se ejecutaron herramientas."
                : "La ejecución finalizó antes de completar el enrutamiento."}
          </p>
        </div>
      ) : (
        <div className="ag-router__cuerpo">
          <div className="ag-router__identidad">
            <span className="ag-router__icono" aria-hidden="true">
              {iconoDeEspecialista(especialista, { size: 20 })}
            </span>
            <div>
              <p className="ag-router__nombre">{nombreEspecialista(especialista)}</p>
              <p className="ag-router__desc">{info.descripcion}</p>
            </div>
          </div>

          {motivoRouter && (
            <p className="ag-router__motivo">
              <strong>Motivo del enrutamiento:</strong> {motivoRouter}
            </p>
          )}

          {tieneConfianza && (
            <div className="ag-router__confianza">
              <div className="ag-router__confianza-fila">
                <span>Confianza de enrutamiento declarada por el LLM</span>
                <strong className="num">{porcentaje(confianzaRouter, 0)}</strong>
              </div>
              <div
                className="barra"
                role="progressbar"
                aria-label="Confianza de enrutamiento declarada por el LLM"
                aria-valuenow={Math.round(pctConfianza)}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <span
                  className="barra__relleno barra__relleno--destacada"
                  style={{ width: `${pctConfianza}%` }}
                />
              </div>
              <p className="ag-nota-pequena">
                Valor autodeclarado por Gemini para seleccionar la ruta; no equivale a la precisión
                ni a la confianza del clasificador de sentimientos.
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// 2. Tarjetas de resultados verificados del modelo original (Regresión Logística)
// ---------------------------------------------------------------------------
export function ResultadosClasificacion({ clasificaciones }) {
  if (!Array.isArray(clasificaciones) || clasificaciones.length === 0) {
    return null;
  }

  return (
    <section className="ag-bloque" aria-label="Resultados del clasificador original">
      <div className="ag-bloque__encabezado">
        <div className="ag-panel__titulo-fila">
          <span className="ag-icono-chip ag-icono-chip--ml">
            <IconoEscudo size={16} />
          </span>
          <div>
            <span className="ag-eyebrow ag-eyebrow--ml">
              Resultado del modelo original — Regresión Logística
            </span>
            <h3 className="ag-panel__titulo">
              {clasificaciones.length === 1
                ? "Clasificación verificada"
                : `Clasificaciones verificadas (${clasificaciones.length})`}
            </h3>
          </div>
        </div>
      </div>

      <div className={`ag-clasificaciones ${clasificaciones.length > 1 ? "ag-clasificaciones--grid" : ""}`}>
        {clasificaciones.map((item, idx) => {
          const esPos = item.sentimiento === "positivo";
          const probs = item.probabilidades || {};
          const pPos = typeof probs.positivo === "number" ? probs.positivo : esPos ? item.confianza : 1 - item.confianza;
          const pNeg = typeof probs.negativo === "number" ? probs.negativo : 1 - pPos;
          const terminos = Array.isArray(item.terminos_clave) ? item.terminos_clave : [];

          return (
            <article
              key={`${item.texto?.slice(0, 24) || "cls"}-${idx}`}
              className={`ag-ml-card ${esPos ? "ag-ml-card--pos" : "ag-ml-card--neg"}`}
            >
              <div className="ag-ml-card__top">
                <span className={`ag-pill ${esPos ? "ag-pill--pos" : "ag-pill--neg"}`}>
                  Sentimiento: {esPos ? "Positivo" : "Negativo"}
                </span>
                <span className="ag-ml-card__confianza num">
                  Confianza: <strong>{porcentaje(item.confianza, 1)}</strong>
                </span>
              </div>

              {item.texto && (
                <blockquote className="ag-ml-card__texto">“{item.texto}”</blockquote>
              )}

              <div
                className="balanza"
                role="img"
                aria-label={`Probabilidad negativa ${porcentaje(pNeg, 1)}, probabilidad positiva ${porcentaje(pPos, 1)}`}
              >
                <div className="balanza__pista">
                  <div className="balanza__aguja" style={{ left: `${Math.max(0, Math.min(1, pPos)) * 100}%` }} />
                </div>
                <div className="balanza__extremos">
                  <span>Negativa: {porcentaje(pNeg, 1)}</span>
                  <span>Positiva: {porcentaje(pPos, 1)}</span>
                </div>
              </div>

              {terminos.length > 0 && (
                <div className="ag-ml-card__terminos">
                  <p className="ag-ml-card__subtitulo">Términos clave del clasificador</p>
                  <ul className="ag-chips-terminos">
                    {terminos.slice(0, 6).map((t, j) => (
                      <li
                        key={`${t.termino}-${j}`}
                        className={`ag-termino ${t.aporte > 0 ? "ag-termino--pos" : "ag-termino--neg"}`}
                      >
                        <span>{t.termino}</span>
                        <span className="num">
                          {t.aporte > 0 ? "+" : "−"}
                          {Math.abs(t.aporte).toFixed(2)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// 3. Borrador de respuesta para atención al cliente (editable localmente, nunca enviado)
// ---------------------------------------------------------------------------
export function BorradorAtencionCliente({ borrador }) {
  const [textoEditable, setTextoEditable] = useState(borrador || "");
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    setTextoEditable(borrador || "");
    setCopiado(false);
  }, [borrador]);

  if (!borrador) return null;

  const fueEditado = textoEditable !== borrador;

  async function copiar() {
    try {
      await navigator.clipboard?.writeText(textoEditable);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch {
      setCopiado(false);
    }
  }

  return (
    <section className="ag-panel ag-borrador" aria-label="Respuesta sugerida para el cliente">
      <div className="ag-panel__cabecera">
        <div className="ag-panel__titulo-fila">
          <span className="ag-icono-chip ag-icono-chip--pos">
            <IconoRespuesta size={16} />
          </span>
          <div>
            <span className="ag-eyebrow">Borrador sugerido · No enviado al cliente</span>
            <h3 className="ag-panel__titulo">Respuesta sugerida para el cliente</h3>
          </div>
        </div>
        <div className="ag-panel__acciones">
          {fueEditado && (
            <button
              type="button"
              className="boton boton--secundario ag-btn-sm"
              onClick={() => setTextoEditable(borrador)}
            >
              Restaurar borrador
            </button>
          )}
          <button
            type="button"
            className="boton boton--secundario ag-btn-sm"
            onClick={copiar}
          >
            {copiado ? <IconoCheck size={15} /> : <IconoCopiar size={15} />}
            <span>{copiado ? "Copiado" : "Copiar borrador"}</span>
          </button>
        </div>
      </div>

      <label htmlFor="ag-borrador-texto" className="ag-sr-only">
        Editar borrador de respuesta sugerida para el cliente
      </label>
      <textarea
        id="ag-borrador-texto"
        className="ag-borrador__editor"
        rows={6}
        value={textoEditable}
        onChange={(e) => setTextoEditable(e.target.value)}
      />
      <p className="ag-nota-pequena">
        Puedes ajustar el texto localmente antes de copiarlo. CritiqAI Agent no envía mensajes
        automáticamente a los clientes.
      </p>
    </section>
  );
}

// ---------------------------------------------------------------------------
// 4. Estadísticas grupales deterministas (calculadas por Python sobre ServicioModelo)
// ---------------------------------------------------------------------------
export function EstadisticasGrupales({ estadisticas }) {
  if (!estadisticas || typeof estadisticas !== "object") return null;

  const totalRecibidas = estadisticas.total_recibidas ?? 0;
  const totalProcesadas = estadisticas.total_procesadas ?? 0;
  const totalOmitidas = estadisticas.total_omitidas ?? 0;
  const conteos = estadisticas.conteos_por_sentimiento || {};
  const porcentajes = estadisticas.porcentajes_por_sentimiento || {};
  const positivas = conteos.positivo ?? 0;
  const negativas = conteos.negativo ?? 0;
  const pctPos = typeof porcentajes.positivo === "number" ? porcentajes.positivo : 0;
  const pctNeg = typeof porcentajes.negativo === "number" ? porcentajes.negativo : 0;
  const confianzaMedia = estadisticas.confianza_media;
  const omitidas = Array.isArray(estadisticas.omitidas) ? estadisticas.omitidas : [];

  // Parámetros de dona SVG pura (radio 44, circunferencia ~276.46)
  const radio = 44;
  const circunferencia = 2 * Math.PI * radio;
  const arcoPos = totalProcesadas > 0 ? (pctPos / 100) * circunferencia : 0;
  const arcoNeg = totalProcesadas > 0 ? (pctNeg / 100) * circunferencia : 0;

  return (
    <section className="ag-panel ag-estadisticas" aria-label="Estadísticas del análisis grupal">
      <div className="ag-panel__cabecera">
        <div>
          <span className="ag-eyebrow ag-eyebrow--ml">
            Cálculo determinista en Python sobre el modelo original
          </span>
          <h3 className="ag-panel__titulo">Resumen estadístico del lote</h3>
        </div>
        {estadisticas.estado === "parcial" && (
          <span className="ag-pill ag-pill--aviso">Resultado parcial</span>
        )}
      </div>

      <div className="ag-kpis">
        <div className="ag-kpi">
          <span className="ag-kpi__label">Recibidas</span>
          <strong className="ag-kpi__valor num">{totalRecibidas}</strong>
        </div>
        <div className="ag-kpi">
          <span className="ag-kpi__label">Procesadas</span>
          <strong className="ag-kpi__valor num">{totalProcesadas}</strong>
        </div>
        <div className="ag-kpi">
          <span className="ag-kpi__label">Omitidas</span>
          <strong className={`ag-kpi__valor num ${totalOmitidas > 0 ? "ag-kpi__valor--aviso" : ""}`}>
            {totalOmitidas}
          </strong>
        </div>
        <div className="ag-kpi ag-kpi--pos">
          <span className="ag-kpi__label">Positivas</span>
          <strong className="ag-kpi__valor num">
            {positivas} <small>({pctPos.toFixed(1)} %)</small>
          </strong>
        </div>
        <div className="ag-kpi ag-kpi--neg">
          <span className="ag-kpi__label">Negativas</span>
          <strong className="ag-kpi__valor num">
            {negativas} <small>({pctNeg.toFixed(1)} %)</small>
          </strong>
        </div>
        <div className="ag-kpi">
          <span className="ag-kpi__label">Confianza media</span>
          <strong className="ag-kpi__valor num">
            {typeof confianzaMedia === "number" ? porcentaje(confianzaMedia, 1) : "No disponible"}
          </strong>
        </div>
      </div>

      {totalProcesadas === 0 ? (
        <div className="ag-vacio-interno">
          <p>No hay reseñas válidas procesadas para graficar la distribución.</p>
        </div>
      ) : (
        <div className="ag-distribucion">
          <figure className="ag-dona-wrap">
            <svg
              viewBox="0 0 120 120"
              className="ag-dona"
              role="img"
              aria-label={`Distribución real: ${pctPos.toFixed(1)} % positivas (${positivas}) y ${pctNeg.toFixed(1)} % negativas (${negativas})`}
            >
              <circle cx="60" cy="60" r={radio} className="ag-dona__base" />
              <circle
                cx="60"
                cy="60"
                r={radio}
                className="ag-dona__seg ag-dona__seg--pos"
                strokeDasharray={`${arcoPos} ${circunferencia}`}
                strokeDashoffset={0}
                transform="rotate(-90 60 60)"
              />
              <circle
                cx="60"
                cy="60"
                r={radio}
                className="ag-dona__seg ag-dona__seg--neg"
                strokeDasharray={`${arcoNeg} ${circunferencia}`}
                strokeDashoffset={-arcoPos}
                transform="rotate(-90 60 60)"
              />
              <text x="60" y="57" textAnchor="middle" className="ag-dona__numero">
                {totalProcesadas}
              </text>
              <text x="60" y="72" textAnchor="middle" className="ag-dona__sub">
                procesadas
              </text>
            </svg>
          </figure>

          <div className="ag-distribucion__detalle">
            <div className="proporcion" aria-hidden="true">
              <span className="proporcion__pos" style={{ flexGrow: positivas }} />
              <span className="proporcion__neg" style={{ flexGrow: negativas }} />
            </div>
            <ul className="ag-distribucion__leyenda">
              <li>
                <span className="ag-punto ag-punto--pos" aria-hidden="true" />
                <span>
                  Positivas: <strong>{positivas}</strong> ({pctPos.toFixed(2)} %)
                </span>
              </li>
              <li>
                <span className="ag-punto ag-punto--neg" aria-hidden="true" />
                <span>
                  Negativas: <strong>{negativas}</strong> ({pctNeg.toFixed(2)} %)
                </span>
              </li>
            </ul>
            <p className="ag-nota-pequena">
              El clasificador original es binario (positivo / negativo); no existen categorías neutras.
            </p>
          </div>
        </div>
      )}

      {omitidas.length > 0 && (
        <div className="ag-omitidas" role="note">
          <div className="ag-omitidas__titulo">
            <IconoAlerta size={16} />
            <strong>Reseñas omitidas ({omitidas.length})</strong>
          </div>
          <ul className="ag-omitidas__lista">
            {omitidas.map((o, i) => (
              <li key={i}>
                <span>Reseña #{o.indice}:</span> {o.motivo}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// 5. Tabla de registros históricos consultados en SQLite (solo lectura)
// ---------------------------------------------------------------------------
export function TablaHistorialResenas({ registros }) {
  if (!Array.isArray(registros) || registros.length === 0) return null;

  return (
    <section className="ag-panel ag-hist-resenas" aria-label="Registros históricos consultados">
      <div className="ag-panel__cabecera">
        <div className="ag-panel__titulo-fila">
          <span className="ag-icono-chip">
            <IconoHistorial size={16} />
          </span>
          <div>
            <span className="ag-eyebrow">
              Predicciones históricas en SQLite · Solo lectura (no reclasificadas)
            </span>
            <h3 className="ag-panel__titulo">
              Registros históricos consultados ({registros.length})
            </h3>
          </div>
        </div>
      </div>

      <div className="tabla-envoltura">
        <table className="tabla">
          <thead>
            <tr>
              <th scope="col">Fecha</th>
              <th scope="col">Reseña</th>
              <th scope="col">Sentimiento</th>
              <th scope="col" className="num">Confianza</th>
            </tr>
          </thead>
          <tbody>
            {registros.map((reg, i) => {
              const esPos = reg.sentimiento === "positivo";
              return (
                <tr key={reg.id ?? i}>
                  <td className="tabla__fecha">{formatearFecha(reg.fecha)}</td>
                  <td className="tabla__texto">{reg.texto}</td>
                  <td>
                    <span className={`ag-pill ${esPos ? "ag-pill--pos" : "ag-pill--neg"}`}>
                      {esPos ? "Positivo" : "Negativo"}
                    </span>
                  </td>
                  <td className="num">
                    {typeof reg.confianza === "number" ? porcentaje(reg.confianza, 1) : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
