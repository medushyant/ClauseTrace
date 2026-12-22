# ClauseTrace

[![Build, tests and browser checks](https://github.com/medushyant/ClauseTrace/actions/workflows/ci.yml/badge.svg)](https://github.com/medushyant/ClauseTrace/actions/workflows/ci.yml)

**Did the revised contract include the edits you requested? What else changed?**

Compare two searchable English PDFs against a checklist. In the Willow example, payment moved from 15 to 25 calendar days after receipt. The reviewer asked for 30. ClauseTrace marks the request **partial**, shows the five-day gap and links to both passages. It also finds changes outside the checklist.

The Python and FastAPI backend works offline with SQLite. Optional MiniLM search finds reworded clauses on the device. With permission, Gemini drafts checklists, summarizes evidence and answers questions about a comparison.

[Run locally](#run-locally) · [Try Gemini](#try-gemini) · [Follow the code](docs/architecture.md) · [Evaluation](docs/evaluation.md) · [Examples](examples/)

![Cedar comparison showing a Gemini summary, the reworded renewal and evidence from both PDFs](docs/images/cedar-gemini.png)

## Try it in 45 seconds

1. Choose **Try Willow example** and **Compare drafts**. One request is met, one is partial and one is missed.
2. Open **Payment**. Read the original on page 1, section 2 and the revision on page 2, section 3. **Unexpected** shows a longer confidentiality period and a higher liability cap.
3. Choose **Edit requests**, change the second target from 30 to 25 and compare again. Now two requests pass. The two other changes remain.
4. Use the arrow beside the example button to load [Orchid](docs/images/orchid.png). The 30-day and 45-day notices conflict. **Defer**, add a note and **Save review**. Reopen it from **History** or **Export JSON**.

The six topics are termination, payment, renewal, confidentiality, assignment and liability. This single-reviewer prototype is for short, fictional agreements. Always inspect the source text. Reports and notes stay in a local SQLite database.

## Run locally

Use Python 3.12 and recent Node.js with npm. Tested on macOS arm64 with Python 3.12.13, Node 26.13.1 and npm 11.20.0. If you already have the source folder, open it in a terminal. Otherwise, clone the repository first.

~~~sh
git clone https://github.com/medushyant/ClauseTrace.git
cd ClauseTrace
~~~

Run the commands for your platform from the directory containing this README.

**macOS and Linux**

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix web ci --ignore-scripts
npm --prefix web run build
python tools/serve.py
~~~

**Windows PowerShell**

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix web ci --ignore-scripts
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe tools/serve.py
~~~

Open [ClauseTrace](http://127.0.0.1:8000) or the [API docs](http://127.0.0.1:8000/docs). Press Ctrl+C to stop. On subsequent runs only the server command is needed. The local comparison, example PDFs, fonts and API docs work offline after setup. For UI development, start the API and run `npm --prefix web run dev` on port 5173.

**Docker** — `docker compose up --build` binds to loopback and stores history on the `history` volume. The container supports Local and optional Gemini via the server environment. Stop with `docker compose down`. Docker and Windows remain unverified.

## Testing rule-guided Gemini

[Policy](app/rules.py) · [Evidence checks](app/verification.py) · [Protocol and limits](docs/architecture.md#retrieval-and-gemini)

Gemini independently reads deadlines before seeing the comparison result. Python checks the readings and sends conflicting findings to review. For summaries and questions Gemini selects topics with complete citations. Python supplies the displayed facts. Checklist proposals remain editable. The earlier screenshots and live results predate this protocol.

Run the offline checks with the Python environment active.

~~~sh
python -m pytest -q tests/test_grounding.py tests/test_rule_verification.py
python tools/check.py --browser
~~~

To test alongside another running instance, use a separate source folder, run the frontend build there and start `python tools/serve.py --port 8001 --prompt-key`. Open http://127.0.0.1:8001 and try Cedar. Check for a renewal review flag, a 30-day payment term and the unrequested liability change. Inspect the exported report for `ai_readings` and warnings. For the optional automated live test, see [evaluation](docs/evaluation.md#live-gemini-check). It uses Google quota.

## Try Gemini

1. If a local server is already running, stop it with Ctrl+C. With the Python environment active, start `python tools/serve.py --prompt-key` and enter a [Gemini API key](https://ai.google.dev/gemini-api/docs/api-key) at the hidden prompt. Alternatively, set `GEMINI_API_KEY` in the server environment before starting. The default model is `gemini-3.1-flash-lite`. See [.env.example](.env.example) for optional settings. The Python server does not load a dotenv file.
2. Open **More examples** beside Willow and choose **Cedar**. Optionally choose **Draft with Gemini** and enter “Delete the entire renewal clause and give us 30 calendar days to pay after receipt.” **Send note to Gemini** drafts two editable lines. Check them before **Use these edits**.
3. Select **Gemini**, allow this comparison and choose **Compare drafts**. Inspect the summary links. Payment reaches 30 calendar days. The liability cap rises from INR 500,000 to INR 800,000 without a request. The original renewal language appears to have disappeared, but page 2, section 4 describes a further twelve months. That possibility requires human review.
4. Choose **Ask these drafts** → **Is there a renewal provision?** → **Ask Gemini**. Inspect [the answer and sources](docs/images/ask-gemini.png). **Search locally** retrieves passages offline.

Each external action requires permission. A note sends its text. A comparison sends selected text and structured findings. A question sends the question, retrieved excerpts and relevant findings. Short documents can fit in full. Use fictional data only. Questions without matching evidence stay local. Calls consume provider quota and may incur charges. A timeout or failed validation leaves local evidence available. The report shows the mode actually used.

### Optional local embeddings

Install the extra packages and fetch the pinned MiniLM assets once. Restart the server afterward.

~~~sh
python -m pip install -c requirements.txt -r requirements-semantic.txt
python tools/setup_minilm.py --download
python tools/serve.py
~~~

The browser selects **MiniLM** when installed. It ranks passages on the CPU and flags possible reworded renewals. **Local** uses rules alone. Gemini also uses MiniLM when available. No model downloads run during a comparison. The older **OpenAI** deadline cross-check remains available with server-side `OPENAI_API_KEY`, `CLAUSE_MODEL` and explicit consent. Its HTTP protocol was tested with simulated responses only.

## Submit a comparison

Use `curl.exe` in PowerShell or `curl` on macOS and Linux. The default API mode is Local.

~~~sh
curl -F "original=@examples/D/v1.pdf" -F "revised=@examples/D/v2.pdf" -F "requests_text=<examples/D/requests.txt" http://127.0.0.1:8000/api/comparisons
~~~

The second Willow request returns the following fields.

~~~json
{
  "id": 2,
  "topic": "payment",
  "text": "Extend the invoice deadline to 30 calendar days after receipt.",
  "outcome": "partial",
  "reason": "The draft moved from 15 to 25 calendar days after receipt, 5 calendar days short of the requested 30."
}
~~~

An empty checklist runs **Comparison only**. Enter up to 40 lines, 500 characters per line and 8,000 total. Defaults allow 20 pages and 10 MiB per PDF, with 180,000 extracted characters across both drafts. Scans, encrypted PDFs and damaged files require a searchable copy.

## How it works

[React](web/src/main.tsx) submits a multipart form to [FastAPI](app/main.py). [Extraction](app/extract.py) runs PyMuPDF in a subprocess. [Retrieval](app/retrieval.py) augments a full vocabulary scan. [Gemini](app/gemini.py) can suggest additional evidence. [Python rules](app/facts.py) compare normalized facts, then [assess each request](app/requests.py) and identify unrelated changes. A possible new match always goes to review. The server verifies source text and location before [SQLite](app/storage.py) saves the snapshot. The [report](web/src/Results.tsx) links back to both versions. Aster shows why matching the number alone fails when the day type or starting event changes.

## Verification

~~~sh
python tools/check.py
python -m playwright install chromium
python tools/browser.py
~~~

The local run passed **109 tests**, the production build, restart and browser checks. Local and MiniLM each matched **30/30** topic statuses, **11/11** request labels, **5/5** sets of unexpected topics and **43/43** source passages on five visible fictional pairs. Literal comparison matched 26/30 statuses.

On a separate development exercise, rules flagged 7 of 10 reworded renewals for review. Adding MiniLM raised that to 10 and flagged 1 of 8 controls. Live Gemini was exercised separately in Chrome using Cedar. These checks measure known cases. See [evaluation and reproduction commands](docs/evaluation.md) for the failures and limits.

## Data and scope

- Run on loopback. There are no accounts. SQLite keeps names, fingerprints, extracted passages including unmatched text, requests, findings, summaries and notes in plain text in `data/clausetrace.sqlite3`. The passages can reveal most of a draft. Uploaded PDFs are discarded after processing. The current tab keeps selected files until reset or reload.
- Delete a report in **History**. Exported copies remain separate. See [maintenance](docs/maintenance.md) for test database cleanup, model setup and troubleshooting.
- No OCR or legal advice. An exact citation can support an incorrect interpretation. Unfamiliar wording, complex exceptions and tables can defeat retrieval. Inspect unmatched passages before trusting a deletion. A next step is independent evaluation on permission-cleared examples.
- Five supplied fictional pairs and a separate scoring key support regression testing. Cedar is an additional input-only example. The app never loads the key. Codex assisted with implementation, testing, visual checks and documentation. See [dependencies and references](docs/references.md).
