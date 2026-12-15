"use strict";
/* Arrastrar y soltar con el ratón o con el dedo (Pointer Events), más el armador de trenes con iconos.
   Todo lo que se arrastra también se puede hacer tocando (accesible con teclado). */
let ultimoArrastre = 0;
document.addEventListener("click", e => { if (Date.now() - ultimoArrastre < 350) { e.stopPropagation(); e.preventDefault(); } }, true);

function arrastrable(el, { etiqueta, destino, alMover, soltar }) {
  el.style.touchAction = "none";
  el.addEventListener("pointerdown", ev => {
    if (ev.button !== 0) return;
    const x0 = ev.clientX, y0 = ev.clientY;
    let fantasma = null, sobre = null;
    const mueve = e => {
      if (!fantasma) {
        if (Math.hypot(e.clientX - x0, e.clientY - y0) < 6) return;
        fantasma = h("div", { class: "fantasma", "aria-hidden": "true" }, etiqueta());
        document.body.append(fantasma); document.body.classList.add("arrastrando"); el.classList.add("levantado");
      }
      fantasma.style.left = e.clientX + 14 + "px"; fantasma.style.top = e.clientY + 10 + "px";
      const t = document.elementFromPoint(e.clientX, e.clientY)?.closest(destino) || null;
      if (t !== sobre) {
        sobre?.classList.remove("destino", "destino-ok", "destino-lleno");
        sobre = t;
        sobre?.classList.add("destino");
        if (alMover) alMover(sobre, fantasma);
      }
    };
    const fin = e => {
      el.removeEventListener("pointermove", mueve); el.removeEventListener("pointerup", fin); el.removeEventListener("pointercancel", fin);
      if (!fantasma) return;
      fantasma.remove(); document.body.classList.remove("arrastrando"); el.classList.remove("levantado");
      sobre?.classList.remove("destino", "destino-ok", "destino-lleno");
      if (alMover) alMover(null, null);
      ultimoArrastre = Date.now();
      if (e.type === "pointerup" && sobre) soltar(sobre, e);
    };
    try { el.setPointerCapture(ev.pointerId); } catch { /* sin captura: igual funciona con el ratón */ }
    el.addEventListener("pointermove", mueve); el.addEventListener("pointerup", fin); el.addEventListener("pointercancel", fin);
  });
}

/* ---------- vista gráfica: soltar un carro en otra vía ---------- */
function puedeHacer(id) { return menu.modulos.some(m => m.acciones.some(a => a.id === id)); }
function preguntarMovimiento(c, origen, destino) {
  const form = $("#formulario"), error = h("p", { class: "mal", role: "alert" });
  const hacer = async (accion, boton) => {
    boton.disabled = true;
    try {
      const r = await api("accion/" + accion, { carro_id: c.id, destino_id: destino.id });
      $("#dialogo").close(); avisar(r.mensaje);
      await pintar();
      if (typeof refrescarCajon === "function") await refrescarCajon();
    } catch (e) { error.textContent = e.message; boton.disabled = false; }
  };
  const boton = (accion, texto, principal) => puedeHacer(accion)
    ? h("button", { type: "button", class: principal ? "principal" : "", onclick: e => hacer(accion, e.currentTarget) }, texto) : null;
  const ahora = puedeHacer("patio.mover_ahora");
  const cabe = c.longitud_m <= destino.disponible_m;
  form.onsubmit = e => e.preventDefault();
  form.replaceChildren(h("h2", {}, `Mover ${c.inicial} ${c.numero}`),
    h("p", {}, `De la vía ${origen.codigo} a la vía ${destino.codigo} · ${destino.nombre}.`),
    h("p", { class: cabe ? "nota" : "mal" }, `El carro mide ${c.longitud_m} m y en esa vía quedan ${destino.disponible_m} m libres.` + (cabe ? "" : " No cabe.")),
    h("ul", { class: "nota" }, h("li", {}, "Simular: solo revisa si se puede; no cambia nada."),
      h("li", {}, "Programar: queda pendiente hasta que se confirme en campo."),
      ahora ? h("li", {}, "Ya se movió: lo registra como hecho y el inventario cambia ahora.") : null),
    error,
    h("div", { class: "fila fin" }, h("button", { type: "button", onclick: () => $("#dialogo").close() }, "Cancelar"),
      boton("patio.simular", "Simular"), boton("patio.programar", "Programar", !ahora), boton("patio.mover_ahora", "Ya se movió: confirmar", true)));
  $("#dialogo").showModal();
}

/* ---------- armador de trenes ---------- */
const armado = { estacion: null, ids: [], identificacion: "", ferrocarril: "" };
function estadoCarro(c) { return c.mal_orden ? "malo" : c.retenido.length ? "retenido" : c.cargado ? "cargado" : "vacio"; }
function iconoCarro(estado) {
  return h("svg", { width: 46, height: 24, viewBox: "0 0 46 24", "aria-hidden": "true", class: "icono-carro" },
    h("g", { class: "carro " + estado }, h("rect", { x: 2, y: 3, width: 42, height: 13, rx: 3 })),
    h("circle", { cx: 11, cy: 19, r: 3.5 }), h("circle", { cx: 35, cy: 19, r: 3.5 }));
}
function iconoLocomotora() {
  return h("svg", { width: 58, height: 26, viewBox: "0 0 58 26", "aria-hidden": "true", class: "icono-loco" },
    h("path", { d: "M2 4h36l10 6h8v8H2z" }), h("rect", { x: 30, y: 6, width: 7, height: 5, rx: 1, class: "ventana" }),
    h("circle", { cx: 12, cy: 21, r: 3.5 }), h("circle", { cx: 24, cy: 21, r: 3.5 }), h("circle", { cx: 44, cy: 21, r: 3.5 }));
}

async function pintarArmador(turno) {
  const [d, f] = await Promise.all([api("patio" + (armado.estacion ? "?estacion=" + armado.estacion : "")), api("formulario/trenes.armar")]);
  if (turno !== pintado) return;
  if (armado.estacion !== d.estacion) armado.ids = [];
  armado.estacion = d.estacion;
  const carros = new Map(d.vias.flatMap(v => v.carros.map(c => [c.id, { ...c, via: v.codigo }])));
  armado.ids = armado.ids.filter(id => carros.has(id) && !carros.get(id).no_sale.length);

  const sel = h("select", { "aria-label": "Estación", onchange: e => { armado.estacion = Number(e.target.value); armado.ids = []; pintar(); } },
    d.estaciones.map(e => h("option", { value: e.id }, `${e.codigo} · ${e.nombre}`)));
  sel.value = String(armado.estacion);
  const ident = h("input", { value: armado.identificacion, placeholder: "Ej. M-PRG-01", autocomplete: "off", oninput: e => { armado.identificacion = e.target.value; } });
  const ferro = control(f.campos.find(c => c.nombre === "ferrocarril"), armado.ferrocarril);
  ferro.onchange = e => { armado.ferrocarril = e.target.value; };
  $("#filtros").replaceChildren(h("label", {}, h("span", {}, "Estación"), sel), h("label", {}, h("span", {}, "Identificación del tren *"), ident),
    h("label", {}, h("span", {}, "Entrega a *"), ferro));

  const origen = h("div", { class: "tarjeta armador-origen" });
  const tren = h("div", { class: "tarjeta armador-tren" });
  const agregar = ids => { armado.ids.push(...ids.filter(id => !armado.ids.includes(id))); pintarTodo(); };
  const quitar = id => { armado.ids = armado.ids.filter(x => x !== id); pintarTodo(); };
  const soltarEn = (id, t, e) => {
    if (t.closest(".armador-origen")) return quitar(id);
    const lista = armado.ids.filter(x => x !== id);
    let pos = lista.length;
    if (t.matches(".chip-carro") && Number(t.dataset.id) !== id) {
      const r = t.getBoundingClientRect(), i = lista.indexOf(Number(t.dataset.id));
      if (i >= 0) pos = i + (e.clientX > r.left + r.width / 2 ? 1 : 0);
    } else if (t.matches(".chip-carro")) pos = armado.ids.indexOf(id);
    lista.splice(pos, 0, id); armado.ids = lista; pintarTodo();
  };
  const chip = (c, enTren, i) => {
    const nombre = `${c.inicial} ${c.numero}`, fuera = c.no_sale.length && !enTren;
    const b = h("button", { type: "button", class: "chip-carro" + (fuera ? " bloqueado" : ""), "data-id": c.id, disabled: !!fuera,
      title: fuera ? "No puede salir: " + c.no_sale.join(", ") : enTren ? "Arrástralo para cambiarlo de lugar. Tócalo para quitarlo." : "Arrástralo al tren o tócalo para agregarlo.",
      "aria-label": enTren ? `${i + 1}: ${nombre}. Quitar del tren` : fuera ? `${nombre}: no puede salir` : `Agregar ${nombre} al tren` },
      enTren ? h("small", { class: "sec tabular" }, String(i + 1)) : null, iconoCarro(estadoCarro(c)),
      h("span", { class: "chip-txt" }, h("b", {}, nombre),
        h("small", {}, [c.tipo_aar || c.tipo, c.cargado ? "cargado" : "vacío", c.peso_bruto_t ? c.peso_bruto_t + " t" : "", enTren ? "vía " + c.via : ""].filter(Boolean).join(" · ")),
        c.peligro ? h("small", { class: "chip-peligro" }, "☣ " + c.peligro) : null,
        fuera ? h("small", { class: "chip-motivo" }, "⛔ " + c.no_sale.join(", ")) : null));
    b.onclick = () => enTren ? quitar(c.id) : agregar([c.id]);
    if (!fuera) arrastrable(b, { etiqueta: () => [iconoCarro(estadoCarro(c)), " " + nombre], destino: ".armador-tren .chip-carro, .armador-tren, .armador-origen",
      soltar: (t, e) => soltarEn(c.id, t, e) });
    return b;
  };
  const pintarTodo = () => {
    origen.replaceChildren(h("h3", {}, "Carros en la estación"),
      h("p", { class: "nota" }, "Arrastra un carro al tren, o tócalo para agregarlo al final. Los que tienen ⛔ no pueden salir."),
      ...d.vias.filter(v => v.carros.length).map(v => {
        const libres = v.carros.filter(c => !armado.ids.includes(c.id));
        const aptos = libres.filter(c => !c.no_sale.length).map(c => c.id);
        return h("section", { class: "armador-via" },
          h("div", { class: "cab" }, h("strong", {}, `${v.codigo} · ${v.nombre}`),
            aptos.length ? h("button", { type: "button", onclick: () => agregar(aptos) }, `Agregar toda la vía (${aptos.length})`) : null),
          libres.length ? h("div", { class: "chips" }, libres.map(c => chip(carros.get(c.id), false))) : h("p", { class: "nota" }, "Todos sus carros ya están en el tren."));
      }));
    const lista = armado.ids.map(id => carros.get(id));
    const metros = lista.reduce((s, c) => s + c.longitud_m, 0);
    const toneladas = Math.round(lista.reduce((s, c) => s + (c.peso_bruto_t || 0), 0));
    const listo = lista.length && armado.identificacion.trim() && armado.ferrocarril;
    const avisoLoco = lista.length > 1 && lista[0].peligro && !lista.every(c => c.peligro)
      ? h("div", { class: "hallazgo" }, h("b", {}, "Aviso: "), `${lista[0].inicial} ${lista[0].numero} (${lista[0].peligro}) va junto a la locomotora.`) : null;
    const contiguos = [];
    for (let k = 0; k < lista.length - 1; k++) {
      if (lista[k].peligro && lista[k + 1].peligro && lista[k].peligro_clase !== lista[k + 1].peligro_clase) {
        contiguos.push(`${lista[k].inicial} ${lista[k].numero} y ${lista[k + 1].inicial} ${lista[k + 1].numero}`);
      }
    }
    tren.replaceChildren(h("h3", {}, "Consist del tren (del frente a la cola)"),
      h("div", { class: "chips consist" }, h("div", { class: "loco", title: "Frente del tren" }, iconoLocomotora(), h("small", {}, "Frente")),
        lista.length ? lista.map((c, i) => chip(c, true, i)) : h("p", { class: "nota vacio-tren" }, "Arrastra aquí los carros, o tócalos en la lista para agregarlos.")),
      avisoLoco,
      contiguos.length ? h("div", { class: "hallazgo error" }, h("b", {}, "Revisa separación de peligrosos: "), contiguos.join("; ") + " van contiguos.") : null,
      h("p", { class: "armador-resumen tabular" }, `${lista.length} carros · ${lista.filter(c => c.cargado).length} cargados · ${lista.filter(c => !c.cargado).length} vacíos · ${Math.round(metros)} m · ${toneladas} t`
        + (lista.some(c => c.peligro) ? ` · ${lista.filter(c => c.peligro).length} con material peligroso` : "")),
      h("div", { class: "fila" },
        h("button", { type: "button", disabled: !lista.length, onclick: () => { armado.ids = []; pintarTodo(); } }, "Vaciar"),
        h("button", { type: "button", class: "principal", onclick: formarTren }, "Formar tren")),
      listo ? null : h("p", { class: "nota" }, "Para formar el tren escribe su identificación, elige a quién se entrega y agrega al menos un carro."));
  };
  const formarTren = async () => {
    if (!armado.ids.length) return avisar("Agrega al menos un carro al tren.", true);
    if (!armado.identificacion.trim() || !armado.ferrocarril) return avisar("Escribe la identificación del tren y elige a quién se entrega.", true);
    try {
      const r = await api("accion/trenes.armar", { identificacion: armado.identificacion, ferrocarril: armado.ferrocarril, carros: JSON.stringify(armado.ids) });
      armado.ids = []; armado.identificacion = "";
      avisar(r.mensaje);
      await irA({ modulo: "trenes", vista: "trenes.composicion", filtros: { tren: String(r.tren) } });
    } catch (e) { avisar(e.message, true); }
  };
  ident.addEventListener("input", () => pintarTodo());
  ferro.addEventListener("change", () => pintarTodo());
  $("#contenido").replaceChildren(h("div", { class: "armador" }, tren, origen));
  pintarTodo();
}
