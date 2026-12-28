"""素材类型判断与路径解析。

扩展名表是**全项目唯一事实源**（v4 的 aep_reader 里还手抄过一份正则，
即乱源清单第 6 条——v5 一律从这里的表派生，禁止再抄副本）。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .model import FootageInfo, ProjectInfo

VIDEO_EXTS = {
    ".mp4", ".mov", ".avi", ".mkv", ".mxf", ".wmv", ".flv", ".webm", ".r3d",
    ".braw", ".m4v", ".mpg", ".mpeg", ".m2ts", ".mts", ".vob", ".3gp", ".gif",
}
AUDIO_EXTS = {".wav", ".mp3", ".aif", ".aiff", ".aac", ".m4a", ".flac", ".ogg", ".caf", ".wma"}
IMAGE_EXTS = {
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".psd", ".psb", ".ai", ".bmp", ".exr",
    ".tga", ".dpx", ".hdr", ".webp", ".svg", ".pdf", ".eps", ".ico", ".jp2",
}
PROJECT_EXTS = {".aep", ".aepx", ".aepd", ".ffx", ".aex", ".jsx", ".jsxbin", ".mogrt"}
SEQUENCE_EXTS = IMAGE_EXTS  # 序列帧按图片处理

# 脚本类扩展不算"媒体文件"（解析 fnam 时的启发式区分用）
SCRIPT_EXTS = {".jsx", ".jsxbin", ".mogrt"}

# 媒体扩展名 = 视频/音频/图片/工程预设的并集去掉脚本（供 aep 解析的路径启发式派生）
MEDIA_EXTS = (VIDEO_EXTS | AUDIO_EXTS | IMAGE_EXTS | PROJECT_EXTS) - SCRIPT_EXTS

KIND_VIDEO = "视频"
KIND_AUDIO = "音频"
KIND_IMAGE = "图片"
KIND_PROJECT = "工程/预设"
KIND_OTHER = "其他"


def classify(path_or_name: str) -> str:
    ext = os.path.splitext(path_or_name.split("?")[0])[1].lower()
    if ext in VIDEO_EXTS:
        return KIND_VIDEO
    if ext in AUDIO_EXTS:
        return KIND_AUDIO
    if ext in IMAGE_EXTS:
        return KIND_IMAGE
    if ext in PROJECT_EXTS:
        return KIND_PROJECT
    return KIND_OTHER


def media_ext_pattern() -> re.Pattern[str]:
    """媒体扩展名正则（从 MEDIA_EXTS 派生，供解析器判断"长得像素材路径"）。"""
    alts = "|".join(sorted(e.lstrip(".") for e in MEDIA_EXTS))
    return re.compile(rf"\.(?:{alts})$", re.IGNORECASE)


def _candidate_paths(raw: str) -> list[str]:
    raw = (raw or "").strip().strip('"')
    if not raw:
        return []
    normalized = raw.replace("\\", os.sep).replace("/", os.sep)
    candidates = [normalized]
    if normalized.startswith(os.sep) and ":" not in normalized[:3]:
        # Mac 盘符风格路径：/Volumes/xxx/... 或 /Users/...
        candidates.append(normalized.lstrip(os.sep))
    if ":" in normalized[:3]:
        drive = normalized[0].upper()
        rest = normalized[2:]
        candidates.append(f"{drive}:{rest}")
        if drive != "C":
            candidates.append(f"C:{rest}")
    return candidates


def resolve_media_path(raw: str, project_dir: str, *, search_depth: int = 3) -> str:
    """尽最大努力在本地找到素材；找不到返回空字符串。"""
    for candidate in _candidate_paths(raw):
        try:
            # 序列素材在工程里是一个"文件夹"，所以目录也算找到了
            if candidate and (os.path.isfile(candidate) or os.path.isdir(candidate)):
                return os.path.abspath(candidate)
        except (OSError, ValueError):
            continue
    name = os.path.basename((raw or "").replace("\\", "/"))
    if not name:
        return ""
    base = Path(project_dir or ".")
    if not base.is_dir():
        return ""
    # 同目录优先
    direct = base / name
    if direct.is_file():
        return str(direct)
    # 受限深度内按文件名 / 文件夹名查找
    base_len = len(base.parts)
    for root, dirs, files in os.walk(base):
        depth = len(Path(root).parts) - base_len
        if depth >= search_depth:
            dirs[:] = []
        if name in files:
            return os.path.join(root, name)
        if name in dirs:
            return os.path.join(root, name)
    return ""


def build_index(project_dir: str, *, depth: int = 3) -> dict[str, list[str]]:
    """建立"文件名 / 文件夹名 -> 路径"索引，用于批量核对素材。"""
    index: dict[str, list[str]] = {}
    base = Path(project_dir or ".")
    if not base.is_dir():
        return index
    base_len = len(base.parts)
    for root, dirs, files in os.walk(base):
        if len(Path(root).parts) - base_len >= depth:
            dirs[:] = []
        for name in files:
            index.setdefault(name.lower(), []).append(os.path.join(root, name))
        for name in dirs:
            index.setdefault(name.lower(), []).append(os.path.join(root, name))
    return index


def lookup(index: dict[str, list[str]], raw: str) -> str:
    name = os.path.basename((raw or "").replace("\\", "/")).lower()
    if not name:
        return ""
    hits = index.get(name)
    if not hits:
        return ""
    hits.sort(key=len)
    return hits[0]


def resolve_all(info: ProjectInfo) -> None:
    """在磁盘上核对工程素材是否存在（v4 放在 aep_reader；v5 归位到媒体层，
    aep/aepx 两个解析器共用，解析器之间不再互相 import）。"""
    project_dir = str(Path(info.path).parent)
    index: dict[str, list[str]] | None = None
    missing = 0
    for footage in info.footages:
        resolved = ""
        for candidate in (footage.source_path,):
            normalized = candidate.replace("\\", os.sep).replace("/", os.sep)
            try:
                if normalized and (os.path.isfile(normalized) or os.path.isdir(normalized)):
                    resolved = os.path.abspath(normalized)
            except (OSError, ValueError):
                resolved = ""
        if not resolved:
            if index is None:
                index = build_index(project_dir)
            resolved = lookup(index, footage.source_path)
        footage.resolved_path = resolved
        footage.exists = bool(resolved)
        if resolved:
            target = Path(resolved)
            if target.is_dir():
                # 图片序列：把里面所有帧的大小加起来，方便看体积
                total = 0
                frames = 0
                try:
                    for entry in sorted(target.iterdir()):
                        if entry.is_file():
                            frames += 1
                            total += entry.stat().st_size
                            if frames >= 5000:
                                break
                except OSError:
                    pass
                footage.size = total
                footage.frames = frames
            else:
                try:
                    footage.size = target.stat().st_size
                except OSError:
                    footage.size = 0
        else:
            missing += 1
    info.missing_count = missing
