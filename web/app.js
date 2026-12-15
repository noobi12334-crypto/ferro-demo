"use strict";
const $ = s => document.querySelector(s);
let menu = null, modulo = null, vista = null, filtros = {}, estacion = "", carroSel = null, pintado = 0;

function h(tag, props = {}, ...hijos) {      // crea elementos sin interpretar HTML (evita XSS)
  const svg = ["svg", "g", "rect", "text", "line", "title", "circle", "path"].includes(tag);   // (canvas y demás: HTML)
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
  if (c.tipo === "punto") return h("div", { class: "punto-revision", role: "radiogroup", "aria-label": c.titulo },
    c.opciones.map(([v, t]) => h("label", { class: "opcion-" + v }, h("input", { type: "radio", name: c.nombre, value: v, checked: valor === v }), h("span", {}, t))));
  if (c.tipo === "foto") return controlFotos(c);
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
    const grupo = c.tipo === "punto" || c.tipo === "foto";      // varios controles: no van dentro de un <label>
    return h(grupo ? "div" : "label", { class: c.tipo === "casilla" ? "casilla" : c.tipo === "area" || grupo ? "ancho campo-" + c.tipo : "" },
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

/* Fotos desde la cámara del teléfono: se reducen a 1280 px en JPEG antes de enviarlas. */
function controlFotos(c) {
  const MAX = 3, guardadas = [];
  const oculto = h("input", { type: "hidden", name: c.nombre, value: "" });
  const vistas = h("div", { class: "fotos-previas" });
  const archivo = h("input", { type: "file", accept: "image/*", capture: "environment", multiple: true, class: "sin-ver", id: "f_" + c.nombre });
  const boton = h("button", { type: "button", onclick: () => archivo.click() }, "📷 Tomar o elegir foto");
  const estado = h("small", { class: "pista" }, `Hasta ${MAX} fotos.`);
  const pintar = () => {
    oculto.value = guardadas.length ? JSON.stringify(guardadas.map(g => g.datos)) : "";
    vistas.replaceChildren(...guardadas.map((g, i) => h("div", { class: "foto-previa" }, h("img", { src: g.url, alt: `Foto ${i + 1}` }),
      h("button", { type: "button", "aria-label": `Quitar foto ${i + 1}`, onclick: () => { URL.revokeObjectURL(g.url); guardadas.splice(i, 1); pintar(); } }, "✕"))));
    boton.disabled = guardadas.length >= MAX;
    estado.textContent = guardadas.length >= MAX ? `Ya tienes ${MAX} fotos.` : `Hasta ${MAX} fotos.`;
  };
  archivo.onchange = async () => {
    for (const f of [...archivo.files].slice(0, MAX - guardadas.length)) {
      estado.textContent = "Preparando la foto…";
      try {
        const img = await createImageBitmap(f), k = Math.min(1, 1280 / Math.max(img.width, img.height));
        const lienzo = h("canvas", { width: Math.round(img.width * k), height: Math.round(img.height * k) });
        lienzo.getContext("2d").drawImage(img, 0, 0, lienzo.width, lienzo.height);
        const blob = await new Promise(r => lienzo.toBlob(r, "image/jpeg", 0.72));
        const datos = await new Promise((ok, mal) => { const l = new FileReader(); l.onload = () => ok(l.result); l.onerror = mal; l.readAsDataURL(blob); });
        guardadas.push({ datos, url: URL.createObjectURL(blob) });
      } catch { avisar("No se pudo leer esa foto. Intenta tomarla otra vez.", true); }
    }
    archivo.value = ""; pintar();
  };
  return h("div", { class: "fotos" }, oculto, archivo, boton, estado, vistas);
}

/* ---------- tablas ---------- */
const COLUMNAS = { "L/V": "Carga", "Pos.": "Posición", "AAR": "Tipo AAR", "Sec.": "Orden en el tren" };
function tabla(columnas, filas, botones) {
  if (!filas.length) return h("div", { class: "tarjeta vacio-t" }, h("b", {}, "Aquí no hay nada que mostrar."),
    h("p", {}, "Quita los filtros, o usa un botón verde (si lo hay) para registrar algo nuevo."));
  return h("div", { class: "tabla" }, h("table", {},
    h("thead", {}, h("tr", {}, columnas.map(c => h("th", {}, COLUMNAS[c] || c)), botones ? h("th", { class: "no-imprimir" }, "Acciones") : null)),
    h("tbody", {}, filas.map(f => h("tr", {}, columnas.map(c => h("td", {}, c === "Fotos" && f._fotos?.length
        ? h("div", { class: "miniaturas" }, f._fotos.map(id => h("a", { href: `/api/foto/${id}`, target: "_blank", rel: "noopener" },
            h("img", { src: `/api/foto/${id}`, alt: "Foto de la inspección", loading: "lazy" }))))
        : String(f[c] ?? ""))),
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
  const especiales = modulo.id === "patio" ? [{ id: "grafico", titulo: "Vista gráfica", filtros: [], fila: [], nota: "Vista de planeación. No sustituye señalización, enclavamientos ni autorizaciones de maniobra. Arrastra un carro a otra vía para moverlo." }]
    : modulo.id === "trenes" && modulo.acciones.some(a => a.id === "trenes.armar") ? [{ id: "armar", titulo: "Armar tren", filtros: [], fila: [], nota: "Arma el consist arrastrando los carros en el orden en que irán, del frente a la cola." }] : [];
  const pestanas = especiales.concat(modulo.vistas);
  vista = pestanas.find(p => vista && p.id === vista.id) || pestanas[0] || null;
  $("#pestanas").replaceChildren(...pestanas.map(p => h("button", { role: "tab", class: vista && p.id === vista.id ? "activa" : "",
    onclick: () => { vista = p; filtros = {}; pintar(); } }, p.titulo)));
  const nombre = vista && vista.id.split(".")[1];
  const propias = modulo.acciones.filter(a => {
    if (["trenes.armar", "patio.mover_ahora"].includes(a.id)) return false;      // se usan arrastrando, no con formulario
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
    if (vista.id === "armar") return await pintarArmador(turno);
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
    $("#contenido").replaceChildren(...(d.mapa ? [dibujarRed(d.mapa)] : []), tabla(columnas, d.filas, vista.fila.length ? botonesFila : null));
    buscar.oninput = () => {
      const q = buscar.value.trim().toLowerCase();
      document.querySelectorAll("#contenido tbody tr").forEach(tr => tr.hidden = q && !tr.textContent.toLowerCase().includes(q));
    };
  } catch (e) { avisar(e.message, true); }
}

/* ---------- mapa de la red ---------- */
const TARJETA_RED = { PRG: [-250, -100], CUN: [-200, -112], POX: [-290, -4], CTM: [18, -50], PAL: [22, -26] };   // dónde va la tarjeta de cada terminal (si no, a la derecha)
function dibujarRed(m) {
  const linea = t => h("g", { class: "tramo" + (t.carga ? " carga" : "") },
    h("line", { x1: t.puntos[0][0], y1: t.puntos[0][1], x2: t.puntos[1][0], y2: t.puntos[1][1] }),
    h("title", {}, t.nombre + (t.carga ? " · con servicio de carga" : " · sin servicio de carga")));
  const ciudad = c => h("g", { class: "ciudad" }, h("circle", { cx: c.x, cy: c.y, r: 3 }), h("text", { x: c.x + 6, y: c.y + 4 }, c.nombre));
  const terminal = t => {
    const [dx, dy] = TARJETA_RED[t.codigo] || [18, -50], x = t.x + dx, y = t.y + dy, W = 232;
    const estado = [t.retenidos ? `${t.retenidos} retenido${t.retenidos > 1 ? "s" : ""}` : "", t.mal_orden ? `${t.mal_orden} mal orden` : "",
      t.peligrosos ? `${t.peligrosos} peligroso${t.peligrosos > 1 ? "s" : ""}` : ""].filter(Boolean).join(" · ");
    const abrirPatio = () => { estacion = t.id; carroSel = null; irA({ modulo: "patio", vista: "grafico" }); };
    return h("g", { class: "terminal" + (t.retenidos || t.mal_orden ? " atencion" : ""), tabindex: "0", role: "button",
      "aria-label": `${t.nombre}: ${t.carros} carros. Abrir su patio`, onclick: abrirPatio, onkeydown: e => { if (e.key === "Enter") abrirPatio(); } },
      h("circle", { class: "punto", cx: t.x, cy: t.y, r: 11 }),
      h("rect", { class: "ficha", x, y, width: W, height: 100, rx: 10 }),
      h("text", { class: "nombre", x: x + 12, y: y + 25 }, `${t.codigo} · ${t.lugar}`),
      h("text", { x: x + 12, y: y + 47 }, `${t.carros} carros · ${t.cargados} cargados`),
      h("text", { class: "estado", x: x + 12, y: y + 67 }, estado ? "⚠ " + estado : "Sin problemas"),
      h("rect", { class: "pista", x: x + 12, y: y + 80, width: W - 100, height: 10, rx: 5 }),
      t.ocupacion ? h("rect", { class: "lleno", x: x + 12, y: y + 80, width: Math.max(5, (W - 100) * Math.min(t.ocupacion, 100) / 100), height: 10, rx: 5 }) : null,
      h("text", { class: "chico", x: x + W - 80, y: y + 90 }, `${t.ocupacion} % vías`),
      h("title", {}, `${t.nombre}\n${t.carros} carros (${t.cargados} cargados, ${t.vacios} vacíos)\nCon retención: ${t.retenidos} · Mal orden: ${t.mal_orden}` +
        ` · Peligrosos: ${t.peligrosos}\nOcupación de vías: ${t.ocupacion} %` + (t.permanencia !== null ? `\nPermanencia promedio: ${t.permanencia} días` : "") +
        `\nEn demora: ${t.demora}\nToca para abrir su patio`));
  };
  const leyenda = h("g", { class: "leyenda" },
    h("g", { class: "tramo carga" }, h("line", { x1: m.ancho - 250, y1: m.alto - 50, x2: m.ancho - 206, y2: m.alto - 50 })),
    h("text", { x: m.ancho - 196, y: m.alto - 44 }, "Con servicio de carga"),
    h("g", { class: "tramo" }, h("line", { x1: m.ancho - 250, y1: m.alto - 20, x2: m.ancho - 206, y2: m.alto - 20 })),
    h("text", { x: m.ancho - 196, y: m.alto - 14 }, "Sin servicio de carga"));
  return h("div", { class: "mapa-red tarjeta" },
    h("svg", { viewBox: `0 0 ${m.ancho} ${m.alto}`, role: "img", "aria-label": "Esquema de la red de Tren Maya con sus terminales" },
      ...m.tramos.map(linea), ...m.ciudades.map(ciudad), ...m.terminales.map(terminal), leyenda),
    m.sin_ubicacion.length ? h("p", { class: "nota" }, "Sin lugar en el esquema (ver la tabla): " + m.sin_ubicacion.join(", ")) : null);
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
        acc("Liberación del cliente", "patio.liberacion", { id: c.id }),
        acc("Inspeccionar (lista y fotos)", "patio.inspeccionar", {}, { carro_id: c.id }),
        h("button", { onclick: () => irA({ modulo: "patio", vista: "patio.historial", filtros: { equipo: `${c.inicial} ${c.numero}` } }) }, "Ver su historial")));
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
      if (puedeHacer("patio.simular") || puedeHacer("patio.programar"))
        arrastrable(g, { etiqueta: () => [iconoCarro(estadoCarro(c)), " " + nombre], destino: ".via[data-via]",
          soltar: t => { const dv = d.vias.find(x => String(x.id) === t.dataset.via); if (dv && dv.id !== v.id) preguntarMovimiento(c, v, dv); } });
      x += w; return g;
    });
    return h("div", { class: "tarjeta via", "data-via": v.id },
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
  pintarMenu(); pintarOpciones();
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
