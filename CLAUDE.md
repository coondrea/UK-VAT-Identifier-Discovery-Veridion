# Veridion take-home: UK VAT Identifier Discovery

The assignment is in `task.txt`. Read it before doing anything else.

## Language
- Everything that goes into the repo (code, comments, RESEARCH_LOG.md, README.md,
  commit messages) must be in English.

## Definition of "found" (core of the task)
A VAT number counts as found ONLY if:
1. it passes the UK VAT checksum locally,
2. HMRC confirms it is registered, AND
3. the name/address HMRC returns matches the Companies House record for that company.

Valid at HMRC but belongs to another company = false positive. Track these explicitly.
"Not found" must be kept separate from "probably not VAT-registered" where we can tell.

## Rules
- Python, simple and readable.
- Secrets live only in `.env` (HMRC_CLIENT_ID, HMRC_CLIENT_SECRET, CH_API_KEY).
  Never print, log, or commit them, and never show the contents of `.env`.
- Every experiment gets an entry in RESEARCH_LOG.md: date/time, goal, what was run,
  raw result with numbers, interpretation, next step. Failures and dead ends too.
  Save raw outputs in `evidence/`.
- Never invent or estimate numbers in the log. Every figure must come from a real run.
- Before running a script, explain in 2-3 sentences what it does.
- Ask the user before any decision that changes the approach. The decisions are theirs.
- Respect rate limits (HMRC ~3 req/s, Companies House 600 req / 5 min).
