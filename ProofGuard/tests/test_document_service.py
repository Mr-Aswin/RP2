"""
Unit Tests for Document and Product Persistence Service
"""

import pytest
from app.schemas import ProductCreate
from app.services.document_service import (
    save_processed_document,
    get_dashboard_metrics,
    get_recent_documents,
    get_recent_products,
    get_recent_recall_matches,
    get_product_recall_details,
    run_recall_matching_and_evidence,
    save_manual_product,
)
from app.db.models import Document, Product, Recall


def test_save_processed_document_with_product(session):
    product_data = ProductCreate(
        product_name="Front Load Washing Machine",
        brand="Samsung",
        model_number="WW80T",
        serial_number="SN12345678",
        product_category="Home Appliance",
    )
    doc, prod = save_processed_document(
        file_name="test_invoice.pdf",
        file_path="/path/to/test_invoice.pdf",
        document_type=".pdf",
        extracted_text="Samsung Washing Machine WW80T SN12345678",
        product_data=product_data,
        session=session,
    )

    assert doc.id is not None
    assert prod is not None
    assert prod.id is not None
    assert doc.product_id == prod.id
    assert prod.brand == "Samsung"
    assert prod.model_number == "WW80T"

    metrics = get_dashboard_metrics(session=session)
    assert metrics["uploaded_documents"] >= 1
    assert metrics["processed_documents"] >= 1
    assert metrics["products_extracted"] >= 1


def test_save_processed_document_without_product(session):
    doc, prod = save_processed_document(
        file_name="unidentified.pdf",
        file_path="/path/to/unidentified.pdf",
        document_type=".pdf",
        extracted_text="General Terms and Conditions",
        product_data=None,
        session=session,
    )

    assert doc.id is not None
    assert prod is None
    assert doc.product_id is None


def test_save_manual_product_without_creating_document(session):
    product = save_manual_product(
        ProductCreate(
            product_name="Samsung Top-Load Washing Machines",
            brand=" Samsung ",
            model_number=" WA50B5100AW/US ",
            serial_number=" ",
            product_category="Home Appliance",
        ),
        session=session,
    )

    assert product.id is not None
    assert product.brand == "Samsung"
    assert product.model_number == "WA50B5100AW/US"
    assert product.serial_number is None
    assert get_recent_documents(session=session) == []
    assert get_recent_products(session=session) == [product]


@pytest.mark.parametrize(
    "product_data",
    [
        ProductCreate(product_name="Washing Machine"),
        ProductCreate(brand="Samsung"),
    ],
)
def test_save_manual_product_requires_brand_and_name_or_model(product_data, session):
    with pytest.raises(ValueError, match="brand and either a product name or model number"):
        save_manual_product(product_data, session=session)


def test_recall_matching_service_and_details(session):
    recall = Recall(
        external_recall_id="CPSC-SVC-001",
        product_name="Samsung Top-Load Washing Machines",
        manufacturer="Samsung Electronics America Inc.",
        model_numbers=["WA50B5100AW/US"],
        recall_date="2022-12-22",
        hazard_description="Fire hazard.",
        remedy="Free software update.",
        source_url="https://www.cpsc.gov/Recalls/2023/Samsung-Test",
    )
    session.add(recall)
    session.commit()

    doc, prod = save_processed_document(
        file_name="washer_invoice.pdf",
        file_path="/tmp/washer_invoice.pdf",
        document_type=".pdf",
        extracted_text="Samsung Top-Load Washing Machine Model: WA50B5100AW/US",
        product_data=ProductCreate(
            product_name="Samsung Top-Load Washing Machines",
            brand="Samsung",
            model_number="WA50B5100AW/US",
            product_category="Home Appliance",
        ),
        session=session,
    )

    matches = run_recall_matching_and_evidence(prod.id, session=session)
    assert len(matches) == 1
    assert matches[0]["match_id"] is not None

    metrics = get_dashboard_metrics(session=session)
    assert metrics["recall_matches"] == 1

    recent_matches = get_recent_recall_matches(limit=5, session=session)
    assert len(recent_matches) == 1
    assert recent_matches[0]["external_recall_id"] == "CPSC-SVC-001"

    details = get_product_recall_details(prod.id, session=session)
    assert details is not None
    assert details["product"]["model_number"] == "WA50B5100AW/US"
    assert len(details["matches"]) == 1
    assert len(details["matches"][0]["evidence"]) == 2
