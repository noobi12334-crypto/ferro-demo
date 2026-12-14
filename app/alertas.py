"""Alertas para la pantalla de Inicio: lo que requiere atención hoy, según el puesto.

Solo lee la base; no cambia nada. Cada alerta lleva a la pantalla donde se atiende.
"""
from datetime import datetime, timedelta, timezone

from . import respaldos
from .comercial import calcular_demoras
from .nucleo import ReglaError, puede
from .personal import DIAS_AVISO

RETENCION_VIEJA_DIAS = 3        # una retención abierta más tiempo que esto se señala
PROGRAMADO_VIEJO_HORAS = 12     # un movimiento programado sin confirmar más tiempo que esto se señala
RESPALDO_VIEJO_HORAS = 48       # sin copia en este tiempo, se avisa al administrador

def _alerta(nivel, texto, modulo, vista):
    return {"nivel": nivel, "texto": texto, "ir": {"modulo": modulo, "vista": vista}}

def _plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"

def _hace(**kw):
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat(timespec="seconds")

def _habilitaciones(con):
    hoy = datetime.now().strftime("%Y-%m-%d")
    limite = (datetime.now() + timedelta(days=DIAS_AVISO)).strftime("%Y-%m-%d")
    # cuenta por persona activa, según la habilitación que vence más tarde (igual que en Control de personal)
    r = con.execute("""SELECT SUM(v < ?) vencidas, SUM(v >= ? AND v <= ?) por_vencer FROM
        (SELECT MAX(h.vence) v FROM habilitacion h JOIN persona p ON p.id=h.persona_id WHERE p.activo=1 GROUP BY p.id)""",
                    (hoy, hoy, limite)).fetchone()
    out = []
    if r["vencidas"]:
        out.append(_alerta("alta", _plural(r["vencidas"], "persona tiene la habilitación vencida",
                                           "personas tienen la habilitación vencida") + "; no se les puede asignar a un tren.",
                           "personal", "personal.habilitaciones"))
    if r["por_vencer"]:
        out.append(_alerta("media", _plural(r["por_vencer"], "habilitación vence", "habilitaciones vencen")
                           + f" en los próximos {DIAS_AVISO} días.", "personal", "personal.habilitaciones"))
    return out

def _retenciones(con):
    n = con.execute("SELECT COUNT(*) FROM retencion WHERE liberada_en IS NULL AND creada_en < ?",
                    (_hace(days=RETENCION_VIEJA_DIAS),)).fetchone()[0]
    if not n:
        return []
    return [_alerta("media", _plural(n, "retención lleva", "retenciones llevan") + f" más de {RETENCION_VIEJA_DIAS} días abierta"
                    + ("" if n == 1 else "s") + ".", "retenciones", "retenciones.activas")]

def _demoras(con):
    en_curso = [r for r in calcular_demoras(con) if r["Liberado"] == "en curso" and r["Cobrables"] > 0]
    if not en_curso:
        return []
    return [_alerta("media", _plural(len(en_curso), "carro con cliente ya pasó", "carros con cliente ya pasaron")
                    + " sus días libres y sigue" + ("" if len(en_curso) == 1 else "n") + " generando demora.",
                    "cobros", "cobros.demoras")]

def _programados(con):
    n = con.execute("SELECT COUNT(*) FROM movimiento WHERE estado='programado' AND creado_en < ?",
                    (_hace(hours=PROGRAMADO_VIEJO_HORAS),)).fetchone()[0]
    if not n:
        return []
    return [_alerta("media", _plural(n, "movimiento programado", "movimientos programados")
                    + f" lleva{'' if n == 1 else 'n'} más de {PROGRAMADO_VIEJO_HORAS} horas sin confirmar.",
                    "patio", "patio.movimientos")]

def _respaldo(con):
    try:
        rs = respaldos.listar(respaldos.ruta_base(con))
    except ReglaError:
        return []
    if not rs:
        return [_alerta("alta", "No hay ningún respaldo de la base. Haz uno en Utilerías → Respaldos.", "utilerias", "utilerias.respaldos")]
    if rs[0]["fecha"] < datetime.now() - timedelta(hours=RESPALDO_VIEJO_HORAS):
        return [_alerta("alta", f"El último respaldo es del {rs[0]['fecha']:%Y-%m-%d}. Haz uno nuevo en Utilerías → Respaldos.",
                        "utilerias", "utilerias.respaldos")]
    return []

# (permiso necesario, función): cada puesto ve solo lo que puede atender o consultar
FUENTES = [("personal", _habilitaciones), ("ver", _retenciones), ("ver", _demoras), ("mover", _programados), ("utilerias", _respaldo)]

def alertas(con, usuario):
    out = []
    for permiso, fn in FUENTES:
        if puede(usuario, permiso):
            out += fn(con)
    return sorted(out, key=lambda a: a["nivel"] != "alta")
