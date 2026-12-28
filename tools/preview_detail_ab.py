"""真浏览器验收 A 聚光舞台 / B 沉浸放映舱、设置即时切换与持久化。

只使用隔离临时库与生成的验收媒体；外部动作由注入的 launcher 记入内存，
不会启动 After Effects 或资源管理器。

用法：<python> tools/preview_detail_ab.py --output docs/ui-preview --headed
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aetidy.services.dashboard import DashboardService
from aetidy.web.backend import WebBackend
from aetidy.web.httpd import LocalAppServer
from aetidy.web.launcher import find_edge
from tools.preview_detail_c import _build_demo, _media_indices, _same_path


def _box(page, selector: str) -> dict:
    value = page.locator(selector).first.bounding_box(timeout=5000)
    assert value is not None, f"没有找到可见元素：{selector}"
    return {key: round(number) for key, number in value.items()}


def _expect_contained(page, selector: str, label: str) -> dict:
    box = _box(page, selector)
    viewport = page.viewport_size
    assert viewport is not None
    assert box["x"] >= -1 and box["y"] >= -1, f"{label} 超出左/上边界：{box}"
    assert box["x"] + box["width"] <= viewport["width"] + 1, f"{label} 超出右边界：{box}"
    assert box["y"] + box["height"] <= viewport["height"] + 1, f"{label} 超出下边界：{box}"
    return box


def _wait_video(page, selector: str) -> dict:
    page.wait_for_function(
        """selector => { const v = document.querySelector(selector); return v && v.readyState >= 1 && Number.isFinite(v.duration) && v.duration > 0; }""",
        arg=selector, timeout=10000,
    )
    return page.locator(selector).evaluate("v => ({width:v.videoWidth,height:v.videoHeight,duration:v.duration,ready:v.readyState})")


def _wait_audio(page, selector: str) -> dict:
    page.wait_for_function(
        """selector => { const a = document.querySelector(selector); return a && a.readyState >= 1 && Number.isFinite(a.duration) && a.duration > 0.5; }""",
        arg=selector, timeout=10000,
    )
    return page.locator(selector).evaluate("a => ({duration:a.duration,ready:a.readyState})")


def _play_briefly(page, selector: str, kind: str) -> None:
    if kind == "video":
        page.locator(selector).evaluate("v => { v.muted = true; return v.play(); }")
    else:
        page.locator(selector).evaluate("a => a.play()")
    page.wait_for_function(
        """selector => { const m = document.querySelector(selector); return m && !m.paused && m.currentTime > 0.06; }""",
        arg=selector, timeout=5000,
    )
    page.locator(selector).evaluate("m => m.pause()")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs/ui-preview")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    out_dir = Path(args.output)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import expect, sync_playwright
    except ImportError:
        print("缺少仅用于界面验收的 playwright", file=sys.stderr)
        return 2

    page_errors: list[str] = []
    console_errors: list[str] = []
    http_errors: list[str] = []
    calls: list[tuple[str, str]] = []
    checks: list[str] = []
    with tempfile.TemporaryDirectory(prefix="aetidy-ab-preview-") as tmp:
        root = Path(tmp)
        os.environ["AETIDY_HOME"] = tmp
        demo = _build_demo(root)
        service = DashboardService(db_path=str(root / "library.db"))
        imported = service.import_paths([str(root / "projects")])
        print("demo import:", imported)
        assert not imported["failed"] and imported["added"] == 2, imported
        aurora_id = int(next(project["id"] for project in service.snapshot()["projects"] if project["name"] == "极光音乐节预告"))
        detail = service.project_detail(aurora_id)
        media = _media_indices(detail)
        backend = WebBackend(service=service, launcher=lambda path, action: calls.append((path, action)))
        assert backend.settings() == {"detail_style": "C"}
        server = LocalAppServer(backend).start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=find_edge(), headless=not args.headed,
                    args=["--force-device-scale-factor=1", "--hide-scrollbars", "--autoplay-policy=no-user-gesture-required"],
                )
                context = browser.new_context(viewport={"width": 1500, "height": 960}, device_scale_factor=1, locale="zh-CN", color_scheme="dark")
                page = context.new_page()
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                page.on("response", lambda response: http_errors.append(f"{response.status} {response.url}") if response.status >= 400 and not response.url.endswith("/favicon.ico") else None)
                page.goto(server.url, wait_until="networkidle")
                page.wait_for_selector(".home-view .bento", timeout=15000)
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "C")
                expect(page.locator("#settings-btn")).to_be_visible()
                checks.append("首次启动默认沿用 C 内联速览，顶栏设置入口可用")

                page.locator("#settings-btn").click()
                page.wait_for_selector(".settings-dialog", timeout=4000)
                assert page.locator(".style-option").count() == 3
                for style, name in (("A", "聚光舞台"), ("B", "沉浸放映舱"), ("C", "内联速览")):
                    assert name in page.locator(f"[data-style-pick='{style}']").inner_text()
                expect(page.locator(".style-option.is-selected")).to_have_attribute("data-style-pick", "C")
                page.wait_for_function("() => document.activeElement?.matches('.style-option.is-selected')", timeout=3000)
                page.locator("[data-style-pick='A']").click()
                expect(page.locator(".settings-dialog")).to_have_attribute("aria-busy", "false")
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "A")
                assert backend.settings() == {"detail_style": "A"}
                page.wait_for_timeout(380)
                settings_box = _expect_contained(page, ".settings-dialog", "设置弹层")
                page.screenshot(path=str(out_dir / "ab-settings-a.png"))
                page.keyboard.press("Escape")
                page.wait_for_selector(".settings-dialog", state="detached", timeout=4000)
                expect(page.locator("#settings-btn")).to_be_focused()
                print("settings box:", settings_box)
                checks.append("设置弹层显示三种真实选项，选 A 立即生效并写入本地库；Esc 关闭并还原焦点")

                page.locator(".nav-item").filter(has_text="工程库").click()
                page.wait_for_selector(".library-view .project-card", timeout=8000)
                page.locator(".project-card").filter(has_text="极光音乐节预告").click()
                page.wait_for_selector(".detail-view .detail-hero", timeout=8000)
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "A")
                page.wait_for_timeout(260)
                page.screenshot(path=str(out_dir / "a-detail.png"))
                _expect_contained(page, ".detail-view", "A 详情页")

                page.locator(".detail-actions [data-detail-action='preview-best']").click()
                page.wait_for_selector(".alt-layer.spotlight-layer .spotlight-dialog video.alt-video", timeout=6000)
                video_info = _wait_video(page, ".spotlight-dialog video.alt-video")
                assert (video_info["width"], video_info["height"]) == (960, 540) and video_info["duration"] > 1, video_info
                expect(page.locator(".spotlight-dialog .inline-loading")).to_have_class("alt-loader inline-loading is-done")
                _play_briefly(page, ".spotlight-dialog video.alt-video", "video")
                a_box = _expect_contained(page, ".spotlight-dialog", "A 聚光舞台")
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "a-preview-video.png"))
                print("A video:", video_info, "dialog:", a_box)
                checks.append("A 聚光舞台：真实视频在中央大屏解码并播放，尺寸与加载状态正确")

                page.locator(".spotlight-dialog [data-detail-action='reveal-footage']").click()
                page.wait_for_function("() => [...document.querySelectorAll('.toast')].some(t => t.textContent.includes('已在资源管理器中定位'))", timeout=5000)
                assert calls[-1][1] == "reveal" and _same_path(calls[-1][0], str(demo["movie"])), calls[-1]
                page.locator(".spotlight-dialog [data-detail-action='open-ae']").click()
                page.wait_for_selector(".launch-feedback.is-success", timeout=4000)
                assert calls[-1] == (str(detail["path"]), "ae"), calls[-1]
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "a-preview-open-ae.png"))
                checks.append("A 预览内定位视频原文件、用 AE 打开工程均到达真实后端入口")
                page.keyboard.press("Escape")
                page.wait_for_selector(".alt-layer", state="detached", timeout=4000)
                page.wait_for_selector(".launch-feedback", state="detached", timeout=5000)
                expect(page.locator('[data-detail-action="preview-best"]')).to_be_focused()

                page.locator(f".ref-row [data-preview-index='{media['image']}']").click()
                page.wait_for_selector(".spotlight-dialog.is-image img.alt-image", timeout=5000)
                page.wait_for_function("() => document.querySelector('.spotlight-dialog.is-image img.alt-image')?.naturalWidth > 0", timeout=5000)
                image_info = page.locator(".spotlight-dialog.is-image img.alt-image").evaluate("img => ({width:img.naturalWidth,height:img.naturalHeight})")
                assert (image_info["width"], image_info["height"]) == (960, 540), image_info
                expect(page.locator(".spotlight-dialog [data-media-detail]")).to_have_text("960 × 540")
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "a-preview-image.png"))
                page.keyboard.press("Escape")
                page.wait_for_selector(".alt-layer", state="detached", timeout=4000)
                checks.append("A 聚光舞台：真实 PNG 正确显示并回填 960 × 540 图像事实")

                page.locator(f".ref-row [data-preview-index='{media['audio']}']").click()
                page.wait_for_selector(".spotlight-dialog.is-audio audio.alt-audio-player", timeout=5000)
                audio_info = _wait_audio(page, ".spotlight-dialog audio.alt-audio-player")
                _play_briefly(page, ".spotlight-dialog audio.alt-audio-player", "audio")
                _expect_contained(page, ".spotlight-dialog", "A 音频舞台")
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "a-preview-audio.png"))
                print("A audio:", audio_info)
                page.keyboard.press("Escape")
                page.wait_for_selector(".alt-layer", state="detached", timeout=4000)
                checks.append("A 聚光舞台：真实 WAV 音频封面与播放正常，Esc 可收起")

                page.locator(f".ref-row [data-preview-index='{media['broken']}']").click()
                page.wait_for_selector(".alt-error-layer .alt-error", timeout=5000)
                assert "暂时无法预览" in page.locator(".alt-error").inner_text()
                _expect_contained(page, ".alt-error", "A 失败说明")
                page.wait_for_timeout(330)
                page.screenshot(path=str(out_dir / "a-preview-error.png"))
                page.locator(".alt-error [data-detail-action='preview-close']").click()
                page.wait_for_selector(".alt-layer", state="detached", timeout=4000)
                page.locator(".detail-actions [data-detail-action='remove-request']").click()
                page.wait_for_selector(".remove-dialog", timeout=3000)
                page.wait_for_timeout(280)
                page.screenshot(path=str(out_dir / "a-remove-confirm.png"))
                page.keyboard.press("Escape")
                page.wait_for_selector(".remove-dialog", state="detached", timeout=3000)
                assert backend.snapshot()["stats"]["projects"] == 2
                checks.append("A：损坏媒体有明确失败说明；移出确认可取消且不写入")

                page.locator("#settings-btn").click()
                page.wait_for_selector(".settings-dialog", timeout=4000)
                expect(page.locator(".style-option.is-selected")).to_have_attribute("data-style-pick", "A")
                page.locator("[data-style-pick='B']").click()
                expect(page.locator(".settings-dialog")).to_have_attribute("aria-busy", "false")
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "B")
                assert backend.settings() == {"detail_style": "B"}
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "ab-settings-b.png"))
                page.keyboard.press("Escape")
                page.wait_for_selector(".settings-dialog", state="detached", timeout=4000)
                checks.append("在详情页打开设置切换为 B：立即生效并保存，A 原有预览不残留")

                page.locator(".detail-actions [data-detail-action='preview-best']").click()
                page.wait_for_selector(".cinema-layer .cinema-sheet video.alt-video", timeout=6000)
                video_info = _wait_video(page, ".cinema-sheet video.alt-video")
                assert (video_info["width"], video_info["height"]) == (960, 540) and video_info["duration"] > 1, video_info
                expect(page.locator(".cinema-sheet .inline-loading")).to_have_class("alt-loader inline-loading is-done")
                assert page.locator(".cinema-reel-item").count() == 4
                expect(page.locator(".cinema-reel-item.is-active")).to_have_attribute("data-preview-index", str(media["video"]))
                _play_briefly(page, ".cinema-sheet video.alt-video", "video")
                page.wait_for_timeout(420)
                b_box = _expect_contained(page, ".cinema-sheet", "B 沉浸放映舱")
                page.screenshot(path=str(out_dir / "b-preview-video.png"))
                print("B video:", video_info, "sheet:", b_box)
                checks.append("B 沉浸放映舱：真实视频在左侧大屏播放，右侧只列当前工程在位可预览素材")

                page.locator(f".cinema-reel-item[data-preview-index='{media['image']}']").click()
                page.wait_for_selector(".cinema-sheet.is-image img.alt-image", timeout=5000)
                page.wait_for_function("() => document.querySelector('.cinema-sheet.is-image img.alt-image')?.naturalWidth > 0", timeout=5000)
                image_info = page.locator(".cinema-sheet.is-image img.alt-image").evaluate("img => ({width:img.naturalWidth,height:img.naturalHeight})")
                assert (image_info["width"], image_info["height"]) == (960, 540), image_info
                expect(page.locator(".cinema-sheet [data-media-detail]")).to_have_text("960 × 540")
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "b-preview-image.png"))
                checks.append("B 放映舱右侧胶片可在不关闭弹层的情况下切换至真实图片")

                page.locator(f".cinema-reel-item[data-preview-index='{media['audio']}']").click()
                page.wait_for_selector(".cinema-sheet.is-audio audio.alt-audio-player", timeout=5000)
                audio_info = _wait_audio(page, ".cinema-sheet audio.alt-audio-player")
                _play_briefly(page, ".cinema-sheet audio.alt-audio-player", "audio")
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "b-preview-audio.png"))
                print("B audio:", audio_info)

                page.locator(".cinema-sheet [data-detail-action='reveal-footage']").click()
                page.wait_for_function("() => [...document.querySelectorAll('.toast')].some(t => t.textContent.includes('已在资源管理器中定位'))", timeout=5000)
                assert calls[-1][1] == "reveal" and _same_path(calls[-1][0], str(demo["audio"])), calls[-1]
                page.locator(".cinema-sheet [data-detail-action='open-ae']").click()
                page.wait_for_selector(".launch-feedback.is-success", timeout=4000)
                assert calls[-1] == (str(detail["path"]), "ae"), calls[-1]
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "b-preview-open-ae.png"))
                checks.append("B 音频与播放/定位/打开 AE 均可用；右侧胶片切换不离开放映舱")

                page.locator(f".cinema-reel-item[data-preview-index='{media['broken']}']").click()
                page.wait_for_selector(".alt-error-layer .alt-error", timeout=5000)
                assert "暂时无法预览" in page.locator(".alt-error").inner_text()
                _expect_contained(page, ".alt-error", "B 失败说明")
                page.wait_for_timeout(330)
                page.screenshot(path=str(out_dir / "b-preview-error.png"))
                page.keyboard.press("Escape")
                page.wait_for_selector(".alt-layer", state="detached", timeout=4000)
                page.wait_for_selector(".launch-feedback", state="detached", timeout=5000)

                page.locator(".detail-actions [data-detail-action='remove-request']").click()
                page.wait_for_selector(".remove-dialog", timeout=3000)
                page.wait_for_timeout(280)
                page.screenshot(path=str(out_dir / "b-remove-confirm.png"))
                _expect_contained(page, ".remove-dialog", "B 移出确认")
                page.locator(".remove-dialog [data-modal-confirm]").click()
                page.wait_for_selector(".library-view .project-card", timeout=8000)
                page.wait_for_selector(".undo-dock [data-undo-count]", timeout=5000)
                assert backend.snapshot()["stats"]["projects"] == 1
                assert Path(detail["path"]).is_file() and Path(demo["audio"]).is_file()
                page.wait_for_timeout(280)
                _expect_contained(page, ".undo-dock", "B 撤回条")
                page.screenshot(path=str(out_dir / "b-removed-undo.png"))
                page.locator("[data-undo-restore]").click()
                page.wait_for_selector(".detail-view .detail-hero", timeout=8000)
                page.wait_for_function("() => !document.querySelector('.undo-dock')", timeout=5000)
                assert backend.snapshot()["stats"]["projects"] == 2
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "B")
                restored = service.project_detail(aurora_id)
                assert restored and restored["name"] == "极光音乐节预告" and len(restored["footages"]) == 5
                checks.append("B 确认移出、真实倒计时、撤回恢复及源文件完好全部走同一后端链路")

                page.reload(wait_until="networkidle")
                page.wait_for_selector(".home-view .bento", timeout=12000)
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "B")
                expect(page.locator("body")).to_have_attribute("data-detail-style", "B")
                assert backend.settings() == {"detail_style": "B"}
                page.locator("#settings-btn").click()
                page.wait_for_selector(".settings-dialog", timeout=4000)
                expect(page.locator(".style-option.is-selected")).to_have_attribute("data-style-pick", "B")
                page.locator("[data-style-pick='C']").click()
                expect(page.locator(".settings-dialog")).to_have_attribute("aria-busy", "false")
                expect(page.locator(".detail-layer")).to_have_attribute("data-style", "C")
                assert backend.settings() == {"detail_style": "C"}
                page.keyboard.press("Escape")
                page.wait_for_selector(".settings-dialog", state="detached", timeout=4000)
                checks.append("整页刷新后仍加载已保存的 B；在设置切回 C 即时生效并保存")

                page.locator(".nav-item").filter(has_text="工程库").click()
                page.wait_for_selector(".library-view .project-card", timeout=8000)
                page.locator(".project-card").filter(has_text="极光音乐节预告").click()
                page.wait_for_selector(".detail-view .detail-hero", timeout=8000)
                page.locator(".detail-actions [data-detail-action='preview-best']").click()
                page.wait_for_selector(".inline-preview video.inline-media", timeout=6000)
                video_info = _wait_video(page, ".inline-preview video.inline-media")
                assert (video_info["width"], video_info["height"]) == (960, 540)
                assert page.locator(".alt-layer").count() == 0
                page.wait_for_timeout(380)
                page.screenshot(path=str(out_dir / "c-after-switch.png"))
                page.keyboard.press("Escape")
                page.wait_for_selector(".inline-preview", state="detached", timeout=4000)
                checks.append("切回 C 后仍是原来的素材面板内联预览，无 A/B 覆盖层残留")
                browser.close()
        finally:
            server.stop()
            backend.close()
    print("checks:")
    for item in checks:
        print("  OK", item)
    print("page_errors:", page_errors)
    print("console_errors:", console_errors)
    print("http_errors:", http_errors)
    if page_errors or console_errors or http_errors:
        return 1
    print(f"PASS — {len(checks)} 组真实浏览器检查，截图输出 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
