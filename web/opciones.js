"use strict";
/* Menú por números + Paleta de comandos universal (Ctrl+K / Cmd+K).
   Se llega escribiendo «submenú.opción» (p. ej. 1.6), desde el panel o buscando carro/estación/acción. */
const OV = v => ({ v }), OA = a => ({ a });
const MENU_NUM = [
  ["Operaciones", [
    [1, "Operaciones ferroviarias", [
      ["Gestión de patio", [[1, "Vista gráfica del patio", OV("patio.grafico")], [2, "Lista de maniobras", OV("reportes.maniobras")],
        [3, "Simular movimiento", OA("patio.simular")], [4, "Programar movimiento", OA("patio.programar")], [5, "Movimientos", OV("patio.movimientos")]]],
      ["Seguimiento", [[6, "Inventario en línea", OV("patio.inventario")], [7, "Historial de un carro", OV("patio.historial")],
        [8, "Carros por estación y vía", OV("reportes.vias")], [9, "Carros por tipo", OV("reportes.tipos")],
        [10, "Permanencia y horas sin movimiento", OV("reportes.permanencia")], [11, "Dar de alta un carro", OA("patio.alta_carro")],
        [12, "Lista de carros (columnas, marcar, exportar)", OV("patio.lista")], [13, "Resumen con gráfica", OV("patio.resumen")],
        [14, "Modelos de carro y ficha técnica", OV("patio.modelos")], [15, "Nuevo modelo de carro", OA("patio.modelo_nuevo")]]],
      ["Trenes", [[18, "Armar tren arrastrando carros", OV("trenes.armar")], [19, "Trenes y consists", OV("trenes.trenes")], [20, "Composición", OV("trenes.composicion")],
        [21, "Formar tren de salida (vía completa)", OA("trenes.formar")]]],
      ["Intercambios", [[22, "Resumen de intercambios", OV("reportes.intercambios")], [23, "Tiempo entre recibo y entrega", OV("reportes.puente")]]],
      ["General", [[24, "Mapa y tablero de la red", OV("red.mapa")]]],
      ["Clientes", [[30, "Pedidos de carros", OV("pedidos.pedidos")], [31, "Nuevo pedido", OA("pedidos.nuevo")], [32, "Asignar un carro a un pedido", OA("pedidos.asignar")]]]]],
    [2, "Operaciones intermodales", [
      ["Unidades", [[1, "Inventario en tierra", OV("intermodal.tierra")], [2, "Todas las unidades", OV("intermodal.todas")], [3, "Entrada por puerta", OA("intermodal.entrada")]]],
      ["Seguimiento", [[4, "Falta documentación", OV("intermodal.sin_documentos")], [5, "Historial de unidades", OV("intermodal.eventos")]]]]],
    [3, "Gestión de trenes", [
      ["Trenes", [[1, "Trenes y consists", OV("trenes.trenes")], [2, "Composición", OV("trenes.composicion")], [3, "Formar tren de salida (vía completa)", OA("trenes.formar")],
        [8, "Armar tren arrastrando carros", OV("trenes.armar")], [13, "Recorrido por estaciones", OV("trenes.recorrido")]]],
      ["Locomotoras", [[9, "Locomotoras", OV("trenes.locomotoras")], [10, "Dar de alta una locomotora", OA("trenes.locomotora_alta")],
        [11, "Cambiar estado de una locomotora", OA("trenes.locomotora_estado")], [12, "Límites de longitud y tonelaje", OA("trenes.limites_tren")]]],
      ["Seguridad del tren", [[4, "Hoja de emergencia", OV("trenes.emergencia")], [5, "Materiales peligrosos en línea", OV("reportes.peligrosos")]]],
      ["Historial / informes", [[6, "Informe matutino", OV("reportes.matutino")], [7, "Toneladas-kilómetro", OV("reportes.toneladas_km")]]]]],
    [4, "Mantenimiento de carros", [
      ["Inspección", [[1, "Inspeccionar un carro", OA("patio.inspeccionar")], [2, "Inspecciones", OV("patio.inspecciones")]]],
      ["Báscula", [[7, "Registrar pesaje", OA("basculas.pesar")], [8, "Pesajes y tickets", OV("basculas.pesajes")],
        [9, "Pendientes de pesaje", OV("basculas.pendientes")], [10, "Básculas y calibración", OV("basculas.basculas")]]],
      ["Mal orden y retenciones", [[3, "Mal orden y liberaciones", OV("reportes.mal_orden")], [4, "Retenciones activas", OV("retenciones.activas")],
        [5, "Colocar retención", OA("retenciones.colocar")], [6, "Retenciones liberadas", OV("retenciones.historial")]]]]],
    [5, "Mensajes EDI", [
      ["Mensajes", [[1, "Entrantes y salientes", OV("edi.mensajes")], [2, "Recibir mensaje", OA("edi.recibir")]]],
      ["Reglas automáticas", [[3, "Tablas de reglas", OV("automatizacion.reglas")], [4, "Nueva regla", OA("automatizacion.nueva")], [5, "Probar qué regla aplicaría", OA("automatizacion.probar")]]]]],
    [6, "Tripulaciones", [
      ["Personal", [[1, "Personal", OV("personal.personal")], [2, "Dar de alta a una persona", OA("personal.alta")],
        [3, "Habilitaciones", OV("personal.habilitaciones")], [4, "Registrar habilitación", OA("personal.habilitar")]]],
      ["Turnos", [[5, "Tripulaciones", OV("personal.tripulaciones")], [6, "Asignar tripulación a un tren", OA("personal.asignar")],
        [7, "Descansos", OV("personal.descansos")], [8, "Registrar descanso", OA("personal.descanso")]]]]]]],
  ["Informes / consultas", [
    [7, "Informes", [
      ["Patio", [[1, "Informe matutino", OV("reportes.matutino")], [2, "Lista de maniobras", OV("reportes.maniobras")], [3, "Carros por estación y vía", OV("reportes.vias")],
        [4, "Resumen por tipo de carro", OV("reportes.tipos")], [5, "Permanencia y horas sin movimiento", OV("reportes.permanencia")]]],
      ["Tráfico", [[6, "Guías por origen y destino", OV("reportes.trafico")], [7, "Resumen de intercambios", OV("reportes.intercambios")],
        [8, "Tiempo entre recibo y entrega", OV("reportes.puente")], [9, "Toneladas-kilómetro", OV("reportes.toneladas_km")]]],
      ["Seguridad", [[10, "Mal orden y liberaciones", OV("reportes.mal_orden")], [11, "Materiales peligrosos en línea", OV("reportes.peligrosos")]]],
      ["Pizarras", [[12, "Pizarras para monitores", OV("pizarra.pizarras")], [13, "Indicadores de cumplimiento", OV("pizarra.indicadores")],
        [14, "Nueva pizarra", OA("pizarra.nueva")]]]]]]],
  ["Facturación", [
    [8, "Documentos y cobros", [
      ["Guías", [[1, "Guías / eBOL", OV("guias.guias")], [2, "Nueva guía", OA("guias.nueva")], [3, "Varias guías desde un patrón", OA("guias.varias")],
        [4, "Guías incompletas", OV("guias.incompletas")], [5, "Patrones repetitivos", OV("guias.patrones")]]],
      ["Cobros", [[6, "Demoras", OV("cobros.demoras")], [7, "Cargos aplicados", OV("cobros.cargos")],
        [8, "Generar cargos de demoras", OA("cobros.generar_demoras")], [9, "Aplicar cargo incidental", OA("cobros.aplicar")]]],
      ["Tarifas", [[10, "Expedientes de tarifa", OV("tarifas.expedientes")], [11, "Consultar tarifa aplicable", OA("tarifas.consultar")], [12, "Nuevo expediente", OA("tarifas.nueva")]]],
      ["Documentación", [[13, "Nuevo documento", OA("documentos.nuevo")], [14, "Documentos", OV("documentos.documentos")],
        [15, "Plantillas", OV("documentos.plantillas")], [16, "Importar plantilla institucional", OA("documentos.importar_plantilla")]]]]]]],
  ["Configuración y mantenimiento del sistema", [
    [9, "Catálogos y usuarios", [
      ["Red", [[1, "Tramos y ramales", OV("catalogos.tramo")], [2, "Estaciones y terminales", OV("catalogos.estacion")],
        [3, "Distancias", OV("catalogos.distancia")], [4, "Vías", OV("catalogos.via")]]],
      ["Comercial", [[5, "Clientes", OV("catalogos.cliente")], [6, "Sinónimos de clientes", OV("catalogos.sinonimo")], [7, "Ferrocarriles y socios EDI", OV("catalogos.ferrocarril")],
        [8, "Mercancías (STCC)", OV("catalogos.mercancia")], [9, "Cargos incidentales", OV("catalogos.cargo")]]],
      ["Reglas", [[10, "Reglas de demora", OV("catalogos.demora_regla")], [11, "Colas de retención", OV("catalogos.tipo_retencion")], [12, "Códigos de condición de envío", OV("catalogos.condicion_envio")]]],
      ["Usuarios", [[13, "Usuarios", OV("seguridad.usuarios")], [14, "Nuevo usuario", OA("seguridad.nuevo")], [15, "Bitácora de auditoría", OV("seguridad.bitacora")], [16, "Sesiones abiertas", OV("seguridad.sesiones")]]]]]]],
  ["Otro", [
    [10, "Utilerías", [
      ["Respaldos", [[1, "Respaldos", OV("utilerias.respaldos")], [2, "Respaldar ahora", OA("utilerias.respaldar")]]],
      ["Correcciones", [[3, "Registro de borrados y correcciones", OV("utilerias.borrados")], [4, "Corregir inicial o número de equipo", OA("utilerias.corregir_equipo")],
        [5, "Corregir ubicación registrada", OA("utilerias.corregir_ubicacion")], [6, "Deshacer la última carga o descarga", OA("utilerias.deshacer_carga")],
        [7, "Sacar un carro del inventario", OA("utilerias.sacar_carro")]]]]]]],
];
const HIST_MENU = "ferro_historial_menu";

const ALIAS_OPCION = {
  "reportes.maniobras": "lista de corte switching patio maniobras",
  "retenciones.activas": "carros detenidos hold bloqueo retenidos",
  "reportes.peligrosos": "hazmat materiales peligrosos onu gre",
  "trenes.emergencia": "hazmat emergencia peligrosos",
  "guias.guias": "carta porte bol ebol embarque",
  "guias.nueva": "crear carta porte bol ebol",
  "reportes.permanencia": "dwell time estadia horas sin movimiento",
  "patio.grafico": "esquema patio vias visual yard",
  "patio.modelos": "modelos tipos de carro ficha tecnica furgon gondola tolva carrotanque tanque plataforma dot117 medidas",
  "patio.lista": "list view lista carros columnas exportar portapapeles clipboard",
  "patio.resumen": "summary resumen grafica anillo dona pastel carros por estado mercancia destino",
  "trenes.recorrido": "map view recorrido estaciones itinerario atraso llegada salida linea de tiempo",
  "red.mapa": "mapa terminales poxila progreso cancun palenque chetumal",
};

const planoTexto = s => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/* ¿Tiene el puesto acceso a esa opción? */
function opcionPermitida(d) {
  const [mod, id] = (d.v || d.a).split(".");
  const m = menu?.modulos.find(x => x.id === mod);
  if (!m) return false;
  if (d.a) return m.acciones.some(x => x.id === d.a);
  if (d.v === "trenes.armar") return m.acciones.some(x => x.id === "trenes.armar");
  return ["grafico", "lista", "resumen", "recorrido"].includes(id) || m.vistas.some(x => x.id === d.v);
}
function submenus() { return MENU_NUM.flatMap(([, subs]) => subs); }
function buscarOpcion(codigo) {
  if (!/^\s*\d+([\s,.-]+\d+)?\s*$/.test(codigo)) return null;
  const [s, o] = codigo.trim().replace(/[\s,-]+/g, ".").split(".").map(Number);
  const sub = submenus().find(x => x[0] === s);
  if (!sub) return null;
  if (!o) return { sub };
  for (const [, items] of sub[2]) for (const it of items) if (it[0] === o) return { sub, it };
  return { sub, falta: true };
}
async function irOpcion(sub, it) {
  const d = it[2];
  if (!opcionPermitida(d)) return avisar("Tu puesto no tiene acceso a esa opción.", true);
  const codigo = `${sub[0]}.${it[0]}`;
  const hist = [codigo, ...JSON.parse(localStorage.getItem(HIST_MENU) || "[]").filter(c => c !== codigo)].slice(0, 8);
  localStorage.setItem(HIST_MENU, JSON.stringify(hist));
  $("#opciones")?.close();
  $("#paleta")?.close();
  const mod = (d.v || d.a).split(".")[0];
  await irA(d.a ? { modulo: mod, accion: d.a } : { modulo: mod, vista: { "patio.grafico": "grafico", "patio.lista": "lista", "patio.resumen": "resumen", "trenes.armar": "armar", "trenes.recorrido": "recorrido" }[d.v] || d.v });
}

function todasOpcionesPermitidas() {
  const lista = [];
  for (const [, subs] of MENU_NUM) {
    for (const sub of subs) {
      for (const [grupo, items] of sub[2]) {
        for (const it of items) {
          if (opcionPermitida(it[2])) {
            const clave = it[2].v || it[2].a;
            lista.push({
              codigo: `${sub[0]}.${it[0]}`,
              titulo: it[1],
              sub: sub[1],
              grupo,
              esAccion: !!it[2].a,
              busqueda: planoTexto(`${sub[0]}.${it[0]} ${it[1]} ${sub[1]} ${grupo} ${ALIAS_OPCION[clave] || ""}`),
              subObj: sub,
              itObj: it,
            });
          }
        }
      }
    }
  }
  return lista;
}

function pintarOpciones() {
  let caja = $("#rapida");
  if (!caja) { caja = h("div", { id: "rapida", class: "no-imprimir" }); $("#modulos").before(caja); }
  const opcion = h("input", { id: "r-opcion", inputmode: "decimal", placeholder: "1.6", autocomplete: "off", "aria-label": "Número de opción" });
  const equipo = h("input", { id: "r-equipo", placeholder: "DEMO 1001", autocomplete: "off", "aria-label": "Inicial y número del carro" });
  const irNumero = () => {
    if (!opcion.value.trim()) return abrirPanelOpciones();
    const r = buscarOpcion(opcion.value);
    if (!r) return avisar("No existe ese submenú. Abre «Menú por números» para ver la lista.", true);
    if (r.falta) return avisar(`El submenú ${r.sub[0]} no tiene esa opción.`, true), abrirPanelOpciones(r.sub[0]);
    if (!r.it) return abrirPanelOpciones(r.sub[0]);
    opcion.value = ""; irOpcion(r.sub, r.it);
  };
  const irCarro = () => {
    const v = equipo.value.trim();
    if (!v) return equipo.focus();
    equipo.value = "";
    cerrarMenuMovil();
    if (typeof abrirCajonCarro === "function") abrirCajonCarro(v);
    else irA({ modulo: "patio", vista: "patio.historial", filtros: { equipo: v } });
  };
  opcion.onkeydown = e => { if (e.key === "Enter") irNumero(); };
  equipo.onkeydown = e => { if (e.key === "Enter") irCarro(); };
  caja.replaceChildren(
    h("label", {}, h("span", {}, "Opción rápida"), h("div", { class: "r-fila" }, opcion, h("button", { type: "button", "aria-label": "Ir a la opción", onclick: irNumero }, "→"))),
    h("label", {}, h("span", {}, "Ficha de carro"), h("div", { class: "r-fila" }, equipo, h("button", { type: "button", "aria-label": "Abrir ficha del carro", onclick: irCarro }, "→"))),
    h("button", { type: "button", class: "r-menu", onclick: () => { cerrarMenuMovil(); abrirPanelOpciones(); } }, "☰ Menú por números"));
}

/* ---------- Paleta de comandos (Ctrl+K / Cmd+K) ---------- */
function abrirPaleta(inicial = "") {
  const dlg = $("#paleta");
  if (!dlg) return;
  let activo = 0, elementos = [], remotos = { carros: [], estaciones: [], trenes: [] }, timer = null, seq = 0;

  const campo = h("input", { type: "search", placeholder: "Buscar carro (DEMO 1003), estación (POX), opción (1.6) o acción…",
    value: inicial, autocomplete: "off", "aria-label": "Buscar en FerroGestión" });
  const lista = h("div", { class: "paleta-lista", role: "listbox" });
  const opciones = todasOpcionesPermitidas();

  const comandosRapidos = () => [
    { grupo: "Atajos del centro de control", titulo: document.body.classList.contains("oscuro") ? "Cambiar a Modo Día (claro)" : "Cambiar a Modo Noche (oscuro)",
      sub: "Alterna iluminación de pantalla", badge: "Tema", correr: () => $("#tema").click() },
    { grupo: "Atajos del centro de control", titulo: document.documentElement.classList.contains("grande") ? "Letra tamaño normal" : "Agrandar letra",
      sub: "Accesibilidad visual", badge: "A+", correr: () => $("#letra").click() },
    { grupo: "Atajos del centro de control", titulo: "Abrir Menú por números completo",
      sub: "Todas las opciones organizadas por código", badge: "Menú", correr: () => abrirPanelOpciones() },
    { grupo: "Atajos del centro de control", titulo: "Ver consejos de esta pantalla",
      sub: "Guía rápida del módulo actual", badge: "Ayuda", correr: () => verConsejos() },
    { grupo: "Atajos del centro de control", titulo: "Preguntar al asistente de ayuda",
      sub: "¿Dudas sobre procesos o carros?", badge: "Chat", correr: () => abrirChat() },
  ];

  const construirItems = () => {
    const q = campo.value.trim(), pq = planoTexto(q);
    const out = [];
    if (!q) {
      const hist = JSON.parse(localStorage.getItem(HIST_MENU) || "[]").map(c => ({ c, r: buscarOpcion(c) })).filter(x => x.r?.it && opcionPermitida(x.r.it[2]));
      hist.slice(0, 4).forEach(({ c, r }) => out.push({
        grupo: "Usado recientemente", titulo: r.it[1], sub: `${r.sub[1]} · código ${c}`, badge: c,
        correr: () => irOpcion(r.sub, r.it),
      }));
      ["patio.grafico", "reportes.maniobras", "retenciones.activas", "guias.nueva", "trenes.armar"].forEach(id => {
        const op = opciones.find(x => (x.itObj[2].v || x.itObj[2].a) === id);
        if (op) out.push({ grupo: "Accesos frecuentes", titulo: op.titulo, sub: op.sub, badge: op.codigo, correr: () => irOpcion(op.subObj, op.itObj) });
      });
      comandosRapidos().slice(0, 3).forEach(x => out.push(x));
      return out;
    }

    const cod = buscarOpcion(q);
    if (cod?.it && opcionPermitida(cod.it[2])) {
      out.push({ grupo: "Código exacto", titulo: cod.it[1], sub: `${cod.sub[1]}`, badge: `${cod.sub[0]}.${cod.it[0]}`,
        correr: () => irOpcion(cod.sub, cod.it) });
    }

    remotos.carros.forEach(c => {
      const est = c.mal_orden ? "Mal orden" : c.ret_n ? `${c.ret_n} retención` : c.cargado ? "Cargado" : "Vacío";
      out.push({
        grupo: "Carros en la red",
        titulo: `${c.inicial} ${c.numero}`,
        sub: `${c.tipo} · ${c.en_linea ? `${c.est || "?"} · vía ${c.via || "—"}` : "Fuera de línea"}`,
        badge: est,
        claseBadge: c.mal_orden ? "peligro" : c.ret_n ? "alerta" : c.cargado ? "info" : "neutro",
        correr: () => { dlg.close(); abrirCajonCarro(c.id); },
      });
    });

    remotos.estaciones.forEach(e => out.push({
      grupo: "Estaciones y terminales",
      titulo: `${e.codigo} · ${e.nombre}`,
      sub: `Abrir vista gráfica del patio (${e.tipo})`,
      badge: "Patio",
      claseBadge: "ok",
      correr: () => { dlg.close(); estacion = e.id; carroSel = null; irA({ modulo: "patio", vista: "grafico" }); },
    }));

    remotos.trenes.forEach(t => out.push({
      grupo: "Trenes",
      titulo: `#${t.id} ${t.identificacion}`,
      sub: `${t.direccion} · ${t.ferrocarril || "—"} · ${t.n} carros · ${t.estado.replaceAll("_", " ")}`,
      badge: "Tren",
      claseBadge: "info",
      correr: () => { dlg.close(); abrirCajonTren(t.id); },
    }));

    const palabras = pq.split(/\s+/).filter(Boolean);
    opciones.filter(op => palabras.every(p => op.busqueda.includes(p))).slice(0, 8).forEach(op => {
      if (!out.some(x => x.badge === op.codigo && x.titulo === op.titulo)) {
        out.push({ grupo: op.esAccion ? "Acciones rápidas" : "Pantallas y reportes", titulo: op.titulo, sub: `${op.sub} · ${op.grupo}`,
          badge: op.codigo, correr: () => irOpcion(op.subObj, op.itObj) });
      }
    });

    comandosRapidos().filter(k => palabras.every(p => planoTexto(`${k.titulo} ${k.sub}`).includes(p))).forEach(k => out.push(k));
    return out;
  };

  const pintarLista = () => {
    elementos = construirItems();
    if (activo >= elementos.length) activo = Math.max(0, elementos.length - 1);
    if (!elementos.length) {
      lista.replaceChildren(h("p", { class: "nota" }, "No encontré coincidencias. Prueba con un número de carro, una estación (POX) o un código (1.6)."));
      return;
    }
    const nodos = [];
    let grupoActual = "";
    elementos.forEach((it, idx) => {
      if (it.grupo !== grupoActual) {
        grupoActual = it.grupo;
        nodos.push(h("div", { class: "paleta-grupo" }, grupoActual));
      }
      const btn = h("button", {
        type: "button",
        role: "option",
        "aria-selected": idx === activo ? "true" : "false",
        class: "paleta-item" + (idx === activo ? " activa" : ""),
        onmouseenter: () => {
          activo = idx;
          lista.querySelectorAll(".paleta-item").forEach((el, k) => el.classList.toggle("activa", k === activo));
        },
        onclick: () => { dlg.close(); it.correr(); },
      },
        h("span", { class: "paleta-item-izq" },
          h("span", { class: "paleta-item-txt" }, h("b", {}, it.titulo), h("small", {}, it.sub))),
        it.badge ? h("span", { class: "insignia " + (it.claseBadge || "neutro") }, it.badge) : null);
      nodos.push(btn);
    });
    lista.replaceChildren(...nodos);
    const sel = lista.querySelector(".paleta-item.activa");
    if (sel) sel.scrollIntoView({ block: "nearest" });
  };

  const buscarRemoto = () => {
    clearTimeout(timer);
    const q = campo.value.trim();
    if (q.length < 2) { remotos = { carros: [], estaciones: [], trenes: [] }; pintarLista(); return; }
    const miSeq = ++seq;
    timer = setTimeout(async () => {
      try {
        const r = await api("buscar?q=" + encodeURIComponent(q));
        if (miSeq !== seq) return;
        remotos = r;
        pintarLista();
      } catch { /* sin conexión o sesión */ }
    }, 150);
  };

  campo.oninput = () => { activo = 0; pintarLista(); buscarRemoto(); };
  campo.onkeydown = e => {
    if (e.key === "ArrowDown") { e.preventDefault(); if (elementos.length) { activo = (activo + 1) % elementos.length; pintarLista(); } }
    else if (e.key === "ArrowUp") { e.preventDefault(); if (elementos.length) { activo = (activo - 1 + elementos.length) % elementos.length; pintarLista(); } }
    else if (e.key === "Enter" && elementos[activo]) { e.preventDefault(); const x = elementos[activo]; dlg.close(); x.correr(); }
  };

  dlg.replaceChildren(
    h("div", { class: "paleta-caja" },
      h("span", { class: "paleta-lupa", "aria-hidden": "true" }, "⌕"),
      campo,
      h("button", { type: "button", "aria-label": "Cerrar búsqueda", onclick: () => dlg.close() }, "Esc")),
    lista,
    h("div", { class: "paleta-pie" },
      h("span", {}, "↑↓ mover · Enter abrir · Esc cerrar"),
      h("span", {}, "Ej.: DEMO 1003 · POX · 1.6 · maniobras · detenidos")));
  pintarLista();
  if (!dlg.open) dlg.showModal();
  campo.focus();
}

function abrirPanelOpciones(subElegido) {
  let dlg = $("#opciones");
  if (!dlg) { dlg = h("dialog", { id: "opciones", "aria-label": "Menú por números" }); document.body.append(dlg); }
  const visibles = sub => sub[2].map(([g, items]) => [g, items.filter(it => opcionPermitida(it[2]))]).filter(([, items]) => items.length);
  const conAcceso = submenus().filter(s => visibles(s).length);
  let actual = conAcceso.find(s => s[0] === subElegido) || conAcceso[0];
  const detalle = h("div", { class: "op-detalle" });
  const lado = h("nav", { class: "op-lado" });
  const pintarDetalle = () => {
    lado.querySelectorAll("button[data-sub]").forEach(b => b.classList.toggle("activa", Number(b.dataset.sub) === actual[0]));
    detalle.replaceChildren(h("h3", {}, `${actual[0]} · ${actual[1]}`), h("div", { class: "op-grupos" }, visibles(actual).map(([g, items]) =>
      h("section", {}, h("h4", {}, g), items.map(it => h("button", { type: "button", class: "op-item", onclick: () => irOpcion(actual, it) },
        h("b", {}, String(it[0])), h("span", {}, it[1]), h("small", {}, it[2].a ? "operación" : "pantalla")))))));
  };
  const hist = JSON.parse(localStorage.getItem(HIST_MENU) || "[]").map(c => ({ c, r: buscarOpcion(c) }))
    .filter(x => x.r?.it && opcionPermitida(x.r.it[2]));
  lado.replaceChildren(
    hist.length ? h("details", { class: "op-hist" }, h("summary", {}, "Historial del menú"),
      hist.map(({ c, r }) => h("button", { type: "button", onclick: () => irOpcion(r.sub, r.it) }, h("b", {}, c), " ", r.it[1]))) : null,
    ...MENU_NUM.map(([seccion, subs]) => {
      const mios = subs.filter(s => conAcceso.includes(s));
      return mios.length ? h("details", { open: mios.includes(actual) || seccion === "Operaciones" }, h("summary", {}, seccion),
        mios.map(s => h("button", { type: "button", "data-sub": s[0], onclick: () => { actual = s; pintarDetalle(); } }, h("b", {}, String(s[0])), " ", s[1], " ›"))) : null;
    }));
  dlg.replaceChildren(h("div", { class: "op-cabeza" }, h("b", {}, "Menú por números"),
    h("small", {}, "Tip: escribe el número en «Opción» (por ejemplo 1.6) o usa Ctrl+K."),
    h("button", { type: "button", "aria-label": "Cerrar", onclick: () => dlg.close() }, "✕")),
    h("div", { class: "op-cuerpo" }, lado, detalle));
  pintarDetalle();
  if (!dlg.open) dlg.showModal();
}
