"use strict";
/* Ayuda para cualquier persona: menú con dibujos, pantalla de inicio, consejos, recorrido, modo día/noche y asistente.
   Se carga antes que app.js y usa sus funciones ($, h, api, pintar, abrir, avisar) al ejecutarse. */
let ayuda = null, sinConsejosUnaVez = false, chatIniciado = false;

const guardado = {
  leer: k => { try { return localStorage.getItem("ferro." + k); } catch { return null; } },
  poner: (k, v) => { try { localStorage.setItem("ferro." + k, v); } catch { /* sin almacenamiento */ } },
};

/* ---------- dibujos del menú (líneas sobre una cuadrícula de 24) ---------- */
const DIBUJOS = {
  pizarra: "M3 4h18v12H3zM8 20h8M12 16v4M7 8h4M7 12h6M15 8h2v4h-2z",
  simulacion: "M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5M22 9v6",
  documentos: "M6 3h9l4 4v14H6zM15 3v4h4M9 11h7M9 15h7M9 19h4",
  basculas: "M12 3v4M5 7h14M7 7l-3 7h6zM17 7l-3 7h6zM9 21h6M12 7v14",
  inicio: "M3 11 12 3l9 8M5 10v10h5v-6h4v6h5V10",
  patio: "M8 3 6 21M16 3l2 18M7 7h10M6.6 12h10.8M6.2 17h11.6",
  trenes: "M7 3h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM5 10h14M8.5 13.5h.1M15.5 13.5h.1M8 17l-2 4M16 17l2 4",
  recibir: "M12 3v11M7 10l5 5 5-5M4 20h16",
  guias: "M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7",
  pedidos: "M8 4H6v17h12V4h-2M9 3h6v3H9zM9 12l2 2 4-4",
  retenciones: "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4",
  personal: "M9 4a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7zM2.500 20c0-4 3-6 6.500-6s6.500 2 6.500 6M16 5a3 3 0 0 1 0 6M18 14.500c2.200.8 3.500 2.700 3.500 5.500",
  intermodal: "M3 7h18v10H3zM7 7v10M11 7v10M15 7v10M6 20h.1M18 20h.1",
  edi: "M4 8h13l-4-4M20 16H7l4 4",
  automatizacion: "M13 2 4 14h7l-1 8 9-12h-7z",
  cobros: "M12 3v18M16 7H10a2.5 2.5 0 0 0 0 5h4a2.5 2.5 0 0 1 0 5H7",
  tarifas: "M3 12V4h8l10 10-8 8zM8 8h.1",
  reportes: "M4 20h16M7 20v-7M12 20V5M17 20v-11",
  catalogos: "M5 4h3v16H5zM10 4h3v16h-3zM15 5l3-1 3 15-3 1z",
  utilerias: "M14.5 5a4.5 4.5 0 0 0-5.8 5.8L3 16.5 7.5 21l5.7-5.7A4.500 4.500 0 0 0 19 9.500l-3 3-3.500-3.500 3-3z",
  seguridad: "M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4",
  buscar: "M10.500 4a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM15.500 15.500 21 21",
  mover: "M4 12h15M14 7l5 5-5 5M4 5v14",
  chat: "M4 5h16v11H9l-5 4z",
  red: "M5 19l4-9 6 4 4-9M5 19a2 2 0 1 0 0 .1M9 10a2 2 0 1 0 0 .1M15 14a2 2 0 1 0 0 .1M19 5a2 2 0 1 0 0 .1",
};
const dibujo = nombre => h("svg", { viewBox: "0 0 24 24", class: "dibujo", "aria-hidden": "true" },
  h("path", { d: DIBUJOS[nombre] || DIBUJOS.inicio }));

const SUBTITULOS = {
  inicio: "Tablero del turno", red: "Terminales de un vistazo", patio: "Esquema visual y carros", trenes: "Llegadas, armado y salidas", basculas: "Pesajes y tickets", simulacion: "Practicar sin riesgo", pizarra: "Monitores de la oficina", documentos: "Folios, formatos y firmas", personal: "Tripulaciones y descansos", guias: "Documentos de la carga",
  pedidos: "Lo que pide el cliente", retenciones: "Carros detenidos", intermodal: "Contenedores y remolques", reportes: "Informes",
  edi: "Mensajes con otros trenes", automatizacion: "Reglas automáticas", cobros: "Cobros a clientes", tarifas: "Precios",
  catalogos: "Listas base", utilerias: "Arreglar errores", seguridad: "Usuarios y registro",
};
const GRUPOS = [["", ["inicio"]], ["Día a día", ["red", "patio", "trenes", "basculas", "documentos", "personal", "guias", "pedidos", "retenciones", "intermodal", "reportes", "pizarra"]],
  ["Oficina y administración", ["edi", "automatizacion", "cobros", "tarifas", "catalogos", "utilerias", "seguridad"]],
  ["Aprender", ["simulacion"]]];

function cerrarMenuMovil() {
  document.body.classList.remove("menu-abierto");
  if ($("#menu-velo")) $("#menu-velo").hidden = true;
  $("#menu-abrir")?.setAttribute("aria-expanded", "false");
}
function abrirMenuMovil() {
  document.body.classList.add("menu-abierto");
  if ($("#menu-velo")) $("#menu-velo").hidden = false;
  $("#menu-abrir")?.setAttribute("aria-expanded", "true");
}

function pintarMenu() {
  $("#modulos").replaceChildren(...GRUPOS.flatMap(([titulo, ids]) => {
    const botones = ids.map(id => menu.modulos.find(m => m.id === id)).filter(Boolean).map(m =>
      h("button", { "data-id": m.id, onclick: () => { cerrarMenuMovil(); modulo = m; vista = null; filtros = {}; carroSel = null; pintar(); } },
        dibujo(m.id), h("span", {}, m.titulo, h("small", {}, SUBTITULOS[m.id]))));
    return botones.length && titulo ? [h("div", { class: "grupo" }, titulo), ...botones] : botones;
  }));
}

/* ---------- ir a un lugar (desde tarjetas, consejos o el asistente) ---------- */
async function irA(d) {
  const m = menu.modulos.find(x => x.id === d.modulo);
  if (!m) return avisar("Tu puesto no tiene acceso a esa pantalla.", true);
  cerrarMenuMovil();
  modulo = m; vista = d.vista ? { id: d.vista } : null; filtros = { ...(d.filtros || {}) }; carroSel = null;
  sinConsejosUnaVez = !!(d.accion || d.tarjeta?.indicacion || d.buscar);    // no tapar lo que se va a hacer
  await pintar();
  if (d.buscar && $("#buscar")) { $("#buscar").value = d.buscar; $("#buscar").dispatchEvent(new Event("input")); }
  if (d.tarjeta?.indicacion) $("#guia").append(h("div", { class: "indicacion", role: "status" }, "👉 " + d.tarjeta.indicacion));
  if (d.accion) await abrir(d.accion);
}

/* ---------- pantalla de inicio ---------- */
async function pintarInicio(turno) {
  const [d, a, patioInfo] = await Promise.all([
    api("vista/patio.inventario"),
    api("alertas").catch(() => ({ alertas: [] })),
    api("patio").catch(() => ({ estaciones: [] })),
  ]);
  if (turno !== pintado) return;
  $("#resumen").replaceChildren(...d.resumen.map(([n, v]) => h("button", {
    class: "tarjeta dato" + (v && ["Mal orden", "Con retención"].includes(n) ? " atencion" : ""),
    onclick: () => irA(n === "Con retención" ? { modulo: "retenciones", vista: "retenciones.activas" }
      : n === "Mal orden" ? { modulo: "patio", vista: "patio.inventario" }
      : { modulo: "patio", vista: "grafico" }),
  }, h("b", { class: "tabular" }, String(v)), n)));

  const ests = patioInfo?.estaciones || [];
  const tienePatio = menu.modulos.some(m => m.id === "patio");

  $("#contenido").replaceChildren(
    a.alertas.length ? h("section", { class: "alertas", "aria-label": "Requiere atención" }, h("h2", {}, "Requiere atención en este turno"),
      a.alertas.map(x => h("button", { class: "alerta " + x.nivel, onclick: () => irA(x.ir) },
        h("span", { class: "punto", "aria-hidden": "true" }),
        h("span", {}, h("span", { class: "insignia " + (x.nivel === "alta" ? "peligro" : "alerta") }, x.nivel === "alta" ? "Urgente" : "Aviso"), " ", x.texto),
        h("span", { class: "ir", "aria-hidden": "true" }, "›")))) : null,
    tienePatio && ests.length ? h("section", {},
      h("h2", {}, "Abrir patio por terminal"),
      h("div", { class: "terminales-rapidas" }, ests.slice(0, 6).map(e =>
        h("button", { type: "button", class: "terminal-chip", onclick: () => { estacion = e.id; irA({ modulo: "patio", vista: "grafico" }); } },
          `${e.codigo} · ${e.nombre}`)))) : null,
    h("h2", {}, "¿Qué quieres hacer?"),
    h("div", { class: "tareas" }, ayuda.tareas.filter(t => t.tarjeta && t.permitida).map(t =>
      h("button", { class: "tarea", "data-tarea": t.id, onclick: () => irA(t) }, dibujo(t.tarjeta.icono),
        h("span", {}, h("b", {}, t.titulo), h("small", {}, t.tarjeta.texto))))),
    h("div", { class: "fila mas" },
      h("button", { type: "button", onclick: () => abrirPaleta() }, "⌕ Búsqueda rápida (Ctrl+K)"),
      h("button", { type: "button", onclick: () => recorrido() }, "Ver el recorrido de bienvenida"),
      h("button", { type: "button", onclick: () => abrirChat() }, "Preguntar al asistente")));
}

/* ---------- consejos ---------- */
const pantallaActual = () => modulo.id === "inicio" ? "inicio" : !vista || vista.id === "grafico" ? modulo.id : vista.id;
const textosDePantalla = () => ayuda.pantallas[pantallaActual()] || ayuda.pantallas[modulo.id];

function franjaDeAyuda() {
  const p = textosDePantalla();
  $("#guia").replaceChildren(...(p ? [h("div", { class: "franja no-imprimir" }, h("span", {}, p.que),
    h("button", { onclick: () => verConsejos() }, "Ver consejos"))] : []));
  const una = sinConsejosUnaVez; sinConsejosUnaVez = false;
  if (!p || una || modulo.id === "inicio" || guardado.leer("consejos." + menu.usuario) === "no" || document.querySelector("dialog[open]")) return;
  const vistos = (guardado.leer("vistos." + menu.usuario) || "").split(",");
  if (vistos.includes(modulo.id)) return;
  guardado.poner("vistos." + menu.usuario, [...vistos, modulo.id].join(","));
  verConsejos();
}

function ventana(...partes) {
  const d = $("#consejos");
  d.replaceChildren(...partes.flat().filter(Boolean));
  if (!d.open) d.showModal();
  return d;
}

function verConsejos() {
  const p = textosDePantalla(), tareas = ayuda.tareas.filter(t => t.modulo === modulo.id);
  const auto = h("input", { type: "checkbox", id: "auto-consejos", checked: guardado.leer("consejos." + menu.usuario) !== "no",
    onchange: e => guardado.poner("consejos." + menu.usuario, e.target.checked ? "si" : "no") });
  const d = ventana(
    h("h2", {}, "💡 Consejos: " + modulo.titulo),
    h("p", {}, p.que),
    h("ul", {}, p.consejos.map(c => h("li", {}, c))),
    tareas.length ? h("h3", {}, "¿Cómo se hace? (toca una pregunta)") : null,
    tareas.map(t => h("details", {}, h("summary", {}, t.titulo), h("ol", {}, t.pasos.map(x => h("li", {}, x))),
      t.nota ? h("p", { class: "nota" }, t.nota) : null,
      t.permitida ? h("button", { type: "button", onclick: () => { d.close(); irA(t); } }, "Llévame ahí")
        : h("p", { class: "nota" }, "Tu puesto no tiene permiso para hacer esto."))),
    h("label", { class: "opcion" }, auto, " Abrir consejos la primera vez que entro a una sección"),
    h("div", { class: "fila fin" }, h("button", { type: "button", onclick: () => { d.close(); abrirChat(); } }, "Preguntar al asistente"),
      h("button", { type: "button", class: "principal", onclick: () => d.close() }, "Entendido")));
}

const RECORRIDO = [
  ["👋 ¡Bienvenido!", "Este programa sirve para saber dónde está cada carro en las terminales de carga de Tren Maya y para anotar lo que pasa en cada patio. Te lo explico en 4 pasos."],
  ["🧭 Menú y búsqueda (Ctrl+K)", "A la izquierda (o en el botón ☰ en teléfono) están las secciones. Con la barra superior o Ctrl+K puedes saltar al instante a cualquier carro, estación u opción."],
  ["🖱️ Patio visual y paneles", "En el patio gráfico puedes cambiar los colores (Estado, Destino, Peligrosos, Estadía), arrastrar carros entre vías y tocar cualquiera para ver su ficha lateral sin perder contexto."],
  ["💬 Si tienes dudas", "«Consejos» explica la pantalla en la que estás. El botón «¿Dudas?» abre el asistente: pregúntale con tus palabras."],
];
function recorrido(i = 0) {
  const [titulo, texto] = RECORRIDO[i], ultimo = i === RECORRIDO.length - 1;
  const d = ventana(h("p", { class: "nota" }, `Paso ${i + 1} de ${RECORRIDO.length}`), h("h2", {}, titulo), h("p", { class: "grande-texto" }, texto),
    h("div", { class: "fila fin" },
      ultimo ? null : h("button", { type: "button", onclick: () => d.close() }, "Saltar"),
      i ? h("button", { type: "button", onclick: () => recorrido(i - 1) }, "Atrás") : null,
      h("button", { type: "button", class: "principal", onclick: () => ultimo ? d.close() : recorrido(i + 1) }, ultimo ? "Empezar" : "Siguiente")));
}
function primeraVez() {
  if (guardado.leer("recorrido." + menu.usuario)) return;
  guardado.poner("recorrido." + menu.usuario, "visto");
  recorrido();
}

/* ---------- ayudas dentro de los formularios ---------- */
const pistaDe = (accion, campo) => ayuda?.campos[`${accion}.${campo}`] || ayuda?.campos[campo];
function pasosDe(accion) {
  const t = ayuda?.tareas.find(x => x.accion === accion);
  return t ? h("details", { class: "como" }, h("summary", {}, "💡 ¿Cómo se hace?"), h("ol", {}, t.pasos.map(x => h("li", {}, x)))) : null;
}

/* ---------- asistente ---------- */
const PRIMERAS = ["¿Cómo muevo un carro?", "¿Cómo hago una guía?", "¿Dónde está DEMO 1003?", "¿Qué es mal orden?"];
const bajar = () => { const m = $("#chat-mensajes"); m.scrollTop = m.scrollHeight; };
const fichas = lista => h("div", { class: "fichas" }, lista.map(s => h("button", { type: "button", onclick: () => preguntar(s) }, s)));

function burbuja(quien, ...hijos) {
  const b = h("div", { class: "burbuja " + quien }, ...hijos);
  $("#chat-mensajes").append(b); bajar();
  return b;
}
function reiniciarChat() {
  chatIniciado = false; $("#chat-mensajes").replaceChildren(); cerrarChat();
  if (menu?.ia) api("ia/reiniciar", {}).catch(() => {});
}
function abrirChat() {
  $("#chat").hidden = false; $("#ayuda-btn").hidden = true;
  if (!chatIniciado) {
    chatIniciado = true;
    burbuja("bot", menu?.ia
      ? [h("p", {}, "Hola. Soy el asistente con IA: pregúntame con tus palabras sobre carros, trenes, retenciones, terminales o cómo hacer algo. "
          + "Si quieres registrar algo, te dejo el formulario listo para que lo revises."),
         h("p", { class: "nota" }, "Tus preguntas y los datos de operación que consulto se envían a un servicio de IA por internet. "
          + "No veo datos del personal. Puedo equivocarme: revisa antes de aceptar.")]
      : h("p", {}, "Hola. Pregúntame cómo hacer algo, qué significa una palabra o dónde está un carro."), fichas(PRIMERAS));
  }
  $("#chat-texto").focus();
}
function cerrarChat() { $("#chat").hidden = true; $("#ayuda-btn").hidden = false; }

async function preguntarIA(texto) {
  const espera = burbuja("bot", h("p", { class: "nota" }, "Pensando…"));
  const campo = $("#chat-texto"); campo.disabled = true;
  try {
    const r = await api("ia", { pregunta: texto, pantalla: pantallaActual() });
    espera.remove();
    const b = burbuja("bot ia", h("small", { class: "sello" }, "IA"), r.texto.split(/\n{2,}/).map(t => h("p", {}, t)),
      r.propuestas.length ? h("div", { class: "fichas" }, r.propuestas.map(x => h("button", { type: "button", class: "principal",
        title: x.explicacion, onclick: () => { cerrarChat(); abrir(x.accion, x.fijos, x.previos); } }, "Revisar: " + x.titulo))) : null,
      r.propuestas.length ? h("p", { class: "nota" }, "Se abre el formulario lleno; nada se registra hasta que presiones «Aceptar».") : null);
    b.scrollIntoView({ block: "nearest" });
    return !r.error;
  } catch (e) {
    espera.remove(); burbuja("bot", h("p", {}, e.message));
    return false;
  } finally { campo.disabled = false; campo.focus(); }
}

async function preguntar(texto) {
  texto = texto.trim();
  if (!texto) return;
  burbuja("yo", texto);
  if (menu?.ia && await preguntarIA(texto)) return;     // si la IA no responde, contesta el asistente local
  try {
    const r = await api("asistente", { pregunta: texto, pantalla: pantallaActual() });
    const b = burbuja("bot",
      r.texto.split("\n\n").map(t => h("p", {}, t)),
      r.pasos.length ? h("ol", {}, r.pasos.map(p => h("li", {}, p))) : null,
      r.nota ? h("p", { class: "nota" }, r.nota) : null,
      r.botones.length ? h("div", { class: "fichas" }, r.botones.map(x =>
        h("button", { type: "button", class: "principal", onclick: () => { cerrarChat(); irA(x); } }, x.texto))) : null,
      r.sugerencias.length ? fichas(r.sugerencias) : null);
    b.scrollIntoView({ block: "nearest" });
  } catch (e) { burbuja("bot", h("p", {}, e.message)); }
}

/* ---------- letra y color (Modo Día / Modo Noche) ---------- */
function preferencias() {
  const grande = guardado.leer("letra") === "grande";
  const oscuro = guardado.leer("tema") === "oscuro";
  document.documentElement.classList.toggle("grande", grande);
  document.body.classList.toggle("oscuro", oscuro);
  const btnLetra = $("#letra");
  if (btnLetra) {
    btnLetra.setAttribute("aria-pressed", grande ? "true" : "false");
    btnLetra.classList.toggle("activo-toggle", grande);
  }
  const btnTema = $("#tema");
  if (btnTema) {
    btnTema.setAttribute("aria-pressed", oscuro ? "true" : "false");
    btnTema.classList.toggle("activo-toggle", oscuro);
    btnTema.replaceChildren(oscuro ? "☀️ " : "🌙 ", h("span", {}, oscuro ? "Día" : "Noche"));
  }
}

function conectarAyuda() {
  preferencias();
  document.querySelectorAll("img.logo").forEach(i => {        // sin web/logo.png se muestra solo el nombre
    const quitar = () => i.remove();
    i.addEventListener("error", quitar);
    if (i.complete && !i.naturalWidth) quitar();
  });
  $("#consejos-btn").onclick = () => verConsejos();
  $("#letra").onclick = () => { guardado.poner("letra", guardado.leer("letra") === "grande" ? "normal" : "grande"); preferencias(); };
  $("#tema").onclick = () => { guardado.poner("tema", guardado.leer("tema") === "oscuro" ? "claro" : "oscuro"); preferencias(); };
  $("#paleta-btn")?.addEventListener("click", () => { if (typeof abrirPaleta === "function") abrirPaleta(); });
  $("#menu-abrir")?.addEventListener("click", abrirMenuMovil);
  $("#menu-cerrar")?.addEventListener("click", cerrarMenuMovil);
  $("#menu-velo")?.addEventListener("click", cerrarMenuMovil);
  $("#cajon-velo")?.addEventListener("click", () => { if (typeof cerrarCajon === "function") cerrarCajon(); });

  $("#ayuda-btn").append(dibujo("chat"), "¿Dudas?");
  $("#ayuda-btn").onclick = () => abrirChat();
  $("#chat-cerrar").onclick = cerrarChat;
  $("#chat").onkeydown = e => { if (e.key === "Escape") cerrarChat(); };
  $("#chat-forma").onsubmit = e => { e.preventDefault(); const c = $("#chat-texto"), t = c.value; c.value = ""; preguntar(t); };
  $("#ver-clave").onchange = e => { $("#acceso [name=clave]").type = e.target.checked ? "text" : "password"; };

  document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && !$("#app").hidden) {
      e.preventDefault();
      if (typeof abrirPaleta === "function") abrirPaleta();
    } else if (e.key === "Escape" && !document.querySelector("dialog[open]")) {
      if ($("#cajon") && !$("#cajon").hidden && typeof cerrarCajon === "function") cerrarCajon();
      else if (document.body.classList.contains("menu-abierto")) cerrarMenuMovil();
    }
  });
}
