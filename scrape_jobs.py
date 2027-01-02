#!/usr/bin/env python3
"""
Collect current NYC charter school job openings into jobs.json.

Reads the public job feeds that Greenhouse, SmartRecruiters, Lever, Workable, Ashby, Breezy and Pinpoint offer for each employer,
keeps New York City jobs, pulls out the salary range, and writes one JSON file that the
job search page reads. Uses only the Python standard library.

Usage:  python scrape_jobs.py [output_file]      (default output: jobs.json)

To add an employer, add one line to GREENHOUSE, SMARTRECRUITERS, LEVER or WORKABLE below.
  Greenhouse:      the token is the last part of the board address,
                   for example job-boards.greenhouse.io/ambercharterschools -> "ambercharterschools"
  SmartRecruiters: the company id is the last part of the careers address,
                   for example careers.smartrecruiters.com/UncommonSchools -> "UncommonSchools"
  Lever:           the name is the last part of the board address,
                   for example jobs.lever.co/classicalcharterschools -> "classicalcharterschools"
  Workable:        the name is the last part of the board address,
                   for example apply.workable.com/explore-schools-1 -> "explore-schools-1"
"""
import html
import json
from html import unescape as html_unescape
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Each line is one employer. The name is what the page shows as the company.
# (name shown on the page, board token)
GREENHOUSE = [
    ("Newsela", "newsela"),
    ("Amira Learning", "amiralearning"),
    ("2U", "2u"),
    ("BrainPOP", "brainpop"),
    ("IXL Learning", "ixllearning"),
    ("Seesaw", "seesaw"),
    ("Guild", "guild"),
    ("Clever", "clever"),
    ("Merit America", "meritamerica"),
    ("Jobs for the Future", "jobsforthefuture"),
    ("Chan Zuckerberg Initiative", "chanzuckerberginitiative"),
    ("Building Excellent Schools", "besfellowship"),
    ("Building Excellent Schools", "bescareers"),
    ("EdReports", "edreports"),
    ("Edmentum", "edmentum"),
    ("LINQ", "emslinqinc"),
    ("EdReports", "edreports2"),
    ("Bold Charter School", "boldcharterschool"),
    # Education nonprofits that hire remotely (found through K12 Jobs Blast, December 2026)
    ("CodePath", "codepath"),
    ("Transcend", "transcendeducation"),
    ("Equitable Facilities Fund", "eqfund"),          # Pahara Institute posts on the same board
    ("The AI Education Project", "aiedu"),
    ("Kokua Education", "careersatkokua"),
    ("Bezos Academy", "day1academies"),
    # New York City charter networks
    ("Success Academy", "successacademycharterschool"),
    ("Democracy Prep", "democracypreppublicschools"),
    ("Achievement First", "achievementfirstnetworksupportcareers"),
    ("Achievement First", "achievementfirst"),
    ("Brilla Schools", "brillapubliccharterschools"),
    ("Amber Charter Schools", "ambercharterschools"),
    ("United Charter High Schools", "unitedcharterschools"),
    ("Coney Island Prep", "coneyislandprep"),
    ("Great Oaks Charter Schools", "gonyc"),
    ("Hebrew Public", "hebrewpublic"),
    ("School in the Square", "schoolinthesquare"),
    ("Harlem Village Academies", "harlemvillageacademies"),
    ("Zeta Charter Schools", "zetacharterschools"),
    ("College Track", "collegetrack"),
    ("Forte Preparatory Academy", "fortepreparatoryacademy"),
    ("EdReports", "edreports"),
    ("Saga Education", "sagaeducation"),
    ("National Alliance for Public Charter Schools", "nationalallianceforpubliccharterschools"),
    ("Charter School Growth Fund", "charterschoolgrowthfund"),
    ("American Institutes for Research", "americaninstitutesforresearch"),
    ("Teach For All", "teachforall"),
    ("ZERO TO THREE", "zerotothree"),
    ("Manhattan Charter School", "manhattancharterschool"),
    ("New Heights Academy", "newheights"),
    ("Pharos Academy", "pharosacademy"),
    # Charter networks in other states
    ("Brooke Charter Schools", "brookecharterschools"),
    ("DC Prep", "dcprep"),
    ("Alpha Public Schools", "alphapublicschools"),
    ("Constellation Schools", "constellationschools"),
    ("Springfield Prep", "springfieldprep"),
    # Education nonprofits
    ("SEO (Sponsors for Educational Opportunity)", "sponsorsforeducationalopportunity"),
    ("Leading Educators", "leadingeducators"),
    ("BEAM (Bridge to Enter Advanced Mathematics)", "beam"),
    ("DonorsChoose", "donorschoose"),
    ("Khan Academy", "khanacademy"),
    ("Code.org", "codeorg"),
    ("Teaching Lab", "teachinglab"),
    ("Great Minds", "greatminds"),
    ("Relay Graduate School of Education", "relaygraduateschoolofeducation"),
]

# (name shown on the page, company id)
SMARTRECRUITERS = [
    ("Uncommon Schools", "UncommonSchools"),
    ("KIPP", "KIPP"),  # KIPP's national account, covering many regions
    ("UP Education Network", "upeducation"),
    ("Urban Teachers", "urbanteachers"),
    ("Kindle Education Public Charter School", "kindleeducationpubliccharterschool"),
    ("The Anchor School", "theanchorschool"),
]

# (name shown on the page, board name)
LEVER = [
    ("Edpuzzle", "edpuzzle"),
    ("Zum", "ridezum"),
    ("BRICK Networks", "bricknetworks"),
    ("Classical Charter Schools", "classicalcharterschools"),
    ("DREAM Charter Schools", "wearedream"),
    ("Rocketship Public Schools", "rocketship"),
    ("Equitas Academy", "equitasacademy"),
    ("Mastery Charter Schools", "masterycharter"),
    ("High Tech High", "hightechhigh"),
    ("KIPP SoCal Public Schools", "kippsocal"),
    ("Freedom Preparatory Academy", "freedomprep"),
    ("Girls Who Code", "girlswhocode"),
    ("iMentor", "imentor"),
    ("Blue Engine", "blueengine"),
]

# (name shown on the page, board name, optional pattern: keep only jobs whose title or department match)
WORKABLE = [
    ("Excellence Community Schools", "excellence-community-schools", None),
    ("Braven", "braven", None),
    ("Tutored by Teachers", "tutoredbyteachers", None),
    ("Explore Schools", "explore-schools-1", None),
    ("Education First Consulting", "education-first-consulting", None),
    ("UnboundEd", "unbounded", None),
    # Harlem Children's Zone also runs non-school programs; keep only the Promise Academy charter school jobs
    ("Harlem Children's Zone", "harlem-childrens-zone", r"promise academy|\bPA\b"),
]

# (name shown on the page, board name)
# Workday: (organization, host, tenant, site)
WORKDAY = [
    ("City Year", "cityyear.wd5.myworkdayjobs.com", "cityyear", "CityYear"),
    ("Teach For America", "teachforamerica.wd1.myworkdayjobs.com", "teachforamerica", "TFA_Careers"),
    ("TNTP", "tntp.wd5.myworkdayjobs.com", "tntp", "TNTP"),
    ("Impact Public Schools", "impactps.wd501.myworkdayjobs.com", "impactps", "Impact_Public_Schools_External_Careers"),
    ("Meeting Street Schools", "beemok.wd5.myworkdayjobs.com", "beemok", "Meeting_Street_Schools_"),
    ("Green Dot Public Schools", "greendotca.wd5.myworkdayjobs.com", "greendotca", "CA"),
    ("DSST Public Schools", "dsstpublicschools.wd503.myworkdayjobs.com", "dsstpublicschools", "DSST_Careers"),
    ("Year Up", "yearup.wd503.myworkdayjobs.com", "yearup", "YearUp"),
]

# AppliTrack job pages (a common school-HR system): (organization, account name)
APPLITRACK = [("Uplift Education", "uplifteducation")]

# Taleo Business Edition career pages: (organization, search results address)
TALEO_TBE = [("Bridgespan", "https://phh.tbe.taleo.net/phh01/ats/careers/v2/searchResults?org=THEBRIDG12&cws=40")]

# Rippling job boards (ats.rippling.com/<account>/jobs): (organization, account name)
# ADP WorkforceNow career centers: (organization, career center id)
ADP = [
    ("Bridgeprep Academy", "c0201fdc-34ad-44a1-b0a5-6bd2e603ac46"),
    ("Regeneration Schools", "4589d170-2c77-4900-a412-0838247991ac"),
    ("The Education Trust", "9e2312b5-b5bd-498a-975d-1e1c12aead82"),
    ("Teach Plus", "d33f3f31-743f-48fe-bcc9-d83c20f00331"),
    ("Bottom Line", "fd18affd-ef15-4d26-8c18-759e9ab8eb3d"),
]

# ClearCompany career sites: (organization, site id from the careers page address)
CLEARCOMPANY = [
    ("The Aspen Institute", "35b429f9-984c-7071-2cc8-5374d8082ba1"),
    ("Ednovate", "6e17a1e4-3500-1842-c1b4-d5f63a974ba4"),
    ("Summit Public Schools", "fb1105a9-3a0c-0ca9-d681-e00ad5b48e4d"),
]

# Paylocity recruiting pages: (organization, listing id, name as it appears in the address)
PAYLOCITY = [
    ("Communities In Schools", "e9449d81-50a9-476a-8b96-132ed175e455", "Communities-in-Schools"),
    ("Gestalt Community Schools", "9b40ccb9-5f57-4341-84cf-14bcbb3c4d1d", "Gestalt-Community-Schools"),
    ("New Classrooms Innovation Partners", "d088d2c3-b575-4e9c-9fc0-ac042bb85b28", "New-Classrooms-Innovation-Partners-Inc"),
]

# ApplicantPro career sites: (organization, subdomain, site id)
ICIMS = []   # (organization, iCIMS host); reader kept, hosts did not resolve from the runner (Dec 2026)
APPLICANTPRO = [
    ("College Possible", "collegepossiblelt", 152),
]

# Trakstar Hire sites: (organization, subdomain). JobScore sites: (organization, company slug)
TRAKSTAR = [("Collegiate Academies", "collegiateacademies")]
JOBSCORE = [("Lighthouse Community Public Schools", "lighthousecharter")]

# TTC Portals career sites: (organization, base address)
TTC = [
    ("Noble Schools", "https://nobleschoolscareers.ttcportals.com"),
]

PAYCOM = [
    ("Cesar Chavez Public Charter Schools", "629CA5B29D373B6AB205D2A8D20E1EDD"),
    ("DC Scholars Public Charter School", "641A694D21A3D8192A4D6B7FE6D9A447"),
    ("Reading Partners", "C6E509DA25AF86C245FEA97ACA0FC120"),
    ("Waterford.org", "331B479E8FD113A8751AEE3AC103ABFD"),
    ("National Math and Science Initiative", "AAB9947AA0D6C7C3BCDA1F6FF5007EF8"),
    ("82nd Street Academics", "DC5D6C3D6B9D5CBAD7710A23916EE6F4"),
    ("Youth Guidance", "11A87B40FB96A463EEF10E545B19C34D"),
    ("Lifelong Learning Administration Corp (Desert Sands)", "28EEAE70F323F96283236F3727E65FEC"),
    ("LEARN Charter School Network", "47A296C9FCD8315BBB806D7763FB6D90"),
    ("Education Success Foundation", "0F0ED144A1BF977F5C16B6B744330C72"),
    ("Ursuline Academy of New Orleans", "0ECCF5A9D97782DDE40E172B6DC2C753"),
    ("ARC After School and Experiential Education", "1B36404CE0D67BE691FA3114FD6133DD"),
    ("InspireNOLA Charter Schools", "7D42032A19A307EC89659C2292D3CEFF"),
    ("Fortune Schools", "62C3B9BC903692B08751275037F9E7FB"),
    ("American Reading Company", "E93CCC6D454104319EA9B7C781FF657C"),
]

RIPPLING = [
    ("Digital Promise", "digital-promise"),
    ("iEducate", "ieducate"),
    ("Afton Partners", "aftonpartners"),
    ("Acceleration Academies", "acceleration-academies"),
    ("STEM School Highlands Ranch", "stem-school-highlands-ranch"),
    ("Thrive Scholars", "thrive-scholars-jobs"),
    ("LEARN LA", "learnla-careers"),
    ("The Learning Lamp", "tllignitejobs"),
    ("Ocean Discovery Institute", "ocean-discovery-institute"),
    ("Choice Schools Associates", "choice-schools-associates"),
    ("Benton Harbor Charter School Academy", "bentonharborcharterschoolacademy"),
    ("New Branches Charter Academy", "newbranchescharteracademy"),
    ("Creative Montessori Academy", "creativemontessoriacademy"),
    ("Battle Creek Montessori Academy", "battlecreekmontessoriacademy"),
    ("Macomb Montessori Academy", "macombmontessoriacademy"),
    ("Four Corners Montessori Academy", "fourcornersmontessoriacademy"),
    ("Bradford Academy", "bradfordacademy"),
    ("West Michigan Academy of Environmental Science", "westmichiganacademyofenvironmentalscience"),
    ("Founders Grove Classical Academy", "foundersgroveclassicalacademy"),
    ("Livingston Classical Academy", "livingstonclassicalacademy"),
    ("Ivywood Classical Academy", "ivywoodclassicalacademy"),
    ("Muskegon Montessori Academy for Environmental Change", "muskegonmontessoriacademyforenvironmentalchange"),
]

# JazzHR career pages (<name>.applytojob.com): (organization, account name)
JAZZHR = [("Instruction Partners", "instructionpartners"),
          ("Achievement Network (ANet)", "theachievementnetwork"),
          ("National Summer School Initiative", "nationalsummerschoolinitiativeinc"),
          ("KIPP Colorado Public Schools", "kippcolorado"),
          ("Rocky Mountain Prep", "rockymountainprep"),
          ("Phalen Leadership Academies", "phalenleadershipacademies"),
          ("FirstLine Schools", "firstlineschools"),
          ("Tulsa Honor Academy", "tulsahonoracademy"),
          ("Education Resource Strategies", "educationresourcestrategies")]

# Talemetry/Jobvite career sites that list jobs in plain web pages: (organization, site address)
TALEMETRY = [
    ("YES Prep Public Schools", "https://careers.yesprep.org"),
]

# Jobvite career sites: (organization, company slug, list page under jobs.jobvite.com/<slug>/)
JOBVITE = [("Excel Academy", "excel", "jobs"),
           ("Valor Collegiate Academies", "valorcollegiate", "jobs"),
           ("IDEA Public Schools", "ideapublicschools-english", "jobs"),
           ("Aspire Public Schools", "aspirepublicschools", "jobs/alljobs")]

# EdJoin employer portals (California school jobs): (organization, edjoin district id)
EDJOIN = [("Alliance College-Ready Public Schools", 2878), ("Green Dot Public Schools", 2704), ("Summit Public Schools", 9725)]

ASHBY = [("Primer", "primer"), ("Playlab", "Playlab"), ("ClassDojo", "classdojo"), ("Amplify", "amplify"), ("Kiddom", "kiddom"), ("Instructure", "instructure"), ("Kahoot", "kahoot"), ("Outschool", "outschool")]
RECRUITEE = [("Camelback Ventures", "camelbackventures")]   # (organization, company subdomain)
BREEZY = [("KaiPod Learning", "kaipod-learning"), ("Reach Out and Read", "reach-out-and-read"), ("Committee for Children", "committee-for-children"), ("Edops", "edops"), ("Fort Worth STEAM Academy", "fort-worth-steam-academy"), ("ILO Group", "ilo-group"), ("Propel America", "propelamerica"), ("Surge Institute", "surge-institute")]      # (organization, company subdomain)
BAMBOOHR = [("Brooklyn Laboratory Charter School", "brooklynlaboratoryschool"),
            ("First Book", "firstbook"), ("Generation Hope", "generationhope")]    # (organization, company subdomain)
PINPOINT = [("CommonLit", "commonlit")]   # (organization, company subdomain)

# Some networks list a school name instead of a city. These give the state for such jobs.
DEFAULT_STATE = {
    "Meeting Street Schools": "South Carolina",
    "iEducate": "Texas", "Choice Schools Associates": "Michigan", "LEARN LA": "California",
    "Uplift Education": "Texas", "Impact Public Schools": "Washington",
    "Bold Charter School": "New York", "Aspire Public Schools": "California",
    "Constellation Schools": "Ohio", "Harlem Village Academies": "New York",
    "Brooke Charter Schools": "Massachusetts", "Springfield Prep": "Massachusetts", "DC Prep": "District of Columbia",
    "Alpha Public Schools": "California", "Zeta Charter Schools": "New York", "Coney Island Prep": "New York", "IDEA Public Schools": "Texas", "YES Prep Public Schools": "Texas", "Manhattan Charter School": "New York", "New Heights Academy": "New York", "Pharos Academy": "New York",
    "School in the Square": "New York", "Great Oaks Charter Schools": "New York", "DREAM Charter Schools": "New York",
    "Explore Schools": "New York", "Amber Charter Schools": "New York", "Harlem Children's Zone": "New York", "Classical Charter Schools": "New York",
}

USER_AGENT = "MotivatED-JobBoard/1.0 (+https://www.motivatedtalentsolutions.com)"
# Some career sites (IDEA, YES Prep) refuse requests that do not look like a normal web browser.
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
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
    text = fmt(lo) if hi is None or hi == lo else f"{fmt(lo)}-{fmt(hi)}"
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
STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
# Places that only name a city or area map to a state here (most common education hubs)
PLACE_HINTS = {
    "New York": ["brooklyn", "bronx", "manhattan", "harlem", "queens", "staten island", "nyc", "new york city", "albany & troy"],
    "District of Columbia": ["washington, dc", "washington dc", "washington d.c"],
    "California": ["los angeles", "oakland", "san francisco", "san jose", "sacramento", "san diego", "bay area"],
    "Illinois": ["chicago"], "Texas": ["houston", "dallas", "san antonio", "austin", "fort worth"],
    "Massachusetts": ["boston"], "Pennsylvania": ["philadelphia", "pittsburgh"], "Georgia": ["atlanta"],
    "Tennessee": ["nashville", "memphis"], "Louisiana": ["new orleans"], "Colorado": ["denver"],
    "Minnesota": ["twin cities", "minneapolis", "st. paul"], "Arizona": ["phoenix", "scottsdale"], "Maryland": ["baltimore"],
    "Michigan": ["detroit"], "Ohio": ["cleveland", "columbus", "cincinnati"], "Indiana": ["indianapolis"],
    "Missouri": ["st. louis", "saint louis", "kansas city"], "North Carolina": ["charlotte", "raleigh"],
    "Florida": ["miami", "orlando", "jacksonville", "tampa"], "Washington": ["seattle"], "Oregon": ["portland, or"],
    "Nevada": ["las vegas"], "Wisconsin": ["milwaukee"], "Rhode Island": ["providence"],
    "Connecticut": ["new haven"],
}
# Regions that cover several states: a job here shows under every one of them
REGION_HINTS = {
    "northeast": ["Connecticut", "Maine", "Massachusetts", "New Hampshire", "New Jersey", "New York", "Pennsylvania", "Rhode Island", "Vermont"],
}
NOT_US = ["spain", "madrid", "barcelona", "canada", "toronto", "vancouver", "united kingdom", "london", "england",
          "ireland", "india", "mexico", "belgium", "germany", "france", "netherlands", "australia", "brazil",
          "melbourne", "sydney", "auckland", "wellington", "waikato", "geelong", "bairnsdale", "new south wales", "new zealand", "philippines", "nigeria", "kenya", "south africa", "singapore", "colombia", "argentina", "china", "japan", "mumbai", "delhi", "bangalore", "bengaluru", "hyderabad", "chennai", "dhaka", "lagos", "nairobi", "johannesburg", "manila", "jakarta", "queensland", "brisbane", "whanganui", "manawatu", "canterbury", "bay of plenty", "christchurch", "tauranga", "fortitude valley", "southport", "mooloolaba", "mooloolabah", "gold coast", "perth", "adelaide", "victoria, australia", "tasmania"]
_STATE_NAMES = sorted(STATES.values(), key=len, reverse=True)


def states_in(text):
    """Return the US states named in a location, in order of appearance (no duplicates)."""
    raw = re.sub(r"Washington Heights", "", text or "", flags=re.I)
    low = raw.lower()
    found = []
    for name in _STATE_NAMES:
        for m in re.finditer(r"\b" + re.escape(name.lower()) + r"\b", low):
            # 'Washington' alone is more often the city or DC; 'New York' inside a state list still counts
            found.append((m.start(), name))
    for m in re.finditer(r"(?:,|\s)\s*([A-Z]{2})\b(?!\.)", raw):
        if m.group(1) in STATES:
            found.append((m.start(1), STATES[m.group(1)]))
    for state, words in PLACE_HINTS.items():
        for w in words:
            i = low.find(w)
            if i >= 0:
                found.append((i, state))
    for region, region_states in REGION_HINTS.items():
        i = low.find(region)
        if i >= 0:
            found.extend((i, name) for name in region_states)
    out = []
    for _, name in sorted(found):
        if name not in out:
            out.append(name)
    if "District of Columbia" in out and "Washington" in out and "washington, dc" in low.replace(".", ""):
        out.remove("Washington")
    return out


def us_ok(location):
    """Keep US jobs and jobs with no clear place; drop jobs that name another country."""
    low = (location or "").lower()
    if re.search(r"queensland|brisbane|whanganui|manawatu|christchurch|tauranga|bay of plenty|fortitude valley|mooloolaba|tasmania|new zealand|australia", low):
        return False
    if states_in(location):
        return True
    return not any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in NOT_US)


CATEGORY_RULES = [
    ("School leadership", r"principal|\bdean\b|head of school|superintendent|executive director|regional director|school leader|chief"),
    ("Teaching", r"teacher|teaching|instructor|educator|paraprofessional|\baide\b|resident|fellow|substitute|\bsetss\b|faculty|lecturer"),
    ("Instructional support", r"coach|curriculum|instructional|tutor|interventionist|academic (?:lead|manager|director)|learning (?:specialist|designer)|content|"
                              r"(?:professional|staff|teacher|educator|leadership|talent) development|learning and development"),
    ("Student and family services", r"counselor|social work|psycholog|school nurse|\bnurse\b|special populations|student (?:support|services|success)|"
                                    r"multilingual|special education|college (?:counsel|and career|access)|enrollment|family|community engagement|advis[eo]r|mentor|case manag"),
    ("Operations and facilities", r"operations|office manager|custodian|facilities|hvac|building|security|front desk|logistics|procurement|administrative|executive assistant"),
    ("Development and communications", r"development|fundrais|donor|advancement|communications|marketing|brand|social media|grants|philanthrop|partnership"),
    ("Technology and data", r"engineer|developer|software|\bdata\b|analyst|analytics|\bit\b|technolog|product (?:manager|designer)|designer|\bux\b"),
    ("Talent and HR", r"recruit|talent|human resources|\bhr\b|people (?:operations|partner|ops)|payroll|benefits"),
    ("Finance and legal", r"finance|financial|accountant|accounting|controller|budget|legal|counsel\b|compliance|audit|treasur"),
]


def pick_category(title):
    low = title.lower()
    # "Professional Development" means training, not fundraising.
    low = re.sub(r"(?:professional|staff|teacher|educator|leadership|talent|workforce|economic) development", "instructional training", low)
    for name, pattern in CATEGORY_RULES:
        if re.search(pattern, low):
            return name
    return "Program and administration"


def pick_work_mode(location, title, body, flag_remote=None):
    """Return exactly one of 'Remote', 'Hybrid' or 'On-site'."""
    head = f"{location or ''} {title or ''}".lower()
    text = (body or "")[:2500].lower()
    if re.search(r"\bhybrid\b", head):
        return "Hybrid"
    if flag_remote or re.search(r"\bremote\b|\banywhere\b|work from home|virtual\b", head):
        return "Remote"
    if re.search(r"\bhybrid\b", text):
        return "Hybrid"
    if re.search(r"(?:fully|100%|completely|this is a|position is|role is|opportunity is)\s+(?:a\s+)?remote|remote[- ](?:position|role|opportunity|work)", text):
        return "Remote"
    return "On-site"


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


SUMMARY_MARKER = re.compile(
    r"(?:about the (?:role|opportunity|position|job)|position overview|role overview|job summary|"
    r"the role|your impact|overview)\s*:?\s*", re.I)


def make_summary(body):
    """A short teaser taken from the start of the role description, or None."""
    m = SUMMARY_MARKER.search(body or "")
    if not m:
        return None
    chunk = body[m.end(): m.end() + 450]
    out = ""
    for sentence in re.split(r"(?<=[.!?])\s+", chunk):
        if len(out) + len(sentence) + 1 > 200:
            break
        out = (out + " " + sentence).strip()
    if len(out) < 40 or not out[0].isupper():
        return None
    return out


# ----------------------------------------------------------------------------- place tidying
_NY = "NY"
CITY_STATE = {
    "new york": "New York, NY", "new york city": "New York, NY", "nyc": "New York, NY", "bronx": "Bronx, NY",
    "brooklyn": "Brooklyn, NY", "manhattan": "Manhattan, NY", "queens": "Queens, NY", "staten island": "Staten Island, NY",
    "harlem": "Harlem, NY", "albany": "Albany, NY", "troy": "Troy, NY", "new haven": "New Haven, CT",
    "los angeles": "Los Angeles, CA", "central los angeles": "Los Angeles, CA", "oakland": "Oakland, CA",
    "san francisco": "San Francisco, CA", "san jose": "San Jose, CA", "sacramento": "Sacramento, CA",
    "san diego": "San Diego, CA", "dallas": "Dallas, TX", "houston": "Houston, TX", "austin": "Austin, TX",
    "san antonio": "San Antonio, TX", "fort worth": "Fort Worth, TX", "seattle": "Seattle, WA", "chicago": "Chicago, IL",
    "boston": "Boston, MA", "philadelphia": "Philadelphia, PA", "pittsburgh": "Pittsburgh, PA", "atlanta": "Atlanta, GA",
    "nashville": "Nashville, TN", "memphis": "Memphis, TN", "new orleans": "New Orleans, LA", "denver": "Denver, CO",
    "baltimore": "Baltimore, MD", "detroit": "Detroit, MI", "cleveland": "Cleveland, OH", "parma": "Parma, OH",
    "elyria": "Elyria, OH", "columbus": "Columbus, OH", "cincinnati": "Cincinnati, OH", "indianapolis": "Indianapolis, IN",
    "miami": "Miami, FL", "miami-dade": "Miami-Dade, FL", "washington dc": "Washington, DC", "washington, dc": "Washington, DC",
    "washington d.c.": "Washington, DC", "washington, d.c.": "Washington, DC", "district of columbia, washington dc": "Washington, DC",
    "montgomery": "Montgomery, AL", "birmingham": "Birmingham, AL", "spartanburg": "Spartanburg, SC", "charleston": "Charleston, SC",
    "prince george's county": "Prince George's County, MD", "twin cities": "Twin Cities, MN", "providence": "Providence, RI",
}
# Employers that work in one area: used when the posting names only a school or nothing at all
ORG_PLACE = {
    "uplift education": "Dallas-Fort Worth, TX", "success academy": "New York, NY", "amber charter": "New York, NY",
    "harlem village": "New York, NY", "brooke charter": "Boston, MA", "impact public schools": "Puget Sound, WA",
    "dc scholars": "Washington, DC", "inspirenola": "New Orleans, LA", "firstline": "New Orleans, LA",
    "fortune school": "Sacramento, CA", "meeting street": "South Carolina", "constellation": "Ohio",
}
_BY_NAME = {n.lower(): n for n in STATES.values()}
_REMOTE_RE = re.compile(r"\bremote\b|home office|^flexible|anywhere|all regions|^national$|^multiple$", re.I)


def _place(part):
    """Return a tidy 'City, ST' (or a full state name) for one place, or None if it can't be read."""
    p = re.sub(r"\s*\((?:or within|address coming)[^)]*\)", "", part.strip(), flags=re.I)
    p = re.sub(r"\s+Office$", "", p).strip()
    p = re.sub(r",?\s*(United States|USA)$", "", p).strip(" ,")
    low = p.lower()
    if not p or low in ("n/a", "n/a, n/a"):
        return None
    m = re.fullmatch(r"US-([A-Z]{2})-(.+)", p)
    if m and m.group(1) in STATES:
        return f"{m.group(2)}, {m.group(1)}"
    m = re.fullmatch(r"([A-Z]{2}) - (.+)", p)
    if m and m.group(1) in STATES:
        rest = re.sub(r"\s*\(Region\)$", "", m.group(2)).strip()
        return rest if rest.lower() in _BY_NAME else f"{rest}, {m.group(1)}"
    m = re.fullmatch(r"(.+?),\s*([A-Za-z ]+)", p)
    if m and m.group(2).strip().lower() in _BY_NAME and not re.search(r",\s*[A-Z]{2}$", p):
        st = next(ab for ab, nm in STATES.items() if nm.lower() == m.group(2).strip().lower())
        return f"{m.group(1).strip()}, {st}"
    if low in CITY_STATE:
        return CITY_STATE[low]
    if low in _BY_NAME:
        return _BY_NAME[low]
    if p in STATES:
        return STATES[p]
    if " - " in p:
        bits = [b.strip().lower() for b in p.split(" - ")]
        for b in bits:
            if b in CITY_STATE:
                return CITY_STATE[b]
    return None


def normalize_place(loc, org=""):
    """Turn messy locations (bare cities, full state names, 'US-IL-Chicago', school names) into 'City, ST'."""
    loc = (loc or "").strip()
    if re.search(r",\s*[A-Z]{2}\b", loc):
        return re.sub(r"\s*\(Address coming soon!?\)", "", loc)
    if re.fullmatch(r"(?i)(US-)?remote(\s*[-/,]\s*(USA?|N/A|home office))?|home office|remote \(us\)", loc):
        return "Remote"
    if _REMOTE_RE.search(loc) and not re.search(r"[;|&]", loc):
        return "Remote" if re.search(r"\bremote\b", loc, re.I) and not re.search(r"\(United States\)", loc) and len(loc) < 40 and not re.search(r"[A-Z]{2}-|\d", loc) and not re.search(r"\bremote\s*-\s*\w", loc, re.I) and not re.search(r"\(", loc) and not re.search(r"[;|]", loc) else loc
    if re.search(r"queensland|new zealand|australia|whanganui", loc, re.I):
        return loc
    parts = [x for x in re.split(r"\s*(?:\||;|&)\s*", loc) if x]
    out = []
    for x in parts:
        if re.search(r"\bremote\b", x, re.I):
            t = "Remote"
        else:
            t = _place(x)
        if t and t not in out:
            out.append(t)
    states = {t.rsplit(", ", 1)[-1] for t in out if ", " in t}
    out = [t for t in out if not (t.lower() in _BY_NAME and any(t == STATES.get(s) for s in states))]
    if out and all(t == "Remote" or t in _BY_NAME.values() or re.search(r",\s*[A-Z]{2}$", t) for t in out):
        return "; ".join(out)
    low = (org or "").lower()
    for key, place in ORG_PLACE.items():
        if key in low:
            return place
    if loc.lower() in ("us", "united states", "united states.", "n/a, n/a", "new city, country", "remote, n/a"):
        return "United States"
    return loc


_ABBR_BY_NAME = {name.lower(): ab for ab, name in STATES.items()}
_KEEP_CAPS = {"USA", "US", "NYC", "DC", "NJ", "NY"}


_STREET_RE = re.compile(
    r"(?:\b[A-Z][A-Z0-9]{1,6}\s+)?\(?\d{1,6}\s+(?:[A-Za-z0-9.'-]+\s+){0,4}?"
    r"(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Place|Pl|Parkway|Pkwy|Lane|Ln|Way|Court|Ct)\.?,?\s+"
)


def clean_location(loc):
    """Drop zip codes that follow a state, and fix ALL-CAPS place names ('Boston, MASSACHUSETTS' -> 'Boston, MA')."""
    if not loc:
        return loc
    out = re.sub(r"\b([A-Z]{2})[,\s]+\d{5}(?:-\d{4})?\b", r"\1", loc)
    out = re.sub(r"(?i)\b(" + "|".join(re.escape(n) for n in _STATE_NAMES) + r")[,\s]+\d{5}(?:-\d{4})?\b", r"\1", out)
    out = _STREET_RE.sub("", out)
    if out.count(")") > out.count("("):
        out = out.replace(")", "", 1) if "(" not in out else out
    parts = []
    pieces = out.split(",")
    for i, p in enumerate(pieces):
        core = p.strip()
        if i == len(pieces) - 1 and i > 0 and core.lower() in _ABBR_BY_NAME:
            core = _ABBR_BY_NAME[core.lower()]
        elif core.isupper() and len(core) > 2 and core not in _KEEP_CAPS and re.fullmatch(r"[A-Z .'\-]+", core):
            core = core.title()
        parts.append(core)
    return re.sub(r"\s{2,}", " ", ", ".join(parts)).strip(" ,")


def make_job(job_id, org, title, location, url, body, declared_type, salary, remote=None):
    text, minimum = salary
    if not text:
        text, minimum = find_salary(body)
    states = states_in(location)
    if not states and org in DEFAULT_STATE and not remote and not re.search(r"\b(?:remote|anywhere)\b", (location or "").lower()):
        states = [DEFAULT_STATE[org]]
    job = {
        "id": job_id,
        "title": title.strip(),
        "org": org,
        "location": (location or "").strip() or ("Remote" if remote else "United States"),
        "states": states or (["Remote"] if remote or re.search(r"\b(?:remote|anywhere)\b", (location or "").lower()) else ["Multiple or unspecified"]),
        "workMode": pick_work_mode(location, title, body, remote),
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
        if not us_ok(location):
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
            if not us_ok(location):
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


def fetch_lever(org, site):
    data = get_json(f"https://api.lever.co/v0/postings/{site}?mode=json")
    if data is None:
        raise RuntimeError(f"board '{site}' not found")
    jobs = []
    for item in data:
        cats = item.get("categories") or {}
        location = cats.get("location") or ""
        if not us_ok(location):
            continue
        body = clean_text(item.get("descriptionPlain") or item.get("description"))
        extra = " ".join(clean_text(l.get("content")) for l in (item.get("lists") or []))
        rng = item.get("salaryRange") or {}
        salary = (None, None)
        if rng.get("min") and rng.get("max"):
            hourly = "hour" in str(rng.get("interval", "")).lower()
            salary = (_format(float(rng["min"]), float(rng["max"]), hourly), float(rng["min"]))
        if not salary[0]:
            salary = find_salary(f"{body} {extra} {clean_text(item.get('additionalPlain'))}")
        jobs.append(make_job(f"lv-{site}-{item['id']}", org, item.get("text", ""), location,
                             item.get("hostedUrl", ""), body, cats.get("commitment"), salary,
                             remote=(item.get("workplaceType") == "remote")))
    return jobs


def fetch_workable(org, account, only=None):
    data = get_json(f"https://apply.workable.com/api/v1/widget/accounts/{account}?details=true")
    if data is None:
        raise RuntimeError(f"board '{account}' not found")
    keep = re.compile(only, re.I) if only else None
    jobs = []
    for item in data.get("jobs", []):
        title = item.get("title", "")
        if keep and not keep.search(f"{title} {item.get('department') or ''}"):
            continue
        if "future hiring" in f"{title} {item.get('department') or ''}".lower():
            continue  # placeholder postings, not real openings
        location = ", ".join(p for p in (item.get("city"), item.get("state")) if p)
        if not us_ok(location):
            continue
        body = clean_text(item.get("description"))
        jobs.append(make_job(f"wk-{account}-{item.get('shortcode') or item.get('code')}", org, title, location,
                             item.get("url") or item.get("shortlink", ""), body, item.get("employment_type"),
                             (None, None), remote=bool(item.get("telecommuting"))))
    return jobs


_WD_LOCKS = {}
_WD_GUARD = threading.Lock()


def fetch_workday(org, host, tenant, site):
    """Workday rate-limits by server family (wd1, wd5, ...), so one employer per family is read at a time."""
    family = host.split(".")[1] if host.count(".") >= 2 else host
    with _WD_GUARD:
        lock = _WD_LOCKS.setdefault(family, threading.Lock())
    with lock:
        return _fetch_workday(org, host, tenant, site)


def _fetch_workday(org, host, tenant, site):
    base = f"https://{host}/wday/cxs/{tenant}/{site}"
    jobs, offset, total = [], 0, None
    while total is None or offset < total:
        body = json.dumps({"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""}).encode()
        req = urllib.request.Request(base + "/jobs", data=body, headers={
            "User-Agent": USER_AGENT, "Accept": "application/json", "Content-Type": "application/json"})
        for wait in (0, 10, 25, 50, 90):  # Workday answers 429 when it is busy; wait and try again
            time.sleep(wait)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    page = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as err:
                if err.code != 429 or wait == 90:
                    raise
        total = page.get("total", 0) if total is None else total
        items = page.get("jobPostings", [])
        if not items:
            break
        for item in items:
            path = item.get("externalPath", "")
            location = item.get("locationsText", "")
            if not path or not us_ok(location):
                continue
            info = {}
            try:
                info = (get_json(base + path) or {}).get("jobPostingInfo", {})
            except Exception:
                pass  # the list alone is enough to show the job
            time.sleep(PAUSE)
            text = clean_text(info.get("jobDescription"))
            place = info.get("location") or location
            if re.search(r"^\d+ locations?$", place or "", re.I):
                place = info.get("location") or ""
            remote = "remote" in str(info.get("remoteType", "")).lower() or "remote" in (location or "").lower()
            jobs.append(make_job(f"wd-{tenant}-{path.rsplit('_', 1)[-1]}", org, item.get("title", ""), place,
                                 f"https://{host}/{site}{path}", text, info.get("timeType"), (None, None), remote=remote))
        offset += len(items)
        time.sleep(PAUSE)
    return jobs


def fetch_talemetry(org, site):
    """Read a Talemetry career site (used by IDEA and YES Prep) from its public search pages."""
    jobs, page, total = [], 1, None
    while page <= 80:
        req = urllib.request.Request(f"{site}/search/jobs?page={page}", headers=BROWSER_HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            html = resp.read().decode("utf-8", "replace")
        if total is None:
            m = re.search(r"of\s+(\d+)\s+result", html)
            total = int(m.group(1)) if m else 0
        chunks = html.split("jobs-section__item")[1:]
        if not chunks:
            break
        for chunk in chunks:
            link = re.search(r'<a[^>]+href="([^"]*/jobs/\d+[^"]*)"[^>]*>(.*?)</a>', chunk, re.S)
            if not link:
                continue
            url = html_unescape(link.group(1))
            title = html_unescape(re.sub(r"<[^>]+>", "", link.group(2))).strip()
            text = html_unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", chunk.split("</a>", 1)[-1]))).strip()
            city = re.search(r"City:\s*(.*?)(?:\s+(?:School Year|Date Posted|Campus|Location|Employment)\b|$)", text)
            loc = re.search(r"Location:\s*(.*?)(?:\s+(?:City|School Year|Date Posted|Campus)\b|$)", text)
            location = (city.group(1) if city else loc.group(1) if loc else "").replace(", United States", "").strip()
            if not us_ok(location):
                continue
            job_id = re.search(r"/jobs/(\d+)", url).group(1)
            jobs.append(make_job(f"tm-{org}-{job_id}", org, title, location, url, "", None, (None, None)))
        if total and len(jobs) >= total:
            break
        page += 1
        time.sleep(PAUSE)
    return jobs


def fetch_jobvite(org, slug, page="jobs"):
    """Read a Jobvite career page (jobs.jobvite.com/<slug>/jobs), which lists every opening in one table."""
    req = urllib.request.Request(f"https://jobs.jobvite.com/{slug}/{page}", headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    jobs, seen = [], set()
    for m in re.finditer(r'jv-job-list-name[^>]*>\s*<a[^>]+href="([^"]+/job/([A-Za-z0-9]+))[^"]*"[^>]*>(.*?)</a>.*?jv-job-list-location[^>]*>(.*?)</td>', html, re.S):
        path, job_id, title, location = m.groups()
        if job_id in seen:
            continue
        seen.add(job_id)
        title = html_unescape(re.sub(r"<[^>]+>", "", title)).strip()
        location = html_unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", location))).strip()
        if not title or not us_ok(location):
            continue
        jobs.append(make_job(f"jv-{slug}-{job_id}", org, title, location, f"https://jobs.jobvite.com{path}", "", None, (None, None)))
    if not jobs:
        raise RuntimeError("no jobs found on Jobvite page (blocked or layout changed)")
    return jobs


def fetch_edjoin(org, district_id):
    """Read an employer's EdJoin job portal through the same JSON list the portal page uses."""
    jobs, page = [], 1
    while page <= 20:
        url = f"https://www.edjoin.org/Home/LoadJobsPortalList?rows=100&page={page}&catID=0&districtID={district_id}"
        req = urllib.request.Request(url, headers={**BROWSER_HEADERS, "X-Requested-With": "XMLHttpRequest", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        for d in data.get("data") or []:
            title = (d.get("positionTitle") or "").strip()
            if not title:
                continue
            nums = []
            for key in ("PayRangeFrom", "PayRangeTo", "SingleRate"):
                m = re.sub(r"[^\d.]", "", str(d.get(key) or ""))
                nums.append(float(m) if m else None)
            lo, hi, single = nums
            lo = lo or single
            hi = hi or None
            period = (d.get("PayRangeDropdown") or d.get("SingleRateDropdown") or "").lower()
            salary = (None, None)
            if lo:
                mult = {"annually": 1, "monthly": 12, "bi-weekly": 26, "biweekly": 26, "weekly": 52}.get(period)
                if "hour" in period:
                    salary = _format(lo, hi, True)
                elif mult:
                    # Some employers pick the wrong pay period; a yearly-sized number is treated as yearly.
                    if lo * mult > 400000 and 20000 <= lo <= 400000:
                        mult = 1
                    if lo * mult <= 400000:
                        salary = _format(lo * mult, hi * mult if hi else None, False)
            city = (d.get("city") or "").strip()
            location = f"{city}, California" if city else "California"
            kind = (d.get("FullTimePartTime") or "").strip() or None
            jobs.append(make_job(f"ej-{d['postingID']}", org, title, location,
                                 f"https://www.edjoin.org/Home/JobPosting/{d['postingID']}", d.get("JobSummary") or "", kind, salary))
        if page >= int(data.get("totalPages") or 1):
            break
        page += 1
        time.sleep(PAUSE)
    return jobs


def fetch_applitrack(org, account):
    """Read an AppliTrack job page. The list comes as a small script of document.write() calls."""
    req = urllib.request.Request(f"https://www.applitrack.com/{account}/onlineapp/jobpostings/Output.asp?all=1", headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8", "replace")
    html = "".join(m.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")
                   for m in re.findall(r"document\.write\('((?:[^'\\]|\\.)*)'\)", raw))
    jobs = []
    for chunk in re.split(r"class=[\"']?postingsList", html)[1:]:
        chunk = re.sub(r"<script.*?</script>", " ", chunk, flags=re.S | re.I)
        title = re.search(r"class=[\"']?title[\"']?[^>]*>(.*?)</", chunk, re.S)
        job_id = re.search(r"JobID:\s*(\d+)", re.sub(r"<[^>]+>", " ", chunk))
        if not title or not job_id:
            continue
        text = html_unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", chunk))).strip()
        title = html_unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip()
        kind = re.search(r"Position Type:\s*(.*?)\s*Date Posted:", text)
        loc = re.search(r"Location:\s*(.*?)\s*(?:Date Available:|Additional Information:|$)", text)
        body = text.split("Additional Information:", 1)[-1]
        body = re.sub(r"^\s*Show/Hide\s*", "", body)
        jid = job_id.group(1)
        url = (f"https://www.applitrack.com/{account}/onlineapp/default.aspx?AppliTrackJobId={jid}"
               "&AppliTrackLayoutMode=detail&AppliTrackViewPosting=1")
        jobs.append(make_job(f"at-{account}-{jid}", org, title, loc.group(1).strip() if loc else "", url,
                             body[:6000], None, find_salary(body)))
    if not jobs:
        raise RuntimeError("no postings found on AppliTrack page")
    return jobs


def fetch_jazzhr(org, account):
    """Read a JazzHR career page (<account>.applytojob.com/apply)."""
    req = urllib.request.Request(f"https://{account}.applytojob.com/apply", headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    jobs, seen = [], set()
    pattern = r"""<h\d[^>]*list-group-item-heading[^>]*>\s*<a[^>]+href=["']([^"']*/apply/([A-Za-z0-9]+)[^"']*)["'][^>]*>(.*?)</a>\s*</h\d>\s*<ul[^>]*>(.*?)</ul>"""
    for m in re.finditer(pattern, html, re.S):
        url, job_id, title, info = m.groups()
        if job_id in seen:
            continue
        seen.add(job_id)
        title = html_unescape(re.sub(r"<[^>]+>", "", title)).strip()
        items = [html_unescape(re.sub(r"<[^>]+>", "", li)).strip() for li in re.findall(r"<li[^>]*>(.*?)</li>", info, re.S)]
        items = [re.sub(r"\s+", " ", i) for i in items if i.strip()]
        location = items[0] if items else ""
        rest = " ".join(items).lower()
        kind = next((i for i in items[1:] if re.search(r"full.?time|part.?time|contract|temporary|intern", i, re.I)), None)
        remote = "remote" in rest or "remote" in title.lower()
        if not title or not us_ok(location):
            continue
        url = html_unescape(url)
        if url.startswith("/"):
            url = f"https://{account}.applytojob.com{url}"
        jobs.append(make_job(f"jz-{account}-{job_id}", org, title, location, url, "", kind, (None, None), remote=remote))
    if not jobs:
        raise RuntimeError("no jobs found on JazzHR page")
    return jobs


def fetch_onegoal(org):
    """Read OneGoal's open positions page; each link is 'Title - Place' and leads to the full posting."""
    req = urllib.request.Request("https://www.onegoal.org/join-us/careers/open_positions/", headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    jobs, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="(https://www\.onegoal\.org/position/([^/"]+)/?)"[^>]*>(.*?)</a>', html, re.S):
        url, slug, label = m.groups()
        if slug in seen:
            continue
        seen.add(slug)
        label = re.sub(r"\s+", " ", html_unescape(re.sub(r"<[^>]+>", "", label))).strip()
        title, _, place = label.partition(" \u2013 ")
        title, place = title.strip(), place.strip()
        body = ""
        try:
            req = urllib.request.Request(url, headers=BROWSER_HEADERS)
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = clean_text(resp.read().decode("utf-8", "replace"))
        except Exception:
            pass  # the list alone is enough to show the job
        time.sleep(PAUSE)
        jobs.append(make_job(f"og-{slug}", org, title or label, place, url, body, None, find_salary(body),
                             remote=True if place.lower() == "national" else None))
    if not jobs:
        raise RuntimeError("no positions found on OneGoal page")
    return jobs


def fetch_taleo_tbe(org, url):
    """Read a Taleo Business Edition career page, which lists every opening in the page itself."""
    req = urllib.request.Request(url, headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    base = url.split("/searchResults")[0]
    org_code = re.search(r"org=([^&]+)", url).group(1)
    jobs, seen = [], set()
    pattern = r'head-title"?[^>]*>\s*<a[^>]+href="([^"]*rid=(\d+)[^"]*)"[^>]*>(.*?)</a>\s*</h\d>\s*<div[^>]*>(.*?)</div>'
    for m in re.finditer(pattern, html, re.S):
        link, rid, title, place = m.groups()
        if rid in seen:
            continue
        seen.add(rid)
        title = html_unescape(re.sub(r"<[^>]+>", "", title)).strip()
        place = re.sub(r"\s+", " ", html_unescape(re.sub(r"<[^>]+>", " ", place))).strip()
        if not title or not us_ok(place):
            continue
        if re.search(r"hybrid or remote within US|remote", place, re.I) and not states_in(place):
            place = "Remote"
        jobs.append(make_job(f"tbe-{org_code}-{rid}", org, title, place, html_unescape(link), "", None, (None, None),
                             remote=True if place == "Remote" else None))
    if not jobs:
        raise RuntimeError("no jobs found on Taleo page")
    return jobs


def fetch_rippling(org, account):
    """Read a Rippling job board through its public board API (a list, then one call per job for details)."""
    base = f"https://api.rippling.com/platform/api/ats/v1/board/{account}/jobs"
    listing = get_json(base)
    if listing is None:
        raise RuntimeError(f"board '{account}' not found")
    jobs = []
    for item in listing:
        job_id = item.get("uuid")
        if not job_id:
            continue
        loc = item.get("workLocation") or {}
        location = loc.get("label") or loc.get("id") or ""
        if not us_ok(location):
            continue
        detail = {}
        try:
            detail = get_json(f"{base}/{job_id}") or {}
        except Exception:
            pass  # the list alone is enough to show the job
        time.sleep(PAUSE)
        desc = detail.get("description") or {}
        text = clean_text(" ".join(str(v) for v in desc.values()) if isinstance(desc, dict) else str(desc))
        salary = (None, None)
        for pay in detail.get("payRangeDetails") or []:
            lo, hi = pay.get("rangeStart"), pay.get("rangeEnd")
            freq = str(pay.get("frequency") or "").upper()
            if not lo:
                continue
            lo, hi = float(lo), float(hi) if hi and float(hi) > float(lo) else None
            mult = {"HOUR": None, "YEAR": 1, "ANNUAL": 1, "MONTH": 12, "WEEK": 52, "BIWEEKLY": 26}.get(freq, 1)
            if freq == "HOUR":
                salary = _format(lo, hi, True)
            elif lo * mult <= 400000:
                salary = _format(lo * mult, hi * mult if hi else None, False)
            if salary[0]:
                break
        if not salary[0]:
            salary = find_salary(text)
        kind = (detail.get("employmentType") or {}).get("id") if isinstance(detail.get("employmentType"), dict) else None
        jobs.append(make_job(f"rp-{account}-{job_id}", org, item.get("name", ""), location,
                             item.get("url") or f"https://ats.rippling.com/{account}/jobs/{job_id}", text, kind, salary,
                             remote=True if re.match(r"\s*remote", location, re.I) else None))
    return jobs


def fetch_paycom(org, portal):
    """Read a Paycom career portal: the page embeds a session token, which the portal's own API accepts."""
    page = f"https://www.paycomonline.net/v4/ats/web.php/portal/{portal}/career-page"
    req = urllib.request.Request(page, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    m = re.search(r'"sessionJWT":"([^"]+)"', html)
    if not m:
        raise RuntimeError("no session token on the Paycom page")
    hdr = {"User-Agent": USER_AGENT, "Authorization": m.group(1), "Accept": "application/json",
           "Content-Type": "application/json", "Portal-Host-Referrer": page, "Locale": "en-US"}
    api = "https://portal-applicant-tracking.us-cent.paycomonline.net/api/ats/"

    def call(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(api + path, data=data, headers=hdr, method="POST" if body is not None else "GET")
        with urllib.request.urlopen(r, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    jobs = []
    for item in call("job-posting-previews/search", {"skip": 0, "take": 200}).get("jobPostingPreviews", []):
        jid = item.get("jobId")
        if not jid:
            continue
        try:
            d = call(f"job-postings/{jid}").get("jobPosting") or {}
        except Exception:
            d = {}
        time.sleep(PAUSE)
        location = d.get("location") or item.get("locations") or ""
        if location and not us_ok(location):
            continue
        text = clean_text(d.get("description") or item.get("description") or "")
        salary = find_salary(d.get("salaryRange") or "")
        if not salary[0]:
            salary = find_salary(text)
        remote = True if re.search(r"remote", f"{d.get('remoteType','')} {location}", re.I) else None
        kind = d.get("positionType") or None
        jobs.append(make_job(f"pc-{portal[:8]}-{jid}", org, d.get("jobTitle") or item.get("jobTitle", ""), location,
                             f"https://www.paycomonline.net/v4/ats/web.php/portal/{portal}/jobs/{jid}", text, kind, salary,
                             remote=remote))
    return jobs


def fetch_adp(org, cid):
    """Read an ADP WorkforceNow career center through its public requisitions feed."""
    api = ("https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"
           f"?cid={cid}&ccId=19000101_000001&lang=en_US&locale=en_US&%24top=200")
    data = get_json(api)
    if data is None:
        raise RuntimeError(f"career center '{cid}' not found")
    jobs = []
    for item in data.get("jobRequisitions", []):
        cf = item.get("customFieldGroup") or {}
        fields = {}
        for grp in ("codeFields", "stringFields"):
            for f in cf.get(grp) or []:
                fields[(f.get("nameCode") or {}).get("codeValue")] = f.get("codeValue") if grp == "codeFields" else f.get("stringValue")
        ext = fields.get("ExternalJobID") or item.get("itemID")
        loc = (item.get("requisitionLocations") or [{}])[0]
        addr = loc.get("address") or {}
        state = (addr.get("countrySubdivisionLevel1") or {}).get("codeValue") or ""
        location = ", ".join(p for p in (addr.get("cityName"), state) if p) or (loc.get("nameCode") or {}).get("shortName", "")
        if location and not us_ok(location):
            continue
        pay = item.get("payGradeRange") or {}
        lo = (pay.get("minimumRate") or {}).get("amountValue")
        hi = (pay.get("maximumRate") or {}).get("amountValue")
        salary = (None, None)
        if lo:
            hourly = fields.get("SalaryType") in ("HR", "HOUR", "H")
            salary = _format(float(lo), float(hi) if hi and float(hi) > float(lo) else None, hourly)
        else:
            salary = find_salary(str(fields.get("SalaryRange") or ""))
        title = item.get("requisitionTitle", "")
        url = (f"https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid={cid}"
               f"&ccId=19000101_000001&jobId={ext}&lang=en_US")
        jobs.append(make_job(f"adp-{cid[:8]}-{ext}", org, title.title() if title.isupper() else title, location, url, "",
                             (item.get("workLevelCode") or {}).get("shortName"), salary,
                             remote=True if re.search(r"remote|virtual", f"{title} {location}", re.I) else None))
    return jobs


def fetch_clearcompany(org, site_id):
    """Read a ClearCompany career site through its public careers API."""
    jobs, page = [], 0
    while True:
        data = get_json(f"https://careers-api.clearcompany.com/v1/{site_id}?pageIndex={page}&pageSize=100")
        if data is None:
            raise RuntimeError(f"site '{site_id}' not found")
        items = data.get("results") or []
        for item in items:
            locs = item.get("locations") or []
            parts = []
            for l in locs[:3]:
                place = ", ".join(p for p in (l.get("city"), l.get("subdivision")) if p)
                if place and place not in parts:
                    parts.append(place)
            location = " / ".join(parts) or item.get("location") or ""
            if locs and not any((l.get("country") or "US") in ("US", "USA") for l in locs):
                continue
            if location and not us_ok(location):
                continue
            text = clean_text(item.get("description") or "")
            url = item.get("applyLink") or f"https://apply.clearcompany.com/jobs/{item.get('id')}"
            jobs.append(make_job(f"cc-{site_id[:8]}-{item.get('id')}", org, item.get("positionTitle", ""), location, url,
                                 text, None, find_salary(text),
                                 remote=True if re.search(r"remote", location, re.I) else None))
        if not items or (page + 1) * 100 >= (data.get("totalCount") or 0):
            break
        page += 1
    return jobs


def fetch_paylocity(org, guid, name):
    """Read a Paylocity recruiting page: the job list is embedded in the page, and each job has a detail page."""
    base = "https://recruiting.paylocity.com"
    req = urllib.request.Request(f"{base}/Recruiting/Jobs/All/{guid}/{name}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8", "replace")
    i = html.find("window.pageData")
    if i < 0:
        raise RuntimeError("no job data on the Paylocity page")
    start = html.index("{", i)
    obj, _ = json.JSONDecoder().raw_decode(html[start:])
    jobs = []
    for item in obj.get("Jobs") or []:
        jid = item.get("JobId")
        title = item.get("JobTitle") or ""
        if not jid or PLACEHOLDER_RE.search(title):
            continue
        loc = item.get("JobLocation") or {}
        location = ", ".join(p for p in (loc.get("City"), loc.get("State")) if p) or item.get("LocationName") or ""
        if location and not us_ok(location):
            continue
        url = f"{base}/recruiting/jobs/Details/{jid}/{name}"
        text = ""
        try:
            dreq = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(dreq, timeout=30) as resp:
                text = clean_text(resp.read().decode("utf-8", "replace"))
        except Exception:
            pass  # the list alone is enough to show the job
        time.sleep(PAUSE)
        jobs.append(make_job(f"pl-{guid[:8]}-{jid}", org, title, location, url, text, None, find_salary(text),
                             remote=True if item.get("IsRemote") else None))
    return jobs


def _get_text(url, tries=3):
    """Fetch a page as text; returns None on a 404."""
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            if attempt == tries - 1:
                raise
        except Exception:
            if attempt == tries - 1:
                raise
        time.sleep(2 * (attempt + 1))
    return None


def fetch_applicantpro(org, sub, site_id):
    """Read an ApplicantPro (iSolved) career site through its public jobs API."""
    base = f"https://{sub}.applicantpro.com"
    data = get_json(f"{base}/core/jobs/{site_id}?getParams=%7B%7D")
    if data is None:
        raise RuntimeError(f"site '{sub}' not found")
    jobs = []
    for item in (data.get("data") or {}).get("jobs") or []:
        title = item.get("title") or ""
        if not title or PLACEHOLDER_RE.search(title):
            continue
        city, st = item.get("city") or "", item.get("abbreviation") or ""
        location = ", ".join(p for p in (city, st) if p)
        if item.get("iso3") not in (None, "", "USA"):
            continue
        if location and not us_ok(location):
            continue
        url = item.get("jobUrl") or f"{base}/jobs/{item.get('id')}"
        text = ""
        try:
            page = _get_text(url)
            if page:
                text = clean_text(page)
        except Exception:
            pass
        time.sleep(PAUSE)
        salary = None
        lo = (item.get("minSalary") or "").replace(",", "")
        hi = (item.get("maxSalary") or "").replace(",", "")
        try:
            if lo and item.get("payType") == "Salary":
                lov = float(lo)
                hiv = float(hi) if hi else lov
                salary = _format(lov, hiv, False)
        except ValueError:
            salary = None
        wp = (item.get("workplaceType") or "").lower()
        jobs.append(make_job(f"ap-{item.get('siteId', site_id)}-{item.get('id')}", org, title, location, url, text,
                             item.get("employmentType"), salary or find_salary(text),
                             remote=True if "remote" in wp else None))
    return jobs


def fetch_icims(org, host):
    """Read an iCIMS career site: paged server-rendered search, then each job's detail page (JSON-LD when present)."""
    ids, order = {}, []
    for pr in range(0, 40):
        page = _get_text(f"https://{host}/jobs/search?ss=1&in_iframe=1&pr={pr}")
        if page is None:
            if pr == 0:
                raise RuntimeError(f"site '{host}' not found")
            break
        new = 0
        for m in re.finditer(r'href="(?:https?://[^"/]+)?/jobs/(\d+)/([^"/?]*)/job', page):
            if m.group(1) not in ids:
                ids[m.group(1)] = m.group(2)
                order.append(m.group(1))
                new += 1
        if not new:
            break
        time.sleep(PAUSE)
    if not order:
        raise RuntimeError("no jobs found")
    jobs = []
    for jid in order:
        slug = ids[jid]
        url = f"https://{host}/jobs/{jid}/{slug}/job"
        try:
            page = _get_text(url + "?in_iframe=1")
        except Exception:
            page = None
        time.sleep(PAUSE)
        if not page:
            continue
        ld = {}
        for blob in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
            try:
                cand = json.loads(blob, strict=False)
            except ValueError:
                continue
            if isinstance(cand, list):
                cand = next((c for c in cand if isinstance(c, dict) and c.get("title")), {})
            if isinstance(cand, dict) and cand.get("title"):
                ld = cand
                break
        title = html_unescape(ld.get("title") or "").strip()
        if not title:
            h = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S | re.I)
            title = clean_text(h.group(1)) if h else slug.replace("-", " ").title()
        if not title or PLACEHOLDER_RE.search(title):
            continue
        location = ""
        loc = ld.get("jobLocation")
        if isinstance(loc, list):
            loc = loc[0] if loc else None
        if isinstance(loc, dict):
            addr = loc.get("address") or {}
            if isinstance(addr, dict):
                location = ", ".join(p for p in (addr.get("addressLocality"), addr.get("addressRegion")) if p)
        if not location:
            m = re.search(r'\bUS-([A-Z]{2})-([A-Za-z .\'-]+)', page)
            if m:
                location = f"{m.group(2).strip()}, {m.group(1)}"
        if not location:
            m = re.search(r'Location\s*:\s*(?:<[^>]+>\s*)*([A-Za-z .\'-]+,\s*[A-Z]{2})\b', page)
            if m:
                location = m.group(1).strip()
        if location and not us_ok(location):
            continue
        body = ld.get("description") or page
        text = clean_text(body)
        jobs.append(make_job(f"icims-{host.split('.')[0]}-{jid}", org, title, location, url, text,
                             ld.get("employmentType") if isinstance(ld.get("employmentType"), str) else None,
                             find_salary(text)))
    return jobs


def fetch_ttc(org, base):
    """Read a TTC Portals career site: server-rendered search pages plus a detail page per job."""
    seen, jobs = set(), []
    slug = re.sub(r"\W+", "", org)[:8].lower()
    for page in range(1, 12):
        html = _get_text(f"{base}/search/jobs?page={page}")
        if not html:
            break
        links = [m for m in re.findall(r'href="((?:https?://[^"/]+)?/jobs/(\d+)-[^"]*)"', html)]
        fresh = [(u, i) for u, i in links if i not in seen]
        if not fresh:
            break
        for u, i in fresh:
            seen.add(i)
            url = u if u.startswith("http") else base + u
            detail = _get_text(url) or ""
            time.sleep(PAUSE)
            m = re.search(r"<title>([^<]*)</title>", detail)
            raw = html_unescape(m.group(1)).strip() if m else ""
            title, _, place = raw.partition(" in ")
            parts = [p.strip() for p in place.split(",")]
            location = ", ".join(parts[:2]) if len(parts) >= 2 else ""
            if not title or PLACEHOLDER_RE.search(title):
                continue
            if location and not us_ok(location):
                continue
            text = clean_text(detail)
            jobs.append(make_job(f"ttc-{slug}-{i}", org, title, location, url, text, None, find_salary(text)))
    return jobs


def fetch_trakstar(org, sub):
    """Read a Trakstar Hire career site: server-rendered list, one detail page per job."""
    base = f"https://{sub}.hire.trakstar.com"
    html = _get_text(base + "/")
    if html is None:
        raise RuntimeError(f"site '{sub}' not found")
    jobs, seen = [], set()
    for block in re.split(r'(?=<div class="js-card list-item)', html)[1:]:
        m = re.search(r'data-href="(/jobs/([^/"]+)/?)"', block)
        if not m or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        t = re.search(r'<h3[^>]*>(.*?)</h3>', block, re.S)
        title = html_unescape(re.sub(r"<[^>]+>", " ", t.group(1))).strip() if t else ""
        title = re.sub(r"\s+", " ", title)
        city = re.search(r'meta-job-location-city[^>]*>\s*([^<]*?)\s*<', block)
        state = re.search(r'meta-job-location-state[^>]*>\s*([^<]*?)\s*<', block)
        location = ", ".join(html_unescape(x.group(1)).strip() for x in (city, state) if x and x.group(1).strip())
        if not location:
            loc = re.search(r'js-job-list-opening-loc[^>]*(?:data-original-)?title="([^"]*)"', block)
            location = html_unescape(loc.group(1)).strip() if loc else ""
            location = re.sub(r",?\s*United States\s*$", "", location).strip()
        if not title or PLACEHOLDER_RE.search(title):
            continue
        if location and not us_ok(location):
            continue
        url = base + m.group(1)
        detail = _get_text(url) or ""
        time.sleep(PAUSE)
        text = clean_text(detail)
        jobs.append(make_job(f"trakstar-{sub}-{m.group(2)}", org, title, location, url, text, None, find_salary(text)))
    return jobs


def fetch_jobscore(org, slug):
    """Read a JobScore careers site through its public Atom feed."""
    xml = _get_text(f"https://careers.jobscore.com/jobs/{slug}/feed.atom")
    if xml is None:
        raise RuntimeError(f"feed '{slug}' not found")
    jobs = []
    for entry in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
        def tag(name):
            m = re.search(rf"<{name}[^>]*>(.*?)</{name}>", entry, re.S)
            return html_unescape(m.group(1)).strip() if m else ""
        title = tag("title")
        link = re.search(r'<link rel="alternate" href="([^"]+)"', entry)
        if not title or not link or PLACEHOLDER_RE.search(title):
            continue
        url = html_unescape(link.group(1)).split("?")[0]
        loc = re.search(r'atom#location" term="([^"]*)"', entry)
        location = html_unescape(loc.group(1)).strip() if loc else ""
        jtype = re.search(r'atom#job_type" term="([^"]*)"', entry)
        if location and not us_ok(location):
            continue
        salary = None
        lo, hi = tag("j:salaryMinimum"), tag("j:salaryMaximum")
        interval = tag("j:interval").lower()
        if lo.isdigit() and int(lo) > 0:
            lo_v = int(lo) / 100
            hi_v = int(hi) / 100 if hi.isdigit() and int(hi) > 0 else None
            hourly = "hour" in interval
            if hourly or "year" in interval:
                salary = _format(lo_v, hi_v, hourly)
        body = tag("content")
        text = clean_text(body)
        if salary is None:
            salary = find_salary(text)
        jid = re.sub(r"\W+", "", url.rsplit("-", 1)[-1])[:24] or url[-24:]
        jobs.append(make_job(f"jobscore-{slug}-{jid}", org, title, location, url, text, jtype.group(1) if jtype else None, salary))
    return jobs


def fetch_ashby(org, board):
    data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true")
    if data is None:
        raise RuntimeError(f"board '{board}' not found")
    jobs = []
    for item in data.get("jobs", []):
        if item.get("isListed") is False:
            continue
        location = item.get("location") or ""
        extra = " ".join((a.get("location") or "") for a in (item.get("secondaryLocations") or []))
        if not us_ok(f"{location} {extra}"):
            continue
        body = clean_text(item.get("descriptionPlain") or item.get("descriptionHtml"))
        comp = item.get("compensation") or {}
        salary = find_salary(comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary") or "")
        if not salary[0]:
            salary = find_salary(body)
        jobs.append(make_job(f"ab-{board}-{item.get('id')}", org, item.get("title", ""), location,
                             item.get("jobUrl") or item.get("applyUrl", ""), body,
                             (item.get("employmentType") or "").replace("FullTime", "Full-time").replace("PartTime", "Part-time") or None,
                             salary, remote=bool(item.get("isRemote"))))
    return jobs


def fetch_recruitee(org, company):
    data = get_json(f"https://{company}.recruitee.com/api/offers/")
    if data is None:
        raise RuntimeError(f"board '{company}' not found")
    jobs = []
    for item in data.get("offers", []):
        if item.get("status") not in (None, "published"):
            continue
        location = ", ".join(p for p in (item.get("city"), item.get("state_code") or item.get("country")) if p) \
            or item.get("location") or ""
        if not us_ok(location):
            continue
        body = clean_text((item.get("description") or "") + " " + (item.get("requirements") or ""))
        salary = (None, None)
        sal = item.get("salary") or {}
        if sal.get("min") and sal.get("period") in (None, "year"):
            lo, hi = float(sal["min"]), float(sal.get("max") or sal["min"])
            salary = (f"${lo:,.0f}-${hi:,.0f}" if hi != lo else f"${lo:,.0f}", int(lo))
        jobs.append(make_job(f"rc-{company}-{item.get('id')}", org, item.get("title", ""), location,
                             item.get("careers_url", ""), body, None, salary, remote=bool(item.get("remote"))))
    return jobs


def fetch_breezy(org, company):
    data = get_json(f"https://{company}.breezy.hr/json")
    if data is None:
        raise RuntimeError(f"board '{company}' not found")
    jobs = []
    for item in data:
        loc = item.get("location") or {}
        state = (loc.get("state") or {}).get("name") or (loc.get("state") or {}).get("id") or ""
        location = ", ".join(p for p in (loc.get("city"), state) if p) or loc.get("name") or ""
        if not us_ok(location):
            continue
        jobs.append(make_job(f"bz-{company}-{item.get('id')}", org, item.get("name", ""), location,
                             item.get("url", ""), "", (item.get("type") or {}).get("name"), (None, None),
                             remote=bool(loc.get("is_remote"))))
    return jobs


def fetch_pinpoint(org, company):
    """Pinpoint career sites publish every open job as one JSON list at /postings.json."""
    data = get_json(f"https://{company}.pinpointhq.com/postings.json")
    if data is None:
        raise RuntimeError(f"board '{company}' not found")
    jobs = []
    for item in data.get("data", []):
        loc = item.get("location") or {}
        remote = str(item.get("workplace_type") or "").lower() == "remote"
        location = ", ".join(p for p in (loc.get("city"), loc.get("province")) if p) or loc.get("name") or ""
        if remote:
            location = "Remote"
        if not us_ok(location):
            continue
        salary = (None, None)
        lo, hi = item.get("compensation_minimum"), item.get("compensation_maximum")
        if lo and str(item.get("compensation_frequency") or "").lower() in ("year", "yearly", "annual"):
            salary = _format(float(lo), float(hi) if hi and float(hi) > float(lo) else None, False)
        elif lo and str(item.get("compensation_frequency") or "").lower() in ("hour", "hourly"):
            salary = _format(float(lo), float(hi) if hi and float(hi) > float(lo) else None, True)
        body = clean_text(item.get("description"))
        jobs.append(make_job(f"pp-{company}-{item.get('id')}", org, item.get("title", ""), location,
                             item.get("url", ""), body, item.get("employment_type_text"), salary, remote=remote))
    return jobs


def fetch_bamboohr(org, company):
    data = get_json(f"https://{company}.bamboohr.com/careers/list")
    if data is None:
        raise RuntimeError(f"board '{company}' not found")
    jobs = []
    for item in data.get("result", []):
        loc = item.get("location") or item.get("atsLocation") or {}
        location = ", ".join(p for p in (loc.get("city"), loc.get("state")) if p)
        if not us_ok(location):
            continue
        remote = bool(item.get("isRemote")) or str(item.get("locationType")) == "1"
        jobs.append(make_job(f"bb-{company}-{item.get('id')}", org, item.get("jobOpeningName", ""), location,
                             f"https://{company}.bamboohr.com/careers/{item.get('id')}", "",
                             item.get("employmentStatusLabel"), (None, None), remote=remote))
    return jobs


# Jobs for a later school year, and "future opportunities" placeholders, are not shown.
FUTURE_YEAR_RE = re.compile(r"(?<!\d)(2027|2028|27\s*[-\u2013/]\s*(?:20)?28|28\s*[-\u2013/]\s*(?:20)?29)(?!\d)")
PLACEHOLDER_RE = re.compile(
    r"talent pool|talent community|talent network|future (?:opportunit|opening|hiring|role|position)|"
    r"general (?:application|interest)|interest (?:form|list)|candidate pipeline|evergreen|resume (?:bank|drop)|"
    r"join our|waitlist|expression of interest", re.I)


CURRENT_YEAR_RE = re.compile(r"(?:20)?26\s*[-\u2013/]\s*(?:20)?27")


def norm_type(raw):
    """Map the many ways employers spell employment type onto five standard labels."""
    t = (raw or "").lower()
    if not t.strip():
        return "Unspecified"
    if "non-contract" in t or "non contract" in t:
        return "Hourly (Non-Contract)"
    if "contract" in t:
        return "Contract"
    if re.search(r"full[- ]?time", t):
        return "Full-Time"
    if re.search(r"part[- ]?time", t):
        return "Part-Time"
    if re.search(r"temp|seasonal|intern\b", t):
        return "Temporary/Seasonal"
    return "Unspecified"


# Employers left off the board on purpose
EXCLUDED_ORGS = {"ACCEL Schools"}

# Postings that only collect resumes or applications, not a real open role
NONJOB_RE = re.compile(
    r"stay connected|network support roles|^\W*teach kindergarten|^\W*teach(?:ing)? in (?:miami|nyc|new york)|^\W*teach at success academy|future\b.{0,40}opportunit|candidate pool|general pool|resume collection|"
    r"(?:build|create|building|creating) an? [\w\- ]{0,20}pool|submit your profile|no current openings|"
    r"always looking for|complete an application|^\W*application for\b|\bapplication\s*$|^\W*career opportunities\W*$",
    re.I)

# Titles that mean a full-time role when the employer did not say
FULLTIME_ROLE_RE = re.compile(
    r"\b(?:teachers?|coach(?:es)?|chairs?|directors?|specialists?|managers?|assistants?|principals?|instructors?|"
    r"associates?|architects?|deans?|vice presidents?|social workers?|paraprofessionals?|paras?|analysts?|"
    r"engineers?|chief)\b", re.I)

# Per diem work is contract work
PER_DIEM_RE = re.compile(r"\bper[- ]?diem\b", re.I)


PAST_YEAR_RE = re.compile(r"(?<!\d)(?:20)?(?:24\s*[-\u2013/]\s*(?:20)?25|25\s*[-\u2013/]\s*(?:20)?26)(?!\d)")

def is_immediate(title):
    text = CURRENT_YEAR_RE.sub(" ", title or "")  # "2026-2027" is this school year, so it stays
    return not (FUTURE_YEAR_RE.search(text) or PAST_YEAR_RE.search(text) or PLACEHOLDER_RE.search(text) or NONJOB_RE.search(title or ""))


# ----------------------------------------------------------------------------- main
def main():
    out_path = Path(sys.argv[1] if len(sys.argv) > 1 else "jobs.json")
    previous = []
    if out_path.exists():
        try:
            previous = json.loads(out_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = []

    sources = ([(fetch_greenhouse, n, (t,)) for n, t in GREENHOUSE]
               + [(fetch_smartrecruiters, n, (c,)) for n, c in SMARTRECRUITERS]
               + [(fetch_lever, n, (c,)) for n, c in LEVER]
               + [(fetch_workable, n, (c, only)) for n, c, only in WORKABLE]
               + [(fetch_workday, n, (h, t, st)) for n, h, t, st in WORKDAY]
               + [(fetch_talemetry, n, (u,)) for n, u in TALEMETRY]
               + [(fetch_jobvite, n, (u, pg)) for n, u, pg in JOBVITE]
               + [(fetch_edjoin, n, (i,)) for n, i in EDJOIN]
               + [(fetch_applitrack, n, (a,)) for n, a in APPLITRACK]
               + [(fetch_jazzhr, n, (a,)) for n, a in JAZZHR]
               + [(fetch_rippling, n, (a,)) for n, a in RIPPLING]
               + [(fetch_paycom, n, (a,)) for n, a in PAYCOM]
               + [(fetch_adp, n, (a,)) for n, a in ADP]
               + [(fetch_clearcompany, n, (a,)) for n, a in CLEARCOMPANY]
               + [(fetch_applicantpro, n, (a, b)) for n, a, b in APPLICANTPRO]
               + [(fetch_icims, n, (a,)) for n, a in ICIMS]
               + [(fetch_ttc, n, (a,)) for n, a in TTC]
               + [(fetch_trakstar, n, (a,)) for n, a in TRAKSTAR]
               + [(fetch_jobscore, n, (a,)) for n, a in JOBSCORE]
               + [(fetch_paylocity, n, (g, nm)) for n, g, nm in PAYLOCITY]
               + [(fetch_onegoal, "OneGoal", ())]
               + [(fetch_taleo_tbe, n, (u,)) for n, u in TALEO_TBE]
               + [(fetch_ashby, n, (c,)) for n, c in ASHBY]
               + [(fetch_recruitee, n, (c,)) for n, c in RECRUITEE]
               + [(fetch_breezy, n, (c,)) for n, c in BREEZY]
               + [(fetch_bamboohr, n, (c,)) for n, c in BAMBOOHR]
               + [(fetch_pinpoint, n, (c,)) for n, c in PINPOINT])

    def run(source):
        fetcher, name, args = source
        try:
            return name, fetcher(name, *args), None
        except Exception as err:  # keep going; keep this employer's older jobs
            return name, None, err

    results, failed = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, found, err in pool.map(run, sources):
            if err is None:
                print(f"{name}: {len(found)} jobs")
                results.extend(found)
            else:
                print(f"WARNING {name}: {err}", file=sys.stderr)
                failed.append(name)
                results.extend(j for j in previous if j.get("org") == name)

    seen, unique = set(), []
    for job in results:
        if job["url"] and job["url"] not in seen and job["org"] not in EXCLUDED_ORGS and is_immediate(job["title"]):
            seen.add(job["url"])
            job.pop("summary", None)
            job["location"] = clean_location(normalize_place(job.get("location"), job.get("org")))
            if job.get("states") in (["Multiple or unspecified"], None):
                found = states_in(job["location"])
                if found:
                    job["states"] = found
            job["type"] = norm_type(job.get("type"))
            if PER_DIEM_RE.search(job["title"]):
                job["type"] = "Contract"
            elif job["type"] == "Unspecified":
                job["type"] = "Full-Time"   # no type posted: treated as full-time
            unique.append(job)

    if not unique:
        print("No jobs collected; leaving the existing file untouched.", file=sys.stderr)
        sys.exit(1)

    unique.sort(key=lambda j: (j["org"], j["title"]))
    out_path.write_text(json.dumps(unique, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    with_salary = sum(1 for j in unique if j.get("salary"))
    print(f"Wrote {len(unique)} jobs ({with_salary} with a salary) to {out_path}")
    if failed:
        print("Kept older listings for: " + ", ".join(failed))


if __name__ == "__main__":
    main()
