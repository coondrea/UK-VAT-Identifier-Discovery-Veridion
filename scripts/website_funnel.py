"""Company websites as a VAT source, measured as a funnel.

For each company in data/sample_companies.json:
  Stage 1  Website discovery. Guess domains from the company name
           (<slug>.co.uk, <slug>.com, <slug>.uk). A site is CONFIRMED as the
           company's only if its pages show the Companies House number, or the
           exact registered name together with the registered postcode.
  Stage 2  VAT extraction. On the pages fetched (homepage + likely pages such as
           contact/terms/privacy), look for numbers just after the word "VAT",
           then run the local UK checksum.
  Stage 3  Verification. HMRC production access is not ready, so every
           candidate is stored as "unverified" and is NOT counted as found.

Politeness: a named User-Agent, robots.txt is respected, and at least 1 second
between requests (requests are sequential, so this also holds per site).
"""

import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from vat_checksum import passes_checksum

USER_AGENT = "VATDiscoveryResearchBot/0.1 (one-off research prototype; low request rate)"
PAUSE_SECONDS = 1.0
TIMEOUT = 15
TLDS = [".co.uk", ".com", ".uk"]
LIKELY_PAGE_WORDS = ["contact", "terms", "privacy", "about", "legal", "imprint", "policy"]
MAX_EXTRA_PAGES = 5
SUFFIXES = ["LIMITED", "LTD", "PLC", "LLP", "L.L.P."]

# Text right after "VAT" (any case), where a VAT number would normally appear.
VAT_CONTEXT_CHARS = 60
# 9 digits (optionally grouped as 3-4-2) plus an optional 3-digit branch, with optional "GB".
VRN_PATTERN = re.compile(r"(?:GB)?\s?(\d{3}\s?\d{4}\s?\d{2}(?:\s?\d{3})?)(?!\d)")
# Government departments (GD) and health authorities (HA) have no checksum.
GD_HA_PATTERN = re.compile(r"GB\s?(GD|HA)\s?(\d{3})(?!\d)")

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
robots_cache = {}


def polite_get(url):
    """GET a URL if robots.txt allows it. Return the Response, or None on any failure."""
    host = urlparse(url).scheme + "://" + urlparse(url).netloc
    if host not in robots_cache:
        robots_cache[host] = load_robots(host)
    parser = robots_cache[host]
    if parser is not None and not parser.can_fetch(USER_AGENT, url):
        print("    blocked by robots.txt:", url)
        return "robots_blocked"
    time.sleep(PAUSE_SECONDS)
    try:
        return session.get(url, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException:
        return None


def load_robots(host):
    """Fetch and parse robots.txt. No robots.txt (or unreachable) means everything is allowed."""
    time.sleep(PAUSE_SECONDS)
    try:
        response = session.get(host + "/robots.txt", timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser


def name_slugs(company_name):
    """'LUCIE'S COFFEE & BAKES LTD' -> ['luciescoffeeandbakes', 'lucies-coffee-and-bakes']."""
    words = company_name.upper().replace("&", " AND ").split()
    while words and words[-1] in SUFFIXES:
        words.pop()
    words = [re.sub(r"[^A-Z0-9]", "", w).lower() for w in words]
    words = [w for w in words if w]
    slugs = ["".join(words)]
    if len(words) > 1:
        slugs.append("-".join(words))
    return slugs


def page_text(response):
    """Visible text of an HTML page, with whitespace collapsed."""
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return " ".join(soup.get_text(" ").split())


def likely_links(response):
    """Same-site links whose URL or text contains a word like 'contact' or 'terms'."""
    soup = BeautifulSoup(response.text, "html.parser")
    site = urlparse(response.url).netloc
    found = []
    for a in soup.find_all("a", href=True):
        url = urljoin(response.url, a["href"]).split("#")[0]
        label = (a["href"] + " " + a.get_text(" ")).lower()
        if urlparse(url).netloc == site and any(w in label for w in LIKELY_PAGE_WORDS):
            if url not in found and url != response.url:
                found.append(url)
    return found[:MAX_EXTRA_PAGES]


def is_confirmed(text, company):
    """True if the text shows the company number, or exact name + postcode."""
    number = company["company_number"]
    digits = number.lstrip("0") if number.isdigit() else number
    # Allow the number with or without leading zeros, e.g. 04668891 or 4668891.
    if re.search(r"(?<![0-9A-Z])0*" + re.escape(digits) + r"(?![0-9])", text.upper()):
        return True
    postcode = company["registered_office_address"].get("postal_code", "").upper()
    name = company["company_name"].upper()
    upper = text.upper()
    return bool(postcode) and name in upper and postcode in upper


def extract_vat_candidates(text):
    """Numbers that appear within VAT_CONTEXT_CHARS after the word 'VAT'."""
    candidates = []
    for match in re.finditer(r"\bVAT\b", text, flags=re.IGNORECASE):
        window = text[match.end(): match.end() + VAT_CONTEXT_CHARS]
        for m in VRN_PATTERN.finditer(window):
            vrn = re.sub(r"\s", "", m.group(1))
            candidates.append({"vrn": vrn, "kind": "standard",
                               "checksum_ok": passes_checksum(vrn), "context": window})
        for m in GD_HA_PATTERN.finditer(window):
            candidates.append({"vrn": "GB" + m.group(1) + m.group(2), "kind": m.group(1),
                               "checksum_ok": None, "context": window})
    # Windows after two nearby "VAT" words can overlap: keep each number once.
    unique = {}
    for c in candidates:
        unique.setdefault(c["vrn"], c)
    return list(unique.values())


def check_company(company):
    """Run stages 1 and 2 for one company. Return a result dict."""
    result = {"company_number": company["company_number"],
              "company_name": company["company_name"],
              "domains_tried": [], "sites_responding": [], "confirmed_site": None,
              "pages_fetched": [], "vat_candidates": [],
              "candidates_on_unconfirmed_sites": []}
    for slug in name_slugs(company["company_name"]):
        for tld in TLDS:
            domain = slug + tld
            result["domains_tried"].append(domain)
            response = polite_get("https://" + domain + "/")
            if response is None or response == "robots_blocked":
                if response == "robots_blocked":
                    result["sites_responding"].append({"domain": domain, "status": "robots_blocked"})
                continue
            result["sites_responding"].append({"domain": domain, "status": response.status_code,
                                               "final_url": response.url})
            if response.status_code != 200:
                continue

            # Fetch the homepage plus a few likely pages, then judge the whole site.
            pages = [(response.url, page_text(response))]
            for url in likely_links(response):
                extra = polite_get(url)
                if extra is not None and extra != "robots_blocked" and extra.status_code == 200:
                    pages.append((url, page_text(extra)))
            site_text = " ".join(text for _, text in pages)
            candidates = extract_vat_candidates(site_text)

            if is_confirmed(site_text, company):
                result["confirmed_site"] = domain
                result["pages_fetched"] = [url for url, _ in pages]
                result["vat_candidates"] = candidates
                return result
            # Keep what an unconfirmed site shows: a candidate here could be another company's VAT.
            for c in candidates:
                c["domain"] = domain
            result["candidates_on_unconfirmed_sites"].extend(candidates)
    return result


def main():
    with open(os.path.join("data", "sample_companies.json"), encoding="utf-8") as f:
        companies = json.load(f)

    results = []
    for company in companies:
        print(company["company_number"], company["company_name"])
        result = check_company(company)
        print("   confirmed site:", result["confirmed_site"],
              "| responding:", [s["domain"] for s in result["sites_responding"]],
              "| VAT candidates:", [c["vrn"] for c in result["vat_candidates"]])
        results.append(result)

    # Funnel counts.
    confirmed = [r for r in results if r["confirmed_site"]]
    responding_only = [r for r in results if not r["confirmed_site"] and
                       any(s["status"] == 200 for s in r["sites_responding"])]
    with_candidate = [r for r in confirmed if r["vat_candidates"]]
    with_valid = [r for r in confirmed if any(c["checksum_ok"] for c in r["vat_candidates"])]
    funnel = {
        "companies": len(results),
        "stage1_no_site_found": len(results) - len(confirmed) - len(responding_only),
        "stage1_site_found_not_confirmed": len(responding_only),
        "stage1_site_confirmed": len(confirmed),
        "stage2_confirmed_with_vat_candidate": len(with_candidate),
        "stage2_confirmed_with_checksum_valid_candidate": len(with_valid),
        "stage3_verified_at_hmrc": "not run (no production access): all candidates unverified",
        "unconfirmed_sites_with_vat_candidate": sum(
            1 for r in results if r["candidates_on_unconfirmed_sites"]),
        "domains_tried": sum(len(r["domains_tried"]) for r in results),
    }
    out = {"run_at_utc": datetime.now(timezone.utc).isoformat(), "user_agent": USER_AGENT,
           "funnel": funnel, "results": results}
    with open(os.path.join("evidence", "website_funnel_run.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("\nFunnel:", json.dumps(funnel, indent=2))


if __name__ == "__main__":
    main()
