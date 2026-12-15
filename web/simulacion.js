"use strict";
/* Modo práctica: aviso permanente, botón para entrar o salir y reinicio de la base de práctica. */
function pintarPractica() {
  const enPractica = !!menu.practica;
  document.body.classList.toggle("modo-practica", enPractica);
  const btn = $("#practica-btn");
  btn.textContent = enPractica ? "🏁 Salir de práctica" : "🎓 Practicar";
  btn.title = enPractica ? "Volver a la operación real" : "Entrar al simulador con datos ficticios";
  $("#practica-aviso").hidden = !enPractica;
}

async function cambiarPractica(accion) {
  if (accion === "entrar" && !confirm("Vas a entrar al modo práctica: verás datos ficticios en una base solo tuya. Nada de lo que hagas llega a la operación real. ¿Entrar?")) return;
  if (accion === "reiniciar" && !confirm("Se borra tu base de práctica y se crea otra con los datos ficticios iniciales. Se pierden tus ejercicios. ¿Reiniciar?")) return;
  try {
    await api("practica", { accion });
    await arrancar();
    if (accion !== "salir") await irA({ modulo: "simulacion", vista: "simulacion.ejercicios" });
    avisar(accion === "salir" ? "Volviste a la operación real." : "Estás en modo práctica.");
  } catch (e) { avisar(e.message, true); }
}

$("#practica-btn").onclick = () => cambiarPractica(menu.practica ? "salir" : "entrar");
$("#practica-salir").onclick = () => cambiarPractica("salir");
$("#practica-reiniciar").onclick = () => cambiarPractica("reiniciar");
