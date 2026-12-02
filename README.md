# RP2 — University Research & Applied AI Projects

Repository containing research projects and implementations for RP2.

## Projects in this Repository

### 1. ProofGuard (`ProofGuard/`)
**ProofGuard – Cross-Document Product Identity & Evidence-Based Recall Intelligence**
- **Status:** Ticket 2 Integrated (OCR, Product Extraction, CPSC Recall Validation, RapidFuzz Matching, Evidence Retrieval, FAISS Vector Search, Ollama RAG Pipeline, Streamlit UI — 109 passing tests)
- **Documentation:** See [`ProofGuard/README.md`](ProofGuard/README.md) and [`ProofGuard/docs/TICKET_1_COMPLETION_REPORT.md`](ProofGuard/docs/TICKET_1_COMPLETION_REPORT.md)
- **Quickstart:**
  ```bash
  cd ProofGuard
  pip install -r requirements.txt
  python -m app.db.init_db
  streamlit run app.py
  ```

### 2. SentimentForge (`SentimentForge/`)
Deep learning sentiment analysis project with Flask and Streamlit interfaces.
