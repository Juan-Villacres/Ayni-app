"""
La feria digital: ordenar ofertas (y pedidos) por afinidad con cada persona.

Cada persona tiene un "perfil de búsqueda", que es una lista de consultas
con un peso:

    Feria de ofertas  (¿qué me puede antojar?)
        últimos deseos publicados ........ peso 1.0
        intereses declarados al registrarse  0.8

    Menú de pedidos   (¿a quién podría ayudar?)
        lo que sé hacer / mi oficio ....... 1.0
        mis ofertas activas ................. 1.0
        mis intereses ....................... 0.7
        mis últimos deseos .................. 0.6  (gente que busca lo mismo que yo)

La afinidad de una publicación es  max_q  peso_q · S(q, publicación),
donde S es la misma afinidad semántica que usa el motor de intercambio
(engine/semantic.py).  Se muestran primero las más afines y, al seguir
bajando, las que tienen una relación semántica cada vez menor: así la feria
empieza por lo tuyo y se abre poco a poco al resto de la red.

Esto NO decide quién recibe qué: solo ordena lo que ves.  Las asignaciones
las sigue haciendo el árbitro Lotka-Volterra en cada ronda.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .engine import semantic


@dataclass
class Query:
    text: str
    weight: float
    source: str        # "pedido", "interés", "oficio", "oferta"


def split_list(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,;\n/]+", text or "") if len(p.strip()) >= 3]


def score_item(item_text: str, queries: list[Query], query_is_want: bool) -> tuple[float, Query | None]:
    """query_is_want=True: la consulta es un deseo y el ítem una oferta (¿me cubre?).
    False: el ítem es un deseo ajeno y la consulta es lo que yo sé hacer."""
    best, best_q = 0.0, None
    for q in queries:
        if query_is_want:
            s = semantic.lexical_score(q.text, item_text)
        else:
            s = semantic.lexical_score(item_text, q.text)
        s *= q.weight
        if s > best:
            best, best_q = s, q
    return best, best_q


def reason(q: Query | None, score: float) -> str:
    if not q or score < 0.5:          # solo se explica una afinidad clara
        return ""
    return {"pedido": f"Por lo que buscas: «{q.text}»", "interés": f"Te interesa {q.text.lower()}",
            "oficio": f"Sabes de {q.text.lower()}", "oferta": f"Tú ofreces «{q.text}»"}[q.source]
