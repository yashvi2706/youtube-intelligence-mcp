"""TQ-1: TF-IDF and cosine similarity are correct, bounded and deterministic (REQ-1.5)."""

import math

import pytest

from youtube_mcp.intelligence.text import (
    cosine_similarity,
    distinctive_terms,
    idf_weights,
    tfidf_vector,
    tokenize,
    weighted_term_counts,
)


def test_tokenize_lowercases_and_drops_stop_words_and_single_letters():
    assert tokenize("The Quick-Brown fox, a 3D model!") == ["quick", "brown", "fox", "3d", "model"]
    assert tokenize("") == []
    assert tokenize(None) == []


def test_weighted_term_counts_applies_field_weights():
    counts = weighted_term_counts([("python tutorial", 3), ("python", 2), ("tutorial basics", 1)])
    assert counts["python"] == 5
    assert counts["tutorial"] == 4
    assert counts["basics"] == 1


def test_idf_rewards_rare_terms():
    docs = [{"python": 1, "common": 1}, {"java": 1, "common": 1}, {"rust": 1, "common": 1}]
    idf = idf_weights(docs)
    assert idf["python"] > idf["common"]
    assert idf["common"] == pytest.approx(math.log(4 / 4) + 1.0)


def test_identical_documents_have_similarity_one():
    docs = [{"neural": 2, "network": 1}, {"neural": 2, "network": 1}]
    idf = idf_weights(docs)
    a, b = (tfidf_vector(d, idf) for d in docs)
    assert cosine_similarity(a, b) == pytest.approx(1.0)


def test_disjoint_documents_have_similarity_zero():
    assert cosine_similarity({"a": 1.0}, {"b": 1.0}) == 0.0


def test_empty_vectors_have_similarity_zero():
    assert cosine_similarity({}, {"a": 1.0}) == 0.0
    assert cosine_similarity({"a": 1.0}, {}) == 0.0
    assert cosine_similarity({}, {}) == 0.0


def test_similarity_is_symmetric_and_bounded():
    a = {"graph": 2.0, "theory": 1.0, "proof": 0.5}
    b = {"graph": 1.0, "algorithms": 3.0}
    assert cosine_similarity(a, b) == pytest.approx(cosine_similarity(b, a))
    assert 0.0 <= cosine_similarity(a, b) <= 1.0


def test_more_overlap_scores_higher():
    docs = [
        {"machine": 1, "learning": 1, "intro": 1},
        {"machine": 1, "learning": 1, "course": 1},
        {"cooking": 1, "pasta": 1},
    ]
    idf = idf_weights(docs)
    seed, close, far = (tfidf_vector(d, idf) for d in docs)
    assert cosine_similarity(seed, close) > cosine_similarity(seed, far)


def test_result_does_not_depend_on_dictionary_order():
    a1 = {"x": 1.0, "y": 2.0, "z": 3.0}
    a2 = {"z": 3.0, "x": 1.0, "y": 2.0}
    b = {"y": 1.0, "z": 1.0, "w": 4.0}
    assert cosine_similarity(a1, b) == cosine_similarity(a2, b)


def test_tfidf_ignores_non_positive_counts_and_uses_neutral_idf_for_unknown_terms():
    vec = tfidf_vector({"known": 1, "unknown": 1, "zero": 0}, {"known": 2.0})
    assert vec == {"known": 2.0, "unknown": 1.0}


def test_distinctive_terms_ranked_with_alphabetical_tie_break():
    vec = {"beta": 2.0, "alpha": 2.0, "gamma": 3.0, "delta": 1.0}
    assert distinctive_terms(vec, 3) == ["gamma", "alpha", "beta"]
    assert distinctive_terms(vec, 0) == []
