# What was measured

On macOS arm64 with Python 3.12.13, PyMuPDF 1.28.2, FastAPI 0.168.3, Node 26.13.1 and npm 11.20.0, a clean copy passed the commands below. The automated default run used Local with zero model calls. Exact dependencies live in the lockfiles. Use a fresh output folder to avoid reusing unrelated exports.

~~~sh
python tools/check_inputs.py
python tools/evaluate.py --mode local --output reports/local
python tools/score.py reports/local
python tools/baseline.py
python -m pytest -q
python tools/smoke.py
~~~

The input checker found five fictional pairs, ten two-page PDFs, 43 labelled source bodies and 11 requests. The supplied labels were visible during development. The evaluator sends only PDFs and request lines through multipart POST in a temporary database and exports each GET response. Only the separate scorer loads expected answers for this comparison. Cedar is a sixth demonstration pair outside the scoring set. The app also runs from a stripped copy without evaluation data.

| Measure in each of Local and MiniLM | Matched / total |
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

## What does semantic search add?

With the optional packages and model installed, run these commands in a POSIX shell.

~~~sh
python tools/setup_minilm.py
CLAUSE_MINILM_DIR="$HOME/.cache/clausetrace/minilm" python tools/evaluate.py --mode semantic --output reports/semantic
python tools/score.py reports/semantic
python tools/renewal_study.py
~~~

The study generates a new PDF pair for every sentence. The original renews automatically. Each revision puts a new sentence on page 2, section 4. A hit requires **Needs review** for the removal request plus the exact revised quote, page and section. Controls describe unrelated or non-renewing terms. The rules and filters were refined using development examples. This is a diagnostic comparison on deliberately difficult wording.

| Mode | Rewrites flagged for review | Controls also flagged |
|---|---:|---:|
| Local rules | 7 / 10 | 0 / 8 |
| Local rules with MiniLM | 10 / 10 | 1 / 8 |

“A further twelve-month term takes effect on expiry” escaped rules alone. The embedding pass retrieved it. It also surfaced “The agreement is for a single term of twelve months.” The latter is a false alarm. A reviewer sees the full passage. Rules alone marked three missed rewrites as successful removals, so check the unmatched text carefully. These results do not measure general accuracy, prove an agreement renews or establish a safe confidence threshold.

## Live Gemini check

The rule-guided pipeline uses a different response format. Its offline tests check outgoing instructions, independent deadline readings and citation selection. The grounding tests now supply valid selections for positive controls and attempt to insert unsupported prose for negative controls. Additional tests cover valid-shaped selections with swapped, duplicate or incomplete evidence. These tests do not measure live hallucination frequency.

The following results are historical. A separate Chrome run on the earlier pipeline used **gemini-3.1-flash-lite** with MiniLM and the fictional Cedar pair. It produced two editable requests, checked eight passages, returned three linked summary items and answered a renewal question with both drafts and a review warning. An unrequested cap increase was still visible. The test checked the permission reset on swap, export, a summary link, a saved note and reload. An earlier attempt timed out during checklist drafting. Another generated sentence failed validation. Local evidence stayed accessible. Live language, availability, usage and timing can vary. This exercise measures integration behavior. It has no general AI quality score.

The optional command below sends a fictional note, excerpts, comparison facts and a question to Google and may incur charges. Build the client and install Playwright Chromium first. Supply a server-side environment key, or add `--saved-key` if a private key file is configured. Use `BROWSER_CHANNEL=chrome` for an installed Chrome. To collect screenshots and the example export, add `--output reports/cedar-live` with a new path.

~~~sh
python tools/live_gemini.py --send-fictional-excerpts
~~~

## Failure-driven tests

- A checklist could retain both numbers but assign the payment deadline to termination. The validator checks recognizable topics, parties and qualifiers separately. Reordering the lines is allowed.
- A question with no matching passage could send unrelated excerpts to Gemini. Local and external searches now use the same evidence selection. Topic-specific answers include both sides when available. Where a single-draft claim contradicts a recognizable duration, the response falls back to local evidence.
- A renewal that depends on signing a new order requires review. Giving written notice does not by itself mean the parties must agree in writing. These cases run against the same parser as the PDF comparison.

- The first page-boundary implementation incorrectly marked a new numbered section on page 2 as incomplete. The check now accounts for the previous section already having a body.
- A fresh PDF beginning page 2 with “37 calendar days” was treated as section 37. The numeric continuation now stays under section 4 with two page citations. See `test_digits_after_page_break_are_not_a_heading`.
- “Do not delete the renewal clause” originally produced a missed deletion. Explicit preservation now runs before the deletion check. Unknown conditions still defer. See `test_unsupported_request_and_negation`.
- An initial mobile rule hid the history delete icon together with the file icon. The selector now targets only the first button.

**109 tests passed, 0 failed.** Cases include new numbers, currency grouping, negation, conflicting scopes, request-only mutations, role changes, invalid uploads, cross-report references, storage and simulated provider failures. The synthetic provider tests exercise the HTTP protocol. The optional live run above is separate from this count.

`tools/smoke.py` submitted both Willow targets, recorded a note, stopped Uvicorn, started a fresh process on the same temporary database, retrieved both exact snapshots including the note, and confirmed 404 responses after deletion. A separate clean installation also passed lint, formatting, TypeScript and production build. The environment emitted PyMuPDF binding deprecation warnings and bundler notices about Lucide client directives. Both verified browser flows worked.

Chrome via Playwright passed at 1366 and 390 CSS pixels with non-local browser requests blocked. For an installed Chrome use `BROWSER_CHANNEL=chrome python tools/browser.py` on macOS or Linux. Otherwise install Chromium with `python -m playwright install chromium` and run `python tools/browser.py`. Add `--capture` to refresh the screenshots with synthetic data. These checks cover the built app, keyboard example loading, swap, changed target, evidence, conflict, decision, reload, JSON download, history, delete confirmation, a damaged upload, recovery and comparison-only mode.

| Screen | Desktop | Phone |
|---|---|---|
| Start | [View](images/start.png) | [View](images/start-mobile.png) |
| Willow | [View](images/willow.png) | [View](images/willow-mobile.png) |
| Orchid | [View](images/orchid.png) | [View](images/orchid-mobile.png) |
| History | [View](images/history.png) | [View](images/history-mobile.png) |
| Cedar local search | [View](images/cedar-local.png) | [View](images/cedar-local-mobile.png) |
| Cedar Gemini summary | [View](images/cedar-gemini.png) | [View](images/cedar-gemini-mobile.png) |
| Cedar Gemini answer | [View](images/ask-gemini.png) | [View](images/ask-gemini-mobile.png) |
| Invalid file | [View](images/invalid.png) | [View](images/invalid-mobile.png) |

Complex cross-references, OCR, nested conditional exceptions, implicit party scope and unrelated language inside one paragraph remain open problems. Exact citations can accompany a wrong interpretation. The next experiment should freeze rules and test independently labelled, permission-cleared documents with difficult negative cases.
