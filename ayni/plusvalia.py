"""Capacidad inicial de trueque según la plusvalía del barrio.

Si todas las personas empezaran con la misma capacidad (K₀ = 10), la app
diría que no hay monopolio aunque en la vida real unas personas tengan mucho
más acceso a bienes y servicios que otras; y el árbitro Lotka-Volterra no
sabría a quién priorizar.  Por eso la capacidad inicial refleja, de forma
aproximada y anónima, la desigualdad real:

    r = Pl_barrio / Pl_promedio          capacidad inicial = K₀ · r

donde Pl_barrio es el valor del metro cuadrado en el barrio (o, si no hay
dato del barrio, en su parroquia o su Administración Zonal) y Pl_promedio es
el promedio sobre todos los barrios de la tabla.  Así el promedio de la red
sigue siendo K₀ = 10, quien vive en un barrio con más plusvalía empieza con
más capacidad, y la dinámica mutualista se encarga de que esa capacidad
circule en vez de acumularse.

Los datos están en ayni/data/plusvalia_quito.csv y barrios_quito.csv: texto
simple, con su fuente en cada fila, para que la comunidad los revise o los
cambie por el avalúo catastral municipal cuando lo tenga.
"""
from __future__ import annotations

import csv
import os
import unicodedata
from functools import lru_cache

DATA = os.path.join(os.path.dirname(__file__), "data")


def _rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        lines = [l for l in f if l.strip() and not l.startswith("#")]
    return list(csv.DictReader(lines))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.replace(",", " ").split())


@lru_cache(maxsize=1)
def table():
    """Devuelve (barrios, índice por barrio normalizado, promedio, fuentes)."""
    zones = {}
    for r in _rows("plusvalia_quito.csv"):
        zones[r["clave"]] = (float(r["usd_m2"]) / float(r["media_fuente"]), r["fuente"], r["tipo"])
    barrios, idx = [], {}
    for r in _rows("barrios_quito.csv"):
        z = zones[r["clave"]]
        barrios.append({"barrio": r["barrio"], "zona": r["clave"], "fuente": z[1], "tipo": z[2]})
        idx[norm(r["barrio"])] = (z[0], r["barrio"], r["clave"], z[1])
    mean = sum(v[0] for v in idx.values()) / len(idx)
    return barrios, idx, mean


def lookup(barrio: str):
    """(barrio oficial, zona, fuente) o None si el barrio no está en la tabla."""
    _, idx, _ = table()
    hit = idx.get(norm(barrio))
    if not hit:
        # «La Floresta, Quito», «barrio La Floresta», etc.
        nb = norm(barrio)
        for k, v in idx.items():
            if k and (nb.startswith(k + " ") or nb.endswith(" " + k) or f" {k} " in f" {nb} "):
                hit = v
                break
    return hit


def initial_capacity(barrio: str, k0: float = 10.0):
    """Capacidad inicial y su explicación.  Si el barrio no está en la tabla,
    devuelve K₀ (el promedio) y lo dice."""
    _, _, mean = table()
    hit = lookup(barrio)
    if not hit:
        return k0, None
    r = hit[0] / mean
    return round(k0 * r, 1), {"barrio": hit[1], "zona": hit[2], "fuente": hit[3], "r": round(r, 3)}
