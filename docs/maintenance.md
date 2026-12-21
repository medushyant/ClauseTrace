# Maintenance guide

## Start with one wrong payment decision

1. Save a fictional reproduction. In the browser open **Payment**, compare the page and section to each PDF and export JSON. Look for `findings` → payment → `before`, `after` and `changed_fields`. Compare these with `requests` → `target` and `observed`.
2. Missing wording points to `parser.read` or `extract.segment`. A missing topic with visible text points to `facts.SIGNALS` and `compare.retrieve`. Bad quantity or trigger points to `interval`, `trigger` and `parse_fact` in `app/facts.py`. Check `retrieval.expand` and `gemini.discover` for a weak candidate. Check whether two passages caused `interpret` to abstain.
3. For correct evidence but a bad verdict, open `app/requests.py`. `parse_line` reads the desired term. `compatible` checks for incompatible instructions. `judge` tests exact matches first, then strict progress. Extra changes come from `compare.unexpected`. The browser only displays those decisions.
4. Add a row to `test_payment_mutations` in `tests/test_rules.py`. For example, change the revised deadline from 14 to 29 calendar days after receipt toward 30. Predict `partial` and an empty surprise list. Try 31 and expect `not_implemented` and `quantity`. Run `python -m pytest tests/test_rules.py -k payment -q`. For a policy change, add a failing case before changing code and rerun `python tools/check.py` after. Never change the old labels to make a new policy pass.

## Add a topic

A seventh topic such as governing law requires more than another keyword. Decide how to represent jurisdiction and clauses naming multiple laws. Add a Topic and fields in `schemas.py`, vocabulary in `facts.SIGNALS`, interpretation in `parse_fact`, display in `describe` and exact request handling in `parse_line`. Add tests for a change, a paraphrase, missing text, ambiguity, requested and unrequested changes. Check source grouping and unexpected field subtraction. Update the UI scope text, API examples, documentation and pipeline version. Iteration already covers every Topic. The supplied scorer expects exactly six topics. Keep that original suite intact and evaluate a versioned extended suite separately before switching the contract.

## Troubleshoot operations

- **API error** — Check [health](http://127.0.0.1:8000/api/health), then use [API docs](http://127.0.0.1:8000/docs) with fictional inputs. Check the affected field and suggested action for 413, 415 or 422. Use Local for 409 when consent or configuration is missing. A stale report link gives 404. For storage failures check the parent directory and schema. Avoid recording uploads, body dumps, provider replies or keys in bug reports.
- **Blank UI or docs** — Build `web` before server startup and restart Uvicorn. `create_app` mounts `web/dist` only if it exists. Keep the server on 127.0.0.1. Opening the built HTML from a file URL bypasses the API.
- **Provider replacement** — Keep the consent gate and local pass in `pipeline.analyze`. Review `gemini.Client` and the separate deadline cross-check in `provider.py`. Implement the replacement with one fixed server-side destination, bounded time and size, strict output and source checks. Change health and disclosure text for the new recipient. Adapt `tests/test_gemini.py` and `tests/test_provider.py` for both successful extraction and malicious or unavailable responses. A new live run needs a separate opt-in.
- **History reset** — Prefer the trash button for individual reports. To isolate a test server, set `CLAUSE_DB` to a fresh path such as `reports/manual.sqlite3` before starting it. Stop that server before moving or deleting only that test file. Clear the variable afterward. For other databases, take a backup and confirm the exact path before any reset. The default relative path is based on the directory you started from. A Docker volume survives normal Compose shutdown.
- **Schema changes** — `Store.init` checks `PRAGMA user_version`. Version 1 has no migrations yet. Back up a stopped database, add a transactional migration for each known prior version, test reopening an old snapshot and only then increase the version. Never silently replace a database.
- **Dependencies** — Python input lists are `requirements.in` and `dev.in`. Regenerate locks together using `uv pip compile --universal requirements.in -o requirements.txt` followed by `uv pip compile --universal dev.in -c requirements.txt -o requirements-dev.txt`. Use npm in `web` to change frontend packages. Verify a clean install.
- **Examples** — `tools/make_examples.py` overwrites examples with the fixture definitions. Run only in a disposable copy to recreate the supplied corpus. The separate `tools/make_cedar.py` regenerates the two PDFs and checklist for F. The scoring key and generator are excluded from the runtime image.

## Local AI setup and recovery

- **Mode unavailable** — Check GET /api/health. A true Gemini flag indicates server configuration only. A local provider error may still indicate quota, network or access issues. The Mac/Linux launcher `python tools/serve.py --prompt-key` reads a hidden value for one session. The optional `--saved-key` reads a plain-text file at `~/.config/clausetrace/gemini.key` when no environment key is set. On POSIX use owner-only permissions (directory 700, file 600). Keep keys out of the repository, command arguments and browser. Restart after replacing a key.
- **MiniLM** — With the optional packages installed, run `python tools/setup_minilm.py` to verify the default cache or add `--download` on first setup. Use `--from-dir` with verified copies of model.onnx and tokenizer.json for offline provisioning. Hash failures require inspecting and moving the incorrect file before trying again. The tool never overwrites a mismatched asset. `tools/serve.py` checks `~/.cache/clausetrace/minilm` by default. Direct Uvicorn and evaluation commands require `CLAUSE_MINILM_DIR`. The pinned quantized model was exercised on Apple silicon.
- **Unexpected answer** — Check `mode_requested`, `mode_used`, `semantic`, `ai_passages`, `warnings`, `discoveries` and the corresponding finding in the exported snapshot. A candidate can only cause review. Inspect `gemini.resolve`, `check_terms` and the selected passages in synthetic tests. Questions are transient. Reproduce on fictional text, then run `python -m pytest -q tests/test_gemini.py tests/test_renewal.py`. A rejection never requires uploading the real document again to debug.
- **Comparison API** — GET /api/examples preserves the original five entries. Append `?extended=true` for Cedar. POST /api/comparisons accepts `mode` values local, semantic, gemini and assisted. Gemini and assisted also need `allow_external=true`. The question and note routes take JSON booleans. Inspect the generated schema under /docs.

## Scaling and vocabulary

SQLite is suitable for one reviewer and short transactions. Concurrent writes serialize. Large reports also increase disk use. For hundreds of contracts, move CPU work to isolated queue workers, track real job status, cap resources and implement retention. For multiple teams, add authenticated identities, case permissions checked on every operation, tenant separation, encrypted storage and audited access before accepting real data. Use a shared transactional database such as PostgreSQL, permission-filtered retrieval and an explicit provider policy. Test backup restoration and deletion across stores. A random report ID alone cannot enforce access.

| Term | Meaning here |
|---|---|
| Endpoint | A route such as POST /api/comparisons that accepts two files. |
| Validation | Rejecting a bad PDF or an unknown source ID before trusting a result. |
| Retrieval | Gathering every section matching the payment vocabulary. |
| Embedding | A MiniLM vector used to rank a paraphrase by cosine similarity. |
| Model inference | Running MiniLM locally or asking Gemini to identify reworded evidence. |
| Abstention | Returning needs_review when the revised notice periods disagree. |
| Transaction | A database change that commits together or rolls back, such as a saved snapshot and history projection. |
| Regression test | An automated check that the 37-day continuation stays with the original section after code changes. |
