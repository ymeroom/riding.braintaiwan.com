#!/usr/bin/env python3
"""Build a trip site from <trip>/data/*.json.

    python scripts_trip/build.py kyushu2027              # write the pages
    python scripts_trip/build.py kyushu2027 --checklist  # print rows for the claude.ai checklist

Every page is generated: change the data and re-run, never edit the HTML.
Writes only inside the trip folder, and never into its data/.

What differs between countries is set in data/trip.json:
    regions      {key: {label, light, dark, code}}; colours for light and dark mode, code for the checklist.
                 "rest" is required: it marks the days without riding
    timezone     {name, utc_offset}, for the "today" page
    map          {land: {url, member, object}, credit}; member is the file inside a .tgz, object the
                 TopoJSON object to draw (without it, all of them)
    segments     optional [{title}]: a trip ridden in several goes. Every day then has "segment" (1, 2, ...),
                 dates may jump between segments, and the site is grouped by segment instead of by week
    bike_phrase, checklist   optional
In places.json and in a hotel, "ja" and "romaji" are optional.
"""
import html
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

import route_map

REPO = Path(__file__).resolve().parents[1]
E = html.escape
WEEKDAY = "一二三四五六日"


class Trip:
    def __init__(self, slug):
        self.slug = slug
        self.root = REPO / slug
        self.meta = self.load("trip")
        self.days = self.load("days")
        self.places = self.load("places")
        self.emergency = self.load("emergency")
        self.legs = self.load("legs")
        self.spots = self.load("spots") if (self.root / "data" / "spots.json").exists() else None
        self.map = self.load("map") if (self.root / "data" / "map.json").exists() else None

    @property
    def unit(self):
        """What the days are grouped by, as the reader sees it."""
        return "段" if "segments" in self.meta else "週"

    def groups(self):
        if "segments" in self.meta:
            return [[d for d in self.days if d.get("segment") == i] for i in range(1, len(self.meta["segments"]) + 1)]
        return [self.days[i:i + 7] for i in range(0, len(self.days), 7)]

    def load(self, name):
        return json.loads((self.root / "data" / f"{name}.json").read_text(encoding="utf-8"))

    def write(self, rel, text):
        root, p = self.root.resolve(), (self.root / rel).resolve()
        if not p.is_relative_to(root) or p.is_relative_to(root / "data"):
            raise ValueError(f"refusing to write outside the generated pages: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- helpers

def num(x):
    return f"{x:g}"


def md(d):
    t = date.fromisoformat(d["date"])
    return f"{t.month}/{t.day}"


def weekday(d):
    return WEEKDAY[date.fromisoformat(d["date"]).weekday()]


def totals(days):
    return round(sum(d["km"] for d in days)), sum(d["climb_m"] for d in days)


def is_ride(d):
    return d["km"] > 0


def gmap(query):
    return f"https://www.google.com/maps/search/?api=1&query={quote(query)}"


def local_name(x):
    """The name to show or say to locals, when it is written differently from ours."""
    return f'{E(x["ja"])}（{E(x["romaji"])}）' if x.get("ja") else ""


def tel(t):
    return f'<a class="tel" href="tel:{E(t.replace("-", ""))}">{E(t)}</a>'


# ---------------------------------------------------------------- page shell

CSS = """
:root{--bg:#f6f4ef;--card:#fff;--ink:#1d1f24;--muted:#61656e;--line:#e2ddd2;--accent:#b8442c;--accent-ink:#fff;--blue:#27405f;--chip:#efe9dd;@light@color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#15171b;--card:#1f2228;--ink:#eceae5;--muted:#a3a6ad;--line:#33363d;--accent:#e2735b;--accent-ink:#15171b;--blue:#9db7d6;--chip:#2a2d34;@dark@color-scheme:dark}}
*{box-sizing:border-box;min-width:0}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 -apple-system,"PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif}
main,.top .row{max-width:640px;margin:0 auto}
main{padding:14px max(14px,env(safe-area-inset-right,0px)) 40px max(14px,env(safe-area-inset-left,0px));display:flex;flex-direction:column;gap:14px}
.top{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 14px}
.top .row{display:flex;justify-content:space-between;align-items:center;gap:8px}
.top a{color:var(--ink);text-decoration:none;font-size:14px;padding:6px 10px;border:1px solid var(--line);border-radius:999px;background:var(--card)}
.top .d{font-weight:800;font-size:15px}.top .gap{width:68px}
h1{margin:2px 0 0;font-size:25px;line-height:1.25;text-wrap:balance}
header p{margin:4px 0 0;color:var(--muted);font-size:14.5px}
section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}
h2{margin:0 0 10px;font-size:17px;display:flex;gap:4px 8px;align-items:baseline;flex-wrap:wrap}
h2 small{font-weight:400;color:var(--muted);font-size:13px}
.meta{color:var(--muted);font-size:13px;margin:8px 0 0}
.warn{margin:10px 0 0;padding:8px 12px;border-left:4px solid var(--accent);background:var(--chip);border-radius:6px;font-size:14px}
.big{margin:0;font-size:18px;font-weight:700}
ul,ol{list-style:none;margin:0;padding:0}
.stops li{display:flex;align-items:center;gap:10px;padding:10px 0;border-top:1px solid var(--line)}
.stops li:first-child{border-top:0}
.what{flex:1;display:flex;flex-direction:column}.what span{font-size:13.5px;color:var(--muted)}
a.go{flex:none;font-size:14px;font-weight:700;text-decoration:none;color:var(--accent-ink);background:var(--accent);border-radius:10px;padding:10px 12px;min-width:56px;text-align:center}
a.tel{color:var(--blue);font-weight:800;font-size:17px}
.sos{display:flex;flex-direction:column;gap:8px}.sos li{display:flex;flex-direction:column}.sos span{font-size:13.5px;color:var(--muted)}
details{margin-top:12px}summary{cursor:pointer;font-weight:700;font-size:14.5px}details p{margin:6px 0 0}
.tally{display:flex;gap:12px 28px;flex-wrap:wrap;margin-top:12px}.tally b{display:block;font-size:26px;line-height:1.15;font-variant-numeric:tabular-nums}.tally span{font-size:13px;color:var(--muted)}
.links{display:flex;flex-wrap:wrap;gap:8px}.links a{flex:1 1 180px;text-align:center;padding:12px;border-radius:12px;background:var(--card);border:1px solid var(--line);color:var(--ink);text-decoration:none;font-weight:700}
.links a.main{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.days a{display:grid;grid-template-columns:72px minmax(0,1fr) auto;gap:2px 10px;padding:10px 0 10px 10px;border-top:1px solid var(--line);border-left:4px solid var(--c);color:var(--ink);text-decoration:none}
.days li:first-child a{border-top:0}.days .n{font-weight:800;font-size:14px;white-space:nowrap}.days .n small,.days .r small{display:block;font-weight:400;color:var(--muted);font-size:13px}
.days .r{font-weight:600;font-size:15px}.days .q{text-align:right;font-weight:700;font-size:14px;white-space:nowrap;font-variant-numeric:tabular-nums}.days .q small{display:block;font-weight:400;color:var(--muted)}
.key{display:flex;gap:6px 14px;flex-wrap:wrap;font-size:13px;color:var(--muted)}.key i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
a:focus-visible,summary:focus-visible{outline:3px solid var(--blue);outline-offset:2px}
"""


def base_css(t):
    css = CSS
    for mode in ("light", "dark"):
        css = css.replace(f"@{mode}@", "".join(f"--{k}:{r[mode]};" for k, r in t.meta["regions"].items()))
    return css


def shell(t, title, desc, body, css=""):
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<style>{base_css(t)}{css}</style></head><body>
{body}
</body></html>
"""


# ---------------------------------------------------------------- daily page

def sec_route(t, d):
    rows = ""
    for key in d["stops"]:
        p = t.places[key]
        name = local_name(p)
        rows += (f'<li><div class="what"><b>{E(key)}</b>{f"<span>{name}</span>" if name else ""}</div>'
                 f'<a class="go" href="{E(gmap(p["query"]))}" target="_blank" rel="noopener" aria-label="在地圖打開 {E(key)}">地圖</a></li>')
    note = f'<p class="meta">{E(d["note"])}</p>' if d["note"] else ""
    warn = f'<p class="warn">里程待重查：{E(d["recheck"])}。</p>' if d.get("recheck") else ""
    return (f'<section id="route"><h2>路線 <small>{num(d["km"])} km・爬升 {d["climb_m"]} m</small></h2>'
            f'<ol class="stops">{rows}</ol>{note}{warn}</section>')


def sec_spots(t, d):
    """What to see and film today; the first spot is the main shot. Days without an entry show nothing."""
    s = t.spots["days"].get(str(d["day"])) if t.spots else None
    if not s:
        return ""
    rows = "".join(f'<li><div class="what"><b>{E(x["name"])}</b><span>{E(x["note"])}</span></div>'
                   f'<a class="go" href="{E(gmap(x["query"]))}" target="_blank" rel="noopener" aria-label="在地圖打開 {E(x["name"])}">地圖</a></li>'
                   for x in s["spots"])
    care = f'<p class="warn">{E(s["care"])}</p>' if s.get("care") else ""
    return (f'<section id="spots"><h2>今天的亮點 <small>日出 {E(s["sunrise"])}・日落 {E(s["sunset"])}</small></h2>'
            f'<ul class="stops">{rows}</ul>{care}<p class="meta">時間和票價查於 {E(t.spots["checked"])}，出發前再確認。</p></section>')


def sec_stay(t, d):
    if "stay" not in d:
        return ""
    p, h, b = t.places[d["stay"]], d.get("hotel"), t.meta.get("bike_phrase")
    if h:
        romaji = f'<p class="meta">{E(h["romaji"])}</p>' if h.get("romaji") else ""
        body = f'<p class="big">{E(h["name"])}</p>{romaji}<p class="meta">{E(h["note"])}</p>'
    else:
        body = f'<p class="big">{E(d["stay"])}</p><p class="meta">{"・".join(filter(None, (local_name(p), "住宿還沒訂")))}</p>'
    ask = (f'<details><summary>問能不能停單車</summary><p lang="ja">{E(b["ja"])}</p><p class="meta">{E(b["romaji"])}</p>'
           f'<p class="meta">{E(b["zh"])}</p></details>') if b else ""
    return f'<section id="stay"><h2>今晚住宿</h2>{body}{ask}</section>'


def sec_sos(t):
    e = t.emergency
    rows = "".join(f'<li>{tel(c["tel"])}<span>{E(c["label"])}：{E(c["when"])}</span></li>' for c in e["core"])
    return (f'<section id="sos"><h2>緊急電話</h2><ul class="sos">{rows}</ul>'
            f'<p class="meta">{E(e["report"])}號碼查證日期 {E(e["verified"])}。</p></section>')


def daily_page(t, d):
    n, last = d["day"], len(t.days)
    prev_ = f'<a href="day{n - 1}.html">← Day {n - 1}</a>' if n > 1 else '<span class="gap"></span>'
    next_ = f'<a href="day{n + 1}.html">Day {n + 1} →</a>' if n < last else '<span class="gap"></span>'
    sub = f'{num(d["km"])} km・爬升 {d["climb_m"]} m' if is_ride(d) else (d["note"] or "不騎車")
    body = (f'<div class="top"><div class="row">{prev_}<span class="d">Day {n}・{md(d)}（{weekday(d)}）</span>{next_}</div></div>\n'
            f'<main><header><h1>{E(d["route"])}</h1><p>{E(sub)}</p></header>\n'
            + (sec_route(t, d) if is_ride(d) else "") + sec_spots(t, d) + sec_stay(t, d) + sec_sos(t)
            + '\n<footer class="links"><a href="../index.html">31 天總覽</a></footer></main>'.replace("31", str(last)))
    return shell(t, f'Day {n} {d["route"]}', f'{t.meta["title"]} Day {n}：{d["route"]}', body)


# ---------------------------------------------------------------- index and today

def index_page(t):
    km, up = totals(t.days)
    rides = [d for d in t.days if is_ride(d)]
    checklist = f'<a href="{E(t.meta["checklist"])}" target="_blank" rel="noopener">勾選頁（本人用）</a>' if t.meta.get("checklist") else ""
    body = (f'<main><header><h1>{E(t.meta["title"])}</h1><p>{E(t.meta["subtitle"])}<br>{md(t.days[0])}–{md(t.days[-1])}</p>'
            f'<div class="tally"><div><b>{km:,}</b><span>km</span></div><div><b>{up:,}</b><span>爬升 m</span></div>'
            f'<div><b>{len(rides)}</b><span>騎行日／共 {len(t.days)} 天</span></div></div></header>\n'
            f'<nav class="links"><a class="main" href="today/">今日重點</a>{checklist}</nav>\n'
            + (route_map.section(t, md, totals) if t.map else ""))
    for i, w in enumerate(t.groups(), 1):
        title = f'：{E(t.meta["segments"][i - 1]["title"])}' if "segments" in t.meta else ""
        k, u = totals(w)
        rows = ""
        for d in w:
            q = f'{num(d["km"])} km<small>↑ {d["climb_m"]} m</small>' if is_ride(d) else ""
            note = "　".join(x for x in (d["note"], "里程待重查" if d.get("recheck") else "") if x)
            rows += (f'<li><a href="daily/day{d["day"]}.html" style="--c:var(--{d["region"]})"><span class="n">Day {d["day"]}<small>{md(d)}（{weekday(d)}）</small></span>'
                     f'<span class="r">{E(d["route"])}{f"<small>{E(note)}</small>" if note else ""}</span><span class="q">{q}</span></a></li>')
        body += (f'<section id="week{i}"><h2>第 {i} {t.unit}{title} <small>{md(w[0])}–{md(w[-1])}・{k:,} km・爬升 {u:,} m</small></h2><ol class="days">{rows}</ol></section>\n')
    recheck = "、".join(str(d["day"]) for d in t.days if d.get("recheck"))
    src = t.meta["source"] + (f"（Day {recheck} 除外，待重查）" if recheck else "")
    body += (f'<p class="meta">{E(src)}。</p>\n<footer class="links"><a href="../index.html">2026 東京單車旅行</a></footer></main>')
    return shell(t, t.meta["title"], f'{t.meta["title"]}：{t.meta["subtitle"]}，{len(t.days)} 天 {km:,} km', body, route_map.CSS)


def today_page(t):
    """Shows today's page (the trip's local time) in place, so a home-screen bookmark keeps working every day.

    Between two segments it shows the first day of the next one.
    """
    s, n, zone = date.fromisoformat(t.meta["start"]), len(t.days), t.meta["timezone"]
    if "segments" in t.meta:
        pick = f"""  var days = {json.dumps([d["date"] for d in t.days])};
  var today = new Date(Date.now() + {zone["utc_offset"]} * 3600 * 1000).toISOString().slice(0, 10);
  var n = days.filter(function (d) {{ return d < today; }}).length + 1;
  n = Math.min(days.length, n);"""
    else:
        pick = f"""  var start = Date.UTC({s.year}, {s.month - 1}, {s.day}), last = {n};
  var jst = new Date(Date.now() + {zone["utc_offset"]} * 3600 * 1000);
  var today = Date.UTC(jst.getUTCFullYear(), jst.getUTCMonth(), jst.getUTCDate());
  var n = Math.min(last, Math.max(1, Math.round((today - start) / 86400000) + 1));"""
    links = "".join(f'<a href="../daily/day{d["day"]}.html">Day {d["day"]}</a>' for d in t.days)
    body = f"""<main><h1>今日重點</h1><p id="msg">正在打開今天的行程…</p><nav class="links">{links}</nav></main>
<script>
(function () {{
{pick}
  fetch('../daily/day' + n + '.html', {{ cache: 'no-cache' }})
    .then(function (r) {{ if (!r.ok) throw new Error(r.status); return r.text(); }})
    .then(function (page) {{
      page = page.replace(/href="day(\\d+)\\.html"/g, 'href="../daily/day$1.html"');
      document.open(); document.write(page); document.close();
    }})
    .catch(function () {{ document.getElementById('msg').textContent = '讀取失敗，請直接點下面的天數。'; }});
}})();
</script>"""
    return shell(t, "今日重點", f'{t.meta["title"]}：自動打開今天（{zone["name"]}時間）的行程', body)


def checklist_rows(t):
    code = {k: r["code"] for k, r in t.meta["regions"].items()}
    q = lambda s: "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"
    return ",\n".join(f'[{d["day"]},{q(md(d))},{q(weekday(d))},{q(d["route"])},{q(d["note"])},{num(d["km"])},{d["climb_m"]},{q(code[d["region"]])}]'
                      for d in t.days)


def build(t):
    t.write("index.html", index_page(t))
    t.write("today/index.html", today_page(t))
    for d in t.days:
        t.write(f'daily/day{d["day"]}.html', daily_page(t, d))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    trip = Trip(sys.argv[1])
    if "--checklist" in sys.argv:
        print(checklist_rows(trip))
    else:
        build(trip)
        print(f"{trip.slug}: {len(trip.days) + 2} pages, totals {totals(trip.days)}")
