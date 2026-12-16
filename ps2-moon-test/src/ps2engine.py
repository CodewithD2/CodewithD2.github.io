"""Tiny PS2-style software renderer (numpy).
Low internal resolution, integer-snapped vertices, per-pixel lambert with
low-res nearest textures, depth fog, screen-door transparency, bloom,
4x4 Bayer dither to 15-bit colour, nearest 4x upscale + soft scanlines."""
import numpy as np

W, H = 270, 480          # internal resolution (x4 -> 1080x1920)
SCALE = 4

# ---------------------------------------------------------------- math
def nrm(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)

def rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])

def rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])

def rot_z(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)

def lerp(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t

# ---------------------------------------------------------------- meshes
class Mesh:
    def __init__(self, v, f):
        self.v = np.asarray(v, float)
        self.f = np.asarray(f, int)
        # smooth vertex normals
        n = np.zeros_like(self.v)
        tri = self.v[self.f]
        fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        for k in range(3):
            np.add.at(n, self.f[:, k], fn)
        self.n = nrm(n)
        self.fn = nrm(fn)

def icosphere(sub=2):
    t = (1 + 5 ** .5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
         (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4),
         (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8),
         (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    v = [tuple(nrm(p)) for p in v]
    for _ in range(sub):
        cache = {}
        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                cache[k] = len(v)
                v.append(tuple(nrm((np.array(v[a]) + np.array(v[b])) / 2)))
            return cache[k]
        nf = []
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        f = nf
    m = Mesh(v, f)
    m.n = nrm(m.v)
    return m

def box(sx=1, sy=1, sz=1):
    v, f = [], []
    # 6 faces, 4 verts each (flat normals)
    for ax in range(3):
        for sgn in (-1, 1):
            u, w = [(1, 2), (0, 2), (0, 1)][ax]
            base = len(v)
            for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
                p = [0, 0, 0]
                p[ax] = sgn; p[u] = a; p[w] = b
                v.append(p)
            q = [(base, base + 1, base + 2), (base, base + 2, base + 3)]
            # fix winding so normal points outward
            for tri in q:
                pa, pb, pc = (np.array(v[i]) for i in tri)
                nn = np.cross(pb - pa, pc - pa)
                f.append(tri if nn[ax] * sgn > 0 else (tri[0], tri[2], tri[1]))
    m = Mesh(np.array(v) * [sx, sy, sz], f)
    # flat normals: duplicate verts per face already, so per-vertex normal = face normal
    n = np.zeros_like(m.v)
    for i, tri in enumerate(m.f):
        n[tri] = m.fn[i]
    m.n = n
    return m

def cone(r=1, h=1, seg=10, cap=True):
    """apex at +h along +x, base at x=0"""
    v = [(h, 0, 0)]
    for i in range(seg):
        a = 2 * np.pi * i / seg
        v.append((0, r * np.cos(a), r * np.sin(a)))
    f = []
    for i in range(seg):
        a, b = 1 + i, 1 + (i + 1) % seg
        f.append((0, b, a))
    m = Mesh(v, f)
    return m

# ---------------------------------------------------------------- textures
def periodic_noise(w, h, cells, seed, octaves=4):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w))
    amp, tot = 1, 0
    for o in range(octaves):
        cx, cy = cells * 2 ** o, max(2, cells * 2 ** o // 2)
        g = rng.random((cy + 1, cx))
        xs = np.linspace(0, cx, w, endpoint=False)
        ys = np.linspace(0, cy, h)
        x0 = np.floor(xs).astype(int); fx = xs - x0; x1 = (x0 + 1) % cx; x0 %= cx
        y0 = np.clip(np.floor(ys).astype(int), 0, cy - 1); fy = ys - y0; y1 = y0 + 1
        fx = fx * fx * (3 - 2 * fx); fy = (fy * fy * (3 - 2 * fy))[:, None]
        a = g[y0][:, x0] * (1 - fx) + g[y0][:, x1] * fx
        b = g[y1][:, x0] * (1 - fx) + g[y1][:, x1] * fx
        out += amp * (a * (1 - fy) + b * fy)
        tot += amp; amp *= 0.5
    return out / tot

def moon_texture(w=96, h=48):
    n = periodic_noise(w, h, 4, 7)
    col = np.zeros((h, w, 3))
    base = 0.62 + 0.25 * (n - 0.5)
    maria = periodic_noise(w, h, 3, 11, 2) > 0.58
    base = np.where(maria, base * 0.68, base)
    rng = np.random.default_rng(3)
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(26):
        cx, cy, r = rng.random() * w, 4 + rng.random() * (h - 8), 1 + rng.random() * 3.5
        dx = np.minimum(abs(xx - cx), w - abs(xx - cx))
        d = np.sqrt(dx ** 2 + (yy - cy) ** 2)
        base = np.where(d < r, base * 0.8, base)
        base = np.where((d >= r) & (d < r + 0.9), np.minimum(base * 1.15, 1), base)
    col[..., 0] = base * 1.0; col[..., 1] = base * 0.97; col[..., 2] = base * 0.92
    return col

def earth_texture(w=96, h=48):
    n = periodic_noise(w, h, 3, 21, 4)
    lat = np.linspace(1, -1, h)[:, None] * np.ones((1, w))
    land = n > 0.53
    col = np.zeros((h, w, 3))
    col[:] = (0.10, 0.28, 0.72)
    deep = n < 0.40
    col[deep] = (0.07, 0.20, 0.58)
    g = np.stack([0.20 + 0.3 * (n - .53), 0.55 - 0.4 * (n - .53), 0.18 + 0 * n], -1)
    col[land] = g[land]
    desert = land & (abs(lat) < 0.35) & (n > 0.6)
    col[desert] = (0.78, 0.62, 0.36)
    ice = abs(lat) > 0.8
    col[ice] = (0.92, 0.95, 1.0)
    cl = periodic_noise(w, h, 5, 33, 3) > 0.62
    col[cl] = col[cl] * 0.3 + 0.7 * np.array([0.95, 0.97, 1.0])
    return col

def sphere_lookup(tex, p):
    h, w = tex.shape[:2]
    lon = np.arctan2(p[:, 2], p[:, 0])
    lat = np.arcsin(np.clip(p[:, 1], -1, 1))
    u = ((lon / (2 * np.pi) + 0.5) * w).astype(int) % w
    v = ((0.5 - lat / np.pi) * h).astype(int).clip(0, h - 1)
    return tex[v, u]

BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + 0.5) / 16

# ---------------------------------------------------------------- renderer
class Renderer:
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.col = np.zeros((h, w, 3))
        self.z = np.full((h, w), np.inf)
        self.glow = np.zeros((h, w, 3))
        self.fog_col = np.array((0.02, 0.02, 0.08))
        self.fog = (60, 200)
        self.jitter = 1.0
        ys, xs = np.mgrid[0:h, 0:w]
        self.xs, self.ys = xs, ys

    def clear_gradient(self, top, bottom):
        t = np.linspace(0, 1, self.h)[:, None, None]
        self.col[:] = np.asarray(top) * (1 - t) + np.asarray(bottom) * t
        self.z[:] = np.inf
        self.glow[:] = 0

    def camera(self, pos, target, fov_deg=50, up=(0, 1, 0)):
        self.cp = np.asarray(pos, float)
        f = nrm(np.asarray(target, float) - self.cp)
        r = nrm(np.cross(f, up))
        u = np.cross(r, f)
        self.R = np.stack([r, u, f])
        self.fpx = 1 / np.tan(np.radians(fov_deg) / 2) * self.h / 2

    def project(self, P):
        c = (np.asarray(P, float) - self.cp) @ self.R.T
        z = c[..., 2]
        zz = np.where(z > 1e-3, z, 1e-3)
        sx = self.w / 2 + c[..., 0] / zz * self.fpx
        sy = self.h / 2 - c[..., 1] / zz * self.fpx
        return sx, sy, z

    # -------------------------------------------------------------- mesh
    def draw(self, mesh, pos=(0, 0, 0), M=None, scale=1.0, color=(1, 1, 1), tex=None,
             light=None, ambient=0.08, amb_col=(0.5, 0.6, 1.0), emissive=0.0,
             fog=True, alpha=1.0, wrap=0.0, texfn=None, cull=True, glow=0.0,
             light_color=(1, 1, 1)):
        M = np.eye(3) if M is None else M
        Vw = (mesh.v * scale) @ M.T + np.asarray(pos)
        Nw = mesh.n @ M.T
        sx, sy, sz = self.project(Vw)
        if self.jitter:
            sx = np.round(sx * self.jitter) / self.jitter
            sy = np.round(sy * self.jitter) / self.jitter
        color = np.asarray(color, float)
        L = None if light is None else nrm(light)
        lc = np.asarray(light_color, float)
        ac = np.asarray(amb_col, float)
        for tri in mesh.f:
            if np.any(sz[tri] < 0.05):
                continue
            x0, x1, x2 = sx[tri]; y0, y1, y2 = sy[tri]
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(area) < 1e-6 or (cull and area > 0):
                continue
            minx = max(int(np.floor(min(x0, x1, x2))), 0)
            maxx = min(int(np.ceil(max(x0, x1, x2))), self.w - 1)
            miny = max(int(np.floor(min(y0, y1, y2))), 0)
            maxy = min(int(np.ceil(max(y0, y1, y2))), self.h - 1)
            if minx > maxx or miny > maxy:
                continue
            px = self.xs[miny:maxy + 1, minx:maxx + 1] + 0.5
            py = self.ys[miny:maxy + 1, minx:maxx + 1] + 0.5
            w0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) / area
            w1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) / area
            w2 = 1 - w0 - w1
            m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if not m.any():
                continue
            w0, w1, w2 = w0[m], w1[m], w2[m]
            zz = w0 * sz[tri[0]] + w1 * sz[tri[1]] + w2 * sz[tri[2]]
            iy = py[m].astype(int); ix = px[m].astype(int)
            if alpha < 1:   # screen-door transparency
                keep = BAYER[iy % 4, ix % 4] < alpha
                w0, w1, w2, zz, iy, ix = w0[keep], w1[keep], w2[keep], zz[keep], iy[keep], ix[keep]
            vis = zz < self.z[iy, ix]
            if not vis.any():
                continue
            w0, w1, w2, zz, iy, ix = w0[vis], w1[vis], w2[vis], zz[vis], iy[vis], ix[vis]
            wv = np.stack([w0, w1, w2], 1)
            # affine (not perspective-correct) attribute interpolation
            n = nrm(wv @ Nw[tri])
            if tex is not None or texfn is not None:
                po = nrm(wv @ mesh.v[tri]) if tex is not None else wv @ mesh.v[tri]
                base = sphere_lookup(tex, po) if tex is not None else texfn(po, wv @ Vw[tri])
            else:
                base = np.broadcast_to(color, (len(zz), 3))
            if L is not None:
                d = np.clip((n @ L + wrap) / (1 + wrap), 0, 1)
                c = base * (d[:, None] * lc + ambient * ac)
            else:
                c = base * 1.0
            c = c + base * emissive
            if fog:
                fz = np.clip((zz - self.fog[0]) / (self.fog[1] - self.fog[0]), 0, 1)[:, None]
                c = c * (1 - fz) + self.fog_col * fz
            self.col[iy, ix] = c
            self.z[iy, ix] = zz
            if glow:
                self.glow[iy, ix] += c * glow

    # -------------------------------------------------------------- extras
    def stars(self, n=300, seed=1, t=0, dirs=None):
        rng = np.random.default_rng(seed)
        d = nrm(rng.normal(size=(n, 3)))
        P = self.cp + d * 500
        sx, sy, sz = self.project(P)
        ok = (sz > 0) & (sx >= 0) & (sx < self.w) & (sy >= 0) & (sy < self.h)
        b = 0.45 + 0.55 * rng.random(n)
        tw = 0.75 + 0.25 * np.sin(t * (2 + 3 * rng.random(n)) + rng.random(n) * 6)
        ix, iy = sx[ok].astype(int), sy[ok].astype(int)
        free = np.isinf(self.z[iy, ix])
        c = (b * tw)[ok][:, None] * np.array([0.9, 0.92, 1.0])
        self.col[iy[free], ix[free]] = np.maximum(self.col[iy[free], ix[free]], c[free])
        big = (b[ok] > 0.93) & free
        for x, y in zip(ix[big], iy[big]):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if 0 <= x + dx < self.w and 0 <= y + dy < self.h and np.isinf(self.z[y + dy, x + dx]):
                    self.col[y + dy, x + dx] = np.maximum(self.col[y + dy, x + dx], 0.45)

    def line3d(self, A, B, color, n=200, depth=True, dash=0, alpha=1.0):
        A, B = np.asarray(A, float), np.asarray(B, float)
        t = np.linspace(0, 1, n)[:, None]
        P = A * (1 - t) + B * t
        self.points(P, color, depth, dash, alpha)

    def points(self, P, color, depth=True, dash=0, alpha=1.0):
        sx, sy, sz = self.project(P)
        ix, iy = np.round(sx).astype(int), np.round(sy).astype(int)
        ok = (sz > 0) & (ix >= 0) & (ix < self.w) & (iy >= 0) & (iy < self.h)
        if dash:
            ok &= (np.arange(len(P)) // dash) % 2 == 0
        ix, iy, sz = ix[ok], iy[ok], sz[ok]
        if depth:
            v = sz < self.z[iy, ix]
            ix, iy = ix[v], iy[v]
        col = np.asarray(color, float)
        self.col[iy, ix] = self.col[iy, ix] * (1 - alpha) + col * alpha

    def sprite_glow(self, P, radius_px, color, strength=1.0):
        sx, sy, sz = self.project(np.asarray(P, float)[None])
        if sz[0] <= 0:
            return
        d = np.sqrt((self.xs - sx[0]) ** 2 + (self.ys - sy[0]) ** 2) / radius_px
        g = np.exp(-d * d * 2.2) * strength
        self.col += g[..., None] * np.asarray(color)

    # -------------------------------------------------------------- post
    def finish(self, bloom=0.7, thresh=0.75, levels=31):
        c = self.col.copy()
        lum = c.max(-1)
        bright = c * np.clip((lum - thresh) / (1 - thresh + 1e-6), 0, 1)[..., None] + self.glow
        b = bright
        for r in (2, 4, 8):
            b = box_blur(b, r)
            c = c + b * bloom / 3
        c = np.clip(c, 0, 1)
        # 15-bit colour + ordered dither
        th = BAYER[self.ys % 4, self.xs % 4][..., None]
        c = np.floor(c * levels + th) / levels
        return np.clip(c, 0, 1)

def box_blur(img, r):
    out = img
    for ax in (0, 1):
        cs = np.cumsum(np.pad(out, [(r + 1, r) if a == ax else (0, 0) for a in range(img.ndim)], mode='edge'), axis=ax)
        n = img.shape[ax]
        hi = np.take(cs, np.arange(2 * r + 1, 2 * r + 1 + n), axis=ax)
        lo = np.take(cs, np.arange(0, n), axis=ax)
        out = (hi - lo) / (2 * r + 1)
    return out

def upscale(c):
    """internal float image -> 1080x1920 uint8 with soft scanlines"""
    img = (c * 255).astype(np.uint8)
    big = img.repeat(SCALE, 0).repeat(SCALE, 1).astype(np.float32)
    # slight horizontal composite smear
    big[:, 1:] = big[:, 1:] * 0.8 + big[:, :-1] * 0.2
    sl = np.ones(big.shape[0], np.float32)
    sl[3::4] = 0.82
    big *= sl[:, None, None]
    return np.clip(big, 0, 255).astype(np.uint8)
