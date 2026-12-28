"""Project Organization（ みく） v5 —— 只负责 AE 工程的整理工具（v4 逻辑理顺后的重写版）。

分层（docs/重构方案-v5.md §1.5）：
  core/     纯逻辑（禁止 import tkinter / aetidy.ui）
  services/ UI 与 core 之间的唯一通道
  ui/       界面与面板
"""

__version__ = "5.0.0a0"
APP_NAME = "Project Organization（ みく）"
APP_SUBTITLE = "AE 工程整理工具"
APP_ID = "ProjectOrganizationMiku"
DEFAULT_CATEGORIES = ["视频", "素材", "插件", "工程文件"]
FALLBACK_CATEGORY = "工程文件"
