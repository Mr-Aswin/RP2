# ProofGuard — Cross-Document Product Identity & Evidence-Based Recall Intelligence

**Current Milestone:** Ticket 2 Integrated — Document OCR, Product Identity Extraction, CPSC Recall Validation, RapidFuzz Matching, Evidence & FAISS Vector Retrieval, Ollama RAG Pipeline, and Streamlit Dashboard.

---

## 1. Project Overview

**ProofGuard** is an evidence-based product safety intelligence platform that identifies consumer products from heterogeneous documents (purchase invoices, user manuals, warranty cards, label photos) and checks them against official US Consumer Product Safety Commission (CPSC) recall records.

For the full implementation walkthrough, architecture, safety limitations, test coverage, and remaining work, see the [Complete Project Guide](docs/PROJECT_COMPLETE_GUIDE.md).

### End-to-End Processing Workflow
1. **Document Upload:** User uploads a PDF or image (`PNG`, `JPG`, `JPEG`) via the Streamlit UI.
2. **OCR & Text Extraction:** PyMuPDF extracts native PDF text; scanned PDF pages and images fall back to preprocessed, orientation-corrected Tesseract OCR.
3. **Product Identity Extraction:** spaCy NER (`en_core_web_sm`), regex patterns, and a brand gazetteer extract `product_name`, `brand`, `model_number`, `serial_number`, and `product_category`.
4. **SQLite Persistence:** Documents and products are stored in `proofguard.db` via SQLAlchemy 2.0 ORM.
5. **RapidFuzz Product–Recall Matching:** Weighted brand, model number, and product name similarity checks identify potential recall matches while rejecting incompatible model numbers and preventing duplicates.
6. **Evidence Retrieval:** Relevant product-document passages and recall hazard/remedy details are persisted to the `evidence` table.
7. **FAISS Vector Search:** Evidence passages and user queries are embedded with `sentence-transformers/all-MiniLM-L6-v2` (384-dim) and ranked via cosine similarity (`faiss.IndexFlatIP`).
8. **Evidence-Grounded AI Explanation (Ollama):** FAISS retrieves relevant evidence and local `llama3.2:3b` drafts an explanation from it. The answer can be incomplete or wrong and must be checked against its sources.
9. **Streamlit Dashboard & Recall Analysis UI:** Displays metrics, extracted product attributes, potential recall match indicators, supporting evidence, official CPSC source URLs, and interactive AI Q&A.

---

## 2. What Was Implemented & Updated in Ticket 2

- **OCR Improvements (`app/ocr/document_processor.py`):** Image grayscale/autocontrast/upscaling preprocessing, Tesseract OSD orientation detection/correction, and expanded OCR edge-case tests (`tests/test_ocr.py`).
- **Recall Dataset Validation & Importer Hardening (`app/recalls/cpsc_collector.py`, `app/recalls/import_recalls.py`):**
  - Improved `extract_models_from_text` (`series` keyword support, `re.finditer`, noise/date/unit filtering via `_clean_model_token`) and `normalize_cpsc_record` (manufacturer parenthesis cleanup, `YYYY-MM-DD` date validation, preserving official URLs without fabricating URLs).
  - Added `is_official_cpsc_url` validation for `cpsc.gov` / `saferproducts.gov` domains.
  - Added in-batch duplicate protection in `import_recalls_to_db` and validated all 562 records in `data/recalls/cpsc_recalls.json` and `cpsc_recalls.csv` against an isolated test DB (`tests/test_recalls.py`).
- **RapidFuzz Matching Review & Refinements (`app/matching/matcher.py`):**
  - Improved `compare_text` for minor brand spelling variations and multi-word brands inside long CPSC manufacturer strings while guarding short (`< 3` char) brand codes against substring false positives.
  - Improved `compare_model_numbers` to strip legacy `number`/`model` prefixes and tolerate hyphen/space formatting differences.
  - Updated `match_product_to_recalls` to reject incompatible model numbers (`model_score < 80`) when both product and recall provide model numbers, support optional `db` session injection, and return `match_id` and recall metadata.
  - Added 12 positive, negative, and DB persistence/deduplication tests (`tests/test_matching.py`).
- **Evidence Retrieval, FAISS & Ollama RAG (`app/rag/`):**
  - `evidence_retriever.py`: Extracts matching product-document passages and recall details into `Evidence` without duplicates.
  - `vector_retriever.py`: Embeds stored evidence with `all-MiniLM-L6-v2` and performs FAISS `IndexFlatIP` cosine search returning LangChain `Document` objects.
  - `rag_pipeline.py`: Formats evidence context, queries local Ollama (`llama3.2:3b`), and returns `"Insufficient evidence is available to answer this question."` when no evidence is found.
  - Ollama is used to draft natural-language explanations from retrieved evidence. It does not collect recalls, choose the official source URL, or confirm that a product is recalled. Running it locally avoids sending document text to a hosted LLM API; the Ollama package, local service, and model are needed only for live AI answers.
- **Frontend & Service Integration (`app/services/document_service.py`, `ui/app.py`):**
  - Extended dashboard metrics (`recall_matches`), recent recall results table, and product-recall-evidence detail loaders.
  - Integrated upload-to-match-to-evidence pipeline, dedicated **Recall Analysis & AI Assistant** page, explicit `Potential Match (Pending Review)` vs. `Confirmed Recall` labeling, evidence inspection, and AI Q&A with graceful fallback when local Ollama is offline.
  - Added Streamlit `AppTest` UI integration tests (`tests/test_ui_integration.py`) and Ticket 2 end-to-end tests (`tests/test_workflow_e2e.py`).

---

## 3. Directory Structure

```text
ProofGuard/
├── app/
│   ├── api/                        # API package stub (reserved for REST endpoints)
│   ├── db/
│   │   ├── database.py             # SQLite engine & SessionLocal
│   │   ├── init_db.py              # SQLAlchemy schema initialization
│   │   └── models.py               # Product, Document, Recall, ProductRecallMatch, Evidence
│   ├── extraction/
│   │   └── product_extractor.py    # spaCy NER + regex + brand gazetteer extractor
│   ├── matching/
│   │   └── matcher.py              # RapidFuzz weighted brand/model/name matcher
│   ├── ocr/
│   │   └── document_processor.py   # PyMuPDF + Tesseract OCR with preprocessing & OSD
│   ├── rag/
│   │   ├── evidence_retriever.py   # Product & recall evidence extraction/persistence
│   │   ├── vector_retriever.py     # SentenceTransformer (all-MiniLM-L6-v2) + FAISS search
│   │   └── rag_pipeline.py         # Evidence-grounded Ollama (llama3.2:3b) RAG pipeline
│   ├── recalls/
│   │   ├── cpsc_collector.py       # Official CPSC SaferProducts API collector & normalizer
│   │   └── import_recalls.py       # Idempotent SQLite recall importer/upserter
│   ├── services/
│   │   └── document_service.py     # Persistence, dashboard metrics, and match/evidence loaders
│   └── schemas.py                  # Pydantic v2 schemas
├── data/
│   ├── invoices/                   # Sample synthetic invoice PDF
│   ├── manuals/                    # Sample washing machine manuals
│   ├── recalls/                    # 562 CPSC recall records (JSON, CSV, metadata)
│   └── test_documents/             # Synthetic positive and negative matching PDFs
├── docs/                           # Team contribution documentation & Ticket 1 report
├── tests/                          # Pytest test suite (110 tests)
├── ui/
│   └── app.py                      # Multi-page Streamlit application
├── app.py                          # Top-level Streamlit launcher
├── proofguard.db                   # SQLite database (562 CPSC recalls)
└── requirements.txt                # Project dependencies
```

---

## 4. Team Responsibilities & Deliverables

| Team Member | Responsibility | Key Modules |
|---|---|---|
| **Aswin (Lead)** | Architecture, DB Schema, Services, Evidence/FAISS/RAG, Frontend Integration | `app/db/`, `app/services/`, `app/rag/`, `ui/app.py` |
| **Abhinav** | PDF Extraction, Preprocessing & Tesseract OCR | `app/ocr/document_processor.py` |
| **Ashfaq** | CPSC Recall Collection, Dataset Validation & Importer | `app/recalls/cpsc_collector.py`, `app/recalls/import_recalls.py` |
| **Arun** | Product Extraction & RapidFuzz Matching | `app/extraction/product_extractor.py`, `app/matching/matcher.py` |
| **Vignesh** | Initial Streamlit Dashboard & Upload UI | `ui/app.py`, `app.py` |

---

## 5. Setup & Installation

### Prerequisites
- **Python:** 3.11+
- **Tesseract OCR:**
  - Windows: Install to `C:\Program Files\Tesseract-OCR\tesseract.exe` (or set `TESSERACT_CMD`).
  - Linux: `sudo apt update && sudo apt install -y tesseract-ocr`
  - macOS: `brew install tesseract`
- **Ollama (for live AI explanations):**
  - Install from [ollama.com](https://ollama.com/download), then pull the model and start the server:
    ```bash
    ollama pull llama3.2:3b
    ollama serve
    ```

### Python Dependencies
```bash
cd ProofGuard
python -m venv venv
# Activate venv, then:
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### Database Initialization & Recall Import
```bash
# Initialize SQLite tables (creates proofguard.db if missing)
python -m app.db.init_db

# Import CPSC recalls from data/recalls/cpsc_recalls.json (idempotent upsert)
python -m app.recalls.import_recalls
```

---

## 6. Running the Application

```bash
streamlit run app.py
# or
streamlit run ui/app.py
```

Open `http://localhost:8501` in your browser. Views included:
1. **Dashboard:** Metrics for uploaded documents, processed documents, identified products, recall matches, and CPSC recalls, plus recent results tables.
2. **Document Upload & Extraction:** Upload PDF/PNG/JPG/JPEG files to run OCR, extract product identity, match recalls, persist evidence, and inspect AI explanations.
3. **Recall Analysis & AI Assistant:** Select any identified product, refresh RapidFuzz matching, review potential recall details & supporting evidence, and ask questions via FAISS + optional local Ollama.
4. **CPSC Recall Intelligence:** Search and inspect the stored CPSC recall repository.
5. **Architecture & About:** End-to-end pipeline overview and team matrix.

---

## 7. Automated Test Suite

Run all 110 tests from `ProofGuard/`:
```bash
python -m pytest tests/ -v
```

| Test File | Tests | Scope |
|---|---:|---|
| `tests/test_extraction.py` | 52 | Product attribute & OCR-noise extraction |
| `tests/test_ocr.py` | 16 | Searchable PDF, scanned PDF, image OCR, orientation, error handling |
| `tests/test_matching.py` | 12 | RapidFuzz positive, negative, and DB persistence/dedup cases |
| `tests/test_recalls.py` | 11 | CPSC normalization, official URL validation, dataset & isolated re-import checks |
| `tests/test_schemas.py` | 5 | Pydantic v2 validation |
| `tests/test_document_service.py` | 3 | Persistence, dashboard metrics, recall matching service |
| `tests/test_workflow_e2e.py` | 3 | Ticket 1 & Ticket 2 end-to-end workflows (PDF/Image -> FAISS -> RAG) |
| `tests/test_integration.py` | 2 | SQLAlchemy + Pydantic model integration |
| `tests/test_ui_integration.py` | 2 | Streamlit `AppTest` UI & AI workflow integration |
| `tests/test_evidence_retriever.py` | 1 | Evidence extraction & duplicate prevention |
| `tests/test_rag_pipeline.py` | 1 | RAG prompt & evidence response (with `ollama.chat` mocked) |
| `tests/test_vector_retriever.py` | 1 | `all-MiniLM-L6-v2` + FAISS cosine retrieval |
| `tests/test_sample_match_scenarios.py` | 1 | Actual CPSC positive sample and synthetic no-match control |
| **Total** | **110** | **110 passing** (isolated test DBs; `ollama.chat` mocked where LLM is invoked) |

> **Note on Live Ollama Verification:** Automated RAG, UI, and E2E tests mock `ollama.chat` so the suite runs deterministically without requiring a running Ollama server. Live `llama3.2:3b` generation requires the Ollama daemon running locally on `http://localhost:11434`.

Manual positive and negative PDF fixtures are in [`data/test_documents/`](data/test_documents/). See its README for the official CPSC source and interpretation notes.

### Recall source links and incomplete models

The recall collector preserves the source URL provided with a CPSC record. The importer stores it in SQLite, the matcher returns it with the candidate, and the UI displays it. The URL is sourced from the recall record, not generated by Ollama. Some imported records have no model numbers; the UI warns when this is true because a candidate may then rely on brand/product-name similarity and may be a false positive. Verify the exact model and serial range in the CPSC notice.
