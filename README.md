# BriefForge

Turn a vague client request into a structured, evidence-backed project brief.
Team **Driven Minds**: Ayush Kumar, Meenal Choudhary, Pragya Kinkar. CodeUnited India 2026, Round 3.

Paste an email, chat thread, call notes or upload a PDF. BriefForge returns:

- **Confirmed requirements**, each with the client's verbatim quote and line number
- **Unclear wording** (vague or subjective phrases, tensions such as "cheap but premium")
- **Missing decisions** found by category-specific checklists
- **Questions for the client**, plain-language and prioritised
- A **deliverables checklist** and a **Brief Clarity Score** (0-100) with a per-dimension breakdown

Everything is editable. Copy it, download Markdown, generate an email or WhatsApp follow-up, or paste the client's reply to merge it in and update the score.

## Round 3 features

1. **Live Gemini + benchmark.** Gemini structured extraction with a quote-verification guardrail (an AI requirement whose quote is not in the source becomes an assumption). Falls back to the rule engine on any failure. A 16-case benchmark (`Benchmark` tab or CLI) scores both engines.
2. **PDF upload and custom checklists.** Upload PDF / .txt / .md (drag and drop). New **E-Commerce** category. Toggle checklist items off and add your own with keywords.
3. **Storage and history.** Multiple saved briefs, autosave, version snapshots with a score sparkline, before/after diff, restore, and **read-only share links** (`/s/<token>`).

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional
uvicorn app.main:app --reload   # http://localhost:8000
python3 -m pytest -q tests      # 36 tests
```

## Environment variables

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Enables the live Gemini engine. Leave unset for rules only. Set it in Render's Environment tab, never in the repo. |
| `GEMINI_MODEL` | Optional model to try first. Retired names are ignored. |
| `GEMINI_HOURLY_LIMIT` | Gemini calls per IP per hour (default 40), then rules take over. |
| `DATABASE_URL` | Optional Postgres URL for durable storage. Without it, SQLite at `./data/briefforge.db` is used. |
| `DB_PATH` | Optional SQLite file path. |

Render's free web service wipes local disk on restart or redeploy. For briefs that survive, create a free Render Postgres and set `DATABASE_URL`. The browser also keeps a copy and silently recreates a brief if the server lost it.

## Benchmark and tests

```bash
python3 -m app.benchmark --engine rules --verbose
python3 -m app.benchmark --engine both --verbose --out results.json   # needs GEMINI_API_KEY
python3 -m pytest -q tests                                            # backend
python3 tests/e2e_browser.py                                          # Playwright; needs a running server (BASE_URL)
```

## How it works

1. `text.py` splits input into line-referenced sentences.
2. `extractor.py` runs Gemini (`gemini.py`) or the rule engine, then verifies every quote.
3. `checklists.py` + `audit.py` score coverage (Scope 30, Users 20, Tech 20, Timeline 15, Budget 15) and generate questions.
4. `db.py` stores projects and versions (SQLAlchemy Core, SQLite or Postgres). An anonymous owner key in the browser scopes your briefs.
5. `diff.py` compares versions; `files.py` extracts text from uploads.

## Deploy (Render)

Push to GitHub. `render.yaml` defines the service; Render auto-deploys on each push.
