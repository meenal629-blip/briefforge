# BriefForge: Round 2 Submission (Team Driven Minds)

**Working project link:** `<paste Render URL here>`
**Source-code repository:** `<paste GitHub URL here>`

## Completed features

- Paste or upload (.txt/.md) a vague request: email, WhatsApp export, or meeting notes
- Auto-detection of project type (Web App, Mobile App, Internal Tool) with manual override
- Line-referenced parsing that handles bullets, greetings and WhatsApp timestamps
- **Confirmed requirements**, each with a verbatim client quote, source and line number
- **Quote verification guardrail**: AI-proposed items whose quote is not in the source are downgraded to assumptions
- **Unclear wording** detection (vague, subjective, buzzword, undecided, reference-product wording) plus tension flags (low cost vs premium, urgent vs broad)
- **Missing decisions** from deterministic category checklists across Scope, Users, Tech, Timeline, Budget
- **Prioritised client questions** (High / Medium / Low), plain language
- **Deliverables checklist**, separating client-stated items from suggested ones
- **Brief Clarity Score** (0–100) with per-dimension bars and a "how it is calculated" coverage list
- Everything editable: requirements, goal, ambiguities, questions, deliverables; add/remove items; the score updates live
- Annotated original request (green = confirmed, yellow = unclear)
- One-click **email / WhatsApp** follow-up generator from selected questions
- **Reply merger**: paste the client's reply, matching questions close, quoted answers move into requirements, score updates
- Copy brief, download Markdown, print / save as PDF; brief persists across reloads
- Works with or without a Gemini key (automatic fallback to the rule engine)

## Technology and implementation

- Backend: Python 3, FastAPI, Pydantic v2 (strict schemas for API and LLM output)
- AI: Gemini API with structured JSON output (`responseSchema`), validated then quote-checked
- Deterministic engine: regex-based checklist rubrics, weighted clarity score (Scope 30, Users 20, Tech 20, Timeline 15, Budget 15; High/Medium/Low weights 3/2/1)
- Frontend: single-page HTML/CSS/vanilla JS served by FastAPI (no build step)
- Tests: pytest (quote grounding, gap detection, hallucination downgrade, reply merge, API flow)
- Deployment: Render (single service via `render.yaml`)

## Changes from the Round 1 plan

- **One deployment instead of two.** Vercel + Render became a single FastAPI service that serves the UI, removing CORS and a second failure point.
- **Vanilla JS instead of React + Tailwind**, to keep the build simple and reliable under the deadline.
- **No database.** The server is stateless; the brief lives in the browser (localStorage), so no sign-in or setup is needed to use the product.
- **Rule engine fallback added** so the app always works even if Gemini is missing or rate-limited.
- **Categories narrowed to three** (Web App, Mobile App, Internal Tool); E-Commerce is deferred.
- **Deliverables checklist and unclear-wording detection** were added because the Round 2 brief asks for them.
- PDF upload deferred; plain-text upload and paste are supported.

## Three major improvements for Round 3

1. **PDF and image/screenshot intake**: extract text from uploaded PDFs and chat screenshots (OCR) so briefs can start from real client files.
2. **Contradiction and consistency detection**: use the LLM plus rules to find conflicting statements across the request and later replies (for example "web only" vs "iPhone app") and require a resolution.
3. **Persistent projects with version history and shareable client portal**: save briefs per project, diff versions as replies come in, and let clients answer questions through a secure link that updates the brief automatically.
