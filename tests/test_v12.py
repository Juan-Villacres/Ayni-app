"""v0.12: requisito mínimo para proponer pares, eliminar el par, editar, «Tus publicaciones»,
fin del mes de las ofertas permanentes, códigos sin límite y de Moderación, mensajes de
Moderación, recordatorio de 12 h, penalizaciones, lazos que caducan, seguir y términos."""
import sqlite3
import time

from ayni import service
from tests.test_v07 import H, app, loops, par, run, user  # noqa: F401
from tests.test_v08 import acordar, code_of
from tests.test_v11 import _mine, _pedir, cumplir, perm_par, sql


def test_requisito_minimo_por_cada_dos_pares_una_oferta_cumplida(app):
    x = user(app, "xavier")
    assert x.get("/api/me").json["can_propose"]["ok"]
    par(x, "Almuerzo con pollo", "una planta xqz", "alimentos", "otros")
    assert x.get("/api/me").json["can_propose"] == {"ok": True, "open": 1, "penalty_until": None, "reason": "", "inactive": None}
    par(x, "Clases de guitarra", "un libro xqz", "educacion", "otros")
    cp = x.get("/api/me").json["can_propose"]
    assert not cp["ok"] and cp["open"] == 2 and "al menos una" in cp["reason"]
    # bloqueado por todos los caminos: publicar, «se me antoja» y pedir un delivery
    r = x.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                      "pair": {"category": "otros", "title": "unas semillas xqz"}}, headers=H)
    assert r.status_code == 403 and r.json["blocked"]
    w = user(app, "wilma")
    par(w, "Pan de yuca", "una maceta xqz", "alimentos", "otros")
    pan = next(i for i in x.get("/api/feria").json["items"] if i["title"] == "Pan de yuca")
    r = x.post(f"/api/feria/{pan['id']}/antojo", json={"offer": {"category": "arte", "title": "Dibujos"}}, headers=H)
    assert r.status_code == 403 and r.json["blocked"]
    # al cumplir una de sus dos ofertas, vuelve a poder proponer
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    cumplir(x, w)
    assert x.get("/api/me").json["can_propose"]["ok"]


def test_eliminar_el_par_y_editar_la_oferta(app):
    x = user(app, "xavier")
    o = par(x, "Almuerzo con pollo", "una planta xqz", "alimentos", "otros")
    pares = x.get("/api/pairs").json["pairs"]
    assert len(pares) == 1 and pares[0]["can_delete"] and pares[0]["can_edit"]
    assert not pares[0]["offer"]["done"] and not pares[0]["want"]["done"]
    # editar reemplaza la oferta (no crea otra)
    r = x.patch(f"/api/listings/{o['id']}", json={"title": "Almuerzo vegano", "category": "alimentos", "mode": "envio",
                                                  "description": "Con quinua", "units": 3}, headers=H)
    assert r.status_code == 200 and r.json["title"] == "Almuerzo vegano" and r.json["mode"] == "envio" and r.json["units"] == 3
    assert len(x.get("/api/pairs").json["pairs"]) == 1
    # eliminar desde el deseo elimina el par entero
    assert x.delete(f"/api/listings/{pares[0]['want']['id']}", headers=H).status_code == 200
    assert x.get("/api/pairs").json["pairs"] == []
    assert all(i["title"] != "Almuerzo vegano" for i in x.get("/api/feria").json["items"])


def test_si_el_deseo_ya_se_satisfizo_no_se_elimina_solo_se_edita(app):
    x = user(app, "xavier")
    par(x, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    y = user(app, "yolanda")
    par(y, "Almuerzo con pollo", "una planta xqz", "alimentos", "otros")
    run(x)
    cumplir(y, x)                         # Xavier recibió su almuerzo; aún debe sus clases
    pr = next(p for p in x.get("/api/pairs").json["pairs"] if p["offer"]["title"] == "Clases de canto")
    assert pr["want"]["done"] and not pr["offer"]["done"] and not pr["can_delete"] and pr["can_edit"]
    r = x.delete(f"/api/listings/{pr['offer']['id']}", headers=H)
    assert r.status_code == 409 and "edítala" in r.json["error"]
    # Yolanda cumplió su oferta pero su deseo aún no se satisface: el par sigue, marcado
    py = next(p for p in y.get("/api/pairs").json["pairs"] if p["offer"]["title"] == "Almuerzo con pollo")
    assert py["offer"]["done"] and not py["want"]["done"] and py["can_delete"]


def test_permanente_deseo_no_especificado_y_fin_del_mes(app):
    x = user(app, "xavier")
    o = perm_par(x, "Almuerzo con pollo", "una planta xqz")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    out, _ = cumplir(x, w)
    ren = out["renewed"]
    pares = x.get("/api/pairs").json["pairs"]
    nueva = next(p for p in pares if p["offer"]["id"] == ren["offer_id"])
    assert nueva["want"] is None and nueva["reservation"] == ren["reservation_id"]       # «Deseo aún no especificado»
    # termina el mes: sale de la Feria y se pregunta si renovar
    sql(app, "UPDATE listings SET perm_until=? WHERE id=?", time.time() - 10, ren["offer_id"])
    run(x)
    assert all(i["id"] != ren["offer_id"] for i in w.get("/api/feria").json["items"])
    n = x.get("/api/notifications").json[0]
    assert "renovarla" in n["body"] and n["link"] == f"#/renovar/{ren['offer_id']}"
    r = x.post(f"/api/listings/{ren['offer_id']}/renew", headers=H)
    assert r.status_code == 200 and r.json["permanent"]["vigente"]
    assert any(i["id"] == ren["offer_id"] for i in w.get("/api/feria").json["items"])
    assert o["id"] != ren["offer_id"]


def test_codigos_sin_limite_y_codigo_de_moderacion(app):
    admin = user(app, "ana")
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta xqz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    l = loops(w)["loops"][0]
    acordar(l["id"], x, w)
    eid = next(e["id"] for e in l["edges"] if e["offer"]["title"] == "Almuerzo con pollo")
    bad = "0000" if code_of(w, eid) != "0000" else "1111"
    for _ in range(9):                              # sin límite de intentos
        assert x.post(f"/api/edges/{eid}/fulfill", json={"code": bad}, headers=H).status_code == 403
    # Wilma no da el código: Xavier lo reporta y Moderación le genera uno válido
    from tests.test_compliance import jpeg
    r = x.post(f"/api/edges/{eid}/claim", data={"explanation": "Entregué el almuerzo el sábado a las 13:00",
                                                "photos": [(jpeg(), "a.jpg")]},
               headers=H, content_type="multipart/form-data")
    assert r.status_code == 200
    pid = admin.get("/api/mod/queue").json["proofs"][0]["id"]
    code = admin.post(f"/api/mod/proofs/{pid}/code", headers=H).json["code"]
    assert code in x.get("/api/modchat").json[-1]["body"]
    assert x.post(f"/api/edges/{eid}/fulfill", json={"code": code}, headers=H).status_code == 200


def test_delivery_codigo_en_el_aviso_recordatorio_12h_y_reclamo(app):
    admin = user(app, "ana")
    wl = user(app, "walter")
    par(wl, "Delivery en moto por todo Quito", "una planta xqz", "entregas", "otros")
    y = user(app, "yolanda")
    did = _pedir(y)
    assert y.get("/api/me").json["delivery_counts"]["pedir"] == 1
    assert wl.get("/api/me").json["delivery_counts"] == {"pedir": 0, "recoger": 1, "involucrado": 0, "total": 1}
    wl.post(f"/api/deliveries/{did}/accept", json={}, headers=H)
    for a in ("picked", "delivered"):
        wl.post(f"/api/deliveries/{did}/{a}", headers=H)
    code = _mine(y, did)["code"]
    assert any(code in n["body"] for n in y.get("/api/notifications").json)       # el aviso trae el código
    sql(app, "UPDATE deliveries SET delivered=? WHERE id=?", time.time() - 13 * 3600, did)
    run(y)
    msg = y.get("/api/modchat").json[-1]
    assert msg["auto"] and "12 horas" in msg["body"] and "un mes sin" in msg["body"] and "una sola vez" in msg["body"]
    assert y.get("/api/me").json["mod_unread"] == 0          # se marcó leído al abrirlo
    y.post("/api/modchat", json={"body": "Se lo di en la puerta, quizá lo anotó mal."}, headers=H)
    chats = admin.get("/api/mod/chats").json
    assert chats[0]["unread"] == 1 and chats[0]["user"]["name"] == "Yolanda"
    # quien repartió reclama; Moderación le da un código válido
    r = wl.post(f"/api/deliveries/{did}/claim", data={"explanation": "Entregué el paquete a las 15:00 en la puerta"},
                headers=H, content_type="multipart/form-data")
    assert r.status_code == 200
    pid = admin.get("/api/mod/queue").json["proofs"][0]["id"]
    c2 = admin.post(f"/api/mod/proofs/{pid}/code", headers=H).json["code"]
    assert wl.post(f"/api/deliveries/{did}/code", json={"code": c2}, headers=H).json["status"] == "cumplido"


def test_penalizacion_y_expulsion(app):
    admin = user(app, "ana")
    b = user(app, "beto")
    bid = b.get("/api/me").json["id"]
    assert admin.post(f"/api/mod/penalize/{bid}", json={"kind": "1m"}, headers=H).status_code == 200
    cp = b.get("/api/me").json["can_propose"]
    assert not cp["ok"] and "reevalúe" in cp["reason"]
    r = b.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela",
                                      "pair": {"category": "otros", "title": "unas semillas xqz"}}, headers=H)
    assert r.status_code == 403 and r.json["blocked"]
    admin.post(f"/api/mod/penalize/{bid}", json={"kind": "lift"}, headers=H)
    assert b.get("/api/me").json["can_propose"]["ok"]
    par(b, "Pan de yuca", "una maceta xqz", "alimentos", "otros")
    admin.post(f"/api/mod/chats/{bid}", json={"body": "Hola Beto"}, headers=H)
    assert b.get("/api/me").json["mod_unread"] == 3        # penalización, levantamiento y saludo
    assert admin.post(f"/api/mod/penalize/{bid}", json={"kind": "ban"}, headers=H).status_code == 200
    p = admin.get(f"/api/people/{bid}")
    assert p.status_code != 200 or p.json["name"] == "Usuario bloqueado por atentar contra las normas de la comunidad"
    assert all(i["title"] != "Pan de yuca" for i in admin.get("/api/feria").json["items"])
    assert b.post("/api/login", json={"username": "beto", "password": "secreto1"}, headers=H).status_code != 200


def test_lazo_con_oferta_permanente_caduca_en_un_dia_y_se_busca_otra_persona(app):
    x = user(app, "xavier")
    perm_par(x, "Almuerzo con pollo", "una planta xqz")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    l = loops(w)["loops"][0]
    assert 0.9 * 86400 < l["expires"] - time.time() < 1.1 * 86400
    # nadie acepta: caduca, y Wilma no vuelve a ser emparejada con la misma oferta
    sql(app, "UPDATE loops SET expires=? WHERE id=?", time.time() - 1, l["id"])
    run(w)
    assert all(lp["status"] != "propuesto" for lp in loops(w)["loops"])
    v = user(app, "valeria")
    par(v, "Almuerzo con pollo y arroz", "unas semillas xqz", "alimentos", "otros")
    run(w)
    nuevo = next(lp for lp in loops(w)["loops"] if lp["status"] == "propuesto")
    vid = v.get("/api/me").json["id"]
    assert any(e["giver"] == vid for e in nuevo["edges"])


def test_seguir_avisa_ofertas_salvo_que_diga_que_no(app):
    a = user(app, "ana")
    b = user(app, "beto")
    c = user(app, "carla")
    bid = b.get("/api/me").json["id"]
    a.post(f"/api/people/{bid}/follow", headers=H)
    c.post(f"/api/people/{bid}/follow", headers=H)
    c.post(f"/api/people/{bid}/follow", json={"notify": False}, headers=H)
    par(b, "Pan de yuca", "una maceta xqz", "alimentos", "otros")
    assert any("Pan de yuca" in n["body"] for n in a.get("/api/notifications").json)
    assert not any("Pan de yuca" in n["body"] for n in c.get("/api/notifications").json)


def test_terminos_buscar_personas_y_portada(app):
    c = app.test_client()
    r = c.post("/api/register", json={"username": "nuevo", "password": "secreto1", "barrio": "La Floresta",
                                      "display_name": "Nuevo", "city": "Quito", "birth_year": 1990})
    assert r.status_code == 400 and "términos" in r.json["error"]
    a = user(app, "ana")
    assert a.get("/api/me").json["terms_accepted"]
    b = user(app, "beto")
    par(b, "Pan de yuca", "una maceta xqz", "alimentos", "otros")
    assert [p["name"] for p in a.get("/api/people/search").json] == ["Beto"]       # sugerencias: la Feria
    assert [p["name"] for p in a.get("/api/people/search?q=bet").json] == ["Beto"]
    assert a.patch("/api/me", json={"cover_pos": 30}, headers=H).json["cover_pos"] == 30
    # un usuario antiguo sin aceptar: se le pide aceptar
    sql(app, "UPDATE users SET terms_accepted=NULL WHERE username='ana'")
    assert not a.get("/api/me").json["terms_accepted"]
    assert a.post("/api/me/terms", headers=H).json["terms_accepted"]


def test_permanente_renovada_cuenta_como_par_sin_cumplir(app):
    """La regla cuenta, en este momento, los pares con la oferta sin cumplir (ocasionales y
    permanentes).  La oferta renovada de una permanente está sin cumplir: con ella y una
    ocasional sin cumplir son dos, y no se puede proponer otro par."""
    from ayni import service, db
    j = user(app, "jhon")
    jid = j.get("/api/me").json["id"]
    con = db.connect(app.config["DATABASE"])
    now = __import__("time").time()
    w1 = con.execute("INSERT INTO listings(user_id,kind,category,title,created) VALUES (?,?,?,?,?)", (jid, "want", "otros", "Consulta", now)).lastrowid
    a = con.execute("INSERT INTO listings(user_id,kind,category,title,created,pair_id,permanent,perm_until,active) VALUES (?,?,?,?,?,?,1,?,2)",
                    (jid, "offer", "hogar", "Repisas", now, w1, now + 9e5)).lastrowid
    con.execute("UPDATE listings SET series_id=? WHERE id=?", (a, a))
    con.execute("INSERT INTO listings(user_id,kind,category,title,created,pair_id,permanent,perm_until,active,series_id) VALUES (?,?,?,?,?,?,1,?,1,?)",
                (jid, "offer", "hogar", "Repisas", now, w1, now + 9e5, a))
    w2 = con.execute("INSERT INTO listings(user_id,kind,category,title,created) VALUES (?,?,?,?,?)", (jid, "want", "otros", "Algo", now)).lastrowid
    con.execute("INSERT INTO listings(user_id,kind,category,title,created,pair_id) VALUES (?,?,?,?,?,?)", (jid, "offer", "arte", "Cuadro", now, w2))
    con.commit()
    assert service.open_pairs(con, jid) == 2 and not service.can_propose(con, jid)["ok"]
