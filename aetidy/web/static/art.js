/* 本地生成的项目渐变封面：不加载远程图片，同一工程始终得到同一套色板与构图。 */

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

export function hashSeed(value) {
  let h = 2166136261;
  for (const ch of String(value ?? "")) {
    h ^= ch.codePointAt(0);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

const SHAPES = [
  '<circle cx="138" cy="36" r="52" fill="rgba(255,255,255,.14)"/><circle cx="138" cy="36" r="29" fill="rgba(255,255,255,.14)"/><path d="M-12 90L92 12M20 116L132 22" stroke="rgba(255,255,255,.26)" stroke-width="12"/>',
  '<rect x="104" y="8" width="64" height="92" rx="24" transform="rotate(24 136 52)" fill="rgba(255,255,255,.17)"/><rect x="122" y="18" width="28" height="72" rx="14" transform="rotate(24 136 52)" fill="rgba(255,255,255,.2)"/><path d="M2 78C36 54 58 104 98 78S150 52 184 70" fill="none" stroke="rgba(255,255,255,.3)" stroke-width="9"/>',
  '<path d="M65 12L142 116H-8z" fill="rgba(255,255,255,.18)"/><path d="M118 3l79 108H41z" fill="rgba(255,255,255,.12)"/><circle cx="34" cy="28" r="20" fill="rgba(255,255,255,.24)"/>',
  '<path d="M-20 92C35 16 72 16 112 70S177 110 210 42" fill="none" stroke="rgba(255,255,255,.3)" stroke-width="22"/><path d="M-20 104C40 35 75 45 109 86S167 119 205 68" fill="none" stroke="rgba(255,255,255,.16)" stroke-width="7"/><circle cx="143" cy="24" r="15" fill="rgba(255,255,255,.26)"/>',
  '<rect x="109" y="10" width="40" height="80" rx="20" fill="rgba(255,255,255,.22)"/><rect x="63" y="28" width="52" height="44" rx="14" fill="rgba(255,255,255,.14)"/><circle cx="27" cy="78" r="28" fill="rgba(255,255,255,.15)"/>',
  '<circle cx="133" cy="52" r="42" fill="none" stroke="rgba(255,255,255,.34)" stroke-width="12"/><circle cx="133" cy="52" r="18" fill="rgba(255,255,255,.3)"/><path d="M6 28l35-16 11 27-34 18zM8 78h51v18H8z" fill="rgba(255,255,255,.2)"/>',
  '<path d="M88 0h72L112 104H38z" fill="rgba(255,255,255,.2)"/><path d="M130 0h54L136 104h-54z" fill="rgba(255,255,255,.15)"/><path d="M0 78L66 12l27 24-66 68z" fill="rgba(255,255,255,.22)"/>',
  '<path d="M18 62l47-45 29 30 32-39 46 54" fill="none" stroke="rgba(255,255,255,.3)" stroke-width="18"/><circle cx="156" cy="19" r="18" fill="rgba(255,255,255,.16)"/><path d="M0 94h180" stroke="rgba(255,255,255,.2)" stroke-width="3"/>',
];

export function artMarkup(seed, label = "Ae", extraClass = "") {
  const h = hashSeed(seed);
  const palette = h % 8;
  const shape = SHAPES[(h >>> 4) % SHAPES.length];
  const chars = Array.from(String(label || "A").replace(/\s+/g, ""));
  const initial = (chars[0] || "A").toUpperCase();
  return `<div class="art p${palette} ${extraClass}" aria-hidden="true"><svg viewBox="0 0 180 100" preserveAspectRatio="none">${shape}</svg><span>${esc(initial)}</span></div>`;
}

export function mixColor(seed) {
  return ["#4abdff", "#32d5d0", "#8d8aff", "#ff9a76", "#f16aa5", "#f6c85a", "#5b8cff", "#68df9d"][hashSeed(seed) % 8];
}
