"""
ProofGuard - Streamlit Frontend & Intelligence Dashboard
Authors:
  - Vignesh (Ticket 1 Frontend Foundation)
  - Aswin / Team Lead (Ticket 2 Recall Matching, Evidence & RAG Integration)

Displays Dashboard metrics, Document Upload + OCR + Extraction, RapidFuzz Recall
Matching results, Evidence inspection, FAISS + Ollama AI explanations, and the
CPSC Recall Intelligence Explorer.
"""

import os
import sys
import tempfile
from pathlib import Path

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import pandas as pd

from app.db.init_db import init_db
from app.db.database import SessionLocal
from app.ocr.document_processor import extract_text
from app.extraction.product_extractor import extract_product_info
from app.schemas import ProductCreate
from app.rag.vector_retriever import retrieve_relevant_evidence
from app.rag.rag_pipeline import generate_rag_response
from app.services.document_service import (
    save_processed_document,
    save_manual_product,
    get_dashboard_metrics,
    get_recent_documents,
    get_recent_products,
    get_available_recalls,
    get_recent_recall_matches,
    get_product_recall_details,
    run_recall_matching_and_evidence,
)

# Page Configuration
st.set_page_config(
    page_title="ProofGuard — Product Intelligence & Recall Verification",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Ensure database tables exist
init_db()

# Custom Styling
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2.1rem;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1.05rem;
        color: #475569;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 16px;
        text-align: center;
    }
    .metric-value {
        font-size: 2rem;
        font-weight: 700;
        color: #0F172A;
    }
    .metric-label {
        font-size: 0.85rem;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .status-badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .badge-success { background: #DCFCE7; color: #166534; }
    .badge-info { background: #DBEAFE; color: #1E40AF; }
    .badge-warning { background: #FEF3C7; color: #92400E; }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_sidebar():
    st.sidebar.image("https://img.icons8.com/fluency/96/shield.png", width=64)
    st.sidebar.title("ProofGuard")
    st.sidebar.caption("Evidence-Based Recall Intelligence")
    st.sidebar.markdown("---")

    page = st.sidebar.radio(
        "Navigation",
        [
            "📊 Dashboard",
            "📄 Document Upload & Extraction",
            "🛡️ Recall Analysis & AI Assistant",
            "🔍 CPSC Recall Intelligence",
            "ℹ️ Architecture & About",
        ],
    )

    st.sidebar.markdown("---")
    st.sidebar.subheader("System Status")
    st.sidebar.markdown("🟢 **Database:** SQLite Connected")
    st.sidebar.markdown("🟢 **OCR Engine:** PyMuPDF + Tesseract")
    st.sidebar.markdown("🟢 **NLP & Matching:** spaCy + RapidFuzz")
    st.sidebar.markdown("🟢 **RAG Stack:** FAISS + Ollama (`llama3.2:3b`)")
    st.sidebar.markdown("🟢 **Recall Dataset:** CPSC Official Records")

    st.sidebar.markdown("---")
    st.sidebar.caption("ProofGuard Academic Project • Ticket 2")
    return page


def format_match_status(status: str | None) -> str:
    """Return a clear user-facing label distinguishing potential vs confirmed recalls."""
    mapping = {
        "pending_review": "Potential Match (Pending Review)",
        "confirmed_recall": "Confirmed Recall",
        "not_recalled": "Reviewed — Not Recalled",
    }
    if not status:
        return "Potential Match (Pending Review)"
    return mapping.get(status, status.replace("_", " ").title())


def render_product_cards(product: dict):
    """Display product identity attributes."""
    st.subheader("Product Identity")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.text_input(
            "Product Name",
            value=product.get("product_name") or "Not Detected",
            disabled=True,
            key=f"prod_name_{product.get('id', 'preview')}",
        )
        st.text_input(
            "Brand",
            value=product.get("brand") or "Not Detected",
            disabled=True,
            key=f"prod_brand_{product.get('id', 'preview')}",
        )
    with c2:
        st.text_input(
            "Model Number",
            value=product.get("model_number") or "Not Detected",
            disabled=True,
            key=f"prod_model_{product.get('id', 'preview')}",
        )
        st.text_input(
            "Serial Number",
            value=product.get("serial_number") or "Not Available",
            disabled=True,
            key=f"prod_serial_{product.get('id', 'preview')}",
        )
    with c3:
        st.text_input(
            "Product Category",
            value=product.get("product_category") or "Not Available",
            disabled=True,
            key=f"prod_cat_{product.get('id', 'preview')}",
        )
        st.text_input(
            "Database Product ID",
            value=str(product.get("id") or "None"),
            disabled=True,
            key=f"prod_id_{product.get('id', 'preview')}",
        )


def render_recall_matches_evidence_and_ai(details: dict, key_prefix: str):
    """Render recall match results, stored evidence, and FAISS + Ollama AI Q&A."""
    matches = details.get("matches") or []

    st.markdown("---")
    st.subheader("🛡️ Recall Match Results")
    st.info(
        "**Verification Notice:** A similarity score indicates a **potential match** for human verification, "
        "not proof that a unit is officially recalled. Always confirm exact model and serial ranges on the official CPSC notice.",
        icon="ℹ️",
    )

    if not matches:
        st.success("No potential CPSC recall matches exceeded the similarity threshold for this product.")
        return

    match_rows = []
    for m in matches:
        score = m.get("similarity_score")
        score_str = f"{score * 100:.1f}% ({score:.4f})" if score is not None else "—"
        models_str = ", ".join(m.get("model_numbers") or []) or "—"
        match_rows.append(
            {
                "Match ID": m["match_id"],
                "Status": format_match_status(m.get("match_status")),
                "Recall ID": m.get("external_recall_id") or "—",
                "Recall Product Name": m.get("recall_product_name") or "—",
                "Manufacturer": m.get("manufacturer") or "—",
                "Matching Model Numbers": models_str,
                "Similarity Score": score_str,
                "Recall Date": m.get("recall_date") or "—",
                "Source URL": m.get("source_url") or "—",
            }
        )

    st.dataframe(pd.DataFrame(match_rows), use_container_width=True, hide_index=True)

    match_options = {
        f"Match #{m['match_id']} — {m.get('external_recall_id') or m['recall_id']} | {m.get('recall_product_name') or 'Recall'} ({(m.get('similarity_score') or 0) * 100:.1f}%)": m
        for m in matches
    }
    selected_label = st.selectbox(
        "Select a potential recall match to inspect details, evidence, and AI explanation:",
        list(match_options.keys()),
        key=f"{key_prefix}_match_select",
    )
    selected_match = match_options[selected_label]
    selected_match_id = selected_match["match_id"]

    # Detailed Recall Card
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown(f"**Status:** `{format_match_status(selected_match.get('match_status'))}`")
        st.markdown(f"**Recall Product:** {selected_match.get('recall_product_name') or 'N/A'}")
        st.markdown(f"**Manufacturer:** {selected_match.get('manufacturer') or 'N/A'}")
        st.markdown(
            f"**Model Numbers Listed:** {', '.join(selected_match.get('model_numbers') or []) or 'None listed'}"
        )
        if not selected_match.get("model_numbers"):
            st.warning(
                "This recall record has no affected model numbers in the local dataset. "
                "This candidate may be based on brand and product-name similarity only; "
                "verify the exact model and serial range in the official notice."
            )
    with col_b:
        score_val = selected_match.get("similarity_score")
        st.markdown(
            f"**Similarity Score (Indicator Only):** `{score_val * 100:.1f}% ({score_val:.4f})`"
            if score_val is not None
            else "**Similarity Score:** N/A"
        )
        st.markdown(f"**Recall Date:** {selected_match.get('recall_date') or 'N/A'}")
        src_url = selected_match.get("source_url")
        if src_url:
            st.markdown(f"**Official Source URL:** [{src_url}]({src_url})")
            st.caption("This URL comes from the stored recall record; it is not generated by AI.")
        else:
            st.markdown("**Official Source URL:** Not available")

    st.markdown("**Hazard Description:**")
    st.warning(selected_match.get("hazard_description") or "No hazard description recorded.")

    st.markdown("**Corrective Remedy:**")
    st.success(selected_match.get("remedy") or "No remedy recorded.")

    # E. Evidence Display
    st.markdown("---")
    st.subheader("📑 Supporting Evidence")
    evidence_items = selected_match.get("evidence") or []
    if evidence_items:
        for idx, ev in enumerate(evidence_items, start=1):
            ev_type = ev.get("evidence_type") or "evidence"
            doc_name = ev.get("document_name")
            ev_url = ev.get("source_url")
            header_parts = [f"Evidence #{idx}", f"Type: `{ev_type}`"]
            if doc_name:
                header_parts.append(f"Document: `{doc_name}`")
            st.markdown(" • ".join(header_parts))
            st.info(ev.get("evidence_text") or "")
            if ev_url:
                st.caption(f"Source URL: {ev_url}")
    else:
        st.info("No supporting evidence records have been persisted for this match yet.")

    # F. AI Explanation (FAISS + Ollama)
    st.markdown("---")
    st.subheader("🤖 Evidence-Based AI Explanation (FAISS + Ollama)")
    st.caption(
        "FAISS retrieves relevant evidence; the local Ollama model drafts an explanation from it. "
        "Check the cited source because AI output may be incomplete or incorrect."
    )

    question = st.text_input(
        "Ask a question about this product and potential recall:",
        value="What is the safety hazard, recommended remedy, and how does the evidence relate to this product?",
        key=f"{key_prefix}_rag_query_{selected_match_id}",
    )

    if st.button("Ask ProofGuard AI", type="primary", key=f"{key_prefix}_rag_btn_{selected_match_id}"):
        if not question or not question.strip():
            st.warning("Please enter a question.")
            return

        db = SessionLocal()
        try:
            with st.spinner("Retrieving relevant evidence via FAISS and querying Ollama (llama3.2:3b)..."):
                rag_result = generate_rag_response(
                    match_id=selected_match_id,
                    query=question.strip(),
                    db=db,
                    top_k=4,
                )

            st.markdown("**AI Explanation:**")
            if rag_result.get("error") or "insufficient evidence" in rag_result["answer"].lower():
                st.warning(rag_result["answer"])
                if rag_result.get("error"):
                    st.caption(f"AI service detail: {rag_result['error']}")
            else:
                st.success(rag_result["answer"])

            retrieved = rag_result.get("evidence") or []
            if retrieved:
                st.markdown("**Retrieved Evidence Used (FAISS Cosine Similarity):**")
                for i, ev in enumerate(retrieved, start=1):
                    sim = ev.get("similarity_score")
                    sim_text = f"{sim:.4f}" if sim is not None else "N/A"
                    st.markdown(
                        f"**{i}. [{ev.get('evidence_type') or 'evidence'}]** "
                        f"(FAISS similarity: `{sim_text}`)"
                    )
                    st.caption(ev.get("text") or "")
                    if ev.get("source_url"):
                        st.caption(f"Source: {ev['source_url']}")
        except Exception as exc:
            st.error(f"Could not generate AI explanation from Ollama (`llama3.2:3b`): {exc}")
            try:
                fallback_docs = retrieve_relevant_evidence(
                    match_id=selected_match_id,
                    query=question.strip(),
                    db=db,
                    top_k=4,
                )
                if fallback_docs:
                    st.markdown("**Retrieved FAISS Evidence (Ollama unavailable):**")
                    for i, doc in enumerate(fallback_docs, start=1):
                        sim = doc.metadata.get("similarity_score")
                        st.markdown(
                            f"**{i}. [{doc.metadata.get('evidence_type') or 'evidence'}]** "
                            f"(FAISS similarity: `{sim:.4f}`)"
                        )
                        st.caption(doc.page_content)
                        if doc.metadata.get("source_url"):
                            st.caption(f"Source: {doc.metadata['source_url']}")
            except Exception:
                pass
        finally:
            db.close()


def page_dashboard():
    st.markdown('<div class="main-header">🛡️ ProofGuard System Dashboard</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">Cross-Document Product Identity & Evidence-Based Recall Intelligence — Overview</div>',
        unsafe_allow_html=True,
    )

    metrics = get_dashboard_metrics()

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{metrics['uploaded_documents']}</div>
                <div class="metric-label">Uploaded Documents</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{metrics['processed_documents']}</div>
                <div class="metric-label">Processed Documents</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col3:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{metrics['products_extracted']}</div>
                <div class="metric-label">Identified Products</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col4:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{metrics.get('recall_matches', 0)}</div>
                <div class="metric-label">Recall Matches</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col5:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{metrics['recalls_available']}</div>
                <div class="metric-label">CPSC Recalls</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs([
        "⚠️ Recent Recall Results",
        "📋 Recent Identified Products",
        "📁 Recent Document Uploads",
    ])

    with tab1:
        recent_matches = get_recent_recall_matches(limit=15)
        if recent_matches:
            m_data = [
                {
                    "Match ID": m["match_id"],
                    "Status": format_match_status(m.get("match_status")),
                    "Product": m.get("product_name") or "—",
                    "Brand": m.get("brand") or "—",
                    "Model": m.get("model_number") or "—",
                    "Recall ID": m.get("external_recall_id") or "—",
                    "Recall Product": m.get("recall_product_name") or "—",
                    "Similarity": f"{m['similarity_score'] * 100:.1f}%" if m.get("similarity_score") is not None else "—",
                    "Recall Date": m.get("recall_date") or "—",
                }
                for m in recent_matches
            ]
            st.dataframe(pd.DataFrame(m_data), use_container_width=True, hide_index=True)
        else:
            st.info("No recall matches recorded yet. Upload a document or run Recall Analysis to evaluate products.")

    with tab2:
        products = get_recent_products(limit=15)
        if products:
            p_data = [
                {
                    "ID": p.id,
                    "Product Name": p.product_name or "—",
                    "Brand": p.brand or "—",
                    "Model Number": p.model_number or "—",
                    "Serial Number": p.serial_number or "—",
                    "Category": p.product_category or "—",
                    "Created At": p.created_at.strftime("%Y-%m-%d %H:%M") if p.created_at else "—",
                }
                for p in products
            ]
            st.dataframe(pd.DataFrame(p_data), use_container_width=True, hide_index=True)
        else:
            st.info("No products identified yet. Go to **Document Upload & Extraction** to upload a document or enter product details manually.")

    with tab3:
        docs = get_recent_documents(limit=15)
        if docs:
            d_data = [
                {
                    "ID": d.id,
                    "File Name": d.file_name,
                    "Type": d.document_type or "—",
                    "Product ID": d.product_id or "—",
                    "Uploaded At": d.uploaded_at.strftime("%Y-%m-%d %H:%M") if d.uploaded_at else "—",
                }
                for d in docs
            ]
            st.dataframe(pd.DataFrame(d_data), use_container_width=True, hide_index=True)
        else:
            st.info("No documents uploaded yet.")


def page_upload_and_extract():
    st.markdown('<div class="main-header">📄 Document Upload & Extraction</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">Upload a product document or enter its details manually to check for CPSC recalls and inspect supporting evidence.</div>',
        unsafe_allow_html=True,
    )

    uploaded_file = st.file_uploader(
        "Choose a document to process",
        type=["pdf", "png", "jpg", "jpeg"],
        help="Supported formats: PDF (native or scanned), PNG, JPG, JPEG",
    )

    if uploaded_file:
        file_ext = Path(uploaded_file.name).suffix.lower()
        file_size_kb = uploaded_file.size / 1024

        col_meta1, col_meta2, col_meta3 = st.columns(3)
        col_meta1.metric("File Name", uploaded_file.name)
        col_meta2.metric("File Format", file_ext.upper())
        col_meta3.metric("File Size", f"{file_size_kb:.1f} KB")

        st.markdown("---")

        if st.button("🚀 Process Document (OCR + Extraction + Recall Check)", type="primary", use_container_width=True):
            # Save uploaded file to a temporary file for PyMuPDF/pytesseract processing
            with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp_file:
                tmp_file.write(uploaded_file.getbuffer())
                tmp_path = Path(tmp_file.name)

            try:
                with st.spinner("Extracting text via PyMuPDF / Tesseract OCR..."):
                    extracted_text = extract_text(tmp_path)

                if not extracted_text or not extracted_text.strip():
                    st.warning("Document processing completed, but no readable text could be extracted from this document.")
                    return

                with st.spinner("Analyzing text & extracting product identity attributes..."):
                    product = extract_product_info(extracted_text)

                # Persist to database
                with st.spinner("Saving document & product to SQLite database..."):
                    doc, db_product = save_processed_document(
                        file_name=uploaded_file.name,
                        file_path=str(tmp_path),
                        document_type=file_ext,
                        extracted_text=extracted_text,
                        product_data=product,
                    )

                st.session_state["last_extracted_text"] = extracted_text
                st.session_state["last_product_dump"] = product.model_dump()

                if db_product is not None:
                    with st.spinner("Matching product against CPSC recalls and retrieving evidence..."):
                        run_recall_matching_and_evidence(db_product.id)
                    st.session_state["active_product_id"] = db_product.id
                else:
                    st.session_state.pop("active_product_id", None)

                st.success("✅ Document processed, product saved, and recall analysis completed!")

            except Exception as e:
                st.error(f"Error processing document: {str(e)}")
            finally:
                # Cleanup temp file
                if tmp_path.exists():
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

    with st.expander("Don't have a document? Enter product details manually"):
        st.caption("Enter the brand and either the product name or model number to search for potential recalls.")
        with st.form("manual_product_form"):
            manual_product_name = st.text_input("Product Name", key="manual_product_name")
            manual_brand = st.text_input("Brand", key="manual_brand")
            manual_model_number = st.text_input("Model Number", key="manual_model_number")
            manual_serial_number = st.text_input("Serial Number (optional)", key="manual_serial_number")
            manual_product_category = st.text_input("Product Category (optional)", key="manual_product_category")
            manual_submitted = st.form_submit_button(
                "Save Product & Check Recalls",
                type="primary",
                use_container_width=True,
            )

        if manual_submitted:
            manual_product = ProductCreate(
                product_name=manual_product_name,
                brand=manual_brand,
                model_number=manual_model_number,
                serial_number=manual_serial_number,
                product_category=manual_product_category,
            )
            try:
                with st.spinner("Saving product details and checking CPSC recalls..."):
                    db_product = save_manual_product(manual_product)
                    run_recall_matching_and_evidence(db_product.id)
                st.session_state["active_product_id"] = db_product.id
                st.session_state["last_product_dump"] = {
                    "id": db_product.id,
                    "product_name": db_product.product_name,
                    "brand": db_product.brand,
                    "model_number": db_product.model_number,
                    "serial_number": db_product.serial_number,
                    "product_category": db_product.product_category,
                }
                st.session_state.pop("last_extracted_text", None)
                st.success("Product details saved and recall analysis completed.")
            except ValueError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Could not save product details or complete recall analysis: {exc}")

    active_product_id = st.session_state.get("active_product_id")
    if active_product_id:
        details = get_product_recall_details(active_product_id)
        if details:
            render_product_cards(details["product"])

            st.markdown("<br>", unsafe_allow_html=True)
            if st.session_state.get("last_extracted_text"):
                with st.expander("📄 View Extracted Raw Document Text (OCR Preview)"):
                    st.text_area(
                        "Extracted Text",
                        value=st.session_state["last_extracted_text"],
                        height=240,
                        disabled=True,
                    )
            if st.session_state.get("last_product_dump"):
                with st.expander("🔍 View Structured JSON Data"):
                    st.json(st.session_state["last_product_dump"])

            render_recall_matches_evidence_and_ai(details, key_prefix="upload")
    elif st.session_state.get("last_product_dump"):
        render_product_cards(st.session_state["last_product_dump"])
        st.info("No identifying product attributes were detected in this document to match against recalls.")


def page_recall_analysis():
    st.markdown('<div class="main-header">🛡️ Recall Analysis & AI Assistant</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">Inspect identified products, potential CPSC recall matches, supporting evidence, and evidence-grounded AI explanations.</div>',
        unsafe_allow_html=True,
    )

    products = get_recent_products(limit=50)
    if not products:
        st.info("No identified products in the database yet. Upload a document or enter product details on **Document Upload & Extraction**.")
        return

    product_labels = {
        f"#{p.id} — {p.brand or 'Unknown Brand'} | {p.product_name or 'Unnamed Product'} | Model: {p.model_number or 'N/A'}": p.id
        for p in products
    }
    labels_list = list(product_labels.keys())

    default_idx = 0
    active_id = st.session_state.get("active_product_id")
    if active_id is not None:
        for idx, lbl in enumerate(labels_list):
            if product_labels[lbl] == active_id:
                default_idx = idx
                break

    selected_label = st.selectbox(
        "Select an identified product:",
        labels_list,
        index=default_idx,
        key="analysis_product_selector",
    )
    selected_product_id = product_labels[selected_label]
    st.session_state["active_product_id"] = selected_product_id

    if st.button("🔄 Run / Refresh Recall Matching & Evidence Retrieval", key="refresh_match_btn"):
        with st.spinner("Running RapidFuzz matching and updating evidence..."):
            run_recall_matching_and_evidence(selected_product_id)
        st.success("Recall matching and evidence retrieval updated.")

    details = get_product_recall_details(selected_product_id)
    if details:
        render_product_cards(details["product"])
        render_recall_matches_evidence_and_ai(details, key_prefix="analysis")


def page_recall_preview():
    st.markdown('<div class="main-header">🔍 CPSC Recall Intelligence Database</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">Official United States Consumer Product Safety Commission (CPSC) recall repository.</div>',
        unsafe_allow_html=True,
    )

    st.info(
        "ℹ️ **CPSC Repository:** Search and inspect official CPSC appliance and electronics recall records stored in ProofGuard. "
        "To match an uploaded product document and query evidence with AI, use **Document Upload & Extraction** or **Recall Analysis & AI Assistant**.",
        icon="ℹ️",
    )

    search_query = st.text_input(
        "🔎 Search recalls by keyword (e.g. Samsung, Washing Machine, Fire, LG, Refrigerator):",
        placeholder="Type brand, model, product name, or hazard...",
    )

    limit = st.slider("Max records to display:", min_value=10, max_value=200, value=50, step=10)

    recalls = get_available_recalls(limit=limit, search_query=search_query)

    st.write(f"Showing **{len(recalls)}** recall records:")

    if recalls:
        table_rows = []
        for r in recalls:
            models_str = ", ".join(r.model_numbers) if r.model_numbers else "—"
            table_rows.append(
                {
                    "Recall ID": r.external_recall_id,
                    "Product Name": r.product_name or "—",
                    "Manufacturer": r.manufacturer or "—",
                    "Affected Models": models_str,
                    "Recall Date": r.recall_date or "—",
                    "Hazard Description": (r.hazard_description[:120] + "...") if r.hazard_description and len(r.hazard_description) > 120 else (r.hazard_description or "—"),
                    "Remedy": (r.remedy[:100] + "...") if r.remedy and len(r.remedy) > 100 else (r.remedy or "—"),
                    "Source URL": r.source_url or "—",
                }
            )

        df = pd.DataFrame(table_rows)
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.subheader("Detailed Record Inspection")
        selected_id = st.selectbox("Select a Recall ID to view full safety details:", [r.external_recall_id for r in recalls])
        selected_recall = next((r for r in recalls if r.external_recall_id == selected_id), None)

        if selected_recall:
            st.markdown(f"### {selected_recall.product_name or 'Product Recall'}")
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown(f"**External ID:** `{selected_recall.external_recall_id}`")
                st.markdown(f"**Manufacturer:** {selected_recall.manufacturer or 'N/A'}")
                st.markdown(f"**Recall Date:** {selected_recall.recall_date or 'N/A'}")
                st.markdown(f"**Models:** {', '.join(selected_recall.model_numbers) if selected_recall.model_numbers else 'None listed'}")
            with col_b:
                st.markdown(f"**Official URL:** [{selected_recall.source_url}]({selected_recall.source_url})" if selected_recall.source_url else "**Official URL:** None")

            st.markdown("**Hazard Description:**")
            st.warning(selected_recall.hazard_description or "No hazard details available.")

            st.markdown("**Corrective Remedy:**")
            st.success(selected_recall.remedy or "No remedy specified.")
    else:
        st.warning("No recall records matched your search query.")


def page_about():
    st.markdown('<div class="main-header">ℹ️ ProofGuard Architecture & About</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">End-to-End Architecture and Technical Specifications</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        ### Project Overview
        **ProofGuard** is an evidence-based product safety recall intelligence platform that extracts product identities
        from uploaded documents, matches them against official CPSC recall records, retrieves grounded evidence,
        and generates explanations via FAISS vector search and local Ollama (`llama3.2:3b`).

        ### End-to-End Processing Pipeline
        ```
        User Document (PDF / Image)
                    │
                    ▼
        [ Document Processor & OCR ] ──> PyMuPDF + Tesseract OCR
                    │
                    ▼
        [ Product Extractor ]        ──> spaCy NER + Regex + Brand Gazetteer
                    │
                    ▼
        [ RapidFuzz Matcher ]        ──> Weighted Brand / Model / Name Matching
                    │
                    ▼
        [ Evidence + Vector RAG ]    ──> Evidence Table + MiniLM + FAISS + Ollama (llama3.2:3b)
                    │
                    ▼
        [ Streamlit Interface ]      ──> Dashboard, Recall Results, Evidence & AI Q&A
        ```
        """
    )


def main():
    page = render_sidebar()
    if page == "📊 Dashboard":
        page_dashboard()
    elif page == "📄 Document Upload & Extraction":
        page_upload_and_extract()
    elif page == "🛡️ Recall Analysis & AI Assistant":
        page_recall_analysis()
    elif page == "🔍 CPSC Recall Intelligence":
        page_recall_preview()
    elif page == "ℹ️ Architecture & About":
        page_about()


if __name__ == "__main__":
    main()
