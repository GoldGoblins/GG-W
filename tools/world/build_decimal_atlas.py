"""Build the two finite data layers for Logiklabb with gmpy2 2.3.2.

Run this optional build step from the GG root. End users need no
extra packages. Each page contains a tag, index, 2,048 two-bit trits
(least significant first) and a CRC of its tag, index and packed data.
The integer digit is omitted. Retain leading zeroes on readback.
"""
from pathlib import Path
import argparse
import struct
import tempfile
import zlib

PI_COUNT = 52_561_623
E_COUNT = 10_000_000
WIDTH = 977
ENGINE = Path(__file__).resolve().parents[2] / "qml/components/engine"


def decimals(name, count):
    import gmpy2 as g

    scale = g.mpz(10) ** count
    # Outward rounding in both the constant and the scaling product.
    precision = ((count + 1) * 3322 + 999) // 1000 + 80
    bounds = []
    for mode in (g.RoundDown, g.RoundUp):
        with g.context(g.get_context(), precision=precision, round=mode):
            value = g.const_pi() if name == "Pi" else g.exp(g.mpfr(1))
            bounds.append(g.mpz(g.floor(value * scale)))
    if bounds[0] != bounds[1]:
        raise ArithmeticError("Increase guard precision")
    text = bounds[0].digits(10)
    if len(text) != count + 1 or text[0] != ("3" if name == "Pi" else "2"):
        raise ValueError("Invalid constant")
    return text[1:]


def encode(name, index, digits):
    import gmpy2 as g

    tag = b"GGP1" if name == "Pi" else b"GGE1"
    ternary = g.mpz(digits, 10).digits(3)
    packed = int(ternary, 4).to_bytes(512, "little")
    recovered = g.mpz(int.from_bytes(packed, "little")).digits(4)
    if g.mpz(recovered, 3).digits(10).zfill(len(digits)) != digits:
        raise ArithmeticError("Decimal round trip failed")
    part = struct.pack("<4sI", tag, index) + packed
    return part + struct.pack("<I", zlib.crc32(part))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pi-places", type=int, default=PI_COUNT)
    parser.add_argument("--e-places", type=int, default=E_COUNT)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ENGINE) as folder:
        paths = []
        for name, count in (("Pi", args.pi_places), ("E", args.e_places)):
            if count < 1 or 16 + (count + WIDTH - 1) // WIDTH * 524 > 4294967296:
                parser.error("This file exceeds the atlas reader range")
            print("Calculating", name, count, flush=True)
            text = decimals(name, count)
            path = Path(folder) / ("RelationCloudDecimal" + name + ".bin")
            with path.open("wb") as stream:
                tag = b"GGP1" if name == "Pi" else b"GGE1"
                header = struct.pack("<4sQ", tag, count)
                stream.write(header + struct.pack("<I", zlib.crc32(header)))
                for i in range(0, count, WIDTH):
                    stream.write(encode(name, i // WIDTH, text[i:i + WIDTH]))
            paths.append(path)
            print(name, len(text), "verified decimal places", path.stat().st_size, "bytes", flush=True)
        for path in paths:
            path.replace(ENGINE / path.name)


if __name__ == "__main__":
    main()
