/* Mi acceso: contraseña, segundo factor (código de 6 dígitos) y sesiones propias. */
async function verAcceso() {
  let d;
  try { d = await api("acceso", { accion: "estado" }); } catch (e) { return avisar(e.message, true); }
  const form = $("#formulario");
  const error = h("p", { class: "mal", role: "alert" });
  const cerrar = h("button", { type: "button", onclick: () => $("#dialogo").close() }, "Cerrar");
  form.onsubmit = ev => ev.preventDefault();
  form.replaceChildren(
    h("h2", {}, "Mi acceso"),
    h("section", { class: "cajon-bloque" },
      h("h3", {}, "Contraseña"),
      h("p", { class: "nota" }, "Al cambiarla se cierran tus sesiones en otros equipos."),
      h("button", { type: "button", onclick: () => abrir("seguridad.mi_clave") }, "Cambiar mi contraseña")),
    h("section", { class: "cajon-bloque" },
      h("h3", {}, "Segundo factor"),
      d.mfa
        ? h("p", {}, h("b", {}, "Activado. "), `Al entrar se pide un código de tu aplicación de autenticación. Te quedan ${d.respaldo} código(s) de respaldo.`)
        : h("p", {}, "Desactivado. Si lo activas, además de la contraseña se pedirá un código de 6 dígitos que cambia cada 30 segundos en tu teléfono."),
      h("button", { type: "button", class: d.mfa ? "peligro-btn" : "principal", onclick: () => d.mfa ? quitarMfa() : prepararMfa() },
        d.mfa ? "Desactivar segundo factor" : "Activar segundo factor")),
    h("section", { class: "cajon-bloque" },
      h("h3", {}, "Sesiones"),
      h("p", {}, `Tienes ${d.sesiones} sesión(es) abiertas (contando esta). Cada una dura 8 horas.`),
      h("button", { type: "button", onclick: async () => {
        try { const r = await api("acceso", { accion: "cerrar_otras" }); avisar(r.mensaje); await verAcceso(); } catch (e) { error.textContent = e.message; }
      } }, "Cerrar mis otras sesiones")),
    d.https ? null : h("p", { class: "nota" }, "La conexión con este programa no va cifrada (http). En una red con otros equipos, arráncalo con --https."),
    error, h("div", { class: "fila fin" }, cerrar));
  if (!$("#dialogo").open) $("#dialogo").showModal();
}

function campoClave(nombre, titulo, extra = {}) {
  return h("label", {}, h("span", {}, titulo), h("input", { name: nombre, required: "", ...extra }));
}

async function prepararMfa() {
  const form = $("#formulario");
  const error = h("p", { class: "mal", role: "alert" });
  form.replaceChildren(h("h2", {}, "Activar segundo factor"),
    h("p", { class: "nota" }, "Necesitas en tu teléfono una aplicación de autenticación (las que generan códigos de 6 dígitos cada 30 segundos). Primero confirma tu contraseña."),
    h("div", { class: "campos" }, campoClave("clave", "Contraseña actual *", { type: "password", autocomplete: "current-password" })), error,
    h("div", { class: "fila fin" }, h("button", { type: "button", onclick: verAcceso }, "Volver"), h("button", { type: "submit", class: "principal" }, "Continuar")));
  form.onsubmit = async ev => {
    ev.preventDefault();
    try {
      const r = await api("acceso", { accion: "preparar", clave: form.elements.clave.value });
      confirmarMfa(r);
    } catch (e) { error.textContent = e.message; }
  };
  form.elements.clave.focus();
}

function confirmarMfa(r) {
  const form = $("#formulario");
  const error = h("p", { class: "mal", role: "alert" });
  form.replaceChildren(h("h2", {}, "Activar segundo factor"),
    h("ol", { class: "pasos" },
      h("li", {}, "En la aplicación del teléfono elige «Agregar cuenta» → «Escribir clave» (o «Introducir clave de configuración»)."),
      h("li", {}, "Escribe esta clave, con tipo «basada en tiempo»:", h("p", { class: "clave-mfa tabular" }, r.secreto)),
      h("li", {}, "Escribe abajo el código de 6 dígitos que aparece ahora en la aplicación.")),
    h("details", {}, h("summary", {}, "Enlace de configuración (para copiar en la aplicación, si lo acepta)"), h("code", { class: "enlace-mfa" }, r.enlace)),
    h("p", { class: "nota" }, "No compartas esta clave: con ella se pueden generar tus códigos."),
    h("div", { class: "campos" }, campoClave("codigo", "Código de 6 dígitos *", { inputmode: "numeric", autocomplete: "one-time-code", maxlength: "7" })), error,
    h("div", { class: "fila fin" }, h("button", { type: "button", onclick: verAcceso }, "Cancelar"), h("button", { type: "submit", class: "principal" }, "Activar")));
  form.onsubmit = async ev => {
    ev.preventDefault();
    try {
      const x = await api("acceso", { accion: "confirmar", codigo: form.elements.codigo.value });
      mostrarRespaldo(x);
    } catch (e) { error.textContent = e.message; }
  };
  form.elements.codigo.focus();
}

function mostrarRespaldo(x) {
  const form = $("#formulario");
  form.onsubmit = ev => ev.preventDefault();
  form.replaceChildren(h("h2", {}, "Segundo factor activado"),
    h("p", {}, "Guarda estos códigos de respaldo (en papel o en tu gestor de contraseñas). Cada uno sirve una sola vez para entrar si pierdes el teléfono. ",
      h("b", {}, "No se volverán a mostrar.")),
    h("ul", { class: "codigos-respaldo tabular" }, x.respaldo.map(c => h("li", {}, c))),
    h("div", { class: "fila fin" },
      h("button", { type: "button", onclick: () => print() }, "Imprimir"),
      h("button", { type: "button", class: "principal", onclick: () => { menu.mfa = true; verAcceso(); } }, "Ya los guardé")));
}

function quitarMfa() {
  const form = $("#formulario");
  const error = h("p", { class: "mal", role: "alert" });
  form.replaceChildren(h("h2", {}, "Desactivar segundo factor"),
    h("p", { class: "nota" }, "Confirma con tu contraseña y un código de la aplicación (o uno de respaldo)."),
    h("div", { class: "campos" }, campoClave("clave", "Contraseña actual *", { type: "password", autocomplete: "current-password" }),
      campoClave("codigo", "Código *", { inputmode: "numeric", autocomplete: "one-time-code" })), error,
    h("div", { class: "fila fin" }, h("button", { type: "button", onclick: verAcceso }, "Volver"), h("button", { type: "submit", class: "peligro-btn" }, "Desactivar")));
  form.onsubmit = async ev => {
    ev.preventDefault();
    try {
      const r = await api("acceso", { accion: "quitar", clave: form.elements.clave.value, codigo: form.elements.codigo.value });
      avisar(r.mensaje); menu.mfa = false; await verAcceso();
    } catch (e) { error.textContent = e.message; }
  };
}
