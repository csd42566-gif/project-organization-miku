"""RIFX / IFF chunk 解析：.aep 二进制工程文件的底层容器。

After Effects 的 .aep 是递增的 RIFX（IFF）容器：
    'RIFX' <uint32 size> 'Egg!' 然后是若干 chunk。
chunk 结构为 4 字节标签 + 4 字节长度 + 数据；LIST/RIFX 这类容器 chunk
的数据前 4 字节是子类型。

工程文件里偶尔会有对齐字节或非标准数据，因此解析器在遇到不合法的
标签时按字节滑动重新同步，保证不会因为局部数据损坏而整份失败。
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from typing import Iterator

TAG_RE = re.compile(rb"[A-Za-z][A-Za-z0-9 ]{3}")
CONTAINER_TAGS = frozenset({b"LIST", b"RIFX"})


@dataclass(slots=True)
class Chunk:
    """一个 IFF chunk。"""

    offset: int
    tag: str
    size: int
    payload_start: int
    payload_end: int
    depth: int
    subtype: str = ""
    parent: int = -1

    @property
    def is_container(self) -> bool:
        return self.tag in ("LIST", "RIFX")


def read_header(data: bytes) -> tuple[bool, str]:
    """返回 (是否为 RIFX 容器, 容器子类型)。"""
    if len(data) < 12 or data[:4] != b"RIFX":
        return False, ""
    return True, data[8:12].decode("latin1", "replace")


def walk(data: bytes, start: int = 12, end: int | None = None, max_depth: int = 96) -> list[Chunk]:
    """按文档顺序枚举所有 chunk（含嵌套）。"""
    limit_total = len(data) if end is None else min(end, len(data))
    chunks: list[Chunk] = []
    stack: list[tuple[int, int, int, int]] = [(start, limit_total, 0, -1)]
    while stack:
        pos, limit, depth, parent = stack.pop()
        while pos + 8 <= limit:
            tag = data[pos : pos + 4]
            size = struct.unpack(">I", data[pos + 4 : pos + 8])[0]
            if not TAG_RE.fullmatch(tag) or size > limit - pos - 8:
                pos += 1
                continue
            payload_start = pos + 8
            payload_end = payload_start + size
            subtype = ""
            if tag in CONTAINER_TAGS and size >= 4:
                subtype = data[payload_start : payload_start + 4].decode("latin1", "replace")
            chunks.append(
                Chunk(
                    offset=pos,
                    tag=tag.decode("latin1"),
                    size=size,
                    payload_start=payload_start,
                    payload_end=payload_end,
                    depth=depth,
                    subtype=subtype,
                    parent=parent,
                )
            )
            if tag in CONTAINER_TAGS and size >= 4 and depth < max_depth:
                stack.append((payload_start + 4, payload_end, depth + 1, pos))
            pos = payload_end + (size & 1)
    return chunks


def children_of(data: bytes, chunk: Chunk) -> list[Chunk]:
    """列出某个容器 chunk 的直接子 chunk，且忽略已损坏的字节。"""
    if not chunk.is_container:
        return []
    return [c for c in walk(data, chunk.payload_start + 4, chunk.payload_end, 0) if c.depth == 0]


def payload(data: bytes, chunk: Chunk) -> bytes:
    return data[chunk.payload_start : chunk.payload_end]


def decode_text(raw: bytes) -> str:
    """解码 Utf8 chunk 的数据；兼容"数据本身又是一个小 chunk"的情况。"""
    if raw[:4] == b"Utf8" and len(raw) >= 8:
        size = struct.unpack(">I", raw[4:8])[0]
        raw = raw[8 : 8 + size]
    for encoding in ("utf-8", "latin1"):
        try:
            return raw.decode(encoding).replace("\x00", "").strip()
        except UnicodeDecodeError:
            continue
    return ""


def find_by_tag(chunks: list[Chunk], tag: str) -> list[Chunk]:
    return [c for c in chunks if c.tag == tag]


def utf8_strings(data: bytes, chunks: list[Chunk]) -> Iterator[tuple[Chunk, str]]:
    for chunk in chunks:
        if chunk.tag == "Utf8":
            text = decode_text(payload(data, chunk))
            if text:
                yield chunk, text
