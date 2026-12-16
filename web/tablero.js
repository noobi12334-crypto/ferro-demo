/* Tablero de Inicio: 23 indicadores con filtros. Cada tarjeta abre su pantalla y dice de dónde sale el dato y a qué hora. */
const TABLERO_FILTROS = [["fecha", "Fecha"], ["turno", "Turno"], ["estacion", "Estación"], ["patio", "Patio (tipo de vía)"],
  ["tipo", "Tipo de unidad"], ["cliente", "Cliente"], ["tren", "Tren"], ["estado", "Estado operativo"], ["usuario", "Usuario"]];
let filtrosTablero = null, relojTablero = null;

function leerFiltrosTablero() {
  if (filtrosTablero) return filtrosTablero;
  try { filtrosTablero = JSON.parse(guardado.leer("tablero." + menu.usuario) || "{}"); } catch { filtrosTablero = {}; }
  return filtrosTablero;
}
function ponerFiltroTablero(k, v) {
  const f = leerFiltrosTablero();
  if (v === "" || v == null) delete f[k]; else f[k] = v;
  guardado.poner("tablero." + menu.usuario, JSON.stringify(f));
  pintar();
}

async function datosTablero() {
  const f = leerFiltrosTablero();
  const qs = new URLSearchParams(Object.entries(f)).toString();
  try { return await api("tablero" + (qs ? "?" + qs : "")); }
  catch (e) {                // un filtro guardado que ya no vale (p. ej. un tren anulado): se limpian y se vuelve a pedir
    if (qs && !/sesión/i.test(e.message)) { filtrosTablero = {}; guardado.poner("tablero." + menu.usuario, "{}"); avisar(e.message + " Se quitaron los filtros.", true); return api("tablero"); }
    throw e;
  }
}

function barraFiltrosTablero(d) {
  const f = d.filtros;
  const controles = TABLERO_FILTROS.filter(([k]) => k === "fecha" || d.opciones[k]).map(([k, titulo]) => {
    const el = k === "fecha" ? h("input", { type: "date", name: "t_fecha", value: f.fecha || "" })
      : control({ nombre: "t_" + k, opciones: d.opciones[k] }, f[k] ?? "");
    el.onchange = () => ponerFiltroTablero(k, el.value);
    return h("label", { class: f[k] ? "filtro-activo" : "" }, h("span", {}, titulo), el);
  });
  const hay = Object.keys(f).length;
  const nombres = TABLERO_FILTROS.filter(([k]) => f[k]).map(([, t]) => t).join(", ");
  const caja = h("details", { class: "filtros-tablero", open: hay ? "" : null },
    h("summary", {}, hay ? `Filtros activos (${hay}): ${nombres}` : "Filtrar tablero (fecha, turno, estación, tren, cliente…)"),
    h("div", { class: "filtros-tablero-campos" }, controles));
  return [caja,
    hay ? h("button", { type: "button", onclick: () => { filtrosTablero = {}; guardado.poner("tablero." + menu.usuario, "{}"); pintar(); } },
      "Quitar filtros") : null,
    h("button", { type: "button", onclick: () => pintar() }, "↻ Actualizar")].filter(Boolean);
}

function tarjetaIndicador(i) {
  const puedeIr = menu.modulos.some(m => m.id === i.ir.modulo);
  return h(puedeIr ? "button" : "div", {
    class: `indicador ${i.nivel}` + (puedeIr ? "" : " sin-acceso"), type: puedeIr ? "button" : null, "data-indicador": i.id,
    title: [i.definicion, `Origen: ${i.origen}`, i.actualizado ? `Último registro: ${i.actualizado}` : "Sin registros"].filter(Boolean).join("\n"),
    onclick: puedeIr ? () => irA(i.ir) : null },
    h("span", { class: "ind-titulo" }, i.titulo),
    h("b", { class: "tabular ind-valor" }, String(i.valor)),
    i.detalle ? h("span", { class: "ind-detalle" }, i.detalle) : null,
    h("small", { class: "ind-origen" }, `${i.origen} · ${!i.actualizado ? "sin registros" : i.actualizado.startsWith("calculado") ? i.actualizado : "dato del " + i.actualizado}`),
    i.no_usa.length ? h("small", { class: "ind-no-usa" }, "No usa: " + i.no_usa.join(", ")) : null);
}

function seccionTablero(d) {
  return h("section", { class: "tablero", "aria-label": "Centro de control" },
    h("div", { class: "tablero-estado" },
      h("span", {}, h("b", {}, "Periodo: "), d.periodo),
      h("span", {}, h("b", {}, "Datos al "), d.generado),
      h("span", {}, h("b", {}, "Origen: "), d.practica ? "base de PRÁCTICA (datos ficticios)" : d.origen),
      h("span", {}, h("b", {}, "Sincronización: "), d.sincronizacion, d.ultimo_edi ? ` Último EDI recibido: ${d.ultimo_edi}.` : " Aún no se recibe ningún EDI.")),
    d.grupos.map(g => h("div", { class: "tablero-grupo" }, h("h2", {}, g.titulo),
      h("div", { class: "indicadores" }, g.indicadores.map(tarjetaIndicador)))),
    h("p", { class: "nota" }, "Los conteos de carros, trenes activos, vías y pendientes son del momento actual: no se guarda su historia, por eso no usan la fecha ni el turno. Toca una tarjeta para ver el detalle."));
}

function programarTablero(turno) {
  clearTimeout(relojTablero);
  relojTablero = setTimeout(() => {
    if (turno === pintado && modulo?.id === "inicio" && !document.querySelector("dialog[open]")) pintar();
    else if (modulo?.id === "inicio") programarTablero(pintado);
  }, 60000);
}
