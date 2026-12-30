"""
Render original 3D illustrations of stem-style TWS earbuds and a pebble charging case.

The shapes are signed distance functions, ray-marched with numpy. Output: transparent
PNG files in openfreebuds_qt/assets/render/. Run from the repository root:

    python3 scripts/render/earbuds.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

OUT_DIR = Path(__file__).resolve().parents[2] / "openfreebuds_qt" / "assets" / "render"
SIZE = 420          # output pixels (square)
SS = 2              # supersampling factor
MAX_STEPS = 110
EPS = 1e-3


# ---------- SDF primitives ----------

def length(v):
    return np.sqrt(np.sum(v * v, axis=-1))


def sd_ellipsoid(p, r):
    k0 = length(p / r)
    k1 = length(p / (r * r))
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-6)


def sd_capsule(p, a, b, ra, rb):
    """Capsule from a to b whose radius goes from ra to rb."""
    pa, ba = p - a, b - a
    h = np.clip(np.sum(pa * ba, axis=-1) / np.dot(ba, ba), 0.0, 1.0)
    return length(pa - ba * h[..., None]) - (ra + (rb - ra) * h)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


def rot_y(p, ang):
    c, s = np.cos(ang), np.sin(ang)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    return np.stack([c * x + s * z, y, -s * x + c * z], axis=-1)


def rot_x(p, ang):
    c, s = np.cos(ang), np.sin(ang)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    return np.stack([x, c * y - s * z, s * y + c * z], axis=-1)


def rot_z(p, ang):
    c, s = np.cos(ang), np.sin(ang)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    return np.stack([c * x - s * y, s * x + c * y, z], axis=-1)


# ---------- Models (return distance, material id) ----------
# material: 0 = glossy white shell, 1 = soft grey silicone tip, 2 = dark mesh / metal accent

def earbud(p):
    body = sd_ellipsoid(p - np.array([0.0, 0.35, 0.0]), np.array([0.95, 0.85, 0.82]))
    nozzle = sd_capsule(p, np.array([0.0, 0.45, 0.1]), np.array([0.55, 0.65, 0.75]), 0.42, 0.34)
    stem = sd_capsule(p, np.array([0.05, 0.0, -0.05]), np.array([0.18, -2.35, -0.2]), 0.36, 0.30)
    shell = smin(smin(body, nozzle, 0.35), stem, 0.45)

    tip = sd_ellipsoid(p - np.array([0.6, 0.66, 0.86]), np.array([0.38, 0.40, 0.26]))
    cap = sd_capsule(p, np.array([0.17, -2.2, -0.19]), np.array([0.185, -2.42, -0.205]), 0.305, 0.30)
    mesh = sd_ellipsoid(p - np.array([-0.55, 0.62, -0.45]), np.array([0.22, 0.14, 0.12]))

    d = shell
    mat = np.zeros(d.shape, dtype=np.int8)
    for dist, m in ((tip, 1), (cap, 2), (mesh, 2)):
        closer = dist < d + 0.002
        if m == 2:
            # accents are inlaid: only colour the surface, keep the shell outline
            closer = dist < 0.01
        mat = np.where(closer, m, mat)
        if m == 1:
            d = np.minimum(d, dist)
    return d, mat


def case(p):
    # Pebble: rounded, slightly squashed ellipsoid blended with a rounded slab
    pebble = sd_ellipsoid(p, np.array([1.8, 1.2, 0.9]))
    q = np.abs(p) - np.array([1.05, 0.45, 0.2])
    slab = length(np.maximum(q, 0.0)) + np.minimum(np.max(q, axis=-1), 0.0) - 0.68
    d = smin(pebble, slab, 0.45)
    seam = np.abs(p[..., 1] - 0.28) < 0.016
    led = length(p - np.array([0.0, -0.3, 0.88])) < 0.06
    mat = np.where(seam | led, 2, 0).astype(np.int8)
    return d, mat


# ---------- Renderer ----------

def normal(f, p):
    e = 2e-3
    ex, ey, ez = np.array([e, 0, 0]), np.array([0, e, 0]), np.array([0, 0, e])
    n = np.stack([
        f(p + ex)[0] - f(p - ex)[0],
        f(p + ey)[0] - f(p - ey)[0],
        f(p + ez)[0] - f(p - ez)[0],
    ], axis=-1)
    return n / np.maximum(length(n), 1e-9)[..., None]


def ambient_occlusion(f, p, n):
    occ, sca = 0.0, 1.0
    for i in range(1, 6):
        h = 0.04 * i
        d = f(p + n * h)[0]
        occ = occ + (h - d) * sca
        sca *= 0.75
    return np.clip(1.0 - 2.2 * occ, 0.0, 1.0)


def render(model, transform, scale, out_path, center=(0.0, 0.0)):
    n_px = SIZE * SS
    u = (np.arange(n_px) + 0.5) / n_px * 2 - 1
    xs, ys = np.meshgrid(u, -u)
    xs = xs * scale + center[0]
    ys = ys * scale + center[1]

    # Orthographic camera looking down -z
    ro = np.stack([xs, ys, np.full_like(xs, 6.0)], axis=-1)
    rd = np.array([0.0, 0.0, -1.0])

    def f(p):
        return model(transform(p))

    t = np.zeros(xs.shape)
    hit = np.zeros(xs.shape, dtype=bool)
    active = np.ones(xs.shape, dtype=bool)
    for _ in range(MAX_STEPS):
        p = ro[active] + rd * t[active][..., None]
        d = f(p)[0]
        t[active] += d * 0.9
        done = d < EPS
        idx = np.flatnonzero(active)
        hit.flat[idx[done]] = True
        gone = t.flat[idx] > 12.0
        active.flat[idx[done | gone]] = False
        if not active.any():
            break

    rgb = np.zeros(xs.shape + (3,))
    p = ro[hit] + rd * t[hit][..., None]
    n = normal(f, p)
    mat = f(p)[1]
    ao = ambient_occlusion(f, p, n)

    view = -rd
    key = np.array([-0.45, 0.75, 0.6]); key /= np.linalg.norm(key)
    fill = np.array([0.7, 0.1, 0.5]); fill /= np.linalg.norm(fill)
    rim = np.array([0.2, 0.4, -0.9]); rim /= np.linalg.norm(rim)

    base = np.where(mat[:, None] == 0, np.array([0.93, 0.93, 0.95]),
           np.where(mat[:, None] == 1, np.array([0.80, 0.81, 0.83]),
                    np.array([0.30, 0.31, 0.34])))
    gloss = np.where(mat == 0, 1.0, np.where(mat == 1, 0.15, 0.6))
    shininess = np.where(mat == 0, 60.0, np.where(mat == 1, 8.0, 30.0))

    def lambert(ld):
        return np.clip(np.sum(n * ld, axis=-1), 0.0, 1.0)

    def spec(ld):
        h = ld + view
        h = h / np.linalg.norm(h)
        return np.clip(np.sum(n * h, axis=-1), 0.0, 1.0) ** shininess

    fres = (1.0 - np.clip(np.sum(n * view, axis=-1), 0.0, 1.0)) ** 3
    sky = 0.5 + 0.5 * n[:, 1]
    diffuse = 0.55 * lambert(key) + 0.25 * lambert(fill) + 0.42 * sky
    light = 0.40 + 0.72 * diffuse * (0.65 + 0.35 * ao)
    color = base * light[:, None]
    color += (gloss * (0.85 * spec(key) + 0.25 * spec(fill)))[:, None]
    color += (0.25 * fres * lambert(rim) + 0.10 * fres)[:, None]
    color = color / (1.0 + color * 0.12)          # gentle tone map
    color = np.clip(color, 0.0, 1.0) ** (1 / 1.12)
    rgb[hit] = color

    alpha = hit.astype(float)
    img = np.dstack([rgb, alpha])
    im = Image.fromarray((img * 255).astype(np.uint8), "RGBA")
    im = im.resize((SIZE, SIZE), Image.Resampling.LANCZOS)

    # Soft contact shadow under the object
    a = np.array(im)[..., 3]
    rows = np.flatnonzero(a.max(axis=1) > 0)
    cols = np.flatnonzero(a.max(axis=0) > 0)
    shadow = Image.new("L", (SIZE, SIZE), 0)
    if rows.size and cols.size:
        from PIL import ImageDraw
        cx = (cols[0] + cols[-1]) / 2
        w = (cols[-1] - cols[0]) * 0.42
        y = min(rows[-1] + 6, SIZE - 14)
        ImageDraw.Draw(shadow).ellipse((cx - w, y - 7, cx + w, y + 7), fill=70)
        shadow = shadow.filter(ImageFilter.GaussianBlur(7))
    out = Image.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", (SIZE, SIZE), (20, 20, 30)).split(), shadow)), im)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.save(out_path)
    print("saved", out_path)


def main():
    def bud_right(p):
        p = rot_x(p, -0.2)
        p = rot_y(p, -0.35)
        return rot_z(p, -0.15)

    def bud_left(p):
        q = p.copy()
        q[..., 0] = -q[..., 0]          # mirror of the right earbud
        return bud_right(q)

    def case_view(p):
        p = rot_x(p, -0.38)
        return rot_y(p, -0.18)

    render(earbud, bud_right, 2.25, OUT_DIR / "bud_r.png", center=(0.05, -0.7))
    render(earbud, bud_left, 2.25, OUT_DIR / "bud_l.png", center=(-0.05, -0.7))
    render(case, case_view, 2.15, OUT_DIR / "case.png", center=(0.0, -0.1))


if __name__ == "__main__":
    main()
