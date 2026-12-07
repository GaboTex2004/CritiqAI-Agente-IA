import { useState } from "react";
import {
  ACCIONES_RAPIDAS,
  esEjecucionPruebaSintetica,
  formatearFecha,
  infoEstado,
  nombreEspecialista,
} from "./constantesAgente.js";
import {
  IconoAlerta,
  IconoCheck,
  IconoCopiar,
  IconoSparkle,
} from "./IconosAgente.jsx";
import TextoSeguro from "./TextoSeguro.jsx";
import { MetricasAgente, ProcesoAgente } from "./TrazaAgente.jsx";
import {
  BorradorAtencionCliente,
  EstadisticasGrupales,
  ResultadosClasificacion,
  TablaHistorialResenas,
  TarjetaEspecialista,
} from "./VisualizacionesAgente.jsx";

function AvisoEstadoEspecial({ datos, statusHttp, esHistorico, onUsarEjemplo, onReformular }) {
  const { estado, errores = [] } = datos;

  if (estado === "ok") return null;

  if (estado === "requiere_aclaracion") {
    return (
      <div className="ag-banner ag-banner--aviso" role="status">
        <div className="ag-banner__cuerpo">
          <strong>Se necesita información adicional</strong>
          <p>
            Cada consulta se procesa de forma independiente. Completa o reformula tu solicitud
            incluyendo el texto de la reseña o el contexto faltante.
          </p>
        </div>
        {!esHistorico && onReformular && (
          <button
            type="button"
            className="boton boton--secundario ag-btn-sm"
            onClick={onReformular}
          >
            Completar solicitud
          </button>
        )}
      </div>
    );
  }

  if (estado === "fuera_de_alcance") {
    return (
      <div className="ag-banner ag-banner--neutro" role="status">
        <div className="ag-banner__cuerpo">
          <strong>Solicitud fuera del dominio de CritiqAI Agent</strong>
          <p>
            Este asistente está especializado en analizar reseñas individuales, redactar borradores
            de respuesta a clientes, analizar lotes de reseñas y consultar el historial SQLite.
          </p>
          {!esHistorico && onUsarEjemplo && (
            <div className="ag-banner__ejemplos">
              {ACCIONES_RAPIDAS.slice(0, 3).map((op) => (
                <button
                  key={op.id}
                  type="button"
                  className="ejemplo"
                  onClick={() => onUsarEjemplo(op.ejemplo)}
                >
                  {op.titulo}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  if (estado === "resultado_parcial") {
    return (
      <div className="ag-banner ag-banner--aviso" role="status">
        <IconoAlerta size={18} />
        <div className="ag-banner__cuerpo">
          <strong>Resultado parcial</strong>
          <p>
            Se conservaron únicamente las clasificaciones reales obtenidas; algunas reseñas fueron
            omitidas o no pudieron procesarse.
          </p>
        </div>
      </div>
    );
  }

  if (estado === "sin_datos") {
    return (
      <div className="ag-banner ag-banner--neutro" role="status">
        <div className="ag-banner__cuerpo">
          <strong>Sin datos registrados</strong>
          <p>
            La consulta se completó correctamente, pero no existen registros suficientes en el
            historial consultado.
          </p>
        </div>
      </div>
    );
  }

  if (estado === "limite_alcanzado") {
    return (
      <div className="ag-banner ag-banner--aviso" role="alert">
        <IconoAlerta size={18} />
        <div className="ag-banner__cuerpo">
          <strong>Límite de ejecución alcanzado</strong>
          <p>
            Se alcanzó el presupuesto configurado de iteraciones, llamadas al LLM o herramientas.
            Intenta dividir o acotar tu solicitud.
          </p>
        </div>
      </div>
    );
  }

  const titulosError = {
    error_herramienta: "No se pudo completar la clasificación con el modelo original",
    error_router: "El enrutador no pudo clasificar la solicitud de forma segura",
    error_llm:
      statusHttp === 504
        ? "Tiempo de espera agotado al consultar Gemini (HTTP 504)"
        : "Error controlado al comunicarse con Gemini",
    error_validacion: "La solicitud no cumple con las validaciones requeridas",
  };

  const descripcionesError = {
    error_herramienta:
      "La herramienta o el modelo original devolvió un error controlado. No se inventó ninguna clasificación ni probabilidad.",
    error_router:
      "No se ejecutaron herramientas ni se aplicaron rutas arbitrarias. Puedes reformular la solicitud con mayor precisión.",
    error_llm:
      "La incidencia quedó registrada en la traza con su identificador de ejecución para diagnóstico.",
    error_validacion: "Revisa el texto enviado e intenta nuevamente.",
  };

  return (
    <div className="ag-banner ag-banner--error" role="alert">
      <IconoAlerta size={18} />
      <div className="ag-banner__cuerpo">
        <strong>{titulosError[estado] || "Error controlado en la ejecución"}</strong>
        <p>{descripcionesError[estado] || "Consulta los detalles en el panel Proceso del agente."}</p>
        {errores.length > 0 && (
          <ul className="ag-banner__lista-errores">
            {errores.map((err, i) => (
              <li key={i}>{err}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export default function ResultadoAgente({
  datos,
  statusHttp = 200,
  esHistorico = false,
  onUsarEjemplo = null,
  onReformular = null,
}) {
  const [copiado, setCopiado] = useState(false);

  if (!datos) return null;

  const estadoMeta = infoEstado(datos.estado);
  const esPruebaSintetica = esEjecucionPruebaSintetica(datos);

  async function copiarRespuesta() {
    try {
      await navigator.clipboard?.writeText(datos.respuesta || "");
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch {
      setCopiado(false);
    }
  }

  return (
    <div className="ag-resultado" aria-live="polite">
      {esPruebaSintetica && (
        <div className="ag-banner ag-banner--neutro" role="note">
          <div className="ag-banner__cuerpo">
            <strong>Registro de prueba técnica</strong>
            <p>
              Esta ejecución corresponde a una verificación técnica de persistencia local y no a
              una llamada real al proveedor Gemini.
            </p>
          </div>
        </div>
      )}

      <AvisoEstadoEspecial
        datos={datos}
        statusHttp={statusHttp}
        esHistorico={esHistorico}
        onUsarEjemplo={onUsarEjemplo}
        onReformular={onReformular}
      />

      {/* Solicitud original */}
      <div className="ag-solicitud-enviada">
        <div className="ag-solicitud-enviada__meta">
          <span className="ag-eyebrow">Solicitud original</span>
          {(datos.fecha_inicio || datos.traza?.timestamp_utc) && (
            <span className="ag-texto-suave ag-texto-sm">
              {formatearFecha(datos.fecha_inicio || datos.traza?.timestamp_utc)}
            </span>
          )}
        </div>
        <p className="ag-solicitud-enviada__texto">{datos.solicitud}</p>
      </div>

      {/* Respuesta principal + Tarjeta del Router en rejilla */}
      <div className="ag-principal-grid">
        <article className="ag-panel ag-respuesta" aria-label="Respuesta generada por el asistente">
          <div className="ag-panel__cabecera">
            <div className="ag-panel__titulo-fila">
              <span className="ag-icono-chip ag-icono-chip--gemini">
                <IconoSparkle size={16} />
              </span>
              <div>
                <span className="ag-eyebrow">
                  {datos.especialista && datos.especialista !== "ninguno"
                    ? `Interpretación generada por Gemini · ${nombreEspecialista(datos.especialista)}`
                    : "Respuesta controlada del sistema · Sin especialista asignado"}
                </span>
                <h3 className="ag-panel__titulo">Respuesta del asistente</h3>
              </div>
            </div>

            <div className="ag-panel__acciones">
              <span className={`ag-pill ag-pill--${estadoMeta.tono}`}>
                {estadoMeta.etiqueta}
              </span>
              <button
                type="button"
                className="boton boton--secundario ag-btn-sm"
                onClick={copiarRespuesta}
                aria-label="Copiar respuesta del asistente"
              >
                {copiado ? <IconoCheck size={15} /> : <IconoCopiar size={15} />}
                <span>{copiado ? "Copiada" : "Copiar"}</span>
              </button>
            </div>
          </div>

          <div className="ag-respuesta__contenido">
            <TextoSeguro texto={datos.respuesta} />
          </div>
        </article>

        <TarjetaEspecialista
          especialista={datos.especialista}
          confianzaRouter={datos.confianza_router}
          motivoRouter={datos.motivo_router}
          estado={datos.estado}
        />
      </div>

      {/* Borrador diferenciado para atención al cliente */}
      {datos.especialista === "atencion_cliente" && datos.borrador_respuesta_cliente && (
        <BorradorAtencionCliente borrador={datos.borrador_respuesta_cliente} />
      )}

      {/* Estadísticas deterministas de lote (análisis grupal) */}
      {datos.estadisticas && <EstadisticasGrupales estadisticas={datos.estadisticas} />}

      {/* Resultados verificados del modelo original (Regresión Logística) */}
      <ResultadosClasificacion clasificaciones={datos.clasificaciones} />

      {/* Predicciones históricas consultadas en SQLite (solo lectura) */}
      <TablaHistorialResenas registros={datos.registros_historial} />

      {/* Panel expandible Proceso del agente (Patrón 7 + Patrón 1) */}
      <ProcesoAgente
        traza={datos.traza}
        herramientasEjecutadas={datos.herramientas_ejecutadas}
        metricas={datos.metricas_ejecucion}
        abiertoInicial={esHistorico}
      />

      {/* Métricas técnicas discretas */}
      <MetricasAgente
        idEjecucion={datos.id_ejecucion}
        metricas={datos.metricas_ejecucion}
        traza={datos.traza}
      />
    </div>
  );
}
