"""Step 1.2: draw a random sample of ACTIVE UK companies via the Companies House API.

Why this works (rejection sampling):
  Company numbers are issued sequentially within each prefix. If we pick a
  number uniformly from ALL numbers issued so far (the union of every included
  prefix range), every company ever registered has the same chance of being
  picked. Throwing away the numbers that are not active (dissolved, never
  issued, ...) leaves a uniform random sample of ACTIVE companies.

Steps:
  1. Find the highest number issued so far for each included prefix.
  2. Draw random numbers (fixed seed) until SAMPLE_SIZE active companies are found.
  3. Save every attempt to evidence/ and the accepted sample to data/.

Prefixes included (everything else is excluded and documented in the log):
  ""   England & Wales companies (8 digits)
  "SC" Scotland companies         "NI" Northern Ireland companies
  "OC" England & Wales LLPs       "SO" Scottish LLPs     "NC" Northern Ireland LLPs

Source limitation found on 2026-11-30: the advanced search returns results in
ascending order of incorporation date and gives HTTP 500 past 10,000 results.
So bounds are found with short date windows (each well under 10,000 hits),
newest window first.
"""

import csv
import json
import os
import random
import sys
import time
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

API = "https://api.company-information.service.gov.uk"
SEED = 20261130
SAMPLE_SIZE = 20
PAUSE_SECONDS = 0.6  # 600 requests / 5 minutes = 2 per second; stay below
PREFIXES = ["", "SC", "NI", "OC", "SO", "NC"]
COMPANY_PREFIXES = ["", "SC", "NI"]   # found with short date windows
LLP_PREFIXES = ["OC", "SO", "NC"]     # found with one LLP-only search
WINDOW_DAYS = 3                       # ~2,000 incorporations/day -> ~6,000 per window
MAX_WINDOWS = 30                      # give up after 90 days
LLP_LOOKBACK_DAYS = 365
SEARCH_LIMIT = 10000                  # past this the advanced search returns HTTP 500
PAGE_SIZE = 5000


def make_session(api_key):
    """Companies House uses HTTP basic auth: the key is the username, no password."""
    session = requests.Session()
    session.auth = (api_key, "")
    return session


def get(session, path, params=None):
    """GET one API path, pausing first to respect the rate limit."""
    time.sleep(PAUSE_SECONDS)
    response = session.get(API + path, params=params, timeout=60)
    if response.status_code == 429:  # rate limited: wait the full window once
        print("  got 429, waiting 5 minutes")
        time.sleep(300)
        response = session.get(API + path, params=params, timeout=60)
    return response


def split_number(company_number):
    """'SC123456' -> ('SC', 123456); '01234567' -> ('', 1234567)."""
    if company_number[:2].isalpha():
        return company_number[:2], int(company_number[2:])
    return "", int(company_number)


def format_number(prefix, n):
    """Company numbers are always 8 characters: prefix + zero-padded digits."""
    return prefix + str(n).zfill(8 - len(prefix))


def search_all(session, params):
    """Return every item of one advanced search, refusing searches over the limit."""
    items = []
    start = 0
    while True:
        page_params = dict(params, size=PAGE_SIZE, start_index=start)
        response = get(session, "/advanced-search/companies", page_params)
        if response.status_code != 200:
            raise RuntimeError(f"advanced search HTTP {response.status_code} for {page_params}")
        body = response.json()
        if body.get("hits", 0) > SEARCH_LIMIT:
            raise RuntimeError(f"{body['hits']} hits for {params}: window too wide")
        page = body.get("items", [])
        items.extend(page)
        if len(page) < PAGE_SIZE:
            return items
        start += PAGE_SIZE


def update_bounds(bounds, items, wanted):
    """Keep the highest number seen for each wanted prefix."""
    for item in items:
        prefix, n = split_number(item["company_number"])
        if prefix in wanted:
            bounds[prefix] = max(bounds.get(prefix, 0), n)


def find_upper_bounds(session):
    """Highest company number issued so far, per prefix."""
    bounds = {}
    today = date.today()

    # Companies: walk back in short windows, newest first, until each prefix is seen.
    # Numbers are sequential, so the newest window containing a prefix holds its maximum.
    for i in range(MAX_WINDOWS):
        window_to = today - timedelta(days=i * WINDOW_DAYS)
        window_from = window_to - timedelta(days=WINDOW_DAYS - 1)
        missing = [p for p in COMPANY_PREFIXES if p not in bounds]
        if not missing:
            break
        items = search_all(session, {"incorporated_from": window_from.isoformat(),
                                     "incorporated_to": window_to.isoformat()})
        print(f"  window {window_from}..{window_to}: {len(items)} companies")
        update_bounds(bounds, items, missing)

    # LLPs: few enough that one 365-day search fits under the limit.
    since = (today - timedelta(days=LLP_LOOKBACK_DAYS)).isoformat()
    items = search_all(session, {"incorporated_from": since, "company_type": "llp"})
    print(f"  LLPs since {since}: {len(items)}")
    update_bounds(bounds, items, LLP_PREFIXES)
    return bounds


def draw_number(rng, prefixes, bounds):
    """Pick k uniformly from 1..(sum of all ranges), then find which range k falls in.

    Each prefix covers a block of the combined range as long as its own range,
    so a big prefix gets proportionally more draws than a small one.
    """
    total = sum(bounds[p] for p in prefixes)
    k = rng.randint(1, total)
    for prefix in prefixes:
        if k <= bounds[prefix]:
            return prefix, format_number(prefix, k)
        k -= bounds[prefix]
    raise AssertionError("k was outside the combined range")


def next_new_number(rng, bounds, seen):
    """Draw until we get a number not drawn before (sampling without replacement)."""
    while True:
        prefix, number = draw_number(rng, PREFIXES, bounds)
        if number not in seen:
            seen.add(number)
            return prefix, number


def lookup(session, prefix, number):
    """Fetch one company profile. Return (attempt row, accepted company or None)."""
    response = get(session, "/company/" + number)
    profile = response.json() if response.status_code == 200 else {}
    status = profile.get("company_status") or "http_" + str(response.status_code)
    is_active = status == "active"
    attempt = {"company_number": number, "prefix": prefix, "result": status,
               "date_of_creation": profile.get("date_of_creation", ""), "accepted": is_active}
    company = None
    if is_active:
        company = {
            "company_number": number,
            "company_name": profile.get("company_name"),
            "company_status": status,
            "type": profile.get("type"),
            "date_of_creation": profile.get("date_of_creation"),
            "sic_codes": profile.get("sic_codes", []),
            "registered_office_address": profile.get("registered_office_address", {}),
        }
    return attempt, company


def main():
    """Fresh run:   python scripts/ch_random_sample.py
    Extend run:  python scripts/ch_random_sample.py 150
    The extend run reuses the bounds saved by the fresh run, replays its draws
    (checking each one matches the saved attempts, no API calls), and then keeps
    drawing, so the original sample stays as the first companies of the bigger one.
    """
    load_dotenv()
    api_key = os.getenv("CH_API_KEY")
    if not api_key:
        print("CH_API_KEY is missing from .env, stopping.")
        return
    session = make_session(api_key)
    rng = random.Random(SEED)
    extend_to = int(sys.argv[1]) if len(sys.argv) > 1 else None

    attempts = []
    accepted = []
    seen = set()
    tries_since_last_accept = 0

    if extend_to is None:
        target = SAMPLE_SIZE
        suffix = ""
        bounds = find_upper_bounds(session)
        print("Upper bounds per prefix:", bounds)
        missing = [p for p in PREFIXES if p not in bounds]
        if missing:
            print("No upper bound found for prefixes:", missing, "- stopping.")
            return
    else:
        target = extend_to
        suffix = "_" + str(extend_to)
        with open(os.path.join("evidence", "ch_sample_summary.json"), encoding="utf-8") as f:
            bounds = json.load(f)["upper_bounds"]
        with open(os.path.join("evidence", "ch_sample_attempts.csv"), encoding="utf-8") as f:
            old_attempts = list(csv.DictReader(f))
        with open(os.path.join("data", "sample_companies.json"), encoding="utf-8") as f:
            old_accepted = {c["company_number"]: c for c in json.load(f)}
        # Replay: same seed + same bounds give the same numbers in the same order.
        for old in old_attempts:
            prefix, number = next_new_number(rng, bounds, seen)
            assert number == old["company_number"], f"replay mismatch: {number} vs {old}"
            old["accepted"] = old["accepted"] == "True"
            attempts.append(old)
            tries_since_last_accept += 1
            if old["accepted"]:
                company = dict(old_accepted[number])
                company["tries_for_this_company"] = tries_since_last_accept
                accepted.append(company)
                tries_since_last_accept = 0
        print(f"Replayed {len(attempts)} draws, {len(accepted)} accepted, all matched.")

    while len(accepted) < target:
        prefix, number = next_new_number(rng, bounds, seen)
        tries_since_last_accept += 1
        attempt, company = lookup(session, prefix, number)
        attempts.append(attempt)
        print(f"  {number}: {attempt['result']}")
        if company:
            company["tries_for_this_company"] = tries_since_last_accept
            accepted.append(company)
            tries_since_last_accept = 0

    # Acceptance rate per prefix.
    per_prefix = {}
    for a in attempts:
        row = per_prefix.setdefault(a["prefix"] or "(none)", {"tried": 0, "accepted": 0})
        row["tried"] += 1
        row["accepted"] += a["accepted"]

    results_count = {}
    for a in attempts:
        results_count[a["result"]] = results_count.get(a["result"], 0) + 1

    os.makedirs("data", exist_ok=True)
    with open(os.path.join("data", f"sample_companies{suffix}.json"), "w", encoding="utf-8") as f:
        json.dump(accepted, f, indent=2)
    with open(os.path.join("evidence", f"ch_sample_attempts{suffix}.csv"), "w",
              newline="", encoding="utf-8") as f:
        fields = ["company_number", "prefix", "result", "date_of_creation", "accepted"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(attempts)
    summary = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": SEED, "prefixes": PREFIXES, "upper_bounds": bounds,
        "numbers_tried": len(attempts), "accepted": len(accepted),
        "tries_per_accepted_company": [c["tries_for_this_company"] for c in accepted],
        "results_count": results_count,
        "per_prefix": per_prefix,
    }
    with open(os.path.join("evidence", f"ch_sample_summary{suffix}.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\nTried", len(attempts), "numbers, accepted", len(accepted))
    print("Results:", results_count)
    print("Per prefix:", per_prefix)


if __name__ == "__main__":
    main()
