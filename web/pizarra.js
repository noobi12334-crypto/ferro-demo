/* Pizarra para monitores: rota paneles, se actualiza sola y avisa si los datos dejan de llegar.
   No escribe nada en la base. Los ajustes vienen de la pizarra guardada; A−/A+ solo cambian este monitor. */
const $ = s => document.querySelector(s);
const id = new URLSearchParams(location.search).get("id") || "1";
const LIENZO = { "1080": [1920, 1080], "4k": [3840, 2160] };
const TEXTO = { normal: 36, grande: 30, muy_grande: 24 };       // líneas de texto que caben a lo alto
const REJILLA = { 1: [1, 1], 2: [2, 1], 3: [3, 1], 4: [2, 2], 6: [3, 2] };
let datos = null, pagina = 0, pausa = false, ajusteLocal = 0, ultimoBien = null, reloj = null, ciclo = null, despertar = null;

function h(tag, props = {}, ...hijos) {            // crea elementos sin interpretar HTML
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) if (v != null) k === "class" ? e.className = v : e.setAttribute(k, v);
  for (const x of hijos.flat()) if (x != null) e.append(x instanceof Node ? x : String(x));
  return e;
}

function medir() {
  const a = datos?.ajustes || {};
  const [w, hgt] = LIENZO[a.resolucion] || [innerWidth, innerHeight];
  const lienzo = $("#lienzo");
  lienzo.style.width = w + "px"; lienzo.style.height = hgt + "px";
  const escala = LIENZO[a.resolucion] ? Math.min(innerWidth / w, innerHeight / hgt) : 1;
  lienzo.style.transform = escala === 1 ? "" : `scale(${escala})`;
  const lineas = (TEXTO[a.texto] || 30) * Math.pow(0.88, ajusteLocal);
  lienzo.style.setProperty("--base", (hgt / lineas).toFixed(1) + "px");
}

function paginas() {
  const n = datos.ajustes.por_pantalla || 4, out = [];
  for (let i = 0; i < datos.paneles.length; i += n) out.push(datos.paneles.slice(i, i + n));
  return out;
}

function panel(p) {
  const nivel = { alerta: "ALERTA", aviso: "ATENCIÓN" }[p.nivel];
  const tabla = p.filas.length
    ? h("table", {}, h("thead", {}, h("tr", {}, p.columnas.map(c => h("th", {}, c)))),
        h("tbody", {}, p.filas.map(f => h("tr", {}, f.map(v => h("td", { class: String(v).length > 28 ? "largo" : null }, v))))))
    : h("p", { class: "pz-vacio" }, "Nada pendiente.");
  return h("section", { class: `pz-panel ${p.nivel}`, "data-mas": p.mas },
    h("div", { class: "pz-enc" }, h("h2", {}, p.titulo), nivel ? h("span", { class: "pz-nivel" }, nivel) : null,
      p.cifra != null ? h("b", { class: "pz-num" }, p.cifra) : null),
    p.detalle ? h("p", { class: "pz-detalle" }, p.detalle) : null,
    h("div", { class: "pz-tabla" }, tabla), h("p", { class: "pz-mas" }), p.nota ? h("p", { class: "pz-nota" }, p.nota) : null);
}

function recortar() {                // deja solo las filas que caben y dice cuántas quedan fuera
  document.querySelectorAll(".pz-panel").forEach(s => {
    const caja = s.querySelector(".pz-tabla"), filas = [...s.querySelectorAll("tbody tr")];
    let fuera = Number(s.dataset.mas) || 0;
    const mas = s.querySelector(".pz-mas");
    for (let vuelta = 0; vuelta < 2; vuelta++) {    // la línea «y N más» ocupa espacio: se mide otra vez después de escribirla
      while (filas.length > 1 && caja.scrollHeight > caja.clientHeight + 1) { filas.pop().remove(); fuera++; }
      mas.textContent = fuera ? `y ${fuera} más` : "";
    }
  });
}

function pintar() {
  if (!datos) return;
  medir();
  const pags = paginas();
  if (pagina >= pags.length) pagina = 0;
  const actual = pags[pagina] || [];
  const [cols, filas] = REJILLA[datos.ajustes.por_pantalla] || [2, 2];
  const caja = $("#pz-paneles");
  caja.style.gridTemplateColumns = `repeat(${Math.min(cols, actual.length || 1)}, minmax(0, 1fr))`;
  caja.style.gridTemplateRows = `repeat(${Math.max(1, Math.ceil(actual.length / cols))}, minmax(0, 1fr))`;
  caja.replaceChildren(...actual.map(panel));
  $("#pz-paginas").replaceChildren(...pags.map((_, i) => h("i", { class: i === pagina ? "activa" : null })));
  requestAnimationFrame(recortar);
  correrBarra(pags.length > 1 && !pausa);
}

function correrBarra(si) {
  const i = $("#pz-barra i");
  i.classList.remove("corre"); i.style.transitionDuration = "0s"; void i.offsetWidth;
  if (si) { i.style.transitionDuration = datos.ajustes.rotacion_seg + "s"; i.classList.add("corre"); }
}

function rotar(paso = 1) {
  const n = paginas().length;
  pagina = (pagina + paso + n) % n;
  pintar(); programarRotacion();
}

function programarRotacion() {
  clearTimeout(ciclo);
  if (!pausa && datos && paginas().length > 1) ciclo = setTimeout(() => rotar(1), datos.ajustes.rotacion_seg * 1000);
}

function avisoGrande(texto, enlace) {
  $("#pz-paneles").style.gridTemplateColumns = "1fr";
  $("#pz-paneles").replaceChildren(h("div", { class: "pz-aviso-grande" }, h("p", {}, texto), enlace ? h("a", { href: enlace[0] }, enlace[1]) : null));
}

async function actualizar() {
  let espera = (datos?.ajustes.actualizar_seg || 60) * 1000;
  try {
    const r = await fetch(`/api/pizarra/${encodeURIComponent(id)}`, { cache: "no-store" });
    if (r.status === 401) {
      datos = null; medir();
      avisoGrande("La sesión de este monitor terminó (duran 8 horas). Inicia sesión y vuelve a abrir la pizarra.", ["/", "Iniciar sesión"]);
      $("#pz-conexion").textContent = "SIN SESIÓN"; $("#pz-conexion").className = "mal";
      return;
    }
    if (r.status === 404 || r.status === 403) {
      datos = null; medir();
      return avisoGrande((await r.json()).error || "Esta pizarra no está disponible.", ["/", "Volver al programa"]);
    }
    if (!r.ok) throw new Error(r.status);
    const nuevo = await r.json();
    const cambio = !datos || JSON.stringify(nuevo.ajustes) !== JSON.stringify(datos.ajustes);
    datos = nuevo; ultimoBien = new Date();
    espera = datos.ajustes.actualizar_seg * 1000;
    document.body.className = { institucional: "oscuro", claro: "", contraste: "contraste" }[datos.ajustes.tema] ?? "oscuro";
    $("#pz-nombre").textContent = datos.nombre; $("#pz-area").textContent = datos.area;
    $("#pz-ferro").textContent = datos.ferrocarril || ""; $("#pz-practica").hidden = !datos.practica;
    document.title = `${datos.nombre} · Pizarra (prototipo)`;
    $("#pz-conexion").className = ""; $("#pz-conexion").textContent = `Datos de las ${datos.generado}`;
    $("#pz-paneles").classList.remove("viejo");
    pintar();
    if (cambio) programarRotacion();
  } catch (e) {          // sin conexión: se quedan los datos anteriores, atenuados y con aviso
    espera = 15000;
    $("#pz-conexion").className = "mal";
    $("#pz-conexion").textContent = ultimoBien ? `SIN CONEXIÓN · datos de las ${ultimoBien.toTimeString().slice(0, 5)}` : "SIN CONEXIÓN";
    $("#pz-paneles").classList.add("viejo");
  } finally {
    clearTimeout(reloj); reloj = setTimeout(actualizar, espera);
  }
}

function hora() { $("#pz-reloj").textContent = new Date().toTimeString().slice(0, 5); }

async function pantallaCompleta() {
  try { document.fullscreenElement ? await document.exitFullscreen() : await document.documentElement.requestFullscreen(); } catch (e) { /* el navegador no lo permite */ }
}

async function noApagar() {        // pide que el monitor no se apague mientras la pizarra está visible
  try { if ("wakeLock" in navigator && document.visibilityState === "visible") despertar = await navigator.wakeLock.request("screen"); } catch (e) { /* opcional */ }
}

let quieto;
function mostrarControles() {
  $("#pz-controles").classList.remove("oculto"); document.body.classList.remove("ocultar-cursor");
  clearTimeout(quieto);
  quieto = setTimeout(() => { $("#pz-controles").classList.add("oculto"); document.body.classList.add("ocultar-cursor"); }, 3000);
}

$("#pz-anterior").onclick = () => rotar(-1);
$("#pz-siguiente").onclick = () => rotar(1);
$("#pz-pausa").onclick = () => { pausa = !pausa; $("#pz-pausa").textContent = pausa ? "▶︎ Seguir" : "⏸"; pintar(); programarRotacion(); };
$("#pz-menos").onclick = () => { ajusteLocal = Math.max(-4, ajusteLocal - 1); pintar(); };
$("#pz-mas").onclick = () => { ajusteLocal = Math.min(4, ajusteLocal + 1); pintar(); };
$("#pz-completa").onclick = pantallaCompleta;
document.addEventListener("keydown", e => {
  if (e.key === "ArrowRight") rotar(1);
  else if (e.key === "ArrowLeft") rotar(-1);
  else if (e.key === " ") { e.preventDefault(); $("#pz-pausa").click(); }
  else if (e.key === "f" || e.key === "F") pantallaCompleta();
  else if (e.key === "+") $("#pz-mas").click();
  else if (e.key === "-") $("#pz-menos").click();
  mostrarControles();
});
document.addEventListener("mousemove", mostrarControles);
document.addEventListener("visibilitychange", noApagar);
addEventListener("resize", () => pintar());
hora(); setInterval(hora, 1000);
medir(); mostrarControles(); noApagar(); actualizar();
