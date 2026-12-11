#!/usr/bin/env python3
"""Haal OpenStreetMap-gebouwen (en optioneel wegen, water, groen) op voor een
adres of coordinaat en schrijf ze als GeoJSON met een 'height' in meters.

Alleen standaardbibliotheek, geen API-keys.

Voorbeelden:
  python3 osm_to_geojson.py --address "Dam 1, Amsterdam" --radius 250 -o dam.geojson
  python3 osm_to_geojson.py --lat 52.3731 --lon 4.8932 --radius 500 --layers buildings,highway,water,green
  python3 osm_to_geojson.py --bbox 52.370,4.889,52.376,4.898 -o vak.geojson

Gebruiksregels (Nominatim en Overpass zijn gedeelde publieke diensten):
  - max. 1 geocode-verzoek per seconde en een eigen User-Agent (--user-agent)
  - houd het gebied klein; grote gebieden kun je beter in delen ophalen
Data: (c) OpenStreetMap contributors, ODbL. Vermeld dit bij gebruik.
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = "https://overpass-api.de/api/interpreter"
LEVEL_HEIGHT_M = 3.0      # aanname: meter per bouwlaag
DEFAULT_HEIGHT_M = 10.0   # aanname: gebouw zonder hoogte-informatie

# laag -> Overpass-filters
LAYERS = {
    "buildings": ['["building"]'],
    "highway": ['["highway"]'],
    "water": ['["natural"="water"]'],
    "green": ['["leisure"~"^(park|garden)$"]', '["landuse"~"^(grass|forest)$"]'],
}


def http(url, data=None, ua="osm-to-geojson/1.0", timeout=90):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def geocode(address, ua):
    q = urllib.parse.urlencode({"q": address, "format": "jsonv2", "limit": 1})
    res = json.loads(http(NOMINATIM + "?" + q, ua=ua))
    if not res:
        sys.exit("Adres niet gevonden: " + address)
    time.sleep(1)  # beleefdheid richting Nominatim
    return float(res[0]["lat"]), float(res[0]["lon"]), res[0].get("display_name", address)


def build_query(layers, area):
    parts = []
    for name in layers:
        for flt in LAYERS[name]:
            parts.append(f"  way{flt}{area};")
            if name != "highway":  # multipolygon-gebouwen, water en groen
                parts.append(f"  relation{flt}{area};")
    return "[out:json][timeout:60];\n(\n" + "\n".join(parts) + "\n);\nout geom;"


def num(value):
    m = re.match(r"\s*([\d.]+)", str(value or ""))
    try:
        return float(m.group(1)) if m else None
    except ValueError:
        return None


def height_of(tags):
    """Geeft (hoogte, bron). Bron: height, levels of default."""
    h = num(tags.get("height")) or num(tags.get("building:height"))
    if h:
        return h, "height"
    lv = num(tags.get("building:levels"))
    if lv:
        return lv * LEVEL_HEIGHT_M, "levels"
    return DEFAULT_HEIGHT_M, "default"


def kind_of(tags):
    if "building" in tags:
        return "building"
    if "highway" in tags:
        return "highway"
    if tags.get("natural") == "water":
        return "water"
    if tags.get("leisure") in ("park", "garden") or tags.get("landuse") in ("grass", "forest"):
        return "green"
    return None


def ring_of(geometry):
    ring = [[round(p["lon"], 6), round(p["lat"], 6)] for p in geometry]
    return ring


def closed(ring):
    return len(ring) >= 4 and ring[0] == ring[-1]


def features_from(elements):
    feats, stats = [], {"height": 0, "levels": 0, "default": 0}
    for e in elements:
        tags = e.get("tags", {})
        kind = kind_of(tags)
        if kind is None:
            continue
        props = {"kind": kind, "osm_id": f"{e['type']}/{e['id']}"}
        if kind == "building":
            props["height"], src = height_of(tags)
            props["height_source"] = src
            stats[src] += 1
            if tags.get("name"):
                props["name"] = tags["name"]
        if kind == "highway":
            props["highway"] = tags.get("highway")
            props["tunnel"] = tags.get("tunnel")
            line = ring_of(e.get("geometry", []))
            if len(line) >= 2:
                feats.append({"type": "Feature", "properties": props,
                              "geometry": {"type": "LineString", "coordinates": line}})
            continue
        polys = []
        if e["type"] == "way":
            r = ring_of(e.get("geometry", []))
            if closed(r):
                polys.append([r])
        else:  # relation: alleen buitenringen, gaten worden genegeerd
            for m in e.get("members", []):
                if m.get("role") == "outer" and m.get("geometry"):
                    r = ring_of(m["geometry"])
                    if closed(r):
                        polys.append([r])
        for p in polys:
            feats.append({"type": "Feature", "properties": dict(props),
                          "geometry": {"type": "Polygon", "coordinates": p}})
    return feats, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address", help="adres of plaatsnaam (Nominatim)")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--radius", type=float, default=250, help="straal in meters (standaard 250)")
    ap.add_argument("--bbox", help="zuid,west,noord,oost (in plaats van straal)")
    ap.add_argument("--layers", default="buildings", help="kommalijst: " + ",".join(LAYERS))
    ap.add_argument("--overpass", default=OVERPASS, help="Overpass-endpoint")
    ap.add_argument("--user-agent", default="osm-to-geojson/1.0 (eigen project)",
                    help="eigen User-Agent, Nominatim en Overpass vragen daarom")
    ap.add_argument("-o", "--output", default="osm.geojson")
    ap.add_argument("--print-query", action="store_true", help="toon de query en stop")
    a = ap.parse_args()

    layers = [x.strip() for x in a.layers.split(",") if x.strip()]
    bad = [x for x in layers if x not in LAYERS]
    if bad:
        sys.exit("Onbekende laag: " + ", ".join(bad))

    center = None
    if a.bbox:
        s, w, n, e = (float(v) for v in a.bbox.split(","))
        area = f"({s},{w},{n},{e})"
        center = ((s + n) / 2, (w + e) / 2, "bbox")
    else:
        if a.address:
            lat, lon, label = geocode(a.address, a.user_agent)
        elif a.lat is not None and a.lon is not None:
            lat, lon, label = a.lat, a.lon, f"{a.lat},{a.lon}"
        else:
            sys.exit("Geef --address, of --lat en --lon, of --bbox.")
        area = f"(around:{int(a.radius)},{lat},{lon})"
        center = (lat, lon, label)

    query = build_query(layers, area)
    if a.print_query:
        print(query)
        return

    print("Ophalen bij Overpass...", file=sys.stderr)
    raw = http(a.overpass, data={"data": query}, ua=a.user_agent)
    data = json.loads(raw)
    feats, stats = features_from(data.get("elements", []))

    out = {
        "type": "FeatureCollection",
        "metadata": {
            "center": {"lat": center[0], "lon": center[1], "label": center[2]},
            "radius_m": None if a.bbox else a.radius,
            "layers": layers,
            "overpass_timestamp": data.get("osm3s", {}).get("timestamp_osm_base"),
            "attribution": "(c) OpenStreetMap contributors, ODbL",
        },
        "features": feats,
    }
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))

    nb = sum(1 for x in feats if x["properties"]["kind"] == "building")
    print(f"{len(feats)} objecten geschreven naar {a.output} ({nb} gebouwen)", file=sys.stderr)
    if nb:
        print(f"Hoogte: {stats['height']} uit height-tag, {stats['levels']} uit building:levels "
              f"({LEVEL_HEIGHT_M:g} m/laag), {stats['default']} standaard {DEFAULT_HEIGHT_M:g} m", file=sys.stderr)


if __name__ == "__main__":
    main()
