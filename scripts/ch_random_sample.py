"""Step 1.2: draw a random sample of ACTIVE UK companies via the Companies House API.

Why this works (rejection sampling):
  Company numbers are issued sequentially within each prefix. If we pick a
  number uniformly from all numbers issued so far (across the prefixes we
  include), every company ever registered has the same chance of being picked.
  Throwing away the numbers that are not active (dissolved, never issued, ...)
  leaves a uniform random sample of ACTIVE companies.

Steps:
  1. For each included prefix, find the highest number issued so far, using
     the advanced search for companies incorporated in the last LOOKBACK_DAYS.
  2. Draw random numbers (fixed seed) until SAMPLE_SIZE active companies are found.
  3. Save every attempt to evidence/ and the accepted sample to data/.

Prefixes included (everything else is excluded and documented in the log):
  ""   England & Wales companies (8 digits)
  "SC" Scotland companies         "NI" Northern Ireland companies
  "OC" England & Wales LLPs       "SO" Scottish LLPs     "NC" Northern Ireland LLPs
"""

import csv
import json
import os
import random
import time
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

API = "https://api.company-information.service.gov.uk"
SEED = 20261130
SAMPLE_SIZE = 20
LOOKBACK_DAYS = 30
PAUSE_SECONDS = 0.6  # 600 requests / 5 minutes = 2 per second; stay below
PREFIXES = ["", "SC", "NI", "OC", "SO", "NC"]


def make_session(api_key):
    """Companies House uses HTTP basic auth: the key is the username, no password."""
    session = requests.Session()
    session.auth = (api_key, "")
    return session


def get(session, path, params=None):
    """GET one API path, pausing first to respect the rate limit."""
    time.sleep(PAUSE_SECONDS)
    response = session.get(API + path, params=params, timeout=30)
    if response.status_code == 429:  # rate limited: wait the full window once
        print("  got 429, waiting 5 minutes")
        time.sleep(300)
        response = session.get(API + path, params=params, timeout=30)
    return response


def split_number(company_number):
    """'SC123456' -> ('SC', 123456); '01234567' -> ('', 1234567)."""
    if company_number[:2].isalpha():
        return company_number[:2], int(company_number[2:])
    return "", int(company_number)


def format_number(prefix, n):
    """Company numbers are always 8 characters: prefix + zero-padded digits."""
    return prefix + str(n).zfill(8 - len(prefix))


def find_upper_bounds(session):
    """Highest company number seen per prefix among recent incorporations."""
    since = (date.today() - timedelta(days=LOOKBACK_DAYS)).isoformat()
    bounds = {}
    start = 0
    while True:
        params = {"incorporated_from": since, "size": 5000, "start_index": start}
        response = get(session, "/advanced-search/companies", params)
        if response.status_code != 200:
            print("  advanced search HTTP", response.status_code)
            break
        items = response.json().get("items", [])
        for item in items:
            prefix, n = split_number(item["company_number"])
            if prefix in PREFIXES:
                bounds[prefix] = max(bounds.get(prefix, 0), n)
        if len(items) < 5000:
            break
        start += 5000
    return bounds


def main():
    load_dotenv()
    api_key = os.getenv("CH_API_KEY")
    if not api_key:
        print("CH_API_KEY is missing from .env, stopping.")
        return
    session = make_session(api_key)
    rng = random.Random(SEED)

    bounds = find_upper_bounds(session)
    print("Upper bounds per prefix:", bounds)
    missing = [p for p in PREFIXES if p not in bounds]
    if missing:
        print("No recent incorporation found for prefixes:", missing, "- stopping.")
        return

    # Picking a prefix with probability proportional to its bound, then a number
    # in 1..bound, is the same as picking uniformly from all issued numbers.
    prefixes = list(bounds)
    weights = [bounds[p] for p in prefixes]

    attempts = []
    accepted = []
    seen = set()
    tries_since_last_accept = 0
    while len(accepted) < SAMPLE_SIZE:
        prefix = rng.choices(prefixes, weights=weights)[0]
        number = format_number(prefix, rng.randint(1, bounds[prefix]))
        if number in seen:
            continue
        seen.add(number)
        tries_since_last_accept += 1

        response = get(session, "/company/" + number)
        if response.status_code == 200:
            profile = response.json()
            status = profile.get("company_status", "")
        else:
            profile = None
            status = "http_" + str(response.status_code)

        is_active = status == "active"
        attempts.append({"company_number": number, "prefix": prefix,
                         "result": status, "accepted": is_active})
        print(f"  {number}: {status}")

        if is_active:
            accepted.append({
                "company_number": number,
                "company_name": profile.get("company_name"),
                "company_status": status,
                "type": profile.get("type"),
                "date_of_creation": profile.get("date_of_creation"),
                "sic_codes": profile.get("sic_codes", []),
                "registered_office_address": profile.get("registered_office_address", {}),
                "tries_for_this_company": tries_since_last_accept,
            })
            tries_since_last_accept = 0

    os.makedirs("data", exist_ok=True)
    with open(os.path.join("data", "sample_companies.json"), "w", encoding="utf-8") as f:
        json.dump(accepted, f, indent=2)
    with open(os.path.join("evidence", "ch_sample_attempts.csv"), "w",
              newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["company_number", "prefix", "result", "accepted"])
        writer.writeheader()
        writer.writerows(attempts)
    summary = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": SEED, "prefixes": PREFIXES, "upper_bounds": bounds,
        "lookback_days": LOOKBACK_DAYS,
        "numbers_tried": len(attempts), "accepted": len(accepted),
        "tries_per_accepted_company": [c["tries_for_this_company"] for c in accepted],
        "results_count": {},
    }
    for a in attempts:
        summary["results_count"][a["result"]] = summary["results_count"].get(a["result"], 0) + 1
    with open(os.path.join("evidence", "ch_sample_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\nTried", len(attempts), "numbers, accepted", len(accepted))
    print("Results:", summary["results_count"])
    print("Tries per accepted company:", summary["tries_per_accepted_company"])


if __name__ == "__main__":
    main()
