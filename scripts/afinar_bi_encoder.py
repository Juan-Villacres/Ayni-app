"""Afina (fine-tuning) el bi-encoder para la tarea de Ayni.

    python scripts/afinar_bi_encoder.py  modelos/minilm  modelos/minilm-ayni  [épocas]  [segundos]

Si se da un límite de segundos, entrena por tramos: guarda el avance en
<destino>/avance.pt y la siguiente llamada continúa donde quedó (útil cuando
la terminal corta los procesos largos).

Entrena con los pares sintéticos de scripts/pares_sinteticos.py usando la
pérdida CoSENT: para cada lote, los pares que SÍ sacian deben quedar con coseno
mayor que los que NO.  Al final mide, con los pares escritos a mano (que el
modelo nunca vio), qué tan bien separa: así sabemos si generaliza.
"""
from __future__ import annotations

import os
import random
import sys
import time

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.entrenar_hibrido import DATA, load_pairs  # noqa: E402
from scripts.pares_sinteticos import generate  # noqa: E402


def best_accuracy(cos, y):
    return max((((cos >= t) == y).mean(), t) for t in np.arange(0.0, 1.0, 0.01))


def evaluate(model, pairs):
    texts = sorted({t for p in pairs for t in p[:2]})
    with torch.no_grad():
        V = dict(zip(texts, model.encode(texts, normalize_embeddings=True, show_progress_bar=False)))
    cos = np.array([V[w] @ V[o] for w, o, *_ in pairs])
    y = np.array([p[4] for p in pairs])
    acc, t = best_accuracy(cos, y)
    return round(float(acc), 3), round(float(t), 2)


def main(src, dst, epochs=2, budget=None):
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    ckpt = os.path.join(dst, "avance.pt")
    resume = os.path.exists(ckpt)
    model = SentenceTransformer(dst if resume else src, device="cpu")
    hand = load_pairs(os.path.join(DATA, "pares_etiquetados.csv"))
    data = generate()
    bs, scale = 32, 20.0
    per_epoch = len(data) // bs
    steps = epochs * per_epoch
    opt = torch.optim.AdamW(model.parameters(), lr=2e-5, weight_decay=0.01)
    step = 0
    if resume:
        st = torch.load(ckpt, weights_only=False)
        opt.load_state_dict(st["opt"]); step = st["step"]
        print(f"continuando desde el paso {step}/{steps}", flush=True)
    else:
        print("antes  (pares a mano, solo coseno): exactitud=%.3f umbral=%.2f" % evaluate(model, hand), flush=True)
        print(len(data), "pares sintéticos", flush=True)
    lr_at = lambda s: 2e-5 * min(1.0, (s + 1) / (0.1 * steps)) * max(0.0, 1 - s / steps)  # noqa: E731
    model.train()
    t0 = time.time()
    while step < steps:
        ep, k = divmod(step, per_epoch)
        order = list(range(len(data)))
        random.Random(100 + ep).shuffle(order)
        batch = [data[t] for t in order[k * bs:(k + 1) * bs]]
        for gr in opt.param_groups:
            gr["lr"] = lr_at(step)
        a = model.tokenize([b[0] for b in batch]); b_ = model.tokenize([b[1] for b in batch])
        ea = torch.nn.functional.normalize(model(a)["sentence_embedding"], dim=-1)
        eb = torch.nn.functional.normalize(model(b_)["sentence_embedding"], dim=-1)
        s = (ea * eb).sum(-1) * scale
        y = torch.tensor([b[2] for b in batch], dtype=torch.float)
        # CoSENT: log(1 + Σ exp(s_neg - s_pos)) sobre todos los (neg, pos) del lote
        diff = s[:, None] - s[None, :]
        mask = (y[:, None] < y[None, :]).float()
        diff = diff - (1 - mask) * 1e12
        loss = torch.logsumexp(torch.cat([torch.zeros(1), diff.flatten()]), dim=0)
        opt.zero_grad(); loss.backward(); opt.step(); step += 1
        if step % 20 == 0:
            print(f"  paso {step}/{steps}  pérdida {loss.item():.3f}  {time.time() - t0:.0f}s", flush=True)
        if budget and time.time() - t0 > budget and step < steps:
            model.save(dst)
            torch.save({"opt": opt.state_dict(), "step": step}, ckpt)
            print(f"PAUSA en el paso {step}/{steps}", flush=True)
            return
    model.eval()
    model.save(dst)
    if os.path.exists(ckpt):
        os.remove(ckpt)
    print("después (pares a mano, solo coseno): exactitud=%.3f umbral=%.2f" % evaluate(model, hand), flush=True)
    print("LISTO: guardado en", dst, flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2,
         float(sys.argv[4]) if len(sys.argv) > 4 else None)
