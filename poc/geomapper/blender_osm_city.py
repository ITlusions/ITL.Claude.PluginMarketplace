"""OSM City: bouw gebouwen uit OpenStreetMap in Blender (fase 1).

Installeren: Blender > Edit > Preferences > Add-ons > Install from Disk... >
kies dit bestand en zet "OSM City" aan. Het paneel staat in de 3D-viewport
sidebar (N) op het tabblad "OSM City".

Fase 1: straal rond een coordinaat of adres, alleen gebouwen, hoogte uit de
OSM-tags, een collectie met een mesh. Geen API-keys, alleen de standaard-
bibliotheek van Python.

Twee manieren om data te krijgen:
  - Fetch from OSM: haalt direct bij Overpass op (publieke, gedeelde dienst).
  - Import GeoJSON: leest een bestand van osm_to_geojson.py. Handig als
    Overpass even niet antwoordt.

Data: (c) OpenStreetMap contributors, ODbL. Vermeld dit bij gebruik.
"""
bl_info = {
    "name": "OSM City",
    "author": "ITlusions",
    "version": (0, 1, 0),
    "blender": (3, 6, 0),
    "location": "3D Viewport > Sidebar > OSM City",
    "description": "Bouw gebouwen uit OpenStreetMap als 3D-meshes",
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
from bpy.props import FloatProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = "https://overpass-api.de/api/interpreter"
COLLECTION_NAME = "OSM City"
OBJECT_NAME = "OSM Buildings"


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


def building_query(lat, lon, radius):
    area = f"(around:{int(radius)},{lat},{lon})"
    return ('[out:json][timeout:60];\n(\n'
            f'  way["building"]{area};\n'
            f'  relation["building"]{area};\n'
            ');\nout geom;')


# ------------------------------------------------------------ OSM -> ringen --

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


def _ring(geometry):
    return [(p["lon"], p["lat"]) for p in geometry]


def buildings_from_overpass(elements, level_h, default_h):
    """Geeft [(ring[(lon,lat)...], hoogte)] en tellingen per hoogtebron."""
    out, stats = [], {"height": 0, "levels": 0, "default": 0}
    for e in elements:
        tags = e.get("tags", {})
        h, src = height_of(tags, level_h, default_h)
        rings = []
        if e["type"] == "way":
            rings.append(_ring(e.get("geometry", [])))
        else:  # relation: alleen buitenringen, gaten worden genegeerd
            for m in e.get("members", []):
                if m.get("role") == "outer" and m.get("geometry"):
                    rings.append(_ring(m["geometry"]))
        for r in rings:
            if len(r) >= 4 and r[0] == r[-1]:
                out.append((r, h))
                stats[src] += 1
    return out, stats


def buildings_from_geojson(data, level_h, default_h):
    out, stats = [], {"height": 0, "levels": 0, "default": 0}
    for f in data.get("features", []):
        p = f.get("properties", {})
        if p.get("kind", "building") != "building":
            continue
        g = f.get("geometry", {})
        if g.get("type") != "Polygon" or not g.get("coordinates"):
            continue
        ring = [(c[0], c[1]) for c in g["coordinates"][0]]
        h = _num(p.get("height"))
        src = p.get("height_source", "height")
        if not h:
            h, src = default_h, "default"
        if len(ring) >= 4 and ring[0] == ring[-1]:
            out.append((ring, h))
            stats[src if src in stats else "height"] += 1
    return out, stats


def center_of(buildings):
    lons = [p[0] for r, _ in buildings for p in r]
    lats = [p[1] for r, _ in buildings for p in r]
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def to_meters(lon, lat, lon0, lat0):
    return ((lon - lon0) * 111320.0 * math.cos(math.radians(lat0)),
            (lat - lat0) * 110540.0)


# ------------------------------------------------------------- Blender mesh --

def build_mesh(buildings, lat0, lon0, name=OBJECT_NAME):
    """Een mesh met alle gebouwen: voetafdruk omhoog getrokken tot de hoogte."""
    bm = bmesh.new()
    made = 0
    for ring, height in buildings:
        pts, seen = [], set()
        for lon, lat in ring[:-1]:
            x, y = to_meters(lon, lat, lon0, lat0)
            key = (round(x, 3), round(y, 3))
            if key in seen:
                continue
            seen.add(key)
            pts.append((x, y))
        if len(pts) < 3:
            continue
        try:
            verts = [bm.verts.new((x, y, 0.0)) for x, y in pts]
            face = bm.faces.new(verts)
        except ValueError:
            continue  # dubbele of ongeldige voetafdruk
        if face.normal.z < 0:
            face.normal_flip()
        res = bmesh.ops.extrude_face_region(bm, geom=[face])
        top = [v for v in res["geom"] if isinstance(v, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, vec=(0.0, 0.0, float(height)), verts=top)
        made += 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return mesh, made


def place_in_scene(context, mesh, lat0, lon0):
    old = bpy.data.collections.get(COLLECTION_NAME)
    if old:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        coll = old
    else:
        coll = bpy.data.collections.new(COLLECTION_NAME)
        context.scene.collection.children.link(coll)
    obj = bpy.data.objects.new(OBJECT_NAME, mesh)
    coll.objects.link(obj)
    obj["osm_center_lat"] = lat0
    obj["osm_center_lon"] = lon0
    obj["osm_attribution"] = "(c) OpenStreetMap contributors, ODbL"
    return obj


def _report_build(op, context, buildings, stats, lat0, lon0):
    if not buildings:
        op.report({"WARNING"}, "Geen gebouwen gevonden in dit gebied.")
        return {"CANCELLED"}
    mesh, made = build_mesh(buildings, lat0, lon0)
    place_in_scene(context, mesh, lat0, lon0)
    op.report({"INFO"}, (f"{made} gebouwen gebouwd. Hoogte: {stats['height']} uit height, "
                         f"{stats['levels']} uit levels, {stats['default']} standaard."))
    return {"FINISHED"}


# ------------------------------------------------------------ eigenschappen --

class OSMCityProps(PropertyGroup):
    address: StringProperty(name="Adres", description="Plaats of adres (Nominatim)", default="")
    lat: FloatProperty(name="Lat", precision=6, default=52.3731, min=-90.0, max=90.0)
    lon: FloatProperty(name="Lon", precision=6, default=4.8932, min=-180.0, max=180.0)
    radius: FloatProperty(name="Straal (m)", default=250.0, min=50.0, max=2000.0,
                          description="Begin klein: een grote straal levert veel geometrie op")
    level_height: FloatProperty(name="Meter per laag", default=3.0, min=1.0, max=10.0)
    default_height: FloatProperty(name="Standaardhoogte (m)", default=10.0, min=1.0, max=200.0,
                                  description="Voor gebouwen zonder hoogte-informatie")
    geojson_path: StringProperty(name="GeoJSON", subtype="FILE_PATH", default="")
    user_agent: StringProperty(name="User-Agent", default="blender-osm-city/0.1 (eigen project)",
                               description="Nominatim en Overpass vragen om een eigen User-Agent")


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
    bl_description = "Haal gebouwen op bij Overpass en bouw ze in Blender"

    def execute(self, context):
        p = context.scene.osmcity
        context.window.cursor_set("WAIT")
        try:
            raw = _http(OVERPASS, p.user_agent,
                        data={"data": building_query(p.lat, p.lon, p.radius)})
            elements = json.loads(raw).get("elements", [])
        except Exception as ex:
            self.report({"ERROR"}, f"Overpass-fout: {ex}")
            return {"CANCELLED"}
        finally:
            context.window.cursor_set("DEFAULT")
        buildings, stats = buildings_from_overpass(elements, p.level_height, p.default_height)
        return _report_build(self, context, buildings, stats, p.lat, p.lon)


class OSMCITY_OT_import_geojson(Operator):
    bl_idname = "osmcity.import_geojson"
    bl_label = "Import GeoJSON"
    bl_description = "Bouw gebouwen uit een GeoJSON-bestand van osm_to_geojson.py"

    def execute(self, context):
        p = context.scene.osmcity
        path = bpy.path.abspath(p.geojson_path)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as ex:
            self.report({"ERROR"}, f"Kan bestand niet lezen: {ex}")
            return {"CANCELLED"}
        buildings, stats = buildings_from_geojson(data, p.level_height, p.default_height)
        if not buildings:
            self.report({"WARNING"}, "Geen gebouwen in dit bestand.")
            return {"CANCELLED"}
        meta = data.get("metadata", {}).get("center") or {}
        if "lat" in meta and "lon" in meta:
            lat0, lon0 = float(meta["lat"]), float(meta["lon"])
        else:
            lat0, lon0 = center_of(buildings)
        return _report_build(self, context, buildings, stats, lat0, lon0)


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
        col.label(text="Hoogtes")
        col.prop(p, "level_height")
        col.prop(p, "default_height")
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
