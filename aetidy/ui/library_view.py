"""工程库：真实检索结果的可筛选、可翻页卡片列表，以及无结果 / 空库引导。"""

from __future__ import annotations

from ..core.fsutil import human_size
from . import theme as T
from . import widgets as W


def _draw_header(c, app, snap, width):
    W.draw_button(c, T.MARGIN_X, T.PAGE_TOP + T.SPACE_3, T.PAGE_BACK_W, T.PAGE_BACK_H,
                  "← 工作台", kind="quiet", tag="library_back", font=T.FONT_BUTTON_SM,
                  command=app.go_home)
    tx = T.MARGIN_X + T.PAGE_BACK_W + T.PAGE_HEADER_GAP
    W.draw_text(c, tx, T.PAGE_TOP + T.SPACE_2, "工程库", T.FONT_PAGE_TITLE, T.TEXT_PRIMARY)
    stats = snap["stats"]
    if stats["projects"] == 0:
        sub = "还没有工程，导入后即可在这里筛选和查看"
    else:
        sub = (f"共 {W.format_count(stats['projects'])} 个工程 · {snap['size_text']}"
               f" · {W.format_count(snap['missing'])} 个缺失引用")
    W.draw_text(c, tx, T.PAGE_TOP + T.SPACE_8 + T.SPACE_4,
                W.fit_text(c, sub, T.FONT_SMALL, width * 0.44), T.FONT_SMALL, T.TEXT_SECONDARY)
    right = width - T.MARGIN_X
    top = T.PAGE_TOP + T.SPACE_6
    filter_x = right - T.PAGE_FILTER_W
    W.draw_button(c, filter_x, top, T.PAGE_FILTER_W, T.PAGE_SEARCH_H, "仅看缺失",
                  kind="primary" if app.lib_only_missing else "dark", tag="library_filter",
                  font=T.FONT_BUTTON, command=app.toggle_missing_filter,
                  radius=T.RADIUS_INPUT)
    search_x = filter_x - T.SPACE_3 - T.PAGE_SEARCH_W
    app.library_entry = app.place_entry(c, search_x, top, T.PAGE_SEARCH_W, T.PAGE_SEARCH_H,
                                       initial=app.lib_query, placeholder="搜索工程、路径或分类…",
                                       on_submit=app.submit_library_search, icon="search")


def _draw_row(c, app, project, index, x, y, width):
    h = T.LIST_ROW_H
    tag, bg = f"library_row_{index}", f"library_row_bg_{index}"
    W.round_rect(c, x, y, x + width, y + h, T.RADIUS_CARD, fill=T.CARD_BG,
                 outline=T.CARD_BORDER, width=1, tags=(tag, bg))
    ts = T.LIST_TILE
    tx, ty = x + T.CARD_PAD, y + (h - ts) / 2
    top_c, bottom_c = T.PROJECT_GRADIENTS[index % len(T.PROJECT_GRADIENTS)]
    W.gradient_rect(c, tx, ty, tx + ts, ty + ts, T.RADIUS_TILE, top_c, bottom_c,
                    steps=14, tags=(tag,))
    W.draw_icon(c, "film", tx + ts / 2, ty + ts / 2, T.SPACE_4, T.TEXT_ON_ACCENT, tags=(tag,))
    text_x = tx + ts + T.SPACE_4
    right = x + width
    arrow_x = right - T.CARD_PAD - T.SPACE_2
    W.draw_icon(c, "chevron_right", arrow_x, y + h / 2, T.SPACE_4, T.TEXT_MUTED, tags=(tag,))
    chip_x = arrow_x - T.CARD_PAD - T.LIST_CHIP_W
    chip_y = y + (h - T.LIST_CHIP_H) / 2
    missing = int(project.get("missing_count") or 0)
    foot = int(project.get("footage_count") or 0)
    if missing:
        chip_text, fill, fg = f"缺失 {missing}", T.WARNING_TILE, T.WARNING
    elif foot:
        chip_text, fill, fg = "素材完整", T.SUCCESS_TILE, T.SUCCESS
    else:
        chip_text, fill, fg = "暂无素材", T.CARD_INSET, T.TEXT_MUTED
    W.draw_chip(c, chip_x, chip_y, T.LIST_CHIP_W, T.LIST_CHIP_H, chip_text,
                fill=fill, foreground=fg, font=T.FONT_CHIP, tags=(tag,))
    cols_right = chip_x - T.SPACE_4
    cols_left = cols_right - 4 * T.LIST_INFO_COL_W
    max_text = cols_left - text_x - T.SPACE_4
    name = project.get("name") or "未命名工程"
    W.draw_text(c, text_x, y + T.SPACE_4, W.fit_text(c, name, T.FONT_PROJECT_NAME, max_text),
                T.FONT_PROJECT_NAME, T.TEXT_PRIMARY, tags=(tag,))
    path = project.get("path") or ""
    path_text = W.fit_path(c, path, T.FONT_SMALL, max_text)
    W.draw_text(c, text_x, y + T.SPACE_8 + T.SPACE_3, path_text, T.FONT_SMALL,
                T.TEXT_MUTED, tags=(tag,))
    cols = (("合成", W.format_count(project.get("comp_count") or 0)),
            ("素材", W.format_count(foot)), ("图层", W.format_count(project.get("layer_count") or 0)),
            ("体积", human_size(int(project.get("size") or 0))))
    label_y = y + T.SPACE_6 + T.SPACE_1
    value_y = y + T.SPACE_8 + T.SPACE_5 + T.SPACE_1
    for i, (label, value) in enumerate(cols):
        cx = cols_left + (i + 0.5) * T.LIST_INFO_COL_W
        W.draw_text(c, cx, label_y, label, T.FONT_TINY, T.TEXT_MUTED, anchor="center",
                    tags=(tag,))
        W.draw_text(c, cx, value_y, W.fit_text(c, value, T.FONT_NUM_SMALL,
                    T.LIST_INFO_COL_W - T.SPACE_1), T.FONT_NUM_SMALL, T.TEXT_PRIMARY,
                    anchor="center", tags=(tag,))
    W.bind_click(c, tag, lambda pid=project["id"]: app.open_project(pid), hover_tag=bg,
                 hover_fill=T.CARD_BG_ALT, normal_fill=T.CARD_BG)


def _draw_empty(c, app, snap, width, top, bottom, loading):
    left, right = T.MARGIN_X, width - T.MARGIN_X
    W.round_rect(c, left, top, right, bottom, T.RADIUS_CARD, fill=T.CARD_BG,
                 outline=T.CARD_BORDER, width=1)
    stats = snap["stats"]
    query = app.lib_query.strip()
    actions = []
    if loading:
        icon, fill, color = "refresh", T.SOFT_BLUE_TILE, T.ACCENT_BRIGHT
        headline, sub = "正在检索工程库…", "正在读取匹配的工程"
    elif stats["projects"] == 0:
        icon, fill, color = "folder", T.SOFT_BLUE_TILE, T.ACCENT_BRIGHT
        headline = "工程库还是空的"
        sub = "添加 .aep / .aepx 文件或工程文件夹，Project Organization（ みく） 会自动整理合成、素材和图层。"
        actions = [("添加工程文件", "primary", "library_empty_add_files", app.choose_files),
                   ("添加文件夹", "dark", "library_empty_add_folder", app.choose_folder)]
    elif app.lib_only_missing:
        icon, fill, color = "shield", T.SUCCESS_TILE, T.SUCCESS
        headline = "没有发现缺失素材的工程"
        sub = "当前筛选条件下，所有引用素材都在位。"
        actions = [("查看全部工程", "primary", "library_clear_empty", app.clear_library_filter)]
    elif query:
        icon, fill, color = "search", T.SOFT_BLUE_TILE, T.ACCENT_BRIGHT
        headline = f"没有找到“{query}”"
        sub = "试试工程名、路径或分类关键词，或清空搜索后重新查看。"
        actions = [("清空搜索", "primary", "library_clear_search", app.clear_library_filter)]
    else:
        icon, fill, color = "refresh", T.SOFT_BLUE_TILE, T.ACCENT_BRIGHT
        headline, sub = "暂时没有可显示的工程", "刷新概览后再试，或添加新的工程。"
        actions = [("刷新概览", "primary", "library_empty_refresh", app.refresh_snapshot)]
    d = T.EMPTY_ICON_D
    icon_block = d + T.SPACE_6 + (T.SPACE_8 + T.SPACE_1) + T.SPACE_2 + (T.SPACE_8 + T.SPACE_1)
    if actions:
        icon_block += T.SPACE_6 + T.BUTTON_H
    group_top = (top + bottom - icon_block) / 2
    cx = width / 2
    iy = group_top + d / 2
    c.create_oval(cx - d / 2, iy - d / 2, cx + d / 2, iy + d / 2, fill=fill, outline="")
    W.draw_icon(c, icon, cx, iy, T.SPACE_8, color)
    hy = group_top + d + T.SPACE_6 + (T.SPACE_8 + T.SPACE_1) / 2
    W.draw_text(c, cx, hy, W.fit_text(c, headline, T.FONT_PAGE_TITLE, right - left - T.GAP * 3),
                T.FONT_PAGE_TITLE, T.TEXT_PRIMARY, anchor="center")
    sy = group_top + d + T.SPACE_6 + (T.SPACE_8 + T.SPACE_1) + T.SPACE_2 + (T.SPACE_8 + T.SPACE_1) / 2
    W.draw_text(c, cx, sy, sub, T.FONT_SMALL, T.TEXT_SECONDARY, anchor="center",
                width=T.PAGE_SEARCH_W, justify="center")
    if actions:
        bw = T.PAGE_SEARCH_W / 2
        gap = T.SPACE_4
        total = len(actions) * bw + (len(actions) - 1) * gap
        bx = cx - total / 2
        by = group_top + d + T.SPACE_6 + (T.SPACE_8 + T.SPACE_1) + T.SPACE_2 + (T.SPACE_8 + T.SPACE_1) + T.SPACE_6
        for i, (label, kind, tag, command) in enumerate(actions):
            W.draw_button(c, bx + i * (bw + gap), by, bw, T.BUTTON_H, label, kind=kind,
                          tag=tag, font=T.FONT_BUTTON, command=command)


def _draw_footer(c, app, width, footer_y, page, pages, count, loading):
    left_y = footer_y + T.LIST_FOOTER_H / 2
    if loading:
        summary = "正在检索工程库…"
    elif count == 0:
        summary = "共 0 个结果"
    else:
        prefix = "仅看缺失 · " if app.lib_only_missing else ""
        summary = f"{prefix}共 {count} 个结果 · 第 {page + 1} / {pages} 页"
    W.draw_text(c, T.MARGIN_X, left_y, summary, T.FONT_SMALL, T.TEXT_SECONDARY, anchor="w")
    by = footer_y + (T.LIST_FOOTER_H - T.PAGE_BUTTON_H) / 2
    next_x = width - T.MARGIN_X - T.LIST_PAGE_BTN_W
    prev_x = next_x - T.PAGE_FOOTER_GAP - T.LIST_PAGE_BTN_W
    items = ((prev_x, "上一页", "library_prev", app.prev_library_page, page > 0),
             (next_x, "下一页", "library_next", app.next_library_page, page + 1 < pages))
    for bx, label, tag, command, enabled in items:
        if loading or not enabled:
            W.draw_chip(c, bx, by, T.LIST_PAGE_BTN_W, T.PAGE_BUTTON_H, label, fill=T.CARD_INSET,
                        foreground=T.TEXT_FAINT, outline=T.CARD_INSET_BORDER, font=T.FONT_BUTTON_SM,
                        radius=T.RADIUS_BUTTON)
        else:
            W.draw_button(c, bx, by, T.LIST_PAGE_BTN_W, T.PAGE_BUTTON_H, label, kind="dark",
                          tag=tag, font=T.FONT_BUTTON_SM, command=command,
                          radius=T.RADIUS_BUTTON)


def draw_library(c, app, snapshot, width, height):
    _draw_header(c, app, snapshot, width)
    list_top = T.PAGE_TOP + T.PAGE_HEADER_H + T.PAGE_HEADER_GAP
    footer_y = height - T.BOTTOM_MARGIN - T.LIST_FOOTER_H
    list_bottom = footer_y - T.GAP
    page_size = max(1, int((list_bottom - list_top + T.LIST_ROW_GAP) / (T.LIST_ROW_H + T.LIST_ROW_GAP)))
    app.lib_page_size = page_size
    results = list(getattr(app, "lib_results", []) or [])
    loading = bool(getattr(app, "lib_loading", False) or not snapshot["ready"])
    pages = max(1, (len(results) + page_size - 1) // page_size)
    page = max(0, min(int(app.lib_page), pages - 1))
    app.lib_page = page
    if loading or not results:
        _draw_empty(c, app, snapshot, width, list_top, list_bottom, loading)
    else:
        row_w = width - 2 * T.MARGIN_X
        start = page * page_size
        for slot, project in enumerate(results[start:start + page_size]):
            y = list_top + slot * (T.LIST_ROW_H + T.LIST_ROW_GAP)
            _draw_row(c, app, project, start + slot, T.MARGIN_X, y, row_w)
    _draw_footer(c, app, width, footer_y, page, pages, len(results), loading)
