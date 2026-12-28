"""解析 XML 工程 .aepx。

.aepx 是 After Effects 的 XML 工程格式。不同版本的元素与属性命名略有
差异，因此这里用"宽容解析"：忽略命名空间、大小写不敏感地读取
Type / name / file 等字段，遇到无法识别的结构也不会失败。
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from ..media import classify, resolve_all
from ..model import CompInfo, FootageInfo, ProjectInfo

COMP_TAGS = {"composition", "comp"}
FOOTAGE_TAGS = {"footage", "file", "moviefootage", "audiofootage", "imagefootage", "solidfootage"}
FOLDER_TAGS = {"folder", "bin"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _attr(element: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for key, value in element.attrib.items():
        if _local(key) in wanted:
            return value
    return ""


def _float(value: str) -> float | None:
    try:
        return float(str(value).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _int(value: str) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def read_aepx(path: str | Path, *, resolve_media: bool = True) -> ProjectInfo:
    path = Path(path)
    stat = path.stat()
    info = ProjectInfo(
        path=str(path.resolve()),
        name=path.stem,
        ext=path.suffix.lower(),
        size=stat.st_size,
        mtime=stat.st_mtime,
        ctime=stat.st_ctime,
        container="aepx",
    )
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        info.warnings.append(f"XML 解析失败：{exc}")
        return info
    root = tree.getroot()
    for element in root.iter():
        tag = _local(element.tag)
        if tag in COMP_TAGS or _attr(element, "type").lower() in COMP_TAGS:
            width = _int(_attr(element, "width", "compwidth", "pixelwidth"))
            height = _int(_attr(element, "height", "compheight", "pixelheight"))
            duration = _float(_attr(element, "duration", "compduration"))
            fps = _float(_attr(element, "framerate", "frameratevalue", "fps"))
            layers = element.findall(".//*")
            layer_count = sum(1 for node in layers if _local(node.tag) in {"layer", "avlayer", "textlayer", "shapelayer", "cameralayer", "lightlayer", "sollayer"})
            info.comps.append(
                CompInfo(
                    name=_attr(element, "name", "compname", "label") or "未命名合成",
                    item_id=_int(_attr(element, "id", "itemid")) or 0,
                    layer_count=layer_count,
                    width=width,
                    height=height,
                    duration=duration,
                    frame_rate=fps,
                )
            )
            info.layer_count += layer_count
        elif tag in FOOTAGE_TAGS or _attr(element, "type").lower() in FOOTAGE_TAGS:
            source = _attr(element, "file", "filename", "path", "src", "fullpath", "sourcepath")
            if not source:
                continue
            name = _attr(element, "name", "filename") or Path(source.replace("\\", "/")).name
            info.footages.append(
                FootageInfo(name=name, source_path=source, kind=classify(source))
            )
        elif tag in FOLDER_TAGS:
            info.folder_count += 1
    info.item_count = len(info.comps) + len(info.footages) + info.folder_count
    creator = _attr(root, "version", "creator", "appversion")
    if creator:
        info.ae_version = f"AE {creator}" if creator[0].isdigit() else creator
    if resolve_media:
        resolve_all(info)
    return info


__all__ = ["read_aepx"]
