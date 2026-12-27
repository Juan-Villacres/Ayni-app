"""v0.12: Huecas (negocios de comida): nombre, dirección en el mapa, en la Feria y en el lazo."""
from tests.test_v07 import H, app, user  # noqa: F401

PLACE = {"lat": -0.2092, "lon": -78.4851, "addr": "Madrid E14-120 y Andalucía", "barrio": "La Floresta", "ref": "Toldo rojo"}


def _hueca(c, **kw):
    body = {"kind": "offer", "category": "huecas", "title": "Pinchos de pollo y de carne", "mode": "presencial",
            "description": "pinchos, empanadas, papi carne",
            "hueca": {"name": "Los Pinchos de Doña Rosa", "place": PLACE},
            "pair": {"category": "arte", "title": "Una acuarela de la ciudad"}}
    body.update(kw)
    return c.post("/api/listings", json=body, headers=H)


def test_hueca_requiere_nombre_y_direccion(app):
    r = user(app, "rosa")
    assert _hueca(r, hueca={"place": PLACE}).status_code == 400
    assert "nombre de la hueca" in _hueca(r, hueca={"place": PLACE}).json["error"]
    assert _hueca(r, hueca={"name": "Doña Rosa"}).status_code == 400            # sin mapa
    res = _hueca(r)
    assert res.status_code == 200, res.json
    h = res.json["hueca"]
    assert h["name"] == "Los Pinchos de Doña Rosa" and h["addr"].startswith("Madrid") and h["lat"] == PLACE["lat"]
    assert "Los Pinchos de Doña Rosa" in res.json["keywords"]       # se encuentra por su nombre


def test_hueca_en_la_feria_y_editable(app):
    r, a = user(app, "rosa"), user(app, "ana")
    lid = _hueca(r).json["id"]
    it = next(i for i in a.get("/api/feria?kind=offer").json["items"] if i["id"] == lid)
    assert it["hueca"]["name"] == "Los Pinchos de Doña Rosa" and it["category"] == "huecas"
    new = {**PLACE, "addr": "Av. Amazonas y Colón", "lat": -0.2035, "lon": -78.4950}
    out = r.patch(f"/api/listings/{lid}", json={"hueca": {"name": "Pinchos Rosa", "place": new}}, headers=H).json
    assert out["hueca"]["name"] == "Pinchos Rosa" and out["hueca"]["addr"] == "Av. Amazonas y Colón"
    cats = [c["key"] for c in a.get("/api/meta").json["categories"]] if a.get("/api/meta").status_code == 200 else None
    if cats:
        assert "huecas" in cats


def test_el_lazo_muestra_donde_esta_la_hueca(app):
    from tests.test_v07 import run, loops
    r, a = user(app, "rosa"), user(app, "ana")
    _hueca(r, pair={"category": "arte", "title": "Una acuarela de la ciudad"})
    a.post("/api/listings", json={"kind": "offer", "category": "arte", "title": "Una acuarela de la ciudad",
                                  "pair": {"category": "huecas", "title": "Pinchos de pollo y de carne"}}, headers=H)
    run(a)
    ls = loops(a)["loops"]
    assert ls, "debía formarse un lazo"
    l = a.get(f"/api/loops/{ls[0]['id']}").json
    e = next(x for x in l["edges"] if x["mine"] == "receive")
    assert e["offer"]["hueca"]["name"] == "Los Pinchos de Doña Rosa"
    assert e["offer"]["hueca"]["lat"] == PLACE["lat"]
