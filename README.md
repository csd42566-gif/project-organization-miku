# Project Organization（ みく）

> 本地优先的 After Effects 工程整理与预览工作台。把分散的 `.aep` / `.aepx` 工程收进一个安静、清晰的夜航蓝空间，让每个合成、图层与素材引用都有迹可循。

![Project Organization（ みく）工作台](docs/ui-preview/c-home.png)

当前代码版本：**5.0.0a0**（Windows 桌面端，本地单机运行）。

## 能做什么

- **工作台与工程库**：概览工程数、合成数、图层数、自检状态与最近入库项目；支持名称/路径检索、仅看缺失引用、分页和工程详情。
- **真实工程解析**：读取 After Effects `.aep` / `.aepx` 及常见关联素材，展示工程版本、分类、体积、合成参数、图层数量与素材引用是否在位。
- **先确认，再导入**：选择工程文件或文件夹后，页面会列出本次选择与写入范围；只有确认后才在后台写入本地索引。只读解析，不修改工程。
- **限时撤回**：本次导入新增的索引记录，可在完成后 10 秒内撤回；刷新已有工程、窗口到期或并发写入冲突时不提供误撤回。
- **三种详情预览**：点击顶栏齿轮，在 **A 聚光舞台 / B 沉浸放映舱 / C 内联速览** 之间即时切换。选择会保存到本地数据库，下次启动继续沿用。
  - **A · 聚光舞台**：深蓝遮罩中央的大屏观看，适合专注看单条素材。
  - **B · 沉浸放映舱**：底部升起宽幅面板，左侧播放，右侧在玻璃胶片之间切换同工程素材。
  - **C · 内联速览**：在素材引用列表下方就地展开，不打断检查上下文的节奏。
- **真实媒体与工程操作**：支持浏览器能解码的视频、音频与常见图片，不转码；媒体流由本机后端的短时会话保护。可调用系统文件关联用 After Effects 打开工程，或在资源管理器中定位素材。
- **安全移出**：只从本地索引中移除工程记录，**不删除磁盘上的工程和素材**；10 秒内可撤回，原工程 ID、合成与素材关联一起恢复。

## 截图

以下画面来自隔离的临时演示库，工程名称与素材为仓库自带测试夹具生成的示例，不包含真实个人项目。

| 工作台 | 工程库 |
| --- | --- |
| ![工作台](docs/ui-preview/c-home.png) | ![工程库](docs/ui-preview/c-library.png) |

| A · 聚光舞台 | B · 沉浸放映舱 | C · 内联速览 |
| --- | --- | --- |
| ![A 视频预览](docs/ui-preview/a-preview-video.png) | ![B 视频预览](docs/ui-preview/b-preview-video.png) | ![C 视频预览](docs/ui-preview/c-detail-video.png) |

| 界面设置 | 移出确认 | 撤回窗口 |
| --- | --- | --- |
| ![设置](docs/ui-preview/ab-settings-a.png) | ![确认移出](docs/ui-preview/b-remove-confirm.png) | ![移除后撤回](docs/ui-preview/b-removed-undo.png) |

更多实拍在 [`docs/ui-preview`](docs/ui-preview)：包括音频/图片预览、错误回退、打开 AE 回执、C 切换与恢复等状态。

## 运行

### 环境

- Windows 10 / 11
- Python **3.12**（开发与验收使用 3.12.14；Tk 用于文件与文件夹选择）
- Microsoft Edge（以独立应用窗口承载高清界面）
- 运行应用只需 Python 标准库与系统组件，**不需要安装运行时 pip 依赖**

### 启动

```powershell
git clone https://github.com/csd42566-gif/project-organization-miku.git
Set-Location project-organization-miku
python -m aetidy
```

默认入口会在本机 `127.0.0.1` 启动临时 HTTP 服务，并用 Edge 的 `--app` 窗口打开界面。关闭应用窗口后，临时服务、临时浏览器资料与后台任务一起回收。

```powershell
python -m aetidy --classic   # 回退到旧版 Tk 窗口
python -m aetidy --version   # 查看当前版本
```

> 屏幕截图与开发验收还使用 Pillow、Playwright 与 FFmpeg 生成/核验真实媒体；这些是开发工具，不是运行应用的前置依赖。

### 数据保存在哪里

本地索引是 SQLite 数据库，默认在当前项目的 `data/library.db`。如果程序目录不可写，会退到用户数据目录；也可通过环境变量 `AETIDY_HOME` 指定独立的库目录。清空数据时退出应用后备份并移除该数据库即可，不会影响原工程。

**仓库不包含任何本地数据库或真实工程文件。** `data/`、缓存、虚拟环境和开发截图原件已在 `.gitignore` 中排除。

## 验证

```powershell
python tools/gates.py
```

门禁包含：全项目编译、分层依赖检查、循环依赖检查与全部 `unittest` 用例。当前改名后的实测结果：**95 个测试全部通过，0 失败，0 错误**。

真实浏览器验收（隔离临时库 + 本机 Edge）：

```powershell
python tools/preview_web.py
python tools/preview_detail_ab.py --output docs/ui-preview
python tools/preview_detail_c.py --output docs/ui-preview
python tools/e2e_web.py
```

- 首页/工程库/详情页视觉与溢出诊断：`tools/preview_web.py`
- A/B/C 即时切换、三种真实媒体解码、定位/打开 AE、移出确认与撤回、刷新后持久化：`tools/preview_detail_ab.py`（14 组通过）
- C 的内联回归与真实 10 秒过期：`tools/preview_detail_c.py`（13 组通过）
- 导入审批、搜索、筛选与分页：`tools/e2e_web.py`

部分截图脚本会重写 `docs/ui-preview` 下的同名文件。Windows 下建议先设置 `$env:PYTHONUTF8='1'` 以避免终端中文乱码。

## 目录结构

```text
aetidy/
  core/       工程模型、AEP/AEPX 解析、扫描器、SQLite 工程库与工具函数
  services/   数据聚合、后台任务与默认工作流
  web/        本机回环 HTTP 服务、会话/同源边界、前端静态资源与 Edge 启动器
    static/   夜航蓝界面：app.js / detail-actions.js / gate.js / styles.css 等
  ui/         旧版 Tk 界面与主题令牌（--classic）
tests/        单测、HTTP 边界、详情 A/B/C 与测试夹具
tools/        质量门禁、截图与浏览器验收脚本
docs/         实拍截图
```

## 设计原则与边界

- **本地优先**：只监听回环地址；API 请求需要每次启动生成的会话令牌并校验同源，关闭窗口即销毁会话。
- **只读解析**：索引导入不移动、不改写、不删除 AE 工程和素材；移出操作只移除索引记录。
- **不以假数据充数**：无内容时显示真实零值与引导；缺失、损坏或不支持的媒体给出明确原因；打开 AE 的提示只表示系统已受理请求，实际启动依赖 `.aep` / `.aepx` 文件关联。
- **当前边界**：本版本专注于整理、索引、发现与预览工程。它不执行 After Effects 工程内部修改、渲染、打包备份或自动修复缺失素材。浏览器能否播放某种编码取决于本机 Edge 的解码能力。

## 许可证

本仓库暂未附加开源许可证。如需复制、修改后分发或用于商业项目，请先联系仓库所有者获得许可。
