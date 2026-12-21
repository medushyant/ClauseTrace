# Following one comparison

The unit of work is an ordered pair of PDFs plus a list of requests. Swapping files creates a different comparison. A request can change without changing the extracted document facts.

~~~mermaid
flowchart TD
  A[React form or example loader] --> B[FastAPI create]
  B --> C[PDF subprocess]
  C --> D[Page spans and coverage]
  D --> E[Retrieve all matching sections]
  E --> F[Normalize and compare six topics]
  F --> G[Verify citations]
  G --> H{Assisted and authorized?}
  H -->|Yes| I[Second deadline extraction and source checks]
  I --> J[Assess requests and unexpected fields]
  H -->|No| J
  J --> K[Save immutable SQLite snapshot]
  K --> L[Report and evidence viewer]
  L --> M[Append reviewer event]
  M --> N[Reload or export snapshot with events]
~~~

## Willow through the code

1. `web/src/main.tsx` uses `load` to fetch two PDFs and editable request text. The same `compare` function posts browser File objects for examples and manual uploads. The server does not receive an example label to decide the result.
2. `app/main.py` checks request size, form fields, upload byte limits and signatures. FastAPI runs synchronous handlers in its worker thread pool. `pipeline.analyze` assigns a new opaque ID. The request text stays outside document interpretation.
3. `extract.extract` passes both file byte streams, their split point and limits to `parser.py` over a pipe with a ten-second timeout. A separate process isolates the native reader from FastAPI threads. The process receives a minimal environment. This isolation does not make hostile PDFs harmless. Files can temporarily spool to disk during multipart handling.
4. `segment` removes repeated margin labels and page counters, and groups wrapped body lines under the original heading. IDs incorporate the comparison, version, page, original section and sequence. Page breaks create distinct source spans. An unnumbered passage has a null section. Missing sections under uncertain segmentation require review. The parser rejects unreadable pages, including obvious scans.
5. `compare.retrieve` checks every heading and body against the vocabulary in `facts.SIGNALS`. It groups continuations and keeps all matching passages, including contradictory ones. An unmatched section appears under **Coverage and unmatched passages**. There is no vector index or top-k cutoff. A vocabulary miss can still hide a clause.
6. `interpret` and `parse_fact` turn “within 25 calendar days after receipt” into quantity 25, unit calendar day and trigger receipt. Ambiguous facts, conflicting values or unresolved scopes block a definitive result. Simple word numbers through 99 and Indian or international whole-amount grouping are supported. No conversion between days, months, weeks or years. Working days map to business days. An unqualified day remains unqualified. A generic invoice and a customer invoice share the default payer. Unknown named parties are a limitation.
7. `compare.compare` records changed fields independently. `verify` checks every cited Source against the report catalog and the entire topic candidate set. The server supplies the body from PDF text. Whitespace can be joined across lines. **Source matched** checks provenance. It cannot establish the correctness of an interpretation.
8. `requests.assess` keeps line order, detects competing targets and calls `judge`. A target is met when every specified supported field matches. Partial needs the same scope, currency, unit, trigger and other fields across both versions, plus a value strictly between the endpoints. For 15 → 25 toward 30, the remaining gap is five calendar days. 35 overshoots. A different unit or timing event is a mismatch. Unsupported bounds and conditions need review.
9. `compare.unexpected` subtracts authorized fields, including strict numeric progress. It can still return a different trigger or party. Aster reaches 30, but changes the timing event to issue. Its extra field is `trigger`. Without requests the report lists differences without calling them unexpected.
10. `schemas.Report` holds the typed snapshot, including timings for the pipeline before persistence. `storage.Store.save` writes a small history projection and complete JSON atomically. The response is HTTP 201. `Results.tsx` renders source passages as text nodes, with changed words highlighted. For a conflict both revised values remain visible.

## Assisted extraction

Only the optional branch performs model inference. It retrieves termination, payment and confidentiality excerpts from both versions for a second structured reading of deadlines. Local mode is a deterministic scan. Assisted mode uses retrieval plus constrained extraction, with no conversational or autonomous agent loop.

The server reads environment variables at startup. Export them in your shell or configure your process manager. No automatic dotenv loading. The client has no credential field. Health indicates configuration, which does not establish connectivity, account access or quota. The built-in Compose configuration runs locally without credentials.

- Each assisted submission requires `mode=assisted` and `allow_external=true`. Absent configuration or permission gives HTTP 409. Choose Local to continue. The UI clears permission after the run.
- `provider.crosscheck` sends one HTTPS request to the allowlisted OpenAI Chat Completions path, with no redirects, retries or tools. At most 12 candidate excerpts and 6,500 serialized input characters are allowed. Data includes source IDs, topics and actual quotes. Quotes can contain names or embedded sensitive text. Filenames, complete PDFs, checklist, notes and labels are excluded. Only use fictional examples. The request sets `store=false`. Provider processing remains external.
- Limits include 4 seconds for connection, 12 seconds per other HTTP operation, 2,400 completion tokens and a 64,000 byte response cap. The prompt treats text as untrusted data. Structured output is checked again by strict Pydantic models. `validate` requires the exact ordered IDs and topics, a real substring for each asserted interval and agreement between the phrase and its quantity and unit. Trigger and polarity are compared with local extraction.
- Unsupported IDs, malformed output, timeout or oversized batches retain local facts, report local fallback, add a warning and mark affected topics for review. Valid disagreement or uncertainty keeps assisted mode with a review flag. The model cannot supply a displayed quote or change stored reviews. The response contains model and token counts only when available. This is a cross-check within retrieved evidence. It cannot discover passages the vocabulary missed.
- For a deliberate, potentially billable synthetic check, set the key and model plus `CLAUSE_BASE_URL=https://api.openai.com/v1` and run `python tools/live.py --send-fictional-excerpts`. It uses a temporary database. No live result has been measured.

## Storage lifecycle

SQLite schema version 1 initializes on startup. `reports` stores the immutable snapshot and history projection. `reviews` stores ordered events under a foreign key. A review targets a request ID or a topic in that report. Confirm, dispute and defer append events with the local reviewer label and UTC time. Reading uses one transaction for the snapshot and event stream. Deletion cascades to its events. A second submission always gets its own ID. The browser disables repeated clicks during a pending submission.

GET history is a bounded recent list. GET by ID and JSON export reload the same snapshot and events without analysis. The original PDFs are unavailable to the server after the request. Editing a checklist in the original tab reuses the in-memory File objects. After reloading, select the files again.
