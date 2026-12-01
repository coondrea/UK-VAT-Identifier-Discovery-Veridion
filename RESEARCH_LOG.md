# Research log

Every experiment: date/time, goal, what was run, raw result with numbers,
interpretation, next step. Raw outputs live in `evidence/`.

---

## 2026-11-30 — Companies House bulk download unavailable

**Goal:** Get the free monthly Companies House "Basic Company Data" snapshot to draw a
random sample of live UK companies.

**What was done:** Opened the Companies House bulk download page manually on
29 Nov 2026 and 30 Nov 2026.

**Raw result:** The page showed "Service Unavailable" on both days. A third party
reported the same on 27 Nov 2026.

**Interpretation:** The bulk snapshot cannot be relied on before the 2 Dec 2026 deadline.
The sample has to come from another route.

**Decision (user):** Draw the sample via the Companies House REST API: generate random
company numbers with a fixed random seed, look each one up, and keep only active
companies (rejection sampling). Handle the number prefixes (SC, NI, OC, SO, NC, ...)
or document clearly what is excluded.

**Next step:** Write the sampling script and record how many random numbers are tried
per accepted company.

---

## 2026-11-30 ~20:20 UTC — HMRC "Check a UK VAT number" v2.0, sandbox smoke test

**Goal:** Confirm the sandbox credentials work end to end and learn the exact
request/response shape of the v2.0 API before asking for production access.

**What was run:** `scripts/hmrc_sandbox_check.py` (base URL
`https://test-api.service.hmrc.gov.uk`). Endpoint paths, the `Accept` header
(`application/vnd.hmrc.2.0+json`) and the required scope (`read:vat`) were taken from
HMRC's own OpenAPI spec in the public GitHub repo `hmrc/vat-registered-companies-api`
(the Developer Hub endpoint page renders with JavaScript and could not be read as text).
Saved as `evidence/hmrc_check_vat_v2_openapi.yaml`. Raw run output:
`evidence/hmrc_sandbox_check_run.json`.

**Raw result:**
| Call | HTTP | Response |
|---|---|---|
| OAuth token, client_credentials, scope `read:vat` | 200 | fields `expires_in`, `scope`, `token_type` (+ `access_token`, not saved) |
| lookup `553557881` | 200 | `target.name`, `target.vatNumber`, `target.address.{line1, postcode, countryCode}`, `processingDate` |
| lookup `553557881` / requester `146295999727` | 200 | same + `requester`, `consultationNumber` |
| lookup `123456789` (not in sandbox list) | 404 | `{"code": "NOT_FOUND", "message": "targetVrn does not match a registered company"}` |
| lookup `12345` | 400 | `{"code": "INVALID_REQUEST", "message": "Invalid targetVrn - Vrn parameters should be 9 or 12 digits"}` |

Extra check: the sandbox test-data list (`evidence/hmrc_sandbox_vrn_list.csv`, 40 VRNs)
was run through the local checksum (`scripts/vat_checksum.py`): **1 of 40 pass**.

**Interpretation:**
- Auth and both endpoint variants work in sandbox. The verified variant (with requester
  VRN) returns a `consultationNumber`, i.e. an audit reference for each check.
- The address returned is minimal: `line1`, `postcode`, `countryCode` only. Matching
  against Companies House will have to rely mainly on name + postcode.
- The sandbox serves fixed mock data and does not enforce the checksum (1/40 passing is
  about what random 9-digit numbers would give). So the sandbox tells us nothing about
  real coverage or real checksum behaviour.
- The local checksum implementation has not yet been validated against a real,
  HMRC-confirmed VRN. That must be done before we rely on it as a filter.

**Next step:** Request production access, or prepare the manual gov.uk-checker fallback.
Validate the checksum on real VRNs once we have some.

---

## 2026-11-30 — Companies House random sample: script written, not run

**Goal:** Draw 20 random active UK companies via the API (rejection sampling).

**What was done:** Wrote `scripts/ch_random_sample.py`. Design: find the highest issued
number per prefix from companies incorporated in the last 30 days (advanced search),
pick numbers uniformly over all issued numbers with fixed seed 20261130, keep only
`company_status == "active"`. Included prefixes: none (England & Wales), SC, NI, OC,
SO, NC. Excluded: all others (e.g. FC/BR overseas entities, RC royal charter, IP/SP/NP
mutual societies, SE/SZ European companies).

**Raw result:** Not run. `CH_API_KEY` is missing from `.env`.

**Next step:** Add the key, run the script, log the tries per accepted company.

---

## 2026-11-30 ~20:30 UTC — Companies House sampling, first run failed (upper bounds)

**Goal:** Run `scripts/ch_random_sample.py` to draw 20 random active companies.

**What was run:** The script, then a diagnostic of the advanced search paging and of the
NC prefix (inline script; numbers below are copied from its output).

**Raw result:**
- First run: advanced search (`incorporated_from` = 30 days ago, `size=5000`) returned
  HTTP 500 on one page. Bounds found: `''` 17590666, `SC` 909622, `NI` 745432,
  `OC` 462065, `SO` 308459. No `NC` company in the last 30 days. Script stopped as designed.
- Diagnostic, last 30 days: `hits` = 61215. `start_index=0` -> 200, 5000 items, first
  item 17560060 created 2026-11-03. `start_index=5000` -> 200, 5000 items, first item
  17574124 created 2026-11-10. `start_index=10000` -> **HTTP 500** (Internal Server Error).
- Diagnostic, LLPs only (`company_type=llp`): last 180 days 1445 items, 8 NC, max NC001858;
  last 365 days 3369 items, 26 NC, max NC001858; last 730 days 5000 items (capped),
  37 NC, max NC001855.

**Interpretation:**
- The advanced search cannot page past 10,000 results, and returns results in ascending
  order of incorporation date. With 61,215 hits in 30 days, the first run only saw
  companies up to about mid-November, so the upper bounds it found are too low
  (the newest ~2-3 weeks of numbers would never be drawn). This is a bug in my bound
  finder, not a property of the data.
- The 730-day LLP query also hit the 5000 cap and missed the newest NC numbers
  (NC001855 < NC001858), which confirms the ascending order.
- NC (Northern Ireland LLPs) is tiny: the highest number is NC001858, so at most 1,858
  NC entities were ever registered, about 26 in the last year.

**Next step:** Fix the bound finder by querying short date windows (each under 10,000
hits), newest first. User decision needed on NC: include it with the bound from a
365-day LLP search, or exclude it.

---

## 2026-11-30 — Source limitation: Companies House advanced search caps at 10,000 results

**Goal:** Record a limit of the Companies House API that matters for sampling now and for
any at-scale pipeline later (Parts 1 and 3).

**Evidence:** See the previous entry. A 30-day `incorporated_from` search had
`hits` = 61215; `start_index=0` and `5000` returned HTTP 200, `start_index=10000`
returned HTTP 500 (Internal Server Error, not a documented 4xx). Results come in
ascending order of incorporation date.

**Interpretation:**
- Any query with more than 10,000 hits is silently truncated to its OLDEST 10,000
  records, and the failure shows up as a server error, not as a clear limit message.
- Workaround: split queries into date windows small enough to stay under 10,000 hits
  (about 3 days for all company types at current incorporation volumes).
- At scale, the API is not a substitute for the bulk snapshot: enumerating ~5M live
  companies would mean many windowed queries plus one profile call per company at
  600 requests / 5 minutes. The bulk download is the right source when it is up.

---

## 2026-11-30 ~20:45 UTC — Companies House random sample of 20 active companies

**Goal:** Draw 20 active UK companies uniformly at random, with all fixes applied.

**What was run:** `scripts/ch_random_sample.py`, seed 20261130. Changes since the failed run:
- Upper bounds for `''`, `SC`, `NI` come from 3-day date windows, newest first. For
  `OC`, `SO`, `NC` they come from one LLP-only search over 365 days (user decision:
  include NC).
- The draw is now written literally as uniform over the union of prefix ranges: pick
  k in 1..sum(bounds), then map k to a prefix by cumulative ranges. (The previous code
  picked the prefix with weights equal to range sizes, which is mathematically the same,
  but the new form is easier to check.) Offline check with 2,000,000 draws: observed
  prefix shares matched b_p / B to within 0.0002 (e.g. NC 0.00010 vs 0.00009 expected,
  `''` 0.87862 vs 0.87874).
- `date_of_creation` is recorded for every attempt and every accepted company.

Outputs: `data/sample_companies.json`, `evidence/ch_sample_attempts.csv`,
`evidence/ch_sample_summary.json`, `evidence/ch_sample_run_stdout.txt`.

**Raw result:**
- The newest window (2026-11-28..2026-11-30, 3710 companies) already contained `''`,
  `SC` and `NI`. LLPs in the last 365 days: 3369.
- Upper bounds: `''` 17611203, `SC` 910657, `NI` 745708, `OC` 462168, `SO` 308461, `NC` 1858.
- 80 numbers tried, 20 accepted (25%). Results: 20 active, 30 dissolved, 30 HTTP 404.
- Per prefix (tried / accepted): none 72 / 19, SC 2 / 1, NI 3 / 0, OC 2 / 0, SO 1 / 0, NC 0 / 0.
- Tries per accepted company: 1, 4, 4, 5, 5, 22, 1, 1, 2, 7, 3, 1, 2, 6, 2, 2, 4, 2, 5, 1.
- All 20 accepted companies are type `ltd`. Incorporation years range 2003 to 2026;
  3 of 20 were incorporated in 2026 (17054647 on 2026-02-25, 17284120 on 2026-06-18,
  17396076 on 2026-08-12). 2 of 20 share the registered office postcode EC1V 2NX.

**Interpretation:**
- A 25% acceptance rate means about 4 profile calls per sampled company, cheap at this
  scale (80 calls for 20 companies).
- HTTP 404 does not tell "never issued" apart from "removed from the register"; both
  are rejected, and neither can be an active company, so this does not bias the sample.
- With 20 companies, per-prefix numbers are too small to say anything about Scotland,
  NI or LLPs; the expected share of non-`''` prefixes is about 12%.
- Two companies sharing one registered office postcode hints at formation-agent or
  virtual-office addresses. That matters for matching: a registered office address may
  not be the trading address HMRC holds. Not yet checked.

**Next step:** User decides what to test first for VAT discovery on this sample.

---

## 2026-11-30 — Company websites as a VAT source: funnel on the 20-company sample

**Goal:** Measure, stage by stage, how far a no-budget website route gets: find the
company's site, confirm it belongs to the company, extract VAT candidates, verify.

**What was run:** `scripts/website_funnel.py` on `data/sample_companies.json` (20 companies).
- Discovery: domains guessed from the registered name with LIMITED/LTD/PLC/LLP removed
  and "&" turned into "and", as one joined slug and one hyphenated slug (if there is more
  than one word), each with `.co.uk`, `.com`, `.uk`, over `https://`. 100 domains tried.
- Confirmation: a site counts as the company's only if the homepage + up to 5 same-site
  pages whose link mentions contact/terms/privacy/about/legal/imprint/policy show the
  Companies House number (leading zeros optional) or the exact registered name AND the
  registered postcode.
- Extraction: 60 characters after each word "VAT"; regex for 9 or 12 digits with optional
  "GB" and spaces, and for GBGD/GBHA + 3 digits; local checksum on the 9/12-digit forms.
- Politeness: User-Agent `VATDiscoveryResearchBot/0.1 (...)`, robots.txt checked, 1 s
  between requests, sequential.
- Follow-up probe: re-fetched each homepage that returned 200 and recorded the title,
  whether the name (minus LIMITED/LTD) appears, whether the word "VAT" appears, and
  the text length.

Raw outputs: `evidence/website_funnel_run.json`, `evidence/website_funnel_stdout.txt`,
`evidence/website_funnel_unconfirmed_probe.txt`.

**Raw result (funnel):**
| Stage | Companies |
|---|---|
| Sample | 20 |
| 1. No site found (no guessed domain returned 200) | 10 |
| 1. Site found (200) but not confirmed | 9 |
| 1. Site confirmed | 1 (05020794 BOXELLE LTD, boxelle.co.uk) |
| 2. Confirmed site with a VAT candidate | 0 |
| 2. ... with a checksum-valid candidate | 0 |
| 3. Verified at HMRC | not run (no production access) |
| Unconfirmed sites with a VAT candidate | 0 |

The 10 "no site" are 10470794 (dannetwork.com returned HTTP 530) and 9 companies
where no guessed domain answered at all.

**Raw result (probe of the 9 unconfirmed):**
- 7 companies have a homepage whose text contains the company's name and whose title
  looks like a real business site (17284120 PJP Aesthetics, 15055276 Simabel Realty,
  09529266 Limestone Tiles UK, 17054647 Chemycare Pharmacy, 08832957 MPM (UK),
  06733717 Abundance Hill on .com, 08144055 CheckProvide on .com). None of their
  fetched pages showed the company number or exact name + postcode.
- 1 company (11488890 COLCHESTER RADIO LTD): colchesterradio.com redirects to
  actualradio.com ("Actual Radio Colchester"); the registered name does not appear.
- 1 company (04668891 ORTHOSCOPICS LIMITED): both domains return 200 with 0 characters
  of visible text (empty page or JavaScript-only).
- The word "VAT" appears on none of the 15 homepages probed, including the confirmed one.

**Interpretation:**
- On this sample the website route fails at stage 1, before VAT extraction is even
  tested: 1 of 20 sites could be confirmed. The main cause is not missing websites
  (at least 8 of 20 likely have one) but that small-company sites rarely print their
  company number, so the strict ownership rule rejects them.
- The strict rule is deliberate: a looser rule (name on the page) would accept sites we
  cannot prove belong to the company, which is exactly where wrong-company VAT numbers
  come from. Relaxing it is a decision for the user, and it would need its own
  false-positive measurement.
- Zero VAT candidates anywhere, even on probable own sites. Small companies' sites in
  this sample do not show VAT numbers on homepage/contact/terms/privacy. This fits
  the sample: many are likely below the VAT threshold or not trading online. We cannot
  tell "not VAT-registered" from "not published" with this source.
- Limits of this run: only homepage + up to 5 linked pages; no JavaScript rendering
  (the 0-character pages may be JS sites); domain guessing misses brand names that
  differ from the registered name (e.g. MPM's real domain is mpmuk1.com, reached only
  via redirect). n = 20, so these are not rates to extrapolate.

**Next step:** User decision. Options: scale to 150-200 to get rates with usable
confidence intervals; or test sources where publishing the VAT number is more likely
(e-commerce sites, which must show it on invoices, and legally mandated contexts).

---

## 2026-11-30 21:33 UTC — EORI test (VAT -> GB + VAT + 000) and first checksum check on real numbers

**Goal:** Check whether a company's EORI number can be derived from its VAT number
(GB + 9-digit VAT + 000), using HMRC's open "Check an EORI number" API, and decide
whether EORI is a discovery source or only a verification/corroboration source.
Also run the local checksum on real VAT numbers for the first time.

**Inputs (chosen manually by the user):**
| VAT | Company | Source of the VAT number |
|---|---|---|
| 220430231 | Tesco PLC | third-party VAT lookup site |
| 365684514 | Marks & Spencer Financial Services plc | official M&S legal page |
| 613451470 | University of Leeds | official university page showing VAT GB613451470 and EORI GB613451470000 side by side (screenshot to be added to evidence/ by the user) |
| 220430232 | negative control | Tesco number with the last digit changed |

**What was run:** `scripts/eori_check.py 220430231 365684514 613451470 220430232`:
one POST of the 4 derived EORIs to
`https://api.service.hmrc.gov.uk/customs/eori/lookup/check-multiple-eori` (open access,
spec in `evidence/hmrc_eori_application.yaml`). Raw output: `evidence/eori_check_run.json`.

**Raw result:**
| VAT | Local checksum | EORI checked | HMRC `valid` | Name/address returned |
|---|---|---|---|---|
| 220430231 | pass | GB220430231000 | true | no |
| 365684514 | pass | GB365684514000 | true | no |
| 613451470 | pass | GB613451470000 | true | no |
| 220430232 | fail | GB220430232000 | false | no |

HTTP 200. The response order differed from the request order (matched by `eori` field).

**Interpretation:**
- The GB + VAT + 000 relationship held for all 3 real numbers (3/3). The negative
  control was rejected by both the checksum and HMRC.
- First check of `scripts/vat_checksum.py` on real numbers: 3/3 real numbers pass,
  the altered one fails. Still a tiny test; these 3 are not yet confirmed by the
  HMRC VAT API (no production access).
- **EORI is not a discovery source.** The derivation only goes VAT -> EORI: you need
  the VAT number first, and the API takes EORIs, not names or company numbers.
- **As corroboration it is weak.** `valid: true` says the EORI exists, which strongly
  suggests GB<vat> is (or was) a real VAT registration, but none of the 3 returned
  `companyDetails` (the business must opt in to share name/address). So it cannot tell
  us WHICH company the number belongs to, and it cannot catch the main failure mode
  (a valid number attached to the wrong company). Only VAT-registered businesses that
  trade across borders have an EORI, so `valid: false` does not mean the VAT number is wrong.
- Use: a free, open fallback check of "this VAT number is real" while HMRC VAT API
  production access is pending; never a replacement for the name/address match.

**Next step:** None on EORI unless the user decides otherwise.

---

## 2026-11-30 — Website funnel re-run with two ownership tiers

**Goal:** Apply the user's decision: keep the strict rule as tier 1 "high confidence";
add tier 2 "likely owner" = the registered name without LIMITED/LTD/PLC/LLP appears on
the site (case-insensitive, whitespace normalised), but no company number. Tier 2 VAT
candidates count as found ONLY if the HMRC name/address strictly matches Companies House.

**What was run:** `scripts/website_funnel.py` (same discovery, pages and politeness as the
first run; only the classification changed). Previous run kept as
`evidence/website_funnel_run_v1.json` / `website_funnel_stdout_v1.txt`. New:
`evidence/website_funnel_run.json`, `evidence/website_funnel_stdout.txt`.

**Raw result:**
| Stage | Companies |
|---|---|
| Sample | 20 |
| No site found | 10 |
| Site found, owner unknown (neither tier) | 2 (04668891 empty pages; 11488890 redirect to actualradio.com) |
| Tier 2 likely owner | 7 (17284120, 15055276, 09529266, 17054647, 08832957, 06733717, 08144055) |
| Tier 1 high confidence | 1 (05020794) |
| Tier 1 with VAT candidate / checksum-valid | 0 / 0 |
| Tier 2 with VAT candidate / checksum-valid | 0 / 0 |
| Verified at HMRC | not run (no production access) |

100 domains tried, as before.

**Interpretation:** Tier 2 raises "site attributed to the company" from 1 to 8 of 20,
matching the earlier homepage probe. It does not change the VAT result: 0 candidates in
either tier. On this sample the bottleneck for the website route is that small-company
sites do not publish a VAT number on homepage/contact/terms/privacy/about pages, not
site ownership.

**Next step:** Third-party VAT aggregator sites (terms, robots.txt, provenance first).

---

## 2026-11-30 — Third-party VAT aggregator sites: terms, robots.txt, provenance (no lookups run)

**Goal:** Before any coverage test, check whether vat-search.com, btw-zoeken.nl and
vat-lookup.co.uk may be used, and where their VAT data comes from.

**What was done:** Fetched each `robots.txt` with our User-Agent (saved as
`evidence/robots_<domain>.txt`). Read each site's homepage and footer-linked policy
pages (terms/GTC, imprint, about, API docs, pricing). No company or VAT search was made.

**Raw result:**
- **vat-search.com and btw-zoeken.nl are one operator:** Linkomat GmbH, Vienna, Austria
  (identical imprint with the same commercial register number and VAT-ID, identical GTC,
  API docs and pricing; btw-zoeken.nl's robots.txt points to vat-search.com's sitemap).
  - robots.txt (identical): `Disallow` for `/suche/*`, `/search/*`, `/zoeken/*`,
    `/nearest/*`, `/order/*`, `/payment/`, `/fastapi/`, `/prefetcher/`; everything else
    allowed for `*`.
  - GTC (`/gtc`): other use and "retransmission of the contents of this site" is
    "expressly forbidden unless otherwise specifically agreed"; services may only be used
    in connection with supplying goods/services; content is Linkomat's intellectual
    property; unpaid users are blocked after more than 3 requests in the last 168 hours.
  - Provenance (`/about`): says it is "directly connected to public institutions";
    for GB, extra data is from Companies House. VIES and HMRC are not named.
  - Paid JSON API with credits (per click or per API call), incl. a `bulk_search`
    endpoint. Pricing page (EUR, excl. VAT): 20 credits/year for 19 EUR; 50 credits/month
    for 19 EUR/month; 5,000 credits/month for 299 EUR/month.
- **vat-lookup.co.uk:** homepage says it is a "Datalog service"; footer copyright
  "Market Footprint Ltd".
  - robots.txt: a single `Disallow` line for one specific company's VAT-check URL, with
    no `User-agent` line (so not a valid rule group).
  - Terms: none readable. The footer "Copyright" and "GDPR Statement" links go to
    datalog.co.uk hosts and failed with TLS certificate hostname mismatches.
  - Provenance: homepage says it cross-checks with "the vast companies database on
    Datalog" and claims "VAT details of over 1.5 million UK companies". No source named.
  - URL patterns seen in homepage links: `/verify/vat_check.php/VATNumber/GB<vrn>/CompanyName/<name>`
    (keyed by VAT number, not company number) and Datalog company pages
    `datalog.co.uk/browse/detail.php/CompanyNumber/<number>/companyname/<name>`.

**Interpretation:**
- The Linkomat sites cannot be used for a free test: the free tier allows 3 requests a
  week, and the GTC forbids retransmission of the content. Using them in a product we
  sell would need a licence; this is a candidate answer to debate topic 4.
- A legitimate test of Linkomat is possible through the paid API: the 19 EUR/year plan
  has exactly 20 credits, one per sample company. That is a spend decision for the user.
- vat-lookup.co.uk/Datalog: no readable terms and unstated provenance. Its 1.5M claim is
  unverified. Its VAT pages are keyed by VAT number, so lookup by company would have to
  go through the Datalog company page, which we have not looked at.
- Neither operator says how a VAT number is tied to a company. That is exactly the
  step where wrong-company numbers come from, so any number from them must pass the
  same HMRC name/address match as every other source.

**Proposed coverage test (NOT run, waiting for the user's decision):** for each of the
20 sample companies, one lookup by company number or exact name, 1 request every 5 s,
record: listed / not listed, VAT shown, local checksum, and later the HMRC strict match.
Route options: (a) Linkomat paid API, 20 credits, 19 EUR; (b) Datalog company pages,
after first reading their terms (needs a working copy of the terms page) and robots.txt;
(c) skip aggregators and record them only as a Part 1 finding.

**Next step:** User decides (a), (b), (c) or a mix.

---

## 2026-12-01 — Decision: HMRC production access not pursued; manual gov.uk verification instead

**Context:** Sandbox calls to "Check a UK VAT number" v2.0 are confirmed working (last
sandbox API call on 30 Nov 2026, see the 30 Nov sandbox entry).

**What happened (reported by the user):** The production access request was started on
the HMRC Developer Hub but not submitted. It requires a full terms-of-use checklist and
a manual review by HMRC; the API's own documentation says registration "should take
around 2 weeks". That does not fit the 2 Dec 2026 deadline.

**Decision (user):** Verify candidate numbers manually on the public checker
(gov.uk/check-uk-vat-number) and record the returned name/address. Condition 2 of
"found" (HMRC confirms) is met through the public checker instead of the API.

**Consequence:** Verification throughput is limited to what can be done by hand, so the
verified sample will be small. Any false-positive rate will be reported with a
confidence interval on that small sample. At scale this is the first thing to change:
production API access (see Part 3).

---

## 2026-12-01 — Aggregator coverage test: setup (manual, free tier, within terms)

**Decision (user):** No paid API. Use the free tier of the Linkomat aggregator
(3 lookups per week), done manually in a browser by the user. Any VAT number obtained
is stored only in `evidence/private/` (gitignored, checked with `git check-ignore`).
The log and README report aggregate counts only, never an aggregator VAT number.

**Selection:** `scripts/pick_aggregator_subsample.py`: `random.Random(20261130).sample`
of 3 from the 20-company sample (same seed as the sample; nobody chose them).
Output: `evidence/aggregator_subsample.json`. Picked: 17284120 PJP AESTHETICS LTD,
12285855 BLISSWELL LIMITED, 11718103 EMOSQ LONDON LTD.

**Plan per company:** user reports whether a VAT number was shown. If yes:
`scripts/private_vat_check.py <company_number> <vat>` runs the local checksum and the
EORI check (GB + VAT + 000) and writes to `evidence/private/aggregator_checks.json`.
The user then checks the number on gov.uk and reports name/address, and we record
whether it matches the Companies House record.

**Raw result:** pending.

---

## 2026-12-01 — Aggregator coverage test: results on 3 random sample companies

**What was run:** The user made 3 manual lookups on vat-search.com (free account, within
the free tier) for the 3 seeded picks, and checked the one number found on
gov.uk/check-uk-vat-number. Then `scripts/private_vat_check.py` ran the local checksum
and the EORI check (GB + VAT + 000) on that number. Screenshots and the number are in
`evidence/private/` (gitignored). Per the aggregator's terms, no aggregator VAT number
appears in this log or the README.

**Raw result:**
| Company | Aggregator result | Our classification |
|---|---|---|
| 17284120 PJP AESTHETICS LTD (incorporated 2026-06-18) | correct company, "no VAT ID available" | not found; likely not yet VAT-registered (cannot confirm) |
| 12285855 BLISSWELL LIMITED (incorporated 2019-10-28) | one VAT number linked to the company | **aggregator false positive** (details below) |
| 11718103 EMOSQ LONDON LTD (accounts category: dormant, as seen by the user) | correct company, "no VAT ID available" | not found; very likely not VAT-registered (dormant) |

Details for 12285855, from the aggregator page itself:
- VAT status "inactive", "End of VAT registration: 12 May 2016", which is 3 years and 5 months
  before the company was incorporated (2019-10-28).
- VAT address in Shoreham-By-Sea, postcode BN43 5LH. The Companies House registered office
  is c/o an accountancy firm in Brighton, BN1 4GB. The postcodes do not match.
- The aggregator's own EORI check: invalid.

Our checks on that number:
- Local checksum: **pass**.
- EORI GB + VAT + 000 via HMRC API: HTTP 200, `valid: false`, no name shared.
- gov.uk checker, 2026-12-01 10:48 GMT (user): "VAT registration not found".

**Counts:** 3 companies looked up. 1 of 3 had a VAT number attached. 0 of 1 was correct:
the only number the aggregator returned was wrong (not registered now, and the registration
ended before the company existed).

**Interpretation:**
- **Mechanism:** UK company names can be reused once the earlier company is dissolved.
  An aggregator that links VAT records to companies by name will attach an old
  company's VAT number to a new company with the same name. This is the "plausible number
  on the wrong company" failure the task warns about, seen on a random company.
- **The checksum does not catch it.** A stale number was once a real HMRC number, so it
  passes the checksum. Only the HMRC check (not registered now) and the name/address
  match catch it.
- **New pipeline rules (from this case):** reject a candidate if its VAT registration end
  date is before the company's incorporation date; never accept a link based on name
  alone, require address or other evidence (company number on the same page,
  matching postcode at HMRC).
- **Hypothesis, not a fact:** the user saw "12 May 2016" as the VAT date on several
  aggregator pages (also Tesco and John Lewis). It may be the aggregator's data-collection
  date rather than a real registration date. Not tested.
- **n = 3:** an illustrative case, not a measured rate. It does show that the aggregator's
  output cannot be used without the same HMRC + name/address check as any other source.

**Next step:** Use the Companies House accounts category to separate "not found" from
"probably not VAT-registered" (plan below, waiting for the user's go-ahead).

---

## 2026-12-01 — Accounts category on the 20-company sample

**Goal:** Use the Companies House accounts category to separate "not found" from
"probably not VAT-registered".

**What was run:** `scripts/accounts_category.py data/sample_companies.json
evidence/accounts_category_20.json`: one profile call per company. Rules (approved by
the user):
- `dormant`: last accounts type `dormant`, or SIC code 99999. Probably not VAT-registered
  (no sales), but a dormant company can keep a registration, so not certain.
- `too_new`: no accounts filed yet and incorporated less than 21 months ago.
- `no_conclusion`: everything else. Micro-entities can have up to GBP 1m turnover, far
  above the GBP 90k VAT threshold, so the category says nothing about VAT.

**Raw result:** dormant 3, too_new 3, no_conclusion 14 (n = 20).
Last accounts types: micro-entity 10, dormant 3, none filed 4, total-exemption-full 2,
unaudited-abridged 1. Dormant: 11718103, 11488890, 08144055. Too new: 17284120,
17054647, 17396076. 16007385 (incorporated 2024-10-09) has no accounts filed but is over
21 months old, so it is `no_conclusion` (accounts possibly overdue).

**Interpretation:**
- 6 of 20 can be put in a "probably not registered / too early to say" bucket; for the
  other 14 the accounts say nothing about VAT.
- Odd case: 08144055 CheckProvide files dormant accounts but has a live product website
  (tier 2 site in the funnel). Accounts lag reality, or the trading entity is a
  different company. Dormant is a hint, not proof.
- **Limitation:** we cannot validate this classification; there is no ground truth.
  This is a breakdown of the sample, not a measured rate.

**Next step:** Scale to 150 (approved by the user).

---

## 2026-12-01 — Scaled run: 150 random active companies (accounts + website funnel)

**Goal:** Get rates with usable confidence intervals for the accounts breakdown and the
website route (user approved scaling to 150).

**What was run:**
1. `scripts/ch_random_sample.py 150`: extend mode. Reuses the 30 Nov upper bounds from
   `evidence/ch_sample_summary.json`, replays the 80 original draws from seed 20261130
   without API calls (asserting each matches `evidence/ch_sample_attempts.csv`), then keeps
   drawing. Outputs: `data/sample_companies_150.json`, `evidence/ch_sample_attempts_150.csv`,
   `evidence/ch_sample_summary_150.json`, `evidence/ch_sample_run_150_stdout.txt`.
2. `scripts/accounts_category.py` on the 150 (same rules as the 20-company run).
   Output: `evidence/accounts_category_150.json` (+ `_stdout.txt`).
3. `scripts/website_funnel.py` on the 150 (both tiers, same discovery rules and
   politeness). Output: `evidence/website_funnel_run_150.json` (+ `website_funnel_150_stdout.txt`).
4. `scripts/summarize_sample.py`: table with 95% Wilson intervals
   (`evidence/summary_150.json`, `summary_150_stdout.txt`), candidates CSV
   (`evidence/vat_candidates_to_verify_150.csv`), and a cross-tab
   (`evidence/summary_150_crosstab.txt`).

**Raw result: sampling.** Replay: 80 draws, 20 accepted, all matched; the first 20 of the
150 are the original sample. 603 numbers tried, 150 accepted (24.9%): 150 active,
261 dissolved, 191 HTTP 404, 1 liquidation. Mean 4.02 tries per accepted company, max 22.
Per prefix (tried / accepted): none 535 / 140, SC 20 / 5, NI 29 / 3, OC 11 / 2, SO 8 / 0,
NC 0 / 0.

**Raw result: summary table (n = 150, 95% Wilson CI).**
| Measure | Count | Share | 95% CI |
|---|---|---|---|
| Dormant (probably not VAT-registered) | 20 | 13.3% | 8.8% – 19.7% |
| Too new (no accounts yet, < 21 months) | 36 | 24.0% | 17.9% – 31.4% |
| No conclusion from accounts | 94 | 62.7% | 54.7% – 70.0% |
| Any guessed domain returned HTTP 200 | 55 | 36.7% | 29.4% – 44.6% |
| Tier 1 site (company number / name + postcode) | 7 | 4.7% | 2.3% – 9.3% |
| Tier 2 site (name only) | 29 | 19.3% | 13.8% – 26.4% |
| Tier 1 or 2 site | 36 | 24.0% | 17.9% – 31.4% |
| Companies with a VAT candidate (tier 1/2) | 3 | 2.0% | 0.7% – 5.7% |
| Companies with a checksum-valid candidate (tier 1/2) | 3 | 2.0% | 0.7% – 5.7% |
| Verified at HMRC (found) | 0 so far | – | pending the user's gov.uk checks |

Other counts: 802 domains tried; 19 companies with a responding site of unknown owner;
0 candidates on unknown-owner sites; 0 accounts lookup errors. Last accounts types:
micro-entity 56, none filed 39, total-exemption-full 28, dormant 19, unaudited-abridged 2,
small 2, audit-exemption-subsidiary 2, group 1, full 1.

Cross-tab, accounts category x website tier:
| | Tier 1 | Tier 2 | None |
|---|---|---|---|
| Dormant | 0 | 2 | 18 |
| Too new | 1 | 6 | 29 |
| No conclusion | 6 | 21 | 67 |

The 3 candidates (all checksum-valid, all unverified):
- 08616595 JULIAN PINN LTD, tier 1, julianpinn.com, accounts no_conclusion.
- 17073668 KBS SEATING LTD, tier 1, kbsseating.com, accounts too_new.
- 12218642 NEW LEAF SHEDS LIMITED, tier 2, newleafsheds.co.uk, accounts no_conclusion. The
  text right after the number reads "New Leaf Sheds Division is now a trading name", so
  the number may belong to another legal entity that trades under this name. This is a
  case to watch at the name/address match.

**Interpretation:**
- The 20-company results held up at 150: the website route reaches a company-attributed
  site for 24% (17.9–31.4%) of active companies, and a VAT candidate for 2.0% (0.7–5.7%).
  Even if every candidate verifies, free website discovery covers at most a few percent
  of a random sample of active companies.
- Losses by stage: 95 of 150 have no guessed domain responding; of the 55 with a
  responding site, 36 can be tied to the company (7 strictly); of those 36, 3 show a VAT
  number. The largest single loss is at discovery, but even on attributed sites only
  3 of 36 (8%) print a VAT number on the pages we read.
- "Too new" is not "not registered": KBS Seating has no accounts filed yet but
  publishes a VAT number. "Dormant" mostly lines up with no web presence (18 of 20 none).
- Accounts give a lower bound on the "probably not registered or too early" share:
  37.3% (dormant + too new, 56 of 150). The 62.7% with no conclusion is where "not found"
  and "not registered" cannot be told apart with free data.
- **Limitations:** the accounts breakdown cannot be validated (no ground truth); the
  website route only reads homepage + up to 5 linked pages, without JavaScript; domains
  are guessed from the registered name only; candidates are unverified until the user's
  gov.uk check.

**Next step:** The user verifies the 3 candidates on gov.uk; then record matched / false
positive / not registered against Companies House, and compute the false-positive rate
on the verified set with a Wilson interval.

---

## 2026-12-01 ~14:05 GMT — Manual gov.uk verification of the 3 website candidates

**Goal:** Apply the "found" definition to the 3 website candidates from the 150 run and
measure verified coverage and the false-positive rate.

**Matching rule (fixed by the user BEFORE the checks):** match = gov.uk says the number is
valid AND the HMRC name equals the Companies House name after normalisation (upper case,
punctuation removed, all whitespace removed, LIMITED -> LTD). Address is recorded but not
required, because the VAT address can be a trading address.

**What was run:** The user checked the 3 numbers on gov.uk/check-uk-vat-number on
2026-12-01 between ~14:03 and 14:06 GMT (screenshots `evidence/govuk_<company>.png`).
`scripts/record_verification.py` applies the rule in code, fills
`evidence/vat_candidates_to_verify_150.csv`, and writes rates to
`evidence/verification_150.json` (+ `_stdout.txt`). A Companies House search for the name
HMRC returned in case 3 is saved in `evidence/ch_lookup_new_leaf.txt`.

**Raw result:**
| Company | Tier | gov.uk | HMRC name | Name match | Postcode match | Result |
|---|---|---|---|---|---|---|
| 08616595 JULIAN PINN LTD | 1 | valid | JULIAN PINN LTD | yes | yes (NW8 0DL) | **found** |
| 17073668 KBS SEATING LTD | 1 | valid | KBS SEATING LTD | yes | yes (WR13 5NE) | **found** |
| 12218642 NEW LEAF SHEDS LIMITED | 2 | valid | NEW LEAF LANDSCAPING AND FENCING LIMITED | no | yes (PL4 0RW) | **false positive** |

Companies House search: 11852023 NEW LEAF LANDSCAPING AND FENCING LIMITED, active,
incorporated 2019-02-28, registered office Unit 30 Wallsend Industrial Estate,
Cattedown Road, Plymouth PL4 0RW, the same as 12218642 NEW LEAF SHEDS LIMITED
(incorporated 2019-09-20). The website text after the number reads "New Leaf Sheds
Division is now a trading name".

**Rates (95% Wilson intervals):**
- Verified coverage on the random sample: **2 / 150 = 1.3% (0.4% – 4.7%)**.
- False-positive rate among website candidates: **1 / 3 = 33.3% (6.1% – 79.2%)**.
  With n = 3 this interval is very wide; it shows that false positives happen, not how often.
- Both tier 1 candidates matched; the false positive came from tier 2. With 2 and 1
  cases this is consistent with the tier design, not evidence for it.

**Website and aggregator results, kept separate:**
- Website route (150 random companies): 3 companies with a candidate, 2 verified matches,
  1 false positive (related company at the same address).
- Aggregator route (3 random companies, manual free lookups): 1 of 3 companies had a VAT
  number attached; it was wrong (stale registration of an earlier same-name company,
  "VAT registration not found" on gov.uk). No aggregator number is stored in the repo.

**Lessons:**
- **Related entities at the same address are a real false-positive mechanism.** The
  number was valid and the HMRC postcode matched Companies House exactly. A postcode-only
  (or address-only) rule would have accepted it. The name check is what rejected it.
  Group companies, trading names and sister companies sharing one office will produce
  this pattern at scale.
- **Normalise whitespace completely before comparing names.** gov.uk returned the name
  with broken spacing ("FEN CING LIMITE D"). Comparing with spaces kept would reject
  correct matches, which would show up as false negatives.
- **"Too new" does not predict "not VAT-registered":** KBS Seating had no accounts filed
  yet and is VAT-registered under its own name.
- The rule does not turn "&" into "AND"; names that differ only in that way would fail.
  Not seen in this data; the rule was left as fixed.

**Next step:** Draft README.md from this log.

---

## 2026-12-01 — Companies House bulk snapshot available: validation of the API sample

**Decision (user):** The bulk file became available on 1 Dec; we kept the API sample
(uniform, reproducible, already verified) and used the snapshot only for validation
and population figures. The sample was not redrawn.

**What was run:**
- Downloaded `BasicCompanyDataAsOneFile-2026-12-01.zip` (494,034,905 bytes, HTTP 200)
  from download.companieshouse.gov.uk into `data/raw/` (gitignored). Zip integrity check
  passed; one CSV of 2,812,276,232 bytes.
- `scripts/snapshot_validation.py` (stdlib only, run with `python -I`, reads the CSV
  straight from the zip). Population = status "Active" or "Active - Proposal to Strike
  off" (both are `active` in the API), prefixes none/SC/NI/OC/SO/NC. Sample companies
  were looked up in the snapshot by number, so both sides use the same fields and date.
  For each category: is the population share inside the sample's 95% Wilson interval?
- Outputs (small tables only): `evidence/snapshot_validation_tables.md`,
  `evidence/snapshot_validation.json`, `evidence/snapshot_validation_stdout.txt`.

**Raw result: snapshot.** 5,707,445 rows read, 1 malformed (empty) row skipped.
Active companies, all prefixes: 5,591,981. Inside our frame: **5,422,749**. Outside the
frame: 169,232 (3.03% of active), mostly CE 41,271 (CIOs), SL 38,329 (Scottish limited
partnerships), OE 30,141 (overseas entities), LP 22,010 (limited partnerships), FC 13,761
(overseas companies).

**Raw result: sample vs population.** All 150 sample companies are in the snapshot
(132 "Active", 18 "Active - Proposal to Strike off"). 37 category comparisons; 36 have
the population share inside the sample's 95% CI, 1 does not:
| Variable | Sample | Population | Inside CI |
|---|---|---|---|
| Prefix none / SC / NI / OC | 93.3% / 3.3% / 2.0% / 1.3% | 92.5% / 5.0% / 1.6% / 0.8% | all yes |
| Private limited company | 96.0% | 95.3% | yes |
| Incorporated <= 2009 | 9.3% (5.6–15.1%) | 15.4% | **no** |
| Incorporated 2025–2026 | 30.0% (23.2–37.8%) | 25.3% | yes |
| Accounts DORMANT | 12.7% | 11.4% | yes |
| Accounts MICRO ENTITY | 37.3% | 34.3% | yes |
| Accounts NO ACCOUNTS FILED | 26.0% | 23.5% | yes |
| Registered office in London postcode areas | 24.0% | 20.7% | yes |
Full tables: `evidence/snapshot_validation_tables.md`.

**Raw result: population figures for the accounts breakdown** (same rules as
`scripts/accounts_category.py`, N = 5,422,749):
| Category | Population | Share | Sample (n = 150) |
|---|---|---|---|
| Dormant | 647,637 | 11.9% | 13.3% (8.8–19.7%) |
| Too new | 1,203,594 | 22.2% | 24.0% (17.9–31.4%) |
| No conclusion | 3,571,518 | 65.9% | 62.7% (54.7–70.0%) |
Dormant + too new: 34.1% of the population (sample: 37.3%).

**Raw result: upper bounds vs snapshot.**
| Prefix | API bound (30 Nov) | Snapshot max | Active above bound |
|---|---|---|---|
| none | 17611203 | 17611320 | 117 |
| SC | 910657 | 910669 | 12 |
| NI | 745708 | 745709 | 1 |
| OC | 462168 | 462168 | 0 |
| SO | 308461 | 308461 | 0 |
| NC | 1858 | 1858 | 0 |
All 130 companies above a bound were incorporated on 30 Nov 2026 (129) or 1 Dec 2026 (1),
i.e. after the bounds were taken on 30 Nov. They are 0.0024% of the population.

**Interpretation:**
- The sample matches the population on prefix, company type, accounts category, London
  share and the dormant/too new/no conclusion split. 1 of 37 comparisons outside a 95%
  interval is about what chance alone gives (about 2 expected). The one miss is companies
  incorporated in 2009 or earlier (9.3% vs 15.4%). This could be chance; it was not
  tested further. If it were real, the sample would lean slightly towards younger companies.
  Untested hypothesis: younger companies publish VAT numbers less often, which would make
  our coverage figure slightly low rather than high.
- The bounds were correct for the population as it was when they were taken. Companies
  registered after that moment could not be drawn; they are 130 companies (0.0024%).
- The frame leaves out 3.03% of active entities (CIOs, limited partnerships, overseas
  entities and others). These are excluded from all our rates.
- Population figure for Part 3: about a third of active companies (34.1%, 1.85 million)
  are dormant or too new to have filed accounts. For the remaining 3.57 million, accounts
  data cannot tell "not VAT-registered" from "not found".
- 18 of 150 sampled companies (12%) are under a proposal to strike off. They count as
  active in the API, but many will be gone soon, which matters for a product.

**Next step:** Update README with the validation results; Part 3 with the user.

---

## 2026-12-01 18:43–19:30 UTC — Common Crawl test on the 36 company-tied sites (time-boxed, 1.5 h)

**Goal:** Check whether a bulk web corpus finds VAT numbers that the live crawl missed, on the
36 sites tied to a company in the 150 run (tier 1: 7, tier 2: 29). Time-box: 1.5 hours.

**What was run:** `scripts/commoncrawl_test.py`. For each site (guessed domain, plus the host it
redirected to if different): query the Common Crawl URL index (`index.commoncrawl.org`,
`matchType=domain`, `filter=status:200`) for CC-MAIN-2026-47 (Nov 2026) and CC-MAIN-2026-43
(Oct 2026), up to 3 tries each; pick at most 10 likely pages (homepage for the footer, URLs
containing contact/terms/about/privacy/legal/imprint/impressum/policy/conditions/company/footer,
PDFs), newest capture per URL; fetch only those WARC records by HTTP range request from
`data.commoncrawl.org`; same "VAT" regex + checksum as the live funnel. Sequential, 2 s between
index queries, 1 s between record fetches, our User-Agent.
Runs: pass 1 stopped after 9 sites on a truncated JSON line from the index (fixed: bad lines
are skipped and counted; resume from saved results), pass 1 then completed all 36
(`evidence/commoncrawl_run_pass1.json`); a retry pass re-ran the 12 sites where at least one
index query had failed after 3 tries. Final: `evidence/commoncrawl_run.json`,
`evidence/commoncrawl_breakdown.txt`, stdout files `evidence/commoncrawl_stdout*.txt`.
New-candidate CSV: `evidence/commoncrawl_candidates_to_verify.csv` (header only, no rows).

**Raw result (final, after the retry pass):**
| Measure | Count |
|---|---|
| Sites | 36 |
| In Common Crawl (>= 1 capture in the 2 crawls) | 17 |
| Not in CC, every index query answered | 15 |
| Unknown (0 captures, >= 1 index query failed after retries) | 4 |
| In CC with >= 1 likely page fetched | 12 |
| Pages fetched OK / failed (final results) | 26 / 10 |
| VAT candidates from CC | 1 (checksum-valid) |
| ... also found by the live crawl | 1 (08616595 JULIAN PINN LTD, from its /about and /contact pages) |
| New candidates found only in CC | 0 |
| Live candidates not found in CC | 2 |
| CC pages show company number or name + postcode | 2 sites |

The 2 live candidates CC missed: 12218642 New Leaf Sheds (newleafsheds.co.uk not in either
crawl, both queries answered) and 17073668 KBS Seating (not in CC-MAIN-2026-43; the
CC-MAIN-2026-47 query failed after retries, so unknown for November).

Cost and time: 199 index queries (24 failed after retries, cumulative over passes, including
504 Gateway Time-out on the November index), 38 record fetches (11 failed), 2.06 MB downloaded
(0.50 MB index, 1.56 MB WARC). Wall time about 45 minutes of runs (pass 1: ~12 min to the crash
+ 19.4 min; retry pass: 12.2 min), within the 1.5 h box.

**Interpretation:**
- On these small-company sites, Common Crawl adds nothing over the live crawl: 0 new
  candidates, and it recovered only 1 of the 3 live candidates. Fewer than half the sites are
  in the two newest crawls (17 of 36; 15 confirmed absent), and when a site is in, CC often has
  only a few pages of it.
- This does not test CC's real strength. Its value would be in finding pages we cannot guess
  (directories, PDFs, marketplace profiles, pages that state "Company No. X, VAT No. Y" for a
  company whose own domain we do not know). That needs a full-text search over CC.
- **Common Crawl has no full-text index.** The URL index only answers "which pages of this
  domain were captured". A population-wide search for "a UK VAT number on the same page as a
  Companies House number" means scanning the full WET (extracted text) archive of a crawl,
  which is many terabytes per crawl: a Part 3 cluster cost, not something a laptop can do.
- The public index is unreliable under load: 504 time-outs and one truncated response in a
  run of under 200 queries. At scale, one would use the columnar index on S3 / Athena or
  process the WARC/WET files directly, not the public API.
- Method flaw noted, not fixed mid-experiment: the word "conditions" in the page filter picked
  irrelevant pages on one site (chemycare.co.uk `/nhs_conditions_*`), using up its page budget.

**Next step:** Push the repository to GitHub for submission.
