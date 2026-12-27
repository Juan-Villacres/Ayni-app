import pytest

from ayni.app import create_app
from ayni.config import Config

H = {"X-Requested-With": "ayni"}


@pytest.fixture
def app(tmp_path):
    class C(Config):
        DATABASE = str(tmp_path / "t.db")
        SCHEDULER = False
        DEMO = True
        FULFILL_GRACE_DAYS = 0.0
    a = create_app(C)
    a.config["TESTING"] = True
    return a


def user(app, name, city="Quito"):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": name, "password": "secreto1", "barrio": "Barrio de prueba", "display_name": name.title(), "city": city, "birth_year": 1990})
    assert r.status_code == 200, r.json
    return c


def post(c, url, **kw):
    r = c.post(url, json=kw, headers=H)
    assert r.status_code == 200, r.json
    return r.json


def test_full_triangle_flow(app):
    a, b, cc = user(app, "ana"), user(app, "beto"), user(app, "carla")
    post(a, "/api/listings", kind="offer", category="ropa", title="Camisa de algodón talla M")
    post(a, "/api/listings", kind="want", category="salud", title="Calzar una muela")
    post(b, "/api/listings", kind="offer", category="educacion", title="2 horas de inglés", mode="virtual")
    post(b, "/api/listings", kind="want", category="ropa", title="Camisa")
    post(cc, "/api/listings", kind="offer", category="salud", title="Calzar una muela (odontóloga)")
    post(cc, "/api/listings", kind="want", category="educacion", title="Clases de inglés")

    res = post(a, "/api/round")
    # v0.13: el círculo de tres se cierra como tres lazos de dos personas
    assert res["lazos"] == 0 and res["directos"] == 3

    loops = a.get("/api/loops").json
    assert len(loops) == 2 and all(l["status"] == "propuesto" and len(l["members"]) == 2 for l in loops)
    lids = {l["id"] for c in (a, b, cc) for l in c.get("/api/loops").json}
    assert len(lids) == 3
    for c in (a, b, cc):
        for l in c.get("/api/loops").json:
            post(c, f"/api/loops/{l['id']}/respond", accept=True)
    assert all(a.get(f"/api/loops/{l}").json["status"] == "acordado" for l in lids if a.get(f"/api/loops/{l}").status_code == 200)

    # cada receptor ve su código y se lo dicta a quien le entrega; quien entrega lo registra
    codes = {}
    for c in (a, b, cc):
        for l in c.get("/api/loops").json:
            lp = c.get(f"/api/loops/{l['id']}").json
            for e in lp["edges"]:
                if e["mine"] == "receive":
                    assert len(e["code"]) == 4
                    codes[e["id"]] = e["code"]
    for c in (a, b, cc):
        for l in c.get("/api/loops").json:
            lp = c.get(f"/api/loops/{l['id']}").json
            for give in [e for e in lp["edges"] if e["mine"] == "give"]:
                assert give["code"] is None                       # quien da no ve el código
                post(c, f"/api/edges/{give['id']}/fulfill", code=codes[give["id"]])
    for c in (a, b, cc):
        assert all(l["status"] == "completado" for l in c.get("/api/loops").json)
    # en un ciclo cerrado todas dan 1 y reciben 1: la capacidad no cambia
    for c in (a, b, cc):
        me = c.get("/api/me").json
        assert me["capacity"] == 10 and me["given"] == 1 and me["received"] == 1


def test_reject_restores_and_blocks(app):
    a, b = user(app, "ana"), user(app, "beto")
    post(a, "/api/listings", kind="offer", category="agro", title="Semillas de maíz")
    post(a, "/api/listings", kind="want", category="arte", title="Clase de guitarra")
    post(b, "/api/listings", kind="offer", category="arte", title="Clase de guitarra", mode="virtual")
    post(b, "/api/listings", kind="want", category="agro", title="Semillas maíz")
    assert post(a, "/api/round")["lazos"] == 1
    lid = a.get("/api/loops").json[0]["id"]
    post(b, f"/api/loops/{lid}/respond", accept=False)
    assert a.get(f"/api/loops/{lid}").json["status"] == "rechazado"
    assert all(l["units_left"] == 1 for l in a.get("/api/listings").json)
    # no se vuelve a proponer la misma pareja
    assert post(a, "/api/round")["lazos"] == 0


def test_dispute_goes_to_lower_capacity_and_is_explained(app):
    a, b, c = user(app, "ana"), user(app, "beto"), user(app, "carla")
    post(a, "/api/listings", kind="offer", category="alimentos", title="Pan casero")
    post(a, "/api/listings", kind="want", category="arte", title="Afinar un charango")   # el par de ana
    for x in (b, c):
        post(x, "/api/listings", kind="want", category="alimentos", title="pan")
        post(x, "/api/listings", kind="offer", category="otros", title="Algo")
    # simular que beto ya recibió mucho (capacidad alta)
    import sqlite3
    con = sqlite3.connect(app.config["DATABASE"])
    con.execute("UPDATE users SET capacity=18 WHERE username='beto'")
    con.commit()
    con.close()
    res = post(a, "/api/round")
    assert res["disputas"] == 1 and res["directos"] == 1
    lc = c.get("/api/loops").json
    assert lc and lc[0]["why"] and lc[0]["why"][0]["won"]
    assert b.get("/api/loops").json == []
    t = b.get("/api/transparency").json
    assert t["duels"] and not t["duels"][0]["won"]


def test_csrf_header_required(app):
    a = user(app, "ana")
    r = a.post("/api/listings", json={"kind": "offer", "category": "otros", "title": "xxx"})
    assert r.status_code == 403


def test_close_cycle_jubilee_and_bonus(app):
    import sqlite3
    from ayni import db, service
    from ayni.config import Config
    test_full_triangle_flow(app)
    con = db.connect(app.config["DATABASE"])
    con.execute("UPDATE users SET capacity=16 WHERE username='ana'")
    # ana esperó mucho para recibir y poco para dar => tiempo relativo > 1
    con.execute("UPDATE edges SET wait_receive=100, wait_give=10")
    # v0.13: al llegar al mínimo de la varianza Ayni no toca capacidades ni bonos: solo avisa al admin
    con.execute("UPDATE users SET is_admin=1 WHERE username='beto'")
    service.close_cycle(con, Config)
    con.commit()
    ana = con.execute("SELECT capacity, bonus FROM users WHERE username='ana'").fetchone()
    assert ana["capacity"] == 16 and ana["bonus"] == 0
    assert con.execute("SELECT COUNT(*) c FROM econ_cycles WHERE ended IS NULL").fetchone()["c"] == 1
    beto = con.execute("SELECT id FROM users WHERE username='beto'").fetchone()["id"]
    assert con.execute("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND body LIKE '%mínimo%'", (beto,)).fetchone()["c"] == 1
    # si el admin activa los bonos en una actualización, vuelve el jubileo con bono
    class On(Config):
        BONUS_ON = True
    service.close_cycle(con, On)
    con.commit()
    ana = con.execute("SELECT capacity, bonus FROM users WHERE username='ana'").fetchone()
    assert ana["capacity"] == 13          # 10 + (16-10)*(1-0.5)
