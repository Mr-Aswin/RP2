# ProofGuard — Complete Project Guide

## 1. Project at a Glance

**Project name:** ProofGuard  
**Project title:** Cross-Document Product Identity & Evidence-Based Recall Intelligence  
**Repository:** [Mr-Aswin/RP2](https://github.com/Mr-Aswin/RP2)  
**Application directory:** `ProofGuard/`  
**Current implementation milestone:** Ticket 2 integration, with initial work toward the final product  
**Primary interface:** Streamlit  
**Recall-data geography:** United States CPSC records only

ProofGuard helps a user identify a consumer product from an invoice, manual, warranty document, or product-label image, then search a curated dataset of public product recalls for possible matches. It presents the extracted identity, recall details, evidence, and source links. An optional local language model can explain retrieved evidence.

ProofGuard is an information and evidence-review aid. It does **not** confirm that a particular physical product is recalled, certify product safety, or provide legal advice. Similarity scores are not probabilities.

## 2. Original Project Goal

The proposal describes a flow from product documents to a human-reviewed, evidence-based recall result:

```text
Product documents
    → OCR and text extraction
    → product identity extraction
    → recall database search
    → product/recall matching
    → evidence retrieval
    → human review
    → consumer information/action
```

The proposed technologies include Python, Streamlit, SQLite/MySQL, PyMuPDF, Tesseract, spaCy, RapidFuzz, Hugging Face sentence transformers, Ollama, LangChain, and FAISS/Chroma. The current implementation uses the components listed in the architecture below; it does not use every alternative in the proposal.

## 3. User Workflow

### Step 1: Upload

The user selects a PDF, PNG, JPG, or JPEG document in the Streamlit upload page. Examples include invoices, manuals, warranty cards, and photographs of labels.

### Step 2: Extract text

- Searchable PDF pages are read directly with PyMuPDF.
- Scanned PDF pages are rendered to images and passed through Tesseract OCR.
- Standalone images are preprocessed and passed through Tesseract.
- Image preprocessing includes grayscale conversion, contrast enhancement, and upscaling for smaller images.
- Tesseract orientation detection is attempted; if it cannot determine orientation, the OCR flow continues with the original orientation.
- A missing file, unsupported extension, invalid PDF, or invalid threshold is handled as an error rather than silently treated as valid extracted content.
- A document that yields no readable text is surfaced to the user as having no readable extracted text.

### Step 3: Extract product identity

The product extractor normalizes the OCR text, then looks for:

- Product name
- Brand or manufacturer
- Model number
- Serial number
- Product category

It uses explicit labels, regular expressions, a known-brand dictionary, spaCy named-entity recognition, and known product-name patterns. It filters common false candidates such as invoice IDs, dates, phone numbers, and generic words. Missing or uncertain fields remain empty; the system should not invent product details.

The initial supported categories are:

- Home appliances
- Kitchen appliances
- Electronics

These are classifications supported by the current extractor, not an exhaustive product taxonomy.

### Step 4: Save document and product

The application stores the uploaded document metadata, extracted text, and any identified product fields in SQLite using SQLAlchemy. A document can be saved even if the extractor could not identify a product.

### Step 5: Find recall candidates

The matching engine compares extracted identity information with stored CPSC recall entries. Matches that pass the engine's gates are labelled as potential matches and kept pending review. If the required identity is too incomplete, the interface should communicate insufficient information rather than imply a safe result.

### Step 6: Review details and evidence

The interface presents available recall information, including recall ID, product, manufacturer, affected models, recall date, hazard, remedy, and original source URL. The URL is preserved from the CPSC recall record through collection/import and displayed with the matched recall; Ollama does not invent or select that URL. Evidence can include relevant text from the uploaded product document and text assembled from the recall entry.

Some local recall entries have no model numbers. In that case the matcher cannot check the product's model against that recall's affected models; it may surface a candidate based more heavily on brand and product-name similarity. The UI now displays a warning in this situation. Always verify exact model and serial ranges in the linked CPSC notice.

### Step 7: Ask an evidence-based question

For a selected match, the user can ask a question. The evidence retriever selects relevant stored evidence using vector similarity. If the Ollama Python package and local model/service are available, the RAG pipeline asks the model to answer only from the retrieved evidence. If evidence is absent or the local model is unavailable, the application reports that condition; recall data remains available for review.

## 4. Architecture and Main Modules

```text
app.py
  └── ui/app.py (Streamlit interface)
        ├── app/ocr/document_processor.py
        ├── app/extraction/product_extractor.py
        ├── app/services/document_service.py
        ├── app/matching/matcher.py
        ├── app/recalls/
        └── app/rag/

SQLite (proofguard.db)
  ├── products
  ├── documents
  ├── recalls
  ├── product_recall_matches
  └── evidence
```

### Application entrypoints

- `app.py` imports the Streamlit `main` function.
- `ui/app.py` defines the dashboard, document processing, recall analysis, recall browser, and architecture/about views.

### OCR

- `app/ocr/document_processor.py` handles searchable PDFs, scanned PDFs, and supported images using PyMuPDF, Pillow, and pytesseract.
- Tesseract can be configured through `TESSERACT_CMD`, found on the system path, or found in the standard Windows installation location.

### Extraction

- `app/extraction/product_extractor.py` cleans OCR text and extracts product attributes.
- It returns the existing Pydantic `ProductCreate` schema (or dictionary output through its helper).
- spaCy's `en_core_web_sm` model is loaded lazily; a blank English model is used as a fallback if the trained model is unavailable.

### Database and persistence

- `app/db/database.py` configures the SQLite engine and SQLAlchemy session factory.
- `app/db/models.py` defines the relational data model.
- `app/db/init_db.py` creates the tables if they do not exist.
- `app/schemas.py` defines the Pydantic validation/serialization schemas.
- `app/services/document_service.py` persists documents and products and provides dashboard, recall, and history queries.

### Recall collection and import

- `app/recalls/cpsc_collector.py` collects and normalizes records from the CPSC SaferProducts public API.
- `app/recalls/import_recalls.py` reads JSON or CSV and imports or updates recall records.
- `data/recalls/collection_metadata.json` records collection provenance and queries.
- The stored dataset is a bounded collection for selected product-related queries; it should not be represented as every CPSC recall or a worldwide recall database.

### Matching

- `app/matching/matcher.py` uses RapidFuzz for text and model-number comparisons.
- The matcher stores candidates for persisted products and avoids inserting a second match for an existing product/recall pair.
- Model formatting differences and common prefixes are normalized to reduce avoidable formatting mismatches.

### Evidence and RAG

- `app/rag/evidence_retriever.py` stores relevant product-document passages and recall-record evidence while avoiding duplicates.
- `app/rag/vector_retriever.py` encodes evidence and queries with `sentence-transformers/all-MiniLM-L6-v2`, then ranks them with a FAISS inner-product index over normalized vectors (cosine similarity).
- `app/rag/rag_pipeline.py` supplies retrieved evidence to Ollama model `llama3.2:3b` with instructions to avoid unsupported claims.
- FAISS retrieval is an evidence-ranking step; it does not verify that OCR or the source record is correct.

### Why Ollama?

Ollama runs the selected language model locally. ProofGuard uses it for the natural-language explanation/Q&A step after FAISS has retrieved supporting evidence. RapidFuzz performs product-to-recall matching; the recall database supplies the source URL; Ollama does neither of those jobs. Local inference avoids sending uploaded document text to a hosted LLM API and can work offline after the model is downloaded. The Ollama Python package and service are optional for starting the app, but are required for live AI explanations. Generated answers can still be incomplete or incorrect, so users should consult the displayed evidence and original source.

### Frontend

The Streamlit interface provides:

1. **Dashboard:** counts and recent document/product/match data.
2. **Document upload and extraction:** upload, process, inspect extraction, and persist.
3. **Recall analysis and AI assistant:** review candidates, source details, evidence, and ask questions.
4. **CPSC recall browser:** search and inspect records.
5. **Architecture/About:** summarizes the application flow.

The team-allocation table was removed from the About page. The underlying team contribution notes remain in `docs/`.

## 5. Data Model

The database contains five main entities:

| Table | What it stores |
|---|---|
| `products` | Product name, brand, model number, serial number, category, creation time |
| `documents` | Original filename/path/type, extracted text, linked product, upload time |
| `recalls` | External recall ID, product/manufacturer, model list, date, hazard, remedy, source URL |
| `product_recall_matches` | Product-to-recall relationship, similarity score, review status, creation time |
| `evidence` | Evidence text, evidence type, linked match, optional source document, optional source URL |

`model_numbers` on a recall is stored as a JSON list. The external recall ID is unique in the recall table.

## 6. Matching: What the Score Means

The matcher calculates similarity using three components:

- Brand/manufacturer: weight **0.4**
- Model number: weight **0.4**
- Product name: weight **0.2**

When a component has no score, the weighted score is calculated over the available components. The score is a normalized similarity indicator from 0 to 1; it is **not** statistically calibrated confidence, a probability, or confirmation of a recall.

The current candidate gates include:

- Brand similarity must reach **85/100**.
- If both the extracted product and the recall have model numbers, model similarity must reach **80/100**.
- When one side lacks usable model data, a candidate can pass through the product-name condition if name similarity reaches **90/100**. This can produce false positives for similar products from the same brand.

Passing these gates means “show this for review,” not “the product is recalled.” Thresholds and matching performance should be evaluated against a labelled set before making stronger claims about accuracy.

## 7. Recall Dataset and Coverage

The repository contains **562 records** in its CPSC recall dataset. The dataset was collected from the public CPSC SaferProducts API using queries for selected categories such as washing machines, refrigerators, dishwashers, dryers, microwaves, cooktops, air conditioners, televisions, laptops, batteries, and heaters.

The dataset includes recall identifiers, names, manufacturers, model numbers where present, dates, hazards, remedies, and source URLs. Fields absent in a source record should not be fabricated.

During the repository audit:

- The JSON dataset contained 562 records.
- All 562 external IDs were unique.
- The SQLite database contained 562 recall records.
- 361 JSON records had no model numbers.

These are point-in-time checks of the repository/database inspected during development. A later refresh or a different database file may change the counts.

**Geographic limitation:** This is CPSC/United States recall coverage. It is not global coverage and does not search other countries' regulators.

## 8. Safety, Privacy, and Interpretation

- A potential match is not a confirmed recall.
- “No match found” means no record passed the current matching logic in the searched dataset; it does not prove that the product is safe or that no recall exists.
- Missing/ambiguous identity information should be treated as insufficient information, not as evidence of no recall.
- Similarity scores are not probabilities.
- AI output is intended to be grounded in retrieved evidence, but generated text can still be wrong. Check original source URLs and underlying records.
- The application is not a substitute for manufacturer/regulator instructions, professional advice, or legal advice.
- Uploaded documents and extracted text are stored in the local SQLite database. Users should consider document sensitivity and local access controls before using real personal documents.

## 9. Development Milestones and Team Responsibilities

The project proposal defines three major tickets:

### Ticket 1 — Data and system foundation

The foundation work established project structure, database models and schemas, document persistence, OCR, extraction, CPSC dataset collection/import, and the initial Streamlit UI.

### Ticket 2 — AI and recall integration

The integrated work added CPSC data validation/importer hardening, RapidFuzz product matching, evidence persistence, FAISS evidence retrieval, Ollama RAG, and recall-analysis UI integration.

### Ticket 3 — Final product

The proposal expects final integration, report generation, testing/evaluation, documentation, and demonstration. Some of these are started or represented by the existing tests/UI, but not every proposed deliverable is complete. See **Remaining Work** below.

The contribution records assign responsibilities to:

- **Aswin S — Team Lead:** architecture, database/schema, services, integration, evidence/RAG and frontend integration.
- **Abhinav K:** document processing and OCR.
- **Ashfaq:** recall data collection/import; historical contribution notes also describe product extraction work.
- **Arun Kumar S:** product extraction improvements and matching work.
- **Vignesh M:** initial Streamlit upload and dashboard interface.

These names and task descriptions summarize the repository contribution documentation; they do not independently verify meeting attendance or each person's participation.

## 10. Tests and Verification

The documented current suite contains **110 tests** across:

- Product extraction and OCR-noise handling
- Searchable/scanned PDF and image OCR, orientation, and error handling
- Recall normalization, official URL validation, dataset and importer checks
- Matching positives, negatives, formatting, and persistence/deduplication
- Database/service and schema behavior
- End-to-end document workflows
- Streamlit UI integration
- Evidence retrieval
- FAISS vector retrieval
- RAG prompt/response behavior
- A synthetic PDF product confirmed as a potential match to CPSC record `CPSC-23080`, plus a fictional no-match control against the local CPSC dataset

RAG tests mock the Ollama response, so passing tests do not by themselves prove live LLM output quality. OCR tests use sample/synthetic materials, and database tests use isolated test databases. The positive and negative manual PDF fixtures are in [`data/test_documents/`](../data/test_documents/); the positive fixture uses model/serial details from the [official CPSC recall notice](https://www.cpsc.gov/Recalls/2023/Samsung-Recalls-Top-Load-Washing-Machines-Due-to-Fire-Hazard-Software-Repair-Available). The no-match case is synthetic and means no match in this specific dataset, not evidence that a real product is safe.

When the positive fixture is processed against the current local dataset, it can also surface the 2017 Samsung top-load-washer entry `CPSC-17028`. The record has no model numbers, so the matcher cannot use an affected-model comparison to reject it. This illustrates why potential matches and AI explanations require human verification against the source notice.

The most recent full suite run reported **110 passed**. The fixture test verifies both the CPSC-backed potential match and the synthetic no-match control. RAG tests mock Ollama; live AI output requires a separate runtime check.

Known warning: test runs report SQLAlchemy deprecation warnings for `datetime.utcnow()` defaults. They did not cause test failures in the recorded runs.

## 11. Setup and Run

### Requirements

- Python version supported by the installed project dependencies (the README describes Python 3.11+).
- Project Python dependencies from `requirements.txt`.
- Tesseract OCR for scanned documents and image OCR.
- spaCy English model for full NER extraction; the extractor has a blank-model fallback.
- Ollama and `llama3.2:3b` for live AI explanations. The UI can start without the Ollama Python package, but AI explanation will not be available.

Install the Ollama Python package into the same environment used to launch Streamlit, download the model with `ollama pull llama3.2:3b`, and ensure the Ollama service is running to enable live AI explanations. Restart Streamlit after installing or changing dependencies.

### Setup

From the `ProofGuard/` directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

Install Tesseract separately and make it discoverable on `PATH` or set `TESSERACT_CMD`.

### Initialize and run

```powershell
python -m app.db.init_db
python -m app.recalls.import_recalls
streamlit run app.py
```

The Streamlit interface normally opens at `http://localhost:8501`. The recall importer is designed to upsert by external recall ID; inspect the target database/environment before importing.

### Tests

```powershell
python -m pytest tests/ -v
```

## 12. What Is Not Complete Yet

The project has an end-to-end Streamlit workflow, but the proposal's final-product checklist is not fully met:

1. **FastAPI/API development:** `app/api/` is a stub; there are no implemented FastAPI routes.
2. **Downloadable consumer report:** The current UI does not provide a complete report download/export workflow. The RAG answer and on-screen recall information are not a generated report.
3. **Formal human-review action:** Candidates are presented as pending review, but a full reviewer decision workflow (approve/reject, reviewer identity, rationale, audit trail) is not established.
4. **Match-quality evaluation:** Unit and integration tests exist, but a labelled evaluation dataset with precision, recall, false-positive analysis, and threshold calibration is not documented as complete.
5. **Global/other-regulator coverage:** Only the selected CPSC dataset is integrated.
6. **Production readiness:** Authentication, multi-user access control, deployment hardening, retention controls, and operational monitoring are not established by the current local Streamlit project.
7. **Live AI quality verification:** Automated tests mock Ollama. Live generation depends on the local service/model and must be tested separately.
8. **OCR quality limits:** Poor-quality, rotated, or complex-layout documents can still produce incorrect or incomplete OCR. Extracted fields should be checked against the uploaded document.
9. **Score interpretation:** The similarity measure is not calibrated confidence and should not be described as such.

## 13. Useful Repository References

- [Project README](../README.md)
- [Ticket 1 completion report](./TICKET_1_COMPLETION_REPORT.md)
- [Aswin contribution notes](./Aswin_Contribution.md)
- [Abhinav contribution notes](./Abhinav_Contribution.md)
- [Ashfaq contribution notes](./Ashfaq_Contribution.md)
- [Arun contribution notes](./Arun_Contribution.md)
- [Vignesh contribution notes](./Vignesh_Contribution.md)
- [OCR implementation](../app/ocr/document_processor.py)
- [Product extractor](../app/extraction/product_extractor.py)
- [Recall matcher](../app/matching/matcher.py)
- [CPSC collector](../app/recalls/cpsc_collector.py)
- [Recall importer](../app/recalls/import_recalls.py)
- [Evidence retriever](../app/rag/evidence_retriever.py)
- [FAISS vector retriever](../app/rag/vector_retriever.py)
- [Ollama RAG pipeline](../app/rag/rag_pipeline.py)
- [Streamlit UI](../ui/app.py)
- [Test suite](../tests/)
