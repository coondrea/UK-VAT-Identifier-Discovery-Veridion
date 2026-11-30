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
