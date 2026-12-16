"use strict";
const $ = s => document.querySelector(s);
let menu = null, modulo = null, vista = null, filtros = {}, estacion = "", carroSel = null, pintado = 0;
let colorPatio = "estado", filtroPatio = "todos", escalaPatio = 4.5, ediBlobUrl = null;

function h(tag, props = {}, ...hijos) {      // crea elementos sin interpretar HTML (evita XSS)
  const svg = ["svg", "g", "rect", "text", "line", "title", "circle", "path"].includes(tag);
  const e = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) e[k] = v;
    else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v === true ? "" : v);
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
    if (r.status === 401 && ruta !== "entrar") {
      document.querySelectorAll("dialog[open]").forEach(x => x.close());
      if (typeof cerrarCajon === "function") cerrarCajon();
      $("#app").hidden = true; $("#acceso").hidden = false;
    }
    const err = new Error(d.error || "Error");
    err.datos = d;
    throw err;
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
    const grupo = c.tipo === "punto" || c.tipo === "foto";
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
      if (r.ir) await verEdi(r.ir); else if (r.documento) await verDocumento(r.documento); else await pintar();
      if (typeof refrescarCajon === "function") await refrescarCajon();
    } catch (e) { error.textContent = e.message; boton.disabled = false; }
  };
  $("#dialogo").showModal();
  if (clave === "patio.alta_carro") prepararAltaCarro(form);
}

/* Fotos desde la cámara del teléfono: se reducen a 1280 px en JPEG antes de enviarlas. */
function controlFotos(c) {
  const MAX = 3, guardadas = [];
  const oculto = h("input", { type: "hidden", name: c.nombre, value: "" });
  const vistas = h("div", { class: "fotos-previas" });
  const archivo = h("input", { type: "file", accept: "image/*", capture: "environment", multiple: true, class: "sin-ver", id: "f_" + c.nombre });
  const boton = h("button", { type: "button", onclick: () => archivo.click() }, "📷 Tomar o elegir foto");
  const estado = h("small", { class: "pista" }, `Hasta ${MAX} fotos.`);
  const pintarFotos = () => {
    oculto.value = guardadas.length ? JSON.stringify(guardadas.map(g => g.datos)) : "";
    vistas.replaceChildren(...guardadas.map((g, i) => h("div", { class: "foto-previa" }, h("img", { src: g.url, alt: `Foto ${i + 1}` }),
      h("button", { type: "button", "aria-label": `Quitar foto ${i + 1}`, onclick: () => { URL.revokeObjectURL(g.url); guardadas.splice(i, 1); pintarFotos(); } }, "✕"))));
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
    archivo.value = ""; pintarFotos();
  };
  return h("div", { class: "fotos" }, oculto, archivo, boton, estado, vistas);
}

/* ---------- tablas inteligentes, píldoras rápidas y orden ---------- */
const COLUMNAS = { "L/V": "Carga", "Pos.": "Posición", "AAR": "Tipo AAR", "Sec.": "Orden en el tren" };

function claseInsignia(col, val) {
  const s = String(val ?? "").trim(), l = s.toLowerCase();
  if (!s) return null;
  if (col === "L/V") return (l === "cargado" || l === "l") ? "info" : "neutro";
  if (col === "Mal orden" || col === "Impide salida") return l === "sí" ? "peligro" : "neutro";
  if (col === "Resultado") return l === "con falla" ? "peligro" : "ok";
  if (col === "Vigente") return l === "sí" ? "ok" : l === "por vencer" ? "alerta" : "peligro";
  if (col === "Peligro" || col === "ONU" || col === "Clase") return l.includes("falta") ? "peligro" : "alerta";
  if (col === "Estado") {
    if (["con errores", "anulado", "cancelado", "vencida"].includes(l)) return l.includes("error") || l === "vencida" ? "peligro" : "neutro";
    if (["programado", "anticipado", "en formación", "simulado", "borrador", "recibida edi", "falta documentación"].includes(l)) return "alerta";
    if (["confirmado", "activa", "emitida", "aceptado", "recibido", "despachado", "disponible", "publicada"].includes(l)) return "ok";
    return "neutro";
  }
  return null;
}

function celdaValor(vistaId, col, f) {
  if (col === "Fotos" && f._fotos?.length) {
    return h("div", { class: "miniaturas" }, f._fotos.map(id =>
      h("button", { type: "button", class: "miniatura-btn", onclick: () => abrirFoto(`/api/foto/${id}`, `${f.Equipo || "Inspección"} · ${f.Fecha || ""}`) },
        h("img", { src: `/api/foto/${id}`, alt: "Foto de la inspección", loading: "lazy" }))));
  }
  const val = f[col] ?? "";
  if (col === "Equipo" && !f._es_unidad && String(val).trim() && typeof abrirCajonCarro === "function") {
    return h("button", { type: "button", class: "enlace-equipo", title: "Abrir ficha lateral del carro",
      onclick: () => abrirCajonCarro(String(val).trim()) }, String(val));
  }
  if (vistaId === "trenes.trenes" && col === "Identificación" && f._id && typeof abrirCajonTren === "function") {
    return h("button", { type: "button", class: "enlace-equipo", title: "Abrir ficha del consist",
      onclick: () => abrirCajonTren(f._id) }, String(val));
  }
  const ins = claseInsignia(col, val);
  if (ins) {
    const txt = col === "L/V" ? (val === "L" ? "Cargado" : val === "V" ? "Vacío" : val) : String(val);
    return h("span", { class: "insignia " + ins }, txt);
  }
  return String(val);
}

function claseFila(vistaId, f) {
  if (f["Mal orden"] === "Sí" || f["Resultado"] === "Con falla" || f["Estado"] === "con errores"
    || (vistaId === "retenciones.activas" && f["Impide salida"] === "Sí")
    || Number(f["Horas sin movimiento"]) >= 72) return "fila-atencion";
  if (f["Estado"] === "programado" || (f["Pendientes"] && String(f["Pendientes"]).trim())
    || (Number(f["Horas sin movimiento"]) >= 48 && Number(f["Horas sin movimiento"]) < 72)) return "fila-aviso";
  return "";
}

function pildorasDeVista(vistaId, filas) {
  if (!filas.length) return [];
  const p = (id, etiqueta, fn, clase = "") => ({ id, etiqueta, fn, clase, n: filas.filter(fn).length });
  const todas = p("todas", "Todas", () => true);
  let lista = [];
  if (vistaId === "patio.inventario") {
    lista = [todas, p("cargados", "Cargados", r => r["L/V"] === "Cargado"), p("vacios", "Vacíos", r => r["L/V"] === "Vacío"),
      p("ret", "Retenidos", r => !!r["Retenciones"], "alerta"), p("mo", "Mal orden", r => r["Mal orden"] === "Sí", "peligro")];
  } else if (vistaId === "trenes.trenes") {
    lista = [todas, p("ant", "Anticipados", r => r["Estado"] === "anticipado", "alerta"),
      p("form", "En formación", r => r["Estado"] === "en formación", "alerta"),
      p("desp", "Despachados", r => r["Estado"] === "despachado"), p("rec", "Recibidos", r => r["Estado"] === "recibido")];
  } else if (vistaId === "guias.guias") {
    lista = [todas, p("act", "Activas / Emitidas", r => ["activa", "emitida"].includes(r["Estado"])),
      p("borr", "Borrador / EDI", r => ["borrador", "recibida edi"].includes(r["Estado"]), "alerta"),
      p("pend", "Con pendientes", r => !!(r["Pendientes"] && String(r["Pendientes"]).trim()), "peligro")];
  } else if (vistaId === "patio.movimientos") {
    lista = [todas, p("prog", "Programados", r => r["Estado"] === "programado", "alerta"),
      p("sim", "Simulados", r => r["Estado"] === "simulado"), p("conf", "Confirmados", r => r["Estado"] === "confirmado")];
  } else if (vistaId === "retenciones.activas") {
    lista = [todas, p("imp", "Impiden salida", r => r["Impide salida"] === "Sí", "peligro")];
    const colas = [...new Set(filas.map(r => r["Cola"]))].slice(0, 4);
    colas.forEach(c => lista.push(p("cola_" + c, c, r => r["Cola"] === c, "alerta")));
  } else if (vistaId === "reportes.permanencia") {
    lista = [todas, p("h72", "Estadía ≥ 72h", r => Number(r["Horas sin movimiento"]) >= 72, "peligro"),
      p("h48", "Estadía ≥ 48h", r => Number(r["Horas sin movimiento"]) >= 48, "alerta")];
  } else if (vistaId === "edi.mensajes") {
    lista = [todas, p("err", "Con errores", r => r["Estado"] === "con errores", "peligro"),
      p("acep", "Aceptados", r => r["Estado"] === "aceptado")];
  } else if (vistaId === "intermodal.tierra" || vistaId === "intermodal.todas") {
    lista = [todas, p("carg", "Cargados", r => r["L/V"] === "Cargado"),
      p("vac", "Vacíos", r => r["L/V"] === "Vacío"),
      p("doc", "Con pendientes", r => !!(r["Pendientes"] && String(r["Pendientes"]).trim()), "alerta")];
  } else if (vistaId === "personal.habilitaciones") {
    lista = [todas, p("ven", "Vencida", r => r["Estado"] === "Vencida", "peligro"),
      p("por", "Por vencer", r => r["Estado"] === "Por vencer", "alerta"),
      p("vig", "Vigente", r => r["Estado"] === "Vigente")];
  }
  return lista.filter(x => x.id === "todas" || x.n > 0);
}

function compararCeldas(a, b) {
  const va = a ?? "", vb = b ?? "";
  if (va === "" && vb === "") return 0;
  if (va === "") return 1;
  if (vb === "") return -1;
  const na = Number(String(va).replace(/,/g, "")), nb = Number(String(vb).replace(/,/g, ""));
  if (!Number.isNaN(na) && !Number.isNaN(nb) && String(va).trim() !== "" && String(vb).trim() !== "") return na - nb;
  return String(va).localeCompare(String(vb), "es", { numeric: true, sensitivity: "base" });
}

function tabla(columnas, filas, botones, vistaId = "") {
  if (!filas.length) return h("div", { class: "tarjeta vacio-t" }, h("b", {}, "Aquí no hay nada que mostrar."),
    h("p", {}, "Quita los filtros, o usa un botón verde (si lo hay) para registrar algo nuevo."));
  return h("div", { class: "tabla" }, h("table", {},
    h("thead", {}, h("tr", {}, columnas.map(c => h("th", {}, COLUMNAS[c] || c)), botones ? h("th", { class: "no-imprimir" }, "Acciones") : null)),
    h("tbody", {}, filas.map(f => h("tr", { class: claseFila(vistaId, f) },
      columnas.map(c => h("td", {}, celdaValor(vistaId, c, f))),
      botones ? h("td", { class: "no-imprimir" }, h("div", { class: "botones" }, botones(f))) : null)))));
}

function tablaInteractiva(vistaId, columnas, filas, botones, buscarEl) {
  if (!filas.length) return [tabla(columnas, filas, botones, vistaId)];
  const pildoras = pildorasDeVista(vistaId, filas);
  let pildoraActiva = "todas", sortCol = null, sortDir = 1;
  const cajaPildoras = h("div", { class: "pildoras no-imprimir" });
  const meta = h("div", { class: "tabla-meta" });
  const tbody = h("tbody");
  const theadRow = h("tr");

  const pintarCabeza = () => {
    theadRow.replaceChildren(
      ...columnas.map(c => {
        const flecha = sortCol === c ? (sortDir === 1 ? " ▲" : " ▼") : "";
        return h("th", { class: "ordenable", title: "Ordenar por " + (COLUMNAS[c] || c), onclick: () => {
          if (sortCol === c) { if (sortDir === 1) sortDir = -1; else sortCol = null; }
          else { sortCol = c; sortDir = 1; }
          pintarCabeza(); pintarFilas();
        } }, COLUMNAS[c] || c, flecha ? h("span", { class: "flecha" }, flecha) : null);
      }),
      ...(botones ? [h("th", { class: "no-imprimir" }, "Acciones")] : []));
  };

  const pintarPildoras = () => {
    if (pildoras.length <= 1) { cajaPildoras.replaceChildren(); return; }
    cajaPildoras.replaceChildren(...pildoras.map(p => h("button", {
      type: "button",
      class: ["pildora", p.clase, pildoraActiva === p.id ? "activa" : ""].filter(Boolean).join(" "),
      onclick: () => { pildoraActiva = p.id; pintarPildoras(); pintarFilas(); },
    }, p.etiqueta, " ", h("span", { class: "cuenta tabular" }, String(p.n)))));
  };

  const pintarFilas = () => {
    const q = (buscarEl?.value || "").trim().toLowerCase();
    const pObj = pildoras.find(x => x.id === pildoraActiva);
    let visibles = pObj ? filas.filter(pObj.fn) : [...filas];
    if (q) {
      visibles = visibles.filter(f => columnas.some(c => String(f[c] ?? "").toLowerCase().includes(q)));
    }
    if (sortCol) {
      visibles = [...visibles].sort((a, b) => sortDir * compararCeldas(a[sortCol], b[sortCol]));
    }
    meta.replaceChildren(
      h("span", { class: "tabular" }, visibles.length === filas.length
        ? `${filas.length} registro${filas.length === 1 ? "" : "s"}`
        : `Mostrando ${visibles.length} de ${filas.length} registros`),
      ...(sortCol ? [h("span", { class: "pista" }, `Ordenado por ${COLUMNAS[sortCol] || sortCol} (${sortDir === 1 ? "asc" : "desc"})`)] : []));
    if (!visibles.length) {
      tbody.replaceChildren(h("tr", {}, h("td", { colspan: String(columnas.length + (botones ? 1 : 0)), class: "vacio-t" },
        "Ningún registro coincide con el filtro actual.")));
      return;
    }
    tbody.replaceChildren(...visibles.map(f => h("tr", { class: claseFila(vistaId, f) },
      columnas.map(c => h("td", {}, celdaValor(vistaId, c, f))),
      botones ? h("td", { class: "no-imprimir" }, h("div", { class: "botones" }, botones(f))) : null)));
  };

  if (buscarEl) buscarEl.oninput = pintarFilas;
  pintarPildoras();
  pintarCabeza();
  pintarFilas();
  return [cajaPildoras, meta, h("div", { class: "tabla" }, h("table", {}, h("thead", {}, theadRow), tbody))];
}

function botonesFila(f) {
  return vista.fila.filter(([, , cond]) => !cond || Object.entries(cond).every(([k, v]) => f[k] === v))
    .map(([a, texto]) => h("button", { onclick: () => a === "ver_edi" ? verEdi(f._id) : a === "ver_doc" ? verDocumento(f._id) : a === "ver_pizarra" ? window.open(`/pizarra.html?id=${f._id}`, "_blank", "noopener") : a === "ver_modelo" ? verModelo(f._id) : abrir(a, { id: f._id }, f._valores || {}) }, texto));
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
  const especiales = modulo.id === "patio" ? [{ id: "grafico", titulo: "Vista gráfica", filtros: [], fila: [], nota: "Vista de planeación. No sustituye señalización, enclavamientos ni autorizaciones de maniobra. Arrastra un carro a otra vía o tócalo para abrir su ficha." },
      { id: "lista", titulo: "Lista de carros", filtros: [], fila: [], nota: "Todos los datos de cada carro en línea. Elige columnas, marca carros y pásalos al portapapeles o expórtalos." },
      { id: "resumen", titulo: "Resumen", filtros: [], fila: [], nota: "Cifras de la red, una estación o una vía, y una gráfica agrupada por el dato que elijas." }]
    : modulo.id === "trenes" ? [{ id: "recorrido", titulo: "Recorrido", filtros: [], fila: [], nota: "Cada tren sobre su recorrido por estaciones: hora programada contra hora real de llegada y salida." },
      ...(modulo.acciones.some(a => a.id === "trenes.armar") ? [{ id: "armar", titulo: "Armar tren", filtros: [], fila: [], nota: "Arma el consist arrastrando los carros en el orden en que irán, del frente a la cola." }] : [])] : [];
  const pestanas = especiales.concat(modulo.vistas);
  vista = pestanas.find(p => vista && p.id === vista.id) || pestanas[0] || null;
  $("#pestanas").replaceChildren(...pestanas.map(p => h("button", { role: "tab", class: vista && p.id === vista.id ? "activa" : "",
    onclick: () => { vista = p; filtros = {}; pintar(); } }, p.titulo)));
  const nombre = vista && vista.id.split(".")[1];
  const propias = modulo.acciones.filter(a => {
    if (["trenes.armar", "patio.mover_ahora"].includes(a.id)) return false;
    if (modulo.id !== "catalogos") return a.id !== "seguridad.mi_clave";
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
    if (vista.id === "lista") return await pintarListaCarros(turno);
    if (vista.id === "resumen") return await pintarResumenPatio(turno);
    if (vista.id === "recorrido") return await pintarRecorrido(turno);
    const qs = consulta();
    const d = await api(`vista/${vista.id}${qs ? "?" + qs : ""}`);
    if (turno !== pintado) return;
    const buscar = h("input", { type: "search", placeholder: "Buscar en la tabla ( / )", id: "buscar", "aria-label": "Buscar en la tabla" });
    $("#filtros").replaceChildren(...vista.filtros.map(c => {
      const el = control(c, filtros[c.nombre]);
      el.onchange = () => { filtros[c.nombre] = el.value; pintar(); };
      return h("label", {}, h("span", {}, c.titulo), el);
    }), h("label", {}, h("span", {}, "Buscar"), buscar),
      h("a", { class: "boton", href: `/api/vista/${vista.id}?${qs ? qs + "&" : ""}formato=csv`, download: "" }, "Exportar a Excel (CSV)"),
      h("button", { onclick: () => print() }, "Imprimir"));
    $("#resumen").replaceChildren(...(d.resumen || []).map(([n, v]) => h("div", { class: "tarjeta" }, h("b", { class: "tabular" }, String(v)), n)));
    const columnas = d.filas.length ? Object.keys(d.filas[0]).filter(k => !k.startsWith("_")) : [];
    const tablaNodos = tablaInteractiva(vista.id, columnas, d.filas, vista.fila.length ? botonesFila : null, buscar);
    $("#contenido").replaceChildren(...(d.mapa ? [dibujarRed(d.mapa)] : []), ...(d.aviso ? [h("p", { class: "resultado" }, d.aviso)] : []), ...tablaNodos);
  } catch (e) { avisar(e.message, true); }
}

/* ---------- mapa de la red ---------- */
const TARJETA_RED = { PRG: [-264, -84], CUN: [-260, -104], POX: [-290, 4], CTM: [18, -52], PAL: [22, -48] };
function dibujarRed(m) {
  const linea = t => h("g", { class: "tramo" + (t.carga ? " carga" : "") },
    h("line", { x1: t.puntos[0][0], y1: t.puntos[0][1], x2: t.puntos[1][0], y2: t.puntos[1][1] }),
    h("title", {}, t.nombre + (t.carga ? " · con servicio de carga" : " · sin servicio de carga")));
  const ciudad = c => h("g", { class: "ciudad" }, h("circle", { cx: c.x, cy: c.y, r: 3 }), h("text", { x: c.x + 6, y: c.y + 4 }, c.nombre));
  const terminal = t => {
    const [dx, dy] = TARJETA_RED[t.codigo] || [18, -50], x = t.x + dx, y = t.y + dy, W = 248;
    const estado = [t.retenidos ? `${t.retenidos} ret.` : "", t.mal_orden ? `${t.mal_orden} MO` : "",
      t.peligrosos ? `${t.peligrosos} pelig.` : ""].filter(Boolean).join(" · ");
    const abrirPatio = () => { estacion = t.id; carroSel = null; irA({ modulo: "patio", vista: "grafico" }); };
    return h("g", { class: "terminal" + (t.retenidos || t.mal_orden ? " atencion" : ""), tabindex: "0", role: "button",
      "aria-label": `${t.nombre}: ${t.carros} carros. Abrir su patio`, onclick: abrirPatio, onkeydown: e => { if (e.key === "Enter") abrirPatio(); } },
      h("circle", { class: "punto", cx: t.x, cy: t.y, r: 11 }),
      h("rect", { class: "ficha", x, y, width: W, height: 104, rx: 10 }),
      h("text", { class: "nombre", x: x + 12, y: y + 25 }, `${t.codigo} · ${t.lugar}`),
      h("text", { x: x + 12, y: y + 47 }, `${t.carros} carros · ${t.cargados} cargados`),
      h("text", { class: "estado", x: x + 12, y: y + 68 }, estado ? "⚠ " + estado : "Sin problemas"),
      h("rect", { class: "pista", x: x + 12, y: y + 82, width: W - 104, height: 10, rx: 5 }),
      t.ocupacion ? h("rect", { class: "lleno", x: x + 12, y: y + 82, width: Math.max(6, (W - 104) * Math.min(t.ocupacion, 100) / 100), height: 10, rx: 5 }) : null,
      h("text", { class: "chico tabular", x: x + W - 82, y: y + 92 }, `${t.ocupacion} % vías`),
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

/* ---------- patio gráfico interactivo (Visual Yard) ---------- */
const DEST_COLORES = ["#1a7a67", "#1d5f99", "#6c4ab6", "#b97809", "#0e7490"];

async function pintarPatio(turno) {
  const d = await api("patio" + (estacion ? "?estacion=" + estacion : ""));
  if (turno !== pintado) return;
  estacion = d.estacion;
  const sel = h("select", { id: "estacion", "aria-label": "Estación", onchange: e => { estacion = e.target.value; carroSel = null; pintar(); } },
    d.estaciones.map(e => h("option", { value: e.id }, `${e.codigo} · ${e.nombre}`)));
  sel.value = String(estacion);
  const buscar = h("input", { type: "search", id: "buscar", placeholder: "Buscar carro ( / )", "aria-label": "Buscar carro" });
  $("#filtros").replaceChildren(h("label", {}, h("span", {}, "Estación"), sel), h("label", {}, h("span", {}, "Buscar"), buscar));

  if (!d.vias.length) {          // terminal sin vías: decir qué falta y llevar a resolverlo
    const est = d.estaciones.find(e => String(e.id) === String(estacion));
    $("#resumen").replaceChildren();
    $("#contenido").replaceChildren(h("div", { class: "tarjeta patio-vacio" },
      h("h3", {}, `${est ? est.codigo + " · " + est.nombre : "Esta estación"} todavía no tiene vías`),
      h("p", {}, "El patio se dibuja con las vías de la estación. Da de alta sus vías reales o, para empezar, agrega vías de ejemplo y ajústalas después."),
      h("div", { class: "fila" }, ...[
        tieneAccion("catalogos.via__tren_maya") ? h("button", { type: "button", class: "principal", onclick: () => abrir("catalogos.via__tren_maya") }, "Agregar vías de ejemplo") : null,
        menu.modulos.some(m => m.vistas.some(v => v.id === "catalogos.via")) ? h("button", { type: "button", onclick: () => irA({ modulo: "catalogos", vista: "catalogos.via" }) }, "Dar de alta vías") : null,
      ].filter(Boolean))));
    return;
  }
  const carros = d.vias.flatMap(v => v.carros);
  const destinos = [...new Set(carros.map(c => c.destino).filter(Boolean))].sort();
  const destMapa = new Map(destinos.map((dest, i) => [dest, i % 5]));

  $("#resumen").replaceChildren(...[
    ["Carros", carros.length, false],
    ["Cargados", carros.filter(c => c.cargado).length, false],
    ["Vacíos", carros.filter(c => !c.cargado).length, false],
    ["Mal orden", carros.filter(c => c.mal_orden).length, true],
    ["Con retención", carros.filter(c => c.retenido.length).length, true],
    ["Estadía ≥3d", carros.filter(c => (c.estadia_dias ?? 0) >= 3).length, true],
  ].map(([n, v, alerta]) => h("div", { class: "tarjeta" + (alerta && v ? " dato atencion" : "") }, h("b", { class: "tabular" }, String(v)), n)));

  const filtrosRapidos = [
    { id: "todos", label: "Todos", fn: () => true, clase: "" },
    { id: "cargados", label: "Cargados", fn: c => !!c.cargado, clase: "" },
    { id: "vacios", label: "Vacíos", fn: c => !c.cargado, clase: "" },
    { id: "retenidos", label: "Retenidos", fn: c => c.retenido.length > 0, clase: "alerta" },
    { id: "mal_orden", label: "Mal orden", fn: c => !!c.mal_orden, clase: "peligro" },
    { id: "peligrosos", label: "Peligrosos", fn: c => !!c.peligro, clase: "peligro" },
    { id: "estadia", label: "Estadía ≥3d", fn: c => (c.estadia_dias ?? 0) >= 3, clase: "alerta" },
  ];

  const claseColor = c => {
    if (colorPatio === "destino") return c.destino ? "dest-" + destMapa.get(c.destino) : "dest-ninguno";
    if (CAMPO_COLOR[colorPatio]) return "por-grupo";
    if (colorPatio === "peligro") return c.peligro ? "peligroso-v" : c.cargado ? "cargado" : "vacio";
    if (colorPatio === "estadia") {
      const dias = c.estadia_dias ?? 0;
      return dias >= 4 ? "estadia-alta" : dias >= 2 ? "estadia-media" : "estadia-baja";
    }
    return estadoCarro(c);
  };

  const aplicarBusquedaPatio = () => {
    const q = buscar.value.toLowerCase().replace(/\s+/g, "");
    document.querySelectorAll(".carro").forEach(g => {
      const pasaPildora = g.dataset.pasa === "1";
      const pasaTexto = !q || g.dataset.marca.includes(q);
      g.classList.toggle("apagado", !(pasaPildora && pasaTexto));
    });
  };

  const CAMPO_COLOR = { mercancia: 1, tipo: 1, consignatario: 1 };
  let gruposColor = [];
  const colorDeGrupo = c => (gruposColor.find(g => g.valores.includes(valorGrupo(c, colorPatio))) || {}).color || OTROS_COLOR;

  const dibujarPatio = () => {
    gruposColor = CAMPO_COLOR[colorPatio] ? agrupar(carros, colorPatio) : [];
    const barraControles = h("div", { class: "tarjeta patio-barra no-imprimir" },
      h("div", { class: "patio-grupo" },
        h("span", {}, "Colorear por:"),
        [["estado", "Estado"], ["destino", "Destino"], ["mercancia", "Mercancía"], ["tipo", "Tipo"], ["consignatario", "Consignatario"], ["peligro", "Peligrosos"], ["estadia", "Estadía"]].map(([id, t]) =>
          h("button", { type: "button", class: "pildora" + (colorPatio === id ? " activa" : ""),
            onclick: () => { colorPatio = id; dibujarPatio(); } }, t))),
      h("div", { class: "patio-grupo" },
        h("span", {}, "Escala:"),
        [[3, "Compacta"], [4.5, "Normal"], [6.5, "Amplia"]].map(([e, t]) =>
          h("button", { type: "button", class: "pildora" + (escalaPatio === e ? " activa" : ""),
            onclick: () => { escalaPatio = e; dibujarPatio(); } }, t))));

    const barraPildoras = h("div", { class: "pildoras no-imprimir" },
      filtrosRapidos.map(fp => {
        const n = carros.filter(fp.fn).length;
        return h("button", {
          type: "button",
          class: ["pildora", fp.clase, filtroPatio === fp.id ? "activa" : ""].filter(Boolean).join(" "),
          onclick: () => { filtroPatio = fp.id; dibujarPatio(); },
        }, fp.label, " ", h("span", { class: "cuenta tabular" }, String(n)));
      }),
      h("button", { type: "button", class: "pildora", title: "Pasa al portapapeles los carros del filtro actual",
        onclick: () => alPortapapeles(carros.filter(fpActivo.fn).map(c => c.id)) }, "📋 Estos al portapapeles"));

    const fpActivo = filtrosRapidos.find(f => f.id === filtroPatio) || filtrosRapidos[0];
    const E = escalaPatio;

    const vias = d.vias.map(v => {
      const pct = v.longitud_m ? Math.min(100, Math.round(100 * v.ocupado_m / v.longitud_m)) : 0;
      const largoPx = Math.max(240, Math.round(v.longitud_m * E));
      const durmientes = [];
      for (let dx = 8; dx < largoPx; dx += 22) {
        durmientes.push(h("line", { class: "via-durmiente", x1: dx, y1: 35, x2: dx, y2: 43 }));
      }
      let x = 0;
      const figuras = v.carros.map(c => {
        const w = Math.max(26, c.longitud_m * E), nombre = `${c.inicial} ${c.numero}`;
        const pasaFiltro = fpActivo.fn(c);
        const marcas = [c.peligro ? "☣" : "", c.mov_pendiente ? "⏳" : "", (c.inspeccion_pendiente || c.restriccion) ? "!" : ""].filter(Boolean).join("");
        const g = h("g", {
          class: ["carro", claseColor(c), carroSel === c.id ? "sel" : "", !pasaFiltro ? "apagado" : ""].filter(Boolean).join(" "),
          tabindex: "0", role: "button", "aria-label": `${nombre} en vía ${v.codigo}`,
          "data-id": c.id, "data-marca": (c.inicial + c.numero).toLowerCase(), "data-pasa": pasaFiltro ? "1" : "0",
          onclick: () => abrirCajonCarro(c.id),
          onkeydown: ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); abrirCajonCarro(c.id); } },
        },
        (() => {                                   // el color de la paleta va por CSSOM: la política de seguridad no admite style="…"
          const r = h("rect", { class: "cuerpo", x: x + 2, y: 4, width: w - 4, height: 30, rx: 5 });
          if (CAMPO_COLOR[colorPatio]) r.style.fill = colorDeGrupo(c);
          return r;
        })(),
        (c.estadia_dias ?? 0) >= 4 ? h("rect", { class: "borde-estadia", x: x + 2, y: 4, width: w - 4, height: 30, rx: 5 }) : null,
        w >= 54 ? h("text", { class: "marca-mini", x: x + w / 2, y: 14, "text-anchor": "middle" }, c.inicial) : null,
        h("text", { class: "num", x: x + w / 2, y: w >= 54 ? 27 : 23, "text-anchor": "middle" }, c.numero + (marcas ? " " + marcas : "")),
        h("title", {}, [nombre, `${c.tipo} (${c.longitud_m} m · ${c.peso_bruto_t} t)`,
          c.cargado ? `Cargado${c.mercancia ? ": " + c.mercancia : ""}` : "Vacío",
          c.destino ? "Destino: " + c.destino : "",
          c.estadia_dias !== null ? `Estadía: ${c.estadia_dias} días` : "",
          c.retenido.length ? "Retenido: " + c.retenido.join(", ") : "",
          c.mal_orden ? "En mal orden" : "",
          c.mov_pendiente ? `Movimiento ${c.mov_pendiente}` : "",
          "Toca para abrir ficha lateral · Arrastra para mover de vía"].filter(Boolean).join("\n")));

        if (puedeHacer("patio.simular") || puedeHacer("patio.programar")) {
          arrastrable(g, {
            etiqueta: () => [iconoCarro(estadoCarro(c)), " " + nombre],
            destino: ".via[data-via]",
            alMover: (sobre, fantasma) => {
              document.querySelectorAll(".via.destino-ok, .via.destino-lleno").forEach(el => el.classList.remove("destino-ok", "destino-lleno"));
              if (!fantasma) return;
              const prevInfo = fantasma.querySelector("small");
              if (prevInfo) prevInfo.remove();
              if (!sobre) return;
              const dv = d.vias.find(item => String(item.id) === sobre.dataset.via);
              if (!dv || dv.id === v.id) return;
              const cabe = c.longitud_m <= dv.disponible_m;
              sobre.classList.add(cabe ? "destino-ok" : "destino-lleno");
              fantasma.append(h("small", { class: cabe ? "cupo-ok" : "cupo-mal" },
                cabe ? `→ ${dv.codigo} (✓ quedan ${(dv.disponible_m - c.longitud_m).toFixed(0)} m)` : `→ ${dv.codigo} (✕ no cabe)`));
            },
            soltar: t => {
              const dv = d.vias.find(item => String(item.id) === t.dataset.via);
              if (dv && dv.id !== v.id) preguntarMovimiento(c, v, dv);
            },
          });
        }
        x += w;
        return g;
      });

      return h("div", { class: "tarjeta via", "data-via": v.id },
        h("div", { class: "cab" },
          h("div", { class: "via-titulo" },
            h("strong", {}, `${v.codigo} · ${v.nombre}`),
            h("span", { class: "insignia neutro" }, v.tipo)),
          h("div", { class: "via-metricas" },
            h("span", {}, `${v.carros.length} carros · ${v.peso_bruto_t} t`),
            h("span", {}, `${v.ocupado_m} / ${v.longitud_m} m (${pct}%)`),
            h("div", { class: "via-barra" + (pct >= 95 ? " lleno" : pct >= 80 ? " alto" : "") }, (() => {
              const barra = h("div"); barra.style.width = pct + "%"; return barra;
            })()))),
        h("div", { class: "riel" }, h("svg", { width: largoPx, height: 46 },
          ...durmientes,
          h("line", { class: "via-rieles", x1: 0, y1: 36, x2: largoPx, y2: 36 }),
          h("line", { class: "via-rieles", x1: 0, y1: 41, x2: largoPx, y2: 41 }),
          ...figuras)));
    });

    const leyendaItems = CAMPO_COLOR[colorPatio] ? gruposColor.map(g => [g.color, `${g.valor} (${g.n})`])
      : colorPatio === "destino"
      ? [...destinos.map(dest => [DEST_COLORES[destMapa.get(dest)], dest]), ["#6b7785", "Sin destino"]]
      : colorPatio === "peligro"
        ? [["#c43b24", "Material peligroso (☣)"], ["#1d5f99", "Cargado normal"], ["#5f6f7e", "Vacío"]]
        : colorPatio === "estadia"
          ? [["#1a7a67", "< 2 días"], ["#c27803", "2 – 4 días"], ["#b83227", "≥ 4 días (estadía prolongada)"]]
          : [["#1d5f99", "Cargado"], ["#5f6f7e", "Vacío"], ["#b97809", "Retenido"], ["#b83227", "Mal orden"]];

    const leyenda = h("div", { class: "tarjeta leyenda" },
      h("b", { class: "pista" }, "Leyenda:"),
      ...leyendaItems.map(([color, nombre]) => {
        const s = h("span", { class: "leyenda-muestra" });
        s.style.background = color;
        return h("span", { class: "leyenda-item" }, s, nombre);
      }),
      h("span", { class: "leyenda-item" }, "Borde punteado = estadía ≥4d · ☣ peligroso · ⏳ mov. pendiente · ! inspección/restricción"));

    $("#contenido").replaceChildren(barraControles, barraPildoras, ...vias, leyenda);
    aplicarBusquedaPatio();
  };

  buscar.oninput = aplicarBusquedaPatio;
  dibujarPatio();
}

/* El detalle de un mensaje EDI (editor de tres paneles) está en edi.js */

/* ---------- arranque ---------- */
async function arrancar() {
  menu = await api("menu"); ayuda = await api("ayuda");
  menu.modulos.unshift({ id: "inicio", titulo: "Inicio", vistas: [], acciones: [] });
  $("#acceso").hidden = true; $("#app").hidden = false;
  reiniciarChat();
  $("#quien").textContent = `${menu.usuario} · ${menu.rol}`; $("#ferro").textContent = menu.ferrocarril;
  pintarMenu(); pintarOpciones(); marcarPortapapeles();
  if (typeof pintarPractica === "function") pintarPractica();
  modulo = menu.modulos[0]; vista = null; filtros = {};
  await pintar();
  primeraVez();
}
$("#acceso").onsubmit = async e => {
  e.preventDefault(); $("#error-acceso").textContent = "";
  try {
    await api("entrar", Object.fromEntries(new FormData(e.target)));
    e.target.reset(); $("#acceso-codigo").hidden = true; await arrancar();
  } catch (x) {
    $("#error-acceso").textContent = x.message;
    if (x.datos?.mfa) {                  // la contraseña fue correcta: falta el código del segundo factor
      $("#acceso-codigo").hidden = false; e.target.elements.codigo.value = ""; e.target.elements.codigo.focus();
    }
  }
};
$("#salir").onclick = async () => { await api("salir", {}); location.reload(); };
$("#clave").onclick = () => verAcceso();
$("#portapapeles-btn").onclick = () => verPortapapeles();
conectarAyuda();
document.addEventListener("keydown", e => {
  if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && !document.querySelector("dialog[open]") && $("#buscar")) {
    e.preventDefault(); $("#buscar").focus();
  }
});
fetch("/api/menu").then(r => { if (r.ok) arrancar(); });
