# BriefForge

Turn a vague client request into a structured, evidence-backed project brief.
Team **Driven Minds**: Ayush Kumar, Meenal Choudhary, Pragya Kinkar.

Paste an email, chat thread or call notes. BriefForge returns:

- **Confirmed requirements**, each with the client's verbatim quote and line number
- **Unclear wording** (vague or subjective phrases, tensions such as "cheap but premium")
- **Missing decisions** found by deterministic, category-specific checklists
- **Questions for the client**, plain-language and prioritised
- A **deliverables checklist**
- A **Brief Clarity Score** (0–100) with per-dimension breakdown and a transparent coverage list

Everything is editable. Copy the brief, download Markdown, print to PDF, generate an email or
WhatsApp follow-up, then paste the client's reply to merge it into the brief and update the score.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional: add GEMINI_API_KEY
uvicorn app.main:app --reload   # http://localhost:8000
pytest -q
```

## How it works

1. `text.py` splits the input into line-referenced sentences (handles bullets, WhatsApp exports, greetings).
2. `extractor.py` extracts requirements, vague wording and deliverables.
   - With `GEMINI_API_KEY` set: Gemini structured JSON output, validated by Pydantic. **Every requirement
     must carry a quote that exists in the source text**; otherwise it is downgraded to an *assumption*.
   - Without a key, or if Gemini fails: the rule engine runs, so the app never breaks.
3. `checklists.py` + `audit.py` score coverage against Web App / Mobile App / Internal Tool rubrics
   (Scope, Users, Tech, Timeline, Budget), derive the missing items and generate the client questions.
4. `audit.merge_reply` matches pasted client replies to open questions, moves quoted answers into
   confirmed requirements and recomputes the score.

The server is stateless; the browser keeps the brief (and restores it on reload).

## Deploy (Render, one service, one public URL)

1. Push this folder to a public GitHub repo.
2. On Render: **New → Blueprint** (uses `render.yaml`) or **New → Web Service** with
   build `pip install -r requirements.txt` and start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Optional: set `GEMINI_API_KEY` in the service's environment.
4. Open the URL in a private window to confirm it works without sign-in.

Note: Render's free tier sleeps after inactivity, so open the link once shortly before judging.
