"""
Medidas de monopolio y ciclos económicos (supuestos 2-5 del artículo).

- Varianza de la capacidad de trueque: indicador del artículo.
- Coeficiente de Gini: indicador complementario, adimensional y comparable
  entre comunidades de distinto tamaño.
- Ciclo: empieza al reiniciar capacidades y termina cuando la varianza
  alcanza su mínimo.  En línea no se sabe que fue un mínimo hasta que la
  varianza sube; usamos un detector con paciencia.
- Bonus de reciprocidad (Discusión del artículo): quien tuvo tiempo relativo
  (tiempo hasta recibir / tiempo hasta dar) mayor que 1 recibe en el ciclo
  siguiente un coeficiente de mutualismo mayor.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, pvariance


def variance(xs: list[float]) -> float:
    return pvariance(xs) if len(xs) > 1 else 0.0


def gini(xs: list[float]) -> float:
    xs = sorted(max(0.0, x) for x in xs)
    n = len(xs)
    s = sum(xs)
    if n < 2 or s == 0:
        return 0.0
    cum = sum((i + 1) * x for i, x in enumerate(xs))
    return (2 * cum) / (n * s) - (n + 1) / n


@dataclass
class CycleDetector:
    """Detecta el mínimo de varianza: cierra el ciclo cuando, tras al menos
    `min_points` mediciones, la varianza supera el mínimo en `tol` (relativo)
    durante `patience` mediciones seguidas."""
    patience: int = 3
    tol: float = 0.05
    min_points: int = 5
    history: list[float] = field(default_factory=list)

    def push(self, v: float) -> bool:
        self.history.append(v)
        h = self.history
        if len(h) < self.min_points + self.patience:
            return False
        vmin = min(h)
        i_min = h.index(vmin)
        tail = h[-self.patience:]
        return i_min < len(h) - self.patience and all(t > vmin * (1 + self.tol) + 1e-9 for t in tail)


def reciprocity_bonus(wait_receive: list[float], wait_give: list[float],
                      lam: float = 0.5, cap: float = 1.0) -> tuple[float, float]:
    """Devuelve (tiempo_relativo, bonus).  bonus = lam*(rho-1) acotado a [0, cap]."""
    if not wait_receive or not wait_give:
        return (0.0, 0.0)
    tg = mean(wait_give)
    rho = mean(wait_receive) / tg if tg > 0 else 0.0
    return rho, max(0.0, min(cap, lam * (rho - 1.0)))


def jubilee(capacity: float, k0: float, eta: float) -> float:
    """Al cerrar un ciclo, la capacidad se relaja hacia el equilibrio k0.
    eta = 1 reinicia a todos en k0 (como el artículo, sin datos de riqueza);
    eta = 0 no toca nada."""
    return k0 + (capacity - k0) * (1.0 - eta)
