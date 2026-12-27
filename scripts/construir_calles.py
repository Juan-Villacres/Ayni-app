"""Índice de calles de Quito para el buscador de direcciones (una sola vez).

    python scripts/construir_calles.py  calles_quito.json

Lee las vías con nombre de OpenStreetMap y escribe ayni/data/calles_quito.json.gz con:
  · calles: nombre, centro y caja (para sugerir mientras se escribe);
  · esquinas: cada par de calles que se cruzan y el punto exacto del cruce.
En Quito las direcciones se dan como «calle principal y transversal», así que con
las dos calles el pin del mapa puede ir solo a la esquina.  Sin servicios externos.
"""
from __future__ import annotations

import gzip
import json
import os
import sys
from collections import defaultdict

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ayni", "data", "calles_quito.json.gz")


def main(src):
    els = json.load(open(src, encoding="utf-8"))["elements"]
    node = {e["id"]: (e["lat"], e["lon"]) for e in els if e["type"] == "node"}
    pts = defaultdict(list)            # nombre -> puntos
    at = defaultdict(set)              # nodo -> nombres que pasan por él
    for e in els:
        if e["type"] != "way":
            continue
        name = (e.get("tags") or {}).get("name")
        if not name:
            continue
        name = " ".join(name.split())
        for n in e["nodes"]:
            if n in node:
                pts[name].append(node[n])
                at[n].add(name)
    calles = []
    G = 0.012                          # ~1.3 km: tramos con el mismo nombre más lejos que esto son calles distintas
    for name, ps in pts.items():
        cells = defaultdict(list)
        for p in ps:
            cells[(int(p[0] // G), int(p[1] // G))].append(p)
        seen = set()
        for c0 in cells:                # componentes conexas de celdas vecinas
            if c0 in seen:
                continue
            comp, st = [], [c0]
            while st:
                c = st.pop()
                if c in seen or c not in cells:
                    continue
                seen.add(c); comp += cells[c]
                st += [(c[0] + i, c[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
            la = [p[0] for p in comp]; lo = [p[1] for p in comp]
            calles.append([name, round(sum(la) / len(la), 5), round(sum(lo) / len(lo), 5),
                           round(min(la), 5), round(min(lo), 5), round(max(la), 5), round(max(lo), 5)])
    esquinas = defaultdict(list)
    for n, names in at.items():
        if len(names) < 2:
            continue
        ns = sorted(names)
        for i in range(len(ns)):
            for j in range(i + 1, len(ns)):
                k = ns[i] + "|" + ns[j]
                p = [round(node[n][0], 6), round(node[n][1], 6)]
                # una calle puede cruzarse varias veces con otra: guardamos los cruces distintos (>150 m)
                if all(abs(p[0] - q[0]) + abs(p[1] - q[1]) > 0.0015 for q in esquinas[k]):
                    esquinas[k].append(p)
    data = {"calles": sorted(calles), "esquinas": esquinas}
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(calles)} calles, {len(esquinas)} esquinas -> {OUT} ({os.path.getsize(OUT) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
