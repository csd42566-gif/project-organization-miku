"""数据结构：工程 / 合成 / 素材 / 媒体引用。"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

ITEM_TYPES: dict[int, str] = {
    0: "未知",
    1: "文件夹",
    2: "素材",
    3: "素材",
    4: "合成",
    5: "文件夹",
    6: "素材",
    7: "素材",
    8: "占位素材",
}


@dataclass
class LayerInfo:
    """合成里的一层：分析「怎么剪的」靠的就是这些时间信息。"""

    name: str = ""
    index: int = 0
    in_point: float = 0.0
    out_point: float = 0.0
    start_time: float = 0.0
    stretch: float = 1.0
    source: str = ""
    parent: str = ""
    adjustment: bool = False
    enabled: bool = True
    three_d: bool = False
    font: str = ""                                       # 文本层用的字体（PostScript 名）
    effects: list[str] = field(default_factory=list)
    # 做了动画的属性：[{"name": "位置", "keys": 3, "expr": false, "first": 0, "last": 2}, ...]
    anim: list[dict] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return max(0.0, float(self.out_point) - float(self.in_point))


@dataclass
class CompInfo:
    name: str = ""
    item_id: int = 0
    layer_count: int = 0
    width: int | None = None
    height: int | None = None
    duration: float | None = None
    frame_rate: float | None = None
    effects: list[str] = field(default_factory=list)
    layers: list[LayerInfo] = field(default_factory=list)


@dataclass
class FootageInfo:
    name: str = ""
    source_path: str = ""
    resolved_path: str = ""
    exists: bool = False
    size: int = 0
    frames: int = 0
    kind: str = "其他"


@dataclass
class ProjectInfo:
    path: str = ""
    name: str = ""
    ext: str = ""
    size: int = 0
    mtime: float = 0.0
    ctime: float = 0.0
    container: str = ""  # aep / aepx / json
    ae_version: str = ""
    created: str = ""
    modified: str = ""
    comps: list[CompInfo] = field(default_factory=list)
    footages: list[FootageInfo] = field(default_factory=list)
    effects: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    note: str = ""
    category: str = ""
    added_at: float = 0.0
    warnings: list[str] = field(default_factory=list)
    item_count: int = 0
    folder_count: int = 0
    solid_count: int = 0
    layer_count: int = 0
    missing_count: int = 0
    scanned_at: float = 0.0
    source: str = "scan"  # scan / json / csv

    @property
    def comp_count(self) -> int:
        return len(self.comps)

    @property
    def footage_count(self) -> int:
        return len(self.footages)

    @property
    def effect_count(self) -> int:
        return len(self.effects)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["comp_count"] = self.comp_count
        data["footage_count"] = self.footage_count
        data["effect_count"] = self.effect_count
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectInfo":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        clean = {k: v for k, v in data.items() if k in known}
        comps = [CompInfo(**c) for c in clean.pop("comps", [])]
        footages = [FootageInfo(**f) for f in clean.pop("footages", [])]
        info = cls(**clean)
        info.comps = comps
        info.footages = footages
        return info
