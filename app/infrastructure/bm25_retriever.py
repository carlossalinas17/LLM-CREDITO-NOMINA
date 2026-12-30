"""Find the clauses that share words with a question, ranked with Okapi BM25.

The search is lexical: a clause that says the same with other words is not found.
"""

import math
import re
import unicodedata
from collections.abc import Sequence

# Not `snowballstemmer.stemmer`: it changes to another package when that one is installed.
from snowballstemmer.spanish_stemmer import SpanishStemmer

from app.core.policy_document import Passage
from app.core.words import folded

# The usual values. They are not tuned: 14 questions cannot calibrate them.
_K1 = 1.2
_B = 0.75

_SCORE_DECIMALS = 9  # hides the last bits of a logarithm, which depend on the platform
_MIN_SHORTENED_LETTERS = 3

_TOKEN = re.compile(r"[^\W_]+")

# Words without meaning of their own, folded as they are compared.
_STOPWORD_LINES = (
    # Articles and contractions.
    "el la lo los las un una unos unas al del",
    # Prepositions.
    "a ante bajo con contra de desde durante en entre hacia hasta mediante para por segun sin",
    "sobre tras",
    # Conjunctions.
    "y e ni o u pero sino aunque porque pues si que como",
    # Personal and possessive pronouns.
    "yo tu usted ustedes ella ello ellos ellas nosotros nosotras vosotros vosotras me te se nos os",
    "le les mi mis ti conmigo contigo consigo tus su sus mio mia mios mias tuyo tuya tuyos tuyas",
    "suyo suya suyos suyas nuestro nuestra nuestros nuestras vuestro vuestra vuestros vuestras",
    # Demonstrative and indefinite pronouns.
    "este esta esto estos estas ese esa eso esos esas aquel aquella aquello aquellos aquellas",
    "algo alguien alguno alguna algunos algunas algun nada nadie ninguno ninguna ningun uno",
    "otro otra otros otras todo toda todos todas cualquiera cualquier",
    # Interrogatives and relatives.
    "cual cuales quien quienes cuanto cuanta cuantos cuantas cuando donde adonde",
    "cuyo cuya cuyos cuyas",
    # Forms of ser.
    "ser siendo sido soy eres es somos sois son era eras eramos erais eran fui fuiste fue fuimos",
    "fuisteis fueron sere seras sera seremos sereis seran seria serias seriamos seriais serian",
    "sea seas seamos seais sean fuera fueras fueramos fuerais fueran fuese fueses fuesemos",
    "fueseis fuesen",
    # Forms of estar.
    "estar estando estado estoy estamos estais estan estaba estabas estabamos estabais estaban",
    "estuve estuviste estuvo estuvimos estuvisteis estuvieron estare estaras estara estaremos",
    "estareis estaran estaria estarias estariamos estariais estarian estes estemos esteis esten",
    "estuviera estuvieras estuvieramos estuvierais estuvieran estuviese estuvieses",
    "estuviesemos estuvieseis estuviesen",
    # Forms of haber.
    "haber habiendo habido he has ha hay hemos habeis han habia habias habiamos habiais habian",
    "hube hubiste hubo hubimos hubisteis hubieron habre habras habra habremos habreis habran",
    "habria habrias habriamos habriais habrian haya hayas hayamos hayais hayan hubiera hubieras",
    "hubieramos hubierais hubieran hubiese hubieses hubiesemos hubieseis hubiesen",
)
_STOPWORDS = frozenset(word for line in _STOPWORD_LINES for word in line.split())


def term_keys(token: str) -> frozenset[str]:
    """Return what identifies the term of a word: two words that share a key are the same term.

    The stemmer alone gives different stems to `préstamo` and `préstamos`, and to `pagaría` and
    `pagaria`. The unaccented form and its possible singulars are stemmed too, so case, accents
    and a plural in `s` or `es` never depend on what the stemmer does.
    """
    plain = folded(token)
    singulars = (plain.removesuffix(ending) for ending in ("s", "es"))
    forms = {token.lower(), plain}
    forms.update(form for form in singulars if len(form) >= _MIN_SHORTENED_LETTERS)
    # A new one each time, because a stemmer keeps the word it is working on.
    stemmer = SpanishStemmer()
    return frozenset(folded(stemmer.stemWord(form)) for form in forms)


class Bm25Retriever:
    """The index is built once, in memory. After that, nothing is read and nothing changes."""

    def __init__(self, passages: Sequence[Passage], limit: int) -> None:
        self._limit = limit
        self._index = [
            (passage, [term_keys(token) for token in _tokens(f"{passage.heading} {passage.text}")])
            for passage in passages
        ]
        self._words = sum(len(terms) for _, terms in self._index)

    def retrieve(self, question: str) -> tuple[Passage, ...]:
        return tuple(passage for passage, _ in self.ranking(question)[: self._limit])

    def ranking(self, question: str) -> list[tuple[Passage, float]]:
        """Return every passage that shares a term with the question, best first."""
        scores = [0.0] * len(self._index)
        # Not a set: its order changes between runs, and so could the last bits of a sum.
        for token in dict.fromkeys(_tokens(question)):
            for position, score in enumerate(self._term_scores(term_keys(token))):
                scores[position] += score
        found = [
            (passage, round(score, _SCORE_DECIMALS))
            for (passage, _), score in zip(self._index, scores, strict=True)
            if score > 0
        ]
        return sorted(found, key=lambda scored: (-scored[1], scored[0].number))

    def _term_scores(self, keys: frozenset[str]) -> list[float]:
        """Return what one word of the question adds to the score of each passage."""
        counts = [sum(not keys.isdisjoint(term) for term in terms) for _, terms in self._index]
        holders = sum(count > 0 for count in counts)
        rarity = math.log(1 + (len(counts) - holders + 0.5) / (holders + 0.5))
        return [
            rarity * count * (_K1 + 1) / (count + _K1 * self._length_factor(len(terms)))
            if count
            else 0.0
            for count, (_, terms) in zip(counts, self._index, strict=True)
        ]

    def _length_factor(self, length: int) -> float:
        """Above one for a passage longer than the average, below one for a shorter one."""
        return 1 - _B + _B * length * len(self._index) / self._words


def _tokens(text: str) -> list[str]:
    words = _TOKEN.findall(unicodedata.normalize("NFC", text).lower())
    return [word for word in words if folded(word) not in _STOPWORDS]
