# What was measured

On macOS arm64 with Python 3.12.13, PyMuPDF 1.28.2, FastAPI 0.168.3, Node 26.13.1 and npm 11.20.0, a clean copy passed the commands below. The mode was local, with zero model calls. Exact dependencies live in the lockfiles. Use a fresh output folder to avoid reusing unrelated exports.

~~~sh
python tools/check_inputs.py
python tools/evaluate.py --mode local --output reports/local
python tools/score.py reports/local
python tools/baseline.py
python -m pytest -q
python tools/smoke.py
~~~

The input checker found five fictional pairs, ten two-page PDFs, 43 labelled source bodies and 11 requests. The supplied labels were visible during development. The evaluator sends only PDFs and request lines through multipart POST in a temporary database and exports each GET response. Only the separate scorer loads expected answers for this comparison. All five sample submissions also returned 201 with six findings in a stripped runtime containing no evaluation or tools directory.

| Local measure | Matched / total |
|---|---:|
| Topic status across both drafts | 30 / 30 |
| Request topic and outcome | 11 / 11 |
| Exact unexpected-topic set by pair | 5 / 5 |
| Expected evidence retrieved | 43 / 43 |
| Returned evidence matching gold | 43 / 43 |

The evidence key contains topic, version, one-based page, section and whitespace-normalized body. Precision would be undefined with zero citations. These checks do not score reasoning quality, field-level false positives or unseen contracts. The five known examples are regression fixtures, with no held-out accuracy estimate.

## A simpler comparison

`tools/baseline.py` shares the same extraction and full-topic retrieval. It checks presence and compares sorted body strings for exact equality. It ignores movement. It has no request checker. On the same 30 topic labels it matched **26/30**. It correctly caught the numeric change in Willow payment. Its four misses were Juniper and Orchid payment paraphrases, Orchid termination conflict and Aster liability grouping. For example, 5,00,000 and 500,000 gave different strings but the same INR amount. No request score was assigned to this baseline.

## Reading the five reports

| Pair | What the user should inspect |
|---|---|
| A · Juniper | Both requests met. Payment is unchanged despite the new wording. Renewal removal has an empty revised citation array. Assignment is new. |
| B · Cobalt | Both met. Disabling automatic renewal with written agreement differs from deleting a provision. The same 20 days changed from business to calendar. |
| C · Orchid | The two revised notice clauses disagree. Both are cited. Payment remained 10 business days. Confidentiality moved from 18 to 24 months. |
| D · Willow | One met, one partial, one missed. The payment explanation identifies a five-day gap. Only editing that target to 25 gives two met and no partial, while both other changes remain. |
| E · Aster | Both requests missed. Identical target numbers cannot compensate for business days or an issue trigger. |

## Failure-driven tests

- The first page-boundary implementation incorrectly marked a new numbered section on page 2 as incomplete. The check now accounts for the previous section already having a body.
- A fresh PDF beginning page 2 with “37 calendar days” was treated as section 37. The numeric continuation now stays under section 4 with two page citations. See `test_digits_after_page_break_are_not_a_heading`.
- “Do not delete the renewal clause” originally produced a missed deletion. Explicit preservation now runs before the deletion check. Unknown conditions still defer. See `test_unsupported_request_and_negation`.
- An initial mobile rule hid the history delete icon together with the file icon. The selector now targets only the first button.

**48 tests passed, 0 failed.** Cases include new numbers, currency grouping, negation, conflicting scopes, request-only mutations, role changes, invalid uploads, cross-report references, storage and simulated provider failures. The synthetic provider tests exercise the HTTP protocol. No real inference, model quality, latency or cost was measured.

`tools/smoke.py` submitted both Willow targets, recorded a note, stopped Uvicorn, started a fresh process on the same temporary database, retrieved both exact snapshots including the note, and confirmed 404 responses after deletion. A separate clean installation also passed lint, formatting, TypeScript and production build. The environment emitted PyMuPDF binding deprecation warnings and bundler notices about Lucide client directives. Both verified browser flows worked.

Chrome via Playwright passed at 1366 and 390 CSS pixels with non-local browser requests blocked. For an installed Chrome use `BROWSER_CHANNEL=chrome python tools/browser.py` on macOS or Linux. Otherwise install Chromium with `python -m playwright install chromium` and run `python tools/browser.py`. Add `--capture` to refresh the screenshots with synthetic data. These checks cover the built app, keyboard example loading, swap, changed target, evidence, conflict, decision, reload, JSON download, history, delete confirmation, a damaged upload, recovery and comparison-only mode.

| Screen | Desktop | Phone |
|---|---|---|
| Start | [View](images/start.png) | [View](images/start-mobile.png) |
| Willow | [View](images/willow.png) | [View](images/willow-mobile.png) |
| Orchid | [View](images/orchid.png) | [View](images/orchid-mobile.png) |
| History | [View](images/history.png) | [View](images/history-mobile.png) |
| Invalid file | [View](images/invalid.png) | [View](images/invalid-mobile.png) |

Complex cross-references, OCR, nested conditional exceptions, implicit party scope and unrelated language inside one paragraph remain open problems. Exact citations can accompany a wrong interpretation. The next experiment should freeze rules and test independently labelled, permission-cleared documents with difficult negative cases.
