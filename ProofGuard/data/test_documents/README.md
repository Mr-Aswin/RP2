# ProofGuard Recall-Matching Test Documents

These two PDF files are **synthetic test fixtures**, not genuine purchase documents or proof about a real appliance.

## Positive case: potential CPSC recall match

File: `positive_cpsc_recall_test.pdf`

The fixture uses the Samsung washer model `WA49B5105AV/US` and serial `01J457BT700001W`, taken from the model/serial ranges listed in the official CPSC notice for recall `CPSC-23080`. The invoice-like layout and its use as a test product are synthetic.

Official source: [Samsung Top-Load Washing Machines recall notice](https://www.cpsc.gov/Recalls/2023/Samsung-Recalls-Top-Load-Washing-Machines-Due-to-Fire-Hazard-Software-Repair-Available)

Expected behavior: the app shows one or more **potential matches**, including CPSC record `CPSC-23080`. The local normalized CPSC record currently has no model numbers for this entry, so the matcher cannot use that record's model list to disambiguate it; other similar Samsung washer entries may also appear. Do not treat a candidate or score as confirmation that a specific appliance is recalled.

## Negative case: synthetic control

File: `negative_synthetic_control_test.pdf`

This fixture uses the entirely fictional brand `Acme QZ Test Devices`, model `QZ-TEST-9482`, and product `QZ Test Widget`.

Expected behavior: no potential match in the current local CPSC dataset. This is only a negative software control for this dataset and matcher. It does **not** show that any real product is safe or prove that no recall exists elsewhere.

## Manual UI test

1. Start ProofGuard from the project directory with `streamlit run app.py`.
2. Open **Document Upload & Extraction**.
3. Upload `positive_cpsc_recall_test.pdf`, process it, then review the potential recall results and source links.
4. Upload `negative_synthetic_control_test.pdf` and confirm that the app reports no potential match in the searched CPSC dataset.
5. Treat every result as informational; verify recall details using the linked official CPSC notice.

The PDFs are text-based so the application tests the searchable-PDF path. Separate OCR tests cover scanned PDFs and image input.
