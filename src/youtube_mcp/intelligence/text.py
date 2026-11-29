"""TF-IDF and cosine similarity primitives (FR-1, FR-2, FR-3, ADR-0006).

Pure functions over plain dictionaries, with no I/O and no randomness. Identical input always
gives identical output (REQ-1.5): sums iterate over sorted keys, so floating-point results do
not depend on dictionary insertion order.

Weighting: sublinear term frequency ``1 + ln(tf)`` and smoothed inverse document frequency
``ln((1 + N) / (1 + df)) + 1``.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

STOP_WORDS = frozenset(
    ["a", "about", "after", "all", "also", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by", "can", "for", "from", "had", "has", "have", "he", "her", "his", "how", "i", "if", "in", "into", "is", "it", "its", "just", "me", "more", "my", "no", "not", "of", "on", "one", "or", "our", "out", "she", "so", "some", "than", "that", "the", "their", "them", "then", "there", "these", "they", "this", "to", "was", "we", "were", "what", "when", "which", "who", "will", "with", "you", "your"]
)


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens, with stop words and single characters removed."""
    if not text:
        return []
    tokens = _TOKEN_RE.findall(text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOP_WORDS]


def weighted_term_counts(fields: Iterable[tuple[str, float]]) -> dict[str, float]:
    """Combine several text fields into one term-count map.

    ``fields`` is an iterable of ``(text, weight)`` pairs, e.g. title weight 3, tags 2,
    description 1, so title terms count more than tag terms, and tag terms more than description
    terms (REQ-1.3).
    """
    counts: Counter[str] = Counter()
    for text, weight in fields:
        for token in tokenize(text):
            counts[token] += weight
    return dict(counts)


def idf_weights(documents: Sequence[Mapping[str, float]]) -> dict[str, float]:
    """Smoothed IDF for every term that appears in ``documents``."""
    n_docs = len(documents)
    frequency: Counter[str] = Counter()
    for doc in documents:
        frequency.update(term for term, count in doc.items() if count > 0)
    return {
        term: math.log((1 + n_docs) / (1 + df)) + 1.0 for term, df in sorted(frequency.items())
    }


def tfidf_vector(counts: Mapping[str, float], idf: Mapping[str, float]) -> dict[str, float]:
    """TF-IDF vector for one document; terms missing from ``idf`` get a neutral weight of 1."""
    vector: dict[str, float] = {}
    for term in sorted(counts):
        count = counts[term]
        if count <= 0:
            continue
        vector[term] = (1.0 + math.log(count)) * idf.get(term, 1.0)
    return vector


def cosine_similarity(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """Cosine similarity in [0, 1]; 0.0 when either vector is empty."""
    if not a or not b:
        return 0.0
    shared = sorted(set(a) & set(b))
    dot = sum(a[term] * b[term] for term in shared)
    norm_a = math.sqrt(sum(a[term] ** 2 for term in sorted(a)))
    norm_b = math.sqrt(sum(b[term] ** 2 for term in sorted(b)))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def distinctive_terms(vector: Mapping[str, float], limit: int) -> list[str]:
    """The ``limit`` highest-weighted terms, ties broken alphabetically (REQ-1.2)."""
    ranked = sorted(vector.items(), key=lambda item: (-item[1], item[0]))
    return [term for term, _ in ranked[: max(0, limit)]]
