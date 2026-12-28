"""方案 C 的真实浏览器验收：真实图片 / 音频 / 视频、移出确认、10 秒撤回与过期。

所有演示工程和媒体都生成在隔离临时目录；AE 打开与资源管理器定位只注入假回执，
不会启动外部程序。截图保存在 docs/ui-preview。

用法：<python> tools/preview_detail_c.py --output docs/ui-preview --headed
"""

from __future__ import annotations

import argparse
import array
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aetidy.services.dashboard import DashboardService
from aetidy.web.backend import WebBackend
from aetidy.web.httpd import LocalAppServer
from aetidy.web.launcher import find_edge
from tests import fixtures


def _find_ffmpeg() -> str:
    candidates = [os.environ.get("AETIDY_FFMPEG", ""), shutil.which("ffmpeg") or "", r"D:\tools\ffmpeg\bin\ffmpeg.exe"]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError("没有找到 ffmpeg，无法生成可真实播放的 MP4 验收素材")


def _poster(path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    width, height = 960, 540
    base = Image.new("RGBA", (width, height))
    pixels = ImageDraw.Draw(base)
    for y in range(height):
        t = y / (height - 1)
        pixels.line((0, y, width, y), fill=(int(4 + 9 * t), int(16 + 19 * t), int(35 + 31 * t), 255))
    ribbons = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ribbons)
    top = [(0, 0), (width, 0)]
    top += [(x, 92 + 34 * math.sin(x / 152) + 24 * math.cos(x / 71)) for x in range(width, -1, -24)]
    draw.polygon(top, fill=(35, 203, 174, 125))
    wave = [(0, 172 + 25 * math.sin(0.2))] + [(x, 172 + 48 * math.sin(x / 136 + .6) + 20 * math.cos(x / 83)) for x in range(0, width + 1, 24)]
    wave += [(width, 0), (0, 0)]
    draw.polygon(wave, fill=(63, 137, 255, 135))
    halo = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow = ImageDraw.Draw(halo)
    for box, color in [
        ((610, 26, 1060, 310), (105, 113, 255, 165)),
        ((720, 60, 970, 250), (86, 192, 255, 150)),
        ((115, 55, 485, 250), (39, 232, 194, 100)),
        ((440, 147, 725, 170), (139, 232, 255, 140)),
    ]:
        glow.ellipse(box, fill=color)
    image = Image.alpha_composite(base, ribbons.filter(ImageFilter.GaussianBlur(20)))
    image = Image.alpha_composite(image, halo.filter(ImageFilter.GaussianBlur(38)))
    stars = ImageDraw.Draw(image)
    rng = random.Random(41)
    for _ in range(95):
        x, y = rng.randrange(20, width - 20), rng.randrange(18, 310)
        radius = rng.choice((0, 0, 1, 1, 2))
        stars.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(210, 240, 255, rng.randrange(55, 185)))
    stars.polygon([(0, 438), (120, 352), (203, 419), (334, 307), (482, 444), (604, 346), (710, 413), (840, 320), (960, 406), (960, 540), (0, 540)], fill=(13, 34, 59, 232))
    stars.polygon([(0, 491), (153, 408), (275, 475), (395, 397), (550, 486), (685, 417), (832, 470), (960, 410), (960, 540), (0, 540)], fill=(6, 19, 38, 250))
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shade = ImageDraw.Draw(scrim)
    for y in range(330, height):
        alpha = int(142 * ((y - 330) / (height - 330)) ** 1.45)
        shade.line((0, y, width, y), fill=(3, 11, 24, alpha))
    image = Image.alpha_composite(image, scrim)
    text = ImageDraw.Draw(image)
    font_title = ImageFont.truetype(r"C:\Windows\Fonts\bahnschrift.ttf", 70)
    font_small = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 16)
    text.text((65, 390), "AURORA", font=font_title, fill=(230, 246, 255, 235))
    text.text((70, 478), "MIDSUMMER  /  MUSIC  FESTIVAL", font=font_small, fill=(160, 206, 240, 215))
    text.line((70, 507, 250, 507), fill=(90, 194, 245, 175), width=2)
    image.convert("RGB").save(path, format="PNG", optimize=True)


def _atmosphere(path: Path) -> None:
    rate, seconds = 44100, 2.4
    data = array.array("h")
    frames = int(rate * seconds)
    for index in range(frames):
        t = index / rate
        fade = min(1.0, t / 0.08, (seconds - t) / 0.28)
        pulse = 0.66 + 0.34 * math.sin(t * math.tau * 0.85) ** 2
        tone = 0.22 * math.sin(math.tau * 220 * t) + 0.11 * math.sin(math.tau * 329.63 * t + 0.3)
        tone += 0.07 * math.sin(math.tau * 440 * t + 0.8) + 0.045 * math.sin(math.tau * 658.26 * t)
        data.append(int(max(-1.0, min(1.0, tone * pulse * fade)) * 32767))
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(rate)
        target.writeframes(data.tobytes())


def _video(ffmpeg: str, poster: Path, path: Path) -> None:
    result = subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-i", str(poster), "-t", "1.6", "-r", "24",
         "-vf", "zoompan=z='min(zoom+0.0009,1.035)':d=1:s=960x540:fps=24,format=yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-movflags", "+faststart", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
    )
    if result.returncode != 0 or not path.is_file():
        raise RuntimeError(f"生成验收 MP4 失败（exit {result.returncode}）：{result.stderr[-800:]}")


def _build_demo(root: Path) -> dict[str, Path | int]:
    project_dir = root / "projects" / "极光音乐节预告"
    assets = project_dir / "离线素材"
    assets.mkdir(parents=True, exist_ok=True)
    poster = assets / "极光音乐节主视觉.png"
    movie = assets / "极光音乐节预告.mp4"
    audio = assets / "极光风声氛围.wav"
    broken = assets / "损坏的封面.jpg"
    _poster(poster)
    _atmosphere(audio)
    _video(_find_ffmpeg(), poster, movie)
    broken.write_bytes(b"not a real jpeg")
    missing = assets / "已离线的航拍.mov"
    project = project_dir / "极光音乐节预告.aepx"
    fixtures.make_aepx(
        project, name="极光音乐节预告",
        comps=[("60 秒预告", 1920, 1080, 20, 60.0, 25.0), ("竖屏预告", 1080, 1920, 14, 30.0, 30.0)],
        media=[str(movie), str(poster), str(audio), str(broken), str(missing)],
    )
    fixtures.make_aepx(
        root / "projects" / "夜航品牌片" / "夜航品牌片.aepx", name="夜航品牌片",
        comps=[("品牌主片", 1920, 1080, 18, 42.0, 30.0)],
        media=[str(poster)],
    )
    return {"project": project, "poster": poster, "movie": movie, "audio": audio, "broken": broken, "missing": missing}


def _media_indices(detail: dict) -> dict[str, int]:
    indices: dict[str, int] = {}
    names = {".mp4": "video", ".png": "image", ".wav": "audio", ".jpg": "broken", ".mov": "missing"}
    for index, footage in enumerate(detail["footages"]):
        suffix = Path(footage["name"]).suffix.lower()
        if suffix in names:
            indices[names[suffix]] = index
    return indices


def _same_path(actual: str, expected: str) -> bool:
    return os.path.normcase(os.path.realpath(actual)) == os.path.normcase(os.path.realpath(expected))


def _layout(page) -> dict:
    return page.evaluate(
        """() => {
          const root = document.documentElement;
          const sel = '.detail-actions, .detail-ref-panel, .inline-preview, .remove-dialog, .undo-dock, .launch-feedback';
          const visible = [...document.querySelectorAll(sel)].filter(el => el.getClientRects().length);
          const boxes = visible.map(el => {
            const r = el.getBoundingClientRect();
            return {name: el.className, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)};
          });
          const outside = boxes.filter(b => b.x < -1 || b.y < -1 || b.x + b.w > innerWidth + 1 || b.y + b.h > innerHeight + 1);
          return {viewport: [innerWidth, innerHeight], scroll: [root.scrollWidth, root.scrollHeight], boxes, outside};
        }"""
    )


def _expect_contained(page, label: str) -> dict:
    layout = _layout(page)
    width, height = layout["viewport"]
    if layout["outside"] or layout["scroll"][0] > width + 1 or layout["scroll"][1] > height + 1:
        raise AssertionError(f"{label} 布局超出视口或有非预期滚动：{layout}")
    return layout


def _expect_feedback_clear(page, label: str) -> dict:
    result = page.evaluate(
        """() => {
          const feedback = document.querySelector('.launch-feedback');
          const preview = document.querySelector('.inline-preview');
          if (!feedback || !preview) return {ok: false, reason: '缺少回执或预览'};
          const a = feedback.getBoundingClientRect(), b = preview.getBoundingClientRect();
          const w = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
          const h = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
          const box = r => ({x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)});
          return {ok: w === 0 || h === 0, overlap: Math.round(w * h), feedback: box(a), preview: box(b)};
        }"""
    )
    assert result["ok"], f"{label} 的系统回执遮挡了预览：{result}"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs/ui-preview")
    parser.add_argument("--headed", action="store_true", help="显示真实 Edge 窗口（仍然只调用假的外部回执）")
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
    with tempfile.TemporaryDirectory(prefix="aetidy-detail-preview-") as tmp:
        root = Path(tmp)
        os.environ["AETIDY_HOME"] = tmp
        demo = _build_demo(root)
        service = DashboardService(db_path=str(root / "library.db"))
        imported = service.import_paths([str(root / "projects")])
        print("demo import:", imported)
        assert not imported["failed"] and imported["added"] == 2, imported
        aurora_id = int(next(p["id"] for p in service.snapshot()["projects"] if p["name"] == "极光音乐节预告"))
        detail = service.project_detail(aurora_id)
        media = _media_indices(detail)
        print("media indices:", media, "footages:", [(i, f["name"], f["exists_flag"]) for i, f in enumerate(detail["footages"])])
        backend = WebBackend(service=service, launcher=lambda path, action: calls.append((path, action)))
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
                expect(page.locator(".detail-layer")).to_have_count(1)
                page.screenshot(path=str(out_dir / "c-home.png"))
                page.locator(".nav-item").filter(has_text="工程库").click()
                page.wait_for_selector(".library-view .project-card", timeout=10000)
                page.screenshot(path=str(out_dir / "c-library.png"))
                page.locator(".project-card").filter(has_text="极光音乐节预告").click()
                page.wait_for_selector(".detail-view .detail-hero", timeout=10000)
                expect(page.locator("[data-detail-action='remove-request']")).to_be_visible()
                page.wait_for_timeout(350)
                page.screenshot(path=str(out_dir / "c-detail.png"))
                print("detail layout:", _expect_contained(page, "详情页"))
                checks.append("真实工程详情与新增操作按钮可见")

                page.locator(".detail-actions [data-detail-action='open-ae']").click()
                page.wait_for_selector(".launch-feedback.is-success", timeout=5000)
                assert calls[-1][1] == "ae" and _same_path(calls[-1][0], str(detail["path"])), calls[-1] if calls else calls
                page.screenshot(path=str(out_dir / "c-detail-open-ae.png"))
                checks.append("用 AE 打开走真实 API 并返回系统受理回执")

                page.locator(".detail-actions [data-detail-action='preview-best']").click()
                page.wait_for_selector(".inline-preview video", timeout=5000)
                page.wait_for_function("() => { const v=document.querySelector('.inline-preview video'); return v && v.readyState >= 1 && Number.isFinite(v.duration) && v.duration > 0; }", timeout=8000)
                page.wait_for_selector(".inline-loading.is-done", state="attached", timeout=5000)
                video_info = page.locator(".inline-preview video").evaluate("v => ({width:v.videoWidth,height:v.videoHeight,duration:v.duration,ready:v.readyState})")
                assert video_info["width"] == 960 and video_info["height"] == 540 and video_info["duration"] > 1, video_info
                page.locator(".inline-preview video").evaluate("v => { v.muted=true; return v.play(); }")
                page.wait_for_function("() => document.querySelector('.inline-preview video').currentTime > 0.08", timeout=5000)
                playing = page.locator(".inline-preview video").evaluate("v => !v.paused && v.currentTime > 0")
                assert playing
                page.locator(".inline-preview video").evaluate("v => v.pause()")
                page.screenshot(path=str(out_dir / "c-detail-video.png"))
                print("video:", video_info, "playing:", playing, "layout:", _expect_contained(page, "视频预览"))
                expect(page.locator(".launch-feedback")).to_have_count(0)
                assert page.evaluate("document.body.classList.contains('detail-preview-open')")
                checks.append("真实 H.264 MP4 解码、元数据与播放均成功")

                page.locator(f"[data-preview-index='{media['image']}']").click()
                page.wait_for_selector(".inline-preview.is-image img.inline-media", timeout=5000)
                page.wait_for_function("() => document.querySelector('.inline-preview img')?.naturalWidth > 0", timeout=5000)
                image_info = page.locator(".inline-preview img").evaluate("img => ({width:img.naturalWidth,height:img.naturalHeight,src:img.getAttribute('src')})")
                assert (image_info["width"], image_info["height"]) == (960, 540), image_info
                expect(page.locator(".inline-preview [data-media-detail]")).to_have_text("960 × 540")
                page.screenshot(path=str(out_dir / "c-detail-image.png"))
                print("image:", image_info, "layout:", _expect_contained(page, "图片预览"))
                checks.append("真实 PNG 图像与 960 × 540 分辨率正确显示")

                page.locator(f"[data-preview-index='{media['audio']}']").click()
                page.wait_for_selector(".inline-preview.is-audio audio.inline-audio", timeout=5000)
                page.wait_for_function("() => { const a=document.querySelector('.inline-preview audio'); return a && a.readyState >= 1 && a.duration > 1; }", timeout=8000)
                audio_info = page.locator(".inline-preview audio").evaluate("a => ({duration:a.duration,ready:a.readyState})")
                page.locator(".inline-preview audio").evaluate("a => a.play()")
                page.wait_for_function("() => document.querySelector('.inline-preview audio').currentTime > 0.08", timeout=5000)
                audio_playing = page.locator(".inline-preview audio").evaluate("a => !a.paused && a.currentTime > 0")
                assert audio_playing
                page.locator(".inline-preview audio").evaluate("a => a.pause()")
                page.screenshot(path=str(out_dir / "c-detail-audio.png"))
                print("audio:", audio_info, "playing:", audio_playing, "layout:", _expect_contained(page, "音频预览"))
                checks.append("真实 WAV 音频元数据与播放均成功")

                page.locator(".inline-preview [data-detail-action='open-ae']").click()
                page.wait_for_selector(".launch-feedback.is-success", timeout=5000)
                assert calls[-1][1] == "ae" and _same_path(calls[-1][0], str(detail["path"])), calls[-1]
                page.wait_for_timeout(420)
                clear_feedback = _expect_feedback_clear(page, "预览内打开 AE")
                page.screenshot(path=str(out_dir / "c-detail-inline-open-ae.png"))
                print("inline open AE feedback:", clear_feedback)
                checks.append("预览内用 AE 打开：系统回执位于右上空白区，不遮挡播放器或信息按钮")

                page.locator(".inline-preview [data-detail-action='reveal-footage']").click()
                page.wait_for_function("() => [...document.querySelectorAll('.toast')].some(t => t.textContent.includes('已在资源管理器中定位'))", timeout=5000)
                assert calls[-1][1] == "reveal" and _same_path(calls[-1][0], str(demo["audio"])), calls[-1]
                checks.append("内联素材的定位原文件请求到达系统入口")

                page.keyboard.press("Escape")
                page.wait_for_function("() => !document.querySelector('.inline-preview')", timeout=3000)
                checks.append("Esc 收起内联预览")

                page.locator(f"[data-preview-index='{media['broken']}']").click()
                page.wait_for_selector(".preview-unavailable", timeout=5000)
                error_copy = page.locator(".preview-unavailable").inner_text()
                assert "暂时无法预览" in error_copy, error_copy
                page.screenshot(path=str(out_dir / "c-detail-unavailable.png"))
                expect(page.locator(".ref-row.is-missing .ref-preview")).to_have_count(0)
                page.locator(".preview-unavailable [data-detail-action='preview-close']").click()
                checks.append("损坏媒体显示可恢复的失败说明；缺失引用不提供假预览")

                remove_button = page.locator(".detail-actions [data-detail-action='remove-request']")
                remove_button.click()
                page.wait_for_selector(".remove-dialog", timeout=3000)
                assert page.locator(".remove-dialog").get_attribute("role") == "alertdialog"
                assert "不会删除" in page.locator(".remove-dialog").inner_text()
                assert page.evaluate("document.activeElement && document.activeElement.closest('.remove-dialog') !== null")
                page.screenshot(path=str(out_dir / "c-remove-confirm.png"))
                page.keyboard.press("Shift+Tab")
                page.keyboard.press("Tab")
                assert page.evaluate("document.activeElement && document.activeElement.closest('.remove-dialog') !== null")
                page.keyboard.press("Escape")
                page.wait_for_selector(".remove-dialog", state="detached", timeout=3000)
                assert backend.snapshot()["stats"]["projects"] == 2
                assert page.evaluate("document.activeElement?.dataset.detailAction") == "remove-request"
                checks.append("移出确认：明确不改源文件、初始焦点/焦点陷阱/恢复触发点、Esc 取消不写入")

                remove_button.click()
                page.wait_for_selector(".remove-dialog", timeout=3000)
                page.locator(".remove-dialog [data-modal-confirm]").click()
                page.wait_for_selector(".library-view .project-card", timeout=8000)
                page.wait_for_selector(".undo-dock [data-undo-count]", timeout=5000)
                assert page.locator(".library-view .project-card").count() == 1
                assert backend.snapshot()["stats"]["projects"] == 1
                assert Path(detail["path"]).is_file() and Path(demo["audio"]).is_file()
                countdown_a = float(page.locator("[data-undo-count]").inner_text())
                page.screenshot(path=str(out_dir / "c-removed-undo.png"))
                print("removed:", backend.snapshot()["stats"], "countdown:", countdown_a, "layout:", _expect_contained(page, "移出撤回条"))
                checks.append("确认移出：仅减少索引且显示真实撤回倒计时，源工程/素材完好")

                page.locator("[data-undo-restore]").click()
                page.wait_for_selector(".detail-view .detail-hero", timeout=8000)
                page.wait_for_function("() => !document.querySelector('.undo-dock')", timeout=5000)
                page.wait_for_function("() => [...document.querySelectorAll('.toast')].some(t => t.textContent.includes('已恢复到工程库'))", timeout=5000)
                restored = service.project_detail(aurora_id)
                assert backend.snapshot()["stats"]["projects"] == 2 and restored and len(restored["footages"]) == 5
                assert page.locator(".detail-title h1").inner_text() == "极光音乐节预告"
                page.wait_for_timeout(250)
                page.screenshot(path=str(out_dir / "c-restored-detail.png"))
                checks.append("10 秒内撤回恢复原 id、工程记录、五项素材关联并返回详情")

                page.locator(".detail-actions [data-detail-action='remove-request']").click()
                page.wait_for_selector(".remove-dialog", timeout=3000)
                page.locator("[data-modal-confirm]").click()
                page.wait_for_selector(".undo-dock [data-undo-count]", timeout=5000)
                page.wait_for_selector(".undo-dock", state="detached", timeout=15500)
                assert backend.snapshot()["stats"]["projects"] == 1
                assert service.project_detail(aurora_id) is None
                assert Path(detail["path"]).is_file()
                print("expired: undo dock removed automatically; library projects =", backend.snapshot()["stats"]["projects"])
                checks.append("真实等待 10 秒到期：撤回入口自动消失，索引不自动恢复，源文件仍在")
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
