# Accounts payable workflow and acceptance tests

## Process scope

In the proposed process, receiving staff record received quantities, procurement owns purchase order details, and an accounts payable reviewer compares the invoice against both. All three roles use fictional records here. The model handles field recognition. SQL and explicit rules handle matching. A reviewer owns the final decision.

| Step | Responsible party | Check | Result |
| --- | --- | --- | --- |
| Intake | Application | One unencrypted text PDF up to 2 MB | Reject unsupported input before creating a case |
| Extraction | Classifier | Eight required fields, repeated labels, minimum score 0.52 | Hold uncertain fields for verification |
| Matching | Application | Compare vendor, SKU, quantity, price, order and receipt | Return every detected discrepancy |
| Duplicate control | Database | Normalized vendor and invoice key, approved order key | Hold duplicates and prevent a second approval |
| Verification | Reviewer | Compare all eight values with the source | Save snapshot, clear label uncertainty and recheck |
| Decision | Reviewer | State still open, version current, reason provided | Approve a clean case or reject an open one |
| Monitoring | Process owner | Audit changes, false holds and exceptions | Adjust workflow after independent validation |

## Decision rules

* USD values use integer cents. Quantity must be a positive integer. The invoice total must equal billed quantity times the billed unit price. An order must match the supplier and SKU. Billed quantity must equal ordered quantity and cannot exceed received units.
* A duplicate uses a normalized supplier name and invoice number. Earlier open cases take priority. An approved record always blocks a matching submission. Only one invoice can be approved per order. Partial invoicing is outside scope.
* Open case status is recomputed when the queue is read. Rejection releases duplicate precedence for a later open submission. Finalized cases remain closed. Rechecking before approval and two unique indexes protect the final decision.
* Serializing writes with BEGIN IMMEDIATE and comparing the revision prevent two reviewers from overwriting a stale decision. The event log rejects ordinary UPDATE and DELETE operations. It is a local trace, with no independent tamper-proof guarantee.
* The correction form permits a reviewer to transcribe source text. It cannot verify reviewer honesty. Real deployment would require independent approvals and original-document retention.

## Acceptance scenarios

| Test | Expected outcome |
| --- | --- |
| Case 1 bills $205 against $170 authorized | Unit price hold. A direct approval attempt fails |
| Case 3 bills 24 units and 20 were received | Short receipt hold |
| Case 5 adds $5 to an otherwise valid total | Arithmetic hold |
| Case 7 repeats case 2 | Duplicate hold while 2 is open or approved |
| Case 8 uses a different supplier | Supplier hold |
| Case 10 lacks a matching order | Unknown order hold |
| Verify an ambiguous yet correct document | Recheck rule set and preserve the original extraction snapshot |
| Approve a record after it was revised | Reject stale version until refreshed |
| Upload a malformed or oversized file | Reject without creating a record |

## API and data model

The application binds to the local machine. Write requests require the header `X-Invoice-Desk: local` as a simple browser request guard. This does not authenticate users. The [schema](../src/schema.sql) defines four tables and a matching view.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/desk` | Current cases, original text, scores, results and event history |
| POST | `/api/import` | Multipart PDF in field `file` |
| POST | `/api/cases/{id}/decision` | JSON with action, note, revision, and all fields for verification |

The local UI and offline replay share one template. The replay has no live model and simulates the specific sample decisions in memory. The server is the authoritative implementation for new inputs.

## Pilot proposal

Select a fresh set of independently labeled invoices grouped by supplier. Keep entire suppliers out of training. Track field accuracy, fully correct records, incorrectly cleared discrepancies, review minutes and the share of valid invoices held. Separate structured exports from scanned or multi-line invoices. Establish acceptable error costs with an accounts payable lead before adjusting the score threshold. Time comparable manual and assisted batches before estimating labor savings.
