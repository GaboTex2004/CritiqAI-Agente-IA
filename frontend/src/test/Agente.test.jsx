import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.jsx";
import PaginaAgente from "../componentes/agente/PaginaAgente.jsx";

// ---------------------------------------------------------------------------
// Fixtures reales alineados con api/esquemas_agente.py y agente/orquestador.py
// (100 % offline: nunca realizan llamadas a Gemini ni al servidor en vivo)
// ---------------------------------------------------------------------------
const HEALTH_OK = {
  estado: "ok",
  modelo_cargado: true,
  modelo: "Regresión Logística",
};

const STATUS_HABILITADO = {
  agente_habilitado: true,
  api_key_configurada: true,
  conectividad_gemini_verificada: false,
  nota_conectividad:
    "Este endpoint reporta únicamente la configuración local sin realizar llamadas externas a Gemini.",
  error_configuracion: null,
  modelo_gemini: "gemini-3.1-flash-lite",
  modelo_router: "gemini-3.1-flash-lite",
  clasificador_original_disponible: true,
  modelo_clasificador: "Regresión Logística",
  especialistas_disponibles: [
    "analisis_individual",
    "atencion_cliente",
    "analisis_grupal",
    "general",
  ],
  herramientas_disponibles: [
    "clasificar_resena",
    "clasificar_lote_resenas",
    "consultar_historial_resenas",
  ],
  limites: {
    max_pasos: 6,
    max_llamadas_herramienta: 5,
    max_llamadas_llm: 6,
    timeout_segundos: 60,
    umbral_confianza_router: 0.65,
    max_caracteres_solicitud: 12000,
    max_resenas_lote_agente: 50,
    max_registros_historial_agente: 50,
  },
};

const STATUS_DESHABILITADO = {
  ...STATUS_HABILITADO,
  agente_habilitado: false,
  api_key_configurada: false,
  error_configuracion: null,
};

const RESPUESTA_INDIVIDUAL = {
  id_ejecucion: "ag-20261206-120000-ind001",
  estado: "ok",
  solicitud: "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes.",
  especialista: "analisis_individual",
  confianza_router: 0.94,
  motivo_router: "El usuario solicita analizar una reseña individual con recomendaciones.",
  respuesta:
    "## Diagnóstico\nLa reseña presenta un sentimiento **negativo** confirmado por el clasificador.\n\n- Revisar control de calidad de empaque.\n- Mejorar tiempo de respuesta de soporte.",
  clasificaciones: [
    {
      texto: "El producto llegó roto y nadie respondió mis mensajes.",
      sentimiento: "negativo",
      confianza: 0.912,
      probabilidades: { positivo: 0.088, negativo: 0.912 },
      terminos_clave: [
        { termino: "roto", aporte: -1.42 },
        { termino: "nadie", aporte: -0.78 },
        { termino: "producto", aporte: 0.12 },
      ],
    },
  ],
  estadisticas: null,
  borrador_respuesta_cliente: null,
  registros_historial: [],
  herramientas_ejecutadas: ["clasificar_resena"],
  errores: [],
  traza: {
    execution_id: "ag-20261206-120000-ind001",
    timestamp_utc: "2026-12-06T12:00:00Z",
    herramientas_autorizadas: ["clasificar_resena"],
    llamadas_router: 1,
    llamadas_llm: 3,
    solicitudes_herramienta_recibidas: 1,
    llamadas_herramienta_ejecutadas: 1,
    tokens_entrada: 420,
    tokens_salida: 135,
    duracion_total_ms: 1450.5,
    eventos: [
      { orden: 1, tipo: "inicio", estado: "ok", duracion_ms: 0 },
      { orden: 2, tipo: "inicio_router", estado: "ok", duracion_ms: 0 },
      { orden: 3, tipo: "resultado_router", estado: "ok", duracion_ms: 320, detalle: "especialista=analisis_individual" },
      { orden: 4, tipo: "especialista_seleccionado", estado: "ok", duracion_ms: 0 },
      {
        orden: 5,
        tipo: "solicitud_herramienta",
        estado: "ok",
        herramienta: "clasificar_resena",
        argumentos: { texto: "El producto llegó roto y nadie respondió mis mensajes." },
        duracion_ms: 0,
      },
      {
        orden: 6,
        tipo: "herramienta_ejecutada",
        estado: "exitosa",
        herramienta: "clasificar_resena",
        resultado: { sentimiento: "negativo", confianza: 0.912 },
        duracion_ms: 18.4,
      },
      { orden: 7, tipo: "fin", estado: "ok", duracion_ms: 1450.5 },
    ],
  },
  metricas_ejecucion: {
    llamadas_router: 1,
    llamadas_llm: 3,
    solicitudes_herramienta_recibidas: 1,
    llamadas_herramienta_ejecutadas: 1,
    tokens_entrada: 420,
    tokens_salida: 135,
    duracion_total_ms: 1450.5,
    traza_persistida: true,
  },
};

const RESPUESTA_ATENCION_CLIENTE = {
  ...RESPUESTA_INDIVIDUAL,
  id_ejecucion: "ag-20261206-120500-atc002",
  solicitud: "Un cliente escribió: El pedido llegó tarde y estoy decepcionado. Ayúdame a responderle.",
  especialista: "atencion_cliente",
  confianza_router: 0.96,
  motivo_router: "El usuario solicita un borrador de respuesta para un cliente.",
  respuesta: "Se clasificó la reseña como negativa y se preparó una respuesta empática.",
  borrador_respuesta_cliente:
    "Hola, lamentamos mucho la demora en tu pedido. Queremos revisar tu caso de inmediato para ofrecerte una solución.",
};

const RESPUESTA_GRUPAL_PARCIAL = {
  id_ejecucion: "ag-20261206-121000-grp003",
  estado: "resultado_parcial",
  solicitud: "Analiza estas reseñas: Excelente producto; El pedido llegó roto; ???",
  especialista: "analisis_grupal",
  confianza_router: 0.92,
  motivo_router: "El usuario entregó varias reseñas para estadísticas de lote.",
  respuesta: "Se procesaron 2 de 3 reseñas válidas (50 % positivas y 50 % negativas).",
  clasificaciones: [
    {
      texto: "Excelente producto",
      sentimiento: "positivo",
      confianza: 0.95,
      probabilidades: { positivo: 0.95, negativo: 0.05 },
      terminos_clave: [{ termino: "excelente", aporte: 1.6 }],
    },
    {
      texto: "El pedido llegó roto",
      sentimiento: "negativo",
      confianza: 0.89,
      probabilidades: { positivo: 0.11, negativo: 0.89 },
      terminos_clave: [{ termino: "roto", aporte: -1.4 }],
    },
  ],
  estadisticas: {
    estado: "parcial",
    total_recibidas: 3,
    total_procesadas: 2,
    total_omitidas: 1,
    conteos_por_sentimiento: { positivo: 1, negativo: 1 },
    porcentajes_por_sentimiento: { positivo: 50.0, negativo: 50.0 },
    confianza_media: 0.92,
    omitidas: [{ indice: 3, texto: "???", motivo: "Sin palabras analizables." }],
  },
  borrador_respuesta_cliente: null,
  registros_historial: [],
  herramientas_ejecutadas: ["clasificar_lote_resenas"],
  errores: [],
  traza: {
    execution_id: "ag-20261206-121000-grp003",
    herramientas_autorizadas: ["clasificar_lote_resenas", "consultar_historial_resenas"],
    eventos: [
      { orden: 1, tipo: "inicio_router", estado: "ok" },
      { orden: 2, tipo: "herramienta_ejecutada", estado: "parcial", herramienta: "clasificar_lote_resenas" },
    ],
  },
  metricas_ejecucion: {
    llamadas_router: 1,
    llamadas_llm: 3,
    solicitudes_herramienta_recibidas: 1,
    llamadas_herramienta_ejecutadas: 1,
    tokens_entrada: 510,
    tokens_salida: 180,
    duracion_total_ms: 1750,
    traza_persistida: true,
  },
};

const RESPUESTA_HISTORIAL = {
  id_ejecucion: "ag-20261206-121500-hst004",
  estado: "ok",
  solicitud: "Consulta las últimas cinco reseñas analizadas.",
  especialista: "analisis_grupal",
  confianza_router: 0.91,
  motivo_router: "Consulta de historial previo en SQLite.",
  respuesta: "Estos son los registros históricos almacenados previamente en SQLite.",
  clasificaciones: [],
  estadisticas: null,
  borrador_respuesta_cliente: null,
  registros_historial: [
    {
      id: 2,
      fecha: "2026-12-06T10:15:00Z",
      texto: "Muy buena calidad y entrega puntual.",
      sentimiento: "positivo",
      confianza: 0.94,
    },
    {
      id: 1,
      fecha: "2026-12-06T09:10:00Z",
      texto: "Llegó dañado y sin manual.",
      sentimiento: "negativo",
      confianza: 0.88,
    },
  ],
  herramientas_ejecutadas: ["consultar_historial_resenas"],
  errores: [],
  traza: {
    execution_id: "ag-20261206-121500-hst004",
    herramientas_autorizadas: ["clasificar_lote_resenas", "consultar_historial_resenas"],
    eventos: [
      { orden: 1, tipo: "inicio_router", estado: "ok" },
      { orden: 2, tipo: "herramienta_ejecutada", estado: "exitosa", herramienta: "consultar_historial_resenas" },
    ],
  },
  metricas_ejecucion: {
    llamadas_router: 1,
    llamadas_llm: 3,
    solicitudes_herramienta_recibidas: 1,
    llamadas_herramienta_ejecutadas: 1,
    tokens_entrada: 310,
    tokens_salida: 95,
    duracion_total_ms: 820,
    traza_persistida: true,
  },
};

function respuestaJson(datos, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(datos),
  });
}

function crearEstadoInicial(sobrescrituras = {}) {
  return {
    subvista: "consulta",
    solicitud: "",
    resultado: null,
    statusHttp: 200,
    filtrosHistorial: { especialidad: "", estado: "", offset: 0 },
    ...sobrescrituras,
  };
}

function renderPaginaAgenteConEstado(inicial = {}) {
  let estadoActual = crearEstadoInicial(inicial);
  const Wrapper = () => {
    const [est, setEst] = useStateLocal(estadoActual);
    estadoActual = est;
    return <PaginaAgente estadoPersistente={est} onActualizarEstado={setEst} />;
  };
  return render(<Wrapper />);
}

// Pequeño helper para evitar importar React completo innecesariamente en Wrapper
import { useState as useStateLocal } from "react";

describe("CritiqAI Agent — Interfaz React del Asistente IA", () => {
  let fetchMock;
  let clipboardMock;

  beforeEach(() => {
    fetchMock = vi.fn();
    global.fetch = fetchMock;
    clipboardMock = { writeText: vi.fn().mockResolvedValue(undefined) };
    Object.defineProperty(navigator, "clipboard", {
      value: clipboardMock,
      configurable: true,
      writable: true,
    });
    window.history.replaceState({}, "", "/");
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  // -------------------------------------------------------------------------
  // 1. Navegación, estado persistente entre pestañas y cero llamadas a Gemini
  // -------------------------------------------------------------------------
  it("navega a Asistente IA desde App, consulta /api/agent/status sin invocar /consult y preserva el estado entre pestañas", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/health") return respuestaJson(HEALTH_OK);
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(RESPUESTA_INDIVIDUAL);
      return respuestaJson({}, 404);
    });

    render(<App />);

    // Todas las pestañas del primer parcial permanecen presentes junto a Asistente IA
    expect(screen.getByRole("button", { name: "Analizar una reseña" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Analizar un archivo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Historial de análisis" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cómo se entrenó" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Asistente IA/i }));

    await waitFor(() => {
      expect(screen.getByText(/Agente configurado \(sin prueba de red\)/i)).toBeInTheDocument();
    });

    // Verificar que al entrar no se disparó POST /api/agent/consult
    const llamadasConsult = fetchMock.mock.calls.filter(([u]) => u === "/api/agent/consult");
    expect(llamadasConsult).toHaveLength(0);

    // Ejecutar una consulta y verificar resultado
    const textarea = screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i);
    fireEvent.change(textarea, {
      target: { value: "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText(/Resultado del modelo original — Regresión Logística/i)).toBeInTheDocument();
    });

    // Cambiar a una pestaña del 1er parcial y regresar a Asistente IA -> estado preservado
    fireEvent.click(screen.getByRole("button", { name: "Analizar una reseña" }));
    expect(screen.queryByText(/Asistente inteligente de reseñas/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Asistente IA/i }));
    await waitFor(() => {
      expect(screen.getByText(/Agente configurado \(sin prueba de red\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Resultado del modelo original — Regresión Logística/i)).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // 2. Estado habilitado, configuración técnica, deshabilitado y error de red
  // -------------------------------------------------------------------------
  it("muestra configuración técnica colapsable en modo habilitado sin afirmar conectividad en vivo", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();

    await waitFor(() => {
      expect(screen.getByText(/Agente configurado \(sin prueba de red\)/i)).toBeInTheDocument();
    });
    expect(screen.queryByText("gemini-3.1-flash-lite")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Configuración técnica/i }));
    expect(screen.getAllByText("gemini-3.1-flash-lite").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/60 s/i)).toBeInTheDocument();
  });

  it("muestra aviso claro y deshabilita el envío cuando el agente está deshabilitado", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_DESHABILITADO);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();

    await waitFor(() => {
      expect(screen.getByText(/Asistente IA no habilitado actualmente/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/GEMINI_API_KEY/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: "Analiza esta reseña: Buen producto." },
    });
    expect(screen.getByRole("button", { name: /Consultar asistente/i })).toBeDisabled();
  });

  it("informa error de conexión cuando falla /api/agent/status", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    renderPaginaAgenteConEstado();

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Error de conexión con la API/i);
    });
  });

  // -------------------------------------------------------------------------
  // 3. Acciones rápidas: solo rellenan el textarea sin autoenviar ni forzar ruta
  // -------------------------------------------------------------------------
  it("las 4 acciones rápidas rellenan el campo de entrada sin enviar automáticamente ni elegir especialista", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => {
      expect(screen.getByText("Analizar una reseña")).toBeInTheDocument();
    });

    expect(screen.getByText("Responder a un cliente")).toBeInTheDocument();
    expect(screen.getByText("Analizar varias reseñas")).toBeInTheDocument();
    expect(screen.getByText("Consultar historial")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Responder a un cliente/i }));

    const textarea = screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i);
    expect(textarea.value).toContain("El pedido llegó tarde y estoy decepcionado");

    const llamadasConsult = fetchMock.mock.calls.filter(([u]) => u === "/api/agent/consult");
    expect(llamadasConsult).toHaveLength(0);
  });

  // -------------------------------------------------------------------------
  // 4. Validaciones, bloqueo de concurrencia y espera honesta cancelable
  // -------------------------------------------------------------------------
  it("valida longitud máxima > 12 000 caracteres, evita doble envío concurrente y permite dejar de esperar", async () => {
    let resolverFetch;
    fetchMock.mockImplementation((url, opts) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") {
        return new Promise((resolve, reject) => {
          resolverFetch = resolve;
          opts?.signal?.addEventListener("abort", () => {
            const err = new Error("Aborted");
            err.name = "AbortError";
            reject(err);
          });
        });
      }
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => {
      expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument();
    });

    const textarea = screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i);
    const botonEnviar = screen.getByRole("button", { name: /Consultar asistente/i });

    // Vacío -> botón deshabilitado
    expect(botonEnviar).toBeDisabled();

    // Supera 12 000 caracteres -> botón deshabilitado
    fireEvent.change(textarea, { target: { value: "a".repeat(12_001) } });
    expect(botonEnviar).toBeDisabled();

    // Solicitud válida -> 1 envío, bloqueo de reenvíos simultáneos y panel honesto de espera
    fireEvent.change(textarea, { target: { value: "Analiza esta reseña: Producto excelente." } });
    expect(botonEnviar).not.toBeDisabled();

    fireEvent.click(botonEnviar);
    fireEvent.click(botonEnviar); // segundo clic inmediato ignorado

    const llamadasConsult = fetchMock.mock.calls.filter(([u]) => u === "/api/agent/consult");
    expect(llamadasConsult).toHaveLength(1);
    expect(screen.getByText(/El asistente está procesando tu consulta/i)).toBeInTheDocument();

    // Detener espera en el navegador con mensaje honesto
    fireEvent.click(screen.getByRole("button", { name: /Dejar de esperar/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Se detuvo la espera en el navegador/i);
    });
    expect(resolverFetch).toBeDefined();
  });

  // -------------------------------------------------------------------------
  // 5. Clasificación individual + Panel expandible Proceso del agente + Métricas
  // -------------------------------------------------------------------------
  it("renderiza clasificación individual verificada, tarjeta del Router y traza expandible con Patrón 7 y Patrón 1", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(RESPUESTA_INDIVIDUAL);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: RESPUESTA_INDIVIDUAL.solicitud },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText(/Resultado del modelo original — Regresión Logística/i)).toBeInTheDocument();
    });

    // Tarjeta del especialista (Patrón 7)
    expect(screen.getByText(/Patrón 7 · Router y especialistas/i)).toBeInTheDocument();
    expect(screen.getByText("Análisis individual")).toBeInTheDocument();
    expect(screen.getByText(/Confianza de enrutamiento declarada por el LLM/i)).toBeInTheDocument();

    // Clasificación real del modelo original
    expect(screen.getByText("Sentimiento: Negativo")).toBeInTheDocument();
    expect(screen.getByText("91.2 %")).toBeInTheDocument();
    expect(screen.getByText("roto")).toBeInTheDocument();

    // Panel Proceso del agente colapsado por defecto y expandible con un clic
    const toggleTraza = screen.getByRole("button", { name: /Proceso del agente/i });
    expect(toggleTraza).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggleTraza);
    expect(toggleTraza).toHaveAttribute("aria-expanded", "true");

    expect(screen.getByText(/Traza persistida en SQLite/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Patrón 7 — Router y especialistas/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Patrón 1 — Tool Use/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("clasificar_resena").length).toBeGreaterThanOrEqual(1);

    // Copiar respuesta
    fireEvent.click(screen.getByRole("button", { name: /Copiar respuesta del asistente/i }));
    await waitFor(() => {
      expect(clipboardMock.writeText).toHaveBeenCalledWith(RESPUESTA_INDIVIDUAL.respuesta);
      expect(screen.getByText("Copiada")).toBeInTheDocument();
    });
  });

  // -------------------------------------------------------------------------
  // 6. Atención al cliente: borrador editable localmente, restaurable y copiable
  // -------------------------------------------------------------------------
  it("muestra borrador editable y copiable para atención al cliente sin afirmar envío automático", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(RESPUESTA_ATENCION_CLIENTE);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: RESPUESTA_ATENCION_CLIENTE.solicitud },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText("Respuesta sugerida para el cliente")).toBeInTheDocument();
    });
    expect(screen.getByText(/No enviado al cliente/i)).toBeInTheDocument();

    const editor = screen.getByLabelText(/Editar borrador de respuesta sugerida/i);
    expect(editor.value).toContain("lamentamos mucho la demora");

    fireEvent.change(editor, { target: { value: "Hola Juan, disculpa la demora." } });
    fireEvent.click(screen.getByRole("button", { name: /Copiar borrador/i }));
    await waitFor(() => {
      expect(clipboardMock.writeText).toHaveBeenCalledWith("Hola Juan, disculpa la demora.");
      expect(screen.getByText("Copiado")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Restaurar borrador/i }));
    expect(editor.value).toContain("lamentamos mucho la demora");
  });

  // -------------------------------------------------------------------------
  // 7. Análisis grupal con estadísticas deterministas, dona SVG y resultado parcial
  // -------------------------------------------------------------------------
  it("renderiza estadísticas grupales deterministas, dona SVG y reseñas omitidas sin categoría neutra", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(RESPUESTA_GRUPAL_PARCIAL);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: RESPUESTA_GRUPAL_PARCIAL.solicitud },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText("Resumen estadístico del lote")).toBeInTheDocument();
    });

    expect(screen.getAllByText(/Resultado parcial/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Reseñas omitidas \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Reseña #3:/i)).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /Distribución real: 50\.0 % positivas \(1\) y 50\.0 % negativas \(1\)/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/no existen categorías neutras/i)).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // 8. Tabla de historial de reseñas en SQLite y estado sin_datos
  // -------------------------------------------------------------------------
  it("renderiza tabla de registros históricos SQLite en modo solo lectura", async () => {
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(RESPUESTA_HISTORIAL);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: RESPUESTA_HISTORIAL.solicitud },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText(/Registros históricos consultados \(2\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Solo lectura \(no reclasificadas\)/i)).toBeInTheDocument();
    expect(screen.getByText("Muy buena calidad y entrega puntual.")).toBeInTheDocument();
    expect(screen.getByText("Llegó dañado y sin manual.")).toBeInTheDocument();
  });

  it("maneja correctamente estado sin_datos", async () => {
    const sinDatos = {
      ...RESPUESTA_HISTORIAL,
      estado: "sin_datos",
      registros_historial: [],
      respuesta: "El historial en SQLite está vacío actualmente.",
    };
    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(sinDatos);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: "Consulta historial" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText("Sin datos registrados")).toBeInTheDocument();
    });
  });

  // -------------------------------------------------------------------------
  // 9. Errores controlados: error_herramienta, herramienta_rechazada, traza no persistida,
  //    requiere_aclaracion, fuera_de_alcance y HTTP 502/504 con RespuestaAgente
  // -------------------------------------------------------------------------
  it("en error_herramienta nunca muestra tarjetas de clasificación falsas e informa fallo de persistencia y herramienta rechazada en traza", async () => {
    const errorHerr = {
      id_ejecucion: "ag-20261206-122000-err005",
      estado: "error_herramienta",
      solicitud: "Analiza esta reseña: texto",
      especialista: "analisis_individual",
      confianza_router: 0.9,
      motivo_router: "Análisis individual solicitado.",
      respuesta: "No fue posible obtener la clasificación del modelo original.",
      clasificaciones: [],
      estadisticas: null,
      borrador_respuesta_cliente: null,
      registros_historial: [],
      herramientas_ejecutadas: ["clasificar_resena"],
      errores: ["Error controlado: modelo temporalmente indisponible."],
      traza: {
        execution_id: "ag-20261206-122000-err005",
        herramientas_autorizadas: ["clasificar_resena"],
        eventos: [
          { orden: 1, tipo: "inicio_router", estado: "ok" },
          {
            orden: 2,
            tipo: "herramienta_rechazada",
            estado: "error",
            herramienta: "consultar_historial_resenas",
            error: "Herramienta no autorizada para analisis_individual.",
          },
          {
            orden: 3,
            tipo: "herramienta_error",
            estado: "error",
            herramienta: "clasificar_resena",
            error: "Modelo indisponible.",
          },
        ],
      },
      metricas_ejecucion: {
        llamadas_router: 1,
        llamadas_llm: 2,
        solicitudes_herramienta_recibidas: 2,
        llamadas_herramienta_ejecutadas: 1,
        tokens_entrada: 210,
        tokens_salida: 45,
        duracion_total_ms: 420,
        traza_persistida: false,
      },
    };

    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(errorHerr);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: errorHerr.solicitud },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/No se pudo completar la clasificación con el modelo original/i)
      ).toBeInTheDocument();
    });

    // Jamás debe renderizarse tarjeta de clasificación falsa
    expect(screen.queryByText(/Resultado del modelo original — Regresión Logística/i)).not.toBeInTheDocument();

    // Expandir traza y comprobar herramienta rechazada + aviso de traza no persistida
    fireEvent.click(screen.getByRole("button", { name: /Proceso del agente/i }));
    expect(screen.getByText(/La traza no pudo guardarse en SQLite/i)).toBeInTheDocument();
    expect(screen.getByText("Rechazada")).toBeInTheDocument();
    expect(screen.getByText(/Herramienta no autorizada para analisis_individual/i)).toBeInTheDocument();
  });

  it("maneja requiere_aclaracion, fuera_de_alcance y HTTP 504 preservando id_ejecucion y traza", async () => {
    const respuestas = [
      {
        id_ejecucion: "ag-acl-1",
        estado: "requiere_aclaracion",
        solicitud: "Analiza esta reseña",
        especialista: "general",
        confianza_router: 0.85,
        motivo_router: "Falta el texto de la reseña.",
        respuesta: "Por favor, proporciona el texto de la reseña que deseas analizar.",
        clasificaciones: [],
        herramientas_ejecutadas: [],
        errores: [],
        traza: { eventos: [{ orden: 1, tipo: "inicio_router", estado: "ok" }] },
        metricas_ejecucion: { llamadas_router: 1, llamadas_llm: 2, traza_persistida: true },
      },
      {
        id_ejecucion: "ag-fda-2",
        estado: "fuera_de_alcance",
        solicitud: "¿Cuál es la capital de Japón?",
        especialista: "general",
        confianza_router: 0.99,
        motivo_router: "Tema ajeno al análisis de reseñas.",
        respuesta: "Solo atiendo solicitudes relacionadas con reseñas de clientes en CritiqAI.",
        clasificaciones: [],
        herramientas_ejecutadas: [],
        errores: [],
        traza: { eventos: [{ orden: 1, tipo: "inicio_router", estado: "ok" }] },
        metricas_ejecucion: { llamadas_router: 1, llamadas_llm: 2, traza_persistida: true },
      },
      {
        id_ejecucion: "ag-504-3",
        estado: "error_llm",
        solicitud: "Analiza: buen producto",
        especialista: "ninguno",
        confianza_router: null,
        motivo_router: null,
        respuesta: "Se agotó el tiempo de espera al consultar Gemini.",
        clasificaciones: [],
        herramientas_ejecutadas: [],
        errores: ["Tiempo de espera agotado al consultar Gemini (60 s)."],
        traza: {
          eventos: [
            { orden: 1, tipo: "inicio_router", estado: "ok" },
            { orden: 2, tipo: "error_proveedor", estado: "error", error: "Timeout 60s" },
          ],
        },
        metricas_ejecucion: { llamadas_router: 1, llamadas_llm: 1, traza_persistida: true },
      },
    ];
    let turno = 0;

    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") {
        const resp = respuestas[turno];
        const status = turno === 2 ? 504 : 200;
        turno += 1;
        return respuestaJson(resp, status);
      }
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    const textarea = screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i);

    // 1) requiere_aclaracion
    fireEvent.change(textarea, { target: { value: "Analiza esta reseña" } });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));
    await waitFor(() => expect(screen.getByText("Se necesita información adicional")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Completar solicitud/i }));
    expect(document.activeElement).toBe(textarea);

    // 2) fuera_de_alcance
    fireEvent.change(textarea, { target: { value: "¿Cuál es la capital de Japón?" } });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));
    await waitFor(() =>
      expect(screen.getByText("Solicitud fuera del dominio de CritiqAI Agent")).toBeInTheDocument()
    );

    // 3) HTTP 504 estructurado
    fireEvent.change(textarea, { target: { value: "Analiza: buen producto" } });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));
    await waitFor(() =>
      expect(screen.getByText(/Tiempo de espera agotado al consultar Gemini \(HTTP 504\)/i)).toBeInTheDocument()
    );
    expect(screen.getAllByText("ag-504-3").length).toBeGreaterThanOrEqual(1);
    fireEvent.click(screen.getByRole("button", { name: /Proceso del agente/i }));
    expect(screen.getByText("Timeout 60s")).toBeInTheDocument();
  });

  it("maneja HTTP 502 estructurado de error_router y error 404 al consultar detalle histórico", async () => {
    const errRouter = {
      id_ejecucion: "ag-502-rtr",
      estado: "error_router",
      solicitud: "Consulta compleja",
      especialista: "ninguno",
      confianza_router: null,
      motivo_router: null,
      respuesta: "El enrutador devolvió una salida inválida.",
      clasificaciones: [],
      herramientas_ejecutadas: [],
      errores: ["Error estructurado en Router."],
      traza: {
        eventos: [{ orden: 1, tipo: "error_proveedor", estado: "error", error: "JSON inválido" }],
      },
      metricas_ejecucion: { llamadas_router: 1, llamadas_llm: 1, traza_persistida: true },
    };

    const listado1 = {
      total: 1,
      limit: 10,
      offset: 0,
      items: [
        {
          id_ejecucion: "ag-no-existe",
          fecha_inicio: "2026-12-06T12:00:00Z",
          fecha_fin: "2026-12-06T12:00:01Z",
          estado: "ok",
          solicitud: "Registro huérfano",
          especialista: "general",
          duracion_ms: 100,
          tiene_errores: false,
        },
      ],
    };

    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(errRouter, 502);
      if (url.startsWith("/api/agent/logs?")) return respuestaJson(listado1);
      if (url === "/api/agent/logs/ag-no-existe") {
        return respuestaJson({ error: "No se encontró la ejecución solicitada." }, 404);
      }
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    // Enviar con Ctrl+Enter
    const textarea = screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i);
    fireEvent.change(textarea, { target: { value: "Consulta compleja" } });
    fireEvent.keyDown(textarea, { key: "Enter", ctrlKey: true });

    await waitFor(() => {
      expect(
        screen.getByText(/El enrutador no pudo clasificar la solicitud de forma segura/i)
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Sin especialista asignado")).toBeInTheDocument();

    // Ir a historial e intentar abrir detalle inexistente (404)
    fireEvent.click(screen.getByRole("tab", { name: /Historial de ejecuciones/i }));
    await waitFor(() => expect(screen.getByText("Registro huérfano")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Ver detalle/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/No se encontró la ejecución solicitada/i);
    });
  });

  // -------------------------------------------------------------------------
  // 10. Historial de ejecuciones, filtros, registro sintético y Ver detalle
  // -------------------------------------------------------------------------
  it("lista el historial paginado, distingue Prueba técnica, filtra y abre Ver detalle sin llamar a Gemini", async () => {
    const listadoPagina1 = {
      total: 12,
      limit: 10,
      offset: 0,
      items: [
        {
          id_ejecucion: "ag-20261206-120000-ind001",
          fecha_inicio: "2026-12-06T12:00:00Z",
          fecha_fin: "2026-12-06T12:00:02Z",
          estado: "ok",
          solicitud: "Analiza esta reseña: Excelente compra.",
          especialista: "analisis_individual",
          duracion_ms: 1450,
          tiene_errores: false,
        },
        {
          id_ejecucion: "ag-prueba-persistencia-fase5",
          fecha_inicio: "2026-12-06T11:00:00Z",
          fecha_fin: "2026-12-06T11:00:01Z",
          estado: "ok",
          solicitud: "[PRUEBA PERSISTENCIA FASE 5 - NO GEMINI REAL]",
          especialista: "analisis_individual",
          duracion_ms: 12,
          tiene_errores: false,
        },
      ],
    };

    const detalleSintetico = {
      ...RESPUESTA_INDIVIDUAL,
      id_ejecucion: "ag-prueba-persistencia-fase5",
      fecha_inicio: "2026-12-06T11:00:00Z",
      fecha_fin: "2026-12-06T11:00:01Z",
      solicitud: "[PRUEBA PERSISTENCIA FASE 5 - NO GEMINI REAL]",
    };

    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url.startsWith("/api/agent/logs?")) return respuestaJson(listadoPagina1);
      if (url === "/api/agent/logs/ag-prueba-persistencia-fase5") {
        return respuestaJson(detalleSintetico);
      }
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("tab", { name: /Historial de ejecuciones/i }));

    await waitFor(() => {
      expect(screen.getByText("Analiza esta reseña: Excelente compra.")).toBeInTheDocument();
    });
    expect(screen.getByText("Prueba técnica")).toBeInTheDocument();

    // Aplicar filtro de especialista y verificar parámetros enviados al backend
    fireEvent.change(screen.getByLabelText("Especialista"), {
      target: { value: "analisis_individual" },
    });
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) =>
          String(u).includes("/api/agent/logs?limit=10&offset=0&especialista=analisis_individual")
        )
      ).toBe(true);
    });

    // Abrir detalle del registro sintético
    const botonesDetalle = screen.getAllByRole("button", { name: /Ver detalle/i });
    fireEvent.click(botonesDetalle[1]);

    await waitFor(() => {
      expect(screen.getByText("Registro de prueba técnica")).toBeInTheDocument();
    });
    // En detalle histórico, Proceso del agente inicia abierto
    expect(screen.getByRole("button", { name: /Proceso del agente/i })).toHaveAttribute(
      "aria-expanded",
      "true"
    );

    // Volver al listado conservando el filtro seleccionado
    fireEvent.click(screen.getByRole("button", { name: /Volver al historial/i }));
    await waitFor(() => {
      expect(screen.getByLabelText("Especialista")).toHaveValue("analisis_individual");
    });

    // Ninguna llamada a /api/agent/consult durante toda la navegación histórica
    expect(fetchMock.mock.calls.filter(([u]) => u === "/api/agent/consult")).toHaveLength(0);
  });

  // -------------------------------------------------------------------------
  // 11. Seguridad XSS: nunca ejecutar HTML o scripts provenientes de Gemini
  // -------------------------------------------------------------------------
  it("escapa completamente etiquetas HTML y scripts inyectados en la respuesta de Gemini y reseñas", async () => {
    window.__xssEjecutado = false;
    const cargaMaliciosa =
      'Texto normal <script>window.__xssEjecutado=true</script><img src="x" onerror="window.__xssEjecutado=true" /> **seguro**';

    const respuestaXss = {
      ...RESPUESTA_INDIVIDUAL,
      respuesta: cargaMaliciosa,
      clasificaciones: [
        {
          texto: '<img src=x onerror="window.__xssEjecutado=true"> reseña maliciosa',
          sentimiento: "negativo",
          confianza: 0.85,
          probabilidades: { positivo: 0.15, negativo: 0.85 },
          terminos_clave: [],
        },
      ],
    };

    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(respuestaXss);
      return respuestaJson({}, 404);
    });

    const { container } = renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: "Prueba XSS" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText(/Texto normal/i)).toBeInTheDocument();
    });

    // Cero nodos <script> o <img> inyectados en el DOM y la etiqueta literal queda escapada
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(window.__xssEjecutado).toBe(false);
    expect(container.textContent).toContain("<script>window.__xssEjecutado=true</script>");
    expect(within(container).getByText("seguro").tagName).toBe("STRONG");
  });

  // -------------------------------------------------------------------------
  // 12. Regresión visual: fallo del Router (HTTP 502) nunca muestra inicio_router como Completado
  // -------------------------------------------------------------------------
  it("cuando el Router falla por error del proveedor (HTTP 502), inicio_router se muestra como Iniciado y nunca como decisión completada", async () => {
    const respuestaFalloRouter = {
      id_ejecucion: "ag-20261206-210000-rtr502",
      estado: "error_llm",
      solicitud: "Analiza esta reseña: El producto llegó roto y nadie respondió mis mensajes.",
      especialista: "ninguno",
      confianza_router: null,
      motivo_router: null,
      respuesta:
        "No fue posible procesar tu solicitud en este momento: Error del proveedor Gemini (código 400).",
      clasificaciones: [],
      estadisticas: null,
      borrador_respuesta_cliente: null,
      registros_historial: [],
      herramientas_ejecutadas: [],
      errores: ["Error del proveedor Gemini (código 400)."],
      traza: {
        execution_id: "ag-20261206-210000-rtr502",
        herramientas_autorizadas: [],
        eventos: [
          { orden: 1, tipo: "inicio", estado: "ok", duracion_ms: 0 },
          { orden: 2, tipo: "solicitud_validada", estado: "ok", duracion_ms: 0 },
          {
            orden: 3,
            tipo: "inicio_router",
            estado: "ok",
            detalle: "modelo_router=gemini-3.1-flash-lite, umbral=0.6",
            duracion_ms: 0,
          },
          {
            orden: 4,
            tipo: "error_proveedor",
            estado: "error_llm",
            error: "Error del proveedor Gemini (código 400).",
            duracion_ms: 410,
          },
          {
            orden: 5,
            tipo: "fin",
            estado: "error_llm",
            duracion_ms: 412,
          },
        ],
      },
      metricas_ejecucion: {
        llamadas_router: 1,
        llamadas_llm: 1,
        solicitudes_herramienta_recibidas: 0,
        llamadas_herramienta_ejecutadas: 0,
        tokens_entrada: 0,
        tokens_salida: 0,
        duracion_total_ms: 412,
        traza_persistida: true,
      },
    };

    fetchMock.mockImplementation((url) => {
      if (url === "/api/agent/status") return respuestaJson(STATUS_HABILITADO);
      if (url === "/api/agent/consult") return respuestaJson(respuestaFalloRouter, 502);
      return respuestaJson({}, 404);
    });

    renderPaginaAgenteConEstado();
    await waitFor(() => expect(screen.getByText(/Agente configurado/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/Escribe tu consulta en lenguaje natural/i), {
      target: { value: respuestaFalloRouter.solicitud },
    });
    fireEvent.click(screen.getByRole("button", { name: /Consultar asistente/i }));

    await waitFor(() => {
      expect(screen.getByText("Error controlado al comunicarse con Gemini")).toBeInTheDocument();
    });

    // Encabezado honesto y tarjeta de especialista vacía
    expect(
      screen.getByText(/Respuesta controlada del sistema · Sin especialista asignado/i)
    ).toBeInTheDocument();
    expect(screen.getByText("Sin especialista asignado")).toBeInTheDocument();
    expect(screen.queryByText(/Resultado del modelo original — Regresión Logística/i)).not.toBeInTheDocument();

    // Abrir Proceso del agente y comprobar mapeo honesto de eventos
    fireEvent.click(screen.getByRole("button", { name: /Proceso del agente/i }));
    expect(screen.getByText("Router falló antes de seleccionar especialista")).toBeInTheDocument();
    expect(screen.getByText("Inicio del análisis del Router")).toBeInTheDocument();
    expect(screen.getByText("Iniciado")).toBeInTheDocument();
    expect(screen.getByText("Finalizada con error")).toBeInTheDocument();

    // Nunca debe aparecer "Router analizó la intención", "Completado" ni etapas posteriores falsas
    expect(screen.queryByText("Router analizó la intención")).not.toBeInTheDocument();
    expect(screen.queryByText("Completado")).not.toBeInTheDocument();
    expect(screen.queryByText("Decisión estructurada del Router")).not.toBeInTheDocument();
    expect(screen.queryByText("Especialista seleccionado", { selector: ".ag-evento__nombre" })).not.toBeInTheDocument();
  });
});
