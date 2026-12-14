"use strict";
const $ = s => document.querySelector(s);
let menu = null, modulo = null, vista = null, filtros = {}, estacion = "", carroSel = null, pintado = 0;

function h(tag, props = {}, ...hijos) {      // crea elementos sin interpretar HTML (evita XSS)
  const svg = ["svg", "g", "rect", "text", "line", "title", "circle", "path"].includes(tag);
  const e = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) e[k] = v; else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...hijos.flat().filter(x => x !== null && x !== undefined && x !== false));
  return e;
}
function avisar(t, mal) {
  const a = $("#aviso"); a.textContent = t; a.className = mal ? "mal-fondo ver" : "ver";
  clearTimeout(avisar.t); avisar.t = setTimeout(() => a.className = "", Math.min(15000, 4000 + t.length * 50));
}
async function api(ruta, cuerpo) {
  const r = await fetch("/api/" + ruta, cuerpo ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) } : {});
  const d = await r.json();
  if (!r.ok) {
    if (r.status === 401 && ruta !== "entrar") { document.querySelectorAll("dialog[open]").forEach(x => x.close()); $("#app").hidden = true; $("#acceso").hidden = false; }
    throw new Error(d.error || "Error");
  }
  return d;
}

/* ---------- formularios ---------- */
function control(c, valor) {
  const base = { name: c.nombre, id: "f_" + c.nombre };
  if (c.opciones) {
    const s = h("select", base, h("option", { value: "" }, "—"), c.opciones.map(o => h("option", { value: o[0] }, o[1])));
    if (valor !== undefined && valor !== null) s.value = String(valor);
    return s;
  }
  if (c.tipo === "area") return h("textarea", { ...base, rows: 9, spellcheck: "false" }, valor || "");
  if (c.tipo === "casilla") return h("input", { ...base, type: "checkbox", checked: !!Number(valor) });
  const tipo = { fecha: "date", fechahora: "datetime-local", entero: "number", numero: "number", clave: "password" }[c.tipo] || "text";
  return h("input", { ...base, type: tipo, value: valor ?? "", step: c.tipo === "numero" ? "any" : "1", autocomplete: "off" });
}
async function abrir(clave, fijos = {}, previos = {}) {
  let f;
  try { f = await api("formulario/" + clave); } catch (e) { return avisar(e.message, true); }
  const error = h("p", { class: "mal", role: "alert" });
  const campos = f.campos.filter(c => c.valor !== "oculto").map(c => {
    const v = previos[c.nombre] !== undefined ? previos[c.nombre] : c.valor;
    const pista = c.tipo === "casilla" ? null : pistaDe(clave, c.nombre);
    return h("label", { class: c.tipo === "casilla" ? "casilla" : c.tipo === "area" ? "ancho" : "" },
      h("span", {}, c.titulo + (c.req ? " *" : "")), control(c, v), pista ? h("small", { class: "pista" }, pista) : null);
  });
  const form = $("#formulario");
  form.replaceChildren(...[h("h2", {}, f.titulo), h("p", { class: "nota" }, f.nota), pasosDe(clave),
    f.campos.some(c => c.req && c.valor !== "oculto") ? h("p", { class: "nota" }, "* Los campos con asterisco son obligatorios.") : null,
    campos.length ? h("div", { class: "campos" }, campos) : h("p", {}, "¿Confirmas la operación?"), error,
    h("div", { class: "fila fin" }, h("button", { type: "button", onclick: () => $("#dialogo").close() }, "Cancelar"),
      h("button", { type: "submit", class: "principal" }, "Aceptar"))].filter(Boolean));
  form.onsubmit = async ev => {
    ev.preventDefault();
    const datos = { ...fijos };
    for (const c of f.campos) {
      const el = form.elements[c.nombre];
      if (el) datos[c.nombre] = c.tipo === "casilla" ? (el.checked ? 1 : 0) : el.value;
    }
    const boton = form.querySelector("[type=submit]"); boton.disabled = true;
    try {
      const r = await api("accion/" + clave, datos);
      $("#dialogo").close(); avisar(r.mensaje);
      if (r.ir) await verEdi(r.ir); else await pintar();
    } catch (e) { error.textContent = e.message; boton.disabled = false; }
  };
  $("#dialogo").showModal();
}

/* ---------- tablas ---------- */
const COLUMNAS = { "L/V": "Carga", "Pos.": "Posición", "AAR": "Tipo AAR", "Sec.": "Orden en el tren" };
function tabla(columnas, filas, botones) {
  if (!filas.length) return h("div", { class: "tarjeta vacio-t" }, h("b", {}, "Aquí no hay nada que mostrar."),
    h("p", {}, "Quita los filtros, o usa un botón verde (si lo hay) para registrar algo nuevo."));
  return h("div", { class: "tabla" }, h("table", {},
    h("thead", {}, h("tr", {}, columnas.map(c => h("th", {}, COLUMNAS[c] || c)), botones ? h("th", { class: "no-imprimir" }, "Acciones") : null)),
    h("tbody", {}, filas.map(f => h("tr", {}, columnas.map(c => h("td", {}, String(f[c] ?? ""))),
      botones ? h("td", { class: "no-imprimir" }, h("div", { class: "botones" }, botones(f))) : null)))));
}
function botonesFila(f) {
  return vista.fila.filter(([, , cond]) => !cond || Object.entries(cond).every(([k, v]) => f[k] === v))
    .map(([a, texto]) => h("button", { onclick: () => a === "ver_edi" ? verEdi(f._id) : abrir(a, { id: f._id }, f._valores || {}) }, texto));
}
const consulta = () => new URLSearchParams(Object.entries(filtros).filter(([, v]) => v !== "")).toString();

async function pintar() {
  const turno = ++pintado;
  $("#titulo").textContent = modulo.titulo;
  document.querySelectorAll("#modulos button").forEach(b => b.classList.toggle("activa", b.dataset.id === modulo.id));
  if (modulo.id === "inicio") {
    $("#titulo").textContent = `Hola, ${menu.usuario}`; vista = null;
    ["#pestanas", "#acciones", "#filtros", "#resumen", "#contenido"].forEach(s => $(s).replaceChildren()); $("#nota").textContent = "";
    franjaDeAyuda();
    return pintarInicio(turno).catch(e => avisar(e.message, true));
  }
  const pestanas = (modulo.id === "patio" ? [{ id: "grafico", titulo: "Vista gráfica", filtros: [], fila: [], nota: "Vista de planeación. No sustituye señalización, enclavamientos ni autorizaciones de maniobra." }] : []).concat(modulo.vistas);
  vista = pestanas.find(p => vista && p.id === vista.id) || pestanas[0] || null;
  $("#pestanas").replaceChildren(...pestanas.map(p => h("button", { role: "tab", class: vista && p.id === vista.id ? "activa" : "",
    onclick: () => { vista = p; filtros = {}; pintar(); } }, p.titulo)));
  const nombre = vista && vista.id.split(".")[1];
  const propias = modulo.acciones.filter(a => {
    if (modulo.id !== "catalogos") return a.id !== "seguridad.mi_clave";
    // en catálogos, cada pestaña muestra su alta, su importación y sus acciones extra («<pestaña>__<acción>»)
    return nombre && (["nuevo_" + nombre, "importar_" + nombre].includes(a.vista) || a.vista.startsWith(nombre + "__"));
  });
  $("#acciones").replaceChildren(...propias.map(a => h("button", { class: "principal", onclick: () => abrir(a.id) }, a.titulo)));
  $("#nota").textContent = vista ? vista.nota : "";
  franjaDeAyuda();
  $("#filtros").replaceChildren(); $("#resumen").replaceChildren(); $("#contenido").replaceChildren();
  if (!vista) return;
  try {
    if (vista.id === "grafico") return await pintarPatio(turno);
    const d = await api(`vista/${vista.id}?${consulta()}`);
    if (turno !== pintado) return;
    const buscar = h("input", { type: "search", placeholder: "Buscar en la tabla ( / )", id: "buscar", "aria-label": "Buscar en la tabla" });
    $("#filtros").replaceChildren(...vista.filtros.map(c => {
      const el = control(c, filtros[c.nombre]);
      el.onchange = () => { filtros[c.nombre] = el.value; pintar(); };
      return h("label", {}, h("span", {}, c.titulo), el);
    }), h("label", {}, h("span", {}, "Buscar"), buscar),
      h("a", { class: "boton", href: `/api/vista/${vista.id}?${consulta()}&formato=csv`, download: "" }, "Exportar a Excel (CSV)"),
      h("button", { onclick: () => print() }, "Imprimir"));
    $("#resumen").replaceChildren(...(d.resumen || []).map(([n, v]) => h("div", { class: "tarjeta" }, h("b", {}, String(v)), n)));
    const columnas = d.filas.length ? Object.keys(d.filas[0]).filter(k => !k.startsWith("_")) : [];
    $("#contenido").replaceChildren(tabla(columnas, d.filas, vista.fila.length ? botonesFila : null));
    buscar.oninput = () => {
      const q = buscar.value.trim().toLowerCase();
      document.querySelectorAll("#contenido tbody tr").forEach(tr => tr.hidden = q && !tr.textContent.toLowerCase().includes(q));
    };
  } catch (e) { avisar(e.message, true); }
}

/* ---------- patio gráfico ---------- */
async function pintarPatio(turno) {
  const d = await api("patio" + (estacion ? "?estacion=" + estacion : ""));
  if (turno !== pintado) return;
  estacion = d.estacion;
  const sel = h("select", { id: "estacion", "aria-label": "Estación", onchange: e => { estacion = e.target.value; carroSel = null; pintar(); } },
    d.estaciones.map(e => h("option", { value: e.id }, `${e.codigo} · ${e.nombre}`)));
  sel.value = String(estacion);
  const buscar = h("input", { type: "search", id: "buscar", placeholder: "Buscar carro ( / )", "aria-label": "Buscar carro" });
  $("#filtros").replaceChildren(h("label", {}, h("span", {}, "Estación"), sel), h("label", {}, h("span", {}, "Buscar"), buscar));
  const carros = d.vias.flatMap(v => v.carros);
  $("#resumen").replaceChildren(...[["Carros", carros.length], ["Cargados", carros.filter(c => c.cargado).length],
    ["Vacíos", carros.filter(c => !c.cargado).length], ["Mal orden", carros.filter(c => c.mal_orden).length],
    ["Con retención", carros.filter(c => c.retenido.length).length]].map(([n, v]) => h("div", { class: "tarjeta" }, h("b", {}, String(v)), n)));
  const E = 4;   // píxeles por metro
  const detalle = h("aside", { class: "tarjeta" }, "👆 Toca un carro del dibujo para ver sus datos y lo que puedes hacer con él.");
  const elegir = (c, v) => {
    carroSel = c.id;
    document.querySelectorAll(".carro").forEach(g => g.classList.toggle("sel", g.dataset.id === String(c.id)));
    const acc = (texto, clave, fijos, previos) => modulo.acciones.some(a => a.id === clave) || vistaInventario().fila.some(f => f[0] === clave)
      ? h("button", { onclick: () => abrir(clave, fijos, previos) }, texto) : null;
    detalle.replaceChildren(h("h2", {}, `${c.inicial} ${c.numero}`),
      ...[`Tipo: ${c.tipo} ${c.tipo_aar || ""}`, `Longitud: ${c.longitud_m} m`, c.cargado ? "Cargado" : "Vacío", `Vía ${v.codigo}, posición ${c.posicion}`,
        c.mal_orden ? "En mal orden" : "", c.inspeccion_pendiente ? "Inspección pendiente" : "", c.restriccion ? "Restricción: " + c.restriccion : "",
        c.retenido.length ? "Retenido: " + c.retenido.join(", ") : "", c.block_to ? "Entregar a: " + c.block_to : "", c.switch_to ? "Dejar en: " + c.switch_to : ""]
        .filter(Boolean).map(t => h("div", {}, t)),
      h("div", { class: "botones columna" },
        acc("Simular movimiento", "patio.simular", {}, { carro_id: c.id }), acc("Programar movimiento", "patio.programar", {}, { carro_id: c.id }),
        c.mal_orden ? acc("Liberar mal orden", "patio.mo_liberar", { id: c.id }) : acc("Marcar mal orden", "patio.mal_orden", { id: c.id }),
        acc(c.cargado ? "Registrar descarga" : "Registrar carga", c.cargado ? "patio.descargar" : "patio.cargar", { id: c.id }),
        acc("Liberación del cliente", "patio.liberacion", { id: c.id })));
  };
  const vias = d.vias.map(v => {
    let x = 0;
    const figuras = v.carros.map(c => {
      const w = c.longitud_m * E, nombre = `${c.inicial} ${c.numero}`;
      const g = h("g", { class: ["carro", c.mal_orden ? "malo" : c.retenido.length ? "retenido" : c.cargado ? "cargado" : "vacio", carroSel === c.id ? "sel" : ""].join(" "),
        tabindex: "0", role: "button", "aria-label": nombre, "data-id": c.id, "data-marca": (c.inicial + c.numero).toLowerCase(),
        onclick: () => { elegir(c, v); if (innerWidth <= 800) detalle.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, onkeydown: ev => { if (ev.key === "Enter") elegir(c, v); } },
        h("rect", { x: x + 2, y: 4, width: w - 4, height: 30, rx: 4 }),
        h("text", { x: x + w / 2, y: 23, "text-anchor": "middle" }, c.numero + (c.inspeccion_pendiente || c.restriccion ? " !" : "")),
        h("title", {}, nombre));
      x += w; return g;
    });
    return h("div", { class: "tarjeta via" },
      h("div", { class: "cab" }, h("strong", {}, `${v.codigo} · ${v.nombre}`), h("span", { class: "nota" }, `${v.ocupado_m} de ${v.longitud_m} m · libres ${v.disponible_m} m`)),
      h("div", { class: "riel" }, h("svg", { width: v.longitud_m * E, height: 42 },
        h("line", { x1: 0, y1: 37, x2: v.longitud_m * E, y2: 37, stroke: "currentColor", "stroke-width": 2 }), figuras)));
  });
  const leyenda = h("p", { class: "nota leyenda" }, "Leyenda:", [["#1d5f99", "Cargado"], ["#6b7785", "Vacío"], ["#b97809", "Retenido"], ["#b3362b", "Mal orden"]]
    .flatMap(([c, n]) => { const s = h("span", {}); s.style.background = c; return [s, n]; }), "   ! inspección o restricción");
  $("#contenido").replaceChildren(h("div", { class: "dos" }, h("div", {}, vias, leyenda), detalle));
  buscar.oninput = () => {
    const q = buscar.value.toLowerCase().replace(/\s+/g, "");
    document.querySelectorAll(".carro").forEach(g => g.classList.toggle("apagado", !!q && !g.dataset.marca.includes(q)));
  };
  const previo = carros.find(c => c.id === carroSel);
  if (previo) elegir(previo, d.vias.find(v => v.carros.includes(previo)));
}
const vistaInventario = () => menu.modulos.find(m => m.id === "patio").vistas.find(v => v.id === "patio.inventario");

/* ---------- detalle de un mensaje EDI ---------- */
async function verEdi(id) {
  const turno = ++pintado;
  modulo = menu.modulos.find(m => m.id === "edi") || modulo;
  if (!menu.modulos.some(m => m.id === "edi")) return pintar();
  const r = await api("edi/" + id);
  if (turno !== pintado) return;
  $("#titulo").textContent = `Mensaje EDI ${r.id}: ${r.estado.replaceAll("_", " ")}`;
  $("#pestanas").replaceChildren(h("button", { onclick: () => { vista = null; pintar(); } }, "← Volver a la lista"));
  ["#guia", "#acciones", "#filtros", "#resumen"].forEach(s => $(s).replaceChildren());
  $("#nota").textContent = r.direccion === "saliente" ? "Generado en modo prueba. No se ha transmitido desde este sistema." : "";
  $("#contenido").replaceChildren(h("div", { class: "tarjeta" },
    h("p", {}, `${r.direccion}: de ${r.emisor} a ${r.receptor}, control ${r.control}`),
    r.transacciones.map(t => h("p", {}, `${t.tipo} · ${t.nombre}: ${t.segmentos} segmentos, ${t.equipos} equipos`)),
    r.notas.map(n => h("p", { class: "resultado" }, n)),
    r.hallazgos.length ? h("h2", {}, `Observaciones (${r.hallazgos.length})`) : h("p", { class: "bien" }, "Sin observaciones en las reglas que se revisan."),
    r.hallazgos.map(e => h("div", { class: "hallazgo " + e.nivel },
      h("b", {}, `${e.nivel === "error" ? "Error" : "Aviso"} ${e.codigo}${e.segmento ? " (segmento " + e.segmento + ")" : ""}: ${e.mensaje}`),
      h("div", {}, "Sugerencia: " + e.sugerencia))),
    r.conciliacion.length ? tabla(["Equipo", "En inventario", "Vía"], r.conciliacion.map(c => ({ Equipo: `${c.inicial} ${c.numero}`, "En inventario": c.en_inventario ? "Sí" : "No", "Vía": c.via || "—" }))) : null,
    r.acuse_997 ? h("details", {}, h("summary", {}, "Acuse 997 en borrador (no enviado)"), h("pre", {}, r.acuse_997)) : null,
    h("details", { open: true }, h("summary", {}, "Mensaje X12"), h("pre", { id: "crudo" }, r.original),
      h("a", { class: "boton", download: `edi_${r.id}.edi`, href: URL.createObjectURL(new Blob([r.original], { type: "text/plain" })) }, "Descargar"))));
}

/* ---------- arranque ---------- */
async function arrancar() {
  menu = await api("menu"); ayuda = await api("ayuda");
  menu.modulos.unshift({ id: "inicio", titulo: "Inicio", vistas: [], acciones: [] });
  $("#acceso").hidden = true; $("#app").hidden = false;
  reiniciarChat();
  $("#quien").textContent = `${menu.usuario} · ${menu.rol}`; $("#ferro").textContent = menu.ferrocarril;
  pintarMenu();
  modulo = menu.modulos[0]; vista = null; filtros = {};
  await pintar();
  primeraVez();
}
$("#acceso").onsubmit = async e => {
  e.preventDefault(); $("#error-acceso").textContent = "";
  try { await api("entrar", Object.fromEntries(new FormData(e.target))); e.target.reset(); await arrancar(); }
  catch (x) { $("#error-acceso").textContent = x.message; }
};
$("#salir").onclick = async () => { await api("salir", {}); location.reload(); };
$("#clave").onclick = () => abrir("seguridad.mi_clave");
conectarAyuda();
document.addEventListener("keydown", e => {
  if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && $("#buscar")) { e.preventDefault(); $("#buscar").focus(); }
});
fetch("/api/menu").then(r => { if (r.ok) arrancar(); });
