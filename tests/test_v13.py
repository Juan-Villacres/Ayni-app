"""v0.13: veto por estado (único requisito para proponer pares), cada mitad del par sigue su
camino, una oferta en un solo lazo a la vez, chat obligatorio en dos días, avisos «entra al
chat» (máximo dos) y pausa de un día entre las personas de un lazo expirado o disuelto."""
import sqlite3
import time

from tests.test_v07 import H, app, loops, par, receiving, run, user  # noqa: F401


def db(app):
    c = sqlite3.connect(app.config["DATABASE"])
    c.row_factory = sqlite3.Row
    return c


def accept_all(lid, *clients):
    for c in clients:
        assert c.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H).status_code == 200


def only_loop(c):
    ls = loops(c)["loops"]
    assert len(ls) == 1, ls
    return ls[0]


def fulfill(giver, receiver, lid):
    e = next(e for e in receiver.get(f"/api/loops/{lid}").json["edges"] if e["code"])
    assert giver.post(f"/api/edges/{e['id']}/fulfill", json={"code": e["code"]}, headers=H).status_code == 200


def test_veto_por_estado_con_historico(app):
    juan, ana = user(app, "juan"), user(app, "ana")
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(juan, "Clases de química", "un almuerzo zzz", "educacion", "alimentos")
    # dos ofertas sin cumplir: no puede proponer un tercer par
    r = juan.post("/api/listings", json={"kind": "offer", "category": "educacion", "title": "Clases de álgebra",
                                         "pair": {"category": "otros", "title": "algo"}}, headers=H)
    assert r.status_code == 403
    # cumple una (con el código de quien recibe) y vuelve a poder
    par(ana, "Chompa de lana", "clases de física", "ropa", "educacion")
    run(juan)
    lid = only_loop(juan)["id"]
    accept_all(lid, juan, ana)
    fulfill(juan, ana, lid)
    par(juan, "Clases de álgebra", "un libro zzz", "educacion", "otros")
    # 1 cumplida + 2 sin cumplir: otra vez veto
    r = juan.post("/api/listings", json={"kind": "offer", "category": "educacion", "title": "Clases de cálculo",
                                         "pair": {"category": "otros", "title": "algo más"}}, headers=H)
    assert r.status_code == 403


def test_el_deseo_sigue_aunque_su_oferta_este_comprometida(app):
    """Caso real: la única oferta de Juan está en un lazo acordado; su deseo igual forma lazo."""
    juan, jd, jos = user(app, "juan"), user(app, "josedavid"), user(app, "jos")
    par(juan, "Clases de filosofía", "un almuerzo de seco de pollo", "educacion", "alimentos")
    par(jd, "Ají casero zzz", "clases de filosofía", "otros", "educacion")
    run(juan)
    lid = only_loop(juan)["id"]
    accept_all(lid, juan, jd)                 # la oferta de Juan queda comprometida
    par(jos, "Un súper seco de pollo de almuerzo", "clases de salsa zzz", "alimentos", "otros")
    run(juan)
    assert "un almuerzo de seco de pollo" in receiving(juan)


def test_deseo_saciado_no_frena_a_su_oferta(app):
    juan, ana, beto = user(app, "juan"), user(app, "ana"), user(app, "beto")
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(ana, "Chompa de lana", "una guitarra zzz", "ropa", "otros")
    run(juan)
    lid = only_loop(juan)["id"]               # lazo directo: Ana da la chompa a Juan
    accept_all(lid, juan, ana)
    fulfill(ana, juan, lid)                   # el deseo de Juan quedó saciado
    par(beto, "Pan zzz", "clases de física", "alimentos", "educacion")
    run(juan)
    me = juan.get("/api/me").json["id"]
    assert any(e["giver"] == me and l["status"] == "propuesto" for l in loops(juan)["loops"] for e in l["edges"])


def test_oferta_de_varias_unidades_en_un_solo_lazo_y_cuenta_uno(app):
    juan = user(app, "juan")
    par(juan, "Pan de masa madre", "una guitarra zzz", "alimentos", "otros", units=5)
    a, b = user(app, "ana"), user(app, "beto")
    par(a, "Chompa zzz", "pan", "ropa", "alimentos")
    par(b, "Libro zzz", "pan", "otros", "alimentos")
    run(juan)
    me = juan.get("/api/me").json["id"]
    mine = [l for l in loops(juan)["loops"] if any(e["giver"] == me for e in l["edges"])]
    assert len(mine) == 1                     # 5 unidades, pero un solo lazo a la vez
    cap0 = juan.get("/api/me").json["capacity"]
    lid = mine[0]["id"]
    other = a if loops(a)["loops"] else b
    accept_all(lid, juan, other)
    rcap0 = other.get("/api/me").json["capacity"]
    fulfill(juan, other, lid)
    assert round(juan.get("/api/me").json["capacity"] - cap0, 6) == -1
    assert round(other.get("/api/me").json["capacity"] - rcap0, 6) == 1


def _agreed(app):
    juan, ana = user(app, "juan"), user(app, "ana")
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(ana, "Chompa de lana", "clases de física", "ropa", "educacion")
    run(juan)
    lid = only_loop(juan)["id"]
    accept_all(lid, juan, ana)
    return juan, ana, lid


def notes(c):
    j = c.get("/api/notifications").json
    return [n["body"] for n in (j["items"] if isinstance(j, dict) else j)]


def test_entrega_se_disuelve_si_alguien_no_entra_al_chat(app):
    juan, ana, lid = _agreed(app)
    l = juan.get(f"/api/loops/{lid}").json
    assert l["edges"][0]["chat_deadline"] and l["edges"][0]["nudges_left"] == 2
    for x in l["edges"]:                                   # Juan entra a los dos chats; Ana a ninguno
        juan.get(f"/api/edges/{x['id']}/messages")
    c = db(app)
    c.execute("UPDATE edges SET chat_deadline=? WHERE loop_id=?", (time.time() - 1, lid))
    c.commit()
    run(juan)
    assert c.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"] == "disuelto"
    assert c.execute("SELECT COUNT(*) n FROM listings WHERE units_left=1 AND active=1").fetchone()["n"] == 4
    assert any("no entraste al chat" in b for b in notes(ana))
    assert not any("no entraste al chat" in b for b in notes(juan))
    run(juan)                                              # pausa de un día entre Juan y Ana
    assert loops(juan)["loops"] == []
    c.execute("UPDATE blocked_people SET until=?", (time.time() - 1,))
    c.commit()
    run(juan)
    assert len(loops(juan)["loops"]) == 1


def test_circulo_de_tres_son_lazos_de_dos_y_solo_se_disuelve_el_que_no_uso_el_chat(app):
    """v0.13: el círculo de tres se propone como tres lazos de dos personas; si en uno de ellos
    alguien no entra al chat, se disuelve solo ese, y los otros dos siguen."""
    a, b, cc = user(app, "ana"), user(app, "beto"), user(app, "carla")
    par(a, "Clases de guitarra", "pan de masa madre", "educacion", "alimentos")
    par(b, "Pan de masa madre", "una chompa de lana", "alimentos", "ropa")
    par(cc, "Chompa de lana", "clases de guitarra", "ropa", "educacion")
    run(a)
    ids = {cl.get("/api/me").json["id"]: cl for cl in (a, b, cc)}
    lids = sorted({l["id"] for cl in (a, b, cc) for l in loops(cl)["loops"]})
    assert len(lids) == 3
    for cl in (a, b, cc):
        for l in loops(cl)["loops"]:
            assert len(l["members"]) == 2
            cl.post(f"/api/loops/{l['id']}/respond", json={"accept": True}, headers=H)
    cid = cc.get("/api/me").json["id"]
    c = db(app)
    bad = c.execute("SELECT * FROM edges WHERE receiver_id=?", (cid,)).fetchone()     # lo que recibe Carla
    for e in c.execute("SELECT * FROM edges").fetchall():
        for u in (e["giver_id"], e["receiver_id"]):
            if not (e["id"] == bad["id"] and u == cid):          # Carla nunca abre ese chat
                ids[u].get(f"/api/edges/{e['id']}/messages")
    c.execute("UPDATE edges SET chat_deadline=?", (time.time() - 1,))
    c.commit()
    run(a)
    st = {r["id"]: r["status"] for r in c.execute("SELECT id, status FROM loops")}
    assert st[bad["loop_id"]] == "disuelto" and list(st.values()).count("acordado") == 2
    assert any("no entraste al chat" in x for x in notes(cc))
    assert not any("no entraste al chat" in x for x in notes(ids[bad["giver_id"]]))
    bid = bad["giver_id"]
    assert [tuple(r) for r in c.execute("SELECT a, b FROM blocked_people")] == [(min(bid, cid), max(bid, cid))]


def test_rechazo_busca_otra_persona_y_pausa_cuatro_dias(app):
    juan, ana = user(app, "juan"), user(app, "ana")
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(ana, "Chompa de lana", "clases de física", "ropa", "educacion")
    run(juan)
    lid = only_loop(juan)["id"]
    assert ana.post(f"/api/loops/{lid}/respond", json={"accept": False}, headers=H).status_code == 200
    c = db(app)
    assert c.execute("SELECT COUNT(*) n FROM blocked_pairs").fetchone()["n"] == 0
    until = c.execute("SELECT until FROM blocked_people").fetchone()["until"]
    assert 3.9 * 86400 < until - time.time() <= 4 * 86400
    run(juan)
    assert loops(juan)["loops"] == []                       # no se vuelve a proponer con Ana
    beto = user(app, "beto")
    par(beto, "Chompa de alpaca", "clases de física", "ropa", "educacion")
    run(juan)
    assert len(loops(juan)["loops"]) == 1                   # pero sí con otra persona
    c.execute("UPDATE blocked_people SET until=?", (time.time() - 1,))
    c.commit()


def test_numero_del_icono_cuenta_avisos_desde_la_ultima_vez(app):
    juan, ana = user(app, "juan"), user(app, "ana")
    juan.post("/api/opened", headers=H)
    time.sleep(0.01)
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(ana, "Chompa de lana", "clases de física", "ropa", "educacion")
    run(juan)
    assert juan.get("/api/me").json["badge"] >= 1
    juan.post("/api/opened", headers=H)
    assert juan.get("/api/me").json["badge"] == 0


def test_no_se_disuelve_si_ambos_entraron(app):
    juan, ana, lid = _agreed(app)
    for c_ in (juan, ana):
        for x in c_.get(f"/api/loops/{lid}").json["edges"]:
            c_.get(f"/api/edges/{x['id']}/messages")
    c = db(app)
    c.execute("UPDATE edges SET chat_deadline=? WHERE loop_id=?", (time.time() - 1, lid))
    c.commit()
    run(juan)
    assert c.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"] == "acordado"


def test_notificar_usar_el_chat_maximo_dos(app):
    juan, ana, lid = _agreed(app)
    eid = juan.get(f"/api/loops/{lid}").json["edges"][0]["id"]
    assert juan.post(f"/api/edges/{eid}/nudge", headers=H).json["left"] == 1
    assert juan.post(f"/api/edges/{eid}/nudge", headers=H).json["left"] == 0
    assert juan.post(f"/api/edges/{eid}/nudge", headers=H).status_code == 403


def test_notificar_solo_con_lazo_acordado(app):
    juan, ana = user(app, "juan"), user(app, "ana")
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(ana, "Chompa de lana", "clases de física", "ropa", "educacion")
    run(juan)
    l = only_loop(juan)
    assert juan.post(f"/api/edges/{l['edges'][0]['id']}/nudge", headers=H).status_code == 403


def test_lazo_expirado_pausa_un_dia_solo_a_esas_personas(app):
    juan, ana, beto = user(app, "juan"), user(app, "ana"), user(app, "beto")
    par(juan, "Clases de física", "una chompa", "educacion", "ropa")
    par(ana, "Chompa de lana", "clases de física", "ropa", "educacion")
    run(juan)
    lid = only_loop(juan)["id"]
    c = db(app)
    c.execute("UPDATE loops SET expires=? WHERE id=?", (time.time() - 1, lid))
    c.commit()
    run(juan)
    assert c.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"] == "expirado"
    until = c.execute("SELECT until FROM blocked_people").fetchone()["until"]
    assert 3.9 * 86400 < until - time.time() <= 4 * 86400          # v0.13: pausa de 4 días
    assert loops(juan)["loops"] == []
    # con otra persona Juan sí puede formar lazo de inmediato
    par(beto, "Chompa de alpaca", "clases de física", "ropa", "educacion")
    run(juan)
    assert len(loops(juan)["loops"]) == 1


# ------------------------------------------------ v0.12.14: comida (huecas ↔ alimentos)
def test_platos_distintos_ya_no_son_lo_mismo():
    from ayni.engine import semantic as S
    assert not S.lexical_flags("humitas", "encebollado")["anchor"]
    assert S.lexical_flags("almuerzo", "encebollado")["anchor"]          # un almuerzo lo cubre cualquier plato
    assert S.lexical_override("almuerzo seco de pollo", "un súper seco de pollo de almuerzo")
    assert S.related_categories("alimentos", "huecas")


def test_almuerzo_generico_y_menu_de_la_hueca():
    from ayni.engine import semantic as S
    from ayni.engine.matching import Offer, Want, compatible
    assert S.meal_generic("Un almuerzo") and S.meal_generic("algo de comer") and not S.meal_generic("almuerzo vegetariano")
    assert S.split_items("pinchos, empanadas de viento y morocho") == ["pinchos", "empanadas de viento", "morocho"]
    hueca = Offer(1, 1, "huecas", "Pinchos y más", "", "pinchos, empanadas de viento, morocho", "presencial", "Quito", hueca=True)
    assert compatible(hueca, Want(2, 2, "alimentos", "Almuerzo", "", "Quito"))
    assert compatible(hueca, Want(3, 2, "alimentos", "Morocho", "", "Quito"))           # un plato del menú
    assert compatible(hueca, Want(4, 2, "alimentos", "Pan de masa madre", "", "Quito")) is None


def test_nombre_de_la_hueca_no_cuenta_para_emparejar():
    from ayni.service import match_keywords
    l = {"keywords": "Donde la Joss, pinchos", "hueca": '{"name": "Donde la Joss"}'}
    assert match_keywords(l) == "pinchos"
