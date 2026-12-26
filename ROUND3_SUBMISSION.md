# BriefForge: Round 3 submission notes (Team Driven Minds)

**Live:** https://briefforge-wta0.onrender.com  |  **Repo:** https://github.com/meenal629-blip/briefforge

## 1. Completed improvements

| Promised in Round 2 | Delivered |
|---|---|
| Live Gemini integration and benchmark | `app/gemini.py` (model fallback chain, 3 request formats, retry, per-IP limit, rules fallback), quote-grounding guardrail, 16-case labelled benchmark with UI and CLI, `/api/gemini/check` connection test |
| PDF upload and expanded checklists | PDF/txt/md upload with drag and drop (pypdf; clear errors for scanned or encrypted files), E-Commerce category (22 items), toggle and custom checklist items |
| Persistent storage and revision history | SQLite/Postgres storage, multiple briefs, autosave, version snapshots, diff, restore, read-only share links |

Also fixed: "Budget is tight" no longer counts as a budget; a single answer no longer inflates the score on unrelated items.

## 2. Technical details

FastAPI + Pydantic v2, vanilla JS single page, SQLAlchemy Core (SQLite default, Postgres via `DATABASE_URL`), pypdf, urllib REST calls to Gemini. Deployed on Render. An anonymous owner key (localStorage, `X-Owner-Key`) scopes briefs; share tokens give read-only access. Limits: 60 briefs per owner, 200 versions per brief, 400KB per brief, 6MB / 60 pages / 20,000 chars per PDF.

## 3. Testing notes

- **Backend:** 36 pytest tests pass on SQLite. The 29 Round 3 tests also pass against a real PostgreSQL 16 server (`TEST_DATABASE_URL`).
- **Browser:** 31/31 Playwright checks pass with no console errors (PDF upload, autosave, history, restore, custom checklist, share link, read-only page, benchmark view, 390px mobile width without horizontal scroll).
- **Benchmark (rule engine, 16 realistic vague requests, team-written gold labels):** type detection 100%, requirement capture 98%, vague-wording recall 91%, checklist gap accuracy 98%, missing-item recall 100%, quotes grounded 100%, 0.062 false alarms per case. Known weak case: a Hinglish message.
- **Gemini results:** `<fill in after running Benchmark -> Run AI with the key set>`.

## 4. Changes from the plan

Postgres is optional rather than required, because Render's free web disk is ephemeral. Sharing uses anonymous owner keys instead of accounts.

## 5. Team contributions

| Member | Contribution |
|---|---|
| Ayush Kumar (leader) | <fill in> |
| Meenal Choudhary | <fill in> |
| Pragya Kinkar | <fill in> |

## 6. Known limitations

- Scanned (image-only) PDFs need OCR and are rejected with a clear message.
- The rule engine is weak on Hinglish; Gemini handles it better.
- Free-tier cold start of about 30-60 seconds; SQLite resets on redeploy unless `DATABASE_URL` is set.
- Owner keys live in the browser, so clearing site data loses access to saved briefs (share links still work).
