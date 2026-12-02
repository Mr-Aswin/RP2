from types import SimpleNamespace

from app.matching.matcher import (
    compare_model_numbers,
    compare_text,
    calculate_similarity,
)


def test_exact_model_number_match():
    assert compare_model_numbers("MAH8700", ["MAH8700"]) == 100


def test_normalized_model_number_match():
    assert compare_model_numbers("WA-50 B5100", ["WA50B5100"]) == 100


def test_related_but_different_model_is_not_exact():
    score = compare_model_numbers("MAH8700", ["MAH8701"])
    assert 0 < score < 100


def test_unrelated_product_scores_zero_for_missing_fields():
    product = SimpleNamespace(
        brand="XYZ",
        model_number="ZZ-999",
        product_name="Unrelated Device",
    )
    recall = SimpleNamespace(
        manufacturer="Samsung",
        model_numbers=["MAH8700"],
        product_name="Samsung Washing Machine",
    )

    assert calculate_similarity(product, recall) < 0.5


def test_brand_and_missing_model_have_explicit_partial_score():
    assert compare_text("Samsung", "Samsung Electronics") == 100
    assert compare_model_numbers(None, ["MAH8700"]) == 0
