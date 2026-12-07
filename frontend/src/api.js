// Cliente de la API. En desarrollo Vite reenvía /api a FastAPI (vite.config.js);
// en producción la misma FastAPI sirve este frontend, así que todas las rutas son relativas.

const TIMEOUT_CONSULTA_AGENTE_MS = 190_000;

export class ErrorApi extends Error {
  constructor(mensaje, { status = 0, cuerpo = null, codigo = null, esTimeout = false, esAbortado = false } = {}) {
    super(mensaje);
    this.name = "ErrorApi";
    this.status = status;
    this.cuerpo = cuerpo;
    this.codigo = codigo;
    this.esTimeout = esTimeout;
    this.esAbortado = esAbortado;
  }
}

function extraerMensajeError(cuerpo, status) {
  if (!cuerpo || typeof cuerpo !== "object") {
    return `Error ${status}`;
  }
  const detalle = Array.isArray(cuerpo.detalle) ? cuerpo.detalle.join(" ") : "";
  if (detalle) return detalle;
  if (typeof cuerpo.error === "string" && cuerpo.error) return cuerpo.error;
  if (typeof cuerpo.respuesta === "string" && cuerpo.respuesta) return cuerpo.respuesta;
  return `Error ${status}`;
}

async function pedir(ruta, opciones = {}) {
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new Error("No hay conexión con la API. Levanta el backend con: uvicorn api.main:app");
  }
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    throw new Error(extraerMensajeError(cuerpo, respuesta.status));
  }
  return cuerpo;
}

const json = (datos) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(datos),
});

function esRespuestaAgenteEstructurada(cuerpo) {
  return Boolean(
    cuerpo &&
      typeof cuerpo === "object" &&
      typeof cuerpo.id_ejecucion === "string" &&
      typeof cuerpo.estado === "string" &&
      typeof cuerpo.respuesta === "string"
  );
}

/**
 * Envía una consulta al agente sin reintentos automáticos para evitar duplicar llamadas a Gemini.
 * Si el servidor devuelve HTTP 502 o 504 con una `RespuestaAgente` estructurada, la conserva
 * (incluyendo `id_ejecucion` y `traza`) para mostrar el detalle real al usuario.
 */
export async function consultarAgente(solicitud, { signal, timeoutMs = TIMEOUT_CONSULTA_AGENTE_MS } = {}) {
  const controlador = new AbortController();
  let expiroPorTimeout = false;

  const timer = setTimeout(() => {
    expiroPorTimeout = true;
    controlador.abort();
  }, timeoutMs);

  const propagarAborto = () => controlador.abort();
  if (signal) {
    if (signal.aborted) {
      clearTimeout(timer);
      throw new ErrorApi("Se detuvo la espera de la consulta en el navegador.", { esAbortado: true });
    }
    signal.addEventListener("abort", propagarAborto, { once: true });
  }

  let respuesta;
  try {
    respuesta = await fetch("/api/agent/consult", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ solicitud }),
      signal: controlador.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", propagarAborto);
    if (expiroPorTimeout) {
      throw new ErrorApi(
        "La espera del navegador superó el tiempo límite antes de recibir respuesta. " +
          "Revisa el historial de ejecuciones para comprobar si la operación terminó en el servidor.",
        { esTimeout: true }
      );
    }
    if (err?.name === "AbortError") {
      throw new ErrorApi(
        "Se detuvo la espera en el navegador. La ejecución en el servidor puede haber continuado " +
          "y quedar disponible en el historial de ejecuciones.",
        { esAbortado: true }
      );
    }
    throw new ErrorApi(
      "No fue posible conectar con el servidor de CritiqAI. Verifica que el backend esté en línea."
    );
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", propagarAborto);
  }

  const cuerpo = await respuesta.json().catch(() => null);

  if (respuesta.ok && esRespuestaAgenteEstructurada(cuerpo)) {
    return { datos: cuerpo, status: respuesta.status };
  }

  // HTTP 502 / 504 con RespuestaAgente estructurada (conserva id_ejecucion y traza real).
  if ((respuesta.status === 502 || respuesta.status === 504) && esRespuestaAgenteEstructurada(cuerpo)) {
    return { datos: cuerpo, status: respuesta.status };
  }

  throw new ErrorApi(extraerMensajeError(cuerpo, respuesta.status), {
    status: respuesta.status,
    cuerpo,
  });
}

export async function obtenerEstadoAgente({ signal } = {}) {
  let respuesta;
  try {
    respuesta = await fetch("/api/agent/status", { signal });
  } catch (err) {
    if (err?.name === "AbortError") {
      throw new ErrorApi("Consulta de estado cancelada.", { esAbortado: true });
    }
    throw new ErrorApi("No hay conexión con la API para verificar el estado del asistente.");
  }
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    throw new ErrorApi(extraerMensajeError(cuerpo, respuesta.status), {
      status: respuesta.status,
      cuerpo,
    });
  }
  return cuerpo;
}

export async function listarEjecucionesAgente(
  { limit = 15, offset = 0, estado = "", especialista = "" } = {},
  { signal } = {}
) {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  if (estado) params.set("estado", estado);
  if (especialista) params.set("especialista", especialista);

  let respuesta;
  try {
    respuesta = await fetch(`/api/agent/logs?${params.toString()}`, { signal });
  } catch (err) {
    if (err?.name === "AbortError") {
      throw new ErrorApi("Consulta de historial cancelada.", { esAbortado: true });
    }
    throw new ErrorApi("No hay conexión con la API para consultar el historial de ejecuciones.");
  }
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    throw new ErrorApi(extraerMensajeError(cuerpo, respuesta.status), {
      status: respuesta.status,
      cuerpo,
    });
  }
  return cuerpo;
}

export async function obtenerDetalleEjecucionAgente(idEjecucion, { signal } = {}) {
  let respuesta;
  try {
    respuesta = await fetch(`/api/agent/logs/${encodeURIComponent(idEjecucion)}`, { signal });
  } catch (err) {
    if (err?.name === "AbortError") {
      throw new ErrorApi("Consulta de detalle cancelada.", { esAbortado: true });
    }
    throw new ErrorApi("No hay conexión con la API para consultar el detalle de la ejecución.");
  }
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    throw new ErrorApi(extraerMensajeError(cuerpo, respuesta.status), {
      status: respuesta.status,
      cuerpo,
    });
  }
  return cuerpo;
}

export const api = {
  estado: () => pedir("/api/health"),
  predecir: (texto) => pedir("/api/predict", json({ texto })),
  preprocesar: (texto) => pedir("/api/preprocess", json({ texto })),
  metricas: () => pedir("/api/metrics"),
  predecirArchivo: (archivo) => {
    const datos = new FormData();
    datos.append("archivo", archivo);
    return pedir("/api/predict/archivo", { method: "POST", body: datos });
  },
  historial: (limite = 50) => pedir(`/api/history?limite=${limite}`),
  feedback: (id, acertado) => pedir("/api/feedback", json({ id, acertado })),
  limpiarHistorial: () => pedir("/api/history", { method: "DELETE" }),
  estadoAgente: obtenerEstadoAgente,
  consultarAgente,
  listarEjecucionesAgente,
  obtenerDetalleEjecucionAgente,
};

export const porcentaje = (valor, decimales = 1) => `${(valor * 100).toFixed(decimales)} %`;
