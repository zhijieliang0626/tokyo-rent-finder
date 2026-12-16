"""
最近的麦当劳：从 OpenStreetMap（Overpass API）取东京+神奈川一带所有麦当劳，
缓存 7 天，按物件坐标算直线距离，步行时间按 80 m/分 估算。
"""

import json
import math
import os
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "mcdonalds.json")
BBOX = "35.40,139.20,35.90,139.95"
QUERY = f"""[out:json][timeout:90];
(
  nwr["brand:wikidata"="Q38076"]({BBOX});
  nwr["name"~"マクドナルド"]({BBOX});
  nwr["brand"~"McDonald"]({BBOX});
);
out center tags;"""
ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


def load():
    if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < 7 * 86400:
        with open(CACHE, encoding="utf-8") as f:
            data = json.load(f)
        if data:
            return data
    for url in ENDPOINTS:
        try:
            r = requests.post(url, data={"data": QUERY}, timeout=120,
                              headers={"User-Agent": "tokyo-rent-finder (personal use)"})
            if r.status_code != 200:
                print(f"overpass {url}: HTTP {r.status_code}", flush=True)
                continue
            shops, seen = [], set()
            for e in r.json().get("elements", []):
                lat = e.get("lat") or (e.get("center") or {}).get("lat")
                lon = e.get("lon") or (e.get("center") or {}).get("lon")
                if lat is None:
                    continue
                t = e.get("tags", {})
                if t.get("amenity") not in (None, "fast_food", "restaurant", "cafe"):
                    continue
                key = (round(lat, 4), round(lon, 4))
                if key in seen:
                    continue
                seen.add(key)
                name = t.get("branch") or t.get("name:ja") or t.get("name") or "マクドナルド"
                if "マクドナルド" not in name and "McDonald" not in name:
                    name = "マクドナルド " + name
                shops.append({"lat": lat, "lng": lon, "name": name})
            print(f"overpass: {len(shops)} McDonald's", flush=True)
            if shops:
                os.makedirs(os.path.dirname(CACHE), exist_ok=True)
                with open(CACHE, "w", encoding="utf-8") as f:
                    json.dump(shops, f, ensure_ascii=False, separators=(",", ":"))
                return shops
        except Exception as e:  # noqa: BLE001
            print(f"overpass {url}: {e}", flush=True)
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    return []


def dist_m(a_lat, a_lng, b_lat, b_lng):
    r = 6371000
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def nearest(shops, lat, lng):
    if not shops or lat is None:
        return None
    best = min(shops, key=lambda s: dist_m(lat, lng, s["lat"], s["lng"]))
    d = dist_m(lat, lng, best["lat"], best["lng"])
    # 直线距离 ×1.25 ≈ 实际步行距离
    return {"name": best["name"], "m": round(d), "walk": max(1, round(d * 1.25 / 80)),
            "lat": best["lat"], "lng": best["lng"]}
