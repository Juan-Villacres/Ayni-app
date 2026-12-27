"""v0.11: avisos «push» del navegador (Web Push con VAPID).

Son gratuitos: los entregan los servicios de avisos del propio navegador (Google
para Chrome/Android, Mozilla, Apple) sin cuenta ni clave de pago.  Despiertan la
pantalla del celular con un mensaje, aunque Ayni esté cerrada.  Solo se usan para
DOS momentos: cuando hay un posible lazo por aceptar, y cuando todas las personas
aceptaron (con otra vibración y otro sonido).

Requisitos: el sitio en https (o localhost) y el paquete `cryptography`.  Si falta
algo, simplemente no se envían (la app sigue igual, con la campanita).

Cifrado según RFC 8291 (aes128gcm) y firma VAPID según RFC 8292, con la biblioteca
`cryptography`; el envío es una petición HTTPS normal (urllib), en segundo plano.
"""
from __future__ import annotations

import base64
import json
import os
import struct
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

_STATE = {"path": None, "keys": None, "subject": "mailto:ayni@localhost"}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def available() -> bool:
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False


def setup(cfg):
    """Guarda (o crea una vez) las llaves VAPID junto a la base de datos."""
    if getattr(cfg, "TESTING_PUSH_OFF", False) or not available():
        return
    _STATE["path"] = os.path.join(os.path.dirname(os.path.abspath(cfg.DATABASE)), "vapid.json")
    _STATE["subject"] = os.environ.get("AYNI_PUSH_CONTACT", "mailto:ayni@localhost")
    _load()


def _load():
    if _STATE["keys"] or not _STATE["path"]:
        return _STATE["keys"]
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    p = _STATE["path"]
    if os.path.exists(p):
        with open(p) as f:
            d = json.load(f)
        priv = serialization.load_pem_private_key(d["private"].encode(), None)
    else:
        priv = ec.generate_private_key(ec.SECP256R1())
        pem = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption()).decode()
        with open(p, "w") as f:
            json.dump({"private": pem}, f)
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    _STATE["keys"] = (priv, _b64(pub))
    return _STATE["keys"]


def public_key(cfg=None) -> str | None:
    k = _load()
    return k[1] if k else None


def _vapid_header(endpoint: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    priv, pub = _load()
    u = urlparse(endpoint)
    head = _b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    body = _b64(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600,
                            "sub": _STATE["subject"]}, separators=(",", ":")).encode())
    r, s = decode_dss_signature(priv.sign(f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256())))
    sig = _b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={head}.{body}.{sig}, k={pub}"


def encrypt(p256dh: str, auth: str, payload: bytes) -> bytes:
    """Cuerpo cifrado aes128gcm (RFC 8291)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    ua_pub = _unb64(p256dh)
    secret = _unb64(auth)
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
    as_priv = ec.generate_private_key(ec.SECP256R1())
    as_pub = as_priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = as_priv.exchange(ec.ECDH(), ua_key)
    ikm = HKDF(hashes.SHA256(), 32, secret, b"WebPush: info\x00" + ua_pub + as_pub).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    ct = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack(">I", 4096) + bytes([len(as_pub)]) + as_pub + ct


def _post(sub: dict, data: bytes) -> int:
    req = urllib.request.Request(sub["endpoint"], data=encrypt(sub["p256dh"], sub["auth"], data), method="POST", headers={
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "86400",
        "Urgency": "high", "Authorization": _vapid_header(sub["endpoint"])})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


def send(con, uid: int, kind: str, title: str, body: str, url: str = "/#/lazos", tag: str | None = None):
    """Envía el aviso a todos los dispositivos de la persona (en segundo plano).
    kind: 'posible' (posible lazo por aceptar) o 'acordado' (todas aceptaron)."""
    if not _load():
        return
    subs = [dict(r) for r in con.execute("SELECT * FROM push_subs WHERE user_id=?", (uid,))]
    if not subs:
        return
    try:
        from . import service
        badge = service.badge_count(con, uid)
    except Exception:
        badge = None
    data = json.dumps({"kind": kind, "title": title, "body": body, "url": url, "badge": badge, "tag": tag}, ensure_ascii=False).encode()
    db_path = con.execute("SELECT file FROM pragma_database_list WHERE name='main'").fetchone()[0]

    def go():
        gone = [s["endpoint"] for s in subs if _post(s, data) in (404, 410)]
        if gone and db_path:
            import sqlite3
            c = sqlite3.connect(db_path, timeout=10)
            c.executemany("DELETE FROM push_subs WHERE endpoint=?", [(e,) for e in gone])
            c.commit()
            c.close()
    threading.Thread(target=go, daemon=True).start()
