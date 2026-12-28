#!/usr/bin/env python3
"""Fetch the lines and coastline for the route map, and save them in <trip>/data/map.json.

    python scripts_trip/map_data.py kyushu2027          # fetch days whose stops changed
    python scripts_trip/map_data.py kyushu2027 1 10 21  # fetch these days again
    python scripts_trip/map_data.py kyushu2027 --land   # fetch the coastline again

This is the only trip script that uses the network. Tracks come from BRouter and follow each
day's "stops"; data/legs.json overrides a day that needs a ferry, another BRouter profile or an
extra point. They are for drawing only: the distances on the site are the NAVITIME ones in days.json.
The coastline source is "map" in data/trip.json.
"""
import io
import json
import math
import sys
import tarfile
import time
import urllib.error
import urllib.request

from build import Trip, is_ride
from route_map import layout, riding_weeks

MARGIN = 0.05            # degrees of map kept beyond what the views show
TRACK_TOL, LAND_TOL = 0.0008, 0.0010   # degrees, about 80 m and 100 m
MIN_ISLAND = 6e-5        # square degrees, about 0.6 km2


def fetch(url, member=None):
    """The JSON at a URL, or the JSON file `member` inside the .tgz there."""
    req = urllib.request.Request(url, headers={"User-Agent": "trip-route-map/1.0"})
    for wait in (3, 8, 0):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
            if member:
                with tarfile.open(fileobj=io.BytesIO(body)) as tar:
                    return json.load(tar.extractfile(member))
            return json.loads(body)
        except (urllib.error.URLError, TimeoutError) as e:
            err = e
            time.sleep(wait)
    raise SystemExit(f"could not fetch {url}: {err}")


def simplify(pts, tol):
    """Douglas-Peucker, without recursion."""
    keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x0, y0), (x1, y1) = pts[a], pts[b]
        dx, dy = x1 - x0, y1 - y0
        n, best, at = dx * dx + dy * dy, tol, None
        for i in range(a + 1, b):
            x, y = pts[i]
            u = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / n)) if n else 0
            d = math.hypot(x - x0 - u * dx, y - y0 - u * dy)
            if d > best:
                best, at = d, i
        if at is not None:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [pts[i] for i in sorted(keep)]


def short(pts):
    return [[round(x, 4), round(y, 4)] for x, y in pts]


# ---------------------------------------------------------------- tracks

def legs_of(t, d):
    return t.legs.get(str(d["day"])) or [{"ride": d["stops"]}]


def spots(t, names):
    return [(t.places[n]["lon"], t.places[n]["lat"]) if isinstance(n, str) else (n[1], n[0]) for n in names]


def plan_of(t, d):
    """What a day's lines were asked for. If this changes, the saved lines are out of date."""
    return json.dumps([[leg.get("profile", ""), *spots(t, leg.get("ride") or leg["ferry"])] for leg in legs_of(t, d)])


def fetch_day(t, d):
    out, km = [], 0
    for leg in legs_of(t, d):
        if "ferry" in leg:
            out.append({"ferry": short(spots(t, leg["ferry"]))})
            continue
        at = "|".join(f"{x},{y}" for x, y in spots(t, leg["ride"]))
        f = fetch(f"https://brouter.de/brouter?lonlats={at}&profile={leg.get('profile', 'trekking')}&alternativeidx=0&format=geojson")["features"][0]
        out.append({"ride": short(simplify([p[:2] for p in f["geometry"]["coordinates"]], TRACK_TOL))})
        km += int(f["properties"]["track-length"]) / 1000
        time.sleep(1)
    print(f'  day {d["day"]}: {km:.1f} km drawn, {d["km"]:g} km in days.json ({km / d["km"] - 1:+.0%})')
    return out


# ---------------------------------------------------------------- coastline

def clip(ring, box):
    """Cut a closed ring to the box (Sutherland-Hodgman)."""
    for axis, limit, sign in ((0, box[0], 1), (0, box[2], -1), (1, box[1], 1), (1, box[3], -1)):
        out = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            ina, inb = sign * (a[axis] - limit) >= 0, sign * (b[axis] - limit) >= 0
            if ina:
                out.append(a)
            if ina != inb:
                u = (limit - a[axis]) / (b[axis] - a[axis])
                out.append([a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1])])
        ring = out
        if not ring:
            break
    return ring


def area(r):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))) / 2


def fetch_land(src, box):
    """Prefecture or county shapes. Neighbours share TopoJSON arcs, so simplifying arc by arc leaves no gaps."""
    topo = fetch(src["url"], src.get("member"))
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            pts.append([x * sx + tx, y * sy + ty])
        arcs.append(simplify(pts, LAND_TOL))
    rings, used = [], {}
    for obj in [topo["objects"][src["object"]]] if "object" in src else topo["objects"].values():
        for g in obj["geometries"]:
            for poly in g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]:
                for part in poly:      # holes too: a city inside a county fills its hole (the map uses evenodd)
                    ring = []
                    for i in part:
                        k = i if i >= 0 else ~i
                        used[k] = used.get(k, 0) + 1
                        ring += arcs[i] if i >= 0 else arcs[k][::-1]
                    ring = clip(ring, box)
                    if len(ring) > 3 and area(ring) > MIN_ISLAND:
                        rings.append(short(ring))
    inside = lambda p: box[0] < p[0] < box[2] and box[1] < p[1] < box[3]
    borders = [short(arcs[k]) for k, n in used.items() if n > 1 and any(map(inside, arcs[k]))]
    return rings, borders


def main(t, want, land):
    f = t.root / "data" / "map.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"days": {}}
    m = {"days": {}}
    for d in filter(is_ride, t.days):
        k = str(d["day"])
        plan = plan_of(t, d)
        have = old["days"].get(k)
        fresh = have and have["plan"] == plan and d["day"] not in want
        m["days"][k] = have if fresh else {"plan": plan, "legs": fetch_day(t, d)}
    frame, _, views = layout(t.days, {n: d["legs"] for n, d in m["days"].items()}, riding_weeks(t.groups()))
    xs, ys = zip(*(frame.degrees(q) for v in views for x, y, w, h in v for q in ((x, y), (x + w, y + h))))
    box = [round(v, 2) for v in (min(xs) - MARGIN, min(ys) - MARGIN, max(xs) + MARGIN, max(ys) + MARGIN)]
    if land or old.get("box") != box:
        m["land"], m["borders"] = fetch_land(t.meta["map"]["land"], box)
    else:
        m["land"], m["borders"] = old["land"], old["borders"]
    m["box"] = box
    f.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"{f.name}: {len(m['days'])} days, {len(m['land'])} land shapes, {f.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Trip(sys.argv[1]), {int(a) for a in sys.argv[2:] if a.isdigit()}, "--land" in sys.argv)
