"""v0.8: prioridad de la oferta más antigua, Se busca solo con deseos sin lazo,
lo cumplido sale de la feria y va al historial, y el delivery completo."""
import sqlite3

import pytest

from ayni import rutas
from tests.test_v07 import H, app, loops, par, receiving, run, user  # noqa: F401


def edges_of(c):
    me = c.get("/api/me").json["id"]
    return [(e["offer"]["title"], e["want"]["title"]) for l in loops(c)["loops"] for e in l["edges"]
            if me in (e["giver"], e["receiver"])]


# ----------------------------------------------- 3) varias ofertas para un deseo
def test_deseo_antes_que_las_ofertas_gana_la_mas_antigua(app):
    """W desea en t0; X, Y y Z ofrecen en t1 < t2 < t3: el único lazo es W–X."""
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    x, y, z = user(app, "xavier"), user(app, "yesenia"), user(app, "zenon")
    for c in (x, y, z):
        par(c, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
        run(w)
    assert receiving(w) == ["almuerzo con pollo"]
    assert edges_of(w) == [("Almuerzo con pollo", "almuerzo con pollo")]
    assert edges_of(x) == [("Almuerzo con pollo", "almuerzo con pollo")]
    assert edges_of(y) == [] and edges_of(z) == []
    xid = x.get("/api/me").json["id"]
    assert loops(w)["loops"][0]["edges"][0]["giver"] == xid


def test_deseo_despues_de_las_ofertas_gana_la_mas_antigua(app):
    """X, Y y Z ofrecen antes; W desea en t4: el lazo es W–X."""
    x, y, z = user(app, "xavier"), user(app, "yesenia"), user(app, "zenon")
    for c in (x, y, z):
        par(c, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    xid = x.get("/api/me").json["id"]
    assert [e["giver"] for l in loops(w)["loops"] for e in l["edges"]] == [xid]
    assert edges_of(y) == [] and edges_of(z) == []


# ----------------------------------------------- 4) y 5) feria y Se busca
def test_feria_muestra_ofertas_con_lazo_y_se_busca_solo_deseos_sin_lazo(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    mira = user(app, "mirian")
    feria = [i["title"] for i in mira.get("/api/feria").json["items"]]
    assert "Almuerzo con pollo" in feria            # aunque ya tenga un lazo propuesto: se puede competir
    busca = {i["title"]: i for i in mira.get("/api/pedidos").json["items"]}
    # v0.13: el deseo en un lazo sigue en «Se busca», marcado «En un lazo» (inactivo) con su plazo
    assert busca["almuerzo con pollo"]["lazo"]["status"] == "propuesto" and busca["almuerzo con pollo"]["lazo"]["until"]
    assert busca["una planta zzz"]["lazo"] is None
    of = {i["title"]: i for i in mira.get("/api/feria").json["items"]}
    assert of["Almuerzo con pollo"]["lazo"]["status"] == "propuesto"


# ----------------------------------------------- 6) cumplido → fuera de la feria, al historial
def acordar(lid, *cs):
    for c in cs:
        c.post(f"/api/loops/{lid}/respond", json={"accept": True}, headers=H)


def code_of(c, edge_id):
    for l in loops(c)["loops"]:
        for e in l["edges"]:
            if e["id"] == edge_id and e.get("code"):
                return e["code"]


def test_cumplido_sale_de_feria_y_se_busca_y_va_al_historial(app):
    x = user(app, "xavier")
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    w = user(app, "wilma")
    par(w, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    run(w)
    l = loops(w)["loops"][0]
    acordar(l["id"], x, w)
    eid = l["edges"][0]["id"]
    r = x.post(f"/api/edges/{eid}/fulfill", json={"code": code_of(w, eid)}, headers=H)
    assert r.status_code == 200, r.json
    mira = user(app, "mirian")
    assert "Almuerzo con pollo" not in [i["title"] for i in mira.get("/api/feria").json["items"]]
    assert "almuerzo con pollo" not in [i["title"] for i in mira.get("/api/pedidos").json["items"]]
    hx, hw = x.get("/api/history").json, w.get("/api/history").json
    assert hx[0]["type"] == "dar" and hx[0]["title"] == "Almuerzo con pollo" and hx[0]["with"]["name"] == "Wilma"
    assert hw[0]["type"] == "recibir"
    assert any("registró la entrega" in n["body"] for n in w.get("/api/notifications").json)


# ----------------------------------------------- delivery
def test_delivery_completo_x_da_y_recibe_w_lleva(app):
    x = user(app, "xavier")          # da el almuerzo
    par(x, "Almuerzo con pollo", "una planta zzz", "alimentos", "otros")
    y = user(app, "yolanda")         # lo recibe en su casa
    par(y, "Clases de canto", "almuerzo con pollo", "arte", "alimentos")
    w = user(app, "walter")          # ofrece entregas
    par(w, "Delivery en moto por todo Quito", "una planta zzz", "entregas", "otros")
    run(x)
    l = next(l for l in loops(y)["loops"] if any(e["offer"]["title"] == "Almuerzo con pollo" for e in l["edges"]))
    acordar(l["id"], x, y)
    eid = l["edges"][0]["id"]
    assert [c["edge_id"] for c in y.get("/api/deliveries").json["can_request"]] == [eid]
    r = y.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela pequeña",
                                      "pair": {"category": "entregas", "title": "Delivery del almuerzo"},
                                      "delivery": {"edge_id": eid,
                                                   "pickup": {"lat": -0.2092, "lon": -78.4851, "addr": "Madrid y Andalucía N24"},
                                                   "drop": {"lat": -0.2012, "lon": -78.4294, "addr": "Francisco de Orellana y Pampite",
                                                            "ref": "casa verde"}}}, headers=H)
    assert r.status_code == 200, r.json
    did = y.get("/api/deliveries").json["mine"][0]["id"]
    r.json["id"] = did
    jobs = w.get("/api/deliveries").json
    assert jobs["courier"] and [j["id"] for j in jobs["jobs"]] == [did]
    assert jobs["jobs"][0]["drop_ref"] == "" and jobs["jobs"][0]["drop_addr"] == ""   # hasta tomarlo no ve la dirección
    assert jobs["jobs"][0]["pickup_barrio"] == "La Floresta" and jobs["jobs"][0]["route_min"]
    assert x.get("/api/deliveries").json["courier"] is False
    assert x.post(f"/api/deliveries/{did}/accept", headers=H).status_code == 403   # no lleva su propio intercambio
    # W lo toma y estima 20 minutos: el tiempo mostrado es el promedio con la ruta
    r = w.post(f"/api/deliveries/{did}/accept", json={"minutes": 20}, headers=H).json
    assert r["status"] == "asignado" and r["courier_min"] == 20
    if r["route_min"]:
        assert r["eta_min"] == round((r["route_min"] + 20) / 2)
    r = w.post(f"/api/deliveries/{did}/picked", headers=H).json
    assert r["status"] == "recogido"
    assert any("recogió" in n["body"] for n in y.get("/api/notifications").json)
    assert any("recogió" in n["body"] for n in x.get("/api/notifications").json)
    w.post(f"/api/deliveries/{did}/delivered", headers=H)
    # v0.10: el código del delivery lo tiene quien lo pidió (Yolanda), no quien dio la cosa
    dy = next(d for d in y.get("/api/deliveries").json["mine"] if d["id"] == did)
    assert dy["code"] and len(dy["code"]) == 4
    assert "code" not in next(d for d in x.get("/api/deliveries").json["involved"] if d["id"] == did)
    assert w.post(f"/api/deliveries/{did}/code", json={"code": "9999" if dy["code"] != "9999" else "0000"},
                  headers=H).status_code == 403
    r = w.post(f"/api/deliveries/{did}/code", json={"code": dy["code"]}, headers=H)
    assert r.status_code == 200 and r.json["status"] == "cumplido"
    assert [h["type"] for h in w.get("/api/history").json] == ["llevar"]
    # el intercambio sigue igual: Yolanda le da su código a Xavier
    x.post(f"/api/edges/{eid}/fulfill", json={"code": code_of(y, eid)}, headers=H)
    assert "delivery" in [h["type"] for h in y.get("/api/history").json]


def test_tiempo_sin_conductor_es_el_de_la_ruta():
    assert rutas.combinar(30, None) == 30
    assert rutas.combinar(30, 20) == 25
    assert rutas.combinar(None, 20) == 20


def test_franjas_hora_pico():
    import calendar
    # martes 8:00 en Quito = 13:00 UTC
    ts = calendar.timegm((2026, 12, 1, 13, 0, 0))
    f, n = rutas.franja(ts)
    assert f > 1.4 and "pico" in n
    ts = calendar.timegm((2026, 12, 6, 13, 0, 0))      # domingo
    assert rutas.franja(ts)[0] < 1.2
