"""Small dependency-light plots for audit and evaluation reports."""
import numpy as np
from PIL import Image, ImageDraw


def plot(path, title, x_label, y_label, x, series, *, line=False):
    colors = ["#156b7a", "#be5834", "#7269a8", "#657f37"]
    width, height = 900, 540
    image = Image.new("RGB", (width, height), "#f8fafc")
    draw = ImageDraw.Draw(image)
    left, right, top, bottom = 85, 870, 100, 455
    x = np.asarray(x, dtype=float)
    ys = [np.asarray(y, dtype=float) for y in series.values()]
    ymin, ymax = np.nanmin(np.concatenate(ys)), np.nanmax(np.concatenate(ys))
    xmin, xmax = np.nanmin(x), np.nanmax(x)
    dx, dy = xmax - xmin or 1, ymax - ymin or 1
    draw.text((left, 25), title, fill="#142437", font_size=23)
    draw.text((left, 62), y_label, fill="#142437", font_size=15)
    draw.text((left, 500), x_label, fill="#142437", font_size=15)
    for ratio in np.linspace(0, 1, 6):
        xx, yy = left + ratio * (right - left), bottom - ratio * (bottom - top)
        draw.line((left, yy, right, yy), fill="#d8e2eb")
        draw.text((12, yy - 7), f"{ymin + dy * ratio:.4g}", fill="#253c51", font_size=13)
        draw.text((xx - 12, bottom + 10), f"{xmin + dx * ratio:.4g}", fill="#253c51", font_size=13)
    for idx, (name, y) in enumerate(zip(series, ys, strict=True)):
        color = colors[idx % len(colors)]
        draw.text((240 + 145 * idx, 65), name, fill=color, font_size=13)
        xx = left + (x - xmin) / dx * (right - left)
        yy = bottom - (y - ymin) / dy * (bottom - top)
        valid = np.isfinite(xx) & np.isfinite(yy)
        if line:
            edges = np.flatnonzero(np.diff(np.r_[False, valid, False]))
            for start, stop in edges.reshape(-1, 2):
                draw.line(list(zip(xx[start:stop], yy[start:stop])), fill=color, width=2)
        else:
            for a, b in zip(xx[valid], yy[valid]):
                draw.ellipse((a - 1, b - 1, a + 1, b + 1), fill=color)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
