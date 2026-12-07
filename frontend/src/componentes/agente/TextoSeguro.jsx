// Renderizador seguro de texto estructurado (subconjunto básico de Markdown) sin HTML crudo.
// Nunca usa `dangerouslySetInnerHTML`: toda cadena generada por Gemini se trata como datos
// no confiables y se renderiza exclusivamente mediante nodos React escapados.

const REGEX_INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g;

function renderInline(linea, prefijo) {
  const fragmentos = String(linea).split(REGEX_INLINE);
  return fragmentos.map((parte, idx) => {
    const clave = `${prefijo}-${idx}`;
    if (parte.startsWith("**") && parte.endsWith("**") && parte.length > 4) {
      return <strong key={clave}>{parte.slice(2, -2)}</strong>;
    }
    if (parte.startsWith("`") && parte.endsWith("`") && parte.length > 2) {
      return (
        <code key={clave} className="agente-inline-code">
          {parte.slice(1, -1)}
        </code>
      );
    }
    if (parte.startsWith("*") && parte.endsWith("*") && parte.length > 2) {
      return <em key={clave}>{parte.slice(1, -1)}</em>;
    }
    return parte;
  });
}

export default function TextoSeguro({ texto }) {
  if (!texto || typeof texto !== "string") return null;

  const lineas = texto.replace(/\r\n/g, "\n").split("\n");
  const bloques = [];
  let i = 0;

  while (i < lineas.length) {
    const cruda = lineas[i];
    const limpia = cruda.trim();

    if (!limpia) {
      i += 1;
      continue;
    }

    // Encabezados (#, ##, ###)
    const matchEnc = limpia.match(/^(#{1,3})\s+(.+)$/);
    if (matchEnc) {
      bloques.push({ tipo: "encabezado", nivel: matchEnc[1].length, texto: matchEnc[2] });
      i += 1;
      continue;
    }

    // Lista no ordenada (- o *)
    if (/^[-*•]\s+/.test(limpia)) {
      const items = [];
      while (i < lineas.length && /^[-*•]\s+/.test(lineas[i].trim())) {
        items.push(lineas[i].trim().replace(/^[-*•]\s+/, ""));
        i += 1;
      }
      bloques.push({ tipo: "ul", items });
      continue;
    }

    // Lista numerada (1. 2. ...)
    if (/^\d+[.)]\s+/.test(limpia)) {
      const items = [];
      while (i < lineas.length && /^\d+[.)]\s+/.test(lineas[i].trim())) {
        items.push(lineas[i].trim().replace(/^\d+[.)]\s+/, ""));
        i += 1;
      }
      bloques.push({ tipo: "ol", items });
      continue;
    }

    // Párrafo continuo
    const parrafo = [];
    while (
      i < lineas.length &&
      lineas[i].trim() !== "" &&
      !/^(#{1,3})\s+/.test(lineas[i].trim()) &&
      !/^[-*•]\s+/.test(lineas[i].trim()) &&
      !/^\d+[.)]\s+/.test(lineas[i].trim())
    ) {
      parrafo.push(lineas[i].trim());
      i += 1;
    }
    bloques.push({ tipo: "p", texto: parrafo.join(" ") });
  }

  return (
    <div className="agente-markdown">
      {bloques.map((b, idx) => {
        if (b.tipo === "encabezado") {
          return (
            <h4 key={idx} className={`agente-markdown__h agente-markdown__h--${b.nivel}`}>
              {renderInline(b.texto, `h-${idx}`)}
            </h4>
          );
        }
        if (b.tipo === "ul") {
          return (
            <ul key={idx} className="agente-markdown__lista">
              {b.items.map((item, j) => (
                <li key={j}>{renderInline(item, `ul-${idx}-${j}`)}</li>
              ))}
            </ul>
          );
        }
        if (b.tipo === "ol") {
          return (
            <ol key={idx} className="agente-markdown__lista agente-markdown__lista--num">
              {b.items.map((item, j) => (
                <li key={j}>{renderInline(item, `ol-${idx}-${j}`)}</li>
              ))}
            </ol>
          );
        }
        return (
          <p key={idx} className="agente-markdown__p">
            {renderInline(b.texto, `p-${idx}`)}
          </p>
        );
      })}
    </div>
  );
}
