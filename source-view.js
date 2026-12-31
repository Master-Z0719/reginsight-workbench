"use strict";
// 原件留在本机。页码来自导入记录，只有连续文字匹配成功才在 PDF 上标记。
let srcActive = null,
  srcModule = null;
function srcRelease() {
  const s = srcActive;
  srcActive = null;
  if (!s) return;
  s.observer?.disconnect();
  s.render?.cancel();
  s.layer?.cancel();
  s.loading?.destroy()?.catch(() => {});
}
function srcClean(s) {
  return String(s || "").replace(/[\s\u200b\ufeff\u00ad]/gu, "");
}
// 多处出现的同一句话必须有唯一的上下文。宁可停在相关页，也不把别处标成依据。
function srcUnique(haystack, needle) {
  if (!needle) return -1;
  const i = haystack.indexOf(needle);
  return i >= 0 && haystack.indexOf(needle, i + 1) < 0 ? i : -1;
}
function srcOffset(fullPage, quote, context = "") {
  if (!quote) return -1;
  const at = srcUnique(context, quote),
    start = at < 0 ? -1 : srcUnique(fullPage, context);
  return start >= 0 ? start + at : srcUnique(fullPage, quote);
}
// 相交的两条引文在相交处共用同一个按钮，避免先绘制的链接被后一条遮住。
function srcBands(spans) {
  const points = [...new Set(spans.flatMap((x) => [x.from, x.to]))].sort((a, b) => a - b),
    result = [];
  for (let i = 0; i < points.length - 1; i++) {
    const from = points[i],
      to = points[i + 1],
      rows = spans.filter((x) => x.from <= from && x.to >= to);
    if (!rows.length) continue;
    result.push({
      from,
      to,
      ids: [...new Set(rows.map((r) => r.id).filter(Boolean))],
      high: rows.some((r) => r.high),
      label: rows[0].label,
    });
  }
  return result;
}
function srcPages(loc) {
  const ns = Array.from(String(loc || "").matchAll(/第\s*(\d+)\s*页/g), (m) => Number(m[1]));
  return ns.length ? [ns[0], ns.at(-1)] : [];
}
function srcPageFits(t, n) {
  const [a, b] = srcPages(t.loc);
  return !a || (n >= a && n <= b);
}
// 每处原文保留精确引文定位，同一个目录条款只显示一个入口。
function srcClauses(rows) {
  return [...new Map(rows.map(t => [t.code || t.id, t])).values()];
}
function srcCatalog(data) {
  const catalog = new Map();
  for (const [index, g] of (data.themes?.groups || []).entries()) {
    const code = thCode(g, index);
    for (const id of g.ids) catalog.set(id, { code, title: code + "　" + g.title });
  }
  const parts = new Map(data.parts.map(p => [p.sid, p]));
  return data.coverage.flatMap(g => g.items.filter(r => catalog.has(r.id)).map(r => ({
    ...r, ...catalog.get(r.id), sid: g.sid, path: parts.get(g.sid)?.path, loc: parts.get(g.sid)?.loc,
  })));
}
function srcTop(s) {
  const max = s.pdf?.numPages || 1;
  const pdf = s.kind === "pdf";
  return `<div class="ri-src-head"><div class="ri-between"><h3>${esc(riFileTitle(s.doc))}</h3>${ib("download", "下载原件", "down", s.doc.id)}</div>
 <div class="ri-between ri-src-buttons"><div class="ri-actions">
 ${pdf ? button("src-mode", s.text ? "查看 PDF" : "文字对照", "", "light mini") : ""}${riLink("src-anchor", "定位原句")}</div>
 ${
   !s.text && pdf
     ? `<div class="ri-actions">${button("src-back", "上一页", "", "link ri-link", "", s.page <= 1)}
 <label><input type="number" id="src-number" aria-label="页码" value="${s.page}" min="1" max="${max}"> / ${max}</label>
 ${button("src-next", "下一页", "", "link ri-link", "", s.page >= max)}${ib("src-less", "缩小", "minus")}${ib("src-more", "放大", "plus")}</div>`
     : ""
 }</div></div>
 <div id="ri-src-caption" class="ri-caption" role="status"></div><div id="ri-src-jumps"></div><div id="ri-src-scroll" tabindex="0" aria-label="文件原件"></div>`;
}
function srcCaption(message, warn = false) {
  const el = $("ri-src-caption");
  if (!el) return;
  el.classList.toggle("ri-warn", warn);
  el.textContent = message;
}
function srcTopWrite(s) {
  $("ri-sheet-body").innerHTML = srcTop(s);
  if ($("src-number")) $("src-number").onchange = () => srcPage(Number($("src-number").value));
}
function srcMessage(t) {
  if (t?.pendingCheck) return riLoc(t) + "　此段未通过自动校验。";
  return t?.quote
    ? `${riLoc(t)}　选中标记的原句可回到相应解读。`
    : "标有下划线的内容可以定位到对应解读。";
}
function srcJumps(choices, s = srcActive) {
  const box = $("ri-src-jumps");
  if (!box) return;
  s.jumpItems = choices;
  box.innerHTML =
    choices.length > 1
      ? `<div class="ri-jump-list"><span>这处原文对应 ${choices.length} 条目录条款</span>${choices.map((t, i) => riLink("src-select", riTitle(t), String(i))).join("")}</div>`
      : "";
}
function srcToMain(t) {
  if (!t?.id) return;
  if (readingTarget === srcActive?.doc.id) {
    readerPick(t.id, false, true);
    if (innerWidth < 860) riClose();
    else return sourceFor(t).catch(errorMessage);
  } else if (srcActive) {
    const id = srcActive.doc.id;
    riJump = { id, tab: "themes", item: t.id };
    riClose();
    route("external", "read", id);
  }
}
function srcReverse(keys) {
  const s = srcActive;
  if (!s) return;
  const same = srcClauses(s.items.filter((t) => keys.includes(t.id)));
  if (same.length === 1) return srcToMain(same[0]);
  else srcJumps(same, s);
}
function srcText(s, reason = "") {
  s.seek++;
  s.serial++;
  s.text = true;
  s.render?.cancel();
  s.layer?.cancel();
  srcTopWrite(s);
  const box = $("ri-src-scroll"),
    t = s.target,
    lookup = new Map();
  for (const item of s.items) {
    if (!lookup.has(item.sid)) lookup.set(item.sid, []);
    lookup.get(item.sid).push(item);
  }
  let found = false;
  box.innerHTML = `<div class="ri-src-plain">${s.parts
    .map((p, i) => {
      const rows = lookup.get(p.sid) || [],
        on = t && p.sid === t.sid;
      const anchor = on && t.quote && srcUnique(srcClean(p.text), srcClean(t.quote)) >= 0;
      if (anchor) found = true;
      return `<section data-part="${i}" class="${on ? "ri-on" : ""}"><div class="ri-caption">${esc(p.loc)}</div>
   <div class="ri-text-line">${srcMarkText(p, rows, anchor ? t : null)}</div>
   ${rows.length ? `<div class="ri-jump-list">${srcClauses(rows).map((r) => riLink("src-row", crop(riTitle(r), 28), r.id)).join("")}</div>` : ""}</section>`;
    })
    .join("")}</div>`;
  srcCaption(
    reason ||
      (t?.quote && !found ? "没有找到连续原句，当前仅定位到相关段落。" : "提取文字 · " + srcMessage(t)),
    !!reason || !!(t?.quote && !found),
  );
  const el = box.querySelector(".ri-on mark") || box.querySelector(".ri-on");
  if (el) srcScrollInto(box, el);
}
function srcMarkText(p, items, selected) {
  const raw = p.text;
  let str = "",
    pos = [];
  for (let i = 0; i < raw.length; i++) {
    if (srcClean(raw[i])) {
      str += raw[i];
      pos.push(i);
    }
  }
  const spans = [];
  for (const t of [...items, ...(selected ? [selected] : [])]) {
    const q = srcClean(t.quote),
      at = srcUnique(str, q);
    if (at < 0) continue;
    spans.push({ a: pos[at], b: pos[at + q.length - 1] + 1, id: t.id, active: t === selected });
  }
  const breaks = Array.from(new Set([0, raw.length, ...spans.flatMap((m) => [m.a, m.b])])).sort(
    (a, b) => a - b,
  );
  return breaks
    .slice(0, -1)
    .map((a, i) => {
      const b = breaks[i + 1],
        set = spans.filter((m) => m.a <= a && m.b >= b);
      const ids = Array.from(
        new Set(set.filter((s) => items.some((t) => t.id === s.id)).map((t) => t.id)),
      );
      const txt = esc(raw.slice(a, b)),
        html = set.some((m) => m.active) ? "<mark>" + txt + "</mark>" : txt;
      return ids.length
        ? `<button type="button" ${attr("src-reverse", ids.join("|"))}>${html}</button>`
        : html;
    })
    .join("");
}
function srcScrollInto(box, el) {
  const rect = el.getBoundingClientRect(),
    b = box.getBoundingClientRect();
  box.scrollTop += rect.top - b.top - Math.max(36, b.height * 0.23);
  if (rect.left < b.left || rect.right > b.right) box.scrollLeft += rect.left - b.left - 30;
}
function srcChars(container) {
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  const pos = [];
  let val = "",
    node;
  while ((node = walker.nextNode())) {
    const t = node.data;
    for (let i = 0; i < t.length; i++) {
      if (srcClean(t[i])) {
        pos.push([node, i]);
        val += t[i];
      }
    }
  }
  return { val, pos };
}
async function srcPageText(s, i) {
  if (i < 1 || i > s.pdf.numPages) return "";
  if (s.words.has(i)) return s.words.get(i);
  const page = await s.pdf.getPage(i),
    body = await page.getTextContent();
  const text = srcClean(body.items.map((item) => item.str || "").join(""));
  s.words.set(i, text);
  return text;
}
// 跨页的段落先找出引文真正起始的页，手动翻页不触发回跳。
async function srcSeek(s) {
  if (srcActive !== s || !s.pdf) return;
  const t = s.target,
    [first = 1, last = first] = srcPages(t?.loc),
    request = ++s.seek;
  const q = srcClean(t?.quote);
  let startPage = first;
  if (q && last > first && last <= s.pdf.numPages) {
    try {
      const pages = [];
      for (let i = first; i <= last; i++) {
        const value = await srcPageText(s, i);
        if (srcActive !== s || request !== s.seek) return;
        pages.push(value);
      }
      const context = srcClean(s.parts.find((p) => p.sid === t.sid)?.text);
      let index = srcOffset(pages.join(""), q, context);
      for (let i = 0; i < pages.length && index >= 0; i++) {
        if (index < pages[i].length) {
          startPage = first + i;
          break;
        }
        index -= pages[i].length;
      }
    } catch {
      /* 保留页码，页面渲染时另行提示文字定位结果。 */
    }
  }
  if (srcActive === s && request === s.seek) return srcPage(startPage);
}
async function srcHighlight(s, serial = s.serial) {
  if (srcActive !== s || s.text || s.serial !== serial || !s.chars) return;
  const { val, pos } = s.chars,
    stage = $("ri-pdf-page"),
    sheet = $("ri-pdf-high");
  if (!stage || !sheet) return;
  const all = s.items.filter((t) => srcPageFits(t, s.page));
  const target = s.target;
  const anchors = [...all, ...(target?.quote && srcPageFits(target, s.page) ? [target] : [])];
  const coords = new Map(),
    edge = stage.getBoundingClientRect();
  let located = false;
  const previous = anchors.some((t) => srcPages(t.loc)[0] < s.page)
    ? await srcPageText(s, s.page - 1)
    : "";
  const next = anchors.some((t) => srcPages(t.loc)[1] > s.page) ? await srcPageText(s, s.page + 1) : "";
  if (srcActive !== s || s.text || s.serial !== serial) return;
  const spans = [];
  for (const item of anchors) {
    const q = srcClean(item.quote);
    if (q.length < 2) continue;
    const current = item === target;
    const source = s.parts.find((p) => p.sid === item.sid);
    const full = srcClean(source?.text);
    const [lo = s.page, hi = s.page] = srcPages(item.loc);
    const prefix = lo < s.page ? previous : "";
    const search = prefix + val + (hi > s.page ? next : "");
    const index = srcOffset(search, q, full);
    if (index < 0) continue;
    const from = Math.max(0, index - prefix.length),
      to = Math.min(val.length, index + q.length - prefix.length);
    if (from >= to || !pos[from] || !pos[to - 1]) continue;
    spans.push({ from, to, id: all.includes(item) ? item.id : "", high: current, label: item.code ? riTitle(item) : "当前引文" });
  }
  for (const band of srcBands(spans)) {
    const { from, to } = band;
    // 每个文字节点单独计算，避免跨行选区把整段包装元素一起标黄。
    let i = from;
    while (i < to) {
      let j = i;
      while (j + 1 < to && pos[j + 1][0] === pos[i][0]) j++;
      const range = document.createRange();
      range.setStart(...pos[i]);
      range.setEnd(pos[j][0], pos[j][1] + 1);
      for (const box of range.getClientRects()) {
        if (!box.width || !box.height) continue;
        const values = [box.x - edge.x, box.y - edge.y, box.width, box.height];
        const k = values.map((v) => v.toFixed(1)).join("/");
        const mark = coords.get(k) || { values, ids: [], high: false, label: "" };
        for (const id of band.ids) if (!mark.ids.includes(id)) mark.ids.push(id);
        if (band.high) {
          mark.high = true;
          located = true;
        }
        mark.label = mark.ids.length > 1 ? "此处有 " + mark.ids.length + " 项要求" : band.label;
        coords.set(k, mark);
      }
      i = j + 1;
    }
  }
  sheet.replaceChildren();
  for (const {
    values: [x, y, w, h],
    ids,
    high,
    label,
  } of coords.values()) {
    const layer = document.createElement(ids.length ? "button" : "span");
    layer.className = "ri-pdf-range" + (high ? " current" : "");
    if (ids.length) {
      layer.type = "button";
      layer.dataset.do = "src-reverse";
      layer.dataset.id = ids.join("|");
      layer.title = label;
      layer.setAttribute("aria-label", "定位解读 · " + label);
    }
    layer.style.left = x + "px";
    layer.style.top = y + "px";
    layer.style.width = w + "px";
    layer.style.height = h + "px";
    sheet.append(layer);
  }
  if (located) {
    srcCaption(srcMessage(target));
    srcScrollInto($("ri-src-scroll"), sheet.querySelector(".current"));
  } else if (target?.quote && srcPageFits(target, s.page)) {
    srcCaption("已到相关页，未能唯一匹配原句。请用文字对照核实。", true);
  } else {
    srcCaption(
      "第 " +
        s.page +
        " 页 · " +
        (coords.size ? "选中下划线可回到对应解读。" : "当前页没有匹配的要求。"),
    );
  }
}

async function srcPage(n, refresh = false) {
  const s = srcActive;
  if (!s?.pdf) return;
  s.seek++;
  const pageNum = Math.max(1, Math.min(s.pdf.numPages, Math.floor(n) || 1));
  if (!refresh && s.page === pageNum && !s.text && s.chars && $("ri-pdf-page")) {
    srcJumps([]);
    return srcHighlight(s, ++s.serial);
  }
  const serial = ++s.serial;
  s.render?.cancel();
  s.layer?.cancel();
  s.chars = null;
  s.page = pageNum;
  s.text = false;
  srcTopWrite(s);
  srcCaption("正在打开第 " + s.page + " 页…");
  const scroll = $("ri-src-scroll");
  try {
    const pg = await s.pdf.getPage(s.page);
    if (srcActive !== s || s.serial !== serial || s.text) return;
    const base = pg.getViewport({ scale: 1 }),
      available = Math.max(230, scroll.clientWidth - 28);
    let scale = Math.min(3.6, Math.max(0.18, (available / base.width) * s.zoom));
    scale = Math.min(
      scale,
      6500 / Math.max(base.width, base.height),
      Math.sqrt(12000000 / (base.width * base.height)),
    );
    const viewport = pg.getViewport({ scale }),
      ratio = Math.min(
        window.devicePixelRatio || 1,
        2,
        Math.sqrt(12500000 / (viewport.width * viewport.height)),
      );
    const root = document.createElement("div");
    root.id = "ri-pdf-page";
    root.style.width = viewport.width + "px";
    root.style.height = viewport.height + "px";
    root.style.setProperty("--scale-factor", scale);
    root.innerHTML =
      '<canvas aria-hidden="true"></canvas><div class="ri-layer"></div><div id="ri-pdf-high"></div>';
    const canvas = root.querySelector("canvas"),
      container = root.querySelector(".ri-layer");
    canvas.width = Math.ceil(viewport.width * ratio);
    canvas.height = Math.ceil(viewport.height * ratio);
    scroll.replaceChildren(root);
    s.render = pg.render({
      canvasContext: canvas.getContext("2d", { alpha: false }),
      viewport,
      transform: [ratio, 0, 0, ratio, 0, 0],
    });
    const [, content] = await Promise.all([s.render.promise, pg.getTextContent()]);
    if (srcActive !== s || s.serial !== serial || s.text) return;
    s.layer = new srcModule.TextLayer({ textContentSource: content, container, viewport });
    await s.layer.render();
    if (srcActive !== s || s.serial !== serial || s.text) return;
    s.chars = srcChars(container);
    s.words.set(s.page, s.chars.val);
    await srcHighlight(s, serial);
  } catch (err) {
    if (srcActive !== s || s.serial !== serial || s.text || err.name === "RenderingCancelledException")
      return;
    if (scroll.querySelector("canvas") && s.render && err.name !== "InvalidPDFException")
      srcCaption("本页未能定位文字，请用文字对照核实。", true);
    else srcText(s, "此页无法渲染，已切换为文字对照。");
  }
}
// Imported paragraphs and the reader's analysis parts can use different
// identifiers. Resolve the exact text and location, never a guessed id suffix.
function srcResolveAnchor(parts,target){
  if(!target)return target;
  const q=srcClean(target.quote);
  const byId=target.sid&&parts.find(p=>p.sid===target.sid);
  const atLocation=parts.filter(p=>target.loc&&p.loc===target.loc);
  const fits=p=>q&&srcUnique(srcClean(p.text),q)>=0;
  if(byId && (!q||fits(byId)))return target;
  const nearby=atLocation.filter(fits);
  const matches=nearby.length?nearby:parts.filter(fits);
  const part=matches.length===1?matches[0]:atLocation.length===1?atLocation[0]:null;
  if(!part)return target;
  return {...target,sid:part.sid,loc:part.loc,path:part.path};
}
async function sourceFor(t, ref = readingTarget) {
  const doc = fileBy(ref);
  if (!doc) throw Error("当前工作区未找到这份原件。");
  if (srcActive?.doc.id === ref && riSide === "source") {
    const s = srcActive;
    s.target = srcResolveAnchor(s.parts,t);
    if (s.text) return srcText(s);
    if (s.pdf) return srcSeek(s);
    return;
  }
  srcRelease();
  const s = {
    serial: 0,
    seek: 0,
    target: t,
    doc,
    parts: [],
    items: [],
    kind: /\.pdf$/i.test(doc.filename) || doc.kind === "PDF" ? "pdf" : "text",
    page: 1,
    zoom: 1,
    words: new Map(),
  };
  srcActive = s;
  riShow("source", "原文定位", '<p class="ri-secondary">正在读取原件…</p>', true);
  const data =
    ref === readingTarget && readingInfo ? readingInfo : await api("reading-detail", { id: ref });
  if (srcActive !== s) return;
  s.parts = data.parts;
  s.items = srcCatalog(data);
  s.target = srcResolveAnchor(s.parts,t);
  if (s.kind !== "pdf") return srcText(s);
  try {
    const [module, raw] = await Promise.all([
      import("./pdfjs/build/pdf.min.mjs"),
      api("download", { id: ref }, "bytes"),
    ]);
    if (srcActive !== s) return;
    srcModule = module;
    module.GlobalWorkerOptions.workerSrc = "./pdfjs/build/pdf.worker.min.mjs";
    s.loading = module.getDocument({
      data: raw,
      useWorkerFetch: false,
      CMapReaderFactory: window.RiCMapReader,
      StandardFontDataFactory: window.RiFontReader,
      isEvalSupported: false,
      enableXfa: false,
      maxImageSize: 16777216,
    });
    s.pdf = await s.loading.promise;
    if (srcActive !== s) return;
    await srcSeek(s);
    if (srcActive !== s) return;
    const el = $("ri-sheet");
    let w = el.clientWidth;
    s.observer = new ResizeObserver(() => {
      if (s.text || s !== srcActive || Math.abs(w - el.clientWidth) < 2) return;
      w = el.clientWidth;
      srcPage(s.page, true).catch(errorMessage);
    });
    s.observer.observe(el);
  } catch {
    if (srcActive === s) {
      s.kind = "text";
      srcText(s, "此 PDF 无法在浏览器中预览，已显示导入文字。请下载原件核对排版。");
    }
  }
}
async function srcAction(a, id) {
  const s = srcActive;
  if (a === "src-open") return sourceFor(null);
  if (a === "src-retry" || a === "src-audit") {
    const p = riPartMap.get(id);
    if (p) return sourceFor({ ...p, quote: p.text, pendingCheck: a === "src-retry" });
    return;
  }
  if (a === "src-check") {
    const r = qcFocus();
    return sourceFor({ ...r.v, ...r.t, sid: r.p.sid, loc: r.p.loc, path: r.p.path });
  }
  if (a === "src-quick") return sourceFor(readingInfo.profile.highlights[Number(id)]);
  if (!s) return;
  switch (a) {
    case "src-mode":
      return s.text ? srcSeek(s) : srcText(s);
    case "src-anchor":
      return s.text ? srcText(s) : srcSeek(s);
    case "src-next":
      return srcPage(s.page + 1);
    case "src-back":
      return srcPage(s.page - 1);
    case "src-more":
    case "src-less":
      s.zoom = Math.min(2.5, Math.max(0.75, s.zoom + (a === "src-more" ? 0.25 : -0.25)));
      return srcPage(s.page, true);
    case "src-select":
      return srcToMain(s.jumpItems[Number(id)]);
    case "src-row":
      return srcToMain(s.items.find((t) => t.id === id));
    case "src-reverse":
      return srcReverse(id.split("|"));
  }
}
