"""v0.12.11: Minga en línea y editable, texto de «Lo que hago» editable, número del ícono."""
import io
import time

from PIL import Image

from test_feria import H, app, user  # noqa: F401  (fixture compartida)

LINK = "https://meet.jit.si/ayni-trueque"


def png():
    b = io.BytesIO(); Image.new("RGB", (400, 400), (200, 120, 40)).save(b, "JPEG"); b.seek(0); return b


def online(c, **kw):
    now = time.time()
    d = {"kind": "propuesta", "type": "charla", "title": "Conversatorio de trueque", "objective": "Conversar sobre el trueque en Quito.",
         "place": "", "online": "1", "link": LINK, "audience": "Gente curiosa",
         "starts": str(now + 7 * 86400), "join_until": str(now + 6 * 86400)}
    d.update(kw)
    return c.post("/api/mingas", data=d, headers=H, content_type="multipart/form-data")


def test_minga_en_linea_sin_lugar_ni_mapa(app):
    ana = user(app, "ana")
    r = online(ana, lat="-0.2", lng="-78.5"); assert r.status_code == 200, r.json
    m = r.json
    assert m["online"] is True and m["place"] == "En línea" and m["lat"] is None and m["link"] == LINK


def test_enlace_de_propuesta_solo_para_quienes_se_apuntan(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    mid = online(ana).json["id"]
    m = beto.get(f"/api/mingas/{mid}").json
    assert m["link"] is None and m["has_link"] is True
    beto.post(f"/api/mingas/{mid}/join", headers=H)
    assert beto.get(f"/api/mingas/{mid}").json["link"] == LINK


def test_difusion_en_linea_enlace_publico(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    mid = online(ana, kind="difusion", audience="").json["id"]
    assert beto.get(f"/api/mingas/{mid}").json["link"] == LINK


def test_lugar_obligatorio_si_no_es_en_linea_y_enlace_valido(app):
    ana = user(app, "ana")
    r = online(ana, online="0", link="")
    assert r.status_code == 400 and "lugar" in r.json["error"]
    assert online(ana, link="no es enlace").status_code == 400
    assert online(ana, link="").status_code == 200            # el enlace es opcional


def test_editar_minga_y_avisar_a_quienes_van(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    mid = online(ana).json["id"]
    beto.post(f"/api/mingas/{mid}/join", headers=H)
    now = time.time()
    r = ana.post(f"/api/mingas/{mid}/edit", data={"type": "charla", "title": "Conversatorio de trueque (corregido)",
        "objective": "Conversar sobre el trueque en Quito.", "online": "0", "place": "Casa Palenque, Quito",
        "audience": "Gente curiosa", "starts": str(now + 8 * 86400), "join_until": str(now + 6 * 86400)},
        headers=H, content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    m = r.json
    assert m["title"].endswith("(corregido)") and m["online"] is False and m["place"] == "Casa Palenque, Quito" and m["link"] is None
    assert beto.get(f"/api/mingas/{mid}").json["count"] == 2           # quienes se apuntaron siguen apuntados
    assert any("cambió" in n["body"] for n in beto.get("/api/notifications").json)


def test_editar_difusion_conserva_afiche(app):
    ana = user(app, "ana")
    m = online(ana, kind="difusion", audience="", poster=(png(), "afiche.jpg")).json
    now = time.time()
    r = ana.post(f"/api/mingas/{m['id']}/edit", data={"type": "feria", "title": "Feria de trueque", "objective": "Feria abierta de trueque.",
        "online": "1", "link": LINK, "starts": str(now + 9 * 86400)}, headers=H, content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    assert r.json["poster"] == m["poster"] and r.json["type"] == "feria"


def test_solo_quien_publica_edita(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    mid = online(ana).json["id"]
    r = beto.post(f"/api/mingas/{mid}/edit", data={"title": "Otra cosa"}, headers=H, content_type="multipart/form-data")
    assert r.status_code == 403


def test_editar_texto_de_historia_sin_volver_a_subirla(app):
    ana = user(app, "ana")
    r = ana.post("/api/me/stories", data={"caption": "Texto viejo", "image": (png(), "a.jpg")}, headers=H,
                 content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    s = r.json[0]
    r = ana.patch(f"/api/me/stories/{s['id']}", json={"caption": "Texto nuevo"}, headers=H)
    assert r.status_code == 200 and r.json[0]["caption"] == "Texto nuevo" and r.json[0]["url"] == s["url"]
    assert ana.patch(f"/api/me/stories/{s['id']}", json={"caption": "vendo cocaína"}, headers=H).status_code == 422


def test_numero_del_icono_cuenta_mensajes_y_avisos(app):
    ana, beto = user(app, "ana"), user(app, "beto")
    me = ana.get("/api/me").json
    b0 = me["badge"]
    r = beto.post(f"/api/people/{me['id']}/messages", json={"body": "Hola Ana"}, headers=H)
    assert r.status_code == 200, r.json
    assert ana.get("/api/me").json["badge"] >= b0 + 1
