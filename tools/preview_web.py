"""在隔离临时库上用真实 Edge 渲染 Web 界面，保存三页截图和布局诊断。

用法：
    <python> v5/tools/preview_web.py --output docs/ui-preview
"""

from __future__ import annotations

import argparse
import os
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
from tools.preview_ui import _build_demo


def _diagnostics(page) -> dict:
    return page.evaluate(
        """() => {
          const root = document.documentElement;
          const issues = [];
          const cards = [...document.querySelectorAll('.card, .project-card, .detail-panel, .detail-hero')];
          for (const card of cards) {
            const box = card.getBoundingClientRect();
            const name = card.className;
            if (card.scrollHeight > card.clientHeight + 1 && getComputedStyle(card).overflowY !== 'hidden') issues.push({kind: 'vertical', name, scroll: card.scrollHeight, client: card.clientHeight});
            if (card.scrollWidth > card.clientWidth + 1 && getComputedStyle(card).overflowX !== 'hidden') issues.push({kind: 'horizontal', name, scroll: card.scrollWidth, client: card.clientWidth});
            for (const child of card.querySelectorAll('*')) {
              if (child.closest('[aria-hidden="true"]')) continue;
              const r = child.getBoundingClientRect();
              if (!r.width || !r.height) continue;
              if (r.right > box.right + 1.5 || r.bottom > box.bottom + 1.5 || r.left < box.left - 1.5 || r.top < box.top - 1.5) {
                issues.push({kind: 'child-outside', name, child: child.className?.baseVal || child.className || child.tagName, overflow: [Math.round(r.right - box.right), Math.round(r.bottom - box.bottom)]});
                break;
              }
            }
          }
          const brandLabel = document.querySelector('.brand-word strong');
          if (brandLabel && brandLabel.scrollWidth > brandLabel.clientWidth + 1) {
            issues.push({kind: 'brand-ellipsis', scroll: brandLabel.scrollWidth, client: brandLabel.clientWidth});
          }
          const hero = document.querySelector('.hero');
          const heroTitle = document.querySelector('.hero h1');
          if (hero && heroTitle) {
            const bound = hero.getBoundingClientRect();
            for (const line of heroTitle.children) {
              const rect = line.getBoundingClientRect();
              if (rect.width && (rect.right > bound.right + 1.5 || rect.left < bound.left - 1.5)) {
                issues.push({kind: 'hero-title-outside', line: line.textContent, overflow: Math.round(rect.right - bound.right)});
              }
            }
            if (!heroTitle.getAttribute('aria-label')?.includes('Project Organization（ みく）')) {
              issues.push({kind: 'brand-missing', where: 'hero-title'});
            }
          }
          return {title: document.title, brand: brandLabel?.textContent || '', viewport: [innerWidth, innerHeight], scroll: [root.scrollWidth, root.scrollHeight], cards: cards.length, issues};
        }"""
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs/ui-preview", help="截图输出目录（相对 v5）")
    args = parser.parse_args()
    out_dir = Path(args.output)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("缺少仅用于界面验收的 playwright", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="aetidy-web-preview-") as tmp:
        tmp_path = Path(tmp)
        os.environ["AETIDY_HOME"] = str(tmp_path)
        samples = tmp_path / "projects"
        _build_demo(samples)
        db_path = tmp_path / "library.db"
        service = DashboardService(db_path=str(db_path))
        imported = service.import_paths([str(samples)])
        print("demo import:", imported)
        backend = WebBackend(service=service)
        server = LocalAppServer(backend).start()
        errors: list[str] = []
        http_errors: list[str] = []
        console_errors: list[str] = []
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
                page.wait_for_timeout(650)
                page.screenshot(path=str(out_dir / "web-home.png"))
                print("home:", page.title(), _diagnostics(page))

                page.click('.nav-item[data-nav="library"]')
                page.wait_for_selector(".library-view .project-card", timeout=10000)
                page.wait_for_timeout(500)
                page.screenshot(path=str(out_dir / "web-library.png"))
                print("library:", _diagnostics(page))

                page.click(".library-view .project-card")
                page.wait_for_selector(".detail-view .detail-hero", timeout=10000)
                page.wait_for_timeout(500)
                page.screenshot(path=str(out_dir / "web-detail.png"))
                print("detail:", _diagnostics(page))

                browser.close()
        finally:
            server.stop()
            backend.close()
        print("page_errors:", errors)
        print("console_errors:", console_errors)
        print("http_errors:", http_errors)
        return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
