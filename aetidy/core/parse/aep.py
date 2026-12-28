"""解析二进制 .aep 工程（RIFX）。

可以稳定取出：容器信息、AE 版本、XMP 时间戳、工程条目树
（文件夹 / 合成 / 素材 / 纯色）、每个合成的图层数量与用到的效果、
链接素材路径与丢失情况、工程使用的效果与插件标识。

说明：合成分辨率/时长等设置在 .aep 里是版本相关的私有结构，
二进制工程中不做猜测；需要精确值时用工具内置的 AE 脚本导出 JSON
（界面里的"导出 AE 脚本"）再导入，或直接解析 .aepx。
"""

from __future__ import annotations

import bisect
import json
import os
import re
import struct
from pathlib import Path

from ..media import classify, media_ext_pattern, resolve_all
from ..model import CompInfo, FootageInfo, ProjectInfo
from .rifx import Chunk, decode_text, read_header, walk

MAX_FULL_PARSE = 512 * 1024 * 1024

# 媒体扩展名正则从 core.media 的唯一事实源派生（v4 在这里手抄过一份，乱源 #6）
MEDIA_EXT_RE = media_ext_pattern()
PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\[^\\/]+[\\/]|/[Vv]olumes/|/Users/)")
# AE 把素材的真实路径存在 alas/alis（别名）chunk 里的 JSON 片段中
ALIAS_PATH_RE = re.compile(rb'"fullpath"\s*:\s*"((?:[^"\\]|\\.)*)"')
MEDIA_ITEM_TYPES = frozenset({2, 3, 6, 7, 8})

CREATOR_RE = re.compile(r"<xmp:CreatorTool>(.*?)</xmp:CreatorTool>", re.DOTALL)
CREATE_RE = re.compile(r"<xmp:CreateDate>(.*?)</xmp:CreateDate>", re.DOTALL)
MODIFY_RE = re.compile(r"<xmp:ModifyDate>(.*?)</xmp:ModifyDate>", re.DOTALL)
AGENT_RE = re.compile(r"<stEvt:softwareAgent>(.*?)</stEvt:softwareAgent>", re.DOTALL)


class UnsupportedProject(Exception):
    """不是可识别的 .aep 工程文件。"""


def _head_payload(chunks: list[Chunk], data: bytes) -> bytes:
    for chunk in chunks:
        if chunk.tag == "head" and chunk.depth == 0:
            return data[chunk.payload_start : chunk.payload_end]
    return b""


def _decode_version(head: bytes) -> str:
    """从 head chunk 推断 AE 版本。"""
    if len(head) >= 4:
        candidate = struct.unpack(">H", head[2:4])[0]
        if 16 <= candidate <= 45:
            return f"AE {candidate}.x（推断）"
    return ""


def _xmp_metadata(data: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    start = data.rfind(b"<x:xmpmeta")
    if start < 0:
        return result
    end = data.find(b"</x:xmpmeta>", start)
    block = data[start : end if end > 0 else start + 20000].decode("utf-8", "replace")
    creator = CREATOR_RE.search(block)
    if creator:
        result["creator"] = creator.group(1).strip()
    agents = AGENT_RE.findall(block)
    if agents:
        result["agent"] = agents[-1].strip()
    create = CREATE_RE.search(block)
    if create:
        result["created"] = create.group(1).strip()
    modify = MODIFY_RE.search(block)
    if modify:
        result["modified"] = modify.group(1).strip()
    return result


def _alias_paths(payload: bytes) -> list[str]:
    """从 alas/alis chunk 数据里取出原始素材路径。"""
    found: list[str] = []
    for match in ALIAS_PATH_RE.finditer(payload):
        raw = match.group(1)
        try:
            value = json.loads('"' + raw.decode("utf-8") + '"')
        except (UnicodeDecodeError, ValueError):
            value = raw.decode("utf-8", "replace")
        value = (value or "").strip().strip('"')
        if value and value not in found:
            found.append(value)
    return found


def normalize_app_name(text: str) -> str:
    """把 "Adobe After Effects 2025 (Windows)" 规范成 "After Effects 2025"。"""
    value = (text or "").strip()
    if not value:
        return ""
    value = re.sub(r"\s*\(.*?\)\s*$", "", value)
    value = re.sub(r"^Adobe\s+", "", value, flags=re.IGNORECASE)
    return value.strip()


def _media_kind(path: str) -> str:
    """素材类型；没有扩展名的多半是图片序列目录。"""
    stripped = path.rstrip("\\/")
    if not os.path.splitext(stripped)[1]:
        return "序列"
    return classify(stripped)


def _item_names(data: bytes, chunks: list[Chunk]) -> list[tuple[Chunk, dict]]:
    """把每个 LIST Item 解析成 (chunk, 字段) 列表。

    v4 对每个 Item 把全部 chunk 线性扫两遍（平方级，bug 台账 #6）；
    这里预建「父 -> 直接子」映射与按 offset 的二分索引，整体线性化。
    """
    children_by_parent: dict[int, list[Chunk]] = {}
    for c in chunks:
        children_by_parent.setdefault(c.parent, []).append(c)
    offsets = [c.offset for c in chunks]

    items: list[tuple[Chunk, dict]] = []
    for chunk in chunks:
        if chunk.tag != "LIST" or chunk.subtype != "Item":
            continue
        fields: dict = {
            "id": 0,
            "parent": 0,
            "type": 0,
            "name": "",
            "layers": 0,
            "effects": [],
            "media": [],
            "media_names": [],
            "name_offset": -1,
        }
        for child in children_by_parent.get(chunk.offset, ()):
            if child.tag == "iide":
                fields["id"] = struct.unpack("<I", data[child.payload_start : child.payload_start + 4])[0]
            elif child.tag == "idpc":
                fields["parent"] = struct.unpack("<I", data[child.payload_start : child.payload_start + 4])[0]
            elif child.tag == "idta" and child.size >= 21:
                fields["type"] = struct.unpack(">H", data[child.payload_start : child.payload_start + 2])[0]
            elif child.tag == "Utf8" and not fields["name"]:
                fields["name"] = decode_text(data[child.payload_start : child.payload_end])
                fields["name_offset"] = child.offset
            elif child.tag == "LIST" and child.subtype == "Layr":
                fields["layers"] += 1
        # 条目内部的效果与素材路径（覆盖整个条目 payload 区间）
        is_footage = fields["type"] in MEDIA_ITEM_TYPES
        lo = bisect.bisect_left(offsets, chunk.payload_start)
        hi = bisect.bisect_left(offsets, chunk.payload_end)
        for child in chunks[lo:hi]:
            payload = data[child.payload_start : child.payload_end]
            if child.tag in ("alas", "alis") and is_footage:
                for value in _alias_paths(payload):
                    if value not in fields["media"]:
                        fields["media"].append(value)
            elif child.tag == "fnam":
                text = decode_text(payload)
                if text:
                    if MEDIA_EXT_RE.search(text) or PATH_RE.search(text):
                        if text not in fields["media"]:
                            fields["media_names"].append(text)
                    else:
                        fields["effects"].append(text)
            elif is_footage and child.tag == "Utf8" and child.offset != fields["name_offset"]:
                text = decode_text(payload)
                if not text or not MEDIA_EXT_RE.search(text):
                    continue
                if PATH_RE.search(text):
                    if text not in fields["media"]:
                        fields["media_names"].append(text)
                else:
                    if text not in fields["media_names"]:
                        fields["media_names"].append(text)
        if not fields["media"] and is_footage:
            # 二进制工程里有时只记录文件名，没有完整路径
            fields["media"] = fields["media_names"][:1]
        # 文件夹条目里会聚合子条目的路径，避免重复统计
        if fields["type"] in (1, 5):
            fields["media"] = []
        fields.pop("media_names", None)
        fields.pop("name_offset", None)
        items.append((chunk, fields))
    return items


def _global_effects(data: bytes, chunks: list[Chunk], item_ranges: list[tuple[int, int]]) -> tuple[list[str], list[str]]:
    """工程级效果名与插件标识（pjef）。"""
    by_offset = {c.offset: c for c in chunks}

    def inside_item(chunk: Chunk) -> bool:
        parent = chunk.parent
        while parent != -1:
            if any(start <= parent < end for start, end in item_ranges):
                return True
            parent = by_offset[parent].parent if parent in by_offset else -1
        return False

    names: list[str] = []
    matches: list[str] = []
    for chunk in chunks:
        if chunk.tag == "fnam" and not inside_item(chunk):
            text = decode_text(data[chunk.payload_start : chunk.payload_end])
            if text and not MEDIA_EXT_RE.search(text) and text not in names:
                names.append(text)
        elif chunk.tag == "pjef":
            text = decode_text(data[chunk.payload_start : chunk.payload_end])
            if text and text not in matches:
                matches.append(text)
    return names, matches


def _candidate_media_strings(data: bytes, chunks: list[Chunk]) -> list[str]:
    """兜底：扫描所有 Utf8 文本里像素材路径的字符串。"""
    found: list[str] = []
    for chunk in chunks:
        if chunk.tag != "Utf8":
            continue
        text = decode_text(data[chunk.payload_start : chunk.payload_end])
        if not text or len(text) > 512:
            continue
        if (MEDIA_EXT_RE.search(text) or PATH_RE.search(text)) and text not in found:
            found.append(text)
    return found


def _global_alias_paths(data: bytes, chunks: list[Chunk]) -> list[str]:
    """整份文件里所有别名路径（兜底用）。"""
    found: list[str] = []
    for chunk in chunks:
        if chunk.tag not in ("alas", "alis"):
            continue
        for value in _alias_paths(data[chunk.payload_start : chunk.payload_end]):
            if value not in found:
                found.append(value)
    return found


def read_aep(path: str | Path, *, resolve_media: bool = True) -> ProjectInfo:
    path = Path(path)
    stat = path.stat()
    info = ProjectInfo(
        path=str(path.resolve()),
        name=path.stem,
        ext=path.suffix.lower(),
        size=stat.st_size,
        mtime=stat.st_mtime,
        ctime=stat.st_ctime,
        container="aep",
    )
    if stat.st_size > MAX_FULL_PARSE:
        info.warnings.append("工程文件过大，仅读取头部信息。")
        with path.open("rb") as fh:
            head = fh.read(1024 * 1024)
        is_rifx, _ = read_header(head)
        if not is_rifx:
            raise UnsupportedProject(f"{path.name} 不是有效的 After Effects 工程")
        info.ae_version = _decode_version(_head_payload(walk(head), head))
        return info

    data = path.read_bytes()
    is_rifx, subtype = read_header(data)
    if not is_rifx or subtype != "Egg!":
        raise UnsupportedProject(f"{path.name} 不是有效的 After Effects 工程")

    chunks = walk(data)
    if not chunks:
        raise UnsupportedProject(f"{path.name} 结构无法解析")

    info.ae_version = _decode_version(_head_payload(chunks, data))
    meta = _xmp_metadata(data)
    info.created = meta.get("created", "")
    info.modified = meta.get("modified", "")
    creator = normalize_app_name(meta.get("agent") or meta.get("creator") or "")
    if creator:
        info.ae_version = creator
    elif not info.ae_version:
        info.warnings.append("工程内未记录版本信息。")

    items = _item_names(data, chunks)
    item_ranges = [(c.payload_start, c.payload_end) for c, _ in items]
    media_seen: list[str] = []
    for chunk, fields in items:
        kind_id = fields["type"]
        if kind_id == 4:
            info.comps.append(
                CompInfo(
                    name=fields["name"] or f"合成 {fields['id']}",
                    item_id=fields["id"],
                    layer_count=fields["layers"],
                    effects=list(dict.fromkeys(fields["effects"])),
                )
            )
            info.layer_count += fields["layers"]
        elif kind_id == 1 or kind_id == 5:
            info.folder_count += 1
        elif kind_id == 7:
            if not fields["media"]:
                info.solid_count += 1
        if fields.get("media"):
            for candidate in fields["media"]:
                if candidate not in media_seen:
                    media_seen.append(candidate)
                    name = Path(candidate.replace("\\", "/")).name
                    info.footages.append(
                        FootageInfo(
                            name=name,
                            source_path=candidate,
                            kind=_media_kind(candidate),
                        )
                    )
    info.item_count = len(items)

    effects, matches = _global_effects(data, chunks, item_ranges)
    info.effects = effects
    for match in matches:
        label = f"{match}（插件）"
        if label not in info.effects:
            info.effects.append(label)

    if not info.footages:
        candidates = _global_alias_paths(data, chunks) or _candidate_media_strings(data, chunks)
        for candidate in candidates:
            name = Path(candidate.replace("\\", "/")).name
            if not name:
                continue
            if candidate in media_seen:
                continue
            if not MEDIA_EXT_RE.search(candidate) and not PATH_RE.search(candidate):
                continue
            media_seen.append(candidate)
            info.footages.append(
                FootageInfo(name=name, source_path=candidate, kind=_media_kind(candidate))
            )

    if resolve_media:
        resolve_all(info)
    return info
