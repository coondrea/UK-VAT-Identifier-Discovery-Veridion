"""Step 1.1: call HMRC "Check a UK VAT number" v2.0 in the SANDBOX.

1. Get an OAuth token with the client_credentials grant and scope read:vat.
2. Call the lookup endpoint for a few VRNs (found / not found / bad format).
3. Save every status code and response body to evidence/ (never the token).

Endpoint details come from HMRC's OpenAPI spec, saved in
evidence/hmrc_check_vat_v2_openapi.yaml.
"""

import json
import os
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

from vat_checksum import passes_checksum

BASE_URL = "https://test-api.service.hmrc.gov.uk"
TOKEN_URL = BASE_URL + "/oauth/token"
LOOKUP_URL = BASE_URL + "/organisations/vat/check-vat-number/lookup/"
ACCEPT = "application/vnd.hmrc.2.0+json"
PAUSE_SECONDS = 0.5  # stay well under HMRC's ~3 requests/second

# (label, target VRN, requester VRN or None)
# 553557881 / 146295999727 are the example numbers in HMRC's spec and are
# both in HMRC's sandbox test-data list (vrn.csv). 123456789 is not in it.
TEST_CASES = [
    ("spec example, simple check", "553557881", None),
    ("spec example, with requester VRN", "553557881", "146295999727"),
    ("number not in the sandbox list", "123456789", None),
    ("bad format (5 digits)", "12345", None),
]


def get_token(client_id, client_secret):
    """Return (status_code, token or None, body without the token)."""
    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "client_credentials",
        "scope": "read:vat",
    }
    response = requests.post(TOKEN_URL, data=data, timeout=30)
    body = response.json()
    token = body.pop("access_token", None)  # remove it so it is never saved
    return response.status_code, token, body


def lookup(token, target, requester=None):
    """Call the lookup endpoint. Return (status_code, parsed JSON body)."""
    url = LOOKUP_URL + target
    if requester:
        url = url + "/" + requester
    headers = {"Accept": ACCEPT, "Authorization": "Bearer " + token}
    response = requests.get(url, headers=headers, timeout=30)
    try:
        body = response.json()
    except ValueError:
        body = {"raw_text": response.text}
    return response.status_code, body


def main():
    load_dotenv()
    client_id = os.getenv("HMRC_CLIENT_ID")
    client_secret = os.getenv("HMRC_CLIENT_SECRET")

    run = {"run_at_utc": datetime.now(timezone.utc).isoformat(), "calls": []}

    status, token, token_body = get_token(client_id, client_secret)
    run["token_request"] = {"status": status, "body_without_token": token_body}
    print("Token request: HTTP", status, "| fields:", sorted(token_body))
    if token is None:
        print("No token, stopping.")
    else:
        for label, target, requester in TEST_CASES:
            time.sleep(PAUSE_SECONDS)
            status, body = lookup(token, target, requester)
            run["calls"].append({
                "label": label,
                "target": target,
                "requester": requester,
                "local_checksum_ok": passes_checksum(target),
                "status": status,
                "body": body,
            })
            print(f"\n[{label}] target={target} requester={requester}")
            print("  local checksum ok:", passes_checksum(target))
            print("  HTTP", status)
            print("  body:", json.dumps(body))

    out_path = os.path.join("evidence", "hmrc_sandbox_check_run.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(run, f, indent=2)
    print("\nSaved to", out_path)


if __name__ == "__main__":
    main()
