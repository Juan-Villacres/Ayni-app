"""Tiempo estimado de un delivery en moto, sin servicios de pago.

Origen de los datos: las calles de Quito de OpenStreetMap (libres y abiertas;
se bajan una sola vez con scripts/construir_rutas.py).  Sobre ese grafo se
calcula, con el algoritmo de Dijkstra, el camino más rápido entre los barrios
y se guarda la tabla en data/tiempos_barrios.csv.  La app solo consulta esa
tabla: no llama a nada externo, no cuesta nada y funciona sin internet.

El tiempo de la tabla es «a flujo libre» (velocidades típicas de moto por tipo
de vía).  Se ajusta por franja horaria y por día (laborable / fin de semana),
porque en Quito no tarda lo mismo ir de La Floresta a Cumbayá a las 7:30 que a
las 15:00.  Los factores están abajo y se pueden corregir con datos reales: cada
delivery cumplido guarda cuánto tardó de verdad (ver `aprendido`).

Si falta la tabla (no se construyó), se estima con la distancia en línea recta
entre los barrios × 1.4 (las calles no son rectas) a 22 km/h.
"""
from __future__ import annotations

import csv
import math
import os
import time
from functools import lru_cache

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# Factor sobre el tiempo a flujo libre, por franja (hora local de Quito, UTC-5)
FRANJAS_LABORABLE = [   # (desde, hasta, factor, nombre)
    (0, 6, 0.85, "madrugada"),
    (6, 9.5, 1.55, "hora pico de la mañana"),
    (9.5, 12, 1.20, "media mañana"),
    (12, 14.5, 1.35, "mediodía"),
    (14.5, 16.5, 1.20, "tarde"),
    (16.5, 20, 1.60, "hora pico de la tarde"),
    (20, 24, 1.00, "noche"),
]
FRANJAS_FINDE = [
    (0, 8, 0.85, "madrugada"),
    (8, 12, 1.05, "mañana de fin de semana"),
    (12, 19, 1.15, "tarde de fin de semana"),
    (19, 24, 0.95, "noche"),
]
RECOGER_MIN = 4.0          # estacionar, recoger y entregar suman minutos fijos


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", (s or "").strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=1)
def coords() -> dict[str, tuple[float, float, str]]:
    """barrio normalizado -> (lat, lon, nombre)"""
    out = {}
    p = os.path.join(DATA, "barrios_coords.csv")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[_norm(r["barrio"])] = (float(r["lat"]), float(r["lon"]), r["barrio"])
    return out


@lru_cache(maxsize=1)
def tabla() -> dict[tuple[str, str], tuple[float, float]]:
    """(origen, destino) -> (minutos a flujo libre, km)"""
    out = {}
    p = os.path.join(DATA, "tiempos_barrios.csv")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[(_norm(r["origen"]), _norm(r["destino"]))] = (float(r["minutos"]), float(r["km"]))
    return out


def barrios() -> list[str]:
    return sorted(v[2] for v in coords().values())


def haversine_km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def franja(ts: float | None = None, tz_hours: float = -5) -> tuple[float, str]:
    t = time.gmtime((ts or time.time()) + tz_hours * 3600)
    h = t.tm_hour + t.tm_min / 60
    tabla_f = FRANJAS_FINDE if t.tm_wday >= 5 else FRANJAS_LABORABLE
    for a, b, f, n in tabla_f:
        if a <= h < b:
            return f, n
    return 1.0, ""


def estimar(origen: str, destino: str, ts: float | None = None) -> dict | None:
    """Minutos estimados de recoger en `origen` y entregar en `destino`."""
    a, b = _norm(origen), _norm(destino)
    f, nombre = franja(ts)
    if a == b and a in coords():
        libre, km, fuente = 5.0, 1.0, "mismo barrio"
    elif (a, b) in tabla():
        libre, km = tabla()[(a, b)]
        fuente = "calles de OpenStreetMap"
    elif a in coords() and b in coords():
        km = haversine_km(coords()[a], coords()[b]) * 1.4
        libre, fuente = km / 22 * 60, "distancia aproximada"
    else:
        return None
    base = libre * f + RECOGER_MIN                 # sin la corrección aprendida
    minutos = libre * f * aprendido() + RECOGER_MIN
    return {"minutos": round(minutos), "base": round(base, 1), "km": round(km, 1), "franja": nombre,
            "factor": f, "fuente": fuente}


def combinar(ruta_min: float | None, conductor_min: float | None) -> float | None:
    """Lo pedido: al inicio, el promedio entre la ruta y lo que estima quien maneja;
    si quien maneja no da su estimado, queda el de la ruta."""
    if ruta_min and conductor_min:
        return (ruta_min + conductor_min) / 2
    return ruta_min or conductor_min


_APR = {"f": 1.0, "t": 0.0}


def aprendido() -> float:
    """Corrección aprendida de los deliveries reales (tiempo real / tiempo estimado),
    la carga app.py al arrancar y tras cada delivery cumplido."""
    return _APR["f"]


def aprender(ratios: list[float]):
    """Mediana de los últimos cocientes real/estimado, acotada (0.6–1.8): con pocos
    datos no se mueve mucho; con 20 o más ya refleja cómo se mueve la red."""
    rs = sorted(r for r in ratios if 0.2 < r < 5)
    if len(rs) < 5:
        _APR["f"] = 1.0
        return
    med = rs[len(rs) // 2]
    peso = min(1.0, len(rs) / 20)
    _APR["f"] = max(0.6, min(1.8, 1 + (med - 1) * peso))


# ---------------------------------------------------------------- v0.9: puntos en el mapa
SECTOR_DE_ZONA = {"AZ Eugenio Espejo": "Norte", "AZ La Delicia": "Norte", "AZ Calderón": "Norte",
                  "AZ Manuela Sáenz": "Centro", "AZ Eloy Alfaro": "Sur", "AZ Quitumbe": "Sur",
                  "AZ Los Chillos": "Valles", "AZ Tumbaco": "Valles", "AZ Aeropuerto": "Valles"}
SECTOR_DE_PARROQUIA = {"Iñaquito": "Norte", "Quito Tenis": "Norte", "La Carolina": "Norte", "Granda Centeno": "Norte",
                       "González Suárez": "Norte", "El Bosque": "Norte", "Bellavista": "Norte", "Monteserrín": "Norte",
                       "Nayón": "Norte", "El Condado": "Norte", "Solanda": "Sur", "Chilibulo": "Sur", "Turubamba": "Sur",
                       "Tumbaco": "Valles", "Puembo": "Valles", "Cumbayá": "Valles", "Miravalle": "Valles",
                       "Conocoto": "Valles", "La Armenia": "Valles"}
SECTORES = ("Norte", "Centro", "Sur", "Valles")


@lru_cache(maxsize=1)
def _sectores() -> dict[str, str]:
    out = {}
    p = os.path.join(DATA, "barrios_quito.csv")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or line.startswith("barrio,"):
                    continue
                b, clave = [x.strip() for x in line.split(",")[:2]]
                out[_norm(b)] = SECTOR_DE_ZONA.get(clave) or SECTOR_DE_PARROQUIA.get(clave) or SECTOR_DE_PARROQUIA.get(b) or ""
    return out


def sector(barrio: str) -> str:
    return _sectores().get(_norm(barrio), "")


def barrios_coords() -> list[dict]:
    return sorted(({"name": v[2], "lat": v[0], "lon": v[1], "sector": sector(v[2])} for v in coords().values()),
                  key=lambda b: b["name"])


def nearest_barrio(lat: float, lon: float) -> str | None:
    best = min(coords().values(), key=lambda v: (v[0] - lat) ** 2 + (v[1] - lon) ** 2, default=None)
    return best[2] if best else None


def estimar_puntos(alat, alon, blat, blon, ts: float | None = None) -> dict | None:
    """Tiempo entre dos puntos del mapa: la tabla entre los barrios más cercanos y,
    para el tramo desde el punto hasta el centro de su barrio, la distancia × 1.4 a 22 km/h."""
    a, b = nearest_barrio(alat, alon), nearest_barrio(blat, blon)
    if not a or not b:
        km = haversine_km((alat, alon), (blat, blon)) * 1.4
        f, nombre = franja(ts)
        return {"minutos": round(km / 22 * 60 * f + RECOGER_MIN), "km": round(km, 1), "franja": nombre,
                "factor": f, "fuente": "distancia aproximada"}
    est = estimar(a, b, ts)
    if not est:
        return None
    ca, cb = coords()[_norm(a)], coords()[_norm(b)]
    direct = haversine_km((alat, alon), (blat, blon)) * 1.4
    if a == b:
        km = max(0.5, direct)
        return {**est, "minutos": round(km / 22 * 60 * est["factor"] * aprendido() + RECOGER_MIN), "km": round(km, 1),
                "fuente": "mismo barrio"}
    extra = (haversine_km((alat, alon), ca[:2]) + haversine_km((blat, blon), cb[:2])) * 1.4
    f = est["factor"] * aprendido()
    return {**est, "minutos": round(est["minutos"] + extra / 22 * 60 * f), "km": round(est["km"] + extra, 1)}
