"""v0.7: la regla de los dos deseos, los duelos Lotka-Volterra en vivo y
lazos que desaparecen al rechazarse."""
import sqlite3

import pytest

from ayni.app import create_app
from ayni.config import Config

H = {"X-Requested-With": "ayni"}


@pytest.fixture
def app(tmp_path):
    class C(Config):
        DATABASE = str(tmp_path / "t.db")
        MEDIA_DIR = str(tmp_path / "media")
        SCHEDULER = False
        DEMO = True
    a = create_app(C)
    a.config["TESTING"] = True
    return a


def user(app, name, capacity=None):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": name, "password": "secreto1", "barrio": "Barrio de prueba",
                                      "display_name": name.title(), "city": "Quito", "birth_year": 1990})
    assert r.status_code == 200, r.json
    if capacity is not None:
        db = sqlite3.connect(app.config["DATABASE"])
        db.execute("UPDATE users SET capacity=? WHERE username=?", (capacity, name))
        db.commit()
        db.close()
    return c


def par(c, offer, want, ocat="otros", wcat="otros", units=1):
    r = c.post("/api/listings", json={"kind": "offer", "category": ocat, "title": offer, "units": units,
                                      "pair": {"category": wcat, "title": want}}, headers=H)
    assert r.status_code == 200, r.json
    return r.json


def rnd(app):
    c = app.test_client()
    return c


def run(client):
    return client.post("/api/round", headers=H).json


def loops(c):
    return c.get("/api/loops?v=2").json


def receiving(c):
    """Títulos de lo que esta persona recibe en lazos visibles."""
    me = c.get("/api/me").json["id"]
    return sorted(e["want"]["title"] for l in loops(c)["loops"] for e in l["edges"] if e["receiver"] == me)


# ------------------------------------------------------------ regla de los dos deseos
def test_v013_sin_regla_de_los_dos_deseos(app, monkeypatch):
    """v0.13: se eliminó la «regla de los dos deseos»: cada deseo con par busca lazo por su cuenta."""
    monkeypatch.setattr("ayni.service.PAIR_RULE", False)
    juan = user(app, "juan")
    par(juan, "Clases de matemáticas", "un saco", "educacion", "ropa")
    par(juan, "Clases de física", "un almuerzo", "educacion", "alimentos")
    par(juan, "Clases de estadística", "calzar una muela", "educacion", "salud")
    par(juan, "Clases de salsa", "cuidar al perro", "educacion", "cuidados")
    for n, o, oc in (("pedro", "Chompa de lana", "ropa"), ("maria", "Almuerzo con pollo", "alimentos"),
                     ("diana", "Servicio odontológico", "salud"), ("silvia", "Cuidado de mascotas", "cuidados")):
        par(user(app, n), o, "algo que nadie ofrece todavía zzz", oc, "otros")
    run(juan)
    assert receiving(juan) == ["calzar una muela", "cuidar al perro", "un almuerzo", "un saco"]
    assert loops(juan)["waiting"] == []


# ------------------------------------------------------------ Lotka-Volterra, caso i
def test_several_waiting_then_offer_arrives_only_lv_winner_gets_lazo(app):
    y = user(app, "yolanda", capacity=15)
    z = user(app, "zoila", capacity=7)            # ha dado más: tiene prioridad
    for c in (y, z):
        par(c, "Clases de dibujo", "almuerzo con pollo", "arte", "alimentos")
    run(y)
    x = user(app, "ximena")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    run(x)
    assert receiving(z) == ["almuerzo con pollo"]
    assert receiving(y) == []                     # a quien perdió no le aparece el lazo
    dy = y.get("/api/transparency").json["duels"]
    dz = z.get("/api/transparency").json["duels"]
    assert dy[0]["won"] is False and dy[0]["other"] == "Zoila"
    assert dz[0]["won"] is True


# ------------------------------------------------------------ Lotka-Volterra, caso ii (retos en vivo)
def test_v013_sin_retos_en_vivo_el_lazo_propuesto_no_se_quita(app):
    """v0.13: ya no hay «desafío en vivo»: quien llega después no le quita el lazo propuesto a nadie;
    espera a que ese lazo se cumpla o se disuelva."""
    x = user(app, "ximena")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    y = user(app, "yolanda", capacity=15)
    par(y, "Clases de dibujo", "almuerzo con pollo", "arte", "alimentos")
    run(x)
    assert receiving(y) == ["almuerzo con pollo"]
    z = user(app, "zoila", capacity=6)                    # habría ganado el duelo LV
    par(z, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(x)
    assert receiving(y) == ["almuerzo con pollo"] and receiving(z) == []
    assert z.get("/api/transparency").json["duels"] == []


# ------------------------------------------------------------ rechazados
def test_rejected_lazo_disappears_for_both(app):
    a, b = user(app, "ana"), user(app, "beto")
    par(a, "Pan de masa madre", "clase de guitarra", "alimentos", "educacion")
    par(b, "Clase de guitarra", "pan", "educacion", "alimentos")
    run(a)
    lid = loops(a)["loops"][0]["id"]
    assert b.post(f"/api/loops/{lid}/respond", json={"accept": False}, headers=H).status_code == 200
    assert loops(a)["loops"] == [] and loops(b)["loops"] == []


# ------------------------------------------------------------ mensajes
def test_inbox_gathers_lazo_minga_and_direct(app):
    import time
    a, b = user(app, "ana"), user(app, "beto")
    par(a, "Pan de masa madre", "clase de guitarra", "alimentos", "educacion")
    par(b, "Clase de guitarra", "pan", "educacion", "alimentos")
    run(a)
    lid = loops(a)["loops"][0]["id"]
    for c in (a, b):
        c.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H)
    eid = loops(a)["loops"][0]["edges"][0]["id"]
    b.post(f"/api/edges/{eid}/messages", json={"body": "¿Nos vemos el sábado?"}, headers=H)
    m = a.post("/api/mingas", data={"kind": "propuesta", "type": "minga", "title": "Minga del huerto",
                                    "objective": "Sembrar habas en el huerto del barrio.", "place": "La Floresta",
                                    "audience": "Vecinas y vecinos", "starts": str(time.time() + 86400),
                                    "join_until": str(time.time() + 3600)}, headers=H, content_type="multipart/form-data").json
    b.post(f"/api/mingas/{m['id']}/join", headers=H)
    b.post(f"/api/mingas/{m['id']}/messages", json={"body": "Llevo palas"}, headers=H)
    bid = b.get("/api/me").json["id"]
    b2 = user(app, "carla")
    b2.post(f"/api/people/{a.get('/api/me').json['id']}/messages", json={"body": "Hola Ana"}, headers=H)
    box = a.get("/api/inbox").json
    assert {t["type"] for t in box} == {"lazo", "minga", "persona"}
    unread = {k: sum(t["unread"] for t in box if t["type"] == k) for k in ("lazo", "minga", "persona")}
    assert unread == {"lazo": 1, "minga": 1, "persona": 1}
    a.get(f"/api/edges/{eid}/messages")
    assert sum(t["unread"] for t in a.get("/api/inbox").json if t["type"] == "lazo") == 0
    assert bid


def test_no_minors_in_ayni(app):
    """v0.12: las personas menores de edad no pueden registrarse."""
    t = app.test_client()
    r = t.post("/api/register", json={"accept_terms": True, "username": "teo", "password": "secreto1", "barrio": "Solanda", "display_name": "Teo",
                                      "city": "Quito", "birth_year": 2010})
    assert r.status_code == 400 and "mayores de edad" in r.json["error"]
