"""Rebuild the offline trajectory tables from public science datasets.

Run the named sections only, from the project root. The program writes
compact JS data modules. It never keeps downloads or executes source from
the archives. Dates and normalization are documented in SURVEY-CREDITS.md.
"""
import argparse
import base64
import csv
import datetime as dt
import io
import json
import math
from pathlib import Path
import re
import struct
import subprocess
from urllib.parse import urlencode

import numpy as np

ENGINE = Path(__file__).resolve().parents[2] / "qml/components/engine"
EPOCH = dt.date(2000, 1, 1)
END = dt.date(2026, 12, 1)
NAIF = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/"
HORIZONS = "https://ssd.jpl.nasa.gov/api/horizons.api?"
SMHI = "https://opendata-download-{}obs.smhi.se/api/version/latest/parameter/"


def download(url, limit=64_000_000):
    """Public data files and machine interfaces. Use the OS trust store."""
    r = subprocess.run(
        ["curl", "--disable", "--max-time", "180", "--proto", "=https",
         "--proto-redir", "=https", "--location", "--compressed", "--silent",
         "--max-filesize", str(limit), "--retry", "2", "--retry-delay", "3",
         "--fail", "--output", "-", url], capture_output=True, timeout=560,
    )
    if r.returncode or not 1 <= len(r.stdout) <= limit:
        raise ValueError(f"Data transfer failed for {url.split('?')[0]} ({r.returncode})")
    return r.stdout


def encode(data):
    return base64.b64encode(data).decode("ascii")


def emit(name, note, **objects):
    path = ENGINE / f"RelationCloud{name}.js"
    src = f"// {note}\n// tools/world/build_history.py · see SURVEY-CREDITS.md\n"
    for key, data in objects.items():
        src += f"export const {key}=" + json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + ";\n"
    path.write_text(src, encoding="utf-8", newline="\n")
    print(name, len(src.encode()), "bytes", flush=True)


def coefficients(a):
    # Signed base-128 coding down to one metre. The 53-bit JS mantissa
    # stores even the constant terms for Pluto without truncation.
    raw = bytearray()
    for x in a.ravel():
        n = int(x)
        n = 2*n if n >= 0 else -2*n-1
        while n >= 128:
            raw.append((n & 127) | 128)
            n //= 128
        raw.append(n)
    return encode(raw)


def ephemeris():
    # NAIF DAF/SPK, type 2 Chebyshev polynomial records, ICRF km.
    binary = download(NAIF + "de440.bsp", 136_000_000)
    assert binary[:8] == b"DAF/SPK " and binary[88:96] == b"LTL-IEEE"
    assert struct.unpack_from("<ii", binary, 8) == (2, 6)
    record = struct.unpack_from("<i", binary, 76)[0]
    segments = {}
    while record:
        offset = (record-1)*1024
        nxt, _, entries = struct.unpack_from("<3d", binary, offset)
        for k in range(int(entries)):
            _, _, body, centre, frame, kind, i, j = struct.unpack_from(
                "<2d6i", binary, offset + 24 + 40*k)
            if body not in (*range(1, 11), 301, 399):
                continue
            assert centre == (3 if body in (301, 399) else 0)
            assert frame == 1 and kind == 2 and body not in segments
            start, span, length, count = struct.unpack_from("<4d", binary, (j-4)*8)
            start, span, length, count = start/86400, span/86400, int(length), int(count)
            assert j-i+1 == count*length+4
            degree = (length-2)//3
            lo, hi = math.floor((-73048-start)/span), math.floor((18262-start)/span)+1
            assert 0 <= lo < hi <= count
            rows = np.frombuffer(binary, dtype="<f8", count=count*length,
                                 offset=(i-1)*8).reshape((count, length))[lo:hi]
            assert np.all(rows[:, 1] == span*43200)
            raw = rows[:, 2:].reshape((-1, 3, degree))*1000
            packed = np.rint(raw).astype(np.int64)
            # Absolute bound even at endpoints where |T_k| = 1.
            bound = np.max(np.sum(abs(packed-raw), axis=2))
            assert bound <= degree*.5
            segments[body] = [start+lo*span, span, degree, hi-lo, coefficients(packed)]
            print("DE440", body, hi-lo, degree, "max axis error bound m", round(bound, 3), flush=True)
        record = int(nxt)
    assert len(segments) == 12
    emit("EphemerisData", "NASA JPL DE440 · ICRF · TDB · metres · 1800–2049", segments=segments)


def dap_months(key, grid):
    # NOAA PSL THREDDS DAP2. Constrain at source, and read the map
    # coordinates that belong to this particular variable.
    root = "https://psl.noaa.gov/thredds/dodsC/Datasets/ncep.reanalysis.derived/"
    name = key.split("/")[1].split(".")[0]
    query = name + "[0:1:935]" + grid
    payload = download(root + key + ".mon.mean.nc.dods?" +
                       query.replace("[", "%5B").replace("]", "%5D"))
    desc, raw = payload.split(b"\nData:\n", 1)
    dims = tuple(int(v) for v in re.findall(rb"= (\d+)\]", desc)[:3])
    assert len(dims) == 3 and dims[0] == 936
    cursor = 0

    def array(size, kind=">f4"):
        nonlocal cursor
        assert struct.unpack_from(">2I", raw, cursor) == (size, size)
        a = np.frombuffer(raw, dtype=kind, count=size, offset=cursor+8)
        cursor += 8 + a.nbytes
        return a.astype(np.float64)

    field = array(math.prod(dims)).reshape(dims)
    time = array(dims[0], ">f8")
    latitude = array(dims[1])
    longitude = array(dims[2])
    expected = [(dt.date(1948+i//12, 1+i%12, 1)-dt.date(1800, 1, 1)).days*24 for i in range(936)]
    assert np.array_equal(time, expected) and len(raw) == cursor
    assert np.all(np.abs(field) < 2000) and np.all(latitude[:-1] > latitude[1:])
    assert np.allclose(longitude, np.arange(dims[2])*360/dims[2])
    return field, latitude


def weather():
    # Keep the actual Gaussian latitudes. SLP uses its own 2.5 degree
    # geographic grid. Pull extra parallels for vertical interpolation.
    layers = {}
    lats = None
    for name, key, low, unit in [
        ("air", "surface_gauss/air.2m", 187, .5),
        ("east", "surface_gauss/uwnd.10m", -16, .125),
        ("north", "surface_gauss/vwnd.10m", -16, .125),
        ("humidity", "surface_gauss/shum.2m", 0, .11),
        ("cover", "other_gauss/tcdc.eatm", 0, .4),
        ("rain", "surface_gauss/prate.sfc", 0, 1/32),
        ("light", "surface_gauss/dswrf.sfc", 0, 2.2),
        ("skin", "surface_gauss/skt.sfc", -98, .56),
        ("ice", "surface_gauss/icec.sfc", 0, .004),
        ("pressure", "surface/slp", 950, .55),
    ]:
        if name == "pressure":
            values, lat = dap_months(key, "[0:1:72][0:3:143]")
            y = (90-lats)/2.5
            i = y.astype(int)
            f = (y-i).reshape((1, -1, 1))
            values = (1-f)*values[:, i, :] + f*values[:, i+1, :]
        else:
            values, lat = dap_months(key, "[1:4:93][0:4:191]")
            if lats is None:
                lats = lat
            assert np.array_equal(lat, lats)
        assert values.shape == (936, 24, 48)
        if name == "rain":
            values = np.sqrt(np.maximum(0, values*86400))
        if name == "light":
            values = np.maximum(0, values)
        coded = np.rint((values-low)/unit)
        print(name, round(values.min(), 3), round(values.max(), 3), flush=True)
        assert 0 <= coded.min() <= coded.max() <= 255
        layers[name] = [low, unit, encode(coded.astype("u1").tobytes())]
    emit("Reanalysis", "NCEP/NCAR Reanalysis 1 · NOAA PSL · 1948–2025 monthly subsample",
         latitudes=np.round(lats, 5).tolist(), grids=layers)


def comets():
    # Keep every other sample and check midpoints against withheld vectors.
    series = {}
    for symbol in ("1P", "67P", "C/1995 O1"):
        params = dict(COMMAND="DES="+symbol+";CAP;", OBJ_DATA="YES", EPHEM_TYPE="VECTORS",
                      CENTER="500@10", REF_PLANE="FRAME", VEC_TABLE="2", OUT_UNITS="KM-S",
                      CSV_FORMAT="YES", START_TIME="1800-01-01", STOP_TIME="2050-01-16",
                      STEP_SIZE="4d")
        query = urlencode({k: "'"+v+"'" for k, v in params.items()})
        text = json.loads(download(HORIZONS+"format=json&"+query))["result"]
        assert "Sun (10)" in text and "ICRF" in text
        arc = re.search(r"data arc: (\d{4}-\d\d-\d\d to \d{4}-\d\d-\d\d)", text)[1]
        rows = [r.split(",") for r in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()]
        times = np.array([float(r[0])-2451545 for r in rows])
        assert times[0] == -73048.5 and times[-2] > 18262 and np.all(np.diff(times) == 4)
        values = np.array([[float(x) for x in r[2:8]] for r in rows])
        assert values.shape == (len(times), 6) and np.isfinite(values).all()
        # Positions stored to 10 m, rates to 0.1 mm/s.
        factor = np.array([100., 100., 100., 1e7, 1e7, 1e7])
        kept = np.rint(values[::2]*factor).astype(np.int64)
        points = kept/factor
        # Hermite through two velocities and positions on either
        # side (one-sided at the first and last interval).
        i0 = np.clip(np.arange(len(points)-1)-1, 0, len(points)-4)
        t = (np.arange(len(points)-1) + .5 - i0)[:, None]
        mids = np.zeros((len(i0), 3))
        for i in range(4):
            li = math.prod((t-j)/(i-j) for j in range(4) if j != i)
            slope = sum(1/(i-j) for j in range(4) if j != i)
            v = points[i0+i]
            mids += li**2*((1-2*(t-i)*slope)*v[:, :3] + 8*86400*(t-i)*v[:, 3:])
        err = np.linalg.norm(mids-values[1:2*len(mids):2, :3], axis=1)
        print(symbol, len(kept), "knots, midpoint km median, p99, maximum",
              np.round(np.percentile(err, [50, 99, 100]), 5), flush=True)
        assert err.max() < 50000
        series[symbol] = [arc, len(kept), round(err.max(), 2), coefficients(kept)]
    emit("CometData", "NASA JPL Horizons · heliocentric ICRF · TDB · 8-day intervals", series=series)


def smhi(source, param, station):
    data = download(SMHI.format(source) + f"{param}/station/{station}/period/corrected-archive/data.csv")
    raw = data.decode("utf-8-sig").splitlines()
    assert int(raw[1].split(";")[1]) == station
    return raw


def daycode(day):
    return (dt.date.fromisoformat(day)-EPOCH).days


def daytable(data, scale, count, quality=None):
    days = sorted(data)
    valid = np.array([data[i] for i in days]).reshape((-1, count))
    a = np.rint(valid*scale)
    finite = a[np.isfinite(a)]
    assert finite.min() > -32768 and finite.max() <= 32767
    values = np.full((days[-1]-days[0]+1, count), -32768, dtype="<i2")
    values[np.array(days)-days[0]] = np.where(np.isfinite(a), a, -32768).astype("<i2")
    tab = [days[0], scale, encode(values.tobytes())]
    if quality is not None:
        tab.append(encode(np.packbits([quality.get(i) == "G" for i in range(days[0], days[-1]+1)]).tobytes()))
    return tab


def stations():
    basins = {}
    for key, ids in (
        ("vänern", (20059, 1954, 80133)),
        ("vättern", (154, 1950, 80134)),
        ("mälaren", (20389, 20040, None)),
        ("siljan", (1906, None, None)),
        ("hjälmaren", (20380, None, None)),
        ("båven", (2587, None, None)),
        ("ringsjön", (2176, None, None)),
        ("storsjön", (20048, None, None)),
        ("klarälven", (None, 1703, 80131)),
        ("göta älv", (None, None, 80125)),
        ("göteborgsgrenen", (None, None, 80156)),
        ("emån", (None, 20002, None)),
        ("ångermanälven", (None, 2133, None)),
        ("kalixälven", (None, 2358, None)),
        ("torneälven", (None, 16722, None)),
        ("pite älv", (None, 1387, None)),
        ("lule älv", (None, 2131, None)),
        ("ume älv", (None, 1734, None)),
        ("skellefte älv", (None, 1870, None)),
        ("indalsälven", (None, 2185, None)),
        ("ljusnan", (None, 2384, None)),
        ("ljungan", (None, 1471, None)),
        ("dalälven", (None, 2423, None)),
    ):
        basins[key] = {}
        for param, station, field, scale in zip((3, 1, 4), ids, ("level", "flow", "water"), (100, 10, 100)):
            if station is None:
                continue
            data, flags = {}, {}
            raw = smhi("hydro", param, station)
            name, _, _, lat, lon, *_ = raw[1].split(";")
            for row in raw:
                if not re.match(r"\d{4}-\d\d-\d\d;", row):
                    continue
                date, value, flag, *_ = row.split(";")
                if not value or flag not in ("G", "O", "Y") or date >= END.isoformat():
                    continue
                k = daycode(date)
                val = float(value.replace(",", "."))/(100 if field == "level" else 1)
                # Two isolated drops of over twenty metres (quality O)
                # separated by ordinary readings around 53.5 m. Leave
                # explicit gaps. Do not repair them from later dates.
                if (station == 2176 and flag == "O" and val < 50 and
                        ("2024-09-28" <= date <= "2024-10-05" or
                         "2024-10-17" <= date <= "2024-10-18")):
                    continue
                data[k] = val
                flags[k] = flag
            print(name, field, len(data), min(data.values()), max(data.values()), flush=True)
            while max(abs(x) for x in data.values()) * scale >= 32767:
                scale //= 2  # 0.2 m³/s for the highest discharges.
            basins[key][field] = [name, float(lon), float(lat), daytable(data, scale, 1, flags)]
    emit("GaugeData", "SMHI HydroObs · CC BY 4.0 · selected days, levels in m", basins=basins)


def localweather():
    rows = []
    # Archive covers different date ranges by parameter. Preserve missing
    # values, derive vector wind from *simultaneous* speed and direction.
    for station in (83190, 84520, 96190, 71380):
        a = np.full(((END-dt.date(1995, 1, 1)).days, 24, 7), np.nan)
        first = daycode("1995-01-01")
        for index, param in enumerate((1, 3, 4, 6, 7, 9, 16)):
            raw = smhi("met", param, station)
            name = raw[1].split(";")[0]
            meta = [r.split(";") for r in raw if re.match(r"\d{4}-\d\d-\d\d ", r)][-1]
            if not index:
                lat, lon = map(float, meta[3:5])
            for row in raw:
                if len(row) < 22 or row[10] != ";" or not row[0].isdigit():
                    continue
                date, time, value, flag, *_ = row.split(";")
                if date < "1995-01-01" or date >= END.isoformat() or flag not in ("G", "Y") or not value:
                    continue
                # Precipitation is for the preceding hour.
                h = 24*(daycode(date)-first)+int(time[:2])-(param == 7)
                v = float(value.replace(",", "."))
                # SMHI 16: 113 means the sky was obscured (e.g. by fog).
                # Drop the flag BEFORE averaging, even on a partly clear day.
                if (param in (16, 6) and not 0 <= v <= 100) or (param == 3 and not 0 <= v <= 360):
                    continue
                if param in (4, 7) and v < 0:
                    continue
                if 0 <= h < a.shape[0]*24:
                    a[h//24, h % 24, index] = v
        theta = np.deg2rad(a[:, :, 1])
        speed = a[:, :, 2].copy()
        a[:, :, 1] = -np.sin(theta)*speed
        a[:, :, 2] = -np.cos(theta)*speed
        count = np.isfinite(a).sum(axis=1)
        means = np.nansum(a, axis=1)/np.maximum(count, 1)
        means[count < 18] = np.nan
        means[:, 4] = np.sum(a[:, :, 4], axis=1)
        means[:, 5] -= 1000
        assert np.nanmin(means[:, 6]) >= 0 and np.nanmax(means[:, 6]) <= 100
        data = {i+first: row for i, row in enumerate(means) if np.isfinite(row).any()}
        print(name, round(lon, 3), round(lat, 3), np.isfinite(means).sum(axis=0), flush=True)
        rows.append([name, lon, lat, daytable(data, 100, 7)])
    emit("StationData", "SMHI MetObs · CC BY 4.0 · daily aggregates · 18+ hours, 24 for rain", stations=rows)


def priors():
    # Build inputs beside the checked out public catalogues. No
    # dependency on Git hosting or package code in the running lab.
    root = Path.cwd()
    table = root / "bao_data/desi_bao_dr2"
    source = "desi_gaussian_bao_ALL_GCcomb_"
    rows = (table / (source + "mean.txt")).read_text().splitlines()
    means = [[float(z), float(value), measure[:2]] for z, value, measure in
             (l.split() for l in rows if l.strip() and not l.startswith("#"))]
    cov = np.loadtxt(table / (source + "cov.txt"))
    assert len(means) == 13 and cov.shape == (13, 13) and np.linalg.eigvalsh(cov).min() > 0
    emit("Rulers", "DESI DR2 BAO · combined sample · distances/r_d", means=means, covariance=cov.tolist())

    src = (ENGINE / "RelationCloudStarData.js").read_text(encoding="utf-8").split(chr(96))[1]
    stars = np.frombuffer(base64.b64decode(src), "<f4").reshape((-1, 5))
    wanted = {r[:3].tobytes(): [] for r in stars}
    with (root / "HYG-Database/hyg/CURRENT/hygdata_v41.csv").open(encoding="utf-8") as file:
        for record in csv.DictReader(file):
            xyz = np.array([record[k] for k in "xyz"], dtype="<f4").tobytes()
            if xyz in wanted:
                wanted[xyz].append([float(record["v"+k]) for k in "xyz"])
    assert sum(map(len, wanted.values())) == len(stars)
    # Same unresolved pair as the photometry. Keep both rows in source order.
    rates = np.array([wanted[s[:3].tobytes()].pop(0) for s in stars], dtype="<f4")
    assert np.isfinite(rates).all() and np.abs(rates).max() < .01
    emit("Motions", "HYG v4.1 · David Nash / Astronexus · CC BY-SA 4.0 · ICRS pc/year",
         motions=encode(rates.tobytes()))


def localgalaxies():
    """2MRS Table 3. Missing redshifts stay blank, never a zero."""
    table = download('https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source=J/ApJS/199/26/table3&-out.max=unlimited&-out=RAJ2000,DEJ2000,cz,e_cz,ID').decode('utf-8')
    data = bytearray()
    positive = measured = 0
    for line in table.splitlines():
        if not line or not line[0].isdigit():
            continue
        lon, lat, vel, err, tag = line.split('\t')
        ra, dec = round(float(lon)*1e5), round(float(lat)*1e5)
        cz = int(vel) if vel.strip() else -2147483648
        sig = int(err) if err.strip() else -1
        measured += int(cz != -2147483648)
        positive += int(cz > 0)
        assert 0 <= ra < 36000000 and -9000000 <= dec <= 9000000 and len(tag.strip()) <= 16
        data.extend(struct.pack('<iiih16s', ra, dec, cz, sig, tag.strip().encode('ascii')))
    assert len(data) == 44599*30 and measured > 43000
    print('2MRS', measured, 'measured,', positive, 'positive')
    emit('LocalGalaxies', 'Huchra et al. 2012 · 2MRS Table 3 via CDS VizieR · J2000, cz km/s',
         census=encode(data), measured=measured, positive=positive)

def ring_index(n, z, turns):
    """HEALPix RING zero-based pixel from sin(latitude) and lon/(pi/2)."""
    z, t = np.broadcast_arrays(z, turns % 4)
    za = np.abs(z)
    p = 12*n*n
    offset = 2*n*(n-1)
    a, b = n*(t+.5), .75*n*z
    jp = np.floor(a-b).astype(int)
    jm = np.floor(a+b).astype(int)
    ir = n+1+jp-jm
    ip = ((jp+jm-n+1+(ir&1))//2) % (4*n)
    eq = offset+(ir-1)*4*n+ip
    r = n*np.sqrt(3*(1-za))
    f = t%1
    ir = (f*r).astype(int)+((1-f)*r).astype(int)+1
    ip = (t*ir).astype(int)
    polar = np.where(z>0, 2*ir*(ir-1)+ip, p-2*ir*(ir+1)+ip)
    return np.where(za<=2/3, eq, polar)


def synthesis(alm, width, height, fwhm):
    """Normalized spherical harmonics, Galactic longitude increasing east.
    Rows run from south to north. Real inverse FFT supplies both signs of m.
    """
    top = alm.shape[0]
    assert width >= 2*top
    z = np.sin(np.pi*((np.arange(height)+.5)/height-.5))
    ring = np.zeros((height, width//2+1), complex)
    wave = np.arange(top)
    alm = alm*np.exp(-wave*(wave+1)*np.radians(fwhm)**2/(16*np.log(2)))[:, None]
    diagonal = np.full(height, 1/math.sqrt(4*math.pi))
    for m in range(top):
        x, y = 0, diagonal
        ring[:, m] = alm[m, m]*y
        for ell in range(m+1, top):
            a = math.sqrt((4*ell*ell-1)/(ell*ell-m*m))
            b = math.sqrt(max(0, ((ell-1)**2-m*m)/(4*(ell-1)**2-1)))
            x, y = y, a*(z*y-b*x)
            ring[:, m] += y*alm[ell, m]
        diagonal = -diagonal*np.sqrt((1-z*z)*(2*m+3)/(2*m+2))
        ring[:, m] *= np.exp(1j*m*math.pi/width)
    return np.fft.irfft(ring, axis=-1)*width


def lensing():
    """Carron et al. PR4 MV (2018-like) kappa. No unmasking/inpainting."""
    import gzip, tarfile
    url = 'https://github.com/carronj/planck_PR4_lensing/releases/download/Data/PR42018like_maps.tar'
    buf = download(url, 253_000_000)
    assert len(buf) == 252317696
    with tarfile.open(fileobj=io.BytesIO(buf), mode='r:') as tar:
        a = tar.extractfile('PR4_variations/PR42018like_klm_dat_MV.fits').read()
        mask = gzip.decompress(tar.extractfile('PR4_variations/mask.fits.gz').read())
    assert b'l*l+l+m+1' in a[:5760] and b'RING' in mask[:5760] and b'1024L' in mask[:5760]
    q = np.frombuffer(a, dtype=[('i','>i4'),('r','>f8'),('s','>f8')], offset=5760, count=2100225)
    L = np.sqrt(q['i']-1).astype(int)
    M = q['i']-1-L*L-L
    assert L.max() == 2048 and (M>=0).all() and (M<=L).all()
    # Released dat coefficients (not the separate mean-field file).
    top, width, height = 193, 512, 256
    ok = (L>=8)&(L<top)
    alm = np.zeros((top,top), complex)
    alm[L[ok],M[ok]] = q['r'][ok]+1j*q['s'][ok]
    assert np.count_nonzero(ok) == top*(top+1)//2-36
    sky = synthesis(alm, width, height, 3.)
    n = 2048
    flat = np.frombuffer(mask,dtype='u1',offset=5760,count=12*n*n)==84
    cover = np.zeros((height,width))
    # Average 8 x 8 subpixels for the separate support plane.
    for i in range(8):
        z = np.sin(np.pi*((np.arange(height)[:,None]+(i+.5)/8)/height-.5))
        for j in range(8):
            t = (np.arange(width)[None,:]+(j+.5)/8)*4/width
            index = ring_index(n,z,t)
            assert index.min() >= 0 and index.max() < len(flat)
            cover += flat[index]/64
    area = np.sin(np.pi*(np.arange(height)+.5)/height)[:,None]
    fraction = (area*cover).mean()/area.mean()
    assert abs(flat.mean()-fraction)<.002 and .55<fraction<.8
    assert np.isfinite(sky).all() and .001<sky[cover>.8].std()<.05
    print('Planck PR4 masked fraction, sigma', 1-fraction, sky[cover>.8].std())
    emit('Lensing', 'Planck NPIPE Carron+ PR4 (2018-like) MV · Galactic coordinates · L=8–192 · 3° FWHM',
         kappa=encode(np.clip(np.round(sky*1e5),-32767,32767).astype('<i2').tobytes()),
         mask=encode(np.round(cover*255).astype('u1').tobytes()), skyFraction=round(fraction,6))

def earlyuniverse():
    """Saikawa & Shirai. T in GeV, include uncertainty columns."""
    url = 'https://member.ipmu.jp/satoshi.shirai/'
    g = np.loadtxt(io.BytesIO(download(url+'standardmodel2018.dat')))
    w = np.loadtxt(io.BytesIO(download(url+'eos_w.dat')))
    assert (np.diff(g[:,0])>0).all() and (np.diff(w[:,0])>0).all()
    assert np.isfinite(g).all() and np.isfinite(w).all() and g.shape[1]==5 and w.shape[1]==3
    print('g*',g.shape,g[0],g[-1],'w',w.shape,w[0])
    emit('Degrees', 'K. Saikawa & S. Shirai · thermal SM · temperatures in GeV',
         degrees=encode(g.astype('<f4').tobytes()), eos=encode(w.astype('<f4').tobytes()))

def ocean():
    """Monthly surface climatology and annual depth sections, missing-aware."""
    import gzip
    depths = [0,10,30,50,100,200,500,1000,2000,3000,4000,5000,5500]
    source = "https://www.ncei.noaa.gov/data/oceans/woa/WOA23/DATA/"
    fields = {}
    for field in ("salinity", "temperature"):
        levels = []
        for m in range(13):
            file = f"woa23_decav91C0_{field[0]}{m:02d}an01.csv.gz"
            incoming = download(source+f"{field}/csv/decav91C0/1.00/{file}")
            f = gzip.GzipFile(fileobj=io.BytesIO(incoming))
            title, labels = f.readline(), f.readline()
            if b"WOA23" not in title or b"Climatological mean" not in title:
                raise ValueError(f"Unexpected data in {file}")
            z = [int(x) for x in labels.split(b":")[-1].split(b",")]
            indexes = [2+z.index(d) for d in (depths if m==0 else [0])]
            a = np.full((len(indexes),180,360), -32768, dtype="<i2")
            for line in f:
                columns = line.split(b",",indexes[-1]+1)
                j,i = float(columns[0])+89.5, float(columns[1])+179.5
                if not (i.is_integer() and j.is_integer() and 0<=i<360 and 0<=j<180):
                    raise ValueError("Invalid ocean cell")
                for k, index in enumerate(indexes):
                    if index<len(columns) and columns[index].strip():
                        value = float(columns[index])
                        if not (-5<=value<=50):
                            raise ValueError(f"Unexpected value {value} in {file}")
                        a[k,int(j),int(i)] = round(value*100)
            if np.count_nonzero(a[0]!=-32768) < 40000:
                raise ValueError("Ocean coverage")
            levels.extend(encode(r.tobytes()) for r in a)
            if m in (0,1,7):
                print(field,m,'Baltic, Atlantic',int(a[0,147,199]),int(a[0,126,154]),flush=True)
        fields[field] = levels
    emit("OceanData","NOAA WOA23 · 1991–2020 · 1 degree · surface months and annual depth levels",
         depths=depths, **fields)

def coastal_record(p, site, raw, hourly=False):
    """UTC hourly samples. Keep one fixed depth for each station.
    Preserve quality flags and empty ticks in the packed series."""
    stream = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig")
    top = [next(stream).strip() for _ in range(7)]
    name, number, lat, lon = top[1].split(";")[:4]
    if int(number) != site or not top[6].startswith("Datum Tid (UTC);"):
        raise ValueError(f"Unexpected OCobs format {site}")
    unit, scale, low, high = {6: ("cm", 10, -300, 400), 5: ("°C", 100, -3, 35),
                              4: ("PSU", 100, 0, 40), 1: ("m", 100, 0, 25)}[p]
    if f";{unit}" not in top[4]:
        raise ValueError(f"Unexpected unit {top[4]}")
    # Separate G (validated) from lower-confidence historical O/Y.
    # Daily means use at least 18 hours and never count the same hour twice.
    limit = (END-EPOCH).days
    first = daycode("1880-01-01")
    start = daycode("2008-01-01")
    a=np.full((limit-first,24),-32768,dtype="<i2")
    flags=np.zeros(a.shape,dtype="u1")
    depth=16 if (p,site)==(4,35171) else {33002:2,33021:1,33026:1,35171:1}.get(site,0) if p in (4,5) else 0
    datum=False
    prev=""
    for line in stream:
        if p==6 and "RH2000" in line:
            datum=True
        if not line or not line[0].isdigit():
            continue
        parts=line.split(";")
        if len(parts)<4 or len(parts[0])!=19 or parts[0][13:]!=":00:00":
            continue
        when,val,quality,z=parts[:4]
        z=z.strip()
        if quality not in ("G","Y","O") or not val or (not z and p in (4,5)) or float(z or 0)!=depth:
            continue
        if when[:10]!=prev:
            prev=when[:10]
            i=daycode(prev)-first
        if not 0<=i<len(a):
            continue
        h=int(when[11:13])
        weight={"O":1,"Y":2,"G":3}[quality]
        value=float(val)
        if not low<=value<=high or flags[i,h]>=weight:
            continue
        a[i,h]=round(value*scale)
        flags[i,h]=weight
    if p==6 and not datum:
        raise ValueError(f"Missing RH2000 metadata {name}")
    covered=(flags>0).sum(axis=1)
    good=(flags==3).sum(axis=1)
    data={}
    quality={}
    for i in np.flatnonzero(covered>=18):
        inds=flags[i]==3 if good[i]>=18 else flags[i]>0
        data[int(i)+first]=[a[i,inds].mean()/scale]
        quality[int(i)+first]="G" if good[i]>=18 else "O"
    if not data:
        print("No covered days",p,name,depth,flush=True)
        return None
    d=daytable(data, scale, 1, quality)
    hours=None
    valid=0
    if hourly:
        arr=a[start-first:].copy()
        arr[flags[start-first:]!=3]=-32768
        keys=np.flatnonzero(arr.ravel()!=-32768)
        if len(keys):
            valid=len(keys)
            hours=[start*24+int(keys[0]),encode(arr.ravel()[keys[0]:keys[-1]+1].tobytes())]
    print(p,name,depth,len(data),sum(g=="G" for g in quality.values()),valid,flush=True)
    return dict(name=name,lon=float(lon),lat=float(lat),p=p,z=depth,series=d,hours=hours)


def coastalstations():
    # Keep heavy downloads sequential. The URL names the historical corrected
    # archive. No live observations or credentials are required by the app.
    series=[]
    for p, stations, full in (
        (6,(2069,2109,35104,35120,33089,33096,35144,2507,2076,2545,35118,35209,2061,
            35124,35103,2056,2085,2179,35119,35127,2088,2105,2130,2111,35105,35183),
           {2069,2109,35104,35120}),
        (5,(35104,35120,33089,35171,35144,2507,2076,2545,35118,35209,35124,35103,
            35119,35127,2088,35105,35183,33021,33026),{35120,35104}),
        (4,(35171,33021,33026,33002),{35171}),
        (1,(35070,33033,33011,33012,33003,33004),set()),
    ):
        for site in stations:
            b=download(SMHI.format("oc")+f"{p}/station/{site}/period/corrected-archive/data.csv",96000000)
            data=coastal_record(p, site, b, site in full)
            if data:
                series.append(data)
    emit("CoastalStations","SMHI oceanographic stations CC BY 4.0, UTC until 2026-11-30.",stations=series)


def seawater_samples(first, last):
    """Public SMHI/SHARK machine interface, read-only filtered data request."""
    params = dict(tableView="sharkdata_physicalchemical", delimiters="point-tab", lineEnd="unix",
                  encoding="utf_8", headerLang="internal_key", hideEmptyColumns=False)
    variables = [f+suffix for f in ("Temperature", "Salinity") for suffix in ("", " CTD", " bottle")]
    query = dict(bounds=[], fromYear=first, toYear=last, dataTypes=["Physical and Chemical"],
                 parameters=variables, checkStatus="", minSamplingDepth="0", maxSamplingDepth="20")
    body = json.dumps(dict(params=params, query=query)).encode()
    r = subprocess.run(
        ["curl", "--disable", "--max-time", "180", "--proto", "=https", "--silent",
         "--max-filesize", "54000000", "--compressed","--header", "accept: application/json",
         "--header", "Content-Type: application/json","--data-binary", "@-", "--fail",
         "--retry", "2", "--retry-delay", "3", "https://shark.smhi.se/api/sample/download"],
        input=body, capture_output=True, timeout=560)
    if r.returncode:
        raise ValueError(f"SHARK data unavailable, years {first}–{last}")
    stream = io.TextIOWrapper(io.BytesIO(r.stdout), encoding="utf-8-sig")
    records=csv.DictReader(stream, delimiter="\t")
    if "sample_date" not in records.fieldnames:
        raise ValueError("Unexpected SHARK layout")
    for row in records:
        if row["quality_flag"] not in ("","E") or not row["sample_depth_m"]:
            continue
        try:
            d=dt.date.fromisoformat(row["sample_date"] or row["visit_date"])
            x,y=float(row["sample_longitude_dd"]),float(row["sample_latitude_dd"])
            z,value=float(row["sample_depth_m"]),float(row["value"])
        except ValueError:
            continue
        salt=row["parameter"].startswith("Salinity")
        if not (first<=d.year<=last and 8<=x<=26 and 54<=y<=67 and 0<=z<=20):
            continue
        if not (0<=value<=40 and row["unit"]=="o/oo psu" if salt else -3<=value<=35 and row["unit"]=="C"):
            continue
        yield x,y,z,d,row["station_name"],salt,value,row["check_status_sv"]=="Klar"


def shark():
    """Aggregate physical oceanography into small historical station tables.

    One station visit gets equal weight per day and depth band. Surface
    (0–2 m) and deeper water (10–20 m) are never mixed in one series.
    """
    import collections
    sites = collections.defaultdict(dict)
    counts = collections.Counter()
    for year in range(1991,2026,5):
        for x,y,z,d,name,salt,value,final in seawater_samples(year,year+4):
            if 2<z<10:
                continue
            k=round(x*10),round(y*20),name
            daily=sites[k].setdefault((d-EPOCH).days, [0.]*10+[True,True])
            j=(4 if z>=10 else 0)+(2 if salt else 0)
            daily[j]+=value
            daily[j+1]+=1
            daily[8]+=x
            daily[9]+=y
            daily[10+int(z>=10)] &= final
            counts[z>=10,final]+=1
        print("SHARK through",year+4,len(sites),sum(counts.values()),flush=True)
    records=[]
    for (_,_,name),series in sorted(sites.items()):
        n=sum(sum(v[1:8:2]) for v in series.values())
        x=sum(v[8] for v in series.values())/n
        y=sum(v[9] for v in series.values())/n
        data=bytearray()
        for d,row in sorted(series.items()):
            # Date, status flags, then temperature and practical salinity
            # in hundredths. Missing measurements remain missing.
            values=[round(100*row[j]/row[j+1]) if row[j+1] else -32768 for j in (0,2,4,6)]
            data.extend(struct.pack("<hBhhhh", d, row[10]+2*row[11], *values))
        records.append([round(x,5),round(y,5),name,encode(data)])
    if not sum(counts.values()):
        raise ValueError("No seawater samples returned")
    print("SHARK",len(records),"series",sum(map(len,sites.values())),"visits",dict(counts))
    emit("SharkData","SMHI SHARK 1991–2025, CC0 · daily upper and lower coastal water samples.",sites=records)


def solar():
    """Solar interior, helioseismology and irradiance. No extrapolation of gaps."""
    import zipfile
    models = {}
    url = "https://zenodo.org/records/10174172/files/SolarModels_ICE2023_v1.1.zip"
    with zipfile.ZipFile(io.BytesIO(download(url, 4_000_000))) as z:
        obs = np.loadtxt(z.open("SolarModels/Cs_obs.dat"))
        if obs.shape != (37, 6):
            raise ValueError("BiSON columns changed")
        obs[:, 1:3] *= .01
        obs[:, 4:] *= 1000
        for model in ["GS98", "AAG21", "AGSS09", "C11", "MB22m", "MB22p"]:
            a = np.loadtxt(z.open("SolarModels/struct+nu_SF3_" + model + ".dat"))
            flux = z.read("SolarModels/fluxes_SF3_" + model + ".dat").decode().splitlines()
            if (a.shape != (2001, 47) or not np.allclose(a[:, 0], np.arange(2001) / 2000)
                    or not np.allclose(a[:, 9:17].sum(axis=0), 2000, rtol=.001)
                    or flux[1].split() != "pp pep hep 7Be 8B 13N 15O 17F".split()):
                raise ValueError("Unrecognised B23 grid")
            # Radius implicit. Interpolate the published logarithms (cgs).
            # Remove tiny negative endpoint artefacts before normalising
            # radial neutrino densities against dr/R, not volume.
            grid = a[:, [1, 2, 4, 5, 6, 7, 17, 18, 19, 20, *range(9, 17)]].copy()
            grid[:, :2] = np.maximum(0, grid[:, :2])
            grid[:, 5] *= .01
            nu = np.maximum(0, grid[:, 10:])
            grid[:, 10:] = nu / (nu.sum(axis=0) - (nu[0]+nu[-1])/2) * 2000
            if not np.isfinite(grid).all():
                raise ValueError("Non-finite solar model")
            models[model] = dict(grid=encode(grid.astype("<f4").tobytes()),
                                 flux=[float(x) for x in flux[2].split()[:8]],
                                 error=[float(x) for x in flux[3].split()[:8]])
    tsi = {}
    for key, series in [("TSIS", "tsis_tsi_24hr"), ("SORCE", "sorce_tsi_24hr_l3"),
                        ("NRL", "nrl2_tsi_P1D"), ("annual", "nrl2_tsi_P1Y")]:
        url = "https://lasp.colorado.edu/lisird/latis/dap/" + series + ".csv"
        table = download(url, 5_000_000).decode("utf-8").splitlines()
        a = np.loadtxt(table[1:], delimiter=",", ndmin=2)
        if key in ("NRL", "annual"):
            if not table[0].startswith("time (days since 1610-01-01),irradiance"):
                raise ValueError("NRL time base")
            a[:, 0] += (dt.date(1610, 1, 1)-EPOCH).days
        else:
            if not table[0].startswith("time (Julian Date),tsi_1au"):
                raise ValueError("TIM time base")
            a = a[:, [0, 1, 5, 6, 10, 11]]
            a[:, 5] -= a[:, 0]  # centroid relative to noon, days
            a[:, 0] -= 2451545
        a = a[a[:, 0] < (END-EPOCH).days]
        if key != "annual" and np.any(np.diff(a[:, 0]) != 1):
            raise ValueError("Discontinuous daily grid")
        bad = (a[:, 1] < 1300) | (a[:, 1] > 1400) | (a[:, 2] <= 0) | ~np.isfinite(a).all(axis=1)
        if a.shape[1] > 3:
            bad |= (a[:, 3] < 1260) | (a[:, 3] > 1460) | (a[:, 4] <= 0)
        a[bad, 1:] = 0
        print(key, EPOCH+dt.timedelta(days=int(a[0, 0])), EPOCH+dt.timedelta(days=int(a[-1, 0])),
              int((~bad).sum()), "valid", int(bad.sum()), "gaps")
        tsi[key] = dict(first=int(a[0, 0]), n=len(a), grid=encode(a[:, 1:].astype("<f4").tobytes()))
    emit("SolarData", "Herrera & Serenelli B23 / SF-III (CC BY 4.0), BiSON-13, LASP LISIRD TIM and NRLTSI2.",
         solarModels=models, seismic=obs.tolist(), irradiance=tsi)


def stellartracks():
    """Sample by equivalent evolutionary point, preserving short lived phases."""
    import tarfile
    columns = ("star_age star_mass log_L log_Teff log_R log_center_T log_center_Rho "
               "center_h1 center_he4 center_c12 center_o16 log_LH log_LHe log_LZ pp cno tri_alfa phase").split()
    tracks = []
    url = ("https://mist.science/data/tarballs_v1.2/"
           "MIST_v1.2_feh_p0.00_afe_p0.0_vvcrit0.4_EEPS.txz")
    archive = download(url, 130_000_000)
    if not archive.startswith(b"\xfd7zXZ\x00"):
        raise ValueError("MIST archive format")
    # Consume numeric records only. Never extract paths from the tar.
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r|xz") as t:
        for f in t:
            if not f.isfile() or not re.fullmatch(r".*/[0-9]+M\.track\.eep", f.name):
                continue
            if f.size > 5_000_000 or len(tracks) >= 210:
                raise ValueError("MIST grid size changed")
            lines = t.extractfile(f).read().splitlines()
            head = [l.decode() for l in lines if l.startswith(b"#")]
            keys = head[-1].split()[1:]
            desc = head[7].split()
            initial, count = float(desc[1]), int(desc[2])
            a = np.loadtxt(lines, usecols=[keys.index(k) for k in columns])
            if not np.isfinite(a).all() or a.shape != (count, len(columns)) or count > 1800:
                raise ValueError(f"Bad MIST track {initial}")
            # Some very short post-MS phases differ by much less than a
            # 32-bit age step. Keep published years in double precision.
            if (np.diff(a[:, 0]) <= 0).any():
                raise ValueError(f"Non-monotone EEP years for {initial}")
            tracks.append(dict(mass=initial, n=count, kind=desc[-1],
                               ages=encode(a[:, 0].astype("<f8").tobytes()),
                               grid=encode(a[:, 1:].astype("<f4").tobytes())))
    tracks.sort(key=lambda t: t["mass"])
    if len(set(t["mass"] for t in tracks)) != 196:
        raise ValueError(f"Changed number of tracks {len(tracks)}")
    print(len(tracks), "initial masses", sum(t["n"] for t in tracks), "evolutionary points")
    emit("StellarTracks", "MIST 1.2 / MESA 7503, [Fe/H] = [alpha/Fe] = 0, v/vcrit = 0.4. Dotter 2016, Choi et al. 2016.",
         evolutionaryTracks=tracks)


def binarymasses():
    """Mass from effective temperature and radius, checked on unseen binaries.

    V/152 is sorted by primary mass. Interleave five equal system folds
    across the mass range. Both members stay together. The final fold is
    never used to set a bandwidth, a ridge coefficient or an interval.
    """
    url = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?" + urlencode({
        "-source": "V/152", "-out.max": 10000, "-out.all": "1"})
    rows = [r.split("\t") for r in download(url, 1_000_000).decode().splitlines() if r and not r.startswith("#")]
    binaries = [dict(zip(rows[0], row)) for row in rows[3:]]
    if len(binaries) != 195 or len({b["Name"] for b in binaries}) != 195:
        raise ValueError("Check DEBCat sample before refitting")
    binaries.sort(key=lambda d: int(d["recno"]))
    # Use R and T for all components. Published log L is missing for 66.
    a = np.array([[float(b[k+comp]) for k in ("logR", "logT", "logM")]
                  for b in binaries for comp in ("1", "2")])
    folds = np.repeat(np.arange(len(binaries)) % 5, 2)
    if not np.isfinite(a).all():
        raise ValueError("Missing stellar observables")
    x = np.stack([a[:, 0], 4*(a[:, 1]-np.log10(5772))], axis=1)
    baseline = (2*x[:, 0]+x[:, 1])/3.5
    residual = a[:, 2]-baseline
    ds = ((x[:, None, :]-x[None, :, :])**2).sum(axis=2)
    train, calibrate, test = folds < 3, folds == 3, folds == 4
    def solve(A, y):
        # Cholesky solve in one RHS, positive diagonal ridge.
        return np.linalg.solve(A, y)
    def fit(bw, ridge):
        kernel = np.exp(-ds/(2*bw**2))
        losses = []
        for f in (0, 1, 2):
            pick, score = train & (folds != f), folds == f
            w = solve(kernel[pick][:, pick]+ridge*np.eye(pick.sum()), residual[pick])
            losses.extend(abs((kernel[score][:, pick] @ w)-residual[score]))
        return float(np.mean(losses)), bw, ridge
    loss, bw, ridge = min(fit(h, r) for h in (.18, .32, .56, 1.0, 1.8) for r in (.005, .02, .08, .32))
    kernel = np.exp(-ds/(2*bw**2))
    w = solve(kernel[train][:, train]+ridge*np.eye(train.sum()), residual[train])
    delta = kernel[:, train] @ w
    error = delta-residual
    # Calibrate on the *larger* of the two residuals in each held-out pair.
    # This empirical band is conditional on the catalogue and its mass grid.
    worst = np.max(abs(error[calibrate]).reshape(-1, 2), axis=1)
    q = float(np.sort(worst)[math.ceil(.8*(len(worst)+1))-1])
    eval_pair = abs(error[test]).reshape(-1, 2).max(axis=1)
    audit = dict(train=int(train.sum()//2), calibration=len(worst), test=len(eval_pair),
                 logCV=loss, logMAE=float(np.mean(abs(error[test]))),
                 baseline=float(np.mean(abs(10**(-residual[test])-1))),
                 mape=float(np.mean(abs(10**error[test]-1))),
                 median=float(np.median(abs(10**error[test]-1))),
                 worst=float(np.max(abs(10**error[test]-1))),
                 coverage=int((eval_pair<=q).sum()))
    model = dict(bw=bw, ridge=ridge, logBand=q, points=np.column_stack([x[train], w]).tolist(), audit=audit)
    emit("BinaryMass", "Derived fit to DEBCat V/152 (Southworth 2015), by system, log10 quantities.",
         binaryModel=model)
    print(bw, ridge, q, audit)


def particles():
    """Evaluated nuclides, ionization ladders and the CT18LO central proton."""
    raw = download('https://www-nds.iaea.org/relnsd/v1/data?fields=ground_states&nuclides=all')
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert len({(r['z'], r['n']) for r in rows}) == len(rows) >= 3300
    nuclei = []
    for r in rows:
        def value(k):
            return float(r[k]) if r[k] else None
        z, n = int(r['z']), int(r['n'])
        # Neutron entry has a mean-square charge radius, not an rms radius.
        radius = value("radius") if z else None
        dr = value("unc_r") if z else None
        if (z, n) == (1, 0):  # supersede 2013 radii with CODATA 2022
            radius, dr = 0.84075, 0.00064
        nuclei.append([z, n, r["symbol"], value("atomic_mass"), value("unc_am"),
                       r["me_systematics"] == "Y", value("binding"), radius, dr,
                       value("abundance"), r["jp"], r["half_life"] == "STABLE",
                       value("half_life_sec"), r["operator_hl"], r["decay_1"]])
    assert next(t[3] for t in nuclei if t[:2] == [6, 6]) == 12_000_000
    params = dict(spectra="H-Og", units=1, format=2, order=0, at_num_out="on", sp_name_out="on",
                  ion_charge_out="on", el_name_out="on", e_out=0, unc_out="on",
                  shells_out="on", level_out="on")
    data = download('https://physics.nist.gov/cgi-bin/ASD/ie.pl?' + urlencode(params))
    ions = []
    for row in csv.reader(io.StringIO(data.decode())):
        r = [cell.strip('=" ') for cell in row]
        if not r or not r[0].isdigit():
            continue
        z, charge = int(r[0]), int(r[2])
        energy = float(r[7]) if r[7] else None
        unc = float(r[9]) if r[9] else None
        assert 0 <= charge < z and (energy is None or energy > 0)
        ions.append([z, charge, r[4], r[5], r[6], energy, unc])
    assert len({(r[0], r[1]) for r in ions}) == len(ions) >= 6000
    assert abs(ions[0][5] - 13.5984346) < 1e-6 and ions[1][5] > 24
    src = "https://lhapdfsets.web.cern.ch/current/CT18LO/CT18LO"
    info = download(src + ".info").decode()
    def array(k):
        return json.loads(next(s.split(":", 1)[1] for s in info.splitlines() if s.startswith(k + ":")))
    alpha_q, alpha_s = array("AlphaS_Qs"), array("AlphaS_Vals")
    lines = download(src + "_0000.dat").decode().split("---")[1].strip().splitlines()
    x, q = (np.fromstring(s, sep=' ') for s in lines[:2])
    assert list(map(int, lines[2].split())) == [-5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 21]
    assert np.min(np.diff(x)) > 0 and np.min(np.diff(q)) > 0
    assert len(alpha_s) == len(alpha_q) and np.min(np.diff(alpha_q)) > 0
    grid = np.loadtxt(lines[3:]).reshape(len(x), len(q), 11)
    assert grid.min() >= 0 and np.all(np.isfinite(grid))
    valence = np.trapezoid(grid[:, :, 6] - grid[:, :, 3], np.log(x), axis=0)
    assert np.max(abs(valence - 2)) < .01
    print(len(nuclei), 'nuclides', sum(r[3] is not None for r in nuclei), 'masses',
          sum(r[7] is not None for r in nuclei), 'radii', len(ions), 'ions',
          sum(r[5] is not None for r in ions), 'thresholds', grid.shape, 'PDF')
    emit("AtomicData", "IAEA LiveChart ground states, CODATA 2022 and NIST ASD",
         nuclides=nuclei, ionSteps=ions)
    emit("QuarkData", "CTEQ-TEA CT18LO central LHAPDF6 grid, x f(x,Q) and alpha_s(Q). Yan et al. (2022).",
         bjorken=x.tolist(), scales=q.tolist(), alphaScales=alpha_q, alphaValues=alpha_s,
         packed=encode(grid.astype("<f4").tobytes()))


def radiation():
    """COBE/FIRAS monopole and the published Planck PR3 angular bandpowers."""
    base = "https://irsa.ipac.caltech.edu/data/Planck/release_3/ancillary-data/cosmoparams/COM_PowerSpect_CMB-"
    firas = "https://lambda.gsfc.nasa.gov/data/cobe/firas/monopole_spec/firas_monopole_spec_v1.txt"
    output = {}
    for key, url, shape in [
        ("FIRAS", firas, (43, 5)), ("TT", base + "TT-binned_R3.01.txt", (83, 5)),
        ("TE", base + "TE-binned_R3.02.txt", (66, 5)), ("EE", base + "EE-binned_R3.02.txt", (66, 5)),
        ("BB", base + "low-ell-BB-full_R3.01.txt", (28, 3)),
    ]:
        a = np.loadtxt(io.BytesIO(download(url, 100000)))
        assert a.shape == shape and np.all(np.isfinite(a)) and np.min(np.diff(a[:, 0])) > 0
        assert np.min(a[:, 3 if key == 'FIRAS' else 2]) > 0
        output[key] = a.tolist()
    emit("RadiationData", "COBE/FIRAS monopole v1 (NASA LAMBDA) and Planck PR3 (ESA, NASA/IPAC)", **output)


def subglacial():
    """Only point observations; an absent field is distinct from a measured zero."""
    import zipfile
    with zipfile.ZipFile(io.BytesIO(download("https://ndownloader.figshare.com/files/52562558", 128000))) as book:
        f, = [f for f in book.infolist() if f.filename.endswith(".dbf") and f.file_size < 2000000]
        db = book.read(f)
    count,offset,length = struct.unpack_from("<IHH",db,4)
    cols,cursor = {},1
    for i in range(32,offset-1,32):
        key = db[i:i+11].split(b"\0")[0].decode()
        w = db[i+16]
        cols[key] = slice(cursor,cursor+w)
        cursor += w
    def number(x):
        try:
            q = float(x.replace(",","."))
        except ValueError:
            return None
        return q if q > 0 else None
    data = []
    for i in range(count):
        raw = db[offset+i*length:offset+(i+1)*length]
        r = {k:raw[c].strip().decode("utf-8") for k,c in cols.items()}
        lat,lon = float(r["Lat"]),float(r["Lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 360):
            raise ValueError("Check lake position")
        data.append([r["Name"],r["Location"],lat,lon if lon<=180 else lon-360,
                     *[number(r[k]) for k in ("Ice_Thk","Max_Depth_","Area_km2","Volume_km3","Length_m","Width_m")],
                     r["Lake_Type"]])
    assert len(data)==773 and data[1][4]==3945 and data[1][2]==-78.15
    print(len(data),sum(r[4] is not None for r in data),"with ice thickness")
    emit("SubglacialData","Livingstone et al. (2022), compiled global database v1 · CC BY 4.0",underIce=data)


def spectra():
    """Tabulate 360..830 nm for the integrator. Each source retains its own licence."""
    import zipfile
    wave = np.arange(360, 831)

    def array(url, header=0):
        return np.loadtxt(io.BytesIO(download(url)), delimiter=",", skiprows=header)

    def check(values, n=8):
        if not np.all(np.isfinite(values)) or len(values) != len(wave):
            raise ValueError("Invalid visible sample")
        return [float(f"{v:.{n}g}") for v in values]

    def render(table, key=1):
        x = table[:, 0]
        if np.any(np.diff(x) < 0):
            raise ValueError("Expected sorted wavelengths")
        return np.interp(wave, x, table[:, key])

    cie = "https://files.cie.co.at/Publications-datasets/"
    cmf = array(cie + "CIE_xyz_1931_2deg.csv")
    day = array(cie + "CIE_std_illum_D65.csv")
    assert np.array_equal(cmf[:, 0], wave) and np.array_equal(day[-len(wave):, 0], wave)
    # Keep these CC BY-SA tables separate and preserve original tabulated precision.
    observer = [check(cmf[:, i], 16) for i in range(1, 4)]
    d65 = check(day[-len(wave):, 1], 16)

    solar = array("https://lasp.colorado.edu/lisird/latis/dap/tsis1_hsrs_1nm.csv", 1)
    assert solar.shape[1] == 4 and np.all(solar[:, 3] == 1)
    sun = check(render(solar))
    err = check(render(solar, 2), 5)
    assert 490 < sum(sun) < 780

    curves = {}
    base = "https://raw.githubusercontent.com/polyanskiy/refractiveindex.info-database/main/database/data/main/"
    for key, name in (("water", "H2O/Segelstein"), ("ice", "H2O/Warren-2008"),
                      ("gold", "Au/Johnson"), ("silver", "Ag/Johnson"), ("copper", "Cu/Johnson"),
                      ("iron", "Fe/Johnson"), ("graphite", "C/Djurisic-o")):
        material, table = name.split("/")
        raw = download(base + material + "/nk/" + table + ".yml").decode()
        assert "tabulated nk" in raw
        a = np.array([list(map(float, s.split())) for s in raw.split("data: |", 1)[1].splitlines()
                      if re.fullmatch(r"\s*\d[\d.Ee+\- ]*", s) and len(s.split()) == 3])
        a[:, 0] *= 1000
        assert a[0, 0] <= wave[0] and a[-1, 0] >= wave[-1] and np.all(a[:, 2] >= 0)
        curves[key] = [check(render(a)), check(render(a, 2))]

    albedo = {}
    def planet(name, a, source):
        # Report only covered samples as data. For display only, avoid
        # propagating an edge spike (e.g. Dione at 451 nm) into all the
        # unmeasured blue by holding the median of the nearest 15 nm.
        a = a[np.isfinite(a).all(axis=1) & (a[:, 1] >= 0)]
        a = a[np.argsort(a[:, 0])]
        a[:, 0] *= 1000
        assert a[0, 0] < 464 and a[-1, 0] > 765
        # Integrate fine-resolution samples over each nm, interpolate wider bins.
        edges = np.arange(359.5, 831)
        counts = np.histogram(a[:, 0], edges)[0]
        total = np.histogram(a[:, 0], edges, weights=a[:, 1])[0]
        curve = np.divide(total, counts, out=render(a), where=counts > 0)
        assert np.all((curve >= 0) & (curve <= (4 if name == "dione" else 2.5)))
        if wave[0] < a[0, 0]:
            curve[wave < a[0, 0]] = np.median(a[a[:, 0] <= a[0, 0]+15, 1])
        if wave[-1] > a[-1, 0]:
            curve[wave > a[-1, 0]] = np.median(a[a[:, 0] >= a[-1, 0]-15, 1])
        albedo[name] = [source, round(float(a[0, 0]), 3), round(float(a[-1, 0]), 3), check(curve, 6)]

    for key in "mercury venus earth mars jupiter saturn uranus neptune titan".split():
        planet(key, array(f"https://zenodo.org/records/17470005/files/{key}_albedo.csv?download=1", 1), "Payne")
    url = "https://zenodo.org/records/3930987/files/CatalogofSolarSystemObjects.zip?download=1"
    with zipfile.ZipFile(io.BytesIO(download(url))) as book:
        for path in sorted(book.namelist()):
            if path.startswith("CatalogofSolarSystemObjects/Albedos/") and path.endswith(".txt"):
                name = path.split("/")[-1].split("_")[0].lower()
                if name not in albedo:
                    planet(name, np.loadtxt(io.BytesIO(book.read(path))), "Madden")
    assert len(albedo) == 19, albedo.keys()

    # AREF only, never the corresponding error spectra. Wavelength channels
    # depend on the instrument. Unmeasured/fill channels are not zeroes.
    url = "https://www.sciencebase.gov/catalog/item/586e8c88e4b0f5ce109fccae?format=json"
    record = next(f for f in json.loads(download(url))["files"] if f["name"] == "ASCIIdata_splib07a.zip")
    assert record["url"].startswith("https://www.sciencebase.gov/catalog/file/get/")
    raw = download(record["url"], 24_000_000)
    assert len(raw) == record["size"]
    samples = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        def column(sample):
            paths = [s for s in book.namelist() if s.split("/")[-1].startswith("splib07a_" + sample)]
            assert len(paths) == 1, (sample, paths)
            return np.loadtxt(io.BytesIO(book.read(paths[0])), skiprows=1)

        bands = [column("Wavelengths_" + instrument) * 1000 for instrument in ("ASD_", "BECK_")]
        for key, sample in (("sand", "Sand_DWO-3-DEL2ar1_"), ("wet", "Sand_DWO-3-DEL2ar2_"),
                            ("wetb", "Sand_DWO-3-DEL2b_"), ("dryb", "Sand_DWO-3-DEL2a_"),
                            ("wetd", "Sand_DWO-3-DEL2d_"), ("dryd", "Sand_DWO-3-DEL2c_"),
                            ("quartz", "Quartz_GDS74_Sand_Ottawa_BECK"), ("calcite", "Calcite_WS272_BECK"),
                            ("hematite", "Hematite_GDS27_BECK"), ("grass", "Lawn_Grass_GDS91_green_BECK"),
                            ("snow", "Melting_snow_mSnw01a_ASD"), ("pine", "Wood_Beam_GDS363_Nw_Pine_"),
                            ("sea", "Seawater_Open_Ocean_SW2_lwch_BECK")):
            vals = column(sample)
            wl = next(a for a in bands if len(a) == len(vals))
            use = (vals >= 0) & (vals <= 1.5) & (wl > 0)
            assert np.min(wl[use]) < 420 and np.max(wl[use]) > 750
            result = render(np.column_stack((wl[use], vals[use])))
            samples[key] = check(result, 7)
            print(key, np.round(result[[40, 90, 190, 290, 390]], 4))
    print(len(albedo), "disc spectra;", round(sum(sun), 3), "W/m² from 360..830 nm (1 nm sum)")
    emit("CieData", "CIE 1931 2° XYZ & D65 360..830 nm · CIE 2019 · CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/",
         cmf=observer, daylight=d65)
    emit("SpectralData", "Visible samples every nm, 360..830. LASP TSIS-1 HSRS, refractiveindex.info, USGS 7, Payne & Madden",
         solarIrradiance=sun, solarError=err, nk=curves, discs=albedo, measured=samples)

def dust():
    """Edenhofer et al. v1.0 mean extinction and posterior scatter, 69–1250 pc.

    NESTED HEALPix pixels are contiguous in groups of 16 at NSIDE=256.
    Average to NSIDE=64 without changing any of the 516 radial cells.
    Preserve RMS cell uncertainty, not the standard error of 16 independent
    measurements (the fitted neighbours are correlated). No full FITS copy.
    """
    import gzip
    url = "https://zenodo.org/records/10658339/files/mean_and_std_healpix.fits"

    def part(start, length):
        command = ["curl", "--disable", "--max-time", "180", "--proto", "=https",
                   "--proto-redir", "=https", "--location", "--silent", "--fail",
                   "--max-filesize", str(length), "--range", f"{start}-{start+length-1}",
                   "--output", "-", url]
        for _ in range(3):
            r = subprocess.run(command, capture_output=True, timeout=185)
            if r.returncode == 0 and len(r.stdout) == length:
                return r.stdout
        raise ValueError(f"missing FITS range starting at {start}")

    n, step = 786432, 12
    table = part(3246402240, 11520)
    if b"RADIAL PIXEL CENTERS" not in table or b"RADIAL PIXEL BOUNDARIES" not in table:
        raise ValueError("unrecognized radial axis")
    edges = np.frombuffer(table, ">f4", 517, 8640).astype("<f4")
    centres = np.frombuffer(table, ">f4", 516, 2880)
    if not ((edges[1:] > centres) & (centres > edges[:-1])).all():
        raise ValueError("invalid radial grid")
    blocks = []
    for channel, header in enumerate([2880, 1623202560]):
        fmt = part(header, 2880)
        if any(s not in fmt for s in (b"'NEST", b"786432", b"516", [b"'MEAN", b"'STD."][channel])):
            raise ValueError("unexpected FITS image")
        low, high, clipped = np.inf, 0, 0
        for start in range(0, 516, step):
            raw = part(header + 2880 + start*n*4, step*n*4)
            x = np.frombuffer(raw, ">f4").reshape(step, -1, 16)
            if not np.isfinite(x).all() or x.min() < 0:
                raise ValueError("bad dust voxel")
            a = (x*x if channel else x).mean(axis=-1, dtype=np.float64)
            if channel:
                np.sqrt(a, out=a)
            low, high = min(low, a.min()), max(high, a.max())
            q = np.rint(16*np.log2(1+a*1e5))
            clipped += int((q>255).sum())
            blocks.append(gzip.compress(q.clip(0, 255).astype("u1").tobytes(), 5, mtime=0))
            if start % 120 == 0:
                print(channel, start+step, "shells", flush=True)
        print(channel, low, high, clipped, "saturated")
        if clipped:
            raise ValueError("increase quantizer range")
    dest = ENGINE / "RelationCloudDust.bin"
    with dest.open("wb") as stream:
        stream.write(b"GGE23V01")
        stream.write(edges.tobytes())
        stream.write(np.array(list(map(len, blocks)), dtype="<u4").tobytes())
        stream.writelines(blocks)
    print(dest.name, dest.stat().st_size, "bytes", edges[0], edges[-1])


def chromatin():
    """Reference geometry for the optical zoom. No residue or sequence strings."""
    rows = download('https://files.rcsb.org/download/1KX5.pdb', 2_500_000).decode('ascii').splitlines()
    atoms = [row for row in rows if row.startswith('ATOM  ') and row[16] == ' ']
    if len(atoms) != 13607:
        raise ValueError('Unexpected PDB model')
    xyz = np.array([[float(r[j:j+8]) for j in (30, 38, 46)] for r in atoms])
    kind = ['CONPS'.index(r[76:78].strip()) for r in atoms]
    group = ['IJABCDEFGH'.index(r[21]) for r in atoms]
    markers = [[i for i,k in enumerate(kind) if k == 3 and group[i] == g] for g in (0,1)]
    if [len(m) for m in markers] != [146,146] or group.count(0)+group.count(1) != 6021:
        raise ValueError('Nucleosome chain geometry changed')
    i = markers[0][72]
    if int(atoms[i][22:26]) != 0:
        raise ValueError('Reference point')
    # Centre on a phosphorus site. Rotate its local tangent horizontally
    # without changing distances or handedness.
    def unit(v):
        return v/np.linalg.norm(v)
    x = unit(xyz[markers[0][76]]-xyz[markers[0][68]])
    z = unit(np.cross(x,xyz[i]-xyz.mean(axis=0)))
    y = np.cross(z,x)
    real = (xyz-xyz[i]) @ np.stack([x,y,z]).T
    values = np.rint(real*250)
    if np.max(np.abs(values))>32767:
        raise ValueError('Coordinate range')
    raw = b''.join(struct.pack('<hhhBB', *r,k,g) for r,k,g in zip(values.astype(int),kind,group))
    emit('ChromatinData', 'RCSB PDB 1KX5 · 0.004 Å/step · C O N P S · ATOM only',
         referenceSite=i, siteGeometry=encode(raw))
    print(len(atoms), 'sites. Maximum packing error in Å', np.max(np.linalg.norm(real-values/250,axis=1)))


if __name__ == "__main__":
    actions = {fn.__name__: fn for fn in (ephemeris, chromatin, dust, spectra, subglacial, radiation, particles, binarymasses, stellartracks, solar, shark, coastalstations, ocean, earlyuniverse, lensing, localgalaxies, priors, localweather, stations, comets, weather,)}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section", nargs="+", choices=actions)
    for section in parser.parse_args().section:
        actions[section]()
