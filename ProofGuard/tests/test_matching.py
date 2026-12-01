"""
Unit and Database Integration Tests for RapidFuzz Product-Recall Matching
Covers Arun's Ticket 2 Responsibility: Positive, Negative, and Database Cases.
"""

import pytest

from app.db.models import Product, Recall, ProductRecallMatch
from app.matching.matcher import (
    compare_text,
    compare_model_numbers,
    calculate_similarity,
    match_product_to_recalls,
)
from app.schemas import ProductCreate


def _seed_sample_recalls(session):
    recalls = [
        Recall(
            external_recall_id="CPSC-23080",
            product_name="Samsung Top-Load Washing Machines",
            manufacturer="Samsung Electronics America Inc., of Ridgefield Park, New Jersey",
            model_numbers=["WA49B5105AV/US", "WA50B5100AW/US", "WA50B"],
            recall_date="2022-12-22",
            hazard_description="Short circuit and overheat fire hazard.",
            remedy="Free software update or dongle.",
            source_url="https://www.cpsc.gov/Recalls/2023/Samsung-Recalls-Top-Load-Washing-Machines",
        ),
        Recall(
            external_recall_id="CPSC-13073",
            product_name="Top-Loading Washing Machines",
            manufacturer="LG Electronics Inc., of South Korea",
            model_numbers=["WT5001CW", "WT5101HV", "WT5101HW"],
            recall_date="2012-12-18",
            hazard_description="Unbalanced load drum detachment hazard.",
            remedy="Free in-home repair.",
            source_url="https://www.cpsc.gov/Recalls/2013/LG-Recalls-Top-Loading-Washing-Machines",
        ),
        Recall(
            external_recall_id="CPSC-05280",
            product_name="Maytag Front-Loading Washing Machines",
            manufacturer="Samsung Electronics Co. Ltd., of South Korea",
            model_numbers=["number MAH9700"],
            recall_date="2005-09-27",
            hazard_description="Spinner malfunction at max load.",
            remedy="Free control board replacement.",
            source_url="https://www.cpsc.gov/Recalls/2005/CPSC-Maytag-Corp-Announce-Recall-of-Washing-Machines",
        ),
        Recall(
            external_recall_id="CPSC-24110",
            product_name="Frigidaire Branded Side by Side Refrigerators",
            manufacturer="Electrolux Home Products Inc., of Charlotte, North Carolina",
            model_numbers=["DGHX2655TF", "FGSS2635TF", "GL-T432APZY"],
            recall_date="2024-02-08",
            hazard_description="Ice bucket plastic breakage choking hazard.",
            remedy="Free replacement ice bucket assembly.",
            source_url="https://www.cpsc.gov/Recalls/2024/Electrolux-Group-Recalls-Frigidaire",
        ),
    ]
    session.add_all(recalls)
    session.commit()
    return recalls


# --------------------------------------------------
# Positive Matching Cases
# --------------------------------------------------

def test_positive_exact_brand_and_model(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Samsung Top-Load Washing Machines",
        brand="Samsung",
        model_number="WA50B5100AW/US",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert len(matches) == 1
    assert matches[0]["external_recall_id"] == "CPSC-23080"
    assert matches[0]["similarity_score"] == 1.0


def test_positive_minor_brand_spelling_variations(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Top Load Washing Machine",
        brand="Samsng",
        model_number="WA50B5100AW/US",
    )
    session.add(product)
    session.commit()

    assert compare_text("Samsng", "Samsung Electronics America Inc., of Ridgefield Park, New Jersey") >= 85
    matches = match_product_to_recalls(product, db=session)
    assert len(matches) == 1
    assert matches[0]["external_recall_id"] == "CPSC-23080"
    assert matches[0]["similarity_score"] >= 0.85


def test_positive_product_name_variations(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Front Loader Washer Appliance",
        brand="LG",
        model_number="WT5001CW",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert len(matches) == 1
    assert matches[0]["external_recall_id"] == "CPSC-13073"


def test_positive_valid_partial_and_formatted_model_numbers(session):
    _seed_sample_recalls(session)

    # Prefix/base model matching full US variant
    assert compare_model_numbers("WA50B5100AW", ["WA50B5100AW/US"]) == 95
    assert compare_model_numbers("WA50B", ["WA50B5100AW/US"]) == 95
    # Hyphen formatting variation
    assert compare_model_numbers("GLT432APZY", ["GL-T432APZY"]) >= 95
    # Legacy noisy prefix in DB record
    assert compare_model_numbers("MAH9700", ["number MAH9700"]) == 100

    product = Product(
        product_name="Washing Machine",
        brand="Samsung",
        model_number="WA50B5100AW",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert len(matches) == 1
    assert matches[0]["external_recall_id"] == "CPSC-23080"


# --------------------------------------------------
# Negative Matching Cases
# --------------------------------------------------

def test_negative_different_manufacturers(session):
    _seed_sample_recalls(session)
    # Same model number as LG recall, but manufacturer is Bosch
    product = Product(
        product_name="Top-Loading Washing Machines",
        brand="Bosch",
        model_number="WT5001CW",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert matches == []


def test_negative_short_brand_does_not_false_match_city():
    # "GE" must not match "Ridgefield" inside manufacturer address
    score = compare_text("GE", "Samsung Electronics America Inc., of Ridgefield Park, New Jersey")
    assert score < 85


def test_negative_unrelated_model_numbers(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Washing Machine",
        brand="Samsung",
        model_number="XYZ99999",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert matches == []


def test_negative_unrelated_products(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Cordless Vacuum Cleaner",
        brand="Dyson",
        model_number="V15-DETECT",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert matches == []


def test_negative_similar_names_with_incompatible_model_numbers(session):
    _seed_sample_recalls(session)
    # Exact same brand AND exact same product_name as CPSC-23080,
    # but a completely different model number (WW80T vs WA49B/WA50B).
    product = Product(
        product_name="Samsung Top-Load Washing Machines",
        brand="Samsung",
        model_number="WW80T",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert matches == []


# --------------------------------------------------
# Database Persistence & Duplicate Prevention Cases
# --------------------------------------------------

def test_database_persistence_and_similarity_score_storage(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Samsung Top-Load Washing Machines",
        brand="Samsung",
        model_number="WA50B5100AW/US",
    )
    session.add(product)
    session.commit()

    matches = match_product_to_recalls(product, db=session)
    assert len(matches) == 1
    match_info = matches[0]
    assert match_info["match_id"] is not None

    stored = session.query(ProductRecallMatch).filter_by(product_id=product.id).all()
    assert len(stored) == 1
    assert stored[0].id == match_info["match_id"]
    assert stored[0].similarity_score == pytest.approx(1.0)
    assert stored[0].match_status == "pending_review"


def test_repeated_matching_execution_prevents_duplicates(session):
    _seed_sample_recalls(session)
    product = Product(
        product_name="Samsung Top-Load Washing Machines",
        brand="Samsung",
        model_number="WA50B5100AW",
    )
    session.add(product)
    session.commit()

    first_run = match_product_to_recalls(product, db=session)
    second_run = match_product_to_recalls(product, db=session)

    assert len(first_run) == 1
    assert len(second_run) == 1
    assert first_run[0]["match_id"] == second_run[0]["match_id"]
    assert first_run[0]["similarity_score"] == second_run[0]["similarity_score"]

    total_rows = session.query(ProductRecallMatch).filter_by(product_id=product.id).count()
    assert total_rows == 1


def test_schema_input_does_not_persist_without_product_id(session):
    _seed_sample_recalls(session)
    schema_product = ProductCreate(
        product_name="Samsung Top-Load Washing Machines",
        brand="Samsung",
        model_number="WA50B5100AW/US",
    )
    matches = match_product_to_recalls(schema_product, db=session)
    assert len(matches) == 1
    assert matches[0]["match_id"] is None
    assert session.query(ProductRecallMatch).count() == 0
