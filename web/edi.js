"use strict";
/* Editor EDI de tres paneles: original intacto · interpretación · observaciones. Más flujo, correcciones y comparación. */
let ediSel = null;

async function verEdi(id) {
  const turno = ++pintado;
  modulo = menu.modulos.find(m => m.id === "edi") || modulo;
  if (!menu.modulos.some(m => m.id === "edi")) return pintar();
  let r;
  try { r = await api("edi/" + id); } catch (e) { return avisar(e.message, true); }
  if (turno !== pintado) return;
  if (ediBlobUrl) { URL.revokeObjectURL(ediBlobUrl); ediBlobUrl = null; }
  ediBlobUrl = URL.createObjectURL(new Blob([r.original], { type: "text/plain" }));
  ediSel = null;
  $("#titulo").textContent = `Mensaje EDI #${r.id} · ${r.estado_texto}`;
  $("#pestanas").replaceChildren(h("button", { onclick: () => { vista = null; pintar(); } }, "← Volver a la lista"));
  ["#guia", "#acciones", "#filtros", "#resumen"].forEach(s => $(s).replaceChildren());
  $("#nota").textContent = r.direccion === "saliente" ? "Generado en modo prueba. Este sistema no transmite: se envía por el canal autorizado." : "";

  // ---- panel izquierdo: el original, exacto, partido en trozos clicables
  const original = h("pre", { class: "edi-original", "aria-label": "Mensaje original" },
    ...r.trozos.map(([texto, n]) => n ? h("span", { "data-n": n, class: "edi-trozo" + (r.segmentos[n - 1]?.hallazgos.length ? " con-hallazgo" : ""),
      onclick: () => marcar(n) }, texto) : texto));

  // ---- panel central: segmentos y elementos
  const central = h("div", { class: "edi-segmentos" }, ...r.segmentos.map(s => h("div", { class: "edi-seg" + (s.hallazgos.length ? " con-hallazgo" : ""),
      "data-n": s.n, tabindex: 0, onclick: () => marcar(s.n), onkeydown: e => { if (e.key === "Enter") marcar(s.n); } },
    h("div", { class: "edi-seg-cab" }, h("span", { class: "edi-num" }, s.n), h("b", {}, s.tag), h("span", {}, s.nombre),
      s.hallazgos.length ? h("span", { class: "edi-marca" }, `${s.hallazgos.length} obs.`) : ""),
    s.elementos.length ? h("dl", {}, ...s.elementos.flatMap(e => [h("dt", {}, `${e.ref} ${e.nombre}`),
      h("dd", {}, h("code", {}, e.valor), e.significado ? h("span", { class: "nota" }, " · " + e.significado) : "")])) : "")));

  // ---- panel derecho: observaciones, explicación y flujo
  const sinSeg = r.hallazgos.filter(e => !e.segmento);
  const obs = r.hallazgos.map((e, i) => h("div", { class: "hallazgo " + e.nivel, "data-h": i, onclick: () => e.segmento && marcar(e.segmento) },
    h("b", {}, `${e.nivel === "error" ? "Error" : "Aviso"} ${e.codigo}${e.segmento ? " · segmento " + e.segmento : ""}`),
    h("div", {}, e.mensaje), h("div", { class: "nota" }, "Sugerencia: " + e.sugerencia)));
  const derecho = h("div", { class: "edi-obs" },
    h("h3", {}, "Explicación"), h("p", {}, r.resumen),
    menu.ia ? [h("button", { type: "button", onclick: () => explicarConIA(r) }, "Explicar con FerroIA"),
      h("p", { class: "nota" }, "A la IA se le manda el número de mensaje y las observaciones, no el texto con nombres ni direcciones. Puede equivocarse.")]
      : h("p", { class: "nota" }, "La explicación con IA aparece cuando el administrador activa FerroIA."),
    h("h3", {}, r.hallazgos.length ? `Observaciones (${r.hallazgos.length})` : "Observaciones"),
    r.hallazgos.length ? h("div", {}, ...obs) : h("p", { class: "bien" }, "Sin observaciones en las reglas que se revisan."),
    sinSeg.length && sinSeg.length < r.hallazgos.length ? h("p", { class: "nota" }, "Las observaciones sin número de segmento son del mensaje completo.") : "",
    r.notas.length ? [h("h3", {}, "Al procesarlo"), ...r.notas.map(n => h("p", { class: "resultado" }, n))] : "",
    h("h3", {}, "Estado"),
    h("dl", { class: "edi-estados" },
      h("dt", {}, "Técnico"), h("dd", {}, r.direccion === "entrante" ? (r.estado === "duplicado" ? "Duplicado" : "Recibido") : "Generado (prueba)"),
      h("dt", {}, "Funcional"), h("dd", {}, r.estado_texto),
      h("dt", {}, "Operativo"), h("dd", {}, r.operativo_texto)),
    r.flujo.length ? h("ol", { class: "edi-flujo" }, ...r.flujo.map(p => h("li", {}, h("b", {}, p.paso), h("small", {}, ` ${p.por} · ${p.en} UTC`)))) : "",
    r.deriva_de ? h("p", {}, `Corrección del mensaje #${r.deriva_de}. Motivo: ${r.motivo}`) : "",
    r.conciliacion.length ? h("details", {}, h("summary", {}, `Equipos contra inventario (${r.conciliacion.length})`),
      tabla(["Equipo", "En inventario", "Vía"], r.conciliacion.map(c => ({ Equipo: `${c.inicial} ${c.numero}`, "En inventario": c.en_inventario ? "Sí" : "No", "Vía": c.via || "—" })))) : "",
    r.acuse_997 ? h("details", {}, h("summary", {}, "Acuse 997 en borrador (no enviado)"), h("pre", {}, r.acuse_997)) : "");

  function marcar(n) {
    ediSel = n;
    document.querySelectorAll(".edi-trozo.sel, .edi-seg.sel, .hallazgo.sel").forEach(x => x.classList.remove("sel"));
    const t = original.querySelector(`[data-n="${n}"]`), s = central.querySelector(`[data-n="${n}"]`);
    [t, s].forEach(x => { if (x) { x.classList.add("sel"); x.scrollIntoView({ block: "nearest" }); } });
    (r.segmentos[n - 1]?.hallazgos || []).forEach(i => { const o = derecho.querySelector(`[data-h="${i}"]`); if (o) { o.classList.add("sel"); o.scrollIntoView({ block: "nearest" }); } });
  }

  // ---- botones del flujo
  const pendienteAut = ["pendiente_autorizacion", "listo"].includes(r.estado);
  const botones = h("div", { class: "fila edi-botones" },
    pendienteAut ? h("button", { class: "principal", onclick: () => abrir("edi.autorizar", { id: r.id }) }, "Autorizar para transmisión") : "",
    r.estado === "autorizado" ? h("button", { class: "principal", onclick: () => abrir("edi.marcar_enviado", { id: r.id }) }, "Marcar como enviado") : "",
    ["pendiente_conciliacion", "con_discrepancias"].includes(r.operativo)
      && !(r.direccion === "saliente" && ["pendiente_autorizacion", "listo", "con_errores", "autorizado", "correccion", "reemplazado"].includes(r.estado)) ? h("button", { onclick: () => abrir("edi.conciliar", { id: r.id }) }, "Conciliar con lo físico") : "",
    r.direccion === "entrante" && ["procesado", "con_errores", "recibido"].includes(r.estado) ? h("button", { onclick: () => abrir("edi.reprocesar", { id: r.id }) }, "Reprocesar") : "",
    !["reemplazado", "duplicado"].includes(r.estado) ? h("button", { onclick: () => abrir("edi.corregir", { id: r.id }, { mensaje: r.original }) }, "Crear corrección") : "",
    h("a", { class: "boton", download: `edi_${r.id}.edi`, href: ediBlobUrl }, "Descargar original"),
    h("button", { onclick: () => descargarInterpretacion(r) }, "Interpretación (CSV)"));

  // ---- comparación
  const zonaComp = h("div");
  const elegir = h("select", { "aria-label": "Mensaje para comparar" }, h("option", { value: "" }, "Elige un mensaje…"),
    ...r.relacionados.map(x => h("option", { value: x.id }, x.texto)));
  const otro = h("input", { type: "number", min: 1, placeholder: "o escribe el #", "aria-label": "Número de mensaje para comparar" });
  const comparar = h("details", { class: "tarjeta edi-comparar", open: !!r.deriva_de },
    h("summary", {}, "Comparar con otro mensaje"),
    h("div", { class: "fila" }, elegir, otro, h("button", { onclick: async () => {
      const b = otro.value || elegir.value;
      if (!b) return avisar("Elige el mensaje para comparar.", true);
      try { pintarComparacion(zonaComp, await api(`edi_comparar?a=${r.id}&b=${encodeURIComponent(b)}`)); } catch (e) { avisar(e.message, true); }
    } }, "Comparar")), zonaComp);
  if (r.deriva_de) { elegir.value = String(r.deriva_de); api(`edi_comparar?a=${r.deriva_de}&b=${r.id}`).then(c => pintarComparacion(zonaComp, c)).catch(() => {}); }

  $("#contenido").replaceChildren(botones,
    h("div", { class: "edi-editor" },
      h("section", { class: "tarjeta" }, h("h3", {}, "Original (sin modificar)"), original),
      h("section", { class: "tarjeta" }, h("h3", {}, `Interpretación · ${r.segmentos.length} segmentos`), central),
      h("section", { class: "tarjeta" }, derecho)),
    comparar);
  const primero = r.segmentos.find(s => s.hallazgos.length);
  if (primero) marcar(primero.n);
}

function pintarComparacion(zona, c) {
  const nombre = { cambiado: "Cambió", agregado: "Solo en B", quitado: "Solo en A" };
  zona.replaceChildren(
    h("p", {}, `A = ${c.a.texto} · B = ${c.b.texto}: ${c.cambios ? c.cambios + " diferencia" + (c.cambios !== 1 ? "s" : "") : "sin diferencias de contenido"}.`),
    c.equipos_solo_a.length || c.equipos_solo_b.length ? h("p", { class: "resultado" },
      `Equipos solo en A: ${c.equipos_solo_a.join(", ") || "ninguno"}. Solo en B: ${c.equipos_solo_b.join(", ") || "ninguno"}. En ambos: ${c.equipos_comunes}.`)
      : h("p", {}, `Los dos traen los mismos equipos (${c.equipos_comunes}).`),
    h("div", { class: "tabla" }, h("table", { class: "edi-dif" },
      h("thead", {}, h("tr", {}, h("th", {}, "A #"), h("th", {}, "B #"), h("th", {}, "Cambio"), h("th", {}, "Detalle"))),
      h("tbody", {}, ...c.diferencias.map(d => d.op === "igual"
        ? h("tr", { class: "igual" }, h("td", {}, d.a), h("td", {}, d.b), h("td", {}, "Igual"), h("td", { class: "nota" }, `${d.cuantos} segmento${d.cuantos !== 1 ? "s" : ""} sin cambios`))
        : h("tr", { class: d.op }, h("td", {}, d.a ?? ""), h("td", {}, d.b ?? ""), h("td", {}, nombre[d.op]),
            h("td", {}, d.elementos ? h("ul", {}, ...d.elementos.map(e => h("li", {}, `${e.ref} ${e.nombre}: `, h("code", {}, e.a || "(vacío)"), " → ", h("code", {}, e.b || "(vacío)"))))
              : [d.texto_a ? h("div", {}, "A: ", h("code", {}, d.texto_a)) : "", d.texto_b ? h("div", {}, "B: ", h("code", {}, d.texto_b)) : ""])))))),
    h("p", { class: "nota" }, c.nota));
}

function explicarConIA(r) {
  const obs = r.hallazgos.slice(0, 15).map(e => `${e.nivel} ${e.codigo}${e.segmento ? " (segmento " + e.segmento + ")" : ""}: ${e.mensaje}`).join("; ");
  abrirChat();
  preguntar(`Explícame en español el mensaje EDI #${r.id} (${r.direccion}, tipo ${r.tipos || "?"}, estado ${r.estado_texto}). `
    + (obs ? `Observaciones del validador: ${obs}. ¿Qué significan y cómo se corrigen?` : "No tiene observaciones. ¿Qué información trae y qué sigue en su flujo?"));
}

function descargarInterpretacion(r) {
  const q = v => `"${String(v ?? "").replaceAll('"', '""')}"`;
  const filas = [["Segmento", "Etiqueta", "Nombre del segmento", "Elemento", "Nombre del elemento", "Valor", "Significado"]];
  r.segmentos.forEach(s => s.elementos.length ? s.elementos.forEach(e => filas.push([s.n, s.tag, s.nombre, e.ref, e.nombre, e.valor, e.significado]))
    : filas.push([s.n, s.tag, s.nombre, "", "", "", ""]));
  const url = URL.createObjectURL(new Blob(["﻿" + filas.map(f => f.map(q).join(",")).join("\r\n")], { type: "text/csv" }));
  h("a", { href: url, download: `edi_${r.id}_interpretacion.csv` }).click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
