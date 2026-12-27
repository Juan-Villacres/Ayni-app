import io
import sqlite3

import pytest
from PIL import Image

from ayni.app import create_app
from ayni.config import Config
from ayni.engine import LVParams, Offer, UserState, Want, clear, semantic
from ayni.engine.matching import compatible
from ayni.moderation import check_text

H = {"X-Requested-With": "ayni"}


# ------------------------------------------------------------- semántica
@pytest.mark.parametrize("want,offer", [
    ("calzar una muela", "Odontóloga: curaciones y limpieza dental"),
    ("dentista", "Calzar una muela"),
    ("plomero", "Gasfitería: arreglo de llaves"),
    ("inglez", "Clases de inglés"),                 # error de escritura
    ("cuidar a mi abuela", "Acompañamiento a adultos mayores"),
    ("arreglar mi computadora", "Formatear computadora"),
    ("matemáticas", "Tutoría de álgebra y cálculo"),
])
def test_semantic_matches(want, offer):
    assert semantic.lexical_score(want, offer) >= semantic.SAME_CATEGORY


@pytest.mark.parametrize("want,offer", [
    ("zapatos", "Camisa talla M"),
    ("inglés", "Clases de francés"),
    ("dentista", "Consulta de medicina general"),
])
def test_semantic_rejects(want, offer):
    assert semantic.lexical_score(want, offer) < semantic.SAME_CATEGORY


def test_cross_category_only_when_very_clear():
    o = Offer(1, 1, "salud", "Dentista: calzar muelas", mode="virtual")
    assert compatible(o, Want(2, 2, "otros", "calzar una muela")) is not None
    assert compatible(o, Want(3, 3, "otros", "consulta médica")) is None


def test_semantic_triangle_with_different_words():
    """Tu triángulo, pero cada persona escribe con sus propias palabras."""
    U = {i: UserState(i, 10, 9) for i in (1, 2, 3)}
    offers = [Offer(1, 1, "ropa", "Camiseta de algodón", city="Quito"),
              Offer(2, 2, "educacion", "Tutoría de english", mode="virtual"),
              Offer(3, 3, "salud", "Odontóloga: curaciones dentales", city="Quito")]
    wants = [Want(11, 1, "salud", "necesito un dentista", city="Quito"),
             Want(12, 2, "ropa", "camisa", city="Quito"),
             Want(13, 3, "educacion", "clases de inglés", city="Quito")]
    r = clear(U, offers, wants, LVParams())
    # v0.13: el círculo se cierra como tres lazos de dos personas
    assert len(r.loops) == 3 and all(len(l.members) == 2 for l in r.loops)


def test_embeddings_combine_with_lexicon():
    # vectores falsos normalizados: muy parecidos
    a, b = (1.0, 0.0), (0.95, 0.312)
    assert semantic.score("xyz", "abc", a, b) > 0.9
    assert semantic.score("xyz", "abc") == 0.0


# ------------------------------------------------------------- moderación
@pytest.mark.parametrize("text", [
    "Vendo cocaína", "c0ca1na", "c.o.c.a.i.n.a", "cocaaaína", "marihuana", "Pistolas",
    "trata de blancas", "servicios sexuales", "fotos desnudas", "documentos falsos",
    "fotos íntimas de niñas", "tráfico de animales",
])
def test_blocks(text):
    assert check_text(text) is not None


@pytest.mark.parametrize("text", [
    "Pistola de silicona para manualidades", "Taller de educación sexual para adolescentes",
    "Clases para niños de matemáticas", "Hoja de coca para mate", "Armar muebles",
    "Charla de prevención de drogas", "Cuidado de niños menores de 5 años", "Calzar una muela",
])
def test_allows(text):
    assert check_text(text) is None


# ------------------------------------------------------------------ API
@pytest.fixture
def app(tmp_path):
    class C(Config):
        DATABASE = str(tmp_path / "t.db")
        MEDIA_DIR = str(tmp_path / "media")
        SCHEDULER = False
        DEMO = True
        IMAGE_REVIEW = "auto"        # sin NudeNet instalado => revisión humana
    a = create_app(C)
    a.config["TESTING"] = True
    return a


def user(app, name, city="Quito"):
    c = app.test_client()
    r = c.post("/api/register", json={"accept_terms": True, "username": name, "password": "secreto1", "barrio": "Barrio de prueba", "display_name": name.title(), "city": city, "birth_year": 1990})
    assert r.status_code == 200, r.json
    return c


def jpeg(color=(200, 120, 60), size=(300, 200)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    buf.seek(0)
    return buf


def test_listing_with_prohibited_words_is_rejected(app):
    a = user(app, "ana")
    r = a.post("/api/listings", json={"kind": "offer", "category": "otros", "title": "Vendo c0caína"}, headers=H)
    assert r.status_code == 422 and "No se permite" in r.json["error"]
    r = a.post("/api/listings", json={"kind": "want", "category": "otros", "title": "busco armas"}, headers=H)
    assert r.status_code == 422
    assert a.get("/api/listings").json == []


def test_chat_and_profile_filter(app):
    a = user(app, "ana")
    r = a.patch("/api/me", json={"bio": "vendo marihuana"}, headers=H)
    assert r.status_code == 422


def test_photo_is_published_at_once_unless_the_detector_flags_it(app, monkeypatch):
    from ayni import moderation
    user(app, "admin")                     # primera cuenta = administración
    ana, beto = user(app, "ana"), user(app, "beto")
    lid = ana.post("/api/listings", json={"kind": "offer", "category": "ropa", "title": "Camisa"}, headers=H).json["id"]
    # sin detector instalado: la foto se publica de inmediato
    monkeypatch.setattr(moderation, "classify_image", lambda path: None)
    r = ana.post(f"/api/listings/{lid}/photos", data={"photo": (jpeg(), "c.jpg")}, headers=H,
                 content_type="multipart/form-data")
    assert r.status_code == 200 and r.json["status"] == "aprobada"
    assert beto.get(r.json["url"]).status_code == 200
    # con detector: lo que marca como desnudo se rechaza; lo demás pasa
    monkeypatch.setattr(moderation, "classify_image", lambda path: 0.92)
    r = ana.post(f"/api/listings/{lid}/photos", data={"photo": (jpeg(), "d.jpg")}, headers=H,
                 content_type="multipart/form-data")
    assert r.status_code == 422
    monkeypatch.setattr(moderation, "classify_image", lambda path: 0.05)
    r = ana.post(f"/api/listings/{lid}/photos", data={"photo": (jpeg(), "e.jpg")}, headers=H,
                 content_type="multipart/form-data")
    assert r.json["status"] == "aprobada"


def test_photo_rejects_non_images_and_strips_gps(app, tmp_path):
    ana = user(app, "ana")
    lid = ana.post("/api/listings", json={"kind": "offer", "category": "ropa", "title": "Camisa"}, headers=H).json["id"]
    r = ana.post(f"/api/listings/{lid}/photos", data={"photo": (io.BytesIO(b"<script>alert(1)</script>"), "x.jpg")},
                 headers=H, content_type="multipart/form-data")
    assert r.status_code == 400
    # foto con EXIF: el archivo guardado no debe conservarlo
    img = Image.new("RGB", (300, 200), (10, 20, 30))
    exif = Image.Exif()
    exif[0x010F] = "MarcaDeCamara"
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    buf.seek(0)
    r = ana.post(f"/api/listings/{lid}/photos", data={"photo": (buf, "e.jpg")}, headers=H, content_type="multipart/form-data")
    saved = Image.open(tmp_path / "media" / r.json["url"].split("/")[-1])
    assert not saved.getexif()


def test_max_photos(app):
    ana = user(app, "ana")
    lid = ana.post("/api/listings", json={"kind": "offer", "category": "ropa", "title": "Camisa"}, headers=H).json["id"]
    for i in range(3):
        assert ana.post(f"/api/listings/{lid}/photos", data={"photo": (jpeg(), "c.jpg")}, headers=H,
                        content_type="multipart/form-data").status_code == 200
    assert ana.post(f"/api/listings/{lid}/photos", data={"photo": (jpeg(), "c.jpg")}, headers=H,
                    content_type="multipart/form-data").status_code == 400


def test_report_and_moderation_actions(app):
    admin = user(app, "admin")
    ana, beto = user(app, "ana"), user(app, "beto")
    lid = beto.post("/api/listings", json={"kind": "offer", "category": "otros", "title": "Algo raro"}, headers=H).json["id"]
    assert ana.post("/api/reports", json={"kind": "listing", "target_id": lid, "reason": "fraude"}, headers=H).status_code == 200
    q = admin.get("/api/mod/queue").json
    assert len(q["reports"]) == 1 and q["reports"][0]["text"].startswith("Algo raro")
    assert ana.get("/api/mod/queue").status_code == 403          # no es moderadora
    admin.post(f"/api/mod/reports/{q['reports'][0]['id']}", json={"action": "suspender"}, headers=H)
    assert beto.get("/api/me").status_code == 401                # cuenta suspendida
    con = sqlite3.connect(app.config["DATABASE"])
    assert con.execute("SELECT active FROM listings WHERE id=?", (lid,)).fetchone()[0] == -2


def test_preview_shows_semantic_matches(app):
    ana, carla = user(app, "ana"), user(app, "carla")
    carla.post("/api/listings", json={"kind": "offer", "category": "salud", "title": "Odontóloga: curaciones dentales"}, headers=H)
    r = ana.post("/api/preview", json={"kind": "want", "category": "salud", "title": "calzar una muela"}, headers=H).json
    assert r["violation"] is None and r["matches"] and r["matches"][0]["title"].startswith("Odontóloga")
    r = ana.post("/api/preview", json={"kind": "want", "category": "otros", "title": "busco cocaína"}, headers=H).json
    assert r["violation"]


def test_semantic_round_end_to_end(app):
    a, b, c = user(app, "ana"), user(app, "beto"), user(app, "carla")
    a.post("/api/listings", json={"kind": "offer", "category": "ropa", "title": "Camiseta de algodón"}, headers=H)
    a.post("/api/listings", json={"kind": "want", "category": "salud", "title": "necesito dentista"}, headers=H)
    b.post("/api/listings", json={"kind": "offer", "category": "educacion", "title": "Tutoría de english", "mode": "virtual"}, headers=H)
    b.post("/api/listings", json={"kind": "want", "category": "ropa", "title": "camisa"}, headers=H)
    c.post("/api/listings", json={"kind": "offer", "category": "salud", "title": "Calzar muelas"}, headers=H)
    c.post("/api/listings", json={"kind": "want", "category": "educacion", "title": "inglés"}, headers=H)
    assert a.post("/api/round", headers=H).json["directos"] == 3
