"""v0.6: capacidad inicial por plusvalía, red social del perfil, avisos, difusión."""
import io
import time

from PIL import Image

from test_feria import H, app, offer, user, want  # noqa: F401
from ayni import mailer, plusvalia


def img():
    b = io.BytesIO()
    Image.new("RGB", (500, 400), (30, 60, 160)).save(b, "JPEG")
    b.seek(0)
    return b


def reg(app, name, barrio):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": name, "password": "secreto1", "barrio": barrio, "birth_year": 1990}, headers=H)
    return c, r


def test_initial_capacity_follows_the_barrio(app):
    b, _, mean = plusvalia.table()
    rich, r1 = reg(app, "rica", "Cumbayá")
    poor, r2 = reg(app, "pobre", "turubamba")             # sin tilde ni mayúscula también sirve
    mid, r3 = reg(app, "otra", "Un barrio que no está")
    assert r1.json["capacity"] > 10 > r2.json["capacity"]
    assert r3.json["capacity"] == 10 and r3.json["cap_origin"] is None
    assert r1.json["cap_origin"]["barrio"] == "Cumbayá" and "Plusvalía" in r1.json["cap_origin"]["fuente"]
    # el promedio sobre todos los barrios de la tabla es K₀
    caps = [plusvalia.initial_capacity(x["barrio"])[0] for x in b]
    assert abs(sum(caps) / len(caps) - 10) < 0.1
    assert reg(app, "sinbarrio", "")[1].status_code == 400


def test_follow_and_promise_rate(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    bid = beto.get("/api/me").json["id"]
    assert ana.post(f"/api/people/{bid}/follow", headers=H).json == {"followers": 1, "following": 0, "i_follow": True}
    p = ana.get(f"/api/people/{bid}").json
    assert p["followers"] == 1 and p["i_follow"] and p["promised"] == 0 and p["rate"] is None
    assert [x["name"] for x in beto.get(f"/api/people/{bid}/follows?kind=followers").json] == ["Ana"]
    ana.delete(f"/api/people/{bid}/follow", headers=H)
    assert ana.get(f"/api/people/{bid}").json["followers"] == 0


def test_avatar_cover_and_three_stories(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    me = ana.post("/api/me/image/avatar", data={"image": (img(), "a.jpg")}, headers=H, content_type="multipart/form-data").json
    assert me["avatar"] and beto.get(me["avatar"]).status_code == 200
    for i in range(3):
        r = ana.post("/api/me/stories", data={"image": (img(), "s.jpg"), "caption": f"En la minga {i}"}, headers=H,
                     content_type="multipart/form-data")
        assert r.status_code == 200
    assert ana.post("/api/me/stories", data={"image": (img(), "s.jpg")}, headers=H,
                    content_type="multipart/form-data").status_code == 400
    p = beto.get(f"/api/people/{me['id']}").json
    assert len(p["stories"]) == 3 and p["stories"][0]["caption"] == "En la minga 0"
    assert beto.get(p["stories"][1]["url"]).status_code == 200


def test_accept_notice_by_email(app):
    """v0.12: no hay avisos por correo; guardar los avisos no toca el correo de la cuenta."""
    ana = user(app, "ana")
    ana.post("/api/me/email", json={"email": "ana@ejemplo.ec"}, headers=H)
    me = ana.patch("/api/me/notifications", json={"notify_email": True, "email": "otro@ejemplo.ec"}, headers=H).json
    assert me["notify_email"] is False and me["notify_asked"] and me["email"] == "ana@ejemplo.ec"
    from ayni import service, db
    con = db.connect(app.config["DATABASE"])
    mailer.SENT.clear()
    service.accept_notice(con, me["id"], "Beto aceptó el intercambio.")
    assert mailer.SENT == []


def test_professional_category_and_feria_stars(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    cats = [c["key"] for c in ana.get("/api/meta").json["categories"]]
    assert "profesional" in cats
    o = offer(ana, "profesional", "Asesoría jurídica laboral (abogada)", pair=("hogar", "Una mesa"), show_photo=True)
    assert o["show_photo"] is True
    item = beto.get("/api/feria").json["items"][0]
    assert item["rating"] is None and item["show_photo"] is True


def test_difusion_has_no_group_chat(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    now = time.time()
    m = ana.post("/api/mingas", data={"kind": "difusion", "type": "feria", "title": "Feria de La Floresta",
                                      "objective": "Feria de productores y artesanos del barrio, como cada sábado.",
                                      "place": "Parque de La Floresta", "starts": str(now + 86400)},
                 headers=H, content_type="multipart/form-data").json
    assert m["can_chat"] is False and m["open"] is False and m["count"] == 0
    assert beto.post(f"/api/mingas/{m['id']}/join", headers=H).status_code == 400
    assert ana.get(f"/api/mingas/{m['id']}/messages").status_code == 403
