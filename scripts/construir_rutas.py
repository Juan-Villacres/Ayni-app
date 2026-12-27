"""Construye la tabla de tiempos en moto entre barrios de Quito (una sola vez).

    python scripts/construir_rutas.py  calles_quito.json  lugares_quito.json  [zonas_quito.json]

Entrada: dos descargas de OpenStreetMap (Overpass): las vías de Quito y los
puntos de barrios/parroquias.  Salida, en ayni/data/:
  barrios_coords.csv   barrio, lat, lon (ubicación de cada barrio de barrios_quito.csv)
  tiempos_barrios.csv  origen, destino, minutos (flujo libre), km

Velocidades típicas de moto por tipo de vía (km/h), antes del ajuste por franja:
"""
from __future__ import annotations

import csv
import heapq
import json
import math
import os
import sys
import unicodedata

VEL = {"motorway": 65, "trunk": 55, "primary": 40, "secondary": 35, "tertiary": 30,
       "motorway_link": 40, "trunk_link": 35, "primary_link": 30, "secondary_link": 28, "tertiary_link": 25,
       "unclassified": 25, "residential": 22, "living_street": 12, "service": 14}
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ayni", "data")


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").strip().lower())
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").replace("-", " ").split())


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


# Rectángulos generosos (lat mín, lat máx, lon mín, lon máx) de cada Administración
# Zonal: sirven para descartar homónimos («La Floresta» también es un caserío en
# Los Chillos).  Un barrio solo se ubica en un punto dentro de su zona.
ZONA = {
    "AZ Eugenio Espejo": (-0.235, -0.085, -78.53, -78.42),
    "AZ Manuela Sáenz": (-0.265, -0.18, -78.56, -78.47),
    "AZ Eloy Alfaro": (-0.32, -0.21, -78.60, -78.48),
    "AZ Quitumbe": (-0.38, -0.25, -78.62, -78.49),
    "AZ La Delicia": (-0.14, 0.08, -78.75, -78.42),
    "AZ Calderón": (-0.14, -0.02, -78.48, -78.36),
    "AZ Los Chillos": (-0.42, -0.24, -78.52, -78.30),
    "AZ Tumbaco": (-0.27, -0.12, -78.46, -78.25),
    "AZ Aeropuerto": (-0.20, 0.00, -78.40, -78.20),
}
PARROQUIA_ZONA = {"Iñaquito": "AZ Eugenio Espejo", "Quito Tenis": "AZ Eugenio Espejo", "La Carolina": "AZ Eugenio Espejo",
                  "Granda Centeno": "AZ Eugenio Espejo", "González Suárez": "AZ Eugenio Espejo",
                  "El Bosque": "AZ Eugenio Espejo", "Bellavista": "AZ Eugenio Espejo", "Monteserrín": "AZ Eugenio Espejo",
                  "Nayón": "AZ Eugenio Espejo", "Solanda": "AZ Eloy Alfaro", "Chilibulo": "AZ Eloy Alfaro",
                  "Turubamba": "AZ Quitumbe", "El Condado": "AZ La Delicia", "Tumbaco": "AZ Tumbaco",
                  "Puembo": "AZ Tumbaco", "Cumbayá": "AZ Tumbaco", "Miravalle": "AZ Tumbaco",
                  "Conocoto": "AZ Los Chillos", "La Armenia": "AZ Los Chillos"}
RANGO = {"neighbourhood": 0, "quarter": 0, "suburb": 1, None: 2, "village": 3, "town": 3, "hamlet": 4}

ALIAS = {"la mariscal": "mariscal sucre", "centro historico": "centro historico de quito",
         "kennedy": "la kennedy", "la kennedy norte": "la kennedy", "america": "la america"}


def main(calles, lugares, zonas=None):
    # --- barrios que la app conoce y su ubicación
    names, zona_de = [], {}
    with open(os.path.join(DATA, "barrios_quito.csv"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or line.startswith("barrio,"):
                continue
            b, clave = [x.strip() for x in line.split(",")[:2]]
            names.append(b)
            zona_de[b] = clave if clave in ZONA else PARROQUIA_ZONA.get(clave) or PARROQUIA_ZONA.get(b)
    places: dict[str, list] = {}
    for f in [lugares] + ([zonas] if zonas and os.path.exists(zonas) else []):
        for e in json.load(open(f, encoding="utf-8"))["elements"]:
            t = e.get("tags") or {}
            n = t.get("name")
            c = e if "lat" in e else e.get("center")
            if n and c:
                places.setdefault(norm(n), []).append((RANGO.get(t.get("place"), 2), c["lat"], c["lon"]))

    def inside(b, la, lo):
        z = ZONA.get(zona_de.get(b) or "")
        if not z:
            z = (-0.42, 0.08, -78.75, -78.25)          # todo el Distrito
        return z[0] <= la <= z[1] and z[2] <= lo <= z[3]

    found, missing = {}, []
    for n in names:
        k = ALIAS.get(norm(n), norm(n))
        bare = k[3:] if k.startswith(("la ", "el ")) else k
        cands = (places.get(k, []) + places.get(bare, [])
                 + [c for pk, cs in places.items() if len(bare) > 4 and pk != k and pk != bare
                    and (pk.startswith(bare + " ") or bare in pk.split(" ")) for c in cs])
        cands = sorted((c for c in cands if inside(n, c[1], c[2])), key=lambda c: c[0])
        if cands:
            found[n] = (cands[0][1], cands[0][2])
        else:
            missing.append(n)
    # respaldo: ubicaciones aproximadas escritas a mano (barrios_coords_manual.csv)
    man = os.path.join(DATA, "barrios_coords_manual.csv")
    if os.path.exists(man):
        with open(man, encoding="utf-8") as f:
            for r in csv.DictReader(line for line in f if not line.startswith("#")):
                if r["barrio"] in missing:
                    found[r["barrio"]] = (float(r["lat"]), float(r["lon"]))
                    missing.remove(r["barrio"])
    print(f"barrios ubicados: {len(found)}/{len(names)}; sin ubicar: {missing}")

    # --- grafo de calles
    els = json.load(open(calles, encoding="utf-8"))["elements"]
    node = {e["id"]: (e["lat"], e["lon"]) for e in els if e["type"] == "node"}
    adj: dict[int, list[tuple[int, float, float]]] = {}
    for e in els:
        if e["type"] != "way":
            continue
        t = e.get("tags", {})
        v = VEL.get(t.get("highway"))
        if not v:
            continue
        try:
            v = min(v, float(t.get("maxspeed", v)))
        except ValueError:
            pass
        one = t.get("oneway") in ("yes", "1", "true") or t.get("junction") == "roundabout"
        rev = t.get("oneway") == "-1"
        ns = [n for n in e["nodes"] if n in node]
        for a, b in zip(ns, ns[1:]):
            km = hav(node[a], node[b])
            mins = km / v * 60
            if not rev:
                adj.setdefault(a, []).append((b, mins, km))
            if not one or rev:
                adj.setdefault(b, []).append((a, mins, km))
    print(f"grafo: {len(node)} nodos, {sum(len(v) for v in adj.values())} tramos")

    # componente más grande (para no anclar un barrio en una calle aislada)
    seen, best = set(), set()
    und = {}
    for a, lst in adj.items():
        for b, _, _ in lst:
            und.setdefault(a, set()).add(b); und.setdefault(b, set()).add(a)
    for s in und:
        if s in seen:
            continue
        comp, st = set(), [s]
        while st:
            x = st.pop()
            if x in comp:
                continue
            comp.add(x); st.extend(und[x] - comp)
        seen |= comp
        if len(comp) > len(best):
            best = comp
    anchor = {}
    for n, p in found.items():
        anchor[n] = min(best, key=lambda x: (node[x][0] - p[0]) ** 2 + (node[x][1] - p[1]) ** 2)

    def dijkstra(src):
        dist, kms = {src: 0.0}, {src: 0.0}
        pq = [(0.0, src)]
        while pq:
            d, x = heapq.heappop(pq)
            if d > dist[x]:
                continue
            for y, m, km in adj.get(x, ()):
                nd = d + m
                if nd < dist.get(y, 1e18):
                    dist[y], kms[y] = nd, kms[x] + km
                    heapq.heappush(pq, (nd, y))
        return dist, kms

    with open(os.path.join(DATA, "barrios_coords.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["barrio", "lat", "lon"])
        for n, p in sorted(found.items()):
            w.writerow([n, round(p[0], 6), round(p[1], 6)])
    rows = 0
    with open(os.path.join(DATA, "tiempos_barrios.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["origen", "destino", "minutos", "km"])
        for a in sorted(anchor):
            dist, kms = dijkstra(anchor[a])
            for b in sorted(anchor):
                if a != b and anchor[b] in dist:
                    w.writerow([a, b, round(dist[anchor[b]], 1), round(kms[anchor[b]], 2)]); rows += 1
    print(f"tabla: {rows} viajes entre {len(anchor)} barrios")


if __name__ == "__main__":
    main(*sys.argv[1:4])
