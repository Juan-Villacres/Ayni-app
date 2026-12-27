"""Configuración: todo se puede ajustar con variables de entorno AYNI_*."""
import os


def _f(name, default):
    return type(default)(os.environ.get("AYNI_" + name, default))


class Config:
    DATABASE = os.environ.get("AYNI_DATABASE", os.path.join(os.getcwd(), "ayni.db"))
    SECRET_KEY = os.environ.get("AYNI_SECRET_KEY", "cambia-esta-clave-en-produccion")

    # --- Árbitro Lotka-Volterra (parámetros del repositorio original) ---
    LV_R = _f("LV_R", 0.01)
    LV_ALPHA = _f("LV_ALPHA", 0.2)
    LV_GAMMA = _f("LV_GAMMA", 0.2)
    LV_BETA = _f("LV_BETA", 0.1)
    LV_HORIZON = _f("LV_HORIZON", 0.0)

    # Capacidad inicial = equilibrio mutualista 1/(alpha-beta) = 10
    K0 = _f("K0", 10.0)

    # --- Rondas y lazos ---
    ROUND_SECONDS = _f("ROUND_SECONDS", 30)        # cada cuánto se buscan lazos
    MAX_LOOP_LEN = _f("MAX_LOOP_LEN", 5)            # (v0.13: ya no se proponen lazos de 3 o más personas)
    ALLOW_DIRECT = _f("ALLOW_DIRECT", 1) == 1       # reciprocidad generalizada
    # v0.13: sin techo para recibir (antes 20); 0 = sin techo
    RECEIVE_CEILING = _f("RECEIVE_CEILING", 0.0)
    PROPOSAL_TTL_MIN = _f("PROPOSAL_TTL_MIN", 2880) # 2 días para que todas las personas acepten
    EXPIRED_BLOCK_DAYS = _f("EXPIRED_BLOCK_DAYS", 7.0) # quien no respondió no vuelve a ser propuesto para esa pareja
    PAUSE_DAYS = _f("PAUSE_DAYS", 4.0)              # v0.13: lazo expirado o disuelto: esas dos personas, 4 días sin lazo nuevo juntas
    REJECT_PAUSE_DAYS = _f("REJECT_PAUSE_DAYS", 4.0)  # v0.12.14: quien rechaza y su pareja de entrega, 4 días sin lazo juntas
    CHAT_DAYS = _f("CHAT_DAYS", 2.0)                # v0.13: días para entrar al chat tras acordar; si no, el lazo se disuelve
    PERM_DAYS = _f("PERM_DAYS", 1.0)                # v0.13: en una instancia de oferta permanente: 1 día para aceptar y 1 para el chat
    INACTIVE_DAYS = _f("INACTIVE_DAYS", 15.0)       # v0.13: dos lazos seguidos disueltos por no responder: 15 días inactiva

    # --- Ciclos económicos ---
    CYCLE_PATIENCE = _f("CYCLE_PATIENCE", 3)
    CYCLE_TOL = _f("CYCLE_TOL", 0.05)
    CYCLE_MIN_POINTS = _f("CYCLE_MIN_POINTS", 5)
    CYCLE_MAX_DAYS = _f("CYCLE_MAX_DAYS", 0.0)      # v0.13: 0 = el ciclo dura hasta el mínimo de la varianza, sin plazo
    BONUS_ON = _f("BONUS_ON", 0) == 1               # v0.13: sin bonos ni jubileo al cerrar un ciclo (lo decide el admin)
    JUBILEE_ETA = _f("JUBILEE_ETA", 0.5)
    BONUS_LAMBDA = _f("BONUS_LAMBDA", 0.5)

    # --- Fotos y moderación ---
    MEDIA_DIR = os.environ.get("AYNI_MEDIA_DIR")    # por defecto: carpeta "media" junto a la base de datos
    MAX_PHOTOS = _f("MAX_PHOTOS", 3)
    MAX_UPLOAD_MB = _f("MAX_UPLOAD_MB", 10)
    # auto: usa el clasificador si está instalado (NudeNet); si no, revisión humana
    # manual: toda foto espera aprobación humana
    # off: se publican sin revisión (no recomendado)
    IMAGE_REVIEW = os.environ.get("AYNI_IMAGE_REVIEW", "auto")   # auto | manual | off
    TZ_OFFSET_HOURS = _f("TZ_OFFSET_HOURS", -5.0)   # hora local de la red (Quito, UTC−5) para las fechas de Minga
    IMAGE_REJECT = _f("IMAGE_REJECT", 0.5)     # >= rechazo automático (desnudo detectado)
    IMAGE_APPROVE = _f("IMAGE_APPROVE", 0.25)  # <  aprobación automática

    MIN_AGE = _f("MIN_AGE", 18)                 # v0.12: Ayni es solo para personas mayores de edad
    TERMS_DATE = 1796774400.0                   # versión vigente de la política y los términos (9 dic 2026)

    # --- Cumplimiento (v0.4) ---
    FULFILL_GRACE_DAYS = _f("FULFILL_GRACE_DAYS", 3.0)  # días para entregar antes de que cuente como pendiente
    MAX_UNPAID_WANTS = _f("MAX_UNPAID_WANTS", 2)       # deseos saciables sin haber cumplido aún una oferta
    MAX_EXCEPTIONS = _f("MAX_EXCEPTIONS", 2)            # veces que se puede aceptar sin haber registrado códigos
    MAX_CODE_TRIES = _f("MAX_CODE_TRIES", 5)            # intentos por código (evita adivinarlo)

    DEMO = _f("DEMO", 1) == 1                       # permite forzar rondas desde la app
    SCHEDULER = _f("SCHEDULER", 1) == 1
