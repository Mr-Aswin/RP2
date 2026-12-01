"""
End-to-End Workflow Integration Test for Ticket 1
Tests the complete flow:
Document Ingestion -> OCR -> Product Extraction -> Database Persistence -> Recall Preview -> Dashboard Metrics
"""

from pathlib import Path
from types import SimpleNamespace
import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.ocr.document_processor import extract_text
from app.extraction.product_extractor import extract_product_info
from app.services.document_service import (
    save_processed_document,
    get_dashboard_metrics,
    get_available_recalls,
    get_recent_products,
    get_product_recall_details,
)
from app.recalls.cpsc_collector import normalize_cpsc_record
from app.recalls.import_recalls import import_recalls_to_db
from app.matching.matcher import match_product_to_recalls
from app.rag.evidence_retriever import retrieve_and_save_evidence
from app.rag.vector_retriever import retrieve_relevant_evidence
from app.rag.rag_pipeline import generate_rag_response


def test_complete_pdf_workflow(session):
    # 1. Verify sample PDF invoice exists
    invoice_path = Path("data/invoices/synthetic_product_invoice.pdf")
    assert invoice_path.exists(), f"Sample invoice missing at {invoice_path}"

    # 2. Extract text using OCR module (Abhinav)
    extracted_text = extract_text(invoice_path)
    assert len(extracted_text) > 0
    assert "SAMSUNG" in extracted_text.upper() or "WASHING" in extracted_text.upper()

    # 3. Extract product information (Arun / Ashfaq)
    product = extract_product_info(extracted_text)
    assert product.brand == "Samsung"
    assert product.model_number == "WW80T"
    assert product.product_category == "Home Appliance"

    # 4. Save to SQLite database (Aswin)
    doc, db_product = save_processed_document(
        file_name=invoice_path.name,
        file_path=str(invoice_path),
        document_type=".pdf",
        extracted_text=extracted_text,
        product_data=product,
        session=session,
    )

    assert doc.id is not None
    assert db_product is not None
    assert doc.product_id == db_product.id
    assert db_product.brand == "Samsung"

    # 5. Populate sample recalls and verify recall preview (Ashfaq)
    sample_recalls = [
        {
            "external_recall_id": "CPSC-E2E-001",
            "product_name": "Samsung Washing Machine",
            "manufacturer": "Samsung",
            "model_numbers": ["WW80T", "WA70B"],
            "recall_date": "2023-01-10",
            "hazard_description": "Overheating motor risk",
            "remedy": "Repair",
            "source_url": "https://example.com/cpsc-001",
        }
    ]
    import_recalls_to_db(records=sample_recalls, session=session)

    recalls = get_available_recalls(limit=10, search_query="Samsung", session=session)
    assert len(recalls) >= 1
    assert recalls[0].external_recall_id == "CPSC-E2E-001"

    # 6. Verify dashboard metrics reflect the stored data (Vignesh)
    metrics = get_dashboard_metrics(session=session)
    assert metrics["uploaded_documents"] >= 1
    assert metrics["processed_documents"] >= 1
    assert metrics["products_extracted"] >= 1
    assert metrics["recalls_available"] >= 1


def test_complete_image_workflow(tmp_path, session):
    # 1. Create a synthetic product label image (PNG)
    image_path = tmp_path / "product_label.png"
    img = Image.new("RGB", (1800, 700), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=40)

    label_text = (
        "LG ELECTRONICS\n"
        "Product Name: Refrigerator\n"
        "Model No: GL-T432APZY\n"
        "Serial: LGSN998877\n"
        "Made by LG"
    )
    draw.text((80, 80), label_text, fill="black", font=font)
    img.save(image_path)

    # 2. OCR extraction from PNG
    text = extract_text(image_path)
    assert len(text) > 0
    assert "LG" in text.upper()

    # 3. Product attribute extraction
    product = extract_product_info(text)
    assert product.brand == "LG"
    assert product.model_number == "GL-T432APZY"

    # 4. Save to database
    doc, db_product = save_processed_document(
        file_name="product_label.png",
        file_path=str(image_path),
        document_type=".png",
        extracted_text=text,
        product_data=product,
        session=session,
    )

    assert doc.id is not None
    assert db_product is not None
    assert db_product.brand == "LG"
    assert db_product.model_number == "GL-T432APZY"


def test_ticket2_end_to_end_pipeline_through_faiss_and_rag(tmp_path, session, monkeypatch):
    # Step 1: Create controlled PDF product invoice matching a known CPSC recall structure
    pdf_path = tmp_path / "samsung_wa50b_invoice.pdf"
    doc_pdf = pymupdf.open()
    page = doc_pdf.new_page()
    page.insert_text(
        (50, 50),
        (
            "ACME APPLIANCE INVOICE\n"
            "Product: Top-Load Washing Machine\n"
            "Brand: Samsung\n"
            "Model No: WA50B5100AW/US\n"
            "Serial No: 01J357BT770001L\n"
            "Customer purchased Samsung Top-Load Washing Machine model WA50B5100AW/US."
        ),
    )
    doc_pdf.save(pdf_path)
    doc_pdf.close()

    # Step 2: OCR / PDF text extraction
    extracted_text = extract_text(pdf_path)
    assert "WA50B5100AW/US" in extracted_text

    # Step 3: Product extraction
    product = extract_product_info(extracted_text)
    assert product.brand == "Samsung"
    assert product.model_number == "WA50B5100AW/US"

    # Step 4: Persist document & product in isolated DB
    doc, db_product = save_processed_document(
        file_name=pdf_path.name,
        file_path=str(pdf_path),
        document_type=".pdf",
        extracted_text=extracted_text,
        product_data=product,
        session=session,
    )
    assert db_product is not None

    # Step 5: Normalize & import CPSC recall into isolated DB
    normalized_recall = normalize_cpsc_record(
        {
            "RecallID": 23080,
            "RecallNumber": "23080",
            "RecallDate": "2022-12-22T00:00:00",
            "Title": "Samsung Recalls Top-Load Washing Machines Due to Fire Hazard",
            "Description": (
                "This recall involves Samsung top-load washers and includes "
                "model series WA49B, WA50B and model WA50B5100AW/US."
            ),
            "URL": "https://www.cpsc.gov/Recalls/2023/Samsung-Recalls-Top-Load-Washing-Machines-Due-to-Fire-Hazard-Software-Repair-Available",
            "Hazards": [{"Name": "The washing machines can short-circuit and overheat, posing a fire hazard."}],
            "Remedies": [{"Name": "Download the free software update or contact Samsung for a free dongle."}],
            "Products": [{"Name": "Samsung Top-Load Washing Machines", "Model": ""}],
            "Manufacturers": [{"Name": "Samsung Electronics America Inc., of Ridgefield Park, New Jersey"}],
        }
    )
    import_recalls_to_db(records=[normalized_recall], session=session)

    # Step 6: RapidFuzz product-recall matching
    matches = match_product_to_recalls(db_product, db=session)
    assert len(matches) == 1
    match_id = matches[0]["match_id"]
    assert match_id is not None
    assert matches[0]["similarity_score"] >= 0.9

    # Step 7: Evidence retrieval & persistence
    evidence_rows = retrieve_and_save_evidence(match_id=match_id, db=session)
    assert len(evidence_rows) == 3
    assert {e.evidence_type for e in evidence_rows} == {"product_document", "recall_record"}

    # Step 8: Sentence-Transformers + FAISS vector retrieval
    faiss_docs = retrieve_relevant_evidence(
        match_id=match_id,
        query="What is the fire hazard and software remedy?",
        db=session,
        top_k=3,
    )
    assert len(faiss_docs) == 3
    assert "fire hazard" in faiss_docs[0].page_content.lower()
    assert faiss_docs[0].metadata["similarity_score"] > 0

    # Verify insufficient-evidence path when a match has no evidence
    no_ev = generate_rag_response(match_id=999999, query="Is there a recall?", db=session)
    assert "insufficient evidence" in no_ev["answer"].lower()
    assert no_ev["evidence"] == []

    # Step 9: Verify RAG context preparation passed to Ollama
    captured_prompt = {}

    def fake_ollama_chat(**kwargs):
        captured_prompt["model"] = kwargs["model"]
        captured_prompt["user"] = kwargs["messages"][1]["content"]
        return SimpleNamespace(
            message=SimpleNamespace(
                content="Based on the CPSC recall evidence, model WA50B5100AW/US may short-circuit and overheat, posing a fire hazard."
            )
        )

    monkeypatch.setattr("app.rag.rag_pipeline.ollama.chat", fake_ollama_chat)
    rag_res = generate_rag_response(
        match_id=match_id,
        query="What is the safety hazard for WA50B5100AW/US?",
        db=session,
        top_k=3,
    )
    assert captured_prompt["model"] == "llama3.2:3b"
    assert "WA50B5100AW/US" in captured_prompt["user"]
    assert "fire hazard" in rag_res["answer"].lower()
    assert len(rag_res["evidence"]) == 3

    # Step 10: Verify details structure consumed by frontend
    details = get_product_recall_details(db_product.id, session=session)
    assert details["matches"][0]["external_recall_id"] == "CPSC-23080"
    assert len(details["matches"][0]["evidence"]) == 3
