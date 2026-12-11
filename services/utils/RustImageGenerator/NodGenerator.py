import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import binary_dilation, gaussian_filter

from services.constants import (
    ICON_DIRS,
    LEVELS,
    BAND_ALPHA,
    BAND_EDGES,
    ORES,
    BG,
    FONT_BOLD,
    FONT_REG,
)
from services.constants import PROJECT_ROOT

_FONT_DIRS = [
    PROJECT_ROOT / "assets" / "fonts",
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/dejavu"),
    Path("C:/Windows/Fonts"),
]


def get_font(names, size):
    wanted = [n.lower() for n in names]
    for folder in _FONT_DIRS:
        if not folder.exists():
            continue
        files = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
        for n in wanted:
            p = files.get(n)
            if p:
                try:
                    return ImageFont.truetype(str(p), size)
                except OSError:
                    pass
    print("шрифт не найден:", names)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()

def find_icon(key):
    name = f"{key}_icon.png"
    for folder in ICON_DIRS:
        p = folder / name
        if p.exists():
            return p
    return None


def shades(color):
    c = np.array(color, dtype=np.float32)
    return [tuple(int(v) for v in c * (0.35 + 0.65 * i / (LEVELS - 1)))
            for i in range(LEVELS)]


def load_grid(data, key):
    arr = np.array(data[key], dtype=np.float32)
    n = int(round(len(arr) ** 0.5))
    if n * n != len(arr):
        raise ValueError(f"{key}: длина {len(arr)} не квадрат")
    return arr.reshape(n, n)


def make_bands(grid, size, blur=1.2, flip_y=True):
    if flip_y:
        grid = grid[::-1]
    g = gaussian_filter(grid, sigma=blur)
    pos = g[g > 0]
    hi = np.percentile(pos, 99) if pos.size else 1.0
    g = np.clip(g / hi, 0, 1)

    work = min(size, 1024)
    img = Image.fromarray(g.astype(np.float32)).resize((work, work), Image.BICUBIC)
    g = gaussian_filter(np.clip(np.asarray(img), 0, 1), sigma=work / 120)
    g = np.asarray(
        Image.fromarray(g.astype(np.float32)).resize((size, size), Image.BICUBIC)
    )

    bands = np.zeros(g.shape, dtype=np.int32)
    for i, e in enumerate(BAND_EDGES):
        bands[g >= e] = i + 1
    return bands


def draw_zones(base, bands, color):
    cols = shades(color)
    h, w = bands.shape
    layer = np.zeros((h, w, 4), dtype=np.uint8)
    for i in range(1, LEVELS + 1):
        m = bands == i
        layer[m, :3] = cols[i - 1]
        layer[m, 3] = int(255 * BAND_ALPHA[i - 1])

    edge = np.zeros(bands.shape, dtype=bool)
    edge[:-1, :] |= bands[:-1, :] != bands[1:, :]
    edge[:, :-1] |= bands[:, :-1] != bands[:, 1:]
    thick = max(1, h // 1500)
    if thick > 1:
        edge = binary_dilation(edge, iterations=thick - 1)
    layer[edge] = (10, 10, 10, 200)
    return Image.alpha_composite(base.convert("RGBA"), Image.fromarray(layer))


def rounded_mask(size, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1), radius, fill=255)
    return m


def frame(map_img, key, server_name):
    info = ORES[key]
    s = map_img.size[0] / 1080
    pad = int(28 * s)
    head = int(120 * s)
    W = map_img.size[0] + pad * 2
    H = head + map_img.size[1] + pad
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)

    border = int(8 * s)
    r = int(30 * s)
    box = (pad - border, head - border,
           pad + map_img.size[0] + border, head + map_img.size[1] + border)
    d.rounded_rectangle(box, r + border, fill=(8, 8, 8))
    canvas.paste(map_img.convert("RGB"), (pad, head),
                 rounded_mask(map_img.size, r))

    x = pad
    icon_path = find_icon(key)
    if icon_path:
        ic = Image.open(icon_path).convert("RGBA")
        ih = int(100 * s)
        ic = ic.resize((int(ic.size[0] * ih / ic.size[1]), ih), Image.LANCZOS)
        canvas.paste(ic, (x, int(8 * s)), ic)
        x += ic.size[0] + int(18 * s)
    else:
        print(f"нет иконки: {key}_icon.png, искали в:",
              [str(p) for p in ICON_DIRS])

    d.text((x, int(4 * s)), info["title"],
           font=get_font(FONT_BOLD, int(62 * s)), fill=(245, 245, 245))
    d.text((x, int(76 * s)), server_name,
           font=get_font(FONT_REG, int(28 * s)), fill=(225, 225, 225))

    sq = int(52 * s)
    gap = int(10 * s)
    total = LEVELS * sq + (LEVELS - 1) * gap
    lx = W - pad - total
    ly = int(34 * s)
    small = get_font(FONT_REG, int(20 * s))
    d.text((lx, int(2 * s)), "Шанс спавна", font=small, fill=(210, 210, 210))
    for i, c in enumerate(shades(info["color"])):
        x0 = lx + i * (sq + gap)
        d.rounded_rectangle((x0, ly, x0 + sq, ly + int(32 * s)),
                            int(8 * s), fill=c)
    d.text((lx, ly + int(38 * s)), "ниже", font=small, fill=(210, 210, 210))
    wv = d.textlength("выше", font=small)
    d.text((lx + total - wv, ly + int(38 * s)), "выше",
           font=small, fill=(210, 210, 210))
    return canvas


def render_ore_images(nodes_path, base_image_path, out_dir,
                      server_name="", flip_y=True):
    data = json.loads(Path(nodes_path).read_text(encoding="utf-8"))
    base = Image.open(base_image_path).convert("RGBA")
    size = base.size[0]
    if base.size[0] != base.size[1]:
        print("внимание: картинка карты не квадратная", base.size)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    result = {}
    for key, info in ORES.items():
        grid = load_grid(data, key)
        bands = make_bands(grid, size, flip_y=flip_y)
        if bands.shape != (base.size[1], base.size[0]):
            bands = np.array(
                Image.fromarray(bands.astype(np.uint8)).resize(
                    base.size, Image.NEAREST)
            )
        img = draw_zones(base, bands, info["color"])
        final = frame(img, key, server_name)
        path = out_dir / f"{key}.png"
        final.save(path)
        result[key] = path
    return result