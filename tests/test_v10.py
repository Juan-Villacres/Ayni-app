"""v0.10: quien pide tiene el código (intercambios y delivery), navegación con
Google Maps para quien reparte, mensajes para coordinar y buscador de calles."""
from urllib.parse import parse_qs, urlparse

from ayni import calles
from tests.test_v07 import H, app, loops, par, run, user  # noqa: F401
from tests.test_v08 import acordar, code_of


def test_en_un_intercambio_quien_recibe_tiene_el_codigo_y_quien_da_lo_registra(app):
    x = user(app, "xavier")                       # da
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")                        # recibe (pidió el almuerzo)
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    l = loops(w)["loops"][0]
    acordar(l["id"], x, w)
    eid = next(e["id"] for e in l["edges"] if e["offer"]["title"] == "Almuerzo con pollo")
    assert code_of(w, eid) and len(code_of(w, eid)) == 4     # quien recibe ve el código
    assert code_of(x, eid) is None                            # quien da no lo ve
    assert x.post(f"/api/edges/{eid}/fulfill", json={"code": "0000" if code_of(w, eid) != "0000" else "1111"},
                  headers=H).status_code >= 400
    assert w.post(f"/api/edges/{eid}/fulfill", json={"code": code_of(w, eid)}, headers=H).status_code >= 400
    assert x.post(f"/api/edges/{eid}/fulfill", json={"code": code_of(w, eid)}, headers=H).status_code == 200


def _pedir(y):
    r = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                      "pair": {"category": "entregas", "title": "Delivery de un paquete"},
                                      "delivery": {"item": "Un paquete",
                                                   "pickup": {"lat": -0.2092, "lon": -78.4851, "addr": "Madrid y Andalucía"},
                                                   "drop": {"lat": -0.2012, "lon": -78.4294, "addr": "Pampite y Orellana"}}},
               headers=H)
    assert r.status_code == 200, r.json
    return y.get("/api/deliveries").json["mine"][0]["id"]


def test_delivery_codigo_de_quien_pide_navegacion_y_mensajes(app):
    y = user(app, "yolanda")
    w = user(app, "walter")
    par(w, "Delivery en moto por todo Quito", "una planta zzz", "entregas", "otros")
    did = _pedir(y)
    def mine(c):
        j = c.get("/api/deliveries").json
        return next(d for d in j["mine"] + j["driving"] if d["id"] == did)
    assert "code" not in mine(y) and mine(y)["contacts"] == []          # aún nadie lo toma
    job = w.get("/api/deliveries").json["jobs"][0]
    assert "nav_url" not in job and job["contacts"] == []               # disponible: sin ruta ni contacto
    w.post(f"/api/deliveries/{did}/accept", json={"minutes": 20}, headers=H)
    dy, dw = mine(y), mine(w)
    assert dy["code"] and "Walter" in dy["code_hint"]                   # quien pide ya tiene el código
    assert "code" not in dw                                             # quien reparte no
    assert [p["name"] for p in dy["contacts"]] == ["Walter"]
    assert [p["name"] for p in dw["contacts"]] == ["Yolanda"]
    # al tomarlo: desde el GPS, parada en la recogida, destino la entrega
    u = urlparse(dw["nav_url"]); q = parse_qs(u.query)
    assert u.netloc == "www.google.com" and u.path == "/maps/dir/"
    assert q["destination"] == ["-0.201200,-78.429400"] and q["waypoints"] == ["-0.209200,-78.485100"]
    assert q["travelmode"] == ["two-wheeler"] and q["dir_action"] == ["navigate"] and "origin" not in q
    # después de «Recogí»: solo hasta la entrega
    w.post(f"/api/deliveries/{did}/picked", headers=H)
    q = parse_qs(urlparse(mine(w)["nav_url"]).query)
    assert "waypoints" not in q and q["destination"] == ["-0.201200,-78.429400"]
    w.post(f"/api/deliveries/{did}/delivered", headers=H)
    assert "nav_url" not in mine(w) or mine(w)["nav_url"] is None
    assert w.post(f"/api/deliveries/{did}/code", json={"code": mine(y)["code"]}, headers=H).json["status"] == "cumplido"


def test_buscador_de_calles_y_esquinas(app):
    c = user(app, "ana")
    r = c.get("/api/calles?q=amazonsa&lat=-0.18&lon=-78.48").json      # con error de tipeo
    assert any("Amazonas" in s["name"] for s in r)
    r = c.get("/api/calles?q=av 6 de dic").json
    assert any("6 de Diciembre" in s["name"] for s in r)
    e = c.get("/api/esquina?a=Madrid&b=Andalucía&lat=-0.21&lon=-78.48").json
    assert e["lat"] and abs(e["lat"] + 0.209) < 0.01 and abs(e["lon"] + 78.483) < 0.01
    assert c.get("/api/esquina?a=Madrid&b=Calle que no existe xyz").json["lat"] is None
    assert calles.esquina("Amazonas", "Naciones Unidas", (-0.176, -78.484)) is not None


def test_categorias():
    from ayni.app import CATEGORIES
    labels = dict((k, l) for k, l, _ in CATEGORIES)
    assert labels["ropa"] == "Ropa, accesorios y calzado"
