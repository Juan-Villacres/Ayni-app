"""Delivery: X da algo a Y y W (quien ofrece entregas) lo lleva.

Estados:  buscando → asignado → recogido → entregado → cumplido   (o cancelado)

  · Pide el delivery cualquiera de las dos personas del intercambio, cuando el
    lazo ya está acordado.  Se calcula el tiempo de la ruta (ayni/rutas.py).
  · Quienes ofrecen entregas ven el pedido y una persona lo toma; puede decir
    cuánto cree que tardará («según tu experiencia…»).  El tiempo que se muestra
    es el promedio entre la ruta y su estimado; sin estimado, el de la ruta.
  · W aprieta «Recogí» en casa de X (se avisa a X y a Y, con la hora estimada
    de llegada) y «Entregué» en casa de Y.
  · v0.10: quien PIDIÓ el delivery tiene su código y se lo da a W al recibir; con
    él W registra que cumplió (cuenta como una oferta cumplida suya).  Si el
    delivery es de un intercambio, Y además le da su código a X, como siempre.
  · v0.11: al tomar el pedido se lee (si la persona lo permite) dónde está quien
    reparte, y el tiempo suma dos tramos: de ahí a la recogida, y de la recogida a
    la entrega.  Se promedia con lo que estima quien reparte, como antes.
  · v0.11: competencia, como en el resto de la red.  Si varias personas reparten,
    un pedido le llega primero a quien tiene prioridad (quien la eligió en la Feria,
    luego quien reparte en ese sector, luego la oferta de reparto más antigua): tiene
    PRIORIDAD_MIN minutos para tomarlo antes de que le llegue a la siguiente.  Si a
    quien reparte le llegan varios pedidos, los ve ordenados como en las disputas:
    primero quien tiene menos capacidad de acceso.
"""
from __future__ import annotations

import time

from . import db, rutas, service
from .engine import semantic
from .service import Forbidden, name, notify

ESTADOS = ("buscando", "asignado", "recogido", "entregado", "cumplido", "cancelado")


def is_courier(con, uid: int) -> bool:
    """Ofrece entregas: una oferta activa en la categoría Delivery, o cuyo texto
    sea de entregas (repartidor, motorizado, mensajería, delivery…)."""
    for r in con.execute("SELECT category, title, keywords FROM listings WHERE user_id=? AND kind='offer' "
                         "AND active=1", (uid,)):
        if r["category"] == "entregas":
            return True
        _, concepts, _ = semantic._profile(f"{r['title']} {r['keywords'] or ''}")
        if "entregas" in concepts:
            return True
    return False


PRIORIDAD_MIN = 3


def courier_since(con, uid: int) -> float:
    """Desde cuándo ofrece entregas (la oferta vigente más antigua; las permanentes
    toman la hora de su última renovación)."""
    r = con.execute("SELECT MIN(created) t FROM listings WHERE user_id=? AND kind='offer' AND active=1 "
                    "AND category='entregas'", (uid,)).fetchone()
    if r and r["t"]:
        return r["t"]
    r = con.execute("SELECT MIN(created) t FROM listings WHERE user_id=? AND kind='offer' AND active=1", (uid,)).fetchone()
    return (r["t"] if r and r["t"] else time.time())


def queue(con, d, cs: list[int] | None = None) -> list[int]:
    """Orden en que el pedido le llega a quienes reparten."""
    parties = {d["origin_id"], d["dest_id"], d["requester_id"]}
    sec = rutas.sector(d["pickup_barrio"])
    out = []
    for c in (cs if cs is not None else couriers(con)):
        if c in parties:
            continue
        out.append((c != d["prefer_id"], sec not in courier_sectors(con, c), courier_since(con, c), c))
    return [t[-1] for t in sorted(out)]


def ready_at(con, d, uid: int, q: list[int] | None = None) -> float | None:
    q = q if q is not None else queue(con, d)
    if uid not in q:
        return None
    return d["created"] + q.index(uid) * PRIORIDAD_MIN * 60


def _hora(ts: float) -> str:
    return time.strftime("%H:%M", time.gmtime(ts - 5 * 3600))      # hora de Quito


_CACHE: dict = {}


def couriers(con) -> list[int]:
    """Quienes reparten.  Se recuerda mientras no cambien las ofertas (es una consulta frecuente)."""
    k = tuple(con.execute("SELECT (SELECT file FROM pragma_database_list WHERE name='main'), MAX(id), COUNT(*), "
                          "SUM(active), MAX(created) FROM listings WHERE kind='offer'").fetchone())
    if k in _CACHE:
        return _CACHE[k]
    ids = [r["user_id"] for r in con.execute("SELECT DISTINCT user_id FROM listings WHERE kind='offer' AND active=1")]
    out = [u for u in ids if is_courier(con, u)]
    _CACHE.clear()
    _CACHE[k] = out
    return out


def _get(con, did):
    d = con.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone()
    if not d:
        raise Forbidden("Ese delivery no existe.")
    return d


def _col(d, k):
    return d[k] if k in d.keys() else None


def parties(d) -> dict[int, list[str]]:
    """v0.12: quienes siguen el delivery y su papel: quien lo pidió, quien entrega la
    encomienda al repartidor y quien la recibe (si están en Ayni).  En un intercambio
    acordado, quien da entrega y quien recibe recibe."""
    out: dict[int, list[str]] = {}

    def add(uid, label):
        if uid:
            out.setdefault(uid, [])
            if label not in out[uid]:
                out[uid].append(label)
    add(d["requester_id"], "Pidió el delivery")
    add(_col(d, "sender_id") or (d["origin_id"] if d["edge_id"] else None), "Entrega la encomienda")
    add(_col(d, "receiver_id") or (d["dest_id"] if d["edge_id"] else None), "Recibe la encomienda")
    return out


def receiver_of(d):
    return _col(d, "receiver_id") or (d["dest_id"] if d["edge_id"] else None)


def _tell(con, d, body, skip=(), sound=None, link="#/delivery"):
    """Avisa a todas las personas del delivery (menos a quien hizo la acción)."""
    for u in parties(d):
        if u not in skip and u != d["courier_id"]:
            notify(con, u, body, link=_link_for(d, u) if link == "#/delivery" else link, sound=sound)


def _link_for(d, uid):
    return "#/delivery" if uid == d["requester_id"] else "#/delivery/involucrado"


def eta_parts(d) -> dict:
    """Minutos: hasta recoger, total (al tomar el pedido) y lo que falta después de «Recogí»."""
    keys = d.keys() if hasattr(d, "keys") else d
    approach = d["approach_min"] if "approach_min" in keys else None
    route, cm = d["route_min"], d["courier_min"]
    osm_total = (approach or 0) + route if route else None
    share = route / (approach + route) if (route and approach) else 1.0
    return {"to_pickup": rutas.combinar(approach, cm * (1 - share) if (cm and approach) else None) if approach else None,
            "total": rutas.combinar(osm_total, cm),
            "rest": rutas.combinar(route, cm * share if cm else None)}


def eta_minutes(d) -> float | None:
    p = eta_parts(d)
    return p["rest"] if d["status"] in ("recogido", "entregado", "cumplido") else p["total"]


def _approach(d, lat, lon) -> float | None:
    """Minutos desde donde está quien reparte hasta la recogida (si dio su ubicación)."""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-0.6 <= lat <= 0.25 and -78.9 <= lon <= -78.1) or d["pickup_lat"] is None:
        return None
    est = rutas.estimar_puntos(lat, lon, d["pickup_lat"], d["pickup_lon"])
    return float(est["minutos"]) if est else None


NO_DELIVERY = {"entregas", "educacion", "cuidados", "salud", "profesional", "oficios", "transporte"}


def _point(p: dict | None, label: str) -> dict:
    """Valida un punto del formulario: mapa (obligatorio), dirección con calles y número
    (obligatoria), barrio y referencia (opcionales)."""
    p = p or {}
    try:
        lat, lon = float(p.get("lat")), float(p.get("lon"))
    except (TypeError, ValueError):
        raise Forbidden(f"Marca en el mapa el lugar de {label}.")
    if not (-0.6 <= lat <= 0.25 and -78.9 <= lon <= -78.1):
        raise Forbidden(f"El lugar de {label} debe estar dentro del Distrito Metropolitano de Quito.")
    addr = (p.get("addr") or "").strip()
    if len(addr) < 3:
        raise Forbidden(f"Escribe la calle principal del lugar de {label}.")
    barrio = (p.get("barrio") or "").strip() or rutas.nearest_barrio(lat, lon) or ""
    return {"lat": lat, "lon": lon, "addr": addr[:200], "barrio": barrio[:80], "ref": (p.get("ref") or "").strip()[:200]}


def _member(con, v, uid):
    """Id de una persona de Ayni elegida en el formulario («yo» = quien pide)."""
    if v in (None, "", 0, "0"):
        return None
    if v == "yo":
        return uid
    try:
        v = int(v)
    except (TypeError, ValueError):
        return None
    r = con.execute("SELECT id FROM users WHERE id=? AND suspended=0", (v,)).fetchone()
    if not r:
        raise Forbidden("No encontramos a esa persona en Ayni. Elígela de la lista o deja la casilla vacía.")
    return v


def create(con, uid: int, want_id: int, pickup: dict, drop: dict, item: str = "", note: str = "",
           edge_id: int | None = None, prefer_id: int | None = None, sender=None, receiver=None) -> int:
    """Pedido de delivery.  Siempre va con un par oferta–deseo de quien pide: el deseo
    (categoría Entregas/Delivery) es este delivery; la oferta va a la Feria como cualquiera.
    Si viene de un intercambio acordado (edge_id), se recoge donde quien da y se lleva
    a quien recibe, y la cadena de códigos es la de la v0.8 (Y → X → W)."""
    a, b = _point(pickup, "recogida"), _point(drop, "entrega")
    origin = dest = uid
    sender_id, receiver_id = _member(con, sender, uid), _member(con, receiver, uid)
    if edge_id:
        e = con.execute("SELECT e.*, l.status, o.category ocat FROM edges e JOIN loops l ON l.id=e.loop_id "
                        "JOIN listings o ON o.id=e.offer_id WHERE e.id=?", (edge_id,)).fetchone()
        if not e:
            raise Forbidden("Ese intercambio no existe.")
        if uid not in (e["giver_id"], e["receiver_id"]):
            raise Forbidden("Solo quien da o quien recibe puede pedir el delivery.")
        if e["status"] != "acordado" or e["received"]:
            raise Forbidden("El delivery se pide cuando el lazo ya está acordado y antes de la entrega.")
        if e["ocat"] in NO_DELIVERY:
            raise Forbidden("Este intercambio es un servicio: no hay nada que llevar.")
        if con.execute("SELECT 1 FROM deliveries WHERE edge_id=? AND status<>'cancelado'", (edge_id,)).fetchone():
            raise Forbidden("Ya hay un delivery para este intercambio.")
        origin, dest = e["giver_id"], e["receiver_id"]
        sender_id, receiver_id = origin, dest
        item = service.listing_title(con, e["offer_id"])
    item = (item or "").strip()[:120] or "Un encargo"
    est = rutas.estimar_puntos(a["lat"], a["lon"], b["lat"], b["lon"])
    now = time.time()
    cur = con.execute(
        "INSERT INTO deliveries(edge_id, want_id, requester_id, origin_id, dest_id, item, pickup_barrio, pickup_ref, "
        "pickup_addr, pickup_lat, pickup_lon, drop_barrio, drop_ref, drop_addr, drop_lat, drop_lon, note, route_min, "
        "route_km, code, prefer_id, created, sender_id, receiver_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (edge_id, want_id, uid, origin, dest, item, a["barrio"], a["ref"], a["addr"], a["lat"], a["lon"],
         b["barrio"], b["ref"], b["addr"], b["lat"], b["lon"], (note or "").strip()[:300],
         est["minutos"] if est else None, est["km"] if est else None, service.new_code(), prefer_id, now,
         sender_id, receiver_id))
    did = cur.lastrowid
    if want_id:     # el deseo de delivery lo toma un repartidor directamente, no entra a las rondas
        con.execute("UPDATE listings SET units_left=0 WHERE id=? AND user_id=?", (want_id, uid))
    d = _get(con, did)
    # v0.12: quienes entregan o reciben la encomienda (si están en Ayni) siguen el delivery
    # igual que quien lo pidió; el aviso suena y vibra.
    for p, labels in parties(d).items():
        if p == uid:
            continue
        papel = " y ".join(x.lower() for x in labels)
        notify(con, p, f"📦 {name(con, uid)} te incluyó en un delivery: «{item}» ({papel}). Podrás seguir al "
                       "repartidor en Delivery → Involucrado en una entrega.", link="#/delivery/involucrado", sound="delivery")
    for k, c in enumerate(queue(con, d)):
        ruta = f"«{item}», de {a['barrio'] or 'recogida'} a {b['barrio'] or 'entrega'}"
        if c == prefer_id:
            txt = f"🛵 {name(con, uid)} te eligió para un delivery: {ruta}."
        elif k == 0:
            txt = f"🛵 Posible delivery para ti: {ruta}. Tienes prioridad para tomarlo."
        else:
            txt = (f"🛵 Posible delivery: {ruta}. Si nadie con prioridad lo toma, podrás tomarlo desde las "
                   f"{_hora(now + k * PRIORIDAD_MIN * 60)}.")
        notify(con, c, txt, link="#/delivery/repartir", sound="delivery")
    return did


def preview(con, uid: int, did: int, lat=None, lon=None) -> dict:
    """Lo que tardaría quien reparte si toma el pedido ahora, desde donde está."""
    d = _get(con, did)
    ap = _approach(d, lat, lon)
    return {"approach_min": round(ap) if ap else None, "route_min": d["route_min"],
            "total_min": round((ap or 0) + d["route_min"]) if d["route_min"] else None, "used_gps": ap is not None}


def accept(con, uid: int, did: int, courier_min: float | None = None, lat=None, lon=None):
    d = _get(con, did)
    if d["status"] != "buscando":
        raise Forbidden("Este delivery ya lo tomó otra persona.")
    if uid in (d["origin_id"], d["dest_id"], d["requester_id"]) or uid in parties(d):
        raise Forbidden("No puedes llevar un pedido en el que participas.")
    if not is_courier(con, uid):
        raise Forbidden("Para llevar deliveries publica una oferta en la categoría «Entregas/Delivery».")
    ra = ready_at(con, d, uid)
    if ra and time.time() < ra:
        raise Forbidden(f"Por ahora tiene prioridad otra persona que reparte. Si nadie lo toma, podrás hacerlo a las {_hora(ra)}.")
    cm = _minutes(courier_min)
    ap = _approach(d, lat, lon)
    now = time.time()
    with db.lock():
        con.execute("UPDATE deliveries SET status='asignado', courier_id=?, courier_min=?, approach_min=?, assigned=? "
                    "WHERE id=? AND status='buscando'", (uid, cm, ap, now, did))
        d = _get(con, did)
        if d["courier_id"] != uid:
            raise Forbidden("Este delivery ya lo tomó otra persona.")
        p = eta_parts(d)
        txt = f"🛵 {name(con, uid)} llevará «{d['item']}»"
        if p["to_pickup"]:
            txt += f": llega a recoger en ~{round(p['to_pickup'])} min"
        if p["total"]:
            txt += f" y a la entrega hacia las {_hora(now + p['total'] * 60)} (~{round(p['total'])} min)"
        txt += f". Placa {d_plate(con, uid)}." if d_plate(con, uid) else "."
        _tell(con, d, txt, sound="delivery")      # v0.12: suena y vibra a todas las personas del delivery
        con.commit()


def d_plate(con, uid):
    r = con.execute("SELECT plate FROM users WHERE id=?", (uid,)).fetchone()
    return (r["plate"] or "").strip() if r else ""


def release(con, uid: int, did: int):
    """Quien reparte devuelve un pedido que tomó y todavía no recogió: vuelve a buscarse."""
    d = _get(con, did)
    if d["courier_id"] != uid or d["status"] != "asignado":
        raise Forbidden("Solo puedes soltar un pedido que tomaste y aún no recogiste.")
    with db.lock():
        con.execute("UPDATE deliveries SET status='buscando', courier_id=NULL, courier_min=NULL, approach_min=NULL, "
                    "assigned=NULL WHERE id=?", (did,))
        _tell(con, d, f"{name(con, uid)} no podrá llevar «{d['item']}». Lo estamos ofreciendo a otras personas que reparten.")
        for c in queue(con, d)[:5]:
            if c != uid:
                notify(con, c, f"🛵 Delivery disponible otra vez: «{d['item']}».", link="#/delivery/repartir", sound="delivery")
        con.commit()


def estimate(con, uid: int, did: int, courier_min):
    d = _get(con, did)
    if d["courier_id"] != uid or d["status"] not in ("asignado", "recogido"):
        raise Forbidden("Solo quien lleva el delivery puede dar su estimado.")
    with db.lock():
        con.execute("UPDATE deliveries SET courier_min=? WHERE id=?", (_minutes(courier_min), did))
        con.commit()


def picked(con, uid: int, did: int):
    d = _get(con, did)
    if d["courier_id"] != uid or d["status"] != "asignado":
        raise Forbidden("Solo quien lleva el delivery marca «Recogí», una vez.")
    now = time.time()
    with db.lock():
        con.execute("UPDATE deliveries SET status='recogido', picked=? WHERE id=?", (now, did))
        eta = eta_parts(d)["rest"]
        hora = _hora(now + eta * 60) if eta else None
        _tell(con, d, f"📦 {name(con, uid)} recogió «{d['item']}»"
                      + (f". Llega aprox. a las {hora} (~{round(eta)} min)." if eta else "."))
        con.commit()


def delivered(con, uid: int, did: int):
    d = _get(con, did)
    if d["courier_id"] != uid or d["status"] != "recogido":
        raise Forbidden("Primero marca «Recogí».")
    with db.lock():
        con.execute("UPDATE deliveries SET status='entregado', delivered=? WHERE id=?", (time.time(), did))
        # v0.12: el aviso trae el código, para que quien pidió se lo dé a quien repartió
        notify(con, d["requester_id"], f"✅ {name(con, uid)} entregó «{d['item']}». Dale este código del delivery: "
                                       f"{d['code']}. Con él registra que cumplió.", link="#/delivery")
        rc = receiver_of(d)
        if rc and rc != d["requester_id"]:     # quien recibe la encomienda también tiene el código
            notify(con, rc, f"✅ {name(con, uid)} entregó «{d['item']}». Si ya lo tienes, dale este código del delivery: "
                            f"{d['code']}.", link="#/delivery/involucrado")
        for p in parties(d):
            if p not in (d["requester_id"], rc):
                notify(con, p, f"✅ {name(con, uid)} entregó «{d['item']}».", link=_link_for(d, p))
        if d["edge_id"]:      # el intercambio sigue su curso: quien recibe le da su código a quien dio
            notify(con, d["dest_id"], f"Llegó «{d['item']}». Recuerda darle tu código de recepción a "
                                      f"{name(con, d['origin_id'])} (lo ves en Lazos).")
        con.commit()


def register_code(con, uid: int, did: int, code: str, max_tries: int = 5):
    d = _get(con, did)
    if d["courier_id"] != uid:
        raise Forbidden("Solo quien llevó el delivery registra su código.")
    if d["status"] != "entregado":
        raise Forbidden("El código se registra después de entregar.")
    # v0.12: sin límite de intentos; vale el código de quien pidió o el que generó moderación
    if (code or "").strip() not in {d["code"], d["mod_code"]} - {None, ""}:
        with db.lock():
            con.execute("UPDATE deliveries SET code_tries=code_tries+1 WHERE id=?", (did,))
            con.commit()
        raise Forbidden("Código incorrecto. Revisa los 4 dígitos e inténtalo otra vez.")
    now = time.time()
    with db.lock():
        con.execute("UPDATE deliveries SET status='cumplido', done=? WHERE id=?", (now, did))
        # cuenta como dar (W) y recibir (X), igual que cualquier intercambio
        con.execute("UPDATE users SET capacity = capacity - 1 WHERE id=?", (uid,))
        con.execute("UPDATE users SET capacity = capacity + 1 WHERE id=?", (d["requester_id"],))
        cyc = service.current_cycle(con)
        con.execute("INSERT INTO capacity_log(user_id, delta, reason, edge_id, econ_cycle, wait, created) VALUES (?,?,?,?,?,?,?)",
                    (uid, -1, "delivery", None, cyc, 0, now))
        con.execute("INSERT INTO capacity_log(user_id, delta, reason, edge_id, econ_cycle, wait, created) VALUES (?,?,?,?,?,?,?)",
                    (d["requester_id"], +1, "delivery", None, cyc, 0, now))
        if d["want_id"]:
            con.execute("UPDATE listings SET active=2, units_left=0 WHERE id=?", (d["want_id"],))
        notify(con, uid, f"Delivery cumplido: «{d['item']}». ¡Gracias por mover la red!")
        rated = con.execute("SELECT 1 FROM delivery_reviews WHERE delivery_id=? AND author_id=?", (did, d["requester_id"])).fetchone()
        notify(con, d["requester_id"], f"{name(con, uid)} registró el delivery de «{d['item']}». Queda en tu Historial"
                                       + ("." if rated else ": ahí puedes calificar su servicio con estrellas y dejar tu opinión."),
               link="#/historial")
        from . import permanentes
        renewed = permanentes.courier_done(con, uid)
        con.commit()
    learn(con)
    return renewed


def cancel(con, uid: int, did: int):
    d = _get(con, did)
    if uid not in (d["requester_id"], d["origin_id"], d["dest_id"]) or d["status"] not in ("buscando", "asignado"):
        raise Forbidden("Solo se cancela antes de que lo recojan.")
    with db.lock():
        con.execute("UPDATE deliveries SET status='cancelado', done=? WHERE id=?", (time.time(), did))
        if d["want_id"]:
            con.execute("UPDATE listings SET active=0 WHERE id=?", (d["want_id"],))
        for u in (set(parties(d)) | {d["origin_id"], d["dest_id"], d["courier_id"]}) - {None, uid}:
            notify(con, u, f"Se canceló el delivery de «{d['item']}».")
        con.commit()


def learn(con):
    """Recalibra el tiempo con los viajes reales (de «Recogí» a «Entregué»)."""
    ratios = [(r["delivered"] - r["picked"]) / 60 / r["route_min"] for r in con.execute(
        "SELECT picked, delivered, route_min FROM deliveries WHERE picked IS NOT NULL AND delivered IS NOT NULL "
        "AND route_min > 0 ORDER BY delivered DESC LIMIT 200")]
    rutas.aprender(ratios)


def _minutes(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if 1 <= v <= 240 else None


def view(con, d, uid: int) -> dict:
    """Lo que ve cada persona del delivery."""
    pt = parties(d)
    role = ("repartidor" if d["courier_id"] == uid else "da" if d["origin_id"] == uid and d["edge_id"]
            else "recibe" if d["dest_id"] == uid and d["edge_id"] else "disponible")
    if role == "disponible" and uid in pt:       # v0.12: quien entrega o recibe la encomienda
        role = "recibe" if receiver_of(d) == uid else "da"
    eta = eta_minutes(d)
    parts = eta_parts(d)
    if d["requester_id"] == uid and not d["edge_id"]:
        role = "pide"
    out = {k: d[k] for k in ("id", "edge_id", "item", "pickup_barrio", "pickup_ref", "pickup_addr", "pickup_lat",
                             "pickup_lon", "drop_barrio", "drop_ref", "drop_addr", "drop_lat", "drop_lon",
                             "note", "status", "route_min", "route_km", "courier_min", "created", "assigned",
                             "picked", "delivered", "done")}
    out.update({
        "role": role, "eta_min": round(eta) if eta else None,
        "arrives": ((d["picked"] + eta * 60) if (eta and d["picked"] and not d["delivered"])
                    else (d["assigned"] + parts["total"] * 60) if (parts["total"] and d["assigned"] and d["status"] == "asignado")
                    else None),
        "approach_min": d["approach_min"], "to_pickup_min": round(parts["to_pickup"]) if parts["to_pickup"] else None,
        "at_pickup": (d["assigned"] + parts["to_pickup"] * 60) if (parts["to_pickup"] and d["status"] == "asignado") else None,
        "origin": {"id": d["origin_id"], "name": name(con, d["origin_id"])},
        "dest": {"id": d["dest_id"], "name": name(con, d["dest_id"])},
        "courier": _courier_card(con, d["courier_id"]) if d["courier_id"] else None,
        "franja": rutas.franja()[1],
        "requester": {"id": d["requester_id"], "name": name(con, d["requester_id"])},
        "for_me": d["prefer_id"] == uid,
        "sector": rutas.sector(d["pickup_barrio"]),
    })
    if role == "disponible":          # quien todavía no lo tomó no ve la dirección exacta ni el punto fino
        out["pickup_ref"] = out["drop_ref"] = out["pickup_addr"] = out["drop_addr"] = ""
        for k in ("pickup_lat", "pickup_lon", "drop_lat", "drop_lon"):
            out[k] = round(out[k], 2) if out[k] is not None else None
    # v0.10: el código del delivery SIEMPRE lo tiene quien lo pidió; lo ve desde que alguien
    # lo toma y se lo da a quien reparte cuando llega.
    # v0.12: también lo tiene quien recibe la encomienda (es quien está cuando llega el repartidor)
    if uid in (d["requester_id"], receiver_of(d)) and d["status"] in ("asignado", "recogido", "entregado"):
        out["code"] = d["code"]
        out["code_hint"] = (f"Cuando {name(con, d['courier_id'])} te entregue, dale este código para que registre que cumplió."
                            if d["courier_id"] else "")
    out["i_requested"] = d["requester_id"] == uid
    # v0.12: las personas que siguen el delivery, con foto y papel.  Las ve quien reparte
    # (con un botón para escribirle a cada una) y las ven ellas mismas.
    out["parties"] = [] if role == "disponible" else [_party(con, d, p, labels, uid) for p, labels in pt.items()]
    out["sender"] = next((x for x in out["parties"] if "Entrega la encomienda" in x["labels"]), None)
    out["receiver"] = next((x for x in out["parties"] if "Recibe la encomienda" in x["labels"]), None)
    people = []
    if role == "repartidor":
        people = [{"id": x["id"], "name": x["name"]} for x in out["parties"]]
    elif d["courier_id"] and role != "disponible":
        people.append(out["courier"])
    # v0.12: mensajes directos sin leer de cada persona (número sobre su botón de mensaje)
    def dm_unread(other):
        r = con.execute("SELECT last_id FROM thread_reads WHERE user_id=? AND thread=?", (uid, f"p:{other}")).fetchone()
        return con.execute("SELECT COUNT(*) n FROM dms WHERE from_id=? AND to_id=? AND hidden=0 AND id>?",
                           (other, uid, r["last_id"] if r else 0)).fetchone()["n"]
    out["contacts"] = [{**p, "unread": dm_unread(p["id"])} for p in people if p and p["id"] != uid]
    for x in out["parties"]:
        x["unread"] = 0 if x["id"] == uid else dm_unread(x["id"])
    # v0.12: quien reparte tiene derecho a saber si quien entrega y quien recibe están en Ayni
    out["in_ayni"] = {"sender": bool(_col(d, "sender_id") or d["edge_id"]),
                      "receiver": bool(_col(d, "receiver_id") or d["edge_id"])}
    # chat grupal: quien pidió, quien entrega y quien recibe la encomienda (no quien reparte)
    members = [p for p in pt]
    out["chat"] = None
    if uid in pt and len(members) > 1 and d["status"] != "cancelado":
        last = con.execute("SELECT last_id FROM thread_reads WHERE user_id=? AND thread=?", (uid, f"d:{d['id']}")).fetchone()
        out["chat"] = {"n": len(members), "unread": con.execute(
            "SELECT COUNT(*) n FROM delivery_msgs WHERE delivery_id=? AND user_id<>? AND id>?",
            (d["id"], uid, last["last_id"] if last else 0)).fetchone()["n"]}
    out["can_cancel"] = uid in (d["requester_id"], d["origin_id"], d["dest_id"]) and role != "repartidor"
    if role == "repartidor":
        out["nav_url"] = nav_url(d)
    # v0.11: quien pidió califica a quien llevó (estrellas solas o con reseña), desde que lo toma
    if d["requester_id"] == uid and d["courier_id"] and d["status"] != "cancelado":
        rv = con.execute("SELECT rating, comment FROM delivery_reviews WHERE delivery_id=? AND author_id=?",
                         (d["id"], uid)).fetchone()
        out["can_review"] = True
        out["my_review"] = dict(rv) if rv else None
    # v0.12: la calificación de este delivery la ven quien lo pidió y quien lo llevó
    if d["courier_id"] and uid in (d["requester_id"], d["courier_id"]):
        rv = con.execute("SELECT rating, comment FROM delivery_reviews WHERE delivery_id=? AND author_id=?",
                         (d["id"], d["requester_id"])).fetchone()
        out["review"] = dict(rv) if rv else None
    if role == "disponible":
        q = queue(con, d)
        ra = ready_at(con, d, uid, q)
        out["ready"] = ra is not None and time.time() >= ra
        out["ready_at"] = ra
        out["priority"] = q.index(uid) + 1 if uid in q else None
    return out


def _party(con, d, pid, labels, viewer) -> dict:
    u = con.execute("SELECT id, display_name, avatar, client_photo FROM users WHERE id=?", (pid,)).fetchone()
    # quien pidió puede subir una foto para que quien reparte la reconozca; si no, su foto de perfil
    photo = (u["client_photo"] or u["avatar"]) if pid == d["requester_id"] else u["avatar"]
    return {"id": u["id"], "name": u["display_name"], "photo": f"/media/{photo}" if photo else None,
            "labels": labels, "me": pid == viewer}


def courier_rating(con, cid: int) -> dict | None:
    """v0.12: calificación del servicio de delivery de una persona (solo sus deliveries)."""
    r = con.execute("SELECT AVG(rating) a, COUNT(*) n FROM delivery_reviews WHERE target_id=?", (cid,)).fetchone()
    return {"avg": round(r["a"], 1), "n": r["n"]} if r["n"] else None


def courier_reviews(con, cid: int, limit: int = 5) -> list[dict]:
    return [{"rating": r["rating"], "comment": r["comment"], "author": r["display_name"], "item": r["item"],
             "created": r["created"]} for r in con.execute(
        "SELECT r.*, u.display_name, d.item FROM delivery_reviews r JOIN users u ON u.id=r.author_id "
        "JOIN deliveries d ON d.id=r.delivery_id WHERE r.target_id=? ORDER BY r.created DESC LIMIT ?", (cid, limit))]


def _courier_card(con, cid: int) -> dict:
    u = con.execute("SELECT id, display_name, plate, courier_photo, avatar FROM users WHERE id=?", (cid,)).fetchone()
    photo = u["courier_photo"] or u["avatar"]
    cr = courier_rating(con, cid)
    return {"id": u["id"], "name": u["display_name"], "plate": u["plate"] or "",
            "photo": f"/media/{photo}" if photo else None,
            "rating": cr["avg"] if cr else None, "rating_n": cr["n"] if cr else 0}


def review(con, uid: int, did: int, rating: int, comment: str | None = None):
    """Reseña del servicio de delivery: la deja quien lo pidió, sobre quien lo llevó.
    Como en los intercambios: estrellas solas o con comentario, y se puede corregir."""
    d = _get(con, did)
    if d["requester_id"] != uid or not d["courier_id"] or d["status"] == "cancelado":
        raise Forbidden("La reseña del delivery la deja quien lo pidió, cuando alguien lo tomó.")
    rating = max(1, min(5, int(rating)))
    with db.lock():
        old = con.execute("SELECT * FROM delivery_reviews WHERE delivery_id=? AND author_id=?", (did, uid)).fetchone()
        text = (comment if comment is not None else (old["comment"] if old else "")).strip()[:600]
        if old:
            con.execute("UPDATE delivery_reviews SET rating=?, comment=? WHERE id=?", (rating, text, old["id"]))
            con.execute("UPDATE users SET rating_sum=rating_sum+? WHERE id=?", (rating - old["rating"], d["courier_id"]))
        else:
            con.execute("INSERT INTO delivery_reviews(delivery_id, author_id, target_id, rating, comment, created) "
                        "VALUES (?,?,?,?,?,?)", (did, uid, d["courier_id"], rating, text, time.time()))
            con.execute("UPDATE users SET rating_sum=rating_sum+?, rating_n=rating_n+1 WHERE id=?", (rating, d["courier_id"]))
            notify(con, d["courier_id"], f"⭐ {name(con, uid)} calificó tu delivery de «{d['item']}» con "
                                         f"{'★' * rating}{'☆' * (5 - rating)}.", link="#/delivery/repartir")
        con.commit()


def nav_url(d) -> str | None:
    """Enlace gratuito de Google Maps (Maps URLs, sin clave ni cobro) para quien reparte:
    antes de recoger, desde su ubicación con parada en la recogida y destino en la entrega;
    después de «Recogí», solo hasta la entrega.  Abre la navegación paso a paso en moto."""
    from urllib.parse import urlencode
    if d["status"] not in ("asignado", "recogido") or d["drop_lat"] is None:
        return None
    q = {"api": "1", "destination": f"{d['drop_lat']:.6f},{d['drop_lon']:.6f}", "travelmode": "two-wheeler",
         "dir_action": "navigate"}
    if d["status"] == "asignado" and d["pickup_lat"] is not None:
        q["waypoints"] = f"{d['pickup_lat']:.6f},{d['pickup_lon']:.6f}"
    return "https://www.google.com/maps/dir/?" + urlencode(q)


def courier_sectors(con, uid: int) -> list[str]:
    """Sectores que la persona indicó al ofrecer entregas («Sectores: Norte, Centro…»)."""
    out = set()
    for r in con.execute("SELECT description, title FROM listings WHERE user_id=? AND kind='offer' AND active=1 "
                         "AND category='entregas'", (uid,)):
        txt = f"{r['title']} {r['description'] or ''}"
        out |= {s for s in rutas.SECTORES if s.lower() in txt.lower()}
    return sorted(out)
