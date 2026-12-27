import datetime
import sqlite3

import pytest

from ayni.app import create_app
from ayni.config import Config

H = {"X-Requested-With": "ayni"}
YEAR = datetime.date.today().year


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


def user(app, name, interests="", skills="", birth=1990):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": name, "password": "secreto1", "barrio": "Barrio de prueba", "display_name": name.title(),
                                      "city": "Quito", "birth_year": birth, "interests": interests, "skills": skills})
    assert r.status_code == 200, r.json
    return c


def offer(c, cat, title, pair=None, **kw):
    """Publica una oferta; con pair=(categoría, título) la publica junto con su deseo."""
    body = {"kind": "offer", "category": cat, "title": title, **kw}
    if pair:
        body["pair"] = {"category": pair[0], "title": pair[1]}
    return c.post("/api/listings", json=body, headers=H).json


def want(c, cat, title):
    return c.post("/api/listings", json={"kind": "want", "category": cat, "title": title}, headers=H).json


def test_registration_requires_age(app):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": "x", "password": "secreto1"})
    assert r.status_code == 400
    r = c.post("/api/register", json={"accept_terms": True, "username": "nina", "password": "secreto1", "barrio": "Solanda", "birth_year": YEAR - 12})
    assert r.status_code == 400 and "18" in r.json["error"]
    # v0.12: Ayni es solo para personas mayores de edad
    r = c.post("/api/register", json={"accept_terms": True, "username": "teen", "password": "secreto1", "barrio": "Solanda", "birth_year": YEAR - 17})
    assert r.status_code == 400 and "mayores de edad" in r.json["error"]
    me = user(app, "adulta", birth=YEAR - 19).get("/api/me").json
    assert me["is_minor"] is False


def test_profile_fields_and_filter(app):
    a = user(app, "ana", interests=["música", "fanzines"], skills="serigrafía, ilustración")
    me = a.get("/api/me").json
    assert "fanzines" in me["interests"] and "serigrafía" in me["skills"]
    assert a.patch("/api/me", json={"skills": "vendo marihuana"}, headers=H).status_code == 422


def test_feria_orders_by_affinity(app, monkeypatch):
    monkeypatch.setattr("ayni.service.PAIR_RULE", False)      # escenario grande con una sola persona
    ana = user(app, "ana", interests="música, fanzines")
    otros = user(app, "otros")
    offer(otros, "hogar", "Silla de madera", pair=("hogar", "Una maceta de barro"))
    offer(otros, "arte", "Taller de encuadernación y autoedición", pair=("hogar", "Una maceta de barro"))
    offer(otros, "educacion", "Clase de charango", pair=("hogar", "Una maceta de barro"))
    offer(otros, "salud", "Calzar una muela", pair=("hogar", "Una maceta de barro"))
    items = ana.get("/api/feria").json["items"]
    titles = [i["title"] for i in items]
    # lo afín a sus intereses aparece antes que lo que no tiene relación
    assert titles.index("Clase de charango") < titles.index("Silla de madera")
    assert titles.index("Taller de encuadernación y autoedición") < titles.index("Calzar una muela")
    assert items[0]["why"]
    # un pedido reciente pesa más que un interés
    want(ana, "salud", "dentista")
    first = ana.get("/api/feria").json["items"][0]
    assert first["title"] == "Calzar una muela" and "dentista" in first["why"]


def test_feria_pagination_and_search(app, monkeypatch):
    monkeypatch.setattr("ayni.service.PAIR_RULE", False)      # escenario grande con una sola persona
    ana, otros = user(app, "ana"), user(app, "otros")
    for i in range(25):
        offer(otros, "otros", f"Cosa número {i}", pair=("hogar", "Una maceta de barro"))
    offer(otros, "educacion", "Clase de guitarra", pair=("hogar", "Una maceta de barro"))
    p1 = ana.get("/api/feria?limit=20").json
    p2 = ana.get("/api/feria?limit=20&offset=20").json
    assert p1["total"] == 26 and len(p1["items"]) == 20 and len(p2["items"]) == 6
    r = ana.get("/api/feria?q=música").json
    assert [i["title"] for i in r["items"]] == ["Clase de guitarra"]


def test_se_busca_is_the_anonymous_bank_of_open_wishes(app):
    ana = user(app, "ana", skills="gasfitería, electricidad")
    otros, mas, solo = user(app, "otros"), user(app, "mas"), user(app, "solo")
    offer(otros, "hogar", "Silla de madera", pair=("otros", "Necesito un poema"))
    offer(otros, "arte", "Clase de dibujo", pair=("oficios", "Arreglar una fuga de agua"))
    offer(mas, "alimentos", "Pan casero", pair=("oficios", "arreglar fugas de agua"))
    want(solo, "salud", "Un masaje")                      # sin oferta en par: no entra al banco
    items = ana.get("/api/pedidos").json["items"]
    titles = [i["title"] for i in items]
    assert len(items) == 3 and "Un masaje" not in titles   # cada deseo es una tarjeta
    assert "gasfitería" in items[0]["why"] and "fuga" in items[0]["title"].lower()
    assert "user" not in items[0] and "Otros" not in str(items) and "Mas" not in str(items)   # anónimo
    # al ofrecer algo, «Un masaje» entra al banco de inmediato
    offer(solo, "arte", "Clase de acuarela")
    assert "Un masaje" in [i["title"] for i in ana.get("/api/pedidos").json["items"]]
    # los propios deseos también aparecen, marcados como tuyos
    mine = [i for i in solo.get("/api/pedidos").json["items"] if i["mine"]]
    assert [i["title"] for i in mine] == ["Un masaje"]


def test_pair_is_needed_to_enter_the_bank(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    lone = offer(ana, "arte", "Clase de serigrafía")
    assert lone["pair_id"] is None and ana.get("/api/me").json["unpaired"] == 1
    assert beto.get("/api/feria").json["total"] == 0       # oferta sin deseo: fuera de la feria
    w = want(ana, "educacion", "Clases de guitarra")
    assert w["pair_id"] == lone["id"]                      # se unen en par
    assert beto.get("/api/feria").json["total"] == 1
    assert [i["title"] for i in ana.get("/api/feria").json["items"] if i["mine"]] == ["Clase de serigrafía"]
    # un segundo deseo necesita una segunda oferta
    want(ana, "alimentos", "pan")
    assert "pan" not in [i["title"] for i in beto.get("/api/pedidos").json["items"]]
    # borrar la oferta saca también su deseo abierto
    ana.delete(f"/api/listings/{lone['id']}", headers=H)
    titles = [i["title"] for i in beto.get("/api/pedidos").json["items"]]
    assert "Clases de guitarra" not in titles


def test_antojo_creates_want_and_feeds_round(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    o = offer(beto, "arte", "Clase de serigrafía")
    want(beto, "alimentos", "pan")
    # sin ofrecer nada no se puede pedir
    assert ana.post(f"/api/feria/{o['id']}/antojo", json={}, headers=H).status_code == 400
    r = ana.post(f"/api/feria/{o['id']}/antojo", json={"offer": {"category": "alimentos", "title": "Pan de masa madre"}},
                 headers=H).json
    assert r["created"] and r["has_offer"] is True
    again = ana.post(f"/api/feria/{o['id']}/antojo", json={"offer_id": r["offer_id"]}, headers=H)
    assert again.status_code == 400                                                      # sin duplicar
    assert ana.post("/api/round", headers=H).json["lazos"] == 1


def test_place_message_and_minor_flag(app):
    ana, teen = user(app, "ana"), user(app, "teen", birth=YEAR - 19)   # v0.12: solo mayores de edad
    offer(ana, "arte", "Clase de serigrafía")
    want(ana, "educacion", "guitarra")
    offer(teen, "educacion", "Clase de guitarra", mode="virtual")
    want(teen, "arte", "serigrafía")
    ana.post("/api/round", headers=H)
    lp = ana.get("/api/loops").json[0]
    assert lp["has_minor"] is False
    eid = lp["edges"][0]["id"]
    r = ana.post(f"/api/edges/{eid}/messages",
                 json={"place": {"label": "Parque La Floresta, Quito", "when": "sábado 11:00", "lat": -0.2085, "lon": -78.4836}},
                 headers=H)
    assert r.status_code == 200
    m = ana.get(f"/api/edges/{eid}/messages").json[-1]
    assert m["kind"] == "place" and m["meta"]["lat"] == -0.2085 and "sábado" in m["body"]
    bad = ana.post(f"/api/edges/{eid}/messages", json={"place": {"label": "venta de cocaína"}}, headers=H)
    assert bad.status_code == 422
