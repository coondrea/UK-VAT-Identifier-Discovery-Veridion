# UK VAT Identifier Discovery

Can a UK company VAT dataset be built from the open web? This repo is my answer for a
random sample of active UK companies, with the evidence for every number. The full
experiment trail, with dates, commands and raw results, is in
[RESEARCH_LOG.md](RESEARCH_LOG.md). Raw outputs are in [evidence/](evidence/).

## How to reproduce

Python 3.15, Windows or any OS. Free API keys: HMRC Developer Hub (sandbox app subscribed to
"Check a UK VAT number" v2.0) and Companies House REST API.

```
python -m venv .venv
.venv\Scripts\activate            (or: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            (then fill in the three keys)
```

Run from the repo root, in this order:

| Step | Command | Output |
|---|---|---|
| HMRC sandbox check | `python scripts/hmrc_sandbox_check.py` | `evidence/hmrc_sandbox_check_run.json` |
| Sample of 20 | `python scripts/ch_random_sample.py` | `data/sample_companies.json` |
| Extend to 150 | `python scripts/ch_random_sample.py 150` | `data/sample_companies_150.json` |
| Accounts category | `python scripts/accounts_category.py data/sample_companies_150.json evidence/accounts_category_150.json` | |
| Website funnel | `python scripts/website_funnel.py data/sample_companies_150.json evidence/website_funnel_run_150.json` | |
| Summary + candidates | `python scripts/summarize_sample.py data/sample_companies_150.json evidence/accounts_category_150.json evidence/website_funnel_run_150.json 150` | `evidence/summary_150.json`, candidates CSV |
| Record gov.uk checks | `python scripts/record_verification.py` | `evidence/verification_150.json` |
| Snapshot validation | `python -I scripts/snapshot_validation.py data/raw/BasicCompanyDataAsOneFile-2026-12-01.zip data/sample_companies_150.json evidence/ch_sample_summary.json` | `evidence/snapshot_validation_tables.md` |
| EORI test | `python scripts/eori_check.py <vat> <vat> ...` | `evidence/eori_check_run.json` |
| Common Crawl test | `python scripts/commoncrawl_test.py` | `evidence/commoncrawl_run.json` |

Notes:
- The sample in `data/` is the one used. Running the sample-of-20 step again today would find
  newer upper bounds and draw a different sample; the extend step replays the saved bounds and
  draws from `evidence/ch_sample_summary.json`, so it reproduces the 150 exactly.
- Websites and Common Crawl change over time, so the funnel and CC results will drift.
- Manual steps, not scripted: gov.uk checks of candidates (results are typed into
  `scripts/record_verification.py`) and the 3 aggregator lookups (kept out of the repo).
- The snapshot step needs the Companies House bulk file in `data/raw/` (gitignored, 471 MB).

## Use of AI tools

The code was written with Claude Code. I made the decisions on sources, sampling, matching
rules and what counts as found, and I verified the candidates manually on gov.uk.

## Summary

- **Sample:** 150 active UK companies drawn uniformly at random from the Companies House
  register (rejection sampling over company numbers, fixed seed, 603 numbers tried).
- **Free website discovery** ties a website to the company for 24.0% of them (95% CI
  17.9–31.4%), but only 2.0% (0.7–5.7%) show a VAT number on the pages we read.
- **Verified coverage:** 2 of 150 = 1.3% (0.4–4.7%) passed all three conditions (local
  checksum, valid at HMRC, HMRC name = Companies House name).
- **False positives:** 1 of 3 website candidates (33%, CI 6–79%, n = 3 so very wide), a
  sister company at the same address. On a separate aggregator test, 1 of 3 companies had
  a VAT number attached, and it was wrong (a stale number from an earlier same-name company).
- **Not found ≠ not registered:** 37.3% of the sample is dormant or too new to have filed
  accounts. For the other 62.7% free data cannot tell "not registered" from "not published".
- **Conclusion so far:** the open web gives a VAT number for a few percent of random companies.
  The hard part is attaching a number to the right company: checksum and HMRC validity
  do not catch that, only a strict name match does.

## Part 1: Research

### Starting point and constraints

- **Companies House bulk snapshot was down.** The bulk download page showed "Service
  Unavailable" on 29 and 30 Nov 2026 (a third party reported the same on 27 Nov). I drew
  the sample through the Companies House REST API instead (see Part 2).
- **HMRC "Check a UK VAT number" API v2.0 works, but only in sandbox.** OAuth
  client-credentials token and lookups confirmed on 30 Nov 2026 (HTTP 200 found, 404 not
  found, 400 bad format; `evidence/hmrc_sandbox_check_run.json`). HMRC returns only the
  name, address line 1, postcode and country, so matching relies on name + postcode.
  The sandbox serves fixed mock data and does not enforce the checksum (1 of its 40 test
  numbers passes it), so it says nothing about real coverage.
- **Production access was not obtained.** The request needs a full terms-of-use checklist
  and manual review (HMRC says around 2 weeks). Instead, candidates were checked by hand on
  the public gov.uk checker. This limits how many numbers can be verified.

### What worked, partly: company websites

Domains guessed from the registered name (`.co.uk`, `.com`, `.uk`); homepage plus up to 5
same-site pages (contact, terms, privacy, about, legal); regex for a VAT number within
60 characters after the word "VAT"; local checksum. A site counts as the company's only if
it shows the company number or exact name + postcode (tier 1), or, as a weaker tier 2,
the registered name. Polite crawling: named User-Agent, robots.txt, 1 request/second.

On 150 random companies (`evidence/website_funnel_run_150.json`):

| Stage | Companies | Share (95% CI) |
|---|---|---|
| Any guessed domain answered | 55 | 36.7% (29.4–44.6%) |
| Site tied to the company (tier 1 or 2) | 36 | 24.0% (17.9–31.4%) |
| ... tier 1 (company number on the site) | 7 | 4.7% (2.3–9.3%) |
| VAT candidate on a tied site | 3 | 2.0% (0.7–5.7%) |
| Verified (found) | 2 | 1.3% (0.4–4.7%) |

What was not obvious at the start: the losses are not mainly missing websites. Small
companies' sites rarely print their company number (so ownership is hard to prove), and
even on sites we could tie to the company, only 3 of 36 showed a VAT number.

### Dead ends

| Source | What I expected | What happened | Evidence |
|---|---|---|---|
| Companies House bulk snapshot | Free sampling frame for all live companies | "Service Unavailable" on 29 and 30 Nov 2026 | RESEARCH_LOG.md, 30 Nov |
| Companies House advanced search, wide date ranges | Find the latest company number per prefix | HTTP 500 past 10,000 results; results come oldest first, so wide queries silently miss the newest companies. Worked around with 3-day windows | log entries of 30 Nov, `evidence/ch_sample_run_stdout.txt` |
| HMRC EORI API as a discovery source | VAT number hidden inside the EORI | The relationship EORI = GB + VAT + 000 held for 3 of 3 real numbers (and failed for an altered control), but the API takes EORIs, not names, so it cannot discover anything. It returned no name or address for any of the 3, so it cannot confirm which company a number belongs to either | `evidence/eori_check_run.json` |
| Third-party VAT aggregators (vat-search.com / btw-zoeken.nl, one Austrian operator; vat-lookup.co.uk) | A ready-made VAT-to-company mapping | Terms forbid retransmission and limit free use to 3 lookups a week; provenance is vague ("connected to public institutions"); vat-lookup.co.uk has no readable terms. On 3 random companies looked up by hand: 1 had a number, and it was wrong | log entries of 30 Nov and 1 Dec; numbers kept out of the repo |
| Companies House accounts category as a VAT signal | Separate "not registered" from "not found" | Helps only at the edges: dormant (13.3%) and too new (24.0%). Micro-entities can have up to £1m turnover, far above the £90k VAT threshold, so 62.7% get no conclusion. A "too new" company turned out to be VAT-registered | `evidence/accounts_category_150.json` |

### Dead end: Common Crawl for the linked sites (time-boxed, 1.5 h)

I expected Common Crawl to hold deeper pages that my live crawl missed. For the 36 sites tied
to a company, I queried the CC URL index for the two most recent crawls (Nov and Oct 2026),
picked likely pages only (homepage, contact, terms, about, privacy, legal, PDFs; max 10 per site)
and fetched just those WARC records with HTTP range requests (`scripts/commoncrawl_test.py`,
`evidence/commoncrawl_run.json`). About 45 minutes of runs, 2.06 MB downloaded.

| Sites | In CC | Not in CC | Unknown (index failed) | CC candidates | New vs live | Live candidates recovered |
|---|---|---|---|---|---|---|
| 36 | 17 | 15 | 4 | 1 | 0 | 1 of 3 |

Conclusion: for small-company sites, CC adds nothing over the live crawl. Limits: this does
not test CC's real strength (pages we cannot guess: directories, PDFs, profiles on other sites);
the public index was unstable (time-outs, HTTP 504, one truncated response); and the keyword
"conditions" pulled irrelevant pages on one site. CC has no full-text index, so a
population-wide search means scanning the full text archive on a cluster, not possible on a
laptop (see [Part 3](#part-3-what-id-do-with-real-resources)).

### Sources not tested, and why

- **Public sector spend data and procurement records (Contracts Finder):** might list suppliers
  that public bodies pay; whether VAT numbers appear was not checked. Not tested: time.
- **Insolvency notices (The Gazette):** might give extra identifying details for companies in
  insolvency, a small and unrepresentative group; content not checked. Not tested: time.
- **Online marketplaces' seller pages:** might show seller business details; each marketplace's
  terms of service would need checking before any automated access. Not tested: terms of service.
- **The customer's own invoices:** a VAT invoice must show the supplier's VAT number (see Part 3).
  Not tested: not open web, and I have no access to them.

### How wrong numbers get attached to companies (two mechanisms seen)

1. **Name reuse after dissolution (aggregator).** The number linked to a 2019 company had
   a VAT registration that ended in 2016, at another address. It passes the checksum (it
   was once real), but gov.uk says "not registered". Rule added: reject a candidate whose
   registration ended before the company was incorporated; never link on name alone.
2. **Related entities at the same address (website).** A shed company's site showed the
   VAT number of a sister company that shares its registered office. Valid at HMRC, same
   postcode as Companies House. Only the name check rejected it, so a postcode or address
   match alone is not enough.

## Part 2: Proof of concept

### Sample

- **Frame:** all companies ever registered under the prefixes none (England & Wales), SC,
  NI, OC, SO and NC. Excluded and documented: FC/BR overseas entities, RC, IP/SP/NP
  mutuals, SE/SZ and other rare prefixes.
- **Method:** company numbers are issued in sequence within each prefix. I found the
  highest issued number per prefix, drew a number uniformly over the union of all prefix
  ranges (each prefix weighted by its range size), looked it up, and kept it only if the
  company is active. This gives a uniform random sample of active companies, without
  choosing companies that are likely to publish a VAT number. Seed 20261130
  (`scripts/ch_random_sample.py`).
- **Result:** 603 numbers tried, 150 accepted (24.9%); the rejects were 261 dissolved,
  191 HTTP 404, 1 in liquidation. The first 20 were drawn first and analysed on their own;
  the 150 contains them as its first 20 (the draws were replayed and checked).

### Validation against the bulk snapshot

The bulk file became available on 1 Dec 2026, after the sample was drawn. I kept the API
sample (uniform, reproducible, already verified) and used the snapshot only to check it
([tables](evidence/snapshot_validation_tables.md), `scripts/snapshot_validation.py`).

- **Population:** 5,422,749 active companies in scope (status "Active" or "Active -
  Proposal to Strike off"). That is higher than the ~4.2M in the brief; the brief does not
  say which date or definition its figure uses. A further 169,232 active entities (3.03%)
  have excluded prefixes (CIOs, limited partnerships, overseas entities and others).
- **Representativeness:** all 150 sampled companies are in the snapshot. For prefix,
  company type, incorporation year, accounts category and London share, 36 of 37 population
  shares fall inside the sample's 95% Wilson interval. The one deviation: companies
  incorporated in 2009 or earlier are 9.3% of the sample (5.6–15.1%) against 15.4% of the
  population.
- **Bounds:** the API-derived upper bounds missed only 130 companies, all registered on
  30 Nov–1 Dec 2026, after the bounds were taken (0.0024% of the population).
- **Strike-off:** 18 of 150 sampled companies (12%) are "Active - Proposal to Strike off".
  They count as active today but many will disappear soon, which matters for keeping a
  product dataset current.

Accounts breakdown, sample vs population (same rules on both):

| Category | Sample (n = 150, 95% CI) | Population (N = 5,422,749) |
|---|---|---|
| Dormant | 13.3% (8.8–19.7%) | 11.9% (647,637) |
| Too new (no accounts, < 21 months) | 24.0% (17.9–31.4%) | 22.2% (1,203,594) |
| No conclusion | 62.7% (54.7–70.0%) | 65.9% (3,571,518) |

### Verification rule ("found")

A number counts as found only if all three hold:
1. it passes the UK VAT checksum locally (`scripts/vat_checksum.py`);
2. HMRC confirms it is registered (manual gov.uk check, screenshots in `evidence/`);
3. the HMRC name equals the Companies House name after normalisation (upper case, no
   punctuation, no whitespace, LIMITED → LTD). The address is recorded but not required,
   because the VAT address can be a trading address.

The name rule was fixed before the checks. Whitespace is removed completely because
gov.uk returned one name with broken spacing.

### Results (n = 150)

| Measure | Count | Share | 95% Wilson CI |
|---|---|---|---|
| Dormant (probably not VAT-registered) | 20 | 13.3% | 8.8–19.7% |
| Too new (no accounts yet, < 21 months) | 36 | 24.0% | 17.9–31.4% |
| No conclusion from accounts | 94 | 62.7% | 54.7–70.0% |
| Any guessed domain answered | 55 | 36.7% | 29.4–44.6% |
| Tier 1 site | 7 | 4.7% | 2.3–9.3% |
| Tier 2 site | 29 | 19.3% | 13.8–26.4% |
| Company with a VAT candidate | 3 | 2.0% | 0.7–5.7% |
| ... passing the checksum | 3 | 2.0% | 0.7–5.7% |
| **Found (verified)** | **2** | **1.3%** | **0.4–4.7%** |
| False positives among candidates | 1 of 3 | 33.3% | 6.1–79.2% |

Aggregator (separate test, 3 random companies, manual free lookups): 1 of 3 had a number
attached; 0 of 1 was correct.

### What these numbers don't capture

- **The false-positive rate rests on 3 candidates.** It shows that false positives
  happen, not how often.
- **Only part of each site was read:** homepage plus 5 linked pages, no JavaScript, and
  domains guessed from the registered name only. Brand domains that differ from the
  registered name are missed.
- **The accounts breakdown cannot be validated** against any ground truth. It is a
  description of the sample, not a measured rate of non-registration.
- **Verification was manual on gov.uk,** which does not scale and was done once (on 1 Dec 2026).
- **Older companies are under-represented** (9.3% vs 15.4% incorporated in 2009 or
  earlier). Untested hypothesis: older companies may be more likely to be VAT-registered
  and to have websites, so our coverage may be slightly underestimated.
- **The sample is small for subgroups:** only 10 of 150 are not England & Wales limited
  companies (5 Scottish, 3 Northern Irish, 2 LLPs), so nothing can be said about
  Scotland, Northern Ireland or LLPs separately.

## Part 3: What I'd do with real resources

### The main lesson from Parts 1 and 2
On free sources, the binding constraint is not crawling capacity. Small companies simply do not
publish their VAT number on their website: only 24% of my sample had a site I could tie to the
company, and 2% (3/150) showed a VAT number, of which 2 verified. A bigger crawler raises this a little;
it does not change the shape of the problem. Money should go to sources where the VAT number is
present by obligation, and to entity resolution, which is what broke first even at n=150.

### Where coverage would come from
1. **Invoices (where the VAT number is legally required).** A VAT invoice must show the supplier's
   VAT number. For this customer, the cheapest route is their own supplier invoices: extract the number
   (OCR), verify it with HMRC, match the name. A supplier invoicing without a VAT number is also the best
   available signal for "not registered", which open-web sources cannot give. For a sellable dataset,
   the scalable version is partnerships with e-invoicing networks and accounting software.
   This is not "open web", and I flag it as a deliberate departure from the brief.
2. **Bulk web corpus (Common Crawl) instead of site-by-site crawling.** Scan all pages for a
   checksum-valid UK VAT number on the same page as a Companies House number, which ties the page to a
   legal entity directly and avoids guessing domains (95/150 companies had no guessed domain answering).
   Expected gain: a few percentage points over my 2% floor (assumption: my run read only the homepage
   plus up to 5 linked pages, without JavaScript).
3. **Commercial sources, only after measuring them.** The one aggregator I tested attached a wrong
   number in 1 of 3 cases. Any purchased source would first be scored on the gold set below
   (coverage and false-positive rate) before a contract is signed.

### Entity resolution: what breaks first
I found two real false-positive mechanisms in a tiny sample:
- **Reused names after dissolution:** a VAT registration that ended in 2016 was linked by name to a
  company incorporated in 2019.
- **Related entities at the same address:** a valid VAT number belonged to a sister company / trading
  name at the same postcode. A postcode match alone would have accepted it.
Neither is caught by the checksum. Rules: never accept a name-only match; reject a VAT number whose
registration ended before the company was incorporated; require exact legal-name match after
normalisation (including removing whitespace: the gov.uk checker returned one name with broken
spacing ("FEN CING LIMITE D"), so names should be compared with whitespace removed; this was seen
once, on the web checker, not the API);
send same-address/different-name cases to human review. At 4-5M companies, even a 1% false-positive
rate is tens of thousands of invisible wrong joins for the customer.

### HMRC verification at scale
Free, but HMRC rate-limits each application (HMRC Developer Hub reference guide, which gives no
number); a third-party summary (apis.io, HMRC rate limits profile) puts the default at about
3 requests/second. I treat 3/s as an approximate assumption ([sources](evidence/sources.md)).
Production access requires completing a terms-of-use checklist (organisation details, marketing,
development and service management practices, personal data handling, software security),
followed by manual review by HMRC (about 2 weeks according to HMRC documentation). Verification is
per candidate, not per company: assuming 3/s, a monthly re-check of 1M numbers takes about 3.9 days
of continuous calls (1,000,000 / 3 / 86,400). Feasible, but it is a business and legal dependency,
not only a technical one.

### Annotation team
1. **Gold set:** ~1,000 randomly sampled active companies researched in depth by people. This is the
   reference dataset the problem lacks; it measures true coverage and false-positive rate, and it is
   re-audited monthly.
2. **Ambiguous cases:** same address with a different legal name, name match with an address or date
   mismatch. At ~5 minutes per case and ~£15/hour, about £1.25 per reviewed case (assumption).

### Rough cost (assumptions, to argue with)
| Item | Assumption | Cost |
|---|---|---|
| Companies to search | 5,422,749 active minus 11.9% dormant (deprioritised) | ~4.78M |
| Web layer (search API + corpus processing) | ~£0.02 per company | ~£96k per full build |
| HMRC verification | free, limited by rate | ~£0 |
| Human review | ~10% of candidates ambiguous, ~£1.25 each | ~£0.13 per candidate |
| Commercial data | unknown until negotiated | measure on gold set first |

The useful metric is **cost per verified number**, not per company searched: at £0.02 per company
and my measured 1.3% web coverage, about £1.50 per verified number from the web layer alone, before
human review. Only high-coverage sources
(invoices, partnerships) make the product economically viable.

"Too new" companies (22.2%) are not excluded: one verified match in my sample had no accounts filed yet.
They are re-searched periodically instead.

### What I'd monitor in production
- False-positive rate on a weekly random audit sample (against the gold set method).
- Share of delivered numbers that turn invalid on re-check (deregistrations), and companies entering
  "proposal to strike off" (12% of my sample).
- Name-match failure rate and volume sent to human review.
- Coverage by segment (age, SIC section, accounts category).
- HMRC errors, throttling and latency; format changes in sources.

## Debate topics

### 1. Pointing the checksum at HMRC's checker
Only the last two digits are check digits, and there are two valid schemes, so roughly 2 in 100
nine-digit numbers pass: exactly 20,615,843 of 10^9 (2.06%) under the rule in
`scripts/vat_checksum.py` ([calculation](evidence/checksum_valid_share.txt)). This is an upper
bound: the code accepts both schemes for every number, and if HMRC uses each scheme only for
certain number ranges, the real space is smaller (not verified; the checksum was tested on only
3 real numbers). Checking each candidate against HMRC and matching the returned name to Companies
House would, in principle, be the most complete discovery route of all, because it turns the
backwards-only verifier into a reverse lookup.
At an assumed 3 requests/second, one pass takes about 80 days (20,615,843 / 3 / 86,400 = 79.5).
I don't think it's a good idea for a product:
- It uses a service against its evident intent. HMRC's own API specification says the API is
  "for the sole purpose of allowing traders to do due diligence on VAT-registered businesses"
  (`evidence/hmrc_check_vat_v2_openapi.yaml`, line 15). HMRC rate-limits each application, and
  production access is granted after a manual review of what your software does. Spreading calls
  across several applications to go faster would be circumvention.
- The product would depend on access HMRC can revoke at any time.
- The results include sole traders, whose registered name and address are often a private person's
  home: personal data with no clear lawful basis for resale.
- It doesn't remove entity resolution: the name returned by HMRC still has to be matched to a
  company, with the reused-name and related-entity problems I found.
Hypothesis, untested: some aggregators may have built their data this way. The same "12 May 2016"
date appears on several of their pages (including Tesco and John Lewis), observed manually, which
looks more like a collection date than a registration date.

### 2. Keeping the dataset current
- Diff the monthly Companies House snapshot (or use its change stream): new incorporations,
  dissolutions, name and address changes. 12% of my sample were in "proposal to strike off", so
  dissolution is a real, frequent event.
- Re-verify delivered numbers on a schedule, prioritising risky records: strike-off proposals,
  recent name or address changes, numbers that came from weaker sources.
- An HMRC "not found" on re-check means deregistration: withdraw the number, don't keep serving it.
- Re-search "too new" companies periodically: a company with no accounts filed yet already had a
  verified VAT number in my sample.
- Re-apply the date rule on every update: a VAT registration that ended before incorporation can
  never belong to that company.

### 3. Knowing the dataset is wrong at scale
There is no complete reference, so I would build a small one and watch internal consistency:
- A gold set of ~1,000 randomly sampled companies researched by people, re-audited monthly. It gives
  an estimated coverage and false-positive rate with confidence intervals, like my Wilson intervals,
  not a guess.
- Consistency alarms that need no reference.
  - Observed in my sample: VAT registration ended before incorporation (Blisswell); HMRC name
    differs from the legal name (New Leaf); one number tied to two companies (New Leaf and its
    sister company at the same address).
  - Logical rules, not observed in my sample: company dissolved but number still served.
- Trends, not just levels: a sudden rise in name-match failures or invalid re-checks usually means a
  source changed.
- Customer feedback: invoice matches that fail downstream are labelled errors worth collecting.

### 4. Sources I wouldn't be comfortable using in a product
- Third-party VAT aggregators: the one whose terms I could read (Linkomat: vat-search.com,
  btw-zoeken.nl) forbids retransmission; the other (vat-lookup.co.uk) had no readable terms (TLS
  errors). Neither explains how a VAT number is linked to a company, and in my small test the only
  number attached was wrong. At most a lead to verify, never a source to resell.
- Brute-forcing HMRC's checker (topic 1).
- Marketplaces or sites scraped against their terms of service, even where they display VAT numbers.
- Anything exposing sole traders' personal data.
Comfortable: Companies House (free public register; Companies House states the free data product is
not under the Open Government Licence, but has said it places no restrictions on reuse; worth a legal
check before resale, see [sources](evidence/sources.md)), HMRC verification used per candidate,
numbers a company
publishes itself on its own site, and bulk web corpora within their terms, always followed by HMRC
verification and a strict legal-name match.

## Repo layout

- `scripts/`: one script per experiment (see the docstring at the top of each).
- `data/`: the sampled companies (`sample_companies.json`, `sample_companies_150.json`).
- `evidence/`: raw outputs, API specs, screenshots. `evidence/private/` is gitignored and
  holds aggregator numbers that their terms do not allow us to republish.
- `RESEARCH_LOG.md`: every experiment, including failures, in order.
