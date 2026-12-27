"""API REST (Flask) y servidor de la interfaz."""
from __future__ import annotations

import os
import threading
import time
from functools import wraps

from flask import Flask, g, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

import datetime
import hashlib
import json
import re
import secrets

from . import plusvalia, mailer
from . import calles, db, delivery, feria, media, moderation, permanentes, push, rutas, service
from .config import Config
from .engine import semantic

CATEGORIES = [
    ("alimentos", "Alimentos", "🌽"),
    ("huecas", "Huecas", "🍢"),                       # v0.12: negocios de comida, del puesto de pinchos al restaurante
    ("ropa", "Ropa, accesorios y calzado", "👕"),
    ("hogar", "Hogar y muebles", "🪑"),
    ("salud", "Salud y bienestar", "🩺"),
    ("educacion", "Clases y saberes", "📚"),
    ("cuidados", "Cuidados", "🤲"),
    ("oficios", "Oficios y reparaciones", "🔧"),
    ("tecnologia", "Tecnología", "💻"),
    ("transporte", "Transporte", "🚲"),
    ("entregas", "Entregas/Delivery", "🛵"),          # v0.8: quien lleva cosas por la ciudad
    ("arte", "Arte y cultura", "🎨"),
    ("agro", "Agro y semillas", "🌱"),
    ("profesional", "Servicios profesionales", "🎓"),   # con título de tercer nivel: abogacía, ingeniería, medicina…
    ("otros", "Otros", "✨"),
]
CAT_KEYS = {c[0] for c in CATEGORIES}
MODES = {"presencial", "virtual", "envio"}


def create_app(cfg: type[Config] | None = None) -> Flask:
    cfg = cfg or Config
    static = os.path.join(os.path.dirname(__file__), "static")
    app = Flask(__name__, static_folder=static, static_url_path="/static")
    app.config.from_object(cfg)
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                      PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 60)
    if os.environ.get("AYNI_PROXY") == "1":
        # En el servidor, Ayni corre detrás de Caddy (https).  ProxyFix hace que Ayni vea la
        # dirección real (https://ayniapp.org) para los enlaces de los correos y la IP real
        # de cada persona; la cookie de sesión solo viaja por https.
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
        app.config.update(SESSION_COOKIE_SECURE=True)
    db.init(cfg.DATABASE)
    _c0 = db.connect(cfg.DATABASE)
    delivery.learn(_c0)                 # corrección aprendida de los tiempos de delivery
    _c0.close()
    push.setup(cfg)                     # v0.11: llaves VAPID para los avisos push (gratuitos)
    mailer.load_file(os.path.dirname(os.path.abspath(cfg.DATABASE)), os.getcwd())   # v0.12: correo.ini
    state = {"last_round": time.time()}
    media_dir = cfg.MEDIA_DIR or os.path.join(os.path.dirname(os.path.abspath(cfg.DATABASE)), "media")
    app.config["MAX_CONTENT_LENGTH"] = int(cfg.MAX_UPLOAD_MB) * 1024 * 1024

    def con():
        if "con" not in g:
            g.con = db.connect(cfg.DATABASE)
        return g.con

    @app.teardown_appcontext
    def _close(_exc):
        c = g.pop("con", None)
        if c is not None:
            c.close()

    def err(msg, code=400):
        return jsonify({"error": msg}), code

    def login_required(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            uid = session.get("uid")
            row = con().execute("SELECT suspended FROM users WHERE id=?", (uid,)).fetchone() if uid else None
            if not row:
                return err("Inicia sesión.", 401)
            if row["suspended"]:
                session.clear()
                return err("Tu cuenta está suspendida. Escribe al equipo de moderación.", 401)
            if request.method != "GET" and request.headers.get("X-Requested-With") != "ayni":
                return err("Petición no válida.", 403)   # defensa CSRF sencilla
            g.uid = uid
            return fn(*a, **kw)
        return wrapper

    @app.errorhandler(service.Forbidden)
    def _forbidden(e):
        return err(str(e), 403)

    @app.errorhandler(413)
    def _too_big(_e):
        return err(f"El archivo supera {cfg.MAX_UPLOAD_MB} MB.", 413)

    def is_minor(u) -> bool:
        return bool(u["birth_year"]) and datetime.date.today().year - u["birth_year"] < 18

    def is_mod(uid) -> bool:
        r = con().execute("SELECT is_admin, is_mod FROM users WHERE id=?", (uid,)).fetchone()
        return bool(r and (r["is_admin"] or r["is_mod"]))

    def mod_required(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not is_mod(g.uid):
                return err("Solo el equipo de moderación.", 403)
            return fn(*a, **kw)
        return wrapper

    def blocked(*texts):
        """Devuelve una respuesta de error si el texto contiene algo prohibido."""
        v = moderation.check_text(*texts)
        return err(v.message, 422) if v else None

    # ------------------------------------------------------------ interfaz
    @app.get("/")
    def index():
        return send_from_directory(static, "index.html")

    @app.get("/sw.js")
    def sw():
        r = send_from_directory(static, "sw.js")
        r.headers["Service-Worker-Allowed"] = "/"
        return r

    # --------------------------------------------------------- autenticación
    @app.post("/api/register")
    def register():
        d = request.get_json(force=True)
        u = (d.get("username") or "").strip().lower()
        pw = d.get("password") or ""
        if " " in u:
            return err("El usuario no puede tener espacios (tu nombre con espacios va en «¿Cómo te llamas?»).")
        if not (3 <= len(u) <= 30) or not u.replace("_", "").replace(".", "").isalnum():
            return err("El usuario debe tener de 3 a 30 caracteres: letras, números, punto o guion bajo, sin espacios.")
        if len(pw) < 6:
            return err("La contraseña debe tener al menos 6 caracteres.")
        if con().execute("SELECT 1 FROM users WHERE username=?", (u,)).fetchone():
            return err("Ese usuario ya existe.")
        try:
            birth = int(d.get("birth_year") or 0)
        except (TypeError, ValueError):
            birth = 0
        year = datetime.date.today().year
        if not (1900 < birth <= year):
            return err("Escribe tu año de nacimiento.")
        if year - birth < cfg.MIN_AGE:
            return err(f"Ayni es solo para personas mayores de edad (desde los {cfg.MIN_AGE} años).")
        if not d.get("accept_terms"):
            return err("Para formar parte de Ayni tienes que confirmar que tienes 18 años o más y aceptar la "
                       "política de privacidad y los términos de uso.")
        # v0.12: correo opcional, solo para recuperar la clave
        email = (d.get("email") or "").strip().lower()[:120]
        if email:
            bad_mail = email_problem(email)
            if bad_mail:
                return err(bad_mail)
        barrio = (d.get("barrio") or "").strip()
        if len(barrio) < 3:
            return err("Escribe el barrio o sector donde vives: con él se calcula tu capacidad inicial de trueque.")
        cap, origin = plusvalia.initial_capacity(barrio, cfg.K0)
        interests = ", ".join(d["interests"]) if isinstance(d.get("interests"), list) else (d.get("interests") or "")
        skills = d.get("skills") or ""
        bad = blocked(u, d.get("display_name") or "", d.get("city") or "", d.get("bio") or "", interests, skills,
                      d.get("barrio") or "")
        if bad:
            return bad
        first = con().execute("SELECT COUNT(*) c FROM users").fetchone()["c"] == 0
        cur = con().execute(
            "INSERT INTO users(username, display_name, pw_hash, city, bio, capacity, is_admin, created, "
            "interests, skills, barrio, birth_year) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (u, (d.get("display_name") or u).strip()[:40], generate_password_hash(pw),
             (d.get("city") or "").strip()[:60], (d.get("bio") or "").strip()[:1000], cap, int(first), time.time(),
             interests.strip()[:400], skills.strip()[:400], (origin or {}).get("barrio", barrio)[:60], birth))
        con().execute("UPDATE users SET cap_origin=?, terms_accepted=?, email=? WHERE id=?",
                      (json.dumps(origin, ensure_ascii=False) if origin else None, time.time(), email or None, cur.lastrowid))
        if email:
            send_confirm(cur.lastrowid, email)
        con().execute("INSERT INTO capacity_log(user_id, delta, reason, econ_cycle, created) VALUES (?,?,?,?,?)",
                      (cur.lastrowid, 0, f"capacidad inicial {cap:g}, según la plusvalía de {origin['barrio']}" if origin
                       else f"capacidad inicial {cap:g} (promedio: el barrio no está en la tabla de plusvalía)",
                       service.current_cycle(con()), time.time()))
        service.notify(con(), cur.lastrowid,
                       "Bienvenida a Ayni. Date una vuelta por la feria, publica algo que ofreces y algo que necesitas: la red buscará lazos por ti.")
        con().commit()
        session.permanent = True
        session["uid"] = cur.lastrowid
        return jsonify(me_payload(cur.lastrowid))

    @app.post("/api/login")
    def login():
        d = request.get_json(force=True)
        r = con().execute("SELECT * FROM users WHERE username=?", ((d.get("username") or "").strip().lower(),)).fetchone()
        if not r or not check_password_hash(r["pw_hash"], d.get("password") or ""):
            return err("Usuario o contraseña incorrectos.", 401)
        if r["suspended"]:
            return err("Tu cuenta está suspendida. Escribe al equipo de moderación.", 401)
        session.permanent = True
        session["uid"] = r["id"]
        return jsonify(me_payload(r["id"]))

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify({"ok": True})

    def media_url(f):
        return f"/media/{f}" if f else None

    def social(uid, viewer=None):
        c = con()
        out = {"followers": c.execute("SELECT COUNT(*) n FROM follows WHERE followed_id=?", (uid,)).fetchone()["n"],
               "following": c.execute("SELECT COUNT(*) n FROM follows WHERE follower_id=?", (uid,)).fetchone()["n"]}
        if viewer:
            out["i_follow"] = bool(c.execute("SELECT 1 FROM follows WHERE follower_id=? AND followed_id=?",
                                             (viewer, uid)).fetchone())
        return out

    def promises(uid):
        """Ofertas prometidas (entregas acordadas en un lazo) y cumplidas.
        La tasa óptima no es 1 sino (n−1)/n: quien está en la dinámica de
        intercambio siempre tiene una última promesa en curso; tasa 1 quiere
        decir que no debe nada pero que, por ahora, no está participando."""
        c = con()
        n = c.execute("SELECT COUNT(*) n FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.giver_id=? "
                      "AND (e.agreed IS NOT NULL OR e.received IS NOT NULL OR l.status IN ('acordado','completado'))",
                      (uid,)).fetchone()["n"]
        done = c.execute("SELECT COUNT(*) n FROM edges WHERE giver_id=? AND received IS NOT NULL", (uid,)).fetchone()["n"]
        return {"promised": n, "fulfilled": done, "rate": round(done / n, 3) if n else None,
                "optimal": round((n - 1) / n, 3) if n else None}

    def me_payload(uid):
        u = con().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        out, inn = service.pending(con())
        unread = con().execute("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND read=0", (uid,)).fetchone()["c"]
        todo = con().execute(
            "SELECT COUNT(*) c FROM loop_members m JOIN loops l ON l.id=m.loop_id "
            "WHERE m.user_id=? AND l.status='propuesto' AND m.accepted IS NULL", (uid,)).fetchone()["c"]
        given = con().execute("SELECT COUNT(*) c FROM edges WHERE giver_id=? AND received IS NOT NULL", (uid,)).fetchone()["c"]
        got = con().execute("SELECT COUNT(*) c FROM edges WHERE receiver_id=? AND received IS NOT NULL", (uid,)).fetchone()["c"]
        return {
            "id": u["id"], "username": u["username"], "display_name": u["display_name"], "city": u["city"],
            "bio": u["bio"], "capacity": round(u["capacity"], 2), "bonus": round(u["bonus"], 3),
            "pending_give": out.get(uid, 0), "pending_receive": inn.get(uid, 0),
            "rating": round(u["rating_sum"] / u["rating_n"], 1) if u["rating_n"] else None,
            "given": given, "received": got, "unread": unread, "todo": todo,
            "badge": service.badge_count(con(), uid),
            # v0.11: para el sonido y la vibración de los dos avisos especiales
            "posible_last": con().execute("SELECT COALESCE(MAX(l.id),0) n FROM loop_members m JOIN loops l ON l.id=m.loop_id "
                                          "WHERE m.user_id=? AND l.status='propuesto' AND m.accepted IS NULL",
                                          (uid,)).fetchone()["n"],
            "agreed_last": con().execute("SELECT COALESCE(MAX(l.id),0) n FROM loop_members m JOIN loops l ON l.id=m.loop_id "
                                         "WHERE m.user_id=? AND l.status IN ('acordado','completado')", (uid,)).fetchone()["n"],
            "k0": cfg.K0, "is_admin": bool(u["is_admin"]), "demo": cfg.DEMO,
            "is_mod": bool(u["is_admin"] or u["is_mod"]),
            "interests": u["interests"], "skills": u["skills"], "barrio": u["barrio"],
            "is_minor": is_minor(u),
            "mod_pending": (con().execute("SELECT (SELECT COUNT(*) FROM photos WHERE status='pendiente') + "
                                          "(SELECT COUNT(*) FROM reports WHERE status='abierto') + "
                                          "(SELECT COUNT(*) FROM proofs WHERE status='pendiente') c").fetchone()["c"]
                            if (u["is_admin"] or u["is_mod"]) else 0),
            # cumplimiento
            "strikes": u["strikes"], "exceptions_max": cfg.MAX_EXCEPTIONS, "sanction_level": u["sanction_level"],
            "banned": service.banned(u), "ban_message": service.ban_message(u) if service.banned(u) else None,
            "overdue": len(service.overdue(con(), uid, cfg)),
            "to_fulfill": con().execute("SELECT COUNT(*) c FROM edges e JOIN loops l ON l.id=e.loop_id WHERE e.giver_id=? "
                                        "AND l.status='acordado' AND e.received IS NULL", (uid,)).fetchone()["c"],
            "reviews": u["rating_n"], "vinculos": vinculos(uid),
            "unpaired": con().execute("SELECT COUNT(*) c FROM listings WHERE user_id=? AND active=1 AND pair_id IS NULL",
                                      (uid,)).fetchone()["c"],
            "avatar": media_url(u["avatar"]), "cover": media_url(u["cover"]),
            "email_ok": bool(u["email_ok"]), "mail_from": mailer.sender(),
            "client_photo": media_url(u["client_photo"]),
            "alert_last": alert_last(uid),
            "email": u["email"] or "", "notify_accept": bool(u["notify_accept"]), "notify_email": bool(u["notify_email"]),
            "notify_asked": bool(u["notify_asked"]), "mail_server": mailer.configured(),
            "cap_origin": json.loads(u["cap_origin"]) if u["cap_origin"] else None,
            # v0.12
            "can_propose": service.can_propose(con(), uid),
            "terms_accepted": bool(u["terms_accepted"] and u["terms_accepted"] >= cfg.TERMS_DATE), "cover_pos": u["cover_pos"] if u["cover_pos"] is not None else 50,
            "msg_unread": msg_unread(uid), "mod_unread": mod_unread(uid),
            "mod_last": con().execute("SELECT COALESCE(MAX(id),0) n FROM mod_msgs WHERE user_id=? AND mod_id IS NOT NULL "
                                      "OR (user_id=? AND auto=1)", (uid, uid)).fetchone()["n"],
            "delivery_counts": delivery_counts(uid),
            # v0.11
            "plate": u["plate"] or "", "courier_photo": media_url(u["courier_photo"]),
            "has_permanent": permanentes.has_permanent(con(), uid),
            "reserved": len(permanentes.reservations(con(), uid)),
            "delivery_badge": delivery_counts(uid)["total"],
            "push_key": push.public_key(cfg),
            **social(uid), **promises(uid),
        }

    def vinculos(uid) -> int:
        """v0.11: personas distintas a quienes esta persona les cumplió (dio y le registraron
        el código), en intercambios o como delivery."""
        return con().execute(
            "SELECT COUNT(*) n FROM (SELECT receiver_id p FROM edges WHERE giver_id=? AND received IS NOT NULL "
            "UNION SELECT requester_id FROM deliveries WHERE courier_id=? AND status='cumplido')", (uid, uid)).fetchone()["n"]

    def times_fulfilled(uid) -> int:
        """Veces que se registró el código de lo que dio (intercambios y deliveries)."""
        return (con().execute("SELECT COUNT(*) n FROM edges WHERE giver_id=? AND received IS NOT NULL", (uid,)).fetchone()["n"]
                + con().execute("SELECT COUNT(*) n FROM deliveries WHERE courier_id=? AND status='cumplido'",
                                (uid,)).fetchone()["n"])

    def msg_unread(uid) -> int:
        """v0.12: total de mensajes sin leer (intercambios, mingas, directos, deliveries y Moderación)."""
        return service.msg_unread(con(), uid)

    def alert_last(uid) -> dict:
        """v0.12: el último aviso que suena y vibra (delivery)."""
        r = con().execute("SELECT id, body FROM notifications WHERE user_id=? AND sound IS NOT NULL ORDER BY id DESC LIMIT 1",
                          (uid,)).fetchone()
        return {"id": r["id"], "body": r["body"]} if r else {"id": 0, "body": ""}

    def mod_unread(uid) -> int:
        return service.mod_unread(con(), uid)

    def involved_rows(uid):
        """Deliveries que pidió otra persona y en los que esta persona participa."""
        return [d for d in con().execute(
            "SELECT * FROM deliveries WHERE requester_id<>? AND courier_id IS NOT ? AND "
            "(sender_id=? OR receiver_id=? OR (edge_id IS NOT NULL AND (origin_id=? OR dest_id=?)))",
            (uid, uid, uid, uid, uid, uid)).fetchall()]

    def delivery_counts(uid) -> dict:
        """v0.12: «Pedir»: mis pedidos aún sin terminar.  «Recoger»: pedidos que puedo tomar
        ya y los que llevo.  La suma es el número sobre la moto."""
        c = con()
        pedir = c.execute("SELECT COUNT(*) n FROM deliveries WHERE requester_id=? AND status IN "
                          "('buscando','asignado','recogido','entregado')", (uid,)).fetchone()["n"]
        recoger = c.execute("SELECT COUNT(*) n FROM deliveries WHERE courier_id=? AND status IN ('asignado','recogido','entregado')",
                            (uid,)).fetchone()["n"]
        if delivery.is_courier(c, uid):
            cs = delivery.couriers(c)
            now = time.time()
            for d in c.execute("SELECT * FROM deliveries WHERE status='buscando' AND requester_id<>?", (uid,)).fetchall():
                ra = delivery.ready_at(c, d, uid, delivery.queue(c, d, cs))
                if ra is not None and now >= ra:
                    recoger += 1
        inv = sum(1 for d in involved_rows(uid) if d["status"] in ("buscando", "asignado", "recogido", "entregado"))
        return {"pedir": pedir, "recoger": recoger, "involucrado": inv, "total": pedir + recoger + inv}

    def delivery_badge(uid) -> int:
        """Número sobre la moto: pedidos que puedo tomar ya, más mis pedidos que alguien
        tomó y siguen en curso.  Lo que otra persona ya tomó deja de contar."""
        c = con()
        n = c.execute("SELECT COUNT(*) n FROM deliveries WHERE requester_id=? AND courier_id IS NOT NULL "
                      "AND courier_id<>? AND status IN ('asignado','recogido','entregado')", (uid, uid)).fetchone()["n"]
        n += c.execute("SELECT COUNT(*) n FROM deliveries WHERE courier_id=? AND status IN ('asignado','recogido','entregado')",
                       (uid,)).fetchone()["n"]
        if delivery.is_courier(c, uid):
            cs = delivery.couriers(c)
            now = time.time()
            for d in c.execute("SELECT * FROM deliveries WHERE status='buscando'").fetchall():
                ra = delivery.ready_at(c, d, uid, delivery.queue(c, d, cs))
                if ra is not None and now >= ra:
                    n += 1
        return n

    def not_banned():
        u = con().execute("SELECT * FROM users WHERE id=?", (g.uid,)).fetchone()
        return err(service.ban_message(u), 403) if service.banned(u) else None

    @app.get("/api/me")
    @login_required
    def me():
        return jsonify(me_payload(g.uid))

    @app.patch("/api/me")
    @login_required
    def me_update():
        d = request.get_json(force=True)
        if isinstance(d.get("interests"), list):
            d["interests"] = ", ".join(d["interests"])
        bad = blocked(*(str(d.get(k, "")) for k in ("display_name", "city", "bio", "interests", "skills", "barrio")))
        if bad:
            return bad
        if "barrio" in d and (con().execute("SELECT barrio FROM users WHERE id=?", (g.uid,)).fetchone()[0] or "").strip():
            d.pop("barrio")     # el barrio no se cambia desde «Editar» una vez que la persona lo tiene
        if "cover_pos" in d:    # v0.12: centrar la portada (arrastrándola, como en Facebook)
            try:
                con().execute("UPDATE users SET cover_pos=? WHERE id=?", (max(0.0, min(100.0, float(d["cover_pos"]))), g.uid))
            except (TypeError, ValueError):
                return err("Posición inválida.")
        if "plate" in d:        # v0.11: placa del vehículo de quien reparte (se escribe una vez y se puede cambiar)
            d["plate"] = re.sub(r"[^A-Za-z0-9-]", "", str(d["plate"])).upper()
        for k, n in (("display_name", 40), ("city", 60), ("bio", 1000), ("interests", 400), ("skills", 400), ("barrio", 60),
                     ("plate", 10)):
            if k in d:
                con().execute(f"UPDATE users SET {k}=? WHERE id=?", (str(d[k]).strip()[:n], g.uid))
        con().commit()
        return jsonify(me_payload(g.uid))

    @app.get("/api/meta")
    def meta():
        return jsonify({"categories": [{"key": k, "label": l, "icon": i} for k, l, i in CATEGORIES],
                        "round_seconds": cfg.ROUND_SECONDS, "k0": cfg.K0,
                        "next_round_in": max(0, int(state["last_round"] + cfg.ROUND_SECONDS - time.time()))})

    # ------------------------------------------------------- publicaciones
    def photo_payload(p):
        return {"id": p["id"], "url": f"/media/{p['file']}", "thumb": f"/media/{p['thumb']}", "status": p["status"]}

    def photos_of(listing_id, viewer):
        """Fotos visibles para quien mira: las aprobadas, y todas si es la dueña o moderación."""
        rows = con().execute("SELECT * FROM photos WHERE listing_id=? AND status<>'rechazada' ORDER BY id", (listing_id,)).fetchall()
        if not rows:
            return []
        owner = rows[0]["user_id"] == viewer
        return [photo_payload(p) for p in rows if p["status"] == "aprobada" or owner]

    def listing_row(r):
        out = {k: r[k] for k in ("id", "kind", "category", "title", "keywords", "description", "mode",
                                 "units", "units_left", "active", "created")}
        out["photos"] = photos_of(r["id"], g.get("uid"))
        out["pair_id"] = r["pair_id"]
        out["show_photo"] = bool(r["show_photo"])
        out["permanent"] = permanentes.info(r)
        out["hueca"] = hueca_of(r)
        if r["pair_id"]:
            pr = con().execute("SELECT title, kind FROM listings WHERE id=?", (r["pair_id"],)).fetchone()
            out["pair_title"] = pr["title"] if pr else None
        return out

    @app.get("/api/listings")
    @login_required
    def my_listings():
        rows = con().execute("SELECT * FROM listings WHERE user_id=? AND active IN (0,1) ORDER BY created DESC", (g.uid,))
        return jsonify([listing_row(r) for r in rows])

    def kick_round():
        """Busca lazos enseguida (en segundo plano), sin esperar a la ronda periódica:
        así una oferta nueva dispara de inmediato los duelos Lotka-Volterra."""
        if app.config.get("TESTING") or not cfg.SCHEDULER:
            return

        def go():
            c = db.connect(cfg.DATABASE)
            try:
                service.run_round(c, cfg)
                state["last_round"] = time.time()
            except Exception as e:      # nunca romper la publicación
                app.logger.exception("ronda inmediata fallida: %s", e)
            finally:
                c.close()
        threading.Thread(target=go, daemon=True).start()

    def clean_listing(d, kind):
        """Valida una oferta o un deseo.  Devuelve (campos, error)."""
        if d.get("category") and d.get("category") not in CAT_KEYS:
            return None, err("Categoría inválida.")
        d = {**d, "category": d.get("category") or "otros"}      # v0.11: el tipo es opcional
        title = (d.get("title") or "").strip()
        if len(title) < 3:
            return None, err("Escribe " + ("qué ofreces" if kind == "offer" else "qué buscas") + " (al menos 3 letras).")
        mode = d.get("mode") or "presencial"
        if mode not in MODES:
            return None, err("Modalidad inválida.")
        units = max(1, min(50, int(d.get("units") or 1)))
        bad = blocked(title, d.get("keywords") or "", d.get("description") or "")
        if bad:
            return None, bad
        hueca = None
        if kind == "offer" and d["category"] == "huecas":
            hueca, bad = clean_hueca(d.get("hueca"))
            if bad:
                return None, bad
        kw = (d.get("keywords") or "").strip()
        if hueca:                       # el nombre de la hueca también sirve para encontrarla
            hn = json.loads(hueca)["name"]
            kw = kw if hn.lower() in kw.lower() else f"{hn}, {kw}".strip(", ")
        return {"kind": kind, "category": d["category"], "title": title[:80], "keywords": kw[:120],
                "description": (d.get("description") or "")[:500], "mode": mode, "units": units,
                "show_photo": 1 if (kind == "offer" and d.get("show_photo")) else 0, "hueca": hueca}, None

    def clean_hueca(h):
        """v0.12: una Hueca trae el nombre del negocio y su dirección marcada en el mapa."""
        h = h if isinstance(h, dict) else {}
        name = (h.get("name") or "").strip()
        if len(name) < 2:
            return None, err("Escribe el nombre de la hueca.")
        bad = blocked(name, "", "")
        if bad:
            return None, bad
        try:
            place = delivery._point(h.get("place"), "la hueca")
        except service.Forbidden as ex:
            return None, err(str(ex))
        return json.dumps({"name": name[:60], **place}, ensure_ascii=False), None

    def hueca_of(r):
        try:
            return json.loads(r["hueca"]) if r["hueca"] else None
        except (ValueError, TypeError, IndexError, KeyError):
            return None

    def insert_listing(f):
        lid = con().execute(
            "INSERT INTO listings(user_id, kind, category, title, keywords, description, mode, units, units_left, created,"
            " show_photo, hueca) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (g.uid, f["kind"], f["category"], f["title"], f["keywords"], f["description"], f["mode"], f["units"],
             f["units"], time.time(), f["show_photo"], f.get("hueca"))).lastrowid
        service.ensure_embedding(con(), con().execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone())
        return lid

    def link_pair(a, b):
        con().execute("UPDATE listings SET pair_id=? WHERE id=?", (b, a))
        con().execute("UPDATE listings SET pair_id=? WHERE id=?", (a, b))

    @app.post("/api/listings")
    @login_required
    def add_listing():
        """Publica una oferta o un deseo.  Ayni funciona con el PAR NECESARIO:
        cada deseo va unido a una oferta.  Se puede mandar el par en la misma
        llamada (campo «pair»); si no, la publicación se une con la primera
        publicación contraria sin par de la misma persona.  Mientras no tenga
        par, no entra a la feria, a «Se busca» ni a las rondas."""
        d = request.get_json(force=True)
        kind = d.get("kind")
        if kind not in ("offer", "want"):
            return err("Tipo inválido.")
        bad = not_banned()
        if bad:
            return bad
        cp = service.can_propose(con(), g.uid)        # v0.12: requisito mínimo
        if not cp["ok"]:
            return jsonify({"error": cp["reason"], "blocked": True}), 403
        f, bad = clean_listing(d, kind)
        if bad:
            return bad
        other, partner = None, None
        if d.get("pair_with"):
            # unirla a una publicación propia, contraria y todavía sin par
            pw = con().execute("SELECT id FROM listings WHERE id=? AND user_id=? AND kind<>? AND active=1 AND pair_id IS NULL",
                               (int(d["pair_with"]), g.uid, kind)).fetchone()
            if not pw:
                return err("Esa publicación ya tiene par.")
            partner = pw["id"]
        elif isinstance(d.get("pair"), dict):
            other, bad = clean_listing(d["pair"], "want" if kind == "offer" else "offer")
            if bad:
                return bad
        # v0.9: un deseo de Entregas/Delivery trae el pedido (mapa y direcciones)
        dv = d.get("delivery") if isinstance(d.get("delivery"), dict) else None
        want_f = f if kind == "want" else other
        if want_f and want_f.get("category") == "entregas" and not dv:
            return err("Para pedir un delivery marca en el mapa dónde se recoge y dónde se entrega.")
        if dv:
            if not want_f or want_f.get("category") != "entregas":
                return err("El pedido de delivery va en «Lo que deseas», con la categoría Entregas/Delivery.")
            try:
                delivery._point(dv.get("pickup"), "recogida"); delivery._point(dv.get("drop"), "entrega")
                delivery._member(con(), dv.get("sender"), g.uid); delivery._member(con(), dv.get("receiver"), g.uid)
            except service.Forbidden as ex:
                return err(str(ex))
        lid = insert_listing(f)
        other_id = None
        if partner:
            link_pair(lid, partner)
        elif other:
            other_id = insert_listing(other)
            link_pair(lid, other_id)
        else:
            db.auto_pair(con(), g.uid)
        # v0.11: oferta permanente (se renueva durante un mes; días y horas)
        if d.get("permanent"):
            offer_id = lid if kind == "offer" else (other_id or partner)
            if offer_id:
                permanentes.make_permanent(con(), offer_id, permanentes.clean_schedule(d.get("schedule")))
        if dv:
            want_id = lid if kind == "want" else other_id
            prefer = dv.get("prefer_id")
            delivery.create(con(), g.uid, want_id, dv.get("pickup"), dv.get("drop"), dv.get("item", ""), dv.get("note", ""),
                            int(dv["edge_id"]) if dv.get("edge_id") else None, int(prefer) if prefer else None,
                            dv.get("sender"), dv.get("receiver"))
        # v0.11: quien empieza a repartir se entera de los pedidos que ya esperan (campanita)
        if (f if kind == "offer" else (other or {})).get("category") == "entregas":
            n_open = con().execute("SELECT COUNT(*) n FROM deliveries WHERE status='buscando' AND requester_id<>?",
                                   (g.uid,)).fetchone()["n"]
            if n_open:
                service.notify(con(), g.uid, f"🛵 Hay {n_open} pedido{'s' if n_open > 1 else ''} de delivery esperando. "
                                             "Míralos en Delivery → Repartir.")
        # v0.8: quienes me siguen se enteran de mi nueva oferta
        o = con().execute("SELECT id, title FROM listings WHERE user_id=? AND kind='offer' AND (id=? OR pair_id=?) "
                          "AND pair_id IS NOT NULL ORDER BY id DESC LIMIT 1", (g.uid, lid, lid)).fetchone()
        if o:
            me = service.name(con(), g.uid)
            for f in con().execute("SELECT follower_id FROM follows WHERE followed_id=? AND notify=1", (g.uid,)).fetchall():
                service.notify(con(), f["follower_id"], f"🧺 {me} ofrece algo nuevo: «{o['title']}».")
        con().commit()
        kick_round()
        out = listing_row(con().execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone())
        return jsonify(out)

    @app.patch("/api/listings/<int:lid>")
    @login_required
    def edit_listing(lid):
        r = con().execute("SELECT * FROM listings WHERE id=? AND user_id=?", (lid, g.uid)).fetchone()
        if not r:
            return err("No existe.", 404)
        if r["active"] == 2:
            return err("Esta publicación ya se cumplió; está en tu Historial.", 409)
        d = request.get_json(force=True)
        if "active" in d and r["permanent"] == 0:          # (v0.12: la interfaz ya no pausa)
            con().execute("UPDATE listings SET active=? WHERE id=?", (1 if d["active"] else 0, lid))
        # v0.12: editar reemplaza la oferta: también el tipo (categoría) y la modalidad
        if d.get("category") is not None and r["kind"] == "offer":
            ccat = d.get("category") or "otros"
            if ccat not in CAT_KEYS or (ccat == "entregas") != (r["category"] == "entregas"):
                return err("Categoría inválida.")
            if ccat == "huecas" and not r["hueca"] and not d.get("hueca"):
                return err("Una Hueca necesita el nombre del negocio y su dirección.")
            con().execute("UPDATE listings SET category=? WHERE id=?", (ccat, lid))
        if d.get("hueca") and r["kind"] == "offer":
            hv, bad = clean_hueca(d["hueca"])
            if bad:
                return bad
            con().execute("UPDATE listings SET hueca=? WHERE id=?", (hv, lid))
        if d.get("mode") in ("presencial", "virtual", "envio"):
            con().execute("UPDATE listings SET mode=? WHERE id=?", (d["mode"], lid))
        if "show_photo" in d:
            con().execute("UPDATE listings SET show_photo=? WHERE id=?", (1 if d["show_photo"] else 0, lid))
        # v0.11: se puede editar lo que se muestra en la Feria (texto y detalles)
        txt = {k: str(d[k]).strip() for k in ("title", "keywords", "description") if k in d}
        if txt:
            if "title" in txt and len(txt["title"]) < 3:
                return err("El título necesita al menos 3 letras.")
            bad = blocked(txt.get("title", r["title"]), txt.get("keywords", r["keywords"]), txt.get("description", r["description"]))
            if bad:
                return bad
            for k, n in (("title", 80), ("keywords", 120), ("description", 500)):
                if k in txt:
                    con().execute(f"UPDATE listings SET {k}=? WHERE id=?", (txt[k][:n], lid))
            if "title" in txt or "keywords" in txt:
                con().execute("UPDATE listings SET embedding=NULL, vec_model=NULL WHERE id=?", (lid,))
                service.ensure_embedding(con(), con().execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone())
        if "schedule" in d and r["permanent"]:
            con().execute("UPDATE listings SET schedule=? WHERE id=?", (permanentes.clean_schedule(d["schedule"]), lid))
        if "units" in d:
            extra = max(1, min(50, int(d["units"]))) - r["units"]
            con().execute("UPDATE listings SET units=units+?, units_left=MAX(0, units_left+?) WHERE id=?", (extra, extra, lid))
        con().commit()
        return jsonify(listing_row(con().execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone()))

    def pair_of(r):
        """(oferta, deseo) de un par.  El deseo de una oferta permanente renovada es el que
        se eligió para ESA oferta (o ninguno: «Deseo aún no especificado»)."""
        c = con()
        if r["kind"] == "want":
            o = c.execute("SELECT * FROM listings WHERE id=?", (r["pair_id"],)).fetchone() if r["pair_id"] else None
            return o, r
        w = c.execute("SELECT * FROM listings WHERE kind='want' AND pair_id=? AND active<>-1 ORDER BY id DESC LIMIT 1",
                      (r["id"],)).fetchone()
        if not w and r["pair_id"] and not r["permanent"]:
            w = c.execute("SELECT * FROM listings WHERE id=? AND kind='want'", (r["pair_id"],)).fetchone()
        return r, w

    def in_agreed(*ids):
        ids = [i for i in ids if i]
        if not ids:
            return False
        q = ",".join("?" * len(ids))
        return bool(con().execute(
            f"SELECT 1 FROM edges e JOIN loops l ON l.id=e.loop_id WHERE (e.offer_id IN ({q}) OR e.want_id IN ({q})) "
            "AND e.received IS NULL AND l.status='acordado'", ids + ids).fetchone())

    @app.delete("/api/listings/<int:lid>")
    @login_required
    def del_listing(lid):
        """v0.12: no se elimina solo la oferta o solo el deseo: se elimina el PAR, y solo
        mientras el deseo no se haya satisfecho.  Si ya recibiste, solo puedes editar la oferta.
        (Borrado lógico: el historial de lazos sigue apuntando a las publicaciones.)"""
        r = con().execute("SELECT * FROM listings WHERE id=? AND user_id=?", (lid, g.uid)).fetchone()
        if not r or r["active"] == -1:
            return err("No existe.", 404)
        c = con()
        # un deseo elegido desde «Deseos guardados»: vuelve a quedar guardado (la oferta ya se cumplió)
        if r["kind"] == "want" and r["active"] == 1 and permanentes.release_want(c, lid):
            c.execute("UPDATE listings SET active=-1 WHERE id=?", (lid,))
            c.commit()
            return jsonify({"ok": True, "reserved": True})
        o, w = pair_of(r)
        if w is not None and w["active"] == 2:
            return err("Tu deseo ya se satisfizo: no puedes eliminar este par. Si no puedes cumplir la oferta, edítala "
                       "por algo que sí puedas dar.", 409)
        if in_agreed(o["id"] if o else None, w["id"] if w else None):
            return err("Este par está en un lazo acordado: coordina la entrega en Lazos o escribe a Moderación.", 409)
        if w is not None and w["category"] == "entregas" and c.execute(
                "SELECT 1 FROM deliveries WHERE want_id=? AND status NOT IN ('buscando','cumplido','cancelado')",
                (w["id"],)).fetchone():
            return err("Ese delivery ya lo tomó alguien: cancélalo desde Delivery.", 409)
        # v0.13: si el par estaba en un lazo solo PROPUESTO (aún no aceptado por ambas), ese lazo se
        # disuelve y la otra persona vuelve a la búsqueda
        ids = [x["id"] for x in (o, w) if x is not None]
        for lp in c.execute(f"SELECT DISTINCT l.id FROM loops l JOIN edges e ON e.loop_id=l.id WHERE l.status='propuesto' "
                            f"AND (e.offer_id IN ({','.join('?' * len(ids))}) OR e.want_id IN ({','.join('?' * len(ids))}))",
                            ids + ids).fetchall():
            c.execute("UPDATE loops SET status='disuelto', closed=? WHERE id=?", (time.time(), lp["id"]))
            item = service.loop_item(c, lp["id"])
            service._restore_units(c, lp["id"])
            for m in c.execute("SELECT user_id FROM loop_members WHERE loop_id=? AND user_id<>?", (lp["id"], g.uid)).fetchall():
                service.notify(c, m["user_id"], f"Tu posible lazo por «{item}» se disolvió porque la otra persona retiró su "
                                                "publicación. Tus ofertas y deseos vuelven a la búsqueda.", lp["id"])
        for x in (o, w):
            if x is not None and x["active"] in (0, 1):
                c.execute("UPDATE listings SET active=-1 WHERE id=?", (x["id"],))
        if w is not None and w["category"] == "entregas":
            c.execute("UPDATE deliveries SET status='cancelado' WHERE want_id=? AND status='buscando'", (w["id"],))
        if o is not None:               # sus deseos guardados se van con la oferta eliminada
            c.execute("DELETE FROM reserved_wants WHERE offer_id=? AND want_id IS NULL AND source='renovacion'", (o["id"],))
        c.commit()
        return jsonify({"ok": True})

    @app.get("/api/pairs")
    @login_required
    def my_pairs():
        """v0.12: «Tus publicaciones»: los pares en los que la oferta o el deseo (o ambos)
        todavía no se cumplen o no se satisfacen."""
        c, out = con(), []
        res = {}
        for rw in c.execute("SELECT * FROM reserved_wants WHERE user_id=? AND want_id IS NULL", (g.uid,)):
            res.setdefault(rw["offer_id"], []).append(rw["id"])
        rows = c.execute("SELECT * FROM listings WHERE user_id=? AND kind='offer' AND active IN (0,1,2) ORDER BY created DESC",
                         (g.uid,)).fetchall()
        for o in rows:
            o_, w = pair_of(o)
            pend = res.get(o["id"], [])
            if o["permanent"] and pend and (w is None or w["active"] == 2 or w["pair_id"] != o["id"]):
                # una fila por cada deseo guardado de esta oferta
                for rid in pend:
                    out.append({"offer": pair_side(o), "want": None, "reservation": rid,
                                "can_delete": not in_agreed(o["id"]), "can_edit": o["active"] in (0, 1)})
                continue
            if o["active"] == 2 and (w is None or w["active"] == 2):
                continue                 # par cumplido y satisfecho: queda en el Historial
            if o["permanent"] and o["active"] == 0 and not pend:
                if w is None or w["active"] in (2, -1):
                    out.append({"offer": pair_side(o), "want": None, "expired": True,
                                "can_delete": True, "can_edit": False})
                    continue
            if w is None and not o["pair_id"]:
                out.append({"offer": pair_side(o), "want": None, "lone": True, "can_delete": True,
                            "can_edit": o["active"] in (0, 1)})
                continue
            wdone = w is not None and w["active"] == 2
            out.append({"offer": pair_side(o), "want": pair_side(w) if w is not None else None,
                        "can_delete": not wdone and not in_agreed(o["id"], w["id"] if w else None),
                        "can_edit": o["active"] in (0, 1)})
        for w in c.execute("SELECT * FROM listings WHERE user_id=? AND kind='want' AND active=1 AND pair_id IS NULL",
                           (g.uid,)):
            out.append({"offer": None, "want": pair_side(w), "lone": True, "can_delete": True, "can_edit": False})
        return jsonify({"pairs": out, "can_propose": service.can_propose(c, g.uid)})

    def pair_side(r):
        d = listing_row(r)
        d["done"] = r["active"] == 2
        if r["kind"] == "want" and r["category"] == "entregas":
            dv = con().execute("SELECT status FROM deliveries WHERE want_id=? ORDER BY id DESC LIMIT 1", (r["id"],)).fetchone()
            d["done"] = d["done"] or bool(dv and dv["status"] == "cumplido")
        return d

    @app.post("/api/listings/<int:lid>/renew")
    @login_required
    def renew_permanent(lid):
        """v0.12: al terminar el mes, la persona puede renovar su oferta permanente: se
        vuelve a registrar igual, por otro mes (y compite como recién publicada)."""
        r = con().execute("SELECT * FROM listings WHERE id=? AND user_id=? AND kind='offer' AND permanent=1", (lid, g.uid)).fetchone()
        if not r:
            return err("No existe.", 404)
        if r["active"] == 1 and r["perm_until"] and r["perm_until"] > time.time():
            return err("Esta oferta permanente sigue vigente.", 409)
        if r["active"] not in (0, 1):
            return err("Esta oferta ya no se puede renovar.", 409)
        cp = service.can_propose(con(), g.uid)
        if not cp["ok"]:
            return jsonify({"error": cp["reason"], "blocked": True}), 403
        now = time.time()
        con().execute("UPDATE listings SET active=1, created=?, perm_until=?, units_left=units WHERE id=?",
                      (now, now + permanentes.MES, lid))
        con().commit()
        kick_round()
        return jsonify(listing_row(con().execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone()))

    # ------------------------------------------------------------- lazos
    def loop_payload(lid, uid):
        c = con()
        l = c.execute("SELECT * FROM loops WHERE id=?", (lid,)).fetchone()
        members = []
        for m in c.execute("SELECT m.user_id, m.accepted, u.display_name, u.city, u.rating_sum, u.rating_n "
                           "FROM loop_members m JOIN users u ON u.id=m.user_id WHERE m.loop_id=?", (lid,)):
            members.append({"id": m["user_id"], "name": m["display_name"], "city": m["city"], "accepted": m["accepted"],
                            "rating": round(m["rating_sum"] / m["rating_n"], 1) if m["rating_n"] else None})
        order = []
        edges = []
        for e in c.execute("SELECT e.*, o.title ot, o.category oc, o.mode om, o.description od, o.hueca oh, w.title wt "
                           "FROM edges e JOIN listings o ON o.id=e.offer_id JOIN listings w ON w.id=e.want_id "
                           "WHERE e.loop_id=? ORDER BY e.id", (lid,)):
            mine = "give" if e["giver_id"] == uid else "receive" if e["receiver_id"] == uid else None
            rv = c.execute("SELECT rating, comment FROM reviews WHERE edge_id=? AND author_id=?", (e["id"], uid)).fetchone()
            reviewed = bool(rv)
            unread = 0
            if mine:        # v0.11: solo los mensajes que todavía no leí
                lr = c.execute("SELECT last_id FROM thread_reads WHERE user_id=? AND thread=?", (uid, f"e:{e['id']}")).fetchone()
                unread = c.execute("SELECT COUNT(*) n FROM messages WHERE edge_id=? AND user_id<>? AND hidden=0 AND id>?",
                                   (e["id"], uid, lr["last_id"] if lr else 0)).fetchone()["n"]
            edges.append({"id": e["id"], "giver": e["giver_id"], "receiver": e["receiver_id"],
                          "offer": {"id": e["offer_id"], "title": e["ot"], "category": e["oc"], "mode": e["om"],
                                    "description": e["od"], "photos": photos_of(e["offer_id"], uid),
                                    "hueca": json.loads(e["oh"]) if e["oh"] else None},
                          "want": {"title": e["wt"]}, "fulfilled": e["received"], "lv_rank": e["lv_rank"],
                          # el código solo lo ve quien recibe, y solo cuando el lazo está acordado
                          "code": e["code"] if (mine == "receive" and l["status"] == "acordado" and not e["received"]) else None,
                          "tries_left": max(0, cfg.MAX_CODE_TRIES - e["code_tries"]) if mine == "give" else None,
                          "reviewed": reviewed, "my_review": dict(rv) if rv else None,
                          "can_review": mine == "receive" and l["status"] in ("acordado", "completado"),
                          "messages": unread, "mine": mine,
                          # v0.13: plazo para entrar al chat y avisos «entra al chat» que me quedan
                          "chat_deadline": e["chat_deadline"] if l["status"] == "acordado" and not e["received"] else None,
                          "chat_opened": service.chat_opened(c, e["id"], uid) if mine else None,
                          "other_opened": (service.chat_opened(c, e["id"], e["receiver_id"] if mine == "give" else e["giver_id"])
                                           if mine else None),
                          "nudges_left": (2 - ((c.execute("SELECT n FROM chat_nudges WHERE edge_id=? AND user_id=?",
                                                          (e["id"], uid)).fetchone() or {"n": 0})["n"])) if mine else None})
            if e["giver_id"] not in order:
                order.append(e["giver_id"])
        # ¿hubo disputa por lo que yo recibo?  Explicación transparente.
        why = []
        for e in edges:
            if e["receiver"] != uid:
                continue
            ds = c.execute("SELECT * FROM duels WHERE round_id=? AND offer_id=(SELECT offer_id FROM edges WHERE id=?) "
                           "AND (a=? OR b=?)", (l["round_id"], e["id"], uid, uid)).fetchall()
            for d in ds:
                mine_a = d["a"] == uid
                why.append({"mine_x": d["xa"] if mine_a else d["xb"], "other_x": d["xb"] if mine_a else d["xa"],
                            "mine_dx": d["dxa"] if mine_a else d["dxb"], "other_dx": d["dxb"] if mine_a else d["dxa"],
                            "won": d["winner"] == uid, "item": e["offer"]["title"]})
        me_m = next((m for m in members if m["id"] == uid), None)
        has_minor = c.execute("SELECT COUNT(*) n FROM loop_members m JOIN users u ON u.id=m.user_id WHERE m.loop_id=? "
                              "AND u.birth_year IS NOT NULL AND u.birth_year > ?",
                              (lid, datetime.date.today().year - 18)).fetchone()["n"] > 0
        return {"id": l["id"], "kind": l["kind"], "status": l["status"], "created": l["created"], "has_minor": has_minor,
                "expires": l["expires"], "members": members, "edges": edges, "order": order,
                "my_accept": me_m["accepted"] if me_m else None, "why": why}

    @app.get("/api/loops")
    @login_required
    def my_loops():
        ids = [r["loop_id"] for r in con().execute(
            "SELECT m.loop_id FROM loop_members m JOIN loops l ON l.id=m.loop_id WHERE m.user_id=? "
            # los lazos rechazados, expirados o retirados por un duelo ya no se muestran
            "AND l.status IN ('propuesto','acordado','completado') "
            "ORDER BY CASE l.status WHEN 'propuesto' THEN 0 WHEN 'acordado' THEN 1 ELSE 2 END, l.created DESC LIMIT 60",
            (g.uid,))]
        out = [loop_payload(i, g.uid) for i in ids]
        if request.args.get("v") == "2":
            # v0.13: ya no hay «regla de los dos deseos» ni deseos en espera de cupo
            return jsonify({"loops": out, "waiting": [], "slots": None})
        return jsonify(out)

    @app.get("/api/loops/<int:lid>")
    @login_required
    def one_loop(lid):
        if not con().execute("SELECT 1 FROM loop_members WHERE loop_id=? AND user_id=?", (lid, g.uid)).fetchone():
            return err("No participas en este lazo.", 403)
        return jsonify(loop_payload(lid, g.uid))

    @app.post("/api/loops/<int:lid>/respond")
    @login_required
    def respond(lid):
        try:
            info = service.respond(con(), lid, g.uid, bool(request.get_json(force=True).get("accept")), cfg)
        except service.NeedsProof as e:
            return jsonify({"error": "Tienes entregas sin registrar y ya usaste tus dos excepciones. "
                                     "Cuéntanos qué pasó y muestra pruebas de que cumpliste.",
                            "needs_proof": True, "pending": e.args[0]}), 409
        out = loop_payload(lid, g.uid)
        out.update(info)
        return jsonify(out)

    def proof_files_from_request():
        files = request.files.getlist("photos")[:3]
        saved = []
        for f in files:
            try:
                saved.append(media.save_photo(f.stream, media_dir))
            except media.BadImage as e:
                for full, thumb in saved:
                    media.delete_files(media_dir, full, thumb)
                raise service.Forbidden(str(e))
        return saved

    @app.post("/api/loops/<int:lid>/accept-with-proof")
    @login_required
    def accept_with_proof(lid):
        explanation = (request.form.get("explanation") or "").strip()
        if len(explanation) < 10:
            return err("Explica en unas palabras qué pasó con tu entrega.")
        bad = blocked(explanation)
        if bad:
            return bad
        files = proof_files_from_request()
        if not files:
            return err("Sube al menos una foto que pruebe tu entrega.")
        info = service.respond(con(), lid, g.uid, True, cfg, proof={"explanation": explanation, "files": files})
        out = loop_payload(lid, g.uid)
        out.update(info)
        return jsonify(out)

    @app.post("/api/loops/<int:lid>/no-proof")
    @login_required
    def no_proof(lid):
        if not con().execute("SELECT 1 FROM loop_members WHERE loop_id=? AND user_id=?", (lid, g.uid)).fetchone():
            return err("No participas en este lazo.", 403)
        level = service.decline_without_proof(con(), lid, g.uid)
        return jsonify({"sanction_level": level})

    @app.post("/api/edges/<int:eid>/fulfill")
    @login_required
    def fulfill(eid):
        out = service.fulfill(con(), eid, g.uid, str(request.get_json(force=True).get("code") or ""), cfg) or {}
        return jsonify({"ok": True, "renewed": out.get("renewed")})

    # ------------------------------------------------------------ deseos guardados (v0.11)
    @app.get("/api/reservations")
    @login_required
    def reservations():
        return jsonify(permanentes.reservations(con(), g.uid))

    @app.post("/api/reservations/<int:rid>/want")
    @login_required
    def reservation_want(rid):
        """Completa el par de una oferta permanente ya cumplida: solo «Lo que deseas»."""
        r = con().execute("SELECT * FROM reserved_wants WHERE id=? AND user_id=? AND want_id IS NULL", (rid, g.uid)).fetchone()
        if not r:
            return err("Ese deseo guardado ya se usó.", 404)
        bad = not_banned()
        if bad:
            return bad
        f, bad = clean_listing(request.get_json(force=True), "want")
        if bad:
            return bad
        if f["category"] == "entregas":
            return err("Para pedir un delivery usa el botón Delivery.")
        wid = insert_listing(f)
        permanentes.use_reservation(con(), g.uid, rid, wid)
        con().commit()
        kick_round()
        return jsonify(listing_row(con().execute("SELECT * FROM listings WHERE id=?", (wid,)).fetchone()))

    # ------------------------------------------------------------ delivery (v0.8)
    @app.get("/api/deliveries")
    @login_required
    def deliveries():
        c = con()

        def tidy(rows):
            """Lo activo, más lo último cancelado o cumplido solo hasta que se pida otro
            delivery (incluida esa vez); después sale de aquí (lo cumplido va al Historial)."""
            # v0.11: lo cumplido o cancelado sale de aquí: queda solo en el Historial
            return sorted((d for d in rows if d["status"] not in ("cumplido", "cancelado")), key=lambda d: -d["created"])

        # v0.12: «Pedir» = lo que yo pedí; «Involucrado en una entrega» = deliveries que pidió
        # otra persona y en los que entrego o recibo la encomienda (o un intercambio mío)
        mine = [delivery.view(c, d, g.uid) for d in tidy(c.execute(
            "SELECT * FROM deliveries WHERE requester_id=? AND courier_id IS NOT ?", (g.uid, g.uid)))]
        involved = [delivery.view(c, d, g.uid) for d in tidy(involved_rows(g.uid))]
        driving = [delivery.view(c, d, g.uid) for d in tidy(c.execute(
            "SELECT * FROM deliveries WHERE courier_id=?", (g.uid,)))]
        courier = delivery.is_courier(c, g.uid)
        zones = delivery.courier_sectors(c, g.uid) if courier else []
        jobs = []
        if courier:
            cs = delivery.couriers(c)
            caps = {r["id"]: r["capacity"] for r in c.execute("SELECT id, capacity FROM users")}
            for d in c.execute("SELECT * FROM deliveries WHERE status='buscando' AND origin_id<>? AND dest_id<>? "
                               "AND requester_id<>? ORDER BY created", (g.uid, g.uid, g.uid)).fetchall():
                if g.uid not in delivery.queue(c, d, cs) or g.uid in delivery.parties(d):
                    continue
                v = delivery.view(c, d, g.uid)
                v["in_zone"] = bool(zones) and v["sector"] in zones
                v["_cap"] = caps.get(d["requester_id"], 0)
                jobs.append(v)
            # como en las disputas: primero lo que ya puedes tomar, y entre eso, quien tiene menos acceso
            jobs.sort(key=lambda j_: (not j_["ready"], not j_["for_me"], j_["_cap"], j_["created"]))
            for j_ in jobs:
                j_.pop("_cap", None)
        my_offers = [{"id": r["id"], "title": r["title"], "description": r["description"],
                      "permanent": permanentes.info(r)} for r in c.execute(
            "SELECT * FROM listings WHERE user_id=? AND kind='offer' AND active=1 AND category='entregas' ORDER BY created",
            (g.uid,))]
        # intercambios acordados con algo físico que llevar (los servicios no se llevan)
        can = []
        for e in c.execute(
                "SELECT e.*, o.title, o.category FROM edges e JOIN loops l ON l.id=e.loop_id JOIN listings o ON o.id=e.offer_id "
                "WHERE l.status='acordado' AND e.received IS NULL AND (e.giver_id=? OR e.receiver_id=?) "
                "AND NOT EXISTS (SELECT 1 FROM deliveries d WHERE d.edge_id=e.id AND d.status<>'cancelado')",
                (g.uid, g.uid)):
            if e["category"] in delivery.NO_DELIVERY:
                continue
            gu = c.execute("SELECT id, display_name, barrio FROM users WHERE id=?", (e["giver_id"],)).fetchone()
            ru = c.execute("SELECT id, display_name, barrio FROM users WHERE id=?", (e["receiver_id"],)).fetchone()
            can.append({"edge_id": e["id"], "item": e["title"], "i_give": e["giver_id"] == g.uid,
                        "origin": {"id": gu["id"], "name": gu["display_name"], "barrio": gu["barrio"] or ""},
                        "dest": {"id": ru["id"], "name": ru["display_name"], "barrio": ru["barrio"] or ""}})
        # v0.12: la calificación del servicio de delivery de quien reparte, con sus últimas reseñas
        rating = {"avg": None, "n": 0, "reviews": []}
        if courier:
            cr = delivery.courier_rating(c, g.uid)
            rating = {"avg": cr["avg"] if cr else None, "n": cr["n"] if cr else 0, "reviews": delivery.courier_reviews(c, g.uid)}
        return jsonify({"mine": mine, "involved": involved, "driving": driving, "jobs": jobs, "courier": courier, "zones": zones,
                        "courier_rating": rating,
                        "my_offers": my_offers, "plate": c.execute("SELECT plate FROM users WHERE id=?", (g.uid,)).fetchone()["plate"] or "",
                        "can_request": can, "barrios": rutas.barrios_coords(), "franja": rutas.franja()[1]})

    # ------------------------------------------------------------ direcciones (v0.10)
    def _cerca():
        lat, lon = request.args.get("lat", type=float), request.args.get("lon", type=float)
        return (lat, lon) if lat is not None and lon is not None else None

    @app.get("/api/calles")
    @login_required
    def street_suggest():
        return jsonify(calles.sugerir(request.args.get("q", "")[:60], _cerca(), 8, request.args.get("cruza") or None))

    @app.get("/api/esquina")
    @login_required
    def street_corner():
        r = calles.esquina(request.args.get("a", "")[:80], request.args.get("b", "")[:80], _cerca())
        return jsonify(r or {"lat": None})

    @app.get("/api/deliveries/estimate")
    @login_required
    def delivery_estimate():
        a = [request.args.get(k, type=float) for k in ("alat", "alon", "blat", "blon")]
        est = (rutas.estimar_puntos(*a) if all(v is not None for v in a)
               else rutas.estimar(request.args.get("from", ""), request.args.get("to", "")))
        return jsonify(est or {"minutos": None})

    @app.post("/api/deliveries")
    @login_required
    def delivery_request():
        d = request.get_json(force=True)
        return err("El delivery se pide desde el formulario con «Lo que ofreces» y el mapa.", 400)
        did = 0
        return jsonify(delivery.view(con(), con().execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone(), g.uid))

    def delivery_member(did):
        d = con().execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone()
        if not d or g.uid not in delivery.parties(d):
            raise service.Forbidden("Este chat es solo de quien pidió el delivery y de quienes entregan o reciben la encomienda.")
        return d

    @app.get("/api/deliveries/<int:did>/chat")
    @login_required
    def delivery_chat(did):
        d = delivery_member(did)
        rows = con().execute("SELECT m.*, u.display_name FROM delivery_msgs m JOIN users u ON u.id=m.user_id "
                             "WHERE delivery_id=? ORDER BY m.id LIMIT 300", (did,)).fetchall()
        if rows:
            mark_read(f"d:{did}", rows[-1]["id"])
        pt = delivery.parties(d)
        return jsonify({"item": d["item"], "members": [{"id": p, "name": service.name(con(), p), "labels": l} for p, l in pt.items()],
                        "messages": [{"id": r["id"], "mine": r["user_id"] == g.uid, "name": r["display_name"],
                                      "body": r["body"], "created": r["created"]} for r in rows]})

    @app.post("/api/deliveries/<int:did>/chat")
    @login_required
    def delivery_chat_post(did):
        d = delivery_member(did)
        body = ((request.get_json(silent=True) or {}).get("body") or "").strip()[:1000]
        if not body:
            return err("Escribe un mensaje.")
        bad = blocked(body)
        if bad:
            return bad
        mid = con().execute("INSERT INTO delivery_msgs(delivery_id, user_id, body, created) VALUES (?,?,?,?)",
                            (did, g.uid, body, time.time())).lastrowid
        mark_read(f"d:{did}", mid)
        for p in delivery.parties(d):
            if p != g.uid:
                service.notify(con(), p, f"💬 {service.name(con(), g.uid)} escribió en el chat del delivery «{d['item']}».",
                               link=delivery._link_for(d, p))
        con().commit()
        return delivery_chat(did)

    @app.post("/api/deliveries/<int:did>/<action>")
    @login_required
    def delivery_action(did, action):
        d = request.get_json(silent=True) or {}
        c = con()
        renewed = None
        if action == "accept":
            delivery.accept(c, g.uid, did, d.get("minutes"), d.get("lat"), d.get("lon"))
        elif action == "preview":
            return jsonify(delivery.preview(c, g.uid, did, d.get("lat"), d.get("lon")))
        elif action == "release":
            delivery.release(c, g.uid, did)
        elif action == "review":
            bad = blocked(d.get("comment") or "")
            if bad:
                return bad
            delivery.review(c, g.uid, did, int(d.get("rating") or 5),
                            d.get("comment") if isinstance(d.get("comment"), str) else None)
        elif action == "estimate":
            delivery.estimate(c, g.uid, did, d.get("minutes"))
        elif action == "picked":
            delivery.picked(c, g.uid, did)
        elif action == "delivered":
            delivery.delivered(c, g.uid, did)
        elif action == "code":
            renewed = delivery.register_code(c, g.uid, did, str(d.get("code") or ""), cfg.MAX_CODE_TRIES)
        elif action == "cancel":
            delivery.cancel(c, g.uid, did)
        else:
            return err("Acción desconocida.", 404)
        out = delivery.view(c, c.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone(), g.uid)
        out["renewed"] = renewed
        return jsonify(out)

    @app.post("/api/edges/<int:eid>/claim")
    @login_required
    def claim(eid):
        explanation = (request.form.get("explanation") or "").strip()
        if len(explanation) < 10:
            return err("Explica en unas palabras cómo fue la entrega.")
        bad = blocked(explanation)
        if bad:
            return bad
        files = proof_files_from_request()
        if not files:
            return err("Sube al menos una foto de la entrega.")
        service.claim_without_code(con(), eid, g.uid, explanation, files)
        return jsonify({"ok": True})

    @app.post("/api/edges/<int:eid>/review")
    @login_required
    def review(eid):
        d = request.get_json(force=True)
        bad = blocked(d.get("comment") or "")
        if bad:
            return bad
        service.add_review(con(), eid, g.uid, int(d.get("rating") or 5),
                           d.get("comment") if isinstance(d.get("comment"), str) else None)
        return jsonify({"ok": True})

    # ------------------------------------------- chat entre quien da y quien recibe
    def edge_party(eid):
        e = con().execute("SELECT * FROM edges WHERE id=?", (eid,)).fetchone()
        if not e or g.uid not in (e["giver_id"], e["receiver_id"]):
            raise service.Forbidden("Esta conversación es solo entre quien da y quien recibe.")
        return e

    @app.get("/api/edges/<int:eid>/messages")
    @login_required
    def edge_messages(eid):
        edge_party(eid)
        # v0.13: queda registrado que esta persona entró al chat (cuenta para el plazo de dos días)
        con().execute("INSERT OR IGNORE INTO chat_opens(edge_id, user_id, first) VALUES (?,?,?)",
                      (eid, g.uid, time.time()))
        service.mark_active(con(), g.uid)          # v0.13: respondió: se corta la racha de lazos disueltos
        con().commit()
        rows = con().execute("SELECT m.*, u.display_name FROM messages m JOIN users u ON u.id=m.user_id "
                             "WHERE m.edge_id=? AND m.hidden=0 ORDER BY m.id", (eid,)).fetchall()
        if rows:
            mark_read(f"e:{eid}", rows[-1]["id"])
        return jsonify([{"id": r["id"], "user_id": r["user_id"], "name": r["display_name"], "body": r["body"],
                         "kind": r["kind"], "meta": json.loads(r["meta"]) if r["meta"] else None,
                         "created": r["created"], "mine": r["user_id"] == g.uid} for r in rows])

    @app.post("/api/edges/<int:eid>/nudge")
    @login_required
    def nudge_edge(eid):
        """v0.13: «Notificar usar el chat» (máximo dos veces por persona y entrega)."""
        edge_party(eid)
        with db.lock():
            left = service.nudge_chat(con(), eid, g.uid, cfg)
            con().commit()
        return jsonify({"ok": True, "left": left})

    @app.post("/api/edges/<int:eid>/messages")
    @login_required
    def post_edge_message(eid):
        e = edge_party(eid)
        d = request.get_json(force=True)
        kind, meta = "text", None
        if d.get("place"):
            # Punto de encuentro: nombre del lugar, y opcionalmente coordenadas y hora
            p = d["place"]
            label = str(p.get("label") or "").strip()[:120]
            when = str(p.get("when") or "").strip()[:60]
            if len(label) < 3:
                return err("Escribe el lugar de encuentro.")
            meta = {"label": label, "when": when, "addr": str(p.get("addr") or "").strip()[:160]}
            try:
                lat, lon = float(p["lat"]), float(p["lon"])
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    meta.update(lat=round(lat, 5), lon=round(lon, 5))
            except (KeyError, TypeError, ValueError):
                pass
            kind = "place"
            body = f"📍 {label}" + (f" · {when}" if when else "")
        else:
            body = (d.get("body") or "").strip()[:1000]
        if not body:
            return err("Mensaje vacío.")
        bad = blocked(body)
        if bad:
            return bad
        con().execute("INSERT INTO messages(loop_id, edge_id, user_id, body, created, kind, meta) VALUES (?,?,?,?,?,?,?)",
                      (e["loop_id"], eid, g.uid, body, time.time(), kind, json.dumps(meta, ensure_ascii=False) if meta else None))
        other = e["receiver_id"] if g.uid == e["giver_id"] else e["giver_id"]
        service.notify(con(), other, f"{service.name(con(), g.uid)}: {body[:80]}", e["loop_id"])
        con().commit()
        return jsonify({"ok": True})

    # ------------------------------------------------------------ v0.12
    @app.post("/api/me/terms")
    @login_required
    def accept_terms():
        con().execute("UPDATE users SET terms_accepted=? WHERE id=?", (time.time(), g.uid))
        con().commit()
        return jsonify(me_payload(g.uid))

    # ------------------------------------------------ v0.12: correo (solo para recuperar la clave)
    def email_problem(email: str, uid: int | None = None) -> str | None:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return "Ese correo no parece válido. Revísalo o déjalo vacío."
        if con().execute("SELECT 1 FROM users WHERE lower(email)=? AND email_ok IS NOT NULL AND id IS NOT ?",
                         (email, uid)).fetchone():
            return "Ese correo ya está confirmado en otra cuenta de Ayni."
        return None

    def new_token(uid: int, kind: str, email: str | None, hours: float) -> str:
        tok = secrets.token_urlsafe(24)
        con().execute("INSERT INTO email_tokens(token_hash, user_id, kind, email, expires, created) VALUES (?,?,?,?,?,?)",
                      (hashlib.sha256(tok.encode()).hexdigest(), uid, kind, email, time.time() + hours * 3600, time.time()))
        return tok

    def use_token(tok: str, kind: str):
        h = hashlib.sha256((tok or "").encode()).hexdigest()
        r = con().execute("SELECT * FROM email_tokens WHERE token_hash=? AND kind=?", (h, kind)).fetchone()
        if not r or r["used"] or r["expires"] < time.time():
            return None
        return r

    def send_confirm(uid: int, email: str):
        tok = new_token(uid, "confirmar", email, 72)
        nm = service.name(con(), uid)
        mailer.send(email, "Ayni: confirma tu correo",
                    f"Hola, {nm}:\n\nPara confirmar que este correo es tuyo, abre este enlace (vale 3 días):\n\n"
                    f"{request.host_url}correo/confirmar/{tok}\n\n"
                    "Con tu correo confirmado podrás cambiar tu clave si algún día la olvidas. Ayni no te enviará "
                    "otros correos.\n\nSi no creaste una cuenta en Ayni, ignora este mensaje.")

    @app.get("/api/correo")
    def mail_info():
        """Desde qué dirección llegan los correos de Ayni (se muestra al registrarse)."""
        return jsonify({"from": mailer.sender(), "ready": mailer.configured()})

    @app.get("/correo/confirmar/<tok>")
    def confirm_email(tok):
        r = use_token(tok, "confirmar")
        if not r:
            return redirect("/#/correo/vencido")
        u = con().execute("SELECT email FROM users WHERE id=?", (r["user_id"],)).fetchone()
        if not u or (u["email"] or "").lower() != (r["email"] or "").lower():
            return redirect("/#/correo/vencido")       # cambió de correo después de pedir el enlace
        con().execute("UPDATE email_tokens SET used=? WHERE token_hash=?", (time.time(), r["token_hash"]))
        con().execute("UPDATE users SET email_ok=? WHERE id=?", (time.time(), r["user_id"]))
        con().commit()
        return redirect("/#/correo/ok")

    @app.post("/api/me/email")
    @login_required
    def set_email():
        """Dar, cambiar o quitar el correo (para recuperar la clave)."""
        email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()[:120]
        if not email:
            con().execute("UPDATE users SET email=NULL, email_ok=NULL WHERE id=?", (g.uid,))
            con().commit()
            return jsonify(me_payload(g.uid))
        bad = email_problem(email, g.uid)
        if bad:
            return err(bad)
        u = con().execute("SELECT email, email_ok FROM users WHERE id=?", (g.uid,)).fetchone()
        if (u["email"] or "") == email and u["email_ok"]:
            return jsonify(me_payload(g.uid))
        recent = con().execute("SELECT COUNT(*) n FROM email_tokens WHERE user_id=? AND kind='confirmar' AND created>?",
                               (g.uid, time.time() - 3600)).fetchone()["n"]
        if recent >= 5:
            return err("Ya te enviamos varios correos en esta hora. Espera un rato y revisa también la carpeta de spam.", 429)
        con().execute("UPDATE users SET email=?, email_ok=NULL WHERE id=?", (email, g.uid))
        send_confirm(g.uid, email)
        con().commit()
        return jsonify(me_payload(g.uid))

    @app.post("/api/password/forgot")
    def forgot_password():
        """«¿Olvidaste tu clave o usuario?»: v0.13, solo con el correo.  Si el correo está
        confirmado en una cuenta, se envía un enlace (1 hora) que dice el usuario y permite
        elegir una clave o un usuario nuevos.  La respuesta es siempre la misma, para no
        revelar qué correos existen."""
        who = ((request.get_json(silent=True) or {}).get("who") or "").strip().lower()[:120]
        msg = ("Si ese correo está confirmado en una cuenta de Ayni, te enviamos un enlace para cambiar tu clave o tu "
               "usuario. Revisa tu bandeja de entrada y también la carpeta de spam o correo no deseado.")
        if not who:
            return err("Escribe tu correo.")
        if "@" not in who or "." not in who.split("@")[-1]:
            return err("Escribe tu correo (por ejemplo, nombre@gmail.com).")
        rows = con().execute("SELECT id, email, username FROM users WHERE suspended=0 AND email_ok IS NOT NULL "
                             "AND email IS NOT NULL AND lower(email)=?", (who,)).fetchall()
        for u in rows:
            recent = con().execute("SELECT COUNT(*) n FROM email_tokens WHERE user_id=? AND kind='clave' AND created>?",
                                   (u["id"], time.time() - 3600)).fetchone()["n"]
            if recent >= 3:
                continue
            tok = new_token(u["id"], "clave", u["email"], 1)
            mailer.send(u["email"], "Ayni: tu usuario y tu clave",
                        f"Hola, {service.name(con(), u['id'])}:\n\nAlguien (ojalá tú) pidió recuperar el acceso a tu cuenta de "
                        f"Ayni. Tu usuario es: {u['username']}\n\nPara elegir una clave o un usuario nuevo abre este enlace "
                        f"(vale 1 hora y se usa una sola vez):\n\n"
                        f"{request.host_url}#/clave/{tok}\n\nSi no lo pediste, ignora este correo: tu cuenta sigue igual.")
        con().commit()
        return jsonify({"ok": True, "message": msg})

    @app.post("/api/password/reset")
    def reset_password():
        d = request.get_json(silent=True) or {}
        r = use_token(d.get("token") or "", "clave")
        if not r:
            return err("Este enlace ya se usó o venció. Pide otro desde «¿Olvidaste tu clave o usuario?».")
        if d.get("check"):        # v0.13: la página del enlace muestra el usuario actual
            u0 = con().execute("SELECT username FROM users WHERE id=?", (r["user_id"],)).fetchone()
            return jsonify({"ok": True, "username": u0["username"] if u0 else ""})
        pw = d.get("password") or ""
        nu = (d.get("username") or "").strip().lower()
        if not pw and not nu:
            return err("Escribe una clave nueva, un usuario nuevo o ambos.")
        if pw and len(pw) < 6:
            return err("La contraseña debe tener al menos 6 caracteres.")
        if nu:
            if " " in nu:
                return err("El usuario no puede tener espacios.")
            if not (3 <= len(nu) <= 30) or not nu.replace("_", "").replace(".", "").isalnum():
                return err("El usuario debe tener de 3 a 30 caracteres: letras, números, punto o guion bajo, sin espacios.")
            if con().execute("SELECT 1 FROM users WHERE username=? AND id<>?", (nu, r["user_id"])).fetchone():
                return err("Ese usuario ya existe. Elige otro.")
        con().execute("UPDATE email_tokens SET used=? WHERE token_hash=?", (time.time(), r["token_hash"]))
        if pw:
            con().execute("UPDATE users SET pw_hash=? WHERE id=?", (generate_password_hash(pw), r["user_id"]))
        if nu:
            con().execute("UPDATE users SET username=? WHERE id=?", (nu, r["user_id"]))
        con().commit()
        session.permanent = True
        session["uid"] = r["user_id"]
        return jsonify(me_payload(r["user_id"]))

    @app.get("/api/people/search")
    @login_required
    def people_search():
        """Buscar personas por nombre o usuario.  Sin texto: las personas de las primeras
        ofertas de la Feria (hasta 5)."""
        q = (request.args.get("q") or "").strip().lower()
        c = con()
        if q:
            like = f"%{q}%"
            rows = c.execute("SELECT id, username, display_name, avatar, barrio FROM users WHERE suspended=0 AND id<>? "
                             "AND (lower(display_name) LIKE ? OR username LIKE ?) ORDER BY display_name LIMIT 8",
                             (g.uid, like, like)).fetchall()
        else:
            ids = []
            for it in ranked("offer").get_json()["items"]:
                if it["user"]["id"] != g.uid and it["user"]["id"] not in ids:
                    ids.append(it["user"]["id"])
                if len(ids) == 5:
                    break
            rows = [c.execute("SELECT id, username, display_name, avatar, barrio FROM users WHERE id=?", (i,)).fetchone() for i in ids]
        return jsonify([{"id": r["id"], "username": r["username"], "name": r["display_name"], "barrio": r["barrio"],
                         "avatar": media_url(r["avatar"])} for r in rows if r])

    # ---- conversación con Moderación
    def mod_thread(uid):
        rows = con().execute("SELECT m.*, u.display_name FROM mod_msgs m LEFT JOIN users u ON u.id=m.mod_id WHERE user_id=? "
                             "ORDER BY m.id DESC LIMIT 200", (uid,)).fetchall()
        return [{"id": r["id"], "body": r["body"], "created": r["created"], "auto": bool(r["auto"]),
                 "from_mod": bool(r["mod_id"] or r["auto"]), "mod_name": r["display_name"] if r["mod_id"] else None}
                for r in reversed(rows)]

    @app.get("/api/modchat")
    @login_required
    def modchat_get():
        t = mod_thread(g.uid)
        if t:
            mark_read("x:me", t[-1]["id"])
        return jsonify(t)

    @app.post("/api/modchat")
    @login_required
    def modchat_post():
        body = str((request.get_json(force=True) or {}).get("body") or "").strip()[:2000]
        if not body:
            return err("Mensaje vacío.")
        con().execute("INSERT INTO mod_msgs(user_id, body, created) VALUES (?,?,?)", (g.uid, body, time.time()))
        for m in con().execute("SELECT id FROM users WHERE is_admin=1 OR is_mod=1").fetchall():
            if m["id"] != g.uid:
                service.notify(con(), m["id"], f"📩 {service.name(con(), g.uid)} escribió a Moderación.", link=f"#/mod-chat/{g.uid}")
        con().commit()
        return jsonify({"ok": True})

    @app.get("/api/mod/chats")
    @login_required
    @mod_required
    def mod_chats():
        out = []
        for r in con().execute("SELECT user_id, MAX(id) last FROM mod_msgs GROUP BY user_id ORDER BY last DESC LIMIT 200").fetchall():
            u = con().execute("SELECT display_name, avatar FROM users WHERE id=?", (r["user_id"],)).fetchone()
            last = con().execute("SELECT * FROM mod_msgs WHERE id=?", (r["last"],)).fetchone()
            unread = con().execute("SELECT COUNT(*) n FROM mod_msgs WHERE user_id=? AND mod_id IS NULL AND auto=0 AND id>?",
                                   (r["user_id"], read_upto(f"x:{r['user_id']}"))).fetchone()["n"]
            out.append({"user": {"id": r["user_id"], "name": u["display_name"], "avatar": media_url(u["avatar"])},
                        "last": last["body"][:90], "when": last["created"], "unread": unread})
        return jsonify(out)

    @app.get("/api/mod/chats/<int:uid>")
    @login_required
    @mod_required
    def mod_chat_get(uid):
        u = con().execute("SELECT id, display_name, penalty_until, suspended FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            return err("No existe.", 404)
        t = mod_thread(uid)
        if t:
            mark_read(f"x:{uid}", t[-1]["id"])
        return jsonify({"user": {"id": u["id"], "name": u["display_name"], "penalty_until": u["penalty_until"],
                                 "suspended": bool(u["suspended"])}, "messages": t})

    @app.post("/api/mod/chats/<int:uid>")
    @login_required
    @mod_required
    def mod_chat_post(uid):
        body = str((request.get_json(force=True) or {}).get("body") or "").strip()[:2000]
        if not body:
            return err("Mensaje vacío.")
        if not con().execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            return err("No existe.", 404)
        service.mod_message(con(), uid, body, mod_id=g.uid)
        con().commit()
        return jsonify({"ok": True})

    @app.post("/api/mod/broadcast")
    @login_required
    @mod_required
    def mod_broadcast():
        """Un mensaje de Moderación a todas las personas de la comunidad."""
        body = str((request.get_json(force=True) or {}).get("body") or "").strip()[:2000]
        if len(body) < 3:
            return err("Mensaje vacío.")
        n = 0
        for u in con().execute("SELECT id FROM users WHERE suspended=0 AND id<>?", (g.uid,)).fetchall():
            service.mod_message(con(), u["id"], body, mod_id=g.uid)
            n += 1
        con().commit()
        return jsonify({"ok": True, "sent": n})

    BLOQUEADO_NOMBRE = "Usuario bloqueado por atentar contra las normas de la comunidad"

    @app.post("/api/mod/penalize/<int:uid>")
    @login_required
    @mod_required
    def mod_penalize(uid):
        """Penalización: 1 mes, 2 meses (sin poder proponer pares) o expulsión de Ayni
        (se elimina la cuenta: su nombre desaparece de los registros)."""
        kind = (request.get_json(force=True) or {}).get("kind")
        c = con()
        u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u or u["is_admin"] or uid == g.uid:
            return err("No se puede penalizar a esta cuenta.", 403)
        now = time.time()
        if kind in ("1m", "2m"):
            months = 1 if kind == "1m" else 2
            until = max(now, u["penalty_until"] or 0) + months * 30 * 86400
            c.execute("UPDATE users SET penalty_until=? WHERE id=?", (until, uid))
            service.mod_message(c, uid, f"Moderación te penalizó: durante {months} mes{'es' if months > 1 else ''} no podrás "
                                        "proponer pares oferta-deseo. Puedes seguir cumpliendo lo que ya ofreciste. Puedes pedir "
                                        "que se reevalúe esta decisión una sola vez, respondiendo a este mensaje.", mod_id=g.uid)
        elif kind == "ban":
            c.execute("UPDATE users SET display_name=?, username=?, pw_hash='!', bio='', skills='', interests='', avatar=NULL, "
                      "cover=NULL, courier_photo=NULL, client_photo=NULL, email=NULL, email_ok=NULL, plate=NULL, suspended=1, is_mod=0, penalty_until=? WHERE id=?",
                      (BLOQUEADO_NOMBRE, f"bloqueado-{uid}", 9e12, uid))
            c.execute("UPDATE listings SET active=-2 WHERE user_id=? AND active IN (0,1)", (uid,))
            c.execute("DELETE FROM follows WHERE follower_id=? OR followed_id=?", (uid, uid))
            c.execute("DELETE FROM push_subs WHERE user_id=?", (uid,))
            c.execute("DELETE FROM stories WHERE user_id=?", (uid,))
            for l in c.execute("SELECT DISTINCT l.id FROM loops l JOIN loop_members m ON m.loop_id=l.id WHERE m.user_id=? "
                               "AND l.status='propuesto'", (uid,)).fetchall():
                c.execute("UPDATE loops SET expires=? WHERE id=?", (now - 1, l["id"]))
            c.execute("UPDATE deliveries SET status='cancelado' WHERE requester_id=? AND status='buscando'", (uid,))
        elif kind == "lift":
            c.execute("UPDATE users SET penalty_until=NULL WHERE id=? AND suspended=0", (uid,))
            service.mod_message(c, uid, "Moderación levantó tu penalización: ya puedes proponer pares otra vez.", mod_id=g.uid)
        else:
            return err("Opción inválida.")
        c.commit()
        if kind == "ban":
            service._expire(c, now)
            c.commit()
        return jsonify({"ok": True})

    @app.post("/api/mod/proofs/<int:pid>/code")
    @login_required
    @mod_required
    def mod_code(pid):
        """Moderación revisó las pruebas de quien entregó sin recibir el código y le da un
        código válido: al registrarlo, el sistema da por cumplida su oferta."""
        p = con().execute("SELECT * FROM proofs WHERE id=?", (pid,)).fetchone()
        if not p or p["kind"] not in ("sin_codigo", "sin_codigo_delivery"):
            return err("No existe.", 404)
        code = service.new_code()
        if p["kind"] == "sin_codigo":
            con().execute("UPDATE edges SET mod_code=? WHERE id=?", (code, p["edge_id"]))
            where = "en Lazos, en la entrega correspondiente"
        else:
            con().execute("UPDATE deliveries SET mod_code=? WHERE id=?", (code, p["delivery_id"]))
            where = "en Delivery, con «Registrar el código»"
        con().execute("UPDATE proofs SET status='aceptada', reviewed_by=? WHERE id=?", (g.uid, pid))
        service.mod_message(con(), p["user_id"], f"Revisamos tus pruebas. Tu código válido es {code}: regístralo {where} "
                                                 "y tu entrega quedará cumplida.", mod_id=g.uid)
        con().commit()
        return jsonify({"ok": True, "code": code})

    @app.post("/api/deliveries/<int:did>/claim")
    @login_required
    def delivery_claim(did):
        """Quien repartió entregó y no le dieron el código: lo revisa Moderación."""
        d = con().execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone()
        if not d or d["courier_id"] != g.uid or d["status"] != "entregado":
            return err("Solo quien repartió, después de entregar, puede reportarlo.", 403)
        explanation = (request.form.get("explanation") or "").strip()
        if len(explanation) < 10:
            return err("Cuéntale a moderación qué pasó (al menos 10 letras).")
        files = proof_files_from_request()
        pid = con().execute("INSERT INTO proofs(user_id, kind, explanation, delivery_id, created) VALUES (?,?,?,?,?)",
                            (g.uid, "sin_codigo_delivery", explanation[:1000], did, time.time())).lastrowid
        for full, thumb in files:
            con().execute("INSERT INTO proof_files(proof_id, file, thumb) VALUES (?,?,?)", (pid, full, thumb))
        for m in con().execute("SELECT id FROM users WHERE is_admin=1 OR is_mod=1").fetchall():
            service.notify(con(), m["id"], "Alguien repartió un delivery y no recibió el código: revisa sus pruebas en Moderación.")
        con().commit()
        return jsonify({"ok": True})

    # ------------------------------------------------ avisos push (v0.11)
    @app.post("/api/push/subscribe")
    @login_required
    def push_subscribe():
        d = request.get_json(force=True)
        ep, keys = str(d.get("endpoint") or ""), d.get("keys") or {}
        if not ep.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
            return err("Suscripción inválida.")
        con().execute("INSERT INTO push_subs(user_id, endpoint, p256dh, auth, created) VALUES (?,?,?,?,?) "
                      "ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id, p256dh=excluded.p256dh, auth=excluded.auth",
                      (g.uid, ep[:600], str(keys["p256dh"])[:200], str(keys["auth"])[:100], time.time()))
        con().commit()
        return jsonify({"ok": True})

    @app.delete("/api/push/subscribe")
    @login_required
    def push_unsubscribe():
        ep = str((request.get_json(silent=True) or {}).get("endpoint") or "")
        con().execute("DELETE FROM push_subs WHERE user_id=? AND endpoint=?", (g.uid, ep))
        con().commit()
        return jsonify({"ok": True})

    # ------------------------------------------- «Mejoremos Ayni juntos» (v0.11)
    @app.post("/api/feedback")
    @login_required
    def feedback_add():
        d = request.get_json(force=True)
        kind = d.get("kind") if d.get("kind") in ("idea", "error") else "idea"
        body = str(d.get("body") or "").strip()
        if len(body) < 5:
            return err("Cuéntanos un poco más (al menos 5 letras).")
        con().execute("INSERT INTO feedback(user_id, kind, body, page, created) VALUES (?,?,?,?,?)",
                      (g.uid, kind, body[:2000], str(d.get("page") or "")[:80], time.time()))
        for m in con().execute("SELECT id FROM users WHERE is_admin=1 OR is_mod=1").fetchall():
            service.notify(con(), m["id"], ("🐞 Reportaron un error" if kind == "error" else "💡 Llegó una idea")
                           + " en «Mejoremos Ayni juntos».")
        con().commit()
        return jsonify({"ok": True})

    @app.get("/api/feedback")
    @login_required
    def feedback_list():
        """Lo propio; y todo, para moderación."""
        u = con().execute("SELECT is_admin, is_mod FROM users WHERE id=?", (g.uid,)).fetchone()
        allp = bool(u["is_admin"] or u["is_mod"])
        rows = con().execute("SELECT f.*, u.display_name FROM feedback f JOIN users u ON u.id=f.user_id "
                             + ("" if allp else "WHERE f.user_id=? ") + "ORDER BY f.id DESC LIMIT 200",
                             () if allp else (g.uid,)).fetchall()
        return jsonify({"all": allp, "items": [{"id": r["id"], "kind": r["kind"], "body": r["body"], "page": r["page"],
                                                "status": r["status"], "created": r["created"], "name": r["display_name"],
                                                "mine": r["user_id"] == g.uid} for r in rows]})

    @app.post("/api/feedback/<int:fid>")
    @login_required
    def feedback_status(fid):
        u = con().execute("SELECT is_admin, is_mod FROM users WHERE id=?", (g.uid,)).fetchone()
        if not (u["is_admin"] or u["is_mod"]):
            return err("Solo moderación.", 403)
        st = (request.get_json(force=True) or {}).get("status")
        if st not in ("nuevo", "visto", "hecho"):
            return err("Estado inválido.")
        con().execute("UPDATE feedback SET status=? WHERE id=?", (st, fid))
        con().commit()
        return jsonify({"ok": True})

    # -------------------------------------------------------- notificaciones
    @app.get("/api/notifications")
    @login_required
    def notifications():
        rows = con().execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50", (g.uid,))
        return jsonify([dict(r) for r in rows])

    @app.post("/api/opened")
    @login_required
    def opened():
        """v0.12.14: la persona está usando Ayni: el número sobre el ícono vuelve a cero."""
        con().execute("UPDATE users SET last_open=? WHERE id=?", (time.time(), g.uid))
        con().commit()
        return jsonify({"ok": True})

    @app.post("/api/notifications/read")
    @login_required
    def notifications_read():
        con().execute("UPDATE notifications SET read=1 WHERE user_id=?", (g.uid,))
        con().commit()
        return jsonify({"ok": True})

    # ------------------------------------------------- comunidad y transparencia
    @app.get("/api/community")
    @login_required
    def community():
        c = con()
        rounds = [dict(r) for r in c.execute(
            "SELECT ran, variance, gini, n_lazos, n_directos, n_disputes, econ_cycle FROM rounds "
            "WHERE (n_lazos+n_directos)>0 ORDER BY id DESC LIMIT 60")][::-1]
        caps = [r["capacity"] for r in c.execute("SELECT capacity FROM users")]
        demand = []
        for k, label, icon in CATEGORIES:
            w = c.execute("SELECT COUNT(*) n FROM listings WHERE kind='want' AND active=1 AND units_left>0 AND category=?", (k,)).fetchone()["n"]
            o = c.execute("SELECT COUNT(*) n FROM listings WHERE kind='offer' AND active=1 AND units_left>0 AND category=?", (k,)).fetchone()["n"]
            if w or o:
                demand.append({"key": k, "label": label, "icon": icon, "wants": w, "offers": o})
        demand.sort(key=lambda d: d["offers"] - d["wants"])
        needed = [dict(r) for r in c.execute(
            "SELECT l.title, l.category, u.city FROM listings l JOIN users u ON u.id=l.user_id "
            "WHERE l.kind='want' AND l.active=1 AND l.units_left>0 AND l.user_id<>? ORDER BY l.created DESC LIMIT 12", (g.uid,))]
        cyc = c.execute("SELECT * FROM econ_cycles WHERE ended IS NULL ORDER BY id DESC LIMIT 1").fetchone()
        return jsonify({
            "people": len(caps),
            "variance": service.variance(caps), "gini": service.gini(caps),
            "history": rounds, "demand": demand, "needed": needed,
            "completed": c.execute("SELECT COUNT(*) n FROM loops WHERE status='completado'").fetchone()["n"],
            "exchanges": c.execute("SELECT COUNT(*) n FROM edges WHERE received IS NOT NULL").fetchone()["n"],
            "cycle": {"id": cyc["id"], "started": cyc["started"]},
            "capacities": sorted(round(x, 2) for x in caps),
        })

    @app.get("/api/transparency")
    @login_required
    def transparency():
        rows = con().execute(
            "SELECT d.*, l.title, r.ran FROM duels d JOIN listings l ON l.id=d.offer_id JOIN rounds r ON r.id=d.round_id "
            "WHERE d.a=? OR d.b=? ORDER BY d.id DESC LIMIT 40", (g.uid, g.uid))
        out = []
        for d in rows:
            a = d["a"] == g.uid
            other = d["b"] if a else d["a"]
            out.append({"item": d["title"], "when": d["ran"], "won": d["winner"] == g.uid,
                        "kind": d["kind"], "other": service.name(con(), other),
                        "mine_x": d["xa"] if a else d["xb"], "other_x": d["xb"] if a else d["xa"],
                        "mine_dx": d["dxa"] if a else d["dxb"], "other_dx": d["dxb"] if a else d["dxa"]})
        log = [dict(r) for r in con().execute(
            "SELECT delta, reason, created FROM capacity_log WHERE user_id=? ORDER BY id DESC LIMIT 40", (g.uid,))]
        return jsonify({"duels": out, "capacity_log": log,
                        "params": {"r": cfg.LV_R, "alpha": cfg.LV_ALPHA, "gamma": cfg.LV_GAMMA,
                                   "beta": cfg.LV_BETA, "horizon": cfg.LV_HORIZON, "k0": cfg.K0}})

    @app.post("/api/round")
    @login_required
    def force_round():
        u = con().execute("SELECT is_admin FROM users WHERE id=?", (g.uid,)).fetchone()
        if not (cfg.DEMO or u["is_admin"]):
            return err("Solo administración.", 403)
        res = service.run_round(con(), cfg)
        state["last_round"] = time.time()
        return jsonify(res)

    # ---------------------------------------------------------------- feria
    def profile_queries(uid, for_wants: bool):
        u = con().execute("SELECT interests, skills FROM users WHERE id=?", (uid,)).fetchone()
        recent = [(r["title"] + " " + r["keywords"]).strip() for r in con().execute(
            "SELECT title, keywords FROM listings WHERE user_id=? AND kind='want' AND active>=0 ORDER BY created DESC LIMIT 5", (uid,))]
        interests = feria.split_list(u["interests"])
        Q = feria.Query
        if not for_wants:
            return [Q(t, 1.0, "pedido") for t in recent] + [Q(t, 0.8, "interés") for t in interests]
        mine = [r["title"] for r in con().execute(
            "SELECT title FROM listings WHERE user_id=? AND kind='offer' AND active=1", (uid,))]
        return ([Q(t, 1.0, "oficio") for t in feria.split_list(u["skills"])] + [Q(t, 1.0, "oferta") for t in mine]
                + [Q(t, 0.7, "interés") for t in interests] + [Q(t, 0.6, "pedido") for t in recent])

    def ranked(kind):
        """Publicaciones activas de otras personas, ordenadas por afinidad con quien mira."""
        offset = max(0, int(request.args.get("offset", 0)))
        limit = max(1, min(40, int(request.args.get("limit", 20))))
        cat = request.args.get("category") or ""
        q = (request.args.get("q") or "").strip()
        rows = con().execute(
            "SELECT l.*, u.display_name, u.city, u.barrio, u.rating_sum, u.rating_n FROM listings l "
            "JOIN users u ON u.id=l.user_id WHERE l.kind=? AND l.active=1 AND l.pair_id IS NOT NULL AND u.suspended=0 "
            "AND (u.id=? OR (COALESCE(u.inactive_hold,0)=0 AND (u.inactive_until IS NULL OR u.inactive_until<?))) "
            "AND (l.units_left>0 OR l.user_id=? OR EXISTS (SELECT 1 FROM edges e JOIN loops lp ON lp.id=e.loop_id "
            "WHERE e.offer_id=l.id AND lp.status IN ('propuesto','acordado')))" + (" AND l.category=?" if cat else ""),
            (kind, g.uid, time.time(), g.uid, cat) if cat else (kind, g.uid, time.time(), g.uid)).fetchall()
        watching = {w["listing_id"] for w in con().execute("SELECT listing_id FROM listing_watch WHERE user_id=?", (g.uid,))}
        if q:
            queries = [feria.Query(q, 1.0, "búsqueda")]
        else:
            queries = profile_queries(g.uid, for_wants=(kind == "want"))
        items = []
        for r in rows:
            text = service.listing_text(r)
            if q:
                sc = semantic.lexical_score(q, text) if kind == "offer" else max(
                    semantic.lexical_score(text, q), semantic.lexical_score(q, text))
                if sc < 0.3:
                    continue
                why = ""
            else:
                sc, best = feria.score_item(text, queries, query_is_want=(kind == "offer"))
                why = feria.reason(best, sc)
            if r["user_id"] == g.uid:
                sc, why = -1.0, ""        # lo tuyo también está en la feria, al final
            items.append((sc, r["created"], r, why))
        # más afines primero; a igual afinidad, lo más reciente
        items.sort(key=lambda t: (-round(t[0], 3), -t[1]))
        page = items[offset:offset + limit]
        out = []
        for sc, _, r, why in page:
            out.append({
                "id": r["id"], "kind": r["kind"], "category": r["category"], "title": r["title"],
                "description": r["description"], "keywords": r["keywords"], "mode": r["mode"],
                "units_left": r["units_left"], "created": r["created"], "score": round(sc, 2), "why": why,
                "mine": r["user_id"] == g.uid, "busy": r["units_left"] <= 0,
                # v0.13: en un lazo vivo: la tarjeta lo dice, con cuánto le queda para aceptarse o para el chat
                "lazo": service.live_lazo(con(), r["id"]),
                "watching": r["id"] in watching,
                "rating": (delivery.courier_rating(con(), r["user_id"]) if r["category"] == "entregas"
                           else owner_rating(r["user_id"])), "show_photo": bool(r["show_photo"]),
                "permanent": permanentes.info(r), "hueca": hueca_of(r) if kind == "offer" else None,
                "photos": photos_of(r["id"], g.uid) if kind == "offer" else [],
                "user": {"id": r["user_id"], "name": r["display_name"], "city": r["city"], "barrio": r["barrio"],
                         "rating": round(r["rating_sum"] / r["rating_n"], 1) if r["rating_n"] else None},
            })
        me_offers = con().execute("SELECT COUNT(*) n FROM listings WHERE user_id=? AND kind='offer' AND active=1 "
                                  "AND pair_id IS NOT NULL", (g.uid,)).fetchone()["n"]
        return jsonify({"items": out, "total": len(items), "offset": offset, "has_offer": me_offers > 0,
                        "personalized": bool(queries) and not q})

    @app.get("/api/history")
    @login_required
    def history():
        """Historial: cada intercambio cumplido (con código) en el que participé,
        dando, recibiendo o llevando un delivery."""
        c = con()
        out = []
        for e in c.execute(
                "SELECT e.*, o.title otitle, w.title wtitle FROM edges e JOIN listings o ON o.id=e.offer_id "
                "JOIN listings w ON w.id=e.want_id WHERE e.received IS NOT NULL AND (e.giver_id=? OR e.receiver_id=?) "
                "ORDER BY e.received DESC", (g.uid, g.uid)).fetchall():
            gave = e["giver_id"] == g.uid
            other = e["receiver_id"] if gave else e["giver_id"]
            rv = c.execute("SELECT rating FROM reviews WHERE edge_id=? AND author_id=? LIMIT 1", (e["id"], e["receiver_id"])).fetchone()
            out.append({"type": "dar" if gave else "recibir", "when": e["received"], "title": e["otitle"],
                        "want": e["wtitle"], "loop_id": e["loop_id"], "edge_id": e["id"],
                        "with": {"id": other, "name": service.name(c, other)},
                        "stars": rv["rating"] if rv else None})
        for d in c.execute("SELECT * FROM deliveries WHERE status='cumplido' AND (courier_id=? OR origin_id=? OR dest_id=? "
                           "OR requester_id=?)", (g.uid, g.uid, g.uid, g.uid)).fetchall():
            mine = d["courier_id"] == g.uid
            other = d["requester_id"] if mine else d["courier_id"]
            # v0.12: la calificación del delivery (la deja quien lo pidió; la ven también quien lo llevó)
            rv = c.execute("SELECT rating, comment FROM delivery_reviews WHERE delivery_id=? AND author_id=?",
                           (d["id"], d["requester_id"])).fetchone()
            out.append({"type": "llevar" if mine else "delivery", "when": d["done"],
                        "title": d["item"], "want": f"{d['pickup_barrio']} → {d['drop_barrio']}", "delivery_id": d["id"],
                        "with": {"id": other, "name": service.name(c, other)}, "stars": rv["rating"] if rv else None,
                        "comment": rv["comment"] if rv and (mine or d["requester_id"] == g.uid) else "",
                        "can_review": d["requester_id"] == g.uid, "my_review": dict(rv) if rv and d["requester_id"] == g.uid else None})
        out.sort(key=lambda x: -(x["when"] or 0))
        return jsonify(out)

    @app.get("/api/feria")
    @login_required
    def feria_offers():
        return ranked("offer")

    @app.post("/api/listings/<int:lid>/watch")
    @login_required
    def watch_listing(lid):
        """v0.13: «avísame si esta oferta vuelve a estar disponible» (o deja de avisarme)."""
        on = bool((request.get_json(silent=True) or {}).get("on", True))
        r = con().execute("SELECT user_id, kind FROM listings WHERE id=?", (lid,)).fetchone()
        if not r or r["kind"] != "offer" or r["user_id"] == g.uid:
            return err("No se puede.", 404)
        if on:
            con().execute("INSERT OR IGNORE INTO listing_watch(user_id, listing_id, created) VALUES (?,?,?)",
                          (g.uid, lid, time.time()))
        else:
            con().execute("DELETE FROM listing_watch WHERE user_id=? AND listing_id=?", (g.uid, lid))
        con().commit()
        return jsonify({"ok": True, "watching": on})

    @app.post("/api/me/regresar")
    @login_required
    def come_back():
        """v0.13: «Regresar a Ayni» tras la segunda inactividad."""
        service.come_back(con(), g.uid)
        con().commit()
        return jsonify(me_payload(g.uid))

    def owner_rating(uid):
        u = con().execute("SELECT rating_sum, rating_n FROM users WHERE id=?", (uid,)).fetchone()
        return {"avg": round(u["rating_sum"] / u["rating_n"], 1), "n": u["rating_n"]} if u and u["rating_n"] else None

    @app.get("/api/pedidos")
    @login_required
    def feria_wants():
        """«Se busca»: el banco de deseos de la comunidad.  Igual que la feria
        muestra las ofertas, aquí está cada deseo todavía no saciado (sin lazo),
        pero ANÓNIMO: no se dice quién lo pide, para evitar comparaciones y celos.
        Solo aparecen los deseos que tienen su oferta en par."""
        offset = max(0, int(request.args.get("offset", 0)))
        limit = max(1, min(40, int(request.args.get("limit", 20))))
        cat = request.args.get("category") or ""
        q = (request.args.get("q") or "").strip()
        rows = con().execute(
            "SELECT l.* FROM listings l JOIN users u ON u.id=l.user_id WHERE l.kind='want' AND l.active=1 "
            "AND l.pair_id IS NOT NULL AND u.suspended=0 "
            "AND (u.id=? OR (COALESCE(u.inactive_hold,0)=0 AND (u.inactive_until IS NULL OR u.inactive_until<?))) "
            # v0.13: un deseo en un lazo vivo sigue en «Se busca», pero marcado «En un lazo» (inactivo)
            "AND (l.units_left>0 OR EXISTS (SELECT 1 FROM edges e JOIN loops lp ON lp.id=e.loop_id "
            "WHERE e.want_id=l.id AND e.received IS NULL AND lp.status IN ('propuesto','acordado')))"
            + (" AND l.category=?" if cat else ""),
            (g.uid, time.time(), cat) if cat else (g.uid, time.time())).fetchall()
        queries = [feria.Query(q, 1.0, "búsqueda")] if q else profile_queries(g.uid, for_wants=True)
        items = []
        for r in rows:
            text = r["title"] + " " + r["keywords"]
            if q:
                sc = max(semantic.lexical_score(text, q), semantic.lexical_score(q, text))
                if sc < 0.3:
                    continue
                why = ""
            else:
                sc, best = feria.score_item(text, queries, query_is_want=False)
                why = feria.reason(best, sc)
            mine = r["user_id"] == g.uid
            if mine:
                sc, why = -1.0, ""
            items.append((sc, r["created"], {
                "id": r["id"], "category": r["category"], "title": r["title"], "keywords": r["keywords"],
                "description": r["description"], "created": r["created"], "score": round(sc, 2), "why": why,
                "mine": mine, "lazo": service.live_lazo(con(), r["id"])}))
        # primero lo más afín a lo que sabes hacer; a igual afinidad, lo más reciente
        items.sort(key=lambda t: (-round(t[0], 3), -t[1]))
        page = [t[2] for t in items[offset:offset + limit]]
        return jsonify({"items": page, "total": len(items), "offset": offset})

    def is_blocked(a, b) -> bool:
        """¿a bloqueó a b o b bloqueó a a?"""
        return bool(con().execute("SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)",
                                  (a, b, b, a)).fetchone())

    @app.post("/api/people/<int:uid>/block")
    @login_required
    def block(uid):
        if uid == g.uid or not con().execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            return err("No puedes bloquear a esta persona.")
        con().execute("INSERT OR IGNORE INTO blocks(blocker_id, blocked_id, created) VALUES (?,?,?)", (g.uid, uid, time.time()))
        con().execute("DELETE FROM follows WHERE (follower_id=? AND followed_id=?) OR (follower_id=? AND followed_id=?)",
                      (g.uid, uid, uid, g.uid))
        con().commit()
        return jsonify({"blocked": True})

    @app.delete("/api/people/<int:uid>/block")
    @login_required
    def unblock(uid):
        con().execute("DELETE FROM blocks WHERE blocker_id=? AND blocked_id=?", (g.uid, uid))
        con().commit()
        return jsonify({"blocked": False})

    @app.get("/api/me/blocks")
    @login_required
    def my_blocks():
        return jsonify([{"id": r["id"], "name": r["display_name"]} for r in con().execute(
            "SELECT u.id, u.display_name FROM blocks b JOIN users u ON u.id=b.blocked_id WHERE b.blocker_id=? ORDER BY b.created DESC",
            (g.uid,))])

    @app.get("/api/people/<int:uid>")
    @login_required
    def person(uid):
        u = con().execute("SELECT * FROM users WHERE id=? AND suspended=0", (uid,)).fetchone()
        if not u:
            return err("No existe.", 404)
        if con().execute("SELECT 1 FROM blocks WHERE blocker_id=? AND blocked_id=?", (uid, g.uid)).fetchone():
            return err("Este perfil no está disponible.", 404)
        given = con().execute("SELECT COUNT(*) c FROM edges WHERE giver_id=? AND received IS NOT NULL", (uid,)).fetchone()["c"]
        reviews = [{"id": r["id"], "rating": r["rating"], "comment": r["comment"], "created": r["created"],
                    "author": r["display_name"], "author_id": r["author_id"], "role": r["role"], "item": r["title"]}
                   for r in con().execute(
                       "SELECT r.*, u.display_name, l.title FROM reviews r JOIN users u ON u.id=r.author_id "
                       "JOIN edges e ON e.id=r.edge_id JOIN listings l ON l.id=e.offer_id "
                       "WHERE r.target_id=? ORDER BY r.id DESC LIMIT 30", (uid,))]
        reviews += [{"id": -r["id"], "rating": r["rating"], "comment": r["comment"], "created": r["created"],
                     "author": r["display_name"], "author_id": r["author_id"], "role": "delivery",
                     "item": "Delivery: " + r["item"]}
                    for r in con().execute(
                        "SELECT r.*, u.display_name, d.item FROM delivery_reviews r JOIN users u ON u.id=r.author_id "
                        "JOIN deliveries d ON d.id=r.delivery_id WHERE r.target_id=? ORDER BY r.id DESC LIMIT 30", (uid,))]
        reviews.sort(key=lambda r: -r["created"])
        offers = [listing_row(r) for r in con().execute(
            "SELECT * FROM listings WHERE user_id=? AND kind='offer' AND active=1 AND pair_id IS NOT NULL ORDER BY created DESC", (uid,))]
        return jsonify({"id": u["id"], "name": u["display_name"], "city": u["city"], "barrio": u["barrio"], "bio": u["bio"],
                        "skills": u["skills"], "interests": u["interests"], "given": given, "vinculos": vinculos(uid),
                        "since": u["created"], "reviews_n": u["rating_n"], "reviews": reviews, "offers": offers,
                        "times_fulfilled": times_fulfilled(uid),
                        "rating": round(u["rating_sum"] / u["rating_n"], 1) if u["rating_n"] else None,
                        "avatar": media_url(u["avatar"]), "cover": media_url(u["cover"]), "stories": stories_of(uid),
                        "cover_pos": u["cover_pos"] if u["cover_pos"] is not None else 50,
                        "i_blocked": bool(con().execute("SELECT 1 FROM blocks WHERE blocker_id=? AND blocked_id=?",
                                                        (g.uid, uid)).fetchone()),
                        **social(uid, g.uid), **promises(uid)})

    def stories_of(uid):
        return [{"id": r["id"], "url": media_url(r["file"]), "thumb": media_url(r["thumb"]), "caption": r["caption"]}
                for r in con().execute("SELECT * FROM stories WHERE user_id=? ORDER BY id LIMIT 3", (uid,))]

    @app.post("/api/people/<int:uid>/follow")
    @login_required
    def follow(uid):
        if uid == g.uid or is_blocked(g.uid, uid) or not con().execute("SELECT 1 FROM users WHERE id=? AND suspended=0", (uid,)).fetchone():
            return err("No puedes seguir a esta persona.")
        d = request.get_json(silent=True) or {}
        if "notify" in d:       # v0.12: «¿Quieres que te avisemos de sus ofertas?» (por defecto sí)
            con().execute("UPDATE follows SET notify=? WHERE follower_id=? AND followed_id=?", (1 if d["notify"] else 0, g.uid, uid))
            con().commit()
        if not con().execute("SELECT 1 FROM follows WHERE follower_id=? AND followed_id=?", (g.uid, uid)).fetchone():
            con().execute("INSERT INTO follows(follower_id, followed_id, created, notify) VALUES (?,?,?,?)",
                          (g.uid, uid, time.time(), 0 if d.get("notify") is False else 1))
            service.notify(con(), uid, f"{service.name(con(), g.uid)} empezó a seguirte.")
            con().commit()
        return jsonify(social(uid, g.uid))

    @app.delete("/api/people/<int:uid>/follow")
    @login_required
    def unfollow(uid):
        con().execute("DELETE FROM follows WHERE follower_id=? AND followed_id=?", (g.uid, uid))
        con().commit()
        return jsonify(social(uid, g.uid))

    @app.get("/api/people/<int:uid>/follows")
    @login_required
    def follow_list(uid):
        kind = request.args.get("kind", "followers")
        q = ("SELECT u.id, u.display_name, u.barrio, u.city, u.avatar FROM follows f JOIN users u ON u.id=f.follower_id "
             "WHERE f.followed_id=? AND u.suspended=0 ORDER BY f.created DESC") if kind == "followers" else (
            "SELECT u.id, u.display_name, u.barrio, u.city, u.avatar FROM follows f JOIN users u ON u.id=f.followed_id "
            "WHERE f.follower_id=? AND u.suspended=0 ORDER BY f.created DESC")
        return jsonify([{"id": r["id"], "name": r["display_name"], "place": r["barrio"] or r["city"],
                         "avatar": media_url(r["avatar"])} for r in con().execute(q, (uid,))])

    def save_image(field):
        """Guarda una imagen subida (sin metadatos) y la pasa por el filtro de desnudos."""
        up = request.files.get(field)
        if not up or not up.filename:
            raise service.Forbidden("Falta la imagen.")
        try:
            full, thumb = media.save_photo(up.stream, media_dir)
        except media.BadImage as e:
            raise service.Forbidden(str(e))
        status, _ = image_verdict(full)
        if status == "rechazada":
            media.delete_files(media_dir, full, thumb)
            raise service.Forbidden("Esta imagen no se puede publicar: parece contener desnudos o contenido explícito.")
        return full, thumb

    @app.post("/api/me/image/<which>")
    @login_required
    def set_image(which):
        """Foto de perfil (avatar), portada (cover) o foto de la cara de quien reparte (courier_photo)."""
        if which not in ("avatar", "cover", "courier_photo", "client_photo"):
            return err("No existe.", 404)
        try:
            full, thumb = save_image("image")
        except service.Forbidden as e:
            return err(str(e), 422)
        old = con().execute(f"SELECT {which} FROM users WHERE id=?", (g.uid,)).fetchone()[which]
        # el avatar usa la miniatura cuadrada; la portada, la imagen completa
        keep, drop = (thumb, full) if which in ("avatar", "courier_photo", "client_photo") else (full, thumb)
        media.delete_files(media_dir, drop)
        con().execute(f"UPDATE users SET {which}=? WHERE id=?", (keep, g.uid))
        if which == "cover":      # v0.12.15: una portada nueva empieza centrada
            con().execute("UPDATE users SET cover_pos=50 WHERE id=?", (g.uid,))
        con().commit()
        if old:
            media.delete_files(media_dir, old)
        return jsonify(me_payload(g.uid))

    @app.delete("/api/me/image/<which>")
    @login_required
    def del_image(which):
        if which not in ("avatar", "cover", "courier_photo", "client_photo"):
            return err("No existe.", 404)
        old = con().execute(f"SELECT {which} FROM users WHERE id=?", (g.uid,)).fetchone()[which]
        con().execute(f"UPDATE users SET {which}=NULL WHERE id=?", (g.uid,))
        con().commit()
        if old:
            media.delete_files(media_dir, old)
        return jsonify(me_payload(g.uid))

    @app.post("/api/me/stories")
    @login_required
    def add_story():
        """«Lo que hago»: hasta tres imágenes que se ven como historias."""
        if con().execute("SELECT COUNT(*) n FROM stories WHERE user_id=?", (g.uid,)).fetchone()["n"] >= 3:
            return err("Máximo tres imágenes: borra una para subir otra.")
        caption = (request.form.get("caption") or "").strip()[:140]
        bad = blocked(caption)
        if bad:
            return bad
        try:
            full, thumb = save_image("image")
        except service.Forbidden as e:
            return err(str(e), 422)
        con().execute("INSERT INTO stories(user_id, file, thumb, caption, created) VALUES (?,?,?,?,?)",
                      (g.uid, full, thumb, caption, time.time()))
        con().commit()
        return jsonify(stories_of(g.uid))

    @app.patch("/api/me/stories/<int:sid>")
    @login_required
    def edit_story(sid):
        """v0.12: cambiar el texto de una imagen de «Lo que hago» sin volver a subirla."""
        if not con().execute("SELECT 1 FROM stories WHERE id=? AND user_id=?", (sid, g.uid)).fetchone():
            return err("No existe.", 404)
        caption = ((request.get_json(silent=True) or {}).get("caption") or "").strip()[:140]
        bad = blocked(caption)
        if bad:
            return bad
        con().execute("UPDATE stories SET caption=? WHERE id=?", (caption, sid))
        con().commit()
        return jsonify(stories_of(g.uid))

    @app.delete("/api/me/stories/<int:sid>")
    @login_required
    def del_story(sid):
        r = con().execute("SELECT * FROM stories WHERE id=? AND user_id=?", (sid, g.uid)).fetchone()
        if not r:
            return err("No existe.", 404)
        con().execute("DELETE FROM stories WHERE id=?", (sid,))
        con().commit()
        media.delete_files(media_dir, r["file"], r["thumb"])
        return jsonify(stories_of(g.uid))

    @app.patch("/api/me/notifications")
    @login_required
    def set_notifications():
        """Avisos cuando la otra persona del intercambio acepta: en la app y,
        si se elige, por correo."""
        d = request.get_json(force=True)
        # v0.12: no hay avisos por correo; el correo se usa solo para recuperar la clave
        con().execute("UPDATE users SET notify_accept=?, notify_email=0, notify_asked=1 WHERE id=?",
                      (1 if d.get("notify_accept", True) else 0, g.uid))
        con().commit()
        return jsonify(me_payload(g.uid))

    @app.get("/api/barrios")
    def barrios():
        """Barrios y sectores con dato de plusvalía (para el registro)."""
        b, _, _ = plusvalia.table()
        return jsonify([x["barrio"] for x in b])

    @app.post("/api/feria/<int:oid>/antojo")
    @login_required
    def antojo(oid):
        """«Se me antoja»: convierte una oferta de la feria en un deseo propio.
        No reserva nada: el deseo entra a la próxima ronda y, si hay más
        personas con el mismo antojo, decide el árbitro Lotka-Volterra."""
        o = con().execute("SELECT * FROM listings WHERE id=? AND kind='offer' AND active=1", (oid,)).fetchone()
        if not o or o["user_id"] == g.uid:
            return err("Esa oferta ya no está en la feria.", 404)
        bad = not_banned()
        if bad:
            return bad
        cp = service.can_propose(con(), g.uid)        # v0.12: requisito mínimo
        if not cp["ok"]:
            return jsonify({"error": cp["reason"], "blocked": True}), 403
        # v0.4: para pedir hay que ofrecer algo en ese mismo momento:
        # elegir una oferta propia activa o escribir una nueva.
        d = request.get_json(silent=True) or {}
        mine_id = d.get("offer_id")
        new = d.get("offer") or {}
        dup = con().execute("SELECT 1 FROM listings WHERE user_id=? AND kind='want' AND active=1 AND units_left>0 "
                            "AND title=?", (g.uid, o["title"])).fetchone()
        if dup:
            return err("Ya pediste esto y sigue esperando su lazo.")
        if mine_id:
            if not con().execute("SELECT 1 FROM listings WHERE id=? AND user_id=? AND kind='offer' AND active=1 "
                                 "AND pair_id IS NULL", (int(mine_id), g.uid)).fetchone():
                return err("Esa oferta ya está en par con otro deseo. Para pedir algo nuevo, ofrece algo nuevo.")
        else:
            title = (new.get("title") or "").strip()
            if len(title) < 3:
                return err("Para pedir algo de la feria, escribe qué ofreces tú a la red.", 400)
            if new.get("category") not in CAT_KEYS:
                return err("Elige la categoría de lo que ofreces.")
            mode = new.get("mode") if new.get("mode") in MODES else "presencial"
            bad = blocked(title, new.get("description") or "")
            if bad:
                return bad
            mine_id = con().execute(
                "INSERT INTO listings(user_id, kind, category, title, keywords, description, mode, units, units_left, created)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (g.uid, "offer", new["category"], title[:80], "", (new.get("description") or "")[:500], mode, 1, 1,
                 time.time())).lastrowid
            service.ensure_embedding(con(), con().execute("SELECT * FROM listings WHERE id=?", (mine_id,)).fetchone())
        wid = con().execute(
            "INSERT INTO listings(user_id, kind, category, title, keywords, description, mode, units, units_left, created)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (g.uid, "want", o["category"], o["title"], o["keywords"], "", "presencial", 1, 1, time.time())).lastrowid
        service.ensure_embedding(con(), con().execute("SELECT * FROM listings WHERE id=?", (wid,)).fetchone())
        created = True
        link_pair(int(mine_id), wid)
        con().commit()
        has_offer = con().execute("SELECT COUNT(*) n FROM listings WHERE user_id=? AND kind='offer' AND active=1 "
                                  "AND units_left>0", (g.uid,)).fetchone()["n"] > 0
        return jsonify({"want_id": wid, "created": created, "has_offer": has_offer, "offer_id": int(mine_id)})

    # ------------------------------------------------------------------ fotos
    @app.post("/api/listings/<int:lid>/photos")
    @login_required
    def upload_photo(lid):
        l = con().execute("SELECT * FROM listings WHERE id=? AND user_id=? AND active>=0", (lid, g.uid)).fetchone()
        if not l:
            return err("No existe esa publicación.", 404)
        n = con().execute("SELECT COUNT(*) c FROM photos WHERE listing_id=? AND status<>'rechazada'", (lid,)).fetchone()["c"]
        if n >= cfg.MAX_PHOTOS:
            return err(f"Máximo {cfg.MAX_PHOTOS} fotos por publicación.")
        f = request.files.get("photo")
        if not f:
            return err("Falta la foto.")
        try:
            full, thumb = media.save_photo(f.stream, media_dir)
        except media.BadImage as e:
            return err(str(e))
        status, score = image_verdict(full)
        if status == "rechazada":
            media.delete_files(media_dir, full, thumb)
            return err("Esta foto no se puede publicar: parece contener desnudos o contenido explícito.", 422)
        cur = con().execute("INSERT INTO photos(listing_id, user_id, file, thumb, status, score, created) VALUES (?,?,?,?,?,?,?)",
                            (lid, g.uid, full, thumb, status, score, time.time()))
        if l["kind"] == "offer" and n == 0:     # v0.12.15: la primera foto de una oferta se ve en la Feria
            con().execute("UPDATE listings SET show_photo=1 WHERE id=?", (lid,))
        con().commit()
        return jsonify(photo_payload(con().execute("SELECT * FROM photos WHERE id=?", (cur.lastrowid,)).fetchone()))

    def image_verdict(full):
        """v0.5: toda foto se publica al instante, salvo la que el detector de
        desnudos (NudeNet, libre) marca.  Sin detector instalado, también se
        publica, y la comunidad puede reportarla.  Con AYNI_IMAGE_REVIEW=manual
        se vuelve a la revisión humana previa."""
        if cfg.IMAGE_REVIEW == "manual" and not is_mod(g.uid):
            return "pendiente", None
        score = moderation.classify_image(os.path.join(media_dir, full)) if cfg.IMAGE_REVIEW != "off" else None
        if score is not None and score >= cfg.IMAGE_REJECT:
            return "rechazada", score
        return "aprobada", score

    @app.delete("/api/photos/<int:pid>")
    @login_required
    def delete_photo(pid):
        p = con().execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
        if not p or (p["user_id"] != g.uid and not is_mod(g.uid)):
            return err("No existe.", 404)
        con().execute("UPDATE photos SET status='rechazada' WHERE id=?", (pid,))
        con().commit()
        media.delete_files(media_dir, p["file"], p["thumb"])
        return jsonify({"ok": True})

    @app.get("/media/<path:name>")
    def media_file(name):
        uid = session.get("uid")
        if not uid:
            return err("Inicia sesión.", 401)
        base = os.path.basename(name)
        p = con().execute("SELECT * FROM photos WHERE file=? OR thumb=?", (base, base)).fetchone()
        if not p and (con().execute("SELECT 1 FROM mingas WHERE (poster=? OR poster_thumb=?) AND active=1", (base, base)).fetchone()
                      or con().execute("SELECT 1 FROM users WHERE (avatar=? OR cover=? OR courier_photo=? OR client_photo=?) "
                                                       "AND suspended=0", (base, base, base, base)).fetchone()
                      or con().execute("SELECT 1 FROM stories WHERE file=? OR thumb=?", (base, base)).fetchone()):
            r = send_from_directory(media_dir, base)
            r.headers["Cache-Control"] = "private, max-age=86400"
            r.headers["X-Content-Type-Options"] = "nosniff"
            return r
        if not p:
            # ¿es una foto de prueba de cumplimiento?  Solo la ven su autora y moderación.
            pf = con().execute("SELECT p.user_id FROM proof_files f JOIN proofs p ON p.id=f.proof_id "
                               "WHERE f.file=? OR f.thumb=?", (base, base)).fetchone()
            if not pf or (pf["user_id"] != uid and not is_mod(uid)):
                return err("No existe.", 404)
            r = send_from_directory(media_dir, base)
            r.headers["Cache-Control"] = "private, max-age=3600"
            r.headers["X-Content-Type-Options"] = "nosniff"
            return r
        if p["status"] == "rechazada":
            return err("No existe.", 404)
        if p["status"] != "aprobada" and p["user_id"] != uid and not is_mod(uid):
            return err("Foto en revisión.", 403)
        r = send_from_directory(media_dir, base)
        r.headers["Cache-Control"] = "private, max-age=86400"
        r.headers["X-Content-Type-Options"] = "nosniff"
        return r

    # ------------------------------------------- vista previa semántica
    @app.post("/api/preview")
    @login_required
    def preview():
        """Mientras alguien escribe: ¿está permitido? ¿qué publicaciones de la red coinciden ya?"""
        d = request.get_json(force=True)
        kind = d.get("kind")
        title, kw, desc = (d.get("title") or ""), (d.get("keywords") or ""), (d.get("description") or "")
        v = moderation.check_text(title, kw, desc)
        if v:
            return jsonify({"violation": v.message, "matches": []})
        if len(title.strip()) < 3 or kind not in ("offer", "want"):
            return jsonify({"violation": None, "matches": []})
        me_city = con().execute("SELECT city FROM users WHERE id=?", (g.uid,)).fetchone()["city"]
        other = "want" if kind == "offer" else "offer"
        rows = con().execute(
            "SELECT l.*, u.city FROM listings l JOIN users u ON u.id=l.user_id "
            "WHERE l.kind=? AND l.active=1 AND l.units_left>0 AND l.user_id<>? AND u.suspended=0", (other, g.uid)).fetchall()
        from .engine.matching import Offer, Want, compatible
        mine_offer = Offer(0, g.uid, d.get("category"), title, kw, desc, d.get("mode") or "presencial", me_city)
        mine_want = Want(0, g.uid, d.get("category"), title, kw, me_city)
        out = []
        for r in rows:
            if kind == "offer":
                w = Want(r["id"], r["user_id"], r["category"], r["title"], r["keywords"], r["city"])
                sc = compatible(mine_offer, w)
                why = semantic.explain(w.text(), mine_offer.text())
            else:
                o = Offer(r["id"], r["user_id"], r["category"], r["title"], service.match_keywords(r), r["description"],
                          r["mode"], r["city"], hueca=bool(r["hueca"]))
                sc = compatible(o, mine_want)
                why = semantic.explain(mine_want.text(), o.text())
            if sc:
                out.append({"title": r["title"], "category": r["category"], "city": r["city"],
                            "score": round(sc, 2), "why": [f"{a}: {b}" for a, b in why][:3]})
        out.sort(key=lambda x: -x["score"])
        return jsonify({"violation": None, "matches": out[:5], "total": len(out)})

    # --------------------------------------------------------------- reportes
    REPORT_REASONS = {"ilegal", "sexual", "ofensivo", "fraude", "acoso", "otro"}

    @app.post("/api/reports")
    @login_required
    def report():
        d = request.get_json(force=True)
        kind, target = d.get("kind"), int(d.get("target_id") or 0)
        reason = d.get("reason") if d.get("reason") in REPORT_REASONS else "otro"
        if kind not in ("listing", "photo", "message", "user", "minga", "dm") or not target:
            return err("Reporte inválido.")
        con().execute("INSERT INTO reports(reporter_id, kind, target_id, reason, detail, created) VALUES (?,?,?,?,?,?)",
                      (g.uid, kind, target, reason, (d.get("detail") or "")[:500], time.time()))
        for m in con().execute("SELECT id FROM users WHERE (is_admin=1 OR is_mod=1) AND id<>?", (g.uid,)).fetchall():
            service.notify(con(), m["id"], "Hay un reporte nuevo para revisar en Moderación.")
        con().commit()
        return jsonify({"ok": True})

    # --------------------------------------------------------------- mensajes
    # Un solo lugar para conversar: las de cada intercambio (entre quien da y
    # quien recibe), las de cada minga (chat grupal) y las directas con alguien.
    def mark_read(thread, last_id):
        con().execute("INSERT INTO thread_reads(user_id, thread, last_id) VALUES (?,?,?) "
                      "ON CONFLICT(user_id, thread) DO UPDATE SET last_id=MAX(last_id, excluded.last_id)",
                      (g.uid, thread, last_id or 0))
        con().commit()

    def read_upto(thread):
        r = con().execute("SELECT last_id FROM thread_reads WHERE user_id=? AND thread=?", (g.uid, thread)).fetchone()
        return r["last_id"] if r else 0

    def minor_id(uid):
        u = con().execute("SELECT birth_year FROM users WHERE id=?", (uid,)).fetchone()
        return bool(u and u["birth_year"] and u["birth_year"] > datetime.date.today().year - 18)

    @app.get("/api/inbox")
    @login_required
    def inbox():
        c, uid, out = con(), g.uid, []
        # intercambios: cada entrega en la que participo, de lazos acordados o completados
        for e in c.execute(
                "SELECT e.id, e.giver_id, e.receiver_id, o.title FROM edges e JOIN loops l ON l.id=e.loop_id "
                "JOIN listings o ON o.id=e.offer_id WHERE (e.giver_id=? OR e.receiver_id=?) "
                "AND l.status IN ('acordado','completado')", (uid, uid)).fetchall():
            other = e["receiver_id"] if e["giver_id"] == uid else e["giver_id"]
            last = c.execute("SELECT id, body, created, user_id FROM messages WHERE edge_id=? AND hidden=0 ORDER BY id DESC "
                             "LIMIT 1", (e["id"],)).fetchone()
            unread = c.execute("SELECT COUNT(*) n FROM messages WHERE edge_id=? AND user_id<>? AND hidden=0 AND id>?",
                               (e["id"], uid, read_upto(f"e:{e['id']}"))).fetchone()["n"]
            u = c.execute("SELECT display_name, avatar FROM users WHERE id=?", (other,)).fetchone()
            out.append({"type": "lazo", "id": e["id"], "title": u["display_name"], "subtitle": e["title"],
                        "with": {"id": other, "name": u["display_name"], "avatar": media_url(u["avatar"])},
                        "last": last["body"] if last else "", "when": last["created"] if last else 0, "unread": unread})
        # mingas en las que estoy (propuestas)
        for m in c.execute("SELECT m.* FROM mingas m JOIN minga_members mm ON mm.minga_id=m.id WHERE mm.user_id=? "
                           "AND m.active=1 AND m.kind='propuesta'", (uid,)).fetchall():
            last = c.execute("SELECT mm.id, mm.body, mm.created, u.display_name FROM minga_messages mm JOIN users u "
                             "ON u.id=mm.user_id WHERE minga_id=? AND hidden=0 ORDER BY mm.id DESC LIMIT 1", (m["id"],)).fetchone()
            unread = c.execute("SELECT COUNT(*) n FROM minga_messages WHERE minga_id=? AND user_id<>? AND hidden=0 AND id>?",
                               (m["id"], uid, read_upto(f"m:{m['id']}"))).fetchone()["n"]
            out.append({"type": "minga", "id": m["id"], "title": m["title"], "subtitle": "Chat grupal de la minga",
                        "poster": media_url(m["poster_thumb"]),
                        "last": f"{last['display_name']}: {last['body']}" if last else "", "when": last["created"] if last else m["created"],
                        "unread": unread})
        # directos
        for r in c.execute("SELECT CASE WHEN from_id=? THEN to_id ELSE from_id END other, MAX(id) last_id FROM dms "
                           "WHERE (from_id=? OR to_id=?) AND hidden=0 GROUP BY other", (uid, uid, uid)).fetchall():
            if is_blocked(g.uid, r["other"]):
                continue                     # con quien hay bloqueo no aparece en Mensajes
            last = c.execute("SELECT * FROM dms WHERE id=?", (r["last_id"],)).fetchone()
            u = c.execute("SELECT display_name, avatar FROM users WHERE id=?", (r["other"],)).fetchone()
            unread = c.execute("SELECT COUNT(*) n FROM dms WHERE from_id=? AND to_id=? AND hidden=0 AND id>?",
                               (r["other"], uid, read_upto(f"p:{r['other']}"))).fetchone()["n"]
            out.append({"type": "persona", "id": r["other"], "title": u["display_name"], "subtitle": "Mensaje directo",
                        "with": {"id": r["other"], "name": u["display_name"], "avatar": media_url(u["avatar"])},
                        "last": last["body"], "when": last["created"], "unread": unread})
        # v0.12: chats grupales de deliveries (quien pide, quien entrega y quien recibe)
        for d in c.execute("SELECT DISTINCT d.* FROM deliveries d JOIN delivery_msgs m ON m.delivery_id=d.id WHERE "
                           "d.requester_id=? OR d.sender_id=? OR d.receiver_id=? OR "
                           "(d.edge_id IS NOT NULL AND (d.origin_id=? OR d.dest_id=?))", (uid,) * 5).fetchall():
            last = c.execute("SELECT m.*, u.display_name FROM delivery_msgs m JOIN users u ON u.id=m.user_id "
                             "WHERE delivery_id=? ORDER BY m.id DESC LIMIT 1", (d["id"],)).fetchone()
            unread = c.execute("SELECT COUNT(*) n FROM delivery_msgs WHERE delivery_id=? AND user_id<>? AND id>?",
                               (d["id"], uid, read_upto(f"d:{d['id']}"))).fetchone()["n"]
            out.append({"type": "envio", "id": d["id"], "title": f"Delivery: {d['item']}", "subtitle": "Chat del delivery",
                        "last": f"{last['display_name']}: {last['body']}", "when": last["created"], "unread": unread})
        # v0.12: la conversación con Moderación de Ayni
        last = c.execute("SELECT * FROM mod_msgs WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
        if last:
            out.append({"type": "moderacion", "id": 0, "title": "Moderación de Ayni", "subtitle": "Solo la ve Moderación",
                        "last": last["body"], "when": last["created"], "unread": mod_unread(uid)})
        out.sort(key=lambda t: -t["when"])
        return jsonify(out)

    def dm_check(other):
        if other == g.uid or is_blocked(g.uid, other) or not con().execute("SELECT 1 FROM users WHERE id=? AND suspended=0", (other,)).fetchone():
            raise service.Forbidden("No puedes escribirle a esta persona.")
        if minor_id(g.uid) or minor_id(other):
            raise service.Forbidden("Por seguridad, los mensajes directos no están disponibles con menores de 18 años. "
                                    "Pueden conversar dentro de un intercambio o de una minga.")

    @app.get("/api/people/<int:other>/messages")
    @login_required
    def dm_list(other):
        dm_check(other)
        rows = con().execute("SELECT d.*, u.display_name FROM dms d JOIN users u ON u.id=d.from_id WHERE hidden=0 AND "
                             "((from_id=? AND to_id=?) OR (from_id=? AND to_id=?)) ORDER BY d.id DESC LIMIT 200",
                             (g.uid, other, other, g.uid)).fetchall()
        if rows:
            mark_read(f"p:{other}", rows[0]["id"])
        return jsonify([{"id": r["id"], "user_id": r["from_id"], "name": r["display_name"], "body": r["body"],
                         "created": r["created"], "mine": r["from_id"] == g.uid} for r in reversed(rows)])

    @app.post("/api/people/<int:other>/messages")
    @login_required
    def dm_send(other):
        dm_check(other)
        body = ((request.get_json(force=True) or {}).get("body") or "").strip()[:1000]
        if not body:
            return err("Mensaje vacío.")
        bad = blocked(body)
        if bad:
            return bad
        con().execute("INSERT INTO dms(from_id, to_id, body, created) VALUES (?,?,?,?)", (g.uid, other, body, time.time()))
        service.notify(con(), other, f"Mensaje de {service.name(con(), g.uid)}: {body[:70]}")
        con().commit()
        return jsonify({"ok": True})

    # ------------------------------------------------------------------ Minga
    # Actividades colectivas que sostienen la comunidad: mingas con pico y pala,
    # ferias, conversatorios, charlas, eventos culturales, fiestas, deporte.
    # «Propuesta»: alguien convoca y la gente se apunta hasta una fecha límite;
    # todas las personas apuntadas comparten un chat grupal para organizarse.
    # «Difusión»: se da a conocer algo que ya existe; también se puede ir y conversar.
    MINGA_TYPES = {"minga": "Minga", "feria": "Feria", "charla": "Charla o conversatorio", "cultural": "Cultura",
                   "fiesta": "Fiesta", "deporte": "Deporte", "otro": "Otro"}

    def minga_payload(m, uid):
        c = con()
        joined = bool(c.execute("SELECT 1 FROM minga_members WHERE minga_id=? AND user_id=?", (m["id"], uid)).fetchone())
        n = c.execute("SELECT COUNT(*) n FROM minga_members WHERE minga_id=?", (m["id"],)).fetchone()["n"]
        now = time.time()
        return {"id": m["id"], "kind": m["kind"], "type": m["type"], "type_label": MINGA_TYPES.get(m["type"], "Otro"),
                "title": m["title"], "objective": m["objective"], "place": m["place"], "lat": m["lat"], "lng": m["lng"],
                "online": bool(m["online"]),
                # el enlace de una propuesta lo ven quienes se apuntan; el de una difusión, todas las personas
                "link": m["link"] if (m["kind"] == "difusion" or joined or m["user_id"] == uid) else None,
                "has_link": bool(m["link"]), "edited": m["edited"],
                "starts": m["starts"], "audience": m["audience"], "join_until": m["join_until"],
                "poster": f"/media/{m['poster']}" if m["poster"] else None,
                "poster_thumb": f"/media/{m['poster_thumb']}" if m["poster_thumb"] else None,
                "author": {"id": m["user_id"], "name": service.name(c, m["user_id"])},
                "count": n, "joined": joined, "mine": m["user_id"] == uid,
                "open": m["kind"] == "propuesta" and now < m["join_until"] and now < m["starts"],
                "can_chat": m["kind"] == "propuesta" and (joined or m["user_id"] == uid)}

    def parse_when(v):
        """Acepta un número (epoch) o una fecha «AAAA-MM-DDTHH:MM» en la hora local de la red."""
        if v in (None, ""):
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            pass
        try:
            dt = datetime.datetime.fromisoformat(str(v))
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=cfg.TZ_OFFSET_HOURS)))
        return dt.timestamp()

    @app.get("/api/mingas")
    @login_required
    def mingas_list():
        now = time.time()
        offset = max(0, int(request.args.get("offset", 0)))
        limit = max(1, min(40, int(request.args.get("limit", 20))))
        rows = con().execute(
            "SELECT m.* FROM mingas m JOIN users u ON u.id=m.user_id WHERE m.active=1 AND u.suspended=0 "
            "AND m.starts > ? ORDER BY m.starts LIMIT ? OFFSET ?", (now - 6 * 3600, limit, offset)).fetchall()
        total = con().execute("SELECT COUNT(*) n FROM mingas WHERE active=1 AND starts > ?", (now - 6 * 3600,)).fetchone()["n"]
        return jsonify({"items": [minga_payload(m, g.uid) for m in rows], "total": total, "offset": offset,
                        "types": MINGA_TYPES})

    @app.get("/api/mingas/<int:mid>")
    @login_required
    def minga_one(mid):
        m = con().execute("SELECT * FROM mingas WHERE id=? AND active=1", (mid,)).fetchone()
        if not m:
            return err("Esa actividad ya no está.", 404)
        out = minga_payload(m, g.uid)
        if out["can_chat"]:
            out["members"] = [{"id": r["id"], "name": r["display_name"]} for r in con().execute(
                "SELECT u.id, u.display_name FROM minga_members mm JOIN users u ON u.id=mm.user_id "
                "WHERE mm.minga_id=? ORDER BY mm.created", (mid,))]
        return jsonify(out)

    def minga_fields(f, kind, editing=None):
        """Valida el formulario de una actividad (al crearla y al editarla).
        v0.12: puede ser en línea: entonces no lleva lugar ni mapa, y puede llevar el enlace."""
        typ = f.get("type") if f.get("type") in MINGA_TYPES else "otro"
        title = (f.get("title") or "").strip()[:90]
        objective = (f.get("objective") or "").strip()[:800]
        online = f.get("online") in ("1", "true", "on")
        place = "En línea" if online else (f.get("place") or "").strip()[:160]
        link = (f.get("link") or "").strip()[:300] if online else ""
        audience = (f.get("audience") or "").strip()[:240]
        if len(title) < 4:
            return None, err("Ponle un nombre a la actividad.")
        if len(objective) < 10:
            return None, err("Cuenta el objetivo de la reunión: qué se va a hacer y para qué.")
        if not online and len(place) < 3:
            return None, err("Escribe el lugar, o marca que es en línea.")
        if link and not re.match(r"^https?://[^\s]+\.[^\s]+$", link):
            return None, err("El enlace de la reunión debe empezar con https:// (por ejemplo, el de Jitsi, Zoom o Meet).")
        if kind == "propuesta" and len(audience) < 3:
            return None, err("Cuenta a qué personas les podría interesar.")
        starts, until = parse_when(f.get("starts")), parse_when(f.get("join_until"))
        now = time.time()
        if not starts or starts < now:
            return None, err("La fecha y hora deben ser futuras.")
        if not until or kind == "difusion":
            until = starts
        if until <= now or until > starts:
            return None, err("El plazo para apuntarse debe terminar antes de que empiece la actividad.")
        bad = blocked(title, objective, place, audience)
        if bad:
            return None, bad
        lat = lng = None
        if not online:
            try:
                lat, lng = float(f.get("lat")), float(f.get("lng"))
                if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                    lat = lng = None
            except (TypeError, ValueError):
                lat = lng = None
            if lat is None and editing is not None and editing["place"] == place and not editing["online"]:
                lat, lng = editing["lat"], editing["lng"]          # mismo lugar: se conserva el punto del mapa
        return {"type": typ, "title": title, "objective": objective, "place": place, "lat": lat, "lng": lng,
                "starts": starts, "audience": audience, "join_until": until, "online": int(online),
                "link": link or None}, None

    def minga_poster():
        up = request.files.get("poster")
        if not (up and up.filename):
            return None, None, None
        try:
            poster, thumb = media.save_photo(up.stream, media_dir)
        except media.BadImage as e:
            return None, None, err(str(e))
        status, _ = image_verdict(poster)
        if status == "rechazada":
            media.delete_files(media_dir, poster, thumb)
            return None, None, err("Este afiche no se puede publicar: parece contener desnudos o contenido explícito.", 422)
        return poster, thumb, None

    @app.post("/api/mingas")
    @login_required
    def minga_create():
        bad = not_banned()
        if bad:
            return bad
        f = request.form
        kind = f.get("kind") if f.get("kind") in ("propuesta", "difusion") else "propuesta"
        v, bad = minga_fields(f, kind)
        if bad:
            return bad
        now = time.time()
        dup = con().execute("SELECT * FROM mingas WHERE user_id=? AND title=? AND ABS(starts-?)<60 AND active=1 AND created>?",
                            (g.uid, v["title"], v["starts"], now - 600)).fetchone()
        if dup:                         # doble toque o reintento: no se duplica la actividad
            return jsonify(minga_payload(dup, g.uid))
        poster, thumb, bad = minga_poster()
        if bad:
            return bad
        mid = con().execute(
            "INSERT INTO mingas(user_id, kind, type, title, objective, place, lat, lng, starts, audience, join_until, "
            "poster, poster_thumb, created, online, link) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (g.uid, kind, v["type"], v["title"], v["objective"], v["place"], v["lat"], v["lng"], v["starts"], v["audience"],
             v["join_until"], poster, thumb, now, v["online"], v["link"])).lastrowid
        if kind == "propuesta":          # quien convoca abre el chat grupal; quien difunde, no
            con().execute("INSERT INTO minga_members(minga_id, user_id, created) VALUES (?,?,?)", (mid, g.uid, now))
        con().commit()
        return jsonify(minga_payload(con().execute("SELECT * FROM mingas WHERE id=?", (mid,)).fetchone(), g.uid))

    @app.post("/api/mingas/<int:mid>/edit")
    @login_required
    def minga_edit(mid):
        """v0.12: quien propuso o difundió una actividad puede corregirla sin borrarla.
        Si cambia la fecha, el lugar o el enlace, se avisa a quienes se apuntaron."""
        m = con().execute("SELECT * FROM mingas WHERE id=? AND active=1", (mid,)).fetchone()
        if not m or m["user_id"] != g.uid:
            return err("Solo quien publicó la actividad puede editarla.", 403)
        f = request.form
        v, bad = minga_fields(f, m["kind"], editing=m)
        if bad:
            return bad
        poster, thumb, bad = minga_poster()
        if bad:
            return bad
        old_files = []
        if poster or f.get("remove_poster") == "1":
            old_files = [m["poster"], m["poster_thumb"]]
        else:
            poster, thumb = m["poster"], m["poster_thumb"]
        con().execute("UPDATE mingas SET type=?, title=?, objective=?, place=?, lat=?, lng=?, starts=?, audience=?, "
                      "join_until=?, online=?, link=?, poster=?, poster_thumb=?, edited=? WHERE id=?",
                      (v["type"], v["title"], v["objective"], v["place"], v["lat"], v["lng"], v["starts"], v["audience"],
                       v["join_until"], v["online"], v["link"], poster, thumb, time.time(), mid))
        changed = (abs((m["starts"] or 0) - v["starts"]) >= 60 or m["place"] != v["place"]
                   or (m["link"] or "") != (v["link"] or "") or bool(m["online"]) != bool(v["online"]))
        if changed:
            for r in con().execute("SELECT user_id FROM minga_members WHERE minga_id=? AND user_id<>?", (mid, g.uid)):
                service.notify(con(), r["user_id"], f"✏️ La actividad «{v['title']}» cambió: revisa la fecha, el lugar o el enlace.")
        con().commit()
        for fn in old_files:
            if fn:
                media.delete_files(media_dir, fn)
        return jsonify(minga_payload(con().execute("SELECT * FROM mingas WHERE id=?", (mid,)).fetchone(), g.uid))

    @app.post("/api/mingas/<int:mid>/join")
    @login_required
    def minga_join(mid):
        m = con().execute("SELECT * FROM mingas WHERE id=? AND active=1", (mid,)).fetchone()
        if not m:
            return err("Esa actividad ya no está.", 404)
        if m["kind"] != "propuesta":
            return err("Esta actividad solo se difunde: no tiene lista ni chat. Mira el afiche para saber cómo llegar.")
        if time.time() >= m["join_until"]:
            return err("Ya se cerró el plazo para apuntarse.")
        bad = not_banned()
        if bad:
            return bad
        if not con().execute("SELECT 1 FROM minga_members WHERE minga_id=? AND user_id=?", (mid, g.uid)).fetchone():
            con().execute("INSERT INTO minga_members(minga_id, user_id, created) VALUES (?,?,?)", (mid, g.uid, time.time()))
            if m["user_id"] != g.uid:
                service.notify(con(), m["user_id"], f"{service.name(con(), g.uid)} se apuntó a «{m['title']}».")
            con().commit()
        return jsonify(minga_payload(m, g.uid))

    @app.delete("/api/mingas/<int:mid>/join")
    @login_required
    def minga_leave(mid):
        m = con().execute("SELECT * FROM mingas WHERE id=?", (mid,)).fetchone()
        if not m or m["user_id"] == g.uid:
            return err("Quien convoca no puede salirse; puede retirar la actividad.")
        con().execute("DELETE FROM minga_members WHERE minga_id=? AND user_id=?", (mid, g.uid))
        con().commit()
        return jsonify(minga_payload(m, g.uid))

    @app.delete("/api/mingas/<int:mid>")
    @login_required
    def minga_delete(mid):
        m = con().execute("SELECT * FROM mingas WHERE id=?", (mid,)).fetchone()
        if not m or (m["user_id"] != g.uid and not is_mod(g.uid)):
            return err("No existe.", 404)
        con().execute("UPDATE mingas SET active=0 WHERE id=?", (mid,))
        for r in con().execute("SELECT user_id FROM minga_members WHERE minga_id=? AND user_id<>?", (mid, m["user_id"])).fetchall():
            service.notify(con(), r["user_id"], f"Se retiró la actividad «{m['title']}».")
        con().commit()
        return jsonify({"ok": True})

    def minga_member(mid):
        m = con().execute("SELECT * FROM mingas WHERE id=? AND active=1", (mid,)).fetchone()
        if not m:
            raise service.Forbidden("Esa actividad ya no está.")
        if m["kind"] != "propuesta":
            raise service.Forbidden("Las difusiones no tienen chat grupal.")
        if m["user_id"] != g.uid and not con().execute(
                "SELECT 1 FROM minga_members WHERE minga_id=? AND user_id=?", (mid, g.uid)).fetchone():
            raise service.Forbidden("El chat es para las personas que se apuntaron.")
        return m

    @app.get("/api/mingas/<int:mid>/messages")
    @login_required
    def minga_messages(mid):
        minga_member(mid)
        rows = con().execute("SELECT mm.*, u.display_name FROM minga_messages mm JOIN users u ON u.id=mm.user_id "
                             "WHERE mm.minga_id=? AND mm.hidden=0 ORDER BY mm.id DESC LIMIT 200", (mid,)).fetchall()
        if rows:
            mark_read(f"m:{mid}", rows[0]["id"])
        return jsonify([{"id": r["id"], "user_id": r["user_id"], "name": r["display_name"], "body": r["body"],
                         "created": r["created"]} for r in reversed(rows)])

    @app.post("/api/mingas/<int:mid>/messages")
    @login_required
    def minga_post(mid):
        m = minga_member(mid)
        body = ((request.get_json(force=True) or {}).get("body") or "").strip()[:1000]
        if not body:
            return err("Mensaje vacío.")
        bad = blocked(body)
        if bad:
            return bad
        con().execute("INSERT INTO minga_messages(minga_id, user_id, body, created) VALUES (?,?,?,?)",
                      (mid, g.uid, body, time.time()))
        who = service.name(con(), g.uid)
        for r in con().execute("SELECT user_id FROM minga_members WHERE minga_id=? AND user_id<>?", (mid, g.uid)).fetchall():
            service.notify(con(), r["user_id"], f"{m['title']} · {who}: {body[:70]}")
        con().commit()
        return jsonify({"ok": True})


    # ------------------------------------------------------------- moderación
    def report_context(r):
        c = con()
        ctx = {"id": r["id"], "kind": r["kind"], "reason": r["reason"], "detail": r["detail"], "created": r["created"],
               "reporter": service.name(c, r["reporter_id"])}
        if r["kind"] == "listing":
            l = c.execute("SELECT l.*, u.display_name, u.username FROM listings l JOIN users u ON u.id=l.user_id WHERE l.id=?",
                          (r["target_id"],)).fetchone()
            if l:
                ctx.update(text=l["title"] + (f" — {l['description']}" if l["description"] else ""),
                           author=l["display_name"], author_id=l["user_id"],
                           photos=[photo_payload(p) for p in c.execute("SELECT * FROM photos WHERE listing_id=? AND status<>'rechazada'", (l["id"],))])
        elif r["kind"] == "photo":
            p = c.execute("SELECT * FROM photos WHERE id=?", (r["target_id"],)).fetchone()
            if p:
                ctx.update(photos=[photo_payload(p)], author=service.name(c, p["user_id"]), author_id=p["user_id"])
        elif r["kind"] == "message":
            m = c.execute("SELECT * FROM messages WHERE id=?", (r["target_id"],)).fetchone()
            if m:
                ctx.update(text=m["body"], author=service.name(c, m["user_id"]), author_id=m["user_id"])
        elif r["kind"] == "minga":
            m = c.execute("SELECT * FROM mingas WHERE id=?", (r["target_id"],)).fetchone()
            if m:
                ctx.update(text=m["title"] + " — " + m["objective"], author=service.name(c, m["user_id"]), author_id=m["user_id"],
                           photos=[{"id": 0, "url": f"/media/{m['poster']}", "thumb": f"/media/{m['poster_thumb']}",
                                    "status": "aprobada"}] if m["poster"] else [])
        elif r["kind"] == "user":
            u = c.execute("SELECT * FROM users WHERE id=?", (r["target_id"],)).fetchone()
            if u:
                ctx.update(text=u["bio"], author=u["display_name"], author_id=u["id"])
        return ctx

    @app.get("/api/mod/queue")
    @login_required
    @mod_required
    def mod_queue():
        photos = []
        for p in con().execute("SELECT p.*, l.title, u.display_name FROM photos p JOIN listings l ON l.id=p.listing_id "
                               "JOIN users u ON u.id=p.user_id WHERE p.status='pendiente' ORDER BY p.id LIMIT 60"):
            d = photo_payload(p)
            d.update(listing=p["title"], author=p["display_name"], score=p["score"])
            photos.append(d)
        reports = [report_context(r) for r in con().execute(
            "SELECT * FROM reports WHERE status='abierto' ORDER BY id LIMIT 60").fetchall()]
        mods = [dict(r) for r in con().execute(
            "SELECT username, display_name, is_admin FROM users WHERE is_admin=1 OR is_mod=1 ORDER BY username")]
        proofs = []
        for pr in con().execute("SELECT p.*, u.display_name, u.strikes, u.sanction_level FROM proofs p "
                                "JOIN users u ON u.id=p.user_id WHERE p.status='pendiente' ORDER BY p.id LIMIT 60").fetchall():
            files = [{"url": f"/media/{f['file']}", "thumb": f"/media/{f['thumb']}", "status": "aprobada"}
                     for f in con().execute("SELECT * FROM proof_files WHERE proof_id=?", (pr["id"],))]
            item = None
            if pr["edge_id"]:
                e = con().execute("SELECT e.*, l.title FROM edges e JOIN listings l ON l.id=e.offer_id WHERE e.id=?",
                                  (pr["edge_id"],)).fetchone()
                if e:
                    item = f"«{e['title']}» para {service.name(con(), e['receiver_id'])}"
            elif pr["delivery_id"]:
                dd = con().execute("SELECT * FROM deliveries WHERE id=?", (pr["delivery_id"],)).fetchone()
                if dd:
                    item = f"Delivery «{dd['item']}» para {service.name(con(), dd['requester_id'])}"
            proofs.append({"id": pr["id"], "kind": pr["kind"], "author": pr["display_name"], "explanation": pr["explanation"],
                           "created": pr["created"], "files": files, "item": item, "sanction_level": pr["sanction_level"]})
        return jsonify({"photos": photos, "reports": reports, "moderators": mods, "proofs": proofs,
                        "classifier": moderation.classifier_available(), "review_mode": cfg.IMAGE_REVIEW})

    @app.post("/api/mod/proofs/<int:pid>")
    @login_required
    @mod_required
    def mod_proof(pid):
        service.review_proof(con(), pid, g.uid, bool(request.get_json(force=True).get("accept")))
        return jsonify({"ok": True})

    @app.post("/api/mod/photos/<int:pid>")
    @login_required
    @mod_required
    def mod_photo(pid):
        p = con().execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
        if not p:
            return err("No existe.", 404)
        ok = bool(request.get_json(force=True).get("approve"))
        con().execute("UPDATE photos SET status=?, reviewed_by=? WHERE id=?", ("aprobada" if ok else "rechazada", g.uid, pid))
        if not ok:
            media.delete_files(media_dir, p["file"], p["thumb"])
            service.notify(con(), p["user_id"], "Una de tus fotos no fue aprobada porque no cumple las normas de la comunidad.")
        con().commit()
        return jsonify({"ok": True})

    @app.post("/api/mod/reports/<int:rid>")
    @login_required
    @mod_required
    def mod_report(rid):
        r = con().execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
        if not r:
            return err("No existe.", 404)
        action = request.get_json(force=True).get("action")
        c = con()
        author = report_context(r).get("author_id")
        if action == "descartar":
            c.execute("UPDATE reports SET status='descartado', resolved_by=? WHERE id=?", (g.uid, rid))
        elif action in ("ocultar", "suspender"):
            if r["kind"] == "listing":
                c.execute("UPDATE listings SET active=-2 WHERE id=?", (r["target_id"],))   # -2 = retirada por moderación
            elif r["kind"] == "minga":
                c.execute("UPDATE mingas SET active=0 WHERE id=?", (r["target_id"],))
            elif r["kind"] == "photo":
                p = c.execute("SELECT * FROM photos WHERE id=?", (r["target_id"],)).fetchone()
                if p:
                    c.execute("UPDATE photos SET status='rechazada' WHERE id=?", (p["id"],))
                    media.delete_files(media_dir, p["file"], p["thumb"])
            elif r["kind"] == "message":
                c.execute("UPDATE messages SET hidden=1 WHERE id=?", (r["target_id"],))
            if action == "suspender" and author and author != g.uid:
                c.execute("UPDATE users SET suspended=1 WHERE id=? AND is_admin=0", (author,))
                c.execute("UPDATE listings SET active=0 WHERE user_id=? AND active=1", (author,))
            elif author:
                service.notify(c, author, "Retiramos un contenido tuyo porque no cumple las normas de la comunidad.")
            c.execute("UPDATE reports SET status='resuelto', resolved_by=? WHERE id=?", (g.uid, rid))
        else:
            return err("Acción inválida.")
        c.commit()
        return jsonify({"ok": True})

    @app.post("/api/mod/moderators")
    @login_required
    def set_moderator():
        me_row = con().execute("SELECT is_admin FROM users WHERE id=?", (g.uid,)).fetchone()
        if not me_row["is_admin"]:
            return err("Solo administración.", 403)
        d = request.get_json(force=True)
        u = (d.get("username") or "").strip().lower()
        if not con().execute("SELECT 1 FROM users WHERE username=?", (u,)).fetchone():
            return err("No existe ese usuario.", 404)
        con().execute("UPDATE users SET is_mod=? WHERE username=?", (1 if d.get("on", True) else 0, u))
        con().commit()
        return jsonify({"ok": True})

    # ------------------------------------------------------- rondas automáticas
    if cfg.SCHEDULER and not app.config.get("TESTING"):
        def loop_forever():
            c = db.connect(cfg.DATABASE)
            while True:
                time.sleep(max(1, state["last_round"] + cfg.ROUND_SECONDS - time.time()))
                try:
                    service.run_round(c, cfg)
                except Exception as e:  # nunca matar el hilo
                    app.logger.exception("ronda fallida: %s", e)
                state["last_round"] = time.time()

        threading.Thread(target=loop_forever, daemon=True, name="ayni-rounds").start()

    return app


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Servidor Ayni")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    a = ap.parse_args()
    app = create_app()
    try:
        from waitress import serve  # servidor de producción si está instalado
        serve(app, host=a.host, port=a.port, threads=8)
    except ImportError:
        app.run(host=a.host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
