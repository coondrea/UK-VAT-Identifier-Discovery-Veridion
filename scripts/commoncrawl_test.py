"""Time-boxed test: does Common Crawl add VAT candidates for the 36 sites we tied to a company?

For each tier 1 / tier 2 site from the 150-company website funnel:
  1. Query the Common Crawl URL index (index.commoncrawl.org) for the newest crawls.
  2. Pick at most MAX_PAGES likely pages (homepage for the footer, contact, terms,
     about, privacy, legal, imprint, PDFs), newest capture first.
  3. Fetch only those WARC records with HTTP range requests from data.commoncrawl.org.
  4. Run the same "VAT" regex + checksum as the live funnel.

Common Crawl has no full-text index: we can only look up URLs, not search for text.
Sequential requests with pauses. Stops itself after TIME_LIMIT_MINUTES.

Usage: python scripts/commoncrawl_test.py
"""

import csv
import gzip
import io
import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

from website_funnel import USER_AGENT, extract_vat_candidates, is_confirmed

INDEX = "https://index.commoncrawl.org/{crawl}-index"
DATA = "https://data.commoncrawl.org/"
CRAWLS = ["CC-MAIN-2026-47", "CC-MAIN-2026-43"]
FALLBACK_CRAWL = "CC-MAIN-2026-39"  # used only if a preferred crawl never answers
LIKELY_WORDS = ["contact", "terms", "about", "privacy", "legal", "imprint", "impressum",
                "policy", "conditions", "company", "footer"]
MAX_PAGES = 10
INDEX_PAUSE = 2.0
DATA_PAUSE = 1.0
RETRIES = 3
TIME_LIMIT_MINUTES = 55

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
stats = {"bytes_index": 0, "bytes_warc": 0, "index_queries": 0, "index_failures": 0,
         "warc_fetches": 0, "warc_failures": 0}


def query_index(crawl, domain):
    """Return (list of capture dicts, ok flag). Retries on 5xx/timeouts."""
    params = {"url": domain, "matchType": "domain", "output": "json", "filter": "status:200"}
    for attempt in range(RETRIES):
        time.sleep(INDEX_PAUSE * (attempt + 1))
        stats["index_queries"] += 1
        try:
            r = session.get(INDEX.format(crawl=crawl), params=params, timeout=90)
        except requests.RequestException:
            continue
        stats["bytes_index"] += len(r.content)
        if r.status_code == 404:  # pywb answers 404 when the domain has no captures
            return [], True
        if r.status_code == 200:
            captures = []
            for line in r.text.splitlines():
                try:
                    captures.append(json.loads(line))
                except json.JSONDecodeError:  # the index sometimes returns a truncated line
                    stats["index_bad_lines"] = stats.get("index_bad_lines", 0) + 1
            return captures, True
    stats["index_failures"] += 1
    return [], False


def score(capture):
    """Lower is better: homepage first, then likely words, then PDFs."""
    path = urlparse(capture["url"]).path.lower()
    if path in ("", "/"):
        return 0
    if any(w in path for w in LIKELY_WORDS):
        return 1
    if path.endswith(".pdf") or capture.get("mime") == "application/pdf":
        return 2
    return None  # not a likely page


def pick_pages(captures):
    """Newest capture per URL, likely pages only, at most MAX_PAGES."""
    newest = {}
    for c in captures:
        if score(c) is None:
            continue
        key = c["url"].split("?")[0].rstrip("/").replace("://www.", "://")
        if key not in newest or c["timestamp"] > newest[key]["timestamp"]:
            newest[key] = c
    return sorted(newest.values(), key=lambda c: (score(c), c["url"]))[:MAX_PAGES]


def fetch_record(capture):
    """Fetch one WARC record by byte range. Return (http headers text, body bytes) or None."""
    start = int(capture["offset"])
    end = start + int(capture["length"]) - 1
    time.sleep(DATA_PAUSE)
    stats["warc_fetches"] += 1
    try:
        r = session.get(DATA + capture["filename"], headers={"Range": f"bytes={start}-{end}"}, timeout=60)
    except requests.RequestException:
        stats["warc_failures"] += 1
        return None
    if r.status_code != 206:
        stats["warc_failures"] += 1
        return None
    stats["bytes_warc"] += len(r.content)
    record = gzip.decompress(r.content)
    # A WARC response record: WARC headers, blank line, HTTP headers, blank line, body.
    _, _, rest = record.partition(b"\r\n\r\n")
    http_headers, _, body = rest.partition(b"\r\n\r\n")
    return http_headers.decode("latin-1"), body


def to_text(http_headers, body, url):
    """Visible text from an HTML page or a PDF."""
    if url.lower().endswith(".pdf") or "application/pdf" in http_headers.lower():
        try:
            reader = PdfReader(io.BytesIO(body))
            return " ".join((page.extract_text() or "") for page in reader.pages)
        except Exception:  # truncated or broken PDFs are common in crawls
            return ""
    if "content-encoding: gzip" in http_headers.lower():
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    soup = BeautifulSoup(body.decode("utf-8", errors="ignore"), "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return " ".join(soup.get_text(" ").split())


def site_domains(result):
    """The guessed domain, plus the host it redirected to if different."""
    domain = result["confirmed_site"] or result["likely_owner_site"]
    hosts = [domain]
    for s in result["sites_responding"]:
        if s["domain"] == domain and s.get("final_url"):
            host = urlparse(s["final_url"]).netloc.lower().removeprefix("www.")
            if host and host not in hosts:
                hosts.append(host)
    return hosts


def main():
    started = time.time()
    with open(os.path.join("evidence", "website_funnel_run_150.json"), encoding="utf-8") as f:
        funnel = json.load(f)["results"]
    with open(os.path.join("data", "sample_companies_150.json"), encoding="utf-8") as f:
        companies = {c["company_number"]: c for c in json.load(f)}
    sites = [r for r in funnel if r["tier"] in ("high_confidence", "likely_owner")]
    print("sites:", len(sites))

    crawls = list(CRAWLS)
    results = []
    # Resume from a partial run (the first run stopped on a malformed index response).
    partial_path = os.path.join("evidence", "commoncrawl_run.json")
    if os.path.exists(partial_path):
        with open(partial_path, encoding="utf-8") as f:
            previous = json.load(f)
        if previous.get("partial"):
            results = previous["results"]
            stats.update(previous["stats"])
            print("resuming after", len(results), "sites")
    done = {x["company_number"] for x in results}
    stopped_early = False
    for r in sites:
        if r["company_number"] in done:
            continue
        if (time.time() - started) / 60 > TIME_LIMIT_MINUTES:
            stopped_early = True
            print("time limit reached, stopping")
            break
        company = companies[r["company_number"]]
        row = {"company_number": r["company_number"], "company_name": r["company_name"],
               "live_tier": r["tier"], "hosts": site_domains(r), "captures_by_crawl": {},
               "index_ok_by_crawl": {}, "pages": [], "cc_candidates": [],
               "live_candidates": [c["vrn"] for c in r["vat_candidates"] + r["likely_owner_candidates"]]}
        captures = []
        for crawl in crawls:
            for host in row["hosts"]:
                found, ok = query_index(crawl, host)
                row["captures_by_crawl"][f"{crawl}:{host}"] = len(found)
                row["index_ok_by_crawl"][f"{crawl}:{host}"] = ok
                captures.extend(found)
        # If the newest crawl never answered for the first site, switch to the fallback.
        if not results and not any(v for k, v in row["index_ok_by_crawl"].items() if k.startswith(CRAWLS[0])):
            print(f"{CRAWLS[0]} not answering; using {FALLBACK_CRAWL} as second crawl")
            crawls = [CRAWLS[1], FALLBACK_CRAWL]
            for host in row["hosts"]:
                found, ok = query_index(FALLBACK_CRAWL, host)
                row["captures_by_crawl"][f"{FALLBACK_CRAWL}:{host}"] = len(found)
                row["index_ok_by_crawl"][f"{FALLBACK_CRAWL}:{host}"] = ok
                captures.extend(found)

        texts = []
        for capture in pick_pages(captures):
            fetched = fetch_record(capture)
            if fetched is None:
                row["pages"].append({"url": capture["url"], "ok": False})
                continue
            text = to_text(fetched[0], fetched[1], capture["url"])
            texts.append(text)
            row["pages"].append({"url": capture["url"], "timestamp": capture["timestamp"],
                                 "ok": True, "chars": len(text)})
        site_text = " ".join(texts)
        row["cc_shows_company_number_or_name_postcode"] = is_confirmed(site_text, company)
        row["cc_candidates"] = extract_vat_candidates(site_text)
        results.append(row)
        print(f"{r['company_number']} {row['hosts']} captures={len(captures)} "
              f"pages={sum(p['ok'] for p in row['pages'])} "
              f"cc={[c['vrn'] for c in row['cc_candidates']]} live={row['live_candidates']}")

        with open(os.path.join("evidence", "commoncrawl_run.json"), "w", encoding="utf-8") as f:
            json.dump({"partial": True, "stats": stats, "results": results}, f)

    in_cc = [x for x in results if sum(x["captures_by_crawl"].values()) > 0]
    all_index_ok = [x for x in results if all(x["index_ok_by_crawl"].values())]
    cc_vrns = {(x["company_number"], c["vrn"]) for x in results for c in x["cc_candidates"]}
    live_vrns = {(x["company_number"], v) for x in results for v in x["live_candidates"]}
    summary = {
        "started_utc": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "minutes": round((time.time() - started) / 60, 1),
        "stopped_early": stopped_early,
        "crawls_used": crawls,
        "sites_planned": len(sites), "sites_processed": len(results),
        "sites_with_all_index_queries_ok": len(all_index_ok),
        "sites_in_cc": len(in_cc),
        "pages_fetched_ok": sum(p["ok"] for x in results for p in x["pages"]),
        "pages_failed": sum(not p["ok"] for x in results for p in x["pages"]),
        "cc_candidates": len(cc_vrns),
        "cc_candidates_checksum_ok": sum(1 for x in results for c in x["cc_candidates"] if c["checksum_ok"]),
        "live_candidates": len(live_vrns),
        "found_by_both": len(cc_vrns & live_vrns),
        "new_in_cc_only": len(cc_vrns - live_vrns),
        "live_only": len(live_vrns - cc_vrns),
        "cc_shows_company_number_or_name_postcode": sum(x["cc_shows_company_number_or_name_postcode"] for x in results),
        "megabytes_downloaded": round((stats["bytes_index"] + stats["bytes_warc"]) / 1e6, 2),
        **stats,
    }
    with open(os.path.join("evidence", "commoncrawl_run.json"), "w", encoding="utf-8") as f:
        json.dump({"partial": False, "summary": summary, "results": results}, f, indent=2)

    new_rows = []
    for x in results:
        for c in x["cc_candidates"]:
            if (x["company_number"], c["vrn"]) not in live_vrns:
                new_rows.append({"company_number": x["company_number"], "company_name": x["company_name"],
                                 "ch_postcode": companies[x["company_number"]]["registered_office_address"].get("postal_code", ""),
                                 "live_tier": x["live_tier"], "vrn": c["vrn"], "kind": c["kind"],
                                 "checksum_ok": c["checksum_ok"], "context": c["context"],
                                 "govuk_result": "", "govuk_name": "", "govuk_postcode": "",
                                 "matches_companies_house": "", "checked_on": ""})
    with open(os.path.join("evidence", "commoncrawl_candidates_to_verify.csv"), "w",
              newline="", encoding="utf-8") as f:
        fields = list(new_rows[0]) if new_rows else ["company_number", "vrn"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(new_rows)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
