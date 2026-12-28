"""Canvas 绘制基元与通用控件。本模块只读 theme 令牌，不写死任何颜色 / 字体。"""

from __future__ import annotations

from tkinter import font as tkfont

from . import theme as T
from .icons import draw_icon


def _rgb(color):
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def mix(color_a, color_b, ratio):
    """在 color_a 与 color_b 之间线性插值；ratio=0 取 a，1 取 b。"""
    ratio = max(0.0, min(1.0, float(ratio)))
    ar, ag, ab = _rgb(color_a)
    br, bg, bb = _rgb(color_b)
    return "#%02x%02x%02x" % (
        round(ar + (br - ar) * ratio),
        round(ag + (bg - ag) * ratio),
        round(ab + (bb - ab) * ratio),
    )


def round_rect(canvas, x1, y1, x2, y2, radius, **kwargs):
    """圆角矩形（平滑多边形）。坐标按左上 / 右下顺序也可自动纠正。"""
    x1, x2 = sorted((x1, x2))
    y1, y2 = sorted((y1, y2))
    r = max(0.0, min(float(radius), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    if r <= 0.5:
        return canvas.create_rectangle(x1, y1, x2, y2, **kwargs)
    points = (
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    )
    kwargs.setdefault("smooth", True)
    kwargs.setdefault("splinesteps", 24)
    return canvas.create_polygon(points, **kwargs)


def gradient_rect(canvas, x1, y1, x2, y2, radius, color_top, color_bottom, *,
                  steps=24, outline="", width=1, tags=()):
    """圆角垂直渐变块。底层取中值色，内部以水平细线叠出上下渐变。"""
    x1, x2 = sorted((x1, x2))
    y1, y2 = sorted((y1, y2))
    t = tuple(tags)
    base = round_rect(canvas, x1, y1, x2, y2, radius,
                      fill=mix(color_top, color_bottom, 0.5), outline=outline, width=width, tags=t)
    height = max(1.0, y2 - y1)
    count = max(1, min(int(steps), int(height)))
    row_h = height / count
    for i in range(count):
        ratio = i / (count - 1) if count > 1 else 0.0
        y = y1 + (i + 0.5) * row_h
        canvas.create_line(x1 + radius - 1, y, x2 - radius + 1, y,
                           fill=mix(color_top, color_bottom, ratio),
                           width=row_h + 1.2, tags=t)
    return base


def gradient_oval(canvas, cx, cy, radius, color_outer, color_inner, *,
                  inset=0.0, steps=18, outline="", width=1, tags=()):
    """同心椭圆渐变；inset>0 时高光偏向左上，形成徽章光感。"""
    t = tuple(tags)
    base = canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                              fill=color_outer, outline=outline, width=width, tags=t)
    for i in range(steps):
        ratio = (i + 1) / steps
        r = radius * (1 - 0.78 * ratio)
        offset = -inset * radius * ratio
        canvas.create_oval(cx + offset - r, cy + offset - r, cx + offset + r, cy + offset + r,
                           fill=mix(color_inner, color_outer, ratio), outline="", tags=t)
    return base


def draw_text(canvas, x, y, text, font, fill, *, anchor="nw", width=None, tags=(),
              justify=None):
    options = {"text": text, "font": font, "fill": fill, "anchor": anchor, "tags": tuple(tags)}
    if width is not None:
        options["width"] = width
    if justify is not None:
        options["justify"] = justify
    return canvas.create_text(x, y, **options)


def fit_text(canvas, text, font, max_width):
    """单行截断，超宽时末尾加省略号。"""
    text = str(text)
    if max_width <= 0:
        return ""
    meter = tkfont.Font(root=canvas, font=font)
    if meter.measure(text) <= max_width:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if meter.measure(text[:mid].rstrip() + "…") <= max_width:
            low = mid
        else:
            high = mid - 1
    if low <= 0:
        return "…" if meter.measure("…") <= max_width else ""
    return text[:low].rstrip() + "…"


def fit_path(canvas, text, font, max_width):
    """路径截断保留尾部（文件名 / 最近目录），前面用省略号。"""
    text = str(text)
    if max_width <= 0:
        return ""
    meter = tkfont.Font(root=canvas, font=font)
    if meter.measure(text) <= max_width:
        return text
    low, high = 1, len(text)
    while low < high:
        mid = (low + high) // 2
        if meter.measure("…" + text[mid:]) <= max_width:
            high = mid
        else:
            low = mid + 1
    candidate = "…" + text[low:]
    return candidate if meter.measure(candidate) <= max_width else ""


def format_count(value):
    return f"{int(value):,}"


def format_duration(seconds):
    if seconds is None:
        return "—"
    try:
        total = max(0, int(round(float(seconds))))
    except (TypeError, ValueError):
        return "—"
    minutes, sec = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{sec:02d}"
    return f"{minutes:02d}:{sec:02d}"


_BUTTON_STYLES = {
    "light": (T.WHITE_BG, T.WHITE_BG_HOVER, T.WHITE_BORDER, T.WHITE_TEXT),
    "primary": (T.ACCENT, T.ACCENT_HOVER, T.ACCENT, T.TEXT_ON_ACCENT),
    "dark": (T.DARK_BUTTON_BG, T.DARK_BUTTON_HOVER, T.DARK_BUTTON_BORDER, T.DARK_BUTTON_TEXT),
    "quiet": (T.CARD_INSET, T.CARD_INSET_ACTIVE, T.CARD_INSET_BORDER, T.TEXT_SOFT),
}


def draw_button(canvas, x, y, width, height, text, *, kind="light", tag=None,
                font=None, command=None, radius=None):
    """胶囊 / 圆角按钮；返回 tag。tag 同时绑定背景与文字，整块可点。"""
    if tag is None:
        raise ValueError("draw_button 需要显式 tag，便于悬停与点击绑定")
    normal, hover, border, foreground = _BUTTON_STYLES[kind]
    r = T.BUTTON_H if radius is None else radius
    bg_tag = tag + "__bg"
    round_rect(canvas, x, y, x + width, y + height, r, fill=normal, outline=border, width=1,
               tags=(tag, bg_tag))
    draw_text(canvas, x + width / 2.0, y + height / 2.0 - 0.5, text,
              font or T.FONT_BUTTON, foreground, anchor="center", tags=(tag,))
    canvas.tag_bind(tag, "<Enter>", lambda _e: (canvas.configure(cursor="hand2"),
                                               canvas.itemconfigure(bg_tag, fill=hover)))
    canvas.tag_bind(tag, "<Leave>", lambda _e: (canvas.configure(cursor=""),
                                               canvas.itemconfigure(bg_tag, fill=normal)))
    if command is not None:
        canvas.tag_bind(tag, "<Button-1>", lambda _e, cb=command: cb())
    return tag


def bind_click(canvas, tag, command, *, cursor="hand2", hover_tag=None, hover_fill=None,
               normal_fill=None):
    """为任意已有 item / tag 绑定点击；可选悬停换底色。"""
    canvas.tag_bind(tag, "<Button-1>", lambda _e, cb=command: cb())
    if cursor:
        canvas.tag_bind(tag, "<Enter>", lambda _e: canvas.configure(cursor=cursor))
        canvas.tag_bind(tag, "<Leave>", lambda _e: canvas.configure(cursor=""))
    if hover_tag is not None and hover_fill is not None and normal_fill is not None:
        canvas.tag_bind(tag, "<Enter>", lambda _e: canvas.itemconfigure(hover_tag, fill=hover_fill))
        canvas.tag_bind(tag, "<Leave>", lambda _e: canvas.itemconfigure(hover_tag, fill=normal_fill))


def draw_chip(canvas, x, y, width, height, text, *, fill, foreground, outline="",
              font=None, radius=None, tags=()):
    r = height / 2.0 if radius is None else radius
    round_rect(canvas, x, y, x + width, y + height, r, fill=fill, outline=outline, width=1, tags=tags)
    draw_text(canvas, x + width / 2.0, y + height / 2.0 - 0.5, text, font or T.FONT_CHIP,
              foreground, anchor="center", tags=tags)


def draw_icon_badge(canvas, cx, cy, box, icon_name, *, fill, color, icon_size=None, radius=None,
                    tags=()):
    """圆角小方底 + 居中线条图标（参考稿的卡片图标盒）。"""
    r = T.RADIUS_SM if radius is None else radius
    round_rect(canvas, cx - box / 2, cy - box / 2, cx + box / 2, cy + box / 2, r,
               fill=fill, outline="", tags=tags)
    ids = draw_icon(canvas, icon_name, cx, cy, icon_size or box * 0.52, color, tags=tags)
    return ids


def draw_tile(canvas, x, y, size, index, *, name="", label="", radius=T.RADIUS_TILE,
              tags=(), meta="", emblem=False, highlight=False):
    """渐变小工程瓦：取 PROJECT_GRADIENTS 循环配色，可叠首字或短标签。"""
    top, bottom = T.PROJECT_GRADIENTS[int(index) % len(T.PROJECT_GRADIENTS)]
    gradient_rect(canvas, x, y, x + size, y + size, radius, top, bottom, steps=18,
                  outline=T.TILE_HIGHLIGHT if highlight else "", width=2 if highlight else 1, tags=tags)
    if emblem:
        gradient_oval(canvas, x + size * 0.24, y + size * 0.25, size * 0.3, T.TILE_HIGHLIGHT,
                      mix(top, T.TILE_HIGHLIGHT, 0.45), steps=5, tags=tags)
    initial = (name or label or "?").strip()[:1].upper() or "?"
    if size >= 30:
        font = T.FONT_TILE_INITIAL if size >= 44 else (T.FONT_BUTTON_SM if size >= 30 else T.FONT_MICRO)
        draw_text(canvas, x + size / 2.0, y + size / 2.0 - 0.5, initial, font, T.TEXT_ON_ACCENT,
                  anchor="center", tags=tags)
    return top, bottom


def draw_format_tile(canvas, x, y, size, index, label, *, tags=()):
    _label, top, bottom = T.FORMAT_TILES[int(index) % len(T.FORMAT_TILES)]
    round_rect(canvas, x, y, x + size, y + size, T.RADIUS_SM, fill=top, outline="", tags=tags)
    # 双层色块叠出轻微渐变：上半亮、下半深，字标保持清晰。
    round_rect(canvas, x + 1, y + size * 0.52, x + size - 1, y + size - 1, T.RADIUS_SM - 1,
               fill=bottom, outline="", tags=tags)
    draw_text(canvas, x + size / 2.0, y + size / 2.0 - 0.5, label,
              T.FONT_TILE_EMBLEM if len(label) <= 3 else T.FONT_TILE_NAME,
              T.TEXT_ON_ACCENT, anchor="center", tags=tags)


def project_tile(canvas, x, y, width, height, index, title, *, tags=(), radius=None,
                 initial=True, show_title=True, highlight=False, meta=""):
    """工程渐变缩略块：底色渐变 + 左上大首字 + 底部深色名称签。可整块点击。"""
    t = tuple(tags)
    r = T.RADIUS_TILE if radius is None else radius
    top, bottom = T.PROJECT_GRADIENTS[int(index) % len(T.PROJECT_GRADIENTS)]
    gradient_rect(canvas, x, y, x + width, y + height, r, top, bottom, steps=18, tags=t)
    if highlight:
        round_rect(canvas, x, y, x + width, y + height, r, fill="", outline=T.ACCENT_BRIGHT,
                   width=2, tags=t)
    if initial:
        letter = (title or "?").strip()[:1].upper() or "?"
        big_size = min(width, height)
        if show_title:
            # 首字放右上，不抢底部名称签。
            gradient_oval(canvas, x + width - big_size * 0.2, y + big_size * 0.22,
                          big_size * 0.22, mix(top, T.TILE_HIGHLIGHT, 0.42),
                          mix(bottom, T.TILE_HIGHLIGHT, 0.18), steps=4, tags=t)
            draw_text(canvas, x + width - big_size * 0.2, y + big_size * 0.22 - 0.5,
                      letter, T.FONT_TILE_NAME if big_size < 56 else T.FONT_SMALL_BOLD,
                      T.TEXT_ON_ACCENT, anchor="center", tags=t)
        else:
            draw_text(canvas, x + width / 2.0, y + height / 2.0 - 0.5, letter,
                      T.FONT_TILE_INITIAL if big_size >= 44 else T.FONT_SMALL_BOLD,
                      T.TEXT_ON_ACCENT, anchor="center", tags=t)
    if show_title:
        label = fit_text(canvas, title, T.FONT_TILE_NAME, max(0, width - 20))
        if label:
            meter = tkfont.Font(root=canvas, font=T.FONT_TILE_NAME)
            pill_w = min(width - 16, meter.measure(label) + 14)
            pill_x = x + 8
            pill_y = y + height - 25
            round_rect(canvas, pill_x, pill_y, pill_x + pill_w, pill_y + 18, T.RADIUS_XS,
                       fill=T.DARK_BUTTON_BG, outline="", tags=t)
            draw_text(canvas, pill_x + pill_w / 2.0, pill_y + 8.5, label,
                      T.FONT_TILE_NAME, T.TEXT_PRIMARY, anchor="center", tags=t)
    if meta:
        label = fit_text(canvas, meta, T.FONT_TILE_META, max(0, width - 20))
        if label:
            draw_text(canvas, x + width - 8, y + height - 8, label, T.FONT_TILE_META,
                      T.TEXT_ON_ACCENT, anchor="se", tags=t)
    return top, bottom
