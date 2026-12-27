"""The route map on the index page: one inline SVG, labels on top of it, and a little script to zoom by week.

Lines and coastline come from data/map.json (see map_data.py). Labels are HTML placed by percentage, so
they keep their size while the map scales. Their positions are worked out here, for a narrow phone.
"""
import html
import json
import math

E = html.escape
PHONE = 310                  # CSS px: the narrowest map the labels must fit on
ASPECT = 0.93                # width / height, the same for every view so zooming does not move the page
UNITS = 1000                 # map units per degree of latitude
PADS = [1.2 + i / 50 for i in range(9)]   # how much wider than the route a view may be, tightest first

CSS = """
.map{padding:10px}.map .views{display:flex;gap:4px;margin:0 0 8px}.map .views[hidden]{display:none}
.views button{flex:1 1 0;font:inherit;font-size:13.5px;font-weight:700;padding:8px 0;border:1px solid var(--line);border-radius:9px;background:var(--bg);color:var(--ink);white-space:nowrap;cursor:pointer}
.views button[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:var(--card)}
.map .sum{margin:0 2px 8px;font-size:14px;font-weight:700;font-variant-numeric:tabular-nums}.map .sum small{display:block;font-weight:400;font-size:13px;color:var(--muted)}
.map{--sea:#d9e5ea;--land:#faf8f3;--edge:#c9c3b4;--ferry:#4a6f87}.plot{position:relative;aspect-ratio:.93;border-radius:10px;overflow:hidden;background:var(--sea)}
@media (prefers-color-scheme:dark){.map{--sea:#18232c;--land:#2a2d33;--edge:#474b53;--ferry:#8fb3c9}}
.plot svg{position:absolute;inset:0;width:100%;height:100%;display:block}
.plot path{vector-effect:non-scaling-stroke;fill:none;stroke-linejoin:round;stroke-linecap:round}
.plot .land{fill:var(--land);fill-rule:evenodd;stroke:var(--edge);stroke-width:.6}.plot .edge{stroke:var(--edge);stroke-width:.8;stroke-dasharray:2 3}
.plot .case{stroke:var(--land);stroke-width:6}.plot .ln{stroke:var(--c);stroke-width:3.2}.plot .fy{stroke:var(--ferry);stroke-width:2;stroke-dasharray:1 5}.plot .hit{stroke:transparent;stroke-width:22}
.plot .wk{transition:opacity .25s}.plot .wk.off{opacity:.28}
.lay{position:absolute;inset:0;transition:opacity .2s}.lay[hidden]{display:block;visibility:hidden;opacity:0;transition:none}
.lay>*{position:absolute;white-space:nowrap;line-height:1}
.lb{font-size:12px;font-weight:700;pointer-events:none;text-shadow:0 0 3px var(--land),0 0 3px var(--land),0 0 3px var(--land),0 0 2px var(--land)}
.pt{width:7px;height:7px;margin:-3.5px 0 0 -3.5px;border-radius:50%;background:var(--land);border:2px solid var(--ink);pointer-events:none}
.bg{min-width:22px;height:22px;padding:0 5px;display:grid;place-items:center;border-radius:11px;background:var(--c);color:var(--card);font-size:12px;font-weight:800;text-decoration:none;box-shadow:0 0 0 2px var(--land);font-variant-numeric:tabular-nums}
.bg::after{content:"";position:absolute;inset:-6px}
.map .key{margin:10px 2px 0}.key i.sea{width:16px;height:0;border-radius:0;border-top:2px dotted var(--ferry);vertical-align:middle}.map .meta{margin:8px 2px 0;font-size:12px}
@media (prefers-reduced-motion:reduce){.plot .wk,.lay{transition:none}}
"""

JS = """
(function () {
  var box = document.querySelector('.plot'), svg = box.querySelector('svg'), V = JSON.parse(box.dataset.views);
  var bar = document.querySelector('.views'), btn = bar.querySelectorAll('button'), sum = document.querySelectorAll('.sum');
  var lay = box.querySelectorAll('.lay'), wk = box.querySelectorAll('.wk'), now = V[0], cur = 0, raf = 0;
  var calm = matchMedia('(prefers-reduced-motion: reduce)');
  function show(i) { lay.forEach(function (l, k) { l.hidden = k !== i; }); }
  function go(i) {
    if (i === cur) return;
    cur = i; show(-1); cancelAnimationFrame(raf);
    btn.forEach(function (b, k) { b.setAttribute('aria-pressed', k === i); });
    sum.forEach(function (s, k) { s.hidden = k !== i; });
    wk.forEach(function (w) { w.classList.toggle('off', i > 0 && +w.dataset.w !== i); });
    var a = now, z = V[i], t0 = performance.now(), ms = calm.matches ? 0 : 420;
    (function step(t) {
      var p = ms ? Math.min(1, Math.max(0, (t - t0) / ms)) : 1, e = p * p * (3 - 2 * p);
      now = a.map(function (v, k) { return v + (z[k] - v) * e; });
      svg.setAttribute('viewBox', now.join(' '));
      if (p < 1) raf = requestAnimationFrame(step); else show(i);
    })(t0);
  }
  bar.hidden = false;
  btn.forEach(function (b, i) { b.addEventListener('click', function () { go(i); }); });
  box.addEventListener('click', function (ev) {
    var a = ev.target.closest('[data-w]'), w = a && +a.dataset.w;
    if (a && w !== cur) { ev.preventDefault(); go(w); }
  });
})();
"""


class Frame:
    """Degrees to map units."""

    def __init__(self, pts):
        self.x0, self.y1 = min(p[0] for p in pts), max(p[1] for p in pts)
        self.k = math.cos(math.radians((min(p[1] for p in pts) + self.y1) / 2))

    def __call__(self, p):
        return ((p[0] - self.x0) * self.k * UNITS, (self.y1 - p[1]) * UNITS)

    def degrees(self, q):
        return (q[0] / self.k / UNITS + self.x0, self.y1 - q[1] / UNITS)


def path(pts, close=False):
    """Relative integer moves; separators are always written so digits never run into a phone-like pattern."""
    out, last = [], None
    for x, y in pts:
        q = (round(x), round(y))
        if last is None:
            out.append(f"M{q[0]} {q[1]}l")
        elif q != last:
            out.append(f"{q[0] - last[0]} {q[1] - last[1]} ")
        last = q
    return "".join(out).rstrip() + ("z" if close else "") if len(out) > 1 else ""


def view(pts, least, pad):
    """A box with the map's proportions around the points, never closer than `least` units wide."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = (max(xs) - min(xs)) * pad, (max(ys) - min(ys)) * (pad - .04)
    w = max(w, h * ASPECT, least)
    h = w / ASPECT
    return [round((min(xs) + max(xs) - w) / 2), round((min(ys) + max(ys) - h) / 2), round(w), round(h)]


def riding_weeks(weeks):
    """The weeks the map can zoom to: a week of only rest or reserve days has no line to show."""
    return [w for w in weeks if any(d["km"] > 0 for d in w)]


def layout(days, legs, weeks):
    """The projection, each day's projected legs, and the choice of views for the whole trip and for every week."""
    f = Frame([p for ls in legs.values() for leg in ls for p in next(iter(leg.values()))])
    rides = {int(n): [(kind, [f(p) for p in pts]) for leg in ls for kind, pts in leg.items()] for n, ls in legs.items()}
    pts = lambda some: [p for d in some for _, ln in rides.get(d["day"], []) for p in ln]
    return f, rides, [[view(pts(some), least, p) for p in PADS] for some, least in [(days, 0), *((w, 900) for w in weeks)]]


# ---------------------------------------------------------------- label placement

class Layer:
    """Places labels one by one, each where it covers the least of the route and nothing placed before."""

    SIDES = {"r": (1, 0), "l": (-1, 0), "t": (0, -1), "b": (0, 1), "tr": (.8, -.9), "tl": (-.8, -.9), "br": (.8, .9), "bl": (-.8, .9)}

    def __init__(self, box, lines):
        self.box, self.s, self.boxes, self.html = box, PHONE / box[2], [], []
        self.bad = 0                          # how far this layer is from ideal: missing names, numbers pushed away
        self.h = PHONE / ASPECT
        self.ink = [q for ln in lines for q in self.walk([self.px(p) for p in ln])]

    def px(self, p):
        return ((p[0] - self.box[0]) * self.s, (p[1] - self.box[1]) * self.s)

    @staticmethod
    def walk(pts, step=4):
        """Evenly spaced points along a line."""
        out, left = pts[:1], step
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = math.hypot(x1 - x0, y1 - y0)
            while n and left <= n:
                out.append((x0 + (x1 - x0) * left / n, y0 + (y1 - y0) * left / n))
                left += step
            left -= n
        return out

    def cost(self, b, pad=1):
        x0, y0, x1, y1 = b
        if x0 < 1 or y0 < 1 or x1 > PHONE - 1 or y1 > self.h - 1:
            return None
        if any(x0 < c[2] + pad and c[0] < x1 + pad and y0 < c[3] + pad and c[1] < y1 + pad for c in self.boxes):
            return None
        return sum(x0 - 2 < x < x1 + 2 and y0 - 2 < y < y1 + 2 for x, y in self.ink)

    def pin(self, w, h, spots):
        """Best (cost, order, box, spot) for a w x h box, or None if nothing is free."""
        best = None
        for i, (cx, cy, spot) in enumerate(spots):
            b = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            c = self.cost(b)
            if c is not None and (best is None or (c, i) < best[:2]):
                best = (c, i, b, spot)
        return best

    def at(self, x, y):
        return f"left:{x / PHONE * 100:.2f}%;top:{y / self.h * 100:.2f}%"

    def around(self, p, w, h, gaps):
        x, y = p
        return [(x + sx * (w / 2 + g), y + sy * (h / 2 + g), (sx * (w / 2 + g), sy * (h / 2 + g))) for g in gaps for sx, sy in self.SIDES.values()]

    def dot(self, p):
        """Reserve the spot now, so nothing lands on it; names() draws the ones it can label."""
        x, y = self.px(p)
        self.boxes.append((x - 4, y - 4, x + 4, y + 4))

    def free(self, p):
        x, y = self.px(p)
        return self.cost((x - 4, y - 4, x + 4, y + 4), 0) is not None

    def mark(self, p):
        self.html.append(f'<i class="pt" style="{self.at(*self.px(p))}"></i>')

    def place(self, w, h, choices, cls, tag, rest):
        """Use the first group of spots that has room. `rest` is the remainder of the start tag and the text."""
        best = next(filter(None, (self.pin(w, h, spots) for spots in choices)), None)
        if not best:
            return False
        _, _, b, (dx, dy) = best
        self.boxes.append(b)
        self.bad += (dx * dx + dy * dy) / 20 if cls == "bg" else 0
        x, y = (b[0] + b[2]) / 2 - dx, (b[1] + b[3]) / 2 - dy      # the point itself; the px offset goes in the transform
        self.html.append(f'<{tag} class="{cls}" style="{self.at(x, y)};transform:translate(calc(-50% + {dx:.0f}px),calc(-50% + {dy:.0f}px)){rest}</{tag}>')
        return True

    def name(self, p, text, gaps=(5, 9)):
        q = self.px(p)
        w = sum(12.2 if ord(c) > 255 else 7 for c in text)
        ok = self.place(w, 13, [self.around(q, w, 13, gaps)], "lb", "span", f'">{E(text)}')
        self.bad += 0 if ok else 100
        return ok

    def badge(self, choices, text, href, color, week, label):
        w = max(22, 10 + sum(12.2 if ord(c) > 255 else 7.5 for c in text))
        return self.place(w, 22, choices, "bg", "a", f';--c:var(--{color})" href="{href}" data-w="{week}" aria-label="{E(label)}">{E(text)}')

    def on_or_beside(self, line):
        """Spots on a line, then, where the line is too short for that, right next to it."""
        on = [self.px(p) for p in along(line, SHARES)]
        return [[(*q, (0, 0)) for q in on]] + [[s for q in on for s in self.around(q, 22, 22, (g,))] for g in (3, 9, 16, 24)]


def along(pts, shares):
    """Points part of the way along a line."""
    n = [0]
    for a, b in zip(pts, pts[1:]):
        n.append(n[-1] + math.dist(a, b))
    out = []
    for u in shares:
        want = u * n[-1]
        i = next(i for i in range(1, len(n)) if n[i] >= want)
        f = (want - n[i - 1]) / ((n[i] - n[i - 1]) or 1)
        out.append((pts[i - 1][0] + f * (pts[i][0] - pts[i - 1][0]), pts[i - 1][1] + f * (pts[i][1] - pts[i - 1][1])))
    return out


SHARES = [.5, .45, .55, .4, .6, .35, .65, .3, .7, .25, .75, .2, .8]


# ---------------------------------------------------------------- the section

def section(t, md, totals):
    m, unit, wk = t.map, t.unit, riding_weeks(t.groups())
    f, rides, choices = layout(t.days, {n: d["legs"] for n, d in m["days"].items()}, wk)
    spot = lambda name: f((t.places[name]["lon"], t.places[name]["lat"]))
    lines = {n: [p for k, p in legs if k == "ride"] for n, legs in rides.items()}
    every = [p for legs in rides.values() for _, p in legs]

    def whole_trip(box):
        """Week pills, then the start, the rest towns and the other overnight towns while there is room."""
        lay = Layer(box, every)
        rest = [d["stay"] for d in t.days if d["region"] == "rest" and "stay" in d]
        start = next(d["stops"][0] for d in t.days if d["stops"])   # the trip may open with an arrival day
        names = list(dict.fromkeys([start, *rest, *(d["stay"] for d in t.days if "stay" in d)]))
        for n in names:
            lay.dot(spot(n))
        for i, w in enumerate(wk, 1):
            ride = [p for d in w for ln in lines.get(d["day"], []) for p in ln]
            color = next(d["region"] for d in w if d["day"] in lines)
            lay.badge(lay.on_or_beside(ride), f"第{i}{unit}", f"#week{i}", color, i, f"放大第 {i} {unit}")
        for n in names:
            if lay.name(spot(n), n.split("（")[0], (5,)):
                lay.mark(spot(n))
        return lay

    def one_week(box, i, w):
        """The overnight towns, then the day numbers, then the stops on the way while there is room."""
        lay, seen, last = Layer(box, every), {}, None
        for s in [d["stay"] for d in w if "stay" in d] + [s for d in w for s in d["stops"]]:
            q = tuple(map(round, spot(s)))
            if q not in seen or len(s) < len(seen[q]):       # two names for one spot: keep the shorter
                seen[q] = s
        overnight = {tuple(map(round, spot(d["stay"]))) for d in w if "stay" in d}
        for q in overnight:
            lay.dot(q)
        for q, s in seen.items():
            if q in overnight:
                lay.mark(q)
                lay.name(q, s.split("（")[0])
        for d in w:
            n = d["day"]
            last = spot(d["stay"]) if "stay" in d else last
            if n in lines:
                where = lay.on_or_beside(max(lines[n], key=lambda ln: sum(map(math.dist, ln, ln[1:]))))
            else:
                where = [lay.around(lay.px(last), 22, 22, (g,)) for g in (5, 12, 20)]
            if not lay.badge(where, str(n), f"daily/day{n}.html", d["region"], i, f'Day {n} {d["route"]}'):
                lay.bad += 1000
        ideal = lay.bad
        for q, s in seen.items():
            if q not in overnight and lay.free(q) and lay.name(q, s):
                lay.mark(q)
                lay.dot(q)
        lay.bad = ideal + (lay.bad - ideal) / 20             # a stop without a name matters much less
        return lay

    layers = [min(map(whole_trip, choices[0]), key=lambda x: x.bad)]
    layers += [min((one_week(box, i, w) for box in choices[i]), key=lambda x: x.bad) for i, w in enumerate(wk, 1)]
    if any(x.bad >= 1000 for x in layers[1:]):
        raise SystemExit("route map: a day number does not fit")
    views = [x.box for x in layers]

    groups = ""
    for i, w in enumerate(wk, 1):
        g = ""
        for d in w:
            for kind, pts in rides.get(d["day"], []):
                p = path(pts)
                if kind == "ferry":
                    g += f'<path class="fy" d="{p}"/>'
                else:
                    g += (f'<a href="daily/day{d["day"]}.html" data-w="{i}" tabindex="-1" style="--c:var(--{d["region"]})">'
                          f'<path class="hit" d="{p}"/><path class="case" d="{p}"/><path class="ln" d="{p}"/></a>')
        groups += f'<g class="wk" data-w="{i}">{g}</g>'
    land = "".join(path(map(f, r), True) for r in m["land"])
    edge = "".join(path(map(f, r)) for r in m["borders"])

    whole, up = totals(t.days)
    first = f'{md(t.days[0])}–{md(t.days[-1])}・{whole:,} km・爬升 {up:,} m'
    sums = f'<p class="sum">全程 {first}<small>點「第幾{unit}」放大，再點號碼看當天。</small></p>'
    for i, w in enumerate(wk, 1):
        k, u = totals(w)
        sums += f'<p class="sum" hidden>第 {i} {unit} {md(w[0])}–{md(w[-1])}・{k:,} km・爬升 {u:,} m<small>號碼是第幾天，點了看當天。</small></p>'
    buttons = "".join(f'<button type="button" aria-pressed="{str(i == 0).lower()}">{"全程" if not i else f"第{i}{unit}"}</button>' for i in range(len(wk) + 1))
    key = "".join(f'<span><i style="background:var(--{k})"></i>{E(r["label"])}</span>' for k, r in t.meta["regions"].items())
    if any(kind == "ferry" for legs in rides.values() for kind, _ in legs):
        key += '<span><i class="sea"></i>渡輪</span>'
    labels = "".join(f'<div class="lay"{" hidden" if i else ""}>{"".join(x.html)}</div>' for i, x in enumerate(layers))
    return (f'<section class="map"><div class="views" hidden role="group" aria-label="地圖範圍">{buttons}</div><div aria-live="polite">{sums}</div>'
            f'<div class="plot" data-views="{json.dumps(views, separators=(",", ":"))}">'
            f'<svg viewBox="{" ".join(map(str, views[0]))}" preserveAspectRatio="xMidYMid slice" role="img" aria-label="{E(t.meta["title"])}路線地圖">'
            f'<path class="land" d="{land}"/><path class="edge" d="{edge}"/>{groups}</svg>{labels}</div>'
            f'<div class="key">{key}</div>'
            f'<p class="meta">{E(t.meta["map"]["credit"])}</p>'
            f'</section>\n<script>{JS}</script>\n')
