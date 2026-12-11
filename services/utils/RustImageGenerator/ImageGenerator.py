import io

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, gaussian_filter
from services.constants import (
    SIGMA,
    MIN_Q,
    LEVELS,
    BRIGHT,
    FILL_ALPHA,
    FOREST_W,
    OTHER_W,
    JUNGLE_SIGMA,
    ORES,
)

def _size_to(arr, size):
    if arr.shape == (size[1], size[0]):
        return arr
    return np.array(Image.fromarray(arr).resize(size, Image.BILINEAR))


def _mask_to(mask, size):
    if mask is None:
        return None
    m = Image.fromarray((np.asarray(mask) * 255).astype(np.uint8))
    m = m.resize(size, Image.BILINEAR)
    return np.asarray(m) > 127


def _norm(density, size):
    d = _size_to(density.astype(np.float32), size)
    d = gaussian_filter(d, sigma=SIGMA * max(size))
    nz = d[d > 0]
    if nz.size == 0:
        return np.zeros(d.shape, dtype=np.float32)
    lo, hi = np.quantile(nz, MIN_Q), np.quantile(nz, 0.995)
    return np.clip((d - lo) / (hi - lo + 1e-9), 0, 1)


def _quant(n):
    lvl = np.zeros(n.shape, dtype=np.int8)
    for k in range(LEVELS):
        lvl += (n > (k + 0.5) / LEVELS * 0.9).astype(np.int8)
    return lvl


def _draw(bg, lvl, color, title):
    W, H = bg.size
    edge_px = max(1, W // 2000)
    out = np.asarray(bg, dtype=np.float32)
    col = np.array(color, dtype=np.float32)
    for k in range(1, LEVELS + 1):
        m = lvl >= k
        if not m.any():
            continue
        c = np.clip(col * BRIGHT[k - 1], 0, 255)
        out = np.where(m[..., None], out * (1 - FILL_ALPHA) + c * FILL_ALPHA, out)
        edge = m & ~binary_erosion(m, iterations=edge_px)
        out = np.where(edge[..., None], out * 0.12, out)
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    ImageDraw.Draw(img).text((12, 10), title, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf


def render_all_ores(image_path, ores, forest_mask=None, title="",
                    jungle_mask=None, land_mask=None):
    bg = Image.open(image_path).convert("RGB")
    size = bg.size

    d = np.asarray(ores, dtype=np.float32)
    if d.ndim == 3:
        d = d.sum(axis=int(np.argmin(d.shape)))

    f = _mask_to(forest_mask, size)
    if f is None:
        f = np.zeros((size[1], size[0]), dtype=bool)
    f = f.astype(np.float32)
    if f.shape != d.shape:
        f = np.array(Image.fromarray(f).resize((d.shape[1], d.shape[0]), Image.BILINEAR))

    land = _mask_to(land_mask, size)
    if land is None:
        land = np.ones((size[1], size[0]), dtype=bool)

    norm = {}
    lv = {}
    for k in ("stone", "sulfur", "metal"):
        w = f * FOREST_W[k] + (1 - f) * OTHER_W[k]
        norm[k] = _norm(d * w, size)
        lv[k] = np.where(land, _quant(norm[k]), 0).astype(np.int8)

    j = _mask_to(jungle_mask, size)
    if j is not None:
        s = JUNGLE_SIGMA * max(size)
        num = gaussian_filter((j & land).astype(np.float32), s)
        den = gaussian_filter(land.astype(np.float32), s) + 1e-3
        jsoft = np.clip(num / den * 1.15, 0, 1)
        hqm_n = 0.25 * norm["metal"] + 0.55 * jsoft
        lv["hqm"] = np.where(land, _quant(hqm_n), 0).astype(np.int8)
    else:
        metal = lv["metal"]
        lv["hqm"] = np.where(metal > 0, np.maximum(metal - 2, 1), 0).astype(np.int8)

    return {
        k: _draw(bg, lv[k], ORES[k]["color"], f'{ORES[k]["title"]} — {title}')
        for k in ORES
    }