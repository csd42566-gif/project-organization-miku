"""在隔离临时库上用真实 Edge 走通界面主链，并保存审批各阶段截图。

用法：
    <python> v5/tools/e2e_web.py

只替换原生文件选择器的返回值，不绕过页面按钮、HTTP API 或真实数据库。
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aetidy.services.dashboard import DashboardService
from aetidy.web.backend import WebBackend
from aetidy.web.httpd import LocalAppServer
from aetidy.web.launcher import find_edge
from tests import fixtures
from tools.preview_web import _diagnostics


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _wait_value(read, predicate, timeout: float = 8.0, label: str = "状态"):
    deadline = time.monotonic() + timeout
    value = read()
    while not predicate(value) and time.monotonic() < deadline:
        time.sleep(0.04)
        value = read()
    if not predicate(value):
        raise AssertionError(f"{label}未在 {timeout:g}s 内达到预期，最后值：{value!r}")
    return value


def _cards(page) -> int:
    return page.locator(".library-view .project-card").count()


def _home_tiles(page) -> int:
    return page.locator(".home-view .quick-tile").count()


def _wait_cards(page, expected: int, timeout: float = 8) -> None:
    page.wait_for_function(
        "n => document.querySelectorAll('.library-view .project-card').length === n",
        arg=expected, timeout=timeout * 1000,
    )


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("缺少仅用于界面验收的 playwright", file=sys.stderr)
        return 2

    out_dir = ROOT / "docs" / "ui-preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="aetidy-web-e2e-") as tmp:
        temp = Path(tmp)
        os.environ["AETIDY_HOME"] = str(temp)
        samples = temp / "projects"
        fixtures.make_sample_folder(samples)
        originals = sorted(
            (p for p in samples.rglob("*") if p.suffix.lower() in {".aep", ".aepx"}),
            key=lambda p: p.name,
        )
        _check(len(originals) == 3, f"样本工程数量应为 3，实际 {len(originals)}")
        initial, extras = originals[0], originals[1:]
        # 只为触发第二页：复制有效工程，不改任何原始 fixture。
        duplicates = []
        for index in range(1, 9):
            copy = samples / f"extra_{index:02d}.aep"
            shutil.copy2(extras[0], copy)
            duplicates.append(copy)
        selected = [*extras, *duplicates]
        expected_total = 1 + len(selected)

        service = DashboardService(db_path=str(temp / "e2e.db"))
        seeded = service.import_paths([str(initial)])
        _check(seeded["added"] == 1, f"初始样本入库失败：{seeded}")
        original_import = service.import_paths
        pause = {"first": True}

        def slow_first_import(paths, progress=None):
            if pause["first"]:
                pause["first"] = False
                time.sleep(0.8)
            return original_import(paths, progress=progress)

        service.import_paths = slow_first_import
        picked = {"items": [str(p) for p in selected]}
        backend = WebBackend(service=service, picker=lambda mode: list(picked["items"]))
        server = LocalAppServer(backend).start()
        errors: list[str] = []
        console_errors: list[str] = []
        http_errors: list[str] = []
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=find_edge(), headless=True,
                    args=["--force-device-scale-factor=1", "--hide-scrollbars"],
                )
                context = browser.new_context(
                    viewport={"width": 1500, "height": 960}, device_scale_factor=1,
                    locale="zh-CN", color_scheme="dark",
                )
                page = context.new_page()
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                page.on("response", lambda response: http_errors.append(f"{response.status} {response.url}") if response.status >= 400 and not response.url.endswith("/favicon.ico") else None)
                page.goto(server.url, wait_until="networkidle")
                page.wait_for_selector(".home-view .bento", timeout=15000)
                _wait_value(lambda: _home_tiles(page), lambda value: value == 1, label="初始首页封面")
                _check(backend.snapshot()["stats"]["projects"] == 1, "初始库应只有 1 个工程")
                print("[PASS] 初始真实快照：1 个工程，界面 1 个封面")

                def open_ask():
                    page.locator('.home-view [data-pick-mode="files"]').first.click()
                    page.wait_for_selector('.gate-dialog[data-phase="ask"]', timeout=5000)
                    page.wait_for_timeout(300)

                open_ask()
                ask = page.locator(".gate-dialog").inner_text()
                _check("等待你的确认" in ask and "允许这一次" in ask, "审批询问缺少确认语义")
                _check(f"将 {len(selected)} 项工程加入本地库" in ask and "另有 7 项选择" in ask, "审批清单摘要不符合选择数")
                _check(all(item.name in ask for item in extras), "审批清单没有显示所选真实文件")
                page.screenshot(path=str(out_dir / "web-gate-ask.png"))
                _check(backend.snapshot()["stats"]["projects"] == 1, "仅打开审批框不应写入")
                print(f"[PASS] 询问态：{len(selected)} 项真实选择、未写入；截图 web-gate-ask.png")

                page.locator('[data-gate="deny"]').click()
                page.wait_for_selector('.gate-dialog[data-phase="denied"]', timeout=5000)
                page.wait_for_timeout(450)
                denied = page.locator(".gate-dialog").inner_text()
                _check("没有改动任何文件" in denied and "返回工作台" in denied, "拒绝反馈缺少零改动说明")
                page.screenshot(path=str(out_dir / "web-gate-denied.png"))
                _check(backend.snapshot()["stats"]["projects"] == 1, "拒绝后索引不应变化")
                page.locator('[data-gate="close"]').click()
                page.wait_for_selector(".gate-dialog", state="detached", timeout=5000)
                print("[PASS] 拒绝态：界面说明零改动，真实索引仍为 1；截图 web-gate-denied.png")

                open_ask()
                page.locator('[data-gate="approve"]').click()
                page.wait_for_selector('.gate-dialog[data-phase="running"]', timeout=5000)
                running = page.locator(".gate-dialog").inner_text()
                _check("正在导入所选工程" in running, "运行态缺少进度说明")
                _check(page.locator('[data-gate="close"], [data-gate="undo"]').count() == 0, "运行态不应提供关闭或撤回动作")
                page.wait_for_timeout(280)
                page.screenshot(path=str(out_dir / "web-gate-running.png"))
                page.keyboard.press("Escape")
                page.wait_for_timeout(120)
                _check(page.locator('.gate-dialog[data-phase="running"]').count() == 1, "运行态按 Esc 不应关闭或中断")
                print("[PASS] 运行态：有进度说明，无关闭/撤回入口，Esc 不中断；截图 web-gate-running.png")

                page.wait_for_selector('.gate-dialog[data-phase="done"]', timeout=15000)
                _wait_value(lambda: backend.snapshot()["stats"]["projects"], lambda value: value == expected_total, label="写入后工程数")
                _wait_value(lambda: _home_tiles(page), lambda value: value == 8, label="首页封面刷新")
                page.wait_for_selector('[data-gate="undo"]', timeout=1500)
                done = page.locator(".gate-dialog").inner_text()
                _check("执行完成" in done and "撤回新增" in done and "10 秒内可撤回" in done, "成功态缺少完成或撤回说明")
                left_before = page.locator('[data-gate-el="left"]').inner_text()
                page.screenshot(path=str(out_dir / "web-gate-done.png"))
                page.wait_for_timeout(420)
                left_after = page.locator('[data-gate-el="left"]').inner_text()
                first_left = float(left_before.split("还剩", 1)[1].split("秒", 1)[0])
                second_left = float(left_after.split("还剩", 1)[1].split("秒", 1)[0])
                _check(second_left < first_left, f"撤回倒计时应下降：{left_before} → {left_after}")
                print(f"[PASS] 完成态：真实库 {expected_total} 个工程，首页封面 {_home_tiles(page)}，倒计时 {first_left:.1f}s→{second_left:.1f}s；截图 web-gate-done.png")

                page.locator('[data-gate="undo"]').click()
                page.wait_for_selector('.gate-dialog[data-phase="undone"]', timeout=8000)
                undone = page.locator(".gate-dialog").inner_text()
                _check(f"已移除 {len(selected)} 个新工程的索引" in undone, "撤回结果计数不符")
                _wait_value(lambda: backend.snapshot()["stats"]["projects"], lambda value: value == 1, label="撤回后工程数")
                _wait_value(lambda: _home_tiles(page), lambda value: value == 1, label="撤回后首页封面")
                _check(all(path.exists() for path in originals + duplicates), "撤回不得删除任何源工程文件")
                page.wait_for_timeout(500)
                page.screenshot(path=str(out_dir / "web-gate-undone.png"))
                page.locator('[data-gate="close"]').click()
                page.wait_for_selector(".gate-dialog", state="detached", timeout=5000)
                print(f"[PASS] 撤回态：移除 {len(selected)} 条新增索引，库回到 1，所有源文件仍在；截图 web-gate-undone.png")

                open_ask()
                page.locator('[data-gate="approve"]').click()
                page.wait_for_selector('.gate-dialog[data-phase="done"]', timeout=15000)
                page.wait_for_selector('[data-gate="undo"]', timeout=2000)
                _wait_value(lambda: backend.snapshot()["stats"]["projects"], lambda value: value == expected_total, label="再次导入后工程数")
                page.wait_for_selector('[data-gate="undo"]', state="detached", timeout=13000)
                ended = page.locator(".gate-dialog").inner_text()
                _check("撤回窗口已结束" in ended and "执行完成" in ended, "超过 10 秒后应保留结果并撤下撤回入口")
                _check(backend.snapshot()["stats"]["projects"] == expected_total, "撤回窗口过期后不得自动删除")
                page.wait_for_timeout(350)
                page.screenshot(path=str(out_dir / "web-gate-expired.png"))
                page.locator('[data-gate="close"]').click()
                page.wait_for_selector(".gate-dialog", state="detached", timeout=5000)
                print(f"[PASS] 过期态：真实等待后撤回入口消失，库保留 {expected_total} 个工程；截图 web-gate-expired.png")

                page.locator('.nav-item[data-nav="library"]').click()
                _wait_cards(page, 10)
                footer_one = page.locator(".library-footer").inner_text()
                _check("显示第 1–10 项，共 11 项" in footer_one, f"第一页页脚不符：{footer_one!r}")
                print(f"[PASS] 工程库第 1 页：{_cards(page)} 张卡；{footer_one.splitlines()[0]}")

                page.locator('button.page-arrow[aria-label="下一页"]').click()
                _wait_cards(page, 1)
                footer_two = page.locator(".library-footer").inner_text()
                _check("显示第 11–11 项，共 11 项" in footer_two, f"第二页页脚不符：{footer_two!r}")
                print(f"[PASS] 工程库第 2 页：{_cards(page)} 张卡；{footer_two.splitlines()[0]}")
                page.locator('button.page-arrow[aria-label="上一页"]').click()
                _wait_cards(page, 10)

                page.locator('.nav-item[data-nav="home"]').click()
                page.wait_for_selector(".home-view .bento", timeout=8000)
                page.locator("#home-search-form input[name=query]").fill(initial.name)
                page.locator("#home-search-form input[name=query]").press("Enter")
                _wait_cards(page, 1)
                _check(initial.name in page.locator(".library-view .project-card").inner_text(), "首页检索命中的工程不正确")
                print(f"[PASS] 首页快速检索 {initial.name!r}：跳转工程库并只显示 1 个匹配工程")

                page.locator("[data-library-search]").fill("__no_such_project_9487__")
                page.locator("[data-library-search]").press("Enter")
                page.wait_for_selector(".library-view .empty-state", timeout=8000)
                empty = page.locator(".library-view .empty-state").inner_text()
                _check("没有找到符合条件的工程" in empty and "清除筛选条件" in empty, "搜索空态缺少原因与恢复动作")
                page.locator("[data-clear-library-filters]").click()
                _wait_cards(page, 10)
                _check(page.locator("[data-library-search]").input_value() == "", "清除筛选后输入框应重新为空")
                print("[PASS] 搜索空态与清除筛选：提示原因、恢复第 1 页 10 张卡")

                expected_missing = len(service.search_projects(only_missing=True))
                _check(0 < expected_missing < 10, f"预期仅缺失筛选小于首页一页，实际 {expected_missing}")
                page.locator("[data-toggle-missing]").click()
                _wait_cards(page, expected_missing)
                footer_missing = page.locator(".library-footer").inner_text()
                _check("仅缺失" in footer_missing and "仅看缺失" in page.locator("[data-toggle-missing]").inner_text(), "缺失筛选状态未显示")
                _check(page.locator("[data-toggle-missing]").get_attribute("aria-pressed") == "true", "缺失筛选未反映可访问状态")
                print(f"[PASS] 仅看缺失：按真实库返回 {_cards(page)} 个工程，页脚与 aria-pressed 同步")
                page.locator("[data-toggle-missing]").click()
                _wait_cards(page, 10)

                page.locator(".library-view .project-card").first.click()
                page.wait_for_selector(".detail-view .detail-hero", timeout=8000)
                page.wait_for_selector(".detail-view .detail-panel", timeout=8000)
                detail = page.locator(".detail-view").inner_text()
                _check("合成列表" in detail and "素材引用" in detail and "返回工程库" in detail, "详情页缺少关键信息")
                panel_count = page.locator(".detail-view .detail-panel").count()
                _check(panel_count >= 2, "详情页应显示合成与素材两个面板")
                print(f"[PASS] 工程详情：真实文件标题、合成/素材面板和返回入口齐全（{panel_count} 个面板）")
                page.locator(".detail-view [data-back-to-library]").first.click()
                _wait_cards(page, 10)
                print("[PASS] 从详情返回工程库：保留第 1 页 10 张卡")

                _check(not errors, f"页面脚本错误：{errors}")
                _check(not console_errors, f"浏览器控制台错误：{console_errors}")
                _check(not http_errors, f"网络错误：{http_errors}")
                context.close()
                browser.close()
        finally:
            server.stop()
            backend.close()
            os.environ.pop("AETIDY_HOME", None)
    print("E2E RESULT: PASS — 审批各态/过期、检索、空态、缺失筛选、分页、详情全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
