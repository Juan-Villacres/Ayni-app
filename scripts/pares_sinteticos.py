"""Genera pares de entrenamiento para afinar el bi-encoder a la tarea de Ayni.

El modelo general (paraphrase-multilingual-MiniLM-L12-v2) sabe qué frases se
parecen, pero no sabe que en un trueque importa la INTENCIÓN: «clases de
guitarra» no se sacia con «vendo guitarra», aunque hablen de lo mismo.  Aquí se
construyen miles de pares a partir de plantillas: intenciones (aprender,
conseguir un objeto, reparar, cuidar, llevar, un servicio) × grupos de
sinónimos (cerámica = alfarería, computadora = laptop, perro = perrita…).

  · misma intención y mismo grupo           → 1  (sí sacia)
  · misma intención y grupo distinto        → 0  (clases de inglés ≠ clases de francés)
  · intención distinta sobre el mismo objeto → 0  (arreglar la computadora ≠ vendo computadora)

Los pares escritos a mano (data/pares_etiquetados.csv) NO se usan aquí: quedan
para evaluar con honestidad si el afinado generaliza a frases reales.
"""
from __future__ import annotations

import random

# grupos de sinónimos por tipo de cosa
SABERES = [
    ["cerámica", "alfarería", "modelado en barro", "torno de cerámica"],
    ["inglés", "idioma inglés", "english"],
    ["francés", "idioma francés"],
    ["kichwa", "quichua"],
    ["alemán"],
    ["matemáticas", "cálculo", "álgebra", "mate"],
    ["física"],
    ["química"],
    ["guitarra", "guitarra acústica"],
    ["piano", "teclado"],
    ["violín"],
    ["canto", "técnica vocal"],
    ["baile", "salsa", "bachata", "danza"],
    ["natación", "nadar"],
    ["cocina", "gastronomía", "cocinar"],
    ["repostería", "pastelería", "hacer tortas"],
    ["programación", "python", "programar"],
    ["dibujo", "ilustración", "dibujar"],
    ["pintura al óleo", "acuarela", "pintura artística"],
    ["tejido", "crochet", "tejer", "palillos"],
    ["costura", "corte y confección", "coser"],
    ["yoga"],
    ["equitación", "montar a caballo"],
    ["fotografía", "tomar fotos"],
    ["ajedrez"],
    ["manejo", "conducir", "aprender a manejar"],
    ["carpintería", "trabajar la madera"],
    ["huerto urbano", "agricultura urbana", "sembrar hortalizas"],
]
OBJETOS = [
    ["computadora", "laptop", "PC", "portátil"],
    ["celular", "teléfono", "smartphone"],
    ["bicicleta", "bici"],
    ["refrigeradora", "nevera", "refri"],
    ["lavadora"],
    ["zapatos", "calzado", "zapatillas"],
    ["chompa", "saco de lana", "suéter", "abrigo"],
    ["camisa", "blusa"],
    ["pantalón", "jean"],
    ["vestido"],
    ["mesa", "mesa de comedor"],
    ["silla", "sillas"],
    ["cama", "colchón"],
    ["guitarra"],
    ["libros", "libro"],
    ["cuadro", "pintura para la sala"],
    ["juguetes", "juguete"],
    ["televisor", "tele", "TV"],
    ["licuadora"],
    ["reloj"],
    ["moto"],
    ["plantas", "plantas de interior", "macetas"],
    ["semillas", "semillas nativas"],
    ["abono", "compost", "humus"],
    ["miel de abeja", "miel"],
    ["mermelada"],
    ["pan", "pan casero", "pan de masa madre"],
    ["almuerzo", "almuerzo casero", "comida casera", "seco de pollo"],
    ["torta", "pastel", "torta de cumpleaños"],
    ["verduras", "hortalizas", "legumbres"],
    ["huevos", "huevos de campo"],
    ["café", "café tostado"],
]
REPARABLES = {"computadora", "celular", "bicicleta", "refrigeradora", "lavadora", "zapatos", "chompa", "camisa",
              "pantalón", "vestido", "mesa", "silla", "televisor", "licuadora", "reloj", "moto", "guitarra"}
SERES = [
    ["perro", "perrita", "perrito", "can"],
    ["gato", "gatita", "gatito", "minino"],
    ["abuelita", "abuelo", "adulto mayor", "persona mayor"],
    ["hijo", "hija", "niño pequeño", "bebé"],
    ["plantas", "jardín"],
]
SERVICIOS = [
    ["corte de cabello", "peluquería", "cortarme el pelo", "barbería"],
    ["masaje", "masajes", "masaje relajante"],
    ["consulta odontológica", "dentista", "calzar una muela", "limpieza dental"],
    ["consulta psicológica", "psicóloga", "terapia psicológica"],
    ["consulta médica", "médico general", "control de salud"],
    ["asesoría legal", "abogada", "abogado"],
    ["contabilidad", "contadora", "declaración de impuestos"],
    ["planos de casa", "arquitecto", "diseño arquitectónico"],
    ["gasfitería", "plomero", "arreglar una fuga"],
    ["electricista", "instalación eléctrica", "arreglar un enchufe"],
    ["pintar paredes", "pintor de casas", "pintura de interiores"],
    ["cerrajería", "cambiar una chapa", "cerrajero"],
    ["limpieza de casa", "limpieza del departamento", "aseo del hogar"],
    ["mudanza", "flete", "camioneta para mudanza"],
    ["fotos de eventos", "fotógrafo de bodas", "fotografía de eventos"],
    ["música para fiestas", "dj para eventos", "animación musical"],
    ["diseño de páginas web", "hacer una página web", "desarrollo web"],
    ["traducción de documentos", "traductora", "traducciones"],
    ["manicure", "arreglo de uñas", "pedicure"],
]

W_APRENDER = ["clases de {x}", "aprender {x}", "quiero aprender {x}", "necesito clases de {x}", "un taller de {x}",
              "que alguien me enseñe {x}", "clases de {x} para mi hija"]
O_ENSENAR = ["doy clases de {x}", "enseño {x}", "taller de {x}", "profesora de {x}", "clases de {x} para todas las edades",
             "tutorías de {x}", "instructor de {x}"]
W_OBJETO = ["un {x}", "una {x}", "necesito {x}", "busco {x}", "{x}", "me hace falta {x}"]
O_OBJETO = ["vendo {x}", "regalo {x}", "tengo {x} para dar", "{x} en buen estado", "{x} casero", "ofrezco {x}"]
W_REPARAR = ["arreglar mi {x}", "reparar mi {x}", "mi {x} está dañado", "que me arreglen la {x}", "reparación de mi {x}"]
O_REPARAR = ["reparación de {x}", "arreglo {x}", "técnico en {x}", "reparo {x} a domicilio", "servicio técnico de {x}"]
W_CUIDAR = ["cuidar a mi {x}", "que cuiden a mi {x}", "alguien que cuide a mi {x}", "que saquen a pasear a mi {x}"]
O_CUIDAR = ["cuido {x}", "cuidado de {x}", "cuido tu {x} en tu casa", "paseo y cuido {x}"]
W_LLEVAR = ["que lleven {x} a mi casa", "que me traigan {x}", "llevar {x} al otro lado de la ciudad"]
O_LLEVAR = ["delivery en moto", "entregas a domicilio", "repartidor con moto", "mensajería y encomiendas",
            "llevo pedidos por todo Quito"]
W_SERV = ["{x}", "necesito {x}", "busco {x}", "quiero {x}"]
O_SERV = ["{x}", "ofrezco {x}", "servicio de {x}", "{x} a domicilio"]


def generate(n_pos=1600, n_neg=2400, seed=11):
    rnd = random.Random(seed)
    pos, neg = [], []
    fam = [
        (SABERES, W_APRENDER, O_ENSENAR),
        (OBJETOS, W_OBJETO, O_OBJETO),
        ([g for g in OBJETOS if g[0] in REPARABLES], W_REPARAR, O_REPARAR),
        (SERES, W_CUIDAR, O_CUIDAR),
        (SERVICIOS, W_SERV, O_SERV),
    ]
    T = lambda tpl, x: tpl.format(x=x)  # noqa: E731
    for _ in range(n_pos):
        groups, wt, ot = rnd.choice(fam)
        g = rnd.choice(groups)
        pos.append((T(rnd.choice(wt), rnd.choice(g)), T(rnd.choice(ot), rnd.choice(g)), 1))
    # llevar: cualquier cosa ↔ delivery
    for _ in range(n_pos // 10):
        g = rnd.choice(OBJETOS)
        pos.append((T(rnd.choice(W_LLEVAR), rnd.choice(g)), rnd.choice(O_LLEVAR), 1))
    while len(neg) < n_neg:
        kind = rnd.random()
        if kind < 0.5:              # misma intención, otra cosa
            groups, wt, ot = rnd.choice(fam)
            g1, g2 = rnd.sample(groups, 2)
            neg.append((T(rnd.choice(wt), rnd.choice(g1)), T(rnd.choice(ot), rnd.choice(g2)), 0))
        elif kind < 0.9:            # misma cosa, otra intención
            x = rnd.choice([g for g in OBJETOS if g[0] in REPARABLES])
            a, b = rnd.sample([(W_OBJETO, O_OBJETO), (W_REPARAR, O_REPARAR), (W_APRENDER, O_ENSENAR)], 2)
            if (a[0] is W_APRENDER or b[0] is W_APRENDER) and x[0] not in ("guitarra",):
                continue
            neg.append((T(rnd.choice(a[0]), rnd.choice(x)), T(rnd.choice(b[1]), rnd.choice(x)), 0))
        else:                       # pedir que lleven algo ≠ vender ese algo / ≠ delivery cuando se pide un objeto
            g = rnd.choice(OBJETOS)
            if rnd.random() < 0.5:
                neg.append((T(rnd.choice(W_LLEVAR), rnd.choice(g)), T(rnd.choice(O_OBJETO), rnd.choice(g)), 0))
            else:
                neg.append((T(rnd.choice(W_OBJETO), rnd.choice(g)), rnd.choice(O_LLEVAR), 0))
    out = list(dict.fromkeys(pos + neg))
    rnd.shuffle(out)
    return out


if __name__ == "__main__":
    ps = generate()
    print(len(ps), "pares;", sum(p[2] for p in ps), "positivos")
    for p in ps[:15]:
        print(p)
