"""
Reproduce el experimento del artículo y valida el motor de la app.

Experimento A (artículo, sección 2.2): 2 grupos de 12 personas, capacidad
inicial aleatoria 1..50, en cada paso 4 subgrupos de 3 por grupo: una persona
da (-1) y dos se disputan el bien; quien recibe (+1) lo decide:
   - LV-presente   : derivada evaluada con la capacidad actual (texto del artículo)
   - LV-cuaderno   : integra desde la capacidad INICIAL durante `step` unidades
                     (lo que hace literalmente `tru_mut` en el repositorio)
   - azar          : moneda al aire (control)
   - menor-capacidad: regla umbral equivalente (para comparar)

Experimento B (la app): 80 personas con ofertas y deseos aleatorios en 12
categorías; cada ronda se ejecuta engine.clear() completo (disputas LV +
lazos + reciprocidad generalizada).  Se compara contra el mismo motor con
árbitro al azar.

Uso:  python -m sim.simulate_paper   (genera sim/resultados.png y imprime tablas)
"""
from __future__ import annotations

import os
import random
import statistics as st
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from ayni.engine import (Candidate, LVParams, Offer, UserState, Want, clear,  # noqa: E402
                          duel, gini)
from ayni.engine import clearing as clearing_mod  # noqa: E402
from ayni.engine import lv as lv_mod  # noqa: E402

P = LVParams()


# ------------------------------------------------------------------ A
def experiment_a(rule: str, steps=200, seed=0):
    rng = random.Random(seed)
    groups = [[rng.randint(1, 50) for _ in range(12)] for _ in range(2)]
    init = [g[:] for g in groups]
    var = []
    for step in range(steps):
        var.append(np.var(groups[0] + groups[1]))
        for gi, g in enumerate(groups):
            for _ in range(4):
                giver = rng.randrange(12)
                a, b = rng.sample(range(12), 2)
                g[giver] -= 1
                if rule == "azar":
                    w = rng.choice((a, b))
                elif rule == "menor":
                    w = a if g[a] < g[b] else b
                elif rule == "lv_cuaderno":
                    p = LVParams(horizon=float(step))
                    d = duel(Candidate(a, init[gi][a]), Candidate(b, init[gi][b]), p)
                    w = d.winner
                else:  # lv_presente
                    w = duel(Candidate(a, g[a]), Candidate(b, g[b]), P).winner
                g[w] += 1
    return np.array(var)


# ------------------------------------------------------------------ B
CATS = ["alimentos", "ropa", "hogar", "salud", "educacion", "cuidados",
        "oficios", "tecnologia", "transporte", "arte", "agro", "otros"]


def experiment_b(arbiter: str, n=80, rounds=150, seed=0, ceiling: float | None = 20.0):
    rng = random.Random(seed)
    cap = {i: float(rng.randint(1, 30)) for i in range(n)}      # punto de partida desigual
    # cada persona ofrece en 1-2 categorías y desea en 1-3 (gustos estables)
    offers_cat = {i: rng.sample(CATS, rng.randint(1, 2)) for i in range(n)}
    wants_cat = {i: rng.sample(CATS, rng.randint(1, 3)) for i in range(n)}
    original_rank = clearing_mod.rank
    if arbiter == "azar":
        def rnd_rank(cands, p):
            c = list(cands)
            rng.shuffle(c)
            return c, []
        clearing_mod.rank = rnd_rank
    var, gin, nlazos, ndir = [], [], 0, 0
    lid = 0
    try:
        for t in range(rounds):
            var.append(st.pvariance(cap.values()))
            gin.append(gini(list(cap.values())))
            users = {i: UserState(i, cap[i], max(0, int(cap[i]))) for i in range(n)}
            offers, wants = [], []
            for i in range(n):
                if rng.random() < 0.5:                      # disponibilidad intermitente
                    lid += 1
                    offers.append(Offer(lid, i, rng.choice(offers_cat[i]), "x", mode="virtual", created=t))
                if rng.random() < 0.5:
                    lid += 1
                    wants.append(Want(lid, i, rng.choice(wants_cat[i]), "", created=t))
            res = clear(users, offers, wants, P, clearing_mod.ClearingConfig(receive_ceiling=ceiling))
            for loop in res.loops:
                nlazos += loop.kind == "lazo"
                ndir += loop.kind == "directo"
                for e in loop.edges:
                    cap[e.giver] -= 1
                    cap[e.receiver] += 1
    finally:
        clearing_mod.rank = original_rank
    return np.array(var), np.array(gin), nlazos, ndir


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    runs = 40
    rules = {"lv_presente": "LV mutualista (capacidad actual)",
             "lv_cuaderno": "LV como en el cuaderno (capacidad inicial + horizonte)",
             "azar": "Azar (control)"}
    colors = {"lv_presente": "#B5532F", "lv_cuaderno": "#7A8B3C", "azar": "#8A8A8A"}
    A = {r: np.mean([experiment_a(r, seed=s) for s in range(runs)], axis=0) for r in rules}
    menor = np.mean([experiment_a("menor", seed=s) for s in range(runs)], axis=0)

    print("Experimento A (24 personas, 200 pasos, promedio de", runs, "corridas)")
    for r, v in A.items():
        print(f"  {rules[r]:<58} var0={v[0]:7.1f}  var_min={v.min():7.1f} (t={v.argmin():3d})  var_final={v[-1]:7.1f}")
    print(f"  {'Regla umbral (menor capacidad gana)':<58} var_min={menor.min():7.1f}  var_final={menor[-1]:7.1f}")

    B = {}
    for arb, ceil in (("lv", 20.0), ("azar", 20.0), ("lv-sin-techo", None), ("azar-sin-techo", None)):
        rs = [experiment_b(arb.split("-")[0], seed=s, ceiling=ceil) for s in range(12)]
        B[arb] = (np.mean([r[0] for r in rs], axis=0), np.mean([r[1] for r in rs], axis=0),
                  np.mean([r[2] for r in rs]), np.mean([r[3] for r in rs]))
    print("\nExperimento B (motor completo de la app, 80 personas, 150 rondas, 12 corridas)")
    for arb, (v, g, nl, nd) in B.items():
        print(f"  árbitro={arb:<15} var0={v[0]:6.1f} var_final={v[-1]:6.1f} gini0={g[0]:.3f} gini_final={g[-1]:.3f}"
              f"  lazos/corrida={nl:.0f} directos/corrida={nd:.0f}")

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4))
    for r, v in A.items():
        ax[0].plot(v, label=rules[r], color=colors[r], lw=2)
    ax[0].set_title("A · Experimento del artículo (24 personas)")
    ax[0].set_xlabel("unidad de tiempo")
    ax[0].set_ylabel("varianza de la capacidad de trueque")
    ax[0].legend(frameon=False, fontsize=8)
    for arb, c, ls, lab in (("lv", "#B5532F", "-", "LV + banda de reciprocidad (app)"),
                            ("azar", "#8A8A8A", "-", "Azar + banda de reciprocidad"),
                            ("lv-sin-techo", "#B5532F", ":", "LV sin techo"),
                            ("azar-sin-techo", "#8A8A8A", ":", "Azar sin techo")):
        ax[1].plot(B[arb][1], color=c, ls=ls, lw=2, label=lab)
    ax[1].set_title("B · Motor completo de la app (80 personas)")
    ax[1].set_xlabel("ronda")
    ax[1].set_ylabel("coeficiente de Gini de la capacidad")
    ax[1].legend(frameon=False, fontsize=8)
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
        a.grid(alpha=.25)
    fig.tight_layout()
    out = os.path.join(os.path.dirname(__file__), "resultados.png")
    fig.savefig(out, dpi=150)
    print("\nFigura:", out)


if __name__ == "__main__":
    main()
