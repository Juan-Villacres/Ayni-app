"""
Compatibilidad entre ofertas y deseos.

Requisito de base (tu propuesta): disponibilidad.  Una oferta O de la persona
A es compatible con un deseo D de la persona B si:
  1. A != B
  2. la modalidad lo permite (presencial => misma ciudad; virtual o envío => cualquiera)
  3. afinidad semántica (engine/semantic.py):
       - misma categoría: afinidad >= 0.45
       - categorías distintas: afinidad >= 0.80 (solo coincidencias muy claras)
     Un deseo sin palabras útiles ("algo de ropa") acepta cualquier oferta de su categoría.

La afinidad es un número en (0, 1] que solo se usa como desempate; quien
decide una disputa es siempre el árbitro Lotka-Volterra.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import semantic
from .semantic import normalize, tokens  # noqa: F401  (se reexportan)


@dataclass
class Offer:
    id: int
    user_id: int
    category: str
    title: str
    keywords: str = ""
    description: str = ""
    mode: str = "presencial"     # presencial | virtual | envio
    city: str = ""
    created: float = 0.0
    vec: tuple | None = None     # embedding opcional
    hueca: bool = False          # v0.12.14: la descripción es su menú (platos que se comparan uno por uno)

    def text(self) -> str:
        return f"{self.title} {self.keywords} {self.description}"

    def alts(self) -> list[str]:
        """v0.12.14: en una hueca, cada plato del menú cuenta por sí solo."""
        if not self.hueca:
            return []
        return [d for d in semantic.split_items(self.description) if semantic.normalize(d) != semantic.normalize(self.title)]

    def bi_text(self) -> str:
        """Lo que leen los modelos: título y palabras clave (como al entrenar)."""
        return f"{self.title} {self.keywords or ''}".strip()


@dataclass
class Want:
    id: int
    user_id: int
    category: str
    title: str
    keywords: str = ""
    city: str = ""
    created: float = 0.0
    vec: tuple | None = None

    def text(self) -> str:
        return f"{self.title} {self.keywords}"

    def bi_text(self) -> str:
        return f"{self.title} {self.keywords or ''}".strip()

    def alts(self) -> list[str]:
        """v0.12.14: en comida, cada opción del deseo («seco de pollo, chuleta, asados») cuenta
        por sí sola, junto con el título: basta que la oferta cumpla una."""
        items = semantic.split_items(self.keywords)
        if len(items) < 2:
            return []
        return [f"{self.title} {k}" for k in items]


def same_city(a: str, b: str) -> bool:
    """Misma ciudad.  Si alguna persona no dijo su ciudad, no se descarta el match
    (antes eso dejaba fuera a quien no la escribió)."""
    na, nb = normalize(a).replace(",", " ").split(), normalize(b).replace(",", " ").split()
    if not na or not nb:
        return True
    return na[0] == nb[0]


def compatible(o: Offer, w: Want) -> float | None:
    """Devuelve la afinidad (0,1] o None si no son compatibles."""
    if o.user_id == w.user_id:
        return None
    if o.mode == "presencial" and not same_city(o.city, w.city):
        return None
    same = o.category == w.category
    if same and not tokens(w.text()):
        return 0.5                      # deseo genérico de la categoría
    related = semantic.related_categories(o.category, w.category)
    food = related and (o.category in semantic.FOOD_CATS or w.category in semantic.FOOD_CATS)
    # v0.12.14: quien pide «un almuerzo» o «algo de comer» sin decir cuál, lo sacia una hueca
    # (allí se come) o una oferta que sea una comida preparada que lo diga («seco de pollo de almuerzo»)
    if food and semantic.meal_generic(w.text()):
        if o.category == "huecas" or any(t in semantic.MEAL_WORDS for t in semantic.normalize(o.text()).split()):
            return 0.6
    # v0.8: con bi-encoder, la decisión la toma el modelo híbrido
    r = semantic.hybrid_decide(w.bi_text(), o.bi_text(), w.vec, o.vec, related)
    if r is not None:
        p, threshold = r
        if p < threshold and food:
            # v0.12.14: en comida, se compara también cada plato del menú de la hueca y cada
            # opción del deseo; vale la mejor pareja (el coseno descarta antes lo lejano)
            wl = [(w.bi_text(), w.vec)] + [(t, semantic.text_vec(t)) for t in w.alts()]
            ol = [(o.bi_text(), o.vec)] + [(t, semantic.text_vec(t)) for t in o.alts()]
            for wt, wv in wl:
                for ot, ov in ol:
                    if (wt, ov) == (w.bi_text(), o.vec) or not wv or not ov:
                        continue
                    r2 = semantic.hybrid_decide(wt, ot, wv, ov, related)
                    if r2 and r2[0] >= r2[1] and r2[0] > p:
                        p, threshold = r2
                        if p >= 0.9:
                            break
        return p if p >= threshold else None
    # sin vectores (modelo no instalado): solo el léxico, como en la v0.7
    if food:
        for d in o.alts():
            for wt in [w.text()] + w.alts():
                if semantic.score(wt, d) >= semantic.SAME_CATEGORY:
                    return semantic.score(wt, d)
    if same:
        s = semantic.score(w.text(), o.text(), w.vec, o.vec)
        return s if s >= semantic.SAME_CATEGORY else None
    # categorías distintas: cuenta la afinidad sin el empujón del ancla
    raw, _ = semantic.lexical_detail(w.text(), o.text())
    s = max(raw, semantic.embedding_score(w.vec, o.vec))
    return s if s >= semantic.CROSS_CATEGORY else None
