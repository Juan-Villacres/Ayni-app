"""El corazón de Ayni: ¿esta oferta sirve para este deseo?  Casos reales."""
import pytest

from ayni.engine.matching import Offer, Want, compatible
from ayni.engine.semantic import stem

MATCH = [
    ("un plato de hornado", "Almuerzos caseros", "alimentos", "alimentos"),
    ("un almuerzo", "Almuerzo casero con pollo", "alimentos", "alimentos"),
    ("quiero que saquen a pasear a mi perro", "cuido mascota", "otros", "cuidados"),
    ("Alguien que pasee a mi perrita los martes", "Cuido mascotas", "cuidados", "cuidados"),
    ("cuidar al perro", "cuidado de mascota", "cuidados", "cuidados"),
    ("cuidar al perro", "paseador de perros", "cuidados", "cuidados"),
    ("equitación", "clases de montar a caballo", "educacion", "educacion"),
    ("calzar una muela", "servicio odontológico", "salud", "salud"),
    ("calzar una muela", "odontóloga", "salud", "profesional"),
    ("un almuerzo", "almuerzo con pollo", "alimentos", "alimentos"),
    ("almuerzo con pollo", "almuerzo casero", "alimentos", "alimentos"),
    ("pantalón rojo talla M", "pantalón fucsia talla M", "ropa", "ropa"),
    ("un saco", "chompa de lana", "ropa", "ropa"),
    ("clases de salsa", "clases de bachata y salsa", "educacion", "arte"),
    ("Clases de inglés", "2 horas de clases de inglés", "educacion", "educacion"),
    ("Clases de inglés", "inglés conversacional", "educacion", "educacion"),
    ("arreglar fugas de agua", "gasfitería", "oficios", "oficios"),
    ("asesoría jurídica", "abogada laboral", "profesional", "profesional"),
    ("Clases de estadística", "clases de matemáticas", "educacion", "educacion"),
    ("arreglar mi computadora", "formateo y mantenimiento de computadoras", "tecnologia", "tecnologia"),
]
NO_MATCH = [
    ("un almuerzo", "Pan de masa madre recién horneado", "alimentos", "alimentos"),
    ("calzar una muela", "calzado deportivo", "salud", "ropa"),
    ("clases de salsa", "salsa de tomate casera", "educacion", "alimentos"),
    ("Clases de inglés", "clases de francés", "educacion", "educacion"),
    ("pasear a mi perro", "clases de física", "cuidados", "educacion"),
    ("un saco", "pantalón jean", "ropa", "ropa"),
    ("libros de cocina", "software libre", "educacion", "tecnologia"),
    ("arreglar mi computadora", "computadora usada", "tecnologia", "tecnologia"),
    ("almuerzo", "zapatos", "alimentos", "ropa"),
    ("fisioterapia", "clases de física", "salud", "educacion"),
]


def comp(w, o, cw, co):
    return compatible(Offer(1, 1, co, o, city="Quito"), Want(2, 2, cw, w, city="Quito"))


@pytest.mark.parametrize("w,o,cw,co", MATCH)
def test_should_match(w, o, cw, co):
    assert comp(w, o, cw, co) is not None, f"{w!r} debería emparejar con {o!r}"


@pytest.mark.parametrize("w,o,cw,co", NO_MATCH)
def test_should_not_match(w, o, cw, co):
    assert comp(w, o, cw, co) is None, f"{w!r} NO debería emparejar con {o!r}"


def test_stemmer_collapses_forms():
    assert stem("cuido") == stem("cuidar") == stem("cuidado")
    assert stem("pasear") == stem("pasee") == stem("paseo")
    assert stem("perrita") == stem("perros") == stem("perro")
    assert stem("muelas") == stem("muela")
    assert stem("calzado") != stem("calzar")


def test_missing_city_does_not_block():
    o, w = Offer(1, 1, "salud", "odontóloga", city=""), Want(2, 2, "salud", "calzar una muela", city="Quito")
    assert compatible(o, w) is not None
