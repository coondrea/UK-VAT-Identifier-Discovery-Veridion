"""One summary table for the scaled sample, with 95% Wilson confidence intervals,
plus a CSV of every VAT candidate for manual verification on gov.uk.

Usage:
  python scripts/summarize_sample.py data/sample_companies_150.json \
      evidence/accounts_category_150.json evidence/website_funnel_run_150.json 150
"""

import csv
import json
import math
import os
import sys

Z = 1.96  # 95% confidence


def wilson(k, n):
    """95% Wilson score interval for k successes out of n. Returns (low, high)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + Z * Z / n
    centre = (p + Z * Z / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def row(label, k, n):
    low, high = wilson(k, n)
    return {"measure": label, "count": k, "n": n, "share": k / n if n else 0.0,
            "ci95_low": low, "ci95_high": high}


def main():
    sample_path, accounts_path, funnel_path, tag = sys.argv[1:5]
    with open(sample_path, encoding="utf-8") as f:
        companies = {c["company_number"]: c for c in json.load(f)}
    with open(accounts_path, encoding="utf-8") as f:
        accounts = {r["company_number"]: r for r in json.load(f)["rows"]}
    with open(funnel_path, encoding="utf-8") as f:
        funnel = json.load(f)["results"]

    n = len(companies)
    cats = [accounts[c]["category"] for c in companies]
    any_200 = [r for r in funnel if any(s["status"] == 200 for s in r["sites_responding"])]
    tier1 = [r for r in funnel if r["tier"] == "high_confidence"]
    tier2 = [r for r in funnel if r["tier"] == "likely_owner"]

    # Candidates: tier 1 and tier 2 belong to the company's (likely) site;
    # candidates from other responding sites are kept apart.
    candidates = []
    for r in funnel:
        company = companies[r["company_number"]]
        postcode = company["registered_office_address"].get("postal_code", "")
        groups = [("tier1_high_confidence", r["confirmed_site"], r["vat_candidates"]),
                  ("tier2_likely_owner", r["likely_owner_site"], r["likely_owner_candidates"])]
        for c in r["candidates_on_unconfirmed_sites"]:
            groups.append(("owner_unknown", c.get("domain"), [c]))
        for tier, domain, items in groups:
            for c in items:
                candidates.append({
                    "company_number": r["company_number"], "company_name": r["company_name"],
                    "ch_postcode": postcode, "accounts_category": accounts[r["company_number"]]["category"],
                    "tier": tier, "domain": domain, "vrn": c["vrn"], "kind": c["kind"],
                    "checksum_ok": c["checksum_ok"], "context": c["context"],
                    "govuk_result": "", "govuk_name": "", "govuk_postcode": "",
                    "matches_companies_house": "", "checked_on": "",
                })

    own = [c for c in candidates if c["tier"] != "owner_unknown"]
    companies_with_cand = {c["company_number"] for c in own}
    companies_with_valid = {c["company_number"] for c in own if c["checksum_ok"]}

    table = [
        row("dormant (probably not VAT-registered)", cats.count("dormant"), n),
        row("too new (no accounts yet, < 21 months)", cats.count("too_new"), n),
        row("no conclusion from accounts", cats.count("no_conclusion"), n),
        row("any guessed domain returned HTTP 200", len(any_200), n),
        row("tier 1 site (company number / name+postcode)", len(tier1), n),
        row("tier 2 site (name only)", len(tier2), n),
        row("tier 1 or 2 site", len(tier1) + len(tier2), n),
        row("companies with a VAT candidate (tier 1/2)", len(companies_with_cand), n),
        row("companies with a checksum-valid candidate (tier 1/2)", len(companies_with_valid), n),
    ]
    extra = {
        "total_sampled": n,
        "accounts_errors": cats.count("error"),
        "candidates_total_all_tiers": len(candidates),
        "candidates_tier1": sum(c["tier"] == "tier1_high_confidence" for c in candidates),
        "candidates_tier2": sum(c["tier"] == "tier2_likely_owner" for c in candidates),
        "candidates_owner_unknown": sum(c["tier"] == "owner_unknown" for c in candidates),
        "candidates_checksum_ok_all_tiers": sum(bool(c["checksum_ok"]) for c in candidates),
        "verified_at_hmrc": "pending manual gov.uk checks; none counted as found",
    }

    with open(os.path.join("evidence", f"summary_{tag}.json"), "w", encoding="utf-8") as f:
        json.dump({"table": table, "extra": extra}, f, indent=2)
    with open(os.path.join("evidence", f"vat_candidates_to_verify_{tag}.csv"), "w",
              newline="", encoding="utf-8") as f:
        fields = list(candidates[0]) if candidates else ["company_number"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(candidates)

    print(f"Total sampled: {n}")
    print(f"{'measure':55} {'k':>4} {'share':>7}  95% Wilson CI")
    for t in table:
        print(f"{t['measure']:55} {t['count']:>4} {t['share']:>7.1%}  "
              f"[{t['ci95_low']:.1%}, {t['ci95_high']:.1%}]")
    print(json.dumps(extra, indent=2))


if __name__ == "__main__":
    main()
