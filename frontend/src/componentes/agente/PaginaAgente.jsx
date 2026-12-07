import { useEffect, useRef, useState } from "react";
import { api } from "../../api.js";
import { ACCIONES_RAPIDAS, MAX_SOLICITUD_CHARS } from "./constantesAgente.js";
import HistorialAgente from "./HistorialAgente.jsx";
import {
  IconoAlerta,
  IconoChevron,
  IconoEnviar,
  IconoHistorial,
  IconoReloj,
  IconoSparkle,
  iconoDeEspecialista,
} from "./IconosAgente.jsx";
import ResultadoAgente from "./ResultadoAgente.jsx";

function EstadoAgenteBarra({ estado, errorEstado, cargandoEstado }) {
  const [mostrarTecnico, setMostrarTecnico] = useState(false);

  if (cargandoEstado) {
    return (
      <div className="ag-status-bar">
        <span className="estado estado--cargando">Consultando estado del asistente…</span>
      </div>
    );
  }

  if (errorEstado) {
    return (
      <div className="ag-status-bar ag-status-bar--error" role="alert">
        <span className="estado estado--error">Error de conexión con la API</span>
        <span className="ag-texto-suave ag-texto-sm">{errorEstado}</span>
      </div>
    );
  }

  const habilitado = Boolean(estado?.agente_habilitado);
  const clasificadorOk = Boolean(estado?.clasificador_original_disponible);
  const limites = estado?.limites || {};

  return (
    <div className="ag-status-wrap">
      <div className="ag-status-bar">
        <div className="ag-status-bar__indicadores">
          <span className={`estado ${habilitado ? "estado--ok" : "estado--error"}`}>
            {habilitado
              ? "Agente configurado (sin prueba de red)"
              : "Agente deshabilitado"}
          </span>
          <span className="ag-sep" aria-hidden="true">·</span>
          <span className={`estado ${clasificadorOk ? "estado--ok" : "estado--error"}`}>
            {clasificadorOk
              ? `Clasificador original disponible (${estado?.modelo_clasificador || "Regresión Logística"})`
              : "Clasificador original no disponible"}
          </span>
        </div>

        <button
          type="button"
          className="ag-link-tecnico"
          aria-expanded={mostrarTecnico}
          onClick={() => setMostrarTecnico((v) => !v)}
        >
          <span>Configuración técnica</span>
          <IconoChevron abierto={mostrarTecnico} size={15} />
        </button>
      </div>

      {!habilitado && (
        <div className="ag-banner ag-banner--aviso" role="status">
          <IconoAlerta size={18} />
          <div className="ag-banner__cuerpo">
            <strong>Asistente IA no habilitado actualmente</strong>
            <p>
              {estado?.error_configuracion
                ? `Error de configuración: ${estado.error_configuracion}`
                : "No se detectó una clave GEMINI_API_KEY configurada en el servidor."}
              {" "}Las funciones del primer parcial (Analizar reseña, Archivo, Historial y Modelo)
              siguen funcionando con normalidad.
            </p>
          </div>
        </div>
      )}

      {mostrarTecnico && estado && (
        <div className="ag-config-tecnica">
          <div className="ag-config-tecnica__grid">
            <div>
              <span>Modelo Gemini principal</span>
              <strong className="ag-mono">{estado.modelo_gemini || "No configurado"}</strong>
            </div>
            <div>
              <span>Modelo Router</span>
              <strong className="ag-mono">{estado.modelo_router || "No configurado"}</strong>
            </div>
            <div>
              <span>Límites (pasos / tools / LLM)</span>
              <strong className="num">
                {limites.max_pasos ?? "—"} / {limites.max_llamadas_herramienta ?? "—"} /{" "}
                {limites.max_llamadas_llm ?? "—"}
              </strong>
            </div>
            <div>
              <span>Timeout por llamada LLM</span>
              <strong className="num">
                {typeof limites.timeout_segundos === "number"
                  ? `${limites.timeout_segundos} s`
                  : "—"}
              </strong>
            </div>
          </div>
          {estado.nota_conectividad && (
            <p className="ag-nota-pequena">{estado.nota_conectividad}</p>
          )}
        </div>
      )}
    </div>
  );
}

export default function PaginaAgente({ estadoPersistente, onActualizarEstado }) {
  const [estadoAgente, setEstadoAgente] = useState(null);
  const [cargandoEstado, setCargandoEstado] = useState(true);
  const [errorEstado, setErrorEstado] = useState("");

  const [cargandoConsulta, setCargandoConsulta] = useState(false);
  const [solicitudActiva, setSolicitudActiva] = useState("");
  const [segundosTranscurridos, setSegundosTranscurridos] = useState(0);
  const [errorFormulario, setErrorFormulario] = useState("");

  const textareaRef = useRef(null);
  const enviandoRef = useRef(false);
  const abortarConsultaRef = useRef(null);

  const { subvista, solicitud, resultado, statusHttp, filtrosHistorial } = estadoPersistente;

  // Consulta pasiva de configuración local (NO invoca a Gemini).
  function cargarEstado(signal) {
    setCargandoEstado(true);
    setErrorEstado("");
    return api
      .estadoAgente({ signal })
      .then((res) => {
        if (!signal?.aborted) setEstadoAgente(res);
      })
      .catch((err) => {
        if (!err?.esAbortado && !signal?.aborted) {
          setErrorEstado(err.message || "Error consultando el estado del asistente.");
        }
      })
      .finally(() => {
        if (!signal?.aborted) setCargandoEstado(false);
      });
  }

  useEffect(() => {
    const controlador = new AbortController();
    cargarEstado(controlador.signal);
    return () => controlador.abort();
  }, []);

  // Cronómetro honesto durante la espera (sin simular etapas internas).
  useEffect(() => {
    if (!cargandoConsulta) {
      setSegundosTranscurridos(0);
      return undefined;
    }
    const intervalo = setInterval(() => {
      setSegundosTranscurridos((s) => s + 1);
    }, 1000);
    return () => clearInterval(intervalo);
  }, [cargandoConsulta]);

  // Limpieza segura al desmontar el componente (sin afirmar cancelación del servidor).
  useEffect(() => {
    return () => {
      if (abortarConsultaRef.current) {
        abortarConsultaRef.current.abort();
      }
    };
  }, []);

  function cambiarSubvista(nueva) {
    onActualizarEstado((prev) => ({ ...prev, subvista: nueva }));
  }

  function actualizarSolicitud(texto) {
    setErrorFormulario("");
    onActualizarEstado((prev) => ({ ...prev, solicitud: texto }));
  }

  function aplicarEjemplo(textoEjemplo) {
    setErrorFormulario("");
    onActualizarEstado((prev) => ({
      ...prev,
      subvista: "consulta",
      solicitud: textoEjemplo,
    }));
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 0);
  }

  function enfocarParaReformular() {
    textareaRef.current?.focus();
    textareaRef.current?.scrollIntoView?.({ behavior: "smooth", block: "center" });
  }

  function detenerEsperaNavegador() {
    if (abortarConsultaRef.current) {
      abortarConsultaRef.current.abort();
    }
  }

  async function enviarConsulta(e) {
    if (e) e.preventDefault();
    if (enviandoRef.current || cargandoConsulta) return;

    const limpia = solicitud.trim();
    if (!limpia) {
      setErrorFormulario("Escribe una solicitud antes de enviar.");
      return;
    }
    if (limpia.length > MAX_SOLICITUD_CHARS) {
      setErrorFormulario(
        `La solicitud supera el máximo permitido de ${MAX_SOLICITUD_CHARS.toLocaleString("es")} caracteres.`
      );
      return;
    }
    if (estadoAgente && !estadoAgente.agente_habilitado) {
      setErrorFormulario("El asistente está deshabilitado porque falta GEMINI_API_KEY en el servidor.");
      return;
    }

    enviandoRef.current = true;
    setCargandoConsulta(true);
    setSolicitudActiva(limpia);
    setErrorFormulario("");

    const controlador = new AbortController();
    abortarConsultaRef.current = controlador;

    try {
      const { datos, status } = await api.consultarAgente(limpia, {
        signal: controlador.signal,
      });
      onActualizarEstado((prev) => ({
        ...prev,
        resultado: datos,
        statusHttp: status,
      }));
    } catch (err) {
      setErrorFormulario(err.message || "Ocurrió un error al consultar el asistente.");
    } finally {
      abortarConsultaRef.current = null;
      enviandoRef.current = false;
      setCargandoConsulta(false);
    }
  }

  function manejarTeclado(e) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      enviarConsulta();
    }
  }

  const longitudActual = solicitud.length;
  const excedeLimite = longitudActual > MAX_SOLICITUD_CHARS;
  const deshabilitadoPorConfig = Boolean(estadoAgente && !estadoAgente.agente_habilitado);
  const puedeEnviar =
    !cargandoConsulta && !deshabilitadoPorConfig && Boolean(solicitud.trim()) && !excedeLimite;

  return (
    <section className="ag-pagina" aria-labelledby="ag-titulo-principal">
      {/* Encabezado SaaS del Asistente IA */}
      <header className="ag-cabecera">
        <div className="ag-cabecera__texto">
          <span className="ag-eyebrow ag-eyebrow--resalte">
            <IconoSparkle size={14} /> CritiqAI Agent · Router + Tool Use
          </span>
          <h1 id="ag-titulo-principal" className="ag-cabecera__titulo">
            Asistente inteligente de reseñas
          </h1>
          <p className="ag-cabecera__desc">
            Analiza opiniones, identifica oportunidades de mejora y genera respuestas para tus
            clientes con ayuda de inteligencia artificial.
          </p>
        </div>

        <div className="ag-subnav" role="tablist" aria-label="Vistas del Asistente IA">
          <button
            type="button"
            role="tab"
            aria-selected={subvista === "consulta"}
            className={`ag-subnav__btn ${subvista === "consulta" ? "ag-subnav__btn--activo" : ""}`}
            onClick={() => cambiarSubvista("consulta")}
          >
            <IconoSparkle size={15} />
            <span>Nueva consulta</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subvista === "historial"}
            className={`ag-subnav__btn ${subvista === "historial" ? "ag-subnav__btn--activo" : ""}`}
            onClick={() => cambiarSubvista("historial")}
          >
            <IconoHistorial size={15} />
            <span>Historial de ejecuciones</span>
          </button>
        </div>
      </header>

      <EstadoAgenteBarra
        estado={estadoAgente}
        errorEstado={errorEstado}
        cargandoEstado={cargandoEstado}
      />

      {subvista === "historial" ? (
        <HistorialAgente
          filtros={filtrosHistorial}
          onCambiarFiltros={(nuevos) =>
            onActualizarEstado((prev) => ({ ...prev, filtrosHistorial: nuevos }))
          }
        />
      ) : (
        <div className="ag-consulta-flujo">
          {/* Bienvenida + 4 acciones rápidas sugeridas cuando no hay resultado aún */}
          {!resultado && !cargandoConsulta && (
            <section className="ag-bienvenida" aria-label="Ejemplos de capacidades del asistente">
              <div className="ag-bienvenida__intro">
                <h2 className="ag-bienvenida__titulo">¿Qué deseas hacer hoy con tus reseñas?</h2>
                <p className="ag-texto-suave">
                  Selecciona una plantilla para completar el campo de entrada y edítala antes de
                  enviar. El enrutador decidirá automáticamente el especialista adecuado.
                </p>
              </div>

              <div className="ag-acciones-grid">
                {ACCIONES_RAPIDAS.map((accion) => (
                  <button
                    key={accion.id}
                    type="button"
                    className="ag-accion-card"
                    onClick={() => aplicarEjemplo(accion.ejemplo)}
                  >
                    <span className="ag-accion-card__icono" aria-hidden="true">
                      {accion.icono === "historial" ? (
                        <IconoHistorial size={19} />
                      ) : (
                        iconoDeEspecialista(accion.icono, { size: 19 })
                      )}
                    </span>
                    <strong className="ag-accion-card__titulo">{accion.titulo}</strong>
                    <span className="ag-accion-card__desc">{accion.descripcion}</span>
                    <span className="ag-accion-card__ejemplo">“{accion.ejemplo}”</span>
                  </button>
                ))}
              </div>
            </section>
          )}

          {/* Campo de consulta */}
          <form className="ag-formulario" onSubmit={enviarConsulta} noValidate>
            <div className="ag-formulario__top">
              <label htmlFor="ag-solicitud" className="entrada__titulo">
                Escribe tu consulta en lenguaje natural
              </label>
              <span className="ag-nota-pequena">
                Cada consulta es independiente · Usa Ctrl+Enter para enviar
              </span>
            </div>

            <textarea
              ref={textareaRef}
              id="ag-solicitud"
              className={`entrada__texto ag-textarea ${excedeLimite ? "ag-textarea--error" : ""}`}
              rows={4}
              value={solicitud}
              onChange={(e) => actualizarSolicitud(e.target.value)}
              onKeyDown={manejarTeclado}
              placeholder="Ej.: Analiza esta reseña y sugiere mejoras: El producto llegó con retraso y la caja venía abierta."
              disabled={cargandoConsulta}
              aria-describedby="ag-contador-chars"
            />

            <div className="entrada__pie">
              <span
                id="ag-contador-chars"
                className={`contador ${excedeLimite ? "ag-contador--error" : ""}`}
              >
                {longitudActual.toLocaleString("es")} / {MAX_SOLICITUD_CHARS.toLocaleString("es")}{" "}
                caracteres
              </span>

              <div className="ag-formulario__acciones">
                {solicitud && !cargandoConsulta && (
                  <button
                    type="button"
                    className="boton boton--secundario"
                    onClick={() => actualizarSolicitud("")}
                  >
                    Limpiar
                  </button>
                )}
                {resultado && !cargandoConsulta && (
                  <button
                    type="button"
                    className="boton boton--secundario"
                    onClick={() =>
                      onActualizarEstado((prev) => ({
                        ...prev,
                        solicitud: "",
                        resultado: null,
                        statusHttp: 200,
                      }))
                    }
                  >
                    Nueva consulta
                  </button>
                )}
                <button type="submit" className="boton ag-btn-enviar" disabled={!puedeEnviar}>
                  <IconoEnviar size={16} />
                  <span>{cargandoConsulta ? "Procesando…" : "Consultar asistente"}</span>
                </button>
              </div>
            </div>

            {errorFormulario && (
              <p className="aviso aviso--error" role="alert">
                {errorFormulario}
              </p>
            )}
          </form>

          {/* Estado honesto de procesamiento (sin simular etapas internas) */}
          {cargandoConsulta && (
            <section className="ag-panel ag-cargando" role="status" aria-live="polite">
              <div className="ag-cargando__cabecera">
                <span className="ag-spinner" aria-hidden="true" />
                <div>
                  <strong>
                    El asistente está procesando tu consulta. Este proceso puede requerir varias
                    operaciones.
                  </strong>
                  <p className="ag-texto-suave ag-texto-sm">
                    La traza completa del enrutador y las herramientas aparecerá en cuanto el
                    servidor devuelva el resultado verificado.
                  </p>
                </div>
              </div>

              <div className="ag-cargando__detalle">
                <p className="ag-cargando__solicitud">
                  <span>Solicitud enviada:</span> {solicitudActiva}
                </p>
                <div className="ag-cargando__pie">
                  <span className="ag-cargando__tiempo num">
                    <IconoReloj size={14} /> Tiempo transcurrido: {segundosTranscurridos} s
                  </span>
                  <button
                    type="button"
                    className="boton boton--secundario ag-btn-sm"
                    onClick={detenerEsperaNavegador}
                  >
                    Dejar de esperar
                  </button>
                </div>
              </div>
            </section>
          )}

          {/* Resultado completo de la consulta */}
          {!cargandoConsulta && resultado && (
            <ResultadoAgente
              datos={resultado}
              statusHttp={statusHttp}
              onUsarEjemplo={aplicarEjemplo}
              onReformular={enfocarParaReformular}
            />
          )}
        </div>
      )}
    </section>
  );
}
