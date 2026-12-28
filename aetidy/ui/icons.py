"""Canvas 线条 / 面形图标。只使用调用方传入的颜色，不持有任何主题字面量。"""

from __future__ import annotations

import math


def _pairs(points):
    flat = []
    for x, y in points:
        flat.extend((x, y))
    return flat


def draw_icon(canvas, name, cx, cy, size, color, *, width=None, tags=()):
    """以 (cx, cy) 为中心画一个 size 大小的图标，返回创建的 item id 列表。"""
    s = size / 2.0
    w = width if width is not None else max(1.4, size * 0.095)
    t = tuple(tags)
    out = []

    def line(points, *, closed=False, fill="", smooth=False, cap="round", width=None):
        points = list(points)
        if closed and points:
            points.append(points[0])
        out.append(canvas.create_line(
            _pairs(points), fill=color, width=w if width is None else width,
            capstyle=cap, joinstyle="round", smooth=smooth, tags=t,
        ))

    def oval(x0, y0, x1, y1, *, fill=""):
        out.append(canvas.create_oval(cx + x0, cy + y0, cx + x1, cy + y1,
                                      outline=color, width=w, fill=fill, tags=t))

    def poly(points, *, fill=""):
        out.append(canvas.create_polygon(_pairs([(cx + x, cy + y) for x, y in points]),
                                         fill=fill, outline=color, width=w, tags=t))

    if name == "plus":
        line([(cx - s, cy), (cx + s, cy)])
        line([(cx, cy - s), (cx, cy + s)])
    elif name == "minus":
        line([(cx - s, cy), (cx + s, cy)])
    elif name == "close":
        line([(cx - 0.75 * s, cy - 0.75 * s), (cx + 0.75 * s, cy + 0.75 * s)])
        line([(cx + 0.75 * s, cy - 0.75 * s), (cx - 0.75 * s, cy + 0.75 * s)])
    elif name == "maximize":
        out.append(canvas.create_rectangle(cx - 0.72 * s, cy - 0.72 * s,
                                           cx + 0.72 * s, cy + 0.72 * s,
                                           outline=color, width=w, tags=t))
    elif name == "restore":
        out.append(canvas.create_rectangle(cx - 0.86 * s, cy - 0.3 * s,
                                           cx + 0.3 * s, cy + 0.86 * s,
                                           outline=color, width=w, tags=t))
        line([(cx - 0.3 * s, cy - 0.86 * s), (cx + 0.86 * s, cy - 0.86 * s),
              (cx + 0.86 * s, cy + 0.3 * s)])
    elif name == "search":
        oval(-0.92 * s, -0.92 * s, 0.3 * s, 0.3 * s)
        line([(cx + 0.18 * s, cy + 0.18 * s), (cx + 0.9 * s, cy + 0.9 * s)])
    elif name == "refresh":
        out.append(canvas.create_arc(cx - 0.86 * s, cy - 0.86 * s, cx + 0.86 * s, cy + 0.86 * s,
                                     start=35, extent=292, style="arc", outline=color,
                                     width=w, tags=t))
        ex = cx + 0.86 * s * math.cos(math.radians(-33))
        ey = cy + 0.86 * s * math.sin(math.radians(33))
        out.append(canvas.create_polygon(ex + 0.12 * s, ey - 0.48 * s,
                                         ex - 0.42 * s, ey - 0.12 * s,
                                         ex + 0.2 * s, ey + 0.3 * s,
                                         fill=color, outline=color, width=1, tags=t))
    elif name == "folder":
        pts = [(-s, -0.62 * s), (-0.28 * s, -0.62 * s), (0.02 * s, -0.26 * s),
               (s, -0.26 * s), (s, 0.68 * s), (-s, 0.68 * s)]
        line([(cx + x, cy + y) for x, y in pts], closed=True)
    elif name == "film":
        r = 0.78 * s
        out.append(canvas.create_rectangle(cx - s, cy - r, cx + s, cy + r,
                                           outline=color, width=w, tags=t))
        for x in (-0.55 * s, 0.55 * s):
            line([(cx + x, cy - r), (cx + x, cy + r)], width=w * 0.7)
        out.append(canvas.create_polygon(cx - 0.22 * s, cy - 0.38 * s,
                                         cx - 0.22 * s, cy + 0.38 * s,
                                         cx + 0.42 * s, cy,
                                         fill=color, outline=color, width=1, tags=t))
    elif name == "play":
        out.append(canvas.create_polygon(cx - 0.55 * s, cy - 0.82 * s,
                                         cx - 0.55 * s, cy + 0.82 * s,
                                         cx + 0.85 * s, cy,
                                         fill=color, outline=color, width=1, tags=t))
    elif name == "shield":
        pts = [(0, -s), (0.84 * s, -0.62 * s), (0.78 * s, 0.18 * s),
               (0.45 * s, 0.68 * s), (0, s), (-0.45 * s, 0.68 * s),
               (-0.78 * s, 0.18 * s), (-0.84 * s, -0.62 * s)]
        line([(cx + x, cy + y) for x, y in pts], closed=True)
        line([(cx - 0.34 * s, cy), (cx - 0.04 * s, cy + 0.3 * s), (cx + 0.42 * s, cy - 0.24 * s)])
    elif name == "check":
        line([(cx - 0.82 * s, cy), (cx - 0.22 * s, cy + 0.58 * s), (cx + 0.9 * s, cy - 0.6 * s)])
    elif name == "warning":
        line([(cx, cy - 0.92 * s), (cx + 0.98 * s, cy + 0.78 * s),
              (cx - 0.98 * s, cy + 0.78 * s)], closed=True)
        line([(cx, cy - 0.34 * s), (cx, cy + 0.24 * s)])
        oval(-0.08 * s, 0.42 * s, 0.08 * s, 0.58 * s, fill=color)
    elif name == "info":
        oval(-0.92 * s, -0.92 * s, 0.92 * s, 0.92 * s)
        line([(cx, cy - 0.05 * s), (cx, cy + 0.52 * s)])
        oval(-0.1 * s, -0.62 * s, 0.1 * s, -0.42 * s, fill=color)
    elif name == "clock":
        oval(-0.92 * s, -0.92 * s, 0.92 * s, 0.92 * s)
        line([(cx, cy - 0.52 * s), (cx, cy), (cx + 0.4 * s, cy + 0.24 * s)])
    elif name == "chart":
        line([(cx - 0.86 * s, cy + 0.72 * s), (cx + 0.92 * s, cy + 0.72 * s)])
        for i, h in enumerate((0.36, 0.82, 1.16, 0.62)):
            x = cx + (-0.56 + i * 0.38) * s
            line([(x, cy + 0.4 * s), (x, cy + (0.4 - h) * s)])
    elif name == "layers":
        for dy in (-0.55 * s, 0, 0.55 * s):
            line([(cx - s, cy + dy), (cx, cy + dy - 0.44 * s),
                  (cx + s, cy + dy), (cx, cy + dy + 0.44 * s)], closed=True)
    elif name == "grid":
        gap = 0.16 * s
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x = cx + dx * 0.62 * s
                y = cy + dy * 0.62 * s
                out.append(canvas.create_rectangle(x - 0.22 * s, y - 0.22 * s,
                                                   x + 0.22 * s, y + 0.22 * s,
                                                   outline=color, width=w * 0.8, tags=t))
    elif name == "image":
        out.append(canvas.create_rectangle(cx - 0.92 * s, cy - 0.8 * s, cx + 0.92 * s, cy + 0.8 * s,
                                           outline=color, width=w, tags=t))
        oval(0.28 * s, -0.48 * s, 0.58 * s, -0.18 * s, fill=color)
        line([(cx - 0.76 * s, cy + 0.56 * s), (cx - 0.16 * s, cy - 0.12 * s),
              (cx + 0.2 * s, cy + 0.24 * s), (cx + 0.5 * s, cy - 0.02 * s),
              (cx + 0.8 * s, cy + 0.48 * s)])
    elif name == "wave":
        pts = [(-s, 0.1 * s), (-0.68 * s, -0.55 * s), (-0.4 * s, 0.65 * s),
               (-0.1 * s, -0.9 * s), (0.2 * s, 0.9 * s), (0.48 * s, -0.48 * s),
               (0.72 * s, 0.32 * s), (s, -0.06 * s)]
        line([(cx + x, cy + y) for x, y in pts])
    elif name == "sparkle":
        pts = [(0, -s), (0.22 * s, -0.22 * s), (s, 0), (0.22 * s, 0.22 * s),
               (0, s), (-0.22 * s, 0.22 * s), (-s, 0), (-0.22 * s, -0.22 * s)]
        out.append(canvas.create_polygon(_pairs([(cx + x, cy + y) for x, y in pts]),
                                         fill=color, outline=color, width=1, tags=t))
        out.append(canvas.create_polygon(_pairs([(cx + 0.64 * s, cy - 0.66 * s),
                                                 (cx + 0.72 * s, cy - 0.44 * s),
                                                 (cx + 0.94 * s, cy - 0.36 * s),
                                                 (cx + 0.72 * s, cy - 0.28 * s),
                                                 (cx + 0.64 * s, cy - 0.06 * s),
                                                 (cx + 0.56 * s, cy - 0.28 * s),
                                                 (cx + 0.34 * s, cy - 0.36 * s),
                                                 (cx + 0.56 * s, cy - 0.44 * s)]),
                                           fill=color, outline="", tags=t))
    elif name == "gear":
        oval(-0.38 * s, -0.38 * s, 0.38 * s, 0.38 * s)
        oval(-0.13 * s, -0.13 * s, 0.13 * s, 0.13 * s)
        for i in range(8):
            a = i * math.pi / 4
            line([(cx + 0.55 * s * math.cos(a), cy + 0.55 * s * math.sin(a)),
                  (cx + 0.92 * s * math.cos(a), cy + 0.92 * s * math.sin(a))])
    elif name == "arrow_right":
        line([(cx - 0.85 * s, cy), (cx + 0.8 * s, cy)])
        line([(cx + 0.28 * s, cy - 0.52 * s), (cx + 0.82 * s, cy), (cx + 0.28 * s, cy + 0.52 * s)])
    elif name == "arrow_left":
        line([(cx + 0.85 * s, cy), (cx - 0.8 * s, cy)])
        line([(cx - 0.28 * s, cy - 0.52 * s), (cx - 0.82 * s, cy), (cx - 0.28 * s, cy + 0.52 * s)])
    elif name == "chevron_right":
        line([(cx - 0.34 * s, cy - 0.7 * s), (cx + 0.34 * s, cy), (cx - 0.34 * s, cy + 0.7 * s)])
    elif name == "chevron_left":
        line([(cx + 0.34 * s, cy - 0.7 * s), (cx - 0.34 * s, cy), (cx + 0.34 * s, cy + 0.7 * s)])
    elif name == "drive":
        out.append(canvas.create_rectangle(cx - s, cy - 0.68 * s, cx + s, cy + 0.68 * s,
                                           outline=color, width=w, tags=t))
        line([(cx - 0.62 * s, cy + 0.3 * s), (cx + 0.1 * s, cy + 0.3 * s)])
        oval(0.42 * s, 0.18 * s, 0.64 * s, 0.4 * s, fill=color)
    elif name == "clock_arrow":
        out.append(canvas.create_arc(cx - 0.86 * s, cy - 0.86 * s, cx + 0.86 * s, cy + 0.86 * s,
                                     start=80, extent=300, style="arc", outline=color,
                                     width=w, tags=t))
        line([(cx, cy - 0.4 * s), (cx, cy), (cx + 0.34 * s, cy + 0.22 * s)])
    else:
        oval(-0.7 * s, -0.7 * s, 0.7 * s, 0.7 * s)
    return out
