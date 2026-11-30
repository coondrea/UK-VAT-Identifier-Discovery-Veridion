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

The 10 "no site" include 10470794 (dannetwork.com returned HTTP 530) and 10 companies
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
