# ClauseTrace

[![Build, tests and browser checks](https://github.com/medushyant/ClauseTrace/actions/workflows/ci.yml/badge.svg)](https://github.com/medushyant/ClauseTrace/actions/workflows/ci.yml)

**Did the revised contract include the edits you requested? What else changed?**

Compare two searchable English PDFs against a checklist. If you asked for 30 days to pay and the supplier changed 15 to 25, ClauseTrace marks the edit **partial**, shows the five-day gap and links to both passages. It also flags changes outside the checklist.

Built with Python, FastAPI, SQLite, React and TypeScript. The default comparison runs locally without an API key.

[Run locally](#run-locally) · [Follow a comparison through the code](docs/architecture.md) · [Evaluation](docs/evaluation.md) · [Sample contracts](examples/)

![Willow report with the requested 30 days and the actual change from 15 to 25](docs/images/willow.png)

## Try it in 45 seconds

1. Choose **Try Willow example** and **Compare drafts**. The app reads the two real example PDFs. One request is met, one is partial and one is missed.
2. Open **Payment**. The original says 15 calendar days after receipt on page 1, section 2. The revised deadline is 25 on page 2, section 3. The requested 30 is still five days away.
3. Open **Unexpected** to see the longer confidentiality period and higher liability cap. Choose **Edit requests**, change only the second target to 25 and compare again. Two requests now pass. Both other changes remain.
4. Use the arrow beside the example button to try [Orchid](docs/images/orchid.png). The 30-day and 45-day notice clauses both appear. Choose **Defer**, add a note and **Save review**. **History** and **Export JSON** retain the evidence and decision.

The six topics are termination, payment, renewal, confidentiality, assignment and liability. Use fictional, short, numbered agreements. A human must check interpretations and anything outside these topics. This prototype provides no legal advice.

## Run locally

Use Python 3.12 and a recent Node.js with npm. The setup was tested on macOS with Python 3.12.13, Node 26.13.1 and npm 11.20.0. Installation needs package access. Once built, local analysis, fonts, examples and API documentation work offline.

~~~sh
git clone https://github.com/medushyant/ClauseTrace.git
cd ClauseTrace
~~~

**macOS and Linux**

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix web ci --ignore-scripts
npm --prefix web run build
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

**Windows PowerShell**

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix web ci --ignore-scripts
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Open [the workspace](http://127.0.0.1:8000) or [interactive API docs](http://127.0.0.1:8000/docs). Press Ctrl+C to stop. On later runs, activate the environment and repeat only the server command. To develop the UI, also run `npm --prefix web run dev` on port 5173. Its proxy expects the API on 8000.

**Docker alternative** — Run `docker compose up --build` and use the same URL. The Compose service binds to loopback and stores history on the `history` volume. Stop with `docker compose down`. Windows and Docker instructions remain unverified.

## Submit a comparison

Use `curl.exe` in PowerShell or `curl` on macOS and Linux. Keep the less-than sign inside the quotes so curl reads the text file as a form field.

~~~sh
curl -F "original=@examples/D/v1.pdf" -F "revised=@examples/D/v2.pdf" -F "requests_text=<examples/D/requests.txt" http://127.0.0.1:8000/api/comparisons
~~~

Selected fields from the second request in a local response follow.

~~~json
{
  "id": 2,
  "topic": "payment",
  "text": "Extend the invoice deadline to 30 calendar days after receipt.",
  "outcome": "partial",
  "reason": "The draft moved from 15 to 25 calendar days after receipt, 5 calendar days short of the requested 30."
}
~~~

An empty checklist runs **Comparison only**. Every nonempty line gets a result. Use one exact instruction per line. The limit is 40 lines, 500 characters per line, 8,000 total. Default file limits are 20 pages and 10 MiB per file. Both drafts together must fit within 180,000 extracted characters. Encrypted, damaged and unreadable uploads need a new searchable copy.

## How it works

[FastAPI](app/main.py) receives both files. [Extraction](app/extract.py) runs PyMuPDF in a separate process. [Comparison](app/compare.py) looks at every clause and compares [normalized facts](app/facts.py) before [request matching](app/requests.py). The server validates quotes against original spans, then [SQLite](app/storage.py) saves the report. [React](web/src/Results.tsx) displays the returned findings. A browser word diff highlights text and has no say in the verdict.

Three examples explain the design choices.

| Example | What the reviewer sees | Why it works that way |
| --- | --- | --- |
| Willow | Changing the target from 30 to 25 changes the payment verdict. The other changes stay visible. | The comparison reads both drafts before it looks at the checklist. |
| Aster | A deadline of 30 business days misses a request for 30 calendar days. | The engine checks the unit and the event that starts the clock as well as the number. |
| Orchid | The same draft gives both 30 and 45 days of notice. The report shows both passages and asks for review. | Keeping every matching section exposes contradictions that a single search result could hide. |

**Optional second extraction** uses the OpenAI Chat Completions API. Set `OPENAI_API_KEY` and `CLAUSE_MODEL` (e.g. `gpt-4.1-mini`) in the server environment, restart, select **Assisted** and give permission for that run. See [.env.example](.env.example) and [the data flow](docs/architecture.md). The only allowed base URL is `https://api.openai.com/v1`. A key alone never triggers a call. A disagreement can send a deadline to review. The model cannot approve an edit or choose between conflicting clauses. The integration was tested with simulated HTTP responses only.

## Verify

[GitHub Actions](.github/workflows/ci.yml) runs the checks on Ubuntu with Python 3.12 and Node.js 24, including Chromium at desktop and mobile widths.

In an activated development environment from the repository root, run the following commands. The first one includes linting, type checks, the production build, tests, two real server starts, scoring and a literal comparison baseline.

~~~sh
python tools/check.py
python -m playwright install chromium
python tools/browser.py
~~~

The local run passed **48 tests**. On five visible fictional pairs, the engine matched **30/30** topic statuses, **11/11** request labels, **5/5** unexpected-topic sets and **43/43** expected passages. All 43 returned passages matched. Literal body comparison matched **26/30** topic statuses. These are development regression checks. They cannot estimate performance on unseen contracts. See [evaluation](docs/evaluation.md) and [maintenance](docs/maintenance.md).

## Data and scope

- One local reviewer, no accounts. Never expose the server to the public. SQLite stores names, fingerprints, passages including unmatched text, requests, findings and notes in `data/clausetrace.sqlite3`, in plain text. Together the passages can reproduce much of a draft. The backend discards uploaded PDFs after processing. The current tab keeps selected files for edits until reset or reload.
- Delete an individual report in **History**. To clear an entire local test database, stop the server and follow [the cleanup steps](docs/maintenance.md). Exported copies remain separate.
- No OCR, calendar arithmetic, model downloads, web search or exhaustive legal interpretation. Complex exceptions, tables, unfamiliar wording and missing vocabulary can lead to missed or mistaken findings. Check unmatched passages and both source drafts.
- The five fictional pairs and their scoring key were supplied as development fixtures. The app has no dependency on the key. Codex assisted with implementation, tests, visual checks and documentation. See [dependencies and research](docs/references.md) for attribution and distribution considerations.
