"""v0.11: ofertas permanentes y deseos guardados.

Una oferta permanente es, para el algoritmo, una SERIE de ofertas ocasionales:

  · Cuando se cumple (quien recibe da su código), esa oferta se archiva como
    cualquier otra y en el mismo instante nace una oferta nueva, igual, con la
    hora de ahora.  Así la oferta renovada compite como recién publicada: no
    hereda la antigüedad de la primera y no le quita el turno a nadie que haya
    publicado lo mismo después (regla de la oferta más antigua en las disputas).
  · En la Feria se ve como si nunca se hubiera ido: mismas fotos y textos.
  · La serie dura un mes desde que se publicó la primera; después ya no se renueva.
  · Por cada renovación la persona gana un deseo: lo elige en ese momento o lo
    guarda para después («Deseos guardados»).  Es el par de la oferta renovada.

Quien reparte de forma permanente funciona igual: su oferta de entregas no se
consume con cada delivery, pero cada delivery cumplido le da un deseo guardado y
la oferta toma la hora de ahora (se renueva).
"""
from __future__ import annotations

import json
import time

from .service import name, notify

MES = 30 * 24 * 3600
DIAS = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")


def clean_schedule(s) -> str | None:
    """Días y horas en que se mantiene la oferta.  Devuelve JSON o None."""
    if not isinstance(s, dict):
        return None
    dias = [d for d in DIAS if d in (s.get("dias") or [])]
    desde, hasta = str(s.get("desde") or "")[:5], str(s.get("hasta") or "")[:5]
    ok = lambda t: len(t) == 5 and t[2] == ":" and t[:2].isdigit() and t[3:].isdigit()   # noqa: E731
    if not dias:
        return None
    return json.dumps({"dias": dias, "desde": desde if ok(desde) else "", "hasta": hasta if ok(hasta) else ""},
                      ensure_ascii=False)


def schedule_text(raw) -> str:
    if not raw:
        return ""
    try:
        s = json.loads(raw)
    except ValueError:
        return ""
    dias = s.get("dias") or []
    horas = f"{s['desde']}–{s['hasta']}" if s.get("desde") and s.get("hasta") else ""
    todos = len(dias) == 7
    lab = "Todos los días" if todos else "Lun a Vie" if dias == list(DIAS[:5]) else ", ".join(dias)
    return f"{lab}{' · ' + horas if horas else ''}"


def make_permanent(con, lid: int, schedule: str | None, now: float | None = None):
    now = now or time.time()
    con.execute("UPDATE listings SET permanent=1, perm_until=?, schedule=?, series_id=id WHERE id=?",
                (now + MES, schedule, lid))


def renew(con, offer) -> dict | None:
    """Tras cumplir una oferta permanente: nace la siguiente de la serie.  Devuelve
    {'offer_id', 'reservation_id', 'title'} o None si ya no corresponde renovar."""
    now = time.time()
    if not offer["permanent"] or not offer["perm_until"] or now >= offer["perm_until"]:
        return None
    if offer["category"] == "entregas":        # el reparto no se clona: ver courier_done()
        return None
    cur = con.execute(
        "INSERT INTO listings(user_id, kind, category, title, keywords, description, mode, units, units_left, active,"
        " created, show_photo, pair_id, embedding, vec_model, permanent, perm_until, schedule, series_id, hueca)"
        " VALUES (?,?,?,?,?,?,?,?,?,1,?,?,?,?,?,1,?,?,?,?)",
        (offer["user_id"], "offer", offer["category"], offer["title"], offer["keywords"], offer["description"],
         offer["mode"], offer["units"], offer["units"], now, offer["show_photo"],
         # el par queda apuntando al deseo de la serie: así la oferta sigue en la Feria y en las
         # rondas mientras la persona elige su nuevo deseo (que se une a ESTA oferta)
         offer["pair_id"], offer["embedding"], offer["vec_model"], offer["perm_until"], offer["schedule"],
         offer["series_id"] or offer["id"], offer["hueca"] if "hueca" in offer.keys() else None))
    new_id = cur.lastrowid
    for p in con.execute("SELECT * FROM photos WHERE listing_id=? AND status<>'rechazada'", (offer["id"],)).fetchall():
        con.execute("INSERT INTO photos(listing_id, user_id, file, thumb, status, score, reviewed_by, created)"
                    " VALUES (?,?,?,?,?,?,?,?)", (new_id, p["user_id"], p["file"], p["thumb"], p["status"], p["score"],
                                                  p["reviewed_by"], p["created"]))
    rid = con.execute("INSERT INTO reserved_wants(user_id, offer_id, source, created) VALUES (?,?,?,?)",
                      (offer["user_id"], new_id, "renovacion", now)).lastrowid
    notify(con, offer["user_id"], f"🔁 Tu oferta permanente «{offer['title']}» se renovó y sigue en la Feria. "
                                  "Ganaste un deseo: elígelo ahora o búscalo luego en «Deseos guardados».")
    return {"offer_id": new_id, "reservation_id": rid, "title": offer["title"]}


def courier_done(con, uid: int) -> dict | None:
    """Un delivery cumplido.  Si quien repartió lo ofrece de forma permanente (y vigente),
    gana un deseo guardado y su oferta se renueva (toma la hora de ahora).  Si lo ofrecía
    de forma ocasional, su oferta de entregas queda cumplida (como cualquier oferta)."""
    now = time.time()
    perm = con.execute("SELECT * FROM listings WHERE user_id=? AND kind='offer' AND active=1 AND category='entregas' "
                       "AND permanent=1 AND perm_until>? ORDER BY created LIMIT 1", (uid, now)).fetchone()
    if perm:
        con.execute("UPDATE listings SET created=? WHERE id=?", (now, perm["id"]))
        rid = con.execute("INSERT INTO reserved_wants(user_id, offer_id, source, created) VALUES (?,?,?,?)",
                          (uid, perm["id"], "delivery", now)).lastrowid
        notify(con, uid, "🔁 Sigues repartiendo de forma permanente. Ganaste un deseo: elígelo ahora o "
                         "búscalo luego en «Deseos guardados».")
        return {"offer_id": perm["id"], "reservation_id": rid, "title": perm["title"]}
    occ = con.execute("SELECT id FROM listings WHERE user_id=? AND kind='offer' AND active=1 AND category='entregas' "
                      "AND permanent=0 ORDER BY created LIMIT 1", (uid,)).fetchone()
    if occ:
        con.execute("UPDATE listings SET active=2, units_left=0 WHERE id=?", (occ["id"],))
    return None


def reservations(con, uid: int) -> list[dict]:
    out = []
    for r in con.execute("SELECT r.*, l.title, l.category, l.active FROM reserved_wants r JOIN listings l ON l.id=r.offer_id "
                         "WHERE r.user_id=? AND r.want_id IS NULL ORDER BY r.created", (uid,)):
        out.append({"id": r["id"], "offer_id": r["offer_id"], "title": r["title"], "category": r["category"],
                    "source": r["source"], "created": r["created"]})
    return out


def has_permanent(con, uid: int) -> bool:
    return bool(con.execute("SELECT 1 FROM listings WHERE user_id=? AND kind='offer' AND permanent=1 LIMIT 1",
                            (uid,)).fetchone()
                or con.execute("SELECT 1 FROM reserved_wants WHERE user_id=? AND want_id IS NULL LIMIT 1",
                               (uid,)).fetchone())


def use_reservation(con, uid: int, rid: int, want_id: int):
    con.execute("UPDATE reserved_wants SET want_id=? WHERE id=? AND user_id=?", (want_id, rid, uid))
    r = con.execute("SELECT offer_id FROM reserved_wants WHERE id=?", (rid,)).fetchone()
    con.execute("UPDATE listings SET pair_id=? WHERE id=?", (r["offer_id"], want_id))
    # si la oferta renovada sigue abierta, su par pasa a ser este deseo
    con.execute("UPDATE listings SET pair_id=? WHERE id=? AND active=1 AND category<>'entregas'", (want_id, r["offer_id"]))


def release_want(con, want_id: int) -> bool:
    """Si se retira un deseo que vino de un deseo guardado, el deseo vuelve a quedar guardado."""
    r = con.execute("SELECT id FROM reserved_wants WHERE want_id=?", (want_id,)).fetchone()
    if not r:
        return False
    con.execute("UPDATE reserved_wants SET want_id=NULL WHERE id=?", (r["id"],))
    return True


def info(r) -> dict | None:
    """Lo que se muestra de una oferta permanente (Feria, perfil)."""
    if not r["permanent"]:
        return None
    return {"until": r["perm_until"], "schedule": schedule_text(r["schedule"]),
            "vigente": bool(r["perm_until"] and r["perm_until"] > time.time())}


def who(con, uid):      # pequeño atajo para textos
    return name(con, uid)
