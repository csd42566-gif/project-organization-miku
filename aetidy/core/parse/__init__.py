"""parse 子包：.aep/.aepx 解析与效果库（主链第②环"看得懂"）。

`reader.read_project` 是对外分派入口；素材落盘核对统一在
`core.media.resolve_all`（aep/aepx 共用，解析器之间不互相 import）。
"""
