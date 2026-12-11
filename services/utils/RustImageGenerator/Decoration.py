import io
import sys
from datetime import datetime

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from services.constants import (
    BG,
    ORES,
    BOLD,
    REG,
    TEXT,
    MUTED,
    LEVELS,
    BRIGHT,
    LINE,
)


def _font(paths, size):
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def decorate(buf, ore_key, server_name, subtitle="", world_size=None):
    map_img = Image.open(buf).convert("RGB")
    W, H = map_img.size
    world = world_size or W
    s = max(W / 1500, 0.6)

    pad = int(40 * s)
    head = int(170 * s)
    foot = int(70 * s)
    CW, CH = W + 2 * pad, H + head + foot
    r = int(18 * s)

    canvas = Image.new("RGB", (CW, CH), BG)
    d = ImageDraw.Draw(canvas)
    ore = ORES[ore_key]
    col = ore["color"]

    f_title = _font(BOLD, int(64 * s))
    f_sub = _font(REG, int(28 * s))
    f_small = _font(REG, int(22 * s))

    bar_w = max(4, int(10 * s))
    d.rounded_rectangle((pad, int(24 * s), pad + bar_w, head - int(30 * s)),
                        radius=bar_w // 2, fill=col)
    x0 = pad + bar_w + int(22 * s)
    d.text((x0, int(18 * s)), ore["title"], font=f_title, fill=TEXT)
    d.text((x0, int(100 * s)), server_name, font=f_sub, fill=MUTED)
    if subtitle:
        d.text((x0, int(136 * s)), subtitle, font=f_small, fill=MUTED)

    sw, gap = int(44 * s), int(8 * s)
    lw = LEVELS * sw + (LEVELS - 1) * gap
    lx = CW - pad - lw
    d.text((lx, int(28 * s)), "Шанс спавна", font=f_small, fill=MUTED)
    ly = int(66 * s)
    for k in range(LEVELS):
        c = tuple(int(min(255, v * BRIGHT[k])) for v in col)
        x = lx + k * (sw + gap)
        d.rounded_rectangle((x, ly, x + sw, ly + sw), radius=int(8 * s),
                            fill=c, outline=(0, 0, 0))
    d.text((lx, ly + sw + int(8 * s)), "ниже", font=f_small, fill=MUTED)
    t = "выше"
    tw = d.textlength(t, font=f_small)
    d.text((lx + lw - tw, ly + sw + int(8 * s)), t, font=f_small, fill=MUTED)

    shadow = Image.new("L", (CW, CH), 0)
    ImageDraw.Draw(shadow).rounded_rectangle(
        (pad, head, pad + W, head + H), radius=r, fill=170)
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(18 * s)))
    canvas.paste((0, 0, 0), (0, int(8 * s)), shadow)

    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=255)
    canvas.paste(map_img, (pad, head), mask)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((pad, head, pad + W - 1, head + H - 1), radius=r,
                        outline=LINE, width=max(1, int(2 * s)))

    cx, cy = pad + W - int(70 * s), head + int(95 * s)
    a = int(30 * s)
    d.polygon([(cx, cy - a), (cx - int(14 * s), cy + int(16 * s)),
               (cx, cy + int(6 * s)), (cx + int(14 * s), cy + int(16 * s))],
              fill=(245, 245, 245), outline=(0, 0, 0))
    f_n = _font(BOLD, int(30 * s))
    d.text((cx, cy - a - int(24 * s)), "N", font=f_n, fill=(255, 255, 255),
           anchor="mm", stroke_width=max(2, int(3 * s)), stroke_fill=(0, 0, 0))

    bar_m = 500 if world >= 3000 else 250
    bar_px = int(bar_m * W / world)
    bx = pad + int(30 * s)
    by = head + H - int(46 * s)
    bh = int(10 * s)
    half = bar_px // 2
    d.rectangle((bx - 3, by - 3, bx + bar_px + 3, by + bh + 3), fill=(0, 0, 0))
    d.rectangle((bx, by, bx + half, by + bh), fill=(255, 255, 255))
    d.rectangle((bx + half, by, bx + bar_px, by + bh), fill=(40, 40, 40))
    d.text((bx, by - int(8 * s)), f"{bar_m} м", font=f_small, fill=(255, 255, 255),
           anchor="ls", stroke_width=max(2, int(3 * s)), stroke_fill=(0, 0, 0))

    fy = head + H + int(22 * s)
    d.text((pad, fy), "Расчёт по правилам спавна Rust · данные из .map",
           font=f_small, fill=MUTED)
    stamp = datetime.now().strftime("%d.%m.%Y")
    tw = d.textlength(stamp, font=f_small)
    d.text((CW - pad - tw, fy), stamp, font=f_small, fill=MUTED)

    out = io.BytesIO()
    canvas.save(out, "PNG")
    out.seek(0)
    return out


if __name__ == "__main__":
    src = sys.argv[1]
    key = sys.argv[2] if len(sys.argv) > 2 else "stone"
    with open(src, "rb") as fh:
        res = decorate(io.BytesIO(fh.read()), key, "Тестовый сервер", "Размер 4000 · тест")
    with open("test_decorated.png", "wb") as fh:
        fh.write(res.read())
    print("OK: test_decorated.png")