"""Vías de ejemplo para terminales de Tren Maya que no tienen vías."""
import pytest
from app import db, nucleo, patio
from app.nucleo import ReglaError

ADMIN = {"nombre": "admin", "rol": "admin"}

@pytest.fixture
def con(tmp_path):
    from app.main import Aplicacion
    Aplicacion(str(tmp_path / "f.db"), "Clave-Prueba-1")
    c = db.conectar(str(tmp_path / "f.db"))
    yield c
    c.close()

def _vias(con, cod):
    return con.execute("SELECT COUNT(*) FROM via v JOIN estacion e ON e.id=v.estacion_id WHERE e.codigo=?", (cod,)).fetchone()[0]

def test_solo_terminales_sin_vias(con):
    # base como la de un usuario antiguo: las terminales existen pero sin vías
    pal = con.execute("SELECT id FROM estacion WHERE codigo='PAL'").fetchone()[0]
    ctm = con.execute("SELECT id FROM estacion WHERE codigo='CTM'").fetchone()[0]
    with nucleo.transaccion(con):
        for e in (pal, ctm):
            ids = [r[0] for r in con.execute("SELECT id FROM via WHERE estacion_id=?", (e,))]
            con.execute(f"UPDATE carro SET via_id=(SELECT id FROM via WHERE estacion_id<>? LIMIT 1) WHERE via_id IN ({','.join('?'*len(ids))})", (e, *ids))
            con.execute("DELETE FROM via WHERE estacion_id=?", (e,))
    antes_pox = _vias(con, "POX")
    r = nucleo.ejecutar(con, ADMIN, "catalogos.via__tren_maya", {})
    assert "PAL 1" in r["mensaje"] and "CTM 1" in r["mensaje"] and "POX" in r["mensaje"]   # POX ya tenía: se menciona como no tocada
    assert _vias(con, "PAL") == 1 and _vias(con, "CTM") == 1 and _vias(con, "POX") == antes_pox
    assert con.execute("SELECT nombre FROM via WHERE codigo='CH1'").fetchone()[0].endswith("(ejemplo)")
    assert patio.patio_grafico(con, ctm)["vias"]
    with pytest.raises(ReglaError):           # segunda vez: ya no hay terminales vacías
        nucleo.ejecutar(con, ADMIN, "catalogos.via__tren_maya", {})
