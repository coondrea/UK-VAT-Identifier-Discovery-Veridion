"""Checksum + EORI check for a VAT number that must stay out of the repo.

Used for numbers copied by hand from a third-party aggregator: their terms forbid
retransmission, so the numbers are stored only in evidence/private/ (gitignored).
Only aggregate counts go into RESEARCH_LOG.md and README.md.

Usage:  python scripts/private_vat_check.py <company_number> <vat_number>
"""

import json
import os
import sys
from datetime import datetime, timezone

from eori_check import check_eoris, vat_to_eori
from vat_checksum import clean_vrn, passes_checksum

OUT_PATH = os.path.join("evidence", "private", "aggregator_checks.json")


def main():
    if len(sys.argv) != 3:
        print("Usage: private_vat_check.py <company_number> <vat_number>")
        return
    company_number, raw_vrn = sys.argv[1], sys.argv[2]
    vrn = clean_vrn(raw_vrn)
    eori = vat_to_eori(vrn)
    status, body = check_eoris([eori])

    record = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "company_number": company_number,
        "vrn": vrn,
        "checksum_ok": passes_checksum(vrn),
        "eori": eori,
        "eori_http_status": status,
        "eori_response": body,
        "gov_uk_manual_check": None,  # filled in after the manual gov.uk check
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    records = []
    if os.path.exists(OUT_PATH):
        with open(OUT_PATH, encoding="utf-8") as f:
            records = json.load(f)
    records.append(record)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)

    # Print the results but not the number itself.
    eori_valid = body[0].get("valid") if isinstance(body, list) and body else None
    print(f"{company_number}: checksum ok = {record['checksum_ok']}, "
          f"EORI HTTP {status}, EORI valid = {eori_valid}, "
          f"name shared = {bool(isinstance(body, list) and body and body[0].get('companyDetails'))}")
    print("Saved to", OUT_PATH)


if __name__ == "__main__":
    main()
