"""
Árbitro Lotka-Volterra mutualista.

Implementa el mecanismo del artículo
  Villacrés, J. "Agent-Based Model and Machine Learning for the Analysis of
  Barter Regulated by Lotka-Volterra Equations in an Artificial Society".

Cuando dos (o más) personas desean el mismo bien o servicio, la capacidad de
trueque de cada una hace el papel de la población de una especie en el sistema
mutualista:

    dx/dt = r_a * x * (1 - alpha * x + beta_a * y)
    dy/dt = r_b * y * (1 + beta_b * x - gamma * y)

con los parámetros del repositorio original
    [r1, r2, alpha, beta, delta, gamma] = [0.01, 0.01, 0.2, 0.1, 0.1, 0.2].

Se evalúa el lado derecho con las capacidades del presente (tal como lo
describe el texto del artículo) y el bien se asigna a quien tenga la mayor
derivada.  Opcionalmente (horizon > 0) se integra primero el sistema durante
`horizon` unidades de tiempo, como hace el cuaderno `Final_LV_RF_con_contador`.

Extensión (sección 4, Discusión del artículo): quien en el ciclo anterior
esperó más para recibir que para dar (tiempo relativo > 1) recibe un
coeficiente de mutualismo mayor, beta_i = beta * (1 + bonus_i).  Ver
`fairness.py`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Sequence


@dataclass(frozen=True)
class LVParams:
    r: float = 0.01        # tasa de crecimiento (r1 = r2)
    alpha: float = 0.2     # competencia intraespecífica de x  (alpha)
    gamma: float = 0.2     # competencia intraespecífica de y  (gamma)
    beta: float = 0.1      # mutualismo base (beta = delta)
    horizon: float = 0.0   # 0 => evaluar en el presente (texto del artículo)

    @property
    def equilibrium(self) -> float:
        """Equilibrio simétrico no trivial x* = y* = 1 / (alpha - beta)."""
        return 1.0 / (self.alpha - self.beta)


@dataclass
class Candidate:
    """Una persona que desea el bien en disputa."""
    user_id: int
    capacity: float               # capacidad de trueque (proyectada)
    bonus: float = 0.0            # bonus de reciprocidad del ciclo anterior
    want_id: int | None = None
    waited: float = 0.0           # antigüedad del deseo (desempate FIFO)
    score: float = 1.0            # afinidad semántica oferta-deseo


@dataclass
class Duel:
    a: int
    b: int
    xa: float
    xb: float
    dxa: float
    dxb: float
    winner: int


def rhs(x: float, y: float, p: LVParams, beta_x: float, beta_y: float):
    """Lado derecho del sistema mutualista (función `sim` del repositorio)."""
    dx = p.r * x * (1 - p.alpha * x + beta_x * y)
    dy = p.r * y * (1 + beta_y * x - p.gamma * y)
    return dx, dy


def _integrate(x: float, y: float, p: LVParams, bx: float, by: float):
    """Integra el sistema durante p.horizon (odeint si hay SciPy, si no RK4)."""
    try:
        import numpy as np
        from scipy.integrate import odeint

        def f(v, _t):
            return rhs(v[0], v[1], p, bx, by)

        sol = odeint(f, [x, y], np.linspace(0.0, p.horizon, 50))
        return float(sol[-1, 0]), float(sol[-1, 1])
    except ImportError:  # pragma: no cover - respaldo sin SciPy
        n = max(10, int(p.horizon * 10))
        h = p.horizon / n
        for _ in range(n):
            k1 = rhs(x, y, p, bx, by)
            k2 = rhs(x + h / 2 * k1[0], y + h / 2 * k1[1], p, bx, by)
            k3 = rhs(x + h / 2 * k2[0], y + h / 2 * k2[1], p, bx, by)
            k4 = rhs(x + h * k3[0], y + h * k3[1], p, bx, by)
            x += h / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
            y += h / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        return x, y


def duel(a: Candidate, b: Candidate, p: LVParams) -> Duel:
    """Decide entre dos personas que desean lo mismo."""
    bx = p.beta * (1 + a.bonus)
    by = p.beta * (1 + b.bonus)
    x, y = max(a.capacity, 0.0), max(b.capacity, 0.0)
    if p.horizon > 0:
        x, y = _integrate(x, y, p, bx, by)
    dx, dy = rhs(x, y, p, bx, by)
    if abs(dx - dy) > 1e-12:
        winner = a if dx > dy else b
    else:
        # Desempate: mayor bonus, luego quien espera hace más tiempo.
        winner = max((a, b), key=lambda c: (c.bonus, c.waited, -c.user_id))
    return Duel(a.user_id, b.user_id, x, y, dx, dy, winner.user_id)


def rank(cands: Sequence[Candidate], p: LVParams) -> tuple[list[Candidate], list[Duel]]:
    """
    Ordena a los candidatos con un torneo de duelos LV por pares (Copeland).

    El artículo resuelve disputas entre un par de personas; con n>2
    interesados se juegan todos los duelos por pares y se ordena por número
    de victorias.  Cada duelo aplica el criterio del artículo tal cual: gana
    quien tiene la mayor derivada evaluada con las capacidades del presente.
    """
    cands = list(cands)
    if len(cands) <= 1:
        return cands, []
    wins = {c.user_id: 0 for c in cands}
    duels: list[Duel] = []
    for a, b in combinations(cands, 2):
        d = duel(a, b, p)
        wins[d.winner] += 1
        duels.append(d)
    ordered = sorted(
        cands,
        key=lambda c: (-wins[c.user_id], -c.bonus, -c.waited, -c.score, c.user_id),
    )
    return ordered, duels
