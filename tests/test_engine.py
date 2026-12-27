import random

from ayni.engine import (Candidate, ClearingConfig, CycleDetector, LVParams, Offer,
                          UserState, Want, clear, duel, gini, rank, rhs)

P = LVParams()


def test_equilibrium_is_ten():
    assert abs(P.equilibrium - 10) < 1e-12
    dx, dy = rhs(10, 10, P, P.beta, P.beta)
    assert abs(dx) < 1e-12 and abs(dy) < 1e-12


def test_analytic_threshold():
    """Con parámetros simétricos: dx - dy = r (x - y)(1 - alpha (x + y)).
    El término mutualista beta se cancela."""
    for _ in range(500):
        x, y = random.uniform(0, 60), random.uniform(0, 60)
        dx, dy = rhs(x, y, P, P.beta, P.beta)
        assert abs((dx - dy) - P.r * (x - y) * (1 - P.alpha * (x + y))) < 1e-9


def test_lower_capacity_wins_above_threshold():
    d = duel(Candidate(1, 20), Candidate(2, 5), P)
    assert d.winner == 2
    # por debajo de x + y = 1/alpha = 5 gana la mayor (régimen logístico)
    d = duel(Candidate(1, 1), Candidate(2, 3), P)
    assert d.winner == 2


def test_bonus_breaks_symmetry():
    # misma capacidad: gana quien tiene bonus de reciprocidad
    d = duel(Candidate(1, 10), Candidate(2, 10, bonus=0.5), P)
    assert d.winner == 2


def test_rank_tournament():
    order, duels = rank([Candidate(1, 30), Candidate(2, 8), Candidate(3, 15)], P)
    assert [c.user_id for c in order] == [2, 3, 1]
    assert len(duels) == 3


def triangle():
    U = {i: UserState(i, 10, 9) for i in (1, 2, 3)}
    offers = [Offer(1, 1, "ropa", "Camisa de algodón", city="Quito"),
              Offer(2, 2, "educacion", "Clases de inglés", mode="virtual"),
              Offer(3, 3, "salud", "Calzar una muela", city="Quito")]
    wants = [Want(11, 1, "salud", "calzar muela", city="Quito"),
             Want(12, 2, "ropa", "camisa", city="Quito"),
             Want(13, 3, "educacion", "inglés", city="Quito")]
    return U, offers, wants


def test_triangle_loop():
    """v0.13: el círculo de tres igual se cierra, pero como tres lazos de dos personas
    (en «Mis lazos» nunca se propone un lazo de tres o más)."""
    U, o, w = triangle()
    r = clear(U, o, w, P)
    assert len(r.loops) == 3 and all(l.kind == "directo" and len(l.members) == 2 for l in r.loops)
    assert {(l.edges[0].giver, l.edges[0].receiver) for l in r.loops} == {(1, 2), (2, 3), (3, 1)}
    # con lazos de hasta 3 personas (configuración antigua) sería un solo lazo
    r = clear(U, o, w, P, ClearingConfig(max_people=3))
    assert len(r.loops) == 1 and r.loops[0].kind == "lazo"


def test_no_direct_when_disabled():
    U, o, w = triangle()
    w = w[:2]      # nadie quiere inglés => no cierra el ciclo
    r = clear(U, o, w, P, ClearingConfig(allow_direct=False))
    assert r.loops == []
    r = clear(U, o, w, P, ClearingConfig(allow_direct=True))
    assert len(r.loops) == 2 and all(l.kind == "directo" for l in r.loops)


def test_giver_without_capacity_cannot_give():
    U, o, w = triangle()
    U[1].giveable = 0
    r = clear(U, o, w, P)
    assert all(e.giver != 1 for l in r.loops for e in l.edges)


def test_presencial_requires_same_city():
    U, o, w = triangle()
    w[1].city = "Cuenca"     # quiere la camisa (presencial en Quito)
    r = clear(U, o, w, P, ClearingConfig(allow_direct=False))
    assert r.loops == []


def test_cycle_detector():
    det = CycleDetector(patience=3, tol=0.01, min_points=3)
    seq = [10, 8, 6, 5, 4, 4.5, 5, 6]
    hits = [det.push(v) for v in seq]
    assert hits[-1] and not any(hits[:-2])


def test_gini_bounds():
    assert gini([5, 5, 5]) == 0
    assert gini([0, 0, 0, 10]) > 0.7
