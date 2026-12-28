"""工作台：左侧品牌区 + 右侧三行四列数据卡片，参照深海军蓝仪表盘版式。"""

from __future__ import annotations

from .. import APP_NAME, APP_SUBTITLE, __version__
from . import home_cards as HC
from . import theme as T
from . import widgets as W


def _draw_hero(c, app, snap, height):
    left, top = T.MARGIN_X, T.MAIN_TOP
    cx = left + T.HERO_W / 2
    cy = top + T.HERO_EMBLEM_Y
    radius = T.HERO_EMBLEM_D / 2
    W.gradient_oval(c, cx, cy, radius, T.EMBLEM_RING, T.EMBLEM_RING_INNER, steps=18)
    W.gradient_oval(c, cx, cy, radius - T.SPACE_3, T.LOGO_GRADIENT[0], T.LOGO_GRADIENT[1],
                    steps=20)
    W.draw_text(c, cx, cy, "M", T.FONT_HERO_TITLE, T.TEXT_ON_ACCENT, anchor="center")
    label_y = cy + radius + T.SPACE_6
    if not snap["ready"]:
        note = "本地工程库 · 读取中…"
    elif snap["scanned_at"]:
        note = f"上次整理 · {snap['last_scan']}"
    else:
        note = "本地工程库 · 尚未整理"
    W.draw_text(c, cx, label_y, note, T.FONT_HERO_SUB, T.TEXT_SECONDARY, anchor="center")
    title_y = label_y + T.SPACE_8 + T.SPACE_7
    brand_lines = APP_NAME.replace("Project ", "Project\n", 1).replace("（", "\n（", 1).splitlines()
    line_height = 30
    for offset, line in enumerate(brand_lines):
        W.draw_text(c, cx, title_y + offset * line_height, line, T.FONT_HERO_TITLE, T.TEXT_PRIMARY,
                    anchor="center")
    W.draw_text(c, cx, title_y + len(brand_lines) * line_height + T.SPACE_3,
                f"{APP_SUBTITLE} · v{__version__}", T.FONT_HERO_SUB, T.TEXT_MUTED, anchor="center")
    dark_y = height - T.BOTTOM_MARGIN - T.HERO_BUTTON_H_SM
    W.draw_button(c, left, dark_y, T.HERO_W, T.HERO_BUTTON_H_SM, "进入工程库  →",
                  kind="dark", tag="home_hero_library", font=T.FONT_BUTTON,
                  command=app.go_library)
    primary_y = dark_y - T.HERO_BUTTON_GAP - T.HERO_BUTTON_H
    label = "正在导入…" if getattr(app, "importing", False) else "＋ 添加工程"
    W.draw_button(c, left, primary_y, T.HERO_W, T.HERO_BUTTON_H, label, kind="primary",
                  tag="home_hero_add", font=T.FONT_BUTTON_LG, command=app.choose_files)


def draw_home(c, app, snapshot, width, height):
    _draw_hero(c, app, snapshot, height)
    grid_x = T.MARGIN_X + T.HERO_W + T.GAP
    grid_w = width - grid_x - T.MARGIN_X
    col_w = (grid_w - (T.GRID_COLS - 1) * T.GAP) / T.GRID_COLS
    total_weight = sum(T.ROW_WEIGHTS)
    usable_h = (height - T.MAIN_TOP - T.BOTTOM_MARGIN
                - (len(T.ROW_WEIGHTS) - 1) * T.GAP)
    rows = []
    cursor = T.MAIN_TOP
    for weight in T.ROW_WEIGHTS:
        row_h = usable_h * weight / total_weight
        rows.append((cursor, row_h))
        cursor += row_h + T.GAP

    def col(i):
        return grid_x + i * (col_w + T.GAP)

    span2 = 2 * col_w + T.GAP
    r0_y, r0_h = rows[0]
    HC.health_card(c, app, snapshot, col(0), r0_y, col_w, r0_h)
    HC.status_card(c, app, snapshot, col(1), r0_y, col_w, r0_h)
    HC.overview_card(c, app, snapshot, col(2), r0_y, span2, r0_h)
    r1_y, r1_h = rows[1]
    for i, card in enumerate((HC.volume_card, HC.comps_card, HC.recent_card, HC.add_card)):
        card(c, app, snapshot, col(i), r1_y, col_w, r1_h)
    r2_y, r2_h = rows[2]
    for i, card in enumerate((HC.theme_card, HC.formats_card, HC.search_card, HC.storage_card)):
        card(c, app, snapshot, col(i), r2_y, col_w, r2_h)
