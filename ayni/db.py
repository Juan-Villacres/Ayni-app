"""Persistencia en SQLite (biblioteca estándar).  Para miles de personas
simultáneas basta con cambiar a PostgreSQL; el esquema es SQL estándar."""
import sqlite3
import threading
import time

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  username TEXT UNIQUE NOT NULL,
  display_name TEXT NOT NULL,
  pw_hash TEXT NOT NULL,
  city TEXT NOT NULL DEFAULT '',
  bio TEXT NOT NULL DEFAULT '',
  capacity REAL NOT NULL,
  bonus REAL NOT NULL DEFAULT 0,
  rating_sum INTEGER NOT NULL DEFAULT 0,
  rating_n INTEGER NOT NULL DEFAULT 0,
  is_admin INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS listings (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL CHECK (kind IN ('offer','want')),
  category TEXT NOT NULL,
  title TEXT NOT NULL,
  keywords TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  mode TEXT NOT NULL DEFAULT 'presencial',
  units INTEGER NOT NULL DEFAULT 1,
  units_left INTEGER NOT NULL DEFAULT 1,
  active INTEGER NOT NULL DEFAULT 1,
  created REAL NOT NULL
);

-- Un "lazo" (ciclo de intercambio) o una "entrega directa"
CREATE TABLE IF NOT EXISTS loops (
  id INTEGER PRIMARY KEY,
  round_id INTEGER,
  kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'propuesto',  -- propuesto|acordado|completado|rechazado|expirado
  created REAL NOT NULL,
  expires REAL NOT NULL,
  closed REAL
);

CREATE TABLE IF NOT EXISTS loop_members (
  loop_id INTEGER NOT NULL REFERENCES loops(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  accepted INTEGER,            -- NULL pendiente, 1 sí, 0 no
  PRIMARY KEY (loop_id, user_id)
);

CREATE TABLE IF NOT EXISTS edges (
  id INTEGER PRIMARY KEY,
  loop_id INTEGER NOT NULL REFERENCES loops(id),
  giver_id INTEGER NOT NULL REFERENCES users(id),
  receiver_id INTEGER NOT NULL REFERENCES users(id),
  offer_id INTEGER NOT NULL REFERENCES listings(id),
  want_id INTEGER NOT NULL REFERENCES listings(id),
  lv_rank INTEGER NOT NULL DEFAULT 0,
  delivered REAL,
  received REAL,
  rating INTEGER,
  thanks TEXT,
  wait_give REAL,            -- segundos desde que se publicó la oferta hasta el aviso
  wait_receive REAL          -- segundos desde que se publicó el deseo hasta el aviso
);

-- v0.12.14: vectores de textos sueltos (platos de una hueca, opciones de un deseo)
CREATE TABLE IF NOT EXISTS text_vecs (
  text TEXT NOT NULL,
  model TEXT NOT NULL,
  vec BLOB,
  PRIMARY KEY (text, model)
);

-- v0.13: dos personas que no se juntan en un lazo nuevo por un tiempo (a < b)
CREATE TABLE IF NOT EXISTS blocked_people (
  a INTEGER NOT NULL,
  b INTEGER NOT NULL,
  until REAL NOT NULL,
  PRIMARY KEY (a, b)
);

-- v0.13: quién entró al chat de cada entrega (aunque no haya escrito nada)
CREATE TABLE IF NOT EXISTS chat_opens (
  edge_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  first REAL NOT NULL,
  PRIMARY KEY (edge_id, user_id)
);

-- v0.13 (2): «avísame si esta oferta vuelve a estar libre»
CREATE TABLE IF NOT EXISTS listing_watch (
  user_id INTEGER NOT NULL,
  listing_id INTEGER NOT NULL,
  created REAL NOT NULL,
  PRIMARY KEY (user_id, listing_id)
);

-- v0.13 (2): avisos de la app que ya se enviaron una vez (novedades de una versión)
CREATE TABLE IF NOT EXISTS app_flags (
  name TEXT PRIMARY KEY,
  value REAL
);

-- v0.13: avisos «entra al chat» que cada persona envió por entrega (máximo dos)
CREATE TABLE IF NOT EXISTS chat_nudges (
  edge_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  n INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (edge_id, user_id)
);

-- Pares oferta-deseo rechazados: no se vuelven a proponer por un tiempo
CREATE TABLE IF NOT EXISTS blocked_pairs (
  offer_id INTEGER NOT NULL,
  want_id INTEGER NOT NULL,
  until REAL NOT NULL,
  PRIMARY KEY (offer_id, want_id)
);

CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY,
  loop_id INTEGER NOT NULL REFERENCES loops(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  loop_id INTEGER,
  read INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS rounds (
  id INTEGER PRIMARY KEY,
  ran REAL NOT NULL,
  econ_cycle INTEGER NOT NULL,
  n_offers INTEGER, n_wants INTEGER, n_lazos INTEGER, n_directos INTEGER,
  n_disputes INTEGER, variance REAL, gini REAL
);

-- Transparencia: cada duelo Lotka-Volterra queda registrado
CREATE TABLE IF NOT EXISTS duels (
  id INTEGER PRIMARY KEY,
  round_id INTEGER NOT NULL,
  offer_id INTEGER NOT NULL,
  a INTEGER NOT NULL, b INTEGER NOT NULL,
  xa REAL, xb REAL, dxa REAL, dxb REAL,
  winner INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS capacity_log (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL,
  delta REAL NOT NULL,
  reason TEXT NOT NULL,
  edge_id INTEGER,
  econ_cycle INTEGER NOT NULL,
  wait REAL,                 -- segundos de espera (para el tiempo relativo)
  created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS econ_cycles (
  id INTEGER PRIMARY KEY,
  started REAL NOT NULL,
  ended REAL,
  min_variance REAL
);

-- Fotos de las publicaciones.  status: pendiente | aprobada | rechazada
CREATE TABLE IF NOT EXISTS photos (
  id INTEGER PRIMARY KEY,
  listing_id INTEGER NOT NULL REFERENCES listings(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  file TEXT NOT NULL,
  thumb TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pendiente',
  score REAL,                -- probabilidad de desnudo según el clasificador (si hay)
  reviewed_by INTEGER,
  created REAL NOT NULL
);

-- Reportes de la comunidad.  kind: listing | photo | message | user
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY,
  reporter_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,
  target_id INTEGER NOT NULL,
  reason TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'abierto',   -- abierto | descartado | resuelto
  resolved_by INTEGER,
  created REAL NOT NULL
);

-- Pruebas de cumplimiento (fotos + explicación).  kind: excepcion | sin_codigo
CREATE TABLE IF NOT EXISTS proofs (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  loop_id INTEGER,
  edge_id INTEGER,
  kind TEXT NOT NULL,
  explanation TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pendiente',     -- pendiente | aceptada | rechazada
  reviewed_by INTEGER,
  created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS proof_files (
  proof_id INTEGER NOT NULL REFERENCES proofs(id),
  file TEXT NOT NULL,
  thumb TEXT NOT NULL
);

-- Reseñas mutuas tras cada entrega cumplida
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY,
  edge_id INTEGER NOT NULL REFERENCES edges(id),
  author_id INTEGER NOT NULL REFERENCES users(id),
  target_id INTEGER NOT NULL REFERENCES users(id),
  rating INTEGER NOT NULL,
  comment TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL,                           -- da | recibe (el papel de la persona reseñada)
  created REAL NOT NULL,
  UNIQUE (edge_id, author_id)
);

-- v0.6: la parte «red social» del perfil.  Seguir a alguien no da ventajas en
-- las rondas: solo sirve para ver lo que hace.
CREATE TABLE IF NOT EXISTS follows (
  follower_id INTEGER NOT NULL REFERENCES users(id),
  followed_id INTEGER NOT NULL REFERENCES users(id),
  created REAL NOT NULL,
  PRIMARY KEY (follower_id, followed_id)
);
-- Hasta tres imágenes de «lo que hago», que se ven como historias al tocar la foto de perfil.
CREATE TABLE IF NOT EXISTS stories (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  file TEXT NOT NULL, thumb TEXT NOT NULL,
  caption TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL
);

-- v0.7: mensajes directos entre dos personas, y hasta dónde leyó cada quien cada conversación
CREATE TABLE IF NOT EXISTS dms (
  id INTEGER PRIMARY KEY,
  from_id INTEGER NOT NULL REFERENCES users(id),
  to_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  hidden INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_dms_pair ON dms(from_id, to_id);
CREATE TABLE IF NOT EXISTS thread_reads (
  user_id INTEGER NOT NULL,
  thread TEXT NOT NULL,              -- e:<edge>  m:<minga>  p:<persona>
  last_id INTEGER NOT NULL,
  PRIMARY KEY (user_id, thread)
);

-- v0.8: Delivery.  Alguien (X) da algo a otra persona (Y); una tercera (W),
-- que ofrece entregas, lo recoge donde X y lo lleva donde Y.  Y le dicta su
-- código a X (como en todo intercambio) y luego X le dicta a W el código del
-- delivery, con el que W registra que cumplió.
CREATE TABLE IF NOT EXISTS deliveries (
  id INTEGER PRIMARY KEY,
  edge_id INTEGER REFERENCES edges(id),
  requester_id INTEGER NOT NULL REFERENCES users(id),    -- quien pidió el delivery
  origin_id INTEGER NOT NULL REFERENCES users(id),       -- X: donde se recoge (quien da)
  dest_id INTEGER NOT NULL REFERENCES users(id),         -- Y: a quien se le lleva
  courier_id INTEGER REFERENCES users(id),               -- W
  item TEXT NOT NULL,
  pickup_barrio TEXT NOT NULL, pickup_ref TEXT NOT NULL DEFAULT '',
  drop_barrio TEXT NOT NULL, drop_ref TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'buscando',               -- buscando | asignado | recogido | entregado | cumplido | cancelado
  route_min REAL,                                        -- tiempo de la ruta (calles de OpenStreetMap)
  route_km REAL,
  courier_min REAL,                                      -- lo que estima quien maneja
  code TEXT NOT NULL,                                    -- lo tiene X; W lo registra al final
  code_tries INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL, assigned REAL, picked REAL, delivered REAL, done REAL
);
CREATE INDEX IF NOT EXISTS ix_deliveries_status ON deliveries(status);

-- v0.9: bloqueos entre personas (no mensajes, no seguir, no ver el perfil)
CREATE TABLE IF NOT EXISTS blocks (
  blocker_id INTEGER NOT NULL REFERENCES users(id),
  blocked_id INTEGER NOT NULL REFERENCES users(id),
  created REAL NOT NULL,
  PRIMARY KEY (blocker_id, blocked_id)
);

-- v0.11: deseos guardados.  Cada vez que se cumple una oferta permanente (o un delivery
-- de quien reparte de forma permanente) la persona gana un deseo para elegir ahora o después.
CREATE TABLE IF NOT EXISTS reserved_wants (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  offer_id INTEGER NOT NULL REFERENCES listings(id),   -- la oferta (renovada) a la que se unirá el deseo
  source TEXT NOT NULL DEFAULT 'renovacion',           -- renovacion | delivery
  want_id INTEGER REFERENCES listings(id),             -- el deseo que eligió (NULL: guardado)
  created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reserved_user ON reserved_wants(user_id, want_id);

-- v0.11: reseñas del servicio de delivery (las deja quien pidió, sobre quien llevó)
CREATE TABLE IF NOT EXISTS delivery_reviews (
  id INTEGER PRIMARY KEY,
  delivery_id INTEGER NOT NULL REFERENCES deliveries(id),
  author_id INTEGER NOT NULL REFERENCES users(id),
  target_id INTEGER NOT NULL REFERENCES users(id),
  rating INTEGER NOT NULL,
  comment TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,
  UNIQUE (delivery_id, author_id)
);

-- v0.11: «Mejoremos Ayni juntos»: ideas y errores que reporta la comunidad
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,                 -- idea | error
  body TEXT NOT NULL,
  page TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'nuevo',
  created REAL NOT NULL
);

-- v0.11: avisos «push» del navegador (gratuitos) para despertar el celular
CREATE TABLE IF NOT EXISTS push_subs (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  endpoint TEXT UNIQUE NOT NULL,
  p256dh TEXT NOT NULL,
  auth TEXT NOT NULL,
  created REAL NOT NULL
);

-- v0.12: conversación de cada persona con Moderación (solo moderación la ve del otro lado)
CREATE TABLE IF NOT EXISTS mod_msgs (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),   -- la persona de la comunidad
  mod_id INTEGER REFERENCES users(id),              -- quien escribe desde moderación (NULL: lo escribe la persona)
  body TEXT NOT NULL,
  auto INTEGER NOT NULL DEFAULT 0,                  -- 1: mensaje automático del sistema
  created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_modmsgs_user ON mod_msgs(user_id, id);

-- v0.8: puntajes del cross-encoder (cada par deseo–oferta se lee una sola vez)
CREATE TABLE IF NOT EXISTS rerank_cache (
  want TEXT NOT NULL, offer TEXT NOT NULL, model TEXT NOT NULL, score REAL NOT NULL,
  PRIMARY KEY (want, offer, model)
);

-- v0.5: Minga.  Actividades colectivas que sostienen la comunidad: se proponen
-- (con objetivo, lugar, hora, público y plazo para apuntarse) o se difunden.
CREATE TABLE IF NOT EXISTS mingas (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL CHECK (kind IN ('propuesta','difusion')),
  type TEXT NOT NULL,                           -- minga | feria | charla | cultural | fiesta | deporte | otro
  title TEXT NOT NULL,
  objective TEXT NOT NULL,
  place TEXT NOT NULL,
  lat REAL, lng REAL,
  starts REAL NOT NULL,                         -- fecha y hora de la actividad
  audience TEXT NOT NULL DEFAULT '',            -- a quién le podría interesar
  join_until REAL NOT NULL,                     -- hasta cuándo se puede decir «voy»
  poster TEXT, poster_thumb TEXT,               -- afiche (pasa por el filtro de desnudos)
  active INTEGER NOT NULL DEFAULT 1,
  created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS minga_members (
  minga_id INTEGER NOT NULL REFERENCES mingas(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  created REAL NOT NULL,
  PRIMARY KEY (minga_id, user_id)
);
CREATE TABLE IF NOT EXISTS minga_messages (
  id INTEGER PRIMARY KEY,
  minga_id INTEGER NOT NULL REFERENCES mingas(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  hidden INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL
);

-- v0.12: enlaces de un solo uso para confirmar el correo o cambiar la clave (se guarda el hash)
CREATE TABLE IF NOT EXISTS email_tokens (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL,              -- confirmar | clave
  email TEXT,
  expires REAL NOT NULL,
  used REAL,
  created REAL NOT NULL
);
-- v0.12: chat grupal de un delivery (quien pide, quien entrega y quien recibe la encomienda)
CREATE TABLE IF NOT EXISTS delivery_msgs (
  id INTEGER PRIMARY KEY,
  delivery_id INTEGER NOT NULL REFERENCES deliveries(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_dmsg ON delivery_msgs(delivery_id);

CREATE INDEX IF NOT EXISTS ix_listings_user ON listings(user_id);
CREATE INDEX IF NOT EXISTS ix_photos_listing ON photos(listing_id);
CREATE INDEX IF NOT EXISTS ix_reports_status ON reports(status);
CREATE INDEX IF NOT EXISTS ix_edges_loop ON edges(loop_id);
CREATE INDEX IF NOT EXISTS ix_notif_user ON notifications(user_id, read);
"""

_lock = threading.RLock()   # serializa las escrituras críticas (rondas, aceptaciones)


def lock():
    return _lock


def connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


# Columnas añadidas después de la versión 0.1: se agregan a bases existentes.
MIGRATIONS = [
    ("users", "is_mod", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "suspended", "INTEGER NOT NULL DEFAULT 0"),
    ("listings", "embedding", "BLOB"),
    ("messages", "hidden", "INTEGER NOT NULL DEFAULT 0"),
    # v0.3 (Ayni): perfil para la feria y lugares de encuentro
    ("users", "interests", "TEXT NOT NULL DEFAULT ''"),     # intereses, separados por comas
    ("users", "skills", "TEXT NOT NULL DEFAULT ''"),        # oficio / lo que sabe hacer
    ("users", "barrio", "TEXT NOT NULL DEFAULT ''"),
    ("users", "birth_year", "INTEGER"),                     # solo el año: para salvaguardas de menores
    ("messages", "kind", "TEXT NOT NULL DEFAULT 'text'"),   # text | place
    ("messages", "meta", "TEXT"),                           # JSON (lugar, coordenadas, hora)
    # v0.4: cumplimiento con código, sanciones, chat por pareja
    ("edges", "code", "TEXT"),                              # 4 dígitos que solo ve quien recibe
    ("edges", "code_tries", "INTEGER NOT NULL DEFAULT 0"),
    ("edges", "agreed", "REAL"),                            # cuándo se acordó (margen de gracia)
    ("users", "strikes", "INTEGER NOT NULL DEFAULT 0"),     # excepciones usadas (máx. 2)
    ("users", "sanction_level", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "banned_until", "REAL"),
    ("messages", "edge_id", "INTEGER"),                     # chat entre quien da y quien recibe
    # v0.5: el par necesario.  Cada deseo va unido a una oferta (y viceversa);
    # sin par, ni el deseo ni la oferta entran al banco de la red.
    ("listings", "pair_id", "INTEGER"),
    # v0.6
    ("listings", "show_photo", "INTEGER NOT NULL DEFAULT 0"),
    # v0.7: duelos en vivo (retos) y qué deseo de cada persona estaba en juego
    ("duels", "kind", "TEXT NOT NULL DEFAULT 'ronda'"),
    ("duels", "edge_id", "INTEGER"),
    ("duels", "want_a", "INTEGER"),
    ("duels", "want_b", "INTEGER"),   # mostrar la foto en la tarjeta de la feria
    ("users", "avatar", "TEXT"),
    ("users", "cover", "TEXT"),
    ("users", "email", "TEXT"),
    ("users", "notify_accept", "INTEGER NOT NULL DEFAULT 1"),  # aviso en la app cuando la otra persona acepta
    ("users", "notify_email", "INTEGER NOT NULL DEFAULT 0"),   # y además por correo
    ("users", "notify_asked", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "cap_origin", "TEXT"),                           # de dónde salió la capacidad inicial
    # v0.8: con qué modelo se calculó el vector del bi-encoder (columna embedding)
    ("listings", "vec_model", "TEXT"),
    # v0.9: delivery con puntos en el mapa y dirección; ligado al deseo (par oferta–deseo)
    ("deliveries", "want_id", "INTEGER"),
    ("deliveries", "pickup_lat", "REAL"), ("deliveries", "pickup_lon", "REAL"), ("deliveries", "pickup_addr", "TEXT"),
    ("deliveries", "drop_lat", "REAL"), ("deliveries", "drop_lon", "REAL"), ("deliveries", "drop_addr", "TEXT"),
    ("deliveries", "prefer_id", "INTEGER"),          # repartidor elegido en la Feria
    # v0.9: capacidad inicial revisada con precios tras 10 intercambios
    ("users", "cap_reviewed", "REAL"),
    # v0.11: ofertas permanentes (se renuevan durante un mes, con días y horas)
    ("listings", "permanent", "INTEGER NOT NULL DEFAULT 0"),
    ("listings", "perm_until", "REAL"),
    ("listings", "schedule", "TEXT"),          # JSON {"dias": [...], "desde": "09:00", "hasta": "18:00"}
    ("listings", "series_id", "INTEGER"),      # la primera oferta de la serie
    # v0.11: delivery: tiempo hasta la recogida desde donde estaba quien reparte al aceptar
    ("deliveries", "approach_min", "REAL"),
    # v0.11: quien reparte: placa y foto de su cara (se ingresan una vez y se pueden cambiar)
    ("users", "plate", "TEXT"),
    ("users", "courier_photo", "TEXT"),
    # v0.12
    ("users", "penalty_until", "REAL"),          # moderación: no puede proponer pares hasta esta fecha
    ("users", "terms_accepted", "REAL"),         # aceptó la política de privacidad y los términos
    ("users", "cover_pos", "REAL"),              # posición vertical de la portada (0–100 %)
    ("follows", "notify", "INTEGER NOT NULL DEFAULT 1"),   # avisarme de sus ofertas
    ("edges", "mod_code", "TEXT"),               # código válido generado por moderación
    ("deliveries", "mod_code", "TEXT"),
    ("deliveries", "reminded", "REAL"),          # recordatorio de las 12 h a quien pidió
    ("proofs", "delivery_id", "INTEGER"),
    ("notifications", "link", "TEXT"),           # adónde lleva tocar el aviso
    # v0.12 (segunda tanda)
    ("notifications", "sound", "TEXT"),          # 'delivery': suena y vibra
    ("users", "email_ok", "REAL"),               # cuándo confirmó su correo (solo para recuperar la clave)
    ("users", "client_photo", "TEXT"),           # foto de quien pide un delivery (la ve quien reparte)
    ("deliveries", "sender_id", "INTEGER"),      # quien entrega la encomienda al repartidor (si está en Ayni)
    ("deliveries", "receiver_id", "INTEGER"),    # quien recibe la encomienda (si está en Ayni)
    ("listings", "hueca", "TEXT"),               # v0.12: Huecas: nombre del negocio y su dirección (JSON)
    ("mingas", "online", "INTEGER NOT NULL DEFAULT 0"),   # v0.12: actividad en línea (sin lugar ni mapa)
    ("mingas", "link", "TEXT"),                  # v0.12: enlace de la reunión en línea (opcional)
    ("mingas", "edited", "REAL"),                # v0.12: última edición
    ("edges", "chat_deadline", "REAL"),
    ("users", "last_open", "REAL"),
    # v0.13 (2): inactividad por lazos disueltos seguidos sin responder
    ("users", "fail_streak", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "inactive_level", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "inactive_until", "REAL"),
    ("users", "inactive_hold", "INTEGER NOT NULL DEFAULT 0"),              # v0.12.14: última vez que usó Ayni (número sobre el ícono)          # v0.13: hasta cuándo hay que entrar al chat tras acordar
]


def _migrate(con):
    for table, col, decl in MIGRATIONS:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def init(path: str):
    con = connect(path)
    con.executescript(SCHEMA)
    _migrate(con)
    # v0.5: la reseña la deja solo quien RECIBE, sobre quien DA.  Las reseñas
    # antiguas en sentido contrario se retiran y se recalcula el promedio.
    if con.execute("SELECT 1 FROM reviews r JOIN edges e ON e.id=r.edge_id WHERE r.author_id=e.giver_id LIMIT 1").fetchone():
        con.execute("DELETE FROM reviews WHERE id IN (SELECT r.id FROM reviews r JOIN edges e ON e.id=r.edge_id "
                    "WHERE r.author_id=e.giver_id)")
        con.execute("UPDATE users SET rating_sum=COALESCE((SELECT SUM(rating) FROM reviews WHERE target_id=users.id),0), "
                    "rating_n=(SELECT COUNT(*) FROM reviews WHERE target_id=users.id)")
    # v0.5: emparejar ofertas y deseos antiguos de la misma persona (uno a uno, por antigüedad)
    if con.execute("SELECT 1 FROM listings WHERE pair_id IS NULL AND active>=0 LIMIT 1").fetchone():
        auto_pair_all(con)
    # v0.13: los lazos ya acordados al actualizar tienen dos días, desde ahora, para entrar al chat
    con.execute("UPDATE edges SET chat_deadline=? WHERE chat_deadline IS NULL AND received IS NULL AND agreed IS NOT NULL",
                (time.time() + 2 * 86400,))
    if not con.execute("SELECT 1 FROM econ_cycles").fetchone():
        con.execute("INSERT INTO econ_cycles(started) VALUES (?)", (time.time(),))
    # v0.13 (2): una sola vez, se avisa a quienes ya están en Ayni de las dos novedades
    if not con.execute("SELECT 1 FROM app_flags WHERE name='novedades_0130'").fetchone():
        now = time.time()
        for u in con.execute("SELECT id FROM users").fetchall():
            con.execute("INSERT INTO notifications(user_id, body, created, link) VALUES (?,?,?,?)",
                        (u["id"], "✨ Dos novedades en Ayni: 1) una Guía de uso animada, fácil de entender, en cada "
                                  "entorno y completa en el menú ☰; y 2) el juego «La caída de Banana» (☰ → Juega).",
                         now, "#/feria"))
        con.execute("INSERT INTO app_flags(name, value) VALUES ('novedades_0130', ?)", (now,))
    con.commit()
    con.close()


def auto_pair(con, uid: int):
    """Une, uno a uno y por orden de llegada, las ofertas y los deseos sin par
    de una persona.  Un deseo se une solo con una oferta que nunca haya tenido par:
    para volver a pedir hay que volver a ofrecer."""
    offers = [r["id"] for r in con.execute(
        "SELECT id FROM listings WHERE user_id=? AND kind='offer' AND pair_id IS NULL AND active=1 ORDER BY created, id", (uid,))]
    # (una oferta permanente renovada siempre tiene par: ver permanentes.renew)
    wants = [r["id"] for r in con.execute(
        "SELECT id FROM listings WHERE user_id=? AND kind='want' AND pair_id IS NULL AND active=1 ORDER BY created, id", (uid,))]
    for o, w in zip(offers, wants):
        con.execute("UPDATE listings SET pair_id=? WHERE id=?", (w, o))
        con.execute("UPDATE listings SET pair_id=? WHERE id=?", (o, w))


def auto_pair_all(con):
    for r in con.execute("SELECT DISTINCT user_id FROM listings WHERE pair_id IS NULL AND active=1").fetchall():
        auto_pair(con, r["user_id"])
