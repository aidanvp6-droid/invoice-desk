# Invoice Processing & Exception Review

**[Open the Invoice Desk demo](https://aidanvp6-droid.github.io/projects/invoice-desk/)** · [Aidan Paul’s portfolio](https://aidanvp6-droid.github.io/)

This application extracts fields from one-page supplier invoices, checks them against orders and receipts, and routes exceptions to a reviewer. The demo uses fictional records. It never sends payments.

**Python · FastAPI · SQLite · scikit-learn · JavaScript · document processing**

![Field accuracy was 95% for the classifier, 87.5% for similar spelling and 40% for exact lookup.](docs/summary.svg)

## Try the demo

[Launch the interactive demo](https://aidanvp6-droid.github.io/projects/invoice-desk/) in your browser. For offline use, open [Invoice-Desk.html](Invoice-Desk.html) on GitHub, select **Download raw file**, and open the downloaded file in your browser.

Open **case 1** to see why a mathematically correct $205 invoice still needs review. Compare cases **2 and 7** to see how duplicate invoices are handled. The demo resets on refresh.

## Two-minute demo

1. Start with **Northbank Athletics, case 1**. A $20.50 unit price for 10 items produces the correct invoice total of $205.00. The order authorizes $17.00 per unit. This $35 discrepancy shows why arithmetic alone cannot clear an invoice.
2. Open **Source text and extraction scores**. Check the supplier, invoice, order, item and amount. Record a rejection reason such as “Request a corrected invoice at the ordered price.” Inspect the audit trail.
3. Select **case 2** and compare it with **case 7**. They share a vendor and invoice number. Approve the first with a note. The later submission stays on hold.
4. Under **Model evaluation**, compare field-level accuracy with fully correct documents and count unnecessary reviews.
5. Use **Export audit log** to examine the decision history. Offline decisions clear when the page reloads. The local Python app stores decisions across restarts.

## Key findings

[Benchmark rows](artifacts/benchmark.csv) · [Results](artifacts/metrics.json) · [Purchasing records](artifacts/purchasing.csv) · [Controls and operating procedure](docs/controls.md)

The extraction model trained on **64 label examples**, including 16 labels that should be ignored. It assigns a type to the text before a delimiter using character sequences, TF-IDF weights and regularized multiclass logistic regression. The value is copied from the original line. An explicit set of rules handles matching and approval eligibility.

| Method | Correct fields | Accuracy |
| --- | ---: | ---: |
| Exact dictionary lookup | 800 / 2,000 | 40.0% |
| Closest spelling using SequenceMatcher | 1,750 / 2,000 | 87.5% |
| Character-based classifier | 1,900 / 2,000 | 95.0% |

The test generated **250 one-page text PDFs**, 50 per layout. Two layouts reuse known label names. Three use new label combinations. Each layout repeats the same eight labels with different values. There are only five underlying template families. Across the three less familiar layouts, 1,100 of 1,200 fields were correct. Inspect `src/fixtures.py` for every label and scenario.

Only **200 of 250 documents** had all eight fields correct. The most difficult layout systematically lost the invoice number and total. Low confidence can also trigger a hold even when extraction was correct.

| Ground truth | Routed to review | Ready for a human |
| --- | ---: | ---: |
| Discrepancy present | 150 | 0 |
| Valid invoice | 40 | 60 |

The review queue captured 150 of 150 planted discrepancies. It also held 40 of 100 valid cases. The 78.9% precision of review referrals shows the cost of conservative routing. Repeated synthetic layouts make these results unsuitable for projecting savings or real-world accuracy. Duplicates are tested separately against persisted records.

## Run locally

Use Python 3.12 in the unzipped project folder. The offline replay needs no server or installation. For uploads, open Terminal in this directory and run the following commands.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [Invoice Desk](http://127.0.0.1:8765) in a browser. Stop the local server with Control+C. For another session, activate the same virtual environment and run `python app.py` again. To start an isolated fresh batch without changing earlier records, use a new filename, for example `INVOICE_DB=practice.sqlite python app.py`.

The first 12 sample files already appear in the queue. Import the four additional examples one time each.

| PDF in samples | Expected first result | What to demonstrate |
| --- | --- | --- |
| upload-12-clean.pdf | Ready | Familiar meaning with new label spelling |
| upload-13-price.pdf | Review | Price differs from the purchase order |
| upload-14-clean.pdf | Review | A correct value has a low label score |
| upload-15-clean.pdf | Review | Two missing fields require verification |

For upload 15, the source shows **Document ID** INV-5046 and **Payable now** $2,868.05. Review every value, fill missing fields, enter a reviewer note and verify. The system reruns the matching rules before allowing a separate approval.

## Reproduce the benchmark and tests

```bash
python build.py
python -m unittest discover -s tests -v
node tests/test_desk.js
```

The build recreates sample PDFs, benchmark rows and the offline demo from scratch without touching the local review database. Node.js 22 or newer is only used by the final logic test. The automated tests use disposable SQLite databases. The [CI workflow](.github/workflows/verify.yml) is configured for this folder as its own repository.

## System boundary

This prototype supports one order, one product line, one invoice and one currency per document. Use trusted fictional files only. The parser expects single-page PDFs containing selectable text with labels separated from values by a colon, equals sign or vertical bar. It does not handle scans, taxes, shipping, credits, partial billing or general tables. Unrecognized orders require review.

The SQLite file contains extracted text, current fields, reviewer notes and snapshots. The original PDF bytes are discarded after parsing. This is a single-user prototype without authentication, actual payments, external vendor integrations or production document isolation. Do not expose it to the public internet or use confidential documents.

## Implementation note

This is an AI-assisted portfolio prototype. ChatGPT generated the implementation, tests, sample data and documentation under user direction. The classifier runs locally. Approval decisions remain with the reviewer.
