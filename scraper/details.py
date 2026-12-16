"""
物件详情页：朝向、坐标、入居时期、入居条件、中介联系方式。
结果缓存在 scraper/cache/details.json，每个物件只抓一次。
"""

import json
import os
import re
import time

from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "details.json")


def parse_detail(html):
    s = BeautifulSoup(html, "html.parser")
    d = {}

    def put(k, v):
        if k and v and k not in d:
            d[k] = v

    for c in s.select(".p-detail-sub__cell"):
        l, v = c.select_one(".p-detail-sub__cell-label"), c.select_one(".p-detail-sub__cell-value")
        if l and v:
            put(l.get_text(strip=True), v.get_text(" / ", strip=True))
    for c in s.select(".p-property-panel__cell"):
        l, v = c.select_one(".p-property-panel__label"), c.select_one(".p-property-panel__value")
        if l and v:
            put(l.get_text(strip=True), v.get_text(" / ", strip=True))
    for c in s.select(".c-room-detail-info__item"):
        if c.dt and c.dd:
            put(c.dt.get_text(strip=True), c.dd.get_text(" ", strip=True))
    shop = {}
    for r in s.select(".p-detail-store__info-row"):
        l, v = r.select_one(".p-detail-store__info-label"), r.select_one(".p-detail-store__info-value")
        if l and v:
            shop[l.get_text(strip=True)] = v.get_text(" ", strip=True)
    shop_name = s.select_one(".p-detail-store__name")

    lat = lng = None
    m = s.select_one("#js-google-map")
    if m and m.get("data-lat"):
        try:
            lat, lng = float(m["data-lat"]), float(m["data-lng"])
        except ValueError:
            pass

    cond = d.get("入居条件", "")
    if "外国人可" in cond or "外国籍可" in cond:
        foreigner = "ok"
    elif "外国人不可" in cond or "外国籍不可" in cond:
        foreigner = "no"
    else:
        foreigner = "?"

    stations = []
    for part in d.get("交通", "").split(" / "):
        m2 = re.match(r"(.+?)/(.+?)駅\s*(?:徒歩|歩)(\d+)分", part.strip())
        if m2:
            stations.append({"line": m2.group(1), "station": m2.group(2), "walk": int(m2.group(3))})

    return {
        "direction": d.get("方位", ""),
        "structure": d.get("構造", ""),
        "built": d.get("築年月", ""),
        "move_in": d.get("入居時期", ""),
        "foreigner": foreigner,
        "conditions": cond,
        "position": d.get("位置", ""),
        "renewal": d.get("更新料", ""),
        "lat": lat, "lng": lng,
        "stations": stations,
        "shop_name": shop_name.get_text(strip=True) if shop_name else "",
        "shop_tel": shop.get("電話番号", ""),
        "shop_address": shop.get("住所", ""),
        "shop_closed": shop.get("定休日", ""),
        "shop_hours": shop.get("営業時間", ""),
        "updated": d.get("情報更新日", ""),
    }


def load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(cache, keep_ids):
    cache = {k: v for k, v in cache.items() if k in keep_ids}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))


def enrich(listings, fetch, session, delay=1.5, max_new=2000):
    cache = load_cache()
    todo = [x for x in listings if x["id"] not in cache]
    print(f"details: {len(cache)} cached, {len(todo)} to fetch", flush=True)
    for i, x in enumerate(todo[:max_new]):
        html = fetch(session, x["url"])
        time.sleep(delay)
        if html is None:
            continue
        try:
            cache[x["id"]] = parse_detail(html)
        except Exception as e:  # noqa: BLE001
            print(f"  parse error {x['id']}: {e}", flush=True)
        if (i + 1) % 50 == 0:
            print(f"  details {i+1}/{len(todo)}", flush=True)
            save_cache(cache, {y["id"] for y in listings} | set(cache))
    for x in listings:
        if x["id"] in cache:
            x["detail"] = cache[x["id"]]
    save_cache(cache, {y["id"] for y in listings})
