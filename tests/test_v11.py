"""v0.11: ofertas permanentes y deseos guardados, delivery con ubicación y prioridad,
reseñas junto al código, mensajes sin leer, «Mejoremos Ayni juntos» y avisos push."""
import base64
import json
import sqlite3
import time

from ayni import push
from tests.test_v07 import H, app, loops, par, run, user  # noqa: F401
from tests.test_v08 import acordar, code_of


def sql(app, q, *a):
    db = sqlite3.connect(app.config["DATABASE"])
    db.row_factory = sqlite3.Row
    r = db.execute(q, a).fetchall()
    db.commit()
    db.close()
    return r


def perm_par(c, offer, want, ocat="alimentos", wcat="otros", dias=("Lun", "Mié")):
    r = c.post("/api/listings", json={"kind": "offer", "category": ocat, "title": offer, "permanent": True,
                                      "schedule": {"dias": list(dias), "desde": "09:00", "hasta": "13:00"},
                                      "pair": {"category": wcat, "title": want}}, headers=H)
    assert r.status_code == 200, r.json
    return r.json


def one_loop(c):
    ls = loops(c)["loops"]
    assert ls, "no se formó el lazo"
    return ls[0]


def cumplir(giver, receiver):
    """Acepta el lazo de las dos personas y quien da registra el código de quien recibe."""
    l = one_loop(receiver)
    acordar(l["id"], giver, receiver)
    e = next(e for e in l["edges"] if e["mine"] == "receive")
    r = giver.post(f"/api/edges/{e['id']}/fulfill", json={"code": code_of(receiver, e["id"])}, headers=H)
    assert r.status_code == 200, r.json
    return r.json, e


def test_oferta_permanente_se_renueva_y_da_un_deseo_guardado(app):
    x = user(app, "xavier")
    o = perm_par(x, "Almuerzo con pollo", "una planta xqz")
    assert o["permanent"]["vigente"] and "Lun" in o["permanent"]["schedule"]
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    out, _ = cumplir(x, w)
    ren = out["renewed"]
    assert ren and ren["title"] == "Almuerzo con pollo"
    # la oferta sigue en la Feria (es otra fila, nacida ahora) y queda un deseo guardado
    feria = w.get("/api/feria").json["items"]
    nueva = next(i for i in feria if i["title"] == "Almuerzo con pollo")
    assert nueva["id"] == ren["offer_id"] != o["id"] and nueva["permanent"]["vigente"]
    me = x.get("/api/me").json
    assert me["has_permanent"] and me["reserved"] == 1
    res = x.get("/api/reservations").json
    assert [r["id"] for r in res] == [ren["reservation_id"]]
    # elegir el deseo: solo «Lo que deseas»; se une a la oferta renovada
    r = x.post(f"/api/reservations/{ren['reservation_id']}/want", json={"title": "Una bicicleta vieja"}, headers=H)
    assert r.status_code == 200 and r.json["category"] == "otros"          # el tipo es opcional
    assert r.json["pair_id"] == ren["offer_id"]
    assert x.get("/api/reservations").json == []
    # si retira ese deseo, vuelve a quedar guardado
    x.delete(f"/api/listings/{r.json['id']}", headers=H)
    assert len(x.get("/api/reservations").json) == 1
    # y la oferta renovada vuelve a emparejarse con quien la desee
    v = user(app, "valeria")
    par(v, "Pan de yuca", "almuerzo con pollo", "alimentos", "alimentos")
    run(v)
    assert one_loop(v)["edges"][0]["offer"]["id"] == ren["offer_id"]


def test_la_renovacion_no_le_quita_el_turno_a_quien_ofrecio_despues(app):
    """Una oferta permanente renovada compite como recién publicada."""
    x = user(app, "xavier")
    perm_par(x, "Almuerzo con pollo", "una planta xqz")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    l = one_loop(w)
    assert l["edges"][0]["offer"]["title"] == "Almuerzo con pollo"
    # mientras tanto, Yolanda ofrece lo mismo (de forma ocasional)
    y = user(app, "yolanda")
    par(y, "Almuerzo con pollo y arroz", "unas semillas xqz", "alimentos", "otros")
    time.sleep(0.05)
    cumplir(x, w)                             # la de Xavier se renueva AHORA: es más nueva que la de Yolanda
    z = user(app, "zoila")
    par(z, "Clases de baile", "almuerzo con pollo", "arte", "alimentos")
    run(z)
    yid = y.get("/api/me").json["id"]
    edge = next(e for e in one_loop(z)["edges"] if e["mine"] == "receive")
    assert edge["giver"] == yid


def test_resena_junto_al_codigo_y_mensajes_sin_leer(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta xqz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    l = one_loop(w)
    acordar(l["id"], x, w)
    e = next(e for e in one_loop(w)["edges"] if e["mine"] == "receive")
    assert e["code"] and e["can_review"] and e["my_review"] is None       # califica en la caja del código
    assert w.post(f"/api/edges/{e['id']}/review", json={"rating": 4}, headers=H).status_code == 200
    assert w.post(f"/api/edges/{e['id']}/review", json={"rating": 5, "comment": "Delicioso"}, headers=H).status_code == 200
    e = next(e for e in one_loop(w)["edges"] if e["mine"] == "receive")
    assert e["my_review"] == {"rating": 5, "comment": "Delicioso"}
    xid = x.get("/api/me").json["id"]
    p = w.get(f"/api/people/{xid}").json
    assert p["rating"] == 5.0 and p["reviews_n"] == 1 and p["times_fulfilled"] == 0
    # mensajes: el número es de los no leídos
    x.post(f"/api/edges/{e['id']}/messages", json={"body": "Hola, ¿mañana a las 10?"}, headers=H)
    assert next(i for i in one_loop(w)["edges"] if i["id"] == e["id"])["messages"] == 1
    w.get(f"/api/edges/{e['id']}/messages")
    assert next(i for i in one_loop(w)["edges"] if i["id"] == e["id"])["messages"] == 0
    # punto de encuentro con dirección y coordenadas
    w.post(f"/api/edges/{e['id']}/messages", json={"place": {"label": "Consultorio", "addr": "Amazonas y Colón",
                                                              "lat": -0.2005, "lon": -78.4912}}, headers=H)
    m = x.get(f"/api/edges/{e['id']}/messages").json[-1]
    assert m["kind"] == "place" and m["meta"]["addr"] == "Amazonas y Colón" and m["meta"]["lat"] == -0.2005


def _pedir(y):
    r = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                      "pair": {"category": "entregas", "title": "Delivery de un paquete"},
                                      "delivery": {"item": "Un paquete",
                                                   "pickup": {"lat": -0.2092, "lon": -78.4851, "addr": "Madrid y Andalucía"},
                                                   "drop": {"lat": -0.2012, "lon": -78.4294, "addr": "Pampite y Orellana"}}},
               headers=H)
    assert r.status_code == 200, r.json
    return y.get("/api/deliveries").json["mine"][0]["id"]


def _mine(c, did):
    j = c.get("/api/deliveries").json
    return next((d for d in j["mine"] + j["driving"] if d["id"] == did), None)


def test_delivery_prioridad_ubicacion_resena_y_ocasional(app):
    w1 = user(app, "walter")
    par(w1, "Delivery en moto por todo Quito", "una planta xqz", "entregas", "otros")
    time.sleep(0.05)
    w2 = user(app, "wendy")
    par(w2, "Delivery en bici", "un libro xqz", "entregas", "otros")
    y = user(app, "yolanda")
    did = _pedir(y)
    j1 = w1.get("/api/deliveries").json["jobs"][0]
    j2 = w2.get("/api/deliveries").json["jobs"][0]
    assert j1["ready"] and j1["priority"] == 1 and not j2["ready"] and j2["priority"] == 2
    assert w1.get("/api/me").json["delivery_badge"] == 1 and w2.get("/api/me").json["delivery_badge"] == 0
    r = w2.post(f"/api/deliveries/{did}/accept", json={}, headers=H)
    assert r.status_code == 403 and "prioridad" in r.json["error"]
    # pasados los minutos de prioridad, le llega a la siguiente persona
    sql(app, "UPDATE deliveries SET created=created-600 WHERE id=?", did)
    assert w2.get("/api/deliveries").json["jobs"][0]["ready"]
    # Walter toma el pedido desde La Carolina: se suma el tramo hasta la recogida
    pv = w1.post(f"/api/deliveries/{did}/preview", json={"lat": -0.1800, "lon": -78.4850}, headers=H).json
    assert pv["used_gps"] and pv["approach_min"] > 0 and pv["total_min"] > pv["route_min"]
    assert w1.post(f"/api/deliveries/{did}/accept", json={"lat": -0.1800, "lon": -78.4850}, headers=H).status_code == 200
    d = _mine(y, did)
    assert d["to_pickup_min"] and d["arrives"] > d["at_pickup"] > time.time() - 5
    assert d["courier"]["name"] == "Walter" and "plate" in d["courier"]
    assert w2.get("/api/deliveries").json["jobs"] == []                 # lo tomado sale de «Repartir»
    assert w2.get("/api/me").json["delivery_badge"] == 0
    # la persona que pidió califica (estrellas solas, luego con reseña)
    assert y.post(f"/api/deliveries/{did}/review", json={"rating": 4}, headers=H).status_code == 200
    assert y.post(f"/api/deliveries/{did}/review", json={"rating": 5, "comment": "Rapidísimo"}, headers=H).status_code == 200
    # soltar y volver a tomar
    assert w1.post(f"/api/deliveries/{did}/release", headers=H).status_code == 200
    assert _mine(y, did)["status"] == "buscando"
    w1.post(f"/api/deliveries/{did}/accept", json={}, headers=H)
    for a in ("picked", "delivered"):
        w1.post(f"/api/deliveries/{did}/{a}", headers=H)
    code = _mine(y, did)["code"]
    r = w1.post(f"/api/deliveries/{did}/code", json={"code": code}, headers=H)
    assert r.status_code == 200 and r.json["renewed"] is None
    # lo cumplido sale de Delivery (queda en el Historial); la oferta ocasional de reparto terminó
    assert _mine(y, did) is None and _mine(w1, did) is None
    assert not w1.get("/api/deliveries").json["courier"]
    wid = w1.get("/api/me").json["id"]
    p = y.get(f"/api/people/{wid}").json
    assert p["times_fulfilled"] == 1 and p["vinculos"] == 1
    assert any(rv["comment"] == "Rapidísimo" for rv in p["reviews"])


def test_reparto_permanente_da_deseos_guardados(app):
    w = user(app, "walter")
    r = w.post("/api/listings", json={"kind": "offer", "category": "entregas", "title": "Entregas/Delivery · Norte",
                                      "permanent": True, "schedule": {"dias": ["Lun", "Mar"]},
                                      "pair": {"category": "otros", "title": "una planta xqz"}}, headers=H)
    assert r.status_code == 200 and r.json["permanent"]
    w.patch("/api/me", json={"plate": "pba-1234 "}, headers=H)
    assert w.get("/api/me").json["plate"] == "PBA-1234"
    y = user(app, "yolanda")
    did = _pedir(y)
    w.post(f"/api/deliveries/{did}/accept", json={}, headers=H)
    assert _mine(y, did)["courier"]["plate"] == "PBA-1234"
    for a in ("picked", "delivered"):
        w.post(f"/api/deliveries/{did}/{a}", headers=H)
    r = w.post(f"/api/deliveries/{did}/code", json={"code": _mine(y, did)["code"]}, headers=H)
    assert r.json["renewed"]["reservation_id"]
    assert w.get("/api/deliveries").json["courier"]                      # sigue repartiendo
    assert w.get("/api/me").json["reserved"] == 1


def test_mejoremos_ayni_juntos(app):
    admin = user(app, "ana")              # la primera cuenta es administradora
    b = user(app, "beto")
    assert b.post("/api/feedback", json={"kind": "error", "body": "El mapa no carga en mi celular"}, headers=H).status_code == 200
    assert b.post("/api/feedback", json={"body": "?"}, headers=H).status_code == 400
    mine = b.get("/api/feedback").json
    assert not mine["all"] and len(mine["items"]) == 1
    allf = admin.get("/api/feedback").json
    assert allf["all"] and allf["items"][0]["kind"] == "error"
    assert admin.post(f"/api/feedback/{allf['items'][0]['id']}", json={"status": "hecho"}, headers=H).status_code == 200
    assert b.post(f"/api/feedback/{allf['items'][0]['id']}", json={"status": "visto"}, headers=H).status_code == 403


def test_push_cifrado_y_firma_vapid(app):
    """El aviso se cifra como pide el estándar (RFC 8291) y la firma VAPID es válida."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()      # noqa: E731
    unb = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))        # noqa: E731
    ua = ec.generate_private_key(ec.SECP256R1())
    ua_pub = ua.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    auth = b"0123456789abcdef"
    body = push.encrypt(b64(ua_pub), b64(auth), "¡Lazo acordado!".encode())
    salt, idlen = body[:16], body[20]
    as_pub, ct = body[21:21 + idlen], body[21 + idlen:]
    shared = ua.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + ua_pub + as_pub).derive(shared)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    assert AESGCM(cek).decrypt(nonce, ct, None) == "¡Lazo acordado!".encode() + b"\x02"
    # firma VAPID
    hdr = push._vapid_header("https://fcm.googleapis.com/fcm/send/abc")
    jwt, k = hdr[len("vapid t="):].split(", k=")
    h, p, sig = jwt.split(".")
    assert json.loads(unb(p))["aud"] == "https://fcm.googleapis.com"
    key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb(k))
    raw = unb(sig)
    key.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
               f"{h}.{p}".encode(), ec.ECDSA(hashes.SHA256()))
    # suscribirse
    c = user(app, "pia")
    assert c.get("/api/me").json["push_key"] == k
    assert c.post("/api/push/subscribe", json={"endpoint": "https://fcm.googleapis.com/fcm/send/xyz",
                                               "keys": {"p256dh": b64(ua_pub), "auth": b64(auth)}}, headers=H).status_code == 200
    assert c.post("/api/push/subscribe", json={"endpoint": "http://malo"}, headers=H).status_code == 400
