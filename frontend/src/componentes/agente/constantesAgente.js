// Metadatos, etiquetas amigables y utilidades de presentación para CritiqAI Agent.

export const MAX_SOLICITUD_CHARS = 12_000;

export const ESPECIALISTAS_INFO = {
  analisis_individual: {
    nombre: "Análisis individual",
    descripcion: "Clasifica una reseña real, explica términos clave y sugiere mejoras internas.",
    tono: "resalte",
  },
  atencion_cliente: {
    nombre: "Atención al cliente",
    descripcion: "Clasifica la reseña real y redacta un borrador profesional para el cliente.",
    tono: "pos",
  },
  analisis_grupal: {
    nombre: "Análisis grupal",
    descripcion: "Calcula estadísticas deterministas de lotes o consulta el historial SQLite.",
    tono: "resalte",
  },
  general: {
    nombre: "Asistente general",
    descripcion: "Solicita datos faltantes, aclara dudas de dominio o rechaza fuera de alcance.",
    tono: "neutro",
  },
  ninguno: {
    nombre: "Sin especialista asignado",
    descripcion: "La ejecución finalizó antes de asignar un especialista.",
    tono: "error",
  },
};

export const ESTADOS_INFO = {
  ok: { etiqueta: "Completada", tono: "pos" },
  requiere_aclaracion: { etiqueta: "Requiere información adicional", tono: "aviso" },
  fuera_de_alcance: { etiqueta: "Fuera de alcance", tono: "neutro" },
  resultado_parcial: { etiqueta: "Resultado parcial", tono: "aviso" },
  sin_datos: { etiqueta: "Sin datos disponibles", tono: "neutro" },
  error_router: { etiqueta: "Error en el enrutador", tono: "neg" },
  error_llm: { etiqueta: "Error del proveedor Gemini", tono: "neg" },
  error_herramienta: { etiqueta: "Error en herramienta / modelo", tono: "neg" },
  error_validacion: { etiqueta: "Entrada inválida", tono: "neg" },
  limite_alcanzado: { etiqueta: "Límite de ejecución alcanzado", tono: "aviso" },
};

export const ACCIONES_RAPIDAS = [
  {
    id: "individual",
    icono: "analisis_individual",
    titulo: "Analizar una reseña",
    descripcion:
      "Identifica el sentimiento de una opinión y descubre oportunidades de mejora para tu negocio.",
    ejemplo:
      "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes.",
  },
  {
    id: "cliente",
    icono: "atencion_cliente",
    titulo: "Responder a un cliente",
    descripcion:
      "Genera un borrador profesional según el contenido y sentimiento real de la reseña.",
    ejemplo:
      "Un cliente escribió: El pedido llegó tarde y estoy decepcionado. Ayúdame a responderle.",
  },
  {
    id: "grupal",
    icono: "analisis_grupal",
    titulo: "Analizar varias reseñas",
    descripcion:
      "Obtén estadísticas y observaciones sobre un conjunto de opiniones.",
    ejemplo:
      "Analiza estas reseñas: Excelente producto; El pedido llegó roto; Muy buena atención.",
  },
  {
    id: "historial",
    icono: "historial",
    titulo: "Consultar historial",
    descripcion:
      "Revisa opiniones previamente analizadas e interpreta sus resultados.",
    ejemplo: "Consulta las últimas cinco reseñas analizadas.",
  },
];

export const EVENTOS_META = {
  inicio: { titulo: "Solicitud recibida", patron: null },
  solicitud_validada: { titulo: "Solicitud validada", patron: null },
  inicio_router: {
    titulo: "Inicio del análisis del Router",
    patron: "Patrón 7 — Router y especialistas",
    clasePatron: "router",
  },
  resultado_router: {
    titulo: "Decisión estructurada del Router",
    patron: "Patrón 7 — Router y especialistas",
    clasePatron: "router",
  },
  especialista_seleccionado: {
    titulo: "Especialista seleccionado",
    patron: "Patrón 7 — Router y especialistas",
    clasePatron: "router",
  },
  inicio_especialista: {
    titulo: "Inicio del especialista autorizado",
    patron: "Patrón 7 — Router y especialistas",
    clasePatron: "router",
  },
  llamada_llm: { titulo: "Llamada al modelo Gemini", patron: null },
  solicitud_herramienta: {
    titulo: "Tool Use solicitó una herramienta",
    patron: "Patrón 1 — Tool Use",
    clasePatron: "tool",
  },
  herramienta_ejecutada: {
    titulo: "Herramienta ejecutada con resultado real",
    patron: "Patrón 1 — Tool Use",
    clasePatron: "tool",
  },
  herramienta_rechazada: {
    titulo: "Herramienta rechazada (no autorizada)",
    patron: "Patrón 1 — Tool Use",
    clasePatron: "tool",
  },
  herramienta_error: {
    titulo: "Error controlado al ejecutar herramienta",
    patron: "Patrón 1 — Tool Use",
    clasePatron: "tool",
  },
  limite_alcanzado: { titulo: "Presupuesto de ejecución alcanzado", patron: null },
  error_proveedor: { titulo: "Error controlado del proveedor", patron: null },
  fin: { titulo: "Ejecución finalizada", patron: null },
};

export function nombreEspecialista(clave) {
  return ESPECIALISTAS_INFO[clave]?.nombre || clave || "Sin especialista";
}

export function infoEstado(estado) {
  return ESTADOS_INFO[estado] || { etiqueta: estado || "Desconocido", tono: "neutro" };
}

export function formatearFecha(iso) {
  if (!iso) return "No disponible";
  try {
    const fecha = new Date(iso);
    if (Number.isNaN(fecha.getTime())) return iso;
    return fecha.toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" });
  } catch {
    return iso;
  }
}

export function formatearDuracion(ms) {
  if (typeof ms !== "number" || Number.isNaN(ms)) return "No disponible";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function esEjecucionPruebaSintetica(item) {
  if (!item) return false;
  const id = String(item.id_ejecucion || "").toLowerCase();
  const sol = String(item.solicitud || "").toUpperCase();
  return id.includes("prueba") || sol.includes("NO GEMINI REAL") || sol.includes("PRUEBA PERSISTENCIA");
}
