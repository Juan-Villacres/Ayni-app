"""
Barrera de contenido: texto prohibido y revisión de imágenes.

Texto: `data/prohibido.txt` (editable por la comunidad).  Antes de revisar se
deshacen los trucos habituales para evadir filtros: tildes, mayúsculas,
números por letras (c0ca1na), letras repetidas (cocaaaína) y letras separadas
(c.o.c.a.i.n.a).  Se aplica a publicaciones, perfiles, agradecimientos y
mensajes del chat.  El texto bloqueado NO se guarda: simplemente no se publica.

Imágenes: tres capas
  1. El servidor abre, valida y vuelve a codificar cada foto (Pillow): solo
     imágenes reales, se eliminan metadatos como la ubicación GPS.
  2. Si está instalado NudeNet (detector libre de desnudos), se evalúa la
     foto: las claramente explícitas se rechazan solas, las dudosas pasan a
     revisión humana.
  3. Revisión humana: mientras no haya clasificador (o en modo "manual"),
     ninguna foto se muestra a otras personas hasta que alguien del equipo de
     moderación la apruebe.  Además, cualquiera puede reportar.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass

DATA = os.path.join(os.path.dirname(__file__), "data", "prohibido.txt")
LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


@dataclass
class Violation:
    category: str
    term: str

    @property
    def message(self) -> str:
        return (f"No se permite publicar contenido de este tipo en Ayni ({self.category}). "
                "Si crees que es un error, cambia la redacción o escríbenos.")


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower().translate(LEET)
    text = re.sub(r"(.)\1{2,}", r"\1", text)             # cocaaaina -> cocaina
    return text


class Rules:
    def __init__(self, path: str = DATA):
        self.phrases: list[tuple[str, str]] = []       # (categoría, frase)
        self.compact: list[tuple[str, str]] = []       # (categoría, término pegado)
        self.exceptions: list[str] = []
        self.combos: list[tuple[str, set[str], set[str]]] = []
        self._load(path)

    @staticmethod
    def _norm(term: str) -> str:
        return " ".join(re.findall(r"[a-zñ]+", clean(term)))

    def _load(self, path: str):
        cat = None
        combo = None
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.split("#", 1)[0].strip()
                if not line:
                    continue
                if line.startswith("[") and line.endswith("]"):
                    cat = line[1:-1].strip()
                    combo = None
                    if cat.startswith("combinado:"):
                        combo = [cat.split(":", 1)[1].strip(), set(), set()]
                        self.combos.append(combo)
                    continue
                if combo is not None and line[:2] in ("A:", "B:"):
                    target = combo[1] if line[0] == "A" else combo[2]
                    target.update(self._norm(t) for t in line[2:].split(",") if t.strip())
                    continue
                if line.startswith("-"):
                    self.exceptions.append(self._norm(line[1:]))
                elif line.startswith("!"):
                    t = self._norm(line[1:])
                    self.phrases.append((cat, t))
                    self.compact.append((cat, t.replace(" ", "")))
                elif cat:
                    self.phrases.append((cat, self._norm(line)))
        self.combos = [(c[0], c[1], c[2]) for c in self.combos]

    @staticmethod
    def _sing(phrase: str) -> str:
        """Quita el plural de cada palabra: desnudas -> desnuda, armas -> arma."""
        out = []
        for w in phrase.split():
            if len(w) > 4 and w.endswith("es") and w[-3] not in "aeiou":
                w = w[:-2]
            elif len(w) > 3 and w.endswith("s"):
                w = w[:-1]
            out.append(w)
        return " ".join(out)

    def check(self, *texts: str) -> Violation | None:
        text = clean(" ".join(t for t in texts if t))
        words = " " + self._sing(" ".join(re.findall(r"[a-zñ]+", text))) + " "
        for ex in self.exceptions:
            words = words.replace(f" {self._sing(ex)} ", " ")
        compact = re.sub(r"[^a-zñ]", "", text)
        for ex in self.exceptions:
            compact = compact.replace(ex.replace(" ", ""), "")
        for cat, ph in self.phrases:
            if f" {self._sing(ph)} " in words:
                return Violation(cat, ph)
        for cat, t in self.compact:
            if t in compact:
                return Violation(cat, t)
        for cat, a, b in self.combos:
            if any(f" {self._sing(x)} " in words for x in a) and any(f" {self._sing(y)} " in words for y in b):
                return Violation(cat, "combinación")
        return None


_RULES: Rules | None = None


def rules() -> Rules:
    global _RULES
    if _RULES is None:
        _RULES = Rules()
    return _RULES


def check_text(*texts: str) -> Violation | None:
    return rules().check(*texts)


# ------------------------------------------------------------------ imágenes
UNSAFE = {
    "FEMALE_GENITALIA_EXPOSED", "MALE_GENITALIA_EXPOSED", "FEMALE_BREAST_EXPOSED",
    "ANUS_EXPOSED", "BUTTOCKS_EXPOSED",
}
_DETECTOR = None


def classifier_available() -> bool:
    from . import nudity
    return nudity.model_path() is not None and nudity.detector() is not None


def classify_image(path: str) -> float | None:
    """Probabilidad (0-1) de desnudo explícito, o None si no hay clasificador."""
    from . import nudity
    det = nudity.detector()
    if det is None:
        return None
    try:
        found = det.detect(path)
    except Exception:
        return None
    return max((d["score"] for d in found if d["class"] in UNSAFE), default=0.0)
    try:
        if _DETECTOR is None:
            _DETECTOR = NudeDetector()
        found = _DETECTOR.detect(path)
        return max((d.get("score", 0.0) for d in found if d.get("class") in UNSAFE), default=0.0)
    except Exception:
        return None
