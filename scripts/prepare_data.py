#!/usr/bin/env python3
"""Prepare data for The Rising Tide. Plain Python 3 (stdlib only). No AI involved.

Usage:
    python3 scripts/prepare_data.py            # download fresh sources, then build
    python3 scripts/prepare_data.py --offline  # rebuild from data/raw only

Outputs (served as static files):
    site/data/tide.json   capability trend, incidents (coded), vocab
    site/data/world.json  projected country outlines and centroids

Card text is assembled in the browser from a fixed vocabulary in this file.
No source titles, descriptions, organisation, product, model or personal
names are written to the output. The check at the end fails the build if
any common lab or product name slips through.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import sys
import tarfile
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "site" / "data"
csv.field_size_limit(10**9)

EPOCH_URL = "https://epoch.ai/data/notable_ai_models.csv"
AIID_INDEX = "https://incidentdatabase.ai/research/snapshots/"
AIAAIC_URL = ("https://docs.google.com/spreadsheets/d/1Bn55B4xz21-_Rgdr8BBb2lt0n_4rzLGxFADMlVW0PYI"
              "/export?format=csv&gid=888071280")
NE_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
          "ne_110m_admin_0_countries.geojson")
NE_FILE = RAW / "ne_110m.geojson"
WB_POP_URL = ("https://api.worldbank.org/v2/country/all/indicator/SP.POP.TOTL"
              "?format=json&per_page=20000&date=2010:2025")
WB_NET_URL = ("https://api.worldbank.org/v2/country/all/indicator/IT.NET.USER.ZS"
              "?format=json&per_page=20000&date=2010:2025")
# Natural Earth codes that differ from World Bank ISO-3.
WB_ISO_ALIAS = {"PSX": "PSE", "KOS": "XKX", "SDS": "SSD"}

UA = {"User-Agent": "rising-tide-data-refresh/1.0"}


def fetch(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    dest.write_bytes(data)
    print(f"downloaded {dest.name} ({len(data):,} bytes)")


def download_all() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    fetch(EPOCH_URL, RAW / "epoch_notable.csv")
    fetch(AIAAIC_URL, RAW / "aiaaic.csv")
    if not NE_FILE.exists():
        fetch(NE_URL, NE_FILE)
    fetch(WB_POP_URL, RAW / "wb_pop_series.json")
    fetch(WB_NET_URL, RAW / "wb_internet_series.json")
    html = urllib.request.urlopen(urllib.request.Request(AIID_INDEX, headers=UA), timeout=60).read().decode()
    links = sorted(set(re.findall(r'https://[^"\']*backup-\d+\.tar\.bz2', html)))
    if not links:
        raise SystemExit("No AIID snapshot link found")
    fetch(links[-1], RAW / "aiid.tar.bz2")
    with tarfile.open(RAW / "aiid.tar.bz2", "r:bz2") as t:
        for m in t.getmembers():
            if m.name.endswith(("incidents.csv", "classifications_MIT.csv", "duplicates.csv", "license.txt")) \
                    and "/aiidprod/" not in m.name and "/translations/" not in m.name:
                m.name = Path(m.name).name
                t.extract(m, RAW / "aiid", filter="data")
    print("AIID snapshot:", links[-1].rsplit("/", 1)[-1])


def aiid_file(name: str) -> Path:
    for p in [RAW / "aiid" / name, RAW / "aiid" / "mongodump_full_snapshot" / name]:
        if p.exists():
            return p
    raise FileNotFoundError(name)


# ---------------------------------------------------------------- geography
EE = (1.340264, -0.081106, 0.000893, 0.003796)
SCALE = 1000 / (2 * 2.70646)


def project(lon: float, lat: float) -> tuple[float, float]:
    a1, a2, a3, a4 = EE
    lam = math.radians(lon)
    th = math.asin(math.sqrt(3) / 2 * math.sin(math.radians(lat)))
    t2 = th * th
    t6 = t2 ** 3
    x = 2 * math.sqrt(3) * lam * math.cos(th) / (3 * (9 * a4 * t6 * t2 + 7 * a3 * t6 + 3 * a2 * t2 + a1))
    y = th * (a4 * t6 * t2 + a3 * t6 + a2 * t2 + a1)
    return round(500 + x * SCALE, 1), round(250 - y * SCALE, 1)


EXTRA_POINTS = {  # small places missing or tiny at this scale: (name, lon, lat)
    "SGP": ("Singapore", 103.82, 1.35), "HKG": ("Hong Kong", 114.17, 22.32),
    "BHR": ("Bahrain", 50.55, 26.07), "MLT": ("Malta", 14.4, 35.9),
}
ASEAN = ["BRN", "KHM", "IDN", "LAO", "MYS", "MMR", "PHL", "SGP", "THA", "VNM", "TLS"]


def build_world():
    gj = json.loads(NE_FILE.read_text())
    countries, paths = {}, []
    for f in gj["features"]:
        p = f["properties"]
        iso = p.get("ADM0_A3") or p.get("ISO_A3")
        if iso in ("ATA",):
            continue
        name = p.get("NAME_EN") or p.get("NAME")
        geom = f["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        d = []
        for poly in polys:
            for ring in poly[:1]:  # outer rings only
                pts, last = [], None
                for lon, lat in ring:
                    q = project(lon, lat)
                    if last is None or abs(q[0] - last[0]) + abs(q[1] - last[1]) >= 1.2:
                        pts.append(q)
                        last = q
                if len(pts) < 3:
                    continue
                d.append("M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + "Z")
        if d:
            paths.append({"id": iso, "d": "".join(d)})
        cx, cy = project(p.get("LABEL_X") or 0, p.get("LABEL_Y") or 0)
        countries[iso] = {"name": name, "x": cx, "y": cy}
    for iso, (lon, lat) in {"MYS": (101.9, 3.9), "USA": (-98.5, 39.5)}.items():  # pile up where people expect
        countries[iso]["x"], countries[iso]["y"] = project(lon, lat)
    px, py = project(-128, -38)
    countries["_POOL"] = {"name": "No single country", "x": px, "y": py}
    views = {"world": [0, 15, 1000, 470]}
    for key, (lo1, la1, lo2, la2) in {"asean": (91, -12, 130, 23), "malaysia": (98.5, -1.5, 120, 8.5)}.items():
        x1, y1 = project(lo1, la2)
        x2, y2 = project(lo2, la1)
        views[key] = [x1, y1, round(x2 - x1, 1), round(y2 - y1, 1)]
    countries["_VIEWS"] = views
    for iso, (name, lon, lat) in EXTRA_POINTS.items():
        x, y = project(lon, lat)
        countries.setdefault(iso, {"name": name, "x": x, "y": y})
    # friendlier display names
    fix = {"USA": "United States", "GBR": "United Kingdom", "KOR": "South Korea", "PRK": "North Korea",
           "RUS": "Russia", "CZE": "Czechia", "PSX": "Palestine", "TWN": "Taiwan", "VNM": "Vietnam",
           "LAO": "Laos", "IRN": "Iran", "SYR": "Syria", "BRN": "Brunei", "TLS": "Timor-Leste"}
    for k, v in fix.items():
        if k in countries:
            countries[k]["name"] = v
    return countries, paths


def build_aliases(countries):
    al = {}
    for iso, c in countries.items():
        if not iso.startswith("_"):
            al[c["name"]] = iso
    extra = {
        "USA": ["United States", "U.S.", "US", "USA", "America", "American", "Americans", "California",
                "Texas", "New York", "Florida", "Washington", "Chicago", "San Francisco", "Los Angeles",
                "Seattle", "Arizona", "Phoenix", "Michigan", "Detroit", "Illinois", "Ohio", "Pennsylvania",
                "Massachusetts", "Boston", "Georgia", "Atlanta", "Colorado", "Oregon", "Nevada", "Utah",
                "New Jersey", "Virginia", "Maryland", "Louisiana", "Tennessee", "Missouri", "Minnesota",
                "Wisconsin", "Indiana", "Kentucky", "Alabama", "Iowa", "Kansas", "Oklahoma", "Arkansas",
                "Connecticut", "Baltimore", "Philadelphia", "Houston", "Dallas", "Austin", "Miami",
                "New Orleans", "Pittsburgh", "Denver", "Las Vegas", "San Diego", "Silicon Valley",
                "North Carolina", "South Carolina", "New Mexico", "Hawaii", "Alaska", "Nebraska", "Idaho",
                "Montana", "Mississippi", "Delaware", "Vermont", "Maine", "Rhode Island", "Wyoming",
                "Federal Trade Commission", "FTC", "FBI", "NYPD", "LAPD", "Congress", "Senate", "Pentagon"],
        "GBR": ["UK", "U.K.", "United Kingdom", "Britain", "British", "England", "English", "Scotland",
                "Scottish", "Wales", "Welsh", "Northern Ireland", "London", "Manchester", "NHS",
                "Department for Work and Pensions", "DWP"],
        "CHN": ["China", "Chinese", "Beijing", "Shanghai", "Shenzhen", "Xinjiang", "Hangzhou", "Shandong", "Shangdong"],
        "HKG": ["Hong Kong"], "TWN": ["Taiwan", "Taiwanese", "Taipei"],
        "KOR": ["South Korea", "Korea", "Korean", "Seoul", "Busan"],
        "JPN": ["Japan", "Japanese", "Tokyo", "Osaka"],
        "IND": ["India", "Indian", "Delhi", "New Delhi", "Mumbai", "Bangalore", "Bengaluru", "Hyderabad",
                "Chennai", "Kolkata"],
        "AUS": ["Australia", "Australian", "Sydney", "Melbourne", "Queensland", "Victoria", "Brisbane", "Perth"],
        "NZL": ["New Zealand", "Auckland"],
        "CAN": ["Canada", "Canadian", "Toronto", "Ontario", "Quebec", "Vancouver", "Montreal", "Alberta"],
        "FRA": ["France", "French", "Paris"], "DEU": ["Germany", "German", "Berlin", "Munich"],
        "NLD": ["Netherlands", "Dutch", "Amsterdam", "Rotterdam"], "BEL": ["Belgium", "Belgian", "Brussels"],
        "ITA": ["Italy", "Italian", "Rome", "Milan"], "ESP": ["Spain", "Spanish", "Madrid", "Barcelona"],
        "PRT": ["Portugal", "Portuguese"], "IRL": ["Ireland", "Irish", "Dublin"],
        "SWE": ["Sweden", "Swedish", "Stockholm"], "NOR": ["Norway", "Norwegian"],
        "DNK": ["Denmark", "Danish"], "FIN": ["Finland", "Finnish"], "POL": ["Poland", "Polish"],
        "AUT": ["Austria", "Austrian", "Vienna"], "CHE": ["Switzerland", "Swiss"],
        "RUS": ["Russia", "Russian", "Moscow"], "UKR": ["Ukraine", "Ukrainian", "Kyiv"],
        "ISR": ["Israel", "Israeli", "Tel Aviv"], "PSX": ["Palestine", "Palestinian", "Gaza", "West Bank"],
        "TUR": ["Turkey", "Türkiye", "Turkish", "Istanbul"], "IRN": ["Iran", "Iranian", "Tehran"],
        "ARE": ["United Arab Emirates", "UAE", "Dubai", "Abu Dhabi"], "SAU": ["Saudi Arabia", "Saudi"],
        "BRA": ["Brazil", "Brazilian", "São Paulo", "Sao Paulo", "Rio de Janeiro"],
        "MEX": ["Mexico", "Mexican"], "ARG": ["Argentina", "Argentine", "Buenos Aires"],
        "COL": ["Colombia", "Colombian"], "CHL": ["Chile", "Chilean"], "PER": ["Peru", "Peruvian"],
        "ZAF": ["South Africa", "South African"], "NGA": ["Nigeria", "Nigerian", "Lagos"],
        "KEN": ["Kenya", "Kenyan", "Nairobi"], "EGY": ["Egypt", "Egyptian"],
        "PAK": ["Pakistan", "Pakistani"], "BGD": ["Bangladesh"],
        "MYS": ["Malaysia", "Malaysian", "Kuala Lumpur", "Penang", "Sabah", "Sarawak", "Selangor", "Johor"],
        "SGP": ["Singapore", "Singaporean"], "IDN": ["Indonesia", "Indonesian", "Jakarta", "Bali"],
        "PHL": ["Philippines", "Philippine", "Filipino", "Manila"], "THA": ["Thailand", "Thai", "Bangkok"],
        "VNM": ["Vietnam", "Viet Nam", "Vietnamese", "Hanoi", "Ho Chi Minh"],
        "MMR": ["Myanmar", "Burma", "Rohingya"], "KHM": ["Cambodia", "Cambodian", "Phnom Penh"],
        "LAO": ["Laos", "Lao PDR"], "BRN": ["Brunei"], "TLS": ["Timor-Leste", "East Timor"],
        "CZE": ["Czech Republic", "Czechia", "Czech"], "GRC": ["Greece", "Greek"],
        "HUN": ["Hungary", "Hungarian"], "ROU": ["Romania", "Romanian"], "SRB": ["Serbia"],
        "EST": ["Estonia"], "ISL": ["Iceland"], "LUX": ["Luxembourg"], "SVK": ["Slovakia"],
        "VEN": ["Venezuela"], "ECU": ["Ecuador"], "URY": ["Uruguay"], "PRY": ["Paraguay"],
        "ETH": ["Ethiopia"], "UGA": ["Uganda"], "GHA": ["Ghana"], "MAR": ["Morocco"], "TUN": ["Tunisia"],
        "QAT": ["Qatar"], "LBN": ["Lebanon"], "IRQ": ["Iraq"], "AFG": ["Afghanistan"], "SYR": ["Syria"],
        "LKA": ["Sri Lanka"], "NPL": ["Nepal"], "KAZ": ["Kazakhstan"],
    }
    skip = {"Jordan", "Chad", "Niger", "Georgia", "Guinea", "Mali", "Turkey", "Victoria", "Washington",
            "English", "Congress", "Senate", "Perth"}
    for iso, names in extra.items():
        for n in names:
            al[n] = iso
    # ambiguous words: keep only the ones explicitly listed for a country above
    for w in ("Jordan", "Chad", "Niger", "Mali", "Guinea"):
        al.pop(w, None)
    al["Turkey"] = "TUR"
    case_sensitive = {"US", "UK", "UAE", "FTC", "FBI", "NYPD", "LAPD", "NHS", "U.S.", "U.K."}
    parts = sorted(al, key=len, reverse=True)
    rx_ci = re.compile(r"(?<![\w.])(" + "|".join(re.escape(p) for p in parts if p not in case_sensitive) + r")(?![\w])",
                       re.IGNORECASE)
    rx_cs = re.compile(r"(?<![\w.])(" + "|".join(re.escape(p) for p in parts if p in case_sensitive) + r")(?![\w])")
    lower = {k.lower(): v for k, v in al.items()}
    soft = {"washington", "victoria", "english", "congress", "senate", "perth", "georgia"}  # only if nothing else

    demonyms = {
        "vietnamese", "cambodian", "indonesian", "malaysian", "singaporean", "thai",
        "filipino", "philippine", "burmese", "lao", "bruneian",
    }

    def find(text: str, strict: bool = False):
        if not text:
            return None
        work = text
        if strict:
            work = re.sub(r"\bsuch as\b.{0,120}", " ", work, flags=re.I)
            work = re.sub(r"\bfor example\b.{0,120}", " ", work, flags=re.I)
        hits = []
        for m in rx_cs.finditer(work):
            hits.append((m.start(), al[m.group(1)], False, m.group(1)))
        for m in rx_ci.finditer(work):
            w = m.group(1).lower()
            if w in lower:
                hits.append((m.start(), lower[w], w in soft, w))
        if strict:
            hits = [h for h in hits if h[3].lower() not in demonyms]
        if not hits:
            return None
        strong = [h for h in hits if not h[2]]
        use = strong or hits
        return min(use)[1]

    return find, lower


# ---------------------------------------------------------------- harm types
HARMS = ["deepfakes", "privacy", "bias", "misinfo", "physical", "security", "other"]
HARM_LABELS = {
    "deepfakes": "Deepfakes and scams", "privacy": "Privacy", "bias": "Bias and discrimination",
    "misinfo": "Misinformation", "physical": "Physical safety failures", "security": "Security attacks",
    "other": "Other harms",
}
PRINCIPLES = ["fairness", "transparency", "privacy", "robustness", "accountability"]
PRINCIPLE_LABELS = {
    "fairness": "Fairness",
    "transparency": "Transparency",
    "privacy": "Privacy",
    "robustness": "Robustness and safety",
    "accountability": "Accountability",
}
HARM_TO_PRINCIPLE = {
    "bias": "fairness",
    "deepfakes": "transparency",
    "misinfo": "transparency",
    "privacy": "privacy",
    "physical": "robustness",
    "security": "robustness",
    "other": "fairness",
}
# Accountability is used only when a source lists it as an issue and records no response
# and no legal or regulatory action. An empty response field alone is not treated as proof.
LEGAL_CONSEQUENCE = re.compile(
    r"litigation|fine|settlement|regulatory investigation|police investigation|legal complaint|"
    r"legislative|incarceration|lawsuit|sued|court",
    re.I,
)

def principle_for(harm, *, ethic="", response="", consequence="", flags=None):
    base = HARM_TO_PRINCIPLE.get(harm, "fairness")
    flags = flags or []
    if "legal" in flags:
        return base
    if ethic and "Accountability" in ethic and not (response or "").strip() and not LEGAL_CONSEQUENCE.search(consequence or ""):
        return "accountability"
    return base

K = lambda *ws: re.compile(r"\b(" + "|".join(ws) + r")", re.IGNORECASE)
KW_DEEPFAKE = K("deepfake", "deep fake", "deep-fake", "voice clon", "cloned voice", "clone.{0,10}voice", "face ?swap",
                "nudif", "fake nude", "nude", "undress", "sextort", "scam", "impersonat", "synthetic voice",
                "non-?consensual (intimate|sexual|explicit)", "intimate image", "pornograph")
KW_SECURITY = K("hack", "jailbr", "prompt injection", "malware", "ransomware", "cyber ?attack", "cyberattack",
                "exploit", "vulnerab", "phishing", "data breach", "breach", "adversarial attack", "backdoor")
KW_PHYSICAL = K("self-driving", "driverless", "autonomous vehicle", "robotaxi", "autopilot", "driver assist",
                "crash", "collision", "collided", "pedestrian", "robot", "drone", "injur", "killed",
                "surgical", "vehicle", "train", "aircraft", "factory")
KW_VEHICLE = K("self-driving", "driverless", "autonomous vehicle", "robotaxi", "autopilot", "driver assist",
               "robot", "drone", "vehicle", "car\\b", "cars\\b", "aircraft", "factory", "surgical",
               "driving", "crashed", "truck", "navigation assisted")
KW_MISINFO = K("misinformation", "disinformation", "false", "fabricat", "hallucinat", "defam", "fake news",
               "misleading", "misled", "conspiracy", "propaganda", "election", "inaccurate", "incorrect",
               "made-up", "invented")
KW_BIAS = K("bias", "racis", "racial", "sexis", "gender", "discriminat", "stereotyp", "unfair", "black",
            "minorit", "women", "disabilit", "caste")
KW_PRIVACY = K("privacy", "surveil", "facial recognition", "face recognition", "personal data", "tracking",
               "consent", "biometric", "data protection", "leak", "scrap", "monitor")


def classify_text(text: str) -> str:
    if KW_DEEPFAKE.search(text):
        return "deepfakes"
    if KW_SECURITY.search(text):
        return "security"
    if KW_VEHICLE.search(text) and KW_PHYSICAL.search(text):
        return "physical"
    if KW_BIAS.search(text):
        return "bias"
    if KW_PRIVACY.search(text):
        return "privacy"
    if KW_MISINFO.search(text):
        return "misinfo"
    return "other"


def classify_mit(sub: str, text: str) -> str:
    code = (sub or "").split(" ", 1)[0].rstrip(".")
    if KW_DEEPFAKE.search(text) and re.search(
        r"deepfake|deep fake|voice clon|nudif|fake nude|\bnude\b|scam|impersonat|sextort", text, re.I
    ):
        return "deepfakes"
    m = {"1.1": "bias", "1.3": "bias", "2.1": "privacy", "2.2": "security", "3.1": "misinfo",
         "3.2": "misinfo", "4.2": "security", "4.3": "deepfakes"}
    if code in m:
        return m[code]
    if code == "4.1":
        return "privacy" if KW_PRIVACY.search(text) else "misinfo"
    if code.startswith("7") or code == "1.2" or code.startswith(("5", "6")):
        if KW_VEHICLE.search(text):
            return "physical"
        if code.startswith("7"):
            t = classify_text(text)
            return t
        return "other"
    return classify_text(text)


# ---------------------------------------------------------------- neutral vocab for cards
TECH = [  # (pattern, phrase). First match wins. Phrases are generic by design.
    (r"voice clon|cloned voice|clone.{0,10}voice|synthetic voice|text-to-speech|voice deepfake|ai voice", "a cloned or synthetic voice"),
    (r"deepfake|deep fake|face ?swap|nudif|fake nude|undress|explicit (images|video)", "AI generated fake images or video"),
    (r"facial recognition|face recognition|facial analysis|facial detection", "facial recognition"),
    (r"self-driving|driverless|autonomous vehicle|robotaxi|autonomous car", "a self-driving vehicle"),
    (r"autopilot|driver assist|driver-assist|lane assist|adaptive cruise", "a driver assistance system"),
    (r"text-to-image|image generat|ai.generated image|ai art", "an AI image generator"),
    (r"text-to-video|video generat|ai.generated video", "an AI video generator"),
    (r"chatbot|chat bot|large language model|\bllm|language model|conversational|ai assistant|virtual assistant|ai companion|generative ai|gen ai", "a chatbot or AI text generator"),
    (r"agentic|ai agent|autonomous agent", "an AI agent acting on its own"),
    (r"emotion recognition|emotion detection", "emotion recognition"),
    (r"recommend|feed|ranking", "a recommendation system"),
    (r"moderat", "an automated moderation system"),
    (r"hiring|recruit|resume|résumé|job applicant|job candidate|interview", "an automated hiring tool"),
    (r"credit|loan|mortgage|insurance", "an automated credit or insurance system"),
    (r"welfare|benefit|social security|unemployment", "an automated welfare system"),
    (r"predictive polic|risk assessment|recidivism|risk scor", "a risk scoring system"),
    (r"robot", "a robot"), (r"drone", "a drone"),
    (r"translat", "an automated translation system"),
    (r"surveil|camera|cctv", "AI surveillance cameras"),
    (r"grading|exam|proctor|plagiarism|ai detect", "an automated exam or grading system"),
    (r"medical|diagnos|clinical|hospital|patient", "a medical AI system"),
    (r"pricing|price", "an automated pricing system"),
    (r"speech recognition|voice recognition|transcri", "speech recognition"),
    (r"search engine|search result", "a search algorithm"),
    (r"advertis|\bads?\b", "an automated advertising system"),
]
TECH = [(re.compile(p, re.I), s) for p, s in TECH]
TECH_PHRASES = sorted({s for _, s in TECH} | {"an automated system", "an AI system"})

SECTOR = [
    (r"polic|arrest|law enforcement|crime|criminal|court|judge|prison|justice", "policing and justice"),
    (r"school|student|teacher|universit|exam|education|classroom", "education"),
    (r"hospital|patient|health|medical|doctor|mental|clinic", "health"),
    (r"election|voter|politic|campaign|candidate|government official|president|prime minister|parliament", "politics and elections"),
    (r"bank|financ|credit|loan|insur|trading|crypto|stock", "finance"),
    (r"hiring|recruit|employ|worker|workplace|job", "work and hiring"),
    (r"welfare|benefit|tax|immigra|visa|border|public service|municipal|council", "public services"),
    (r"military|defen[cs]e|weapon|war\b|army", "defence and conflict"),
    (r"vehicle|traffic|road|transport|airline|aviation|train\b|car\b|cars\b|driver", "transport"),
    (r"child|minor|teen|kids", "children and young people"),
    (r"social media|platform|online|video|music|film|news|journalis|media|artist", "media and online platforms"),
    (r"shop|retail|store|customer|consumer|delivery", "shopping and services"),
]
SECTOR = [(re.compile(p, re.I), s) for p, s in SECTOR]
AIAAIC_SECTOR = {
    "Govt - police": "policing and justice", "Govt - justice": "policing and justice",
    "Education": "education", "Health": "health", "Mental health": "health", "Govt - health": "health",
    "Politics": "politics and elections", "Banking/financial services": "finance",
    "Govt - welfare": "public services", "Govt - immigration": "public services",
    "Govt - municipal": "public services", "Govt - employment": "public services",
    "Govt - defence": "defence and conflict", "Govt - military": "defence and conflict",
    "Govt - security": "defence and conflict", "Automotive": "transport", "Transport/logistics": "transport",
    "Govt - transport": "transport", "Media/entertainment/sports/arts": "media and online platforms",
    "Retail": "shopping and services", "Consumer goods": "shopping and services",
    "Travel/tourism/hospitality": "shopping and services", "Business/professional services": "work and hiring",
}
SECTOR_PHRASES = sorted({s for _, s in SECTOR} | set(AIAAIC_SECTOR.values()))
FLAGS = [  # bit flags for an optional second sentence
    ("death", re.compile(r"\b(died|death|deaths|killed|fatal|suicide|loss of life)\b", re.I)),
    ("injury", re.compile(r"\b(injur|bodily injury|hurt)\w*", re.I)),
    ("arrest", re.compile(r"wrongful(ly)? arrest|wrongly arrested|false arrest|misidentif\w+ .{0,40}arrest", re.I)),
    ("legal", re.compile(r"\b(lawsuit|sued|sues|court|litigation|class action|fined|fine of|regulator)\b", re.I)),
    ("money", re.compile(r"\b(financial loss|lost \$|million|stole|stolen|defraud)\w*", re.I)),
    ("children", re.compile(r"\b(child|children|minor|minors|teen|teenager|students?)\b", re.I)),
]


def pick(rules, text, default=None):
    for rx, phrase in rules:
        if rx.search(text):
            return phrase
    return default


def stable(seed: str) -> float:
    return int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


STOP = set("a an the of to in on for and or by with is are was were be as at from that this it its after "
           "reportedly allegedly ai alleged over into via about against".split())


def tokens(s: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 2}


def frac_year(d: date) -> float:
    start = date(d.year, 1, 1)
    return round(d.year + (d - start).days / 365.25, 4)


# ---------------------------------------------------------------- build

def load_internet_users():
    """Internet users by map ISO, using the latest year with both population and share."""
    def series(path, field="value"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
        out = {}
        for r in rows:
            iso = r.get("countryiso3code") or ""
            if len(iso) != 3 or r.get("value") is None:
                continue
            out.setdefault(iso, {})[int(r["date"])] = float(r["value"])
        return out

    pop_path, net_path = RAW / "wb_pop_series.json", RAW / "wb_internet_series.json"
    if not pop_path.exists() or not net_path.exists():
        return {}, []
    pop, net = series(pop_path), series(net_path)
    users, missing = {}, []
    # Build under both the World Bank code and any map alias that points to it.
    aliases_rev = {}
    for map_iso, wb_iso in WB_ISO_ALIAS.items():
        aliases_rev.setdefault(wb_iso, []).append(map_iso)

    all_iso = set(pop) | set(net)
    for wb_iso in all_iso:
        years = sorted(set(pop.get(wb_iso, ())) & set(net.get(wb_iso, ())), reverse=True)
        picked = None
        for y in years:
            pval, nval = pop[wb_iso][y], net[wb_iso][y]
            if pval > 0 and nval > 0:
                picked = {
                    "year": y,
                    "pop": round(pval),
                    "pct": round(nval, 4),
                    "users": round(pval * (nval / 100.0)),
                }
                break
        if not picked:
            continue
        users[wb_iso] = picked
        for map_iso in aliases_rev.get(wb_iso, []):
            users[map_iso] = picked
    return users, missing


# Known mis-geocodes from description text (incident_id -> ISO or None).
AIID_ISO_OVERRIDE = {
    26: None,   # Face ID bypass research; title has no country, "Vietnamese firm" is not the scene of harm
    229: None,  # YouTube thumbnails; "such as ones in Cambodia" is an example, not the jurisdiction
}


def build():
    countries, paths = build_world()
    find_country, _ = build_aliases(countries)
    today = date.today()

    # ---- capability (Epoch): industry frontier only, no names kept
    pts = []
    with open(RAW / "epoch_notable.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                c = float(r["Training compute (FLOP)"])
                d = datetime.strptime(r["Publication date"][:10], "%Y-%m-%d").date()
            except (ValueError, KeyError):
                continue
            if c > 0:
                pts.append((frac_year(d), math.log10(c)))
    pts.sort()
    n_models = len(pts)
    capability, best, i = [], -1.0, 0
    y = 1950.0
    end = frac_year(today)
    while y <= end + 1e-9:
        while i < len(pts) and pts[i][0] <= y:
            best = max(best, pts[i][1])
            i += 1
        capability.append([round(y, 2), round(best, 2)])
        y += 0.25

    # ---- AIID
    dups = {}
    with open(aiid_file("duplicates.csv"), newline="") as f:
        for r in csv.DictReader(f):
            dups[r["duplicate_incident_number"]] = r["true_incident_number"]
    mit = {}
    with open(aiid_file("classifications_MIT.csv"), newline="") as f:
        for r in csv.DictReader(f):
            mit[r["Incident ID"]] = r.get("Risk Subdomain", "")
    incidents, aiid_titles = [], []
    with open(aiid_file("incidents.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            iid = r["incident_id"]
            if iid in dups:
                continue
            try:
                d = datetime.strptime(r["date"][:10], "%Y-%m-%d").date()
            except ValueError:
                continue
            if d > today or d.year < 1950:
                continue
            title, desc = r.get("title", ""), r.get("description", "")
            text = f"{title}. {desc}"
            harm = classify_mit(mit.get(iid, ""), text) if iid in mit else classify_text(text)
            # Prefer the title. Use the description only with stricter matching, so passing
            # mentions (a firm of nationality X, "such as ones in Y") do not set the country.
            iso = find_country(title) or find_country(desc, strict=True)
            if int(iid) in AIID_ISO_OVERRIDE:
                iso = AIID_ISO_OVERRIDE[int(iid)]
            flags = [k for k, rx in FLAGS if rx.search(text)]
            incidents.append({
                "t": frac_year(d), "prec": "m", "iso": iso, "harm": harm,
                "tech": pick(TECH, text, "an AI system"), "sector": pick(SECTOR, text),
                "flags": flags, "src": "aiid", "ref": int(iid),
                "principle": principle_for(harm, flags=flags),
            })
            aiid_titles.append((d.year, tokens(title), len(incidents) - 1))
    n_aiid = len(incidents)

    # ---- AIAAIC
    n_aiaaic_rows = n_aiaaic_kept = n_dupe = n_aiaaic_nodate = 0
    by_year = defaultdict(list)
    for yr, tk, idx in aiid_titles:
        by_year[yr].append((tk, idx))
    with open(RAW / "aiaaic.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    hdr_i = next(i for i, r in enumerate(rows) if r and r[0].startswith("AIAAIC ID"))
    for r in rows[hdr_i + 2:]:
        if not r or not r[0].startswith("AIAAIC"):
            continue
        n_aiaaic_rows += 1
        m = re.match(r"(\d{4})", r[2].strip())
        if not m:
            n_aiaaic_nodate += 1
            continue
        yr = int(m.group(1))
        if yr > today.year or yr < 1950:
            n_aiaaic_nodate += 1
            continue
        headline, tech_s, purpose, ethic, juris, sector_s = r[1], r[6], r[7], r[9], r[10], r[11]
        harm_s = " ".join(r[12:15])
        tk = tokens(headline)
        dup = False
        for y2 in (yr - 1, yr, yr + 1):
            for tk2, _ in by_year.get(y2, []):
                if tk and tk2 and len(tk & tk2) / len(tk | tk2) >= 0.35:
                    dup = True
                    break
            if dup:
                break
        if dup:
            n_dupe += 1
            continue
        text = f"{headline}. {tech_s}. {purpose}. {ethic}. {harm_s}"
        # harm type from AIAAIC taxonomies first, then keywords
        if re.search(r"Deepfake|Text-to-speech", tech_s) or re.search(r"Fraud|Identity theft|Deception", harm_s) \
                or KW_DEEPFAKE.search(headline):
            harm = "deepfakes"
        elif KW_SECURITY.search(headline) or ("Security" in ethic and "Privacy" not in ethic):
            harm = "security"
        elif re.search(r"Self-driving|Driver assistance|Robotics|Drone|Automotive", tech_s) \
                or (re.search(r"Bodily injury|Property damage|Loss of life", harm_s)
                    and re.search(r"Automotive|Transport|Robot|Drone|Driver|Self-driving|Health", sector_s + " " + tech_s)):
            harm = "physical"
        elif "Mis/disinformation" in ethic or KW_MISINFO.search(headline):
            harm = "misinfo"
        elif "Fairness" in ethic or re.search(r"Discrimination|Stereotyping", harm_s) or KW_BIAS.search(headline):
            harm = "bias"
        elif "Privacy" in ethic or "Privacy" in harm_s or KW_PRIVACY.search(headline):
            harm = "privacy"
        else:
            harm = classify_text(headline)
        parts = [p.strip() for p in juris.split(";") if p.strip() and p.strip() not in ("Multiple", "Global", "EU", "Europe")]
        isos = []
        for part in parts:
            i = find_country(part)
            if i and i not in isos:
                isos.append(i)
        iso = isos[0] if len(isos) == 1 else None
        if iso is None and not parts:
            iso = find_country(headline)
        sec = None
        for s in sector_s.split(";"):
            if s.strip() in AIAAIC_SECTOR:
                sec = AIAAIC_SECTOR[s.strip()]
                break
        sec = sec or pick(SECTOR, headline + " " + purpose)
        # year only: spread evenly through the year, deterministically
        t = round(yr + 0.02 + 0.96 * stable(r[0]), 4)
        if yr == today.year:
            t = min(t, frac_year(today) - 0.01)
        flags = [k for k, rx in FLAGS if rx.search(text)]
        incidents.append({
            "t": t, "prec": "y", "iso": iso, "harm": harm,
            "tech": pick(TECH, f"{tech_s}. {headline}. {purpose}", "an AI system"), "sector": sec,
            "flags": flags, "src": "aiaaic",
            "ref": int(re.sub(r"\D", "", r[0]) or 0),
            "principle": principle_for(harm, ethic=ethic, response=r[17] if len(r) > 17 else "",
                                       consequence=r[16] if len(r) > 16 else "", flags=flags),
        })
        n_aiaaic_kept += 1

    incidents.sort(key=lambda x: x["t"])

    # ---- encode compactly
    iso_list = sorted({x["iso"] for x in incidents if x["iso"]})
    iso_ix = {k: i for i, k in enumerate(iso_list)}
    flag_names = [k for k, _ in FLAGS]
    internet, _ = load_internet_users()
    counts_end = Counter(x["iso"] for x in incidents if x["iso"])
    rates = []
    wb_missing = []
    seen_missing = set()
    for iso, n in sorted(counts_end.items()):
        if iso not in internet and iso not in seen_missing:
            wb_missing.append(iso)
            seen_missing.add(iso)
        if n >= 5 and iso in internet and internet[iso]["users"] > 0:
            rates.append(n / (internet[iso]["users"] / 1_000_000.0))
    rates.sort()
    heat_breaks = []
    if rates:
        for q in (0.2, 0.4, 0.6, 0.8):
            # Nearest-rank percentile, rounded for a stable legend.
            ix = min(len(rates) - 1, max(0, int(q * len(rates)) - 1 if q * len(rates) >= 1 else 0))
            # Use linear interpolation for a slightly smoother edge.
            pos = q * (len(rates) - 1)
            lo, hi = int(pos), min(len(rates) - 1, int(pos) + 1)
            frac = pos - lo
            heat_breaks.append(round(rates[lo] * (1 - frac) + rates[hi] * frac, 3))
    print("internet users for", len(internet), "codes; missing among reported countries:", wb_missing)
    print("heat breaks (incidents per million internet users):", heat_breaks)

    enc = []
    for x in incidents:
        fl = sum(1 << flag_names.index(k) for k in x["flags"])
        enc.append([x["t"], iso_ix.get(x["iso"], -1), HARMS.index(x["harm"]), TECH_PHRASES.index(x["tech"]),
                    SECTOR_PHRASES.index(x["sector"]) if x["sector"] else -1, fl,
                    0 if x["src"] == "aiid" else 1, x["ref"], 1 if x["prec"] == "y" else 0,
                    PRINCIPLES.index(x["principle"])])

    out = {
        "built": today.isoformat(),
        "fields": ["t", "country", "harm", "tech", "sector", "flags", "src", "ref", "yearOnly", "principle"],
        "harms": [{"id": h, "label": HARM_LABELS[h]} for h in HARMS],
        "principles": [{"id": pr, "label": PRINCIPLE_LABELS[pr]} for pr in PRINCIPLES],
        "tech": TECH_PHRASES, "sectors": SECTOR_PHRASES, "flags": flag_names,
        "countries": iso_list, "asean": ASEAN,
        "capability": capability,
        "incidents": enc,
        "internet": internet,
        "heatBreaks": heat_breaks,
        "stats": {"aiid": n_aiid, "aiaaic_rows": n_aiaaic_rows, "aiaaic_kept": n_aiaaic_kept,
                  "aiaaic_duplicates": n_dupe, "aiaaic_undated": n_aiaaic_nodate,
                  "capability_models": n_models, "total": len(enc),
                  "with_country": sum(1 for x in incidents if x["iso"]),
                  "internet_countries": len(internet),
                  "internet_missing": wb_missing},
    }
    views = countries.pop("_VIEWS")
    world = {"width": 1000, "height": 500, "paths": paths, "views": views,
             "centroids": {k: v for k, v in countries.items()}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tide.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    (OUT / "world.json").write_text(json.dumps(world, separators=(",", ":"), ensure_ascii=False))
    print(json.dumps(out["stats"], indent=1))
    print("harms:", Counter(x["harm"] for x in incidents))
    print("asean:", Counter(x["iso"] for x in incidents if x["iso"] in ASEAN))
    name_check()


BANNED = ("openai chatgpt gpt google gemini bard deepmind anthropic claude llama facebook instagram whatsapp "
          "microsoft copilot bing amazon alexa apple siri tesla waymo cruise uber lyft xai grok mistral midjourney "
          "stable.diffusion stability dall sora tiktok bytedance youtube twitter nvidia ibm watson baidu alibaba "
          "tencent deepseek character.ai replika clearview palantir samsung huawei elevenlabs runway perplexity "
          "snapchat zillow cohere hugging.?face inflection qwen kimi moonshot pika suno udio").split()


def name_check():
    bad = []
    rx = re.compile(r"\b(" + "|".join(BANNED) + r")\b", re.I)
    rx_cs = re.compile(r"\b(Meta|Grab|Apple|Cruise|Gemini|Claude)\b")  # case-sensitive: common words otherwise
    skip_line = ("twitter:card", "twitter:title", "twitter:description", "twitter:image", 'name="twitter')
    for p in list(OUT.glob("*.json")) + list((ROOT / "site").glob("*.html")) + list((ROOT / "site").glob("*.js")):
        txt = p.read_text(encoding="utf-8")
        if p.name == "world.json":
            continue  # country names only
        kept = []
        for i, line in enumerate(txt.splitlines()):
            if any(tok in line for tok in skip_line):
                continue
            kept.append(line)
        body = "\n".join(kept)
        for m in list(rx.finditer(body)) + list(rx_cs.finditer(body)):
            bad.append(f"{p.name}: {m.group(0)}")
    if bad:
        print("NAME CHECK FAILED:", bad[:20])
        sys.exit(2)
    print("name check passed: no lab, product or model names in built files")


if __name__ == "__main__":
    if "--offline" not in sys.argv:
        download_all()
    build()
