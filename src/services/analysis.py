"""Análisis de las ofertas acumuladas, sin lista fija de tecnologías.

Las tecnologías se descubren del propio texto: palabras con forma técnica (Node.js, C#,
PostgreSQL, AWS) o nombres propios que aparecen en enumeraciones ("Python, Java o Go") y casi
nunca en minúscula. Cuantas más ofertas se acumulan, más fiable es la detección.
"""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import pandas as pd

MIN_OFFERS = 3  # una coincidencia debe aparecer en al menos N ofertas
TOP_PHRASES = 100
MAX_PHRASES_PER_OFFER = 10

# Umbrales de la detección de tecnologías
MAX_LOWERCASE_RATIO = 0.2  # "sistemas" sale en minúscula a menudo -> no es tecnología
MIN_ENUMERATION_RATIO = 0.3  # proporción de apariciones dentro de una enumeración

# --- Listas genéricas de idioma (no de tecnologías) --------------------------------------

STOPWORDS = set(
    """
    a al algo algunas algunos ante antes como con contra cual cuales cuando de del desde donde dos
    durante e el ella ellas ellos en entre era es esa esas ese eso esos esta estas este esto estos
    fue fueron ha han hasta hay la las le les lo los mas más me mi mis muy ni no nos nuestra nuestro
    nuestros nuestras o os otra otro otros para pero poco por porque que qué quien se ser si sí sin
    sobre son su sus también te tu tus un una uno unos unas y ya será serán tener tiene tienen
    the and or of to in for on with by at from as an be is are was were will can our your you we
    they their this that these those it its not but if all any more most other some such than too
    very who what which when where how also into about over under up out do does has have had
    us etc e.g i.e
    """.split()
)

# Texto de plantilla de Indeed que no dice nada del mercado
EXCLUDED_PHRASES = ("preguntas de postulación", "lugar de trabajo", "estamos buscando")

# Una frase con alguna de estas palabras se descarta (cláusulas legales / de igualdad)
NOISE_WORDS = set(
    """
    opportunity employer regard gender sexual orientation veteran marital disability race
    religion origin ethnicity pregnancy equal discrimination applicants
    igualdad oportunidades género sexual orientación discapacidad discriminación étnico religión
    """.split()
)

_ENUM_WORDS = {"y", "o", "e", "u", "and", "or"}

# --- Limpieza ------------------------------------------------------------------------------


def _strip_markup(text: str) -> str:
    text = re.sub(r"https?://\S+|\S+@\S+", " ", text)
    text = re.sub(r"\\([^\w\s])", r"\1", text)  # escapes de markdown: C\# -> C#, Node\.js -> Node.js
    text = re.sub(r"[*_`>|]", " ", text)
    return text


# --- Detección de tecnologías --------------------------------------------------------------

# Palabra ASCII con posibles . - + # internos (Node.js, C#, C++, .NET, scikit-learn).
# Las palabras con tildes/ñ nunca casan: suelen ser español, no tecnologías.
_TOKEN_RE = re.compile(r"(?<![\w.#+\-])\.?[A-Za-z][A-Za-z0-9]*(?:[.\-][A-Za-z0-9]+)*(?:\+\+|#)?(?![\w#+])")
_SENTENCE_END = re.compile(r"(^|[.!?:;\n•·\-–—*]\s*|\n\s*\d+[.)]\s*)$")


@dataclass
class _Stats:
    offers: set = field(default_factory=set)
    forms: Counter = field(default_factory=Counter)
    total: int = 0
    lowercase: int = 0
    mid: int = 0  # en mayúscula a mitad de frase o en viñeta corta (no por empezar frase)
    shaped: int = 0  # forma técnica: Node.js, C#, PostgreSQL
    enumeration: int = 0

    @property
    def cased(self) -> int:
        return self.total - self.lowercase


@dataclass
class _Token:
    text: str
    start: int
    end: int

    @property
    def key(self) -> str:
        return self.text.lower()


def _is_shaped(token: str) -> bool:
    """Forma técnica: símbolos internos (Node.js, C#, .NET) o mayúsculas internas (PostgreSQL).
    No cuenta abreviaturas tipo S.A.C."""
    core = token.lstrip(".")
    has_symbol = bool(re.search(r"[.#+]", token)) and not re.fullmatch(r"(?:[A-Za-z]\.)+[A-Za-z]?", core)
    return has_symbol or bool(re.search(r"[a-z][A-Z]", core))


def _tokens(text: str) -> list[_Token]:
    return [
        _Token(m.group(), m.start(), m.end())
        for m in _TOKEN_RE.finditer(text)
        if len(m.group()) > 1 or m.group() in {"R", "C"}
    ]


def _listed(text: str, start: int, end: int) -> bool:
    """Dentro de una enumeración: "Python, Java o Go", "AWS/Azure", "(Docker)"."""
    before = text[max(0, start - 6) : start].rstrip().lower()
    after = text[end : end + 6].lstrip().lower()
    if before.endswith((",", "/", "(")) or after.startswith((",", "/", ")")):
        return True
    prev_word = before.split()[-1] if before.split() else ""
    next_word = after.split()[0] if after.split() else ""
    return prev_word in _ENUM_WORDS or next_word in _ENUM_WORDS


def _short_bullet(text: str, start: int, end: int) -> bool:
    """Viñeta corta: "- Docker" / "• Python 3"."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line = text[line_start : line_end if line_end != -1 else len(text)]
    return len(line.split()) <= 4 and bool(re.match(r"\s*[-•·*\d]", line))


def _excluded_words(offers: pd.DataFrame) -> set[str]:
    """Palabras de la ubicación buscada y de los nombres de empresa: nunca son tecnologías."""
    words: set[str] = set()
    for column in ("location", "company"):
        if column in offers:
            for value in offers[column].dropna():
                words.update(w.lower() for w in re.findall(r"[A-Za-z0-9]+", str(value)))
    return words


def _looks_technical(s: _Stats) -> bool:
    if s.cased == 0 or s.lowercase / s.total > MAX_LOWERCASE_RATIO:
        return False  # palabra común que también se escribe en minúscula
    if s.mid / s.cased < 0.5:
        return False  # casi siempre al empezar frase: palabra normal capitalizada
    return s.shaped / s.cased >= 0.5 or s.enumeration / s.cased >= MIN_ENUMERATION_RATIO


def discover_technologies(offers: pd.DataFrame, ignored: set[str] = frozenset()) -> dict[str, str]:
    """Descubre tecnologías (también compuestas: "Spring Boot") en las descripciones.

    Devuelve {clave_en_minúscula: nombre_mostrado}.
    """
    singles: dict[str, _Stats] = defaultdict(_Stats)
    pairs: dict[str, _Stats] = defaultdict(_Stats)

    for offer_id, description in zip(offers["id"], offers["description"].fillna("")):
        text = _strip_markup(description)
        tokens = _tokens(text)
        for i, tok in enumerate(tokens):
            s = singles[tok.key]
            s.offers.add(offer_id)
            s.total += 1
            if tok.text.islower():
                s.lowercase += 1
                continue
            s.forms[tok.text] += 1
            shaped = _is_shaped(tok.text)
            at_start = bool(_SENTENCE_END.search(text[max(0, tok.start - 8) : tok.start]))
            bullet = _short_bullet(text, tok.start, tok.end)
            s.shaped += shaped
            s.mid += (not at_start) or shaped or bullet
            s.enumeration += bullet or (not at_start and _listed(text, tok.start, tok.end))

            # Par de palabras en mayúscula separadas por un espacio: "Spring Boot", "SQL Server"
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            if nxt and not nxt.text.islower() and text[tok.end : nxt.start] == " ":
                p = pairs[f"{tok.key} {nxt.key}"]
                p.offers.add(offer_id)
                p.total += 1
                p.mid += 1
                p.forms[f"{tok.text} {nxt.text}"] += 1
                p.enumeration += bullet or _listed(text, tok.start, nxt.end)

    excluded = STOPWORDS | NOISE_WORDS | _excluded_words(offers) | ignored
    found = {
        key: s.forms.most_common(1)[0][0]
        for key, s in singles.items()
        if len(s.offers) >= MIN_OFFERS and key not in excluded and _looks_technical(s)
    }

    absorbed = set()
    for key, p in pairs.items():
        a, b = key.split(" ")
        if len(p.offers) < MIN_OFFERS or a in excluded or b in excluded:
            continue
        # Las dos palabras van juntas casi siempre que aparece la menos frecuente
        if p.total < 0.5 * min(singles[a].cased, singles[b].cased):
            continue
        if a in found or b in found or p.enumeration / p.total >= MIN_ENUMERATION_RATIO:
            found[key] = p.forms.most_common(1)[0][0]
            # Una palabra que casi solo aparece dentro del compuesto no se cuenta suelta
            absorbed.update(w for w in (a, b) if p.total >= 0.7 * singles[w].cased)

    return {k: v for k, v in found.items() if k not in absorbed and k not in ignored}


def technologies_in(text: str, technologies: dict[str, str]) -> list[str]:
    text = _strip_markup(text)
    tokens = _tokens(text)
    keys = {t.key for t in tokens}
    keys.update(
        f"{a.key} {b.key}" for a, b in zip(tokens, tokens[1:]) if text[a.end : b.start] == " "
    )
    return [name for key, name in technologies.items() if key in keys]


# --- Frases --------------------------------------------------------------------------------


def _clean(text: str) -> str:
    text = _strip_markup(text)
    text = re.sub(r"(\w)['’]s\b", r"\1s", text)  # bachelor's -> bachelors
    text = re.sub(r"\((s|as|es|a)\)", r"\1", text, flags=re.IGNORECASE)  # pregunta(s) -> preguntas
    text = re.sub(r"[#\[\]()\\]", " ", text)
    return text.lower()


def _ngrams(text: str, sizes: tuple[int, ...]) -> set[str]:
    """N-gramas únicos de un texto (por oferta), sin empezar ni acabar en stopword."""
    grams = set()
    # Se corta en signos de puntuación para no unir palabras de frases distintas
    for chunk in re.split(r"[.,;:!?¿¡\n\r\t/•·\-–—\"']+", _clean(text)):
        words = re.findall(r"[a-záéíóúñü0-9+#]+", chunk)
        for n in sizes:
            for i in range(len(words) - n + 1):
                gram = words[i : i + n]
                if gram[0] in STOPWORDS or gram[-1] in STOPWORDS or gram[0].isdigit():
                    continue
                if not all(re.search(r"[a-záéíóúñü]", w) for w in gram):
                    continue
                if NOISE_WORDS.intersection(gram):
                    continue
                phrase = " ".join(gram)
                if not any(excluded in phrase or phrase in excluded for excluded in EXCLUDED_PHRASES):
                    grams.add(phrase)
    return grams


def _drop_redundant(counter: Counter) -> Counter:
    """Quita n-gramas contenidos en otro más largo con el mismo número de ofertas
    (p. ej. "full" y "stack" cuando "full stack" aparece en las mismas ofertas)."""
    terms = list(counter)
    return Counter(
        {
            term: count
            for term, count in counter.items()
            if not any(
                other != term and f" {term} " in f" {other} " and counter[other] == count
                for other in terms
            )
        }
    )


def _common_phrases(phrase_sets: list[set[str]]) -> Counter:
    """Frases que coinciden en al menos MIN_OFFERS ofertas (las TOP_PHRASES más frecuentes)."""
    counter = Counter()
    for phrases in phrase_sets:
        counter.update(phrases)
    counter = Counter({t: c for t, c in counter.items() if c >= MIN_OFFERS})
    return Counter(dict(_drop_redundant(counter).most_common(TOP_PHRASES)))


# --- Resultados ----------------------------------------------------------------------------


@dataclass
class Analysis:
    total_offers: int
    offers: pd.DataFrame  # titulo, tecnologias, frases
    technologies: pd.DataFrame  # termino, ofertas, porcentaje
    phrases: pd.DataFrame  # termino, ofertas, porcentaje


def _ranking(counter: Counter, total: int) -> pd.DataFrame:
    rows = [
        {"termino": term, "ofertas": count, "porcentaje": round(100 * count / total, 1)}
        for term, count in counter.most_common()
    ]
    return pd.DataFrame(rows, columns=["termino", "ofertas", "porcentaje"])


def analyze(offers: pd.DataFrame, ignored: set[str] = frozenset()) -> Analysis:
    """`ignored`: términos (en minúscula) que el usuario ha marcado como ruido."""
    total = len(offers)
    titles = offers["title"].fillna("")
    descriptions = offers["description"].fillna("")

    technologies = discover_technologies(offers, ignored)
    tech_lists = [technologies_in(f"{t}\n{d}", technologies) for t, d in zip(titles, descriptions)]
    tech_counts = Counter(name for names in tech_lists for name in names)

    phrase_sets = [_ngrams(d, (2, 3, 4)) for d in descriptions]
    common = _common_phrases(phrase_sets)
    common = Counter({t: c for t, c in common.items() if t not in ignored})

    rows = []
    for title, techs, phrases in zip(titles, tech_lists, phrase_sets):
        matched = sorted(phrases & common.keys(), key=lambda t: (-common[t], t))
        rows.append(
            {
                "titulo": title,
                "tecnologias": ", ".join(sorted(techs, key=lambda n: (-tech_counts[n], n))),
                "frases": ", ".join(matched[:MAX_PHRASES_PER_OFFER]),
            }
        )

    return Analysis(
        total_offers=total,
        offers=pd.DataFrame(rows, columns=["titulo", "tecnologias", "frases"]),
        technologies=_ranking(tech_counts, total) if total else _ranking(Counter(), 1),
        phrases=_ranking(common, total) if total else _ranking(Counter(), 1),
    )
