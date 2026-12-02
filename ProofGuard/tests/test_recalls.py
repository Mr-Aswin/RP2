"""
Unit and Integration Tests for CPSC Recall Collection & Import
"""

import json
from pathlib import Path
import pytest

from datetime import datetime
from app.recalls.cpsc_collector import (
    normalize_cpsc_record,
    deduplicate_recalls,
    extract_models_from_text,
    is_official_cpsc_url,
)
from app.recalls.import_recalls import import_recalls_to_db, load_recalls_from_file
from app.schemas import RecallCreate
from app.db.models import Recall


def test_normalize_cpsc_record_full():
    raw_cpsc = {
        "RecallID": 10001,
        "RecallNumber": "23-001",
        "RecallDate": "2023-01-15T00:00:00",
        "Title": "Samsung Recalls Top-Load Washers Due to Fire Hazard",
        "Description": "This recall involves models WA70 and WA80 sold nationwide.",
        "URL": "https://www.cpsc.gov/Recalls/2023/samsung-washers",
        "Hazards": [{"Name": "The washing machine can overheat and cause fire."}],
        "Remedies": [{"Name": "Contact manufacturer for free repair."}],
        "Products": [{"Name": "Samsung Top-Load Washers", "Model": "WA70"}],
        "Manufacturers": [{"Name": "Samsung Electronics"}],
    }

    normalized = normalize_cpsc_record(raw_cpsc)

    assert normalized["external_recall_id"] == "CPSC-23-001"
    assert normalized["product_name"] == "Samsung Top-Load Washers"
    assert normalized["manufacturer"] == "Samsung Electronics"
    assert "WA70" in normalized["model_numbers"]
    assert normalized["recall_date"] == "2023-01-15"
    assert "fire" in normalized["hazard_description"].lower()
    assert "repair" in normalized["remedy"].lower()
    assert normalized["source_url"] == "https://www.cpsc.gov/Recalls/2023/samsung-washers"


def test_normalize_cpsc_record_missing_fields():
    # Record with minimal info - should not hallucinate
    raw_cpsc = {
        "RecallID": None,
        "RecallNumber": None,
        "RecallDate": None,
        "Title": "Appliance Recall Announcement",
        "Description": None,
        "Hazards": [],
        "Remedies": [],
        "Products": [],
        "Manufacturers": [],
    }

    normalized = normalize_cpsc_record(raw_cpsc)

    assert normalized["external_recall_id"] == "CPSC-UNKNOWN-0"
    assert normalized["product_name"] == "Appliance Recall Announcement"
    assert normalized["manufacturer"] is None
    assert normalized["model_numbers"] == []
    assert normalized["recall_date"] is None
    assert normalized["hazard_description"] is None
    assert normalized["remedy"] is None



def test_deduplicate_recalls():
    records = [
        {"external_recall_id": "CPSC-001", "source_url": "https://example.com/1", "product_name": "A"},
        {"external_recall_id": "CPSC-001", "source_url": "https://example.com/1-dup", "product_name": "A-dup"},
        {"external_recall_id": "CPSC-002", "source_url": "https://example.com/2", "product_name": "B"},
        {"external_recall_id": "CPSC-003", "source_url": "https://example.com/2", "product_name": "B-dup-url"},
    ]

    deduped = deduplicate_recalls(records)
    assert len(deduped) == 2
    ids = [r["external_recall_id"] for r in deduped]
    assert ids == ["CPSC-001", "CPSC-002"]


def test_extract_models_from_text():
    text = "The affected models include RF28, RF29, and RF30 with serial numbers..."
    models = extract_models_from_text(text)
    assert "RF28" in models
    assert "RF29" in models
    assert "RF30" in models


def test_import_recalls_to_db(session):
    test_records = [
        {
            "external_recall_id": "TEST-CPSC-101",
            "product_name": "Recall Dishwasher",
            "manufacturer": "Bosch",
            "model_numbers": ["SHX-01"],
            "recall_date": "2024-05-10",
            "hazard_description": "Overheating cord",
            "remedy": "Free inspection",
            "source_url": "https://example.com/recall-shx",
        },
        {
            "external_recall_id": "TEST-CPSC-102",
            "product_name": "Recall Microwave",
            "manufacturer": "GE",
            "model_numbers": ["JVM-12"],
            "recall_date": "2024-06-15",
            "hazard_description": "Spark hazard",
            "remedy": "Replacement",
            "source_url": "https://example.com/recall-jvm",
        },
    ]

    ins, upd = import_recalls_to_db(records=test_records, session=session)
    assert ins == 2
    assert upd == 0

    # Test update (upsert)
    updated_records = [
        {
            "external_recall_id": "TEST-CPSC-101",
            "product_name": "Recall Dishwasher Updated",
            "manufacturer": "Bosch",
            "model_numbers": ["SHX-01", "SHX-02"],
            "recall_date": "2024-05-10",
            "hazard_description": "Overheating cord updated",
            "remedy": "Free inspection",
            "source_url": "https://example.com/recall-shx",
        }
    ]
    ins2, upd2 = import_recalls_to_db(records=updated_records, session=session)
    assert ins2 == 0
    assert upd2 == 1


def test_load_real_recalls_file():
    data_path = Path("data/recalls/cpsc_recalls.json")
    assert data_path.exists(), "CPSC recall dataset JSON must exist"
    records = load_recalls_from_file(data_path)
    assert len(records) > 100
    # Check first record conforms to schema
    RecallCreate(**records[0])


def test_extract_models_from_text_series_and_noise_filtering():
    samsung_desc = (
        "This recall involves several models of Samsung's top-load washers and "
        "include model series WA49B, WA50B, WA51A. "
        "Model Number Serial Number Range WA50B5100AW/US 01J357BT770001L"
    )
    models = extract_models_from_text(samsung_desc)
    assert "WA49B" in models
    assert "WA50B" in models
    assert "WA50B5100AW/US" in models

    lg_desc = (
        "The recall involves three LG washing machine models manufactured between "
        "February 2010 and November 2011. Recalled units: WT5001CW, WT5101HV."
    )
    lg_models = extract_models_from_text(lg_desc)
    assert "WT5001CW" in lg_models
    assert "WT5101HV" in lg_models
    assert "November 2011" not in lg_models
    assert "2010" not in lg_models


def test_normalize_cpsc_record_cleans_fields_and_does_not_fabricate_url():
    raw_cpsc = {
        "RecallID": 24219,
        "RecallNumber": "24219",
        "RecallDate": "not-a-valid-date",
        "Title": "True Manufacturing Recalls Commercial Refrigerators",
        "Description": "Recall involves model number NLE11MN.",
        "URL": None,
        "Hazards": [{"Name": "Compressor can overheat."}],
        "Remedies": [{"Name": "Schedule free repair."}],
        "Products": [{"Name": "Commercial Refrigerators", "Model": "number NLE11MN"}],
        "Manufacturers": [{"Name": "Secop GmbH, of Germany (compressors"}],
    }
    normalized = normalize_cpsc_record(raw_cpsc)
    assert normalized["external_recall_id"] == "CPSC-24219"
    assert normalized["manufacturer"] == "Secop GmbH, of Germany"
    assert normalized["model_numbers"] == ["NLE11MN"]
    assert normalized["recall_date"] is None
    assert normalized["source_url"] is None


def test_is_official_cpsc_url():
    assert is_official_cpsc_url("https://www.cpsc.gov/Recalls/2023/Samsung") is True
    assert is_official_cpsc_url("https://cpsc.gov/Recalls/2026/Test") is True
    assert is_official_cpsc_url("https://www.saferproducts.gov/RestWebServices/Recall") is True
    assert is_official_cpsc_url("https://example.com/fake-cpsc") is False
    assert is_official_cpsc_url(None) is False


def test_validate_real_datasets_and_isolated_reimport(session):
    json_records = load_recalls_from_file(Path("data/recalls/cpsc_recalls.json"))
    csv_records = load_recalls_from_file(Path("data/recalls/cpsc_recalls.csv"))

    assert len(json_records) == len(csv_records)
    assert len(json_records) >= 560

    seen_ids = set()
    for rec in json_records:
        RecallCreate(**rec)
        ext_id = rec["external_recall_id"]
        assert ext_id and ext_id not in seen_ids
        seen_ids.add(ext_id)
        assert rec["product_name"]
        assert rec["manufacturer"]
        datetime.strptime(rec["recall_date"], "%Y-%m-%d")
        assert is_official_cpsc_url(rec["source_url"])

    ins, upd = import_recalls_to_db(records=json_records, session=session)
    assert ins == len(json_records)
    assert upd == 0
    assert session.query(Recall).count() == len(json_records)

    # Re-importing the dataset must update without creating duplicates
    ins2, upd2 = import_recalls_to_db(records=json_records, session=session)
    assert ins2 == 0
    assert upd2 == len(json_records)
    assert session.query(Recall).count() == len(json_records)


def test_import_recalls_in_batch_duplicate_prevention(session):
    records = [
        {
            "external_recall_id": "TEST-DUP-001",
            "product_name": "Test Heater",
            "manufacturer": "Acme",
            "model_numbers": ["AC-100"],
            "recall_date": "2024-01-01",
            "source_url": "https://www.cpsc.gov/Recalls/2024/test-1",
        },
        {
            "external_recall_id": "TEST-DUP-001",
            "product_name": "Test Heater Updated",
            "manufacturer": "Acme",
            "model_numbers": ["AC-100", "AC-101"],
            "recall_date": "2024-01-01",
            "source_url": "https://www.cpsc.gov/Recalls/2024/test-1",
        },
    ]
    ins, upd = import_recalls_to_db(records=records, session=session)
    assert ins == 1
    assert upd == 0
    stored = session.query(Recall).filter_by(external_recall_id="TEST-DUP-001").all()
    assert len(stored) == 1
    assert stored[0].product_name == "Test Heater Updated"
    assert stored[0].model_numbers == ["AC-100", "AC-101"]
