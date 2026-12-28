import { icon } from "./icons.js";
import { artMarkup, esc } from "./art.js";
import { ApprovalGate } from "./gate.js";
import { DetailExperience, classifyFootage, previewKind } from "./detail-actions.js";
import { DetailSettings, normalizeStyle } from "./detail-themes.js";

const TOKEN = document.querySelector('meta[name="aetidy-token"]').content;

async function request(path, { method = "GET", body } = {}) {
  const init = { method, headers: { "X-AeMiku-Token": TOKEN } };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error("无法连接本地服务，请重新启动 Project Organization（ みく）");
  }
  let data = {};
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw new Error(data.error || `请求没有成功（${response.status}）`);
  return data;
}

const api = {
  snapshot: () => request("/api/snapshot"),
  projects: (query, missing) => request(`/api/projects?q=${encodeURIComponent(query)}&missing=${missing ? 1 : 0}`),
  detail: id => request(`/api/project?id=${encodeURIComponent(id)}`),
  pick: mode => request("/api/pick", { method: "POST", body: { mode } }),
  startImport: paths => request("/api/import/start", { method: "POST", body: { paths } }),
  importStatus: id => request(`/api/import/status?id=${encodeURIComponent(id)}`),
  undoImport: id => request("/api/import/undo", { method: "POST", body: { id } }),
  openProjectFile: id => request("/api/project/open", { method: "POST", body: { id, action: "ae" } }),
  removeProject: id => request("/api/project/remove", { method: "POST", body: { id } }),
  restoreRemoval: id => request("/api/project/restore", { method: "POST", body: { id } }),
  revealProject: (id, footage) => request("/api/project/reveal", { method: "POST", body: { id, footage } }),
  settings: () => request("/api/settings"),
  updateSettings: style => request("/api/settings", { method: "POST", body: { detail_style: style } }),
};

const state = {
  snapshot: null,
  view: "home",
  loading: false,
  loadError: null,
  snapSeq: 0,
  picking: false,
  detailSeq: 0,
  library: { query: "", onlyMissing: false, items: [], total: 0, loading: false, error: null, page: 1, pageSize: 10, seq: 0, loaded: false },
  detail: { id: null, project: null, loading: false, error: null },
};

const app = document.getElementById("app");
const stage = document.getElementById("stage");
const refreshButton = document.getElementById("refresh-btn");
const connectionPill = document.getElementById("connection-pill");
const connectionText = document.getElementById("connection-text");
const toastRegion = document.getElementById("toast-region");
let gate = null;
let detailUI = null;
let settingsUI = null;

const numberFormat = new Intl.NumberFormat("zh-CN");
const fmt = value => numberFormat.format(Number(value) || 0);

function humanBytes(value) {
  let size = Number(value) || 0;
  const units = ["B", "KB", "MB", "GB", "TB"];
  let index = 0;
  while (size >= 1024 && index < units.length - 1) { size /= 1024; index += 1; }
  return `${index === 0 ? Math.round(size) : size.toFixed(1)} ${units[index]}`;
}

function durationText(value) {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return "";
  return `${Number.isInteger(number) ? number : number.toFixed(1)} 秒`;
}

function fpsText(value) {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return "";
  return `${Number.isInteger(number) ? number : number.toFixed(2).replace(/0+$/, "").replace(/\.$/, "")} fps`;
}

function hydrateShellIcons() {
  document.querySelectorAll("[data-icon]").forEach(node => {
    node.innerHTML = icon(node.dataset.icon, Number(node.dataset.size) || 18);
  });
}

function setConnection(kind, text) {
  connectionPill.dataset.state = kind;
  connectionText.textContent = text;
}

function showToast(message, kind = "info") {
  const iconName = kind === "success" ? "checkCircle" : kind === "error" || kind === "warning" ? "alert" : "info";
  const toast = document.createElement("div");
  toast.className = `toast toast-${kind}`;
  toast.innerHTML = `${icon(iconName, 18)}<span>${esc(message)}</span>`;
  toastRegion.appendChild(toast);
  while (toastRegion.children.length > 3) toastRegion.firstElementChild.remove();
  setTimeout(() => {
    toast.classList.add("is-leaving");
    toast.addEventListener("animationend", () => toast.remove(), { once: true });
    setTimeout(() => toast.remove(), 500);
  }, 3600);
}

function syncNavigation() {
  app.dataset.view = state.view;
  document.querySelectorAll(".nav-item").forEach(button => {
    const active = button.dataset.nav === (state.view === "home" ? "home" : "library");
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "page"); else button.removeAttribute("aria-current");
  });
}

function loadingHome() {
  return `<section class="home-view"><div class="boot-screen"><span class="boot-mark">${icon("refresh", 36, "is-spinning")}</span><strong>正在整理概览</strong><small>读取本地索引，不会改动任何工程文件</small></div></section>`;
}

function fatalState() {
  return `<section class="fatal-wrap"><div class="fatal-card">
    <span class="fatal-icon">${icon("alert", 34)}</span><p class="eyebrow">LOCAL SERVICE UNAVAILABLE</p>
    <h1>暂时读不到本地工程库。</h1><p>${esc(state.loadError || "本地服务没有响应，请重试或重新启动 Project Organization（ みく）。")}</p>
    <button type="button" class="btn btn-primary" data-retry-snapshot>${icon("refresh", 17)} 重新连接</button>
  </div></section>`;
}

/* ---------- 首页 ---------- */

function quickRail(snapshot) {
  const recent = snapshot.recent || [];
  const tiles = recent.slice(0, 8).map((project, index) => `<button type="button" class="quick-tile ${index === 0 ? "is-active" : ""}" data-open-project="${project.id}" title="${esc(project.name)}" aria-label="打开工程 ${esc(project.name)}">${artMarkup(`${project.id}:${project.name}`, project.name, "art-tile")}</button>`).join("");
  return `<div class="quick-rail" aria-label="最近工程快捷入口">
    <span class="rail-label">${icon("clock", 14)}<span>最近工程</span></span>
    <div class="rail-tiles">${tiles}<span class="rail-divider ${recent.length ? "" : "is-first"}"></span><button type="button" class="quick-add" data-pick-mode="files" title="添加工程" aria-label="添加工程">${icon("plus", 18)}</button></div>
    <span class="rail-hint">${recent.length ? `最近入库的 ${Math.min(recent.length, 8)} 个工程` : "从添加第一个工程开始"}</span>
  </div>`;
}

function heroTemplate() {
  return `<aside class="hero">
    <div class="hero-emblem" aria-hidden="true"><span class="orbit orbit-a"></span><span class="orbit orbit-b"></span><i class="orbit-node node-a"></i><i class="orbit-node node-b"></i><div class="hero-logo">${icon("spark", 52)}</div></div>
    <p class="hero-eyebrow"><i></i> AE PROJECT LIBRARY</p>
    <h1 aria-label="Project Organization（ みく）"><span class="hero-title-line">Project</span><span class="hero-title-line hero-title-accent">Organization</span><small class="hero-title-jp">（ みく）</small></h1>
    <p class="hero-lead">把灵感，<br><strong>整理成秩序。</strong></p>
    <p class="hero-desc">本地优先的 After Effects 工程库。让每个合成、图层与素材，都有迹可循。</p>
    <div class="hero-badges"><span>${icon("shield", 14)} 本地优先</span><span>${icon("lock", 14)} 只读解析</span></div>
    <div class="hero-actions">
      <button type="button" class="btn btn-primary btn-block" data-pick-mode="files">${icon("plus", 18)} 添加工程</button>
      <button type="button" class="btn btn-ghost btn-block" data-go-library="all">进入工程库 ${icon("arrowRight", 17)}</button>
    </div>
    <p class="hero-foot"><i></i> Project Organization（ みく） · 私人创作工作区</p>
  </aside>`;
}

function healthCard(snapshot) {
  const total = Number(snapshot.total_footages) || 0;
  const healthy = Number(snapshot.healthy_footages) || 0;
  const missing = Number(snapshot.missing) || 0;
  const coverage = Number(snapshot.coverage) || 0;
  const ring = 2 * Math.PI * 27;
  return `<article class="card card--health">
    <div class="card-head"><span class="card-title">${icon("shield", 15)} 素材健康</span><span class="mini-state ${missing ? "warn" : "ok"}"><i></i>${missing ? "需留意" : "在线"}</span></div>
    <div class="health-main">
      <div class="gauge gauge-health ${missing ? "warn" : ""}" style="--ring:${ring};--offset:${ring * (1 - coverage)}"><svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="27" class="gauge-track"/><circle cx="32" cy="32" r="27" class="gauge-value"/></svg><span>${total ? Math.round(coverage * 100) : 0}<small>%</small></span></div>
      <div class="health-copy"><div class="metric-word">${missing ? "待补链" : "全部在位"}</div><p class="card-copy">${total ? `${fmt(healthy)} / ${fmt(total)} 个引用可访问` : "还没有素材引用"}</p></div>
    </div>
    <button type="button" class="btn btn-light btn-block card-action" data-go-library="${missing ? "missing" : "all"}">${missing ? "查看缺失素材" : "浏览全部工程"} ${icon("arrowRight", 14)}</button>
  </article>`;
}

function statusCard(snapshot) {
  const loading = state.loading;
  return `<article class="card card--status">
    <div class="card-head"><span class="card-title">${icon("checkCircle", 15)} 索引状态</span><span class="mini-state ${loading ? "sync" : "ok"}"><i></i>${loading ? "同步中" : "已同步"}</span></div>
    <div class="status-main"><div class="status-orb ${loading ? "is-spinning" : ""}">${icon(loading ? "refresh" : "checkCircle", 27)}</div><div><div class="metric-word">${loading ? "正在同步" : "索引已同步"}</div><p class="card-copy">上次整理 <strong>${esc(snapshot.last_scan || "尚未整理")}</strong></p></div></div>
    <div class="status-facts"><span>${icon("layers", 13)} ${fmt(snapshot.stats.categories)} 个分类</span><span>${icon("lock", 13)} 本地索引</span></div>
    <button type="button" class="btn btn-light btn-block card-action" data-refresh-snapshot>${icon("refreshSmall", 14)} ${loading ? "正在刷新…" : "刷新概览"}</button>
  </article>`;
}

function overviewCard(snapshot) {
  const stats = snapshot.stats;
  const recent = (snapshot.recent || []).slice(0, 4);
  return `<article class="card card--overview">
    <div class="overview-top">
      <div class="lib-avatar">${icon("layers", 24)}</div>
      <div class="overview-id"><span>LOCAL LIBRARY</span><strong>我的工程库</strong></div>
      <span class="overview-sync">${icon("checkCircle", 14)} 最近整理 ${esc(snapshot.last_scan || "尚未整理")}</span>
      <button type="button" class="mini-link" data-go-library="all">全部工程 ${icon("arrowUpRight", 14)}</button>
    </div>
    <div class="overview-metrics">
      <div><strong>${fmt(stats.projects)}</strong><span>工程总数</span></div>
      <div><strong>${fmt(stats.comps)}</strong><span>合成总数</span></div>
      <div><strong>${fmt(stats.layers)}</strong><span>图层总数</span></div>
    </div>
    <div class="overview-recent"><span class="strip-label">最近入库</span><div class="overview-strip">${recent.map((project, index) => `<button type="button" class="strip-tile" data-open-project="${project.id}" title="${esc(project.name)}" aria-label="打开 ${esc(project.name)}">${artMarkup(`${project.id}:${project.name}`, project.name, "art-strip")}${index === 0 ? "<em>NEW</em>" : ""}</button>`).join("")}</div><span class="strip-tail">${stats.projects > recent.length ? `还有 ${stats.projects - recent.length} 个工程` : recent.length ? "点击封面即可查看详情" : "等待首次入库"}</span></div>
  </article>`;
}

function volumeCard(snapshot) {
  return `<article class="card card--volume">
    <div class="card-head"><span class="card-title">${icon("storage", 15)} 工程体积</span><span class="card-kicker">LOCAL SIZE</span></div>
    <div class="volume-main"><div><div class="big-number green">${esc(snapshot.size_text)}</div><p class="card-copy">已解析工程文件总体积</p></div><div class="volume-bars" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i></div></div>
    <button type="button" class="btn btn-light btn-block card-action" data-go-library="all">进入工程库 ${icon("arrowRight", 14)}</button>
  </article>`;
}

function compsCard(snapshot) {
  const comps = snapshot.recent_comps || [];
  return `<article class="card card--comps">
    <div class="card-head"><span class="card-title">${icon("film", 15)} 合成库存</span><span class="card-kicker">${fmt(snapshot.stats.comps)} COMPS · ${fmt(snapshot.stats.layers)} LAYERS</span></div>
    <div class="comps-summary"><strong>${fmt(snapshot.stats.comps)}</strong><span>个合成，分布在 ${fmt(snapshot.stats.projects)} 个工程中</span></div>
    ${comps.length ? `<div class="comps-grid">${comps.slice(0, 6).map((comp, index) => `<button type="button" class="comp-tile" data-open-project="${comp.project_id}" title="${esc(comp.project_name)} / ${esc(comp.name)}">${artMarkup(`${comp.name}:${index}`, comp.name, "art-comp")}<span class="comp-name">${esc(comp.name)}</span></button>`).join("")}</div>` : `<div class="inline-empty compact-empty">${icon("film", 24)}<span>导入工程后，最近的合成会出现在这里</span></div>`}
  </article>`;
}

function recentCard(snapshot) {
  const recent = (snapshot.recent || []).slice(0, 3);
  const rows = recent.map(project => {
    const missing = Number(project.missing_count) || 0;
    return `<button type="button" class="recent-row" data-open-project="${project.id}">
      ${artMarkup(`${project.id}:${project.name}`, project.name, "art-recent")}
      <span class="recent-copy"><strong>${esc(project.name)}</strong><small>${fmt(project.comp_count)} 合成 · ${fmt(project.footage_count)} 素材</small></span>
      <span class="recent-side">${missing ? `<em class="tag-warn">${missing} 缺失</em>` : `<em class="tag-ok">完整</em>`}${icon("chevronRight", 16)}</span>
    </button>`;
  }).join("");
  return `<article class="card card--recent">
    <div class="card-head"><span class="card-title">${icon("clock", 15)} 最近工程</span><span class="card-kicker">RECENTLY ADDED</span></div>
    ${recent.length ? `<div class="recent-list">${rows}</div>` : `<div class="inline-empty compact-empty">${icon("folder", 24)}<span>工程库还是空的，添加一个工程开始整理</span></div>`}
  </article>`;
}

function addCard() {
  return `<article class="card card--add">
    <div class="card-head"><span class="card-title">${icon("plus", 15)} 添加工程</span><span class="card-kicker">IMPORT</span></div>
    <div class="add-drop"><span class="add-icon">${icon("upload", 23)}</span><div><strong>把工程交给 Project Organization（ みく）</strong><small>支持 .aep / .aepx，识别后先由你确认</small></div></div>
    <button type="button" class="btn btn-light btn-block" data-pick-mode="files">${icon("folder", 15)} 选择工程文件</button>
    <button type="button" class="btn-text" data-pick-mode="folder">或选择整个文件夹 ${icon("arrowRight", 13)}</button>
    <p class="add-foot">${icon("shield", 13)} 仅解析，不改动源文件</p>
  </article>`;
}

function themeCard() {
  return `<article class="card card--theme">
    <div class="card-head"><span class="card-title">${icon("spark", 15)} 界面主题</span><span class="card-kicker">APPEARANCE</span></div>
    <div class="theme-showcase"><div class="theme-orb">${icon("spark", 34)}</div><div><strong>夜航蓝</strong><small>Night Voyage</small></div><span class="theme-current">${icon("check", 12)} 当前</span></div>
    <div class="theme-swatches" aria-label="夜航蓝主题色板"><i style="background:#45c7ff"></i><i style="background:#347dff"></i><i style="background:#7469ff"></i><i style="background:#39dfb4"></i><i style="background:#10223e"></i><span>高清 HTML 渲染</span></div>
    <p class="theme-copy">更低眩光、更细腻的字形与层级。为长时间的深夜创作而调校。</p>
  </article>`;
}

const FORMAT_TILES = [
  ["Ae", "AEP", "f1"], ["X", "AEPX", "f2"], ["▶", "MP4", "f3"], ["◆", "MOV", "f4"],
  ["♪", "WAV", "f5"], ["◈", "PNG", "f6"], ["◉", "JPG", "f7"], ["▧", "PSD", "f8"],
];

function formatsCard() {
  const tiles = FORMAT_TILES.map(([glyph, label, style]) => `<div class="fmt-tile ${style}"><b>${glyph}</b><span>${label}</span></div>`).join("");
  return `<article class="card card--formats">
    <div class="card-head"><span class="card-title">${icon("layers", 15)} 支持格式</span><span class="card-kicker">8 FORMATS</span></div>
    <div class="formats-grid">${tiles}</div>
    <p class="format-copy"><span>工程容器</span><i></i><span>视频</span><i></i><span>音频</span><i></i><span>图像</span></p>
  </article>`;
}

function searchCard() {
  return `<article class="card card--search">
    <div class="card-head"><span class="card-title">${icon("search", 15)} 快速检索</span><span class="card-kicker">FIND ANYTHING</span></div>
    <p class="search-lead">从工程名或文件路径，快速定位项目。</p>
    <form id="home-search-form" class="search-form" autocomplete="off">
      <label class="search-box">${icon("search", 17)}<input type="search" name="query" maxlength="120" placeholder="搜索工程…" aria-label="搜索工程"></label>
      <button type="submit" class="btn btn-light btn-block">${icon("search", 15)} 开始检索</button>
    </form>
    <p class="search-hint"><kbd>/</kbd><span>按回车搜索整个工程库</span></p>
  </article>`;
}

function storageCard(snapshot) {
  const coverage = Number(snapshot.coverage) || 0;
  const ring = 2 * Math.PI * 31;
  return `<article class="card card--storage">
    <div class="card-head"><span class="card-title">${icon("storage", 15)} 本地存储</span><span class="mini-state ok"><i></i>仅此设备</span></div>
    <div class="storage-main">
      <div class="gauge gauge-storage" style="--ring:${ring};--offset:${ring * (1 - coverage)}"><svg viewBox="0 0 72 72" aria-hidden="true"><circle cx="36" cy="36" r="31" class="gauge-track"/><circle cx="36" cy="36" r="31" class="gauge-value"/></svg><span>${Math.round(coverage * 100)}<small>%</small></span></div>
      <div class="storage-facts"><span>素材到位率</span><strong>${fmt(snapshot.healthy_footages)} <small>/ ${fmt(snapshot.total_footages)}</small></strong><p>${snapshot.total_footages ? `${fmt(snapshot.missing)} 个引用待补链` : "导入后开始统计"}</p></div>
    </div>
    <p class="storage-path" title="${esc(snapshot.library_path)}">${icon("lock", 13)}<span>${esc(snapshot.library_path || "本地 library.db")}</span></p>
  </article>`;
}

function homeTemplate() {
  if (!state.snapshot) return state.loadError ? fatalState() : loadingHome();
  const snapshot = state.snapshot;
  return `<section class="home-view view-enter">
    ${quickRail(snapshot)}
    <div class="dashboard">
      ${heroTemplate()}
      <div class="bento">
        ${healthCard(snapshot)}${statusCard(snapshot)}${overviewCard(snapshot)}
        ${volumeCard(snapshot)}${compsCard(snapshot)}${recentCard(snapshot)}${addCard()}
        ${themeCard()}${formatsCard()}${searchCard()}${storageCard(snapshot)}
      </div>
    </div>
  </section>`;
}

/* ---------- 工程库 ---------- */

function libraryCard(project) {
  const missing = Number(project.missing_count) || 0;
  return `<button type="button" class="project-card" data-open-project="${project.id}">
    ${artMarkup(`${project.id}:${project.name}`, project.name, "art-project")}
    <span class="project-main">
      <span class="project-top"><strong>${esc(project.name)}</strong>${missing ? `<em class="tag-warn">${missing} 缺失</em>` : `<em class="tag-ok">完整</em>`}</span>
      <span class="project-path" title="${esc(project.path)}">${esc(project.path)}</span>
      <span class="project-meta"><span>${icon("film", 13)} ${fmt(project.comp_count)} 合成</span><span>${icon("image", 13)} ${fmt(project.footage_count)} 素材</span><span>${icon("layers", 13)} ${fmt(project.layer_count)} 图层</span><span>${esc(humanBytes(project.size))}</span></span>
    </span>
    <span class="project-arrow">${icon("chevronRight", 19)}</span>
  </button>`;
}

function librarySkeleton() {
  return `<div class="library-grid" aria-hidden="true">${Array.from({ length: 6 }, () => `<div class="project-skeleton"><i></i><span><b></b><em></em><small></small></span></div>`).join("")}</div>`;
}

function libraryEmpty() {
  const lib = state.library;
  const total = Number(state.snapshot?.stats?.projects) || 0;
  const filtered = Boolean(lib.query || lib.onlyMissing);
  if (filtered && total > 0) {
    return `<div class="empty-state"><span class="empty-orb">${icon("search", 32)}</span><h2>没有找到符合条件的工程</h2><p>${lib.onlyMissing && lib.query ? `没有同时匹配「${esc(lib.query)}」且存在缺失引用的工程。` : lib.onlyMissing ? "当前工程库里的素材引用都在位，没有缺失项目。" : `没有匹配「${esc(lib.query)}」的工程，试试更短的关键词。`}</p><button type="button" class="btn btn-light" data-clear-library-filters>清除筛选条件</button></div>`;
  }
  return `<div class="empty-state"><span class="empty-orb">${icon("library", 32)}</span><h2>工程库还是空的</h2><p>添加一个 After Effects 工程或文件夹，Project Organization（ みく） 会只读解析后收入本地索引。</p><button type="button" class="btn btn-primary" data-pick-mode="files">${icon("plus", 17)} 添加第一个工程</button></div>`;
}

function libraryBody() {
  const lib = state.library;
  if (lib.loading && !lib.loaded) return librarySkeleton();
  if (lib.error) return `<div class="empty-state"><span class="empty-orb warn">${icon("alert", 32)}</span><h2>工程库读取失败</h2><p>${esc(lib.error)}</p><button type="button" class="btn btn-light" data-retry-library>${icon("refresh", 16)} 再试一次</button></div>`;
  if (!lib.items.length) return libraryEmpty();
  const pages = Math.max(1, Math.ceil(lib.total / lib.pageSize));
  const start = (lib.page - 1) * lib.pageSize;
  const numbers = Array.from({ length: pages }, (_, index) => `<button type="button" class="page-dot ${index + 1 === lib.page ? "is-active" : ""}" data-lib-page="${index + 1}" aria-label="第 ${index + 1} 页" ${index + 1 === lib.page ? 'aria-current="page"' : ""}>${index + 1}</button>`).join("");
  return `<div class="library-grid ${lib.loading ? "is-refreshing" : ""}">${lib.items.slice(start, start + lib.pageSize).map(libraryCard).join("")}</div>
    <footer class="library-footer"><span>显示第 ${lib.total ? start + 1 : 0}–${Math.min(start + lib.pageSize, lib.total)} 项，共 ${fmt(lib.total)} 项${lib.onlyMissing ? " · 仅缺失" : ""}</span><div class="pager"><button type="button" class="page-arrow" data-lib-page="${lib.page - 1}" ${lib.page <= 1 ? "disabled" : ""} aria-label="上一页">${icon("chevronLeft", 17)}</button>${numbers}<button type="button" class="page-arrow" data-lib-page="${lib.page + 1}" ${lib.page >= pages ? "disabled" : ""} aria-label="下一页">${icon("chevronRight", 17)}</button></div></footer>`;
}

function libraryTemplate() {
  const lib = state.library;
  const stats = state.snapshot?.stats || { projects: 0, size: 0 };
  let subtitle = `共 ${fmt(stats.projects)} 个工程 · 已解析 ${esc(state.snapshot?.size_text || "0 B")}`;
  if (lib.onlyMissing) subtitle = "正在查看存在缺失素材引用的工程";
  return `<section class="library-view view-enter">
    <header class="page-head">
      <div><button type="button" class="back-link" data-library-back>${icon("chevronLeft", 16)} 返回工作台</button><div class="page-title-row"><h1>工程库</h1><span class="title-count">${fmt(stats.projects)}</span></div><p class="page-sub">${subtitle}</p></div>
      <div class="library-tools">
        <form id="library-search-form" class="search-field" autocomplete="off">${icon("search", 17)}<input type="search" name="query" data-library-search maxlength="120" value="${esc(lib.query)}" placeholder="搜索工程名或路径…" aria-label="搜索工程库"><button type="submit" aria-label="搜索">${icon("arrowRight", 16)}</button></form>
        <button type="button" class="filter-chip ${lib.onlyMissing ? "is-active" : ""}" data-toggle-missing aria-pressed="${lib.onlyMissing}">${icon("alert", 15)} 仅看缺失</button>
      </div>
    </header>
    <div class="library-body">${libraryBody()}</div>
  </section>`;
}

/* ---------- 工程详情 ---------- */

function detailSkeleton() {
  return `<div class="detail-skeleton"><i></i><div><b></b><em></em><small></small></div></div><div class="stats-skeleton"><i></i><i></i><i></i><i></i></div>`;
}

function compRow(comp, index) {
  const dims = Number(comp.width) > 0 && Number(comp.height) > 0 ? `${comp.width} × ${comp.height}` : "";
  const parts = [dims, durationText(comp.duration), fpsText(comp.frame_rate)].filter(Boolean);
  return `<div class="comp-row"><span class="row-index">${String(index + 1).padStart(2, "0")}</span><span class="row-copy"><strong>${esc(comp.name || "未命名合成")}</strong><small>${parts.length ? parts.map(esc).join(" · ") : "未记录尺寸与时长"}</small></span><span class="row-badge">${fmt(comp.layer_count)} 图层</span></div>`;
}

function footageRow(footage, index) {
  const exists = Boolean(footage.exists_flag ?? footage.exists);
  const kind = classifyFootage(footage);
  const iconName = kind === "video" ? "film" : kind === "audio" ? "wave" : kind === "image" ? "image" : "file";
  const path = footage.resolved_path || footage.source_path || "未记录路径";
  const name = String(footage.name || "未命名素材");
  const previewable = exists && Boolean(previewKind(footage));
  const previewButton = previewable ? `<button type="button" class="ref-preview" data-preview-index="${index}" data-preview-name="${esc(name)}" aria-pressed="false" aria-label="内联预览 ${esc(name)}">${icon("play", 12)}<span>预览</span></button>` : "";
  return `<div class="ref-row ${exists ? "" : "is-missing"}" data-footage-row="${index}"><span class="ref-kind kind-${esc(kind)}">${icon(iconName, 17)}</span><span class="row-copy"><strong>${esc(name)}</strong><small title="${esc(path)}">${esc(path)}</small></span><span class="row-tools">${previewButton}<span class="ref-state ${exists ? "ok" : "warn"}">${icon(exists ? "checkCircle" : "alert", 14)} ${exists ? "在位" : "缺失"}</span></span></div>`;
}

function detailContent(project) {
  const comps = project.comps || [];
  const footages = project.footages || [];
  const missing = Number(project.missing_count) || 0;
  const version = project.ae_version ? `AE ${esc(project.ae_version)}` : "";
  const chips = [
    version ? `<span class="detail-chip blue">${icon("spark", 13)} ${version}</span>` : "",
    project.category ? `<span class="detail-chip violet">${icon("layers", 13)} ${esc(project.category)}</span>` : "",
    `<span class="detail-chip ${missing ? "warn" : "ok"}">${icon(missing ? "alert" : "checkCircle", 13)} ${missing ? `${missing} 个引用缺失` : "素材引用完整"}</span>`,
  ].join("");
  const stats = [
    ["film", "blue", fmt(comps.length), "合成"],
    ["image", "violet", fmt(footages.length), "素材引用"],
    ["layers", "green", fmt(project.layer_count), "图层"],
    ["storage", "amber", humanBytes(project.size), "工程体积"],
  ].map(([name, color, value, label]) => `<div class="detail-stat"><span class="stat-orb ${color}">${icon(name, 21)}</span><div><small>${label}</small><strong>${value}</strong></div></div>`).join("");
  const compList = comps.length ? comps.map(compRow).join("") : `<div class="inline-empty">${icon("film", 26)}<span>这个工程里没有解析到合成条目</span></div>`;
  const footageList = footages.length ? footages.map((footage, index) => footageRow(footage, index)).join("") : `<div class="inline-empty">${icon("image", 26)}<span>这个工程没有记录到素材引用</span></div>`;
  return `<header class="detail-hero">
      ${artMarkup(`${project.id}:${project.name}`, project.name, "art-detail")}
      <div class="detail-title"><p>PROJECT OVERVIEW</p><h1>${esc(project.name)}</h1><span class="detail-path" title="${esc(project.path)}">${esc(project.path)}</span><div class="detail-chips">${chips}</div></div>
      <div class="detail-actions" aria-label="工程操作">
        <button type="button" class="detail-action primary" data-detail-action="open-ae">${icon("spark", 16)}<span>用 AE 打开</span></button>
        <button type="button" class="detail-action ghost" data-detail-action="preview-best" aria-label="预览工程中的本地素材">${icon("play", 14)}<span>媒体预览</span></button>
        <button type="button" class="detail-action danger" data-detail-action="remove-request" aria-label="移出工程库" title="移出工程库">${icon("trash", 17)}</button>
      </div>
    </header>
    <div class="detail-stats">${stats}</div>
    <div class="detail-panels">
      <section class="detail-panel"><header><div><span class="panel-icon blue">${icon("film", 19)}</span><div><h2>合成列表</h2><small>COMPOSITIONS</small></div></div><span class="panel-count">${fmt(comps.length)} 项</span></header><div class="detail-list">${compList}</div></section>
      <section class="detail-panel detail-ref-panel"><header><div><span class="panel-icon violet">${icon("image", 19)}</span><div><h2>素材引用</h2><small>FOOTAGE REFERENCES</small></div></div><span class="panel-count">${fmt(footages.length)} 项</span></header><div class="detail-list">${footageList}</div><div class="detail-preview-root" data-preview-root></div></section>
    </div>`;
}

function detailTemplate() {
  const detail = state.detail;
  let content = "";
  if (detail.loading) content = detailSkeleton();
  else if (detail.error) content = `<div class="empty-state"><span class="empty-orb warn">${icon("alert", 32)}</span><h2>读不到这个工程</h2><p>${esc(detail.error)}</p><button type="button" class="btn btn-light" data-back-to-library>${icon("chevronLeft", 16)} 返回工程库</button></div>`;
  else if (detail.project) content = detailContent(detail.project);
  return `<section class="detail-view view-enter">
    <div class="detail-nav"><button type="button" class="back-link" data-back-to-library>${icon("chevronLeft", 16)} 返回工程库</button><span>/</span><span>${esc(detail.project?.name || "工程详情")}</span></div>
    ${content}
  </section>`;
}

function renderStage() {
  syncNavigation();
  if (state.view === "library") stage.innerHTML = libraryTemplate();
  else if (state.view === "detail") stage.innerHTML = detailTemplate();
  else stage.innerHTML = homeTemplate();
  detailUI?.sync(state.view === "detail" ? state.detail.project : null);
}

/* ---------- 数据流 ---------- */

async function loadSnapshot() {
  const seq = ++state.snapSeq;
  state.loading = true;
  setConnection("syncing", "正在同步本地库");
  refreshButton.classList.add("is-spinning");
  if (state.view === "home") renderStage();
  try {
    const snapshot = await api.snapshot();
    if (seq !== state.snapSeq) return;
    state.snapshot = snapshot;
    state.loadError = null;
    setConnection("ok", "本地库已连接");
  } catch (error) {
    if (seq !== state.snapSeq) return;
    state.loadError = error.message;
    setConnection("error", "本地服务未连接");
    showToast(error.message, "error");
  } finally {
    if (seq === state.snapSeq) {
      state.loading = false;
      refreshButton.classList.remove("is-spinning");
      if (state.view === "home") renderStage();
    }
  }
}

async function loadLibrary(page) {
  const lib = state.library;
  if (page !== undefined) lib.page = Math.max(1, page);
  const seq = ++lib.seq;
  lib.loading = true;
  lib.error = null;
  renderStage();
  try {
    const data = await api.projects(lib.query, lib.onlyMissing);
    if (seq !== lib.seq) return;
    lib.items = data.items || [];
    lib.total = Number(data.total) || lib.items.length;
    lib.loaded = true;
    const pages = Math.max(1, Math.ceil(lib.total / lib.pageSize));
    if (lib.page > pages) lib.page = pages;
  } catch (error) {
    if (seq !== lib.seq) return;
    lib.error = error.message;
    showToast(error.message, "error");
  } finally {
    if (seq === lib.seq) {
      lib.loading = false;
      if (state.view === "library") renderStage();
    }
  }
}

async function openProject(id) {
  state.view = "detail";
  state.detail = { id, project: null, loading: true, error: null };
  const seq = ++state.detailSeq;
  renderStage();
  try {
    const detail = await api.detail(id);
    if (seq !== state.detailSeq) return;
    state.detail.project = detail;
  } catch (error) {
    if (seq !== state.detailSeq) return;
    state.detail.error = error.message;
    showToast(error.message, "error");
  } finally {
    if (seq === state.detailSeq) {
      state.detail.loading = false;
      if (state.view === "detail") renderStage();
    }
  }
}

async function refreshEverything(announce = false) {
  await loadSnapshot();
  if (state.view === "library") await loadLibrary(state.library.page);
  else if (state.view === "detail" && state.detail.id !== null) await openProject(state.detail.id);
  if (announce && !state.loadError) showToast("概览已刷新，数据来自本地工程库", "success");
}

async function refreshAfterWrite() {
  await loadSnapshot();
  if (state.view === "library") await loadLibrary(state.library.page);
  else if (state.view === "detail" && state.detail.id !== null) await openProject(state.detail.id);
}

async function handleProjectRemoved(job) {
  state.detailSeq += 1;
  state.detail = { id: null, project: null, loading: false, error: null };
  state.library.items = state.library.items.filter(item => item.id !== job.project_id);
  state.library.total = Math.max(0, state.library.total - 1);
  state.view = "library";
  renderStage();
  await loadSnapshot();
  if (state.view === "library") await loadLibrary(state.library.page);
}

async function handleProjectRestored(job) {
  await loadSnapshot();
  const restoredId = job.restored_id ?? job.project_id;
  await openProject(Number(restoredId));
  window.scrollTo({ top: 0 });
}

async function goLibrary(mode = "all") {
  const lib = state.library;
  lib.query = "";
  lib.onlyMissing = mode === "missing";
  lib.page = 1;
  state.view = "library";
  renderStage();
  await loadLibrary(1);
  window.scrollTo({ top: 0 });
}

async function searchLibrary(query) {
  const lib = state.library;
  lib.query = query;
  lib.page = 1;
  state.view = "library";
  renderStage();
  await loadLibrary(1);
  window.scrollTo({ top: 0 });
}

async function chooseProject(mode) {
  if (state.picking || !gate || gate.phase !== "closed") return;
  state.picking = true;
  document.querySelectorAll("[data-pick-mode]").forEach(button => { button.disabled = true; });
  try {
    const picked = await api.pick(mode);
    const items = picked.items || [];
    if (!items.length) {
      showToast("没有选择工程，已取消", "neutral");
      return;
    }
    gate.open(items);
  } catch (error) {
    showToast(error.message || "无法打开选择窗口", "error");
  } finally {
    state.picking = false;
    document.querySelectorAll("[data-pick-mode]").forEach(button => { button.disabled = false; });
  }
}

async function handleAction(target, event) {
  const nav = target.closest("[data-nav]");
  if (nav) {
    event.preventDefault();
    if (nav.dataset.nav === "home") {
      state.view = "home";
      renderStage();
      window.scrollTo({ top: 0 });
    } else if (state.view !== "library") await goLibrary("all");
    return true;
  }
  if (target.closest("#refresh-btn")) { await refreshEverything(true); return true; }
  if (target.closest("#settings-btn")) { settingsUI?.open(target.closest("#settings-btn")); return true; }
  if (target.closest("#info-btn")) {
    showToast(`Project Organization（ みく） · 所有数据仅保存在你的电脑上`, "info");
    return true;
  }
  const detailAction = target.closest("[data-detail-action]");
  if (detailAction) { await detailUI.perform(detailAction.dataset.detailAction, detailAction); return true; }
  const previewButton = target.closest("[data-preview-index]");
  if (previewButton) { detailUI.previewFootage(Number(previewButton.dataset.previewIndex)); return true; }
  const picker = target.closest("[data-pick-mode]");
  if (picker) { await chooseProject(picker.dataset.pickMode); return true; }
  const project = target.closest("[data-open-project]");
  if (project) { await openProject(Number(project.dataset.openProject)); window.scrollTo({ top: 0 }); return true; }
  const libraryLink = target.closest("[data-go-library]");
  if (libraryLink) { await goLibrary(libraryLink.dataset.goLibrary); return true; }
  if (target.closest("[data-refresh-snapshot]")) { await refreshEverything(true); return true; }
  if (target.closest("[data-retry-snapshot]")) { await refreshEverything(false); return true; }
  if (target.closest("[data-library-back]")) { state.view = "home"; renderStage(); window.scrollTo({ top: 0 }); return true; }
  if (target.closest("[data-back-to-library]")) {
    state.view = "library";
    renderStage();
    if (!state.library.loaded) await loadLibrary(state.library.page);
    window.scrollTo({ top: 0 });
    return true;
  }
  if (target.closest("[data-toggle-missing]")) {
    state.library.onlyMissing = !state.library.onlyMissing;
    await loadLibrary(1);
    return true;
  }
  if (target.closest("[data-clear-library-filters]")) {
    state.library.query = "";
    state.library.onlyMissing = false;
    await loadLibrary(1);
    return true;
  }
  if (target.closest("[data-retry-library]")) { await loadLibrary(state.library.page); return true; }
  const pageButton = target.closest("[data-lib-page]");
  if (pageButton && !pageButton.disabled) {
    const pages = Math.max(1, Math.ceil(state.library.total / state.library.pageSize));
    const page = Math.min(pages, Math.max(1, Number(pageButton.dataset.libPage)));
    await loadLibrary(page);
    window.scrollTo({ top: 0 });
    return true;
  }
  return false;
}

async function handleSubmit(event) {
  const form = event.target;
  if (!(form instanceof HTMLFormElement)) return;
  if (form.id === "home-search-form") {
    event.preventDefault();
    const query = new FormData(form).get("query") || "";
    await searchLibrary(String(query).trim());
  } else if (form.id === "library-search-form") {
    event.preventDefault();
    const input = form.querySelector("[data-library-search]");
    await searchLibrary((input?.value || "").trim());
  }
}

function bindEvents() {
  document.addEventListener("click", event => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;
    handleAction(target, event).catch(error => {
      setConnection("error", "本地服务未连接");
      showToast(error.message || "操作没有完成", "error");
    });
  });
  document.addEventListener("submit", event => {
    handleSubmit(event).catch(error => showToast(error.message || "检索没有完成", "error"));
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "/" || gate?.phase !== "closed") return;
    const active = document.activeElement;
    if (active && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) return;
    if (state.view !== "home") return;
    const input = document.querySelector("#home-search-form input");
    if (input) { event.preventDefault(); input.focus(); }
  });
}

async function boot() {
  hydrateShellIcons();
  let detailStyle = "C";
  try {
    detailStyle = normalizeStyle((await api.settings()).detail_style);
  } catch (error) {
    showToast("读取界面设置失败，本次先使用「内联速览」", "warning");
  }
  gate = new ApprovalGate(document.getElementById("overlay-root"), {
    api,
    onRefresh: refreshAfterWrite,
    notify: showToast,
  });
  detailUI = new DetailExperience({
    token: TOKEN,
    api,
    notify: showToast,
    onRemoved: handleProjectRemoved,
    onRestored: handleProjectRestored,
    style: detailStyle,
  });
  settingsUI = new DetailSettings({
    api,
    notify: showToast,
    initialStyle: detailUI.style,
    onChange: style => detailUI.setStyle(style),
  });
  bindEvents();
  renderStage();
  await loadSnapshot();
  if (!state.snapshot) setConnection("error", "本地服务未连接");
}

boot();
