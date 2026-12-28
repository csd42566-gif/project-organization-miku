import { esc } from "./art.js";
import { icon } from "./icons.js";
import { renderAltPreview } from "./detail-themes.js";

const PREVIEW_RULES = [
  ["video", ["mp4", "m4v", "webm", "mov", "ogv"]],
  ["audio", ["mp3", "wav", "m4a", "aac", "ogg", "oga", "flac"]],
  ["image", ["png", "jpg", "jpeg", "gif", "webp", "bmp", "avif"]],
];

function extensionOf(footage) {
  const name = String(footage?.name || footage?.resolved_path || footage?.source_path || "").toLowerCase();
  const last = name.split(/[\\/]/).pop() || "";
  const dot = last.lastIndexOf(".");
  return dot >= 0 ? last.slice(dot + 1) : "";
}

export function previewKind(footage) {
  const ext = extensionOf(footage);
  const match = PREVIEW_RULES.find(([, extensions]) => extensions.includes(ext));
  return match ? match[0] : null;
}

export function classifyFootage(footage) {
  const supported = previewKind(footage);
  if (supported) return supported;
  const kind = String(footage?.kind || "").toLowerCase();
  if (/video|视频|影片/.test(kind)) return "video";
  if (/audio|音频|音频文件|声音/.test(kind)) return "audio";
  if (/image|图片|图像|静帧/.test(kind)) return "image";
  return "file";
}

const isPresent = footage => Boolean(footage && (footage.exists_flag ?? footage.exists));

const COPY = {
  video: { label: "视频", icon: "film" },
  audio: { label: "音频", icon: "wave" },
  image: { label: "图片", icon: "image" },
};

function secondsText(milliseconds) {
  return `${(Math.max(0, milliseconds) / 1000).toFixed(1)}s`;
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

export class DetailExperience {
  constructor({ token, api, notify, onRemoved, onRestored, style = "C" }) {
    this.token = token;
    this.api = api;
    this.notify = notify;
    this.onRemoved = onRemoved;
    this.onRestored = onRestored;
    this.project = null;
    this.preview = null;
    this.modal = null;
    this.removals = [];
    this.busyOpen = false;
    this.busyLocate = false;
    this.launchTimer = 0;
    this.clock = 0;
    this.style = ["A", "B", "C"].includes(style) ? style : "C";
    this.root = document.createElement("div");
    this.root.className = "detail-layer";
    this.root.dataset.style = this.style;
    document.body.dataset.detailStyle = this.style;
    this.root.innerHTML = '<div data-preview-slot></div><div data-modal-slot></div><div class="undo-stack" aria-live="polite"></div><div data-launch-slot></div>';
    document.body.appendChild(this.root);
    this.previewSlot = this.root.querySelector("[data-preview-slot]");
    this.modalSlot = this.root.querySelector("[data-modal-slot]");
    this.undoStack = this.root.querySelector(".undo-stack");
    this.launchSlot = this.root.querySelector("[data-launch-slot]");
    this.root.addEventListener("click", event => this._rootClick(event));
    document.addEventListener("keydown", event => this._keydown(event));
  }

  sync(project) {
    const nextId = project?.id ?? null;
    const previousId = this.project?.id ?? null;
    if (nextId !== previousId) {
      this.preview = null;
      document.body.classList.remove("detail-preview-open");
      this.previewSlot.innerHTML = "";
      this.launchSlot.innerHTML = "";
      clearTimeout(this.launchTimer);
      if (this.modal && !this.modal.busy) this.closeModal(false);
    }
    this.project = project || null;
    this.mount();
  }

  setStyle(style) {
    const next = ["A", "B", "C"].includes(style) ? style : "C";
    if (next === this.style) return;
    this.style = next;
    this.root.dataset.style = next;
    document.body.dataset.detailStyle = next;
    this._retargetPreviewRows();
    this._paintPreview();
  }

  mount() {
    this._retargetPreviewRows();
    this._paintPreview();
  }

  _retargetPreviewRows() {
    const activeIndex = this.style === "C" && this.preview && this.project && this.preview.projectId === this.project.id ? this.preview.index : null;
    document.querySelectorAll("[data-footage-row]").forEach(row => {
      const active = activeIndex !== null && Number(row.dataset.footageRow) === activeIndex;
      row.classList.toggle("is-previewing", active);
      const button = row.querySelector("[data-preview-index]");
      if (!button) return;
      button.setAttribute("aria-pressed", String(active));
      button.setAttribute("aria-label", `${active ? "关闭" : "预览"} ${button.dataset.previewName || "素材"}`);
      button.innerHTML = `${icon(active ? "x" : "play", 12)}<span>${active ? "收起" : "预览"}</span>`;
    });
  }

  previewFootage(index) {
    if (!this.project) return;
    const footage = (this.project.footages || [])[index];
    if (!footage) return;
    if (!isPresent(footage)) {
      this.notify("这条素材当前不在磁盘上，无法预览", "warning");
      return;
    }
    const kind = previewKind(footage);
    if (!kind) {
      this.notify("这种素材格式暂不支持预览，可在 AE 中打开查看", "warning");
      return;
    }
    if (this.preview && this.preview.projectId === this.project.id && this.preview.index === index) {
      this.preview = null;
    } else {
      this.preview = { projectId: this.project.id, index, kind, loading: true, failed: null, mediaUrl: this._mediaUrl(this.project.id, index) };
      this.launchSlot.innerHTML = "";
      clearTimeout(this.launchTimer);
    }
    this._retargetPreviewRows();
    this._paintPreview();
    if (this.preview && this.style === "C") {
      requestAnimationFrame(() => {
        const row = document.querySelector(`[data-footage-row="${index}"]`);
        const list = row ? row.closest(".detail-list") : null;
        if (!row || !list) return;
        const rowBox = row.getBoundingClientRect();
        const listBox = list.getBoundingClientRect();
        if (rowBox.bottom > listBox.bottom) list.scrollTop += rowBox.bottom - listBox.bottom + 8;
        else if (rowBox.top < listBox.top) list.scrollTop -= listBox.top - rowBox.top + 8;
      });
    } else if (this.preview) {
      requestAnimationFrame(() => this.previewSlot.querySelector('[data-detail-action="preview-close"]')?.focus());
    }
  }

  previewPreferred() {
    if (!this.project) return;
    const priority = { video: 0, image: 1, audio: 2 };
    const candidates = (this.project.footages || []).map((footage, index) => ({ footage, index, kind: previewKind(footage) }))
      .filter(item => item.kind && isPresent(item.footage))
      .sort((left, right) => priority[left.kind] - priority[right.kind] || left.index - right.index);
    if (!candidates.length) {
      const hasAnyFootage = (this.project.footages || []).length > 0;
      this.notify(hasAnyFootage ? "当前没有可内联预览的在位素材（支持视频、音频与常见图片）" : "这个工程没有记录到素材引用", "warning");
      return;
    }
    if (this.preview && this.preview.projectId === this.project.id && this.preview.index === candidates[0].index) {
      this.preview = null;
      this._retargetPreviewRows();
      this._paintPreview();
      return;
    }
    this.previewFootage(candidates[0].index);
  }

  closePreview() {
    if (!this.preview) return;
    this.preview = null;
    this._retargetPreviewRows();
    this._paintPreview();
  }

  _mediaUrl(projectId, index) {
    return `/api/media?id=${encodeURIComponent(projectId)}&index=${encodeURIComponent(index)}&token=${encodeURIComponent(this.token)}`;
  }

  _paintPreview(root) {
    const preview = this.preview;
    const active = Boolean(preview && this.project && preview.projectId === this.project.id);
    document.body.classList.toggle("detail-preview-open", active);
    const inlineRoot = document.querySelector("[data-preview-root]");
    if (inlineRoot) inlineRoot.innerHTML = "";
    this.previewSlot.innerHTML = "";
    if (!active) return;
    const footage = (this.project.footages || [])[preview.index];
    if (!footage) {
      this.preview = null;
      document.body.classList.remove("detail-preview-open");
      return;
    }
    const targetRoot = this.style === "C" ? (root || inlineRoot) : this.previewSlot;
    if (!targetRoot) return;
    const copy = COPY[preview.kind];
    const name = String(footage.name || "未命名素材");
    if (preview.failed) {
      if (this.style === "C") {
        targetRoot.innerHTML = `<div class="preview-unavailable" role="alert">${icon("alert", 24)}<div><strong>这条素材暂时无法预览</strong><small>${esc(preview.failed)}</small></div><button type="button" data-detail-action="preview-close" aria-label="关闭预览">${icon("x", 15)}</button></div>`;
      } else {
        targetRoot.innerHTML = renderAltPreview({
          style: this.style, project: this.project, footage, name, kind: preview.kind, copy, preview,
          busyOpen: this.busyOpen, busyLocate: this.busyLocate, size: footage.size,
        });
      }
      return;
    }
    if (this.style !== "C") {
      const priority = { video: 0, image: 1, audio: 2 };
      const reel = (this.project.footages || []).map((item, index) => ({ footage: item, index, kind: previewKind(item) }))
        .filter(item => item.kind && isPresent(item.footage))
        .sort((left, right) => priority[left.kind] - priority[right.kind] || left.index - right.index)
        .map(item => ({ index: item.index, name: String(item.footage.name || "未命名素材"), kind: item.kind, label: COPY[item.kind].label, icon: COPY[item.kind].icon, size: item.footage.size, active: item.index === preview.index }));
      targetRoot.innerHTML = renderAltPreview({
        style: this.style, project: this.project, footage, name, kind: preview.kind, copy, preview,
        busyOpen: this.busyOpen, busyLocate: this.busyLocate,
        ext: (extensionOf(footage) || preview.kind).toUpperCase(),
        pathText: String(footage.resolved_path || footage.source_path || "未提供本地路径"),
        reel, size: footage.size,
      });
    } else {
    let media = "";
    if (preview.kind === "image") media = `<img class="inline-media inline-image" src="${preview.mediaUrl}" alt="${esc(name)} 的内联预览" draggable="false">`;
    else if (preview.kind === "audio") {
      media = `<div class="inline-audio-art">${icon("wave", 38)}</div><audio class="inline-audio" controls preload="metadata" src="${preview.mediaUrl}"></audio>`;
    } else media = `<video class="inline-media" controls preload="metadata" playsinline src="${preview.mediaUrl}"></video>`;
    targetRoot.innerHTML = `<div class="inline-preview is-${preview.kind}">
      <div class="inline-player ${preview.kind === "audio" ? "is-audio" : ""}">
        ${media}
        <span class="inline-badge"><i></i>${copy.label} · 内联预览</span>
        <span class="inline-loading">${icon("refresh", 15, "is-spinning")} 正在读取本地素材…</span>
        <button type="button" class="inline-close" data-detail-action="preview-close" aria-label="收起预览" title="收起预览（Esc）">${icon("x", 15)}</button>
      </div>
      <aside class="inline-info">
        <p class="inline-eyebrow">QUICK PREVIEW</p>
        <strong class="inline-name" title="${esc(name)}">${esc(name)}</strong>
        <span class="inline-type">${icon(copy.icon, 13)} ${copy.label} · 本地引用</span>
        <dl class="inline-facts">
          <div><dt>文件大小</dt><dd>${esc(humanBytes(footage.size))}</dd></div>
          <div><dt>${preview.kind === "image" ? "分辨率" : "播放时长"}</dt><dd data-media-detail>${preview.kind === "image" ? "读取中…" : "读取中…"}</dd></div>
        </dl>
        <div class="inline-buttons">
          <button type="button" class="inline-reveal" data-detail-action="reveal-footage" ${this.busyLocate ? "disabled" : ""}>${icon("locate", 14)} ${this.busyLocate ? "正在定位…" : "定位原文件"}</button>
          <button type="button" class="inline-open" data-detail-action="open-ae" ${this.busyOpen ? "disabled" : ""}>${icon("spark", 14)} 用 AE 打开</button>
        </div>
      </aside>
    </div>
    <p class="inline-hint"><i></i>轻量预览 · 按 <kbd>Esc</kbd> 收起并返回工程详情</p>`;
    }
    const renderedRoot = this.style === "C" ? document.querySelector("[data-preview-root]") : this.previewSlot;
    const mediaNode = renderedRoot?.querySelector("video, audio, img");
    if (!mediaNode) return;
    const finished = event => {
      if (!this.preview || this.preview.index !== preview.index || this.preview.projectId !== preview.projectId) return;
      if (!renderedRoot.contains(mediaNode)) return;
      if (event?.type === "error") {
        this.preview.failed = preview.kind === "image"
          ? "文件可能已损坏或不是浏览器支持的图片编码。可定位原文件后查看。"
          : "文件可能已损坏，或编码不受当前浏览器支持。可定位原文件后用 AE 或系统播放器查看。";
        this.preview.loading = false;
        this._paintPreview();
        return;
      }
      this.preview.loading = false;
      renderedRoot.querySelector(".inline-loading")?.classList.add("is-done");
      const detail = renderedRoot.querySelector("[data-media-detail]");
      if (!detail) return;
      if (preview.kind === "image") {
        detail.textContent = mediaNode.naturalWidth && mediaNode.naturalHeight ? `${mediaNode.naturalWidth} × ${mediaNode.naturalHeight}` : "—";
        return;
      }
      const duration = Number(mediaNode.duration);
      detail.textContent = Number.isFinite(duration) && duration > 0 ? this._clockText(duration) : "—";
    };
    mediaNode.addEventListener("error", finished);
    if (preview.kind === "image") {
      mediaNode.addEventListener("load", finished);
      if (mediaNode.complete) finished();
    } else {
      mediaNode.addEventListener("loadedmetadata", finished);
      if (mediaNode.readyState >= 1) finished();
    }
  }

  _clockText(seconds) {
    const total = Math.max(0, Math.floor(seconds));
    return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
  }

  async perform(action, trigger) {
    if (action === "preview-best") this.previewPreferred();
    else if (action === "preview-close") this.closePreview();
    else if (action === "open-ae") await this.openAE();
    else if (action === "reveal-footage") await this.revealFootage();
    else if (action === "remove-request") this.openRemoveDialog(trigger);
  }

  async openAE() {
    if (!this.project || this.busyOpen) return;
    this.busyOpen = true;
    const project = this.project;
    const buttons = [...document.querySelectorAll('[data-detail-action="open-ae"]')];
    buttons.forEach(button => { button.disabled = true; });
    this._launch("pending", `正在请求打开「${project.name}」`, "通过系统文件关联启动 After Effects。", "准备中");
    try {
      await this.api.openProjectFile(project.id);
      this._launch("success", `已交给系统打开「${project.name}」`, "若 After Effects 没有出现，请检查 .aep 文件关联。", "已发送");
    } catch (error) {
      this._launch("error", "没能打开这个工程", error.message || "系统没有接受打开请求。", "未启动");
    } finally {
      this.busyOpen = false;
      buttons.forEach(button => { if (button.isConnected) button.disabled = false; });
    }
  }

  async revealFootage() {
    if (!this.project || !this.preview || this.busyLocate) return;
    const index = this.preview.index;
    this.busyLocate = true;
    this._paintPreview();
    try {
      await this.api.revealProject(this.project.id, index);
      this.notify("已在资源管理器中定位原文件", "success");
    } catch (error) {
      this.notify(error.message || "无法定位原文件", "error");
    } finally {
      this.busyLocate = false;
      this._paintPreview();
    }
  }

  _launch(state, title, detail, tag) {
    clearTimeout(this.launchTimer);
    const symbol = state === "pending" ? "refresh" : state === "success" ? "checkCircle" : "alert";
    this.launchSlot.innerHTML = `<div class="launch-feedback is-${state}" role="${state === "error" ? "alert" : "status"}">
      <span class="launch-symbol">${icon(symbol, 22, state === "pending" ? "is-spinning" : "")}</span>
      <div class="launch-copy"><strong>${esc(title)}</strong><span>${esc(detail)}</span></div>
      <span class="launch-state">${esc(tag)}</span>
      ${state === "pending" ? '<i class="launch-progress"></i>' : ""}
    </div>`;
    if (state !== "pending") {
      this.launchTimer = window.setTimeout(() => { this.launchSlot.innerHTML = ""; }, state === "error" ? 5200 : 4200);
    }
  }

  openRemoveDialog(trigger) {
    if (!this.project || this.modal) return;
    this.modal = { project: { ...this.project, comps: [...(this.project.comps || [])], footages: [...(this.project.footages || [])] }, trigger, busy: false, error: "" };
    this._paintModal("cancel");
  }

  closeModal(restoreFocus = true) {
    if (!this.modal || this.modal.busy) return;
    const trigger = this.modal.trigger;
    this.modal = null;
    this._paintModal();
    if (restoreFocus && trigger?.isConnected) trigger.focus();
  }

  _paintModal(focus = "") {
    const modal = this.modal;
    document.body.classList.toggle("detail-dialog-open", Boolean(modal));
    if (!modal) {
      this.modalSlot.innerHTML = "";
      return;
    }
    const project = modal.project;
    const name = project.name || "未命名工程";
    const footages = project.footages || [];
    const comps = Number(project.comp_count ?? project.comps?.length) || 0;
    const layers = Number(project.layer_count) || 0;
    const missing = Number(project.missing_count) || 0;
    const initial = esc(Array.from(name.trim())[0] || "项");
    this.modalSlot.innerHTML = `<div class="remove-scrim" data-modal-backdrop>
      <section class="remove-dialog" role="alertdialog" aria-modal="true" aria-labelledby="remove-title" aria-describedby="remove-description" tabindex="-1">
        <div class="remove-beam"></div>
        <header class="remove-head">
          <div><p class="remove-eyebrow">REMOVE FROM INDEX</p><h2 id="remove-title">移出「<em>${esc(name)}</em>」？</h2></div>
          <button type="button" class="remove-x" data-modal-cancel aria-label="取消并关闭" ${modal.busy ? "disabled" : ""}>${icon("x", 16)}</button>
        </header>
        <div class="remove-project"><span class="remove-art">${initial}</span><div><strong>${esc(name)}</strong><small>${esc(project.path || "仅从 Project Organization（ みく） 的本地索引移出")}</small></div><span class="remove-badge">${icon("shield", 13)} 本地工程</span></div>
        <p id="remove-description" class="remove-lead">只移出 Project Organization（ みく） 的<strong>索引记录</strong>，<em>不会删除</em>你的工程与素材源文件。</p>
        <div class="remove-impact">
          <div><span class="impact-icon safe">${icon("checkCircle", 18)}</span><span><strong>磁盘文件原样保留</strong><small>工程、素材和文件夹都留在原位置</small></span></div>
          <div><span class="impact-icon amber">${icon("layers", 18)}</span><span><strong>移除索引与关联</strong><small>${comps} 个合成 · ${footages.length} 条引用 · ${layers} 个图层${missing ? ` · ${missing} 个缺失引用` : ""}</small></span></div>
        </div>
        <div class="remove-window">${icon("clock", 16)}<span>移出后 <strong>10 秒内可以撤回</strong>，将恢复原有记录与素材关联。</span></div>
        ${modal.error ? `<p class="remove-error" role="alert">${icon("alert", 15)}<span>${esc(modal.error)}</span></p>` : ""}
        <footer class="remove-foot">
          <span class="remove-hint"><kbd>Esc</kbd> 取消</span>
          <button type="button" class="remove-btn quiet" data-modal-cancel ${modal.busy ? "disabled" : ""}>保留工程</button>
          <button type="button" class="remove-btn danger" data-modal-confirm ${modal.busy ? "disabled" : ""}>${modal.busy ? `${icon("refresh", 15, "is-spinning")} 正在移出…` : `${icon("trash", 15)} 移出工程库`}</button>
        </footer>
      </section>
    </div>`;
    const dialog = this.modalSlot.querySelector(".remove-dialog");
    if (!dialog) return;
    if (focus === "cancel") dialog.querySelector("[data-modal-cancel].remove-btn")?.focus();
    else if (focus === "confirm") dialog.querySelector("[data-modal-confirm]")?.focus();
    else dialog.focus();
  }

  async _confirmRemoval() {
    const modal = this.modal;
    if (!modal || modal.busy) return;
    modal.busy = true;
    modal.error = "";
    this._paintModal();
    let job;
    try {
      job = await this.api.removeProject(modal.project.id);
    } catch (error) {
      modal.busy = false;
      modal.error = error.message || "移出没有完成，请稍后再试。";
      this._paintModal("confirm");
      return;
    }
    const focusTarget = modal.trigger;
    this.modal = null;
    this._paintModal();
    if (focusTarget?.isConnected) focusTarget.blur();
    this.preview = null;
    this._retargetPreviewRows();
    this._addRemoval(job);
    this.notify(`「${job.project_name}」已移出索引，原文件未动，10 秒内可撤回`, "success");
    try {
      await this.onRemoved(job);
    } catch (error) {
      this.notify(error.message || "工程库刷新失败，请手动刷新概览", "warning");
    }
  }

  _addRemoval(job) {
    const remaining = Math.max(0, Number(job.undo_seconds ?? 10) * 1000);
    this.removals.push({ ...job, totalMs: Math.max(remaining, 1), deadline: Date.now() + remaining, busy: false, error: "", state: job.undo_available === false ? "expired" : "active" });
    this._renderUndo();
    this._startClock();
  }

  _startClock() {
    if (this.clock) return;
    this.clock = window.setInterval(() => this._tickUndo(), 100);
  }

  _stopClockIfIdle() {
    if (this.clock && !this.removals.some(item => item.state === "active")) {
      clearInterval(this.clock);
      this.clock = 0;
    }
  }

  _tickUndo() {
    const now = Date.now();
    let expired = false;
    for (const item of this.removals) {
      if (item.state !== "active") continue;
      const left = item.deadline - now;
      if (left <= 0) {
        item.state = "expired";
        expired = true;
        window.setTimeout(() => {
          this.removals = this.removals.filter(entry => entry !== item);
          this._renderUndo();
          this._stopClockIfIdle();
        }, 1500);
        continue;
      }
      this._paintUndoCountdown(item, left);
    }
    if (expired) {
      this._renderUndo();
      this._stopClockIfIdle();
    }
  }

  _paintUndoCountdown(item, left) {
    const node = [...this.undoStack.querySelectorAll("[data-undo-id]")].find(entry => entry.dataset.undoId === item.id);
    if (!node) return;
    const number = node.querySelector("[data-undo-count]");
    const bar = node.querySelector("[data-undo-bar]");
    if (number) number.textContent = (Math.max(0, left) / 1000).toFixed(1);
    if (bar) bar.style.width = `${Math.max(0, Math.min(100, left / item.totalMs * 100))}%`;
  }

  _renderUndo() {
    this.undoStack.innerHTML = this.removals.map(item => {
      const left = Math.max(0, item.deadline - Date.now());
      const active = item.state === "active";
      const name = esc(item.project_name || "该工程");
      return `<div class="undo-dock ${active ? "" : "is-expired"} ${item.error ? "has-error" : ""}" data-undo-id="${esc(item.id)}" role="status">
        <span class="undo-symbol">${icon(active ? "undo" : "clock", 20)}</span>
        <div class="undo-copy"><strong>${active || item.busy ? `已移出「${name}」` : `「${name}」已过恢复时间`}</strong><span>${item.error ? esc(item.error) : active ? `原工程文件未改动 · <b data-undo-count>${(left / 1000).toFixed(1)}</b> 秒内可撤回` : "索引不会被自动恢复，仍可重新导入工程。"}</span></div>
        ${active ? `<button type="button" class="undo-action" data-undo-restore="${esc(item.id)}" ${item.busy ? "disabled" : ""}>${item.busy ? `${icon("refresh", 14, "is-spinning")} 正在撤回…` : `${icon("undo", 14)} 撤回移出`}</button>` : ""}
        <i class="undo-timer" data-undo-bar style="width:${active ? Math.max(0, Math.min(100, left / item.totalMs * 100)) : 0}%"></i>
      </div>`;
    }).join("");
  }

  async _restore(id) {
    const item = this.removals.find(entry => entry.id === id);
    if (!item || item.state !== "active" || item.busy) return;
    item.busy = true;
    item.error = "";
    this._renderUndo();
    let result;
    try {
      result = await this.api.restoreRemoval(id);
    } catch (error) {
      item.busy = false;
      item.error = error.message || "撤回没有完成，请稍后再试。";
      if (/窗口|过期/.test(item.error)) item.state = "expired";
      this._renderUndo();
      this.notify(item.error, "error");
      if (item.state === "active") {
        const button = [...this.undoStack.querySelectorAll("[data-undo-restore]")].find(entry => entry.dataset.undoRestore === item.id);
        button?.focus();
      }
      return;
    }
    this.removals = this.removals.filter(entry => entry !== item);
    this._renderUndo();
    this._stopClockIfIdle();
    this.notify(`「${item.project_name}」已恢复到工程库`, "success");
    try {
      await this.onRestored({ ...item, ...result });
    } catch (error) {
      this.notify(error.message || "工程已恢复，但详情页刷新失败，请从工程库重新打开", "warning");
    }
  }

  async _rootClick(event) {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;
    if (target.matches("[data-preview-backdrop]") && this.preview && this.style !== "C" && !document.body.classList.contains("gate-open")) {
      this.closePreview();
      return;
    }
    if (target.closest("[data-modal-cancel]")) {
      if (this.modal && !this.modal.busy) this.closeModal();
      return;
    }
    if (target.matches("[data-modal-backdrop]")) {
      this.closeModal();
      return;
    }
    if (target.closest("[data-modal-confirm]")) {
      await this._confirmRemoval();
      return;
    }
    const undo = target.closest("[data-undo-restore]");
    if (undo) await this._restore(undo.dataset.undoRestore);
  }

  _keydown(event) {
    if (this.modal) {
      if (event.key === "Escape") {
        event.preventDefault();
        if (!this.modal.busy) this.closeModal();
        return;
      }
      if (event.key === "Tab") {
        const dialog = this.modalSlot.querySelector(".remove-dialog");
        if (!dialog) return;
        const buttons = [...dialog.querySelectorAll("button:not([disabled])")];
        if (!buttons.length) {
          event.preventDefault();
          dialog.focus();
          return;
        }
        const first = buttons[0];
        const last = buttons[buttons.length - 1];
        const active = document.activeElement;
        if (event.shiftKey && (active === first || !dialog.contains(active))) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && (active === last || !dialog.contains(active))) {
          event.preventDefault();
          first.focus();
        }
      }
      return;
    }
    if (event.key === "Escape" && this.preview && !document.body.classList.contains("gate-open")) {
      event.preventDefault();
      this.closePreview();
      document.querySelector('[data-detail-action="preview-best"]')?.focus();
      return;
    }
    if (this.style !== "C" && this.preview && event.key === "Tab" && !document.body.classList.contains("gate-open")) {
      const dialog = this.previewSlot.querySelector(".spotlight-dialog, .cinema-sheet");
      if (!dialog) return;
      const controls = [...dialog.querySelectorAll("button:not([disabled]), video[controls], audio[controls]")];
      if (!controls.length) {
        event.preventDefault();
        dialog.focus();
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
}
