"""OSM City: bouw gebouwen, wegen, water en groen uit OpenStreetMap in Blender.

Installeren: Blender > Edit > Preferences > Add-ons > Install from Disk... >
kies dit bestand en zet "OSM City" aan. Het paneel staat in de 3D-viewport
sidebar (N) op het tabblad "OSM City".

Fase 2: straal rond een coordinaat of adres, met gebouwen, wegen, water en
groen. Elke laag is een eigen object in de collectie "OSM City". Geen
API-keys, alleen de standaardbibliotheek van Python.

Twee manieren om data te krijgen:
  - Fetch from OSM: haalt direct bij Overpass op (publieke, gedeelde dienst).
  - Import GeoJSON: leest een bestand van osm_to_geojson.py. Handig als
    Overpass even niet antwoordt.

Data: (c) OpenStreetMap contributors, ODbL. Vermeld dit bij gebruik.
"""
bl_info = {
    "name": "OSM City",
    "author": "ITlusions",
    "version": (0, 2, 0),
    "blender": (3, 6, 0),
    "location": "3D Viewport > Sidebar > OSM City",
    "description": "Bouw gebouwen, wegen, water en groen uit OpenStreetMap",
    "category": "Import-Export",
}

import json
import math
import re
import time
import urllib.parse
import urllib.request

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = "https://overpass-api.de/api/interpreter"
COLLECTION_NAME = "OSM City"

# laag -> (objectnaam, kleur voor de viewport, hoogte boven het maaiveld in m)
LAYER_STYLE = {
    "buildings": ("OSM Buildings", (0.78, 0.78, 0.80, 1.0), 0.0),
    "roads": ("OSM Roads", (0.22, 0.22, 0.24, 1.0), 0.04),
    "water": ("OSM Water", (0.20, 0.45, 0.80, 1.0), 0.02),
    "green": ("OSM Green", (0.30, 0.60, 0.30, 1.0), 0.0),
}

# aanname: breedte in meters per wegtype
ROAD_WIDTH = {
    "motorway": 12.0, "trunk": 10.0, "primary": 9.0, "secondary": 8.0,
    "tertiary": 7.0, "residential": 6.0, "unclassified": 6.0,
    "living_street": 5.0, "service": 4.0, "motorway_link": 6.0,
    "trunk_link": 6.0, "primary_link": 6.0, "secondary_link": 5.0,
    "tertiary_link": 5.0,
}
PATH_WIDTH = {"pedestrian": 4.0, "footway": 1.5, "path": 1.5, "cycleway": 2.0,
              "steps": 1.5, "track": 3.0, "bridleway": 2.0}
DEFAULT_ROAD_WIDTH = 5.0


# ---------------------------------------------------------------- netwerk ---

def _http(url, ua, data=None, timeout=90):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def geocode(address, ua):
    q = urllib.parse.urlencode({"q": address, "format": "jsonv2", "limit": 1})
    res = json.loads(_http(NOMINATIM + "?" + q, ua, timeout=30))
    time.sleep(1)  # max. 1 verzoek per seconde bij Nominatim
    if not res:
        raise ValueError("Adres niet gevonden: " + address)
    return float(res[0]["lat"]), float(res[0]["lon"])


def overpass_query(lat, lon, radius, layers):
    """Overpass-query voor de gekozen lagen: buildings, roads, water, green."""
    area = f"(around:{int(radius)},{lat},{lon})"
    parts = []
    if "buildings" in layers:
        parts += [f'way["building"]{area};', f'relation["building"]{area};']
    if "roads" in layers:
        parts += [f'way["highway"]{area};']
    if "water" in layers:
        parts += [f'way["natural"="water"]{area};', f'relation["natural"="water"]{area};']
    if "green" in layers:
        for flt in ('["leisure"~"^(park|garden)$"]', '["landuse"~"^(grass|forest)$"]'):
            parts += [f"way{flt}{area};", f"relation{flt}{area};"]
    body = "\n".join("  " + p for p in parts)
    return f"[out:json][timeout:60];\n(\n{body}\n);\nout geom;"


# ------------------------------------------------------------ OSM -> data ---

def _num(value):
    m = re.match(r"\s*([\d.]+)", str(value or ""))
    try:
        return float(m.group(1)) if m else None
    except ValueError:
        return None


def height_of(tags, level_h, default_h):
    """Hoogte in meters en de bron: height, levels of default."""
    h = _num(tags.get("height")) or _num(tags.get("building:height"))
    if h:
        return h, "height"
    lv = _num(tags.get("building:levels"))
    if lv:
        return lv * level_h, "levels"
    return default_h, "default"


def kind_of(tags):
    if "building" in tags:
        return "buildings"
    if "highway" in tags:
        return "roads"
    if tags.get("natural") == "water":
        return "water"
    if tags.get("leisure") in ("park", "garden") or tags.get("landuse") in ("grass", "forest"):
        return "green"
    return None


def road_width(highway, scale=1.0):
    w = ROAD_WIDTH.get(highway) or PATH_WIDTH.get(highway) or DEFAULT_ROAD_WIDTH
    return w * scale


def is_path(highway):
    return highway in PATH_WIDTH


def _pts(geometry):
    return [(p["lon"], p["lat"]) for p in geometry]


def _closed(r):
    return len(r) >= 4 and r[0] == r[-1]


def empty_data():
    return {"buildings": [], "roads": [], "water": [], "green": []}


def parse_overpass(elements, level_h, default_h, include_paths=False):
    """Geeft (data, stats). data: buildings [(ring, h)], roads [(pts, highway)],
    water [ring], green [ring]. Ringen en lijnen zijn lijsten van (lon, lat)."""
    data, stats = empty_data(), {"height": 0, "levels": 0, "default": 0}
    for e in elements:
        tags = e.get("tags", {})
        kind = kind_of(tags)
        if kind is None:
            continue
        if kind == "roads":
            if e["type"] != "way":
                continue
            hw = tags.get("highway", "")
            if tags.get("tunnel") in ("yes", "building_passage") or (is_path(hw) and not include_paths):
                continue
            pts = _pts(e.get("geometry", []))
            if len(pts) >= 2:
                data["roads"].append((pts, hw))
            continue
        rings = []
        if e["type"] == "way":
            rings.append(_pts(e.get("geometry", [])))
        else:  # relation: alleen buitenringen, gaten worden genegeerd
            for m in e.get("members", []):
                if m.get("role") == "outer" and m.get("geometry"):
                    rings.append(_pts(m["geometry"]))
        for r in rings:
            if not _closed(r):
                continue
            if kind == "buildings":
                h, src = height_of(tags, level_h, default_h)
                stats[src] += 1
                data["buildings"].append((r, h))
            else:
                data[kind].append(r)
    return data, stats


def parse_geojson(gj, level_h, default_h, include_paths=False):
    """Zelfde uitvoer als parse_overpass, uit een bestand van osm_to_geojson.py."""
    data, stats = empty_data(), {"height": 0, "levels": 0, "default": 0}
    for f in gj.get("features", []):
        p, g = f.get("properties", {}), f.get("geometry", {})
        kind = p.get("kind", "building")
        kind = {"building": "buildings", "highway": "roads"}.get(kind, kind)
        if kind not in data or not g.get("coordinates"):
            continue
        if g.get("type") == "LineString" and kind == "roads":
            hw = p.get("highway") or ""
            if p.get("tunnel") in ("yes", "building_passage") or (is_path(hw) and not include_paths):
                continue
            data["roads"].append(([(c[0], c[1]) for c in g["coordinates"]], hw))
        elif g.get("type") == "Polygon" and kind != "roads":
            ring = [(c[0], c[1]) for c in g["coordinates"][0]]
            if not _closed(ring):
                continue
            if kind == "buildings":
                h = _num(p.get("height"))
                src = p.get("height_source", "height")
                if not h:
                    h, src = default_h, "default"
                stats[src if src in stats else "height"] += 1
                data["buildings"].append((ring, h))
            else:
                data[kind].append(ring)
    return data, stats


def center_of(data):
    pts = [p for r, _ in data["buildings"] for p in r]
    pts += [p for r in data["water"] + data["green"] for p in r]
    pts += [p for r, _ in data["roads"] for p in r]
    lons, lats = [p[0] for p in pts], [p[1] for p in pts]
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def to_meters(lon, lat, lon0, lat0):
    return ((lon - lon0) * 111320.0 * math.cos(math.radians(lat0)),
            (lat - lat0) * 110540.0)


# ------------------------------------------------------------- Blender mesh --

def _dedupe(points):
    out, seen = [], set()
    for x, y in points:
        key = (round(x, 3), round(y, 3))
        if key not in seen:
            seen.add(key)
            out.append((x, y))
    return out


def _flat_face(bm, pts, z):
    """Vlakke polygoon met de normaal omhoog. Geeft de face of None."""
    pts = _dedupe(pts)
    if len(pts) < 3:
        return None
    try:
        face = bm.faces.new([bm.verts.new((x, y, z)) for x, y in pts])
    except ValueError:
        return None
    if face.normal.z < 0:
        face.normal_flip()
    return face


def add_building(bm, pts, height):
    face = _flat_face(bm, pts, 0.0)
    if face is None:
        return False
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    top = [v for v in res["geom"] if isinstance(v, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(0.0, 0.0, float(height)), verts=top)
    return True


def add_ribbon(bm, pts, width, z):
    """Een vlakke strook met de opgegeven breedte langs een lijn."""
    pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
    n = len(pts)
    if n < 2:
        return False
    half = width / 2.0
    seg = []  # eenheidsnormaal (links) per segment
    for i in range(n - 1):
        dx, dy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        ln = math.hypot(dx, dy) or 1.0
        seg.append((-dy / ln, dx / ln))
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            nx, ny, k = seg[0][0], seg[0][1], 1.0
        elif i == n - 1:
            nx, ny, k = seg[-1][0], seg[-1][1], 1.0
        else:
            ax, ay = seg[i - 1][0] + seg[i][0], seg[i - 1][1] + seg[i][1]
            ln = math.hypot(ax, ay)
            if ln < 1e-6:  # kaarsrechte U-bocht
                nx, ny, k = seg[i][0], seg[i][1], 1.0
            else:
                nx, ny = ax / ln, ay / ln
                k = min(1.0 / max(nx * seg[i][0] + ny * seg[i][1], 0.5), 2.0)
        left.append(bm.verts.new((x + nx * half * k, y + ny * half * k, z)))
        right.append(bm.verts.new((x - nx * half * k, y - ny * half * k, z)))
    made = False
    for i in range(n - 1):
        try:
            face = bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
        except ValueError:
            continue
        if face.normal.z < 0:
            face.normal_flip()
        made = True
    return made


def build_layer(layer, items, lat0, lon0, road_scale=1.0):
    """Bouw een mesh voor een laag. Geeft (mesh, aantal gebouwde onderdelen)."""
    bm = bmesh.new()
    z = LAYER_STYLE[layer][2]
    made = 0
    for item in items:
        if layer == "roads":
            line, hw = item
            pts = [to_meters(lo, la, lon0, lat0) for lo, la in line]
            made += add_ribbon(bm, pts, road_width(hw, road_scale), z)
        elif layer == "buildings":
            ring, h = item
            pts = [to_meters(lo, la, lon0, lat0) for lo, la in ring[:-1]]
            made += add_building(bm, pts, h)
        else:
            pts = [to_meters(lo, la, lon0, lat0) for lo, la in item[:-1]]
            made += _flat_face(bm, pts, z) is not None
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(LAYER_STYLE[layer][0])
    bm.to_mesh(mesh)
    bm.free()
    return mesh, made


def _material(name, color):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = color
    return mat


def clear_collection(context):
    coll = bpy.data.collections.get(COLLECTION_NAME)
    if coll:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        return coll
    coll = bpy.data.collections.new(COLLECTION_NAME)
    context.scene.collection.children.link(coll)
    return coll


def build_scene(context, data, lat0, lon0, road_scale=1.0):
    """Bouwt alle lagen met inhoud. Geeft {laag: aantal}."""
    coll = clear_collection(context)
    counts = {}
    for layer in ("green", "water", "roads", "buildings"):
        if not data[layer]:
            continue
        mesh, made = build_layer(layer, data[layer], lat0, lon0, road_scale)
        counts[layer] = made
        name, color = LAYER_STYLE[layer][0], LAYER_STYLE[layer][1]
        mesh.materials.append(_material(name, color))
        obj = bpy.data.objects.new(name, mesh)
        obj["osm_center_lat"] = lat0
        obj["osm_center_lon"] = lon0
        obj["osm_attribution"] = "(c) OpenStreetMap contributors, ODbL"
        coll.objects.link(obj)
    return counts


def _finish(op, context, data, stats, lat0, lon0, road_scale):
    if not any(data.values()):
        op.report({"WARNING"}, "Niets gevonden in dit gebied.")
        return {"CANCELLED"}
    counts = build_scene(context, data, lat0, lon0, road_scale)
    nl = {"buildings": "gebouwen", "roads": "wegen", "water": "water", "green": "groen"}
    msg = ", ".join(f"{n} {nl[k]}" for k, n in counts.items())
    if "buildings" in counts:
        msg += (f". Hoogte: {stats['height']} uit height, {stats['levels']} uit levels, "
                f"{stats['default']} standaard")
    op.report({"INFO"}, msg)
    return {"FINISHED"}


# ------------------------------------------------------------ eigenschappen --

class OSMCityProps(PropertyGroup):
    address: StringProperty(name="Adres", description="Plaats of adres (Nominatim)", default="")
    lat: FloatProperty(name="Lat", precision=6, default=52.3731, min=-90.0, max=90.0)
    lon: FloatProperty(name="Lon", precision=6, default=4.8932, min=-180.0, max=180.0)
    radius: FloatProperty(name="Straal (m)", default=250.0, min=50.0, max=2000.0,
                          description="Begin klein: een grote straal levert veel geometrie op")
    use_buildings: BoolProperty(name="Gebouwen", default=True)
    use_roads: BoolProperty(name="Wegen", default=True)
    use_water: BoolProperty(name="Water", default=True)
    use_green: BoolProperty(name="Groen", default=True)
    include_paths: BoolProperty(name="Ook paden", default=False,
                                description="Voet-, fiets- en wandelpaden meenemen")
    road_scale: FloatProperty(name="Wegbreedte x", default=1.0, min=0.5, max=3.0,
                              description="Schaalfactor op de aangenomen wegbreedtes")
    level_height: FloatProperty(name="Meter per laag", default=3.0, min=1.0, max=10.0)
    default_height: FloatProperty(name="Standaardhoogte (m)", default=10.0, min=1.0, max=200.0,
                                  description="Voor gebouwen zonder hoogte-informatie")
    geojson_path: StringProperty(name="GeoJSON", subtype="FILE_PATH", default="")
    user_agent: StringProperty(name="User-Agent", default="blender-osm-city/0.2 (eigen project)",
                               description="Nominatim en Overpass vragen om een eigen User-Agent")


def selected_layers(p):
    return [k for k in ("buildings", "roads", "water", "green") if getattr(p, "use_" + k)]


# ---------------------------------------------------------------- operators --

class OSMCITY_OT_geocode(Operator):
    bl_idname = "osmcity.geocode"
    bl_label = "Zoek adres"
    bl_description = "Zet het adres om naar Lat en Lon via Nominatim"

    def execute(self, context):
        p = context.scene.osmcity
        if not p.address.strip():
            self.report({"ERROR"}, "Vul eerst een adres in.")
            return {"CANCELLED"}
        try:
            p.lat, p.lon = geocode(p.address, p.user_agent)
        except Exception as ex:  # netwerk of niet gevonden
            self.report({"ERROR"}, str(ex))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Gevonden: {p.lat:.5f}, {p.lon:.5f}")
        return {"FINISHED"}


class OSMCITY_OT_fetch(Operator):
    bl_idname = "osmcity.fetch"
    bl_label = "Fetch from OSM"
    bl_description = "Haal de gekozen lagen op bij Overpass en bouw ze in Blender"

    def execute(self, context):
        p = context.scene.osmcity
        layers = selected_layers(p)
        if not layers:
            self.report({"ERROR"}, "Kies minstens een laag.")
            return {"CANCELLED"}
        context.window.cursor_set("WAIT")
        try:
            raw = _http(OVERPASS, p.user_agent,
                        data={"data": overpass_query(p.lat, p.lon, p.radius, layers)})
            elements = json.loads(raw).get("elements", [])
        except Exception as ex:
            self.report({"ERROR"}, f"Overpass-fout: {ex}")
            return {"CANCELLED"}
        finally:
            context.window.cursor_set("DEFAULT")
        data, stats = parse_overpass(elements, p.level_height, p.default_height, p.include_paths)
        return _finish(self, context, data, stats, p.lat, p.lon, p.road_scale)


class OSMCITY_OT_import_geojson(Operator):
    bl_idname = "osmcity.import_geojson"
    bl_label = "Import GeoJSON"
    bl_description = "Bouw de lagen uit een GeoJSON-bestand van osm_to_geojson.py"

    def execute(self, context):
        p = context.scene.osmcity
        try:
            with open(bpy.path.abspath(p.geojson_path), encoding="utf-8") as f:
                gj = json.load(f)
        except Exception as ex:
            self.report({"ERROR"}, f"Kan bestand niet lezen: {ex}")
            return {"CANCELLED"}
        data, stats = parse_geojson(gj, p.level_height, p.default_height, p.include_paths)
        for k in ("buildings", "roads", "water", "green"):
            if not getattr(p, "use_" + k):
                data[k] = []
        if not any(data.values()):
            self.report({"WARNING"}, "Niets om te bouwen in dit bestand.")
            return {"CANCELLED"}
        meta = gj.get("metadata", {}).get("center") or {}
        if "lat" in meta and "lon" in meta:
            lat0, lon0 = float(meta["lat"]), float(meta["lon"])
        else:
            lat0, lon0 = center_of(data)
        return _finish(self, context, data, stats, lat0, lon0, p.road_scale)


# ------------------------------------------------------------------- paneel --

class OSMCITY_PT_panel(Panel):
    bl_label = "OSM City"
    bl_idname = "OSMCITY_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "OSM City"

    def draw(self, context):
        p = context.scene.osmcity
        col = self.layout.column(align=True)
        col.label(text="Locatie")
        row = col.row(align=True)
        row.prop(p, "address", text="")
        row.operator("osmcity.geocode", text="", icon="VIEWZOOM")
        col.prop(p, "lat")
        col.prop(p, "lon")
        col.prop(p, "radius")
        col.separator()
        col.label(text="Lagen")
        grid = col.grid_flow(columns=2, align=True)
        grid.prop(p, "use_buildings", toggle=True)
        grid.prop(p, "use_roads", toggle=True)
        grid.prop(p, "use_water", toggle=True)
        grid.prop(p, "use_green", toggle=True)
        col.prop(p, "include_paths")
        col.separator()
        col.label(text="Maten")
        col.prop(p, "level_height")
        col.prop(p, "default_height")
        col.prop(p, "road_scale")
        col.separator()
        col.operator("osmcity.fetch", icon="WORLD_DATA")
        col.separator()
        col.prop(p, "geojson_path", text="")
        col.operator("osmcity.import_geojson", icon="IMPORT")
        col.separator()
        col.prop(p, "user_agent", text="")
        col.label(text="(c) OpenStreetMap contributors")


CLASSES = (OSMCityProps, OSMCITY_OT_geocode, OSMCITY_OT_fetch,
           OSMCITY_OT_import_geojson, OSMCITY_PT_panel)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.osmcity = PointerProperty(type=OSMCityProps)


def unregister():
    del bpy.types.Scene.osmcity
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
