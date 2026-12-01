#!/usr/bin/env python3
"""
Collect current NYC charter school job openings into jobs.json.

Reads the public job feeds that Greenhouse and SmartRecruiters offer for each employer,
keeps New York City jobs, pulls out the salary range, and writes one JSON file that the
job search page reads. Uses only the Python standard library.

Usage:  python scrape_jobs.py [output_file]      (default output: jobs.json)

To add an employer, add one line to GREENHOUSE or SMARTRECRUITERS below.
  Greenhouse:      the token is the last part of the board address,
                   for example job-boards.greenhouse.io/ambercharterschools -> "ambercharterschools"
  SmartRecruiters: the company id is the last part of the careers address,
                   for example careers.smartrecruiters.com/UncommonSchools -> "UncommonSchools"
"""
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# (name shown on the page, board token)
GREENHOUSE = [
    ("Success Academy", "successacademycharterschool"),
    ("Democracy Prep", "democracypreppublicschools"),
    ("Achievement First", "achievementfirstnetworksupportcareers"),
    ("Brilla Schools", "brillapubliccharterschools"),
    ("Amber Charter Schools", "ambercharterschools"),
    ("United Charter High Schools", "unitedcharterschools"),
]

# (name shown on the page, company id)
SMARTRECRUITERS = [
    ("Uncommon Schools", "UncommonSchools"),
    ("KIPP", "KIPP"),  # KIPP's national account; only New York City jobs are kept
]

USER_AGENT = "MotivatED-JobBoard/1.0 (+https://www.motivatedtalentsolutions.com)"
PAUSE = 0.15  # seconds between requests, to be polite to the employers' servers


# ----------------------------------------------------------------------------- helpers
def get_json(url, tries=3):
    """GET a URL and return parsed JSON, or None if the page does not exist."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            if attempt == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == tries - 1:
                raise
        time.sleep(2 * (attempt + 1))
    return None


def clean_text(raw):
    """Turn escaped or plain HTML into one line of plain text."""
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


# ----------------------------------------------------------------------------- salary
_MONEY = r"\$\s?([\d,]+(?:\.\d+)?)\s?([kK])?"
RANGE_RE = re.compile(_MONEY + r"\s*(?:-|–|—|to|and)\s*\$?\s?([\d,]+(?:\.\d+)?)\s?([kK])?")
SINGLE_RE = re.compile(r"(?:salary|compensation|pay|rate)\b[^$]{0,60}" + _MONEY, re.I)
HOURLY_RE = re.compile(r"per\s+hour|an\s+hour|/\s*h(?:ou)?r|hourly", re.I)


def _num(text, k):
    value = float(text.replace(",", ""))
    return value * 1000 if k else value


def _format(lo, hi, hourly):
    if hourly:
        fmt = lambda n: f"${n:,.2f}".replace(".00", "")
        suffix = " per hour"
    else:
        fmt = lambda n: f"${n:,.0f}"
        suffix = ""
    text = fmt(lo) if hi is None or hi == lo else f"{fmt(lo)} to {fmt(hi)}"
    annual_low = lo * 2080 if hourly else lo
    return text + suffix, int(round(annual_low))


def find_salary(text):
    """Return (display text, annual minimum) from free text, or (None, None)."""
    if not text:
        return None, None
    keyword = re.compile(r"salary|compensation|pay range|base pay|pay rate|hourly rate", re.I)
    candidates = []
    for m in RANGE_RE.finditer(text):
        lo, hi = _num(m.group(1), m.group(2)), _num(m.group(3), m.group(4))
        if hi < lo:
            continue
        near = text[max(0, m.start() - 120): m.end() + 40]
        hourly = bool(HOURLY_RE.search(near)) and hi < 1000
        if hourly and not (10 <= lo <= 250):
            continue
        if not hourly and not (15000 <= lo <= 1_000_000):
            continue
        score = 1 if keyword.search(near) else 0
        candidates.append((score, m.start(), lo, hi, hourly))
    if candidates:
        candidates.sort(key=lambda c: (-c[0], c[1]))
        _, _, lo, hi, hourly = candidates[0]
        return _format(lo, hi, hourly)
    m = SINGLE_RE.search(text)
    if m:
        value = _num(m.group(1), m.group(2))
        near = text[max(0, m.start()): m.end() + 40]
        hourly = bool(HOURLY_RE.search(near)) and value < 1000
        if (hourly and 10 <= value <= 250) or (not hourly and 15000 <= value <= 1_000_000):
            return _format(value, None, hourly)
    return None, None


def salary_from_ranges(ranges):
    """Greenhouse pay_input_ranges: [{min_cents, max_cents, ...}]."""
    for r in ranges or []:
        lo, hi = (r.get("min_cents") or 0) / 100, (r.get("max_cents") or 0) / 100
        if lo > 0:
            hourly = hi < 1000 and lo < 1000
            return _format(lo, hi if hi >= lo else None, hourly)
    return None, None


# ----------------------------------------------------------------------------- classify
BOROUGH_HINTS = {
    "Bronx": ["bronx", "kingsbridge", "mott haven", "university heights", "fordham", "hunts point"],
    "Brooklyn": ["brooklyn", "bushwick", "crown heights", "east new york", "brownsville",
                 "bed-stuy", "bedford", "flatbush", "williamsburg", "sunset park"],
    "Manhattan": ["manhattan", "harlem", "inwood", "washington heights", "lower east side"],
    "Queens": ["queens", "jamaica", "rockaway", "astoria", "st. albans", "flushing", "long island city"],
    "Staten Island": ["staten island"],
}
NOT_NYC = ["rochester", "buffalo", "albany", "troy", "mount vernon", "newark", "camden", "boston",
           "hartford", "new haven", "bridgeport", "providence", "cranston", "connecticut", "rhode island",
           "massachusetts", "new jersey", ", ct", ", ri", ", nj", ", ma", "washington, dc"]


def boroughs_in(text):
    low = (text or "").lower()
    return [b for b, words in BOROUGH_HINTS.items() if any(w in low for w in words)]


def is_nyc(location):
    low = (location or "").lower()
    if any(bad in low for bad in NOT_NYC) and not boroughs_in(low):
        return False
    if boroughs_in(low):
        return True
    return bool(re.search(r"\bnew york\b|\bnyc\b|, ny\b", low)) and not any(bad in low for bad in NOT_NYC)


def pick_borough(location, title):
    found = boroughs_in(location) or boroughs_in(title)
    return found[0] if len(found) == 1 else "Citywide"


CATEGORY_RULES = [
    ("School leadership", r"principal|\bdean\b|head of school|superintendent|executive director|regional director|school leader"),
    ("Instructional support", r"coach|curriculum|instructional|tutor|interventionist|academic (?:lead|manager|director)"),
    ("Student services", r"counselor|social work|psycholog|school nurse|\bnurse\b|special populations|student (?:support|services)|"
                         r"multilingual|special education coordinator|college (?:counsel|and career)|enrollment|family engagement"),
    ("Teaching", r"teacher|teaching|instructor|educator|paraprofessional|\baide\b|resident|fellow|substitute|\bsetss\b"),
    ("Operations and facilities", r"school operations|operations (?:manager|coordinator|associate|specialist|administrator)|"
                                  r"office manager|custodian|facilities|hvac|building|security|front desk|operations specialist"),
]


def pick_category(title):
    low = title.lower()
    for name, pattern in CATEGORY_RULES:
        if re.search(pattern, low):
            return name
    return "Network and central office"


def pick_work_mode(text):
    low = (text or "").lower()
    if "hybrid" in low:
        return "Hybrid"
    if re.search(r"\bremote\b", low):
        return "Remote"
    if re.search(r"in-person|on-site|onsite", low):
        return "On-site"
    return None


def pick_type(title, body, declared=None):
    if declared:
        return declared
    low = title.lower()
    if re.search(r"part[- ]time", low):
        return "Part-time"
    if re.search(r"intern\b|seasonal|summer|temporary|temp\b", low):
        return "Temporary or seasonal"
    if re.search(r"\bfull[- ]time\b", (body or "").lower()):
        return "Full-time"
    return None


def make_job(job_id, org, title, location, url, body, declared_type, salary):
    text, minimum = salary
    if not text:
        text, minimum = find_salary(body)
    job = {
        "id": job_id,
        "title": title.strip(),
        "org": org,
        "location": location or "New York, NY",
        "borough": pick_borough(location, title),
        "workMode": pick_work_mode(f"{location} {title} {body[:1500]}"),
        "type": pick_type(title, body, declared_type),
        "category": pick_category(title),
        "salary": text,
        "salaryMin": minimum,
        "url": url,
    }
    return {k: v for k, v in job.items() if v not in (None, "")}


# ----------------------------------------------------------------------------- sources
def fetch_greenhouse(org, token):
    base = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
    data = get_json(base + "?content=true")
    if data is None:
        raise RuntimeError(f"board '{token}' not found")
    jobs = []
    for item in data.get("jobs", []):
        location = (item.get("location") or {}).get("name", "")
        if not is_nyc(location):
            continue
        body = clean_text(item.get("content"))
        salary = find_salary(body)
        if not salary[0]:
            time.sleep(PAUSE)
            try:
                detail = get_json(f"{base}/{item['id']}?pay_transparency=true") or {}
                salary = salary_from_ranges(detail.get("pay_input_ranges"))
            except Exception:
                salary = (None, None)
        jobs.append(make_job(f"gh-{token}-{item['id']}", org, item.get("title", ""), location,
                             item.get("absolute_url", ""), body, None, salary))
    return jobs


def fetch_smartrecruiters(org, company):
    base = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"
    jobs, offset = [], 0
    while True:
        data = get_json(f"{base}?limit=100&offset={offset}")
        if data is None:
            raise RuntimeError(f"company '{company}' not found")
        items = data.get("content", [])
        for item in items:
            loc = item.get("location") or {}
            location = ", ".join(p for p in (loc.get("city"), (loc.get("region") or "").upper() or None) if p)
            if not is_nyc(location):
                continue
            time.sleep(PAUSE)
            detail = get_json(f"{base}/{item['id']}") or {}
            sections = ((detail.get("jobAd") or {}).get("sections") or {})
            body = clean_text(" ".join((s or {}).get("text", "") for s in sections.values()))
            declared = (detail.get("typeOfEmployment") or item.get("typeOfEmployment") or {}).get("label")
            url = detail.get("applyUrl") or detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{company}/{item['id']}"
            jobs.append(make_job(f"sr-{company}-{item['id']}", org, item.get("name", ""), location,
                                 url, body, declared, (None, None)))
        offset += len(items)
        if not items or offset >= data.get("totalFound", 0):
            break
        time.sleep(PAUSE)
    return jobs


# ----------------------------------------------------------------------------- main
def main():
    out_path = Path(sys.argv[1] if len(sys.argv) > 1 else "jobs.json")
    previous = []
    if out_path.exists():
        try:
            previous = json.loads(out_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = []

    results, failed = [], []
    sources = [(fetch_greenhouse, n, t) for n, t in GREENHOUSE] + [(fetch_smartrecruiters, n, c) for n, c in SMARTRECRUITERS]
    for fetcher, name, key in sources:
        try:
            found = fetcher(name, key)
            print(f"{name}: {len(found)} New York City jobs")
            results.extend(found)
        except Exception as err:  # keep going; keep this employer's older jobs
            print(f"WARNING {name}: {err}", file=sys.stderr)
            failed.append(name)
            results.extend(j for j in previous if j.get("org") == name)

    seen, unique = set(), []
    for job in results:
        if job["url"] and job["url"] not in seen:
            seen.add(job["url"])
            unique.append(job)

    if not unique:
        print("No jobs collected; leaving the existing file untouched.", file=sys.stderr)
        sys.exit(1)

    unique.sort(key=lambda j: (j["org"], j["title"]))
    out_path.write_text(json.dumps(unique, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    with_salary = sum(1 for j in unique if j.get("salary"))
    print(f"Wrote {len(unique)} jobs ({with_salary} with a salary) to {out_path}")
    if failed:
        print("Kept older listings for: " + ", ".join(failed))


if __name__ == "__main__":
    main()
