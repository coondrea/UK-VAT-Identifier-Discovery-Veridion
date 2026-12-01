"""Validate the API sample against the Companies House bulk snapshot (1 Dec 2026).

The bulk file became available after the sample was drawn. We keep the API sample
and use the snapshot only to:
  1. check that the 150 sampled companies look like the population of active
     companies (prefix, company type, incorporation year, accounts category, London),
  2. compute population figures for the accounts breakdown (no sampling error),
  3. check that the upper bounds we used cover the highest numbers in the snapshot.

The CSV is read straight from the zip, row by row (it is 2.8 GB unzipped).
Stdlib only, run with "python -I" because it reads a downloaded file.

Usage:
  python -I scripts/snapshot_validation.py data/raw/BasicCompanyDataAsOneFile-2026-12-01.zip \
      data/sample_companies_150.json evidence/ch_sample_summary.json
"""

import csv
import io
import json
import math
import re
import sys
import zipfile
from collections import Counter
from datetime import date

PREFIXES = ["", "SC", "NI", "OC", "SO", "NC"]
ACTIVE = {"Active", "Active - Proposal to Strike off"}  # both are "active" in the API
SNAPSHOT_DATE = date(2026, 12, 1)
FIRST_ACCOUNTS_MONTHS = 21
LONDON_AREAS = {"E", "EC", "N", "NW", "SE", "SW", "W", "WC"}
Z = 1.96


def wilson(k, n):
    """95% Wilson score interval for k successes out of n."""
    p = k / n
    denom = 1 + Z * Z / n
    centre = (p + Z * Z / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def split_number(number):
    if number[:2].isalpha():
        return number[:2], int(number[2:]) if number[2:].isdigit() else None
    return "", int(number) if number.isdigit() else None


def months_between(start, end):
    return (end.year - start.year) * 12 + (end.month - start.month) - (end.day < start.day)


def parse_date(text):
    """Snapshot dates are dd/mm/yyyy."""
    try:
        d, m, y = text.split("/")
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def company_type(category):
    if category == "Private Limited Company":
        return "private limited"
    if category == "Limited Liability Partnership":
        return "LLP"
    if category.startswith("PRI/LBG") or category.startswith("PRI/LTD BY GUAR"):
        return "limited by guarantee"
    if category == "Community Interest Company":
        return "CIC"
    return "other"


def year_band(incorporated):
    if incorporated is None:
        return "unknown"
    y = incorporated.year
    for low, high in [(0, 2009), (2010, 2015), (2016, 2019), (2020, 2022), (2023, 2024), (2025, 2026)]:
        if low <= y <= high:
            return f"{low}-{high}" if low else "<=2009"
    return "unknown"


def vat_proxy(account_category, sic_codes, incorporated):
    """Same rules as scripts/accounts_category.py, using snapshot fields."""
    if account_category == "DORMANT" or any(s.startswith("99999") for s in sic_codes):
        return "dormant"
    if (account_category == "NO ACCOUNTS FILED" and incorporated is not None
            and months_between(incorporated, SNAPSHOT_DATE) < FIRST_ACCOUNTS_MONTHS):
        return "too_new"
    return "no_conclusion"


def postcode_area(postcode):
    match = re.match(r"[A-Z]+", postcode.strip().upper())
    return match.group(0) if match else ""


def describe(row, idx):
    """The fields we compare, for one snapshot row."""
    incorporated = parse_date(row[idx["IncorporationDate"]])
    sic = [row[idx[f"SICCode.SicText_{i}"]] for i in range(1, 5)]
    account_category = row[idx["Accounts.AccountCategory"]]
    return {
        "prefix": split_number(row[idx["CompanyNumber"]])[0] or "(none)",
        "type": company_type(row[idx["CompanyCategory"]]),
        "year_band": year_band(incorporated),
        "accounts": account_category,
        "vat_proxy": vat_proxy(account_category, sic, incorporated),
        "london": "London" if postcode_area(row[idx["RegAddress.PostCode"]]) in LONDON_AREAS else "not London",
    }


def main():
    zip_path, sample_path, summary_path = sys.argv[1:4]
    with open(sample_path, encoding="utf-8") as f:
        sample_numbers = {c["company_number"] for c in json.load(f)}
    with open(summary_path, encoding="utf-8") as f:
        bounds = json.load(f)["upper_bounds"]

    population = {key: Counter() for key in ["prefix", "type", "year_band", "accounts", "vat_proxy", "london"]}
    sample = {key: Counter() for key in population}
    sample_status = Counter()
    pop_size = 0
    rows_read = bad_rows = 0
    max_number = Counter()
    above_bound = Counter()
    above_bound_active = Counter()
    above_bound_dates = {}
    out_of_frame_active = Counter()

    archive = zipfile.ZipFile(zip_path)
    with io.TextIOWrapper(archive.open(archive.namelist()[0]), encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = [h.strip() for h in next(reader)]
        idx = {h: i for i, h in enumerate(header)}
        for row in reader:
            rows_read += 1
            if len(row) != len(header):
                bad_rows += 1
                continue
            number = row[idx["CompanyNumber"]].strip()
            prefix, n = split_number(number)
            status = row[idx["CompanyStatus"]]
            if prefix not in PREFIXES:
                if status in ACTIVE:
                    out_of_frame_active[prefix] += 1
                continue

            # Bounds check (all live statuses in the frame).
            if n is not None:
                max_number[prefix] = max(max_number[prefix], n)
                if n > bounds[prefix]:
                    above_bound[prefix] += 1
                    above_bound_active[prefix] += status in ACTIVE
                    d = row[idx["IncorporationDate"]]
                    above_bound_dates.setdefault(prefix, Counter())[d] += 1

            if number in sample_numbers:
                sample_status[status] += 1
                for key, value in describe(row, idx).items():
                    sample[key][value] += 1

            if status in ACTIVE:
                pop_size += 1
                for key, value in describe(row, idx).items():
                    population[key][value] += 1

    n_sample = sum(sample_status.values())
    tables = {}
    outside = 0
    for key in population:
        table = []
        for value in sorted(set(population[key]) | set(sample[key])):
            k = sample[key][value]
            low, high = wilson(k, n_sample)
            pop_share = population[key][value] / pop_size
            inside = low <= pop_share <= high
            outside += not inside
            table.append({"value": value, "sample_count": k, "sample_share": k / n_sample,
                          "sample_ci95": [low, high], "population_count": population[key][value],
                          "population_share": pop_share, "population_inside_sample_ci": inside})
        tables[key] = table

    result = {
        "snapshot": zip_path.replace("\\", "/").split("/")[-1],
        "rows_read": rows_read, "malformed_rows_skipped": bad_rows,
        "population_definition": "status Active or Active - Proposal to Strike off, prefixes " + str(PREFIXES),
        "population_size": pop_size,
        "active_outside_frame_by_prefix": dict(out_of_frame_active.most_common()),
        "sample_found_in_snapshot": n_sample, "sample_size": len(sample_numbers),
        "sample_status_in_snapshot": dict(sample_status),
        "comparisons_outside_ci": outside,
        "comparisons_total": sum(len(t) for t in tables.values()),
        "bounds_check": {p: {"api_bound": bounds[p], "snapshot_max": max_number[p],
                             "companies_above_bound": above_bound[p],
                             "active_above_bound": above_bound_active[p],
                             "incorporation_dates_above_bound": dict(above_bound_dates.get(p, {}))}
                         for p in PREFIXES},
        "tables": tables,
    }
    with open("evidence/snapshot_validation.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    # Small human-readable tables.
    lines = [f"# Sample (n={n_sample}) vs population of active companies (N={pop_size:,})", ""]
    for key, table in tables.items():
        lines += [f"## {key}", "", "| value | sample | sample share (95% CI) | population share | inside CI |",
                  "|---|---|---|---|---|"]
        for t in table:
            lines.append(f"| {t['value']} | {t['sample_count']} | {t['sample_share']:.1%} "
                         f"({t['sample_ci95'][0]:.1%}-{t['sample_ci95'][1]:.1%}) | "
                         f"{t['population_share']:.1%} | {'yes' if t['population_inside_sample_ci'] else 'NO'} |")
        lines.append("")
    lines += ["## Upper bounds", "", "| prefix | API bound | snapshot max | live above bound | active above bound |",
              "|---|---|---|---|---|"]
    for p, b in result["bounds_check"].items():
        lines.append(f"| {p or '(none)'} | {b['api_bound']} | {b['snapshot_max']} | "
                     f"{b['companies_above_bound']} | {b['active_above_bound']} |")
    with open("evidence/snapshot_validation_tables.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("\n".join(lines))
    print(json.dumps({k: result[k] for k in ["rows_read", "malformed_rows_skipped", "population_size",
                                             "sample_found_in_snapshot", "sample_status_in_snapshot",
                                             "comparisons_outside_ci", "comparisons_total",
                                             "active_outside_frame_by_prefix"]}, indent=2))
    for p, b in result["bounds_check"].items():
        print(p or "(none)", "dates above bound:", b["incorporation_dates_above_bound"])


if __name__ == "__main__":
    main()
