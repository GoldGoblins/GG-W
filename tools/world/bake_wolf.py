"""Bake the generated gray wolf sheets into animated oriented Gaussian samples.

Usage: python tools/world/bake_wolf.py varg-kallvyer.png varg-portratt.png varg-tassar.png
Optional --splat writes a static 32-byte/point turntable asset.
Coordinates below are landmarks in these specific images, not a generic
reconstructor. The four body projections are registered in 970-wide units.
"""
from argparse import ArgumentParser
from pathlib import Path
import base64

import numpy as np
from PIL import Image


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-10)


def ramp(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return t*t*(3-2*t)


def read(path, shape):
    with Image.open(path) as im:
        if im.size != shape or im.mode != "RGBA":
            raise ValueError(f"Expected RGBA {shape} at {path}")
        return np.asarray(im)


def sample(sheet, x, y):
    i = np.clip(np.rint(y).astype(int), 0, sheet.shape[0]-1)
    j = np.clip(np.rint(x).astype(int), 0, sheet.shape[1]-1)
    return sheet[i, j].astype(float)


def mix(target, layer, weight):
    w = (weight*ramp(64, 195, layer[:, 3]))[:, None]
    return target*(1-w) + layer[:, :3]*w


SCALE = 1536/970
METRE = .00336


class Capture:
    def __init__(self, body, head, paws):
        self.body, self.head, self.paws = body, head, paws
        self.rng = np.random.default_rng(167)
        self.parts = []
        self.contributions = {}

    def width(self, v, rear=False):
        # Silhouette half-width in the two opposing end views.
        row = self.body[round((v + 324*rear)*SCALE), round(600*SCALE):, 3]
        pos = np.flatnonzero(row > 128)
        return (pos[-1]-pos[0])/(2*SCALE)

    def trunk(self):
        # Fit the outline with sub-rings. Continue the abdomen behind the
        # legs and the skull behind the ears, where alpha includes both.
        rows = []
        for u in range(41, 421, 2):
            col = self.body[:505, round(u*SCALE), 3]
            mask = np.flatnonzero(col > 114) / SCALE
            top = np.interp(u, [80, 90, 101, 114, 125], [41, 31, 26, 24, 23])
            if not 80 < u < 125:
                top = mask[0]
            bottom = np.interp(u, [154, 170, 192, 219, 238, 280, 318, 353, 375, 396, 412, 419],
                               [172, 181, 190, 195, 197, 194, 180, 174, 167, 153, 133, 119])
            if u < 154 or 230 <= u <= 317:
                # Follow the connected component under the spine. A
                # lower run can belong to a paw, several cm away.
                split = np.flatnonzero(np.diff(mask) > 4)
                bottom = mask[split[0]] if split.size else mask[-1]
                if u >= 140:
                    bottom = min(bottom, 201)
            if u < 85:
                bottom = min(bottom, np.interp(u, [41, 45, 50, 59, 70, 85], [91, 96, 100, 104, 104, 101]))
            if top >= bottom:
                continue
            rows.append([u, top, u, bottom])
        rows = np.array(rows)
        # Discard single stray hairs at the contour. Keep these as fibre
        # layers rather than turning a single hair into a ring of flesh.
        for j in (1, 3):
            col = np.pad(rows[:, j], 2, mode="edge")
            rows[:, j] = np.median(np.lib.stride_tricks.sliding_window_view(col, 5), axis=1)
        w = self.width(133)
        r = self.width(136, True)
        depth = np.interp(rows[:, 0],
                          [41, 44, 49, 54, 66, 75, 81, 86, 91, 102, 117, 137, 170, 205, 260, 302, 345, 378, 400, 413, 419],
                          [2, 8, 11, 13, 14, 14, 15, 17, 26, 34, 41, 45, .90*w, .91*w, .85*w, .70*w, .78*r, .77*r, .52*r, 16, 3])
        for field in (rows[:, 1], rows[:, 3], depth):
            smoothed = np.convolve(np.pad(field, 3, mode="edge"), [1, 6, 15, 20, 15, 6, 1], mode="valid") / 64
            field[:] = smoothed
        self.surface("body", np.column_stack((rows, depth, np.zeros(len(rows)))), 8, 1.64)

    def limbs(self):
        # Paired sections. In each section the endpoints are the two
        # profile landmarks, followed by depth radius and lateral offset.
        for sign in (-1, 1):
            for part, role, rows in (
                ("ear", 14, [
                    [92, 54, 123, 51, 15, 23], [93, 38, 122, 35, 14, 25],
                    [97, 23, 117, 25, 10, 26], [98, 11, 109, 12, 6, 28],
                    [101, 7, 105, 8, 2, 29], [103, 6, 104, 7, .7, 29]]),
                ("fore", 11, [
                    [161, 133, 223, 132, 23, 26], [163, 159, 225, 159, 22, 30],
                    [176, 183, 223, 185, 19, 30], [182, 203, 219, 206, 16, 27],
                    [186, 233, 214, 233, 12, 25], [186, 256, 211, 256, 11, 24],
                    [185, 269, 210, 269, 12, 23], [182, 284, 206, 284, 11, 22],
                    [166, 292, 203, 292, 14, 22], [161, 300, 203, 301, 16, 22],
                    [160, 306, 199, 307, 14, 22], [165, 310, 196, 310, 11, 22],
                    [178, 311, 180, 311, 1, 22]]),
                ("hind", 12, [
                    [326, 115, 413, 118, 22, 22], [320, 145, 409, 143, 28, 29],
                    [330, 175, 401, 173, 25, 33], [347, 201, 399, 196, 21, 33],
                    [365, 222, 403, 218, 16, 34], [380, 240, 415, 241, 13, 35],
                    [386, 253, 413, 251, 11, 36], [384, 274, 407, 274, 10, 37],
                    [379, 285, 405, 285, 11, 38], [368, 291, 404, 292, 14, 38],
                    [362, 300, 402, 300, 15, 38], [363, 308, 399, 308, 14, 38],
                    [369, 310, 393, 310, 10, 38], [378, 311, 380, 311, 1, 38]])):
                data = np.array(rows, dtype=float)
                data[:, 5] *= sign
                self.surface(part, data, role, .62 if part == "ear" else 1.29)
        self.surface("tail", np.array([
            [375, 116, 418, 99, 22, 0], [385, 142, 433, 133, 24, 0],
            [396, 181, 450, 176, 27, 0], [401, 210, 456, 207, 27, 0],
            [411, 233, 456, 233, 23, 0], [421, 253, 451, 253, 15, 0],
            [434, 272, 443, 271, 5, 0], [438, 276, 439, 276, .7, 0]]), 13, 1.39)

    def colour(self, part, p, n):
        u, v, z = p.T
        # Cameras with different focal lengths, independently registered.
        def layer(key, im, x, y, gain):
            nonlocal color
            rgba = sample(im, x, y)
            self.contributions[key] = self.contributions.get(key, 0) + int(np.count_nonzero(
                (gain > .45) & (rgba[:, 3] > 170)))
            color = mix(color, rgba, gain)

        color = np.broadcast_to([141., 130., 113.], (len(u), 3))
        # Search inside the silhouette at contour samples.
        for d in (6, 3, 0):
            layer("left" if d == 0 else "edge", self.body, (u+n[:, 0]*d)*SCALE,
                  (v+n[:, 1]*d)*SCALE, 1.)
        reverse = np.interp(u, [40, 85, 125, 172, 196, 240, 316, 362, 390, 416, 458],
                           [446, 402, 363, 318, 290, 245, 164, 119, 89, 62, 29])
        layer("right", self.body, reverse*SCALE, (v+324)*SCALE, ramp(1, -6, z))
        if part != "ear":
            layer("front", self.body, (719-z)*SCALE, v*SCALE,
                  ramp(.38, .91, n[:, 0])*ramp(99, 145, u)*ramp(279, 215, u))
            layer("back", self.body, (720+z)*SCALE, (v+324)*SCALE,
                  ramp(-.24, -.86, n[:, 0])*ramp(317, 385, u))
        if part in ("body", "ear"):
            face = ramp(150, 117, u)*ramp(132, 100, v)
            sx = np.interp(u, [40, 51, 70, 86, 99, 116, 137, 156],
                           [845, 943, 1075, 1201, 1310, 1440, 1610, 1745])
            sy = np.interp(v, [6, 25, 60, 87, 104, 124], [10, 159, 434, 644, 770, 880])
            layer("profile", self.head, sx, sy, face)
            fx = 421-7.94*z
            fy = np.interp(v, [6, 23, 60, 88, 102, 123], [10, 143, 415, 641, 757, 883])
            # Do not project a second iris onto the side of the skull.
            gain = ramp(.17, .86, n[:, 0])*ramp(126, 98, u)
            if part == "body":
                # Eye landmarks differ in the two photographs. Project
                # one eyelid pair, using distance along the cheek to map
                # both inner and outer corners onto that same pair.
                dx, dy = self.orbit(u, v, z)
                patch = ramp(19, 9, np.abs(dx))*ramp(17, 9, np.abs(dy))*ramp(1, 7, np.abs(z))
                fx = fx*(1-patch)+(421-np.sign(z)*(120+5.25*dx))*patch
                fy = fy*(1-patch)+(415+5.95*dy)*patch
                gain = gain*(1-patch)+patch
                gain = np.maximum(gain, ramp(109, 90, u)*ramp(31, 16, np.abs(z))*ramp(83, 61, v))
                gain *= 1-ramp(79, 67, u)*ramp(81, 68, v)*ramp(3, 11, np.abs(z))
                gain *= 1-ramp(57, 78, u)*ramp(83, 91, v)
            if part == "ear":
                gain = ramp(.02, .75, n[:, 0])
            layer("portrait", self.head, fx, fy, face*gain)
        if part in ("fore", "hind"):
            foot = ramp(251, 279, v)
            heel = 22 if part == "fore" else 38
            x = np.abs(z)-heel
            py = np.interp(v, [254, 270, 284, 291, 298, 307, 311], [6, 259, 491, 573, 701, 819, 861])
            px = np.interp(u-(201 if part == "hind" else 0), [160, 168, 183, 197, 211],
                           [747, 926, 1223, 1498, 1667])
            layer("ankle", self.paws, px, py, foot)
            layer("paw", self.paws, 351+18.5*x, py, foot*ramp(-.18, .45, n[:, 0]))
        return color

    @staticmethod
    def orbit(u, v, z):
        return .80*(u-86)+.32*(np.abs(z)-17), v-60

    def surface(self, part, rows, role, gap):
        # Parametrise by contour length so the nose and toes do not get
        # stretched when a boundary runs almost perpendicular to the spine.
        speed = np.max(np.linalg.norm(np.diff(rows, axis=0).reshape(-1, 3, 2), axis=2), axis=1)
        gaps = np.full(len(rows), gap)
        if part == "body":
            gaps = .379+(gap-.379)*ramp(94, 135, rows[:, 0])
        if part in ("fore", "hind"):
            gaps -= (gap-.54)*ramp(263, 286, rows[:, 1])
        arc = np.r_[0, np.cumsum(speed/gaps[1:])]
        a = np.linspace(0, arc[-1], int(np.ceil(arc[-1]))+1)

        def at(t):
            return np.stack([np.interp(t, arc, col) for col in rows.T], axis=1)

        size = np.interp(a, arc, gaps)
        sec = at(a)
        h = np.linalg.norm(sec[:, :2]-sec[:, 2:4], axis=1)*.5
        count = np.maximum(6, np.ceil(2*np.pi*np.sqrt((h*h+sec[:, 4]**2)/2)/size).astype(int))
        index = np.repeat(np.arange(len(a)), count)
        angle = (np.arange(len(index))+self.rng.random(len(a))[index]+
                 self.rng.uniform(-.17, .17, len(index)))*2*np.pi/count[index]
        s = a[index]+self.rng.uniform(-.24, .24, len(index))

        def evaluate(t, theta):
            ax, ay, bx, by, r, center = at(t).T
            f = .5-.5*np.cos(theta)
            return np.column_stack((ax+(bx-ax)*f, ay+(by-ay)*f, center+r*np.sin(theta)))

        p = evaluate(s, angle)
        tangent = evaluate(s+.86, angle)-evaluate(s-.86, angle)
        cross = evaluate(s, angle+.012)-evaluate(s, angle-.012)
        n = unit(np.cross(tangent, cross))
        radial = p-evaluate(s, angle+np.pi)
        n[np.sum(radial*n, axis=1) < 0] *= -1
        n[:, :2] *= -1
        color = self.colour(part, p, n)
        u, v, z = p.T
        flags = np.full(len(p), role)
        if part == "body":
            flags[u < 158] = 14
            dx, dy = self.orbit(u, v, z)
            d = (dx/4.7)**2 + (dy/3.3)**2
            lens = np.exp(-1.25*d)
            crease = np.exp(-.32*d)
            brow = np.exp(-.5*((dx/7)**2+((dy+6)/3.2)**2))
            p += (3.4*lens-3.1*crease+1.5*brow)[:, None]*n*[-1, -1, 1]
            flags[d < .93] = 15
            # The lip seam on a closed muzzle is shadowed even in full sun.
            lip = np.interp(u, [44, 58, 65, 77, 88, 98], [94, 99, 99, 97, 93, 89])
            seam = ramp(42, 54, u)*ramp(95, 85, u)*np.exp(-1.8*(v-lip)**2)
            color *= 1-.64*seam[:, None]
        if part in ("fore", "hind"):
            transverse = np.abs(z)-(22 if part == "fore" else 38)
            toes = ramp(285, 298, v)*ramp(-.08, .68, n[:, 0])
            groove = np.exp(-.5*((np.abs(transverse)+4.45) % 8.9-4.45)**2)
            p[:, 0] += toes*(groove*3.1-1.6)
            p[:, 1] += toes*groove*1.1
            color *= 1-.36*(groove*toes)[:, None]
        position = (p-[294, 310, 0])*[-METRE, -METRE, METRE]
        sigma = size[index]*METRE*.80
        self.parts.append((position, n, color, flags, sigma))

        # Sparse elongated guards. Colour comes from the same follicle.
        chance = .17*ramp(310, 247, v)
        if part == "body":
            chance *= ramp(98, 119, u)
        keep = self.rng.random(len(p)) < chance
        dist = self.rng.uniform(.0006, .005, (int(keep.sum()), 1))
        self.parts.append((position[keep]+dist*n[keep], n[keep], color[keep],
                           flags[keep]+32, sigma[keep]))

    def bake(self):
        self.trunk()
        if self.parts[0][0][:, 1].min() < .35:
            raise ValueError("A disconnected paw was included in the torso")
        self.limbs()
        p, n, color, role, size = (np.concatenate(a) for a in zip(*self.parts))
        if not np.all(np.isfinite(p)) or not np.allclose(np.linalg.norm(n, axis=1), 1):
            raise ValueError("Invalid basis")
        print("Contributing samples (overlapping):", self.contributions)
        if min(self.contributions.values()) < 50:
            raise ValueError("Missing camera")
        # Independent ring phases avoid aliasing between stride-based LODs.
        return p, n, np.rint(color).clip(0, 255).astype("u1"), role, size


def pack(p, n, rgb, role, size):
    # 3 signed 16-bit coordinates, octahedral normal, sRGB, part + radius.
    buf = np.empty((len(p), 12), dtype="u1")
    if np.max(np.abs(p)) >= 1.28:
        raise ValueError("Coordinate out of range")
    buf[:, :6] = np.rint(p*25600).astype("<i2").view("u1").reshape(-1, 6)
    xy = n[:, :2]/np.abs(n).sum(axis=1, keepdims=True)
    lo = n[:, 2] < 0
    xy[lo] = (1-np.abs(xy[lo, ::-1]))*np.where(xy[lo] >= 0, 1, -1)
    buf[:, 6:8] = np.rint(127.5*(xy+1))
    buf[:, 8:11] = rgb
    # Lower nibble is a 0.3 mm step. Upper three bits encode the joint.
    buf[:, 11] = ((role % 32-8)*16+(role >= 32)*128+
                  np.clip(np.rint(size/.0003), 1, 15)).astype("u1")
    return buf.tobytes()


def write_splat(path, p, n, rgb, role, size):
    # The standalone asset has no skeleton or dynamic lighting. Rotate
    # local Z onto each surface normal (wxyz quaternion order).
    data = np.empty((len(p), 32), dtype="u1")
    data[:, :12] = p.astype("<f4").view("u1").reshape(-1, 12)
    radii = size[:, None]*[1., 1., .48]
    hair = role >= 32
    radii[hair] = [.00096, .00096, .004]
    data[:, 12:24] = radii.astype("<f4").view("u1").reshape(-1, 12)
    data[:, 24:27] = rgb
    data[:, 27] = np.where(hair, 124, 245)
    q = np.column_stack((1+n[:, 2], -n[:, 1], n[:, 0], np.zeros(len(n))))
    q[np.linalg.norm(q, axis=1) < 1e-8] = [0, 1, 0, 0]
    data[:, 28:] = np.clip(np.rint(unit(q)*128+128), 0, 255)
    path.write_bytes(data.tobytes())


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("body", type=Path)
    parser.add_argument("portrait", type=Path)
    parser.add_argument("paws", type=Path)
    parser.add_argument("--splat", type=Path)
    parser.add_argument("--module", type=Path, default=Path("qml/components/engine/RelationCloudWolfData.js"))
    args = parser.parse_args()
    cloud = Capture(read(args.body, (1536, 1024)), read(args.portrait, (1774, 887)),
                    read(args.paws, (1774, 887))).bake()
    payload = base64.b64encode(pack(*cloud)).decode("ascii")
    args.module.write_text("// Generated from six views by tools/world/bake_wolf.py\n"
                           "export default '"+payload+"';\n", encoding="ascii")
    if args.splat:
        write_splat(args.splat, *cloud)
    print(len(cloud[0]), "Gaussians,", args.module.stat().st_size, "bytes")
