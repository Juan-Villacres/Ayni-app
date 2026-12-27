"""
Ronda de compensación (clearing): de ofertas y deseos a lazos de intercambio.

Orden de operaciones (respeta tu requisito de que los lazos eficientes se
formen solo DESPUÉS de resolver las disputas con Lotka-Volterra):

  Fase 1 · Disputas.  Para cada oferta se reúnen todas las personas con un
           deseo compatible.  Si hay dos o más, el árbitro LV mutualista las
           ordena (lv.rank).  El primer lugar es quien "gana" la oferta.

  Fase 2 · Lazos (ciclos).  Se construye el grafo dirigido  A -> B  si una
           oferta de A fue asignada (por LV) a B.  Cada ciclo A->B->C->A es un
           trueque multilateral que resuelve el problema de la doble
           coincidencia de deseos (Jevons).  Se eligen ciclos disjuntos en
           unidades, primero los más cortos (menos coordinación, menos riesgo).

  Fase 3 · Reciprocidad generalizada (opcional).  Las ofertas que no
           cerraron un ciclo se entregan directamente al mejor candidato LV
           que tenga a su vez una oferta activa (se compromete a dar a la red).
           Así funciona el modelo del artículo: dar y recibir no tienen que
           coincidir en el tiempo; la capacidad de trueque lleva la cuenta y
           el árbitro LV corrige la acumulación.  Para recibir sin dar hay un
           techo (banda de reciprocidad), simétrico al piso para dar.

En cada ronda una oferta entrega a lo sumo 1 unidad y un deseo recibe a lo
sumo 1 unidad (como en el artículo: un bien u hora de servicio por paso).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .lv import Candidate, Duel, LVParams, rank
from .matching import Offer, Want, compatible


@dataclass
class UserState:
    id: int
    capacity: float          # capacidad proyectada (incluye lazos pendientes)
    giveable: int            # cuántas unidades más puede dar (capacidad >= 1)
    bonus: float = 0.0
    has_offer: bool = True


@dataclass
class Edge:
    giver: int
    receiver: int
    offer_id: int
    want_id: int
    rank: int = 0            # 0 = ganó la disputa LV


@dataclass
class Loop:
    kind: str                # "lazo" | "directo"
    edges: list[Edge]

    @property
    def members(self) -> list[int]:
        seen: list[int] = []
        for e in self.edges:
            for u in (e.giver, e.receiver):
                if u not in seen:
                    seen.append(u)
        return seen


@dataclass
class RoundResult:
    loops: list[Loop] = field(default_factory=list)
    duels: list[tuple] = field(default_factory=list)   # (offer_id, duelo, {persona: deseo})
    disputes: int = 0


@dataclass
class ClearingConfig:
    max_loop_len: int = 5
    allow_direct: bool = True
    # Banda de reciprocidad: para recibir SIN dar en el mismo lazo (fase 3)
    # la capacidad proyectada debe estar por debajo de este techo.  Es el
    # simétrico del piso para dar (capacidad >= 1) alrededor del equilibrio
    # LV x* = 10:  [0, 2 x*].  None = sin techo.
    receive_ceiling: float | None = None
    max_cycles_enumerated: int = 50_000
    # v0.13: en «Mis lazos» solo se proponen lazos entre DOS personas (un intercambio directo,
    # o un trueque mutuo A⇄B).  Los círculos de tres o más igual se cierran, pero como lazos de
    # a dos encadenados (cada entrega es su propio lazo); nunca se muestran como un lazo de 3+.
    max_people: int = 2


def bounded_cycles(adj: dict[int, set[int]], k: int, cap: int):
    """Ciclos simples de longitud 2..k (cada ciclo una sola vez: empieza en su nodo mínimo)."""
    found = 0
    for s in sorted(adj):
        path = [s]
        on_path = {s}

        def dfs(u: int):
            nonlocal found
            for v in sorted(adj.get(u, ())):
                if found >= cap:
                    return
                if v == s and len(path) >= 2:
                    found += 1
                    yield list(path)
                elif v > s and v not in on_path and len(path) < k:
                    path.append(v)
                    on_path.add(v)
                    yield from dfs(v)
                    path.pop()
                    on_path.discard(v)

        yield from dfs(s)


def clear(
    users: dict[int, UserState],
    offers: list[Offer],
    wants: list[Want],
    p: LVParams,
    cfg: ClearingConfig | None = None,
    blocked: set[tuple[int, int]] | None = None,
) -> RoundResult:
    cfg = cfg or ClearingConfig()
    res = RoundResult()
    give_left = {u: s.giveable for u, s in users.items()}
    blocked = blocked or set()

    # ---------------- Fase 1: disputas resueltas por Lotka-Volterra -------
    ranked: dict[int, list[Candidate]] = {}
    offers_by_id = {o.id: o for o in offers}
    for o in sorted(offers, key=lambda o: (o.created, o.id)):
        if give_left.get(o.user_id, 0) < 1:
            continue
        best: dict[int, Candidate] = {}
        for w in wants:
            if (o.id, w.id) in blocked:
                continue
            s = compatible(o, w)
            if s is None or w.user_id not in users:
                continue
            u = users[w.user_id]
            c = Candidate(u.id, u.capacity, u.bonus, w.id, -w.created, s)
            prev = best.get(u.id)
            if prev is None or (s, c.waited) > (prev.score, prev.waited):
                best[u.id] = c
        if not best:
            continue
        ordered, duels = rank(list(best.values()), p)
        if len(ordered) > 1:
            res.disputes += 1
            want_of = {c.user_id: c.want_id for c in ordered}
            res.duels.extend((o.id, d, want_of) for d in duels)
        ranked[o.id] = ordered

    used_offer: set[int] = set()
    used_want: set[int] = set()

    # ---------------- Prioridad: la oferta más antigua toma primero --------
    # Cada deseo va a UNA sola oferta: recorremos las ofertas de la más antigua
    # a la más nueva y cada una se queda con la ganadora de su duelo
    # Lotka-Volterra que aún no haya sido tomada por una oferta anterior.
    # Así, si W desea algo y X, Y, Z lo ofrecen (en ese orden), el lazo es W–X.
    claims: dict[int, tuple[Candidate, int]] = {}
    claimed: set[int] = set()
    got = {u: 0 for u in users}
    promised: dict[int, int] = {}
    for oid, cands in ranked.items():          # ranked conserva el orden por antigüedad
        giver = offers_by_id[oid].user_id
        if promised.get(giver, 0) >= give_left.get(giver, 0):
            continue                           # quien da ya no tiene capacidad: no bloquea deseos
        for r, c in enumerate(cands):
            if c.want_id in claimed:          # v0.13: basta el par; ya no se exige «tener otra oferta libre»
                continue
            if (cfg.receive_ceiling is not None
                    and users[c.user_id].capacity + got[c.user_id] + 1 > cfg.receive_ceiling):
                continue
            claims[oid] = (c, r)
            claimed.add(c.want_id)
            promised[giver] = promised.get(giver, 0) + 1
            got[c.user_id] += 1
            break

    # ---------------- Fase 2: lazos (ciclos) entre las parejas ya fijadas --
    labels: dict[tuple[int, int], list[Edge]] = {}
    adj: dict[int, set[int]] = {}
    for oid, (win, r) in claims.items():
        giver = offers_by_id[oid].user_id
        labels.setdefault((giver, win.user_id), []).append(Edge(giver, win.user_id, oid, win.want_id, r))
        adj.setdefault(giver, set()).add(win.user_id)

    cycles = list(bounded_cycles(adj, min(cfg.max_loop_len, cfg.max_people), cfg.max_cycles_enumerated))
    cap = {u: s.capacity for u, s in users.items()}
    cycles.sort(key=lambda c: (len(c), sum(cap.get(u, 0) for u in c)))
    for cyc in cycles:
        chosen: list[Edge] = []
        tmp_give = dict()
        ok = True
        for i, u in enumerate(cyc):
            v = cyc[(i + 1) % len(cyc)]
            e = next((e for e in labels.get((u, v), []) if e.offer_id not in used_offer), None)
            need = tmp_give.get(u, 0) + 1
            if e is None or give_left.get(u, 0) < need:
                ok = False
                break
            tmp_give[u] = need
            chosen.append(e)
        if not ok:
            continue
        for e in chosen:
            used_offer.add(e.offer_id)
            used_want.add(e.want_id)
            give_left[e.giver] -= 1
        res.loops.append(Loop("lazo", chosen))

    # ---------------- Fase 3: reciprocidad generalizada -------------------
    if cfg.allow_direct:
        for oid, (c, r) in claims.items():
            if oid in used_offer:
                continue
            giver = offers_by_id[oid].user_id
            if give_left.get(giver, 0) < 1:
                continue
            used_offer.add(oid)
            used_want.add(c.want_id)
            give_left[giver] -= 1
            res.loops.append(Loop("directo", [Edge(giver, c.user_id, oid, c.want_id, r)]))
    return res
