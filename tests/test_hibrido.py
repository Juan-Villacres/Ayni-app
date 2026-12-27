"""v0.8: el emparejamiento híbrido (bi-encoder + cross-encoder + reglas).

Dos grupos de pruebas:
  · cableado (siempre corren): con un bi-encoder de mentira se verifica que la
    decisión la toma el modelo híbrido, que se respeta el piso de recuperación
    y que la salvaguarda de la acción faltante manda.
  · con los modelos reales (corren solo si están instalados en modelos/): los
    casos que la comunidad reportó tienen que salir bien.
"""
import os

import pytest

from ayni.engine import semantic as S
from ayni.engine.matching import Offer, Want, compatible


class FakeEmbedder:
    """Vectores 2D a mano: el coseno es el que uno quiera."""
    available, tag, error = True, "falso", ""

    def __init__(self, table):
        self.table = table

    def encode(self, t):
        return self.table.get(t, [1.0, 0.0])

    def encode_many(self, ts):
        return [self.encode(t) for t in ts]


PARAMS = {"recuperacion": 0.3,
          "sin_reranker": {"features": ["cos", "lex", "missing_action", "uncovered", "same_cat"],
                           "w": {"cos": 8.0, "lex": 0.0, "missing_action": 0.0, "uncovered": 0.0, "same_cat": 0.0},
                           "b": -4.0, "threshold": 0.5}}


@pytest.fixture
def fake():
    old_e, old_h, old_r = S._EMB, S._HYB, S._RR
    S.set_hybrid_params(PARAMS)
    S.set_reranker(S.Reranker(None))
    yield
    S._EMB, S._HYB, S._RR = old_e, old_h, old_r


def pair(want, offer, wv, ov, wc="educacion", oc="educacion"):
    return compatible(Offer(1, 1, oc, offer, city="Quito", vec=ov), Want(2, 2, wc, want, city="Quito", vec=wv))


def test_el_bi_encoder_encuentra_sinonimos_que_el_lexico_no_conoce(fake):
    # «alfarería» no está en el léxico; el bi-encoder los pone cerca (coseno 0.9)
    assert pair("clases de alfarería", "doy clases de cerámica", [1, 0], [0.9, 0.4359]) is not None


def test_piso_de_recuperacion(fake):
    # coseno 0.2 < 0.3: el bi-encoder lo descarta sin consultar nada más
    assert pair("clases de alfarería", "doy clases de cerámica", [1, 0], [0.2, 0.98]) is None


def test_salvaguarda_accion_faltante(fake):
    # aunque los vectores estén pegados, «arreglar» no se sacia con «usada»
    assert pair("arreglar mi computadora", "computadora usada", [1, 0], [1, 0], "tecnologia", "tecnologia") is None


def test_sin_modelo_se_usa_el_lexico():
    old = S._HYB
    S.set_hybrid_params({})
    try:
        assert pair("clases de inglés", "profesora de inglés", None, None) is not None
        assert pair("clases de inglés", "clases de francés", None, None) is None
    finally:
        S._HYB = old


def test_categorias_vecinas_y_otros():
    assert S.related_categories("salud", "profesional")
    assert S.related_categories("otros", "cuidados")
    assert not S.related_categories("ropa", "tecnologia")


# ------------------------------------------------------------ con los modelos reales
REAL = os.path.isdir(os.path.join(S.ROOT, "modelos", "minilm-ayni")) or os.path.isdir(os.path.join(S.ROOT, "modelos", "minilm"))
real = pytest.mark.skipif(not REAL or not S.embedder().available, reason="modelos no instalados en modelos/")

COMUNIDAD_SI = [
    ("clases de alfarería", "doy clases de cerámica", "educacion", "educacion"),
    ("Cuidar GAto", "Cuidar GAto", "cuidados", "cuidados"),
    ("cuidar a mi gato", "Cuido mascotas y paseo perros", "cuidados", "cuidados"),
    ("quiero que saquen a pasear a mi perro", "cuido mascota", "otros", "cuidados"),
    ("calzar una muela", "odontóloga", "salud", "profesional"),
    ("equitación", "clases de montar a caballo", "educacion", "educacion"),
    ("un saco", "chompa de lana", "ropa", "ropa"),
]
COMUNIDAD_NO = [
    ("un almuerzo", "Pan de masa madre recién horneado", "alimentos", "alimentos"),
    ("Clases de inglés", "clases de francés", "educacion", "educacion"),
    ("arreglar mi computadora", "computadora usada", "tecnologia", "tecnologia"),
    ("clases de salsa", "salsa de tomate casera", "educacion", "alimentos"),
    ("clases de cerámica", "vendo cerámica para el piso", "educacion", "hogar"),
]


@real
@pytest.mark.parametrize("w,o,wc,oc", COMUNIDAD_SI)
def test_real_si(w, o, wc, oc):
    e = S.embedder()
    assert pair(w, o, e.encode(w), e.encode(o), wc, oc) is not None


@real
@pytest.mark.parametrize("w,o,wc,oc", COMUNIDAD_NO)
def test_real_no(w, o, wc, oc):
    e = S.embedder()
    assert pair(w, o, e.encode(w), e.encode(o), wc, oc) is None
