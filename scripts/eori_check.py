"""Test the VAT -> EORI relationship with HMRC's open "Check an EORI number" API.

UK businesses that registered for EORI while VAT-registered usually got
EORI = "GB" + 9-digit VAT number + "000". This script checks whether that holds:
for each VAT number given on the command line, it builds GB<VAT>000 and asks
HMRC whether that EORI is valid, and with which name and address (if shared).

Usage:  python scripts/eori_check.py 123456789 987654321 ...

The API is open access (no key). Spec saved in evidence/hmrc_eori_application.yaml.
"""

import json
import os
import sys
from datetime import datetime, timezone

import requests

from vat_checksum import clean_vrn, passes_checksum

URL = "https://api.service.hmrc.gov.uk/customs/eori/lookup/check-multiple-eori"
MAX_PER_REQUEST = 10  # documented limit


def vat_to_eori(vrn):
    """GB + the 9-digit VAT number + 000."""
    return "GB" + clean_vrn(vrn)[:9] + "000"


def check_eoris(eoris):
    """POST up to 10 EORIs. Return (status_code, parsed body)."""
    response = requests.post(URL, json={"eoris": eoris}, timeout=30)
    try:
        body = response.json()
    except ValueError:
        body = {"raw_text": response.text}
    return response.status_code, body


def main():
    vrns = sys.argv[1:]
    if not vrns or len(vrns) > MAX_PER_REQUEST:
        print("Give between 1 and 10 VAT numbers.")
        return

    rows = [{"vrn": clean_vrn(v), "checksum_ok": passes_checksum(v), "eori": vat_to_eori(v)}
            for v in vrns]
    for row in rows:
        print(row["vrn"], "checksum ok:", row["checksum_ok"], "->", row["eori"])

    status, body = check_eoris([row["eori"] for row in rows])
    print("\nHTTP", status)
    print(json.dumps(body, indent=2))

    out = {"run_at_utc": datetime.now(timezone.utc).isoformat(), "inputs": rows,
           "status": status, "response": body}
    path = os.path.join("evidence", "eori_check_run.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("Saved to", path)


if __name__ == "__main__":
    main()
