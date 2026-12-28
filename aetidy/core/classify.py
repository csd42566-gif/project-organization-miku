"""自动分类：把工程归到 视频 / 素材 / 插件 / 工程文件。

规则（按优先级）：
  1. 工程里有视频素材或图片序列  -> 视频
  2. 工程里有图片 / 音频素材      -> 素材
  3. 工程用到第三方插件效果       -> 插件
  4. 其余                        -> 工程文件
用户随时可以在界面里改成任何分类（含自定义分类）。
"""

from __future__ import annotations

import json
from typing import Any, Iterable

from .. import DEFAULT_CATEGORIES, FALLBACK_CATEGORY
from .library import Library

CATEGORY_VIDEO, CATEGORY_MEDIA, CATEGORY_PLUGIN = DEFAULT_CATEGORIES[0], DEFAULT_CATEGORIES[1], DEFAULT_CATEGORIES[2]

# 常见的第三方（非 AE 自带）效果关键字，命中即视为"用到了插件"
PLUGIN_KEYWORDS = (
    "plugins",
    "插件",
    "tc ",
    "trapcode",
    "particular",
    "form",
    "mir",
    "element 3d",
    "element3d",
    "videocopilot",
    "vc orb",
    "saber",
    "bcc",
    "boris",
    "looks",
    "optical flares",
    "duik",
    "s_",
    "twitch",
    "deep glow",
    "aejuice",
    "motion",
    "牛顿",
    "e3d",
)


def looks_like_plugin(name: str) -> bool:
    text = (name or "").lower()
    return any(keyword in text for keyword in PLUGIN_KEYWORDS)


def category_from(kinds: set[str], effects: Iterable[str]) -> str:
    """按素材种类集合 + 效果列表判分类（suggest_category 与批量共用）。"""
    if {"视频", "序列"} & kinds:
        return CATEGORY_VIDEO
    if {"图片", "音频"} & kinds:
        return CATEGORY_MEDIA
    if any(looks_like_plugin(str(effect)) for effect in effects):
        return CATEGORY_PLUGIN
    return FALLBACK_CATEGORY


def suggest_category(footages: Iterable[Any], effects: Iterable[str], *, comp_count: int = 0) -> str:
    kinds = {getattr(item, "kind", "") or (item.get("kind") if isinstance(item, dict) else "") for item in footages}
    kinds.discard("")
    return category_from(kinds, effects)


def auto_categorize(library: Library) -> dict[str, int]:
    """按规则给工程库里的每个工程打上分类，返回各分类数量。

    v4 是逐工程 search → get（每工程 3 查）→ 逐条 set_category 事务（N+1，
    bug 台账 #7）；这里一条 SQL 取回全部判类依据，内存判类，按分类批量 UPDATE。
    """
    rows = library.conn.execute(
        """
        SELECT p.id, p.effects,
               EXISTS (SELECT 1 FROM footages f WHERE f.project_id = p.id
                       AND f.kind IN ('视频', '序列')) AS has_video,
               EXISTS (SELECT 1 FROM footages f WHERE f.project_id = p.id
                       AND f.kind IN ('图片', '音频')) AS has_media
          FROM projects p
        """
    ).fetchall()
    updates: dict[str, list[int]] = {}
    counters: dict[str, int] = {}
    for row in rows:
        kinds: set[str] = set()
        if row["has_video"]:
            kinds.add("视频")
        if row["has_media"]:
            kinds.add("图片")
        try:
            effects = json.loads(row["effects"] or "[]")
        except json.JSONDecodeError:
            effects = []
        category = category_from(kinds, effects)
        updates.setdefault(category, []).append(int(row["id"]))
        counters[category] = counters.get(category, 0) + 1
    with library.write() as conn:
        for category, ids in updates.items():
            for pid in ids:
                conn.execute("UPDATE projects SET category = ? WHERE id = ?", (category, pid))
            conn.execute(
                "INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, 90)", (category,)
            )
        conn.commit()
    return counters
