"use strict";
let riJump = null,
  riEntries = [],
  riPartMap = new Map(),
  riGroupMap = new Map(),
  riMatchMap = new Map(),
  riInfo = false,
  riSide = "",
  riAsk = null,
  riPaneReturn = null,
  riVersion = 0;
const riMasked = (val) =>
  String(val || "")
    .replace(/\bD[a-f0-9]{12,}(?:\/P\d+)?\b/gi, "内规原文")
    .replace(/(^|[^A-Za-z0-9])E(\d{1,4})(?![A-Za-z0-9])/gu, "$1候选依据 $2")
    .replace(/\b(?:W\d+-)?([CRPN]\d{3,}|A\d+-\d{3,})(?:\.\d+)?\b/g, (m, sid) =>
      riPartMap.has(sid) ? riPath(riPartMap.get(sid)) : "对应条款",
    );
const riPlain = (val) => esc(riMasked(val));
const riPath = (p) => (p?.path || "原文").replace(/ 分段$/, "");
const riLoc = (p) =>
  [
    riPath(p),
    p?.loc
      ?.match(/第\s*\d+\s*页/g)
      ?.filter((s, i, a) => !i || s !== a[0])
      .join(" 至 ") || p?.loc?.split(" · ")[0],
  ]
    .filter(Boolean)
    .join(" · ");
const riTitle = (t) => t.title || t.task || t.action || "待核实要求";
function riMark(body, quote) {
  const s = String(body || ""),
    q = String(quote || "").replace(/\s+/g, "");
  if (!q) return esc(s);
  let ix = [],
    val = "";
  for (let i = 0; i < s.length; i++) {
    if (!/\s/.test(s[i])) {
      ix.push(i);
      val += s[i];
    }
  }
  const n = val.indexOf(q);
  if (n < 0) return esc(s);
  const a = ix[n],
    b = ix[n + q.length - 1] + 1;
  return esc(s.slice(0, a)) + "<mark>" + esc(s.slice(a, b)) + "</mark>" + esc(s.slice(b));
}
function riMemory(id = readingTarget) {
  return "ri.read." + state.area + "." + id;
}
function readerRemember() {
  if (!readingTarget || !readingInfo) return;
  try {
    window.riViewState.setItem(
      riMemory() + ".view",
      JSON.stringify({ tab: readingTab, mode: qcMode, key: qcKey, record: readingInfo.record }),
    );
  } catch {}
}
function readerLeave() {
  if ($("rd-rows")) {
    libScroll = window.scrollY;
    libSave();
  }
  if (readingTarget) {
    readerRemember();
    try {
      window.riViewState.removeItem(riMemory() + ".view");
    } catch {}
  }
  riEntries = [];
  riGroupMap.clear();
  riMatchMap.clear();
  riPartMap.clear();
  riAsk = null;
  riInfo = false;
  riVersion++;
  qcReset();
  riClose(true);
}
function readerEnter(id) {
  if (!id) return;
  try {
    const view = JSON.parse(window.riViewState.getItem(riMemory(id) + ".view"));
    if (
      view &&
      view.tab === "quick" &&
      (!view.record || fileBy(id)?.reading?.record === view.record)
    ) {
      readingTab = view.tab;
    }
  } catch {}
}
function riIndex() {
  riEntries = readingEntries(true);
  const starts = new Map(),
    seen = new Map();
  let prior = "",
    label = "";
  for (const p of readingInfo.parts) {
    const key = riPath(p),
      next = [key, p.chapter || ""].join("/");
    if (next !== prior) {
      const count = 1 + (seen.get(key) || 0);
      seen.set(key, count);
      label = count === 1 ? key : key + "（第 " + count + " 处）";
      prior = next;
    }
    starts.set(p.sid, label);
  }
  for (const t of riEntries) t.articleLabel = starts.get(t.sid);
  riPartMap = new Map(readingInfo.parts.map((p) => [p.sid, p]));
  riGroupMap = new Map(readingInfo.coverage.map((g) => [g.sid, g]));
  riMatchMap = new Map(readingInfo.matches.map((m) => [m.id, m]));
  if (!riEntries.some((t) => t.id === readingItem)) readingItem = riEntries[0]?.id || "";
}
// 条号在导入文本中可能是中文或全角数字。只转换带单位的编号，不转换时限与金额。
function riClauseKey(value) {
  return riSearchKey(value).replace(/第?([〇零一二三四五六七八九十百千]+)(?=[条款项章])/gu, (raw, n) => {
    const digit = "零一二三四五六七八九";
    if (!/[十百千]/u.test(n))
      return raw.replace(n, Array.from(n, (k) => String(Math.max(0, digit.indexOf(k)))).join(""));
    let v = 0,
      carry = 0;
    for (const c of n) {
      const scale = { 十: 10, 百: 100, 千: 1000 }[c];
      if (scale) {
        v += (carry || 1) * scale;
        carry = 0;
      } else carry = Math.max(0, digit.indexOf(c));
    }
    return raw.replace(n, String(v + carry));
  });
}
function riHeader(d) {
  const c = readingInfo;
  const metadata = [
    d.issuer || "机构待核实",
    d.number || "文号待核实",
    d.date
      ? d.date + " 发布"
      : d.packInfo?.year
        ? d.packInfo.year + " 年 · 发布日待核实"
        : "发布日期待核实",
    d.effective ? d.effective + " 生效" : "生效日期待核实",
  ];
  const matrix = c.record && ((typeof thTrace==="function" && thTrace().batch) || riLatestBatch(b => b.record === c.record));
  const compareAction = matrix ? "pm-view" : "rd-compare";
  const compareLabel = matrix?.textOnly ? "文本对照" : "差异分析";
  const compareId = matrix?.id || c.record;
  let action = "";
  if (readingTab === "review") action = button("rd-tab", "返回解读", "back", "light", "themes");
  else if (c.record && !readActive(d.reading)) {
    const compared = c.matches?.length || matrix;
    if (compared || c.themes?.groups?.length || d.themeCount)
      action = button(compareAction, compared ? "查看" + compareLabel : "对照内规", "split", "primary", compareId);
  }
  if (!d.reading || readRetry(d.reading)) {
    const r = d.reading;
    const label = !r ? "开始解读" : r.completed || r.preview ? "继续解读" : "重试解读";
    action = button("rd-start", label, "", "primary", d.id);
  }
  const actions = `${riLink("src-open", "查看原件")}${riLink("rd-download", "导出解读", d.id)}${c.record && action && !action.includes(compareAction) ? riLink(compareAction, compareLabel, compareId) : ""}`;
  if ($("ri-mast-actions")) $("ri-mast-actions").innerHTML = actions;
  const back = `<div class="ri-between ri-return"><div class="ri-actions">${actions}</div></div>`;
  const notes = Array.isArray(c.profile.warnings)
    ? [...new Set(c.profile.warnings.filter((v) => typeof v === "string" && v.trim()))]
    : [];
  const effect = riStatus(d) === "待核实" ? "按收录版本解读 · 效力未确认" : riStatus(d);
  const info = `<div class="ri-metadata">${metadata.map((v) => `<span>${esc(v)}</span>`).join("")}${riFlag(effect)}<button type="button" class="ri-meta-button" aria-expanded="${riInfo}" aria-controls="ri-details" data-do="rv-info">文件信息${icon("chevron", 14)}</button></div>`;
  return (
    back +
    riHead(riFileTitle(d), info, action) +
    `<section id="ri-details" ${riInfo ? "" : "hidden"}>${riDetails(d, notes)}</section>`
  );
}
function riDetails(d, notes = []) {
  const c = readingInfo,
    p = c.profile,
    r = c.reading,
    s = c.snapshot || {},
    matrix = c.record && ((typeof thTrace==="function" && thTrace().batch) || riLatestBatch(b => b.record === c.record)),
    v = matrix ? {compared:matrix.total-(matrix.execution?.failed||0),gaps:matrix.gaps,proof:matrix.pending,failed:matrix.execution?.failed} : c.review;
  const pairs = [
    ["适用主体", p.role || r.role],
    ["业务范围", p.scope || d.topic || p.topic],
    ["评估日期", r.day],
    ["建议牵头", p.department],
    ["解读模型", r.model || p.model],
    ["收录版本", d.displayVersion],
    ["原始文件", d.filename],
    ["资料来源", d.packInfo ? "本机文档库 · 文本版" : ""],
    ["落款日期", d.packInfo?.signed],
    ["版本提示", d.packInfo?.sourceNote],
    ["失效日期", d.until],
    ["解读进度", r.count ? `${r.completed} / ${r.count} 段` : ""],
    [
      "制度对照",
      matrix?.textOnly
        ? `文本对照 ${matrix.textCompared} / ${matrix.total} 项 · 文本差异 ${matrix.textGaps} 项 · 现行制度覆盖待补证`
        : v?.compared
          ? `${v.gaps} 项差异 · ${v.proof} 项待补证${v.failed?" · "+v.failed+" 项复核未完成":""} · 已对照 ${v.compared} 项`
          : "未对标",
    ],
  ];
  const versions = files("external").filter((o) => o.seriesKey === d.seriesKey);
  const changed =
    c.record &&
    ["status", "effective", "until", "title", "date", "number", "version", "issuer"].filter(
      (k) =>
        Object.hasOwn(s, k) && (s[k] || "") !== (k === "issuer" ? d[k] || "发文机关待核" : d[k] || ""),
    );
  const originals = [
    ["适用主体", p.roleFull],
    ["业务范围", p.scopeFull],
  ].filter(([, text]) => typeof text === "string" && text.trim());
  return `<div class="ri-info-grid">${rdFields(pairs)}</div>
 ${notes.map((text) => `<p class="ri-secondary"><strong>概览说明</strong>　${esc(text)}</p>`).join("")}
 ${originals.map(([label, text]) => `<p class="ri-secondary"><strong>${label}（模型原回答）</strong>　${esc(text)}</p>`).join("")}
 ${d.packInfo ? `<p class="ri-caption">${esc(d.packInfo.note)} ${archiveLink(d.packInfo.url)}</p>` : ""}
 ${changed?.length ? `<p class="ri-warn">目录与分析时的${changed.map((k) => riMetaLabels[k]).join("、")}有出入。历史结果按当时版本保存，请核实后使用。</p>` : ""}
 ${[...new Set([...(c.warnings || []), ...(c.audit?.sourceWarnings || [])])].map((m) => `<p class="ri-secondary">${riPlain(m.message || m)}</p>`).join("")}
 <div class="ri-actions">${readBusy(r) ? "" : riLink("lib-edit", "编辑文件信息", d.id)}${versions.length > 1 ? riLink("lib-versions", `对比 ${versions.length} 个版本`, d.id) : ""}
 ${riLink("rv-impact", "业务影响与关联文件")}${riLink("qc-log", "变更记录")}${riLink("download", "下载原件", d.id)}</div>`;
}
function riTabs() {
  const d = readingInfo;
  return `<div class="ri-bar ri-tabs-main"><div class="ri-tabs">
 ${riTab("rd-tab", "条款目录", d.themes ? thCount(d.themes) : null, "themes", readingTab === "themes")}
 ${d.profile.highlights?.length || d.profile.summary ? riTab("rd-tab", "重点速读", null, "quick", readingTab === "quick") : ""}
 </div>
 <div class="ri-side-actions">
 ${button("rv-ask", "问这份文件", "chat", "link ri-link", "file")}
 </div></div>`;
}
function riUnverified() {
  return readingInfo.coverage.flatMap((g) => {
    const p = riPartMap.get(g.sid);
    if (!p) return [];
    const reasons = (g.errors || []).filter((e) => e.level === "阻断").map((e) => e.message);
    if (g.status === "失败") reasons.unshift(g.reason || "模型结果未能通过校验。");
    if (!reasons.length) return [];
    return [{ p, reasons: [...new Set(reasons)] }];
  });
}
// 仅沿用仍与当前解读对应的原文说明，不展示历史推断或内部检测记录。
function riAuditResult(r) {
  const incomplete = readIncomplete(r);
  const entries = (readingInfo?.coverage || []).map((g) => {
    const notes = g.audit?.notes || [];
    const boundaries = (g.aiAudit?.pending || []).filter(({source, reason}) =>
      reason && source?.kind && source.rid != null && notes.some((n) => n.rid === source.rid && n.kind === source.kind));
    if (!boundaries.length && !(incomplete && (g.extractionIncomplete || r?.autoAudit?.incompleteIds?.includes(g.sid)))) return "";
    const location = riLoc(riPartMap.get(g.sid) || g);
    const detail = boundaries.map(({quote, reason}) =>
      `<p>${riPlain(reason)}</p>${quote ? `<blockquote>${esc(quote)}</blockquote>` : ""}`).join("");
    return `<div class="ri-audit-entry"><strong>${esc(location)}</strong>${riLink("src-audit", "定位原文", g.sid)}
      ${detail || "<p>此段未形成可靠结论。</p>"}</div>`;
  }).join("");
  const summary = incomplete ? `<p class="ri-caption" role="status">${esc(incomplete)}</p>` : "";
  return summary + (entries ? `<details class="ri-more ri-audit"><summary>AI 解读依据</summary>${entries}</details>` : "");
}
function riProgress(d) {
  const r = d.reading;
  if (auditRunning(r))
    return `<div class="ri-caption" role="status">${libOngoing(d)}
      ${readActive(r) && r.state !== "stopping" ? riLink("rd-stop", "停止解读", d.id) : ""}</div>`;
  if (r?.state === "done") return riAuditResult(r);
  if (!r)
    return '<div class="ri-hint">这份文件尚未解读。可以查看原始文件，或使用已配置的模型开始解读。</div>';
  const active = readActive(r);
  const failed = !active && r.rejected ? riUnverified() : [];
  const label = readTitles[readState(d)] || "待解读";
  const state = active ? libOngoing(d) : riFlag(label);
  if (failed.length) {
    const ok = Math.max(0, r.completed - failed.length);
    const note = r.message && r.state !== "partial" ? `<p>${riPlain(r.message)}</p>` : "";
    return `<details class="ri-incomplete"><summary>${state} <span>${ok} / ${r.count} 段已解读</span> <b>查看 ${failed.length} 段未能解读的原因</b></summary>
    <div>${note}<p>使用原模型继续解读时，会保留已有结果，只补读未能解读的段落，也可能参考相邻条文。切换模型将重读全文。</p>
    <div class="ri-retry-list">${failed.map(({ p, reasons }) => `<div class="ri-between"><div><strong>${esc(riLoc(p))}</strong><p>${reasons.map(riPlain).join(" ")}</p></div>${riLink("src-retry", "定位原文", p.sid)}</div>`).join("")}</div></div></details>`;
  }
  return `<div class="ri-hint ri-between"><div class="ri-queue-note" role="status">${state} <span>${riPlain(r.message)}</span></div>${active && r.state !== "stopping" ? riLink("rd-stop", "停止解读", d.id) : ""}</div>`;
}
function riEvidence(e, full = false) {
  const f = fileBy(e.doc);
  const edition = e.version || f?.version;
  const version =
    e.eligible === "待核实" ? "版本待核实" : e.eligible === "现行" ? "评估日可用" : e.eligible;
  return `<div class="ri-evidence"><strong>《${esc(e.title.replace(/^内规[-－_ ]/, "").replace(/^《(.+)》$/, "$1"))}》</strong>
 <div class="ri-caption">${esc([e.loc, edition ? uiEdition(edition) : "", version].filter(Boolean).join(" · "))}</div>
 ${full ? `<p>${esc(e.text)}</p>${f ? riLink("material", "查看内规", e.doc) : ""}` : ""}</div>`;
}
function riConclusion(t, m, proof) {
  if (!m)
    return readingInfo.record
      ? "尚未对照内规。选择相关内部制度，核实这项要求是否已经落实。"
      : "全文解读完成后可对照内规。";
  if (m.reviewed && (m.reason || m.note)) return crop(riMasked(m.reason || m.note), 108);
  if (m.status === "待补证" && !proof.length)
    return "尚未找到能支持这项要求的内规原文。请补充相关条款，核实后再判断是否覆盖。";
  if (m.status === "待补证" && proof.length && !proof.some((e) => e.eligible === "现行")) {
    if (proof.some((e) => e.eligible === "待核实"))
      return "已找到相关条款，内规版本仍待核实。请确认评估日适用的版本，再判断是否覆盖这项要求。";
    return "现有依据在评估日不可用。请补充当时有效的内规条款。";
  }
  const why = riMasked(m.reason);
  const lines = why
    .split(/[。；\n]/)
    .map((s) => s.trim())
    .filter((v) => v.length > 5 && !v.includes("候选依据 "));
  const short =
    lines.findLast((s) => /没有|未见|证据不足|缺少|尚未|未覆盖|无法|不满足|未明确|不能/.test(s)) ||
    lines[0] ||
    "";
  if (short && short.length <= 92 && !/^\[|^\d+\./.test(short))
    return short.replace(/^(?:因此|所以|综上所述|由此可见)[，, ]*/, "") + "。";
  return crop(why || "请核对内规原文与适用版本。", 96);
}
// 只从原文依据定位到对应 AI 条款，旧版单项链接也走同一目录。
function readerPick(id, focus = false, stay = false) {
  const group = readingInfo?.themes?.groups.find(g => g.ids.includes(id));
  if (!group) return toast("这处原文对应的条款尚未生成。", true);
  if (!stay && riSide && riSide !== "chat") riClose();
  readingItem = id;
  thFollow(id);
  readingTab = "themes";
  readingTabChosen = true;
  paintDetail(false, true);
  if (!stay) document.querySelector(".ri-tabs-main")?.scrollIntoView({block:"start"});
}
function readerTab(tab) {
  readerRemember();
  readingTabChosen = true;
  readingTab = ["quick", "review"].includes(tab) ? tab : "themes";
  if (riSide === "candidates") riClose();
  if (riSide === "source") riClose();
  if (riAsk && qa.open) readerAsk("file", false);
  paintDetail();
  readerRemember();
}
function riQuick() {
  const p = readingInfo.profile, data = readingInfo.themes;
  const clauses = (data?.groups || []).map((g,i) =>
    `<section><h3>${riLink("rd-clause", thCode(g,i) + "　" + g.title, g.ids[0])}</h3>
     <p>${riPlain(g.takeaway || g.intent)}</p></section>`).join("");
  return `<div class="ri-quick"><h2>${esc(p.topic || "文件概览")}</h2>
    <p>${riPlain(p.summary || p.scope || "")}</p>
    ${clauses || '<div class="ri-caption">仅显示文件概览，条款目录生成后可查看完整解读。</div>'}</div>`;
}
function riEmptyDoc(d) {
  const running = readBusy(d.reading),
    done = d.reading?.state === "done";
  return empty(
    "book",
    readAuto(d.reading) ? "正在自动补读" : running ? "正在整理条款依据" : done ? "尚无可展示的条款" : "可以先浏览原文",
    running
      ? "可以继续处理其他工作。解读完成后，右上角将出现提醒。"
      : done
        ? "可从原件查看完整条文。"
        : "正文保留在当前工作区，可从上方开始或继续解读。",
    button("src-open", "查看原件", "book", "light"),
  );
}
function paintDetail(first = false, jump = false) {
  const root = $("rd-detail"),
    d = fileBy(readingTarget);
  if (!root || !readingInfo || !d) return;
  const previousTheme = !jump && readingTab === "themes" && $("th-list") ? thSnapshot() : null;
  riIndex();
  if (readingTab !== "quick" && !(readingTab === "review" && readingInfo.record)) readingTab = "themes";
  const content = readingTab === "quick" ? riQuick() : readingTab === "review" ? qcPanel() :
      readingInfo.themes ? thShell() : riEmptyDoc(d);
  root.innerHTML = riHeader(d) + riProgress(d) + riTabs() +
    `<div id="ri-view" class="ri-view">${content}</div>`;
  if (readingTab === "themes" && readingInfo.themes) thMount(previousTheme);
  readerRemember();
  if (first) motionIn(root, "flow");
  else if (!readBusy(d.reading)) motionIn($("ri-view"), "flow");
}
function riShow(kind, title, html, wide = false) {
  const el = $("ri-sheet");
  const isNew = el.hidden || el.dataset.closing === "1",
    switching = riSide !== kind;
  if (isNew) riPaneReturn = document.activeElement;
  const returnChat = kind === "source" && (qa.open || (!isNew && el.dataset.fromChat==="1"));
  el.dataset.fromChat=returnChat?"1":"";
  if(qa.open)el.dataset.fromWide=qa.wide?"1":"";
  if(qa.open)qaClose(false);
  if (riSide === "source" && switching) srcRelease();
  riSide = kind;
  qaLabels();
  el.dataset.kind = kind;
  el.className = wide ? "ri-wide" : "";
  el.innerHTML = `<div class="ri-sheet-title"><h2 id="ri-sheet-title">${esc(title)}</h2><div class="ri-side-buttons">${returnChat ? riLink("rv-return-chat", "返回问答") : ""}${ib("rv-close", "关闭侧栏", "close")}</div></div><div class="ri-sheet-body" id="ri-sheet-body">${html}</div>`;
  motionShow(el, true, "drawer");
  if (!isNew && switching) motionIn($("ri-sheet-body"), "flow");
  if (isNew) el.querySelector('button[data-do="rv-close"]').focus({ preventScroll: true });
}
function riClose(immediate = false) {
  const el = $("ri-sheet");
  if (!el) return;
  if (riSide === "source") srcRelease();
  if (!el.hidden && el.contains(document.activeElement) && riPaneReturn?.isConnected && !immediate)
    riPaneReturn.focus({ preventScroll: true });
  riSide = "";
  riPaneReturn = null;
  qaLabels();
  if (immediate) {
    motionShow(el, false, "drawer", true);
    el.innerHTML = "";
  } else
    motionShow(el, false, "drawer", false, () => {
      if (!riSide) el.innerHTML = "";
    });
}
function riChatHead() {
  const kind = riAsk
    ? "clause"
    : selectIds.size === 1 && selectIds.has(readingTarget)
      ? "file"
      : selectIds.size
        ? "set"
        : general
          ? "general"
          : "all";
  const loc = riAsk ? riPartMap.get(riAsk.sid) : null;
  return `<div class="ri-chat-scope" id="ri-chat-header"><div class="ri-tabs">
 ${riTab("rv-ask", "全部外规", null, "all", kind === "all")}
 ${readingTarget ? riTab("rv-ask", "这份文件", null, "file", kind === "file") : ""}
 ${kind === "set" ? riTab("rv-ask", "所选 " + selectIds.size + " 份", null, "selected", true) : kind === "general" ? riTab("rv-ask", "一般咨询", null, "selected", true) : ""}</div>
 ${riAsk ? `<div class="ri-cited"><strong>${esc(loc ? riPath(loc) : "当前条款")}</strong>　${esc(crop(riAsk.quote, 102))}</div>` : ""}</div>`;
}
function riOpenChat(focus = true) {
  if (current !== "external" || !state.externalLocal) return;
  qaOpen(focus);
}
function readerAsk(mode, focus = true) {
  const scope = null;
  const ids =
    mode === "set" ? [...libPicked] : mode === "all" ? [] : readingTarget ? [readingTarget] : [];
  if (
    JSON.stringify(scope) !== JSON.stringify(riAsk) ||
    ids.join(",") !== [...selectIds].join(",") ||
    general
  ) {
    clearThread();
    general = false;
    if (!query.trim()) query = "";
  }
  riAsk = scope;
  selectIds = new Set(ids);
  riOpenChat(focus);
}
async function riImpact() {
  const ref = readingTarget,
    v = await api("external-impact", { id: ref });
  if (ref !== readingTarget) return;
  const catalog = readingInfo.themes?.groups || [];
  const areas = v.areas.map((area) => {
    const ids = new Set(area.items.map(t => t.id));
    return {...area, clauses:catalog.filter(g => g.ids.some(id => ids.has(id)))};
  }).filter(a => a.clauses.length);
  const link = (
    r,
    internal,
  ) => `<div class="ri-related"><div class="ri-caption">${esc(r.kind)}</div>${riLink(internal ? "material" : "rd-open", r.title, r.id)}
 <p>${esc(r.reason)}</p>${r.excerpt ? `<details><summary>${esc(r.loc || "引用位置")}</summary><p>${esc(r.excerpt)}</p></details>` : ""}</div>`;
  riShow(
    "impact",
    "业务影响与关联文件",
    `<p class="ri-secondary">基于现有解读和已收录资料。相同业务标签仅作为核查线索。</p>
 <h3>涉及主体（${areas.length}）</h3>${areas.map((a) => `<details class="ri-more"><summary>${esc(a.name)} · ${a.clauses.length} 条</summary>${a.clauses.map((g) => `<div>${riLink("rv-impact-item", g.code + "　" + g.title, g.ids[0])}</div>`).join("")}</details>`).join("")}
 ${v.studies?.length ? `<details class="ri-more"><summary>本文件的其他分析（${v.studies.length}）</summary>${libRelated(v.studies)}</details>` : ""}
 <h3>可能受影响的内规（${v.internal.length}）</h3>${v.internal.map((r) => link(r, true)).join("") || "<p>暂未找到明确引用或同主题内规。</p>"}
 <h3>关联外规（${v.links.length}）</h3>${v.links.map((r) => link(r, false)).join("") || "<p>暂未找到交叉引用或同主题文件。</p>"}`,
  );
}
function readerAction(a, id) {
  if (a.startsWith("rv-th-")) return thAction(a, id);
  switch (a) {
    case "rv-info": {
      riInfo = !riInfo;
      document.querySelector(".ri-meta-button").setAttribute("aria-expanded", String(riInfo));
      motionShow($("ri-details"), riInfo, "height");
      return;
    }
    case "rv-ask":
      if (id !== "selected") return readerAsk(id);
      return;
    case "rv-close":
      return riClose();
    case "rv-return-chat":
      qa.wide=$("ri-sheet").dataset.fromWide==="1";
      return qaOpen();
    case "rv-impact":
      return riImpact();
    case "rv-impact-item":
      riClose();
      return readerPick(id);
  }
}
document.addEventListener("keydown", (e) => {
  if (dlg.open || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return;
  if (e.key === "Escape") {
    if ($("lib-menu") && !$("lib-menu").hidden) {
      libSetMenu(false);
      $("lib-menu").previousElementSibling.focus();
      return;
    }
    if (riSide) {
      riClose();
      e.preventDefault();
    }
    return;
  }
});

// Render the common text structures used in answers. Only verified citations
// get actions. Model HTML, links, filenames and code are always inert text.
function riAnswerBlocks(text, refs){
  const lines=String(text).replace(/\r\n?/g,"\n").split("\n");
  const inline=s=>s.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g).map((part,i)=>
    i%2===0?refs(part):part.startsWith("**")?"<strong>"+refs(part.slice(2,-2))+"</strong>":
    "<code>"+esc(part.slice(1,-1))+"</code>").join("");
  const cells=s=>s.trim().replace(/^\||\|$/g,"").split("|").map(s=>s.trim());
  const row=(values,tag)=>"<tr>"+values.map(v=>"<"+tag+">"+inline(v)+"</"+tag+">").join("")+"</tr>";
  const out=[];
  let group=null;
  const closeList=()=>{if(group){out.push("</"+group+">");group=null}};
  for(let i=0;i<lines.length;i++){
    const line=lines[i], trim=line.trim();
    const item=/^([-*•+]|\d+[.)、])\s+(.+)$/.exec(trim);
    if(item){
      const type=/^\d/.test(item[1])?"ol":"ul";
      if(group!==type){
        closeList();group=type;
        out.push(type==="ol"?'<ol start="'+parseInt(item[1],10)+'">':"<ul>");
      }
      out.push("<li>"+inline(item[2])+"</li>");
      continue;
    }
    closeList();
    if(!trim)continue;
    if(trim.startsWith("```")){
      const code=[];
      while(++i<lines.length&&!lines[i].trim().startsWith("```"))code.push(lines[i]);
      out.push("<pre><code>"+esc(code.join("\n"))+"</code></pre>");
    }else if(/^>\s+/.test(trim)){
      const quotes=[trim.slice(1).trim()];
      while(i+1<lines.length&&/^>\s+/.test(lines[i+1].trim()))quotes.push(lines[++i].trim().slice(1).trim());
      out.push("<blockquote>"+quotes.map(inline).join("<br>")+"</blockquote>");
    }else if(/^#{1,6}\s+/.test(trim)){
      out.push("<h4>"+inline(trim.replace(/^#{1,6}\s+/,""))+"</h4>");
    }else if(trim.includes("|")&&lines[i+1]?.includes("|")&&cells(lines[i+1]).every(v=>/^:?-{2,}:?$/.test(v))){
      const head=cells(trim);
      const body=[];
      i++;
      while(i+1<lines.length&&lines[i+1].includes("|"))body.push(row(cells(lines[++i]),"td"));
      out.push('<div class="qa-table" tabindex="0"><table><thead>'+row(head,"th")+"</thead><tbody>"+body.join("")+"</tbody></table></div>");
    }else{
      out.push("<p>"+inline(line)+"</p>");
    }
  }
  closeList();
  return '<div class="qa-rich">'+out.join("")+"</div>";
}

function riRenderMessage(a) {
  const linked = new Set();
  const refsIn = text => text.split(/(\[S\d+\]|【S\d+】)/g)
    .map((v) => {
      if (!/^(?:\[S\d+\]|【S\d+】)$/.test(v)) return esc(v);
      const i = a.citations.findIndex((c) => c.eid === v.slice(1, -1));
      if (i < 0) return "";
      linked.add(i);
      return riLink("source", "[" + String(i + 1) + "]", a.id + "/" + i, "ri-inline-ref");
    })
    .join("");
  const raw=a.model==="本机全文核对"?qaCopyBody(a):String(a.answer || "");
  const html=a.mode==="ai"||a.taskView ? riAnswerBlocks(raw,refsIn) : `<div class="paragraphs">${refsIn(raw)}</div>`;
  const refs = a.citations
    .map((r, i) =>
      linked.has(i) || fileBy(r.ref)?.module !== "external"
        ? ""
        : riLink("source", (a.model==="本机全文核对"?"查看原文":"依据 " + (i + 1)) + " · " + crop(r.loc, 30), a.id + "/" + i),
    )
    .filter(Boolean);
  return `${html}${refs.length ? `<div class="ri-inline-refs">${refs.join("")}</div>` : ""}`;
}
