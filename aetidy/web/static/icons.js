/* Project Organization（ みく） 夜航蓝界面使用的线性矢量图标。所有图形均为内联 SVG，不依赖字体或网络。 */

const PATHS = {
  spark: '<path d="M12 2.6l2.55 6.85L21.4 12l-6.85 2.55L12 21.4l-2.55-6.85L2.6 12l6.85-2.55L12 2.6z" fill="currentColor" stroke="none"/><circle cx="19" cy="4.5" r="1.4" fill="currentColor" stroke="none" opacity=".8"/>',
  home: '<path d="M3.5 10.6L12 3.6l8.5 7"/><path d="M5.5 9.2v10.2h13V9.2"/><path d="M9.6 19.4v-6h4.8v6"/>',
  library: '<rect x="3.5" y="4" width="7" height="7" rx="2"/><rect x="13.5" y="4" width="7" height="7" rx="2"/><rect x="3.5" y="13" width="7" height="7" rx="2"/><rect x="13.5" y="13" width="7" height="7" rx="2"/>',
  search: '<circle cx="10.7" cy="10.7" r="6.4"/><path d="M15.6 15.6L20.5 20.5"/>',
  settings: '<circle cx="12" cy="12" r="3.1"/><path d="M12 2.8v2.1M12 19.1v2.1M2.8 12h2.1M19.1 12h2.1M5.5 5.5l1.5 1.5M17 17l1.5 1.5M18.5 5.5L17 7M7 17l-1.5 1.5"/><circle cx="12" cy="12" r="6.6"/>',
  refresh: '<path d="M19.6 10.2A8 8 0 1 0 19 15"/><path d="M19.7 4.8v5.4h-5.4"/>',
  info: '<circle cx="12" cy="12" r="8.6"/><path d="M12 10.8v5.6"/><circle cx="12" cy="7.7" r=".9" fill="currentColor" stroke="none"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  upload: '<path d="M12 16V4.8"/><path d="M7.2 9.2L12 4.4l4.8 4.8"/><path d="M4.5 15.5v3.2a1.3 1.3 0 0 0 1.3 1.3h12.4a1.3 1.3 0 0 0 1.3-1.3v-3.2"/>',
  folder: '<path d="M3.4 7.6a2 2 0 0 1 2-2h4.1l2 2.3h7.1a2 2 0 0 1 2 2v7.8a2 2 0 0 1-2 2H5.4a2 2 0 0 1-2-2V7.6z"/>',
  file: '<path d="M7 3.5h6.4L18 8v12.5H7z"/><path d="M13.3 3.7V8.2H18"/><path d="M9.7 16.2l4.8-4.8"/>',
  arrowRight: '<path d="M4.5 12h15"/><path d="M13.4 5.9l6.1 6.1-6.1 6.1"/>',
  arrowUpRight: '<path d="M7 17L17 7"/><path d="M8.2 7H17v8.8"/>',
  chevronLeft: '<path d="M14.7 5.5L8.2 12l6.5 6.5"/>',
  chevronRight: '<path d="M9.3 5.5l6.5 6.5-6.5 6.5"/>',
  check: '<path d="M5 12.4l4.5 4.5L19.2 7.2"/>',
  checkCircle: '<circle cx="12" cy="12" r="8.6"/><path d="M7.8 12.3l2.9 2.9 5.6-6.1"/>',
  alert: '<path d="M12 4l9 15.2H3z"/><path d="M12 9.2v4.5"/><circle cx="12" cy="16.5" r=".8" fill="currentColor" stroke="none"/>',
  shield: '<path d="M12 3.2l7.2 2.9v5.4c0 4.4-2.9 7.6-7.2 9.3-4.3-1.7-7.2-4.9-7.2-9.3V6.1L12 3.2z"/><path d="M8.8 12.1l2.2 2.2 4.2-4.6"/>',
  layers: '<path d="M12 3.8l8.5 4.4-8.5 4.4-8.5-4.4L12 3.8z"/><path d="M4.3 12l7.7 4 7.7-4"/><path d="M4.3 15.8l7.7 4 7.7-4"/>',
  film: '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M8 4.8v14.4M16 4.8v14.4M3.8 9.2H8M3.8 14.8H8M16 9.2h4.3M16 14.8h4.3"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.4v5l3.2 1.9"/>',
  storage: '<ellipse cx="12" cy="6" rx="7.5" ry="2.8"/><path d="M4.5 6v5.8c0 1.6 3.4 2.8 7.5 2.8s7.5-1.2 7.5-2.8V6"/><path d="M4.5 11.8v5.8c0 1.6 3.4 2.8 7.5 2.8s7.5-1.2 7.5-2.8v-5.8"/>',
  wave: '<path d="M3 12h2.5l1.8-5.2 2.6 11L12.4 6l2.1 9.1 1.7-3.1H21"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M4.5 17l4.8-4.7 3.2 3 2.4-2.2 4.6 4.2"/>',
  lock: '<rect x="5" y="10.2" width="14" height="10" rx="2.5"/><path d="M8 10.2V7.8a4 4 0 0 1 8 0v2.4"/><circle cx="12" cy="15.1" r="1.1" fill="currentColor" stroke="none"/>',
  undo: '<path d="M8.5 8.3H4.3V4.1"/><path d="M4.9 8A8 8 0 1 1 5 15.8"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  refreshSmall: '<path d="M18.7 9.8A7 7 0 1 0 18.2 15"/><path d="M19 5v5h-5"/>',
  star: '<path d="M12 3.6l2.4 5.1 5.6.8-4.1 3.9 1 5.6-4.9-2.7-4.9 2.7 1-5.6L4 9.5l5.6-.8L12 3.6z" fill="currentColor" stroke="none"/>',
  play: '<path d="M8.2 5.4l10.2 6.6-10.2 6.6V5.4z" fill="currentColor" stroke="none"/>',
  pause: '<rect x="6.5" y="5" width="4" height="14" rx="1" fill="currentColor" stroke="none"/><rect x="13.5" y="5" width="4" height="14" rx="1" fill="currentColor" stroke="none"/>',
  volume: '<path d="M4 9.5h3.4l4.3-3.7v12.4l-4.3-3.7H4z"/><path d="M15.2 9.1a4.2 4.2 0 0 1 0 5.8"/><path d="M17.8 6.5a7.8 7.8 0 0 1 0 11"/>',
  trash: '<path d="M4.5 7.2h15"/><path d="M9.2 7.2V4.6h5.6v2.6"/><path d="M6.5 7.2l.9 12.1h9.2l.9-12.1"/><path d="M10 10.8v5M14 10.8v5"/>',
  locate: '<circle cx="12" cy="12" r="6.8"/><circle cx="12" cy="12" r="1.8" fill="currentColor" stroke="none"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3"/>',
};

export function icon(name, size = 18, extraClass = "") {
  const body = PATHS[name] || PATHS.spark;
  return `<svg class="icon ${extraClass}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${body}</svg>`;
}
