"use strict";
/* Menú por números: secciones → submenús numerados → opciones numeradas.
   Se llega escribiendo «submenú.opción» (p. ej. 1.6) en «Opción», o desde el panel. */
const OV = v => ({ v }), OA = a => ({ a });
const MENU_NUM = [
  ["Operaciones", [
    [1, "Operaciones ferroviarias", [
      ["Gestión de patio", [[1, "Vista gráfica del patio", OV("patio.grafico")], [2, "Lista de maniobras", OV("reportes.maniobras")],
        [3, "Simular movimiento", OA("patio.simular")], [4, "Programar movimiento", OA("patio.programar")], [5, "Movimientos", OV("patio.movimientos")]]],
      ["Seguimiento", [[6, "Inventario en línea", OV("patio.inventario")], [7, "Historial de un carro", OV("patio.historial")],
        [8, "Carros por estación y vía", OV("reportes.vias")], [9, "Carros por tipo", OV("reportes.tipos")],
        [10, "Permanencia y horas sin movimiento", OV("reportes.permanencia")], [11, "Dar de alta un carro", OA("patio.alta_carro")]]],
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
        [8, "Armar tren arrastrando carros", OV("trenes.armar")]]],
      ["Seguridad del tren", [[4, "Hoja de emergencia", OV("trenes.emergencia")], [5, "Materiales peligrosos en línea", OV("reportes.peligrosos")]]],
      ["Historial / informes", [[6, "Informe matutino", OV("reportes.matutino")], [7, "Toneladas-kilómetro", OV("reportes.toneladas_km")]]]]],
    [4, "Mantenimiento de carros", [
      ["Inspección", [[1, "Inspeccionar un carro", OA("patio.inspeccionar")], [2, "Inspecciones", OV("patio.inspecciones")]]],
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
      ["Seguridad", [[10, "Mal orden y liberaciones", OV("reportes.mal_orden")], [11, "Materiales peligrosos en línea", OV("reportes.peligrosos")]]]]]]],
  ["Facturación", [
    [8, "Documentos y cobros", [
      ["Guías", [[1, "Guías / eBOL", OV("guias.guias")], [2, "Nueva guía", OA("guias.nueva")], [3, "Varias guías desde un patrón", OA("guias.varias")],
        [4, "Guías incompletas", OV("guias.incompletas")], [5, "Patrones repetitivos", OV("guias.patrones")]]],
      ["Cobros", [[6, "Demoras", OV("cobros.demoras")], [7, "Cargos aplicados", OV("cobros.cargos")],
        [8, "Generar cargos de demoras", OA("cobros.generar_demoras")], [9, "Aplicar cargo incidental", OA("cobros.aplicar")]]],
      ["Tarifas", [[10, "Expedientes de tarifa", OV("tarifas.expedientes")], [11, "Consultar tarifa aplicable", OA("tarifas.consultar")], [12, "Nuevo expediente", OA("tarifas.nueva")]]]]]]],
  ["Configuración y mantenimiento del sistema", [
    [9, "Catálogos y usuarios", [
      ["Red", [[1, "Tramos y ramales", OV("catalogos.tramo")], [2, "Estaciones y terminales", OV("catalogos.estacion")],
        [3, "Distancias", OV("catalogos.distancia")], [4, "Vías", OV("catalogos.via")]]],
      ["Comercial", [[5, "Clientes", OV("catalogos.cliente")], [6, "Sinónimos de clientes", OV("catalogos.sinonimo")], [7, "Ferrocarriles y socios EDI", OV("catalogos.ferrocarril")],
        [8, "Mercancías (STCC)", OV("catalogos.mercancia")], [9, "Cargos incidentales", OV("catalogos.cargo")]]],
      ["Reglas", [[10, "Reglas de demora", OV("catalogos.demora_regla")], [11, "Colas de retención", OV("catalogos.tipo_retencion")], [12, "Códigos de condición de envío", OV("catalogos.condicion_envio")]]],
      ["Usuarios", [[13, "Usuarios", OV("seguridad.usuarios")], [14, "Nuevo usuario", OA("seguridad.nuevo")], [15, "Bitácora de auditoría", OV("seguridad.bitacora")]]]]]]],
  ["Otro", [
    [10, "Utilerías", [
      ["Respaldos", [[1, "Respaldos", OV("utilerias.respaldos")], [2, "Respaldar ahora", OA("utilerias.respaldar")]]],
      ["Correcciones", [[3, "Registro de borrados y correcciones", OV("utilerias.borrados")], [4, "Corregir inicial o número de equipo", OA("utilerias.corregir_equipo")],
        [5, "Corregir ubicación registrada", OA("utilerias.corregir_ubicacion")], [6, "Deshacer la última carga o descarga", OA("utilerias.deshacer_carga")],
        [7, "Sacar un carro del inventario", OA("utilerias.sacar_carro")]]]]]]],
];
const HIST_MENU = "ferro_historial_menu";

/* ¿Tiene el puesto acceso a esa opción? */
function opcionPermitida(d) {
  const [mod, id] = (d.v || d.a).split(".");
  const m = menu?.modulos.find(x => x.id === mod);
  if (!m) return false;
  if (d.a) return m.acciones.some(x => x.id === d.a);
  if (d.v === "trenes.armar") return m.acciones.some(x => x.id === "trenes.armar");
  return id === "grafico" || m.vistas.some(x => x.id === d.v);
}
function submenus() { return MENU_NUM.flatMap(([, subs]) => subs); }
function buscarOpcion(codigo) {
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
  const mod = (d.v || d.a).split(".")[0];
  await irA(d.a ? { modulo: mod, accion: d.a } : { modulo: mod, vista: { "patio.grafico": "grafico", "trenes.armar": "armar" }[d.v] || d.v });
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
    equipo.value = ""; irA({ modulo: "patio", vista: "patio.historial", filtros: { equipo: v } });
  };
  opcion.onkeydown = e => { if (e.key === "Enter") irNumero(); };
  equipo.onkeydown = e => { if (e.key === "Enter") irCarro(); };
  caja.replaceChildren(
    h("label", {}, h("span", {}, "Opción"), h("div", { class: "r-fila" }, opcion, h("button", { type: "button", "aria-label": "Ir a la opción", onclick: irNumero }, "→"))),
    h("label", {}, h("span", {}, "Buscar carro"), h("div", { class: "r-fila" }, equipo, h("button", { type: "button", "aria-label": "Buscar el carro", onclick: irCarro }, "→"))),
    h("button", { type: "button", class: "r-menu", onclick: () => abrirPanelOpciones() }, "☰ Menú por números"));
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
    h("small", {}, "Tip: escribe el número en «Opción» (por ejemplo 1.6) y presiona Enter."),
    h("button", { type: "button", "aria-label": "Cerrar", onclick: () => dlg.close() }, "✕")),
    h("div", { class: "op-cuerpo" }, lado, detalle));
  pintarDetalle();
  if (!dlg.open) dlg.showModal();
}
