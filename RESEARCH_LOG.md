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
