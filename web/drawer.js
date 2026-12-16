"use strict";
/* Panel lateral deslizante (Slide-Over Drawer) para carros y trenes, y visor de fotos integrado. */
let cajonActual = null;
let cajonSeq = 0;

function tieneAccion(clave) {
  if (!menu?.modulos) return false;
  return menu.modulos.some(m => m.acciones.some(a => a.id === clave) || m.vistas.some(v => v.fila.some(f => f[0] === clave)));
}

function abrirFoto(url, titulo = "Fotografía de inspección") {
  const dlg = $("#visor-foto");
  if (!dlg) return window.open(url, "_blank", "noopener");
  dlg.replaceChildren(
    h("div", { class: "visor-cab" }, h("b", {}, titulo), h("button", { type: "button", "aria-label": "Cerrar foto", onclick: () => dlg.close() }, "✕")),
    h("img", { src: url, alt: titulo }));
  if (!dlg.open) dlg.showModal();
}

function cerrarCajon() {
  cajonActual = null;
  $("#cajon").hidden = true;
  $("#cajon-velo").hidden = true;
}

async function refrescarCajon() {
  if (!cajonActual || $("#cajon").hidden) return;
  if (cajonActual.tipo === "carro") await abrirCajonCarro(cajonActual.id, true);
  else if (cajonActual.tipo === "tren") await abrirCajonTren(cajonActual.id, true);
}

function mostrarCajonEsqueleto(titulo, sub) {
  const c = $("#cajon");
  $("#cajon-velo").hidden = false;
  c.hidden = false;
  c.replaceChildren(
    h("div", { class: "cajon-cab" },
      h("div", {}, h("h2", {}, titulo), sub ? h("small", {}, sub) : null),
      h("button", { type: "button", "aria-label": "Cerrar panel", onclick: cerrarCajon }, "✕")),
    h("div", { class: "cajon-cuerpo" }, h("p", { class: "nota" }, "Cargando ficha…")));
}

async function abrirCajonCarro(ident, silencioso = false) {
  const seq = ++cajonSeq;
  if (!silencioso) mostrarCajonEsqueleto(typeof ident === "string" ? ident : "Ficha de carro", "Cargando datos de operación…");
  let d;
  try { d = await api("carro/" + encodeURIComponent(ident)); }
  catch (e) { if (!silencioso) cerrarCajon(); return avisar(e.message, true); }
  if (seq !== cajonSeq) return;
  const c = d.carro, g = d.guia;
  cajonActual = { tipo: "carro", id: c.id };
  carroSel = c.id;
  document.querySelectorAll(".carro").forEach(el => el.classList.toggle("sel", el.dataset.id === String(c.id)));

  const insig = [
    h("span", { class: "insignia " + (c.cargado ? "info" : "neutro") }, c.cargado ? "Cargado" : "Vacío"),
    c.mal_orden ? h("span", { class: "insignia peligro" }, "Mal orden") : null,
    g?.peligro ? h("span", { class: "insignia peligro" }, "☣ " + g.peligro.etiqueta) : null,
    c.inspeccion_pendiente ? h("span", { class: "insignia alerta" }, "Inspección pendiente") : null,
    c.mov_pendiente ? h("span", { class: "insignia alerta" }, "Mov. " + c.mov_pendiente) : null,
    c.estadia_dias !== null ? h("span", { class: "insignia " + (c.estadia_dias >= 3 ? "alerta" : "ok") }, `Estadía ${c.estadia_dias} d`) : null,
  ].filter(Boolean);

  const acc = (texto, clave, fijos, previos, clase = "") => tieneAccion(clave)
    ? h("button", { type: "button", class: clase, onclick: () => abrir(clave, fijos, previos) }, texto) : null;

  const botones = c.en_linea ? [
    acc("✓ Mover y confirmar", "patio.mover_ahora", {}, { carro_id: c.id }, "principal"),
    acc("Programar movimiento", "patio.programar", {}, { carro_id: c.id }),
    acc("Simular movimiento", "patio.simular", {}, { carro_id: c.id }),
    acc(c.cargado ? "Registrar descarga" : "Registrar carga", c.cargado ? "patio.descargar" : "patio.cargar", { id: c.id }),
    acc("Liberación del cliente", "patio.liberacion", { id: c.id }),
    c.mal_orden ? acc("Liberar mal orden", "patio.mo_liberar", { id: c.id }) : acc("Marcar mal orden", "patio.mal_orden", { id: c.id }),
    acc("Colocar retención", "retenciones.colocar", {}, { carro_id: c.id }),
    acc("Inspeccionar (lista/fotos)", "patio.inspeccionar", {}, { carro_id: c.id }),
  ].filter(Boolean) : [];

  const cuerpo = [
    h("div", { class: "fila" }, ...insig,
      c.en_linea ? h("button", { type: "button", onclick: () => alPortapapeles([c.id]) }, leerPortapapeles().includes(c.id) ? "📋 Ya está en el portapapeles" : "📋 Al portapapeles") : null),
    c.restriccion ? h("div", { class: "hallazgo error" }, h("b", {}, "Restricción: "), c.restriccion) : null,
    h("section", { class: "cajon-bloque" },
      h("h3", {}, "Ubicación y especificaciones"),
      h("div", { class: "cajon-datos" },
        h("div", {}, h("span", {}, "Ubicación actual"), h("b", {}, c.en_linea && c.via ? `${c.estacion} · Vía ${c.via} (pos. ${c.posicion})` : "Fuera de línea")),
        h("div", {}, h("span", {}, "Tipo / AAR"), h("b", {}, `${c.tipo} ${c.tipo_aar || ""}`.trim())),
        h("div", {}, h("span", {}, "Longitud / Peso bruto"), h("b", { class: "tabular" }, `${c.longitud_m} m · ${c.peso_bruto_t} t`)),
        h("div", {}, h("span", {}, "Llegada"), h("b", { class: "tabular" }, c.llegada || "—")),
        h("div", {}, h("span", {}, "Entregar a (Block)"), h("b", {}, c.block_to || "—")),
        h("div", {}, h("span", {}, "Dejar en (Switch)"), h("b", {}, c.switch_to || "—")))),
    g ? h("section", { class: "cajon-bloque" },
      h("h3", {}, `Carta Porte / Guía #${g.numero} (${g.estado.replaceAll("_", " ")})`),
      g.peligro ? h("div", { class: "hallazgo error" }, h("b", {}, `Material peligroso: UN${g.peligro.onu} · Clase ${g.peligro.clase} · GRE ${g.peligro.gre}`)) : null,
      h("div", { class: "cajon-datos" },
        h("div", {}, h("span", {}, "Origen → Destino"), h("b", {}, `${g.origen || "?"} → ${g.destino || "?"}`)),
        h("div", {}, h("span", {}, "Ruta / Pago"), h("b", {}, `${g.ruta || "—"} · ${g.pago}`)),
        h("div", {}, h("span", {}, "Remitente"), h("b", {}, g.remitente || "—")),
        h("div", {}, h("span", {}, "Consignatario"), h("b", {}, g.consignatario || "—")),
        h("div", {}, h("span", {}, "Mercancía (STCC)"), h("b", {}, `${g.mercancia || "—"} (${g.stcc || "—"})`)),
        h("div", {}, h("span", {}, "Peso / Sello"), h("b", { class: "tabular" }, `${g.peso_kg ? g.peso_kg.toLocaleString("es-MX") + " kg" : "—"} · ${g.sello || "sin sello"}`)))) : null,
    d.retenciones.length ? h("section", { class: "cajon-bloque" },
      h("h3", {}, `Retenciones activas (${d.retenciones.length})`),
      d.retenciones.map(r => h("div", { class: "hallazgo " + (r.impide_salida ? "error" : "") },
        h("div", { class: "cab" }, h("b", {}, r.nombre),
          tieneAccion("retenciones.liberar") ? h("button", { type: "button", onclick: () => abrir("retenciones.liberar", { id: r.id }) }, "Liberar") : null),
        h("div", {}, r.motivo),
        h("small", { class: "pista" }, `${r.impide_salida ? "Impide salida" : "Informativa"} · desde ${r.desde}`)))) : null,
    seccionDocumentacion(c),
    botones.length ? h("section", { class: "cajon-bloque" },
      h("h3", {}, "Acciones sobre este carro"),
      h("div", { class: "cajon-acciones" }, ...botones)) : null,
    d.inspecciones.length ? h("section", { class: "cajon-bloque" },
      h("h3", {}, "Inspecciones recientes"),
      d.inspecciones.map(i => h("div", { class: "hallazgo " + (i.resultado === "falla" ? "error" : "") },
        h("div", {}, h("b", {}, i.resultado === "falla" ? "Con falla" : "Aprobada"), ` · ${i.fecha} · ${i.por}`),
        i.nota ? h("div", {}, i.nota) : null,
        i.fotos.length ? h("div", { class: "miniaturas" }, i.fotos.map(fid =>
          h("button", { type: "button", class: "miniatura-btn", onclick: () => abrirFoto(`/api/foto/${fid}`, `${c.inicial} ${c.numero} · Inspección ${i.fecha}`) },
            h("img", { src: `/api/foto/${fid}`, alt: "Foto de inspección", loading: "lazy" })))) : null))) : null,
    h("section", { class: "cajon-bloque" },
      h("h3", {}, "Línea de tiempo reciente"),
      d.historial.length ? h("div", { class: "linea-tiempo" }, d.historial.map(x => h("div", { class: "lt-item" },
        h("div", { class: "lt-fecha tabular" }, `${x.fecha}${x.quien ? " · " + x.quien : ""}`),
        h("div", {}, h("b", {}, x.que), x.donde ? ` — ${x.donde}` : ""),
        x.detalle ? h("div", { class: "pista" }, x.detalle) : null))) : h("p", { class: "nota" }, "Sin eventos registrados.")),
    h("div", { class: "fila" },
      c.estacion_id && menu?.modulos?.some(m => m.id === "patio") ? h("button", { type: "button",
        onclick: () => { cerrarCajon(); estacion = c.estacion_id; irA({ modulo: "patio", vista: "grafico" }); } }, `Ver en patio (${c.estacion})`) : null,
      menu?.modulos?.some(m => m.id === "patio") ? h("button", { type: "button",
        onclick: () => { cerrarCajon(); irA({ modulo: "patio", vista: "patio.historial", filtros: { equipo: `${c.inicial} ${c.numero}` } }); } }, "Abrir historial completo") : null),
  ].filter(Boolean);

  $("#cajon").replaceChildren(
    h("div", { class: "cajon-cab" },
      h("div", {}, h("h2", {}, `${c.inicial} ${c.numero}`), h("small", {}, `${c.tipo} · ${c.estacion ? c.estacion_nombre : "Fuera de la red"}`)),
      h("button", { type: "button", "aria-label": "Cerrar panel", onclick: cerrarCajon }, "✕")),
    h("div", { class: "cajon-cuerpo" }, ...cuerpo));
}

async function abrirCajonTren(trenId, silencioso = false) {
  const seq = ++cajonSeq;
  if (!silencioso) mostrarCajonEsqueleto(`Tren #${trenId}`, "Cargando consist y seguridad…");
  let d;
  try { d = await api("tren/" + trenId); }
  catch (e) { if (!silencioso) cerrarCajon(); return avisar(e.message, true); }
  if (seq !== cajonSeq) return;
  const t = d.tren;
  cajonActual = { tipo: "tren", id: t.id };

  const acc = (texto, clave, fijos, clase = "") => tieneAccion(clave)
    ? h("button", { type: "button", class: clase, onclick: () => abrir(clave, fijos) }, texto) : null;

  const botones = [
    t.estado === "anticipado" ? acc("Recibir intercambio", "trenes.recibir", { id: t.id }, "principal") : null,
    t.estado === "en_formación" ? acc("Entregar / despachar", "trenes.despachar", { id: t.id }, "principal") : null,
    ["en_formación", "anticipado"].includes(t.estado) ? acc("Asignar locomotora", "trenes.asignar_locomotora", { id: t.id }) : null,
    t.direccion === "salida" ? acc("Generar EDI 418", "edi.generar_418", { id: t.id }) : null,
    ["en_formación", "anticipado"].includes(t.estado) ? acc("Anular tren", "trenes.anular", { id: t.id }, "peligro-btn") : null,
  ].filter(Boolean);

  $("#cajon").replaceChildren(
    h("div", { class: "cajon-cab" },
      h("div", {}, h("h2", {}, `#${t.id} ${t.identificacion}`), h("small", {}, `${t.direccion} · ${t.ferrocarril || "—"} · ${t.estado.replaceAll("_", " ")}`)),
      h("button", { type: "button", "aria-label": "Cerrar panel", onclick: cerrarCajon }, "✕")),
    h("div", { class: "cajon-cuerpo" },
      d.incompatibles.length ? h("div", { class: "hallazgo error" }, h("b", {}, "Materiales peligrosos incompatibles contiguos: "), d.incompatibles.join("; ")) : null,
      d.avisos.length ? h("div", { class: "hallazgo" }, h("b", {}, "Aviso de colocación: "), d.avisos.join("; ")) : null,
      h("section", { class: "cajon-bloque" },
        h("h3", {}, "Resumen del tren"),
        h("div", { class: "cajon-datos" },
          h("div", {}, h("span", {}, "Estación"), h("b", {}, t.estacion ? `${t.estacion} · ${t.estacion_nombre}` : "—")),
          h("div", {}, h("span", {}, "Carros en consist"), h("b", { class: "tabular" }, `${d.carros.length} (${d.carros.filter(x => x.cargado).length} cargados)`)),
          h("div", {}, h("span", {}, "Longitud"), h("b", { class: "tabular" }, `${d.totales.longitud_m.toLocaleString("es-MX")} m${d.totales.parcial ? "*" : ""}`)),
          h("div", {}, h("span", {}, "Toneladas brutas"), h("b", { class: "tabular" }, `${d.totales.toneladas_brutas.toLocaleString("es-MX")} t${d.totales.parcial ? "*" : ""}`)),
          h("div", {}, h("span", {}, "HP por tonelada"), h("b", { class: "tabular" }, d.totales.hp_por_t ?? "—")),
          h("div", {}, h("span", {}, "Creado"), h("b", { class: "tabular" }, t.creado_en || "—")),
          h("div", {}, h("span", {}, "ETA"), h("b", { class: "tabular" }, t.eta || "—")))),
      d.totales.parcial ? h("p", { class: "nota" }, "* Total parcial: " + d.totales.faltan.join("; ")) : null,
      d.totales.avisos.length ? h("div", { class: "hallazgo" }, d.totales.avisos.join(" ")) : null,
      h("section", { class: "cajon-bloque" },
        h("h3", {}, `Locomotoras (${d.totales.lista_locomotoras.length})`),
        d.totales.lista_locomotoras.length ? h("div", { class: "botones columna" }, d.totales.lista_locomotoras.map(l =>
          h("div", { class: "fila" }, h("b", {}, l.equipo), h("span", { class: "pista" }, [l.papel, l.modelo, l.hp ? l.hp + " HP" : ""].filter(Boolean).join(" · ")),
            ["en_formación", "anticipado"].includes(t.estado) && tieneAccion("trenes.asignar_locomotora")
              ? h("button", { type: "button", onclick: () => abrir("trenes.quitar_locomotora", { id: t.id, locomotora_id: l.id }) }, "Quitar") : null)))
          : h("p", { class: "nota" }, "Sin locomotora asignada.")),
      botones.length ? h("section", { class: "cajon-bloque" },
        h("h3", {}, "Acciones del tren"),
        h("div", { class: "cajon-acciones" }, ...botones)) : null,
      h("section", { class: "cajon-bloque" },
        h("h3", {}, "Consist ordenado (toca un carro para su ficha)"),
        d.carros.length ? h("div", { class: "botones columna" }, d.carros.map(x =>
          h("button", { type: "button", disabled: !x.carro_id, onclick: () => x.carro_id && abrirCajonCarro(x.carro_id) },
            h("span", { class: "insignia neutro tabular" }, String(x.secuencia)),
            h("b", {}, `${x.inicial} ${x.numero}`),
            h("span", { class: "pista" }, [x.tipo_aar, x.cargado ? "Cargado" : "Vacío", x.peligro, x.consignatario].filter(Boolean).join(" · ")))))
          : h("p", { class: "nota" }, "Sin carros registrados.")),
      h("div", { class: "fila" },
        menu?.modulos?.some(m => m.id === "trenes") ? h("button", { type: "button",
          onclick: () => { cerrarCajon(); irA({ modulo: "trenes", vista: "trenes.composicion", filtros: { tren: String(t.id) } }); } }, "Ver composición en tabla") : null,
        t.direccion === "salida" && menu?.modulos?.some(m => m.id === "trenes") ? h("button", { type: "button",
          onclick: () => { cerrarCajon(); irA({ modulo: "trenes", vista: "trenes.emergencia", filtros: { tren: String(t.id) } }); } }, "Hoja de emergencia") : null)));
}
