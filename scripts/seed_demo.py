"""
Crea una comunidad de demostración inspirada en las ferias alternativas de
Quito (contraseña de todas las cuentas: ayni123).

  python scripts/seed_demo.py            # usa AYNI_DATABASE o ./ayni.db

- ana es la administradora (primera cuenta).
- El triángulo camisa → inglés → muela (ana, beto, carla) sigue aquí.
- Elena y Fabián se disputan el pan de Diego: decide Lotka-Volterra.
- Mateo tiene 17 años: verás las salvaguardas para menores en sus lazos.
- Cada persona publica en PAR (lo que ofrece y lo que desea); varias tienen
  un segundo par cuyo deseo queda esperando en «Se busca».
- Las fotos son imágenes generadas; se publican al instante.
- En Minga hay cinco actividades con sus afiches y un chat grupal en marcha.
"""
import datetime
import io
import os
import random
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ayni.app import create_app  # noqa: E402
from ayni.config import Config  # noqa: E402

H = {"X-Requested-With": "ayni"}
YEAR = datetime.date.today().year

# usuario, nombre, barrio, edad, intereses, sabe hacer, ofertas [(cat, título, modo, unidades, foto?)], deseos [(cat, título)]
PEOPLE = [
    ("ana", "Ana Quishpe", "La Floresta", 31, "Arte y cultura, Libros y fanzines, Comida vegana", "serigrafía, diseño de afiches",
     [("ropa", "Camisa de algodón estampada a mano", "presencial", 1, True), ("arte", "Taller de serigrafía (2 horas)", "presencial", 3, True)],
     [("salud", "Calzar una muela"), ("hogar", "Una repisa de madera para libros")]),
    ("beto", "Beto Andrade", "Guápulo", 27, "Música, Idiomas, Cine", "inglés, traducción",
     [("educacion", "2 horas de clases de inglés", "virtual", 4, False), ("otros", "Traduzco un texto corto al inglés", "virtual", 2, False)],
     [("ropa", "Camisa"), ("arte", "Clases de cerámica")]),
    ("carla", "Carla Tupiza", "Centro Histórico", 38, "Plantas y semillas, Danza", "odontología",
     [("salud", "Calzar una muela (odontóloga)", "presencial", 2, False), ("agro", "Plantas medicinales en maceta", "presencial", 4, True)],
     [("educacion", "Clases de inglés"), ("oficios", "Ayuda para pintar una pared")]),
    ("diego", "Diego Pilco", "La Floresta", 35, "Comida vegana, Bicicletas", "panadería de masa madre",
     [("alimentos", "Pan de masa madre recién horneado", "presencial", 3, True)], [("oficios", "Arreglar una llave de agua")]),
    ("elena", "Elena Cando", "La Tola", 44, "Reparaciones, Huertos y permacultura", "gasfitería, electricidad",
     [("oficios", "Gasfitería: arreglo de llaves y tuberías", "presencial", 2, False)], [("alimentos", "Pan")]),
    ("fabian", "Fabián Rosero", "González Suárez", 29, "Software libre, Cine", "linux, programación",
     [("tecnologia", "Instalo Linux y formateo tu computadora", "presencial", 2, False)], [("alimentos", "pan casero")]),
    ("gaby", "Gaby Lema", "La Magdalena", 24, "Música, Danza, Saberes ancestrales", "charango, guitarra",
     [("educacion", "Clase de charango para principiantes", "virtual", 3, True), ("arte", "Música en vivo para tu evento", "presencial", 2, False)],
     [("tecnologia", "Arreglar mi computadora"), ("ropa", "Zapatos de lona talla 37")]),
    ("hugo", "Hugo Chalá", "Tumbaco", 52, "Huertos y permacultura, Plantas y semillas", "agroecología, semillas nativas",
     [("agro", "Semillas de maíz nativo y fréjol", "envio", 5, True)], [("arte", "Guitarra")]),
    ("ines", "Inés Yépez", "La Floresta", 41, "Cuidado de niños, Educación popular", "cuidado de niños, cuentacuentos",
     [("cuidados", "Cuido a tus guaguas una tarde", "presencial", 2, False)], [("agro", "semillas")]),
    ("lucia", "Lucía Paredes", "La Floresta", 33, "Bicicletas, Ropa de segunda mano", "restauración de bicis, organización de ferias",
     [("transporte", "Bicicleta urbana restaurada", "presencial", 1, True), ("ropa", "Chompa de lana tejida a mano", "presencial", 1, True)],
     [("arte", "Fanzines"), ("cuidados", "Alguien que pasee a mi perrita los martes")]),
    ("mateo", "Mateo Simbaña", "Chillogallo", 19, "Ilustración y gráfica, Música", "ilustración, stickers",
     [("arte", "Ilustraciones y stickers por encargo", "virtual", 4, True)], [("arte", "Taller de serigrafía")]),
    ("sara", "Sara Guamán", "Cumbayá", 36, "Yoga y meditación, Comida vegana", "yoga, respiración",
     [("salud", "Clase de yoga y respiración", "presencial", 4, True)], [("alimentos", "Kombucha")]),
    ("tomas", "Tomás Vaca", "Conocoto", 30, "Comida vegana, Huertos y permacultura", "fermentos, cocina vegana",
     [("alimentos", "Kombucha y fermentos caseros", "presencial", 4, True), ("alimentos", "Taller de chucrut y kimchi", "presencial", 2, False)],
     [("salud", "Clase de yoga"), ("tecnologia", "Aprender a editar video en el celular")]),
    ("vale", "Valentina Ortiz", "Solanda", 26, "Libros y fanzines, Teatro y circo", "encuadernación, poesía",
     [("arte", "Fanzine de poesía y taller de encuadernación", "presencial", 3, True)], [("transporte", "Bicicleta")]),
    ("rafa", "Rafa Jácome", "Carcelén", 47, "Cine, Fotografía y video", "cineclub, proyección, fotografía",
     [("arte", "Cineclub en tu casa: proyección y conversa", "presencial", 2, False), ("hogar", "Préstamo de proyector y parlante", "presencial", 3, False)],
     [("arte", "Ilustración para un afiche"), ("transporte", "Que me lleven con equipos a Tumbaco")]),
]

def sample_photo(title: str, k: int):
    """Una «foto» de ejemplo (en la vida real: la foto del celular).  Se distingue
    a propósito de los afiches suprematistas de la feria."""
    from PIL import Image, ImageDraw, ImageFont
    rnd = random.Random(title + str(k))
    top = tuple(rnd.randint(150, 230) for _ in range(3))
    bot = tuple(max(0, c - rnd.randint(60, 110)) for c in top)
    img = Image.new("RGB", (800, 600))
    d = ImageDraw.Draw(img)
    for y in range(600):
        t = y / 599
        d.line([(0, y), (800, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bot)))
    d.ellipse((260, 150, 540, 430), fill=tuple(min(255, c + 30) for c in top), outline=(255, 255, 255), width=6)
    f = os.path.join(os.path.dirname(__file__), "..", "ayni", "static", "fonts", "heros-cn-bold.woff")
    big, sm = ImageFont.truetype(f, 46), ImageFont.truetype(f, 30)
    d.rectangle((0, 470, 800, 600), fill=(21, 17, 14))
    d.text((30, 482), title[:34], font=big, fill=(239, 230, 214))
    d.text((30, 540), f"foto de ejemplo {k + 1}", font=sm, fill=(245, 192, 0))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    buf.seek(0)
    return buf


def minga_poster(title, sub, when, seed):
    """Afiche constructivista con texto: así se ven las tarjetas de Minga con «afiche propio»."""
    import math
    from PIL import Image, ImageDraw, ImageFont
    rnd = random.Random(seed)
    font = os.path.join(os.path.dirname(__file__), "..", "ayni", "static", "fonts", "heros-cn-bold.woff")
    big, mid, small = (ImageFont.truetype(font, n) for n in (118, 54, 40))
    W, Hh = 900, 1200
    paper, ink, red, maiz = (239, 230, 214), (21, 17, 14), (211, 38, 28), (245, 192, 0)
    img = Image.new("RGB", (W, Hh), paper if rnd.random() < 0.6 else ink)
    d = ImageDraw.Draw(img)
    fg = ink if img.getpixel((0, 0)) == paper else paper
    d.polygon([(W, 0), (W, 760), (rnd.randint(140, 360), rnd.randint(220, 420))], fill=red)
    r = rnd.randint(130, 190)
    cx, cy = rnd.randint(200, 420), rnd.randint(230, 380)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fg)
    ang = math.radians(-14)
    x0, y0 = -40, 760
    d.polygon([(x0, y0), (x0 + 1100 * math.cos(ang), y0 + 1100 * math.sin(ang)),
               (x0 + 1100 * math.cos(ang) + 60 * math.sin(ang), y0 + 1100 * math.sin(ang) + 60), (x0, y0 + 60)], fill=maiz)
    y = 780
    for line in title.upper().split("|"):
        d.text((50, y), line, font=big, fill=fg)
        y += 122
    d.rectangle((50, y + 12, 50 + d.textlength(sub, font=mid) + 24, y + 80), fill=red)
    d.text((62, y + 16), sub, font=mid, fill=(255, 255, 255))
    d.text((50, Hh - 70), when, font=small, fill=fg)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=86)
    buf.seek(0)
    return buf


def seed_mingas(app):
    import time as _t
    day = 86400
    now = _t.time()
    base = datetime.datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    acts = [
        ("lucia", "propuesta", "minga", "Minga de huerto en La Floresta",
         "Preparar las camas de cultivo del huerto comunitario, compostar y sembrar habas y quinua. Al final, colada morada para todas.",
         "Huerto comunitario, calle Lérida, La Floresta", -0.2087, -78.4848, base + 5 * day + 9 * 3600,
         "Gente con ganas de ensuciarse las manos; familias con guaguas bienvenidas", 4, ("MINGA|DE HUERTO", "La Floresta", "trae pala")),
        ("ana", "difusion", "feria", "Feria de trueque en Casa Palenque",
         "Feria presencial de trueque: trae lo que ya no usas y lo que sabes hacer. Habrá mesa de serigrafía en vivo.",
         "Casa Palenque, Quito", None, None, base + 8 * day + 11 * 3600, "", 7, ("FERIA DE|TRUEQUE", "Casa Palenque", "entrada libre")),
        ("rafa", "propuesta", "charla", "Conversatorio: economías sin dinero",
         "Conversar sobre el ayni, la minga y el trueque digital: qué funciona, qué no y cómo cuidarnos entre todas. Proyectamos un corto al inicio.",
         "Apu Wasi, Quito", None, None, base + 3 * day + 19 * 3600, "Estudiantes, colectivos, gente curiosa", 2,
         ("ECONOMÍAS|SIN DINERO", "Conversatorio", "Apu Wasi")),
        ("gaby", "propuesta", "fiesta", "Pampamesa y música en Apu Wasi",
         "Compartir comida en pampamesa, cada quien trae un plato. Después, charango, guitarras y baile.",
         "Apu Wasi, Quito", None, None, base + 12 * day + 17 * 3600, "Quien quiera compartir comida y música", 10,
         ("PAMPA|MESA", "Música y comida", "trae un plato")),
        ("diego", "propuesta", "deporte", "Bicicletada nocturna por el Centro",
         "Rodada tranquila por el Centro Histórico para pedir ciclovías seguras. Luces y casco, por favor.",
         "Parque El Ejido, Quito", -0.2104, -78.4994, base + 6 * day + 19.5 * 3600, "Ciclistas de todo nivel", 5, None),
    ]
    clients = {}

    def cl(u):
        if u not in clients:
            c = app.test_client()
            c.post("/api/login", json={"username": u, "password": "ayni123"})
            clients[u] = c
        return clients[u]
    ids = {}
    for i, (u, kind, typ, title, obj, place, lat, lng, starts, aud, close_days, art) in enumerate(acts):
        data = {"kind": kind, "type": typ, "title": title, "objective": obj, "place": place, "audience": aud,
                "starts": str(starts), "join_until": str(min(starts - 3600, now + close_days * day))}
        if lat is not None:
            data.update(lat=str(lat), lng=str(lng))
        if art:
            dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
            dt = datetime.datetime.fromtimestamp(starts)
            fecha = f"{dias[dt.weekday()]} {dt.day} · {dt.hour}:{dt.minute:02d} · {art[2]}"
            data["poster"] = (minga_poster(art[0], art[1], fecha, title), "afiche.jpg")
        r = cl(u).post("/api/mingas", data=data, headers=H, content_type="multipart/form-data")
        ids[title] = r.json["id"]
    huerto = ids["Minga de huerto en La Floresta"]
    for u in ("ana", "hugo", "ines", "tomas", "elena"):
        cl(u).post(f"/api/mingas/{huerto}/join", headers=H)
    for u, msg in (("lucia", "¡Bienvenidas! Hay palas para seis personas; si tienes azadón, tráelo."),
                   ("hugo", "Llevo semillas de haba y quinua para todas."),
                   ("ines", "Voy con dos guaguas, ¿hay sombra?"),
                   ("lucia", "Sí, bajo el capulí. Tomás trae kombucha.")):
        cl(u).post(f"/api/mingas/{huerto}/messages", json={"body": msg}, headers=H)
    for u in ("beto", "vale", "fabian"):
        cl(u).post(f"/api/mingas/{ids['Conversatorio: economías sin dinero']}/join", headers=H)
    for u in ("sara", "mateo"):
        cl(u).post(f"/api/mingas/{ids['Pampamesa y música en Apu Wasi']}/join", headers=H)


def seed_social(app):
    """Quién sigue a quién, y «lo que hago» (historias) de algunas personas."""
    cl = {}
    for u in ("ana", "beto", "carla", "lucia", "hugo", "elena", "rafa", "gaby", "ines"):
        c = app.test_client()
        c.post("/api/login", json={"username": u, "password": "ayni123"})
        cl[u] = c
    ids = {u: cl[u].get("/api/me").json["id"] for u in cl}
    for a, bs in {"ana": ["lucia", "carla", "rafa"], "beto": ["ana", "carla"], "carla": ["ana"], "lucia": ["ana", "hugo", "ines"],
                  "hugo": ["lucia", "ana"], "elena": ["ana"], "rafa": ["ana", "gaby"], "gaby": ["rafa", "ana"], "ines": ["lucia"]}.items():
        for b in bs:
            cl[a].post(f"/api/people/{ids[b]}/follow", headers=H)
    for u, caps in {"ana": ["Taller de serigrafía en Casa Palenque", "Estampando camisas a mano", "Afiche para la feria de La Floresta"],
                    "lucia": ["Rodada de los jueves", "Arreglando frenos en el taller del barrio"],
                    "rafa": ["Cineclub en la terraza"]}.items():
        for k, cap in enumerate(caps):
            cl[u].post("/api/me/stories", data={"image": (sample_photo(cap, k), "s.jpg"), "caption": cap}, headers=H,
                       content_type="multipart/form-data")


def seed_v07(app):
    """El ejemplo de Juan (cuatro pares) y Silvia, que cuida mascotas: en Lazos,
    Juan ve dos deseos con botones y dos «en espera» hasta que cumpla una oferta."""
    people = [
        ("juan", "Juan Pérez", "La Floresta", [("educacion", "Clases de matemáticas", "ropa", "un saco"),
                                               ("educacion", "Clases de física", "alimentos", "un almuerzo"),
                                               ("educacion", "Clases de estadística", "salud", "calzar una muela"),
                                               ("educacion", "Clases de salsa", "cuidados", "cuidar al perro")]),
        ("silvia", "Silvia Andrango", "La Magdalena", [("cuidados", "Cuido mascotas y paseo perros", "arte", "Un cuadro para mi sala")]),
        ("pedro", "Pedro Cando", "Chillogallo", [("ropa", "Chompa de lana de borrego", "salud", "Un masaje para la espalda")]),
        ("rosa", "Rosa Quilumba", "Solanda", [("alimentos", "Almuerzo casero con pollo", "hogar", "Una repisa pequeña")]),
    ]
    cl = {}
    for u, name, barrio, pairs in people:
        c = app.test_client()
        c.post("/api/register", json={"accept_terms": True, "username": u, "password": "ayni123", "display_name": name, "city": "Quito",
                                      "barrio": barrio, "birth_year": 1988, "interests": [], "skills": ""})
        for oc, ot, wc, wt in pairs:
            c.post("/api/listings", json={"kind": "offer", "category": oc, "title": ot, "units": 2,
                                          "pair": {"category": wc, "title": wt}}, headers=H)
        cl[u] = c
    admin = app.test_client()
    admin.post("/api/login", json={"username": "ana", "password": "ayni123"})
    admin.post("/api/round", headers=H)


def seed_v08(app):
    """Delivery: Wilson reparte en moto.  Rosa le da a Juan un almuerzo; Juan
    pide delivery, Wilson lo toma (estima 20 min) y ya lo recogió."""
    c = app.test_client()
    c.post("/api/register", json={"accept_terms": True, "username": "wilson", "password": "ayni123", "display_name": "Wilson Tipán",
                                  "city": "Quito", "barrio": "La Magdalena", "birth_year": 1993, "interests": [], "skills": ""})
    c.post("/api/listings", json={"kind": "offer", "category": "entregas", "title": "Entregas/Delivery · Norte, Centro, Sur",
                                  "description": "Sectores: Norte, Centro, Sur\nDías: Lun, Mar, Mié, Jue, Vie\nHoras: 09:00–18:00\nVehículo: moto",
                                  "units": 5, "permanent": True,
                                  "schedule": {"dias": ["Lun", "Mar", "Mié", "Jue", "Vie"], "desde": "09:00", "hasta": "18:00"},
                                  "pair": {"category": "tecnologia", "title": "Arreglar mi celular"}}, headers=H)
    c.patch("/api/me", json={"plate": "PBA-4821"}, headers=H)      # v0.11: placa de Wilson
    cl = {}
    for u in ("juan", "rosa", "ana"):
        cl[u] = app.test_client()
        cl[u].post("/api/login", json={"username": u, "password": "ayni123"})
    # ana sigue a rosa: le llega el aviso de su nueva oferta
    rosa_id = cl["rosa"].get("/api/me").json["id"]
    cl["ana"].post(f"/api/people/{rosa_id}/follow", headers=H)
    # v0.11: las humitas de Rosa son una oferta permanente (se renuevan durante un mes, sábados y domingos)
    cl["rosa"].post("/api/listings", json={"kind": "offer", "category": "alimentos", "title": "Humitas recién hechas",
                                           "units": 3, "permanent": True,
                                           "schedule": {"dias": ["Sáb", "Dom"], "desde": "08:00", "hasta": "12:00"},
                                           "description": "Con queso y hoja de choclo. Las hago cada fin de semana.",
                                           "pair": {"category": "hogar", "title": "Macetas de barro"}}, headers=H)
    # el lazo Rosa → Juan (almuerzo), aceptado por ambas partes
    for l in cl["juan"].get("/api/loops?v=2").json["loops"]:
        e = next((e for e in l["edges"] if "Almuerzo" in e["offer"]["title"]), None)
        if not e or l["status"] != "propuesto":
            continue
        members = {m["id"] for m in l["members"]}
        for u in ("juan", "rosa"):
            cl[u].post(f"/api/loops/{l['id']}/respond", json={"accept": True}, headers=H)
        others = members - {cl["juan"].get("/api/me").json["id"], rosa_id}
        if others:
            continue
        r = cl["juan"].post("/api/listings", json={
            "kind": "offer", "category": "educacion", "title": "Una clase de ajedrez", "units": 1,
            "pair": {"category": "entregas", "title": "Delivery del almuerzo"},
            "delivery": {"edge_id": e["id"],
                         "pickup": {"lat": -0.26872, "lon": -78.53940, "addr": "Calle J y Av. Solanda, casa S12-45",
                                    "ref": "Casa esquinera azul, frente a la tienda Don Lucho"},
                         "drop": {"lat": -0.20915, "lon": -78.48514, "addr": "Madrid E14-120 y Andalucía",
                                  "ref": "Junto al Rey del Menudo, piso 2"}}}, headers=H)
        if r.status_code == 200:
            did = cl["juan"].get("/api/deliveries").json["mine"][0]["id"]
            c.post(f"/api/deliveries/{did}/accept", json={"minutes": 20}, headers=H)
            c.post(f"/api/deliveries/{did}/picked", headers=H)
        break
    # un pedido suelto, todavía sin repartidor: Pedro manda unos documentos al centro
    pedro = app.test_client()
    pedro.post("/api/login", json={"username": "pedro", "password": "ayni123"})
    pedro.post("/api/listings", json={
        "kind": "offer", "category": "oficios", "title": "Arreglo de cierres y bastas", "units": 2,
        "pair": {"category": "entregas", "title": "Delivery: unos documentos"},
        "delivery": {"item": "Unos documentos en un sobre",
                     "pickup": {"lat": -0.26250, "lon": -78.54520, "addr": "Av. Mariscal Sucre y Calle Q, S23-10",
                                "barrio": "Chillogallo"},
                     "drop": {"lat": -0.22010, "lon": -78.51230, "addr": "García Moreno N3-50 y Sucre",
                              "ref": "Frente a la Plaza Grande"}}}, headers=H)
    # v0.12: Silvia le manda a Ana una canasta; ella misma la entrega al repartidor y Ana la recibe.
    # Las dos siguen a Wilson; Ana lo ve en Delivery → Involucrado en una entrega.
    silvia = app.test_client()
    silvia.post("/api/login", json={"username": "silvia", "password": "ayni123"})
    ana_id = cl["ana"].get("/api/me").json["id"]
    r = silvia.post("/api/listings", json={
        "kind": "offer", "category": "alimentos", "title": "Pan de yuca para el desayuno", "units": 2,
        "pair": {"category": "entregas", "title": "Delivery: una canasta para Ana"},
        "delivery": {"item": "Una canasta con frutas", "sender": "yo", "receiver": ana_id,
                     "pickup": {"lat": -0.24310, "lon": -78.52020, "addr": "Av. Alonso de Angulo y Gral. Pintag",
                                "barrio": "La Magdalena", "ref": "Casa de dos pisos, puerta verde"},
                     "drop": {"lat": -0.20915, "lon": -78.48514, "addr": "Madrid E14-120 y Andalucía",
                              "barrio": "La Floresta", "ref": "Junto al Rey del Menudo, piso 2"}}}, headers=H)
    if r.status_code == 200:
        did = silvia.get("/api/deliveries").json["mine"][0]["id"]
        c.post(f"/api/deliveries/{did}/accept", json={"minutes": 25}, headers=H)
        silvia.post(f"/api/deliveries/{did}/chat", json={"body": "Ana, ya sale la canasta. ¿Estás en casa a las 11?"}, headers=H)
        cl["ana"].post(f"/api/deliveries/{did}/chat", json={"body": "Sí, aquí estoy. ¡Gracias, Silvia!"}, headers=H)
        # v0.12: Silvia califica el servicio de Wilson (lo ven ella y Wilson)
        silvia.post(f"/api/deliveries/{did}/review", json={"rating": 5, "comment": "Muy amable y puntual; cuidó la canasta. Lo recomiendo."}, headers=H)
    else:
        print("delivery de Silvia:", r.json)
    # v0.12: una Hueca en la Feria (Hugo)
    hugo = app.test_client()
    hugo.post("/api/login", json={"username": "hugo", "password": "ayni123"})
    r = hugo.post("/api/listings", json={
        "kind": "offer", "category": "huecas", "title": "Encebollado y bolones de verde", "mode": "presencial", "units": 10,
        "description": "Encebollado, bolones de queso y de chicharrón, tigrillo, jugo de naranjilla.",
        "hueca": {"name": "El Rincón del Encebollado", "place": {
            "lat": -0.20890, "lon": -78.48420, "addr": "Madrid E15-30 y Toledo", "barrio": "La Floresta",
            "ref": "Local esquinero con toldo amarillo"}},
        "pair": {"category": "oficios", "title": "Arreglo de la puerta del local"}}, headers=H)
    if r.status_code != 200:
        print("hueca de Hugo:", r.json)


def main():
    app = create_app(type("C", (Config,), {"SCHEDULER": False}))
    for u, name, barrio, age, interests, skills, offers, wants in PEOPLE:
        c = app.test_client()
        r = c.post("/api/register", json={"accept_terms": True, "username": u, "password": "ayni123", "display_name": name, "city": "Quito",
                                          "barrio": barrio, "birth_year": YEAR - age, "interests": interests, "skills": skills})
        if r.status_code != 200:
            print("ya existe:", u)
            continue
        # el par necesario: cada oferta se publica junto con un deseo
        for (cat, title, mode, units, photo), (wcat, wtitle) in zip(offers, wants):
            lid = c.post("/api/listings", json={"kind": "offer", "category": cat, "title": title, "mode": mode,
                                               "units": units, "pair": {"category": wcat, "title": wtitle},
                                               "show_photo": photo and u != "tomas"},
                         headers=H).json["id"]
            if photo:
                for k in range(2):
                    c.post(f"/api/listings/{lid}/photos", data={"photo": (sample_photo(title, k), "foto.jpg")},
                           headers=H, content_type="multipart/form-data")
        print("creada:", u)
    con = sqlite3.connect(app.config["DATABASE"])
    # La capacidad inicial ya no es igual para todas: sale de la plusvalía del barrio.
    # Fabián (González Suárez) empieza con mucho más que Elena (La Tola): en la
    # disputa por el pan, el árbitro Lotka-Volterra le da prioridad a Elena.

    # Los segundos pares se publicaron «después»: así la primera ronda arma los
    # lazos de los primeros y los segundos deseos quedan esperando en «Se busca».
    con.execute("UPDATE listings SET active=0 WHERE id IN (SELECT l.id FROM listings l WHERE l.id > (SELECT MIN(x.id) + 1 "
                "FROM listings x WHERE x.user_id=l.user_id))")
    con.commit()

    # Una primera ronda, y el triángulo camisa → inglés → muela ya cumplido, con reseñas
    clients = {}
    for u in ("ana", "beto", "carla"):
        c = app.test_client()
        c.post("/api/login", json={"username": u, "password": "ayni123"})
        clients[u] = c
    clients["ana"].post("/api/round", headers=H)
    tri = next((l for l in clients["ana"].get("/api/loops").json
                if {m["name"].split()[0] for m in l["members"]} == {"Ana", "Beto", "Carla"}), None)
    if tri:
        for c in clients.values():
            c.post(f"/api/loops/{tri['id']}/respond", json={"accept": True}, headers=H)
        codes = {}
        for c in clients.values():
            for e in c.get(f"/api/loops/{tri['id']}").json["edges"]:
                if e["mine"] == "receive":
                    codes[e["id"]] = e["code"]
        for c in clients.values():
            for e in c.get(f"/api/loops/{tri['id']}").json["edges"]:
                if e["mine"] == "give":
                    c.post(f"/api/edges/{e['id']}/fulfill", json={"code": codes[e["id"]]}, headers=H)
        notes = {"ana": "Carla fue súper cuidadosa con mi muela. Gracias por la paciencia.",
                 "beto": "La camisa estampada está hermosa, se nota el trabajo a mano.",
                 "carla": "Beto explica con calma y prepara material propio."}
        for u, c in clients.items():
            for e in c.get(f"/api/loops/{tri['id']}").json["edges"]:
                if e["mine"] == "receive":
                    c.post(f"/api/edges/{e['id']}/review", json={"rating": 5, "comment": notes[u]}, headers=H)

    con.execute("UPDATE listings SET active=1 WHERE active=0")
    con.commit()
    con.close()
    seed_mingas(app)
    seed_social(app)
    seed_v07(app)
    seed_v08(app)
    print("Listo. Entra con cualquier usuario (p. ej. ana) y la contraseña ayni123.")
    print("ana es la administradora (Yo > Moderación).")
    print("El triángulo ana-beto-carla ya está cumplido y con reseñas; hay más lazos esperando respuesta.")


if __name__ == "__main__":
    main()
