"use strict";
// 整个批次共用一份对照结果。筛选只改变本页视图，不修改原记录或再次请求模型。
let mxView = null;
const mxPageSize = 20;
const mxStatuses = ["满足", "部分满足", "未满足", "待补证"];
const mxLevels = ["高", "中", "低", "待评估"];
// 文本对照和正式结论分别取值。原始记录始终保留，导出也使用同一套文本口径。
const mxTextLabels = new Map([["满足","文本覆盖"], ["部分满足","部分覆盖"], ["未满足","条文冲突"],
  ["未见相关条文","未见相关条文"], ["依据不足","依据不足"]]);
const mxTextStatus = row => mxTextLabels.get(row.textStatus) || "依据不足";
const mxTextLevel = row => mxLevels.includes(row.textLevel) ? row.textLevel : "待评估";
const mxTextScope = batch => batch.versionNote || "本批次只对照上传文本。正式覆盖结论需有评估日有效的制度版本支持。";
const mxTextFields = row => ({
  current: row.current || row.evidence?.find(e => e.quote)?.quote ||
    (row.textStatus === "未见相关条文" ? "在所选文本中未找到相关条文" : "暂无可引用的内规条文"),
  gap: row.gap || (row.textStatus === "满足" ? "所引条文已覆盖" : "未能确定具体差异"),
  advice: row.advice || (row.textStatus === "满足" ? "无需修改" : "暂无具体建议"),
});
const mxFormalStatus = row => mxStatuses.includes(row.status) ? row.status : "待补证";
const mxStatus = row => mxView.batch.textOnly ? mxTextStatus(row) : mxFormalStatus(row);
// 保留原始筛选值；有具体分析时用中性结论，不将证据局限显示成人工待办。
const mxExplained = row => row.status === "待补证" && !!(row.current?.trim() || row.gap?.trim());
const mxFormalLabel = row => mxExplained(row) ? "依据不足" : mxFormalStatus(row);
const mxPendingLabel = rows => rows.some(mxExplained) ? "依据不足" : "待补证";
const mxLevel = row => mxView.batch.textOnly ? mxTextLevel(row) : mxLevels.includes(row.level) ? row.level : "待评估";
const mxGap = row => !mxView.batch.textOnly && ["部分满足", "未满足"].includes(row.status);
const mxMapped = row => row.mapped ?? !!row.evidence?.length;
const mxPending = row => mxGap(row) && !row.task;
const mxRank = level => level === "待评估" ? "风险待评估" : level + (mxView.batch.textOnly ? "风险提示" : "风险");
const mxStatusLabel = row => badge(mxView.batch.textOnly ? mxTextStatus(row) : mxFormalLabel(row),
  ({"满足":"green","部分满足":"amber","未满足":"red","文本覆盖":"green","部分覆盖":"amber",
    "条文冲突":"red","未见相关条文":"amber"})[mxStatus(row)] || "");
const mxRiskLabel = row => !mxGap(row) && mxLevel(row) === "待评估" ? "" : badge(mxRank(mxLevel(row)),
  ({"高":"red","中":"amber","低":"green"})[mxLevel(row)] || "");
const mxPolicyName = p => [p.title, p.version].filter(Boolean).join(" · ");
// 批次清单、矩阵、导出共用整批分母。筛选行或切换内规时，不重算批次覆盖率。
function mxCoverage(batch) {
  const codes = batch.textOnly ? batch.textCodes : batch.codes;
  const statuses = Array.isArray(batch.rows)
    ? batch.rows.map(row => batch.textOnly ? row.textStatus : row.status)
    : Object.values(codes || {});
  const total = batch.rows?.length ?? batch.total ?? statuses.length;
  const full = statuses.filter(s => s === "满足").length;
  const partial = statuses.filter(s => s === "部分满足").length;
  const pct = (n, saved) => Number.isFinite(saved) ? saved+"%" :
    total && statuses.length === total ? Number((100*n/total).toFixed(1))+"%" : "—";
  return {label:batch.textOnly ? "文本覆盖率" : "正式覆盖率", total, full, partial,
    rate:pct(full,batch.coverageRate), inclusive:pct(full+partial,batch.inclusiveRate)};
}
function mxCoverageLine(batch) {
  const c = mxCoverage(batch);
  return `<div class="mx-coverage" aria-label="整批覆盖情况">
    <div><span>${c.label}</span><strong>${c.rate}</strong><small>完全覆盖 ${c.full} / ${c.total} 项</small></div>
    <div><span>含部分覆盖</span><strong>${c.inclusive}</strong><small>加上部分覆盖 ${c.partial} 项，共 ${c.full+c.partial} / ${c.total} 项</small></div>
    <span>按整批监管重点计算，筛选不影响比例。</span>
  </div>`;
}

const mxSourceHosts = new Set(["www.nbcb.com.cn","static.cninfo.com.cn","disc.static.szse.cn","www.szse.cn","www.sse.com.cn"]);
function mxVersionUrl(value) {
  if (typeof value !== "string" || !/^https:\/\/[a-z0-9.-]+(?:[/?#]|$)/i.test(value) || /[\s\\]/.test(value)) return null;
  try {
    const url = new URL(value);
    const trusted = mxSourceHosts.has(url.hostname) || /^(?:[a-z0-9-]+\.)+gov\.cn$/.test(url.hostname);
    return trusted && !url.username && !url.password && !url.port ? url : null;
  } catch { return null; }
}
function mxVersionProof(item) {
  if (typeof item?.source !== "string" || !item.source.trim() || typeof item.quote !== "string" || !item.quote.trim()) return "";
  const link = mxVersionUrl(item.url);
  if ((item.url && !link) || /^[a-z][\w+.-]*:/i.test(item.source.trim()) && !mxVersionUrl(item.source)) return "";
  const label = esc(item.source);
  const source = link
    ? `<a href="${esc(link.href)}" target="_blank" rel="noopener noreferrer">${label} · ${esc(link.hostname)} ↗</a>`
    : label;
  return `<div class="mx-proof"><b>${source}</b><blockquote>${esc(item.quote)}</blockquote></div>`;
}
function mxVersionInfo(batch) {
  const note = batch.textOnly ? mxTextScope(batch) : batch.versionNote;
  const decisions = batch.policies.flatMap(p => {
    const d = p.versionDecision;
    if (!d || !["现行","未生效","已失效","已被替代","依据不足","草案"].includes(d.state)) return [];
    const dates = [d.effective && "生效日 "+d.effective,d.until && "失效日 "+d.until].filter(Boolean).join(" · ");
    const proof = Array.isArray(d.evidence) ? d.evidence.map(mxVersionProof).join("") : "";
    return [`<section><h3>${esc(mxPolicyName(p))} ${badge(d.state, d.state==="现行" ? "green" : "")}</h3>
      ${dates ? `<div class="mx-caption">${esc(dates)}</div>` : ""}
      ${d.reason ? `<p>${esc(d.reason)}</p>` : ""}${proof}</section>`];
  });
  if (!note && !decisions.length) return "";
  return `<div class="mx-note">${note ? `<strong>${batch.textOnly ? "仅对照上传文本" : "版本说明"}</strong><span>${esc(note)}</span>` : ""}
    ${decisions.length ? `<details class="mx-sources mx-versions"><summary>AI 版本依据 · ${decisions.length} 份制度</summary>${decisions.join("")}</details>` : ""}
  </div>`;
}
const mxKey = s => String(s || "").normalize("NFKC").toLowerCase().replace(/[\s‐‑–—-]/g, "");
const mxInPolicy = (row, id) => !id || mxView.batch.policies.length === 1 ||
  row.policies?.includes(id) || row.evidence?.some(e => e.policy === id);
const mxFilterDefaults = policy => ({policy, term:"", domain:"", status:"", level:"", mode:"", page:0});
const mxModes = {
  mapped: mxMapped,
  differences: row => ["部分覆盖","条文冲突","未见相关条文"].includes(mxStatus(row)),
  high: row => mxGap(row) && mxLevel(row) === "高",
  todo: mxPending,
};

function mxScope() {
  return mxView.batch.rows.filter(r => mxInPolicy(r, mxView.filter.policy));
}
function mxResults() {
  const f = mxView.filter, key = mxKey(f.term);
  return mxScope().filter(row => (!f.mode || mxModes[f.mode](row))
    && (!f.domain || row.domain === f.domain)
    && (!f.status || mxStatus(row) === f.status)
    && (!f.level || mxLevel(row) === f.level)
    && (!key || mxView.search.get(row.id).includes(key)));
}
function mxMetrics() {
  const scope = mxScope(), n = scope.length, f = mxView.filter;
  const where = fn => scope.filter(fn).length;
  const count = status => where(row => mxStatus(row) === status);
  const pending = count("待补证");
  const share = value => n > pending ? Number((100 * value / n).toFixed(1)) + "%" : "—";
  const cards = mxView.batch.textOnly ? [
    ["", "监管重点", "paper", n, "按 R 编号统计", "green"],
    ["differences", "文本差异", "split", where(mxModes.differences), "部分覆盖、冲突或未见", "blue"],
    ["文本覆盖", "文本覆盖", "shield", count("文本覆盖"), "所引条文已覆盖", "green"],
    ["部分覆盖", "部分覆盖", "stack", count("部分覆盖"), "仅覆盖部分要求", "amber"],
    ["条文冲突", "条文冲突", "scale", count("条文冲突"), "与外规要求不一致", "red"],
    ["未见相关条文", "未见相关条文", "fileSearch", count("未见相关条文"), "限本批上传文本", "amber"],
    ["依据不足", "依据不足", "checklist", count("依据不足"), "未能判断文本覆盖", "violet"]
  ] : [
    ["", "监管重点", "paper", n, pending ? pending + " 项" + mxPendingLabel(scope) : "按 R 编号统计", "green"],
    ["mapped", "已映射", "split", where(mxMapped), "找到内规依据", "blue"],
    ["满足", "满足", "shield", count("满足"), share(count("满足")), "green"],
    ["部分满足", "部分满足", "stack", count("部分满足"), share(count("部分满足")), "amber"],
    ["未满足", "未满足", "fileSearch", count("未满足"), share(count("未满足")), "red"],
    ["high", "高风险 Gap", "scale", where(mxModes.high), "部分或未满足", "red"],
    ["todo", "待派发任务", "checklist", where(mxPending), "尚未派发的差距", "violet"]
  ];
  return cards.map(([mode, title, symbol, total, detail, hue]) => {
    const selected = mode === (f.mode || f.status);
    return `<button type="button" ${attr("mx-mode",mode)} class="mx-metric mx-${hue}"
      aria-pressed="${selected}" title="${mode ? "筛选" + title : "查看当前制度范围内的全部监管重点"}">
      <span class="mx-ico">${icon(symbol,17)}</span><span class="mx-metric-label">${title}</span>
      <strong>${total}<small> 项</small></strong><span class="mx-help">${detail}</span>
    </button>`;
  }).join("");
}

function mxFields() {
  const {batch, filter:f} = mxView;
  const domains = [...new Set(batch.rows.map(row => row.domain).filter(Boolean))];
  const filter = (key, label, all, values) =>
    `<select id="mx-${key}" aria-label="${label}">${options([["", all], ...values], f[key])}</select>`;
  return `<div class="mx-filters" role="search" aria-label="筛选分析记录">
    <label class="mx-search">${icon("search",17)}<input type="search" id="mx-term" aria-label="搜索对照记录"
      placeholder="搜索编号、条款或差距" value="${esc(f.term)}"></label>
    ${filter("policy","内部制度","全部制度（"+batch.policies.length+"）",batch.policies.map(p => [p.id,mxPolicyName(p)]))}
    ${filter("domain","业务领域","全部业务领域",domains)}
    ${batch.textOnly ? filter("status","文本覆盖情况","全部文本结果",[...mxTextLabels.values()]) :
      filter("status","满足度","全部满足度",mxStatuses.map(s=>s==="待补证"?[s,mxPendingLabel(batch.rows)]:s))}
    ${filter("level",batch.textOnly?"风险提示":"风险等级",batch.textOnly?"全部风险提示":"全部风险等级",mxLevels.map(k => [k,mxRank(k)]))}
    ${button("mx-reset","重置","","link")}
  </div>`;
}

function mxCount(total) {
  const {batch, filter:f} = mxView;
  const selected = batch.policies.find(p => p.id === f.policy);
  const mode = {mapped:"已映射",high:"高风险 Gap",todo:"待派发任务",differences:"文本差异"}[f.mode];
  const pending = mxScope().filter(row => mxStatus(row) === "待补证").length;
  return `<div class="mx-count"><h2>${batch.textOnly ? "文本对照矩阵" : "对照矩阵"} <small aria-live="polite">${total} 项</small></h2>
      ${selected ? `<button type="button" class="mx-chip" ${attr("mx-all")} title="查看整批制度">${esc(mxPolicyName(selected))}${icon("close",13)}</button>` : ""}
      ${mode ? `<button type="button" class="mx-chip" ${attr("mx-mode", f.mode)}>${mode}${icon("close",13)}</button>` : ""}
      ${pending ? button("mx-mode",mxPendingLabel(mxScope())+" "+pending+" 项","","link","待补证") : ""}
    </div>`;
}

function mxTable(rows) {
  if (!rows.length) {
    const hasRows = mxView.batch.rows.length;
    return `<div class="mx-nodata">${icon("fileSearch",25)}
      <p>${hasRows ? "没有符合条件的记录" : "本批次暂无对照记录"}</p>
      ${hasRows ? button("mx-reset","查看整批记录","","light mini") : button("pm-rematch","重新映射","","light mini")}
    </div>`;
  }
  const f = mxView.filter;
  const textOnly = mxView.batch.textOnly;
  const [current, gap, advice] = textOnly ? ["内规条文","文本差异","修改建议"] : ["内规现状","Gap 描述","整改建议"];
  const start = f.page * mxPageSize;
  const pages = Math.ceil(rows.length / mxPageSize);
  const td = (label, value) =>
    `<td data-label="${label}"><span class="mx-excerpt">${esc(value || "—")}</span></td>`;
  const item = row => {
    const isOn = row.id === mxView.selected;
    const fields = textOnly ? mxTextFields(row) : row;
    return `<tr class="${isOn ? "mx-on" : ""}" ${attr("mx-view", row.id)}>
      <td class="mx-num">
        <button type="button" ${attr("mx-view",row.id)} aria-controls="mx-details" aria-pressed="${isOn}"
          aria-label="查看 ${esc(row.id)} ${esc(row.title)} 的分析详情">${esc(row.id)}</button>
        <span>${esc(row.domain || "—")}</span>
      </td>
      <td class="mx-req"><b>${esc(row.code)}　${esc(row.title)}</b>
        <span class="mx-excerpt">${esc(row.requirement)}</span></td>
      ${td(current,fields.current)}
      ${td(gap,fields.gap)}
      <td class="mx-judgment">${mxStatusLabel(row)}${mxRiskLabel(row)}</td>
      ${td(advice,fields.advice)}
      <td class="mx-more">${button("mx-view","详情","chevron","link",row.id)}</td>
    </tr>`;
  };
  return `<table class="mx-table" aria-label="外规与内规对照矩阵">
    <thead><tr><th scope="col">编号 / 领域</th><th scope="col">外规要求</th>
      <th scope="col">${current}</th><th scope="col">${gap}</th>
      <th scope="col">${textOnly ? "覆盖 / 风险提示" : "满足度 / 风险"}</th><th scope="col">${advice}</th><th scope="col">操作</th>
    </tr></thead><tbody>${rows.slice(start,start + mxPageSize).map(item).join("")}</tbody></table>
    ${pages > 1 ? `<div class="mx-pages">${button("mx-page","上一页","back","light mini","prev",!f.page)}
      <span>${f.page+1} / ${pages}</span>${button("mx-page","下一页","next","light mini","next", f.page+1 >= pages)}</div>` : ""}`;
}

function mxDetails(row) {
  if (!row) return "";
  const {batch} = mxView;
  const quotes = row.quotes || [], evidence = row.evidence || [];
  const section = (label, content, links = "") => (content || links) ?
    `<section class="mx-part"><h4>${label}</h4>${content ? `<p>${esc(content)}</p>` : ""}${links}</section>` : "";
  const sources = quotes.length ? `<details class="mx-sources">
    <summary>监管原文 · ${quotes.length} 处</summary>
    ${quotes.map(q => `<blockquote>${esc(q)}</blockquote>`).join("")}</details>` : "";
  const proofs = evidence.length ? `<details class="mx-sources"${evidence.length <= 2 ? " open" : ""}>
    <summary>内规依据 · ${evidence.length} 处</summary>
    ${evidence.map(e => {
      const policy = batch.policies.find(p => p.id === e.policy);
      const label = [policy && mxPolicyName(policy),e.loc || e.sid].filter(Boolean).join(" · ");
      return `<div class="mx-proof"><b>${esc(label)}</b>
        ${e.quote ? `<blockquote>${esc(e.quote)}</blockquote>` : ""}
      </div>`;
    }).join("")}
    </details>` : "";
  const fields = batch.textOnly ? mxTextFields(row) : row;
  const task = !batch.textOnly && row.task;
  const taskLink = task?.project && task.id ?
    `<a href="#tasks/${encodeURIComponent(task.project)}/${encodeURIComponent(task.id)}" class="btn light mini">
      ${icon("checklist",16)}查看任务${task.status ? " · "+esc(task.status) : ""}</a>` :
    task ? badge(task.status || "已派发") : "";
  const actions = mxGap(row) ?
    (taskLink || button("pm-task","派发任务","checklist","primary",row.id)) +
    button("pm-revise","生成修订条款","edit","light",row.id)
    : taskLink;
  const needsProof = mxStatus(row) === "待补证";
  return `<div class="mx-detail-title">
      <span class="mx-caption">${batch.textOnly ? "文本对照 · " : ""}${esc(row.id)} · ${esc(row.domain || "对照详情")}</span>
      <div>${mxStatusLabel(row)}${mxRiskLabel(row)}</div>
    </div>
    <h3>${esc(row.code)}　${esc(row.title)}</h3>
    ${section("外规要求", row.requirement, sources)}
    ${section(batch.textOnly ? "上传内规条文" : "内规现状", fields.current || (evidence.length ? "" : "本批次暂无可引用的内规依据。"), proofs)}
    ${section(batch.textOnly ? "文本差异" : needsProof ? "无法判定的内容" : "Gap 描述", fields.gap)}
    ${section(batch.textOnly ? "文本判断依据" : mxGap(row) ? "风险依据" : "判断依据", row.reason)}
    ${section(batch.textOnly ? "修改建议" : mxGap(row) ? "整改建议" : "管理建议", fields.advice)}
    ${batch.textOnly ? '<p class="mx-caption">仅反映上传文本，不能据此认定实际执行或合规情况。</p>' : ""}
    ${needsProof ? '<p class="mx-caption">现有依据不足以判断覆盖情况，此项不计入已确认差距。</p>' : ""}
    ${actions ? `<div class="mx-actions">${actions}</div>` : ""}
    ${button("mx-return","返回矩阵","back","link mx-return")}`;
}

function mxBody(rows) {
  return mxCount(rows.length) + mxTable(rows);
}

function mxSelect(rows) {
  const f = mxView.filter;
  const selected = rows.find(row => row.id === mxView.selected) || rows[0];
  mxView.selected = selected?.id;
  f.page = selected ? Math.floor(rows.indexOf(selected) / mxPageSize) : 0;
  return selected;
}

function matrixPage(batch, policyId = "", revise = false) {
  const reset = !mxView || mxView.batch.id !== batch.id || mxView.batch.textOnly !== batch.textOnly ||
    mxView.initialPolicy !== policyId || mxView.revise !== revise;
  const policy = batch.policies.some(p => p.id === policyId) ? policyId : "";
  const filter = reset ? mxFilterDefaults(policy) : mxView.filter;
  const search = new Map(batch.rows.map(row => [row.id, mxKey([
    row.id, row.code, row.title, row.domain, row.requirement, row.current, row.gap, row.reason, row.advice,
    batch.textOnly ? mxTextStatus(row) : mxFormalLabel(row),
    ...(row.quotes || []), ...(row.evidence || []).flatMap(e => [e.loc, e.quote]),
  ].join(" "))]));
  mxView = {batch, search, filter, initialPolicy:policyId, revise, selected:reset ? "" : mxView.selected};
  const rows = mxResults();
  if (revise && reset) mxView.selected = rows.find(mxGap)?.id;
  const selected = mxSelect(rows);
  const title = [batch.title,uiEdition(batch.version)].filter(Boolean).join(" · ");
  const batchInfo = [batch.id, batch.model].filter(Boolean).join(" · ");
  return `<section id="mx" aria-label="差异分析批次"${batch.textOnly ? ' class="mx-text"' : ""}>
    <div class="mx-header">
      <div>${button("pm-back","全部批次","back","link")}<h1>差异分析</h1></div>
      <div class="toolbar">
        ${button("pm-delete","删除批次","trash","light danger",batch.id)}
        ${button("pm-rematch","重新映射","split","light")}${button("pm-export","导出矩阵","down","light")}
        ${button("pm-report",batch.textOnly ? "生成文本对照报告" : "生成报告","paper","primary")}
      </div>
    </div>
    <div class="mx-scope">
      <div class="mx-doc">${icon("fileSearch",18)}
        ${batch.external && fileBy(batch.external) ?
          `<a href="#external/read/${encodeURIComponent(batch.external)}" title="查看外规解读">${esc(title)}</a>` :
          `<strong>${esc(title)}</strong>`}
      </div>
      <span>内规 <b>${batch.policies.length} 份</b></span><span>评估日 <b>${esc(batch.day || "—")}</b></span>
      <span title="${esc(batchInfo)}">分析批次 <b>${esc(fmt(batch.created) || batch.id)}</b></span>
      ${mxCoverageLine(batch)}
    </div>
    ${mxVersionInfo(batch)}
    <div class="mx-kpis" id="mx-kpis" aria-label="所选制度范围统计">${mxMetrics()}</div>
    ${mxFields()}
    <div class="mx-main">
      <section id="mx-grid" class="mx-grid" tabindex="-1">${mxBody(rows)}</section>
      <aside id="mx-details" class="mx-details" tabindex="-1" aria-label="对照详情" ${selected ? "" : "hidden"}>
        ${mxDetails(selected)}
      </aside>
    </div>
  </section>`;
}

function mxUpdate() {
  const rows = mxResults(), active = mxSelect(rows);
  $("mx-grid").innerHTML = mxBody(rows);
  $("mx-kpis").innerHTML = mxMetrics();
  $("mx-details").innerHTML = mxDetails(active);
  $("mx-details").hidden = !active;
  $("mx-details").scrollTop = 0;
  for (const key of ["policy","domain","status","level","term"]) {
    const el = $("mx-"+key);
    if (el.value !== mxView.filter[key]) el.value = mxView.filter[key];
  }
}

function matrixMount() {
  if (!$("mx")) return;
  for (const key of ["policy","domain","status","level"]) {
    $("mx-"+key).onchange = e => {
      const f = mxView.filter;
      f[key] = e.target.value;
      if (key === "level" || key === "status") f.mode = "";
      mxUpdate();
    };
  }
  $("mx-term").oninput = $("mx-term").oncompositionend = e => {
    if (e.isComposing) return;
    mxView.filter.term = e.target.value;
    mxUpdate();
  };
}

function matrixAction(action, id) {
  if (!$("mx") || !mxView) return;
  const f = mxView.filter;
  if (action === "mx-view") {
    const row = mxResults().find(r => r.id === id);
    if (!row) return;
    mxView.selected = id;
    for (const tr of $("mx-grid").querySelectorAll("tr[data-id]")) {
      tr.classList.toggle("mx-on", tr.dataset.id === id);
      tr.querySelector("[aria-pressed]").setAttribute("aria-pressed", String(tr.dataset.id === id));
    }
    const box = $("mx-details");
    box.innerHTML = mxDetails(row);
    box.scrollTop = 0;
    if ($("mx").clientWidth < 960) {
      box.focus({preventScroll:true});
      box.scrollIntoView({block:"start"});
    }
    return;
  }
  if (action === "mx-return") {
    const tr = $("mx-grid").querySelector(".mx-on");
    tr?.querySelector("button")?.focus({preventScroll:true});
    tr?.scrollIntoView({block:"center"});
    return;
  }
  if (action === "mx-page") {
    const page = f.page + (id === "next" ? 1 : -1);
    const first = mxResults()[page * mxPageSize];
    if (!first) return;
    mxView.selected = first.id;
    mxUpdate();
    $("mx-grid").focus({preventScroll:true});
    $("mx-grid").scrollIntoView({block:"start"});
    return;
  }
  if (action === "mx-mode") {
    const selected = f.mode || f.status;
    mxView.filter = mxFilterDefaults(f.policy);
    if (id !== selected) {
      if ((mxView.batch.textOnly ? [...mxTextLabels.values()] : mxStatuses).includes(id)) mxView.filter.status = id;
      else if (Object.hasOwn(mxModes,id)) mxView.filter.mode = id;
    }
  } else if (action === "mx-reset") mxView.filter = mxFilterDefaults("");
  else if (action === "mx-all") f.policy = "";
  else return;
  mxUpdate();
  if (action === "mx-mode")
    Array.from($("mx-kpis").children).find(b => b.dataset.id === id)?.focus({preventScroll:true});
}
