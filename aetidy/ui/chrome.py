"""常驻外框：顶栏（品牌 / 导航 / 窗口控制）与最近工程快捷条。"""

from __future__ import annotations

from .. import APP_NAME, __version__
from . import theme as T
from . import widgets as W
from .icons import draw_icon


def _icon_button(canvas, app, tag, cx, cy, icon_name, command, *, normal_color=None,
                 hover_color=None, normal_bg=None, hover_bg=None, size=None, hit=None,
                 radius=None, icon_thread=0.0):
    nc = T.ICON_NEUTRAL if normal_color is None else normal_color
    hc = T.TEXT_PRIMARY if hover_color is None else hover_color
    nb = T.TOPBAR_BG if normal_bg is None else normal_bg
    hb = T.GHOST_HOVER if hover_bg is None else hover_bg
    sz = T.TOPBAR_ICON_SIZE if size is None else size
    box = T.TOPBAR_BUTTON_HIT if hit is None else hit
    rad = T.RADIUS_SM if radius is None else radius
    bg_tag = tag + "__bg"
    W.round_rect(canvas, cx - box / 2, cy - box / 2, cx + box / 2, cy + box / 2, rad,
                 fill=nb, outline="", tags=(tag, bg_tag))
    drawn = draw_icon(canvas, icon_name, cx, cy + icon_thread, sz, nc, tags=(tag,))

    def enter(_event):
        canvas.configure(cursor="hand2")
        canvas.itemconfigure(bg_tag, fill=hb)
        for item in drawn:
            canvas.itemconfigure(item, fill=hc)

    def leave(_event):
        canvas.configure(cursor="")
        canvas.itemconfigure(bg_tag, fill=nb)
        for item in drawn:
            canvas.itemconfigure(item, fill=nc)

    canvas.tag_bind(tag, "<Enter>", enter)
    canvas.tag_bind(tag, "<Leave>", leave)
    canvas.tag_bind(tag, "<Button-1>", lambda _event: command())


def draw_topbar(canvas, app, width, active_page):
    canvas.create_rectangle(0, 0, width, T.TOPBAR_H, fill=T.TOPBAR_BG, outline="",
                            tags=("drag_zone",))
    canvas.create_line(0, T.TOPBAR_H, width, T.TOPBAR_H, fill=T.TOPBAR_BORDER, width=1)

    # 品牌标：青色 → 亮蓝渐变圆角方块 + 白色四角星。
    lx, ly = T.BRAND_X, (T.TOPBAR_H - T.BRAND_LOGO) // 2
    W.gradient_rect(canvas, lx, ly, lx + T.BRAND_LOGO, ly + T.BRAND_LOGO, T.RADIUS_SM,
                    T.LOGO_GRADIENT[0], T.LOGO_GRADIENT[1], steps=16, tags=("drag_zone",))
    draw_icon(canvas, "sparkle", lx + T.BRAND_LOGO / 2, ly + T.BRAND_LOGO / 2,
              T.BRAND_LOGO * 0.52, T.TEXT_ON_ACCENT, tags=("drag_zone",))
    bx = lx + T.BRAND_LOGO + T.BRAND_TEXT_GAP
    W.draw_text(canvas, bx, T.TOPBAR_H / 2 - T.SPACE_3, APP_NAME, T.FONT_BRAND, T.TEXT_PRIMARY,
                anchor="w", tags=("drag_zone",))
    W.draw_text(canvas, bx, T.TOPBAR_H / 2 + T.SPACE_2 + 1, "AE ORGANIZER", T.FONT_BRAND_SUB,
                T.TEXT_MUTED, anchor="w", tags=("drag_zone",))

    # 导航：活动项白字 + 青色短下划线，空闲项灰蓝，悬停提亮。
    nav = (("home", "工作台", app.go_home), ("library", "工程库", app.go_library))
    x = T.NAV_X
    for key, label, command in nav:
        is_active = key == active_page
        tag = f"nav_{key}"
        text_id = W.draw_text(canvas, x, T.TOPBAR_H / 2 - 1, label,
                              T.FONT_NAV if is_active else T.FONT_NAV_IDLE,
                              T.TEXT_PRIMARY if is_active else T.TEXT_SECONDARY,
                              anchor="w", tags=(tag,))
        bbox = canvas.bbox(text_id)
        text_w = bbox[2] - bbox[0]
        if is_active:
            center = (bbox[0] + bbox[2]) / 2.0
            y2 = T.TOPBAR_H - T.NAV_UNDERLINE_GAP
            W.round_rect(canvas, center - T.NAV_UNDERLINE_W / 2, y2 - T.NAV_UNDERLINE_H,
                         center + T.NAV_UNDERLINE_W / 2, y2, T.NAV_UNDERLINE_H / 2,
                         fill=T.CYAN, outline="")
        W.bind_click(canvas, tag, command)
        if not is_active:
            canvas.tag_bind(tag, "<Enter>", lambda _e, tid=text_id: canvas.itemconfigure(tid, fill=T.TEXT_PRIMARY))
            canvas.tag_bind(tag, "<Leave>", lambda _e, tid=text_id: canvas.itemconfigure(tid, fill=T.TEXT_SECONDARY))
        x = bbox[2] + T.NAV_GAP

    cy = T.TOPBAR_H / 2
    # 刷新（工作中亮青色）与信息。
    refresh_cx = width - T.TOPBAR_ICON_RIGHT - T.TOPBAR_BUTTON_HIT
    _icon_button(canvas, app, "top_refresh", refresh_cx, cy, "refresh", app.refresh_snapshot,
                 normal_color=T.ACCENT_BRIGHT if app.refreshing else T.ICON_NEUTRAL)
    info_cx = width - T.TOPBAR_ICON_RIGHT
    _icon_button(canvas, app, "top_info", info_cx, cy, "info", app.show_about)
    # 提示红点（参考稿的铃铛红点位置感）。
    r = T.NOTIFY_DOT
    canvas.create_oval(info_cx + 5, cy - 11, info_cx + 5 + r, cy - 11 + r,
                       fill=T.DANGER, outline=T.TOPBAR_BG, width=2, tags=("top_info",))

    # 账户头像：粉 → 蓝渐变圆 + M。
    avatar_cx = width - T.TOPBAR_AVATAR_RIGHT - T.TOPBAR_AVATAR / 2
    W.gradient_oval(canvas, avatar_cx, cy, T.TOPBAR_AVATAR / 2, T.AVATAR_GRADIENT[0],
                    T.AVATAR_GRADIENT[1], steps=12, tags=("avatar",))
    W.draw_text(canvas, avatar_cx, cy - 1, "M", T.FONT_BUTTON_SM, T.TEXT_ON_ACCENT,
                anchor="center")

    # 窗口控制：最小化 / 最大化(还原) / 关闭。
    win_right = width
    hit = T.TOPBAR_BUTTON_HIT
    close_cx = win_right - T.TOPBAR_BUTTON_HIT / 2
    max_cx = close_cx - T.WIN_BUTTON_W
    min_cx = max_cx - T.WIN_BUTTON_W
    _icon_button(canvas, app, "win_min", min_cx, cy, "minus", app.minimize_window,
                 hit=hit, radius=T.RADIUS_SM)
    _icon_button(canvas, app, "win_max", max_cx, cy, "restore" if app.maximized else "maximize",
                 app.toggle_maximize, hit=hit, radius=T.RADIUS_SM)
    _icon_button(canvas, app, "win_close", close_cx, cy, "close", app.close_window,
                 hover_color=T.TEXT_ON_ACCENT, hover_bg=T.DANGER, hit=hit, radius=T.RADIUS_SM)


def draw_strip(canvas, app, width, snapshot):
    top = T.TOPBAR_H
    bottom = T.TOPBAR_H + T.STRIP_H
    canvas.create_rectangle(0, top, width, bottom,
                            fill=W.mix(T.BG_TOP, T.TOPBAR_BG, 0.38), outline="")
    canvas.create_line(0, top, width, top, fill=T.STRIP_BORDER, width=1)
    canvas.create_line(0, bottom, width, bottom, fill=T.STRIP_BORDER, width=1)
    recent = list(snapshot.get("recent", []))[:T.STRIP_MAX_TILES] if snapshot else []
    x = T.BRAND_X
    y = T.STRIP_TOP
    size = T.STRIP_TILE
    for index, project in enumerate(recent):
        pid = project.get("id")
        tag = f"strip_proj_{index}"
        title = str(project.get("name") or "未命名工程")
        top_color, bottom_color = T.PROJECT_GRADIENTS[index % len(T.PROJECT_GRADIENTS)]
        W.gradient_rect(canvas, x, y, x + size, y + size, T.RADIUS_TILE_LG,
                        top_color, bottom_color, steps=16, tags=(tag,))
        if index == 0:
            W.round_rect(canvas, x, y, x + size, y + size, T.RADIUS_TILE_LG, fill="",
                         outline=T.ACCENT_BRIGHT, width=2, tags=(tag,))
        W.draw_text(canvas, x + size / 2, y + size / 2 - 1, title.strip()[:1].upper() or "?",
                    T.FONT_TILE_INITIAL, T.TEXT_ON_ACCENT, anchor="center", tags=(tag,))
        W.bind_click(canvas, tag, lambda project_id=pid: app.open_project(project_id))
        x += size + T.STRIP_TILE_GAP
    add_tag = "strip_add"
    add_bg = add_tag + "__bg"
    W.round_rect(canvas, x, y, x + size, y + size, T.RADIUS_TILE_LG,
                 fill=T.CARD_INSET, outline=T.CARD_BORDER, width=1, tags=(add_tag, add_bg))
    draw_icon(canvas, "plus", x + size / 2, y + size / 2, T.TOPBAR_ICON_SIZE, T.TEXT_SECONDARY,
              tags=(add_tag,))
    W.bind_click(canvas, add_tag, app.choose_files, hover_tag=add_bg,
                 hover_fill=T.CARD_BG_ALT, normal_fill=T.CARD_INSET)
    return x + size


ABOUT_TEXT = f"{APP_NAME} v{__version__} · 夜航蓝界面 · 本地离线整理"
