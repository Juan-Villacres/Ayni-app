"""v0.13 (segunda tanda): las reglas de lazos tal como las definió el autor.

Capacidad solo al registrar el código (sin unidades comprometidas), 1 unidad para proponer,
sin techo para recibir, pausa de 4 días, lazos solo de dos personas, sin bonos ni retos en
vivo, la oferta más antigua primero, «En un lazo» con su plazo y «avísame», plazos de las
permanentes, aviso «entra al chat» con el tiempo restante, inactividad por dos lazos
seguidos disueltos, y borrar un par que está en un lazo solo propuesto."""
import time

from tests.test_v07 import H, app, loops, par, receiving, run, user  # noqa: F401
from tests.test_v13 import accept_all, db, fulfill, notes, only_loop


def test_capacidad_cambia_solo_al_registrar_el_codigo_y_sin_unidades_comprometidas(app):
    juan = user(app, "juan", capacity=1)
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    ana = user(app, "ana")
    par(ana, "Chompa de lana", "una lámpara zzz", "ropa", "hogar")
    beto = user(app, "beto")
    par(beto, "Lámpara de mesa", "clases de física", "hogar", "educacion")
    run(juan)
    # con 1 unidad Juan igual recibe la chompa y da física (nada queda «comprometido»)
    assert receiving(juan) == ["una chompa"] and receiving(beto) == ["clases de física"]
    c = db(app)
    assert c.execute("SELECT capacity FROM users WHERE username='juan'").fetchone()["capacity"] == 1
    lid = next(l["id"] for l in loops(juan)["loops"] if any(e["receiver"] == juan.get("/api/me").json["id"]
                                                            for e in juan.get(f"/api/loops/{l['id']}").json["edges"]))
    accept_all(lid, juan, ana)
    assert c.execute("SELECT capacity FROM users WHERE username='juan'").fetchone()["capacity"] == 1   # aceptar no mueve nada
    fulfill(ana, juan, lid)
    assert c.execute("SELECT capacity FROM users WHERE username='juan'").fetchone()["capacity"] == 2   # el código sí


def test_hace_falta_una_unidad_para_proponer_un_par(app):
    pobre = user(app, "pobre", capacity=0)
    r = pobre.post("/api/listings", json={"kind": "offer", "category": "otros", "title": "Clases de canto",
                                          "pair": {"category": "otros", "title": "una mesa"}}, headers=H)
    assert r.status_code == 403 and "1 unidad" in r.json["error"]


def test_sin_techo_para_recibir(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    rica = user(app, "rica", capacity=40)
    par(rica, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(x)
    assert receiving(rica) == ["almuerzo con pollo"]


def test_sin_bonos_en_los_duelos(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    y = user(app, "yolanda", capacity=15)
    par(y, "Clases de dibujo", "almuerzo con pollo", "arte", "alimentos")
    z = user(app, "zoila", capacity=6)
    par(z, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    c = db(app)
    c.execute("UPDATE users SET bonus=1 WHERE username='yolanda'")      # un bono viejo no cuenta
    c.commit()
    run(x)
    assert receiving(z) == ["almuerzo con pollo"] and receiving(y) == []


def test_la_oferta_mas_antigua_primero_y_si_no_se_concreta_la_siguiente(app):
    z1 = user(app, "zoe")
    par(z1, "Pan de masa madre", "una maceta zzz", "alimentos", "hogar")
    time.sleep(0.01)
    z2 = user(app, "zara")
    par(z2, "Pan de masa madre integral", "un cuaderno zzz", "alimentos", "educacion")
    x = user(app, "ximena")
    par(x, "Clases de dibujo", "pan de masa madre", "arte", "alimentos")
    run(x)
    lp = only_loop(x)
    assert "Zoe" in [m["name"] for m in lp["members"]]
    c = db(app)
    c.execute("UPDATE loops SET expires=? WHERE id=?", (time.time() - 1, lp["id"]))      # nadie aceptó
    c.commit()
    run(x)
    lp = only_loop(x)
    assert "Zara" in [m["name"] for m in lp["members"]]


def test_en_un_lazo_con_plazo_y_avisame_cuando_vuelva(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    mira = user(app, "mirian")
    it = next(i for i in mira.get("/api/feria").json["items"] if i["title"] == "Almuerzo con pollo")
    assert it["lazo"]["status"] == "propuesto" and 47 * 3600 < it["lazo"]["until"] - time.time() <= 48 * 3600
    assert mira.post(f"/api/listings/{it['id']}/watch", json={"on": True}, headers=H).json["watching"]
    assert next(i for i in mira.get("/api/feria").json["items"] if i["id"] == it["id"])["watching"]
    lid = only_loop(w)["id"]
    w.post(f"/api/loops/{lid}/respond", json={"accept": False}, headers=H)          # se disuelve
    assert any("vuelve a estar disponible" in n for n in notes(mira))
    it = next(i for i in mira.get("/api/feria").json["items"] if i["title"] == "Almuerzo con pollo")
    assert it["lazo"] is None and not it["watching"]


def test_permanente_un_dia_para_aceptar_y_un_dia_para_el_chat(app):
    x = user(app, "xavier")
    r = x.post("/api/listings", json={"kind": "offer", "category": "alimentos", "title": "Almuerzo con pollo",
                                      "permanent": True, "schedule": {"dias": ["Lun", "Mar"], "desde": "09:00", "hasta": "18:00"},
                                      "pair": {"category": "otros", "title": "una planta zzz"}}, headers=H)
    assert r.status_code == 200, r.json
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    lp = only_loop(w)
    assert lp["expires"] - time.time() <= 86400 + 5
    accept_all(lp["id"], x, w)
    e = w.get(f"/api/loops/{lp['id']}").json["edges"][0]
    assert e["chat_deadline"] - time.time() <= 86400 + 5


def test_avisar_usar_el_chat_dice_cuanto_falta(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    lid = only_loop(w)["id"]
    accept_all(lid, x, w)
    e = w.get(f"/api/loops/{lid}").json["edges"][0]
    assert w.post(f"/api/edges/{e['id']}/nudge", headers=H).status_code == 200
    assert any("se disuelve en 1 día" in n for n in notes(x))


def _expire_once(app, giver, wanter):
    """Propone un lazo entre giver (ofrece) y wanter (desea) y deja que expire sin que wanter acepte."""
    run(giver)
    lid = next(l["id"] for l in loops(wanter)["loops"] if l["status"] == "propuesto")
    giver.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H)
    c = db(app)
    c.execute("UPDATE loops SET expires=? WHERE id=?", (time.time() - 1, lid))
    c.commit()
    run(giver)


def test_dos_lazos_seguidos_disueltos_inactiva_15_dias_y_luego_hasta_regresar(app):
    x = user(app, "ximena")
    par(x, "Clases de dibujo", "pan de masa madre", "arte", "alimentos")
    a, b, c3, d = user(app, "ana"), user(app, "beto"), user(app, "carla"), user(app, "dario")
    par(a, "Pan de masa madre", "una maceta zzz", "alimentos", "hogar")
    _expire_once(app, a, x)                    # 1.ª vez que Ximena no acepta
    par(b, "Pan de masa madre integral", "un cuaderno zzz", "alimentos", "educacion")
    _expire_once(app, b, x)                    # 2.ª seguida → 15 días inactiva
    me = x.get("/api/me").json
    assert me["can_propose"]["ok"] is False and me["can_propose"]["inactive"]["until"] > time.time() + 14 * 86400
    assert any("15 días" in n for n in notes(x))
    mira = user(app, "mirian")
    assert "pan de masa madre" not in [i["title"] for i in mira.get("/api/pedidos").json["items"]]
    par(c3, "Pan de masa madre casero", "una silla zzz", "alimentos", "hogar")
    run(c3)
    assert loops(x)["loops"] == [] or all(l["status"] != "propuesto" for l in loops(x)["loops"])
    # pasan los 15 días: vuelve sola
    db_ = db(app)
    db_.execute("UPDATE users SET inactive_until=? WHERE username='ximena'", (time.time() - 1,))
    db_.commit()
    assert x.get("/api/me").json["can_propose"]["inactive"] is None
    _expire_once(app, c3, x)
    par(d, "Pan de masa madre de centeno", "una mesa zzz", "alimentos", "hogar")
    _expire_once(app, d, x)                    # segunda ocasión → hasta «Regresar a Ayni»
    me = x.get("/api/me").json
    assert me["can_propose"]["inactive"]["hold"] is True
    assert db_.execute("SELECT COUNT(*) n FROM listings l JOIN users u ON u.id=l.user_id WHERE u.username='ximena' "
                       "AND l.active IN (0,1)").fetchone()["n"] == 0          # sus pares expiraron
    me = x.post("/api/me/regresar", headers=H).json
    assert me["can_propose"]["ok"] is True and me["can_propose"]["inactive"] is None


def test_quien_acepta_y_entra_al_chat_no_suma_racha(app):
    x = user(app, "ximena")
    par(x, "Clases de dibujo", "pan de masa madre", "arte", "alimentos")
    a = user(app, "ana")
    par(a, "Pan de masa madre", "una maceta zzz", "alimentos", "hogar")
    _expire_once(app, a, x)
    assert db(app).execute("SELECT fail_streak FROM users WHERE username='ximena'").fetchone()["fail_streak"] == 1
    assert db(app).execute("SELECT fail_streak FROM users WHERE username='ana'").fetchone()["fail_streak"] == 0


def test_borrar_un_par_en_lazo_propuesto_lo_disuelve(app):
    x = user(app, "xavier")
    p = par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    lid = only_loop(w)["id"]
    oid = p["id"] if p.get("kind") == "offer" else p.get("offer", {}).get("id", p["id"])
    assert x.delete(f"/api/listings/{oid}", headers=H).status_code == 200
    assert db(app).execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"] == "disuelto"
    assert any("retiró su publicación" in n for n in notes(w))


def test_novedades_se_avisan_una_vez(app):
    from ayni import db as adb
    u = user(app, "vieja")
    c = db(app)
    c.execute("DELETE FROM app_flags")
    c.commit()
    adb.init(app.config["DATABASE"])
    adb.init(app.config["DATABASE"])
    assert sum("Dos novedades" in n for n in notes(u)) == 1
