"""v0.9: revisión de la capacidad inicial con precios, bloqueos, moderación reforzada,
textos de avisos y delivery con mapa."""
import json
import random
import time

from ayni import db, moderation, precios
from tests.test_v07 import H, app, loops, par, run, user  # noqa: F401


def conn(app):
    c = db.connect(app.config["DATABASE"])
    return c


def fill(con, uid, other, give, get):
    now = time.time()
    lid = con.execute("INSERT INTO loops(kind, status, created, expires) VALUES ('directo','completado',?,?)", (now, now)).lastrowid
    for titles, (g, r) in ((give, (uid, other)), (get, (other, uid))):
        for t, cat in titles:
            o = con.execute("INSERT INTO listings(user_id, kind, category, title, keywords, description, mode, units, "
                            "units_left, active, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (g, "offer", cat, t, "", "", "presencial", 1, 0, 2, now)).lastrowid
            w = con.execute("INSERT INTO listings(user_id, kind, category, title, keywords, description, mode, units, "
                            "units_left, active, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (r, "want", cat, t, "", "", "presencial", 1, 0, 2, now)).lastrowid
            con.execute("INSERT INTO edges(loop_id, giver_id, receiver_id, offer_id, want_id, received) VALUES (?,?,?,?,?,?)",
                        (lid, g, r, o, w, now))


def test_reglas_de_ajuste():
    assert precios.ajuste([5, 5, 5]) == 2
    assert precios.ajuste([4, 5, 2]) == 1
    assert precios.ajuste([1, 1, 1]) == -2
    assert precios.ajuste([2, 1, 3]) == -1
    assert precios.ajuste([3, 3, 3]) == 0 and precios.ajuste([4, 1, 3]) == 0


def test_niveles_de_precio():
    assert precios.nivel("Calzar una muela", "", "salud") == 4
    assert precios.nivel("un almuerzo", "", "alimentos") == 2
    assert precios.nivel("Vendo laptop usada", "", "tecnologia") == 5
    assert precios.nivel("pan de masa madre", "", "alimentos") == 1


def test_revision_sube_con_cosas_muy_caras_y_no_pasa_del_barrio_mas_caro(app):
    a = user(app, "alba")
    b = user(app, "bruno")
    c = conn(app)
    ida, idb = a.get("/api/me").json["id"], b.get("/api/me").json["id"]
    caras = [("Vendo laptop usada", "tecnologia"), ("Planos de ingeniería para mi casa", "profesional"),
             ("Una computadora de escritorio", "tecnologia"), ("Celular nuevo", "tecnologia"), ("Laptop gamer", "tecnologia")]
    fill(c, ida, idb, caras, caras)
    cap0 = c.execute("SELECT capacity FROM users WHERE id=?", (ida,)).fetchone()["capacity"]
    r = precios.revisar(c, ida, 10.0, rng=random.Random(1))
    assert r["k"] == 2 and r["delta"] > 0
    mean, sd, lo, hi = precios.sigma_mean()
    assert r["r_new"] <= hi / mean + 1e-9
    u = c.execute("SELECT capacity, cap_reviewed, cap_origin FROM users WHERE id=?", (ida,)).fetchone()
    assert abs(u["capacity"] - (cap0 + r["delta"])) < 1e-6 and u["cap_reviewed"]
    assert json.loads(u["cap_origin"])["ajuste_sigma"] == 2
    assert precios.revisar(c, ida, 10.0) is None          # solo una vez


def test_revision_no_antes_de_5_y_5(app):
    a = user(app, "alba")
    b = user(app, "bruno")
    c = conn(app)
    ida, idb = a.get("/api/me").json["id"], b.get("/api/me").json["id"]
    fill(c, ida, idb, [("pan", "alimentos")] * 5, [("pan", "alimentos")] * 4)
    assert precios.revisar(c, ida, 10.0) is None


def test_bloquear_impide_mensajes_seguir_y_ver_perfil(app):
    a, b = user(app, "alba"), user(app, "bruno")
    ida, idb = a.get("/api/me").json["id"], b.get("/api/me").json["id"]
    b.post(f"/api/people/{ida}/follow", headers=H)
    assert a.post(f"/api/people/{idb}/block", headers=H).status_code == 200
    assert b.get(f"/api/people/{ida}").status_code == 404
    assert b.post(f"/api/people/{ida}/follow", headers=H).status_code >= 400
    assert b.post(f"/api/people/{ida}/messages", json={"body": "hola"}, headers=H).status_code >= 400
    assert a.get(f"/api/people/{idb}").json["i_blocked"] is True
    a.delete(f"/api/people/{idb}/block", headers=H)
    assert b.get(f"/api/people/{ida}").status_code == 200


def test_moderacion_reforzada():
    bad = ["vendo perico, 10 dólares el gramo", "fotos íntimas de una niña", "no le digas a tus padres que hablamos",
           "se buscan señoritas para trabajo en el exterior, viaje pagado", "vendo un bebe de 2 meses", "tusi"]
    ok = ["vendo perico australiano macho", "hierba luisa para agua aromática", "clases de natación para niñas",
          "vendo bebé reborn de juguete", "cristal templado para ventana", "vestido de primera comunión para niña"]
    assert all(moderation.check_text(t) for t in bad)
    assert not any(moderation.check_text(t) for t in ok)


def test_avisos_dicen_quien_da_y_quien_recibe(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    nw = [n["body"] for n in w.get("/api/notifications").json]
    nx = [n["body"] for n in x.get("/api/notifications").json]
    assert any("Xavier" in t and "ofrece «Almuerzo con pollo», que tú deseas" in t for t in nw)
    assert any("Wilma" in t and "desea «Almuerzo con pollo», que tú ofreces" in t for t in nx)
    assert not any("entrega directa" in t for t in nw + nx)


def test_pedir_delivery_exige_mapa_y_oferta(app):
    y = user(app, "yolanda")
    sin_mapa = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                             "pair": {"category": "entregas", "title": "Delivery de un paquete"}}, headers=H)
    assert sin_mapa.status_code == 400
    sin_dir = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                            "pair": {"category": "entregas", "title": "Delivery de un paquete"},
                                            "delivery": {"pickup": {"lat": -0.21, "lon": -78.49, "addr": ""},
                                                         "drop": {"lat": -0.20, "lon": -78.43, "addr": "Pampite y Orellana"}}}, headers=H)
    assert sin_dir.status_code == 400
    ok = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                       "pair": {"category": "entregas", "title": "Delivery de un paquete"},
                                       "delivery": {"item": "Un paquete",
                                                    "pickup": {"lat": -0.2092, "lon": -78.4851, "addr": "Madrid y Andalucía"},
                                                    "drop": {"lat": -0.2012, "lon": -78.4294, "addr": "Pampite y Orellana"}}}, headers=H)
    assert ok.status_code == 200
    d = y.get("/api/deliveries").json["mine"][0]
    assert d["role"] == "pide" and d["pickup_barrio"] == "La Floresta" and d["route_min"]
    # el deseo de delivery no entra a «Se busca» (lo toma un repartidor directamente)
    assert "Delivery de un paquete" not in [i["title"] for i in user(app, "mira").get("/api/pedidos").json["items"]]
