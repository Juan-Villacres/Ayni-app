"""
Lógica de negocio: une el motor puro (engine/) con la base de datos.

Ciclo de vida de un lazo:
  propuesto --(todas las personas aceptan)--> acordado --(cada receptor confirma)--> completado
      \\--(alguien rechaza)--> rechazado        \\--(nadie responde a tiempo)--> expirado

La capacidad de trueque cambia SOLO cuando el receptor confirma que recibió
(supuesto 4 del artículo: quien da -1, quien recibe +1).
"""
from __future__ import annotations

import json
import math
import time

from . import db
from .engine import semantic
K0_DEFAULT = 10.0
from .engine import (ClearingConfig, CycleDetector, LVParams, Offer, UserState,
                     Want, clear, gini, jubilee, reciprocity_bonus, variance)
from .engine.lv import Candidate, duel as lv_duel
from .engine.matching import compatible

LIVE = ("propuesto", "acordado")


# ----------------------------------------------------------------- utilidades
def lv_params(cfg) -> LVParams:
    return LVParams(cfg.LV_R, cfg.LV_ALPHA, cfg.LV_GAMMA, cfg.LV_BETA, cfg.LV_HORIZON)


def current_cycle(con) -> int:
    return con.execute("SELECT id FROM econ_cycles WHERE ended IS NULL ORDER BY id DESC LIMIT 1").fetchone()["id"]


PUSH_TITLES = {"posible": "Ayni · posible lazo por aceptar", "acordado": "Ayni · ¡lazo acordado!",
               "delivery": "Ayni · delivery", "aviso": "Ayni"}


def notify(con, uid: int, body: str, loop_id: int | None = None, link: str | None = None, sound: str | None = None,
           loud: str | None = None):
    """Aviso dentro de la app.  v0.12.14: cada aviso llega también al celular, uno por uno,
    para que el ícono de Ayni muestre cuántos hay sin leer (como WhatsApp).  Solo suenan y
    vibran los importantes: posible lazo y lazo acordado (loud=...) y el delivery (sound=...);
    los demás llegan en silencio."""
    nid = con.execute("INSERT INTO notifications(user_id, body, loop_id, created, link, sound) VALUES (?,?,?,?,?,?)",
                      (uid, body, loop_id, time.time(), link, sound)).lastrowid
    kind = loud or sound or "aviso"
    url = "/" + link if link else (f"/#/lazo/{loop_id}" if loop_id else ("/#/delivery" if sound else "/#/avisos"))
    try:
        from . import push as _push
        _push.send(con, uid, kind, PUSH_TITLES.get(kind, "Ayni"), body, url, tag=f"n{nid}")
    except Exception:      # un aviso nunca debe romper nada
        pass


# ------------------------------------------------------ v0.12: requisito mínimo
BLOQUEADO_TXT = ("Para proponer un par nuevo tienes que haber cumplido al menos una de las ofertas de tus dos pares "
                 "anteriores (que se haya registrado su código). Si ya no puedes cumplir alguna de esas ofertas, "
                 "edítala en Yo → Tus publicaciones y cámbiala por algo que sí puedas dar.")


def open_pairs(con, uid: int) -> int:
    """Pares oferta-deseo cuya oferta todavía no se cumple (no se registró su código).
    Las ocasionales cuentan mientras existan; las permanentes, mientras estén vigentes."""
    return con.execute(
        "SELECT COUNT(*) n FROM listings WHERE user_id=? AND kind='offer' AND pair_id IS NOT NULL "
        "AND ((permanent=0 AND active IN (0,1)) OR (permanent=1 AND active=1))", (uid,)).fetchone()["n"]


PAIR_RULE = True       # (solo las pruebas que arman escenarios grandes lo apagan)


def can_propose(con, uid: int) -> dict:
    """Requisito mínimo (ocasionales y permanentes): por cada dos pares, al menos una de
    sus ofertas cumplida.  Con dos pares abiertos sin ninguna oferta cumplida no se puede
    proponer otro.  Una penalización de moderación también lo impide hasta su fecha."""
    u = con.execute("SELECT penalty_until FROM users WHERE id=?", (uid,)).fetchone()
    now = time.time()
    if u and u["penalty_until"] and u["penalty_until"] > now:
        import datetime
        d = datetime.datetime.fromtimestamp(u["penalty_until"] - 5 * 3600, datetime.timezone.utc).strftime("%d/%m/%Y")
        return {"ok": False, "open": open_pairs(con, uid), "penalty_until": u["penalty_until"],
                "reason": f"Moderación te penalizó: no puedes proponer pares oferta-deseo hasta el {d}. "
                          "Puedes pedir que se reevalúe, una sola vez, respondiendo en tu chat con Moderación."}
    n = open_pairs(con, uid)
    ok = n < 2 or not PAIR_RULE
    reason = "" if ok else BLOQUEADO_TXT
    st = inactive_state(con, uid, now)
    if ok and st:
        ok, reason = False, st["reason"]
    # v0.13: para proponer un par hay que tener al menos 1 unidad de capacidad de trueque
    cap = con.execute("SELECT capacity FROM users WHERE id=?", (uid,)).fetchone()
    if ok and cap and cap["capacity"] < 1 - 1e-9 and PAIR_RULE:
        ok, reason = False, (f"Para proponer un par necesitas al menos 1 unidad de capacidad de trueque (tienes "
                             f"{cap['capacity']:.0f}). Recibe primero lo que ya pediste: al registrarse cada entrega "
                             "que recibes, tu capacidad sube en 1.")
    return {"ok": ok, "open": n, "penalty_until": None, "reason": reason, "inactive": st}


def check_can_propose(con, uid: int):
    cp = can_propose(con, uid)
    if not cp["ok"]:
        raise Forbidden(cp["reason"])


def mod_message(con, uid: int, body: str, mod_id: int | None = None, auto: bool = False):
    """Mensaje de Moderación a una persona (o automático del sistema)."""
    con.execute("INSERT INTO mod_msgs(user_id, mod_id, body, auto, created) VALUES (?,?,?,?,?)",
                (uid, mod_id, body, 1 if auto else 0, time.time()))
    notify(con, uid, "📩 Tienes un mensaje de Moderación de Ayni.", link="#/moderacion-chat")


def push(con, uid: int, kind: str, body: str, loop_id: int | None = None):
    """v0.11: aviso que despierta el celular (solo dos momentos: posible lazo y lazo acordado)."""
    try:
        from . import push as _push
        title = "Ayni · posible lazo por aceptar" if kind == "posible" else "Ayni · ¡lazo acordado!"
        _push.send(con, uid, kind, title, body, f"/#/lazo/{loop_id}" if loop_id else "/#/lazos")
    except Exception:          # un aviso nunca debe romper la ronda
        pass


def accept_notice(con, uid: int, body: str, loop_id: int | None = None, in_app: bool = True):
    """Aviso de que otra persona aceptó un intercambio: dentro de la app y,
    si la persona lo eligió, también por correo."""
    u = con.execute("SELECT notify_accept, notify_email, email FROM users WHERE id=?", (uid,)).fetchone()
    if not u or not u["notify_accept"]:
        return
    if in_app:
        notify(con, uid, body, loop_id)
    # v0.12: el correo solo se usa para confirmarlo y para recuperar la clave (no hay avisos por correo)


def pending(con) -> tuple[dict[int, int], dict[int, int]]:
    """Unidades comprometidas pero aún no recibidas: (por dar, por recibir)."""
    out, inn = {}, {}
    for r in con.execute(
        "SELECT e.giver_id g, e.receiver_id r FROM edges e JOIN loops l ON l.id=e.loop_id "
        "WHERE l.status IN ('propuesto','acordado') AND e.received IS NULL"):
        out[r["g"]] = out.get(r["g"], 0) + 1
        inn[r["r"]] = inn.get(r["r"], 0) + 1
    return out, inn


def listing_text(l) -> str:
    if l["kind"] == "offer":
        return f"{l['title']} {l['keywords']} {l['description']}"
    return f"{l['title']} {l['keywords']}"


def _hueca(l):
    try:
        return l["hueca"]
    except (IndexError, KeyError):
        return None


def match_keywords(l) -> str:
    """Palabras clave para emparejar.  v0.12.14: sin el nombre de la hueca («Donde la
    Joss»), que se agrega para poder buscarla pero no dice nada de lo que se ofrece y
    alejaba la frase del deseo («almuerzo, pollo»)."""
    kw = l["keywords"] or ""
    h = _hueca(l)
    if h:
        try:
            nm = (json.loads(h).get("name") or "").strip()
        except (ValueError, AttributeError):
            nm = ""
        if nm:
            kw = ", ".join(p.strip() for p in kw.split(",") if p.strip() and p.strip().lower() != nm.lower())
    return kw


def embed_text(l) -> str:
    """Lo que lee el bi-encoder: título y palabras clave (la descripción suele
    traer detalles que alejan la frase de lo esencial)."""
    return f"{l['title']} {match_keywords(l)}".strip()


def vtag(l, emb) -> str:
    """v0.12.14: las huecas llevan su propia marca (+h): su vector ya no incluye el nombre del negocio."""
    return emb.tag + "+h" if _hueca(l) else emb.tag


def alt_texts(l) -> list[str]:
    """Textos sueltos que se comparan aparte en comida: platos del menú de una hueca y
    opciones de un deseo (ver matching.Offer.alts / Want.alts)."""
    if l["category"] not in semantic.FOOD_CATS:
        return []
    if l["kind"] == "offer":
        return semantic.split_items(l["description"]) if _hueca(l) else []
    items = semantic.split_items(l["keywords"])
    return [f"{l['title']} {k}" for k in items] if len(items) > 1 else []


def ensure_alt_vectors(con) -> int:
    """v0.12.14: vectores de los platos y opciones (en lote; se guardan para no recalcularlos)."""
    emb = semantic.embedder()
    if not emb.available:
        return 0
    texts = []
    for l in con.execute("SELECT kind, category, title, keywords, description, hueca FROM listings WHERE active=1 "
                         "AND units_left>0 AND pair_id IS NOT NULL AND category IN ('alimentos','huecas')"):
        texts += alt_texts(l)
    texts = [t for t in dict.fromkeys(texts) if not semantic.text_vec_cached(t)]
    if not texts:
        return 0
    known = {r["text"]: r["vec"] for r in con.execute(
        f"SELECT text, vec FROM text_vecs WHERE model=? AND text IN ({','.join('?' * len(texts))})", [emb.tag] + texts)}
    for t, v in known.items():
        semantic.text_vec_store(t, semantic.unpack(v), emb.tag)
    todo = [t for t in texts if t not in known]
    vecs = emb.encode_many(todo) if todo else []
    if vecs:
        with db.lock():
            for t, v in zip(todo, vecs):
                semantic.text_vec_store(t, v, emb.tag)
                con.execute("INSERT OR REPLACE INTO text_vecs(text, model, vec) VALUES (?,?,?)", (t, emb.tag, semantic.pack(v)))
            con.commit()
    return len(texts)


def ensure_vectors(con) -> int:
    """Calcula, en lote, el vector de cada publicación activa que aún no lo tenga
    (o que lo tenga de otro modelo).  Así todo camino de publicación queda cubierto."""
    emb = semantic.embedder()
    if not emb.available:
        return 0
    rows = con.execute("SELECT id, title, keywords, hueca FROM listings WHERE active=1 AND units_left>0 "
                       "AND (embedding IS NULL OR vec_model IS NOT (CASE WHEN hueca IS NOT NULL THEN ? ELSE ? END))",
                       (emb.tag + "+h", emb.tag)).fetchall()
    if not rows:
        return 0
    vecs = emb.encode_many([embed_text(r) for r in rows])
    if not vecs:
        return 0
    with db.lock():
        for r, v in zip(rows, vecs):
            con.execute("UPDATE listings SET embedding=?, vec_model=? WHERE id=?", (semantic.pack(v), vtag(r, emb), r["id"]))
        con.commit()
    return len(rows)


def ensure_rerank(con) -> int:
    """Cross-encoder: lee de una vez (en lote) los pares deseo–oferta que el
    bi-encoder considera candidatos y que aún no tienen puntaje.  Lo guarda en
    la base para no recalcularlo nunca."""
    rr = semantic.reranker()
    hp = semantic.hybrid_params()
    if not rr.available or not hp or not hp.get("con_reranker"):
        return 0
    floor = hp.get("recuperacion", 0.0)
    rows = con.execute("SELECT user_id, kind, title, keywords, hueca, embedding FROM listings WHERE active=1 AND units_left>0 "
                       "AND pair_id IS NOT NULL AND embedding IS NOT NULL").fetchall()
    offers = [(r["user_id"], embed_text(r), semantic.unpack(r["embedding"])) for r in rows if r["kind"] == "offer"]
    wants = [(r["user_id"], embed_text(r), semantic.unpack(r["embedding"])) for r in rows if r["kind"] == "want"]
    todo = []
    for wu, wt, wv in wants:
        for ou, ot, ov in offers:
            if wu == ou or semantic.rerank_cached(wt, ot) is not None:
                continue
            if semantic.cosine(wv, ov) < floor:
                continue
            hit = con.execute("SELECT score FROM rerank_cache WHERE want=? AND offer=? AND model=?",
                              (wt, ot, rr.tag)).fetchone()
            if hit:
                semantic.rerank_store(wt, ot, hit["score"])
            else:
                todo.append((wt, ot))
    todo = list(dict.fromkeys(todo))
    if not todo:
        return 0
    scores = rr.predict(todo)
    if not scores:
        return 0
    with db.lock():
        for (wt, ot), sc in zip(todo, scores):
            semantic.rerank_store(wt, ot, sc)
            con.execute("INSERT OR REPLACE INTO rerank_cache(want, offer, model, score) VALUES (?,?,?,?)", (wt, ot, rr.tag, sc))
        con.commit()
    return len(todo)


def ensure_embedding(con, l):
    """Vector del bi-encoder de una publicación (None si el modelo no está)."""
    emb = semantic.embedder()
    if l["embedding"] and (l["vec_model"] == vtag(l, emb) or not emb.available):
        return semantic.unpack(l["embedding"])
    if not emb.available:
        return None
    vec = emb.encode(embed_text(l))
    if vec is None:
        return None
    con.execute("UPDATE listings SET embedding=?, vec_model=? WHERE id=?", (semantic.pack(vec), vtag(l, emb), l["id"]))
    return tuple(vec)


def name(con, uid: int) -> str:
    r = con.execute("SELECT display_name FROM users WHERE id=?", (uid,)).fetchone()
    return r["display_name"] if r else "?"


def listing_title(con, lid: int) -> str:
    r = con.execute("SELECT title FROM listings WHERE id=?", (lid,)).fetchone()
    return r["title"] if r else "?"


def _restore_units(con, loop_id: int):
    for e in con.execute("SELECT offer_id, want_id FROM edges WHERE loop_id=? AND received IS NULL", (loop_id,)).fetchall():
        con.execute("UPDATE listings SET units_left = units_left + 1 WHERE id IN (?,?)", (e["offer_id"], e["want_id"]))
        notify_watchers(con, e["offer_id"])


def loop_item(con, loop_id: int) -> str:
    r = con.execute("SELECT offer_id FROM edges WHERE loop_id=? ORDER BY id LIMIT 1", (loop_id,)).fetchone()
    return listing_title(con, r["offer_id"]) if r else "?"


# ------------------------------------------------- v0.13: «avísame si vuelve a estar libre»
def notify_watchers(con, offer_id: int, new_id: int | None = None):
    """La oferta volvió a estar libre (su lazo se disolvió) o, si era permanente, nació su
    siguiente instancia: se avisa a quienes pidieron que les avisemos."""
    o = con.execute("SELECT * FROM listings WHERE id=?", (new_id or offer_id,)).fetchone()
    if not o or o["active"] != 1 or o["units_left"] <= 0:
        return
    for w in con.execute("SELECT user_id FROM listing_watch WHERE listing_id=?", (offer_id,)).fetchall():
        notify(con, w["user_id"], f"🔔 «{o['title']}» de {name(con, o['user_id'])} vuelve a estar disponible: ya puedes "
                                  "pedirla en la Feria.", link="#/feria")
    con.execute("DELETE FROM listing_watch WHERE listing_id=?", (offer_id,))


def live_lazo(con, listing_id: int):
    """Si la oferta o el deseo está en un lazo vivo: su estado y hasta cuándo puede durar
    sin disolverse (plazo para aceptar, o para que ambas personas entren al chat)."""
    r = con.execute("SELECT e.id eid, e.giver_id, e.receiver_id, e.chat_deadline, l.status, l.expires FROM edges e "
                    "JOIN loops l ON l.id=e.loop_id WHERE (e.offer_id=? OR e.want_id=?) AND e.received IS NULL "
                    "AND l.status IN ('propuesto','acordado') ORDER BY l.id DESC LIMIT 1", (listing_id, listing_id)).fetchone()
    if not r:
        return None
    if r["status"] == "propuesto":
        return {"status": "propuesto", "until": r["expires"]}
    both = chat_opened(con, r["eid"], r["giver_id"]) and chat_opened(con, r["eid"], r["receiver_id"])
    return {"status": "acordado", "until": None if both else r["chat_deadline"]}


# ------------------------------------------------- v0.13: inactividad
INACTIVO_1 = ("Por segunda vez seguida se disolvió un lazo tuyo porque no respondiste a tiempo (no aceptaste o no "
              "entraste al chat). Durante 15 días no puedes proponer pares, y tus pares no participan en los lazos. "
              "Después vuelven solos.")
INACTIVO_2 = ("Debido a tu inactividad (ya en dos ocasiones se disolvieron dos lazos seguidos tuyos porque no "
              "respondiste a tiempo), tus ofertas y deseos dejaron de participar en Ayni. Puedes reintegrarte cuando "
              "quieras con el botón «Regresar a Ayni»: entrarás como si no hubieras propuesto pares antes.")


def inactivity_strike(con, uid: int, now: float, cfg=None):
    """v0.13: un lazo de esta persona se disolvió porque ELLA no respondió a tiempo (no aceptó, o
    no entró al chat).  Dos seguidos: la primera vez, 15 días inactiva; la segunda, inactiva hasta
    que toque «Regresar a Ayni» (y sus pares anteriores expiran)."""
    u = con.execute("SELECT fail_streak, inactive_level FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        return
    streak = (u["fail_streak"] or 0) + 1
    if streak < 2:
        con.execute("UPDATE users SET fail_streak=? WHERE id=?", (streak, uid))
        return
    level = (u["inactive_level"] or 0) + 1
    if level == 1:
        days = float(getattr(cfg, "INACTIVE_DAYS", 15.0))
        con.execute("UPDATE users SET fail_streak=0, inactive_level=1, inactive_until=? WHERE id=?", (now + days * 86400, uid))
        notify(con, uid, "⏸️ " + INACTIVO_1)
    else:
        con.execute("UPDATE users SET fail_streak=0, inactive_level=?, inactive_hold=1, inactive_until=NULL WHERE id=?",
                    (level, uid))
        # sus pares anteriores expiran (los que no están en un lazo vivo)
        busy = {r[0] for r in con.execute(
            "SELECT e.offer_id FROM edges e JOIN loops l ON l.id=e.loop_id WHERE l.status IN ('propuesto','acordado') "
            "AND e.received IS NULL UNION SELECT e.want_id FROM edges e JOIN loops l ON l.id=e.loop_id "
            "WHERE l.status IN ('propuesto','acordado') AND e.received IS NULL")}
        for l in con.execute("SELECT id FROM listings WHERE user_id=? AND active IN (0,1)", (uid,)).fetchall():
            if l["id"] not in busy:
                con.execute("UPDATE listings SET active=-3 WHERE id=?", (l["id"],))   # -3: expiró por inactividad
        notify(con, uid, "⏸️ " + INACTIVO_2)


def mark_active(con, uid: int):
    """v0.13: la persona respondió (entró al chat de un lazo acordado o registró una entrega):
    se corta la racha de lazos disueltos seguidos."""
    con.execute("UPDATE users SET fail_streak=0 WHERE id=? AND fail_streak>0", (uid,))


def inactive_state(con, uid: int, now: float | None = None):
    now = now or time.time()
    u = con.execute("SELECT inactive_until, inactive_hold FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        return None
    if u["inactive_hold"]:
        return {"hold": True, "until": None, "reason": INACTIVO_2}
    if u["inactive_until"] and u["inactive_until"] > now:
        import datetime
        d = datetime.datetime.fromtimestamp(u["inactive_until"] - 5 * 3600, datetime.timezone.utc).strftime("%d/%m/%Y")
        return {"hold": False, "until": u["inactive_until"],
                "reason": f"Estás inactiva en Ayni hasta el {d}: dos lazos seguidos tuyos se disolvieron porque no "
                          "respondiste a tiempo. Hasta esa fecha no puedes proponer pares y tus pares no participan."}
    return None


def come_back(con, uid: int):
    con.execute("UPDATE users SET inactive_hold=0, inactive_until=NULL, fail_streak=0 WHERE id=?", (uid,))


def _record_duel(con, round_id, offer_id, d, want_of, kind="ronda", edge_id=None):
    """Guarda un duelo Lotka-Volterra y avisa a las dos personas."""
    con.execute("INSERT INTO duels(round_id, offer_id, a, b, xa, xb, dxa, dxb, winner, kind, edge_id, want_a, want_b)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (round_id, offer_id, d.a, d.b, d.xa, d.xb, d.dxa, d.dxb, d.winner, kind, edge_id,
                 want_of.get(d.a), want_of.get(d.b)))
    item = listing_title(con, offer_id)
    loser = d.b if d.winner == d.a else d.a
    notify(con, d.winner, f"Ganaste un duelo Lotka-Volterra por «{item}» frente a {name(con, loser)}. "
                          "Míralo en Yo → Duelos Lotka-Volterra.")
    notify(con, loser, f"Participaste en un duelo Lotka-Volterra por «{item}» y tuvo prioridad {name(con, d.winner)}. "
                       "Míralo en Yo → Duelos Lotka-Volterra.")


def _lost_before(con, offer_id: int, want_id: int) -> bool:
    """¿Este deseo ya perdió un duelo por esta oferta?  (Para no repetir el mismo duelo.)"""
    return bool(con.execute(
        "SELECT 1 FROM duels WHERE offer_id=? AND ((want_a=? AND winner<>a) OR (want_b=? AND winner<>b)) LIMIT 1",
        (offer_id, want_id, want_id)).fetchone())


def _create_loop(con, round_id, kind, edges, now, ttl, created, cfg=None):
    """edges: lista de (giver, receiver, offer_id, want_id, rank)."""
    # v0.12: si el lazo incluye una oferta permanente, hay un día para aceptar (si no, dos)
    if con.execute(f"SELECT 1 FROM listings WHERE permanent=1 AND id IN ({','.join('?' * len(edges))})",
                   [e[2] for e in edges]).fetchone():
        ttl = min(ttl, now + float(getattr(cfg, "PERM_DAYS", 1.0)) * 86400)
    lid = con.execute("INSERT INTO loops(round_id, kind, created, expires) VALUES (?,?,?,?)",
                      (round_id, kind, now, ttl)).lastrowid
    members = []
    for g_, r_, *_ in edges:
        for u in (g_, r_):
            if u not in members:
                members.append(u)
    for uid in members:
        con.execute("INSERT INTO loop_members(loop_id, user_id) VALUES (?,?)", (lid, uid))
    for giver, receiver, oid, wid, rnk in edges:
        con.execute(
            "INSERT INTO edges(loop_id, giver_id, receiver_id, offer_id, want_id, lv_rank, wait_give, wait_receive)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (lid, giver, receiver, oid, wid, rnk, now - created.get(oid, now), now - created.get(wid, now)))
        con.execute("UPDATE listings SET units_left = units_left - 1 WHERE id IN (?,?)", (oid, wid))
    return lid, members


# ------------------------------------------------------------------ la ronda
def run_round(con, cfg) -> dict:
    """Una ronda de compensación completa.  Devuelve un resumen."""
    ensure_vectors(con)          # bi-encoder: vectores de lo recién publicado, en lote
    ensure_rerank(con)           # cross-encoder: lee los pares candidatos nuevos, en lote
    ensure_alt_vectors(con)      # v0.12.14: platos de las huecas y opciones de los deseos de comida
    now = time.time()
    with db.lock():
        _expire(con, now, cfg)
        _dissolve_unchatted(con, now, cfg)      # v0.12.13
        maintenance(con, now)
        out, inn = pending(con)
        users: dict[int, UserState] = {}
        city: dict[int, str] = {}
        # v0.13: la capacidad de trueque cambia SOLO al registrarse el código de una entrega:
        # no hay unidades «comprometidas» por lazos pendientes, y el motor no limita cuánto se da
        # (el requisito de 1 unidad se pide al proponer un par).  Sin bonos: los decide el admin.
        # Las personas inactivas (dos lazos seguidos disueltos por no responder) no participan.
        for u in con.execute("SELECT id, capacity, bonus, city FROM users WHERE suspended=0 "
                             "AND (banned_until IS NULL OR banned_until < ?) AND (inactive_until IS NULL OR inactive_until < ?) "
                             "AND COALESCE(inactive_hold, 0)=0", (now, now)):
            users[u["id"]] = UserState(u["id"], capacity=u["capacity"], giveable=10 ** 9,
                                       bonus=u["bonus"] if getattr(cfg, "BONUS_ON", False) else 0.0)
            city[u["id"]] = u["city"]
        offers, wants = [], []
        # v0.13: una oferta (o un deseo) está en UN solo lazo a la vez, sin importar sus unidades:
        # mientras su lazo esté propuesto o acordado y sin código, no entra a otro.
        busy = {r[0] for r in con.execute(
            "SELECT e.offer_id FROM edges e JOIN loops l ON l.id=e.loop_id WHERE l.status IN ('propuesto','acordado') "
            "AND e.received IS NULL UNION SELECT e.want_id FROM edges e JOIN loops l ON l.id=e.loop_id "
            "WHERE l.status IN ('propuesto','acordado') AND e.received IS NULL")}
        # v0.5: solo entran al banco las publicaciones con par (oferta ↔ deseo).  v0.13: basta el par;
        # lo cumplido (oferta) o saciado (deseo) sale por sí solo al registrarse su código (active=2).
        for l in con.execute("SELECT * FROM listings WHERE active=1 AND units_left>0 AND pair_id IS NOT NULL").fetchall():
            if l["user_id"] not in users or l["id"] in busy:          # cuenta suspendida, o ya en un lazo
                continue
            vec = ensure_embedding(con, l)
            if l["kind"] == "offer":
                offers.append(Offer(l["id"], l["user_id"], l["category"], l["title"], match_keywords(l),
                                    l["description"], l["mode"], city[l["user_id"]], l["created"], vec,
                                    hueca=bool(l["hueca"])))
            else:
                wants.append(Want(l["id"], l["user_id"], l["category"], l["title"], l["keywords"],
                                  city[l["user_id"]], l["created"], vec))
        blocked = {(r["offer_id"], r["want_id"]) for r in
                   con.execute("SELECT offer_id, want_id FROM blocked_pairs WHERE until > ?", (now,))}
        # v0.13: dos personas en pausa (lazo expirado o disuelto) no se juntan en un lazo nuevo por un día
        paused = {(r["a"], r["b"]) for r in con.execute("SELECT a, b FROM blocked_people WHERE until > ?", (now,))}
        if paused:
            for o in offers:
                for w in wants:
                    if (min(o.user_id, w.user_id), max(o.user_id, w.user_id)) in paused:
                        blocked.add((o.id, w.id))
        # (v0.13: se eliminó la «regla de los dos deseos»; el único veto por estado es el de proponer pares)

        caps = [r["capacity"] for r in con.execute("SELECT capacity FROM users")]
        cyc = current_cycle(con)
        cur = con.execute(
            "INSERT INTO rounds(ran, econ_cycle, n_offers, n_wants, n_lazos, n_directos, n_disputes, variance, gini)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (now, cyc, len(offers), len(wants), 0, 0, 0, variance(caps), gini(caps)))
        round_id = cur.lastrowid
        created = {o.id: o.created for o in offers}
        created.update({w.id: w.created for w in wants})
        ttl = now + cfg.PROPOSAL_TTL_MIN * 60

        # v0.13: ya no hay «retos en vivo»: un lazo propuesto no se le quita a nadie.
        # La ronda: disputas Lotka-Volterra (Copeland) y luego lazos de dos personas.
        ceiling = float(getattr(cfg, "RECEIVE_CEILING", 0) or 0)
        res = clear(users, offers, wants, lv_params(cfg),
                    ClearingConfig(int(cfg.MAX_LOOP_LEN), bool(cfg.ALLOW_DIRECT), ceiling if ceiling > 0 else None), blocked)
        con.execute("UPDATE rounds SET n_lazos=?, n_directos=?, n_disputes=? WHERE id=?",
                    (sum(l.kind == "lazo" for l in res.loops), sum(l.kind == "directo" for l in res.loops),
                     res.disputes, round_id))
        for oid, d, want_of in res.duels:
            _record_duel(con, round_id, oid, d, want_of)

        for loop in res.loops:
            lid, _ = _create_loop(con, round_id, loop.kind,
                                  [(e.giver, e.receiver, e.offer_id, e.want_id, e.rank) for e in loop.edges],
                                  now, ttl, created, cfg)
            n = len(loop.members)
            for uid in loop.members:
                item = listing_title(con, loop.edges[0].offer_id)
                if loop.kind == "lazo":
                    msg = f"¡Se formó un lazo de {n} personas para ti! Revísalo y acepta."
                elif uid == loop.edges[0].receiver:
                    msg = f"Posible lazo: {name(con, loop.edges[0].giver)} ofrece «{item}», que tú deseas. Revísalo en Mis lazos y acepta."
                else:
                    msg = f"Posible lazo: {name(con, loop.edges[0].receiver)} desea «{item}», que tú ofreces. Revísalo en Mis lazos y acepta."
                notify(con, uid, msg, lid, loud="posible")

        closed = _maybe_close_cycle(con, cfg, now)
        con.commit()
        return {"round_id": round_id, "lazos": sum(l.kind == "lazo" for l in res.loops),
                "directos": sum(l.kind == "directo" for l in res.loops),
                "disputas": res.disputes, "ciclo_cerrado": closed}


def _expire(con, now: float, cfg=None):
    """Un lazo propuesto que no aceptan TODAS sus personas en el plazo (2 días)
    expira.  Las parejas oferta-deseo en las que participa quien no aceptó se
    bloquean por un tiempo, así la siguiente ronda busca a otras personas con
    las que se pueda hacer el match (si las hay)."""
    block_days = float(getattr(cfg, "PAUSE_DAYS", 4.0))
    for l in con.execute("SELECT id FROM loops WHERE status='propuesto' AND expires < ?", (now,)).fetchall():
        con.execute("UPDATE loops SET status='expirado', closed=? WHERE id=?", (now, l["id"]))
        members = con.execute("SELECT user_id, accepted FROM loop_members WHERE loop_id=?", (l["id"],)).fetchall()
        silent = {m["user_id"] for m in members if m["accepted"] != 1}
        # v0.13: quien no respondió y cada persona con quien iba a intercambiar no se juntan en un
        # lazo nuevo durante un día; con las demás personas, ambas siguen libres.
        for e in con.execute("SELECT giver_id, receiver_id FROM edges WHERE loop_id=?", (l["id"],)).fetchall():
            if e["giver_id"] in silent or e["receiver_id"] in silent:
                pause_people(con, e["giver_id"], e["receiver_id"], now + block_days * 86400)
        _restore_units(con, l["id"])
        names = ", ".join(name(con, u) for u in silent)
        item = loop_item(con, l["id"])
        for m in members:
            if m["user_id"] in silent:
                notify(con, m["user_id"], f"Tu posible lazo por «{item}» se disolvió porque no lo aceptaste en el plazo. "
                                          "Tus publicaciones siguen activas y la red buscará un lazo con otra persona.", l["id"])
            else:
                notify(con, m["user_id"], f"Tu posible lazo por «{item}» se disolvió porque {names} no lo aceptó en el plazo. "
                                          "La red buscará a otra persona para tu intercambio.", l["id"])
        for u in silent:
            inactivity_strike(con, u, now, cfg)


REMINDER_TXT = (
    "Hola. {courier} registró que te entregó «{item}» hace más de 12 horas y todavía no registra el código del "
    "delivery. Si aún no le diste el código, dáselo (lo ves en Delivery). Si no se lo diste por alguna razón, "
    "explícala respondiendo a este mensaje.\n\n"
    "Si no das una explicación, o si la explicación ante la moderadora no es legítima, y quien repartió logra probar "
    "que sí hizo la entrega y no se le dio el código, se penalizará a la persona que no dio el código con un mes sin "
    "poder proponer pares oferta-deseo. Esa penalización puede reevaluarse a tu pedido una sola vez: la petición "
    "debe hacerse respondiendo a este mensaje.")


def maintenance(con, now: float | None = None):
    """v0.12: tareas que corren con cada ronda.
    · Ofertas permanentes cuyo mes terminó: salen de la Feria y de las rondas, y se
      pregunta a la persona si desea renovarla.
    · Deliveries entregados hace 12 horas sin código: mensaje automático de Moderación
      a quien pidió."""
    now = now or time.time()
    for o in con.execute("SELECT id, user_id, title, category FROM listings WHERE kind='offer' AND permanent=1 AND active=1 "
                         "AND perm_until IS NOT NULL AND perm_until < ?", (now,)).fetchall():
        busy = con.execute("SELECT 1 FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.offer_id=? AND e.received IS NULL "
                           "AND l.status IN ('propuesto','acordado')", (o["id"],)).fetchone()
        if busy:
            continue          # se termina de cumplir lo comprometido; luego vence
        con.execute("UPDATE listings SET active=0 WHERE id=?", (o["id"],))
        notify(con, o["user_id"], f"🔁 Terminó el mes de tu oferta permanente «{o['title']}». Ya no aparece en la Feria. "
                                  "¿Deseas renovarla por otro mes, con la misma información? Toca aquí.",
               link=f"#/renovar/{o['id']}")
    for d in con.execute("SELECT * FROM deliveries WHERE status='entregado' AND reminded IS NULL AND delivered < ?",
                         (now - 12 * 3600,)).fetchall():
        mod_message(con, d["requester_id"], REMINDER_TXT.format(courier=name(con, d["courier_id"]), item=d["item"]), auto=True)
        con.execute("UPDATE deliveries SET reminded=? WHERE id=?", (now, d["id"]))
    con.commit()


# ------------------------------------------------------- ciclos económicos
def _maybe_close_cycle(con, cfg, now: float) -> bool:
    cyc = con.execute("SELECT * FROM econ_cycles WHERE ended IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    # Solo cuentan las rondas en que hubo intercambios (si no, la varianza no se mueve).
    hist = [r["variance"] for r in con.execute(
        "SELECT variance FROM rounds WHERE econ_cycle=? AND (n_lazos+n_directos)>0 ORDER BY id", (cyc["id"],))]
    det = CycleDetector(int(cfg.CYCLE_PATIENCE), float(cfg.CYCLE_TOL), int(cfg.CYCLE_MIN_POINTS))
    hit = any(det.push(v) for v in hist) if hist else False
    # v0.13: un ciclo dura hasta que la varianza alcanza su mínimo; ya no hay plazo de un mes
    max_days = float(getattr(cfg, "CYCLE_MAX_DAYS", 0) or 0)
    too_old = max_days > 0 and now - cyc["started"] > max_days * 86400
    if not (hit or too_old):
        return False
    close_cycle(con, cfg, now, min(hist) if hist else None)
    return True


def close_cycle(con, cfg, now: float | None = None, vmin: float | None = None):
    now = now or time.time()
    cyc = con.execute("SELECT * FROM econ_cycles WHERE ended IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    if not getattr(cfg, "BONUS_ON", False):
        # v0.13: al llegar al mínimo de la varianza Ayni NO hace nada con las capacidades ni los
        # bonos: solo avisa al administrador, que decide si se activa algo en una actualización.
        days = (now - cyc["started"]) / 86400
        v = f"{vmin:.2f}" if vmin is not None else "—"
        for a in con.execute("SELECT id FROM users WHERE is_admin=1").fetchall():
            notify(con, a["id"], f"📉 Ciclo {cyc['id']}: la varianza de la capacidad de trueque alcanzó su mínimo "
                                 f"({v}) tras {days:.0f} días. Ayni no aplicó jubileo ni bonos: revisa los datos y decide "
                                 "si quieres activarlos en una actualización.")
        con.execute("UPDATE econ_cycles SET ended=?, min_variance=? WHERE id=?", (now, vmin, cyc["id"]))
        con.execute("INSERT INTO econ_cycles(started) VALUES (?)", (now,))
        return
    for u in con.execute("SELECT id, capacity FROM users").fetchall():
        wr = [r["w"] for r in con.execute(
            "SELECT wait_receive w FROM edges WHERE receiver_id=? AND received BETWEEN ? AND ?",
            (u["id"], cyc["started"], now))]
        wg = [r["w"] for r in con.execute(
            "SELECT wait_give w FROM edges WHERE giver_id=? AND received BETWEEN ? AND ?",
            (u["id"], cyc["started"], now))]
        rho, bonus = reciprocity_bonus(wr, wg, cfg.BONUS_LAMBDA)
        newcap = jubilee(u["capacity"], cfg.K0, cfg.JUBILEE_ETA)
        con.execute("UPDATE users SET capacity=?, bonus=? WHERE id=?", (newcap, bonus, u["id"]))
        if abs(newcap - u["capacity"]) > 1e-9:
            con.execute("INSERT INTO capacity_log(user_id, delta, reason, econ_cycle, created) VALUES (?,?,?,?,?)",
                        (u["id"], newcap - u["capacity"], "jubileo", cyc["id"], now))
        msg = "Empezó un nuevo ciclo. Tu capacidad se acercó al equilibrio común."
        if bonus > 0:
            msg += f" Como esperaste más para recibir que para dar (tiempo relativo {rho:.2f}), tendrás prioridad en las disputas."
        notify(con, u["id"], msg)
    con.execute("UPDATE econ_cycles SET ended=?, min_variance=? WHERE id=?", (now, vmin, cyc["id"]))
    con.execute("INSERT INTO econ_cycles(started) VALUES (?)", (now,))


# --------------------------------------------------------------- acciones
class Forbidden(Exception):
    pass


class NeedsProof(Exception):
    """Tercera vez sin código: hay que explicar y mostrar pruebas."""


# ------------------------------------------------- cumplimiento y sanciones
"""
Reglas de cumplimiento (v0.4):

- Cuando un lazo se acuerda, cada entrega recibe un CÓDIGO de 4 dígitos que
  solo ve quien recibe.  Al recibir, se lo dice en persona a quien le dio; esa
  persona lo escribe en la app y así REGISTRA SU CUMPLIMIENTO.  Recién ahí
  cambia la capacidad de trueque (quien da -1, quien recibe +1).
- Para ACEPTAR un lazo nuevo en el que recibes algo, primero tienes que haber
  registrado el cumplimiento de lo que prometiste en lazos anteriores (con un
  margen de gracia de FULFILL_GRACE_DAYS días desde que el lazo se acordó).
- Excepciones: dos veces puedes aceptar sin haber registrado tus códigos.
- La tercera vez debes explicar qué pasó y subir hasta 3 fotos de prueba.
  Moderación las revisa.  Si no presentas pruebas, se aplica la sanción del
  siguiente escalón y tu contador vuelve a cero ("empiezas como nueva"):
      escalón 1: 1 mes sin ofrecer ni pedir
      escalón 2: 8 meses
      escalón 3: exclusión definitiva
"""
SANCTION_DAYS = {1: 30, 2: 240, 3: None}      # None = definitiva
PERMANENT = 1e12                                # una fecha imposible: "para siempre"


def new_code() -> str:
    import secrets
    return f"{secrets.randbelow(10000):04d}"


def overdue(con, uid: int, cfg, exclude_loop: int | None = None) -> list:
    """Entregas prometidas por uid, acordadas hace más del margen de gracia, sin código registrado."""
    limit = time.time() - cfg.FULFILL_GRACE_DAYS * 86400
    return con.execute(
        "SELECT e.*, l.id lid FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.giver_id=? AND l.status='acordado' "
        "AND e.received IS NULL AND e.agreed IS NOT NULL AND e.agreed <= ? AND l.id<>?",
        (uid, limit, exclude_loop or -1)).fetchall()


def banned(u) -> bool:
    return bool(u["banned_until"]) and u["banned_until"] > time.time()


def ban_message(u) -> str:
    if u["banned_until"] >= PERMANENT:
        return "Tu cuenta ya no puede participar en los intercambios por incumplimientos repetidos."
    import datetime
    d = datetime.datetime.fromtimestamp(u["banned_until"]).strftime("%d/%m/%Y")
    return f"No puedes ofrecer, pedir ni aceptar lazos hasta el {d}, por no registrar tus entregas."


def apply_sanction(con, uid: int) -> int:
    u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    level = min(3, u["sanction_level"] + 1)
    days = SANCTION_DAYS[level]
    until = PERMANENT if days is None else time.time() + days * 86400
    con.execute("UPDATE users SET sanction_level=?, banned_until=?, strikes=0 WHERE id=?", (level, until, uid))
    con.execute("UPDATE listings SET active=0 WHERE user_id=? AND active=1", (uid,))    # se pausan sus publicaciones
    msg = {1: "Por no registrar tus entregas ni presentar pruebas, no podrás ofrecer ni pedir durante 1 mes. Luego empiezas de nuevo.",
           2: "Por segunda vez sin registrar tus entregas ni presentar pruebas: no podrás participar durante 8 meses.",
           3: "Por tercera vez sin registrar tus entregas: tu cuenta ya no puede participar en los intercambios."}[level]
    notify(con, uid, msg)
    return level


def respond(con, loop_id: int, uid: int, yes: bool, cfg=None, proof: dict | None = None) -> dict:
    """Aceptar o rechazar un lazo propuesto.  Devuelve información para la interfaz."""
    from .config import Config
    cfg = cfg or Config
    info = {}
    with db.lock():
        loop = con.execute("SELECT * FROM loops WHERE id=?", (loop_id,)).fetchone()
        m = con.execute("SELECT * FROM loop_members WHERE loop_id=? AND user_id=?", (loop_id, uid)).fetchone()
        if not loop or not m:
            raise Forbidden("No participas en este lazo.")
        if loop["status"] != "propuesto":
            raise Forbidden("Este lazo ya no está esperando respuestas.")
        u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if yes:
            if banned(u):
                raise Forbidden(ban_message(u))
            # v0.12: ya no hay excepciones ni sanciones por entregas sin registrar; rige el
            # requisito mínimo para proponer pares (can_propose) y moderación decide los casos.
        con.execute("UPDATE loop_members SET accepted=? WHERE loop_id=? AND user_id=?", (1 if yes else 0, loop_id, uid))
        others = [r["user_id"] for r in con.execute("SELECT user_id FROM loop_members WHERE loop_id=? AND user_id<>?", (loop_id, uid))]
        if not yes:
            now = time.time()
            con.execute("UPDATE loops SET status='rechazado', closed=? WHERE id=?", (now, loop_id))
            # v0.12.14: se busca a otra persona; quien rechazó y cada persona con quien iba a
            # intercambiar no vuelven a ser propuestas juntas durante cuatro días
            for e in con.execute("SELECT giver_id, receiver_id FROM edges WHERE loop_id=? AND (giver_id=? OR receiver_id=?)",
                                 (loop_id, uid, uid)).fetchall():
                pause_people(con, e["giver_id"], e["receiver_id"],
                             now + float(getattr(cfg, "REJECT_PAUSE_DAYS", 4.0)) * 86400)
            _restore_units(con, loop_id)
            item = loop_item(con, loop_id)
            for o in others:
                notify(con, o, f"Tu posible lazo por «{item}» se disolvió porque {name(con, uid)} no puede hacer este "
                               "intercambio. Tus ofertas y deseos vuelven a la búsqueda con otras personas.", loop_id)
        else:
            left = con.execute("SELECT COUNT(*) c FROM loop_members WHERE loop_id=? AND (accepted IS NULL OR accepted=0)",
                               (loop_id,)).fetchone()["c"]
            if left:
                who = name(con, uid)
                for o in others:
                    accept_notice(con, o, f"{who} aceptó el intercambio. Falta que acepten {left} persona{'s' if left > 1 else ''}.",
                                  loop_id)
            if left == 0:
                now = time.time()
                con.execute("UPDATE loops SET status='acordado' WHERE id=?", (loop_id,))
                for e in con.execute("SELECT e.id, o.permanent FROM edges e JOIN listings o ON o.id=e.offer_id "
                                     "WHERE e.loop_id=?", (loop_id,)).fetchall():
                    # v0.13: instancia de oferta permanente: 1 día para entrar al chat; ocasional: 2 días
                    days = float(getattr(cfg, "PERM_DAYS", 1.0) if e["permanent"] else getattr(cfg, "CHAT_DAYS", 2.0))
                    con.execute("UPDATE edges SET code=?, agreed=?, chat_deadline=? WHERE id=?",
                                (new_code(), now, now + days * 86400, e["id"]))
                for x in others + [uid]:
                    notify(con, x, "¡Ambas personas aceptaron! Entren al chat para coordinar la entrega (si alguna no entra "
                                   "en el plazo, el lazo se disuelve). Quien recibe tiene un código para darlo al recibir.",
                           loop_id, loud="acordado")
                    if x != uid:
                        accept_notice(con, x, "Todas las personas aceptaron el intercambio: ya pueden coordinar las entregas.",
                                      loop_id, in_app=False)
        con.commit()
    return info


def decline_without_proof(con, loop_id: int, uid: int) -> int:
    """La persona no tiene pruebas: se aplica la sanción y el lazo se rechaza."""
    with db.lock():
        level = apply_sanction(con, uid)
        con.commit()
    respond(con, loop_id, uid, False)
    return level


def fulfill(con, edge_id: int, uid: int, code: str, cfg=None) -> None:
    """Quien dio escribe el código que le dictó quien recibió."""
    from .config import Config
    cfg = cfg or Config
    with db.lock():
        e = _edge_in_agreed(con, edge_id)
        if e["giver_id"] != uid:
            raise Forbidden("Solo quien entrega registra el código.")
        if e["received"]:
            raise Forbidden("Esta entrega ya está registrada.")
        # v0.12: sin límite de intentos.  Vale el código de quien recibe o el que generó moderación.
        if (code or "").strip() not in {e["code"], e["mod_code"]} - {None, ""}:
            con.execute("UPDATE edges SET code_tries=code_tries+1 WHERE id=?", (edge_id,))
            con.commit()
            raise Forbidden("Código incorrecto. Revisa los 4 dígitos e inténtalo otra vez.")
        out = _complete_edge(con, e)
        con.commit()
        return out


def _complete_edge(con, e):
    now = time.time()
    con.execute("UPDATE edges SET received=?, delivered=COALESCE(delivered, ?) WHERE id=?", (now, now, e["id"]))
    cyc = current_cycle(con)
    # Supuesto 4 del artículo
    con.execute("UPDATE users SET capacity = capacity - 1 WHERE id=?", (e["giver_id"],))
    con.execute("UPDATE users SET capacity = capacity + 1 WHERE id=?", (e["receiver_id"],))
    con.execute("INSERT INTO capacity_log(user_id, delta, reason, edge_id, econ_cycle, wait, created) VALUES (?,?,?,?,?,?,?)",
                (e["giver_id"], -1, "dar", e["id"], cyc, e["wait_give"], now))
    con.execute("INSERT INTO capacity_log(user_id, delta, reason, edge_id, econ_cycle, wait, created) VALUES (?,?,?,?,?,?,?)",
                (e["receiver_id"], +1, "recibir", e["id"], cyc, e["wait_receive"], now))
    # v0.8: lo cumplido sale de la Feria y de «Se busca».  No se borra la fila:
    # queda archivada (active=2) porque el Historial y moderación la necesitan.
    con.execute("UPDATE listings SET active=2, units_left=0 WHERE id IN (?, ?)", (e["offer_id"], e["want_id"]))
    mark_active(con, e["giver_id"])
    mark_active(con, e["receiver_id"])
    # v0.11: si era una oferta permanente, nace la siguiente de la serie (y un deseo guardado)
    from . import permanentes
    renewed = permanentes.renew(con, con.execute("SELECT * FROM listings WHERE id=?", (e["offer_id"],)).fetchone())
    if renewed and isinstance(renewed, dict) and renewed.get("offer_id"):
        notify_watchers(con, e["offer_id"], renewed["offer_id"])     # v0.13: nació la siguiente instancia
    con.execute("DELETE FROM listing_watch WHERE listing_id=?", (e["offer_id"],))
    # v0.9: tras 5 dando y 5 recibiendo, se revisa una vez la capacidad inicial (precios.py)
    from . import precios
    for u in (e["giver_id"], e["receiver_id"]):
        precios.revisar(con, u, K0_DEFAULT, notify)
    title = listing_title(con, e["offer_id"])
    notify(con, e["receiver_id"], f"{name(con, e['giver_id'])} registró la entrega de «{title}». Cuéntale a la red cómo te fue.", e["loop_id"])
    notify(con, e["giver_id"], f"Entrega registrada: «{title}». ¡Gracias por cumplir!", e["loop_id"])
    left = con.execute("SELECT COUNT(*) c FROM edges WHERE loop_id=? AND received IS NULL", (e["loop_id"],)).fetchone()["c"]
    if left == 0:
        con.execute("UPDATE loops SET status='completado', closed=? WHERE id=?", (now, e["loop_id"]))
        for m in con.execute("SELECT user_id FROM loop_members WHERE loop_id=?", (e["loop_id"],)).fetchall():
            notify(con, m["user_id"], "Lazo completado. Gracias por sostener la red.", e["loop_id"])
    return {"renewed": renewed}


def claim_without_code(con, edge_id: int, uid: int, explanation: str, files: list) -> int:
    """Quien entregó pero no recibió el código pide que moderación lo registre."""
    with db.lock():
        e = _edge_in_agreed(con, edge_id)
        if e["giver_id"] != uid or e["received"]:
            raise Forbidden("No puedes reclamar esta entrega.")
        pid = con.execute("INSERT INTO proofs(user_id, loop_id, edge_id, kind, explanation, created) VALUES (?,?,?,?,?,?)",
                          (uid, e["loop_id"], edge_id, "sin_codigo", explanation[:1000], time.time())).lastrowid
        for full, thumb in files:
            con.execute("INSERT INTO proof_files(proof_id, file, thumb) VALUES (?,?,?)", (pid, full, thumb))
        for mod in con.execute("SELECT id FROM users WHERE is_admin=1 OR is_mod=1").fetchall():
            notify(con, mod["id"], "Alguien entregó y no recibió el código: revisa sus pruebas en Moderación.")
        con.commit()
        return pid


def review_proof(con, proof_id: int, mod_id: int, accept: bool):
    with db.lock():
        p = con.execute("SELECT * FROM proofs WHERE id=?", (proof_id,)).fetchone()
        if not p or p["status"] != "pendiente":
            raise Forbidden("Esa prueba ya fue revisada.")
        con.execute("UPDATE proofs SET status=?, reviewed_by=? WHERE id=?", ("aceptada" if accept else "rechazada", mod_id, proof_id))
        if p["kind"] == "sin_codigo":
            if accept:
                e = con.execute("SELECT e.*, l.status FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.id=?", (p["edge_id"],)).fetchone()
                if e and not e["received"] and e["status"] == "acordado":
                    _complete_edge(con, e)
            else:
                notify(con, p["user_id"], "Moderación no pudo confirmar tu entrega con las pruebas enviadas.")
        else:   # excepción con pruebas
            if accept:
                notify(con, p["user_id"], "Moderación aceptó tus pruebas de cumplimiento. Gracias.")
            else:
                apply_sanction(con, p["user_id"])
        con.commit()


def add_review(con, edge_id: int, uid: int, rating: int, comment: str | None = None):
    """Reseña de lo recibido: la escribe SOLO quien recibe, sobre quien da.
    v0.11: se puede calificar desde que el intercambio está acordado (en la misma
    caja del código), con estrellas solas o con comentario, y se puede corregir:
    una segunda llamada actualiza la calificación o agrega el comentario."""
    with db.lock():
        e = con.execute("SELECT e.*, l.status FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.id=?", (edge_id,)).fetchone()
        if not e or uid not in (e["giver_id"], e["receiver_id"]):
            raise Forbidden("No participaste en esta entrega.")
        if uid != e["receiver_id"]:
            raise Forbidden("La reseña la deja quien recibe, sobre lo que recibió.")
        if e["status"] not in ("acordado", "completado"):
            raise Forbidden("Podrás calificar cuando el intercambio esté acordado.")
        target = e["giver_id"]
        rating = max(1, min(5, int(rating)))
        old = con.execute("SELECT * FROM reviews WHERE edge_id=? AND author_id=?", (edge_id, uid)).fetchone()
        text = (comment if comment is not None else (old["comment"] if old else "")).strip()[:600]
        if old:
            con.execute("UPDATE reviews SET rating=?, comment=? WHERE id=?", (rating, text, old["id"]))
            con.execute("UPDATE users SET rating_sum=rating_sum+? WHERE id=?", (rating - old["rating"], target))
        else:
            con.execute("INSERT INTO reviews(edge_id, author_id, target_id, rating, comment, role, created) VALUES (?,?,?,?,?,?,?)",
                        (edge_id, uid, target, rating, text, "da", time.time()))
            con.execute("UPDATE users SET rating_sum=rating_sum+?, rating_n=rating_n+1 WHERE id=?", (rating, target))
            notify(con, target, f"{name(con, uid)} calificó lo que le diste.", e["loop_id"])
        con.commit()


def _edge_in_agreed(con, edge_id: int):
    e = con.execute("SELECT e.*, l.status FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.id=?", (edge_id,)).fetchone()
    if not e:
        raise Forbidden("No existe esa entrega.")
    if e["status"] != "acordado":
        raise Forbidden("El lazo aún no está acordado por todas las personas.")
    return e


# ------------------------------------------------------------------ v0.12: contadores
def msg_unread(con, uid: int) -> int:
    """v0.12: total de mensajes sin leer (intercambios, mingas, directos, deliveries y Moderación)."""
    c = con
    n = c.execute("SELECT COUNT(*) n FROM messages m JOIN edges e ON e.id=m.edge_id JOIN loops l ON l.id=e.loop_id "
                  "WHERE (e.giver_id=? OR e.receiver_id=?) AND m.user_id<>? AND m.hidden=0 AND l.status IN ('acordado','completado') "
                  "AND m.id > COALESCE((SELECT last_id FROM thread_reads WHERE user_id=? AND thread='e:'||e.id),0)",
                  (uid, uid, uid, uid)).fetchone()["n"]
    n += c.execute("SELECT COUNT(*) n FROM minga_messages mm JOIN minga_members mb ON mb.minga_id=mm.minga_id AND mb.user_id=? "
                   "JOIN mingas mg ON mg.id=mm.minga_id WHERE mm.user_id<>? AND mm.hidden=0 AND mg.active=1 "
                   "AND mm.id > COALESCE((SELECT last_id FROM thread_reads WHERE user_id=? AND thread='m:'||mm.minga_id),0)",
                   (uid, uid, uid)).fetchone()["n"]
    n += c.execute("SELECT COUNT(*) n FROM dms d WHERE to_id=? AND hidden=0 "
                   "AND id > COALESCE((SELECT last_id FROM thread_reads WHERE user_id=? AND thread='p:'||d.from_id),0)",
                   (uid, uid)).fetchone()["n"]
    n += c.execute("SELECT COUNT(*) n FROM delivery_msgs dm JOIN deliveries d ON d.id=dm.delivery_id "
                   "WHERE dm.user_id<>? AND (d.requester_id=? OR d.sender_id=? OR d.receiver_id=? OR "
                   "(d.edge_id IS NOT NULL AND (d.origin_id=? OR d.dest_id=?))) "
                   "AND dm.id > COALESCE((SELECT last_id FROM thread_reads WHERE user_id=? AND thread='d:'||d.id),0)",
                   (uid, uid, uid, uid, uid, uid, uid)).fetchone()["n"]
    return n + mod_unread(con, uid)


def mod_unread(con, uid: int) -> int:
    return con.execute("SELECT COUNT(*) n FROM mod_msgs WHERE user_id=? AND (mod_id IS NOT NULL OR auto=1) "
                       "AND id > COALESCE((SELECT last_id FROM thread_reads WHERE user_id=? AND thread='x:me'),0)",
                       (uid, uid)).fetchone()["n"]


def badge_count(con, uid: int) -> int:
    """v0.12.14: el número sobre el ícono de Ayni (como en WhatsApp): avisos que llegaron
    desde la última vez que la persona usó Ayni.  Al abrir Ayni vuelve a cero."""
    r = con.execute("SELECT last_open FROM users WHERE id=?", (uid,)).fetchone()
    since = (r["last_open"] if r else None) or 0
    return con.execute("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND created > ?", (uid, since)).fetchone()["c"]


# ------------------------------------------------------------------ v0.13
def pause_people(con, a: int, b: int, until: float):
    """Dos personas que no se juntan en un lazo nuevo hasta `until` (en ambos sentidos)."""
    con.execute("INSERT INTO blocked_people(a, b, until) VALUES (?,?,?) "
                "ON CONFLICT(a, b) DO UPDATE SET until=MAX(until, excluded.until)", (min(a, b), max(a, b), until))


def chat_opened(con, edge_id: int, uid: int) -> bool:
    """¿Esta persona entró alguna vez al chat de esta entrega?  (Escribir también cuenta.)"""
    return bool(con.execute("SELECT 1 FROM chat_opens WHERE edge_id=? AND user_id=?", (edge_id, uid)).fetchone()
                or con.execute("SELECT 1 FROM messages WHERE edge_id=? AND user_id=? LIMIT 1", (edge_id, uid)).fetchone()
                or con.execute("SELECT 1 FROM thread_reads WHERE user_id=? AND thread=?", (uid, f"e:{edge_id}")).fetchone())


def _dissolve_unchatted(con, now: float, cfg=None):
    """v0.12.14: la regla del chat rige para CADA PAR de personas de una entrega, sin importar
    si esa entrega es parte de un lazo de dos, tres o más personas.  Si pasaron dos días
    desde que se acordó y alguna de las dos personas de esa entrega no entró ni una vez a
    su chat, se disuelve solo esa entrega: su oferta y su deseo vuelven a la búsqueda, esas
    dos personas no se juntan en un lazo nuevo por un día, y las demás entregas del lazo
    siguen igual."""
    days = float(getattr(cfg, "PAUSE_DAYS", 4.0))
    struck = set()        # (lazo original, persona): un lazo disuelto cuenta una sola vez por persona
    for e in con.execute("SELECT e.* FROM edges e JOIN loops l ON l.id=e.loop_id WHERE l.status='acordado' "
                         "AND e.received IS NULL AND e.chat_deadline IS NOT NULL AND e.chat_deadline < ?", (now,)).fetchall():
        absent = [u for u in (e["giver_id"], e["receiver_id"]) if not chat_opened(con, e["id"], u)]
        if not absent:
            continue
        old = e["loop_id"]
        # la entrega pasa a un registro propio («disuelto»); el resto del lazo no se toca
        nid = con.execute("INSERT INTO loops(round_id, kind, created, expires, status, closed) "
                          "SELECT round_id, 'directo', created, expires, 'disuelto', ? FROM loops WHERE id=?",
                          (now, old)).lastrowid
        con.execute("UPDATE edges SET loop_id=? WHERE id=?", (nid, e["id"]))
        for u in (e["giver_id"], e["receiver_id"]):
            con.execute("INSERT OR IGNORE INTO loop_members(loop_id, user_id, accepted) VALUES (?,?,1)", (nid, u))
            if not con.execute("SELECT 1 FROM edges WHERE loop_id=? AND (giver_id=? OR receiver_id=?)", (old, u, u)).fetchone():
                con.execute("DELETE FROM loop_members WHERE loop_id=? AND user_id=?", (old, u))
        left = con.execute("SELECT COUNT(*) n, SUM(received IS NULL) p FROM edges WHERE loop_id=?", (old,)).fetchone()
        if not left["n"]:
            con.execute("UPDATE loops SET status='disuelto', closed=? WHERE id=?", (now, old))
        elif not left["p"]:
            con.execute("UPDATE loops SET status='completado', closed=? WHERE id=?", (now, old))
        _restore_units(con, nid)
        pause_people(con, e["giver_id"], e["receiver_id"], now + days * 86400)
        item = listing_title(con, e["offer_id"])
        for u in (e["giver_id"], e["receiver_id"]):
            other = e["receiver_id"] if u == e["giver_id"] else e["giver_id"]
            if u in absent:
                msg = (f"Tu lazo por «{item}» con {name(con, other)} se disolvió porque no entraste al chat en el plazo "
                       "para acordar los detalles de la entrega. Tus publicaciones siguen activas y la red buscará "
                       "otra coincidencia.")
            else:
                msg = (f"Tu lazo por «{item}» con {name(con, other)} se disolvió porque {name(con, other)} no entró al chat "
                       "en el plazo para acordar la entrega. Tus publicaciones siguen activas y la red buscará la "
                       "coincidencia con otras personas.")
            notify(con, u, msg, nid, loud="posible")
        for u in absent:
            if (old, u) not in struck:
                struck.add((old, u))
                inactivity_strike(con, u, now, cfg)


def nudge_chat(con, edge_id: int, uid: int, cfg=None) -> int:
    """Botón «Notificar usar el chat»: como máximo dos veces por persona y entrega, solo con
    el lazo acordado.  Devuelve cuántas veces le quedan."""
    e = con.execute("SELECT e.*, l.status FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.id=?", (edge_id,)).fetchone()
    if not e or uid not in (e["giver_id"], e["receiver_id"]):
        raise Forbidden("Esta entrega no es tuya.")
    if e["status"] != "acordado" or e["received"]:
        raise Forbidden("Solo se puede avisar cuando las dos personas ya aceptaron y la entrega está pendiente.")
    n = (con.execute("SELECT n FROM chat_nudges WHERE edge_id=? AND user_id=?", (edge_id, uid)).fetchone() or {"n": 0})["n"]
    if n >= 2:
        raise Forbidden("Ya usaste los dos avisos para esta entrega.")
    other = e["receiver_id"] if uid == e["giver_id"] else e["giver_id"]
    con.execute("INSERT INTO chat_nudges(edge_id, user_id, n) VALUES (?,?,1) "
                "ON CONFLICT(edge_id, user_id) DO UPDATE SET n=n+1", (edge_id, uid))
    left = max(0.0, (e["chat_deadline"] or time.time()) - time.time())
    h = int(left // 3600)
    falta = f"{h // 24} día{'s' if h // 24 != 1 else ''} y {h % 24} h" if h >= 24 else f"{h} h {int(left % 3600 // 60)} min"
    msg = (f"{name(con, uid)} te pide que entres al chat de su lazo para coordinar la entrega. Si no entras, el lazo "
           f"se disuelve en {falta}.")
    notify(con, other, msg, e["loop_id"], loud="posible")
    return 1 - n
