"""工程详情：一个工程的真实概要、统计与可滚动的合成 / 素材引用双面板。"""

from __future__ import annotations

from pathlib import Path
from tkinter import font as tkfont

from ..core.fsutil import human_size
from . import theme as T
from . import widgets as W


def _format_duration(seconds):
    if seconds is None:
        return "时长未知"
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return "时长未知"
    if value < 0:
        return "时长未知"
    if value < 60:
        return f"{value:.1f} 秒"
    whole = int(value)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _format_fps(value):
    if value is None:
        return "帧率未知"
    try:
        fps = float(value)
    except (TypeError, ValueError):
        return "帧率未知"
    text = f"{fps:.2f}".rstrip("0").rstrip(".")
    return f"{text} fps"


def _format_resolution(width, height):
    if width and height:
        return f"{int(width)}×{int(height)}"
    return "分辨率未知"


def _draw_header(c, app, title):
    W.draw_button(c, T.MARGIN_X, T.PAGE_TOP + T.SPACE_3, T.PAGE_BACK_W, T.PAGE_BACK_H,
                  "← 工程库", kind="quiet", tag="detail_back", font=T.FONT_BUTTON_SM,
                  command=app.go_library)
    tx = T.MARGIN_X + T.PAGE_BACK_W + T.PAGE_HEADER_GAP
    W.draw_text(c, tx, T.PAGE_TOP + T.SPACE_2, title, T.FONT_PAGE_TITLE, T.TEXT_PRIMARY)


def _draw_missing(c, app, width, height):
    _draw_header(c, app, "工程详情")
    left, right = T.MARGIN_X, width - T.MARGIN_X
    top = T.PAGE_TOP + T.DETAIL_HERO_Y + T.SPACE_6
    bottom = height - T.BOTTOM_MARGIN
    W.round_rect(c, left, top, right, bottom, T.RADIUS_CARD, fill=T.CARD_BG,
                 outline=T.CARD_BORDER, width=1)
    cx, cy = width / 2, (top + bottom) / 2
    W.draw_icon(c, "info", cx, cy - T.SPACE_8, T.SPACE_8, T.ACCENT_BRIGHT)
    W.draw_text(c, cx, cy, "找不到这个工程", T.FONT_CARD_HEADLINE, T.TEXT_PRIMARY, anchor="center")
    W.draw_text(c, cx, cy + T.SPACE_8, "它可能已从工程库移除，请返回工程库重新选择。",
                T.FONT_SMALL, T.TEXT_SECONDARY, anchor="center")
    bw = T.PAGE_SEARCH_W / 2
    W.draw_button(c, cx - bw / 2, cy + T.SPACE_8 + T.SPACE_7, bw, T.BUTTON_H, "返回工程库",
                  kind="primary", tag="detail_missing_back", font=T.FONT_BUTTON, command=app.go_library)


def _draw_hero(c, project, width):
    y = T.PAGE_TOP + T.DETAIL_HERO_Y
    size = T.DETAIL_TILE
    x = T.MARGIN_X
    index = (int(project.get("id") or 1) - 1) % len(T.PROJECT_GRADIENTS)
    top_c, bottom_c = T.PROJECT_GRADIENTS[index]
    W.gradient_rect(c, x, y, x + size, y + size, T.RADIUS_TILE_LG, top_c, bottom_c, steps=20)
    W.draw_icon(c, "film", x + size / 2, y + size / 2, T.SPACE_6, T.TEXT_ON_ACCENT)
    right = width - T.MARGIN_X
    category = str(project.get("category") or "未分类")
    version = str(project.get("ae_version") or "版本未知")
    cat_w = T.PAGE_FILTER_W - T.SPACE_1
    chip_font = tkfont.Font(root=c, font=T.FONT_CHIP)
    ver_text = W.fit_text(c, version, T.FONT_CHIP, T.DETAIL_VERSION_MAX_W - 2 * T.SPACE_3)
    ver_w = min(T.DETAIL_VERSION_MAX_W, chip_font.measure(ver_text) + 2 * T.SPACE_3)
    cat_x = right - cat_w
    ver_x = cat_x - T.SPACE_3 - ver_w
    cy = y + size / 2
    W.draw_chip(c, ver_x, cy - T.LIST_CHIP_H / 2, ver_w, T.LIST_CHIP_H,
                ver_text, fill=T.CARD_INSET,
                foreground=T.TEXT_SECONDARY, outline=T.CARD_INSET_BORDER, font=T.FONT_CHIP)
    W.draw_chip(c, cat_x, cy - T.LIST_CHIP_H / 2, cat_w, T.LIST_CHIP_H,
                W.fit_text(c, category, T.FONT_CHIP, cat_w - T.SPACE_3), fill=T.SOFT_BLUE_TILE,
                foreground=T.ACCENT_BRIGHT, font=T.FONT_CHIP)
    tx = x + T.DETAIL_NAME_X
    max_text = ver_x - tx - T.SPACE_4
    name = str(project.get("name") or Path(str(project.get("path") or "")).stem or "未命名工程")
    W.draw_text(c, tx, y + T.SPACE_2, W.fit_text(c, name, T.FONT_PAGE_TITLE, max_text),
                T.FONT_PAGE_TITLE, T.TEXT_PRIMARY)
    path = str(project.get("path") or "（未记录路径）")
    W.draw_text(c, tx, y + T.SPACE_8 + T.SPACE_3, W.fit_path(c, path, T.FONT_SMALL, max_text),
                T.FONT_SMALL, T.TEXT_MUTED)


def _draw_stats(c, project, width):
    y = T.PAGE_TOP + T.DETAIL_HERO_Y + T.DETAIL_TILE + T.SPACE_5
    gap = T.DETAIL_STAT_GAP
    card_w = (width - 2 * T.MARGIN_X - 3 * gap) / 4
    comps = list(project.get("comps") or [])
    footages = list(project.get("footages") or [])
    missing = sum(1 for f in footages if not f.get("exists_flag"))
    items = (
        ("合成", W.format_count(len(comps)), "工程内合成", "film", T.SOFT_BLUE_TILE, T.ACCENT_BRIGHT,
         T.TEXT_MUTED),
        ("素材引用", W.format_count(len(footages)),
         f"{W.format_count(missing)} 个引用缺失" if missing else "引用素材均在位", "image",
         T.WARNING_TILE if missing else T.SUCCESS_TILE, T.WARNING if missing else T.SUCCESS,
         T.WARNING if missing else T.SUCCESS),
        ("图层总数", W.format_count(project.get("layer_count") or 0), "已解析图层", "layers",
         T.SOFT_VIOLET_TILE, T.ACCENT_BRIGHT, T.TEXT_MUTED),
        ("工程体积", human_size(int(project.get("size") or 0)), "工程文件占用", "drive",
         T.SOFT_GREEN_TILE, T.SUCCESS, T.TEXT_MUTED),
    )
    for i, (title, value, note, icon, tile, color, note_color) in enumerate(items):
        x = T.MARGIN_X + i * (card_w + gap)
        W.round_rect(c, x, y, x + card_w, y + T.DETAIL_STAT_H, T.RADIUS_CARD,
                     fill=T.CARD_BG, outline=T.CARD_BORDER, width=1)
        W.draw_text(c, x + T.CARD_PAD, y + T.SPACE_5, title, T.FONT_CARD_TITLE, T.TEXT_SECONDARY)
        max_w = card_w - 2 * T.CARD_PAD - T.CARD_ICON_BOX - T.SPACE_2
        W.draw_text(c, x + T.CARD_PAD, y + T.SPACE_8 + T.SPACE_3,
                    W.fit_text(c, value, T.FONT_NUM_BIG, max_w), T.FONT_NUM_BIG, T.TEXT_PRIMARY)
        W.draw_text(c, x + T.CARD_PAD, y + T.DETAIL_STAT_LABEL_Y,
                    W.fit_text(c, note, T.FONT_SMALL, card_w - 2 * T.CARD_PAD),
                    T.FONT_SMALL, note_color)
        W.draw_icon_badge(c, x + card_w - T.CARD_PAD - T.CARD_ICON_BOX / 2,
                          y + T.CARD_PAD + T.CARD_ICON_BOX / 2, T.CARD_ICON_BOX, icon,
                          fill=tile, color=color)


def _footage_icon(item):
    kind = str(item.get("kind") or "").lower()
    name = str(item.get("name") or item.get("resolved_path") or "").lower()
    probe = f"{kind} {name}"
    if any(word in probe for word in ("音频", "audio", ".wav", ".mp3", ".aac", ".flac")):
        return "wave"
    if any(word in probe for word in ("视频", "video", "movie", ".mp4", ".mov", ".avi", ".mkv")):
        return "film"
    return "image"


def _draw_comp_row(c, item, index, x, y, w):
    h = T.DETAIL_ROW_H
    W.round_rect(c, x, y, x + w, y + h, T.RADIUS_BUTTON, fill=T.CARD_INSET,
                 outline=T.CARD_INSET_BORDER, width=1)
    icon_box = T.DETAIL_ROW_ICON
    W.draw_icon_badge(c, x + T.SPACE_3 + icon_box / 2, y + h / 2, icon_box, "film",
                      fill=T.SOFT_BLUE_TILE, color=T.ACCENT_BRIGHT, icon_size=T.SPACE_4,
                      radius=T.RADIUS_SM)
    tx = x + T.SPACE_3 + icon_box + T.SPACE_3
    max_w = x + w - T.SPACE_3 - tx
    name = str(item.get("name") or "未命名合成")
    W.draw_text(c, tx, y + T.SPACE_2, W.fit_text(c, name, T.FONT_PROJECT_NAME_SM, max_w),
                T.FONT_PROJECT_NAME_SM, T.TEXT_SOFT)
    meta = " · ".join((_format_resolution(item.get("width"), item.get("height")),
                       _format_duration(item.get("duration")), _format_fps(item.get("frame_rate")),
                       f"{int(item.get('layer_count') or 0)} 层"))
    W.draw_text(c, tx, y + T.SPACE_7, W.fit_text(c, meta, T.FONT_SMALL, max_w),
                T.FONT_SMALL, T.TEXT_MUTED)


def _draw_footage_row(c, item, index, x, y, w):
    h = T.DETAIL_ROW_H
    missing = not bool(item.get("exists_flag"))
    W.round_rect(c, x, y, x + w, y + h, T.RADIUS_BUTTON, fill=T.CARD_INSET,
                 outline=T.CARD_INSET_BORDER, width=1)
    icon_box = T.DETAIL_ROW_ICON
    W.draw_icon_badge(c, x + T.SPACE_3 + icon_box / 2, y + h / 2, icon_box, _footage_icon(item),
                      fill=T.WARNING_TILE if missing else T.SOFT_BLUE_TILE,
                      color=T.WARNING if missing else T.SUCCESS, icon_size=T.SPACE_4,
                      radius=T.RADIUS_SM)
    tx = x + T.SPACE_3 + icon_box + T.SPACE_3
    chip_w = T.LIST_CHIP_W - T.SPACE_3
    chip_x = x + w - T.SPACE_3 - chip_w
    name_w = chip_x - tx - T.SPACE_2
    name = str(item.get("name") or Path(str(item.get("resolved_path") or item.get("source_path") or "")).name
               or "未命名素材")
    W.draw_text(c, tx, y + T.SPACE_2, W.fit_text(c, name, T.FONT_PROJECT_NAME_SM, name_w),
                T.FONT_PROJECT_NAME_SM, T.TEXT_SOFT)
    W.draw_chip(c, chip_x, y + T.SPACE_2, chip_w, T.LIST_CHIP_H, "缺失" if missing else "在位",
                fill=T.WARNING_TILE if missing else T.SUCCESS_TILE,
                foreground=T.WARNING if missing else T.SUCCESS, font=T.FONT_CHIP)
    path = str(item.get("resolved_path") or item.get("source_path") or "（未记录路径）")
    max_path = x + w - T.SPACE_3 - tx
    W.draw_text(c, tx, y + T.SPACE_7, W.fit_path(c, path, T.FONT_SMALL, max_path),
                T.FONT_SMALL, T.WARNING if missing else T.TEXT_MUTED)


def _draw_panel(c, items, *, x, y, width, height, title, icon, summary, summary_color,
                row_painter, empty_title, empty_sub):
    W.round_rect(c, x, y, x + width, y + height, T.RADIUS_CARD, fill=T.CARD_BG,
                 outline=T.CARD_BORDER, width=1)
    badge_cx = x + T.CARD_PAD + T.CARD_ICON_BOX / 2
    badge_cy = y + T.CARD_PAD + T.CARD_ICON_BOX / 2
    W.draw_icon_badge(c, badge_cx, badge_cy, T.CARD_ICON_BOX, icon, fill=T.SOFT_BLUE_TILE,
                      color=T.ACCENT_BRIGHT, icon_size=T.SPACE_4)
    W.draw_text(c, x + T.CARD_PAD + T.CARD_ICON_BOX + T.SPACE_3, badge_cy, title,
                T.FONT_SECTION_TITLE, T.TEXT_PRIMARY, anchor="w")
    max_summary = width - 2 * T.CARD_PAD - T.CARD_ICON_BOX - T.SPACE_3 - T.PAGE_FILTER_W
    W.draw_text(c, x + width - T.CARD_PAD, badge_cy,
                W.fit_text(c, summary, T.FONT_SMALL, max_summary), T.FONT_SMALL,
                summary_color, anchor="e")
    if not items:
        cx, cy = x + width / 2, y + T.DETAIL_ROW_TOP + (height - T.DETAIL_ROW_TOP) / 2
        W.draw_icon(c, icon, cx, cy - T.SPACE_6, T.SPACE_8, T.TEXT_FAINT)
        W.draw_text(c, cx, cy, empty_title, T.FONT_BODY_BOLD, T.TEXT_SECONDARY, anchor="center")
        W.draw_text(c, cx, cy + T.SPACE_6, empty_sub, T.FONT_SMALL, T.TEXT_MUTED, anchor="center")
        return
    area = height - T.DETAIL_ROW_TOP - T.SPACE_4 - T.DETAIL_LIMIT_NOTE_H
    max_rows = max(1, int((area + T.DETAIL_ROW_GAP) / (T.DETAIL_ROW_H + T.DETAIL_ROW_GAP)))
    shown = items[:max_rows]
    rx, rw = x + T.CARD_PAD, width - 2 * T.CARD_PAD
    for i, item in enumerate(shown):
        ry = y + T.DETAIL_ROW_TOP + i * (T.DETAIL_ROW_H + T.DETAIL_ROW_GAP)
        row_painter(c, item, i, rx, ry, rw)
    rest = len(items) - len(shown)
    if rest > 0:
        ny = y + height - T.SPACE_4 - T.DETAIL_LIMIT_NOTE_H / 2
        W.draw_text(c, rx, ny, f"已显示前 {len(shown)} 项 · 另有 {rest} 项未显示",
                    T.FONT_SMALL, T.TEXT_MUTED, anchor="w")


def _draw_panels(c, project, width, height):
    comps = list(project.get("comps") or [])
    footages = list(project.get("footages") or [])
    missing = sum(1 for f in footages if not f.get("exists_flag"))
    y = T.PAGE_TOP + T.DETAIL_HERO_Y + T.DETAIL_TILE + T.SPACE_5 + T.DETAIL_STAT_H + T.SPACE_4
    panel_h = height - T.BOTTOM_MARGIN - y
    inner = width - 2 * T.MARGIN_X
    left_w = (inner - T.DETAIL_PANEL_GAP) * T.DETAIL_PANEL_SPLIT
    right_x = T.MARGIN_X + left_w + T.DETAIL_PANEL_GAP
    right_w = width - T.MARGIN_X - right_x
    _draw_panel(c, comps, x=T.MARGIN_X, y=y, width=left_w, height=panel_h, title="合成",
                icon="layers", summary=f"{W.format_count(len(comps))} 个合成", summary_color=T.TEXT_MUTED,
                row_painter=_draw_comp_row, empty_title="没有解析到合成",
                empty_sub="工程里可能只有素材，或是空工程。")
    if missing:
        summary, color = f"{W.format_count(len(footages))} 个引用 · {W.format_count(missing)} 个缺失", T.WARNING
    elif footages:
        summary, color = f"{W.format_count(len(footages))} 个引用均记录到位", T.SUCCESS
    else:
        summary, color = "0 个素材引用", T.TEXT_MUTED
    _draw_panel(c, footages, x=right_x, y=y, width=right_w, height=panel_h, title="素材引用",
                icon="image", summary=summary, summary_color=color, row_painter=_draw_footage_row,
                empty_title="没有记录到素材引用", empty_sub="这个工程没有引用外部素材，或尚未解析素材。")


def draw_detail(c, app, project, snapshot, width, height):
    _draw_header(c, app, "工程详情")
    if project is None:
        _draw_missing(c, app, width, height)
        return
    _draw_hero(c, project, width)
    _draw_stats(c, project, width)
    _draw_panels(c, project, width, height)
