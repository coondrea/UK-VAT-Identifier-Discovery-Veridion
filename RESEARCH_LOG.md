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
