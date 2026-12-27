"""Buscador de direcciones de Quito, sin servicios externos (v0.10).

Datos: ayni/data/calles_quito.json.gz, construido una vez desde OpenStreetMap con
scripts/construir_calles.py (calles con nombre y los puntos donde se cruzan).

  · sugerir(q): mientras se escribe, las calles reales que coinciden (tolera tildes,
    abreviaturas como «Av.» y un error de tipeo por palabra); primero las más cercanas
    al punto de referencia (el barrio elegido o la otra calle).
  · esquina(a, b): el punto donde se cruzan dos calles; si se cruzan en varios lugares,
    el más cercano al punto de referencia.
"""
from __future__ import annotations

import gzip
import json
import math
import os
import unicodedata
from functools import lru_cache

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "calles_quito.json.gz")
STOP = {"de", "del", "la", "las", "los", "el", "y"}
ABBR = {"av": "avenida", "avda": "avenida", "ave": "avenida", "cl": "calle", "pje": "pasaje", "psje": "pasaje",
        "gral": "general", "gnral": "general", "sta": "santa", "sto": "santo", "dr": "doctor", "mcal": "mariscal",
        "pdte": "presidente", "pres": "presidente", "cap": "capitan", "tnte": "teniente", "s": "san"}
KIND = {"avenida", "calle", "pasaje", "callejon", "via", "autopista", "carretera", "redondel", "transversal"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return "".join(c if c.isalnum() else " " for c in s)


def words(s: str) -> list[str]:
    out = []
    for w in norm(s).split():
        w = ABBR.get(w, w)
        if w not in STOP:
            out.append(w)
    return out


def _lev1(a: str, b: str) -> bool:
    """¿a y b difieren en a lo sumo una letra (cambio, falta o sobra)?"""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        # un cambio, o dos letras vecinas intercambiadas («amazonsa» → «amazonas»)
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


@lru_cache(maxsize=1)
def _data():
    if not os.path.exists(DATA):
        return [], {}
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        d = json.load(f)
    calles = [{"name": c[0], "lat": c[1], "lon": c[2], "box": c[3:7], "w": words(c[0])} for c in d["calles"]]
    return calles, d["esquinas"]


def disponible() -> bool:
    return bool(_data()[0])


def _token_score(q: str, ws: list[str], last: bool) -> float:
    """Qué tan bien una palabra buscada calza con las palabras de la calle."""
    best = 0.0
    for w in ws:
        if w == q:
            return 1.0
        if last and w.startswith(q):                 # la última palabra se está escribiendo
            best = max(best, 0.9 if len(q) >= 3 else 0.6)
        elif len(q) >= 4 and (_lev1(q, w) or (last and len(w) > len(q) and _lev1(q, w[:len(q)]))):
            best = max(best, 0.7)                     # un error de tipeo
    return best


def _km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def sugerir(q: str, cerca: tuple[float, float] | None = None, n: int = 8, cruza: str | None = None) -> list[dict]:
    calles, esquinas = _data()
    qs = [w for w in words(q) if w not in KIND] or words(q)
    if not qs or len(norm(q).strip()) < 2:
        return []
    out = []
    for c in calles:
        ws = c["w"]
        sc = 0.0
        for i, t in enumerate(qs):
            s = _token_score(t, ws, i == len(qs) - 1)
            if s == 0:
                break
            sc += s
        else:
            sc /= len(qs)
            if cruza and not any(esquinas.get("|".join(sorted((c["name"], x)))) for x in _cruza_cache(cruza)):
                continue                              # si ya hay calle principal, solo las que la cruzan
            d = _km(cerca, (c["lat"], c["lon"])) if cerca else 0.0
            out.append((-(sc - min(d, 30) / 60 - len(ws) * 0.002), c, d))
    out.sort(key=lambda x: x[0])
    seen, res = set(), []
    for _, c, d in out:
        key = (c["name"], round(c["lat"], 2), round(c["lon"], 2))
        if key in seen:
            continue
        seen.add(key)
        res.append({"name": c["name"], "lat": c["lat"], "lon": c["lon"], "km": round(d, 1) if cerca else None})
        if len(res) >= n:
            break
    return res


@lru_cache(maxsize=256)
def _cruza_cache(name: str) -> tuple[str, ...]:
    exact = _por_norm().get(" ".join(w for w in words(name) if w not in KIND), set())
    return tuple(exact) or tuple(c["name"] for c in sugerir(name, n=6))


@lru_cache(maxsize=1)
def _por_norm() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for c in _data()[0]:
        out.setdefault(" ".join(w for w in c["w"] if w not in KIND), set()).add(c["name"])
    return out


def _resolver(name: str, cerca=None) -> list[str]:
    """Nombres de OpenStreetMap que pueden corresponder a lo escrito: el mismo nombre
    (sin importar tildes ni «Av.») y las calles cuyo nombre lo contiene («Colón» →
    «Avenida Cristóbal Colón»)."""
    exact = _por_norm().get(" ".join(w for w in words(name) if w not in KIND), set())
    near = [c["name"] for c in sugerir(name, cerca, n=12)]
    return list(dict.fromkeys(sorted(exact) + near))


def esquina(a: str, b: str, cerca: tuple[float, float] | None = None) -> dict | None:
    _, esquinas = _data()
    ps = []
    for x in _resolver(a, cerca):
        for y in _resolver(b, cerca):
            ps += esquinas.get("|".join(sorted((x, y))), [])
    if not ps:
        return None
    p = min(ps, key=lambda p: _km(cerca, p)) if cerca else ps[0]
    if cerca and _km(cerca, p) > 4:
        return None              # mejor no poner el pin que ponerlo en un homónimo lejano
    return {"lat": p[0], "lon": p[1], "label": f"{a} y {b}", "cruces": len(ps)}
