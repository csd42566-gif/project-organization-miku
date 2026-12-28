import { artMarkup, esc } from "./art.js";
import { icon } from "./icons.js";

export const STYLE_IDS = ["A", "B", "C"];

const STYLE_INFO = {
  A: { name: "聚光舞台", badge: "中心聚焦", copy: "把视线留给素材本身，适合逐条检查画面与声音。" },
  B: { name: "沉浸放映舱", badge: "并排浏览", copy: "大屏与工程素材清单并排，适合边看边切换引用。" },
  C: { name: "内联速览", badge: "不离开列表", copy: "就在当前素材行下方展开，适合快速比对和连续整理。" },
};

export function normalizeStyle(value) {
  return STYLE_IDS.includes(value) ? value : "C";
}

function humanBytes(value) {
  let size = Number(value) || 0;
  const units = ["B", "KB", "MB", "GB", "TB"];
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return `${index === 0 ? Math.round(size) : size.toFixed(1)} ${units[index]}`;
}

function actionButtons({ busyOpen, busyLocate, primaryClass = "" }) {
  return `<div class="alt-actions">
    <button type="button" class="alt-button ghost" data-detail-action="reveal-footage" ${busyLocate ? "disabled" : ""}>${icon("locate", 15)} ${busyLocate ? "正在定位…" : "定位原文件"}</button>
    <button type="button" class="alt-button primary ${primaryClass}" data-detail-action="open-ae" ${busyOpen ? "disabled" : ""}>${icon("spark", 15)} 用 AE 打开</button>
  </div>`;
}

function mediaMarkup({ kind, label, name, project, url }) {
  if (kind === "image") {
    return `<img class="alt-native alt-image" src="${esc(url)}" alt="${esc(name)} 的本地预览" draggable="false">`;
  }
  if (kind === "audio") {
    return `<div class="alt-audio">
      <div class="alt-cover">${artMarkup(`${project.id}:${name}`, name)}</div>
      <div class="alt-audio-copy">
        <span class="alt-audio-kicker">${icon("wave", 15)} LOCAL AUDIO REFERENCE</span>
        <strong>${esc(name)}</strong>
        <small>${esc(label)} · 从本地引用直接播放，不修改源文件</small>
        <audio class="alt-native alt-audio-player" controls preload="metadata" src="${esc(url)}"></audio>
      </div>
    </div>`;
  }
  return `<video class="alt-native alt-video" controls preload="metadata" playsinline src="${esc(url)}"></video>`;
}

function loaderMarkup() {
  return `<span class="alt-loader inline-loading">${icon("refresh", 16, "is-spinning")} 正在读取本地素材…</span>`;
}

function errorMarkup(style, name, message) {
  return `<div class="alt-layer alt-error-layer" data-alt="${style}">
    <div class="alt-scrim" data-preview-backdrop></div>
    <section class="alt-error" role="alert">
      <span class="alt-error-symbol">${icon("alert", 26)}</span>
      <div><span class="alt-kicker">PREVIEW UNAVAILABLE</span><strong>「${esc(name)}」暂时无法预览</strong><small>${esc(message)}</small></div>
      <button type="button" class="alt-round" data-detail-action="preview-close" aria-label="关闭预览" title="关闭预览（Esc）">${icon("x", 17)}</button>
    </section>
  </div>`;
}

function renderSpotlight({ project, name, kind, label, copy, preview, busyOpen, busyLocate, ext, pathText, size }) {
  return `<div class="alt-layer spotlight-layer" data-alt="A">
    <div class="alt-scrim spotlight-scrim" data-preview-backdrop></div>
    <section class="spotlight-dialog is-${kind}" role="dialog" aria-modal="true" aria-label="${esc(name)} 聚光预览">
      <header class="spotlight-head">
        <span class="alt-kind tone-${kind}">${icon(copy.icon, 21)}</span>
        <div class="spotlight-title">
          <span class="alt-kicker">${icon("spark", 12)} SPOTLIGHT PREVIEW · 聚光预览</span>
          <h2 title="${esc(name)}">${esc(name)}</h2>
        </div>
        <span class="alt-chip">${esc(label)} · 本地引用</span>
        <button type="button" class="alt-round" data-detail-action="preview-close" aria-label="关闭预览" title="关闭预览（Esc）">${icon("x", 18)}</button>
      </header>
      <div class="spotlight-stage">
        ${mediaMarkup({ kind, label, name, project, url: preview.mediaUrl })}
        ${loaderMarkup()}
        <div class="spotlight-stage-tags"><span><i></i>本地预览</span><span>${esc(ext)}</span></div>
      </div>
      <footer class="spotlight-foot">
        <dl class="spotlight-facts">
          <div><dt>来源工程</dt><dd title="${esc(project.name || "未命名工程")}">${esc(project.name || "未命名工程")}</dd></div>
          <div><dt>文件大小</dt><dd>${esc(humanBytes(size))}</dd></div>
          <div><dt>${kind === "image" ? "图像尺寸" : "播放时长"}</dt><dd data-media-detail>读取中…</dd></div>
          <div class="spotlight-path"><dt>本地位置</dt><dd title="${esc(pathText)}">${esc(pathText)}</dd></div>
        </dl>
        ${actionButtons({ busyOpen, busyLocate })}
      </footer>
    </section>
  </div>`;
}

function renderCinema({ project, footage, name, kind, label, copy, preview, busyOpen, busyLocate, ext, pathText, reel }) {
  const reelMarkup = reel.length
    ? reel.map(item => `<button type="button" class="cinema-reel-item ${item.active ? "is-active" : ""}" data-preview-index="${item.index}" aria-pressed="${item.active}" title="${esc(item.name)}">
        <span class="reel-tile tone-${item.kind}">${icon(item.icon, 17)}</span>
        <span class="reel-copy"><strong>${esc(item.name)}</strong><small>${esc(item.label)} · ${esc(humanBytes(item.size))}</small></span>
        <span class="reel-signal">${item.active ? icon("wave", 15) : icon("play", 11)}</span>
      </button>`).join("")
    : `<div class="cinema-empty">${icon("image", 20)}<span>当前工程没有其他可预览的在位素材</span></div>`;
  return `<div class="alt-layer cinema-layer" data-alt="B">
    <div class="alt-scrim cinema-scrim" data-preview-backdrop></div>
    <section class="cinema-sheet is-${kind}" role="dialog" aria-modal="true" aria-label="${esc(name)} 沉浸预览">
      <div class="cinema-handle" aria-hidden="true"><i></i></div>
      <header class="cinema-head">
        <span class="alt-kind tone-${kind}">${icon(copy.icon, 20)}</span>
        <div class="cinema-title">
          <span class="alt-kicker">${icon("play", 11)} IMMERSIVE MEDIA DOCK · 沉浸预览</span>
          <h2 title="${esc(name)}">${esc(name)}</h2>
        </div>
        <span class="alt-chip">${esc(label)} · ${esc(ext)}</span>
        <button type="button" class="alt-round" data-detail-action="preview-close" aria-label="关闭预览" title="关闭预览（Esc）">${icon("x", 18)}</button>
      </header>
      <div class="cinema-main">
        <div class="cinema-left">
          <div class="cinema-screen is-${kind}">
            ${mediaMarkup({ kind, label, name, project, url: preview.mediaUrl })}
            ${loaderMarkup()}
            <div class="cinema-screen-tags"><span><i></i>本地预览</span><span>${esc(ext)}</span></div>
          </div>
          <div class="cinema-under">
            <div><strong>${esc(name)}</strong><span>来自「${esc(project.name || "未命名工程")}」 · 原位引用，不修改源文件</span></div>
            <div class="cinema-badges"><span>${icon("storage", 13)} ${esc(humanBytes(footage.size))}</span><span data-media-detail>读取中…</span></div>
          </div>
        </div>
        <aside class="cinema-side">
          <div class="cinema-side-head"><span>工程里的可预览素材</span><small>${reel.length} 条</small></div>
          <div class="cinema-reel" aria-label="切换当前工程的可预览素材">${reelMarkup}</div>
          <div class="cinema-location"><span>${icon("folder", 14)} 本地位置</span><strong title="${esc(pathText)}">${esc(pathText)}</strong></div>
          ${actionButtons({ busyOpen, busyLocate, primaryClass: "cinema-open" })}
        </aside>
      </div>
      <footer class="cinema-foot"><span><kbd>Esc</kbd> 收起预览，回到工程详情</span><span>${icon("shield", 13)} 只读播放 · 当前为「沉浸放映舱」布局</span></footer>
    </section>
  </div>`;
}

export function renderAltPreview({ style, project, footage, name, kind, copy, preview, busyOpen, busyLocate, ext, pathText, reel, size }) {
  if (preview.failed) {
    return `<div class="alt-error-wrap">${errorMarkup(style, name, preview.failed)}</div>`;
  }
  const options = { project, footage, name, kind, label: copy.label, copy, preview, busyOpen, busyLocate, ext, pathText, reel, size };
  return style === "A" ? renderSpotlight(options) : renderCinema(options);
}

export class DetailSettings {
  constructor({ api, notify, initialStyle, onChange }) {
    this.api = api;
    this.notify = notify;
    this.style = normalizeStyle(initialStyle);
    this.onChange = onChange;
    this.visible = false;
    this.saving = false;
    this.error = "";
    this.trigger = null;
    this.root = document.createElement("div");
    this.root.className = "settings-layer";
    this.root.id = "settings-layer";
    document.body.appendChild(this.root);
    this.root.addEventListener("click", event => this._click(event));
    document.addEventListener("keydown", event => this._keydown(event));
  }

  open(trigger) {
    if (this.visible) return;
    this.trigger = trigger || document.activeElement;
    this.visible = true;
    this.error = "";
    this._paint();
    this._focusSelected();
  }

  close(restoreFocus = true) {
    if (!this.visible || this.saving) return;
    this.visible = false;
    this.error = "";
    this._paint();
    if (restoreFocus && this.trigger?.isConnected) this.trigger.focus();
  }

  async choose(style) {
    const next = normalizeStyle(style);
    if (this.saving || next === this.style) return;
    const previous = this.style;
    this.style = next;
    this.saving = true;
    this.error = "";
    this._paint();
    this.onChange(next);
    try {
      const result = await this.api.updateSettings(next);
      this.style = normalizeStyle(result.detail_style);
      this.saving = false;
      this._paint();
      this._focusSelected();
      this.notify(`详情布局已切换为「${STYLE_INFO[this.style].name}」，下次启动继续沿用`, "success");
    } catch (error) {
      this.style = previous;
      this.saving = false;
      this.error = error.message || "设置没有保存成功，请稍后再试。";
      this._paint();
      this.onChange(previous);
      this._focusSelected();
      this.notify(this.error, "error");
    }
  }

  _paint() {
    document.body.classList.toggle("settings-open", this.visible);
    if (!this.visible) {
      this.root.innerHTML = "";
      return;
    }
    const cards = STYLE_IDS.map(id => {
      const info = STYLE_INFO[id];
      const active = this.style === id;
      return `<button type="button" class="style-option ${active ? "is-selected" : ""}" data-style-pick="${id}" role="radio" aria-checked="${active}" ${this.saving ? "disabled" : ""}>
        <span class="style-swatch swatch-${id}" aria-hidden="true"><i></i><i></i><i></i></span>
        <span class="style-option-copy">
          <span class="style-option-top"><b>${id}</b><em>${info.badge}</em><i class="style-radio">${active ? icon("check", 13) : ""}</i></span>
          <strong>${info.name}</strong>
          <small>${info.copy}</small>
        </span>
      </button>`;
    }).join("");
    this.root.innerHTML = `<div class="settings-scrim" data-settings-backdrop></div>
      <section class="settings-dialog" role="dialog" aria-modal="true" aria-labelledby="settings-title" aria-describedby="settings-description" aria-busy="${this.saving}">
        <header class="settings-head">
          <span class="settings-symbol">${icon("settings", 22)}</span>
          <div><span class="settings-kicker">PREFERENCES · 本地设置</span><h2 id="settings-title">详情体验</h2></div>
          <button type="button" class="settings-close" data-settings-close aria-label="关闭设置" title="关闭设置（Esc）" ${this.saving ? "disabled" : ""}>${icon("x", 18)}</button>
        </header>
        <p id="settings-description" class="settings-lead">选择你查看素材的方式。切换后立即生效，并保存在这台电脑的本地库，下次启动继续沿用。</p>
        <div class="style-options" role="radiogroup" aria-label="工程详情布局">${cards}</div>
        <div class="settings-status" role="status">${this.saving ? `${icon("refresh", 14, "is-spinning")} 正在保存设置…` : this.error ? `${icon("alert", 14)} ${esc(this.error)}` : `${icon("shield", 14)} 仅影响详情页的查看与确认样式，不会移动或修改工程文件。`}</div>
        <footer class="settings-foot"><span>${icon("layers", 14)} 当前使用「${this.style} · ${STYLE_INFO[this.style].name}」</span><button type="button" class="settings-done" data-settings-close ${this.saving ? "disabled" : ""}>完成</button></footer>
      </section>`;
  }

  _focusSelected() {
    requestAnimationFrame(() => {
      if (!this.visible) return;
      const selected = this.root.querySelector(".style-option.is-selected");
      (selected || this.root.querySelector("[data-settings-close]"))?.focus();
    });
  }

  _click(event) {
    const target = event.target instanceof Element ? event.target : null;
    if (!target || !this.visible) return;
    const option = target.closest("[data-style-pick]");
    if (option) {
      this.choose(option.dataset.stylePick).catch(error => this.notify(error.message || "设置没有保存成功", "error"));
      return;
    }
    if (target.closest("[data-settings-close]") || target.matches("[data-settings-backdrop]")) this.close();
  }

  _keydown(event) {
    if (!this.visible) return;
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      this.close();
      return;
    }
    if (event.key !== "Tab") return;
    const dialog = this.root.querySelector(".settings-dialog");
    if (!dialog) return;
    const controls = [...dialog.querySelectorAll("button:not([disabled])")];
    if (!controls.length) {
      event.preventDefault();
      return;
    }
    const first = controls[0];
    const last = controls[controls.length - 1];
    const active = document.activeElement;
    if (event.shiftKey && (active === first || !dialog.contains(active))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (active === last || !dialog.contains(active))) {
      event.preventDefault();
      first.focus();
    }
  }
}
