"use strict";
/* Hoja de un documento: editar (borrador), emitir, firmar, reabrir, cancelar e imprimir. */
const ESTADO_DOC = { borrador: "Borrador", emitido: "Emitido", cancelado: "Cancelado" };

async function verDocumento(id) {
  const turno = ++pintado;
  const m = menu.modulos.find(x => x.id === "documentos");
  if (!m) return avisar("Tu puesto no tiene acceso a Documentación.", true);
  modulo = m;
  let d;
  try { d = await api("documento/" + id); } catch (e) { return avisar(e.message, true); }
  if (turno !== pintado) return;
  const editable = d.estado === "borrador";
  let sucio = false;
  $("#titulo").textContent = `${d.folio} · ${d.tipo}`;
  $("#pestanas").replaceChildren(h("button", { onclick: () => { vista = { id: "documentos.documentos" }; pintar(); } }, "← Volver a la lista"));
  ["#guia", "#acciones", "#filtros", "#resumen"].forEach(s => $(s).replaceChildren());
  $("#nota").textContent = d.leyenda;

  const campo = c => {
    const v = d.datos[c.id];
    if (c.tipo === "tabla") return campoTabla(c, v || [], editable, () => { sucio = true; });
    const base = { "data-campo": c.id, "aria-label": c.titulo, oninput: () => { sucio = true; } };
    const control = !editable ? h("div", { class: "doc-valor" }, v || "—")
      : c.tipo === "area" ? h("textarea", { ...base, rows: 3 }, v || "")
      : h("input", { ...base, type: c.tipo === "fecha" ? "date" : "text", inputmode: c.tipo === "numero" ? "decimal" : null, value: v || "" });
    return h("label", { class: "doc-campo" + (c.tipo === "area" ? " ancho" : "") }, h("span", {}, c.titulo), control);
  };
  const leer = () => {
    const out = {};
    for (const c of d.campos) {
      if (c.tipo === "tabla") out[c.id] = [...document.querySelectorAll(`[data-tabla="${c.id}"] tbody tr`)].map(tr => [...tr.querySelectorAll("input")].map(i => i.value));
      else out[c.id] = document.querySelector(`[data-campo="${c.id}"]`)?.value ?? "";
    }
    return out;
  };
  const accionDoc = async (clave, extra = {}) => {
    try {
      const r = await api("accion/" + clave, { id: d.id, ...extra });
      avisar(r.mensaje); await verDocumento(d.id);
    } catch (e) { avisar(e.message, true); }
  };
  const motivo = h("input", { placeholder: "Motivo del cambio (opcional)", "aria-label": "Motivo del cambio" });
  const guardar = async () => {
    const r = await api("accion/documentos.guardar", { id: d.id, datos: JSON.stringify(leer()), motivo: motivo.value });
    sucio = false; return r;
  };
  const botones = h("div", { class: "fila no-imprimir doc-botones" },
    editable ? [motivo, h("button", { onclick: async () => { try { avisar((await guardar()).mensaje); await verDocumento(d.id); } catch (e) { avisar(e.message, true); } } }, "Guardar cambios"),
      h("button", { class: "principal", onclick: async () => {
        try { if (sucio) await guardar(); } catch (e) { return avisar(e.message, true); }
        if (confirm("Al emitirlo ya no se podrá editar sin reabrirlo con un motivo. ¿Emitir?")) accionDoc("documentos.emitir");
      } }, "Emitir")] : null,
    d.estado === "emitido" ? [h("button", { class: "principal", onclick: () => abrir("documentos.firmar", { id: d.id }) }, "Firmar de revisado"),
      h("button", { onclick: () => abrir("documentos.reabrir", { id: d.id }) }, "Reabrir para corregir")] : null,
    d.estado !== "cancelado" ? h("button", { onclick: () => abrir("documentos.cancelar", { id: d.id }) }, "Cancelar documento") : null,
    h("button", { onclick: () => window.print() }, "Imprimir / guardar PDF"));

  const firmasVig = d.firmas.filter(f => f.version === d.version);
  $("#contenido").replaceChildren(botones,
    h("article", { class: "tarjeta hoja-doc" },
      h("header", { class: "doc-cab" },
        h("div", {}, h("h2", {}, d.titulo), h("div", { class: "nota" }, d.tipo + (d.plantilla_version > 1 ? ` · plantilla v${d.plantilla_version}` : ""))),
        h("dl", { class: "doc-datos" },
          h("dt", {}, "Folio"), h("dd", {}, h("b", {}, d.folio)),
          h("dt", {}, "Estado"), h("dd", {}, h("span", { class: "doc-estado " + d.estado }, ESTADO_DOC[d.estado] || d.estado)),
          h("dt", {}, "Versión"), h("dd", {}, String(d.version)),
          h("dt", {}, "Elaboró"), h("dd", {}, `${d.creado_por} · ${d.creado_en}`),
          d.emitido_en ? [h("dt", {}, "Emitió"), h("dd", {}, `${d.emitido_por} · ${d.emitido_en}`)] : null,
          d.referencia ? [h("dt", {}, "Referencia"), h("dd", {}, d.referencia)] : null)),
      d.estado === "cancelado" ? h("p", { class: "doc-sello" }, "CANCELADO") : null,
      h("div", { class: "doc-campos" }, d.campos.map(campo)),
      h("section", { class: "doc-firmas" }, h("h3", {}, "Firmas de revisión (versión vigente)"),
        firmasVig.length ? h("div", { class: "firmas" }, firmasVig.map(f => h("div", { class: "firma" }, h("b", {}, f.nombre), h("small", {}, `${f.puesto} · ${f.en}`), f.nota ? h("small", {}, f.nota) : null)))
          : h("p", { class: "nota" }, d.estado === "emitido" ? "Aún nadie la ha firmado." : "Se firma después de emitir.")),
      h("p", { class: "doc-leyenda" }, d.leyenda)),
    h("details", { class: "tarjeta no-imprimir" }, h("summary", {}, `Historial de versiones (${d.versiones.length})`),
      tabla(["Versión", "Estado", "Por", "Fecha", "Motivo"], d.versiones.map(v => ({ "Versión": v.version, "Estado": ESTADO_DOC[v.estado] || v.estado, "Por": v.por, "Fecha": v.en, "Motivo": v.motivo }))),
      d.firmas.length > firmasVig.length ? h("p", { class: "nota" }, `Firmas de versiones anteriores: ${d.firmas.filter(f => f.version !== d.version).map(f => `${f.nombre} (v${f.version})`).join(", ")}`) : null));
}

function campoTabla(c, renglones, editable, alCambiar) {
  const cuerpo = h("tbody");
  const renglon = valores => {
    const tr = h("tr", {}, c.columnas.map((col, i) => h("td", {}, editable
      ? h("input", { value: valores[i] || "", "aria-label": col, oninput: alCambiar }) : (valores[i] || ""))));
    if (editable) tr.append(h("td", { class: "no-imprimir" }, h("button", { type: "button", "aria-label": "Quitar renglón", onclick: () => { tr.remove(); alCambiar(); } }, "✕")));
    return tr;
  };
  cuerpo.append(...renglones.map(renglon));
  return h("div", { class: "doc-campo ancho" }, h("span", {}, c.titulo),
    h("div", { class: "tabla" }, h("table", { "data-tabla": c.id },
      h("thead", {}, h("tr", {}, c.columnas.map(col => h("th", {}, col)), editable ? h("th", { class: "no-imprimir" }, "") : null)), cuerpo)),
    !renglones.length && !editable ? h("p", { class: "nota" }, "Sin renglones.") : null,
    editable ? h("button", { type: "button", class: "no-imprimir", onclick: () => { cuerpo.append(renglon([])); alCambiar(); } }, "+ Agregar renglón") : null);
}
