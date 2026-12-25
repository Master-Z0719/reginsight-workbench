"use strict";
let qcMode = "missing",
  qcKey = "",
  qcLast = "",
  qcReviewer = "",
  qcSaving = false,
  proofSeq = 0,
  proofCache = null;
let qcDraft = null;
const qcNames = {
  missing: "疑似漏项",
  notes: "复核提示",
  review: "待复核",
  proof: "待补证",
  gaps: "已识别差异",
  all: "全部原文",
};
function qcReset() {
  qcMode = "missing";
  qcKey = "";
  qcLast = "";
  qcDraft = null;
  proofCache = null;
  proofSeq++;
}
function qcStart(mode, key = "") {
  qcMode = Object.hasOwn(qcNames, mode) ? mode : "review";
  qcKey = key;
  qcLast = "";
}
function qcOpen(mode, sid = "") {
  qcStart(mode);
  if (sid) qcKey = qcRows(mode).find((x) => x.g.sid === sid)?.key || "";
  readerTab("review");
}
function qcPending(g) {
  return (
    !!(
      g.items.length ||
      g.decision ||
      Object.keys(g.decisions || {}).length ||
      g.audit?.notes?.length ||
      ["未处理", "待确认", "失败", "适用"].includes(g.status)
    ) && !(g.decision === "confirmed" && !g.audit?.open)
  );
}
function qcRows(mode = qcMode) {
  const rows = [];
  for (const g of readingInfo?.coverage || []) {
    const p = riPartMap.get(g.sid);
    if (!p) continue;
    if (mode === "missing") {
      for (const v of g.audit?.lost || [])
        rows.push({ p, g, v, key: g.sid + "/" + v.key, later: g.decisions?.[v.key]?.kind === "later" });
    } else if (["proof", "gaps"].includes(mode)) {
      for (const t of g.items) {
        const m = riMatchMap.get(t.id);
        if (m && (mode === "proof" ? m.status === "待补证" : ["部分覆盖", "冲突"].includes(m.status)))
          rows.push({ p, g, t, m, key: t.id });
      }
    } else if (
      mode === "all" ||
      (mode === "notes" && g.audit?.open) ||
      (mode === "review" && qcPending(g))
    )
      rows.push({ p, g, key: g.sid });
  }
  return rows.sort((a, b) => Number(!!a.later) - Number(!!b.later));
}
function qcFocus() {
  const rows = qcRows();
  return rows.find((r) => r.key === qcKey) || rows[0];
}
const qcUndo = () => (readingInfo?.undoAvailable ? riLink("qc-undo", "撤销上一步") : "");
function qcPanel() {
  const rows = qcRows(),
    v = readingInfo.review;
  const tabs = Object.keys(qcNames)
    .map((k) => riTab("qc-open", qcNames[k], qcRows(k).length, k, qcMode === k))
    .join("");
  const row = rows.find((r) => r.key === qcKey) || rows[0],
    at = rows.indexOf(row);
  qcKey = row?.key || "";
  readerRemember();
  const content = row ? qcItem(row, at, rows) : qcFinish();
  return `<div class="ri-review"><div class="ri-between ri-checkhead"><span>人工复核　已完成 <strong>${v.checked} / ${v.total}</strong> 段</span>
 <div class="ri-actions">${qcUndo()}${riLink("qc-log", "查看记录")}</div></div>
 <div class="ri-tabs ri-review-tabs">${tabs}</div>
 <div class="ri-review-work" aria-live="polite">${qcLast ? `<p class="ri-success">${icon("tick", 16)}${esc(qcLast)}</p>` : ""}${content}</div></div>`;
}
function qcFinish() {
  const v = readingInfo.review;
  const action = v.missing
    ? button("qc-open", "继续核对漏项", "", "primary", "missing")
    : v.remaining
      ? button("qc-open", "继续复核原文", "", "primary", "review")
      : v.proof
        ? button("qc-open", "查看待补证", "", "primary", "proof")
        : button("rd-tab", "返回条款目录", "", "primary", "themes");
  return `<div class="ri-qc-empty"><h2>${qcMode === "missing" ? "当前没有待核对的漏项" : "此分类没有剩余条目"}</h2><p>已复核 ${v.checked} / ${v.total} 段，另有 ${v.proof} 项待补证。请结合原文确认适用范围。</p>
 <div class="ri-actions">${action}${qcUndo()}</div></div>`;
}
function qcItem(row, at, rows) {
  const { p, g, v, t, m } = row;
  const label = v ? "处" : t ? "项" : "段";
  const statement = v ? "核对候选要求" : t?.task || p.path + " · " + g.status;
  const quote = v?.quote || t?.quote || g.audit?.notes?.find((x) => x.evidence)?.evidence;
  const flags = g.audit?.notes || [];
  const links = `<div class="ri-between ri-checkline"><span>${esc(riLoc(p))}${row.later ? " · 已标为稍后核对" : ""}</span>
 <div class="ri-actions">${riLink("src-check", "定位原文")}</div></div>`;
  const heading = v ? "是否需要单列这项要求？" : t ? "对照内规依据" : "核实适用性及本段要求";
  const nav = `<div class="ri-between ri-checknav"><span>${qcMode === "all" ? "共" : "剩余"} ${rows.length} ${label}　·　当前第 ${at + 1} ${label}${qcMode === "missing" && rows.some((x) => x.later) ? "　含 " + rows.filter((x) => x.later).length + " 处稍后核对" : ""}</span><div class="ri-actions">${button("qc-prev", "上一项", "back", "link ri-link", "", at === 0)}${button("qc-next", "下一项", "next", "link ri-link", "", at === rows.length - 1)}</div></div>`;
  const links2 = `<div class="ri-actions">${g.items.length ? riLink("rd-clause", "查看本段解读", g.items[0].id) : ""}</div>`;
  let controls = "",
    details = "";
  if (v) {
    details = `<p class="ri-caption">${g.items.length ? "已提取 " + g.items.length + " 项要求，请核实高亮内容是否已经包含在其中。" : "当前没有提取要求，请核实高亮内容是否需要单列。"}</p>
  ${g.items.length ? `<ul>${g.items.map((t) => `<li>${riLink("rd-clause", t.task, t.id)}</li>`).join("")}</ul>` : ""}
  <details class="ri-more"><summary>添加核对说明（选填）</summary><div class="ri-form">${field("qc-person", "核对人", qcReviewer, "工作区用户", 70)}${field("qc-note", "说明", "", "例如，已包含在第三条中", 600)}</div></details>`;
    controls = `<div class="ri-actions">${button("qc-add", "补入解读草稿", "", "primary")}${button("qc-omit", "无需提取", "", "light")}${riLink("qc-later", "稍后核对")}<span class="ri-caption">处理后自动进入下一项</span></div>`;
  } else if (t) {
    const ev = readingInfo.proofs[m.evidence || m.choices?.[0]];
    details = `<p>${riFlag(m.status)}　${riPlain(riConclusion(t, m, [ev].filter(Boolean)))}</p>${ev ? riEvidence(ev) : ""}`;
    controls = `<div class="ri-actions">${button("qc-proof", "核实内规依据", "", "primary", t.id)}${riLink("rd-clause", "回到本项解读", t.id)}</div>`;
  } else {
    details = `<p>${riPlain(g.reason)}</p>${flags.length ? `<ul>${flags.map((n) => `<li class="${n.level === "阻断" ? "ri-warn" : ""}">${esc(n.kind)}　${riPlain(n.message)}</li>`).join("")}</ul>` : ""}
   ${g.decision === "confirmed" ? `<p>${esc(g.reviewer)} 已确认　${esc(g.note)}</p>` : ""}`;
    controls = `<div class="ri-actions">${g.audit.lost.length ? button("qc-at", "先核对 " + g.audit.lost.length + " 项疑似漏项", "", "primary", g.sid) : button("qc-edit", g.decision === "confirmed" ? "查看复核结果" : "复核本段", "", "primary", g.sid)}${links2}</div>`;
  }
  return `${nav}<div class="ri-check-article">${links}<h2>${esc(statement)}</h2>
 <blockquote>${riMark(p.text, quote)}</blockquote><h3>${heading}</h3>${details}
 <div class="ri-qc-controls">${controls}</div></div>`;
}
function qcGo(delta) {
  const rows = qcRows(),
    i = rows.findIndex((r) => r.key === qcKey);
  if (rows[i + delta]) qcKey = rows[i + delta].key;
  qcLast = "";
  qcPaint();
}
function qcPaint() {
  const view = $("ri-view");
  if (!view || readingTab !== "review") return;
  view.innerHTML = qcPanel();
  motionIn(view.querySelector(".ri-review-work"), "flow");
}
function qcLog() {
  const details = readingInfo;
  const activity = [
    ...details.timeline,
    ...details.edits.map((r) => ({
      at: r.at,
      label: "校正目录信息",
      by: "工作区用户",
      note: Object.keys(r.changes)
        .map(
          (k) =>
            riMetaLabels[k] + "　" + (r.changes[k][0] || "未填") + " → " + (r.changes[k][1] || "未填"),
        )
        .join("\n"),
    })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  riShow(
    "log",
    "复核与变更记录",
    activity.length
      ? activity
          .map(
            (r) =>
              `<div class="ri-related"><small>${fmt(r.at)}　${esc(r.by)}</small><h3>${esc([r.path, r.label].filter(Boolean).join(" · "))}</h3>${r.task ? `<p>${riPlain(r.task)}</p>` : ""}${r.note ? `<p>${riPlain(r.note)}</p>` : ""}</div>`,
          )
          .join("")
      : "<p>这份文件还没有复核或信息变更记录。</p>",
  );
}
async function qcCommit(body, endpoint = "check-reading") {
  requireValue(!qcSaving, "正在保存，请稍候。");
  const target = readingTarget,
    rev = readingInfo.rev,
    record = readingInfo.record,
    editor = dlg.open ? qcDraft : null;
  const reviewing = readingTab === "review";
  const previous = reviewing ? qcFocus() : null,
    rows = reviewing ? qcRows() : [],
    pos = rows.findIndex((r) => r.key === previous?.key);
  const chosen = previous?.key || "",
    next = rows[pos + 1]?.key || rows[0]?.key || "";
  if (qcDraft && dlg.open)
    requireValue(qcDraft.record === record && qcDraft.rev === rev, "分析版本已更新，请关闭窗口再核实。");
  qcSaving = true;
  try {
    const saved = await api(endpoint, { ...body, id: record, rev });
    if (target !== readingTarget) return;
    if (body.reviewer) qcReviewer = body.reviewer;
    if (editor && dlg.open && editor === qcDraft) finishModal();
    if (riSide === "proof" || riSide === "candidates") riClose();
    const op = endpoint === "link-proof" ? "link" : body.op;
    qcLast = {
      add: "已补入解读草稿，仍需人工复核。",
      omit: "已标为无需提取。",
      later: "已移至队尾，仍计入待核对。",
      undo: "已撤销上一步。",
      draft: "本段已保存为草稿。",
      confirm: "本段已完成复核。",
      link: "内规依据与判断已保存。",
    }[op];
    if (reviewing) qcKey = op === "undo" ? "" : op === "draft" ? chosen : next;
    if (op === "add" && !reviewing) readingItem = "";
    await refresh();
    if (target !== readingTarget) return;
    await getReading(target);
    if (op === "undo" && reviewing) {
      const restored = qcRows().find((r) => r.g.sid === saved.sid);
      if (restored) {
        qcKey = restored.key;
        qcPaint();
      }
    }
    if (!reviewing) toast(qcLast);
    else if ($("ri-view")?.getBoundingClientRect().top < 0)
      $("ri-view").scrollIntoView({ block: "start" });
  } finally {
    qcSaving = false;
  }
}
function qcDispose(op) {
  const r = qcFocus();
  requireValue(r?.v, "请先选一处疑似漏项。");
  return qcCommit({
    op,
    sid: r.g.sid,
    key: r.v.key,
    reviewer: text("qc-person") || qcReviewer,
    note: text("qc-note"),
  });
}
const qcFields = [
  "task",
  "subject",
  "quote",
  "condition",
  "deadline",
  "target",
  "intent",
  "operation",
  "inspection",
  "risk",
];
const qcLimits = [1200, 120, 4000, 600, 120, 180, 400, 600, 600, 400];
const qcLabels = [
  "要求",
  "主体",
  "连续原文引文",
  "条件与例外",
  "时限",
  "业务对象",
  "监管意图",
  "操作建议",
  "检查建议",
  "风险线索",
];
function qcRowHtml(t, i) {
  return `<section class="ri-draft-row" data-qc-item="${i}"><div class="ri-between">${check("qc-use-" + i, "核对后纳入正式对照", t.selected !== false || !t.id || t.method === "人工补入")}${riLink("qc-remove", "移除此项", String(i))}</div>
 <div class="ri-form">${qcFields
   .slice(0, 2)
   .map((k, j) => field("qc-" + k + i, qcLabels[j], t[k] || "", "", qcLimits[j]))
   .join("")}
 <div class="ri-full">${area("qc-quote" + i, "连续原文引文", t.quote || "", "从本段原文中复制，不要改写", 2, 4000)}</div></div>
 <details class="ri-more"><summary>条件、时限与解读建议</summary><div class="ri-form">
 ${qcFields
   .slice(3)
   .map((k, j) => area("qc-" + k + i, qcLabels[j + 3], t[k] || "", "", 2, qcLimits[j + 3]))
   .join("")}</div></details></section>`;
}
function qcEdit(sid) {
  const g = riGroupMap.get(sid),
    p = riPartMap.get(sid);
  requireValue(g && p && readingInfo.record, "解读完成后才可复核。");
  const status = ["适用", "参考", "不适用", "待确认"].includes(g.status) ? g.status : "待确认";
  qcDraft = { sid, rev: readingInfo.rev, record: readingInfo.record, items: [...g.items] };
  const flags = [
    ...(readingInfo.audit.sourceWarnings || []).map((x) => riMasked(x.message || x)),
    ...g.audit.notes.map((n) => n.kind + " · " + riMasked(n.message)),
  ];
  modal(
    "复核原文 · " + riPath(p),
    `<div data-edit="review" class="ri-qc-editor">
 <div class="ri-caption">${esc(p.loc)} · ${esc(readingInfo.profile.role || "待核实主体")}</div><blockquote>${esc(p.text)}</blockquote>
 ${flags.length ? `<div class="ri-flags">${flags.map((v) => `<p>${esc(v)}</p>`).join("")}</div>` : ""}
 <div class="ri-form">${select("qc-status", "适用判断", ["适用", "待确认", "不适用", "参考"], status)}
 ${field("qc-reason", "判断理由", riMasked(g.reason), "请说明适用性", 600)}</div>
 <div id="qc-items">${g.items.map(qcRowHtml).join("")}</div>
 ${button("qc-new", "添加一项要求", "plus", "light")}
 <div class="ri-form ri-credit">${field("qc-who", "复核人或团队", g.reviewer && g.reviewer !== "本机用户" ? g.reviewer : qcReviewer, "确认时必填", 70)}
 ${field("qc-note-edit", "复核说明", g.note || "", "请记录核实结果", 600)}</div>
 ${check("qc-ack", "已核实原文、适用范围及版本提示")}
 <p class="ri-secondary">修改要求会使相应的旧对照结论失效，其他要求不受影响。确认前请处理本段疑似漏项。</p></div>`,
    button("close", "取消", "", "light") +
      button("qc-save", "存草稿", "", "light") +
      button("qc-confirm", "确认本段", "tick", "primary"),
    "wide",
  );
}
function qcSave(op) {
  const items = Array.from(dlg.querySelectorAll("[data-qc-item]:not([data-removed])"), (el) => {
    const i = +el.dataset.qcItem;
    return {
      ...Object.fromEntries(qcFields.map((k) => [k, text("qc-" + k + i)])),
      selected: $("qc-use-" + i).checked,
      tags: qcDraft.items[i]?.tags || [],
    };
  });
  return qcCommit({
    op,
    sid: qcDraft.sid,
    status: text("qc-status"),
    reason: text("qc-reason"),
    reviewer: text("qc-who"),
    note: text("qc-note-edit"),
    acknowledge: $("qc-ack").checked,
    items,
  });
}

function qcCandidates(id) {
  const t = riEntries.find((t) => t.id === id),
    m = riMatchMap.get(id);
  if (!m || !t) return;
  const refs = [...new Set([m.evidence, ...m.choices])]
    .map((k) => readingInfo.proofs?.[k])
    .filter(Boolean);
  riShow(
    "candidates",
    "内规候选依据",
    `<h3>${esc(t.task)}</h3><p class="ri-secondary">仅为相关片段，确认覆盖前请核实原文与内规效力。</p>
 ${refs.map((e, n) => `<div class="ri-proof-section"><div class="ri-between"><span>${e.key === m.evidence ? "当前依据" : "候选依据 " + (n + 1)}</span>${riLink("qc-use-proof", "采用此段", String(n))}</div>${riEvidence(e, true)}</div>`).join("")}
 ${button("qc-proof", "补充其他内规依据", "", "light", id)}`,
  );
  proofCache = { id, refs };
}
function qcPolicyStatus(d, day = state.today) {
  if (d.status !== "现行") return d.status;
  if (day && d.effective && d.effective > day) return "尚未生效";
  if (day && d.until && d.until <= day) return "已失效";
  return "现行";
}
function qcPolicyTags(d, day = state.today) {
  return [
    uiEdition(d.version),
    qcPolicyStatus(d, day),
    d.effective && "生效 " + d.effective,
    d.until && "失效 " + d.until,
  ]
    .filter(Boolean)
    .join(" · ");
}
function qcPolicyFields(d, inline = false) {
  if (!d || d.sample) return "";
  return `<div class="qc-policy"><p class="ri-secondary">只适用于已经与签发版核对、正文没有变化的文件。正文有变化时，请另行上传新文件。</p>
 <div class="ri-form">
 ${field("ver-name", "核实后的版本名称", "", "如 2026 年第 1 版", 50)}
 ${field("ver-team", "核实人或团队", "", "例如合规部", 70)}
 ${field("ver-begin", "生效日期", d.effective || "", "", 10, "date")}
 ${field("ver-end", "失效日期（可留空）", d.until || "", "", 10, "date")}
 </div>
 ${area("ver-basis", "版本依据", "", "如签发文号、审批记录或发布清单", 2, 400)}
 ${check("ver-confirm", "已核实本份原件与上述版本及日期相符")}
 <p class="ri-secondary">将使用同一原件新增一条版本记录。原记录及历次分析保持不变。${inline ? "保存后仍需核对所选条款和对照结论。" : ""}</p>
 ${inline ? button("qc-register", "另存核实版本", "", "light", d.id) : ""}</div>`;
}
function qcRegister(id) {
  const d = fileBy(id);
  requireValue(d?.module === "internal" && !d.sample, "请先选择已导入的内规。");
  modal(
    "登记核实版本",
    `<h3>${esc(d.title)}</h3><p class="ri-caption">${esc(qcPolicyTags(d))}</p>${qcPolicyFields(d)}`,
    button("close", "取消", "", "light") + button("qc-register", "另存核实版本", "", "primary", id),
  );
}
function qcVersionInline() {
  const d = fileBy(text("proof-file")),
    box = $("proof-version");
  box.innerHTML =
    !d || d.sample
      ? ""
      : `<details class="ri-more"><summary>登记核实版本</summary>${qcPolicyFields(d, true)}</details>`;
}
async function qcSaveVersion(id) {
  const inline = !!$("proof-version");
  requireValue(!inline || id === text("proof-file"), "选中的文件发生变化，请重新选择。");
  const version = text("ver-name"),
    reviewer = text("ver-team"),
    basis = text("ver-basis"),
    effective = text("ver-begin"),
    until = text("ver-end");
  requireValue(
    version && reviewer && basis && effective,
    "请填写版本名称、生效日期、核实人和版本依据。",
  );
  requireValue($("ver-confirm").checked, "请先核对签发版本及日期。");
  const panel = $("ver-name"),
    draft = qcDraft;
  const doc = await api("register-policy", {
    id,
    version,
    reviewer,
    basis,
    effective,
    until,
    confirm: true,
  });
  await refresh();
  if (!panel.isConnected) return toast("已在内部制度中心另存核实版本。");
  if (!inline) {
    finishModal();
    renderPath();
    return toast("已另存核实版本。原版本和历史对照均保留。");
  }
  if (!draft || draft !== qcDraft || text("proof-file") !== id)
    return toast("已另存核实版本，请重新选择内规。");
  const el = $("proof-file");
  const prev = draft.proof;
  el.innerHTML = options(
    files("internal").map((d) => [d.id, d.title + " · " + qcPolicyTags(d, readingInfo.reading.day)]),
    doc.id,
  );
  // 新版本仍需用户选条确认，切换登记版本不会自动将旧证据视为有效。
  draft.proof = null;
  $("proof-ready").checked = false;
  if (prev?.doc === id) $("proof-q").value = prev.loc;
  qcProofCurrent();
  qcVersionInline();
  await qcFind();
  if (panel !== $("ver-name") && $("proof-notice"))
    $("proof-notice").textContent = "已登记新版本。请核实并点选原文，再填写判断。";
  toast("新版本已登记，原对照尚未更改。");
}

function qcProof(id, preset = null) {
  const t = riEntries.find((t) => t.id === id),
    m = riMatchMap.get(id) || {};
  requireValue(t, "请先选择要核实的监管要求。");
  const docs = files("internal");
  if (!docs.length)
    return modal(
      "补充内规依据",
      block("还没有内规。请先在内部制度中心导入相关制度，保存后回到本条核实。"),
      button("close", "返回", "", "light") + button("intake", "上传内规", "up", "primary", "internal"),
    );
  const proof = preset || readingInfo.proofs?.[m.evidence];
  const doc = proof?.doc || readingInfo.proofs?.[m.choices?.[0]]?.doc || docs[0].id;
  qcDraft = { sid: t.sid, rev: readingInfo.rev, record: readingInfo.record, t, proof };
  modal(
    "核实内规依据",
    `<div class="ri-review-editor" data-edit="proof">
 <div class="ri-caption">${esc(riLoc(t))}　评估日 ${esc(readingInfo.reading.day)}</div>
 <h3>${esc(t.task)}</h3><blockquote>${esc(t.quote)}</blockquote>
 ${select(
   "proof-file",
   "查找内规",
   docs.map((d) => [d.id, d.title + " · " + qcPolicyTags(d, readingInfo.reading.day)]),
   doc,
 )}
 <div id="proof-version"></div><div class="ri-proof-search">${field("proof-q", "按条号或关键词查找", "", "按回车查找", 100)}${button("qc-search", "查找", "search", "light")}</div>
 <div id="proof-notice" role="status"></div>
 <div id="proof-options" aria-live="polite"></div><div id="proof-current"></div>
 <div class="ri-form">
 ${select("proof-state", "对照判断", ["已覆盖", "部分覆盖", "冲突", "待补证", "待复核", "不适用"], m.status || "待补证")}
 ${select("proof-phase", "跟进状态", ["待分派", "整改中", "待验收", "已关闭", "无需整改"], m.phase || "待分派")}
 ${area("proof-reason", "判断理由（更换依据后请同步核对）", riMasked(m.reason), "说明依据", 3, 1200)}
 ${area("proof-action", "修改或补证建议", riMasked(m.action), "写明下一步", 3, 1200)}
 ${field("proof-owner", "责任部门", m.owner, "", 90)}${field("proof-due", "计划日期", m.due, "", 10, "date")}
 ${field("proof-who", "复核人或团队", m.reviewer || qcReviewer, "确认时必填", 70)}${field("proof-note", "复核说明", m.note, "确认时必填", 800)}</div>
 ${check("proof-ready", "我已核实本项判断，记为人工确认", false)}
 <p class="ri-secondary">版本未核实的内规可以先留作待补证依据。只有评估日有效的条款才能确认覆盖、部分覆盖或冲突。</p></div>`,
    button("close", "取消", "", "light") + button("qc-link", "保存依据与判断", "", "primary", id),
    "wide",
  );
  qcVersionInline();
  $("proof-file").onchange = () => {
    qcVersionInline();
    $("proof-ready").checked = false;
    qcDraft.proof = null;
    qcDraft.lastDoc = text("proof-file");
    qcProofCurrent();
    qcFind().catch(errorMessage);
  };
  $("proof-q").onkeydown = (e) => {
    if (e.key === "Enter" && !e.isComposing) {
      e.preventDefault();
      qcFind().catch(errorMessage);
    }
  };
  $("proof-state").onchange = () => {
    const phase = $("proof-phase"),
      closed = ["不适用", "已覆盖"].includes(text("proof-state"));
    if (closed) phase.value = "无需整改";
    else if (phase.value === "无需整改") phase.value = "待分派";
  };
  qcProofCurrent();
  return qcFind();
}
function qcProofCurrent() {
  const e = qcDraft.proof,
    field = $("proof-state"),
    notice = $("proof-notice");
  const locked = e?.eligible !== "现行";
  for (const option of field.options)
    if (["已覆盖", "部分覆盖", "冲突"].includes(option.value)) option.disabled = locked;
  // 版本未核实时只调节当前未保存表单的可选范围，不动已存的复核记录。
  const changed = field.selectedOptions[0]?.disabled;
  if (changed) {
    field.value = "待补证";
    $("proof-phase").value = "待分派";
    $("proof-ready").checked = false;
  }
  const info = !e
    ? "请先点选一段内规原文。确认覆盖、部分覆盖或冲突需要评估日有效的依据。"
    : e.eligible === "待核实"
      ? "所选内规版本待核实。暂可保存为待补证，确认覆盖或冲突前请选用有效版本。"
      : locked
        ? "这份内规在评估日不可用，请选择当时有效的版本。"
        : "已选用评估日有效的内规。可在下方核对原文和判断。";
  notice.className = locked && e ? "ri-warning" : "ri-hint";
  notice.textContent = (changed ? "当前草稿改为待补证，尚未保存。" : "") + info;

  $("proof-current").innerHTML = e
    ? `<div class="ri-current-proof"><div class="ri-between"><strong>所选依据</strong>${riLink("qc-no-proof", "取消选用")}</div>${riEvidence(e)}</div>`
    : "<p class='ri-secondary'>尚未选用段落。</p>";
  if (e)
    $("proof-current").insertAdjacentHTML(
      "beforeend",
      `<div class="ri-proof-text">${esc(e.text)}</div>`,
    );
}
async function qcFind(skip = 0) {
  const n = ++proofSeq,
    r = qcDraft;
  const list = $("proof-options");
  list.innerHTML = '<p class="ri-secondary">正在查找内规原文…</p>';
  const data = await api("reading-proof", {
    id: r.record,
    rev: r.rev,
    rid: r.t.id,
    doc: text("proof-file"),
    query: text("proof-q"),
    skip,
  });
  if (proofSeq !== n || r !== qcDraft || !list.isConnected) return;
  r.rows = data.rows;
  list.innerHTML = `<div class="ri-proof-options">${data.rows.map((e, i) => `<button type="button" ${attr("qc-choose", i)} aria-pressed="${r.proof?.key === e.key}"><b>${esc(e.loc)} · ${esc(e.eligible)}</b>　${esc(e.text)}</button>`).join("") || "<p>未找到相关段落。可尝试简短关键词。</p>"}</div>
 <div class="ri-between"><span class="ri-caption">共 ${data.total} 段${data.total ? `　${skip + 1}–${skip + data.rows.length}` : ""}</span>
 <div class="ri-actions">${skip ? riLink("qc-search", "上一页", String(skip - 35)) : ""}${skip + 35 < data.total ? riLink("qc-search", "下一页", String(skip + 35)) : ""}</div></div>`;
}
function qcLink(id) {
  return qcCommit(
    {
      sid: qcDraft.sid,
      rid: id,
      evidence: qcDraft.proof?.key || "",
      status: text("proof-state"),
      phase: text("proof-phase"),
      reason: text("proof-reason"),
      action: text("proof-action"),
      reviewer: text("proof-who"),
      note: text("proof-note"),
      reviewed: $("proof-ready").checked,
      owner: text("proof-owner"),
      due: text("proof-due"),
    },
    "link-proof",
  );
}
function qcAction(a, id) {
  switch (a) {
    case "qc-open":
      return qcOpen(id);
    case "qc-at":
      return qcOpen("missing", id);
    case "qc-prev":
      return qcGo(-1);
    case "qc-next":
      return qcGo(1);
    case "qc-add":
    case "qc-omit":
    case "qc-later":
      return qcDispose(a.slice(3));
    case "qc-undo":
      return qcCommit({ op: "undo" });
    case "qc-log":
      return qcLog();
    case "qc-edit":
      return qcEdit(id);
    case "qc-new": {
      const index = qcDraft.items.length,
        t = { subject: readingInfo.profile.role };
      qcDraft.items.push(t);
      $("qc-items").insertAdjacentHTML("beforeend", qcRowHtml(t, index));
      $("qc-task" + index).focus();
      return;
    }
    case "qc-remove": {
      const row = dlg.querySelector('[data-qc-item="' + id + '"]');
      if (!row) return;
      row.dataset.removed = "1";
      return motionShow(row, false, "height", false, () => row.remove());
    }
    case "qc-save":
      return qcSave("draft");
    case "qc-confirm":
      return qcSave("confirm");
    case "qc-candidates":
      return qcCandidates(id);
    case "qc-register-form":
      return qcRegister(id);
    case "qc-register":
      return qcSaveVersion(id);
    case "qc-proof":
      return qcProof(id);
    case "qc-use-proof":
      return qcProof(proofCache.id, proofCache.refs[Number(id)]);
    case "qc-search":
      return qcFind(Number(id) || 0);
    case "qc-choose":
      if (qcDraft.proof?.key !== qcDraft.rows[Number(id)].key) $("proof-ready").checked = false;
      qcDraft.proof = qcDraft.rows[Number(id)];
      $all("[data-do='qc-choose']").forEach((b) =>
        b.setAttribute("aria-pressed", String(b.dataset.id === id)),
      );
      qcProofCurrent();
      $("proof-current").scrollIntoView({
        block: "nearest",
        behavior: riReduce.matches ? "instant" : "smooth",
      });
      motionIn($("proof-current"), "flow");
      return;
    case "qc-no-proof":
      $("proof-ready").checked = false;
      qcDraft.proof = null;
      $all("[data-do='qc-choose']").forEach((b) => b.setAttribute("aria-pressed", "false"));
      qcProofCurrent();
      return;
    case "qc-link":
      return qcLink(id);
  }
}
