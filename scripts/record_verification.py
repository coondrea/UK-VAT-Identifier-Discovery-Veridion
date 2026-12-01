"""Record the manual gov.uk checks of the website VAT candidates and apply the
matching rule, which was fixed BEFORE the checks were made:

  match = HMRC says "valid" AND the HMRC name equals the Companies House name
          after normalisation (upper case, no punctuation, no whitespace at all,
          LIMITED -> LTD).

The address is recorded but not required, because the VAT address can be a
trading address. Whitespace is removed completely because the gov.uk checker
returned one name with broken spacing ("FEN CING LIMITE D").

Writes the results into evidence/vat_candidates_to_verify_150.csv and the rates
(with 95% Wilson intervals) into evidence/verification_150.json.
"""

import csv
import json
import os
import re

from summarize_sample import wilson

CSV_PATH = os.path.join("evidence", "vat_candidates_to_verify_150.csv")
OUT_PATH = os.path.join("evidence", "verification_150.json")
SAMPLE_SIZE = 150

# Manual gov.uk results, 1 Dec 2026 ~14:03-14:06 GMT (screenshots: evidence/govuk_<number>.png).
GOVUK = {
    "08616595": {"result": "valid", "name": "JULIAN PINN LTD",
                 "address": "55 Loudoun Road, London", "postcode": "NW8 0DL"},
    "17073668": {"result": "valid", "name": "KBS SEATING LTD",
                 "address": "40 Malvern Oaks Close, Cradley, Malvern", "postcode": "WR13 5NE"},
    "12218642": {"result": "valid", "name": "NEW LEAF LANDSCAPING AND FENCING LIMITED",
                 "address": "Unit 30 Wallsend Industrial Estate, Cattedown Road, Plymouth",
                 "postcode": "PL4 0RW",
                 "note": "gov.uk showed the name with broken spacing (FEN CING LIMITE D); "
                         "number belongs to 11852023 NEW LEAF LANDSCAPING AND FENCING LIMITED, "
                         "a separate company at the same registered office"},
}
CHECKED_ON = "2026-12-01 14:03-14:06 GMT"


def normalise_name(name):
    """'Julian Pinn Limited' -> 'JULIANPINNLTD'; 'NEW LEAF ... FEN CING LIMITE D' -> '...FENCINGLTD'."""
    text = re.sub(r"[^A-Z0-9]", "", name.upper())  # drops punctuation and all whitespace
    if text.endswith("LIMITED"):
        text = text[: -len("LIMITED")] + "LTD"
    return text


def main():
    with open(CSV_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        check = GOVUK.get(row["company_number"])
        if check is None:
            continue
        name_match = normalise_name(check["name"]) == normalise_name(row["company_name"])
        is_match = check["result"] == "valid" and name_match
        row["govuk_result"] = check["result"]
        row["govuk_name"] = check["name"]
        row["govuk_postcode"] = check["postcode"]
        row["govuk_address"] = check["address"]
        row["postcode_matches_ch"] = check["postcode"] == row["ch_postcode"]
        row["matches_companies_house"] = is_match
        row["classification"] = ("found" if is_match else
                                 "false_positive" if check["result"] == "valid" else "not_registered")
        row["checked_on"] = CHECKED_ON
        row["note"] = check.get("note", "")
        print(row["company_number"], row["classification"],
              "| name match:", name_match, "| postcode match:", row["postcode_matches_ch"])

    fields = list(rows[0].keys())
    for extra in ["govuk_address", "postcode_matches_ch", "classification", "note"]:
        if extra not in fields:
            fields.append(extra)
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    checked = [r for r in rows if r.get("classification")]
    found = [r for r in checked if r["classification"] == "found"]
    false_pos = [r for r in checked if r["classification"] == "false_positive"]
    postcode_only = [r for r in checked if r["postcode_matches_ch"] is True]

    def rate(k, n):
        low, high = wilson(k, n)
        return {"k": k, "n": n, "share": k / n, "ci95_low": low, "ci95_high": high}

    out = {
        "rule": "valid at HMRC AND normalised HMRC name == normalised Companies House name",
        "verified_coverage": rate(len(found), SAMPLE_SIZE),
        "false_positive_rate_among_website_candidates": rate(len(false_pos), len(checked)),
        "candidates_checked": len(checked),
        "candidates_postcode_match": len(postcode_only),
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    for key in ["verified_coverage", "false_positive_rate_among_website_candidates"]:
        r = out[key]
        print(f"{key}: {r['k']}/{r['n']} = {r['share']:.1%}, "
              f"95% Wilson CI [{r['ci95_low']:.1%}, {r['ci95_high']:.1%}]")
    print("postcode matched Companies House for", len(postcode_only), "of", len(checked))


if __name__ == "__main__":
    main()
