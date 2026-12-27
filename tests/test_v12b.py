"""v0.12 (segunda tanda): solo mayores de edad, correo opcional para recuperar la clave,
delivery con quien entrega y quien recibe la encomienda, pestaña «Involucrado en una
entrega», chat grupal del delivery y avisos que suenan."""
import re

from ayni import mailer
from tests.test_v07 import H, app, par, user  # noqa: F401
from tests.test_v11 import sql


def _id(c):
    return c.get("/api/me").json["id"]


def _pedir(y, sender=None, receiver=None):
    r = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                      "pair": {"category": "entregas", "title": "Delivery de un paquete"},
                                      "delivery": {"item": "Un paquete", "sender": sender, "receiver": receiver,
                                                   "pickup": {"lat": -0.2092, "lon": -78.4851, "addr": "Madrid y Andalucía"},
                                                   "drop": {"lat": -0.2012, "lon": -78.4294, "addr": "Pampite y Orellana"}}},
               headers=H)
    assert r.status_code == 200, r.json
    return y.get("/api/deliveries").json["mine"][0]["id"]


def test_registro_solo_mayores_y_correo_opcional_para_la_clave(app):
    c = app.test_client()
    base = {"username": "lucia", "password": "secreto1", "barrio": "La Floresta", "display_name": "Lucía",
            "city": "Quito", "birth_year": 1995}
    assert c.post("/api/register", json={**base}).status_code == 400            # sin aceptar: no entra
    assert c.post("/api/register", json={**base, "accept_terms": True, "email": "no-es-correo"}).status_code == 400
    mailer.SENT.clear()
    me = c.post("/api/register", json={**base, "accept_terms": True, "email": "Lucia@Ejemplo.ec"}).json
    assert me["email"] == "lucia@ejemplo.ec" and not me["email_ok"] and me["terms_accepted"]
    to, subject, body = mailer.SENT[-1]
    assert to == "lucia@ejemplo.ec" and "confirma" in subject.lower()
    link = re.search(r"https?://\S+/correo/confirmar/\S+", body).group(0)
    r = c.get(link.split("localhost", 1)[1])
    assert r.status_code == 302 and r.headers["Location"].endswith("#/correo/ok")
    assert c.get("/api/me").json["email_ok"]
    assert c.get(link.split("localhost", 1)[1]).headers["Location"].endswith("#/correo/vencido")   # un solo uso
    # olvidé mi clave: el enlace llega al correo confirmado y cambia la clave
    c.post("/api/logout", headers=H)
    mailer.SENT.clear()
    # v0.13: «¿Olvidaste tu clave o usuario?» solo acepta el correo
    assert c.post("/api/password/forgot", json={"who": "lucia"}, headers=H).status_code == 400
    r = c.post("/api/password/forgot", json={"who": "lucia@ejemplo.ec"}, headers=H).json
    assert "spam" in r["message"]
    assert "Tu usuario es: lucia" in mailer.SENT[-1][2]
    tok = re.search(r"#/clave/(\S+)", mailer.SENT[-1][2]).group(1)
    assert c.post("/api/password/reset", json={"token": tok, "check": True}, headers=H).json["username"] == "lucia"
    assert c.post("/api/password/reset", json={"token": tok, "password": "nueva12"}, headers=H).status_code == 200
    assert c.post("/api/password/reset", json={"token": tok, "password": "otra123"}, headers=H).status_code == 400
    c.post("/api/logout", headers=H)
    assert c.post("/api/login", json={"username": "lucia", "password": "nueva12"}).status_code == 200
    # y también sirve para cambiar el usuario olvidado
    c.post("/api/logout", headers=H)
    c.post("/api/password/forgot", json={"who": "lucia@ejemplo.ec"}, headers=H)
    tok = re.search(r"#/clave/(\S+)", mailer.SENT[-1][2]).group(1)
    assert c.post("/api/password/reset", json={"token": tok, "username": "lucia_p"}, headers=H).status_code == 200
    c.post("/api/logout", headers=H)
    assert c.post("/api/login", json={"username": "lucia_p", "password": "nueva12"}).status_code == 200
    # sin correo confirmado no se envía nada (la respuesta es la misma)
    sin = user(app, "sinmail")
    mailer.SENT.clear()
    assert sin.post("/api/password/forgot", json={"who": "sinmail@ejemplo.ec"}, headers=H).status_code == 200
    assert mailer.SENT == []
    # otro no puede usar un correo ya confirmado
    assert sin.post("/api/me/email", json={"email": "lucia@ejemplo.ec"}, headers=H).status_code == 400


def test_delivery_con_quien_entrega_y_quien_recibe(app):
    w = user(app, "walter")
    par(w, "Delivery en moto por todo Quito", "una planta xqz", "entregas", "otros")
    sql(app, "UPDATE users SET plate='PBA-1234' WHERE username='walter'")
    e, r_ = user(app, "elena"), user(app, "rosa")
    y = user(app, "yolanda")
    eid, rid = _id(e), _id(r_)
    did = _pedir(y, sender=eid, receiver=rid)
    # quien entrega y quien recibe: aviso que suena, número en la moto y en «Involucrado»
    for c in (e, r_):
        me = c.get("/api/me").json
        assert me["delivery_counts"]["involucrado"] == 1 and me["delivery_counts"]["total"] == 1
        assert "te incluyó en un delivery" in me["alert_last"]["body"]
        inv = c.get("/api/deliveries").json["involved"]
        assert [d["id"] for d in inv] == [did]
    # el pedido le llega con sonido a quien reparte
    assert "delivery" in w.get("/api/me").json["alert_last"]["body"].lower()
    job = w.get("/api/deliveries").json["jobs"][0]
    assert job["parties"] == []                              # hasta tomarlo no ve a las personas
    assert e.post(f"/api/deliveries/{did}/accept", headers=H).status_code == 403   # no reparte lo suyo
    d = w.post(f"/api/deliveries/{did}/accept", json={"minutes": 20}, headers=H).json
    # quien reparte ve a todas las personas, con su papel y un botón de mensaje
    labels = {p["name"]: p["labels"] for p in d["parties"]}
    assert labels == {"Yolanda": ["Pidió el delivery"], "Elena": ["Entrega la encomienda"], "Rosa": ["Recibe la encomienda"]}
    assert {p["id"] for p in d["contacts"]} == {_id(y), eid, rid}
    # todas ven lo mismo: repartidor con placa y foto; aviso que suena al tomarlo
    for c in (y, e, r_):
        me = c.get("/api/me").json
        assert "llevará" in me["alert_last"]["body"] and "PBA-1234" in me["alert_last"]["body"]
        j = c.get("/api/deliveries").json
        v = next(x for x in j["mine"] + j["involved"] if x["id"] == did)
        assert v["courier"]["plate"] == "PBA-1234" and v["courier"]["name"] == "Walter"
        assert v["sender"]["name"] == "Elena" and v["receiver"]["name"] == "Rosa"
    # el código lo tienen quien pidió y quien recibe la encomienda, no quien la entrega
    assert next(x for x in r_.get("/api/deliveries").json["involved"] if x["id"] == did)["code"]
    assert "code" not in next(x for x in e.get("/api/deliveries").json["involved"] if x["id"] == did)
    # chat grupal: quien pide, quien entrega y quien recibe; quien reparte no entra
    assert y.post(f"/api/deliveries/{did}/chat", json={"body": "Elena, el paquete está listo?"}, headers=H).status_code == 200
    assert r_.get("/api/me").json["msg_unread"] == 1
    msgs = r_.get(f"/api/deliveries/{did}/chat").json["messages"]
    assert msgs[0]["body"].startswith("Elena") and r_.get("/api/me").json["msg_unread"] == 0
    assert w.get(f"/api/deliveries/{did}/chat").status_code == 403
    assert any(t["type"] == "envio" for t in e.get("/api/inbox").json)


def test_yo_y_foto_de_quien_pide(app):
    from tests.test_compliance import jpeg
    w = user(app, "walter")
    par(w, "Delivery en moto por todo Quito", "una planta xqz", "entregas", "otros")
    y, r_ = user(app, "yolanda"), user(app, "rosa")
    me = y.post("/api/me/image/client_photo", data={"image": (jpeg(), "c.jpg")}, headers=H,
                content_type="multipart/form-data").json
    assert me["client_photo"]
    did = _pedir(y, sender="yo", receiver=_id(r_))
    d = w.post(f"/api/deliveries/{did}/accept", headers=H).json
    yo = next(p for p in d["parties"] if p["name"] == "Yolanda")
    assert yo["labels"] == ["Pidió el delivery", "Entrega la encomienda"] and yo["photo"] == me["client_photo"]
    assert w.get(yo["photo"]).status_code == 200
    # si quien pide es la única persona en Ayni, no hay chat grupal
    did2 = _pedir(user(app, "sola"), sender="yo", receiver=None)
    assert did2


def test_repartidor_sabe_quien_esta_en_ayni_y_mensajes_sin_leer(app):
    w = user(app, "walter")
    par(w, "Delivery en moto por todo Quito", "una planta xqz", "entregas", "otros")
    y, r_ = user(app, "yolanda"), user(app, "rosa")
    did = _pedir(y, sender=None, receiver=_id(r_))
    job = w.get("/api/deliveries").json["jobs"][0]
    assert job["in_ayni"] == {"sender": False, "receiver": True}
    d = w.post(f"/api/deliveries/{did}/accept", headers=H).json
    # Rosa le escribe al repartidor: el botón de Rosa muestra 1 sin leer
    assert r_.post(f"/api/people/{_id(w)}/messages", json={"body": "Estoy en la puerta azul"}, headers=H).status_code == 200
    d = next(x for x in w.get("/api/deliveries").json["driving"] if x["id"] == did)
    assert next(p for p in d["parties"] if p["name"] == "Rosa")["unread"] == 1
    w.get(f"/api/people/{_id(r_)}/messages")
    d = next(x for x in w.get("/api/deliveries").json["driving"] if x["id"] == did)
    assert next(p for p in d["parties"] if p["name"] == "Rosa")["unread"] == 0


def test_descripcion_larga_del_perfil(app):
    a = user(app, "ana")
    txt = "Costurera hace 15 años. " * 30
    me = a.patch("/api/me", json={"bio": txt}, headers=H).json
    assert len(me["bio"]) > 300
    assert a.get(f"/api/people/{me['id']}").json["bio"] == me["bio"]


def test_calificacion_del_servicio_de_delivery(app):
    w = user(app, "walter")
    par(w, "Delivery en moto por todo Quito", "una planta xqz", "entregas", "otros")
    y = user(app, "yolanda")
    did = _pedir(y)
    w.post(f"/api/deliveries/{did}/accept", headers=H)
    r = y.post(f"/api/deliveries/{did}/review", json={"rating": 4, "comment": "Muy puntual, lo recomiendo"}, headers=H)
    assert r.status_code == 200
    # quien reparte ve la calificación de este delivery y su promedio con las opiniones
    D = w.get("/api/deliveries").json
    d = next(x for x in D["driving"] if x["id"] == did)
    assert d["review"] == {"rating": 4, "comment": "Muy puntual, lo recomiendo"}
    assert D["courier_rating"]["avg"] == 4.0 and D["courier_rating"]["n"] == 1
    assert D["courier_rating"]["reviews"][0]["comment"] == "Muy puntual, lo recomiendo"
    assert "★★★★☆" in w.get("/api/notifications").json[0]["body"]
    # quien lo pidió ve su calificación y la del repartidor
    v = next(x for x in y.get("/api/deliveries").json["mine"] if x["id"] == did)
    assert v["review"]["rating"] == 4 and v["courier"]["rating"] == 4.0 and v["courier"]["rating_n"] == 1
    # la oferta de reparto muestra en la Feria las estrellas de su servicio de delivery
    items = y.get("/api/feria?kind=offer").json["items"]
    it = next(i for i in items if i["category"] == "entregas")
    assert it["rating"] == {"avg": 4.0, "n": 1}
