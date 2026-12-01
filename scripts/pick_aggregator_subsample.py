"""Pick 3 companies from the sample at random for the manual aggregator lookups.

The free tier of the aggregator allows 3 lookups per week, so we look up 3
companies by hand. They are chosen by a seeded random draw, not by a person,
so the choice cannot favour companies that "look likely" to have a VAT number.
"""

import json
import os
import random

SEED = 20261130  # same seed as the Companies House sample
HOW_MANY = 3


def main():
    with open(os.path.join("data", "sample_companies.json"), encoding="utf-8") as f:
        companies = json.load(f)
    picked = random.Random(SEED).sample(companies, HOW_MANY)
    rows = [{"company_number": c["company_number"], "company_name": c["company_name"],
             "postal_code": c["registered_office_address"].get("postal_code", "")}
            for c in picked]
    for row in rows:
        print(row)
    with open(os.path.join("evidence", "aggregator_subsample.json"), "w", encoding="utf-8") as f:
        json.dump({"seed": SEED, "picked": rows}, f, indent=2)


if __name__ == "__main__":
    main()
