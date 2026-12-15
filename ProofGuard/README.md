# ProofGuard

**Cross-Document Product Identity and Evidence-Based Recall Intelligence**

ProofGuard is a local-first Streamlit application that extracts product information from invoices, manuals, warranty documents, and product-label images, then searches a curated US Consumer Product Safety Commission (CPSC) recall dataset for potential matches.

The application combines OCR, NLP, fuzzy matching, SQLite persistence, evidence retrieval, FAISS vector search, and an optional local Ollama language model. It is designed as an evidence-review tool: recall matches require human verification against the official CPSC notice.

**Repository:** [Mr-Aswin/RP2](https://github.com/Mr-Aswin/RP2)<br>
**Application directory:** `ProofGuard/`<br>
**User interface:** Streamlit<br>
**Local database:** SQLite

---

## Key Capabilities

- Upload PDF, PNG, JPG, or JPEG documents.
- Extract searchable text with PyMuPDF or scanned/image text with Tesseract OCR.
- Detect product name, brand, model number, serial number, and category.
- Match extracted identities against 562 normalized CPSC recall records.
- Persist documents, products, recalls, evidence, and match results in SQLite.
- Display `Potential Match (Pending Review)` separately from a confirmed recall workflow status.
- Retrieve supporting product and recall passages with FAISS semantic search.
- Generate optional, evidence-grounded explanations using Ollama and `llama3.2:3b`.
- Search and inspect the locally stored CPSC recall repository.

---

## Processing Workflow

```text
PDF / Image
    |
    v
PyMuPDF or Tesseract OCR
    |
    v
spaCy + Regex + Brand Gazetteer
    |
    v
Extracted Product Identity
    |
    v
SQLite Persistence
    |
    v
RapidFuzz Recall Matching
    |
    v
Evidence Retrieval
    |
    v
MiniLM Embeddings + FAISS
    |
    v
Optional Ollama Explanation
```

### OCR and document processing

- PyMuPDF reads native text from searchable PDF pages.
- Scanned pages and standalone images use Tesseract OCR.
- Images are grayscale-adjusted, contrasted, and enlarged when needed.
- Orientation detection and correction are applied before OCR when supported.

### Product identity extraction

The extractor combines:

- The `en_core_web_sm` spaCy model.
- Regex patterns for model and serial numbers.
- A brand gazetteer for common consumer-product manufacturers.
- Category rules for appliances and electronics.

### Recall matching

Recall matching uses RapidFuzz across brand, model, and product-name fields. It also:

- Rejects incompatible model numbers when both sides provide one.
- Attempts to avoid substring false positives for short brand codes.
- Normalizes formatting differences such as hyphens and spaces.
- Prevents duplicate matches from repeated processing.

Matching scores indicate similarity; they do not prove that a physical product is recalled.

### Evidence and RAG

Evidence passages are stored in SQLite and embedded with `sentence-transformers/all-MiniLM-L6-v2`. FAISS ranks the evidence for a user question. Ollama then drafts an answer from the retrieved context only.

If Ollama or the local model is unavailable, the application continues to show the source evidence and a clear service fallback message.

---

## Application Pages

1. **Dashboard** - Database totals and recent documents, products, and recall matches.
2. **Document Upload & Extraction** - Upload a document and run the complete processing pipeline.
3. **Recall Analysis & AI Assistant** - Review potential matches, source URLs, evidence, and AI answers.
4. **CPSC Recall Intelligence** - Search and inspect recall records stored locally.
5. **Architecture & About** - View the pipeline and project information.

---

## Technology Stack

| Area | Technology |
|---|---|
| UI | Streamlit |
| OCR | PyMuPDF, Tesseract, Pillow |
| NLP | spaCy `en_core_web_sm` |
| Matching | RapidFuzz |
| Database | SQLAlchemy 2.0, SQLite |
| Validation | Pydantic v2 |
| Recall data | CPSC SaferProducts.gov API |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector retrieval | FAISS `IndexFlatIP` |
| Optional LLM | Ollama `llama3.2:3b` |
| Tests | pytest, Streamlit AppTest |

---

## Project Structure

```text
ProofGuard/
├── app/
│   ├── db/                # SQLAlchemy engine, schema, and ORM models
│   ├── extraction/        # Product brand, model, serial, and category extraction
│   ├── matching/          # RapidFuzz recall matching
│   ├── ocr/               # PDF/image text extraction and OCR preprocessing
│   ├── rag/               # Evidence retrieval, FAISS, and Ollama pipeline
│   ├── recalls/           # CPSC collection, normalization, and SQLite import
│   ├── services/          # Workflow and dashboard business logic
│   └── schemas.py         # Pydantic request and response schemas
├── data/
│   ├── invoices/          # Synthetic sample invoice
│   ├── manuals/           # Sample product manuals
│   ├── recalls/           # CPSC JSON/CSV dataset and collection metadata
│   └── test_documents/    # Positive and negative manual test PDFs
├── docs/                  # Team contributions and project reports
├── tests/                 # Unit, integration, UI, and end-to-end tests
├── ui/app.py              # Streamlit page implementation
├── app.py                 # Streamlit entry point
├── proofguard.db          # Local SQLite database
├── requirements.txt
└── README.md
```

---

## Prerequisites

- Python 3.11 or later
- Tesseract OCR
- Optional: Ollama for live local AI explanations

### Install Tesseract

**Windows**

Install Tesseract to `C:\Program Files\Tesseract-OCR\`. The application also detects it through the `TESSERACT_CMD` environment variable or the system `PATH`.

**Ubuntu/Debian**

```bash
sudo apt update
sudo apt install -y tesseract-ocr
```

**macOS**

```bash
brew install tesseract
```

### Install Ollama

Install Ollama from [ollama.com](https://ollama.com/download), then run:

```bash
ollama pull llama3.2:3b
ollama serve
```

Ollama is optional. OCR, extraction, matching, evidence retrieval, and recall browsing do not require it.

---

## Setup

From the repository root:

```bash
cd ProofGuard
python -m venv venv
```

Activate the environment:

**Windows PowerShell**

```powershell
.\venv\Scripts\Activate.ps1
```

**Windows Command Prompt**

```bat
venv\Scripts\activate.bat
```

**Linux/macOS**

```bash
source venv/bin/activate
```

Install dependencies and the spaCy language model:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

Initialize the database and import the bundled CPSC dataset:

```bash
python -m app.db.init_db
python -m app.recalls.import_recalls
```

The bundled recall data contains 562 normalized CPSC records. Importing is an idempotent upsert.

---

## Run the Application

```bash
streamlit run app.py
```

Open `http://localhost:8501`.

You can also run the UI module directly:

```bash
streamlit run ui/app.py
```

---

## Configuration

Copy `.env.example` to `.env` when local overrides are needed:

```text
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

The SQLite location is resolved to `ProofGuard/proofguard.db` by `app/db/database.py`. The CPSC API endpoint in the collector is `https://www.saferproducts.gov/RestWebServices/Recall`.

---

## Testing

Run the complete suite from `ProofGuard/`:

```bash
python -m pytest tests/ -v
```

The suite currently collects 113 tests covering extraction, OCR, recall normalization and import, fuzzy matching, schema and database integration, evidence retrieval, FAISS, RAG, Streamlit UI integration, and end-to-end workflows.

LLM-related tests mock `ollama.chat`, so the full test suite does not require a running Ollama server.

For a manual UI verification, use the positive and negative fixtures in [`data/test_documents/`](data/test_documents/). Their expected behavior and source limitations are documented in [`data/test_documents/README.md`](data/test_documents/README.md).

---

## Recall Data and Verification

The CPSC data is stored locally for fast matching and review. Provenance and collection details are available in:

- `data/recalls/cpsc_recalls.json`
- `data/recalls/cpsc_recalls.csv`
- `data/recalls/collection_metadata.json`

ProofGuard preserves source URLs supplied with normalized recall records. The UI displays those links and the retrieved evidence. Ollama does not create recall IDs or source URLs and does not confirm whether a product is recalled.

Before taking action:

- Verify the brand, exact model number, and serial-number range against the linked CPSC notice.
- Review all matching evidence rather than relying only on a similarity score.
- Treat the positive synthetic fixture as a `potential match`, not as proof that a real appliance is recalled.
- Treat a negative fixture or no-match result as a software test result, not a guarantee that no recall exists.

---

## Known Limitations

- The bundled recall dataset is limited to the CPSC product categories used during collection.
- OCR quality depends on document resolution, scan quality, fonts, and language.
- Missing model numbers can reduce matching confidence or allow false positives.
- RapidFuzz scores are heuristics, not probabilistic recall predictions.
- Ollama can only explain retrieved evidence; it cannot independently verify CPSC records.
- A local match does not establish the identity or recall status of a specific physical unit.

For a complete implementation guide and remaining-work analysis, see [`docs/PROJECT_COMPLETE_GUIDE.md`](docs/PROJECT_COMPLETE_GUIDE.md).

---

## Team

| Team Member | Responsibility |
|---|---|
| Aswin | Architecture, database, services, evidence/FAISS/RAG, Streamlit integration |
| Abhinav | OCR and image preprocessing |
| Ashfaq | CPSC collection, recall normalization, and importer |
| Arun | Product extraction and RapidFuzz matching |
| Vignesh | Initial Streamlit dashboard and upload interface |

---

## Disclaimer

ProofGuard is an academic and informational prototype. It is not a safety certification system, legal advice, or a substitute for the official CPSC recall database or manufacturer support. Always verify recall status using official recall notices and manufacturer information.
