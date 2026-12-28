"""效果/插件说明库：鼠标停在插件上时告诉用户"这是干什么的"。

按"关键字 → 说明"匹配，命中即可；查不到就按厂商给一句通用说明。
"""

from __future__ import annotations

import re

# (匹配关键字, 中文名, 分类, 说明)
EFFECTS: list[tuple[tuple[str, ...], str, str, str]] = [
    # ---- 常见第三方插件 ----
    (("particular", "tc particular"), "Trapcode Particular", "粒子", "三维粒子系统，做烟雾、火焰、光点、粒子特效。"),
    (("form", "tc form"), "Trapcode Form", "粒子", "用粒子/网格构成形态，做抽象线条、波形、科技感背景。"),
    (("mir", "tc mir"), "Trapcode Mir", "三维", "快速生成三维地形、水面、抽象几何。"),
    (("shine", "tc shine"), "Trapcode Shine", "光效", "体积光/放射光线，做阳光、扫光。"),
    (("starglow", "tc starglow"), "Trapcode Starglow", "光效", "星光十字光斑，做亮部星芒。"),
    (("3d stroke", "tc 3d stroke"), "Trapcode 3D Stroke", "描边", "路径三维描边，常配 Particular 做流光线条。"),
    (("tao", "tc tao"), "Trapcode Tao", "三维", "沿路径生成三维几何/挤出。"),
    (("sound keys", "tc sound keys"), "Trapcode Sound Keys", "工具", "按音频节拍输出关键帧，做音频驱动动画。"),
    (("echospace", "tc echospace"), "Trapcode Echospace", "风格化", "多层延时阵列，做残影/复制排列。"),
    (("optical flares", "videocopilot", "vc orb", "vcp"), "Video Copilot Optical Flares", "光效", "镜头光晕/耀斑，做真实镜头光斑。"),
    (("element 3d", "element3d", "e3d"), "Element 3D", "三维", "在 AE 里做 3D 模型渲染、材质与挤出。"),
    (("saber",), "Video Copilot Saber", "光效", "能量光剑/发光描边，做霓虹、电弧。"),
    (("twitch",), "Video Copilot Twitch", "风格化", "抖动/故障风（Glitch）动效。"),
    (("deep glow",), "Deep Glow", "光效", "更好看的高光溢出（Bloom），比自带发光更柔和。"),
    (("looks", "mb look", "magic bullet"), "Magic Bullet Looks", "调色", "一站式调色/风格化预设面板。"),
    (("denoiser",), "Magic Bullet Denoiser", "降噪", "视频降噪。"),
    (("cosmo",), "Magic Bullet Cosmo", "人物", "人像美颜、磨皮。"),
    (("bcc", "boris"), "Boris BCC 系列", "综合", "Boris FX 全家桶：模糊、抠像、变形、光效等几十种效果。"),
    (("s_", "sapphire"), "Sapphire 系列", "综合", "GenArts Sapphire：光效、风格化、转场等大量效果。"),
    (("ft-", "final effect"), "ft- 系列", "综合", "国内常用的效果包（暗角、曝光等）。"),
    (("hitfilm", "fxhome"), "FXHOME HitFilm 系列", "综合", "HitFilm 的 AE 效果包：光效、故障、镜头等。"),
    (("red giant", "universe"), "Red Giant Universe", "综合", "Red Giant 的效果合集，含发光、复古、转场。"),
    (("duik",), "Duik", "脚本", "角色绑定/动画脚本，做骨骼与 IK。"),
    (("mocha",), "Mocha", "跟踪", "平面跟踪与遮罩，做屏幕替换、去除物体。"),
    (("newton",), "Newton", "物理", "二维刚体物理模拟（脚本）。"),
    (("aejuice",), "AEJuice 系列", "综合", "AEJuice 的预设/效果包。"),
    (("pess", "pedg", "apedg"), "PERP / PESS 系列", "综合", "常见第三方效果包（投影、透视等）。"),

    # ---- AE 自带常用效果（中英文都列一下）----
    (("curves", "曲线"), "曲线 Curves", "颜色校正", "用曲线调整亮度与颜色。"),
    (("levels", "色阶"), "色阶 Levels", "颜色校正", "调黑场/白场与中间调。"),
    (("hue/saturation", "hue saturation", "色相/饱和度"), "色相/饱和度", "颜色校正", "调整色相、饱和度与明度。"),
    (("color balance", "颜色平衡"), "颜色平衡", "颜色校正", "按阴影/中间调/高光分别调色。"),
    (("lumé", "lumetri", "lumetri color"), "Lumetri 颜色", "颜色校正", "类 PR 的综合调色面板。"),
    (("exposure", "曝光"), "曝光 Exposure", "颜色校正", "调整曝光与对比。"),
    (("brightness", "亮度"), "亮度与对比度", "颜色校正", "基础亮度对比调整。"),
    (("fill", "填充"), "填充 Fill", "生成", "用纯色填充图层。"),
    (("tint", "着色"), "着色 Tint", "颜色校正", "把画面映射到两种颜色。"),
    (("change to color", "更改为颜色", "change color"), "更改为颜色", "颜色校正", "把某个颜色替换成另一个颜色。"),
    (("tritone", "三色调"), "三色调 Tritone", "颜色校正", "用三种颜色做映射调色。"),
    (("fractal noise", "分形杂色"), "分形杂色 Fractal Noise", "生成", "程序化噪声，做云、火、纹理、置换源。"),
    (("turbulent noise", "湍流杂色"), "湍流杂色", "生成", "更平滑的噪声，做流动纹理。"),
    (("gradient ramp", "梯度渐变"), "梯度渐变", "生成", "线性/径向渐变。"),
    (("ramp",), "渐变 Ramp", "生成", "基础渐变生成。"),
    (("radio waves", "无线电波"), "无线电波", "生成", "环形波纹/涟漪。"),
    (("grid", "网格"), "网格 Grid", "生成", "生成网格线。"),
    (("checkerboard", "棋盘"), "棋盘", "生成", "生成棋盘格。"),
    (("cell pattern", "单元格图案"), "单元格图案", "生成", "蜂窝/细胞状图案。"),
    (("lens flare", "镜头光晕"), "镜头光晕", "生成", "AE 自带的光晕。"),
    (("light factory", "灯光工厂"), "灯光工厂", "光效", "加装的光效插件，做多种灯光/光晕。"),
    (("glow", "发光"), "发光 Glow", "风格化", "亮部溢出光晕。"),
    (("blur", "模糊"), "模糊 Blur", "模糊锐化", "各种模糊（高斯/方框/定向/径向）。"),
    (("sharpen", "锐化"), "锐化", "模糊锐化", "提升边缘对比。"),
    (("drop shadow", "投影"), "投影 Drop Shadow", "透视/风格化", "给图层加投影。"),
    (("tile", "动态拼贴"), "动态拼贴 Offset/Tile", "风格化", "平铺/偏移图层，做无缝循环。"),
    (("venetian", "百叶窗"), "百叶窗 Venetian Blinds", "转场", "条纹式过渡。"),
    (("linear wipe", "线性擦除"), "线性擦除", "转场", "线性擦除过渡。"),
    (("gradient wipe", "渐变擦除"), "渐变擦除", "转场", "按渐变形状擦除。"),
    (("displacement map", "置换图"), "置换图", "变形", "用另一图层（如噪声）扰动画面。"),
    (("mesh warp", "网格变形"), "网格变形", "变形", "拖网格点做局部变形。"),
    (("optics compensation", "光学补偿"), "光学补偿", "变形", "修正/模拟广角畸变。"),
    (("repeater", "repeTile", "重复"), "重复 Repeater/Tile", "风格化", "复制排列图层内容。"),
    (("posterize time", "抽帧"), "抽帧 Posterize Time", "时间", "降低帧率做定格/卡顿感。"),
    (("echo", "残影"), "残影 Echo", "时间", "多层延时叠加，做残影/运动拖尾。"),
    (("motion blur", "运动模糊"), "运动模糊", "时间", "给运动物体加模糊。"),
    (("roughen", "毛边"), "毛边 Roughen Edges", "风格化", "让边缘粗糙，做手绘/做旧感。"),
    (("mosaic", "马赛克"), "马赛克", "风格化", "像素化遮挡。"),
    (("find edges", "查找边缘"), "查找边缘", "风格化", "提取轮廓线。"),
    (("cc repeater", "cc repetile"), "CC 系列（重复/拼贴）", "风格化", "Cycore 效果：重复拼贴。"),
    (("cc ball action", "cc lens", "cc scale wipe", "cc composite", "cc"), "CC / Cycore 系列", "综合", "AE 自带的一批第三方效果（Cycore FX）。"),
    (("polar coordinates", "极坐标"), "极坐标", "变形", "直角坐标与极坐标互转（做圆形展开）。"),
    (("warp", "变形"), "变形 Warp", "变形", "弧形/波浪等整体变形。"),
    (("alpha levels", "alpha 级别"), "Alpha 级别", "抠像", "调整透明通道的级别。"),
    (("keylight",), "Keylight", "抠像", "专业绿幕抠像。"),
    (("extract", "提取"), "提取 Extract", "抠像", "按亮度提取通道做遮罩。"),
    (("linear color key", "线性颜色键"), "线性颜色键", "抠像", "按颜色做透明。"),
    (("minimax",), "最小值/最大值", "遮罩", "缩小或放大遮罩（描边、变胖瘦）。"),
    (("simple choker", "简单阻塞"), "简单阻塞", "遮罩", "收缩/扩张遮罩边缘。"),
    (("matte choker", "遮罩阻塞"), "遮罩阻塞", "遮罩", "更精细的遮罩边缘处理。"),
    (("grow bounds", "扩大范围"), "扩大范围", "遮罩", "扩大图层边界，避免边缘被裁掉。"),
    (("threshold", "阈值"), "阈值", "风格化", "黑白二值化。"),
    (("alpha matte", "设置遮罩"), "设置遮罩/轨道遮罩", "遮罩", "用另一图层做透明参考。"),
    (("3d channel extract", "3d 通道提取"), "3D 通道提取", "三维", "读出深度/Z 通道信息。"),
    (("depth", "景深"), "景深", "三维", "按深度做虚化。"),
]

VENDOR_LABEL = {
    "ADBE 内置": "Adobe 自带效果",
    "Boris BCC": "Boris FX 出品（BCC 系列）",
    "Magic Bullet": "Red Giant / Magic Bullet 出品",
    "Sapphire": "Boris FX Sapphire 出品",
    "FXHOME": "FXHOME（HitFilm）出品",
    "Trapcode": "Red Giant Trapcode 出品",
    "Red Giant": "Red Giant 出品",
    "Video Copilot": "Video Copilot 出品",
    "Element 3D": "Video Copilot 出品",
    "Optical Flares": "Video Copilot 出品",
    "Duik": "第三方脚本",
    "Mocha": "跟踪/遮罩工具",
}


def describe_effect(name: str) -> dict[str, str]:
    """给一个效果/插件名，返回 {name, category, desc, source}。"""
    text = (name or "").strip()
    lower = text.lower()
    marked_plugin = ("（插件）" in text) or ("(插件)" in text)
    for keys, label, category, desc in EFFECTS:
        if any(key in lower for key in keys):
            is_plugin = marked_plugin or category in (
                "粒子", "光效", "三维", "调色", "跟踪", "物理", "降噪", "人物", "脚本"
            )
            return {
                "name": label,
                "category": category,
                "desc": desc,
                "source": "第三方插件" if is_plugin else "AE 自带 / 常用效果",
            }
    # 没收录：按名字猜一下来源
    unknown_plugin = marked_plugin
    return {
        "name": text or "未知效果",
        "category": "插件" if unknown_plugin else "效果",
        "desc": (
            "没收录的第三方插件：一般是某个效果包里的一个效果，"
            "可以在 AE 的效果面板里搜同名查看它属于哪一套。"
            if unknown_plugin
            else "AE 自带或常用效果，具体作用可在 AE 效果控件里查看。"
        ),
        "source": "第三方插件" if unknown_plugin else "AE 自带 / 常用效果",
    }


def is_effect_name(name: str) -> bool:
    """粗略判断一个树节点是不是"效果/插件"（没有本地路径的那种）。"""
    return "插件" in (name or "") or bool(re.search(r"（插件）$", (name or "").strip()))
