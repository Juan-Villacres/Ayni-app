"""Correo de Ayni (v0.12): SOLO para confirmar el correo de una persona y para
enviarle un enlace si olvidó su clave.  No hay avisos por correo.

Se envía por SMTP, el protocolo abierto del correo, sin servicios de pago:

  · Plan B (gratis, para empezar): una cuenta normal de Gmail con una
    «contraseña de aplicación» (servidor smtp.gmail.com, puerto 587).
  · Más adelante: el propio servidor de Ayni (por ejemplo Postfix) con el
    dominio ayni.ec, cuando el proveedor abra el puerto de correo.

Cambiar de uno a otro es solo editar el archivo «correo.ini» (junto a la base
de datos o en la carpeta desde donde se inicia Ayni) o las variables
AYNI_SMTP_HOST, AYNI_SMTP_PORT, AYNI_SMTP_USER, AYNI_SMTP_PASSWORD y
AYNI_SMTP_FROM.  Ver «correo-ejemplo.ini».
"""
from __future__ import annotations

import configparser
import logging
import os
import smtplib
import threading
from email.message import EmailMessage

log = logging.getLogger("ayni.mail")
SENT: list[tuple[str, str, str]] = []      # registro en memoria (útil para pruebas)
_FILE: dict = {}


def load_file(*folders: str):
    """Lee correo.ini (sección [correo]) de la primera carpeta donde exista."""
    _FILE.clear()
    for f in folders:
        p = os.path.join(f or ".", "correo.ini")
        if os.path.exists(p):
            cp = configparser.ConfigParser()
            try:
                cp.read(p, encoding="utf-8")
            except configparser.Error as e:
                log.warning("No se pudo leer %s: %s", p, e)
                return
            if cp.has_section("correo"):
                _FILE.update({k: v.strip() for k, v in cp.items("correo")})
            return


def _get(key: str, ini: str, default: str = "") -> str:
    return os.environ.get("AYNI_SMTP_" + key) or _FILE.get(ini) or default


def configured() -> bool:
    return bool(_get("HOST", "servidor"))


def sender() -> str:
    """La dirección desde la que llegan los correos de Ayni (se muestra a la persona)."""
    return _get("FROM", "remitente") or _get("USER", "usuario")


def _send(to: str, subject: str, body: str):
    msg = EmailMessage()
    frm = sender() or "ayni@localhost"
    msg["From"] = f"Ayni <{frm}>" if "<" not in frm else frm
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body + "\n\n—\nAyni · trueque en círculo, sin dinero.\n"
                    "Este correo solo se usa para confirmar tu dirección y para cambiar tu clave si la olvidas.")
    try:
        with smtplib.SMTP(_get("HOST", "servidor"), int(_get("PORT", "puerto", "587")), timeout=20) as s:
            s.starttls()
            user = _get("USER", "usuario")
            if user:
                s.login(user, _get("PASSWORD", "clave").replace(" ", ""))
            s.send_message(msg)
    except Exception as e:      # un correo fallido nunca rompe la app
        log.warning("No se pudo enviar el correo a %s: %s", to, e)


def send(to: str, subject: str, body: str):
    SENT.append((to, subject, body))
    del SENT[:-50]
    if configured() and to:
        threading.Thread(target=_send, args=(to, subject, body), daemon=True).start()
