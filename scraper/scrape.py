"""
从 CHINTAI (chintai.net) 抓取符合条件的物件，写到 docs/data/listings.json。

条件见 config.json。CHINTAI 的 robots.txt 只禁止 /inquiry/，
这里只读一览页，每个请求之间会停顿，避免给对方服务器添麻烦。
"""

import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rail_graph  # noqa: E402
import details  # noqa: E402
import mcdonalds  # noqa: E402

JST = timezone(timedelta(hours=9))
BASE = "https://www.chintai.net"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
OUT = os.path.join(ROOT, "docs", "data", "listings.json")
STATIONS_OUT = os.path.join(ROOT, "docs", "data", "stations.json")


def load_config():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def num(s):
    if s is None:
        return None
    s = s.replace(",", "").replace("，", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None


def text(el):
    return el.get_text(" ", strip=True) if el else ""


def parse_page(html, station):
    soup = BeautifulSoup(html, "html.parser")
    count_el = soup.select_one(".p-property-list__count span")
    total = int(num(text(count_el)) or 0) if count_el else 0
    items = []
    for b in soup.select("section.c-building"):
        name = text(b.select_one(".c-building__name"))
        st_el = b.select_one(".c-building__meta-station")
        walk_el = b.select_one(".c-building__meta-walk")
        first_station = text(st_el)
        first_walk = num(text(walk_el))
        meta_texts = b.select(".c-building__meta-text")
        address = ""
        for mt in meta_texts:
            t = text(mt)
            if t.startswith(("東京都", "神奈川県", "埼玉県", "千葉県")):
                address = t
        corp = text(b.select_one(".c-building__meta-row--corporate .c-building__meta-text"))
        age = 0 if "新築" in corp else num(re.search(r"築(\d+)年", corp).group(1)) if re.search(r"築(\d+)年", corp) else None
        floors = re.search(r"(\d+)階建", corp)
        bimg = b.select_one(".c-building__thumb img")
        cnt_input = b.select_one('input[name="bkCnt"]')
        for a in b.select("article.c-cassette-list"):
            link = a.select_one("a.c-cassette-list__overlay")
            href = link["href"] if link and link.has_attr("href") else ""
            m = re.search(r"/detail/bk/([^/]+)/", href)
            if not m:
                continue
            key = m.group(1)
            rent = num(text(a.select_one(".c-cassette-list__price-num")))
            unit = text(a.select_one(".c-cassette-list__price-unit"))
            if rent is not None and "万" in unit:
                rent = round(rent * 10000)
            fee_txt = text(a.select_one(".c-cassette-list__price-sub"))
            fee = 0 if ("なし" in fee_txt or not fee_txt) else int(num(fee_txt) or 0)
            spec = a.select_one(".c-cassette-list__spec")
            layout = text(spec.find("span")) if spec else ""
            area = num(text(a.select_one(".c-cassette-list__area-num")))
            deps = [text(x).replace(" ", "") for x in a.select(".c-cassette-list__deposit-text")]
            room = a.select_one(".c-cassette-list__room")
            room_spans = [text(s) for s in room.find_all("span", recursive=False)] if room else []
            floor = room_spans[-1] if room_spans else ""
            tags = [text(t).lstrip("#") for t in a.select(".c-cassette-list__tag")]
            img = a.select_one(".c-cassette-list__image img")
            photos = []
            btn = a.select_one(".c-cassette-list__image")
            if btn and btn.get("data-images"):
                try:
                    urls = json.loads(btn["data-images"])
                    caps = json.loads(btn.get("data-captions") or "[]")
                    for j, u in enumerate(urls[:20]):
                        cap = caps[j]["name"] if j < len(caps) and isinstance(caps[j], dict) else ""
                        photos.append({"src": u, "cap": cap or ""})
                except ValueError:
                    pass
            shop = text(a.select_one(".c-cassette-list__store-link"))
            items.append({
                "id": key,
                "url": BASE + href,
                "name": name,
                "address": address,
                "rent": rent,
                "fee": fee,
                "total": (rent or 0) + fee,
                "deposit": deps[0] if len(deps) > 0 else "",
                "key_money": deps[1] if len(deps) > 1 else "",
                "layout": layout,
                "area": area,
                "age": age,
                "floors": int(floors.group(1)) if floors else None,
                "floor": floor,
                "first_station": first_station,
                "first_walk": first_walk,
                "tags": tags[:6],
                "img": (img.get("src") if img else None) or (bimg.get("src") if bimg else None),
                "photos": photos,
                "shop": shop,
                "building_rooms": int(cnt_input["value"]) if cnt_input and cnt_input.get("value", "").isdigit() else None,
            })
    return total, items


def fetch(session, url, tries=3):
    for i in range(tries):
        try:
            r = session.get(url, timeout=30)
            if r.status_code == 200:
                return r.text
            print(f"  HTTP {r.status_code} {url}", flush=True)
            if r.status_code in (403, 429):
                time.sleep(30 * (i + 1))
        except requests.RequestException as e:
            print(f"  error {e} {url}", flush=True)
            time.sleep(5 * (i + 1))
    return None


def main():
    cfg = load_config()
    c = cfg["conditions"]
    codes = json.load(open(os.path.join(HERE, "chintai_stations.json"), encoding="utf-8"))

    commute = rail_graph.compute(max_transfers=c["max_transfers"], max_minutes=c["max_commute_min"] + 5)
    stations = []
    for st, r in commute.items():
        # 全程 = 走路(≥1分) + 电车 + 到校门(1分)，所以电车最多 max-2 分
        if r["minutes"] + 2 > c["max_commute_min"]:
            continue
        info = codes.get(st)
        if not info:
            continue
        stations.append({**r, "code": info["code"], "pref": info["pref"],
                         "name": info["name"], "lines": info["lines"]})
    stations.sort(key=lambda s: s["minutes"])
    only = os.environ.get("ONLY_STATIONS")  # 调试用: "下北沢,明大前"
    if only:
        stations = [s for s in stations if s["name"] in only.split(",") or s["station"] in only.split(",")]
    limit = int(os.environ.get("MAX_STATIONS", "0"))
    if limit:
        stations = stations[:limit]
    print(f"{len(stations)} stations to scan", flush=True)

    params = {
        "ct": int(c["max_rent_yen"] / 1000),     # 家賃上限，单位千円（130 = 13万）
        "sf": c["min_area_m2"],
        "j": c["max_walk_min"],
        "cn": c["max_age_years"],
    }
    if c.get("rent_includes_fee"):
        params["cd"] = 1
    qs = "&".join(f"{k}={v}" for k, v in params.items())

    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "ja,en;q=0.8"})
    delay = float(cfg.get("request_delay_sec", 1.5))

    found = {}
    station_stats = []
    failures = 0
    for i, s in enumerate(stations):
        page = 1
        total = 0
        got = 0
        while True:
            url = f"{BASE}/list/eki/{s['pref']}/{s['code']}/?{qs}" + (f"&p={page}" if page > 1 else "")
            html = fetch(session, url)
            time.sleep(delay)
            if html is None:
                failures += 1
                break
            total, items = parse_page(html, s)
            for it in items:
                got += 1
                walk = it["first_walk"] if it["first_station"].endswith(f"/{s['name']}駅") else None
                cand = {"station": s["name"], "minutes": s["minutes"], "transfers": s["transfers"],
                        "route": s["route"], "legs": s["legs"], "walk": walk}
                prev = found.get(it["id"])
                if prev is None:
                    it["via"] = [cand]
                    found[it["id"]] = it
                else:
                    if not any(v["station"] == s["name"] for v in prev["via"]):
                        prev["via"].append(cand)
            per_page = max(len(items), 1)
            if not items or page >= math.ceil(total / per_page) or page >= 20:
                break
            page += 1
        station_stats.append({"station": s["name"], "minutes": s["minutes"],
                              "transfers": s["transfers"], "route": s["route"],
                              "code": s["code"], "pref": s["pref"], "hits": total})
        print(f"[{i+1}/{len(stations)}] {s['name']} ({s['minutes']}分/{s['transfers']}回) -> {total}件", flush=True)

    # 详情页（朝向、联系方式、坐标…），只抓新物件
    details.enrich(list(found.values()), fetch, session, delay=delay)
    shops = mcdonalds.load()

    # 选出每个物件最优的车站（通勤时间最短）
    for it in found.values():
        det = it.get("detail") or {}
        walks = {x["station"]: x["walk"] for x in det.get("stations", [])}
        for v in it["via"]:
            if v["station"] in walks:
                v["walk"] = walks[v["station"]]
        it["mcd"] = mcdonalds.nearest(shops, det.get("lat"), det.get("lng"))
        it["via"].sort(key=lambda v: (v["minutes"] + (v["walk"] or 10), v["transfers"]))
        best = it["via"][0]
        it.update({"station": best["station"], "commute": best["minutes"],
                   "transfers": best["transfers"], "route": best["route"],
                   "legs": best["legs"], "walk": best["walk"]})

    # 记录首次发现时间
    now = datetime.now(JST).isoformat(timespec="minutes")
    old = {}
    if os.path.exists(OUT):
        try:
            for o in json.load(open(OUT, encoding="utf-8")).get("listings", []):
                old[o["id"]] = o.get("first_seen")
        except Exception:
            pass
    for it in found.values():
        it["first_seen"] = old.get(it["id"]) or now

    if failures > len(stations) * 0.5 and old:
        print("Too many failures; keeping previous data.", flush=True)
        sys.exit(1)

    listings = sorted(found.values(), key=lambda x: (x["total"], x["commute"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": now, "source": "CHINTAI (chintai.net)",
                   "conditions": c, "count": len(listings), "mcd_ready": bool(shops),
                   "listings": listings}, f, ensure_ascii=False, indent=1)
    with open(STATIONS_OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": now, "stations": station_stats}, f, ensure_ascii=False, indent=1)
    print(f"done: {len(listings)} listings, {failures} failed requests", flush=True)


if __name__ == "__main__":
    main()
