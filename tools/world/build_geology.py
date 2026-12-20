"""Build the offline geological atlas from GLiM 0.5° and three SGU ZIPs.

python tools/world/build_geology.py INPUT_DIRECTORY
See SURVEY-CREDITS.md for sources. Raster samples are pixel centres, not
polygon area estimates. Keep the mineral observations as separate points.
"""
from __future__ import annotations

import base64
import csv
import json
from pathlib import Path
import re
import sqlite3
import struct
import sys
import zipfile

import numpy as np


TARGET = Path(__file__).resolve().parents[2] / "qml/components/engine/RelationCloudGeologyData.js"
EAST, NORTH, WIDTH, HEIGHT, STEP = 200000, 6000000, 800, 1700, 1000


def lithology(source):
    with zipfile.ZipFile(source) as z:
        legend = csv.reader(z.read("Classnames.txt").decode("ascii").splitlines(), delimiter=";")
        next(legend)
        assert [row[-1] for row in legend] == "su vb ss pb sm sc va mt pa vi wb py pi ev nd ig".split()
        with z.open("glim_wgs84_0point5deg.txt.asc") as f:
            assert [float(f.readline().split()[1]) for _ in range(6)] == [720, 360, -180, -90, .5, -9999]
            grid = np.loadtxt(f, dtype=np.int16)
    assert grid.shape == (360, 720)
    grid[grid == -9999] = 0
    assert grid.min() == 0 and grid.max() == 16
    return grid.astype("uint8")


def gpkg(source):
    with zipfile.ZipFile(source) as z:
        info, = [f for f in z.infolist() if f.filename.endswith(".gpkg")]
        if info.file_size > 150_000_000:
            raise ValueError(info.filename)
        raw = bytearray(z.read(info))
    # Standalone snapshot. SQLite's in-memory reader needs rollback mode.
    raw[18:20] = b"\1\1"
    db = sqlite3.connect(":memory:")
    db.deserialize(raw)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    assert set(db.execute("SELECT DISTINCT srs_id FROM gpkg_geometry_columns")) == {(3006,)}
    return db


def polygons(data):
    """Read the specific little-endian 2D GeoPackage polygon encodings."""
    assert data[:4] == b"GP\0\3" and struct.unpack_from("<i", data, 4)[0] == 3006
    offset = 40

    def integer():
        nonlocal offset
        offset += 4
        return struct.unpack_from("<I", data, offset - 4)[0]

    def kind():
        nonlocal offset
        assert data[offset] == 1
        offset += 1
        return integer()

    multi = kind()
    assert multi in (3, 6)
    for _ in range(integer() if multi == 6 else 1):
        if multi == 6:
            assert kind() == 3
        rings = []
        for _ in range(integer()):
            count = integer()
            ring = np.frombuffer(data, "<f8", count*2, offset).reshape(count, 2)
            offset += count*16
            assert np.array_equal(ring[0], ring[-1])
            rings.append(ring)
        yield rings
    assert offset == len(data)


def sample_polygon(grid, rings, label):
    # Intersect edges with the half-open set of scan lines [lower,upper).
    # All rings participate, so islands inside holes retain their own class.
    intersections = {}
    for ring in rings:
        y = np.ceil((ring[:, 1] - NORTH)/STEP - .5).astype(np.int32)
        for k in np.flatnonzero(y[:-1] != y[1:]):
            x0, y0 = ring[k]
            x1, y1 = ring[k+1]
            for row in range(min(y[k], y[k+1]), max(y[k], y[k+1])):
                x = x0 + (x1-x0)*((NORTH+(row+.5)*STEP)-y0)/(y1-y0)
                intersections.setdefault(row, []).append(x)
    for row, xs in intersections.items():
        assert len(xs) % 2 == 0 and 0 <= row < HEIGHT
        xs.sort()
        for left, right in zip(xs[::2], xs[1::2]):
            a, b = [int(np.ceil((x-EAST)/STEP-.5)) for x in (left, right)]
            assert 0 <= a <= b <= WIDTH
            grid[row, a:b] = label


def raster(source, table, column):
    db = gpkg(source)
    try:
        labels = [""] + [r[0] for r in db.execute(f"SELECT DISTINCT {column} FROM {table} ORDER BY 1")]
        assert len(labels) <= 256
        lookup = {name: i for i, name in enumerate(labels)}
        grid = np.zeros((HEIGHT, WIDTH), dtype="uint8")
        for geom, name in db.execute(f"SELECT geom, {column} FROM {table} ORDER BY id"):
            for rings in polygons(geom):
                sample_polygon(grid, rings, lookup[name])
        return labels, grid
    finally:
        db.close()


def encode(grid):
    rows = []
    for row in grid:
        if not row.any():
            rows.append("")
            continue
        data = bytearray()
        start = 0
        for end in [*np.flatnonzero(row[1:] != row[:-1])+1, len(row)]:
            while start < end:
                size = min(255, end-start)
                data.extend((size, row[start]))
                start += size
        rows.append(base64.b64encode(data).decode())
    return rows


def occurrences(source):
    db = gpkg(source)
    labels, points = {}, bytearray()
    try:
        for x, y, metals, kind, quality in db.execute(
            "SELECT e_sweref,n_sweref,main_commo,main_type,coord_qlt FROM mineralresurser ORDER BY n_sweref,id"
        ):
            key = (metals.strip("; ") or kind, int(re.search(r"\d+", quality).group()))
            index = labels.setdefault(key, len(labels))
            assert int(x) == x and int(y) == y
            points.extend(int(x).to_bytes(3, "little"))
            points.extend(int(y).to_bytes(3, "little"))
            points.extend(index.to_bytes(2, "little"))
    finally:
        db.close()
    return list(labels), base64.b64encode(points).decode(), len(points)//8


def build(get):
    world = lithology(get("hartmann-moosdorf_2012"))
    rock, bed = raster(get("berggrund1miljon"), "berggrundsytor", "litologi")
    soils, cover = raster(get("jordarter1miljon"), "grundlager", "jg2_tx")
    names, points, count = occurrences(get("mineralresurser"))
    out = ["// Generated by tools/world/build_geology.py. GLiM (Hartmann & Moosdorf 2012, CC BY 3.0) and SGU (CC0).",
           "// Source citations and transformations in tools/world/SURVEY-CREDITS.md."]
    for name, value in (("world", encode(world)), ("bed", encode(bed)), ("cover", encode(cover)),
                        ("rock", rock), ("soils", soils), ("names", names), ("points", points)):
        out.append(f"export const {name}="+json.dumps(value, ensure_ascii=False, separators=(",", ":"))+";")
    print("Nonempty cells GLiM, SGU bedrock, soil and number of point records:",
          *(int(np.count_nonzero(g)) for g in (world, bed, cover)), count)
    TARGET.write_bytes(("\n".join(out)+"\n").encode("utf-8"))


if __name__ == "__main__":
    build(lambda name: Path(sys.argv[1]) / (name+".zip"))
