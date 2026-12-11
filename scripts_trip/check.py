#!/usr/bin/env python3
"""Checks to pass before pushing a trip site:  python scripts_trip/check.py kyushu2027"""
import re
import subprocess
import sys
from datetime import date, timedelta
from html.parser import HTMLParser

from build import REPO, Trip, daily_page, index_page, is_ride, today_page
from map_data import plan_of

LIMIT_MB = 150
PRIVATE = {
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "flight number": re.compile(r"\b(?:CI|BR|JX|IT|MM|JL|NH|GK|TR|CX|JW|7C|TW|LJ)\s?\d{2,4}\b"),
    "booking code": re.compile(r"(?:訂房|訂位|予約|確認)(?:代號|代碼|編號|番号)\s*[:：]?\s*[A-Z0-9-]{5,}", re.I),
    "phone": re.compile(r"(?<![\d.])(?:\+?81[- ]?|0)\d{1,4}-\d{2,4}-\d{3,4}(?!\d)"),
}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        self.found += [v for k, v in attrs if k in ("href", "src") and v]


def check_days(t):
    start = date.fromisoformat(t.meta["start"])
    if len(t.days) != t.meta["days"]:
        yield f'{len(t.days)} days, trip.json says {t.meta["days"]}'
    for i, d in enumerate(t.days):
        if d["day"] != i + 1 or date.fromisoformat(d["date"]) != start + timedelta(days=i):
            yield f'day {d["day"]}: number or date out of sequence ({d["date"]})'
        if (d["region"] == "rest") == is_ride(d):
            yield f'day {d["day"]}: region {d["region"]} does not fit {d["km"]} km'
        if is_ride(d) and (d["climb_m"] <= 0 or not d["stops"]):
            yield f'day {d["day"]}: riding day without climb or stops'
        for p in d["stops"] + ([d["stay"]] if "stay" in d else []):
            if p not in t.places:
                yield f'day {d["day"]}: {p} is not in places.json'


def check_generated(t):
    """The committed pages are exactly what the data produces, so nobody edited them by hand."""
    want = {"index.html": index_page(t), "today/index.html": today_page(t)}
    want |= {f'daily/day{d["day"]}.html': daily_page(t, d) for d in t.days}
    for rel, text in want.items():
        f = t.root / rel
        if not f.exists() or f.read_text(encoding="utf-8") != text:
            yield f"{rel}: differs from the data, run build.py"
    for f in (t.root / "daily").glob("*.html"):
        if f"daily/{f.name}" not in want:
            yield f"daily/{f.name}: left over page"


def check_map(t):
    """The route map draws today's itinerary: a day whose stops changed needs its line fetched again."""
    have = t.map["days"] if t.map else {}
    for d in filter(is_ride, t.days):
        if have.get(str(d["day"]), {}).get("plan") != plan_of(t, d):
            yield f'day {d["day"]}: the line on the map is missing or out of date, run map_data.py'


def check_links(t):
    for f in t.root.rglob("*.html"):
        p = Links()
        p.feed(f.read_text(encoding="utf-8"))
        for u in p.found:
            if re.match(r"(https?|tel):|#", u):
                continue
            target = (f.parent / u.split("#")[0]).resolve()
            if target.is_dir():
                target /= "index.html"
            if not target.is_file():
                yield f"{f.relative_to(REPO).as_posix()}: broken link {u}"


def check_private(t):
    allowed = {c["tel"] for c in t.emergency["core"]}
    for f in [*t.root.rglob("*.html"), *t.root.rglob("*.json")]:
        text = f.read_text(encoding="utf-8")
        for name, rx in PRIVATE.items():
            for hit in set(rx.findall(text)) - allowed:
                yield f"{f.relative_to(REPO).as_posix()}: looks like a {name}: {hit}"


def check_size(t):
    mb = sum(f.stat().st_size for f in t.root.rglob("*") if f.is_file()) / 1e6
    if mb > LIMIT_MB:
        yield f"{t.slug} is {mb:.0f} MB, limit {LIMIT_MB}"


def check_scope(t):
    """Nothing outside this trip changed. Name intended exceptions with --allow PATH."""
    ok = (f"{t.slug}/", "scripts_trip/", f"planning/{t.slug}/")
    allow = {a for i, a in enumerate(sys.argv) if sys.argv[i - 1] == "--allow"}
    git = lambda *a: subprocess.run(["git", "-c", "core.quotepath=off", *a], cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines()
    for p in {*git("diff", "--name-only", "origin/main"), *git("ls-files", "--others", "--exclude-standard")}:
        if not p.startswith(ok) and p not in allow:
            yield f"changed outside the trip: {p}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    t = Trip(sys.argv[1])
    bad = 0
    for c in (check_days, check_map, check_generated, check_links, check_private, check_size, check_scope):
        errs = list(c(t))
        bad += len(errs)
        print(("FAIL " if errs else "ok   ") + c.__name__, *errs, sep="\n       " if errs else "")
    sys.exit(1 if bad else 0)
