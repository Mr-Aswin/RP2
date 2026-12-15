"""
Frontend Integration Tests for ProofGuard Streamlit UI (ui/app.py)
Uses an isolated temporary SQLite database so proofguard.db is never modified.
"""

from pathlib import Path
from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from streamlit.testing.v1 import AppTest

from app.db.database import Base
from app.db.models import Product, Document, Recall
from app.services.document_service import (
    save_processed_document,
    run_recall_matching_and_evidence,
)
from ui.app import format_match_status


def test_format_match_status_distinguishes_potential_from_confirmed():
    assert "Potential Match" in format_match_status("pending_review")
    assert format_match_status("confirmed_recall") == "Confirmed Recall"
    assert format_match_status(None) == "Potential Match (Pending Review)"


def test_streamlit_ui_dashboard_and_recall_analysis(tmp_path, monkeypatch):
    # Create an isolated temporary SQLite database file
    test_db_path = tmp_path / "test_ui.db"
    test_engine = create_engine(
        f"sqlite:///{test_db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=test_engine)
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    # Seed isolated DB with 1 recall, 1 document, 1 product, 1 match, and evidence
    with TestSessionLocal() as db:
        recall = Recall(
            external_recall_id="CPSC-UI-23080",
            product_name="Samsung Top-Load Washing Machines",
            manufacturer="Samsung Electronics America Inc.",
            model_numbers=[],
            recall_date="2022-12-22",
            hazard_description="Short circuit and overheat fire hazard.",
            remedy="Install free software update.",
            source_url="https://www.cpsc.gov/Recalls/2023/Samsung-UI-Test",
        )
        db.add(recall)
        db.commit()

        _, prod = save_processed_document(
            file_name="ui_invoice.pdf",
            file_path=str(tmp_path / "ui_invoice.pdf"),
            document_type=".pdf",
            extracted_text="Samsung Top-Load Washing Machine model WA50B5100AW/US",
            product_data={
                "product_name": "Samsung Top-Load Washing Machines",
                "brand": "Samsung",
                "model_number": "WA50B5100AW/US",
                "serial_number": "SN-UI-001",
                "product_category": "Home Appliance",
            },
            session=db,
        )
        run_recall_matching_and_evidence(prod.id, session=db)

    # Redirect DB globals to isolated test DB before launching AppTest
    monkeypatch.setattr("app.db.database.engine", test_engine)
    monkeypatch.setattr("app.db.database.SessionLocal", TestSessionLocal)
    monkeypatch.setattr("app.db.init_db.engine", test_engine)
    monkeypatch.setattr("app.services.document_service.SessionLocal", TestSessionLocal)
    monkeypatch.setattr("app.matching.matcher.SessionLocal", TestSessionLocal)

    # Mock Ollama chat so UI RAG integration test runs deterministically offline
    monkeypatch.setattr(
        "app.rag.rag_pipeline.ollama.chat",
        lambda **kwargs: SimpleNamespace(
            message=SimpleNamespace(
                content="Evidence indicates model WA50B5100AW/US has a fire hazard and software update remedy."
            )
        ),
    )

    ui_app_path = Path(__file__).resolve().parents[1] / "ui" / "app.py"
    at = AppTest.from_file(ui_app_path, default_timeout=30)
    at.run()
    assert not at.exception

    # Verify Dashboard rendered recall matches & metrics
    markdown_text = "\n".join(m.value for m in at.markdown)
    assert "Recall Matches" in markdown_text
    assert "Identified Products" in markdown_text

    # Switch to Recall Analysis & AI Assistant page
    at.sidebar.radio[0].set_value("🛡️ Recall Analysis & AI Assistant").run()
    assert not at.exception

    analysis_md = "\n".join(m.value for m in at.markdown)
    analysis_subheaders = "\n".join(s.value for s in at.subheader)
    assert "Recall Match Results" in analysis_subheaders
    assert "Supporting Evidence" in analysis_subheaders
    assert "Potential Match (Pending Review)" in analysis_md
    assert "Evidence #1" in analysis_md
    warning_text = "\n".join(w.value for w in at.warning)
    assert "no affected model numbers" in warning_text.lower()

    # Trigger AI Explanation button
    ask_buttons = [b for b in at.button if "Ask ProofGuard AI" in b.label]
    assert len(ask_buttons) == 1
    ask_buttons[0].click().run()
    assert not at.exception

    success_msgs = "\n".join(s.value for s in at.success)
    assert "fire hazard" in success_msgs.lower()

    # Switch to CPSC Recall Intelligence page
    at.sidebar.radio[0].set_value("🔍 CPSC Recall Intelligence").run()
    assert not at.exception

    # Add a product without a document and confirm it follows the recall workflow.
    at.sidebar.radio[0].set_value("📄 Document Upload & Extraction").run()
    manual_fields = {
        widget.label: widget
        for widget in at.text_input
        if widget.key in {
            "manual_product_name",
            "manual_brand",
            "manual_model_number",
        }
    }
    manual_fields["Product Name"].set_value("Samsung Top-Load Washing Machines")
    manual_fields["Brand"].set_value("Samsung")
    manual_fields["Model Number"].set_value("WA50B5100AW/US")
    next(button for button in at.button if button.label == "Save Product & Check Recalls").click()
    at.run()
    assert not at.exception
    assert any("Product details saved" in message.value for message in at.success)

    with TestSessionLocal() as db:
        manual_product = db.query(Product).filter_by(model_number="WA50B5100AW/US").order_by(Product.id.desc()).first()
        assert manual_product is not None
        assert manual_product.documents == []
        assert len(manual_product.matches) == 1

    test_engine.dispose()
