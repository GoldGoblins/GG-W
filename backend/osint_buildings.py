"""Bounded local footprint tiles. No file, network, inference or repair operation.

Coordinates are two dimensional WGS84 longitude/latitude. Strict simple rings,
disjoint holes and disjoint MultiPolygon interiors are accepted; touching rings,
antimeridian edges, Z/M/EWKT and invalid topology are rejected explicitly.
Exact scaled integer predicates validate the supplied finite JSON numbers, rather
than a tolerance which could silently turn an intersection into a valid ring.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
import re

SCHEMA = "gg.osint.building-tiles.v1"
MAX_BYTES = 2 * 1024**2
MAX_TILES = 128
MAX_FEATURES = 512
MAX_VERTICES = 512
MAX_TOTAL_VERTICES = 8192
MAX_CHECKS = 1_000_000
NO_INFERENCES = ["population", "occupancy", "business", "height", "ownership", "presence"]


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _text(value, label, maximum=300):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(label)
    return value


def _date(value, label):
    if value is None:
        return None
    _text(value, label, 40)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(label + "_TIMEZONE")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _score(value, label):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(label)
    return float(value)


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("FINITE_2D_COORDINATE_REQUIRED")
    decimal = Decimal(str(value))
    if len(decimal.as_tuple().digits) > 16 or decimal.as_tuple().exponent < -12:
        raise ValueError("COORDINATE_PRECISION_MAX_12_DECIMALS_16_DIGITS")
    return float(value) if value != int(value) else int(value)


def parse_number(text):
    """Reject extreme numeric tokens before float underflow can erase them."""
    if len(text) > 32:
        raise ValueError("NUMERIC_TOKEN_LIMIT")
    value = Decimal(text)
    if not value.is_finite() or value.as_tuple().exponent < -12 or len(value.as_tuple().digits) > 16:
        raise ValueError("NUMERIC_PRECISION_LIMIT")
    return _number(float(value))


def loads(raw):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("COMMAND_BYTE_LIMIT")
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("DUPLICATE_JSON_KEY")
            out[key] = value
        return out
    return json.loads(raw, parse_float=parse_number, parse_int=parse_number,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("FINITE_JSON_REQUIRED")), object_pairs_hook=pairs)


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on(a, b, p):
    return _orient(a, b, p) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _cross(a, b, c, d, budget):
    budget[0] += 1
    if budget[0] > MAX_CHECKS:
        raise ValueError("TOPOLOGY_CHECK_LIMIT")
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)
    return ((o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0) and o1 != 0 and o2 != 0 and o3 != 0 and o4 != 0
            or o1 == 0 and _on(a, b, c) or o2 == 0 and _on(a, b, d)
            or o3 == 0 and _on(c, d, a) or o4 == 0 and _on(c, d, b))


def _inside(point, ring):
    inside = False
    for a, b in zip(ring, ring[1:]):
        if _on(a, b, point):
            return False  # boundary is never strict interior
        if (a[1] > point[1]) != (b[1] > point[1]):
            side = _orient(a, b, point)
            if (side > 0) == (b[1] > a[1]):
                inside = not inside
    return inside


def _rings_cross(a, b, budget):
    return any(_cross(p, q, r, s, budget) for p, q in zip(a, a[1:]) for r, s in zip(b, b[1:]))


def _wkt(text):
    _text(text, "WKT_TEXT", MAX_BYTES)
    tokens = re.findall(r"MULTIPOLYGON|POLYGON|[(),]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", text.upper())
    if "".join(tokens) != re.sub(r"\s+", "", text.upper()) or not tokens or tokens[0] not in ("POLYGON", "MULTIPOLYGON"):
        raise ValueError("ONLY_2D_POLYGON_MULTIPOLYGON_WKT")
    index = 1
    def group(depth):
        nonlocal index
        if index >= len(tokens) or tokens[index] != "(":
            raise ValueError("WKT_STRUCTURE")
        index += 1
        out = []
        while True:
            if depth:
                out.append(group(depth - 1))
            else:
                try:
                    out.append([parse_number(tokens[index]), parse_number(tokens[index + 1])])
                    index += 2
                except (IndexError, ValueError):
                    raise ValueError("WKT_2D_PAIR") from None
            if index >= len(tokens):
                raise ValueError("WKT_STRUCTURE")
            char = tokens[index]
            index += 1
            if char == ")":
                return out
            if char != ",":
                raise ValueError("WKT_STRUCTURE")
    kind = "Polygon" if tokens[0] == "POLYGON" else "MultiPolygon"
    coords = group(1 if kind == "Polygon" else 2)
    if index != len(tokens):
        raise ValueError("WKT_TRAILING_DATA")
    return {"type": kind, "coordinates": coords}


def geometry(value, budget=None):
    """Return canonical, strictly validated polygon geometry, never a repair."""
    budget = budget if budget is not None else [0]
    if isinstance(value, str):
        value = _wkt(value)
    if not isinstance(value, dict) or set(value) != {"type", "coordinates"} or value["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError("POLYGON_GEOMETRY_REQUIRED")
    polys = [value["coordinates"]] if value["type"] == "Polygon" else value["coordinates"]
    if not isinstance(polys, list) or not polys or len(polys) > 32:
        raise ValueError("POLYGON_COUNT")
    output, exact = [], []
    vertices = 0
    for poly in polys:
        if not isinstance(poly, list) or not poly or len(poly) > 32:
            raise ValueError("RING_COUNT")
        canonical, rational = [], []
        for rindex, ring in enumerate(poly):
            if not isinstance(ring, list) or not 4 <= len(ring) <= MAX_VERTICES:
                raise ValueError("RING_VERTEX_COUNT")
            vertices += len(ring)
            if vertices > MAX_VERTICES:
                raise ValueError("GEOMETRY_VERTEX_LIMIT")
            points = []
            for point in ring:
                if not isinstance(point, list) or len(point) != 2:
                    raise ValueError("ONLY_2D_COORDINATES")
                x, y = map(_number, point)
                if abs(x) > 180 or abs(y) > 90:
                    raise ValueError("WGS84_BOUNDS")
                points.append([x, y])
            if points[0] != points[-1] or len(set(map(tuple, points[:-1]))) != len(points) - 1:
                raise ValueError("CLOSED_SIMPLE_RING_REQUIRED")
            if any(abs(a[0] - b[0]) > 180 for a, b in zip(points, points[1:])):
                raise ValueError("ANTIMERIDIAN_UNSUPPORTED")
            coords = [tuple(int(Decimal(str(n)) * 10**12) for n in p) for p in points]
            size = len(coords) - 1
            for i in range(size):
                # Adjacent edges may share their endpoint, but may not backtrack.
                if _on(coords[i], coords[(i+1) % size], coords[(i+2) % size]) or _on(coords[(i+1) % size], coords[(i+2) % size], coords[i]):
                    raise ValueError("RING_BACKTRACK")
                for j in range(i + 1, size):
                    if j == i + 1 or i == 0 and j == size - 1:
                        continue
                    if _cross(coords[i], coords[i+1], coords[j], coords[j+1], budget):
                        raise ValueError("SELF_INTERSECTION")
            area = sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(coords, coords[1:]))
            if area == 0:
                raise ValueError("ZERO_AREA")
            if (area > 0) != (rindex == 0):
                points = list(reversed(points))
                coords = list(reversed(coords))
            body = points[:-1]
            pivot = min(range(len(body)), key=lambda i: body[i])
            body = body[pivot:] + body[:pivot]
            canonical.append(body + [body[0]])
            rational.append(coords)
        for i, hole in enumerate(rational[1:], 1):
            if _rings_cross(rational[0], hole, budget) or not _inside(hole[0], rational[0]):
                raise ValueError("HOLE_OUTSIDE_OR_TOUCHING_SHELL")
            for other in rational[1:i]:
                if _rings_cross(other, hole, budget) or _inside(hole[0], other) or _inside(other[0], hole):
                    raise ValueError("OVERLAPPING_OR_TOUCHING_HOLES")
        output.append([canonical[0]] + sorted(canonical[1:], key=_json))
        exact.append(rational)
    def filled(point, poly):
        return _inside(point, poly[0]) and not any(_inside(point, hole) for hole in poly[1:])
    for i, poly in enumerate(exact):
        for other in exact[:i]:
            if any(_rings_cross(a, b, budget) for a in poly for b in other) or filled(poly[0][0], other) or filled(other[0][0], poly):
                raise ValueError("OVERLAPPING_OR_TOUCHING_MULTIPOLYGON")
    output.sort(key=_json)
    return {"type": value["type"], "coordinates": output[0] if value["type"] == "Polygon" else output}


def _metadata(value):
    if not isinstance(value, dict):
        raise ValueError("DATASET_REQUIRED")
    out = {k: _text(value.get(k), "DATASET_" + k.upper()) for k in ("id", "version", "country", "coverage", "source")}
    out.update(valid_from=_date(value.get("valid_from"), "VALID_FROM"), valid_to=_date(value.get("valid_to"), "VALID_TO"))
    if out["valid_from"] and out["valid_to"] and out["valid_from"] >= out["valid_to"]:
        raise ValueError("VALIDITY_INTERVAL")
    gaps = value.get("quality_gaps", [])
    if not isinstance(gaps, list) or len(gaps) > 32:
        raise ValueError("QUALITY_GAPS")
    out["quality_gaps"] = sorted(set(_text(s, "QUALITY_GAP") for s in gaps))
    return out


def _contribution_order(value):
    # Export and history order depend on source evidence, never arrival order
    # or the clock used to display age/freshness.
    return _json({k: v for k, v in value.items() if k not in ("imported_at", "age_seconds", "freshness", "validity")})


class BuildingCatalog:
    """One host-owned local catalog; an atomic failed import preserves all data."""
    def __init__(self):
        self.tiles = {}
        # Source observations are immutable; the chosen confidence filter is
        # separate view state for each explicit dataset version.
        self.confidence_filters = {}
        self.last_attempt_at = None
        self.error = None
        self.selection = {}

    def import_tiles(self, package):
        self.last_attempt_at = _now()
        try:
            if not isinstance(package, dict) or package.get("schema") != SCHEMA:
                raise ValueError("BUILDING_TILE_SCHEMA")
            if len(_json(package).encode("utf-8")) > MAX_BYTES:
                raise ValueError("IMPORT_BYTE_LIMIT")
            meta = _metadata(package.get("dataset"))
            version_key = (meta["id"], meta["version"])
            if any(t["dataset"] != meta for k, t in self.tiles.items() if k[:2] == version_key):
                raise ValueError("DATASET_VERSION_METADATA_CONFLICT")
            threshold = _score(package.get("confidence_threshold"), "CONFIDENCE_THRESHOLD")
            selected = package.get("select_for_map")
            if not isinstance(selected, dict) or set(selected) != {"version", "at"} or selected["version"] != meta["version"]:
                raise ValueError("EXPLICIT_IMPORTED_VERSION_AND_TIME_REQUIRED")
            selected = dict(version=selected["version"], at=_date(selected["at"], "SELECTED_TIME"))
            if selected["at"] is None:
                raise ValueError("SELECTED_TIME_REQUIRED")
            tiles = package.get("tiles")
            if not isinstance(tiles, list) or not tiles or len(tiles) > MAX_TILES:
                raise ValueError("TILE_LIMIT")
            observations, tile_ids, checks, vertices, count = {}, set(), [0], 0, 0
            for tile in tiles:
                if not isinstance(tile, dict):
                    raise ValueError("TILE_REQUIRED")
                tid = _text(tile.get("id"), "TILE_ID")
                if tid in tile_ids:
                    raise ValueError("DUPLICATE_TILE_ID")
                tile_ids.add(tid)
                region = _text(tile.get("region"), "REGION")
                bounds = tile.get("bounds")
                if not isinstance(bounds, list) or len(bounds) != 4:
                    raise ValueError("TILE_BOUNDS")
                bounds = list(map(_number, bounds))
                w, s, e, n = bounds
                if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
                    raise ValueError("TILE_BOUNDS")
                status = tile.get("status")
                features = tile.get("features", [])
                if status not in ("MISSING", "READ_EMPTY", "READ_DATA") or not isinstance(features, list):
                    raise ValueError("TILE_STATUS")
                if (status == "READ_DATA") != bool(features):
                    raise ValueError("TILE_STATUS_CONTENT_MISMATCH")
                read_at = _date(tile.get("read_at"), "READ_AT")
                if status != "MISSING" and read_at is None:
                    raise ValueError("READ_TIME_REQUIRED")
                if status == "MISSING" and read_at is not None:
                    raise ValueError("MISSING_IS_NOT_READ")
                row = dict(dataset=meta, tile_id=tid, region=region, bounds=bounds, status=status,
                           source=_text(tile.get("source"), "TILE_SOURCE"), revision=_text(tile.get("revision"), "TILE_REVISION"),
                           read_at=read_at, imported_at=self.last_attempt_at, features=[])
                for feature in features:
                    count += 1
                    if count > MAX_FEATURES or not isinstance(feature, dict):
                        raise ValueError("FEATURE_LIMIT")
                    if ("geometry" in feature) == ("wkt" in feature):
                        raise ValueError("ONE_GEOMETRY_OR_WKT_REQUIRED")
                    geom = geometry(feature.get("geometry", feature.get("wkt")), checks)
                    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
                    vertices += sum(len(ring) for poly in polys for ring in poly)
                    if vertices > MAX_TOTAL_VERTICES:
                        raise ValueError("TOTAL_VERTEX_LIMIT")
                    props = feature.get("properties", {})
                    if not isinstance(props, dict):
                        raise ValueError("FEATURE_PROPERTIES")
                    row["features"].append(dict(id=_text(feature.get("id"), "OBJECT_ID"), geometry=geom,
                                                confidence=_score(feature.get("confidence", props.get("confidence")), "CONFIDENCE")))
                row["features"].sort(key=_json)
                # Preserve competing observations, even under the same claimed
                # source revision. A different polygon must reach the existing
                # conflict grouping, never overwrite its previous evidence.
                # Import time and a later view-filter choice do not create a
                # new source observation or refresh its original import time.
                evidence = {k: v for k, v in row.items() if k != "imported_at"}
                key = (*version_key, tid, hashlib.sha256(_json(evidence).encode("utf-8")).hexdigest())
                observations[key] = self.tiles.get(key, row)
            candidate = {**self.tiles, **observations}
            if len(candidate) > MAX_TILES or sum(len(t["features"]) for t in candidate.values()) > MAX_FEATURES:
                raise ValueError("CATALOG_LIMIT")
            if len(_json(candidate_to_list := list(candidate.values())).encode("utf-8")) > MAX_BYTES:
                raise ValueError("CATALOG_BYTE_LIMIT")
            all_vertices = 0
            for entry in candidate_to_list:
                for feature in entry["features"]:
                    geom = feature["geometry"]
                    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
                    all_vertices += sum(len(ring) for poly in polys for ring in poly)
            if all_vertices > MAX_TOTAL_VERTICES:
                raise ValueError("CATALOG_VERTEX_LIMIT")
            self.tiles = candidate
            self.confidence_filters[version_key] = threshold
            self.selection[meta["id"]] = dict(selected, confidence_threshold=threshold)
            self.error = None
            return self.snapshot()
        except (ValueError, TypeError, RecursionError, OverflowError) as exc:
            self.error = str(exc)[:180]
            raise ValueError(self.error) from None

    def snapshot(self, now=None):
        now = _date(now or _now(), "NOW")
        stamp = datetime.fromisoformat(now.replace("Z", "+00:00"))
        def age(value):
            return max(0, (stamp - datetime.fromisoformat(value.replace("Z", "+00:00"))).total_seconds()) if value else None
        groups, tiles = {}, []
        for key, tile in sorted(self.tiles.items()):
            info = {k: deepcopy(v) for k, v in tile.items() if k != "features"}
            start, end = tile["dataset"]["valid_from"], tile["dataset"]["valid_to"]
            info.update(raw_count=len(tile["features"]), age_seconds=age(tile["read_at"]),
                        confidence_threshold=self.confidence_filters[key[:2]],
                        freshness="UNKNOWN" if not tile["read_at"] or tile["read_at"] > now else "STALE" if age(tile["read_at"]) > 86400 else "CURRENT",
                        validity="NOT_YET_VALID" if start and now < start else "EXPIRED" if end and now >= end else "DECLARED_INTERVAL" if start or end else "UNKNOWN")
            tiles.append(info)
            for feature in tile["features"]:
                oid = (key[0], feature["id"])
                contribution = {**deepcopy(info), "confidence": feature["confidence"]}
                threshold = self.confidence_filters[key[:2]]
                contribution["passes_threshold"] = threshold is None or feature["confidence"] is not None and feature["confidence"] >= threshold
                groups.setdefault(oid, {}).setdefault(key[1], []).append((feature["geometry"], contribution))
        objects, features = [], []
        for key, versions in sorted(groups.items()):
            selection = self.selection[key[0]]
            selected_version = selection["version"]
            values = versions.get(selected_version, [])
            uid = _json(list(key))
            histories = []
            for version, observations in sorted(versions.items()):
                vgeometry = {}
                for geom, contribution in observations:
                    vgeometry.setdefault(_json(geom), []).append(contribution)
                histories.append(dict(version=version, geometry_conflict=len(vgeometry) > 1,
                                      variants=[dict(geometry=json.loads(g), contributions=sorted(cs, key=_contribution_order)) for g, cs in sorted(vgeometry.items())]))
            obj = dict(id=uid, object_id=key[1], dataset_id=key[0], dataset_version=selected_version, selected_at=selection["at"],
                       versions=histories, kind="buildings", source_key=key[0], title=key[1])
            if not values:
                obj.update(status="MISSING_SELECTED_VERSION", contributions=[], geometry_conflict=False, variants=[])
                objects.append(obj)
                continue
            variants = {}
            for geom, contribution in values:
                variants.setdefault(_json(geom), []).append(contribution)
            contributions = sorted((c for _, c in values), key=_contribution_order)
            obj.update(contributions=contributions, geometry_conflict=len(variants) > 1,
                       variants=[dict(geometry=json.loads(g), contributions=sorted(cs, key=_contribution_order)) for g, cs in sorted(variants.items())])
            interval = contributions[0]["dataset"]
            at = selection["at"]
            valid = (not interval["valid_from"] or at >= interval["valid_from"]) and (not interval["valid_to"] or at < interval["valid_to"])
            eligible = valid and any(c["passes_threshold"] for c in contributions)
            obj["status"] = "GEOMETRY_CONFLICT" if obj["geometry_conflict"] else "INCLUDED" if eligible else "FILTERED_CONFIDENCE"
            if not valid and not obj["geometry_conflict"]:
                obj["status"] = "OUTSIDE_SELECTED_INTERVAL"
            if not obj["geometry_conflict"]:
                geom = values[0][0]
                point = geom["coordinates"][0][0] if geom["type"] == "Polygon" else geom["coordinates"][0][0][0]
                obj.update(geometry=geom, lon=point[0], lat=point[1])
                if eligible:
                    # Dynamic age/import time belongs to the view, not stable export.
                    stable = [{k: v for k, v in c.items() if k not in ("imported_at", "age_seconds", "freshness", "validity")} for c in contributions]
                    props = dict(id=uid, object_id=key[1], dataset_id=key[0], dataset_version=selected_version, selected_at=at, source_key=obj["source_key"], kind="buildings", contributions=stable, inference="FOOTPRINT_ONLY")
                    features.append(dict(type="Feature", id=uid, geometry=deepcopy(geom), properties=props))
            objects.append(obj)
        geojson = dict(type="FeatureCollection", features=features, selection={k: deepcopy(v) for k, v in sorted(self.selection.items())})
        return dict(schema=SCHEMA, status="ERROR_RETAINED" if self.error else "LOCAL_DATA" if tiles else "MISSING",
                    last_attempt_at=self.last_attempt_at, error=self.error, tiles=tiles, objects=objects, geojson=geojson,
                    export_sha256=hashlib.sha256(_json(geojson).encode("utf-8")).hexdigest(),
                    inference="FOOTPRINT_ONLY", prohibited_inferences=NO_INFERENCES,
                    limits=dict(bytes=MAX_BYTES, tiles=MAX_TILES, features=MAX_FEATURES, vertices_per_geometry=MAX_VERTICES,
                                total_vertices=MAX_TOTAL_VERTICES, topology_checks=MAX_CHECKS),
                    geometry_support="STRICT_2D_WGS84_POLYGON_MULTIPOLYGON_DISJOINT_HOLES_NO_TOUCH_NO_ANTIMERIDIAN")

    def command(self, request):
        if not isinstance(request, dict) or set(request) - {"op", "package", "dataset_id", "version", "at"}:
            raise ValueError("BUILDING_COMMAND")
        op = request.get("op")
        if op == "IMPORT":
            return self.import_tiles(request.get("package"))
        if op == "SNAPSHOT":
            return self.snapshot()
        if op == "EXPORT":
            return self.snapshot()["geojson"]
        if op == "SELECT":
            dataset = _text(request.get("dataset_id"), "DATASET_ID")
            version = _text(request.get("version"), "VERSION")
            at = _date(request.get("at"), "SELECTED_TIME")
            if not at or not any(k[:2] == (dataset, version) for k in self.tiles):
                raise ValueError("SELECTED_VERSION_NOT_IMPORTED")
            self.selection[dataset] = dict(version=version, at=at, confidence_threshold=self.confidence_filters[(dataset, version)])
            return self.snapshot()
        if op == "CLEAR":
            self.tiles, self.error, self.selection, self.confidence_filters = {}, None, {}, {}
            return self.snapshot()
        raise ValueError("BUILDING_OPERATION")
