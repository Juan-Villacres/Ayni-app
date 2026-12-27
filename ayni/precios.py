"""Nivel de precio de lo que se intercambia y revisión de la capacidad inicial (v0.9).

La capacidad inicial sale de la plusvalía del barrio que cada persona declara
(ver plusvalia.py).  Eso tiene dos problemas: alguien podría declarar un barrio
empobrecido para empezar con ventaja, y dentro de un mismo barrio hay personas
de clase media baja y de clase media alta.  Por eso, cuando una persona completa
sus primeros 5 intercambios dando y 5 recibiendo (hasta 10 lazos), la red revisa
UNA sola vez su capacidad inicial:

  · se eligen 3 de esos intercambios al azar y se mira el nivel de precio de lo
    que se dio o recibió (data/precios.csv: muy barato … muy caro);
  · 3 de 3 «muy caro»                 → Pl + 2σ
    2 o 3 de 3 «caro» o «muy caro»    → Pl + 1σ
    3 de 3 «muy barato»               → Pl − 2σ
    2 o 3 de 3 «barato» o «muy barato» → Pl − 1σ
    si no, se queda igual;
  · r = (Pl del barrio ± kσ) / Pl promedio, sin pasar del barrio más caro ni
    bajar del más barato (σ: desviación estándar poblacional de la plusvalía
    entre barrios).

La diferencia K₀·(r nuevo − r viejo) se suma (o resta) a la capacidad actual:
se corrige el punto de partida sin borrar lo que la persona ya dio y recibió.
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import time
from functools import lru_cache

from . import plusvalia
from .engine import semantic

NIVELES = {1: "muy barato", 2: "barato", 3: "ni caro ni barato", 4: "caro", 5: "muy caro"}
DATA = os.path.join(os.path.dirname(__file__), "data", "precios.csv")


@lru_cache(maxsize=1)
def tabla() -> tuple[dict[str, int], dict[str, int]]:
    conceptos, categorias = {}, {}
    with open(DATA, encoding="utf-8") as f:
        for r in csv.DictReader(l for l in f if l.strip() and not l.startswith("#")):
            k, n = r["concepto"].strip(), int(r["nivel"])
            (categorias if k.startswith("@") else conceptos)[k.lstrip("@")] = n
    return conceptos, categorias


def nivel(title: str, keywords: str = "", category: str = "otros") -> int:
    """Nivel 1–5 del ítem: el del concepto más específico que menciona."""
    conceptos, categorias = tabla()
    _, cs, _ = semantic._profile(f"{title} {keywords or ''}")
    lex = semantic.lexicon()
    hits = [(c, conceptos[c]) for c in cs if c in conceptos]
    if hits:
        # más específico = el que no es ancestro de otro concepto encontrado
        found = {c for c, _ in hits}
        specific = [(c, n) for c, n in hits if not any(c in semantic._ancestors(lex, [o]) for o in found if o != c)]
        return max(n for _, n in (specific or hits))
    return categorias.get(category, 2)


def sigma_mean() -> tuple[float, float, float, float]:
    _, idx, mean = plusvalia.table()
    vals = [v[0] for v in idx.values()]
    sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
    return mean, sd, min(vals), max(vals)


def ajuste(niveles: list[int]) -> int:
    """Cuántas desviaciones estándar mover el numerador (−2…+2)."""
    if len(niveles) == 3 and all(n == 5 for n in niveles):
        return 2
    if sum(n >= 4 for n in niveles) >= 2:
        return 1
    if len(niveles) == 3 and all(n == 1 for n in niveles):
        return -2
    if sum(n <= 2 for n in niveles) >= 2:
        return -1
    return 0


def revisar(con, uid: int, k0: float, notify=None, rng: random.Random | None = None) -> dict | None:
    """Revisa la capacidad inicial de `uid` si ya cumplió 5 dando y 5 recibiendo y aún
    no se revisó.  Devuelve lo que se hizo (o None si todavía no corresponde)."""
    u = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u or u["cap_reviewed"]:
        return None
    gave = con.execute("SELECT o.title, o.keywords, o.category FROM edges e JOIN listings o ON o.id=e.offer_id "
                       "WHERE e.giver_id=? AND e.received IS NOT NULL ORDER BY e.received LIMIT 5", (uid,)).fetchall()
    got = con.execute("SELECT o.title, o.keywords, o.category FROM edges e JOIN listings o ON o.id=e.offer_id "
                      "WHERE e.receiver_id=? AND e.received IS NOT NULL ORDER BY e.received LIMIT 5", (uid,)).fetchall()
    if len(gave) < 5 or len(got) < 5:
        return None
    items = [dict(r) for r in gave] + [dict(r) for r in got]
    muestra = (rng or random).sample(items, 3)
    nv = [nivel(i["title"], i["keywords"], i["category"]) for i in muestra]
    k = ajuste(nv)
    origin = json.loads(u["cap_origin"]) if u["cap_origin"] else None
    hit = plusvalia.lookup(origin["barrio"]) if origin else (plusvalia.lookup(u["barrio"]) if u["barrio"] else None)
    mean, sd, lo, hi = sigma_mean()
    pl = hit[0] if hit else mean
    r_old = pl / mean
    num = min(hi, max(lo, pl + k * sd))
    r_new = num / mean
    delta = round(k0 * (r_new - r_old), 2)
    now = time.time()
    nuevo = dict(origin or {"barrio": u["barrio"] or "", "zona": "", "fuente": "", "r": round(r_old, 3)})
    nuevo.update({"r": round(r_new, 3), "r_inicial": round(r_old, 3), "revisado": now, "ajuste_sigma": k,
                  "muestra": [{"item": i["title"], "nivel": NIVELES[n]} for i, n in zip(muestra, nv)]})
    con.execute("UPDATE users SET capacity=capacity+?, cap_reviewed=?, cap_origin=? WHERE id=?",
                (delta, now, json.dumps(nuevo, ensure_ascii=False), uid))
    if delta:
        con.execute("INSERT INTO capacity_log(user_id, delta, reason, edge_id, econ_cycle, wait, created) "
                    "VALUES (?,?,?,?,?,?,?)", (uid, delta, "revision_inicial", None, 0, 0, now))
    if notify:
        if k > 0:
            txt = "subió un poco, porque varios de tus intercambios fueron de cosas caras"
        elif k < 0:
            txt = "bajó un poco, porque varios de tus intercambios fueron de cosas baratas"
        else:
            txt = "se mantiene igual"
        notify(con, uid, f"Tras tus primeros 10 intercambios, la red revisó tu capacidad inicial de trueque: {txt}. "
                         "El detalle está en Yo › Mi capacidad.")
    return {"k": k, "niveles": nv, "r_old": r_old, "r_new": r_new, "delta": delta}
