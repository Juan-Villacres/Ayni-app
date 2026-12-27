import io
import sqlite3
import time

import pytest
from PIL import Image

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
        FULFILL_GRACE_DAYS = 0.0       # en las pruebas, lo prometido cuenta como pendiente de inmediato
        MAX_UNPAID_WANTS = 99          # aquí se prueba la escalera de sanciones, no el cupo de deseos
    a = create_app(C)
    a.config["TESTING"] = True
    return a


def user(app, name):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": name, "password": "secreto1", "barrio": "Barrio de prueba", "display_name": name.title(),
                                      "city": "Quito", "birth_year": 1990})
    assert r.status_code == 200, r.json
    return c


def jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (200, 30, 30)).save(buf, "JPEG")
    buf.seek(0)
    return buf


def pair(app):
    """ana y beto se intercambian pan y guitarra muchas veces (10 unidades)."""
    ana, beto = user(app, "ana"), user(app, "beto")
    for c, o, w in ((ana, ("alimentos", "Pan de masa madre"), ("educacion", "clase de guitarra")),
                    (beto, ("educacion", "Clase de guitarra"), ("alimentos", "pan"))):
        c.post("/api/listings", json={"kind": "offer", "category": o[0], "title": o[1], "units": 10, "mode": "virtual"}, headers=H)
        c.post("/api/listings", json={"kind": "want", "category": w[0], "title": w[1], "units": 10}, headers=H)
    return ana, beto


def new_loop(app, ana, beto):
    assert ana.post("/api/round", headers=H).json["lazos"] == 1
    return ana.get("/api/loops").json[0]["id"]


def agree(ana, beto, lid):
    assert ana.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H).status_code == 200
    assert beto.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H).status_code == 200


def test_code_is_private_and_limited(app):
    ana, beto = pair(app)
    lid = new_loop(app, ana, beto)
    agree(ana, beto, lid)
    la = ana.get(f"/api/loops/{lid}").json
    give = next(e for e in la["edges"] if e["mine"] == "give")
    recv = next(e for e in la["edges"] if e["mine"] == "receive")
    assert give["code"] is None and recv["code"] and len(recv["code"]) == 4
    # beto escribe mal el código de ana
    lb = beto.get(f"/api/loops/{lid}").json
    bgive = next(e for e in lb["edges"] if e["mine"] == "give")
    # v0.12: sin límite de intentos
    for _ in range(8):
        r = beto.post(f"/api/edges/{bgive['id']}/fulfill", json={"code": "0000" if recv["code"] != "0000" else "1111"}, headers=H)
        assert r.status_code == 403 and "incorrecto" in r.json["error"]
    # ana no puede registrar la entrega de beto
    assert ana.post(f"/api/edges/{bgive['id']}/fulfill", json={"code": recv["code"]}, headers=H).status_code == 403
    assert beto.post(f"/api/edges/{bgive['id']}/fulfill", json={"code": recv["code"]}, headers=H).status_code == 200
    assert ana.get("/api/me").json["received"] == 1


def test_v012_sin_excepciones_ni_sanciones_automaticas(app):
    """v0.12: ya no hay excepciones ni sanciones por entregas sin registrar al aceptar lazos."""
    ana, beto = pair(app)
    agree(ana, beto, new_loop(app, ana, beto))          # ana debe pan y no registra el código
    # v0.13: la oferta (de 10 unidades) está en un solo lazo a la vez: no se forma otro
    assert ana.post("/api/round", headers=H).json["lazos"] == 0
    me = ana.get("/api/me").json
    assert not me["banned"] and me["strikes"] == 0


def test_grace_period_does_not_count_fresh_promises(tmp_path):
    class C(Config):
        DATABASE = str(tmp_path / "g.db")
        MEDIA_DIR = str(tmp_path / "media")
        SCHEDULER = False
        DEMO = True
        FULFILL_GRACE_DAYS = 3.0
    a = create_app(C)
    ana, beto = pair(a)
    lid = new_loop(a, ana, beto)
    r = ana.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H).json
    assert "exception_used" not in r                      # lo prometido hace minutos aún no cuenta


def test_claim_without_code_reviewed_by_moderation(app):
    admin = user(app, "admin")
    ana, beto = pair(app)
    lid = new_loop(app, ana, beto)
    agree(ana, beto, lid)
    give = next(e for e in ana.get(f"/api/loops/{lid}").json["edges"] if e["mine"] == "give")
    r = ana.post(f"/api/edges/{give['id']}/claim", data={"explanation": "Le dejé el pan y no me dio el código",
                 "photos": [(jpeg(), "p.jpg")]}, headers=H, content_type="multipart/form-data")
    assert r.status_code == 200
    q = admin.get("/api/mod/queue").json
    assert len(q["proofs"]) == 1 and q["proofs"][0]["files"]
    assert admin.get(q["proofs"][0]["files"][0]["url"]).status_code == 200
    assert beto.get(q["proofs"][0]["files"][0]["url"]).status_code == 404       # las pruebas no son públicas
    admin.post(f"/api/mod/proofs/{q['proofs'][0]['id']}", json={"accept": True}, headers=H)
    edge = next(e for e in ana.get(f"/api/loops/{lid}").json["edges"] if e["id"] == give["id"])
    assert edge["fulfilled"]


def test_reviews_and_vinculos(app):
    ana, beto = pair(app)
    lid = new_loop(app, ana, beto)
    agree(ana, beto, lid)
    recv = next(e for e in ana.get(f"/api/loops/{lid}").json["edges"] if e["mine"] == "receive")
    # v0.11: se califica desde la caja del código, antes de registrarlo (estrellas solas)
    assert ana.post(f"/api/edges/{recv['id']}/review", json={"rating": 3}, headers=H).status_code == 200
    beto.post(f"/api/edges/{recv['id']}/fulfill", json={"code": recv["code"]}, headers=H)
    assert ana.post(f"/api/edges/{recv['id']}/review", json={"rating": 5, "comment": "Clase hermosa, muy paciente"},
                    headers=H).status_code == 200
    # quien DIO no reseña a quien recibió: la reseña es sobre lo recibido
    assert beto.post(f"/api/edges/{recv['id']}/review", json={"rating": 4, "comment": "Puntual"}, headers=H).status_code == 403
    assert ana.get(f"/api/people/{ana.get('/api/me').json['id']}").json["reviews"] == []
    beto_id = beto.get("/api/me").json["id"]
    p = ana.get(f"/api/people/{beto_id}").json
    assert p["rating"] == 5.0 and p["reviews"][0]["comment"].startswith("Clase") and p["vinculos"] == 1
    assert p["reviews_n"] == 1          # la corrección no cuenta como otra reseña
    assert ana.post(f"/api/edges/{recv['id']}/review", json={"rating": 5, "comment": "vendo cocaína"}, headers=H).status_code == 422


def test_chat_is_private_between_giver_and_receiver(app):
    a, b, c = user(app, "ana"), user(app, "beto"), user(app, "carla")
    for cl, o, w in ((a, ("ropa", "Camisa"), ("salud", "muela")), (b, ("educacion", "Inglés"), ("ropa", "camisa")),
                     (c, ("salud", "Calzar muela"), ("educacion", "inglés"))):
        cl.post("/api/listings", json={"kind": "offer", "category": o[0], "title": o[1], "mode": "virtual"}, headers=H)
        cl.post("/api/listings", json={"kind": "want", "category": w[0], "title": w[1]}, headers=H)
    assert a.post("/api/round", headers=H).json["directos"] == 3
    give = next(e for l in a.get("/api/loops").json for e in a.get(f"/api/loops/{l['id']}").json["edges"]
                if e["mine"] == "give")          # ana → beto
    for l in a.get("/api/loops").json + b.get("/api/loops").json:
        for cl in (a, b):
            cl.post(f"/api/loops/{l['id']}/respond", json={"accept": True}, headers=H)
    assert a.post(f"/api/edges/{give['id']}/messages", json={"body": "Hola Beto"}, headers=H).status_code == 200
    assert b.get(f"/api/edges/{give['id']}/messages").json[0]["body"] == "Hola Beto"
    assert c.get(f"/api/edges/{give['id']}/messages").status_code == 403   # carla no ve esa conversación


def test_expired_proposal_rematches_with_someone_else(app):
    """Si alguien no acepta en 2 días, el lazo expira y la red busca a otra persona."""
    ana, beto, cami = user(app, "ana"), user(app, "beto"), user(app, "cami")
    ana.post("/api/listings", json={"kind": "offer", "category": "alimentos", "title": "Pan de masa madre"}, headers=H)
    ana.post("/api/listings", json={"kind": "want", "category": "educacion", "title": "guitarra"}, headers=H)
    for c in (beto, cami):
        c.post("/api/listings", json={"kind": "offer", "category": "educacion", "title": "Clase de guitarra", "mode": "virtual"}, headers=H)
        c.post("/api/listings", json={"kind": "want", "category": "alimentos", "title": "pan"}, headers=H)
    ana.post("/api/round", headers=H)
    first = ana.get("/api/loops").json[0]
    partner = next(m for m in first["members"] if m["name"] != "Ana")
    ana.post(f"/api/loops/{first['id']}/respond", json={"accept": True}, headers=H)   # ana acepta, la otra persona no
    con = sqlite3.connect(app.config["DATABASE"])
    con.execute("UPDATE loops SET expires=? WHERE id=?", (time.time() - 1, first["id"]))   # pasan los 2 días
    con.commit()
    assert ana.post("/api/round", headers=H).json["lazos"] == 1
    loops = ana.get("/api/loops").json
    assert first["id"] not in [l["id"] for l in loops]            # el expirado ya no se muestra
    new = next(l for l in loops if l["status"] == "propuesto")
    assert partner["name"] not in [m["name"] for m in new["members"]]           # ahora con la otra persona
