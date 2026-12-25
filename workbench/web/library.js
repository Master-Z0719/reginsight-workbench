"use strict";
// 外规中心的选择与问答范围独立。翻页、切换状态和返回清单都不改已入库文件。
const libPicked = new Set(),
  libExpanded = new Set(),
  libPageSize = 15;
let libScroll = 0,
  libDiff = null,
  libDiffCurrent = "",
  libComparison = 0;
const riLink = (action, label, key = "", custom = "") =>
  button(action, label, "", "link ri-link " + custom, key);
const riHead = (title, content, actions = "") =>
  `<header class="ri-head"><div><h1>${esc(title)}</h1>${content}</div><div class="ri-actions">${actions}</div></header>`;
const riTab = (action, label, value, id, selected) =>
  `<button type="button" ${attr(action, id)} aria-pressed="${selected}" class="ri-tab">${esc(label)}${value == null ? "" : `<span>${value}</span>`}</button>`;
const riFileTitle = (d) =>
  d.title.replace(/^(?:外规|监管文件)[—_\-－ ]+/, "").replace(/^《(.+)》$/, "$1");
// 仅用于检索。档案原文和引文校验仍按原字核对。
const riSearchKey = (value) =>
  String(value ?? "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\s【】〔〕\[\]《》()]/gu, "");
const riStatus = (d) => d.effectStatus || "待核实";
const riTone = (s) =>
  ["已覆盖", "已解读", "现行有效", "已复核", "文本覆盖"].includes(s)
    ? "good"
    : ["冲突", "条文冲突", "解读失败", "需修正", "高"].includes(s)
      ? "danger"
      : ["即将生效", "部分覆盖", "待补证", "部分已解读", "已中断", "未见相关条文", "依据不足"].includes(s)
        ? "warn"
        : "";
const riFlag = (s) => `<span class="ri-flag ${riTone(s)}">${esc(s)}</span>`;
const riMetaLabels = {
  title: "外规名称",
  issuer: "发布机构",
  number: "文号",
  date: "发布日期",
  effective: "生效日期",
  until: "失效日期",
  status: "效力标记",
  topic: "业务领域",
  version: "版本名称",
  series: "归档名称",
};
const riListTab = {
  "": ["全部", () => true],
  proof: ["待补证", (d) => d.review?.proof > 0],
  busy: ["解读中", (d) => readBusy(d.reading)],
  idle: ["待解读", (d) => !d.reading],
  retry: ["解读异常", (d) => readRetry(d.reading)],
  soon: ["即将生效", (d) => d.effectStatus === "即将生效"],
  done: ["已解读", (d) => d.reading?.state === "done" && !readBusy(d.reading)],
};
const libWatchIds = () =>
  new Set(
    (state.subscriptions || []).flatMap((r) => [...r.hits, ...(r.alerts || []).map((d) => d.key)]),
  );
const listSelect = (key, label, items) =>
  `<select data-filter="${key}" id="lib-${key}" aria-label="${esc(label)}">${options(items, readFilter[key] || "")}</select>`;
function riCurrentTab() {
  const docs = files("external");
  return Object.entries(riListTab)
    .filter(
      ([key]) =>
        !["retry", "soon"].includes(key) || docs.some(riListTab[key][1]) || key === readFilter.state,
    )
    .map(([key, [name, pred]]) =>
      riTab("rd-filter", name, docs.filter(pred).length, key, readFilter.state === key),
    )
    .join("");
}
function libReset() {
  readFilter = { q: "", org: "", year: "", effect: "", state: "", order: "new" };
  readListPage = 1;
  libScroll = 0;
  libSave();
}
function libSave() {
  try {
    sessionStorage.setItem(
      "ri.catalog." + state.area,
      JSON.stringify({
        filters: readFilter,
        page: readListPage,
        y: libScroll,
        groups: [...libExpanded],
      }),
    );
  } catch {}
}
function libRestore() {
  try {
    const save = JSON.parse(sessionStorage.getItem("ri.catalog." + state.area));
    if (save && Object.hasOwn(riListTab, save.filters?.state)) {
      libExpanded.clear();
      readFilter = { ...readFilter, ...save.filters };
      readListPage = Number(save.page) || 1;
      libScroll = Number(save.y) || 0;
      for (const k of save.groups || []) libExpanded.add(k);
    }
  } catch {}
}
function libFilter(id) {
  if (!Object.hasOwn(riListTab, id)) return;
  readFilter.state = id;
  libScroll = 0;
  readListPage = 1;
  paintReading();
  motionIn($("rd-rows"), "flow");
}
function packYear(d) {
  return d.date?.slice(0, 4) || d.packInfo?.year || "";
}
function archiveLink(url) {
  if (!url || !/^https:\/\/[a-z0-9.-]+\.gov\.cn(?:\/|$)/i.test(url)) return "";
  return `<a class="link" rel="noreferrer noopener" target="_blank" href="${esc(url)}">回查发布原件 ↗</a>`;
}
async function libFromPack(id = "") {
  const old = location.hash;
  const { items } = await api("pack-catalog");
  if (location.hash !== old) return;
  const selected = new Set();
  const list = id ? items.filter((v) => v.key === id) : items;
  if (id && !list.length) {
    await refresh();
    paintReading();
    readNotices();
    finishModal();
    return toast("订阅中的版本已变化，请重新查看文档库。", true);
  }
  if (id && list.length === 1 && !list[0].imported) selected.add(id);
  modal(
    "从示例文档库选择",
    `<p class="ri-secondary">仅查看示例资料，效力待核。选择后导入整份正文及已收录的附件，原资料库保持不变。</p>
 ${id ? "" : `<div class="ri-pack-filter"><input type="search" id="ri-pack-query" aria-label="搜索文档库" placeholder="按标题、文号、机构或业务搜索"><span id="ri-pack-count" class="ri-caption"></span></div>`}
 <div id="ri-pack-list" class="ri-pack-list"></div>
 <div class="rd-disclose">${readDisclosure()}</div>`,
    `<span id="ri-pack-chosen" class="ri-caption" role="status"></span>` +
      button("close", "取消", "", "light") +
      button("lib-get-pack", "导入并解读", "", "primary", "", true),
    "wide ri-pack",
  );
  const el = $("ri-pack-list"),
    btn = dlg.querySelector('[data-do="lib-get-pack"]');
  function picked() {
    $("ri-pack-chosen").textContent = `已选 ${selected.size} 份`;
    btn.disabled = selected.size === 0 || selected.size > 12;
  }
  function draw() {
    const q = riSearchKey(text("ri-pack-query"));
    const rows = list.filter((d) =>
      [d.title, d.issuer, d.number, d.topic, d.summary].some((v) => riSearchKey(v).includes(q)),
    );
    if ($("ri-pack-count")) $("ri-pack-count").textContent = rows.length + " 份";
    el.innerHTML =
      rows
        .map(
          (d) => `<section class="ri-pack-entry">
      <label><input type="checkbox" data-pack="${esc(d.key)}" aria-label="${esc(d.title)}" ${selected.has(d.key) ? "checked" : ""} ${d.imported ? "disabled" : ""}>
        <span><strong>${esc(d.title)}</strong><small>${esc([d.issuer, d.number !== d.title ? d.number : "", d.date || d.year, d.topic].filter(Boolean).join(" · "))}</small></span>
        <span class="ri-caption">${d.imported ? "已收录" : d.count + " 条" + (d.attachments ? " · " + d.attachments + " 个附件" : "")}</span>
      </label>
      <details><summary>${esc(d.sourceNote)} · 版本与出处</summary>
        <p>${esc([d.version, d.signed ? d.signed + " 落款" : "", d.effective ? d.effective + " 生效" : ""].filter(Boolean).join("　"))}</p>
        ${d.summary ? `<p>${esc(d.summary)}</p>` : ""}${d.note ? `<p>${esc(d.note)}</p>` : ""}
        ${archiveLink(d.url)}</details>
    </section>`,
        )
        .join("") || '<p class="ri-secondary">未找到符合条件的版本。</p>';
    picked();
  }
  el.addEventListener("change", (e) => {
    const box = e.target;
    if (!box.dataset.pack) return;
    if (box.checked && selected.size >= 12) {
      box.checked = false;
      return errorMessage(new Error("每次最多选择 12 份。"));
    }
    if (box.checked) selected.add(box.dataset.pack);
    else selected.delete(box.dataset.pack);
    if ($("alert")) $("alert").hidden = true;
    picked();
  });
  $("ri-pack-query")?.addEventListener("input", draw);
  draw();
  btn.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!selected.size || selected.size > 12 || btn.disabled) return;
    btn.disabled = true;
    finishModal();
    startReading({ pack: [...selected] });
  });
}

function libImport() {
  return `<div class="ri-import"><button type="button" class="btn primary" data-do="lib-menu" aria-controls="lib-menu" aria-expanded="false">${icon("plus", 17)}导入外规</button>
 <div id="lib-menu" class="ri-menu" hidden>${button("rd-import", "选择文件", "up", "light")}${button("rd-paste", "粘贴正文", "edit", "light")}
 <span id="ri-pack-menu">${state.packStamp ? button("lib-pack", "从示例文档库选择", "fileSearch", "light") : ""}</span>
 <p>支持 PDF、DOCX、TXT、MD。一次最多 12 份，合计 8 MB。</p><div id="rd-disclose">${readDisclosure()}</div></div></div>`;
}
function libSetMenu(on) {
  const menu = $("lib-menu");
  if (!menu) return;
  const btn = menu.previousElementSibling;
  btn.setAttribute("aria-expanded", String(on));
  motionShow(menu, on, "popup");
}
function libTools() {
  const docs = files("external");
  const list = (k) =>
    Array.from(new Set(docs.map((d) => d[k]).filter(Boolean))).sort((a, b) =>
      a.localeCompare(b, "zh-CN"),
    );
  const years = Array.from(new Set(docs.map(packYear).filter(Boolean)))
    .sort()
    .reverse();
  return `<label class="ri-search">${icon("search", 18)}<input id="lib-search" type="search" data-filter="q" placeholder="搜索名称、文号、机构或业务" aria-label="搜索外规" value="${esc(readFilter.q)}"></label>
 ${listSelect("effect", "法规效力", [["", "全部效力"], "现行有效", "即将生效", "尚未生效", "已失效", "草案", "待核实"])}
 ${listSelect("org", "发布机构", [["", "全部机构"], ...list("issuer")])}
 ${listSelect("year", "发布年份", [["", "发布年份"], ...years])}
 ${listSelect("order", "排序", [
   ["new", "最近导入"],
   ["released", "最新发布"],
   ["effective", "最早生效"],
   ["name", "外规名称"],
 ])}
 ${riLink("rd-reset", "重置")}`;
}
function libGroups() {
  const docs = files("external"),
    q = riSearchKey(readFilter.q),
    pred = riListTab[readFilter.state]?.[1] || (() => true);
  const groups = new Map();
  const collator = new Intl.Collator("zh-CN", { numeric: true });
  for (const d of docs) {
    if (
      !pred(d) ||
      (readFilter.effect && riStatus(d) !== readFilter.effect) ||
      (readFilter.org && d.issuer !== readFilter.org) ||
      (readFilter.year && packYear(d) !== readFilter.year)
    )
      continue;
    if (
      q &&
      ![
        d.title,
        d.issuer,
        d.number,
        d.topic,
        d.filename,
        d.series,
        d.displayVersion,
        ...(d.tags || []),
      ].some((v) => riSearchKey(v).includes(q))
    )
      continue;
    const key = d.seriesKey || d.id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(d);
  }
  const sort = (a, b) =>
    (b.date || "").localeCompare(a.date || "") || b.created.localeCompare(a.created);
  return [...groups.values()]
    .map((g) => g.sort(sort))
    .sort(([a], [b]) => {
      if (readFilter.order === "name") return collator.compare(a.title, b.title);
      if (readFilter.order === "released") return sort(a, b);
      if (readFilter.order === "effective")
        return (a.effective || "9999").localeCompare(b.effective || "9999");
      return b.created.localeCompare(a.created);
    });
}
function libSelect(d) {
  return `<input type="checkbox" class="ri-check" aria-label="选择 ${esc(d.title)}" data-pick="${esc(d.id)}" ${libPicked.has(d.id) ? "checked" : ""}>`;
}
function libOngoing(d) {
  if (auditRunning(d.reading))
    return '<span class="ri-status"><i class="ri-dot"></i>整理原文依据中</span>';
  const r = d.reading || {},
    job = r.themeJob || {},
    theming = job.state === "running" || (r.state === "running" && r.themeTotal),
    auto = !theming && readAuto(r),
    title = theming ? "AI 归纳中" : auto ? "自动补读中" : readTitles[readState(d)] || "待解读",
    passed = Math.max(0, (r.completed || 0) - (r.rejected || 0));
  let detail = "";
  if (theming) {
    const total = job.total || r.themeTotal;
    if (total) detail = `${job.completed ?? r.themeCompleted ?? 0} / ${total} 条`;
  }
  else if (auto) detail = readAutoText(r);
  else if (readActive(r)) detail = r.completed && r.completed === r.count && !r.rejected && r.synthesis && r.state === "running" ? "生成条款目录" : `${r.completed || 0} / ${r.count || 0} 段`;
  else if (r.state === "partial") detail = `${r.rejected || 0} / ${r.count || 0} 段未能解读`;
  else if (r.state === "done") {
    if (d.themeTotal > d.themeCount) detail = `可继续归纳 · ${d.themeCount} / ${d.themeTotal} 条`;
    else detail = d.themeCount ? `条款目录 · ${d.themeCount} 条` : r.obligations ? "待 AI 归纳" : "暂无条款";
  }
  return `<span class="ri-status ${riTone(title)}">${theming || readActive(r) ? '<i class="ri-dot"></i>' : ""}${esc(title)}</span>${detail ? `<small>${esc(detail)}</small>` : ""}
 ${readActive(r) && !theming ? `<progress aria-label="已解读的段落" max="${esc(r.count || 1)}" value="${passed}"></progress>` : ""}`;
}
function libStudies(d) {
  const n = state.studies.filter((r) => r.id !== d.reading?.record && r.refs?.includes(d.id)).length;
  return n ? riLink("lib-studies", `其他分析 ${n} 项 →`, d.id, "ri-other-link") : "";
}
function libRelated(rows) {
  return `<div class="ri-related-result"><p class="ri-secondary">以下数字只统计本文件的要求。不同项目的评估日期、适用范围和内规可能不同，结果分别保留。</p>${
    rows
      .map(
        (r) => `<div class="ri-related">
 <div class="ri-caption">${r.documents > 1 ? "多份外规专项" : "单份外规"} · ${esc(r.day)} 评估 · ${esc(r.role)}</div>
 ${riLink("open-case", r.title + " →", r.id)}
 <p>本文件 ${r.tasks} 项要求 · ${r.compared ? "已对照 " + r.compared + " 项" : "尚未对照"}${r.proof ? " · " + r.proof + " 项待补证" : ""}${r.gaps ? " · " + r.gaps + " 项差异" : ""}</p>
 <small>${r.business && r.business !== r.title && !r.title.startsWith(r.business + " · ") ? esc(r.business) + " · " : ""}更新于 ${fmt(r.updated)}</small></div>`,
      )
      .join("") || "<p>暂时没有其他分析记录。</p>"
  }</div>`;
}
// 摘要按生成时间倒序。旧批次可能只留下“待补证”，不应遮住已有的有效对照。
function riLatestBatch(matches) {
  const all = typeof pmBatches === "function" ? pmBatches() :
    (typeof state !== "undefined" ? state.policies?.batches : null) || [];
  const candidates = all.filter(b => !b.outdated && matches(b));
  return candidates.find(b => b.textOnly ? b.textCompared > 0 : b.total > b.pending) || candidates[0];
}
function libProof(d) {
  const batch = riLatestBatch(b => b.external === d.id);
  if (batch?.textOnly) {
    const label = batch.textCompared ? "文本差异 " + batch.textGaps + " 项" : "文本依据不足";
    return riLink("pm-view", label, batch.id) +
      `<small>文本对照 ${batch.textCompared} / ${batch.total} 条 · 现行版本待补证</small>`;
  }
  if(batch) return riLink("pm-view", (batch.gaps ? batch.gaps+" 项差距　" : "") +
    (batch.pending ? batch.pending+" 项待补证" : "查看匹配"),batch.id) +
    `<small>已对照 ${batch.total} 条监管重点</small>`;
  const v = d.review;
  const related = libStudies(d);
  if (!v?.compared)
    return '<span class="ri-secondary">' + (related ? "单份未对标" : "未对标") + "</span>" + related;
  return `${v.proof ? riLink("lib-proof", v.proof + " 项待补证", d.id, "ri-warn") : ""}${v.gaps ? riLink("lib-gaps", v.gaps + " 项差异", d.id, "ri-warn") : ""}<small>已对照 ${v.compared} 项</small>${related}`;
}
function libRow(d, total = 0, old = false) {
  const r = d.reading,
    ready = readReady(d),
    group = files("external").filter((x) => x.seriesKey === d.seriesKey);
  const status = riStatus(d);
  const version = old
    ? `<span class="ri-caption">${esc(d.displayVersion || d.date || "旧版")} · </span>`
    : "";
  const links =
    group.length > 1 && !old
      ? `<div class="ri-subline">${total > 1 ? riLink("lib-expand", libExpanded.has(d.id) ? "收起版本 ↑" : `展开 ${total} 版 ↓`, d.id) : ""}${riLink("lib-versions", "版本对比", d.id)}</div>`
      : "";
  const manage = `<div class="ri-table-links">${readBusy(r) ? "" : riLink("lib-edit", "编辑", d.id)}${riLink("material", "资料", d.id)}</div>`;
  return `<tr class="${old ? "ri-old" : ""} ${libPicked.has(d.id) ? "ri-chosen" : ""}">
 <td>${libSelect(d)}</td><td class="ri-filename"><button type="button" class="ri-title" ${attr("rd-open", d.id)}>${version}${esc(riFileTitle(d))}</button>
 <small>${esc([d.number, d.issuer || "机构待核实"].filter(Boolean).join(" · "))}</small>${links}</td>
 <td data-caption="生效日期">${esc(d.effective || "待核实")}${d.daysUntil > 0 && d.daysUntil <= 30 ? `<small class="ri-warn">还有 ${d.daysUntil} 天</small>` : ""}</td>
 <td data-caption="法规效力">${riFlag(status)}${d.status === "待核实" && d.daysUntil ? "<small>版本待核实</small>" : ""}</td>
 <td data-caption="解读进度" class="ri-interpret">${libOngoing(d)}</td>
 <td data-caption="制度对照">${libProof(d)}</td>
 <td class="ri-last">${ready || readActive(r) ? riLink("rd-open", ready ? "查看解读" : "查看进度", d.id, "ri-strong") : ""}
 ${!r || readRetry(r) ? riLink("rd-start", !r ? "开始解读" : r.preview || r.completed ? "继续解读" : "重试解读", d.id, "ri-strong") : ""}
 ${readActive(r) && r.state !== "stopping" ? riLink("rd-stop", "停止", d.id) : ""}${manage}</td></tr>`;
}
let libVisible = [];
function libRows() {
  const groups = libGroups(),
    pages = Math.ceil(groups.length / libPageSize);
  readListPage = Math.min(Math.max(readListPage, 1), pages || 1);
  const currentPage = groups.slice((readListPage - 1) * libPageSize, readListPage * libPageSize);
  libVisible = currentPage.flatMap((g) => (libExpanded.has(g[0].id) ? g : [g[0]]));
  if (!groups.length)
    return files("external").length
      ? empty(
          "search",
          "没有符合条件的外规",
          "可修改关键词或清除筛选条件。",
          riLink("rd-reset", "清除筛选"),
        )
      : empty(
          "fileSearch",
          "还没有外规",
          "从右上角导入一份监管文件，工作台会自动生成条款目录，完成后在这里查看。",
        );
  return `<div class="ri-tablewrap"><table class="ri-table"><colgroup><col class="ri-box-col"><col class="ri-name-col"><col class="ri-date-col"><col class="ri-force-col"><col class="ri-process-col"><col class="ri-proof-col"><col class="ri-operation-col"></colgroup>
 <thead><tr><th><input type="checkbox" class="ri-check" id="lib-all" aria-label="选择本页可见外规"></th><th>外规名称 / 文号</th><th>生效日期</th><th>法规效力</th><th>解读进度</th><th>制度对照</th><th class="ri-last">操作</th></tr></thead>
 <tbody>${currentPage
   .map(
     (g) =>
       libRow(g[0], g.length) +
       (libExpanded.has(g[0].id)
         ? g
             .slice(1)
             .map((d) => libRow(d, 0, true))
             .join("")
         : ""),
   )
   .join("")}</tbody></table></div>
 <div class="ri-between ri-foot"><span>共 ${groups.reduce((n, g) => n + g.length, 0)} 份外规${groups.some((g) => g.length > 1) ? `，按 ${groups.length} 组显示` : ""}</span>
 ${pages > 1 ? `<div class="toolbar">${button("rd-page", "上一页", "back", "light", readListPage - 1, readListPage === 1)}${readListPage} / ${pages}${button("rd-page", "下一页", "next", "light", readListPage + 1, readListPage === pages)}</div>` : ""}</div>`;
}
function libBatchBar() {
  const ids = [...libPicked].filter((id) => fileBy(id));
  libPicked.clear();
  ids.forEach((id) => libPicked.add(id));
  const all = $("lib-all");
  if (all) {
    const count = libVisible.filter((d) => libPicked.has(d.id)).length;
    all.checked = !!count && count === libVisible.length;
    all.indeterminate = count > 0 && !all.checked;
  }
  const bar = $("ri-batch");
  if (!bar) return;
  if (!ids.length) {
    motionShow(bar, false, "height");
    return;
  }
  const retry = ids.filter((k) => !fileBy(k).reading || readRetry(fileBy(k).reading)).length;
  bar.innerHTML = `<div>已选 <b>${ids.length}</b> 份 ${riLink("lib-clear", "清除选择")}</div><div class="toolbar">${riLink("lib-batch-ask", "问所选外规")}${retry ? riLink("lib-batch-read", "批量解读（" + retry + "）") : ""}${riLink("lib-export", "批量导出")}${riLink("lib-initiative", "加入专项分析")}</div>`;
  motionShow(bar, true, "height");
}
function readHub() {
  if (readingTarget)
    return `<div class="ri-desk ri-reader" id="rd-detail"><div class="ri-loading" role="status">正在打开外规…</div></div>`;
  return `<div class="ri-desk ri-library">${riHead("外规中心", "", `${button("analyse", "按业务找外规", "fileSearch", "light")}${libImport()}`)}
 <div class="ri-bar"><div id="rd-facts" class="ri-tabs" aria-label="按状态筛选">${riCurrentTab()}</div><div class="ri-side-actions"><span id="lib-watch-slot"></span>${button("rv-ask", "问全部外规", "chat", "link ri-link", "all")}</div></div>
 <div class="ri-tools" id="rd-controls">${libTools()}</div>
 <div id="rd-upload" aria-live="polite"></div><div id="ri-batch" hidden></div><div id="rd-rows"></div></div>`;
}
function paintReading(filters = false) {
  if (!$("rd-rows")) return;
  const bar = $("rd-facts"),
    tmp = document.createElement("template");
  tmp.innerHTML = riCurrentTab();
  const nodes = Array.from(tmp.content.children);
  if (
    bar.children.length === nodes.length &&
    nodes.every((node, i) => bar.children[i].dataset.id === node.dataset.id)
  ) {
    nodes.forEach((node, i) => {
      const prev = bar.children[i];
      prev.setAttribute("aria-pressed", node.getAttribute("aria-pressed"));
      const count = prev.querySelector("span"),
        value = node.querySelector("span").textContent;
      if (count.textContent !== value) {
        count.textContent = value;
        motionIn(count, "fade");
      }
    });
  } else {
    bar.replaceChildren(tmp.content);
  }
  if (filters) $("rd-controls").innerHTML = libTools();
  $("lib-watch-slot").innerHTML = riLink(
    "lib-watch",
    "订阅提醒" + (libWatchIds().size ? " " + libWatchIds().size : ""),
  );
  $("rd-rows").innerHTML = libRows();
  $("rd-disclose").innerHTML = readDisclosure();
  const where = $("ri-pack-menu");
  if (where && !!where.childElementCount !== !!state.packStamp)
    where.innerHTML = state.packStamp
      ? button("lib-pack", "从示例文档库选择", "fileSearch", "light")
      : "";
  $("rd-upload").textContent = readUpload
    ? `正在导入 ${readUpload} 份文件，请等到显示已接收再关闭网页。`
    : "";
  libBatchBar();
  libSave();
}
function wireRead() {
  if (current !== "external" || !state.externalLocal) return;
  if (readingTarget) {
    getReading(readingTarget, true).catch(errorMessage);
    return;
  }
  libRestore();
  paintReading(true);
  libBindDrop();
  requestAnimationFrame(() => {
    if ($("rd-rows")) window.scrollTo({ top: libScroll, behavior: "instant" });
  });
}
function libHandleFilter(el) {
  readFilter[el.dataset.filter] = el.value;
  readListPage = 1;
  paintReading();
}
document.addEventListener("input", (e) => {
  if (e.target.id === "lib-search" && !e.isComposing) libHandleFilter(e.target);
});
document.addEventListener("compositionend", (e) => {
  if (e.target.id === "lib-search") libHandleFilter(e.target);
});
document.addEventListener("change", (e) => {
  const x = e.target;
  if (x.matches("#rd-controls select[data-filter]")) return libHandleFilter(x);
  if (x.matches("#diff-a,#diff-b")) return libCompare().catch(errorMessage);
  if (x.id === "lib-all" || x.matches("input[data-pick]")) {
    const keys = x.id === "lib-all" ? libVisible.map((d) => d.id) : [x.dataset.pick];
    keys.forEach((k) => (x.checked ? libPicked.add(k) : libPicked.delete(k)));
    document.querySelectorAll("input[data-pick]").forEach((y) => {
      y.checked = libPicked.has(y.dataset.pick);
      y.closest("tr").classList.toggle("ri-chosen", y.checked);
    });
    libBatchBar();
  }
});
document.addEventListener(
  "click",
  (e) => {
    if ($("lib-menu") && !$("lib-menu").hidden && !e.target.closest('[data-do="lib-menu"]'))
      libSetMenu(false);
  },
  true,
);
window.addEventListener("pagehide", () => {
  if ($("rd-rows")) {
    libScroll = scrollY;
    libSave();
  }
  readerRemember();
});

function libEdit(id) {
  const d = fileBy(id);
  requireValue(d && !readBusy(d.reading), "解读结束后可以编辑文件信息。");
  const form = `<div data-edit="meta" data-rev="${d.metaRev}" class="ri-form">
 <div class="ri-full">${field("md-title", "外规名称", d.title, "", 160)}</div>
 ${field("md-issuer", "发布机构", d.issuer, "", 130)}${field("md-number", "完整文号", d.number, "", 120)}
 ${field("md-date", "发布日期", d.date, "", 10, "date")}${field("md-effective", "生效日期", d.effective, "", 10, "date")}
 ${field("md-until", "失效日期", d.until, "", 10, "date")}${select("md-status", "核实后的效力", ["待核实", "现行", "草案", "已失效"], d.status)}
 ${field("md-topic", "业务领域", d.topic, "", 100)}${field("md-version", "版本名称", uiEdition(d.version, d.displayVersion), "如 2026 年修订版", 50)}
 <div class="ri-full">${field("md-series", "归档名称（选填）", d.series, "名称或机构有变动时，给各版本填相同的归档名称", 160)}</div></div>
 <p class="ri-secondary">仅修改目录信息，历史解读与对标仍保留分析时的版本。请按正式文件核对效力。</p>`;
  modal(
    "编辑文件信息",
    form,
    button("close", "取消", "", "light") + button("lib-save", "保存信息", "", "primary", id),
    "wide",
  );
}
async function libSaveMeta(id) {
  const fields = Object.fromEntries(Object.keys(riMetaLabels).map((k) => [k, text("md-" + k)]));
  const doc = fileBy(id);
  if (doc && fields.version === uiEdition(doc.version, doc.displayVersion)) delete fields.version;
  await api("update-external", {
    id,
    rev: Number(dlg.querySelector("[data-edit]").dataset.rev),
    fields,
  });
  finishModal();
  await refresh();
  readNotices();
  if ($("rd-rows")) {
    if (readFilter.org && !files("external").some((d) => d.issuer === readFilter.org))
      readFilter.org = "";
    if (readFilter.year && !files("external").some((d) => d.date?.startsWith(readFilter.year)))
      readFilter.year = "";
    paintReading(true);
  }
  if (readingTarget === id) await getReading(id);
  toast("文件信息已更新，原件保持不变。");
}
function libVersions(id) {
  const d = fileBy(id);
  const list = files("external")
    .filter((x) => x.seriesKey === d.seriesKey)
    .sort((a, b) => (a.date || "").localeCompare(b.date || "") || a.created.localeCompare(b.created));
  requireValue(list.length > 1, "同一法规下还没有其他版本。编辑文件信息时可填写相同归档名称。");
  const data = list.map((r, i) => [
    r.id,
    `${i + 1}. ${r.displayVersion || r.version}　${r.date || "发布日待核实"}　${riFileTitle(r)}`,
  ]);
  modal(
    "新旧版本对比",
    `<div class="ri-form">${select("diff-a", "旧版本", data, list.at(-2).id)}${select("diff-b", "新版本", data, list.at(-1).id)}</div>
 <div id="ri-diff"></div>`,
    button("close", "关闭", "", "light") + button("lib-diff", "比较所选版本", "split", "primary"),
    "wide ri-diff-modal",
  );
  return libCompare();
}
async function libCompare() {
  const box = $("ri-diff"),
    before = text("diff-a"),
    after = text("diff-b"),
    seq = ++libComparison;
  if (!box) return;
  if ($("alert")) $("alert").hidden = true;
  box.innerHTML =
    before === after
      ? '<p class="ri-warning">请选两个不同的版本。</p>'
      : '<p class="ri-secondary" role="status">正在核对条文…</p>';
  const compare = dlg.querySelector('[data-do="lib-diff"]');
  if (compare) compare.disabled = before === after;
  if (before === after) return;
  try {
    const result = await api("version-compare", { before, after });
    if (seq !== libComparison || !box.isConnected) return;
    libDiff = result;
    libDiffCurrent = "";
    libPaintDiff();
  } catch (e) {
    if (seq === libComparison && box.isConnected) {
      box.replaceChildren();
      throw e;
    }
  }
}
function libPaintDiff() {
  const v = libDiff;
  const fieldValue = (key, v) => esc(key === "version" && v ? uiEdition(v) : v || "—");
  const fields = Object.entries(v.metadata)
    .map(
      ([key, [a, b]]) =>
        `<tr><td>${riMetaLabels[key] || esc(key)}</td><td>${fieldValue(key, a)}</td><td>${fieldValue(key, b)}</td></tr>`,
    )
    .join("");
  const side = (r, i) =>
    r.spans.length
      ? r.spans
          .map((pair) =>
            !pair[i] ? "" : pair[0] === "equal" ? esc(pair[i]) : `<mark>${esc(pair[i])}</mark>`,
          )
          .join("")
      : esc((i === 1 ? r.before : r.after)?.text || "—");
  const rows = v.rows.filter((r) => (libDiffCurrent ? r.state === libDiffCurrent : r.state !== "未变"));
  $("ri-diff").innerHTML =
    `<p class="ri-secondary">按条号比较原文。条号调整、附件与排版变化请对照原件。</p>
 ${fields ? `<details><summary>文件信息有 ${Object.keys(v.metadata).length} 处变化</summary><table class="ri-diff-table"><thead><tr><th>字段</th><th>旧版本</th><th>新版本</th></tr></thead><tbody>${fields}</tbody></table></details>` : ""}
 <div class="ri-tabs">${["", "新增", "修订", "删除", "未变"].map((k) => riTab("lib-diff-filter", k || "全部变化", k ? v.summary[k] || 0 : v.rows.filter((v) => v.state !== "未变").length, k, libDiffCurrent === k)).join("")}</div>
 ${
   rows
     .map(
       (r) => `<article class="ri-diff-line"><h3>${esc(r.label)}　${riFlag(r.state)}</h3>
 <div class="ri-split-pair"><div><small>旧版 · ${esc(r.before?.loc || "无对应条文")}</small><p>${side(r, 1)}</p></div><div><small>新版 · ${esc(r.after?.loc || "无对应条文")}</small><p>${side(r, 2)}</p></div></div></article>`,
     )
     .join("") || '<p class="ri-secondary">此分类没有条文。</p>'
 }`;
  motionIn($("ri-diff"), "flow");
}
function libWatches() {
  const rows = state.subscriptions || [];
  modal(
    "外规订阅提醒",
    `<p class="ri-secondary">监测当前工作区外规中心新导入或校正的文件。正式 RegWiki 尚未连接。两项都填时，文件须同时满足两个条件。</p>
 <div class="ri-form">${field("sub-org", "发布机构", "", "机构名称关键词", 130)}${field("sub-topic", "业务关键词", "", "搜索标题或业务领域", 80)}</div>
 ${state.packStamp ? '<label class="ri-from-feed"><input type="checkbox" id="sub-pack">同时跟踪示例文档库样本，更新时提醒我选择导入</label>' : ""}
 ${state.packIssue ? `<p class="ri-warn">${esc(state.packIssue)}</p>` : ""}
 <div class="ri-block">${rows
   .map(
     (
       r,
     ) => `<div class="ri-watch"><div class="ri-between"><h3>${esc([r.issuer, r.topic].filter(Boolean).join(" · "))}</h3>${riLink("lib-unsubscribe", "取消订阅", r.id)}</div>
 ${r.includePack ? "<small>外规中心与示例文档库</small>" : ""}
 ${r.hits.map((id) => riLink("rd-open", fileBy(id)?.title || "查看外规", id)).join("")}
 ${(r.alerts || []).map((d) => riLink("lib-pack", "待导入 · " + d.title + " · " + d.version, d.key)).join("")}
 ${r.hits.length || r.alerts?.length ? riLink("lib-seen", "全部标为已读", r.id) : '<span class="ri-secondary">暂无未读更新</span>'}</div>`,
   )
   .join("")}</div>`,
    button("close", "关闭", "", "light") + button("lib-subscribe", "添加订阅", "plus", "primary"),
  );
  dlg.querySelector("#sub-org").dataset.revision = String(state.watchRev || 0);
}
async function libSaveWatch(op, id) {
  const r = state.subscriptions?.find((r) => r.id === id);
  const field = $("sub-org");
  if (!field) return;
  const rev = Number(field.dataset.revision);
  const data = {
    op,
    id,
    hits: r?.hits,
    alertKeys: r?.alerts?.map((x) => x.key),
    includePack: !!$("sub-pack")?.checked,
    rev,
    issuer: text("sub-org"),
    topic: text("sub-topic"),
  };
  await api("watch-external", data);
  await refresh();
  paintReading();
  readNotices();
  if (field.isConnected) libWatches();
}
function libStudy() {
  const docs = [...libPicked].map(fileBy);
  requireValue(docs.length <= 20, "每次专项分析最多纳入 20 份外规。");
  requireValue(
    docs.every((d) => d.reading?.state === "done"),
    "请先完成勾选外规的解读，再加入专项分析。",
  );
  requireValue(
    new Set(docs.map((d) => d.seriesKey)).size === docs.length,
    "同一法规请只选一个版本。新旧版本可单独对比。",
  );
  const topics = [...new Set(docs.map((d) => d.topic).filter(Boolean))];
  const roles = [...new Set(docs.map((d) => d.reading.role).filter(Boolean))];
  modal(
    "加入专项分析",
    `<p>合并 ${docs.length} 份外规的现有解读，保留各自的原文位置。专项需重新核实适用性和内规对应关系。</p>
 ${field("lib-topic", "业务主题", (topics[0] || riFileTitle(docs[0])).slice(0, 60), "例如，关联交易", 60)}
 ${field("lib-role", "适用主体", (roles[0] || "").slice(0, 100), "例如，商业银行", 100)}
 ${field("lib-day", "评估日期", state.today, "", 10, "date")}
 ${select("lib-project", "所属项目", [["", "自动新建专项"], ...state.projects.map((p) => [p.id, p.title])], "")}<details><summary>查看所选外规</summary>${docs.map((d) => `<p>${esc(d.title)}</p>`).join("")}</details>`,
    button("close", "取消", "", "light") + button("lib-combine", "合并并查看", "", "primary"),
  );
}
async function libCombine() {
  const c = await api("external-initiative", {
    ids: [...libPicked],
    role: text("lib-role"),
    topic: text("lib-topic"),
    day: text("lib-day"),
    initiative: text("lib-project"),
  });
  finishModal();
  libPicked.clear();
  await refresh();
  analysisLink({ record: c.id, step: 2 });
}
function libExport(ids) {
  requireValue(ids.length && ids.length <= 100, "一次可导出 1 至 100 份外规。");
  return api("export-external", { ids }, true);
}
function libQueueBatch(ids) {
  if (!state.model.configured) return startReading({ ids });
  if (ids.some((k) => fileBy(k).reading?.model && fileBy(k).reading.model !== state.model.model))
    return modal(
      "更换模型后继续",
      block("部分文件的模型已变更，这些文件会重新解读。其余文件从已保存的位置继续。"),
      button("close", "取消", "", "light") +
        button("lib-batch-confirm", "继续解读", "", "primary", ids.join("/")),
    );
  return startReading({ ids });
}
async function libAction(a, id) {
  switch (a) {
    case "lib-menu":
      return libSetMenu($("lib-menu").hidden || $("lib-menu").dataset.closing === "1");
    case "lib-clear":
      libPicked.clear();
      return paintReading();
    case "lib-proof":
    case "lib-gaps":
      riJump = { id, focus: a === "lib-proof" ? "proof" : "gap", tab: "themes" };
      return route("external", "read", id);
    case "lib-studies": {
      const page = location.hash;
      const v = await api("external-impact", { id });
      if (page !== location.hash) return;
      if (readingTarget === id && $("ri-sheet"))
        return riShow("related", "本文件的其他分析", libRelated(v.studies));
      return modal(
        "本文件的其他分析",
        `<h3>${esc(riFileTitle(fileBy(id)))}</h3>${libRelated(v.studies)}`,
      );
    }
    case "lib-batch-ask":
      return readerAsk("set");
    case "lib-batch-read": {
      const ids = [...libPicked].filter((k) => !fileBy(k).reading || readRetry(fileBy(k).reading));
      requireValue(
        ids.length && ids.length <= 12,
        "一次可解读 1 至 12 份未完成文件。已完成的外规会自动跳过。",
      );
      return libQueueBatch(ids);
    }
    case "lib-batch-confirm":
      finishModal();
      return startReading({ ids: id.split("/") });
    case "lib-export":
      return libExport([...libPicked]);
    case "lib-edit":
      return libEdit(id);
    case "lib-save":
      return libSaveMeta(id);
    case "lib-expand":
      if (libExpanded.has(id)) libExpanded.delete(id);
      else libExpanded.add(id);
      paintReading();
      return;
    case "lib-versions":
      return libVersions(id);
    case "lib-diff":
      return libCompare();
    case "lib-diff-filter":
      libDiffCurrent = id;
      return libPaintDiff();
    case "lib-pack":
      return libFromPack(id);
    case "lib-watch":
      return libWatches();
    case "lib-subscribe":
      return libSaveWatch("subscribe", id);
    case "lib-unsubscribe":
      return libSaveWatch("delete", id);
    case "lib-seen":
      return libSaveWatch("read", id);
    case "lib-initiative":
      return libStudy();
    case "lib-combine":
      return libCombine();
  }
}

// 从资源管理器拖入时只允许投放在清单上，不拦截文本选择或其他中心的上传。
function libBindDrop() {
  const area = document.querySelector(".ri-library");
  if (!area) return;
  const drop = document.createElement("div");
  drop.className = "ri-drop";
  drop.hidden = true;
  drop.innerHTML = `<div>${icon("up", 29)}<h2>松开鼠标，导入外规</h2><p>文字版 PDF、Word（.docx）、TXT、MD　·　最多 12 份，合计 8 MB</p><p id="lib-drop-hint"></p></div>`;
  // 固定在主区域，随页面切换一同卸载。
  $("main").append(drop);
  const hide = () => motionShow(drop, false, "fade");
  let depth = 0;
  area.ondragenter = (e) => {
    if (!e.dataTransfer.types.includes("Files") || dlg.open || riSide) return;
    depth++;
    e.preventDefault();
    $("lib-drop-hint").innerHTML = readDisclosure();
    motionShow(drop, true, "fade");
  };
  area.ondragover = (e) => {
    if (!e.dataTransfer.types.includes("Files")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = readUpload || dlg.open || riSide ? "none" : "copy";
  };
  area.ondragleave = () => {
    depth = Math.max(0, depth - 1);
    if (!depth) hide();
  };
  area.ondrop = (e) => {
    e.preventDefault();
    depth = 0;
    hide();
    if (readUpload || dlg.open || riSide) return;
    if (e.dataTransfer.files.length) chooseReading(e.dataTransfer.files);
  };
}
for (const k of ["dragover", "drop"])
  document.addEventListener(k, (e) => {
    if ($("rd-rows") && e.dataTransfer?.types.includes("Files") && !e.defaultPrevented)
      e.preventDefault();
  });
