"""Entrena la combinación híbrida del emparejamiento (bi-encoder + reglas del léxico).

    python scripts/entrenar_hibrido.py            # entrena, evalúa y guarda ayni/data/hibrido.json

Qué hace, paso a paso:
  1. Lee los pares etiquetados (ayni/data/pares_etiquetados.csv): deseo, oferta,
     categorías y si la oferta sacia el deseo (1) o no (0).
  2. Codifica cada texto con el bi-encoder (paraphrase-multilingual-MiniLM-L12-v2).
  3. Para cada par calcula los rasgos: coseno de los vectores, afinidad léxica,
     si falta la acción pedida (reparar, enseñar, cuidar, llevar), si lo
     específico del deseo quedó sin cubrir, cuánto del deseo es desconocido para
     el léxico, y si ambas publicaciones están en la misma categoría.
  4. Ajusta una regresión logística y elige el umbral con validación cruzada
     (5 particiones × 20 repeticiones): cada par se evalúa con un modelo que
     NO lo vio al entrenar, así las cifras no son optimistas.
  5. Guarda pesos, umbral y métricas en ayni/data/hibrido.json.

Para mejorarlo: agrega pares (sobre todo los errores que veas en la app) al CSV
y vuelve a correr este script.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ayni.engine import semantic  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ayni", "data")


def load_pairs(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(line for line in f if line.strip() and not line.startswith("#")):
            rows.append((r["deseo"].strip(), r["oferta"].strip(), r["cat_deseo"].strip(),
                         r["cat_oferta"].strip(), int(r["match"])))
    return rows


def main():
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import RepeatedStratifiedKFold

    pairs = load_pairs(os.path.join(DATA, "pares_etiquetados.csv"))
    emb = semantic.embedder()
    if not emb.available:
        sys.exit(f"El bi-encoder no está disponible: {emb.error}")
    texts = sorted({t for p in pairs for t in p[:2]})
    t0 = time.time()
    vecs = dict(zip(texts, emb.encode_many(texts)))
    print(f"{len(pairs)} pares, {len(texts)} textos codificados en {time.time() - t0:.1f} s con {emb.tag}")

    y = np.array([p[4] for p in pairs])
    rr = semantic.reranker()
    rr_scores = rr.predict([(w, o) for w, o, *_ in pairs]) if rr.available else None
    if rr_scores:
        print(f"cross-encoder {rr.tag}: {len(pairs)} pares leídos")
    else:
        print(f"cross-encoder no disponible ({rr.error}): solo se entrena el modo sin él")

    def feats(names, with_rr):
        return np.array([[semantic.hybrid_features(w, o, vecs[w], vecs[o], semantic.related_categories(cw, co),
                                                   rr_scores[i] if with_rr else None)[k] for k in names]
                         for i, (w, o, cw, co, _) in enumerate(pairs)])

    def metrics(pred):
        tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
        fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
        prec = tp / (tp + fp) if tp + fp else 1.0
        rec = tp / (tp + fn) if tp + fn else 1.0
        return {"exactitud": round((tp + tn) / len(y), 3), "precision": round(prec, 3), "recall": round(rec, 3),
                "falsos_positivos": fp, "falsos_negativos": fn}

    def fit(X, label):
        """Regresión logística + umbral elegido FUERA de muestra (validación cruzada)."""
        cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=7)
        sums, counts = np.zeros(len(y)), np.zeros(len(y))
        for tr, te in cv.split(X, y):
            m = LogisticRegression(C=3.0, class_weight="balanced", max_iter=3000).fit(X[tr], y[tr])
            sums[te] += m.predict_proba(X[te])[:, 1]
            counts[te] += 1
        oof = sums / counts
        miss = X[:, list(names_of[label]).index("missing_action")] > 0
        guard = lambda t: np.where(miss, np.minimum(oof, 0.5 * t), oof)  # noqa: E731  (misma salvaguarda que la app)
        best_t, best_f = 0.5, -1.0
        for t in np.arange(0.30, 0.86, 0.01):          # F0.5: un lazo equivocado molesta más que uno tardío
            mm = metrics((guard(t) >= t).astype(int))
            p, r = mm["precision"], mm["recall"]
            bb = float(os.environ.get("AYNI_BETA", "0.75")) ** 2
            f = (1 + bb) * p * r / (bb * p + r) if p + r else 0
            if f > best_f + 1e-9:
                best_t, best_f = float(round(t, 2)), f
        final = LogisticRegression(C=3.0, class_weight="balanced", max_iter=3000).fit(X, y)
        oof = guard(best_t)
        res = metrics((oof >= best_t).astype(int))
        print(f"\n[{label}] validación cruzada: {res}  umbral={best_t}")
        errs = [(round(float(oof[i]), 2), pairs[i]) for i in range(len(y)) if (oof[i] >= best_t) != y[i]]
        for pr, (w, o, cw, co, lab) in sorted(errs, key=lambda e: -abs(e[0] - best_t))[:12]:
            print(f"   p={pr:.2f} esperado={lab}  «{w}»  ↔  «{o}»")
        return final, best_t, res

    names_of = {"bi-encoder + léxico": semantic.FEATURES, "bi-encoder + cross-encoder + léxico": semantic.FEATURES_RR}
    X0 = feats(semantic.FEATURES, False)
    m0, t0_, r0 = fit(X0, "bi-encoder + léxico")
    cos = X0[:, 0]
    # piso de recuperación: el bi-encoder descarta lo que está por debajo (conserva ≥ 98 % de los sí)
    pos = np.sort(cos[y == 1])
    floor = float(round(max(0.0, pos[int(0.02 * len(pos))] - 0.02), 2))
    out = {
        "model": emb.tag, "trained": time.strftime("%Y-%m-%d %H:%M"), "n_pares": len(y), "recuperacion": floor,
        "sin_reranker": {"features": list(semantic.FEATURES),
                         "w": {k: round(float(c), 4) for k, c in zip(semantic.FEATURES, m0.coef_[0])},
                         "b": round(float(m0.intercept_[0]), 4), "threshold": t0_, "validacion_cruzada": r0},
        "solo_lexico": metrics((X0[:, 1] >= 0.45).astype(int)),
    }
    if rr_scores:
        X1 = feats(semantic.FEATURES_RR, True)
        m1, t1_, r1 = fit(X1, "bi-encoder + cross-encoder + léxico")
        out["reranker"] = rr.tag
        out["con_reranker"] = {"features": list(semantic.FEATURES_RR),
                               "w": {k: round(float(c), 4) for k, c in zip(semantic.FEATURES_RR, m1.coef_[0])},
                               "b": round(float(m1.intercept_[0]), 4), "threshold": t1_, "validacion_cruzada": r1}
    with open(os.path.join(DATA, "hibrido.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\nrecuperación (coseno mínimo):", floor, " | solo léxico:", out["solo_lexico"])
    print("guardado ayni/data/hibrido.json")


if __name__ == "__main__":
    main()
