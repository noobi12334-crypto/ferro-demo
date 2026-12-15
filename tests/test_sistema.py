import json, threading, urllib.error, urllib.request
import pytest

from app import db, edi, nucleo
from app.main import crear_servidor     # registra todas las vistas y acciones
from app.nucleo import ACCIONES, VISTAS, ReglaError, ejecutar

CLAVE = "Prueba-Segura-1"
db.ITERACIONES = 1000          # solo en pruebas, para que corran rápido
ADMIN = {"nombre": "admin", "rol": "admin"}
MESA = {"nombre": "mesa", "rol": "mesa_carros"}
PATIO = {"nombre": "patio", "rol": "jefe_patio"}
CONSULTA = {"nombre": "consulta", "rol": "consulta"}

@pytest.fixture
def con(tmp_path):
    c = db.conectar(tmp_path / "t.db")
    db.inicializar(c, CLAVE)
    yield c
    c.close()

def uno(con, sql, *a):
    return con.execute(sql, a).fetchone()

def cid(con, numero):
    return uno(con, "SELECT id FROM carro WHERE numero=?", numero)["id"]

def via(con, codigo):
    return uno(con, "SELECT id FROM via WHERE codigo=?", codigo)["id"]

def ident(con, tabla, codigo):
    return uno(con, f"SELECT id FROM {tabla} WHERE codigo=?", codigo)["id"]

def datos_guia(con, inicial, numero, **extra):
    return {"inicial": inicial, "numero_carro": numero, "cargado": 1, "remitente_id": ident(con, "cliente", "CEM"),
            "consignatario_id": ident(con, "cliente", "GRA"), "pagador_id": ident(con, "cliente", "CEM"),
            "origen_id": ident(con, "estacion", "POX"), "destino_id": ident(con, "estacion", "CUN"), "stcc": "9900001",
            "peso_kg": 50000, "ruta": "FDEM-SOCD", **extra}

def mensaje_418(control="000000077", se=None, fecha="20260110", estado="L"):
    cuerpo = ["ST*418*770001", "BAX*900003*T*139*" + fecha + "*1500*TREN DEMO*900001", "W1*CUT",
              "W2*SOCD*5001*9900002*RR*" + estado + "*60********1*C113", "W3*5001*20260110*GRANOS*CANCUN*QR",
              "W4*REMITE*SOCD*10003*ENLACE*CA", "W5*SOCD*ENL*FDEM"]
    n = se or len(cuerpo) + 1
    return "~".join([f"ISA*00*          *00*          *ZZ*SOCD           *ZZ*FDEM           *260110*1200*^*00803*{control}*0*T*>",
                     "GS*IC*SOCD*FDEM*20260110*1200*77*X*008030", *cuerpo, f"SE*{n}*770001", "GE*1*77", f"IEA*1*{control}"]) + "~"

# ------------------------------------------------------------- patio y permisos
def test_programar_no_mueve_y_confirmar_si(con):
    c = cid(con, "1001"); origen = uno(con, "SELECT via_id FROM carro WHERE id=?", c)["via_id"]
    ejecutar(con, MESA, "patio.programar", {"carro_id": c, "destino_id": via(con, "C2")})
    assert uno(con, "SELECT via_id FROM carro WHERE id=?", c)["via_id"] == origen
    m = uno(con, "SELECT id FROM movimiento WHERE estado='programado'")["id"]
    with pytest.raises(ReglaError):
        ejecutar(con, MESA, "patio.confirmar", {"id": m})
    ejecutar(con, PATIO, "patio.confirmar", {"id": m})
    assert uno(con, "SELECT via_id FROM carro WHERE id=?", c)["via_id"] == via(con, "C2")

def test_consulta_no_puede_modificar(con):
    for clave, a in ACCIONES.items():
        if a["permiso"] != "ver":
            with pytest.raises(ReglaError) as e:
                ejecutar(con, CONSULTA, clave, {})
            assert e.value.codigo == 403, clave

def test_todas_las_vistas_responden(con):
    for clave, v in VISTAS.items():
        r = v["fn"](con, {})
        assert isinstance(r, (list, dict)), clave

def test_retencion_impide_formar_tren(con):
    for n in ("1001", "1002"):
        ejecutar(con, PATIO, "retenciones.colocar", {"carro_id": cid(con, n), "tipo": "aduana", "motivo": "prueba"})
    r = ejecutar(con, MESA, "trenes.formar", {"identificacion": "T1", "ferrocarril": "SOCD", "via_id": via(con, "R1")})
    assert "Fuera" in r["mensaje"]
    assert uno(con, "SELECT COUNT(*) n FROM tren_carro")["n"] == 5

def test_entrega_saca_carros_y_genera_418(con):
    ejecutar(con, MESA, "trenes.formar", {"identificacion": "T1", "ferrocarril": "SOCD", "via_id": via(con, "R2")})
    t = uno(con, "SELECT id FROM tren")["id"]
    r = ejecutar(con, ADMIN, "edi.generar_418", {"id": t})
    m = uno(con, "SELECT * FROM mensaje_edi WHERE id=?", r["ir"])
    a = edi.analizar(m["original"])
    assert edi.graves(a) == 0, edi.todos(a)
    ejecutar(con, PATIO, "trenes.despachar", {"id": t})
    assert uno(con, "SELECT COUNT(*) n FROM carro WHERE via_id=?", via(con, "R2"))["n"] == 0

# ------------------------------------------------------------- guías y EDI
def test_guia_incompleta_no_se_emite(con):
    ejecutar(con, MESA, "guias.nueva", {"inicial": "DEMO", "numero_carro": "1004", "cargado": 1})
    g = uno(con, "SELECT id FROM guia ORDER BY id DESC LIMIT 1")["id"]
    with pytest.raises(ReglaError, match="Falta"):
        ejecutar(con, MESA, "guias.emitir", {"id": g})

def test_doble_facturacion(con):
    ejecutar(con, MESA, "guias.nueva", datos_guia(con, "DEMO", "1002"))     # 1002 ya tiene guía vigente
    g = uno(con, "SELECT * FROM guia ORDER BY id DESC LIMIT 1")
    assert "doble facturación" in g["errores"]

def test_guia_genera_417_sin_errores(con):
    ejecutar(con, MESA, "guias.nueva", datos_guia(con, "SOCD", "9001", sello="12345"))
    g = uno(con, "SELECT id FROM guia ORDER BY id DESC LIMIT 1")["id"]
    ejecutar(con, MESA, "guias.emitir", {"id": g})
    r = ejecutar(con, ADMIN, "edi.generar_417", {"id": g})
    a = edi.analizar(uno(con, "SELECT original FROM mensaje_edi WHERE id=?", r["ir"])["original"])
    assert edi.graves(a) == 0, edi.todos(a)
    n7 = next(s for s in a["transacciones"][0]["segmentos"] if s[0] == "N7")
    assert n7[1:3] == ["SOCD", "9001"] and n7[11] == "RR"

def test_recibir_418_crea_consist_y_recibirlo(con):
    r = ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418()})
    assert "Consist anticipado" in r["mensaje"], r
    t = uno(con, "SELECT id FROM tren WHERE estado='anticipado'")["id"]
    with pytest.raises(ReglaError, match="longitud"):
        ejecutar(con, PATIO, "trenes.recibir", {"id": t, "via_id": via(con, "IC")})
    ejecutar(con, PATIO, "trenes.recibir", {"id": t, "via_id": via(con, "IC"), "longitud_m": 18})
    c = uno(con, "SELECT * FROM carro WHERE inicial='SOCD' AND numero='5001'")
    assert c["en_linea"] == 1
    assert uno(con, "SELECT COUNT(*) n FROM retencion WHERE carro_id=? AND tipo='sin_guia'", c["id"])["n"] == 1

def test_vacio_con_flete_no_cuenta_como_cargado(con):
    ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418(estado="W")})
    assert uno(con, "SELECT cargado FROM tren_carro")["cargado"] == 0

def test_errores_no_se_procesan_y_duplicado(con):
    r = ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418(se=40)})
    assert "con errores" in r["mensaje"]
    assert uno(con, "SELECT COUNT(*) n FROM tren")["n"] == 0
    r = ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418(se=40)})
    assert "duplicado" in r["mensaje"]

def test_fecha_invalida_se_detecta(con):
    a = edi.analizar(mensaje_418(fecha="202601100"))
    assert any(e["codigo"] == "BAX04" for e in edi.todos(a))

def test_997_actualiza_saliente(con):
    ejecutar(con, MESA, "trenes.formar", {"identificacion": "T1", "ferrocarril": "SOCD", "via_id": via(con, "R2")})
    r = ejecutar(con, ADMIN, "edi.generar_418", {"id": uno(con, "SELECT id FROM tren")["id"]})
    saliente = uno(con, "SELECT * FROM mensaje_edi WHERE id=?", r["ir"])
    a = edi.analizar(saliente["original"])
    a["errores"] = []
    acuse = edi.generar_997(a, 5555)        # lo que respondería el socio
    assert saliente["estado"] == "pendiente_autorizacion"
    ejecutar(con, ADMIN, "edi.autorizar", {"id": saliente["id"]})
    ejecutar(con, ADMIN, "edi.marcar_enviado", {"id": saliente["id"], "canal": "VAN folio 1"})
    ejecutar(con, ADMIN, "edi.recibir", {"mensaje": acuse})
    assert uno(con, "SELECT estado FROM mensaje_edi WHERE id=?", saliente["id"])["estado"] == "aceptado"

def test_417_entrante_completa_guia_y_aplica_regla(con):
    ejecutar(con, MESA, "guias.nueva", datos_guia(con, "SOCD", "9001"))
    g = uno(con, "SELECT id FROM guia ORDER BY id DESC LIMIT 1")["id"]
    ejecutar(con, MESA, "guias.emitir", {"id": g})
    r = ejecutar(con, ADMIN, "edi.generar_417", {"id": g})
    texto = uno(con, "SELECT original FROM mensaje_edi WHERE id=?", r["ir"])["original"]
    con.execute("DELETE FROM guia WHERE id=?", (g,))
    r = ejecutar(con, ADMIN, "edi.recibir", {"mensaje": texto.replace("*FDEM*", "*SOCD*", 1)})
    nueva = uno(con, "SELECT * FROM guia WHERE origen_captura='edi'")
    assert nueva["consignatario_id"] == ident(con, "cliente", "GRA")
    assert nueva["block_to"] == "CUN"           # regla de EDI entrante para el cemento de demostración

def test_guia_edi_incompleta_no_queda_vigente_hasta_completarse(con):
    ejecutar(con, ADMIN, "edi.recibir", {"mensaje": mensaje_418()})
    t = uno(con, "SELECT id FROM tren")["id"]
    ejecutar(con, MESA, "guias.nueva", {"inicial": "SOCD", "numero_carro": "5001", "cargado": 1})
    con.execute("UPDATE guia SET estado='recibida_edi' WHERE numero_carro='5001'")
    ejecutar(con, PATIO, "trenes.recibir", {"id": t, "via_id": via(con, "IC"), "longitud_m": 18})
    g = uno(con, "SELECT * FROM guia WHERE numero_carro='5001'")
    assert g["estado"] == "recibida_edi"
    assert uno(con, "SELECT COUNT(*) n FROM retencion WHERE tipo='edi' AND liberada_en IS NULL")["n"] == 1
    d = datos_guia(con, "SOCD", "5001")
    ejecutar(con, MESA, "guias.editar", {"id": g["id"], **d})
    assert uno(con, "SELECT estado FROM guia WHERE id=?", g["id"])["estado"] == "activa"
    assert uno(con, "SELECT COUNT(*) n FROM retencion WHERE tipo='edi' AND liberada_en IS NULL")["n"] == 0

def test_retencion_de_seguridad_solo_la_libera_quien_confirma(con):
    ejecutar(con, MESA, "retenciones.colocar", {"carro_id": cid(con, "1001"), "tipo": "peligroso", "motivo": "x"})
    r = uno(con, "SELECT id FROM retencion")["id"]
    with pytest.raises(ReglaError) as e:
        ejecutar(con, MESA, "retenciones.liberar", {"id": r, "nota": "x"})
    assert e.value.codigo == 403
    ejecutar(con, PATIO, "retenciones.liberar", {"id": r, "nota": "revisado"})

# ------------------------------------------------------------- intermodal, pedidos, demoras, tarifas
def test_intermodal_sin_documentos_no_sale(con):
    ejecutar(con, ADMIN, "intermodal.entrada", {"inicial": "DEMU", "numero": "900", "clase": "contenedor", "cargado": 1,
             "estacion_id": ident(con, "estacion", "POX"), "lugar": "C-1"})
    u = uno(con, "SELECT id FROM unidad WHERE numero='900'")["id"]
    with pytest.raises(ReglaError, match="Falta"):
        ejecutar(con, ADMIN, "intermodal.salida", {"id": u, "transportista": "x"})
    plataforma = uno(con, "SELECT id FROM carro WHERE tipo='plataforma' AND via_id=?", via(con, "RMP"))["id"]
    with pytest.raises(ReglaError):
        ejecutar(con, ADMIN, "intermodal.rampa", {"id": u, "carro_id": plataforma})
    ejecutar(con, ADMIN, "intermodal.documentar", {"id": u, "remitente": "A", "consignatario": "B", "origen": "X YU", "destino": "Y QR",
             "stcc": "9900003", "ruta": "FDEM", "plan": "COFC"})
    ejecutar(con, ADMIN, "intermodal.rampa", {"id": u, "carro_id": plataforma})
    ejecutar(con, ADMIN, "intermodal.desrampa", {"id": u, "lugar": "C-2"})
    ejecutar(con, ADMIN, "intermodal.salida", {"id": u, "transportista": "x"})

def test_pedido_asigna_solo_vacios_sanos(con):
    ejecutar(con, ADMIN, "pedidos.nuevo", {"cliente_id": ident(con, "cliente", "GRA"), "tipo": "tolva", "cantidad": 5, "fecha_requerida": "2030-01-01"})
    p = uno(con, "SELECT id FROM pedido")["id"]
    ejecutar(con, ADMIN, "pedidos.asignar_auto", {"id": p})
    malos = uno(con, """SELECT COUNT(*) n FROM pedido_carro x JOIN carro c ON c.id=x.carro_id WHERE c.cargado=1 OR c.mal_orden=1""")["n"]
    assert malos == 0

def test_demora_y_cargo_sin_duplicar(con):
    c = cid(con, uno(con, "SELECT numero FROM carro WHERE via_id=?", via(con, "CD"))["numero"])
    ejecutar(con, MESA, "patio.liberacion", {"id": c})
    r = ejecutar(con, ADMIN, "cobros.generar_demoras", {})
    assert r["mensaje"].startswith("1 ")
    assert ejecutar(con, ADMIN, "cobros.generar_demoras", {})["mensaje"].startswith("0 ")
    assert uno(con, "SELECT importe FROM cargo_aplicado")["importe"] == 3000     # 5 días - 2 libres

def test_tarifa_no_publica_traslape(con):
    base = {"scac": "FDEM", "desde": "2026-01-01", "hasta": "2030-12-31", "origen_id": ident(con, "estacion", "POX"),
            "destino_id": ident(con, "estacion", "CUN"), "stcc_desde": "9900001", "stcc_hasta": "9900001", "importe": 100, "moneda": "MXN", "unidad": "carro"}
    for ref in ("A", "B"):
        ejecutar(con, ADMIN, "tarifas.nueva", {**base, "referencia": ref})
    ids = [r["id"] for r in con.execute("SELECT id FROM tarifa ORDER BY id")]
    ejecutar(con, ADMIN, "tarifas.publicar", {"id": ids[0]})
    with pytest.raises(ReglaError, match="traslapa"):
        ejecutar(con, ADMIN, "tarifas.publicar", {"id": ids[1]})
    r = ejecutar(con, CONSULTA, "tarifas.consultar", {"origen_id": base["origen_id"], "destino_id": base["destino_id"], "stcc": "9900001"})
    assert "100.00 MXN" in r["mensaje"]

# ------------------------------------------------------------- catálogos, utilerías, auditoría
def test_importar_csv_todo_o_nada(con):
    bien = "codigo;nombre;estado\nAAA;Estación A;YU\nBBB;Estación B;QR"
    assert "2 nuevos" in ejecutar(con, ADMIN, "catalogos.importar_estacion", {"mensaje": bien})["mensaje"]
    mal = "codigo;nombre\nCCC;Estación C\n;sin código"
    with pytest.raises(ReglaError, match="Renglón 3"):
        ejecutar(con, ADMIN, "catalogos.importar_estacion", {"mensaje": mal})
    assert uno(con, "SELECT COUNT(*) n FROM estacion WHERE codigo='CCC'")["n"] == 0

def test_no_se_borra_catalogo_en_uso(con):
    with pytest.raises(ReglaError, match="en uso"):
        ejecutar(con, ADMIN, "catalogos.eliminar_estacion", {"id": ident(con, "estacion", "POX"), "motivo": "x"})

def test_correccion_de_equipo_queda_registrada(con):
    ejecutar(con, ADMIN, "utilerias.corregir_equipo", {"carro_id": cid(con, "1002"), "inicial": "DEMX", "numero": "1002", "alcance": "historial", "motivo": "captura"})
    assert uno(con, "SELECT COUNT(*) n FROM guia WHERE inicial='DEMX'")["n"] == 1
    assert uno(con, "SELECT COUNT(*) n FROM borrado")["n"] == 1

def test_bitacora_detecta_alteracion(con):
    ejecutar(con, MESA, "patio.simular", {"carro_id": cid(con, "1001"), "destino_id": via(con, "C1")})
    assert nucleo.cadena_integra(con)
    con.execute("UPDATE bitacora SET usuario='otro' WHERE id=2")
    assert not nucleo.cadena_integra(con)

def test_accion_fallida_no_deja_cambios(con):
    antes = uno(con, "SELECT COUNT(*) n FROM bitacora")["n"]
    with pytest.raises(ReglaError):
        ejecutar(con, ADMIN, "trenes.formar", {"identificacion": "T", "ferrocarril": "SOCD", "via_id": 999})
    assert uno(con, "SELECT COUNT(*) n FROM bitacora")["n"] == antes

# ------------------------------------------------------------- servidor HTTP
@pytest.fixture
def servidor(tmp_path):
    srv = crear_servidor(tmp_path / "h.db", CLAVE, puerto=0)
    h = threading.Thread(target=srv.serve_forever, daemon=True); h.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close(); h.join(5)

def pedir(url, cuerpo=None, cookie=None, tipo="application/json"):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                 headers={"Content-Type": tipo, **({"Cookie": cookie} if cookie else {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.headers, r.read().decode("utf-8-sig")
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode()

def test_http_sesion_permisos_y_csv(servidor):
    assert pedir(servidor + "/api/menu")[0] == 401
    assert pedir(servidor + "/api/entrar", {"usuario": "admin", "clave": "mala"})[0] == 401
    assert pedir(servidor + "/api/entrar", {"usuario": "admin", "clave": CLAVE}, tipo="text/plain")[0] == 415
    estado, cab, _ = pedir(servidor + "/api/entrar", {"usuario": "consulta", "clave": CLAVE})
    cookie = cab["set-cookie"].split(";")[0]
    assert estado == 200 and "HttpOnly" in cab["set-cookie"]
    estado, _, texto = pedir(servidor + "/api/menu", cookie=cookie)
    mods = [m["id"] for m in json.loads(texto)["modulos"]]
    assert "patio" in mods and "utilerias" not in mods and "seguridad" not in mods
    assert pedir(servidor + "/api/accion/patio.programar", {}, cookie)[0] == 403
    assert pedir(servidor + "/api/vista/seguridad.bitacora", cookie=cookie)[0] == 403
    estado, cab, texto = pedir(servidor + "/api/vista/reportes.vias?estacion=1&formato=csv", cookie=cookie)
    assert estado == 200 and "attachment" in cab["content-disposition"] and texto.splitlines()[0].startswith("Estación")
    assert len(texto.splitlines()) > 3

def test_http_cada_vista_y_formulario(servidor):
    _, cab, _ = pedir(servidor + "/api/entrar", {"usuario": "admin", "clave": CLAVE})
    cookie = cab["set-cookie"].split(";")[0]
    for clave in VISTAS:
        estado, _, texto = pedir(f"{servidor}/api/vista/{clave}", cookie=cookie)
        assert estado == 200, (clave, texto)
    for clave in ACCIONES:
        estado, _, texto = pedir(f"{servidor}/api/formulario/{clave}", cookie=cookie)
        assert estado == 200, (clave, texto)

def test_http_rechaza_otra_direccion_y_archivos_ajenos(servidor):
    req = urllib.request.Request(servidor + "/", headers={"Host": "sitio-ajeno.example"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 403
    for ruta in ("/app/db.py", "/..%2fapp%2fdb.py", "/ferro2.db", "/iniciar.py"):
        assert pedir(servidor + ruta)[0] == 404, ruta
    assert pedir(servidor + "/")[0] == 200 and pedir(servidor + "/app.js")[0] == 200

def test_telefono_no_entra_con_la_contrasena_inicial(tmp_path):
    from app.main import Aplicacion
    app = Aplicacion(tmp_path / "r.db", CLAVE)
    def entrar(clave, remoto):
        cuerpo = json.dumps({"usuario": "patio", "clave": clave}).encode()
        cab = {"Content-Type": "application/json", "Content-Length": str(len(cuerpo))}
        return app.atender("POST", "/api/entrar", cab, lambda n: cuerpo, remoto=remoto).estado
    assert entrar(CLAVE, False) == 200
    assert entrar(CLAVE, True) == 403
    con = db.conectar(tmp_path / "r.db")
    r = con.execute("SELECT sal FROM usuario WHERE nombre='patio'").fetchone()
    con.execute("UPDATE usuario SET hash=? WHERE nombre='patio'", (db.hash_clave("Otra-Clave-2026", r["sal"]),))
    con.commit(); con.close()
    assert entrar("Otra-Clave-2026", True) == 200

@pytest.mark.parametrize("red,host,esperado", [
    (False, "192.168.1.20", 403), (True, "192.168.1.20", 200), (True, "sitio-ajeno.example", 403), (True, "8.8.8.8", 403)])
def test_direcciones_permitidas(tmp_path, red, host, esperado):
    srv = crear_servidor(tmp_path / "h.db", CLAVE, puerto=0, red=red)
    h = threading.Thread(target=srv.serve_forever, daemon=True); h.start()
    puerto = srv.server_address[1]
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{puerto}/manifest.json", headers={"Host": f"{host}:{puerto}"})
        try:
            estado = urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            estado = e.code
        assert estado == esperado
    finally:
        srv.shutdown(); srv.server_close(); h.join(5)
