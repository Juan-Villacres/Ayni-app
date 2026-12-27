"""
Emparejamiento semántico: ¿esta oferta sirve para este deseo?

Dos capas que se combinan (se toma la mayor afinidad):

1. Léxico de conceptos (siempre activo, sin dependencias ni descargas).
   `data/conceptos.txt` agrupa palabras que en un trueque significan lo mismo
   ("muela", "dentista", "odontología").  Para cada palabra del deseo se busca
   la mejor correspondencia en la oferta:
       misma raíz ........................................ 1.0
       comparten un concepto específico ................... 0.9
       la palabra del deseo es amplia ("salud") y la
         oferta pertenece a ese ámbito ..................... 0.9
       solo comparten un ámbito amplio (médico ~ dentista)  0.35
       se parecen al escribirse (trigramas, errores) ...... similitud de Jaccard si ≥ 0.6
   La afinidad es el promedio sobre las palabras del deseo: mide cuánto de lo
   que la persona pide queda cubierto por la oferta.

2. Embeddings neuronales (opcional).  Si en el servidor está instalado
   `sentence-transformers`, cada publicación se convierte en un vector de un
   modelo multilingüe libre y la afinidad es la similitud coseno, reescalada a
   [0, 1].  Se activa con AYNI_EMBEDDINGS=<nombre del modelo> (por defecto
   paraphrase-multilingual-MiniLM-L12-v2).

Umbrales (configurables): misma categoría ≥ 0.45; entre categorías
distintas ≥ 0.80 (solo coincidencias muy claras cruzan categorías).
"""
from __future__ import annotations

import math
import os
import re
import unicodedata
from functools import lru_cache

STOP = set(
    # artículos, preposiciones, pronombres
    "a al algo alguien alguna alguno algunas algunos como con contra de del desde el ella ellas ellos en entre es esta "
    "este esto estos estas eso esa ese la las le les lo los me mi mis mio mia muy o para pero por que quien se sin "
    "sobre su sus te tu tus un una uno unos unas y ya yo nos nosotros usted ustedes cual cuales cada todo toda todos "
    "todas otro otra otros otras mas menos tan tanto aqui alla ahi donde cuando "
    # verbos de pedir y ofrecer (no dicen QUÉ se pide)
    "quiero quieres queria quisiera quisieramos queremos necesito necesita necesitamos necesitaria busco buscamos "
    "buscando deseo deseamos desearia gustaria encantaria ofrezco ofrecemos ofrece ofrecer doy damos dar tengo "
    "tenemos tiene puedo podemos puede podria hago hacemos hago hacer haga hagan sea ser estar estoy esta "
    "saquen saque sacar ayuden ayude ayudar ayuda favor porfa porfavor gracias alguien persona personas gente "
    # tiempo (cuándo no es qué)
    "lunes martes miercoles jueves viernes sabado sabados domingo domingos dia dias semana semanas mes meses "
    "manana mananas tarde tardes noche noches hoy siempre vez veces rato ratos fin finde "
    # cantidades y calificativos vagos
    "bueno buena buenos buenas nuevo nueva nuevos nuevas usado usada poco poca pocos pocas mucho mucha muchos "
    "muchas unidad unidades hora horas mio propio propia casero casera".split()
)
VOWELS = set("aeiou")

# Raíces que el lematizador confundiría (homógrafos): se dejan tal cual.
KEEP = {"calzado": "calzado", "calzados": "calzado", "salsa": "salsa", "salsas": "salsa",
        "libre": "libre", "libres": "libre",
        # el hornado (plato) no es lo horneado (pan, torta) ni el horno (aparato)
        "hornado": "hornado", "hornados": "hornado"}
DIMINUTIVE_EXCEPT = set(
    "bonito bonita maldito bendito finito infinito circuito gratuito gratuita apetito credito deposito distrito "
    "requisito mosquito mito rito cita cuita marita margarita pepita chiquito chiquita poquito poquita "
    "visita visitas favorito favorita exquisito exquisita".split()
)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower()


def _diminutive(t: str) -> str:
    """perrita -> perra, gatitos -> gatos, pancito -> pan, cafecito -> cafe."""
    if t in DIMINUTIVE_EXCEPT or len(t) < 6:
        return t
    for suf, rep in (("citos", ""), ("citas", ""), ("cito", ""), ("cita", ""),
                     ("itos", "os"), ("itas", "as"), ("ito", "o"), ("ita", "a")):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            base = t[: len(t) - len(suf)] + rep
            # «cito» solo si lo de antes es una palabra con sentido (pan, cafe, flor)
            return base if len(base) >= 3 else t
    return t


def _r_after(w: str, start: int) -> int:
    for i in range(start + 1, len(w)):
        if w[i - 1] in VOWELS and w[i] not in VOWELS:
            return i + 1
    return len(w)


def _rv(w: str) -> int:
    if len(w) < 2:
        return len(w)
    if w[1] not in VOWELS:
        for i in range(2, len(w)):
            if w[i] in VOWELS:
                return i + 1
        return len(w)
    if w[0] in VOWELS:
        for i in range(2, len(w)):
            if w[i] not in VOWELS:
                return i + 1
        return len(w)
    return 3


_S1 = [  # (sufijos, acción)
    ("anza anzas ico ica icos icas ismo ismos able ables ible ibles ista istas oso osa osos osas amiento amientos "
     "imiento imientos", "r2"),
    ("adora ador acion adoras adores aciones ante antes ancia ancias", "r2ic"),
    ("logia logias", "log"),
    ("ucion uciones", "u"),
    ("encia encias", "ente"),
    ("amente", "amente"),
    ("mente", "mente"),
    ("idad idades", "idad"),
    ("iva ivo ivas ivos", "iva"),
]
_S1 = [(suf, act) for group, act in _S1 for suf in group.split()]
_S2A = "ya ye yan yen yeron yendo yo yas yes yais yamos".split()
_S2B1 = "en es eis emos".split()
_S2B2 = ("arian arias aran aras ariais aria areis ariamos aremos ara are erian erias eran eras eriais eria ereis "
         "eriamos eremos era ere irian irias iran iras iriais iria ireis iriamos iremos ira ire aba ada ida ia ara iera "
         "ad ed id ase iese aste iste an aban ian ieran asen iesen aron ieron ado ido ando iendo io ar er ir as abas "
         "adas idas ias aras ieras ases ieses is ais abais iais arais ierais aseis ieseis asteis isteis ados idos amos "
         "abamos iamos imos aramos ieramos iesemos asemos").split()
_PRON = sorted("selas selos sela selo las les los nos me se la le lo".split(), key=len, reverse=True)


def stem(tok: str) -> str:
    """Lematizador del español (algoritmo Snowball, sobre texto sin tildes) más
    diminutivos.  Lo importante es que trate igual las formas de una palabra:
    cuido / cuidar / cuidado -> cuid;  pasear / pasee / paseo -> pase;
    perrita / perros -> perr;  muelas -> muel."""
    w = KEEP.get(tok) or _diminutive(tok)
    if w in KEEP.values() or len(w) <= 3:
        return w
    r1 = _r_after(w, 0)
    r2 = _r_after(w, r1)
    rv = _rv(w)
    # paso 0: pronombres pegados (llevarlo, cuidarla)
    for suf in _PRON:
        if w.endswith(suf) and len(w) - len(suf) >= rv:
            pre = w[: -len(suf)]
            if pre.endswith(("iendo", "ando", "ar", "er", "ir")) or (pre.endswith("yendo") and pre[:-5].endswith("u")):
                w = pre
            break
    # paso 1: sufijos de derivación
    removed = False
    best = max((s for s in _S1 if w.endswith(s[0])), key=lambda s: len(s[0]), default=None)
    if best:
        suf, act = best
        pos = len(w) - len(suf)
        if act in ("r2", "r2ic", "idad", "iva", "mente") and pos >= r2:
            w = w[:pos]
            removed = True
            if act == "r2ic" and w.endswith("ic") and len(w) - 2 >= r2:
                w = w[:-2]
            elif act == "idad":
                for p2 in ("abil", "ic", "iv"):
                    if w.endswith(p2) and len(w) - len(p2) >= r2:
                        w = w[: -len(p2)]
                        break
            elif act == "iva" and w.endswith("at") and len(w) - 2 >= r2:
                w = w[:-2]
            elif act == "mente":
                for p2 in ("ante", "able", "ible"):
                    if w.endswith(p2) and len(w) - len(p2) >= r2:
                        w = w[: -len(p2)]
                        break
        elif act == "log" and pos >= r2:
            w, removed = w[:pos] + "log", True
        elif act == "u" and pos >= r2:
            w, removed = w[:pos] + "u", True
        elif act == "ente" and pos >= r2:
            w, removed = w[:pos] + "ente", True
        elif act == "amente" and pos >= r1:
            w, removed = w[:pos], True
            if w.endswith("iv") and len(w) - 2 >= r2:
                w = w[:-2]
                if w.endswith("at") and len(w) - 2 >= r2:
                    w = w[:-2]
            else:
                for p2 in ("os", "ic", "ad"):
                    if w.endswith(p2) and len(w) - len(p2) >= r2:
                        w = w[: -len(p2)]
                        break
    # paso 2: terminaciones verbales
    if not removed:
        for suf in sorted(_S2A, key=len, reverse=True):
            if w.endswith(suf) and len(w) - len(suf) >= rv and w[: -len(suf)].endswith("u"):
                w, removed = w[: -len(suf)], True
                break
    if not removed:
        cands = [s for s in _S2B1 + _S2B2 if w.endswith(s) and len(w) - len(s) >= rv]
        if cands:
            suf = max(cands, key=len)
            w = w[: -len(suf)]
            removed = True
            if suf in _S2B1 and w.endswith("gu"):
                w = w[:-1]
    # paso 3: vocal residual (dos veces, para hiatos: pasee / paseo / pasear -> pas)
    for _ in range(2):
        for suf in ("os", "a", "o", "i", "e"):
            if w.endswith(suf) and len(w) - len(suf) >= rv and len(w) - len(suf) >= 3:
                w = w[: -len(suf)]
                if suf == "e" and w.endswith("gu") and len(w) - 1 >= rv:
                    w = w[:-1]
                break
        else:
            break
    return w


def words(*texts: str) -> list[str]:
    out = []
    for t in texts:
        for w in re.findall(r"[a-z0-9ñ]+", normalize(t)):
            if w not in STOP and len(w) > 1 and not w.isdigit():
                out.append(w)
    return out


def tokens(*texts: str) -> set[str]:
    return {stem(w) for w in words(*texts) if len(w) > 2 or w in ("pc", "tv")}


# ------------------------------------------------------------------ léxico
class Lexicon:
    def __init__(self, path: str | None = None):
        self.concepts: dict[str, set[str]] = {}     # raíz -> conceptos (con ancestros)
        self.broad: set[str] = set()
        self.parent: dict[str, str] = {}
        path = path or os.path.join(os.path.dirname(__file__), "..", "data", "conceptos.txt")
        if os.path.exists(path):
            self._load(path)

    def _load(self, path: str):
        entries = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if not line or ":" not in line:
                    continue
                head, terms = line.split(":", 1)
                head = head.strip()
                parent = None
                if "<" in head:
                    head, parent = (s.strip() for s in head.split("<", 1))
                if head.startswith("*"):
                    head = head[1:].strip()
                    self.broad.add(head)
                if parent:
                    self.parent[head] = parent.lstrip("*")
                entries.append((head, [t.strip() for t in terms.split(",") if t.strip()]))
        for head, terms in entries:
            chain = [head]
            p = self.parent.get(head)
            while p and p not in chain:
                chain.append(p)
                p = self.parent.get(p)
            for term in terms:
                for w in words(term):
                    self.concepts.setdefault(stem(w), set()).update(chain)

    def of(self, tok: str) -> set[str]:
        return self.concepts.get(tok, set())


_LEX: Lexicon | None = None


def lexicon() -> Lexicon:
    global _LEX
    if _LEX is None:
        _LEX = Lexicon()
    return _LEX


def reload_lexicon(path: str | None = None):
    global _LEX
    _LEX = Lexicon(path)
    _profile.cache_clear()


def _trigrams(t: str) -> set[str]:
    t = f"  {t} "
    return {t[i:i + 3] for i in range(len(t) - 2)}


def _ancestors(lex, concepts):
    out = set()
    for c in concepts:
        out.add(c)
        p = lex.parent.get(c)
        while p and p not in out:
            out.add(p)
            p = lex.parent.get(p)
    return out


@lru_cache(maxsize=20000)
def _profile(text: str):
    """Raíces del texto y, para cada raíz, sus conceptos YA DESAMBIGUADOS por el
    contexto: «salsa» junto a «clases» es baile; junto a «tomate», conserva."""
    lex = lexicon()
    toks = tokens(text)
    raw = {t: lex.of(t) for t in toks}
    ctx_all = {t: _ancestors(lex, c) for t, c in raw.items()}
    sense = {}
    for t, cs in raw.items():
        specific = {c for c in cs if c not in lex.broad}
        if len(specific) > 1:
            context = set().union(*(ctx_all[o] for o in toks if o != t)) if len(toks) > 1 else set()
            keep = {c for c in specific if _ancestors(lex, {c}) & context}
            if keep:
                cs = keep | (cs & lex.broad)
        sense[t] = frozenset(cs)
    concepts = frozenset().union(*sense.values()) if sense else frozenset()
    return frozenset(toks), concepts, sense


def _match(t, wsense, ot, oc, osense, lex, has_specific):
    """Qué tanto cubre la oferta la palabra t del deseo (0..1)."""
    ct = wsense.get(t, frozenset())
    if t in ot:
        # misma raíz; pero si cada lado la usa en un sentido distinto (homógrafo), no vale
        a, b = ct - lex.broad, osense.get(t, frozenset()) - lex.broad
        return 1.0 if not a or not b or a & b else 0.15
    # v0.12.14: del lado del deseo vale el concepto más preciso de la palabra, no su padre:
    # «humitas» no se cubre con «encebollado» por ser ambos comida preparada; en cambio
    # «almuerzo» (el padre) sí se cubre con cualquier plato (su hijo, en la oferta).
    own = ct - lex.broad
    own = {c for c in own if not any(d != c and c in _ancestors(lex, {d}) for d in own)}
    specific = own & oc
    if specific:
        return 0.9
    if ct & lex.broad & oc:
        return 0.85 if (ct <= lex.broad and not has_specific) else 0.35
    # errores de escritura: una letra de diferencia en palabras de 5+ letras (inglez ~ ingles)
    if len(t) >= 5 and any(abs(len(o) - len(t)) <= 1 and _lev1(t, o) for o in ot):
        return 0.85
    tg = _trigrams(t)
    best = max((len(tg & _trigrams(o)) / len(tg | _trigrams(o)) for o in ot), default=0.0)
    return best if best >= 0.6 else 0.0


def _lev1(a: str, b: str) -> bool:
    """¿Distancia de edición ≤ 1?"""
    if a == b:
        return True
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def lexical_detail(want_text: str, offer_text: str) -> tuple[float, bool]:
    f = lexical_flags(want_text, offer_text)
    return f["s"], f["anchor"]


def lexical_flags(want_text: str, offer_text: str) -> dict:
    """(afinidad 0..1, ancla).  La afinidad es el promedio ponderado de cuánto
    cubre la oferta cada palabra del deseo: las palabras con concepto específico
    pesan 1, las de ámbito amplio 0.6 y las desconocidas 0.5 (suelen ser relleno).
    «Ancla» = alguna palabra específica del deseo quedó cubierta de lleno."""
    lex = lexicon()
    wt, _, ws = _profile(want_text)
    ot, oc, osense = _profile(offer_text)
    if not wt:
        return {"s": 0.0, "anchor": False, "missing_action": False, "uncovered": False, "unknown": 1.0}
    has_specific = any(ws[t] - lex.broad for t in wt)
    unknown = sum(1 for t in wt if not ws[t]) / len(wt)
    num = den = 0.0
    anchor = False
    covered_specific = False
    missing_action = False
    for t in wt:
        cs = ws[t]
        if cs and cs <= lex.broad and cs & ACTIONS and not (cs & ACTIONS & oc):
            # el deseo pide una ACCIÓN (arreglar, clases, cuidar, llevar) que la oferta no da:
            # «arreglar mi computadora» no se cumple con «computadora usada»
            missing_action = True
            num += 0.0
            den += 1.0
            continue
        weight = 1.0 if cs - lex.broad else (0.6 if cs else 0.5)
        m = _match(t, ws, ot, oc, osense, lex, has_specific)
        num += weight * m
        den += weight
        if m >= 0.9 and (cs - lex.broad or not cs):
            anchor = True
        if m >= 0.9 and cs - lex.broad:
            covered_specific = True
    s = num / den
    uncovered = has_specific and not covered_specific
    if missing_action:
        return {"s": s * 0.5, "anchor": False, "missing_action": True, "uncovered": uncovered, "unknown": unknown}
    # si el deseo nombra algo específico (inglés, saco, muela) y la oferta no lo cubre,
    # compartir palabras generales («clases») no basta
    if uncovered:
        s = min(s, 0.4)
    return {"s": s, "anchor": anchor, "missing_action": False, "uncovered": uncovered, "unknown": unknown}


def lexical_score(want_text: str, offer_text: str) -> float:
    s, anchor = lexical_detail(want_text, offer_text)
    # Si lo esencial del deseo está cubierto (perro ~ mascota, muela ~ odontólogo),
    # las palabras de más no deben hundir la coincidencia.
    return max(s, ANCHOR) if anchor else s


# ---------------------------------------------------------- bi-encoder
# v0.8: el emparejamiento es HÍBRIDO.  Un bi-encoder (sentence-transformers,
# paraphrase-multilingual-MiniLM-L12-v2) convierte cada deseo y cada oferta,
# por separado, en un vector de 384 números; frases con sentido parecido quedan
# cerca (coseno alto) aunque no compartan palabras: «alfarería» ~ «cerámica».
# Encima, las reglas del léxico aportan lo que el bi-encoder hace mal: la
# intención (reparar ≠ vender), lo específico (inglés ≠ francés).  Una regresión
# logística entrenada con pares etiquetados (data/pares_etiquetados.csv,
# scripts/entrenar_hibrido.py) combina ambas cosas en una probabilidad.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
LOCAL_MODELS = (os.path.join(ROOT, "modelos", "minilm-ayni"),   # afinado para Ayni (scripts/afinar_bi_encoder.py)
                os.path.join(ROOT, "modelos", "minilm"))        # el original, sin afinar


class Embedder:
    """Envoltura perezosa de sentence-transformers."""

    def __init__(self, model_name: str | None):
        self.model_name = model_name
        self._model = None
        self.available = False
        self.error = ""
        if not model_name:
            self.error = "desactivado (AYNI_EMBEDDINGS=off)"
            return
        try:
            from sentence_transformers import SentenceTransformer  # noqa: F401
            self.available = True
        except Exception as ex:     # noqa: BLE001
            self.error = f"falta sentence-transformers ({ex.__class__.__name__})"

    @property
    def tag(self) -> str:
        return os.path.basename(str(self.model_name).rstrip("/\\")) if self.model_name else ""

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model

    def encode_many(self, texts: list[str]) -> list[list[float]] | None:
        if not self.available or not texts:
            return None if not self.available else []
        try:
            vs = self._load().encode(texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False)
        except Exception as ex:     # noqa: BLE001  (p. ej. el modelo no está y no hay internet)
            self.available, self.error = False, f"no se pudo cargar el modelo: {ex}"
            return None
        return [[float(x) for x in v] for v in vs]

    def encode(self, text: str) -> list[float] | None:
        r = self.encode_many([text])
        return r[0] if r else None


_EMB: Embedder | None = None


def embedder() -> Embedder:
    global _EMB
    if _EMB is None:
        name = os.environ.get("AYNI_EMBEDDINGS") or next((p for p in LOCAL_MODELS if os.path.isdir(p)), DEFAULT_MODEL)
        _EMB = Embedder(None if name.lower() in ("0", "no", "off") else name)
    return _EMB


def set_embedder(e: Embedder | None):
    global _EMB
    _EMB = e


def pack(vec: list[float] | None) -> bytes | None:
    if vec is None:
        return None
    import struct
    return struct.pack(f"{len(vec)}f", *vec)


def unpack(blob: bytes | None) -> tuple[float, ...] | None:
    if not blob:
        return None
    import struct
    return struct.unpack(f"{len(blob) // 4}f", blob)


def cosine(a, b) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))      # ya vienen normalizados


# ---------------------------------------------------------- cross-encoder (opcional)
# Lee deseo y oferta JUNTOS (no por separado como el bi-encoder): capta mejor la
# intención.  Es más lento, así que solo se usa sobre los candidatos que el
# bi-encoder ya trajo, y cada puntaje se guarda (ver service.ensure_rerank).
LOCAL_RERANKER = os.path.join(ROOT, "modelos", "reranker")


class Reranker:
    def __init__(self, path: str | None):
        self.path, self._m, self.available, self.error = path, None, False, ""
        if not path or not os.path.isdir(path):
            self.error = "no instalado"
            return
        try:
            from sentence_transformers import CrossEncoder  # noqa: F401
            self.available = True
        except Exception as ex:      # noqa: BLE001
            self.error = f"falta sentence-transformers ({ex.__class__.__name__})"

    @property
    def tag(self) -> str:
        return os.path.basename(str(self.path).rstrip("/\\")) if self.path else ""

    def predict(self, pairs: list[tuple[str, str]]) -> list[float] | None:
        if not self.available:
            return None
        if not pairs:
            return []
        try:
            if self._m is None:
                from sentence_transformers import CrossEncoder
                self._m = CrossEncoder(self.path, device="cpu")
            raw = self._m.predict(pairs, batch_size=16, show_progress_bar=False)
        except Exception as ex:      # noqa: BLE001
            self.available, self.error = False, f"no se pudo cargar: {ex}"
            return None
        out = []
        for v in raw:
            v = float(v)
            out.append(v if 0.0 <= v <= 1.0 else 1.0 / (1.0 + math.exp(-v)))
        return out


_RR: Reranker | None = None
_RR_CACHE: dict[tuple[str, str], float] = {}


def reranker() -> Reranker:
    global _RR
    if _RR is None:
        path = os.environ.get("AYNI_RERANKER") or LOCAL_RERANKER
        _RR = Reranker(None if path.lower() in ("0", "no", "off") else path)
    return _RR


def set_reranker(r: Reranker | None):
    global _RR
    _RR = r
    _RR_CACHE.clear()


def rerank_cached(want_text: str, offer_text: str) -> float | None:
    return _RR_CACHE.get((want_text, offer_text))


def rerank_store(want_text: str, offer_text: str, v: float):
    _RR_CACHE[(want_text, offer_text)] = v


def rerank_score(want_text: str, offer_text: str) -> float | None:
    v = _RR_CACHE.get((want_text, offer_text))
    if v is None:
        r = reranker().predict([(want_text, offer_text)])
        if not r:
            return None
        v = _RR_CACHE[(want_text, offer_text)] = r[0]
    return v


# ---------------------------------------------------------- combinación híbrida
FEATURES = ("cos", "lex", "missing_action", "uncovered", "same_cat")
FEATURES_RR = ("cos", "rr", "lex", "missing_action", "uncovered", "same_cat")
_HYB: dict | None = None


def hybrid_params() -> dict | None:
    """Pesos de la regresión logística (data/hibrido.json, los escribe entrenar_hibrido.py)."""
    global _HYB
    if _HYB is None:
        import json
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "hibrido.json")
        try:
            with open(p, encoding="utf-8") as f:
                _HYB = json.load(f)
        except FileNotFoundError:
            _HYB = {}
    return _HYB or None


def set_hybrid_params(p: dict | None):
    global _HYB
    _HYB = p if p is not None else None


def hybrid_features(want_text: str, offer_text: str, want_vec, offer_vec, same_cat: bool, rr=None) -> dict:
    f = lexical_flags(want_text, offer_text)
    lex = max(f["s"], ANCHOR) if f["anchor"] else f["s"]
    return {"cos": cosine(want_vec, offer_vec), "rr": rr if rr is not None else 0.0, "lex": lex,
            "missing_action": float(f["missing_action"]), "uncovered": float(f["uncovered"]),
            "same_cat": float(same_cat)}


# Categorías vecinas: la gente no siempre elige la misma para lo mismo
# (una odontóloga puede publicar en «Salud» o en «Servicios profesionales»).
RELATED = [{"salud", "profesional"}, {"educacion", "arte"}, {"transporte", "entregas"},
           {"alimentos", "agro"}, {"oficios", "hogar"}, {"oficios", "tecnologia"}, {"cuidados", "salud"},
           {"alimentos", "huecas"}]     # v0.12.14: un almuerzo puede estar en «Alimentos» o en «Huecas»


def related_categories(a: str, b: str) -> bool:
    """«Otros» significa «no sé en qué categoría va»: no cuenta en contra."""
    return a == b or "otros" in (a, b) or any({a, b} <= g for g in RELATED)


def _logit(hp: dict, x: dict) -> float:
    z = hp["b"] + sum(hp["w"][k] * x[k] for k in hp["features"])
    return 1.0 / (1.0 + math.exp(-z))


def hybrid_decide(want_text: str, offer_text: str, want_vec, offer_vec, same_cat: bool) -> tuple[float, float] | None:
    """(probabilidad, umbral) del modelo híbrido, o None si no hay bi-encoder/pesos.
    1) el bi-encoder descarta lo lejano (coseno < recuperación);
    2) si hay cross-encoder, lee el par completo;
    3) la regresión logística combina todo con las reglas del léxico."""
    hp = hybrid_params()
    if not hp or not want_vec or not offer_vec:
        return None
    mode0 = hp.get("sin_reranker") or {}
    # v0.12.14: salvaguarda léxica.  Si las palabras del deseo aparecen tal cual en la
    # oferta («almuerzo, pollo» ↔ «seco de pollo, almuerzo»), en categorías iguales o
    # vecinas, y ninguna pide una acción que la otra no da, es match aunque el modelo dude.
    if same_cat and lexical_override(want_text, offer_text):
        return max(0.9, mode0.get("threshold", 0.5)), mode0.get("threshold", 0.5)
    c = cosine(want_vec, offer_vec)
    if c < hp.get("recuperacion", 0.0):
        return 0.0, 1.0
    rr = None
    mode = hp.get("sin_reranker")
    if hp.get("con_reranker") and reranker().available:
        rr = rerank_score(want_text, offer_text)
        if rr is not None:
            mode = hp["con_reranker"]
    x = hybrid_features(want_text, offer_text, want_vec, offer_vec, same_cat, rr)
    p = _logit(mode, x)
    # Salvaguarda: si el deseo pide una ACCIÓN (arreglar, enseñar, cuidar, llevar) y la
    # oferta no la da, no es match aunque hablen de lo mismo («arreglar mi computadora»
    # no se sacia con «computadora usada»).  Medido: corrige 8 errores, cuesta 2.
    if x["missing_action"]:
        p = min(p, 0.5 * mode["threshold"])
    return p, mode["threshold"]


def lexical_override(want_text: str, offer_text: str) -> bool:
    """Coincidencia léxica clarísima (ver hybrid_decide)."""
    f = lexical_flags(want_text, offer_text)
    if not (f["anchor"] and f["s"] >= 0.9) or f["missing_action"] or f["uncovered"]:
        return False
    return not lexical_flags(offer_text, want_text)["missing_action"]   # la oferta no es un servicio que el deseo no pide


# ------------------------------------------------ v0.12.14: comida (huecas ↔ alimentos)
FOOD_CATS = frozenset({"alimentos", "huecas"})
# Palabras que nombran una comida en general, sin decir cuál: «un almuerzo», «algo de comer».
MEAL_WORDS = frozenset({"almuerzo", "almuerzos", "comida", "comidas", "comer", "cena", "cenas", "desayuno", "desayunos",
                        "merienda", "meriendas", "plato", "platos", "platillo", "menu", "almorzar", "cenar", "desayunar",
                        "piqueo", "piqueos", "picar", "bocado", "antojo", "antojito", "antojitos"})
FILLER = frozenset({"un", "una", "unos", "unas", "algo", "de", "del", "para", "el", "la", "los", "las", "y", "o", "con",
                    "rico", "rica", "ricos", "ricas", "casero", "casera", "caseros", "caseras", "caliente", "calientito",
                    "bueno", "buena", "sabroso", "sabrosa", "completo", "completa", "dia", "hoy", "mi", "me", "quiero",
                    "deseo", "necesito", "por", "favor", "porcion", "porciones", "rapido", "rapida", "barato"})


def meal_generic(text: str) -> bool:
    """¿El deseo pide «una comida» sin decir cuál?  («Almuerzo», «algo de comer», «un desayuno casero».)"""
    ws = [w for w in normalize(text).replace(",", " ").split() if w]
    return bool(ws) and any(w in MEAL_WORDS for w in ws) and all(w in MEAL_WORDS or w in FILLER for w in ws)


def split_items(text: str, limit: int = 8) -> list[str]:
    """Partes de una lista escrita a mano: «pinchos, empanadas y papi carne» → 3 platos."""
    import re
    parts = re.split(r"[,;/\n•·|]+|\s+(?:y|o|e|u)\s+", text or "")
    out = []
    for p in parts:
        p = p.strip(" .-:()¡!¿?\t").strip()
        if len(p) >= 3 and p.lower() not in (x.lower() for x in out):
            out.append(p)
    return out[:limit]


_TV: dict[tuple[str, str], tuple] = {}


def text_vec(text: str):
    """Vector del bi-encoder de un texto suelto (plato del menú, opción del deseo), con memoria."""
    emb = embedder()
    if not emb.available or not text:
        return None
    k = (emb.tag, text)
    if k not in _TV:
        v = emb.encode(text)
        if v is None:
            return None
        _TV[k] = tuple(v)
    return _TV[k]


def text_vec_store(text: str, vec, tag: str | None = None):
    _TV[(tag or embedder().tag, text)] = tuple(vec)


def text_vec_cached(text: str) -> bool:
    return (embedder().tag, text) in _TV


def hybrid_probability(want_text, offer_text, want_vec, offer_vec, same_cat) -> float | None:
    r = hybrid_decide(want_text, offer_text, want_vec, offer_vec, same_cat)
    return r[0] if r else None


EMB_LOW, EMB_HIGH = 0.35, 0.75     # coseno -> afinidad 0..1 (para ordenar la feria)


def embedding_score(a, b) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    cos = sum(x * y for x, y in zip(a, b))
    return max(0.0, min(1.0, (cos - EMB_LOW) / (EMB_HIGH - EMB_LOW)))


# ------------------------------------------------------------------ API
SAME_CATEGORY = float(os.environ.get("AYNI_MATCH_THRESHOLD", 0.45))
# Entre categorías distintas (la gente no siempre elige la misma) se exige más,
# y sin el empujón del ancla: así «calzar una muela» no cruza a «calzado».
CROSS_CATEGORY = float(os.environ.get("AYNI_CROSS_THRESHOLD", 0.60))
ANCHOR = 0.62
ACTIONS = frozenset({"reparacion", "educacion", "cuidado", "transporte"})


def score(want_text: str, offer_text: str, want_vec=None, offer_vec=None) -> float:
    return max(lexical_score(want_text, offer_text), embedding_score(want_vec, offer_vec))


def explain(want_text: str, offer_text: str) -> list[tuple[str, str]]:
    """Para la interfaz: qué palabra del deseo cubrió la oferta y por qué."""
    lex = lexicon()
    ot, oc, _ = _profile(offer_text)
    out, seen = [], set()
    for w in words(want_text):
        t = stem(w)
        if t in seen or (len(w) <= 2 and w not in ("pc", "tv")):
            continue
        seen.add(t)
        if t in ot:
            out.append((w, "misma palabra"))
        elif (lex.of(t) - lex.broad) & oc:
            out.append((w, "concepto " + ", ".join(sorted((lex.of(t) - lex.broad) & oc)).replace("_", " ")))
        elif lex.of(t) & lex.broad & oc:
            out.append((w, "ámbito " + ", ".join(sorted(lex.of(t) & lex.broad & oc))))
    return out
