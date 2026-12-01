"""Use the Companies House accounts category to separate "not found" from
"probably not VAT-registered".

For each company in the sample file, fetch its profile and classify:
  dormant       last accounts filed as dormant, or SIC code 99999 (dormant company).
                A dormant company has no sales, so it is probably not VAT-registered
                (it can still keep a registration, so this is not certain).
  too_new       no accounts filed yet and incorporated less than 21 months ago
                (first accounts are due 21 months after incorporation).
  no_conclusion everything else (micro-entity, small, total exemption, full, ...).
                Micro-entities can have up to GBP 1m turnover, far above the GBP 90k
                VAT threshold, so the category says nothing about VAT.

We cannot validate this classification: it is a breakdown of the sample,
not a measured rate.

Usage:  python scripts/accounts_category.py data/sample_companies.json evidence/accounts_category_20.json
"""

import json
import os
import sys
import time
from datetime import date, datetime, timezone

import requests
from dotenv import load_dotenv

API = "https://api.company-information.service.gov.uk"
PAUSE_SECONDS = 0.6  # 600 requests / 5 minutes
FIRST_ACCOUNTS_MONTHS = 21


def months_between(start, end):
    """Whole months from start to end (both datetime.date)."""
    return (end.year - start.year) * 12 + (end.month - start.month) - (end.day < start.day)


def classify(profile, today):
    accounts = profile.get("accounts", {})
    last_type = (accounts.get("last_accounts") or {}).get("type")
    sic_codes = profile.get("sic_codes", [])
    created = date.fromisoformat(profile["date_of_creation"])
    if last_type == "dormant" or "99999" in sic_codes:
        return "dormant", last_type
    if last_type in (None, "", "null") and months_between(created, today) < FIRST_ACCOUNTS_MONTHS:
        return "too_new", last_type
    return "no_conclusion", last_type


def main():
    in_path, out_path = sys.argv[1], sys.argv[2]
    load_dotenv()
    session = requests.Session()
    session.auth = (os.getenv("CH_API_KEY"), "")
    with open(in_path, encoding="utf-8") as f:
        companies = json.load(f)

    today = date.today()
    rows = []
    for company in companies:
        time.sleep(PAUSE_SECONDS)
        response = session.get(API + "/company/" + company["company_number"], timeout=30)
        if response.status_code != 200:
            rows.append({"company_number": company["company_number"],
                         "category": "error", "http_status": response.status_code})
            continue
        profile = response.json()
        category, last_type = classify(profile, today)
        accounts = profile.get("accounts", {})
        rows.append({
            "company_number": company["company_number"],
            "company_name": profile.get("company_name"),
            "company_status": profile.get("company_status"),
            "date_of_creation": profile.get("date_of_creation"),
            "sic_codes": profile.get("sic_codes", []),
            "last_accounts_type": last_type,
            "last_accounts_made_up_to": (accounts.get("last_accounts") or {}).get("made_up_to"),
            "accounts_overdue": accounts.get("overdue"),
            "category": category,
        })
        print(company["company_number"], category, last_type)

    counts = {}
    for row in rows:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
    type_counts = {}
    for row in rows:
        key = str(row.get("last_accounts_type"))
        type_counts[key] = type_counts.get(key, 0) + 1

    out = {"run_at_utc": datetime.now(timezone.utc).isoformat(), "input": in_path,
           "category_counts": counts, "last_accounts_type_counts": type_counts, "rows": rows}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("\nCategories:", counts)
    print("Last accounts types:", type_counts)


if __name__ == "__main__":
    main()
