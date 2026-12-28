"""生成用于自检/测试的最小 .aep、.aepx 样本工程。

这些样本严格按 After Effects 的 RIFX chunk 结构排列，因此既能验证
解析器，也能在没有真实工程时跑通完整流程。
"""

from __future__ import annotations

import struct
import json
from pathlib import Path

TYPE_FOLDER = 1
TYPE_FOOTAGE = 2
TYPE_COMP = 4
TYPE_SOLID = 7


def chunk(tag: bytes, payload: bytes) -> bytes:
    padded = payload + (b"\x00" if len(payload) % 2 else b"")
    return tag + struct.pack(">I", len(payload)) + padded


def container(subtype: bytes, body: bytes) -> bytes:
    return chunk(b"LIST", subtype + body)


def utf8_chunk(text: str) -> bytes:
    return chunk(b"Utf8", text.encode("utf-8"))


def fnam_chunk(text: str) -> bytes:
    """fnam 的数据本身是一个 Utf8 chunk（与 AE 一致）。"""
    return chunk(b"fnam", utf8_chunk(text))


def alias_chunk(path: str) -> bytes:
    """alas（别名）chunk：AE 把素材真实路径存在这里的 JSON 片段中。"""
    payload = (
        '{"ascendcount_base":1,"ascendcount_target":1,"fullpath":'
        + json.dumps(path, ensure_ascii=False)
        + ',"platform":1,"server_name":"PC","server_volume_name":"D disk","target_is_folder":false}'
    ).encode("utf-8")
    return chunk(b"alas", payload)


def item_chunk(item_id: int, type_id: int, name: str, body: bytes = b"", alias: str = "") -> bytes:
    idta = bytearray(84)
    idta[0:2] = struct.pack(">H", type_id)
    idta[18:21] = item_id.to_bytes(3, "big")
    parts = [
        chunk(b"iide", struct.pack("<I", item_id)),
        chunk(b"idpc", struct.pack("<I", 1) + b"\x00\x00\x00\x00"),
        chunk(b"idta", bytes(idta)),
        utf8_chunk(name),
    ]
    if alias:
        parts.append(alias_chunk(alias))
    return container(b"Item", b"".join(parts) + body)


def layer_chunk(index: int) -> bytes:
    lhd3 = chunk(b"lhd3", struct.pack(">I", index) + b"\x00" * 48)
    return container(b"Layr", lhd3)


def make_aep(
    path: str | Path,
    *,
    project_name: str = "样本工程",
    comps: list[tuple[str, int]] | None = None,
    media: list[str] | None = None,
    effects: list[str] | None = None,
    ae_major: int = 25,
    created: str = "2024-05-01T10:00:00+08:00",
) -> str:
    """写出一个结构合规的最小 .aep 文件。"""
    comps = comps or [("主合成", 3), ("片头", 2)]
    media = media if media is not None else [r"D:\素材\背景.mp4"]
    effects = effects or ["Curves", "Fractal Noise"]

    head = chunk(b"head", struct.pack(">HH", 0x5D, ae_major) + b"\x0b\x10\x0e\x01" + b"\x00" * 12)
    svap = chunk(b"svap", b"\x0b\x10\x0e\x01")

    effect_defs = b"".join(container(b"sspc", fnam_chunk(name)) for name in effects)
    pjef = container(b"pjef", chunk(b"pjef", b"tc Particular\x00"))
    effect_list = container(b"EfDC", effect_defs)

    items = [item_chunk(400, TYPE_FOLDER, "Solids")]
    item_id = 401
    for name, layer_count in comps:
        body = b"".join(layer_chunk(i) for i in range(1, layer_count + 1))
        body += container(b"PRin", b"")
        items.append(item_chunk(item_id, TYPE_COMP, name, body))
        item_id += 1
    for media_path in media:
        body = container(b"sspc", fnam_chunk(Path(media_path).name))
        items.append(
            item_chunk(item_id, TYPE_FOOTAGE, Path(media_path).name, body, alias=media_path)
        )
        item_id += 1
    items.append(item_chunk(item_id, TYPE_SOLID, ""))

    xmp = (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        "<rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">"
        "<rdf:Description xmlns:xmp=\"http://ns.adobe.com/xap/1.0/\">"
        '<xmp:CreatorTool>Adobe After Effects 2025 (Windows)</xmp:CreatorTool>'
        f"<xmp:CreateDate>{created}</xmp:CreateDate>"
        f"<xmp:ModifyDate>{created}</xmp:ModifyDate>"
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
    ).encode("utf-8")

    body = svap + head + pjef + effect_list + b"".join(items) + xmp
    data = b"RIFX" + struct.pack(">I", len(body) + 4) + b"Egg!" + body
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return str(target)


AEPX_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<AfterEffectsProject version="25.0" xmlns="http://www.adobe.com/aftereffects/project">
  <Project name="{name}">
    <Compositions>
{comps}    </Compositions>
    <Footages>
{footages}    </Footages>
    <Folders>
      <Folder name="素材"/>
    </Folders>
  </Project>
</AfterEffectsProject>
"""


def make_aepx(
    path: str | Path,
    *,
    name: str = "XML样本",
    comps: list[tuple[str, int, int, int, float, float]] | None = None,
    media: list[str] | None = None,
) -> str:
    comps = comps or [("主合成", 1920, 1080, 6, 12.0, 25.0)]
    media = media if media is not None else ["素材/logo.png"]
    comp_xml = "".join(
        f'      <Item Type="Composition" id="{index + 1}" name="{comp_name}" '
        f'width="{width}" height="{height}" duration="{duration}" frameRate="{fps}">\n'
        + "".join(f'        <Layer name="图层{i + 1}"/>\n' for i in range(layers))
        + "      </Item>\n"
        for index, (comp_name, width, height, layers, duration, fps) in enumerate(comps)
    )
    footage_xml = "".join(
        f'      <Item Type="Footage" id="{100 + index}" name="{Path(item).name}" file="{item}"/>\n'
        for index, item in enumerate(media)
    )
    text = AEPX_TEMPLATE.format(name=name, comps=comp_xml, footages=footage_xml)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return str(target)


def make_sample_folder(root: str | Path) -> dict[str, str]:
    """在目录里生成一套样本工程（含素材文件），返回生成的路径。"""
    root_path = Path(root)
    root_path.mkdir(parents=True, exist_ok=True)
    media_dir = root_path / "素材"
    media_dir.mkdir(parents=True, exist_ok=True)
    video = media_dir / "背景.mp4"
    video.write_bytes(b"\x00" * 2048)
    image = media_dir / "logo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 512)
    aep = make_aep(
        root_path / "样本工程A.aep",
        project_name="样本工程A",
        comps=[("主合成", 4), ("片头", 3), ("片尾", 2)],
        media=[str(video), str(image), str(media_dir / "缺失素材.mov")],
        effects=["Curves", "Fractal Noise"],
    )
    aep2 = make_aep(
        root_path / "样本工程B.aep",
        project_name="样本工程B",
        comps=[("演示合成", 5)],
        media=[str(image)],
        effects=["Trapcode Particular"],
    )
    aepx = make_aepx(root_path / "样本工程C.aepx", name="样本工程C")
    return {"aep": aep, "aep2": aep2, "aepx": aepx, "video": str(video), "image": str(image)}
