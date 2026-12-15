"""Asistente de IA con un cliente simulado: no se conecta a internet ni gasta saldo."""
import json
from types import SimpleNamespace as NS

import pytest

from app import db, ia
from app.main import crear_servidor     # noqa: F401  registra todas las vistas y acciones
from app.nucleo import ReglaError, cadena_integra, ejecutar

db.ITERACIONES = 1000
ADMIN = {"nombre": "admin", "rol": "admin"}
PATIO = {"nombre": "patio", "rol": "jefe_patio"}
CONSULTA = {"nombre": "consulta", "rol": "consulta"}
pytestmark = pytest.mark.skipif(not ia.instalado(), reason="falta el paquete anthropic")

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, "Prueba-Segura-1")
    ejecutar(c, ADMIN, "seguridad.ia", {"activar": 1, "motivo": "pruebas"})
    yield c
    c.close()

def texto(t):
    return NS(type="text", text=t)

def llamada(nombre, entrada, ident="t1"):
    return NS(type="tool_use", id=ident, name=nombre, input=entrada)

class Simulado:
    """Devuelve respuestas guionizadas y guarda lo que se le pidió."""
    def __init__(self, *respuestas):
        self.respuestas, self.pedidos = list(respuestas), []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kw):
        self.pedidos.append({**kw, "messages": list(kw["messages"])})
        contenido = self.respuestas.pop(0)
        if isinstance(contenido, Exception):
            raise contenido
        fin = "tool_use" if any(b.type == "tool_use" for b in contenido) else "end_turn"
        return NS(content=contenido, stop_reason=fin)

def resultado(pedido):
    """Contenido del último tool_result enviado a la IA."""
    return json.loads(pedido["messages"][-1]["content"][0]["content"])

def test_apagado_por_omision(tmp_path):
    c = db.conectar(tmp_path / "x.db"); db.inicializar(c, "x")
    assert not ia.activa(c)
    with pytest.raises(ReglaError):
        ia.responder(c, ADMIN, "hola", "", [], cliente=Simulado())

def test_solo_admin_lo_activa(con):
    with pytest.raises(ReglaError) as e:
        ejecutar(con, PATIO, "seguridad.ia", {"activar": 1, "motivo": "x"})
    assert e.value.codigo == 403
    ejecutar(con, ADMIN, "seguridad.ia", {"activar": 0, "motivo": "x"})
    assert not ia.activa(con)

def test_consulta_un_carro_y_responde(con):
    cli = Simulado([llamada("buscar_carros", {"texto": "DEMO 1003"})], [texto("DEMO 1003 está en la vía R1.")])
    historia = []
    r = ia.responder(con, PATIO, "¿dónde está DEMO 1003?", "patio", historia, cliente=cli)
    assert r["texto"] == "DEMO 1003 está en la vía R1." and not r["propuestas"]
    assert "DEMO 1003" in resultado(cli.pedidos[1])["resultado"][0]
    # la historia solo crece: pregunta, llamada, resultado, respuesta
    assert [m["role"] for m in historia] == ["user", "assistant", "user", "assistant"]
    assert cli.pedidos[0]["model"] == "claude-opus-5-5" and cli.pedidos[0]["fallbacks"] == "default"
    fila = con.execute("SELECT * FROM bitacora ORDER BY id DESC LIMIT 1").fetchone()
    assert fila["accion"] == "ia_consulta" and "buscar_carros" in fila["detalle"] and cadena_integra(con)

def test_no_manda_columnas_de_personas(con):
    ejecutar(con, PATIO, "patio.programar", {"carro_id": 1, "destino_id": 3})
    ejecutar(con, ADMIN, "catalogos.nuevo_cliente", {"codigo": "HOT", "nombre": "HOTEL", "contacto": "Ana Pérez",
                                                     "telefono": "9990000000", "correo": "ana@hotel.demo"})
    mov = ia.consultar_pantalla(con, PATIO, "patio.movimientos", [])
    cli = ia.consultar_pantalla(con, ADMIN, "catalogos.cliente", [])
    todo = json.dumps([mov, cli], ensure_ascii=False)
    assert "Registró" not in todo and "Ana Pérez" not in todo and "ana@hotel.demo" not in todo
    assert "HOTEL" in todo and "id_registro" in todo

def test_pantallas_y_acciones_fuera_de_alcance(con):
    assert not any(k.split(".")[0] in ia.MODULOS_FUERA for k in ia.VISTAS_IA + ia.ACCIONES_IA)
    for fn, arg in ((ia.consultar_pantalla, "personal.personal"), (ia.ver_formulario, "personal.asignar"),
                    (ia.ver_formulario, "utilerias.restaurar"), (ia.ver_formulario, "seguridad.nuevo")):
        with pytest.raises(ReglaError):
            fn(con, ADMIN, arg, []) if fn is ia.consultar_pantalla else fn(con, ADMIN, arg)
    texto_sistema = ia._sistema()[0]["text"]
    assert "personal.personal" not in texto_sistema and "utilerias.restaurar" not in texto_sistema
    assert ia._sistema() == ia._sistema()           # fijo entre llamadas: aprovecha la caché

def test_herramienta_con_error_no_rompe(con):
    cli = Simulado([llamada("consultar_pantalla", {"vista": "personal.personal", "filtros": []})], [texto("No tengo acceso a eso.")])
    r = ia.responder(con, ADMIN, "¿quién descansa hoy?", "", [], cliente=cli)
    assert r["texto"] == "No tengo acceso a eso."
    enviado = cli.pedidos[1]["messages"][-1]["content"][0]
    assert enviado["is_error"] and "no está disponible" in enviado["content"]

def test_propone_liberar_retencion_sin_ejecutarla(con):
    ejecutar(con, PATIO, "retenciones.colocar", {"carro_id": 1, "tipo": "aduana", "motivo": "papeles"})
    ret = ia.consultar_pantalla(con, PATIO, "retenciones.activas", [])["filas"][0]["id_registro"]
    cli = Simulado([llamada("proponer_accion", {"accion": "retenciones.liberar", "explicacion": "Ya llegaron los papeles",
                                                "valores": [{"campo": "id", "valor": str(ret)}, {"campo": "nota", "valor": "Papeles en regla"}]})],
                   [texto("Te dejé el formulario listo.")])
    r = ia.responder(con, PATIO, "libera la retención de aduana", "", [], cliente=cli)
    assert r["propuestas"] == [{"accion": "retenciones.liberar", "titulo": "Liberar retención", "fijos": {"id": str(ret)},
                                "previos": {"nota": "Papeles en regla"}, "explicacion": "Ya llegaron los papeles"}]
    assert con.execute("SELECT liberada_en FROM retencion WHERE id=?", (ret,)).fetchone()[0] is None   # nada se ejecutó

def test_no_propone_lo_que_el_puesto_no_puede(con):
    cli = Simulado([llamada("proponer_accion", {"accion": "patio.programar", "explicacion": "x", "valores": []})], [texto("No puedes.")])
    ia.responder(con, CONSULTA, "mueve el carro", "", [], cliente=cli)
    assert "no puede" in resultado(cli.pedidos[1])["error"]

def test_error_de_conexion_da_mensaje_claro(con):
    import anthropic, httpx2
    falla = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    historia = []
    r = ia.responder(con, PATIO, "hola", "", historia, cliente=Simulado(falla))
    assert r["error"] and "internet" in r["texto"]
    assert [m["role"] for m in historia] == ["user"]      # la conversación sigue siendo válida

def test_limite_de_consultas(con, monkeypatch):
    monkeypatch.setattr(ia, "MAX_RONDAS", 2)
    cli = Simulado([llamada("buscar_carros", {"texto": "DEMO 1001"}, "a")], [llamada("buscar_carros", {"texto": "DEMO 1002"}, "b")])
    historia = []
    r = ia.responder(con, PATIO, "todo", "", historia, cliente=cli)
    assert "demasiadas" in r["texto"] and historia[-1]["role"] == "user"   # cada llamada tiene su resultado

def test_sin_saldo_da_mensaje_claro(con):
    import anthropic, httpx2
    pedido = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    resp = httpx2.Response(400, request=pedido)
    falla = anthropic.BadRequestError("Your credit balance is too low to access the Anthropic API.", response=resp, body=None)
    r = ia.responder(con, PATIO, "hola", "", [], cliente=Simulado(falla))
    assert r["error"] and "saldo" in r["texto"]
