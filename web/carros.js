/* Portapapeles de carros, lista de carros con columnas, resumen con gráfica y recorrido de trenes por estaciones. */

/* ---------- paleta categórica (8 tonos en orden fijo; lo demás va a «Otros» en gris) ---------- */
const SERIES = {
  dia: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
  noche: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
};
const OTROS_COLOR = "#8a9a9f";
const serie = i => (document.body.classList.contains("oscuro") ? SERIES.noche : SERIES.dia)[i];

/* Agrupa valores: los 7 más frecuentes con color propio y el resto en «Otros» (nunca se inventan tonos nuevos).
   «Sin dato» y «Vacío (sin carga)» van en gris al final: no son una categoría y no gastan un tono. */
const NEUTROS = ["(sin dato)", "Vacío (sin carga)"];
function agrupar(carros, campo) {
  const cuenta = new Map();
  for (const c of carros) { const v = valorGrupo(c, campo); cuenta.set(v, (cuenta.get(v) || 0) + 1); }
  const neutros = NEUTROS.filter(v => cuenta.has(v)).map(v => ({ valor: v, valores: [v], n: cuenta.get(v), color: OTROS_COLOR }));
  NEUTROS.forEach(v => cuenta.delete(v));
  const orden = [...cuenta.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])));
  const propios = orden.length <= 8 ? orden : orden.slice(0, 7);
  const resto = orden.length <= 8 ? [] : orden.slice(7);
  const grupos = propios.map(([v, n], i) => ({ valor: v, valores: [v], n, color: serie(i) }));
  if (resto.length) grupos.push({ valor: `Otros (${resto.length})`, valores: resto.map(r => r[0]), n: resto.reduce((s, r) => s + r[1], 0), color: OTROS_COLOR });
  return grupos.concat(neutros);
}
function valorGrupo(c, campo) {
  if (campo === "estadia") {
    const d = c.estadia_dias;
    return d == null ? "Sin fecha de llegada" : d < 1 ? "Menos de 1 día" : d < 3 ? "1 a 3 días" : d < 7 ? "3 a 7 días" : "7 días o más";
  }
  if (campo === "via") return `${c.estacion} ${c.via}`;
  if (campo === "mercancia" && (c.le ? c.le === "Vacío" : !c.cargado)) return "Vacío (sin carga)";
  const v = c[campo];
  return v === "" || v == null ? "(sin dato)" : String(v);
}
const AGRUPAR_POR = [["estado", "Estado operativo"], ["le", "Cargado / vacío"], ["tipo", "Tipo de unidad"], ["mercancia", "Mercancía"],
  ["destino", "Destino"], ["consignatario", "Consignatario"], ["entregar_a", "Entregar a"], ["via", "Vía"], ["estadia", "Estadía"], ["tren", "Tren"]];

/* ---------- portapapeles ---------- */
const llavePortapapeles = () => "portapapeles." + (menu?.usuario || "");
function leerPortapapeles() {
  try { const v = JSON.parse(guardado.leer(llavePortapapeles()) || "[]"); return Array.isArray(v) ? v.filter(Number.isInteger) : []; }
  catch { return []; }
}
function ponerPortapapeles(ids) {
  guardado.poner(llavePortapapeles(), JSON.stringify([...new Set(ids)].slice(0, 500)));
  marcarPortapapeles();
}
function alPortapapeles(ids) {
  const antes = leerPortapapeles(), nuevos = ids.filter(i => !antes.includes(i));
  ponerPortapapeles(antes.concat(nuevos));
  avisar(nuevos.length ? `${nuevos.length} carro(s) al portapapeles (${antes.length + nuevos.length} en total).` : "Esos carros ya estaban en el portapapeles.");
}
function marcarPortapapeles() {
  const b = $("#portapapeles-btn");
  if (b) b.querySelector("span").textContent = `Portapapeles (${leerPortapapeles().length})`;
}

async function verPortapapeles() {
  const ids = leerPortapapeles();
  let carros = [];
  if (ids.length) {
    try { carros = (await api("carros?ids=" + ids.join(","))).carros; } catch (e) { return avisar(e.message, true); }
  }
  const fuera = ids.length - carros.length;
  if (fuera) ponerPortapapeles(carros.map(c => c.id));           // los que ya salieron de la línea se quitan
  const form = $("#formulario");
  form.onsubmit = ev => ev.preventDefault();
  const quitar = id => { ponerPortapapeles(leerPortapapeles().filter(x => x !== id)); verPortapapeles(); };
  const puedeArmar = tieneAccion("trenes.armar");
  form.replaceChildren(
    h("h2", {}, "Portapapeles de carros"),
    h("p", { class: "nota" }, "Junta carros de cualquier pantalla (patio, lista o resumen) para verlos juntos, exportarlos o armar un tren. Se guarda en este equipo."),
    fuera ? h("p", { class: "resultado" }, `Se quitaron ${fuera} carro(s) que ya no están en línea.`) : null,
    carros.length ? h("div", { class: "tabla" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Equipo", "Estación", "Vía", "L/V", "Estado", "Destino", ""].map(t => h("th", {}, t)))),
      h("tbody", {}, carros.map(c => h("tr", {},
        h("td", {}, h("button", { type: "button", class: "enlace-equipo", onclick: () => { $("#dialogo").close(); abrirCajonCarro(c.id); } }, c.equipo)),
        h("td", {}, c.estacion), h("td", {}, c.via), h("td", {}, c.le), h("td", {}, c.estado), h("td", {}, c.destino),
        h("td", {}, h("button", { type: "button", "aria-label": "Quitar " + c.equipo, onclick: () => quitar(c.id) }, "Quitar")))))))
      : h("p", {}, "El portapapeles está vacío. En la lista de carros marca algunos y toca «Al portapapeles»."),
    h("div", { class: "fila fin" },
      carros.length ? h("button", { type: "button", onclick: () => { $("#dialogo").close(); irA({ modulo: "patio", vista: "lista", filtros: { portapapeles: "1" } }); } }, "Ver en la lista") : null,
      carros.length ? h("button", { type: "button", onclick: () => exportarCarros(carros, COLS_BASICAS, "portapapeles") }, "Exportar (CSV)") : null,
      carros.length && puedeArmar ? h("button", { type: "button", onclick: () => abrir("trenes.armar", {}, { carros: JSON.stringify(carros.map(c => c.id)) }) }, "Armar tren con estos") : null,
      carros.length ? h("button", { type: "button", class: "peligro-btn", onclick: () => { ponerPortapapeles([]); verPortapapeles(); } }, "Vaciar") : null,
      h("button", { type: "button", onclick: () => $("#dialogo").close() }, "Cerrar")));
  if (!$("#dialogo").open) $("#dialogo").showModal();
}
const COLS_BASICAS = [{ id: "equipo", titulo: "Equipo" }, { id: "tipo", titulo: "Tipo" }, { id: "estacion", titulo: "Estación" }, { id: "via", titulo: "Vía" },
  { id: "pos", titulo: "Pos." }, { id: "le", titulo: "L/V" }, { id: "estado", titulo: "Estado" }, { id: "mercancia", titulo: "Mercancía" }, { id: "destino", titulo: "Destino" }];

function exportarCarros(carros, columnas, nombre) {
  const q = v => { const s = v == null ? "" : String(v); return /[",\r\n;]/.test(s) || /^[=+\-@]/.test(s) ? `"${(/^[=+\-@]/.test(s) ? "'" : "") + s.replace(/"/g, '""')}"` : s; };
  const texto = [columnas.map(c => q(c.titulo)).join(","), ...carros.map(c => columnas.map(k => q(c[k.id])).join(","))].join("\r\n");
  const url = URL.createObjectURL(new Blob(["﻿" + texto], { type: "text/csv" }));
  h("a", { href: url, download: `carros_${nombre}_${new Date().toISOString().slice(0, 10)}.csv` }).click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

/* ---------- lista de carros ---------- */
let cacheCarros = null;
async function cargarCarros(estacion) {
  const d = await api("carros" + (estacion ? "?estacion=" + estacion : ""));
  cacheCarros = d;
  return d;
}

async function pintarListaCarros(turno) {
  const d = await cargarCarros(filtros.estacion || "");
  if (turno !== pintado) return;
  const llaveCols = "lista.columnas." + menu.usuario;
  let visibles;
  try { visibles = JSON.parse(guardado.leer(llaveCols) || "null"); } catch { visibles = null; }
  if (!Array.isArray(visibles) || !visibles.length) visibles = d.columnas.filter(c => c.visible).map(c => c.id);
  const columnas = () => d.columnas.filter(c => visibles.includes(c.id));
  const sel = new Set();
  let soloSel = false, ordenCol = null, ordenDir = 1;

  const est = h("select", { "aria-label": "Estación", onchange: e => { filtros = { ...filtros, estacion: e.target.value }; pintar(); } },
    h("option", { value: "" }, "Todas"), d.estaciones.map(e => h("option", { value: e.id }, `${e.codigo} · ${e.nombre}`)));
  est.value = filtros.estacion || "";
  const buscar = h("input", { type: "search", id: "buscar", placeholder: "Equipo, mercancía, destino… ( / )", "aria-label": "Buscar carro" });
  const enPorta = filtros.portapapeles === "1" ? new Set(leerPortapapeles()) : null;
  const filtroCampo = filtros.campo ? AGRUPAR_POR.find(a => a[0] === filtros.campo) : null;
  const valoresCampo = filtros.valores ? JSON.parse(filtros.valores) : null;
  const avisoFiltro = enPorta ? "Solo los carros del portapapeles"
    : filtroCampo ? `${filtroCampo[1]}: ${valoresCampo.length > 1 ? valoresCampo.length + " valores (Otros)" : valoresCampo[0]}` : "";
  $("#filtros").replaceChildren(h("label", {}, h("span", {}, "Estación"), est), h("label", {}, h("span", {}, "Buscar"), buscar),
    avisoFiltro ? h("button", { type: "button", class: "pildora activa", title: "Quitar este filtro",
      onclick: () => { filtros = { estacion: filtros.estacion || "" }; pintar(); } }, avisoFiltro + " ✕") : null);

  const base = d.carros.filter(c => (!enPorta || enPorta.has(c.id)) && (!valoresCampo || valoresCampo.includes(valorGrupo(c, filtros.campo))));
  const meta = h("div", { class: "tabla-meta" });
  const barra = h("div", { class: "fila lista-barra no-imprimir" });
  const tbody = h("tbody"), thead = h("tr");
  const visiblesAhora = () => {
    const q = buscar.value.trim().toLowerCase();
    let v = base.filter(c => (!soloSel || sel.has(c.id)) && (!q || columnas().some(k => String(c[k.id] ?? "").toLowerCase().includes(q))));
    if (ordenCol) v = [...v].sort((a, b) => ordenDir * compararCeldas(a[ordenCol], b[ordenCol]));
    return v;
  };
  const pintarTodo = () => {
    const v = visiblesAhora();
    const todos = v.length && v.every(c => sel.has(c.id));
    const marcaTodos = h("input", { type: "checkbox", "aria-label": "Marcar todos los que se ven", checked: !!todos,
      onchange: e => { v.forEach(c => e.target.checked ? sel.add(c.id) : sel.delete(c.id)); pintarTodo(); } });
    thead.replaceChildren(h("th", { class: "no-imprimir" }, marcaTodos), ...columnas().map(k => h("th", { class: "ordenable", onclick: () => {
      if (ordenCol === k.id) { if (ordenDir === 1) ordenDir = -1; else ordenCol = null; } else { ordenCol = k.id; ordenDir = 1; }
      pintarTodo();
    } }, k.titulo, ordenCol === k.id ? h("span", { class: "flecha" }, ordenDir === 1 ? " ▲" : " ▼") : null)));
    tbody.replaceChildren(...(v.length ? v.slice(0, 1000).map(c => h("tr", { class: sel.has(c.id) ? "seleccionada" : c.estado === "Mal orden" ? "fila-peligro" : "" },
      h("td", { class: "no-imprimir" }, h("input", { type: "checkbox", "aria-label": "Marcar " + c.equipo, checked: sel.has(c.id),
        onchange: e => { e.target.checked ? sel.add(c.id) : sel.delete(c.id); pintarTodo(); } })),
      ...columnas().map(k => h("td", {}, k.id === "equipo"
        ? h("button", { type: "button", class: "enlace-equipo", onclick: () => abrirCajonCarro(c.id) }, c.equipo)
        : c[k.id] == null ? "" : String(c[k.id])))))
      : [h("tr", {}, h("td", { colspan: String(columnas().length + 1), class: "vacio-t" }, "Ningún carro coincide."))]));
    meta.replaceChildren(h("span", { class: "tabular" }, `Mostrando ${Math.min(v.length, 1000)} de ${base.length} carros` + (v.length > 1000 ? " (se muestran los primeros 1000; usa la búsqueda)" : "")),
      h("span", { class: "tabular" }, `${sel.size} marcado(s)`), h("span", { class: "pista" }, `Datos de las ${d.generado}`));
    const marcados = () => base.filter(c => sel.has(c.id));
    barra.replaceChildren(
      h("button", { type: "button", onclick: () => { v.forEach(c => sel.add(c.id)); pintarTodo(); } }, "Marcar los que se ven"),
      h("button", { type: "button", disabled: !sel.size, onclick: () => { sel.clear(); soloSel = false; pintarTodo(); } }, "Desmarcar"),
      h("button", { type: "button", class: soloSel ? "activa" : "", "aria-pressed": String(soloSel), disabled: !sel.size && !soloSel,
        onclick: () => { soloSel = !soloSel; pintarTodo(); } }, soloSel ? "Ver todos" : "Ver solo marcados"),
      h("button", { type: "button", class: "principal", disabled: !sel.size, onclick: () => alPortapapeles(marcados().map(c => c.id)) }, "📋 Al portapapeles"),
      h("button", { type: "button", onclick: () => exportarCarros(sel.size ? marcados() : v, columnas(), sel.size ? "marcados" : "lista") },
        sel.size ? "Exportar marcados (CSV)" : "Exportar lo que se ve (CSV)"),
      h("button", { type: "button", onclick: elegirColumnas }, "Columnas…"),
      h("button", { type: "button", onclick: () => print() }, "Imprimir"));
  };
  const elegirColumnas = () => {
    const form = $("#formulario");
    const cajas = d.columnas.map(k => h("label", { class: "casilla" }, h("input", { type: "checkbox", value: k.id, checked: visibles.includes(k.id) }), h("span", {}, k.titulo)));
    form.onsubmit = ev => {
      ev.preventDefault();
      const elegidas = cajas.map(l => l.querySelector("input")).filter(i => i.checked).map(i => i.value);
      if (!elegidas.length) return avisar("Elige al menos una columna.", true);
      visibles = elegidas; guardado.poner(llaveCols, JSON.stringify(visibles)); $("#dialogo").close(); pintarTodo();
    };
    form.replaceChildren(h("h2", {}, "Columnas de la lista"), h("p", { class: "nota" }, "Se recuerdan en este equipo."), h("div", { class: "columnas-lista" }, cajas),
      h("div", { class: "fila fin" },
        h("button", { type: "button", onclick: () => { guardado.poner(llaveCols, ""); visibles = d.columnas.filter(c => c.visible).map(c => c.id); $("#dialogo").close(); pintarTodo(); } }, "Las de siempre"),
        h("button", { type: "button", onclick: () => $("#dialogo").close() }, "Cancelar"), h("button", { type: "submit", class: "principal" }, "Aplicar")));
    $("#dialogo").showModal();
  };
  buscar.oninput = pintarTodo;
  const cuenta = (f) => base.filter(f).length;
  $("#resumen").replaceChildren(...[["Carros", base.length], ["Cargados", cuenta(c => c.le === "Cargado")], ["Vacíos", cuenta(c => c.le === "Vacío")],
    ["Disponibles", cuenta(c => c.estado === "Disponible")], ["Restringidos", cuenta(c => c.estado === "Restringido")], ["Mal orden", cuenta(c => c.estado === "Mal orden")]]
    .map(([n, v]) => h("div", { class: "tarjeta" }, h("b", { class: "tabular" }, String(v)), n)));
  pintarTodo();
  $("#contenido").replaceChildren(barra, meta, h("div", { class: "tabla" }, h("table", {}, h("thead", {}, thead), tbody)));
}

/* ---------- resumen con gráfica ---------- */
let resumenAlcance = { tipo: "todo" }, resumenAgrupar = "estado", resumenForma = "anillo";

async function pintarResumenPatio(turno) {
  const d = await cargarCarros("");
  if (turno !== pintado) return;
  const enAlcance = c => resumenAlcance.tipo === "todo" || (resumenAlcance.tipo === "estacion" ? c.estacion_id === resumenAlcance.id : c.via_id === resumenAlcance.id);
  const carros = d.carros.filter(enAlcance);
  const vias = d.vias.filter(v => resumenAlcance.tipo === "todo" || (resumenAlcance.tipo === "estacion" ? v.estacion_id === resumenAlcance.id : v.id === resumenAlcance.id));
  const nombreAlcance = resumenAlcance.tipo === "todo" ? "Toda la red" : resumenAlcance.nombre;

  /* árbol estación → vías */
  const nodo = (alc, texto, n) => h("button", { type: "button", class: "arbol-nodo" + (resumenAlcance.tipo === alc.tipo && resumenAlcance.id === alc.id ? " activa" : ""),
    onclick: () => { resumenAlcance = alc; pintar(); } }, h("span", {}, texto), h("span", { class: "cuenta tabular" }, String(n)));
  const arbol = h("nav", { class: "tarjeta resumen-arbol", "aria-label": "Estaciones y vías" },
    nodo({ tipo: "todo" }, "Toda la red", d.carros.length),
    d.estaciones.map(e => h("details", { open: resumenAlcance.tipo !== "todo" && (resumenAlcance.id === e.id || d.vias.some(v => v.id === resumenAlcance.id && v.estacion_id === e.id)) },
      h("summary", {}, nodo({ tipo: "estacion", id: e.id, nombre: `${e.codigo} · ${e.nombre}` }, e.codigo, d.carros.filter(c => c.estacion_id === e.id).length)),
      d.vias.filter(v => v.estacion_id === e.id).map(v => nodo({ tipo: "via", id: v.id, nombre: `${e.codigo} vía ${v.codigo}` }, `Vía ${v.codigo} · ${v.tipo}`,
        d.carros.filter(c => c.via_id === v.id).length)))));

  /* cifras */
  const n = f => carros.filter(f).length;
  const metros = vias.reduce((s, v) => s + v.longitud_m, 0), ocupados = carros.reduce((s, c) => s + c.longitud_m, 0);
  const conEstadia = carros.filter(c => c.estadia_dias != null);
  const cifras = [
    ["Estaciones", new Set(vias.map(v => v.estacion_id)).size], ["Vías", vias.length], ["Carros en línea", carros.length],
    ["Cargados", n(c => c.le === "Cargado")], ["Vacíos", n(c => c.le === "Vacío")], ["Disponibles", n(c => c.estado === "Disponible")],
    ["Restringidos", n(c => c.estado === "Restringido")], ["Mal orden", n(c => c.estado === "Mal orden")],
    ["Inspección pendiente", n(c => c.estado === "Inspección pendiente")], ["En un tren", n(c => !!c.tren)],
    ["Materiales peligrosos", n(c => !!c.peligro)], ["Almacenados", n(c => c.estado === "Almacenado")],
    ["Toneladas brutas", Math.round(carros.reduce((s, c) => s + c.bruto_t, 0)).toLocaleString("es-MX")],
    ["Ocupación de vías", metros ? `${Math.round(100 * ocupados / metros)} % (${Math.round(ocupados).toLocaleString("es-MX")} de ${Math.round(metros).toLocaleString("es-MX")} m)` : "—"],
    ["Estadía promedio", conEstadia.length ? `${(conEstadia.reduce((s, c) => s + c.estadia_dias, 0) / conEstadia.length).toFixed(1)} días` : "—"],
    ["Estadía de 3 días o más", n(c => (c.estadia_dias ?? 0) >= 3)],
  ];
  const tablaCifras = h("section", { class: "tarjeta resumen-cifras" }, h("h2", {}, nombreAlcance),
    h("dl", {}, cifras.flatMap(([k, v]) => [h("dt", {}, k), h("dd", { class: "tabular" }, String(v))])),
    h("p", { class: "nota" }, `Datos de las ${d.generado}, base local.`));

  /* gráfica */
  const grupos = agrupar(carros, resumenAgrupar);
  const selAgr = h("select", { "aria-label": "Agrupar por", onchange: e => { resumenAgrupar = e.target.value; pintar(); } },
    AGRUPAR_POR.map(([id, t]) => h("option", { value: id }, t)));
  selAgr.value = resumenAgrupar;
  const formas = h("div", { class: "patio-grupo", role: "group", "aria-label": "Forma de la gráfica" },
    [["anillo", "Anillo"], ["barras", "Barras"]].map(([id, t]) => h("button", { type: "button", class: "pildora" + (resumenForma === id ? " activa" : ""),
      "aria-pressed": String(resumenForma === id), onclick: () => { resumenForma = id; pintar(); } }, t)));
  const menuGrupo = h("div", { class: "grafica-menu", hidden: true, role: "menu" });
  const abrirGrupo = (g, ev) => {
    const ids = carros.filter(c => g.valores.includes(valorGrupo(c, resumenAgrupar))).map(c => c.id);
    menuGrupo.replaceChildren(h("b", {}, `${g.valor}: ${g.n} carro(s)`),
      h("button", { type: "button", role: "menuitem", onclick: () => irA({ modulo: "patio", vista: "lista", filtros: {
        estacion: resumenAlcance.tipo === "estacion" ? String(resumenAlcance.id) : "", campo: resumenAgrupar, valores: JSON.stringify(g.valores) } }) }, "Ver en la lista"),
      h("button", { type: "button", role: "menuitem", onclick: () => { alPortapapeles(ids); menuGrupo.hidden = true; } }, "📋 Al portapapeles"),
      h("button", { type: "button", role: "menuitem", onclick: () => { menuGrupo.hidden = true; } }, "Cerrar"));
    const caja = ev.currentTarget.closest(".resumen-grafica").getBoundingClientRect();
    menuGrupo.style.left = Math.min(ev.clientX - caja.left, caja.width - 200) + "px";
    menuGrupo.style.top = (ev.clientY - caja.top + 8) + "px";
    menuGrupo.hidden = false;
    menuGrupo.querySelector("button").focus();
  };
  const tip = h("div", { class: "grafica-tip", hidden: true, role: "status" });
  const mostrarTip = (g, ev) => {
    const caja = ev.currentTarget.closest(".resumen-grafica").getBoundingClientRect();
    tip.textContent = `${g.valor}: ${g.n} (${Math.round(100 * g.n / carros.length)} %)`;
    tip.style.left = (ev.clientX - caja.left + 12) + "px"; tip.style.top = (ev.clientY - caja.top + 12) + "px"; tip.hidden = false;
  };
  const dibujo = !carros.length ? h("p", { class: "vacio-t" }, "No hay carros en esta selección.")
    : resumenForma === "anillo" ? anillo(grupos, carros.length, mostrarTip, () => { tip.hidden = true; }, abrirGrupo)
      : barras(grupos, mostrarTip, () => { tip.hidden = true; }, abrirGrupo);
  const leyenda = h("ul", { class: "grafica-leyenda" }, grupos.map(g => {
    const m = h("span", { class: "leyenda-muestra" }); m.style.background = g.color;
    return h("li", {}, h("button", { type: "button", onclick: ev => abrirGrupo(g, ev) }, m, h("span", {}, g.valor),
      h("b", { class: "tabular" }, String(g.n)), h("span", { class: "pista tabular" }, `${Math.round(100 * g.n / carros.length)} %`)));
  }));
  const grafica = h("section", { class: "tarjeta resumen-grafica" },
    h("div", { class: "fila" }, h("label", {}, h("span", {}, "Agrupar por "), selAgr), formas),
    h("div", { class: "grafica-cuerpo" }, dibujo, leyenda), tip, menuGrupo,
    h("p", { class: "nota" }, "Toca una parte de la gráfica o de la lista para ver esos carros o pasarlos al portapapeles."));
  $("#contenido").replaceChildren(h("div", { class: "resumen-patio" }, arbol, tablaCifras, grafica));
}

function anillo(grupos, total, sobre, fuera, toca) {
  const R = 110, r = 70, C = 130, ns = "http://www.w3.org/2000/svg";
  const svg = h("svg", { viewBox: "0 0 260 260", width: 260, height: 260, role: "img", "aria-label": "Gráfica de anillo: " + grupos.map(g => `${g.valor} ${g.n}`).join(", ") });
  let a0 = -Math.PI / 2;
  const punto = (rad, a) => [C + rad * Math.cos(a), C + rad * Math.sin(a)];
  for (const g of grupos) {
    const a1 = a0 + 2 * Math.PI * g.n / total;
    let el;
    if (grupos.length === 1) {
      el = document.createElementNS(ns, "path");
      el.setAttribute("d", `M ${C - R} ${C} a ${R} ${R} 0 1 0 ${2 * R} 0 a ${R} ${R} 0 1 0 ${-2 * R} 0 M ${C - r} ${C} a ${r} ${r} 0 1 1 ${2 * r} 0 a ${r} ${r} 0 1 1 ${-2 * r} 0`);
      el.setAttribute("fill-rule", "evenodd");
    } else {
      const grande = a1 - a0 > Math.PI ? 1 : 0;
      const [x0, y0] = punto(R, a0), [x1, y1] = punto(R, a1), [x2, y2] = punto(r, a1), [x3, y3] = punto(r, a0);
      el = document.createElementNS(ns, "path");
      el.setAttribute("d", `M ${x0} ${y0} A ${R} ${R} 0 ${grande} 1 ${x1} ${y1} L ${x2} ${y2} A ${r} ${r} 0 ${grande} 0 ${x3} ${y3} Z`);
    }
    el.setAttribute("fill", g.color); el.setAttribute("class", "segmento"); el.setAttribute("tabindex", "0");
    el.setAttribute("aria-label", `${g.valor}: ${g.n}`);
    el.addEventListener("mousemove", ev => sobre(g, ev)); el.addEventListener("mouseleave", fuera);
    el.addEventListener("click", ev => toca(g, ev)); el.addEventListener("keydown", ev => { if (ev.key === "Enter") toca(g, ev); });
    svg.append(el);
    a0 = a1;
  }
  const t = document.createElementNS(ns, "text");
  t.setAttribute("x", C); t.setAttribute("y", C + 4); t.setAttribute("text-anchor", "middle"); t.setAttribute("class", "anillo-total");
  t.textContent = String(total);
  const t2 = document.createElementNS(ns, "text");
  t2.setAttribute("x", C); t2.setAttribute("y", C + 24); t2.setAttribute("text-anchor", "middle"); t2.setAttribute("class", "anillo-sub");
  t2.textContent = "carros";
  svg.append(t, t2);
  return svg;
}

function barras(grupos, sobre, fuera, toca) {
  const max = Math.max(...grupos.map(g => g.n));
  return h("div", { class: "barras", role: "list" }, grupos.map(g => {
    const b = h("span", { class: "barra-relleno" }); b.style.width = Math.max(2, 100 * g.n / max) + "%"; b.style.background = g.color;
    const fila = h("button", { type: "button", class: "barra-fila", role: "listitem", onclick: ev => toca(g, ev) },
      h("span", { class: "barra-nombre" }, g.valor), h("span", { class: "barra-pista" }, b), h("b", { class: "tabular" }, String(g.n)));
    fila.addEventListener("mousemove", ev => sobre(g, ev)); fila.addEventListener("mouseleave", fuera);
    return fila;
  }));
}

/* ---------- recorrido de trenes ---------- */
let recorridoEstado = "activos", recorridoOrden = "id";

async function pintarRecorrido(turno) {
  const d = await api(`recorrido?estado=${recorridoEstado}&orden=${recorridoOrden}`);
  if (turno !== pintado) return;
  const selE = h("select", { "aria-label": "Trenes", onchange: e => { recorridoEstado = e.target.value; pintar(); } },
    h("option", { value: "activos" }, "Activos (en formación o por llegar)"), h("option", { value: "todos" }, "Todos menos anulados"));
  selE.value = recorridoEstado;
  const selO = h("select", { "aria-label": "Ordenar", onchange: e => { recorridoOrden = e.target.value; pintar(); } },
    h("option", { value: "id" }, "Más recientes"), h("option", { value: "identificacion" }, "Identificación"), h("option", { value: "eta" }, "ETA"));
  selO.value = recorridoOrden;
  $("#filtros").replaceChildren(h("label", {}, h("span", {}, "Trenes"), selE), h("label", {}, h("span", {}, "Ordenar por"), selO),
    h("button", { type: "button", onclick: () => pintar() }, "↻ Actualizar"));
  if (!d.trenes.length) return $("#contenido").replaceChildren(h("div", { class: "tarjeta vacio-t" }, h("b", {}, "No hay trenes que mostrar."),
    h("p", {}, "Arma o anuncia un tren en «Trenes y consists»; luego usa su botón «Recorrido».")));
  $("#contenido").replaceChildren(h("p", { class: "nota" }, `Hora actual: ${d.ahora}. Tolerancia de atraso: ${d.tolerancia_min} min. Las horas reales las registra el personal; no hay conexión con un sistema de despacho.`),
    ...d.trenes.map(t => tarjetaRecorrido(t, d.tolerancia_min)));
}

function textoAtraso(min) { return min == null ? "" : min === 0 ? "a tiempo" : min > 0 ? `+${min} min` : `${min} min`; }
function claseAtraso(min, tol) { return min == null ? "" : min > tol ? "tarde" : "a-tiempo"; }

function tarjetaRecorrido(t, tol) {
  const s = t.situacion, p = t.paradas;
  const puedePaso = tieneAccion("trenes.paso"), puedeProg = tieneAccion("trenes.itinerario") && ["en formación", "anticipado"].includes(t.estado);
  const estadoTxt = !p.length ? "Sin recorrido programado"
    : s.terminado ? `Llegó a ${s.actual}`
      : s.actual ? `${s.evento === "llegada" ? "Llegó a" : "Salió de"} ${s.actual}` : `Por salir de ${p[0].codigo}`;
  const insignia = h("span", { class: "insignia " + (!p.length ? "neutro" : s.atraso_min > tol || s.sin_registro_min > tol ? "peligro" : "ok") },
    estadoTxt + (s.atraso_min != null ? ` · ${textoAtraso(s.atraso_min)}` : "") + (s.sin_registro_min > tol ? ` · ${s.sin_registro_min} min sin registro en ${s.siguiente}` : ""));
  const listaCarros = h("div", { class: "recorrido-carros", hidden: true },
    t.lista_carros.length ? h("div", { class: "tabla" }, h("table", {}, h("thead", {}, h("tr", {}, ["Sec.", "Equipo", "AAR", "L/V", "STCC", "Consignatario"].map(x => h("th", {}, x)))),
      h("tbody", {}, t.lista_carros.map(c => h("tr", {}, h("td", {}, String(c.secuencia)), h("td", {}, c.equipo), h("td", {}, c.tipo_aar || ""),
        h("td", {}, c.cargado ? "Cargado" : "Vacío"), h("td", {}, c.stcc || ""), h("td", {}, c.consignatario || "")))))) : h("p", {}, "Sin carros."));
  return h("article", { class: "tarjeta recorrido", "data-tren": t.id },
    h("header", { class: "recorrido-cabeza" },
      h("h2", {}, h("button", { type: "button", class: "enlace-equipo", onclick: () => abrirCajonTren(t.id) }, `${t.identificacion} (#${t.id})`)),
      insignia,
      h("span", { class: "pista" }, `${p.length ? p[0].codigo + " ⇒ " + p[p.length - 1].codigo : t.estacion} · ${t.carros} carros · ${Math.round(t.toneladas).toLocaleString("es-MX")} t · ${t.estado}${t.ferrocarril ? " · " + t.ferrocarril : ""}`),
      h("div", { class: "botones" },
        t.lista_carros.length ? h("button", { type: "button", "aria-expanded": "false", onclick: e => { listaCarros.hidden = !listaCarros.hidden; e.target.setAttribute("aria-expanded", String(!listaCarros.hidden)); } }, "Carros") : null,
        puedePaso && p.length && !s.terminado ? h("button", { type: "button", class: "principal",
          onclick: () => abrir("trenes.paso", { id: t.id }, { estacion: s.evento === "llegada" ? s.actual : s.siguiente || "", evento: s.evento === "llegada" ? "salida" : (s.actual ? "llegada" : "salida") }) }, "Registrar paso") : null,
        puedeProg ? h("button", { type: "button", onclick: () => abrir("trenes.itinerario", { id: t.id }, p.length ? { paradas: p.map(x => x.codigo).join(", ") } : { paradas: t.estacion ? t.estacion + ", " : "" }) },
          p.length ? "Reprogramar" : "Programar recorrido") : null)),
    p.length ? lineaRecorrido(p, s, tol) : h("p", { class: "nota" }, "Este tren no tiene estaciones programadas."),
    listaCarros);
}

function lineaRecorrido(p, s, tol) {
  const ancho = Math.max(620, 190 * p.length), x = i => 95 + i * (ancho - 190) / (p.length - 1), Y = 48;
  const iActual = s.actual ? p.findIndex(q => q.codigo === s.actual && (q.llegada_real || q.salida_real)) : -1;
  const avance = iActual < 0 ? 0 : s.evento === "salida" && iActual < p.length - 1 ? (x(iActual) + x(iActual + 1)) / 2 : x(iActual);
  const color = s.atraso_min > tol ? "tarde" : "a-tiempo";
  const hora = t => t ? t.slice(11, 16) : "—";
  const dia = t => t ? t.slice(8, 10) + "/" + t.slice(5, 7) : "";
  const partes = [
    h("line", { class: "recorrido-via", x1: x(0), y1: Y, x2: x(p.length - 1), y2: Y }),
    iActual >= 0 ? h("line", { class: "recorrido-avance " + color, x1: x(0), y1: Y, x2: avance, y2: Y }) : null,
  ];
  p.forEach((q, i) => {
    const cx = x(i), hecho = q.llegada_real || q.salida_real;
    partes.push(h("circle", { class: "recorrido-parada" + (hecho ? " hecha " + claseAtraso(q.atraso_llegada ?? q.atraso_salida, tol) : ""), cx, cy: Y, r: 8 }));
    partes.push(h("text", { class: "recorrido-codigo", x: cx, y: Y - 18, "text-anchor": "middle" }, q.codigo));
    const lineas = [];
    if (i > 0) lineas.push([`Lleg. prog. ${dia(q.llegada_prog)} ${hora(q.llegada_prog)}`, ""], [`Lleg. real ${hora(q.llegada_real)}`, claseAtraso(q.atraso_llegada, tol), q.atraso_llegada]);
    if (i < p.length - 1) lineas.push([`Sal. prog. ${dia(q.salida_prog)} ${hora(q.salida_prog)}`, ""], [`Sal. real ${hora(q.salida_real)}`, claseAtraso(q.atraso_salida, tol), q.atraso_salida]);
    lineas.forEach(([txt, cls, min], j) => partes.push(h("text", { class: "recorrido-hora " + cls, x: cx, y: Y + 26 + j * 15, "text-anchor": "middle" },
      txt + (min != null ? ` (${textoAtraso(min)})` : ""))));
  });
  if (iActual >= 0 && !s.terminado) partes.push(h("text", { class: "recorrido-actual", x: avance, y: Y - 32, "text-anchor": "middle" }, "▼ AQUÍ"));
  return h("div", { class: "recorrido-linea" }, h("svg", { width: ancho, height: Y + 90, role: "img",
    "aria-label": "Recorrido: " + p.map(q => q.codigo).join(" a ") + (s.actual ? `. Último paso: ${s.actual}` : "") }, ...partes));
}

/* ---------- modelos de carro: ficha técnica y alta con datos sugeridos ---------- */
let cacheModelos = null;
async function datosModelos(todos = false) {
  if (!todos && cacheModelos) return cacheModelos;
  const d = await api("modelos_carro" + (todos ? "?todos=1" : ""));
  if (!todos) cacheModelos = d;
  return d;
}

const SECCIONES_GUIA = [["mercancias", "Qué transporta"], ["variantes", "Variantes"], ["descarga", "Carga y descarga"],
  ["componentes", "Componentes"], ["inspeccion", "Qué revisar al inspeccionar"], ["estencilado", "Estencilado e identificación"]];

function bloqueGuia(guia, abiertoInspeccion = true) {
  return [h("p", {}, guia.que_es),
    ...SECCIONES_GUIA.filter(([k]) => guia[k]?.length).map(([k, t]) => h("details", { class: "guia-tipo", open: k === "inspeccion" && abiertoInspeccion ? "" : null },
      h("summary", {}, t), h("ul", {}, guia[k].map(x => h("li", {}, x)))))];
}
function tablaMedidas(m) {
  return h("div", { class: "cajon-datos" }, m.medidas.map(([k, v]) => h("div", {}, h("span", {}, k), h("b", { class: "tabular" }, String(v)))));
}

async function verModelo(id) {
  let d;
  try { d = await datosModelos(true); } catch (e) { return avisar(e.message, true); }
  const m = d.modelos.find(x => x.id === id);
  if (!m) return avisar("Ese modelo ya no existe.", true);
  const form = $("#formulario");
  form.onsubmit = ev => ev.preventDefault();
  form.replaceChildren(h("h2", {}, `${m.nombre} (${m.codigo})`),
    h("p", { class: "resultado" }, m.nota || d.referencia), tablaMedidas(m),
    m.fuente ? h("p", { class: "nota" }, "Fuente: " + m.fuente) : null,
    d.guias[m.tipo] ? h("section", { class: "cajon-bloque" }, h("h3", {}, `Guía del tipo: ${m.tipo_nombre}`), ...bloqueGuia(d.guias[m.tipo])) : null,
    h("div", { class: "fila fin" },
      tieneAccion("patio.alta_carro") && m.activo ? h("button", { type: "button", class: "principal", onclick: () => abrir("patio.alta_carro", {}, { modelo_id: m.id }) }, "Dar de alta un carro de este modelo") : null,
      h("button", { type: "button", onclick: () => print() }, "Imprimir"),
      h("button", { type: "button", onclick: () => $("#dialogo").close() }, "Cerrar")));
  if (!$("#dialogo").open) $("#dialogo").showModal();
}

/* Al elegir el modelo en el alta se llenan tipo, AAR, longitud, tara y capacidad. Lo que la persona ya escribió no se toca. */
async function prepararAltaCarro(form) {
  const sel = form.elements.modelo_id;
  if (!sel) return;
  let d;
  try { d = await datosModelos(); } catch { return; }
  const caja = h("div", { class: "alta-modelo", role: "status" });
  sel.closest("label").after(caja);
  const campos = { tipo: "tipo", tipo_aar: "tipo_aar", longitud_m: "longitud_m", tara_kg: "tara_kg", capacidad_kg: "capacidad_kg" };
  const puestos = new Map();                  // lo que llenó el modelo (para poder cambiarlo si se cambia de modelo)
  const aplicar = () => {
    const m = d.modelos.find(x => String(x.id) === sel.value);
    for (const [campo, clave] of Object.entries(campos)) {
      const el = form.elements[campo];
      if (!el) continue;
      const nuevo = m && m[clave] != null && m[clave] !== "" ? String(m[clave]) : "";
      if (el.value === "" || puestos.get(campo) === el.value) {
        el.value = nuevo;
        if (nuevo) puestos.set(campo, nuevo); else puestos.delete(campo);
        el.classList.toggle("de-modelo", !!nuevo);
      }
    }
    caja.replaceChildren(...(m ? [h("b", {}, m.nombre), " · ", m.medidas.filter(([, v]) => v !== "—").slice(0, 5).map(([k, v]) => `${k}: ${v}`).join(" · "),
      h("small", { class: "pista" }, " Lo resaltado viene del modelo (dato de referencia). Corrígelo con la placa del carro si no coincide."),
      !m.longitud_m ? h("small", { class: "mal" }, " Este modelo no trae longitud: captúrala.") : null].filter(Boolean) : []));
  };
  sel.addEventListener("change", aplicar);
  Object.keys(campos).forEach(c => form.elements[c]?.addEventListener("input", e => { e.target.classList.remove("de-modelo"); puestos.delete(c); }));
  if (sel.value) aplicar();
}

/* Sección de la ficha del carro con su modelo y la guía del tipo. */
function seccionDocumentacion(c) {
  const doc = c.documentacion;
  if (!doc) return null;
  return h("section", { class: "cajon-bloque" },
    h("h3", {}, `Documentación del tipo: ${doc.tipo_nombre}`),
    doc.modelo ? [h("p", {}, h("b", {}, "Modelo: "), `${doc.modelo.nombre} (${doc.modelo.codigo})`), tablaMedidas(doc.modelo),
      h("small", { class: "pista" }, doc.modelo.nota)]
      : h("p", { class: "nota" }, "Este carro no tiene modelo asignado; la guía es la general del tipo."),
    doc.guia ? bloqueGuia(doc.guia, false) : null);
}
