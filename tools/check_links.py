#!/usr/bin/env python3
"""Check every source link in data/profiles and record which ones no longer work.

Writes data/link_report.json (read by build.py, which marks broken links on profiles)
and reports/link-report.md (a readable list to fix). Run monthly by the refresh workflow.

A link counts as broken only when the site says the page is gone (404 or 410) or the
address cannot be reached at all. Many sites block automated checks (401, 403, 429),
so those are listed as "blocked" for a person to check by hand, not as broken.
"""
import datetime, glob, json, os, socket, ssl, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SustainabilityDatabaseLinkCheck/1.0; +https://github.com/HAB3X/Sustainability_Database)",
           "Accept": "text/html,application/pdf,*/*"}
TODAY = datetime.date.today().strftime("%-d %B %Y")


def check(url):
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")  # encode spaces and other unsafe characters
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, headers=HEADERS, method=method)
            with urllib.request.urlopen(req, timeout=25) as r:
                return "ok", r.status
        except urllib.error.HTTPError as err:
            if err.code in (404, 410):
                if method == "HEAD":
                    continue  # some servers answer HEAD wrongly; confirm with GET
                return "broken", err.code
            if err.code in (401, 403, 405, 429, 451, 999) or err.code >= 500:
                if method == "HEAD":
                    continue
                return "blocked", err.code
            return "ok", err.code
        except (urllib.error.URLError, socket.timeout, ssl.SSLError, ConnectionError, ValueError, OSError) as err:
            if method == "HEAD":
                continue
            reason = getattr(err, "reason", err)
            if isinstance(reason, socket.gaierror):
                return "broken", "address not found"
            return "blocked", str(reason)[:80]
    return "blocked", "no answer"


def main():
    used = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "profiles", "*.json"))):
        p = json.load(open(path, encoding="utf-8"))
        for r in p.get("references") or []:
            if r.get("url"):
                used.setdefault(r["url"], []).append(p["slug"])
    old_path = os.path.join(ROOT, "data", "link_report.json")
    try:
        old = json.load(open(old_path, encoding="utf-8")).get("links", {})
    except (OSError, ValueError):
        old = {}

    # Links a person has confirmed by hand (data/link_overrides.json). Trusted for a year, then checked again.
    try:
        overrides = json.load(open(os.path.join(ROOT, "data", "link_overrides.json"), encoding="utf-8"))
    except (OSError, ValueError):
        overrides = {}

    def confirmed(url):
        o = overrides.get(url)
        if not o:
            return False
        try:
            when = datetime.datetime.strptime(o["checked"], "%d %B %Y").date()
        except (KeyError, ValueError):
            return False
        return (datetime.date.today() - when).days <= 365

    urls = sorted(used)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(check, urls))
    links = {}
    for url, (state, code) in zip(urls, results):
        prev = old.get(url, {})
        entry = {"state": state, "code": code, "checked": TODAY, "profiles": used[url]}
        # Only call a link broken after two checks in a row, so a brief outage does not flag it.
        if state in ("broken", "blocked") and confirmed(url):
            entry["state"] = "confirmed"
        elif state == "broken" and prev.get("state") not in ("broken", "broken-once"):
            entry["state"] = "broken-once"
        links[url] = entry
    report = {"checked": TODAY, "links": links}
    with open(old_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    groups = {"broken": [], "broken-once": [], "blocked": [], "confirmed": []}
    for url, x in links.items():
        if x["state"] in groups:
            groups[x["state"]].append((url, x))
    lines = [f"# Source link check, {TODAY}", "",
             f"Checked {len(links)} links used in {len({s for v in used.values() for s in v})} profiles.", ""]
    for key, title in (("broken", "Broken (replace these)"), ("broken-once", "Failed once (will be marked broken if it fails again next month)"),
                       ("blocked", "Blocked automated checking (open by hand to confirm, then add to data/link_overrides.json)"),
                       ("confirmed", "Confirmed by hand in the last year")):
        lines += [f"## {title}", ""]
        lines += [f"- {u} ({x['code']}) in {', '.join(x['profiles'])}" for u, x in groups[key]] or ["None."]
        lines.append("")
    with open(os.path.join(ROOT, "reports", "link-report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"{len(links)} links: {len(groups['broken'])} broken, {len(groups['broken-once'])} failed once, {len(groups['blocked'])} blocked, {len(groups['confirmed'])} confirmed by hand.")


if __name__ == "__main__":
    sys.exit(main())
