"""工作台右侧的证据卡片：只用 dashboard 快照里的真实数据，空库显示零值与引导。"""

from __future__ import annotations

from . import theme as T
from . import widgets as W


def _card(c, x, y, w, h):
    W.round_rect(c, x, y + T.SPACE_1, x + w, y + h + T.SPACE_1, T.RADIUS_CARD,
                 fill=T.CARD_SHADOW, outline="")
    W.round_rect(c, x, y, x + w, y + h, T.RADIUS_CARD, fill=T.CARD_BG,
                 outline=T.CARD_BORDER, width=1)


def _title(c, x, y, text):
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_TITLE_Y, text, T.FONT_CARD_TITLE,
                T.TEXT_SECONDARY)


def _bottom_button(c, x, y, w, h, text, tag, command, *, kind="light",
                   font=T.FONT_BUTTON_SM):
    W.draw_button(
        c, x + T.CARD_PAD, y + h - T.CARD_BTN_BOTTOM - T.CARD_BTN_H,
        w - 2 * T.CARD_PAD, T.CARD_BTN_H, text, kind=kind, tag=tag,
        font=font, command=command,
    )


def _badge(c, x, y, w, icon, *, fill, color):
    box = T.CARD_ICON_BOX
    W.draw_icon_badge(
        c, x + w - T.CARD_PAD - box / 2,
        y + T.CARD_TITLE_Y + box / 2 + T.SPACE_1 / 2,
        box, icon, fill=fill, color=color,
    )


def health_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "素材健康")
    inner = w - 2 * T.CARD_PAD
    total, missing = snap["total_footages"], snap["missing"]
    if total == 0 and missing == 0:
        headline, color = "暂无素材引用", T.TEXT_PRIMARY
        sub = "导入工程后自动检查缺失"
        icon, fill, icon_color = "layers", T.SOFT_BLUE_TILE, T.ACCENT_BRIGHT
    elif missing:
        headline, color = f"{W.format_count(missing)} 个素材缺失", T.WARNING
        sub = f"共 {W.format_count(total)} 个引用，{W.format_count(missing)} 个离线"
        icon, fill, icon_color = "warning", T.WARNING_TILE, T.WARNING
    else:
        headline, color = "素材全部在位", T.SUCCESS
        sub = f"已检查 {W.format_count(total)} 个素材引用"
        icon, fill, icon_color = "shield", T.SUCCESS_TILE, T.SUCCESS
    _badge(c, x, y, w, icon, fill=fill, color=icon_color)
    head_font = T.FONT_CARD_HEADLINE
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_HEADLINE_Y,
                W.fit_text(c, headline, head_font, inner - T.CARD_ICON_BOX - T.SPACE_2),
                head_font, color)
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_SUBLINE_Y,
                W.fit_text(c, sub, T.FONT_SMALL, inner), T.FONT_SMALL, T.TEXT_SECONDARY)
    if missing:
        _bottom_button(c, x, y, w, h, "查看缺失", "home_missing", app.show_missing)
    else:
        _bottom_button(c, x, y, w, h, "进入工程库", "home_health_library", app.go_library)


def status_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "工程库状态")
    inner = w - 2 * T.CARD_PAD
    if getattr(app, "refreshing", False):
        label, color = "正在同步…", T.ACCENT_BRIGHT
        sub = "正在读取本地工程索引"
    elif not snap["ready"]:
        label, color = "正在读取…", T.WARNING
        sub = "请稍候，概览马上就好"
    elif snap["stats"]["projects"] == 0:
        label, color = "等待导入工程", T.ACCENT_BRIGHT
        sub = "添加工程后自动建立本地索引"
    else:
        label, color = "工程库已就绪", T.SUCCESS
        sub = f"上次扫描 · {snap['last_scan']}"
    _badge(c, x, y, w, "refresh", fill=T.SOFT_BLUE_TILE, color=T.ACCENT_BRIGHT)
    dot_x = x + T.CARD_PAD + T.RADIUS_XS / 2
    dot_y = y + T.CARD_HEADLINE_Y + T.SPACE_3
    r = T.RADIUS_XS / 2
    c.create_oval(dot_x - r, dot_y - r, dot_x + r, dot_y + r, fill=color, outline="")
    head_font = T.FONT_CARD_HEADLINE
    W.draw_text(c, x + T.CARD_PAD + T.SPACE_3, y + T.CARD_HEADLINE_Y,
                W.fit_text(c, label, head_font, inner - T.CARD_ICON_BOX - T.SPACE_4 - T.SPACE_3),
                head_font, T.TEXT_PRIMARY)
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_SUBLINE_Y,
                W.fit_text(c, sub, T.FONT_SMALL, inner), T.FONT_SMALL, T.TEXT_SECONDARY)
    label_btn = "正在同步…" if getattr(app, "refreshing", False) else "刷新概览"
    _bottom_button(c, x, y, w, h, label_btn, "home_refresh", app.refresh_snapshot)


def overview_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "我的工程库")
    inner = w - 2 * T.CARD_PAD
    av_r = T.OVERVIEW_AVATAR / 2
    av_cx = x + T.CARD_PAD + av_r
    av_cy = y + T.CARD_HEADLINE_Y + T.RADIUS_XS
    W.gradient_oval(c, av_cx, av_cy, av_r, T.AVATAR_GRADIENT[0], T.AVATAR_GRADIENT[1],
                    steps=14)
    W.draw_text(c, av_cx, av_cy, "M", T.FONT_BODY_BOLD, T.TEXT_ON_ACCENT, anchor="center")
    tx = av_cx + av_r + T.SPACE_3
    W.draw_text(c, tx, y + T.CARD_HEADLINE_Y - T.SPACE_2, "本地工程库",
                T.FONT_CARD_HEADLINE_SM, T.TEXT_PRIMARY)
    if not snap["ready"]:
        sub = "正在读取本地工程库…"
    elif snap["scanned_at"]:
        sub = f"上次整理 · {snap['last_scan']}"
    else:
        sub = "尚未整理 · 等待第一次扫描"
    W.draw_text(c, tx, y + T.CARD_LIST_TOP + T.SPACE_1,
                W.fit_text(c, sub, T.FONT_TINY, inner - T.OVERVIEW_AVATAR - T.SPACE_5),
                T.FONT_TINY, T.TEXT_SECONDARY)
    stats = snap["stats"]
    values = [stats["projects"], stats["comps"], stats["layers"]]
    labels = ["工程", "合成", "图层"]
    gap = T.OVERVIEW_METRIC_GAP
    mw = (inner - 2 * gap) / 3
    value_y = y + T.CARD_LIST_TOP + T.SPACE_7 + T.SPACE_3
    label_y = value_y + T.SPACE_5 + T.SPACE_1
    for i, (value, label) in enumerate(zip(values, labels)):
        cx = x + T.CARD_PAD + gap * i + mw * (i + 0.5)
        W.draw_text(c, cx, value_y, W.format_count(value), T.FONT_NUM_BIG,
                    T.TEXT_PRIMARY, anchor="center")
        W.draw_text(c, cx, label_y, label, T.FONT_METRIC_LABEL, T.TEXT_SECONDARY,
                    anchor="center")
    tile_y = y + h - T.SPACE_4 - T.OVERVIEW_TILE_H
    recent = snap["recent"][:4]
    if not recent:
        W.round_rect(c, x + T.CARD_PAD, tile_y, x + w - T.CARD_PAD, tile_y + T.OVERVIEW_TILE_H,
                     T.RADIUS_TILE, fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
        W.draw_text(c, x + w / 2, tile_y + T.OVERVIEW_TILE_H / 2,
                    "导入工程后，这里会展示最近的项目", T.FONT_TINY_BOLD,
                    T.TEXT_SECONDARY, anchor="center")
        return
    gap = T.OVERVIEW_TILE_GAP
    tw = (inner - gap * (len(recent) - 1)) / len(recent)
    for i, project in enumerate(recent):
        tx = x + T.CARD_PAD + i * (tw + gap)
        tag = f"home_overview_tile_{i}"
        top, bottom = T.PROJECT_GRADIENTS[(i + T.SPACE_3) % len(T.PROJECT_GRADIENTS)]
        W.project_tile(c, tx, tile_y, tw, T.OVERVIEW_TILE_H, i + T.SPACE_3,
                       project.get("name", "未命名工程"), tags=(tag,),
                       radius=T.RADIUS_TILE, highlight=(i == 0))
        W.bind_click(c, tag, lambda pid=project["id"]: app.open_project(pid))


def volume_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "工程体积")
    inner = w - 2 * T.CARD_PAD
    _badge(c, x, y, w, "drive", fill=T.SOFT_BLUE_TILE, color=T.ACCENT_BRIGHT)
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_HEADLINE_Y,
                W.fit_text(c, snap["size_text"], T.FONT_NUM_BIG, inner - T.CARD_ICON_BOX - T.SPACE_2),
                T.FONT_NUM_BIG, T.SUCCESS)
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_SUBLINE_Y, "全部工程占用空间",
                T.FONT_METRIC_LABEL, T.TEXT_SECONDARY)
    _bottom_button(c, x, y, w, h, "进入工程库", "home_volume_library", app.go_library)


def comps_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "合成库存")
    inner = w - 2 * T.CARD_PAD
    stats = snap["stats"]
    sub = f"共 {W.format_count(stats['comps'])} 合成 · {W.format_count(stats['layers'])} 图层"
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_HEADLINE_Y,
                W.fit_text(c, sub, T.FONT_SMALL_BOLD, inner), T.FONT_SMALL_BOLD, T.TEXT_SOFT)
    comps = snap["recent_comps"][:6]
    area_top = y + T.CARD_LIST_TOP + T.SPACE_2
    area_bottom = y + h - T.CARD_BTN_BOTTOM
    if not comps:
        W.round_rect(c, x + T.CARD_PAD, area_top, x + w - T.CARD_PAD, area_bottom,
                     T.RADIUS_TILE_LG, fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
        mid = (area_top + area_bottom) / 2
        W.draw_icon(c, "film", x + w / 2, mid - T.SPACE_5, T.CARD_ICON_BOX, T.TEXT_FAINT)
        W.draw_text(c, x + w / 2, mid + T.SPACE_2, "工程入库后显示合成",
                    T.FONT_SMALL_BOLD, T.TEXT_SECONDARY, anchor="center")
        W.draw_text(c, x + w / 2, mid + T.SPACE_5 + T.SPACE_1, "自动提取名称与图层数",
                    T.FONT_TINY, T.TEXT_MUTED, anchor="center")
        return
    label_band = T.SPACE_3 + T.SPACE_1 / 2
    avail = area_bottom - area_top
    gap_rows = T.SPACE_3
    tile_h = min(T.COMP_TILE_H, (avail - 2 * label_band - gap_rows) / 2)
    if tile_h < T.COMP_TILE_H:
        gap_rows = T.SPACE_2
        tile_h = max(T.SPACE_7, (avail - 2 * label_band - gap_rows) / 2)
    group_h = 2 * tile_h + 2 * label_band + gap_rows
    grid_top = area_top + max(0.0, (avail - group_h) / 2)
    gap = T.COMP_TILE_GAP
    cols = 3
    tw = (inner - gap * (cols - 1)) / cols
    step = tile_h + label_band + gap_rows
    for i, comp in enumerate(comps):
        row, col = divmod(i, cols)
        tx, ty = x + T.CARD_PAD + col * (tw + gap), grid_top + row * step
        tag = f"home_comp_{i}"
        top_c, bottom_c = T.PROJECT_GRADIENTS[(i + T.SPACE_2) % len(T.PROJECT_GRADIENTS)]
        W.gradient_rect(c, tx, ty, tx + tw, ty + tile_h, min(T.RADIUS_SM, tile_h / 2),
                        top_c, bottom_c, steps=10, tags=(tag,))
        W.draw_icon(c, "film", tx + tw / 2, ty + tile_h / 2, T.SPACE_4, T.TEXT_ON_ACCENT,
                    tags=(tag,))
        W.draw_text(c, tx + tw / 2, ty + tile_h + T.SPACE_2,
                    W.fit_text(c, comp.get("name", "未命名合成"), T.FONT_TINY, tw),
                    T.FONT_TINY, T.TEXT_SOFT, anchor="center", tags=(tag,))
        W.bind_click(c, tag, lambda pid=comp["project_id"]: app.open_project(pid))


def recent_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "最近工程")
    inner = w - 2 * T.CARD_PAD
    recent = list(snap["recent"][:3])
    top = y + T.CARD_LIST_TOP + T.SPACE_1
    if not recent:
        box_bottom = y + h - T.CARD_BTN_BOTTOM - T.CARD_BTN_H - T.SPACE_3
        W.round_rect(c, x + T.CARD_PAD, top, x + w - T.CARD_PAD, box_bottom,
                     T.RADIUS_TILE_LG, fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
        mid = (top + box_bottom) / 2
        W.draw_icon(c, "folder", x + w / 2, mid - T.SPACE_5 + T.SPACE_1 / 2,
                    T.SPACE_6, T.TEXT_FAINT)
        W.draw_text(c, x + w / 2, mid + T.SPACE_1, "暂无最近工程",
                    T.FONT_SMALL_BOLD, T.TEXT_SECONDARY, anchor="center")
        W.draw_text(c, x + w / 2, mid + T.SPACE_5 + T.SPACE_2, "导入工程后会出现在这里",
                    T.FONT_TINY, T.TEXT_MUTED, anchor="center")
        _bottom_button(c, x, y, w, h, "添加工程", "home_recent_add", app.choose_files)
        return
    gap = T.SPACE_1
    available_h = y + h - T.SPACE_4 - top
    while recent:
        count = len(recent)
        row_h = min(T.CARD_LIST_ROW_H, (available_h - (count - 1) * gap) / count)
        if row_h >= T.CARD_LIST_MIN_ROW_H:
            break
        recent.pop()
    if not recent:
        W.draw_text(c, x + w / 2, top + T.SPACE_8, "窗口高度不足，展开后查看最近工程",
                    T.FONT_SMALL, T.TEXT_MUTED, anchor="center")
        return
    tile = min(T.CARD_LIST_TILE, row_h - 2 * T.SPACE_2)
    for i, project in enumerate(recent):
        ry = top + i * (row_h + gap)
        tag, bg = f"home_recent_{i}", f"home_recent_bg_{i}"
        W.round_rect(c, x + T.CARD_PAD, ry, x + T.CARD_PAD + inner, ry + row_h,
                     T.RADIUS_TILE, fill=T.CARD_BG, outline="", tags=(tag, bg))
        tx, ty = x + T.CARD_PAD + T.SPACE_2, ry + (row_h - tile) / 2
        top_c, bottom_c = T.PROJECT_GRADIENTS[(i + T.SPACE_5) % len(T.PROJECT_GRADIENTS)]
        W.gradient_rect(c, tx, ty, tx + tile, ty + tile, T.RADIUS_SM, top_c, bottom_c,
                        steps=12, tags=(tag,))
        W.draw_icon(c, "film", tx + tile / 2, ty + tile / 2, T.SPACE_4, T.TEXT_ON_ACCENT,
                    tags=(tag,))
        sx = tx + tile + T.SPACE_3
        name_y = ry + max(T.SPACE_1, (row_h - (T.SPACE_8 + T.SPACE_1)) / 2)
        sub_y = name_y + T.SPACE_6
        status_x = x + T.CARD_PAD + inner - T.SPACE_3
        max_name = inner - T.SPACE_2 - tile - T.SPACE_3 - T.SPACE_8 - T.SPACE_8 - T.SPACE_1
        W.draw_text(c, sx, name_y, W.fit_text(c, project.get("name", "未命名工程"),
                    T.FONT_BODY_BOLD, max_name), T.FONT_BODY_BOLD, T.TEXT_PRIMARY, tags=(tag,))
        sub = f"{project['comp_count']} 合成 · {project['footage_count']} 素材"
        W.draw_text(c, sx, sub_y, W.fit_text(c, sub, T.FONT_TINY, max_name),
                    T.FONT_TINY, T.TEXT_MUTED, tags=(tag,))
        missing = project.get("missing_count") or 0
        if missing:
            status, color = f"缺 {missing}", T.WARNING
        elif project["footage_count"]:
            status, color = "完整", T.SUCCESS
        else:
            status, color = "暂无素材", T.TEXT_MUTED
        W.draw_text(c, status_x, ry + row_h / 2, status, T.FONT_TINY_BOLD, color,
                    anchor="e", tags=(tag,))
        W.bind_click(c, tag, lambda pid=project["id"]: app.open_project(pid),
                     hover_tag=bg, hover_fill=T.CARD_BG_ALT, normal_fill=T.CARD_BG)


def add_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "添加工程")
    inner = w - 2 * T.CARD_PAD
    inset_x, inset_top = x + T.CARD_PAD, y + T.CARD_HEADLINE_Y + T.SPACE_1
    inset_bottom = y + h - T.CARD_PAD
    btn_top = inset_bottom - T.SPACE_4 - T.CARD_BTN_H_SM
    W.round_rect(c, inset_x, inset_top, inset_x + inner, inset_bottom, T.RADIUS_TILE_LG,
                 fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
    header_h = T.SPACE_8 + T.SPACE_2
    header_top = inset_top + max(0.0, (btn_top - inset_top - header_h) / 2)
    badge_cx = inset_x + T.SPACE_3 + T.CARD_ICON_BOX / 2
    badge_cy = header_top + T.CARD_ICON_BOX / 2
    W.draw_icon_badge(c, badge_cx, badge_cy, T.CARD_ICON_BOX, "plus",
                      fill=T.SOFT_BLUE_TILE, color=T.ACCENT_BRIGHT)
    tx = inset_x + T.SPACE_3 + T.CARD_ICON_BOX + T.SPACE_2
    max_text = inset_x + inner - T.SPACE_3 - tx
    W.draw_text(c, tx, header_top, W.fit_text(c, "导入 AE 工程", T.FONT_SECTION_TITLE, max_text),
                T.FONT_SECTION_TITLE, T.TEXT_PRIMARY)
    W.draw_text(c, tx, header_top + T.SPACE_6, "支持 .aep / .aepx",
                T.FONT_TINY, T.TEXT_SECONDARY)
    gap = T.SPACE_2
    bw = (inner - 2 * T.SPACE_3 - gap) / 2
    bx = inset_x + T.SPACE_3
    W.draw_button(c, bx, btn_top, bw, T.CARD_BTN_H_SM, "选择文件", kind="light",
                  tag="home_pick_files", font=T.FONT_BUTTON_SM, command=app.choose_files)
    W.draw_button(c, bx + bw + gap, btn_top, bw, T.CARD_BTN_H_SM, "选择文件夹", kind="dark",
                  tag="home_pick_folder", font=T.FONT_BUTTON_SM, command=app.choose_folder)


def theme_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "界面主题")
    W.draw_icon(c, "gear", x + w - T.CARD_PAD - T.SPACE_2, y + T.CARD_TITLE_Y + T.SPACE_2,
                T.SPACE_4, T.TEXT_MUTED)
    inner = w - 2 * T.CARD_PAD
    pill_top = y + h - T.CARD_BTN_BOTTOM - T.CARD_BTN_H
    inset_x, inset_top = x + T.CARD_PAD, y + T.CARD_HEADLINE_Y + T.SPACE_1
    inset_h = min(T.THEME_PREVIEW_MAX_H, pill_top - T.SPACE_4 - inset_top)
    W.round_rect(c, inset_x, inset_top, inset_x + inner, inset_top + inset_h,
                 T.RADIUS_TILE_LG, fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
    mid = inset_top + inset_h / 2
    cx = inset_x + T.SPACE_5 * 2
    r = T.SPACE_5
    W.gradient_oval(c, cx, mid, r, T.LOGO_GRADIENT[0], T.LOGO_GRADIENT[1], steps=16)
    tx = cx + r + T.SPACE_3
    W.draw_text(c, tx, mid - T.SPACE_5, T.THEME_NAME, T.FONT_THEME_NAME, T.TEXT_PRIMARY)
    W.draw_text(c, tx, mid + T.SPACE_1, T.THEME_NAME_EN, T.FONT_TINY, T.TEXT_MUTED)
    if inner >= T.THEME_SWATCH_MIN_W:
        n = len(T.THEME_SWATCHES)
        d = T.THEME_SWATCH_D
        total = n * d + (n - 1) * T.THEME_SWATCH_GAP
        sx = inset_x + inner - T.THEME_SWATCH_RIGHT - total
        for i, color in enumerate(T.THEME_SWATCHES):
            left = sx + i * (d + T.THEME_SWATCH_GAP)
            c.create_oval(left, mid - d / 2, left + d, mid + d / 2,
                          fill=color, outline="")
    W.draw_chip(c, x + T.CARD_PAD, pill_top, inner, T.CARD_BTN_H, f"当前主题 · {T.THEME_NAME}",
                fill=T.WHITE_BG, foreground=T.WHITE_TEXT, font=T.FONT_BUTTON)


def formats_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "支持格式")
    inner = w - 2 * T.CARD_PAD
    size, gap = T.FORMAT_TILE_SIZE, T.FORMAT_TILE_GAP
    cols = 4
    total_w = cols * size + (cols - 1) * gap
    start_x = x + T.CARD_PAD + (inner - total_w) / 2
    area_top = y + T.FORMAT_GRID_TOP + T.SPACE_4
    bottom_limit = y + h - T.CARD_PAD
    row_advance = size + T.SPACE_4
    tiles_h = row_advance + size
    label_offset = T.SPACE_3 + T.CARD_ICON_INSET
    group_h = tiles_h + label_offset + T.SPACE_4 + T.SPACE_4 + T.SPACE_1
    start_y = area_top + max(0.0, (bottom_limit - area_top - group_h) / 2)
    for i, (label, _top, _bottom) in enumerate(T.FORMAT_TILES):
        row, col = divmod(i, cols)
        W.draw_format_tile(c, start_x + col * (size + gap), start_y + row * row_advance,
                           size, i, label)
    cx = x + w / 2
    end_y = start_y + tiles_h
    W.draw_text(c, cx, end_y + label_offset, "工程与素材格式", T.FONT_SMALL_BOLD,
                T.TEXT_SOFT, anchor="center")
    W.draw_text(c, cx, end_y + label_offset + T.SPACE_4 + T.SPACE_1, "导入时自动识别类型",
                T.FONT_TINY, T.TEXT_MUTED, anchor="center")


def search_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "快速检索")
    inner = w - 2 * T.CARD_PAD
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_HEADLINE_Y, "找工程、合成或素材",
                T.FONT_CARD_HEADLINE_SM, T.TEXT_PRIMARY)
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_HEADLINE_Y + T.SPACE_7,
                "输入关键词，快速定位", T.FONT_TINY, T.TEXT_SECONDARY)
    entry_y = y + T.CARD_HEADLINE_Y + T.SPACE_8 + T.SPACE_5
    app.home_entry = app.place_entry(c, x + T.CARD_PAD, entry_y, inner, T.INPUT_H,
                                     placeholder="搜索工程名称或合成…", on_submit=app.submit_home_search,
                                     icon="search")
    W.draw_text(c, x + T.CARD_PAD, entry_y + T.INPUT_H + T.SPACE_3,
                "名称 · 路径 · 合成名", T.FONT_TINY, T.TEXT_MUTED)
    _bottom_button(c, x, y, w, h, "开始检索", "home_search", app.submit_home_search,
                   font=T.FONT_BUTTON)


def storage_card(c, app, snap, x, y, w, h):
    _card(c, x, y, w, h)
    _title(c, x, y, "本地存储")
    inner = w - 2 * T.CARD_PAD
    total, healthy = snap["total_footages"], snap["healthy_footages"]
    coverage = snap["coverage"]
    big = "--" if total == 0 else f"{coverage:.0%}"
    color = T.TEXT_MUTED if total == 0 else (T.SUCCESS if coverage >= 1 else T.TEXT_PRIMARY)
    W.draw_text(c, x + T.CARD_PAD, y + T.CARD_HEADLINE_Y, big, T.FONT_NUM_BIG, color)
    caption_y = y + T.CARD_HEADLINE_Y + T.SPACE_8 + T.SPACE_1
    W.draw_text(c, x + T.CARD_PAD, caption_y, "素材引用到位率" if total else "等待工程入库",
                T.FONT_TINY, T.TEXT_SECONDARY)
    bar_y = y + T.CARD_HEADLINE_Y + T.SPACE_8 + T.SPACE_8
    bar_x = x + T.CARD_PAD
    W.round_rect(c, bar_x, bar_y, bar_x + inner, bar_y + T.PROGRESS_H, T.PROGRESS_RADIUS,
                 fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
    if coverage > 0:
        fill_w = max(T.PROGRESS_H, inner * min(coverage, 1.0))
        if coverage >= 1:
            top_c, bottom_c = T.SUCCESS, T.ACCENT_BRIGHT
        else:
            top_c, bottom_c = T.ACCENT_BRIGHT, T.ACCENT
        W.gradient_rect(c, bar_x, bar_y, bar_x + fill_w, bar_y + T.PROGRESS_H,
                        T.PROGRESS_RADIUS, top_c, bottom_c, steps=8)
    sub = (f"{W.format_count(healthy)} / {W.format_count(total)} 个引用在位" if total
           else "导入工程后统计素材引用")
    W.draw_text(c, x + T.CARD_PAD, bar_y + T.PROGRESS_H + T.SPACE_3,
                W.fit_text(c, sub, T.FONT_SMALL, inner), T.FONT_SMALL, T.TEXT_SECONDARY)
    bottom_y = y + h - T.CARD_PAD
    path_bottom = bottom_y - T.SPACE_4
    path_h = T.SPACE_8 + T.SPACE_1 / 2
    path_top = path_bottom - path_h
    path_x = x + T.CARD_PAD
    W.round_rect(c, path_x, path_top, path_x + inner, path_bottom, T.RADIUS_SM,
                 fill=T.CARD_INSET, outline=T.CARD_INSET_BORDER)
    path_cy = (path_top + path_bottom) / 2
    W.draw_icon(c, "folder", path_x + T.SPACE_3 + T.SPACE_2, path_cy, T.SPACE_4,
                T.TEXT_MUTED)
    path_tx = path_x + T.SPACE_8 + T.SPACE_1
    max_path = path_x + inner - T.SPACE_3 - path_tx
    path = snap["library_path"] or "尚未连接本地工程库"
    W.draw_text(c, path_tx, path_cy, W.fit_path(c, path, T.FONT_TINY, max_path),
                T.FONT_TINY, T.TEXT_SOFT, anchor="w")
    r = T.RADIUS_XS / 2
    dot_x = x + T.CARD_PAD + r
    c.create_oval(dot_x - r, bottom_y - r, dot_x + r, bottom_y + r,
                  fill=T.ACCENT_BRIGHT, outline="")
    W.draw_text(c, x + T.CARD_PAD + T.SPACE_3, bottom_y, "本地索引", T.FONT_TINY_BOLD,
                T.TEXT_SECONDARY, anchor="w")
    W.draw_text(c, x + T.CARD_PAD + inner, bottom_y,
                f"{W.format_count(snap['stats']['projects'])} 个工程", T.FONT_TINY,
                T.TEXT_MUTED, anchor="e")
