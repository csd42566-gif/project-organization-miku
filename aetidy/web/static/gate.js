/* Project Organization（ みく） · 执行确认（夜航蓝）
 * 交互语义参考 DawnUI「AI Moments 16 · Approval Gate」：
 * Required Notice: Copyright 2026 清晨方白晓 (Fang Baixiao in the morning)
 * DawnUI is licensed under PolyForm Noncommercial License 1.0.0；
 * 商用需作者许可。本文件为独立实现的夜航蓝适配版，未使用其黑灰示例皮肤。
 */

import { icon } from "./icons.js";
import { esc } from "./art.js";

const C_RING = 2 * Math.PI * 10;
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

function kindClass(item) {
  if (item.kind === "folder") return "is-folder";
  return ["aep", "aepx"].includes(String(item.ext).toLowerCase()) ? "is-aep" : "is-file";
}

function kindLabel(item) {
  return item.kind === "folder" ? "文件夹" : `.${String(item.ext || "aep").toLowerCase()}`;
}

export class ApprovalGate {
  constructor(root, { api, onRefresh, notify }) {
    this.root = root;
    this.api = api;
    this.onRefresh = onRefresh;
    this.notify = notify;
    this.phase = "closed";
    this.items = [];
    this.job = null;
    this.run = 0;
    this.savedFocus = null;
    this.raf = 0;
    root.addEventListener("click", event => this._click(event));
    document.addEventListener("keydown", event => this._key(event));
  }

  open(items) {
    if (!items.length) return;
    this.run += 1;
    this.items = items;
    this.job = null;
    this.savedFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    this.phase = "ask";
    this.root.hidden = false;
    document.body.classList.add("gate-open");
    this._paintAsk();
    requestAnimationFrame(() => this._focus("[data-gate='deny']"));
  }

  _frame(inner) {
    return `<div class="gate-backdrop"></div>${inner}`;
  }

  _paintAsk() {
    const items = this.items;
    const first = items[0];
    const title = items.length === 1
      ? (first.kind === "folder" ? `扫描并导入「${esc(first.name)}」？` : `将「${esc(first.name)}」加入工程库？`)
      : `将 ${items.length} 项工程加入本地库？`;
    const desc = first.kind === "folder" && items.length === 1
      ? "Project Organization（ みく） 会只读扫描文件夹内的 .aep / .aepx 工程，再把解析结果写入本地索引。"
      : "Project Organization（ みく） 会只读解析所选工程，再把合成、图层与素材引用写入本地索引。";
    const rows = items.slice(0, 3).map(item => `<div class="gate-pick">
        <span class="gate-file ${kindClass(item)}">${icon(item.kind === "folder" ? "folder" : "file", 19)}</span>
        <span class="gate-pick-copy"><strong>${esc(item.name)}</strong><small>${esc(item.parent)}</small></span>
        <em>${esc(kindLabel(item))}</em>
      </div>`).join("");
    const more = items.length > 3 ? `<div class="gate-more">另有 ${items.length - 3} 项选择</div>` : "";
    const note = first.kind === "folder"
      ? "文件夹可能包含多个工程，实际导入数量以解析结果为准。"
      : "若工程已在库中，本次会刷新它的索引信息。";
    this.root.innerHTML = this._frame(`<section class="gate-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gate-title" aria-describedby="gate-desc" data-phase="ask">
      <div class="gate-beam" aria-hidden="true"></div>
      <header class="gate-head">
        <div class="gate-brand"><span class="brand-glyph">${icon("spark", 19)}</span><span><strong>Project Organization（ みく）</strong><em>执行确认</em></span></div>
        <span class="gate-seal">${icon("shield", 14)} LOCAL ONLY</span>
      </header>
      <div class="gate-intro">
        <div class="gate-symbol">${icon("upload", 28)}</div>
        <div><p class="gate-eyebrow">等待你的确认</p><h2 id="gate-title">${title}</h2><p id="gate-desc">${desc}</p></div>
      </div>
      <div class="gate-sheet">
        <div class="gate-sheet-head"><span>${icon("layers", 15)} 本次选择</span><em>${items.length} 项</em></div>
        <div class="gate-picks">${rows}${more}</div>
      </div>
      <div class="gate-facts">
        <div><span class="fact-icon blue">${icon("storage", 18)}</span><span><small>写入范围</small><strong>仅本地工程库索引</strong></span></div>
        <div><span class="fact-icon green">${icon("lock", 18)}</span><span><small>源文件</small><strong>只读解析 · 不移动 · 不删除</strong></span></div>
      </div>
      <p class="gate-warning">${icon("info", 16)}<span>${note} 本次完成后，新增记录有 10 秒撤回窗口。</span></p>
      <footer class="gate-footer">
        <button type="button" class="gate-btn gate-deny" data-gate="deny" autofocus>暂不导入</button>
        <span class="gate-hint"><kbd>Esc</kbd> 取消</span>
        <button type="button" class="gate-btn gate-approve" data-gate="approve">${icon("check", 17)} 允许这一次</button>
      </footer>
    </section>`);
  }

  _paintDenied() {
    this.root.innerHTML = this._frame(`<section class="gate-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gate-title" aria-describedby="gate-desc" data-phase="denied">
      ${this._simpleHead()}
      <div class="gate-result compact"><div class="gate-result-icon amber">${icon("shield", 29)}</div><div><p class="gate-eyebrow">已拒绝 · 安全收束</p><h2 id="gate-title">好的，没有改动任何文件。</h2><p id="gate-desc">审批已取消，工程库与本地索引保持原样。你可以随时重新选择工程。</p></div></div>
      <footer class="gate-footer end"><button type="button" class="gate-btn gate-quiet" data-gate="close" autofocus>返回工作台</button></footer>
    </section>`);
  }

  _paintRunning(job) {
    const total = job.total || this.items.length;
    this.root.innerHTML = this._frame(`<section class="gate-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gate-title" aria-describedby="gate-desc" data-phase="running">
      ${this._simpleHead()}
      <div class="gate-result compact"><div class="gate-result-icon spinning">${icon("refresh", 29)}</div><div><p class="gate-eyebrow">正在写入本地索引</p><h2 id="gate-title">正在导入所选工程…</h2><p id="gate-desc">按实际条目推进，请保持 Project Organization（ みく） 打开。</p></div></div>
      <div class="gate-progress" role="status" aria-live="polite">
        <div class="progress-head"><span data-gate-el="current">准备读取…</span><strong data-gate-el="count">${job.completed || 0} / ${total}</strong></div>
        <div class="progress-track"><i data-gate-el="bar" style="transform:scaleX(${total ? (job.completed || 0) / total : 0})"></i></div>
        <div class="progress-foot"><span>已处理 ${job.completed || 0} 项</span><span>共 ${total} 项</span></div>
      </div>
    </section>`);
  }

  _simpleHead() {
    return `<div class="gate-beam" aria-hidden="true"></div><header class="gate-head"><div class="gate-brand"><span class="brand-glyph">${icon("spark", 19)}</span><span><strong>Project Organization（ みく）</strong><em>执行确认</em></span></div><span class="gate-seal">${icon("shield", 14)} LOCAL ONLY</span></header>`;
  }

  _paintDone(job, expired = false) {
    const failed = job.failed ? job.failed.length : 0;
    let title = "索引已更新";
    let desc = "";
    if (job.added > 0) {
      title = `已导入 ${job.added} 个新工程`;
      desc = job.updated > 0 ? `新增 ${job.added} 个工程，并刷新 ${job.updated} 个已有工程。` : "解析结果已经写入本地索引，原始工程文件保持不变。";
    } else if (job.updated > 0) {
      desc = `刷新了 ${job.updated} 个已有工程，没有新增记录。原始工程文件保持不变。`;
    } else {
      title = "没有写入新的工程";
      desc = failed ? "所选位置中没有可读取的受支持工程，详见下方提示。" : "所选位置中没有找到受支持的 .aep / .aepx 工程。";
    }
    if (failed) desc += ` 有 ${failed} 项未能读取，其余结果已保留。`;
    const counts = [`<span class="gate-count blue">新增 <strong>${job.added}</strong></span>`, `<span class="gate-count violet">更新 <strong>${job.updated}</strong></span>`];
    if (failed) counts.push(`<span class="gate-count amber">未读取 <strong>${failed}</strong></span>`);
    const canUndo = job.added > 0 && job.undo_available && !expired;
    const status = expired ? `<div class="gate-window expired">${icon("clock", 17)}<span><strong>撤回窗口已结束</strong><small>索引结果已保留，源文件保持不变。</small></span></div>`
      : canUndo ? `<div class="gate-window"><span class="undo-ring"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" class="ring-track"/><circle data-gate-el="ring" cx="12" cy="12" r="10" class="ring-value" style="stroke-dasharray:${C_RING};stroke-dashoffset:0"/></svg>${icon("undo", 11)}</span><span><strong>10 秒内可撤回</strong><small data-gate-el="left">本次只移除新入库的索引记录</small></span></div>`
      : "";
    this.root.innerHTML = this._frame(`<section class="gate-dialog success-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gate-title" aria-describedby="gate-desc" data-phase="done">
      ${this._simpleHead()}
      <div class="gate-result compact" role="status" aria-live="polite"><div class="gate-result-icon ${failed ? "amber" : "green"}">${icon(failed ? "alert" : "check", 29)}</div><div><p class="gate-eyebrow">${failed ? "导入完成 · 有提示" : "执行完成 · 本地索引已同步"}</p><h2 id="gate-title">${title}</h2><p id="gate-desc">${desc}</p></div></div>
      <div class="gate-counts">${counts.join("")}</div>
      ${status}
      <footer class="gate-footer ${canUndo ? "" : "end"}">
        ${canUndo ? "" : `<span class="gate-hint"><kbd>Esc</kbd> 关闭</span>`}
        <button type="button" class="gate-btn ${canUndo ? "gate-quiet" : "gate-quiet"}" data-gate="close" ${canUndo ? "" : "autofocus"}>完成</button>
        ${canUndo ? `<button type="button" class="gate-btn gate-undo" data-gate="undo">${icon("undo", 16)} 撤回新增</button>` : ""}
      </footer>
    </section>`);
  }

  _paintUndone(job) {
    const tail = job.updated > 0 ? `；${job.updated} 个已有工程的刷新结果保留。源文件始终未受影响。` : "，原始工程文件与素材均未受影响。";
    this.root.innerHTML = this._frame(`<section class="gate-dialog success-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gate-title" aria-describedby="gate-desc" data-phase="undone">
      ${this._simpleHead()}
      <div class="gate-result compact" role="status" aria-live="polite"><div class="gate-result-icon amber">${icon("undo", 29)}</div><div><p class="gate-eyebrow">已撤回本次操作</p><h2 id="gate-title">已移除 ${job.removed} 个新工程的索引。</h2><p id="gate-desc">本地索引已恢复到本次导入前的新增状态${tail}</p></div></div>
      <footer class="gate-footer end"><button type="button" class="gate-btn gate-quiet" data-gate="close" autofocus>返回工作台</button></footer>
    </section>`);
  }

  _paintError(message) {
    this.root.innerHTML = this._frame(`<section class="gate-dialog success-dialog" role="alertdialog" aria-modal="true" aria-labelledby="gate-title" aria-describedby="gate-desc" data-phase="error">
      ${this._simpleHead()}
      <div class="gate-result compact"><div class="gate-result-icon red">${icon("alert", 29)}</div><div><p class="gate-eyebrow">执行没有完成</p><h2 id="gate-title">导入遇到了问题。</h2><p id="gate-desc">${esc(message || "服务暂时不可用，请稍后重试。")}</p></div></div>
      <footer class="gate-footer end"><button type="button" class="gate-btn gate-quiet" data-gate="close" autofocus>关闭并检查工程库</button></footer>
    </section>`);
  }

  async _click(event) {
    const button = event.target.closest("[data-gate]");
    if (!button) return;
    const action = button.dataset.gate;
    if (action === "deny") this._deny();
    else if (action === "approve") await this._approve();
    else if (action === "undo") await this._undo();
    else if (action === "close") this.close();
  }

  _deny() {
    if (this.phase !== "ask") return;
    this.run += 1;
    this.phase = "denied";
    this._paintDenied();
    requestAnimationFrame(() => this._focus("[data-gate='close']"));
  }

  async _approve() {
    if (this.phase !== "ask") return;
    const run = ++this.run;
    this.phase = "running";
    this._paintRunning({ total: this.items.length, completed: 0 });
    try {
      let job = await this.api.startImport(this.items.map(item => item.path));
      while (run === this.run && ["queued", "running"].includes(job.state)) {
        this.job = job;
        this._updateProgress(job);
        await wait(100);
        if (run !== this.run) return;
        job = await this.api.importStatus(job.id);
      }
      if (run !== this.run) return;
      this.job = job;
      if (job.state === "failed") {
        this.phase = "error";
        this._paintError(job.error || "导入任务意外中止");
        this.notify("导入没有完成，请检查提示", "error");
        this.onRefresh();
        this._focus("[data-gate='close']");
        return;
      }
      this.phase = "done";
      this._paintDone(job);
      this.onRefresh();
      if (job.added > 0 && job.undo_available) this._startCountdown(job);
      else requestAnimationFrame(() => this._focus("[data-gate='close']"));
      if (job.failed && job.failed.length) this.notify(`有 ${job.failed.length} 项未能读取，其余结果已保存`, "warning");
    } catch (error) {
      if (run !== this.run) return;
      this.phase = "error";
      this._paintError(error.message);
      this.notify(error.message || "导入失败", "error");
      this.onRefresh();
      this._focus("[data-gate='close']");
    }
  }

  _updateProgress(job) {
    const percent = job.total ? Math.min(1, job.completed / job.total) : 0;
    const current = this.root.querySelector("[data-gate-el='current']");
    const count = this.root.querySelector("[data-gate-el='count']");
    const bar = this.root.querySelector("[data-gate-el='bar']");
    if (current) current.textContent = job.current ? `正在读取 ${job.current}` : "正在写入索引…";
    if (count) count.textContent = `${job.completed} / ${job.total}`;
    if (bar) bar.style.transform = `scaleX(${percent})`;
  }

  _startCountdown(job) {
    cancelAnimationFrame(this.raf);
    const total = Math.max(0.1, Math.min(10, job.undo_seconds || 10));
    const deadline = performance.now() + total * 1000;
    const tick = () => {
      if (this.phase !== "done") return;
      const left = Math.max(0, deadline - performance.now());
      const fraction = left / (total * 1000);
      const ring = this.root.querySelector("[data-gate-el='ring']");
      const label = this.root.querySelector("[data-gate-el='left']");
      const title = this.root.querySelector(".gate-window strong");
      if (ring) ring.style.strokeDashoffset = String(C_RING * (1 - fraction));
      if (label) label.textContent = `还剩 ${(left / 1000).toFixed(1)} 秒 · 只移除本批新增索引`;
      if (left <= 0) {
        if (title) title.textContent = "撤回窗口已结束";
        this.phase = "expired";
        this._paintDone(job, true);
        this._focus("[data-gate='close']");
        return;
      }
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }

  async _undo() {
    if (this.phase !== "done" || !this.job) return;
    cancelAnimationFrame(this.raf);
    this.phase = "undoing";
    const button = this.root.querySelector("[data-gate='undo']");
    if (button) { button.disabled = true; button.textContent = "正在撤回…"; }
    try {
      const job = await this.api.undoImport(this.job.id);
      this.job = job;
      this.phase = "undone";
      this._paintUndone(job);
      this.notify(`已撤回，移除 ${job.removed} 个新工程的索引`, "info");
      this.onRefresh();
      this._focus("[data-gate='close']");
    } catch (error) {
      this.phase = "done";
      if (/窗口已结束/.test(error.message)) {
        this._paintDone(this.job, true);
        this.notify("10 秒撤回窗口已结束", "info");
      } else {
        this._paintError(error.message);
        this.phase = "error";
        this.notify(error.message || "撤回没有完成", "error");
      }
      this.onRefresh();
      this._focus("[data-gate='close']");
    }
  }

  close() {
    if (["running", "undoing"].includes(this.phase)) return;
    this.run += 1;
    cancelAnimationFrame(this.raf);
    this.phase = "closed";
    this.root.hidden = true;
    this.root.innerHTML = "";
    document.body.classList.remove("gate-open");
    if (this.savedFocus && document.contains(this.savedFocus)) this.savedFocus.focus({ preventScroll: true });
    this.savedFocus = null;
  }

  _focus(selector) {
    const target = this.root.querySelector(selector);
    if (target) target.focus({ preventScroll: true });
  }

  _key(event) {
    if (this.phase === "closed") return;
    if (event.key === "Escape") {
      event.preventDefault();
      if (this.phase === "ask") this._deny();
      else if (["denied", "done", "undone", "expired", "error"].includes(this.phase)) this.close();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = [...this.root.querySelectorAll("button:not([disabled])")];
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }
}
