import json
from datetime import datetime
from pathlib import Path

from app.extraction.product_extractor import extract_product_info
from app.db.models import Recall
from app.matching.matcher import match_product_to_recalls
from app.ocr.document_processor import extract_text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_DOCUMENTS = PROJECT_ROOT / "data" / "test_documents"
RECALL_DATA = PROJECT_ROOT / "data" / "recalls" / "cpsc_recalls.json"


def _seed_recall_dataset(session):
    with RECALL_DATA.open(encoding="utf-8") as recall_file:
        records = json.load(recall_file)
    session.add_all(
        Recall(**record, created_at=datetime(2025, 1, 1))
        for record in records
    )
    session.flush()


def _extract_fixture_product(filename):
    text = extract_text(TEST_DOCUMENTS / filename)
    return extract_product_info(text)


def test_positive_and_negative_scenarios_against_cpsc_dataset(session):
    _seed_recall_dataset(session)

    product = _extract_fixture_product("positive_cpsc_recall_test.pdf")
    assert product.brand == "Samsung"
    assert product.model_number == "WA49B5105AV/US"
    assert product.serial_number == "01J457BT700001W"

    matches = match_product_to_recalls(product, db=session)

    assert any(match["external_recall_id"] == "CPSC-23080" for match in matches)
    assert all(match["match_status"] == "pending_review" for match in matches)

    control = _extract_fixture_product("negative_synthetic_control_test.pdf")
    assert control.brand == "Acme Qz Test Devices"
    assert control.model_number == "QZ-TEST-9482"
    assert match_product_to_recalls(control, db=session) == []
