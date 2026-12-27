"""Minga: actividades colectivas con plazo para apuntarse y chat grupal."""
import io
import time

from PIL import Image

from test_feria import H, app, user  # noqa: F401  (fixture compartida)


def poster():
    b = io.BytesIO()
    Image.new("RGB", (600, 800), (211, 38, 28)).save(b, "JPEG")
    b.seek(0)
    return b


def propose(c, **kw):
    now = time.time()
    data = {"kind": "propuesta", "type": "minga", "title": "Minga de huerto en La Floresta",
            "objective": "Preparar las camas de cultivo del huerto comunitario y sembrar habas.",
            "place": "Huerto de la calle Lérida", "audience": "Gente con ganas de ensuciarse las manos",
            "starts": str(now + 3 * 86400), "join_until": str(now + 2 * 86400)}
    data.update(kw)
    return c.post("/api/mingas", data=data, headers=H, content_type="multipart/form-data")


def test_propose_join_and_group_chat(app):
    ana, beto, carla = user(app, "ana"), user(app, "beto"), user(app, "carla")
    r = propose(ana, poster=(poster(), "afiche.jpg"))
    assert r.status_code == 200, r.json
    m = r.json
    assert m["poster"] and m["count"] == 1 and m["open"]
    assert beto.get(m["poster"]).status_code == 200                   # el afiche se ve en la tarjeta
    assert beto.get(f"/api/mingas/{m['id']}/messages").status_code == 403   # chat solo para quien se apunta
    assert beto.post(f"/api/mingas/{m['id']}/join", headers=H).json["joined"] is True
    carla.post(f"/api/mingas/{m['id']}/join", headers=H)
    assert beto.post(f"/api/mingas/{m['id']}/messages", json={"body": "Llevo dos palas"}, headers=H).status_code == 200
    msgs = carla.get(f"/api/mingas/{m['id']}/messages").json
    assert msgs[0]["body"] == "Llevo dos palas" and msgs[0]["name"] == "Beto"
    assert ana.get(f"/api/mingas/{m['id']}").json["count"] == 3
    assert beto.post(f"/api/mingas/{m['id']}/messages", json={"body": "vendo cocaína"}, headers=H).status_code == 422


def test_proposal_needs_objective_place_audience_and_deadline(app):
    ana = user(app, "ana")
    assert propose(ana, objective="").status_code == 400
    assert propose(ana, place="").status_code == 400
    assert propose(ana, audience="").status_code == 400
    now = time.time()
    assert propose(ana, join_until=str(now + 5 * 86400)).status_code == 400   # plazo después del evento
    assert propose(ana, title="Fiesta con droga gratis").status_code == 422
    # una difusión no necesita público definido
    assert propose(ana, kind="difusion", type="feria", audience="").status_code == 200


def test_join_closes_after_deadline(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    m = propose(ana).json
    import sqlite3
    c = sqlite3.connect(app.config["DATABASE"])
    c.execute("UPDATE mingas SET join_until=? WHERE id=?", (time.time() - 1, m["id"]))
    c.commit()
    c.close()
    assert beto.post(f"/api/mingas/{m['id']}/join", headers=H).status_code == 400
    assert beto.get("/api/mingas").json["items"][0]["open"] is False
