# Following one comparison

The unit of work is an ordered pair of PDFs plus a list of requests. Swapping files creates a different comparison. A request can change without changing the extracted document facts.

~~~mermaid
flowchart TD
  A[React uploads or examples] --> B[FastAPI validation and PDF subprocess]
  B --> C[Page and section spans]
  C --> D[All vocabulary matches and phrase checks]
  D --> E[Optional MiniLM ranking]
  E --> F[Optional Gemini discovery]
  F --> G[Normalize fields and verify support]
  G --> H[Assess requests and unrequested changes]
  H --> I[Optional Gemini summary or OpenAI deadline check]
  I --> J[SQLite snapshot]
  J --> K[Report and reviewer events]
  J --> L[Search one report or ask Gemini]
  K --> M[Reload or export snapshot with events]
~~~

## Willow through the code

1. `web/src/main.tsx` uses `load` to fetch two PDFs and editable request text. The same `compare` function posts browser File objects for examples and manual uploads. The server does not receive an example label to decide the result.
2. `app/main.py` checks request size, form fields, upload byte limits and signatures. FastAPI runs synchronous handlers in its worker thread pool. `pipeline.analyze` assigns a new opaque ID. The request text stays outside document interpretation.
3. `extract.extract` passes both file byte streams, their split point and limits to `parser.py` over a pipe with a ten-second timeout. A separate process isolates the native reader from FastAPI threads. The process receives a minimal environment. This isolation does not make hostile PDFs harmless. Files can temporarily spool to disk during multipart handling.
4. `segment` removes repeated margin labels and page counters, and groups wrapped body lines under the original heading. IDs incorporate the comparison, version, page, original section and sequence. Page breaks create distinct source spans. An unnumbered passage has a null section. Missing sections under uncertain segmentation require review. The parser rejects unreadable pages, including obvious scans.
5. `compare.retrieve` checks every heading and body against the vocabulary in `facts.SIGNALS`. It groups continuations and keeps all matching passages, including contradictory ones. An unmatched section appears under **Coverage and unmatched passages**. This first pass has no top-k cutoff. The additional search below can recover some vocabulary misses.
6. `interpret` and `parse_fact` turn “within 25 calendar days after receipt” into quantity 25, unit calendar day and trigger receipt. Ambiguous facts, conflicting values or unresolved scopes block a definitive result. Simple word numbers through 99 and Indian or international whole-amount grouping are supported. No conversion between days, months, weeks or years. Working days map to business days. An unqualified day remains unqualified. A generic invoice and a customer invoice share the default payer. Unknown named parties are a limitation.
7. `compare.compare` records changed fields independently. `verify` checks every cited Source against the report catalog and the entire topic candidate set. The server supplies the body from PDF text. Whitespace can be joined across lines. **Source matched** checks provenance. It cannot establish the correctness of an interpretation.
8. `requests.assess` keeps line order, detects competing targets and calls `judge`. A target is met when every specified supported field matches. Partial needs the same scope, currency, unit, trigger and other fields across both versions, plus a value strictly between the endpoints. For 15 → 25 toward 30, the remaining gap is five calendar days. 35 overshoots. A different unit or timing event is a mismatch. Unsupported bounds and conditions need review.
9. `compare.unexpected` subtracts authorized fields, including strict numeric progress. It can still return a different trigger or party. Aster reaches 30, but changes the timing event to issue. Its extra field is `trigger`. Without requests the report lists differences without calling them unexpected.
10. `schemas.Report` holds the typed snapshot, including timings for the pipeline before persistence. `storage.Store.save` writes a small history projection and complete JSON atomically. The response is HTTP 201. `Results.tsx` renders source passages as text nodes, with changed words highlighted. For a conflict both revised values remain visible.

## Retrieval and Gemini

The six-topic scan always runs, even with an empty checklist. `retrieval.expand` checks weak continuation wording across the complete text, including headings associated with a different topic. A **candidate** is a passage to inspect. The pipeline clears inferred changes for that topic and sets `needs_review`. Ordinary field comparisons on other topics continue.

**MiniLM** uses a pinned quantized ONNX encoder. The setup command and first load check both SHA-256 hashes. The tokenizer produces windows of 256 tokens with a 24-token overlap. The CPU encoder averages unpadded token vectors, normalizes them and takes each passage's highest cosine similarity to the first original renewal or a generic renewal sentence. A heuristic threshold of 0.46 plus period, subject and exclusion checks limits candidates. Similarity can also be high for expiry language. The number is a ranking signal with no probability interpretation. The same local encoder can rank evidence for a question. There is no persistent vector store.

**Concrete rules.** Every Gemini call includes the common policy from [rules.py](../app/rules.py) in the trusted system instruction. Discovery covers all six topics. Drafting uses topics detected in the note, falling back to all six. Summary and question prompts include rules for available choices. User input stays in the data message. The policy describes the local comparison semantics in plain language. The Python parser and request judge remain the executable authority. Keep the policy and tests in sync when changing either.

**Gemini** uses a fixed Google generateContent endpoint with a server-side key. `gemini.Client` sends strict JSON schemas, treats excerpts as untrusted input and has no tools. The client limits each request to 32,000 serialized data characters and 3,200 output tokens. It sets a 4-second connect timeout, 20-second read timeout and a 96,000-byte response limit. It does not retry, follow redirects or log bodies. Each action requires affirmative permission. Only use fictional inputs. A complete short draft can fit within the limits.

| Action | Data sent to Google | Server checks and failure path |
|---|---|---|
| POST /api/requests/parse | Negotiation note | Check both directions for topic changes, preserve recognized targets, reject rewritten conditional notes and require a reviewer to adopt edits. Unsupported or ambiguous notes can require manual entry. |
| POST /api/comparisons with mode=gemini | Up to 36 passages within 16,500 characters, temporary IDs, draft sides and known topics. No local verdict or target. | Require literal phrases for new candidates. Compare independent payment, termination and confidentiality durations with local parsing. A disagreement defers the topic. Missing readings warn. An invalid batch falls back locally and defers apparent removals. |
| Summary in the same comparison | Up to 32 passages within 12,000 characters, server-authored options and unexpected fields | Gemini orders selections. Require every reference for each selected topic. Drop unrelated or incomplete choices. Invalid overall structure discards the summary. |
| POST /api/comparisons/{id}/questions | One question, up to 14 passages within 12,000 characters, server options | Require a complete selection for each recognized topic. Invalid responses return evidence or review findings. An empty selection abstains. Answers are transient. |

The comparison and question payloads exclude file bytes, filenames, raw request lines, saved reviewer notes and unrelated history. The facts and selected excerpts can still contain sensitive information. Review the terms linked in [references](references.md). Pydantic and substring checks constrain shape and provenance. They cannot prove a paraphrase, rule interpretation or summary is correct.

For Q&A, `retrieval.catalog` reconstructs the current snapshot, including unmatched text. `search` ranks it with topic matches, unrequested changes, conflict cues, lexical overlap and optional MiniLM similarity. A question about unexpected changes narrows retrieval to flagged topics. A general change question includes unresolved findings. Both search modes skip the model call if no evidence matches. With **Search locally** the browser receives ranked excerpts. With **Ask Gemini**, the model selects topic and reference IDs. [Verification](../app/verification.py) resolves IDs back to Python-authored statements. Only full evidence sets qualify. Older summary text is hidden on read without changing saved data. The answer can still be incomplete if retrieval misses a clause, a local rule misreads it, or the topic is relevant but does not address the exact question. This is retrieval-augmented generation scoped to one comparison. Questions do not mutate the original result or read another comparison.

**Cedar** shows the distinction between discovery and explanation. Local wording checks already catch “bound for a further twelve months” on page 2, section 4. A live test of the earlier pipeline classified it as possible continuation. The stored discovery records `method=phrase` and its Gemini annotation. The request remains unresolved. See the [separate embedding exercise](evaluation.md) to isolate MiniLM's contribution.

## Optional OpenAI deadline check

This separate mode retrieves termination, payment and confidentiality excerpts from both versions for a second structured reading of deadlines. It runs independently of the Gemini comparison mode.

The server reads environment variables at startup. Export them in your shell or configure your process manager. No automatic dotenv loading. The client has no credential field. Health indicates configuration, which does not establish connectivity, account access or quota. Compose passes optional Gemini environment settings. A configured key alone triggers no requests.

- Each assisted submission requires `mode=assisted` and `allow_external=true`. Absent configuration or permission gives HTTP 409. Choose Local to continue. The UI clears permission after the run.
- `provider.crosscheck` sends one HTTPS request to the allowlisted OpenAI Chat Completions path, with no redirects, retries or tools. At most 12 candidate excerpts and 6,500 serialized input characters are allowed. Data includes source IDs, topics and actual quotes. Quotes can contain names or embedded sensitive text. Filenames, complete PDFs, checklist, notes and labels are excluded. Only use fictional examples. The request sets `store=false`. Provider processing remains external.
- Limits include 4 seconds for connection, 12 seconds per other HTTP operation, 2,400 completion tokens and a 64,000 byte response cap. The prompt treats text as untrusted data. Structured output is checked again by strict Pydantic models. `validate` requires the exact ordered IDs and topics, a real substring for each asserted interval and agreement between the phrase and its quantity and unit. Trigger and polarity are compared with local extraction.
- Unsupported IDs, malformed output, timeout or oversized batches retain local facts, report local fallback, add a warning and mark affected topics for review. Valid disagreement or uncertainty keeps assisted mode with a review flag. The model cannot supply a displayed quote or change stored reviews. The response contains model and token counts only when available. This is a cross-check within retrieved evidence. It cannot discover passages the vocabulary missed.
- For a deliberate, potentially billable synthetic check, set the key and model plus `CLAUSE_BASE_URL=https://api.openai.com/v1` and run `python tools/live.py --send-fictional-excerpts`. It uses a temporary database. This adapter has only been tested with simulated HTTP responses.

## Storage lifecycle

SQLite schema version 1 initializes on startup. Optional report fields have defaults so earlier snapshots reload without a rewrite. `reports` stores the immutable snapshot and history projection. `reviews` stores ordered events under a foreign key. A review targets a request ID or a topic in that report. Confirm, dispute and defer append events with the local reviewer label and UTC time. Reading uses one transaction for the snapshot and event stream. Deletion cascades to its events. A second submission always gets its own ID. The browser disables repeated clicks during a pending submission.

GET history is a bounded recent list. GET by ID and JSON export reload the same snapshot and events without analysis. The original PDFs are unavailable to the server after the request. Editing a checklist in the original tab reuses the in-memory File objects. After reloading, select the files again.
