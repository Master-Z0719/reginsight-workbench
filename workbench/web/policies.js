"use strict";

// 清单和版本弹窗只呈现后台登记的制度与分析结果。打开页面不会发起模型请求。
const polLimit = 12;
const polDefault = () => ({ q:"", dept:"", version:"", cover:"", external:"", metric:"", page:1 });
let polFilter = polDefault(), polFileSet = "";
const polRows = () => state.policies?.rows || [];
const polDepartment = p => p.department || p.issuer || "待识别";
const polEdition = p => uiEdition(p.version, p.displayVersion);
const polStatus = p => p.status || p.versionLabel || qcPolicyStatus(p) || "待核实";
const polAIState = p => p.versionDecision?.state || "";
const polSeries = p => p.series || p.id;
const polHasBatch = p => !!p.batches?.length;
const polNeedsFix = p => p.gaps > 0;
const polHasText = p => p.textTotal > 0 || p.textCompared > 0 || !!p.textExternals?.length;
const polPastOnly = p => polHasBatch(p) && !p.matched && !polHasText(p);
const polFormalStatus = p => polHasText(p) && !p.matched ? "待补证" : p.coverage || "待匹配";
const polExternals = p => [...(p.externals || []), ...(p.textExternals || [])];
const polPercent = v => Number.isFinite(v) ? (Math.round(v * 10) / 10) + "%" : "—";
const polTextRate = p => Number.isFinite(p.textTotal) && p.textTotal > 0 && Number.isFinite(p.textCovered)
  ? p.textCovered / p.textTotal * 100 : null;
const polTextCount = p => `完全覆盖 ${p.textCovered}/${p.textTotal} 项` +
  (Number.isFinite(p.textPartial) ? `，部分覆盖 ${p.textPartial} 项` : "");
const polSelected = () => polRows().filter(p => selectIds.has(p.id)).map(p => p.id);

function polGroups() {
  const groups = new Map();
  for (const row of polRows()) {
    const key = polSeries(row);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  return groups;
}

const polMetrics = [
  ["total","制度总量","book","按制度去重，点击显示全部制度"],
  ["matched","正式匹配外规","split","按外规去重，仅统计正式对照，点击查看已匹配的制度"],
  ["revise","需修订","edit","查看正式对照中存在差距的制度，文本差异单独列示"],
  ["textRate","文本覆盖率","paper","按上传条文计算，完全覆盖的核对项数除以全部核对项数"],
  ["rate","正式覆盖率","shield","正式对照中满足项占全部核对项的比例"],
  ["high","高风险差异","scale","查看存在高风险差距的制度"],
];

function polFormalCounts(stats) {
  const {formalTotal:total,formalCovered:full,formalPartial:partial}=stats;
  if ([total,full,partial].every(Number.isInteger)) return {total,full,partial};
  // 旧服务的概览只有比率。仅在所有外规都有完整逐项结果且两种比率均吻合时显示计数。
  const latest=new Set(polRows().filter(p=>p.latest).map(p=>p.id)), used=new Set();
  let n=0, met=0, some=0;
  for (const b of state.policies?.batches||[]) {
    if (b.textOnly || b.outdated || used.has(b.external) || !b.controlReview ||
      !b.policies?.some(p=>latest.has(p.id) && p.eligibility==="现行")) continue;
    const states=Object.values(b.codes||{});
    if (states.length!==b.total) return null;
    used.add(b.external);
    n+=b.total;
    met+=states.filter(v=>v==="满足").length;
    some+=states.filter(v=>v==="部分满足").length;
  }
  if (!n || used.size!==stats.matched || !Number.isFinite(stats.rate) || !Number.isFinite(stats.inclusiveRate) ||
    Math.abs(100*met/n-stats.rate)>0.050001 || Math.abs(100*(met+some)/n-stats.inclusiveRate)>0.050001) return null;
  return {total:n,full:met,partial:some};
}
function polMetricsHTML() {
  const stats = state.policies?.stats || {};
  const counts=polFormalCounts(stats);
  const metrics = polMetrics.map(m => m[0]==="textRate" && !stats.textTotal && Number.isFinite(stats.inclusiveRate)
    ? ["inclusiveRate","含部分覆盖","paper","完全覆盖和部分覆盖的核对项数除以全部正式核对项数"] : m);
  return metrics.map(([key,label,sign,hint]) => {
    const text = key === "textRate";
    const value = text ? polPercent(polTextRate(stats)) : ["rate","inclusiveRate"].includes(key) ? polPercent(stats[key]) : stats[key] ?? 0;
    const summary = text && polTextRate(stats) !== null ? "。" + polTextCount(stats) : "";
    const ratio=text && stats.textTotal ? [stats.textCovered,stats.textTotal] :
      counts?.total && Number.isFinite(stats[key]) && ["rate","inclusiveRate"].includes(key)
        ? [counts.full+(key==="inclusiveRate"?counts.partial:0),counts.total] : null;
    return `<button type="button" class="pol-metric" ${attr("pol-metric", key)}
      title="${esc(hint+summary)}" aria-pressed="${polFilter.metric === key}">
      <span class="pol-icon">${icon(sign,21)}</span>
      <span class="pol-kpi"><span>${label}</span><strong>${esc(value)}</strong>
      ${ratio?`<small>${esc(ratio.join(" / "))} 项</small>`:""}</span></button>`;
  }).join("");
}

function polFilters() {
  const rows = polRows(), ids = new Set(rows.flatMap(polExternals));
  const values = getter => [...new Set(rows.map(getter).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"zh-CN"));
  const versions = [["all","全部版本（含历史）"],...values(polAIState).map(s=>["ai-"+s,"AI 判断 · "+s]),
    ...values(polStatus).map(s=>[s,"原登记 · "+s])];
  const coverage = values(polFormalStatus);
  if (rows.some(polHasText)) coverage.push(["text","已对照文本"],["text-gap","有文本差异"]);
  const external = files("external").filter(f => ids.has(f.id)).map(f=>[f.id, f.title + " · " + uiEdition(f.version, f.displayVersion)]);
  const field = (key, label, placeholder, choices) =>
    `<select id="pol-${key}" data-pol-filter="${key}" aria-label="${label}">${options([["",placeholder],...choices], polFilter[key])}</select>`;
  return `<div class="pol-filters">
    <label class="pol-find">${icon("search",17)}<input type="search" id="pol-search"
      aria-label="搜索制度" maxlength="180" placeholder="搜索制度名称、责任部门或关键词" value="${esc(polFilter.q)}"></label>
    ${field("dept","责任部门","责任部门",values(polDepartment))}
    ${field("version","版本状态","版本状态",versions)}
    ${field("cover","覆盖状态","覆盖状态",coverage)}
    ${field("external","匹配外规","匹配外规",external)}
    ${button("pol-reset","清除筛选","","link mini")}
  </div>`;
}

function policyPage() {
  // 制度或对照批次有变化时，清掉已经失效的筛选条件。
  const ids = JSON.stringify(polRows().map(p=>[p.id,p.batches,p.coverage,p.textCompared,p.textTotal,p.textGaps,polAIState(p)]));
  if (polFileSet !== ids) {
    polFileSet = ids;
    polFilter = polDefault();
  }
  const tools = button("intake","上传制度","up","light","internal") +
    button("paste","粘贴文字","edit","light","internal") +
    button("pol-versions","版本管理","history","light") +
    button("pol-check","发起覆盖检查","split","primary");
  return `<section id="policies">
    ${header("内部制度中心","上传或粘贴制度后发起覆盖检查。点击 AI 的版本判断可查看依据。",tools)}
    <div class="pol-stats" aria-label="制度概览">${polMetricsHTML()}</div>
    <section class="pol-shelf" aria-label="制度清单">
      ${polFilters()}
      <div class="pol-rowbar"><div class="pol-summary"><h2>制度清单</h2><span id="pol-count" role="status"></span>
        ${button("pol-help","版本与覆盖率说明","info","link mini")}</div>
        <div class="pol-actions"><span id="pol-chosen"></span>
          ${button("pol-clear","取消勾选","","link mini")}
          ${button("batch-ask","提问所选","chat","link mini")}
          ${button("pol-check","批量匹配外规","","light mini","batch")}
        </div></div>
      <div id="pol-results"></div>
    </section>
  </section>`;
}

function polFilterRows() {
  const f=polFilter, q=riSearchKey(f.q);
  return polRows().filter(p => {
    if (!f.version && p.latest === false) return false;
    if (f.version && f.version !== "all" && f.version !== polStatus(p) && f.version !== "ai-"+polAIState(p)) return false;
    if (f.dept && f.dept !== polDepartment(p)) return false;
    if (f.cover === "text") {
      if (!polHasText(p)) return false;
    } else if (f.cover === "text-gap") {
      if (!p.textGaps) return false;
    } else if (f.cover && f.cover !== polFormalStatus(p)) return false;
    if (f.external && !polExternals(p).includes(f.external)) return false;
    if (f.metric === "matched" && !p.matched) return false;
    if (f.metric === "revise" && !polNeedsFix(p)) return false;
    if (["rate","inclusiveRate"].includes(f.metric) && !Number.isFinite(p.rate)) return false;
    if (f.metric === "textRate" && polTextRate(p) === null) return false;
    if (f.metric === "high" && !p.high) return false;
    if (!q) return true;
    const terms=[p.title,p.number,polEdition(p),p.issuer,polDepartment(p),p.topic,p.profile?.topic,
      p.profile?.title,p.profile?.version,...(p.tags || [])];
    return terms.some(v=>riSearchKey(v).includes(q));
  });
}

function polStatusHTML(p, ai=false) {
  const label = ai ? polAIState(p) : polStatus(p);
  const tone = label === "现行" ? " pol-good" : ["依据不足","待核实"].includes(label) ? " pol-warn" : "";
  return `<span class="pol-status${tone}">${ai ? "AI " : "登记 "}${esc(label)}</span>`;
}

function polDecisionLink(p) {
  if (!polAIState(p)) return "";
  return `<button class="pol-ai" type="button" ${attr("pol-decision",p.id)}
    aria-label="查看${esc(p.title)}的 AI 版本判断依据" title="查看 AI 判断依据">${polStatusHTML(p,true)}${icon("chevron",13)}</button>`;
}

function polDecision(p) {
  const v = p?.versionDecision;
  if (!v?.state) return;
  const evidence = (Array.isArray(v.evidence) ? v.evidence : []).filter(e=>e?.quote || e?.source).map(e=>{
    let link = "";
    try {
      const url = new URL(e.url);
      if (["https:","http:"].includes(url.protocol) && !url.username && !url.password) {
        link = `<a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">查看来源 ↗</a>`;
      }
    } catch { /* 本地材料无需网址。 */ }
    return `<li><strong>${esc(e.source || "制度原文")}</strong>${link}
      ${e.quote ? `<blockquote>${esc(e.quote)}</blockquote>` : ""}</li>`;
  }).join("");
  const dates = [v.day && "评估日 "+v.day,v.effective && "生效 "+v.effective,v.until && "失效 "+v.until].filter(Boolean);
  modal("AI 版本判断",`<div class="pol-guide"><h3>${esc(p.title)} · ${esc(polEdition(p))}</h3>
    <div class="pol-version-info">${polStatusHTML(p,true)}${esc(dates.join(" · "))}</div>
    <p>${esc(v.reason || "本次未提供判断理由。")}</p>
    <h4>判断依据</h4>${evidence ? `<ol>${evidence}</ol>` : "<p>本次没有可展示的引文。</p>"}
    <h4>原始登记</h4><p>${esc([polStatus(p),p.effective && "生效 "+p.effective,p.until && "失效 "+p.until].filter(Boolean).join(" · "))}</p>
    <p class="sub">AI 判断针对本次评估日和所用资料，保留原始登记信息。</p></div>`,
    button("close","关闭","","light")+button("material","查看制度原文","book","primary",p.id));
}

function polHelp() {
  const stats = state.policies?.stats || {};
  const text = polTextRate(stats), c=polFormalCounts(stats);
  modal("版本与覆盖率说明",`<div class="pol-guide">
    <h4>正式覆盖率 · ${polPercent(stats.rate)}</h4>
    <p>完全满足的核对项数 ÷ 全部正式核对项数。部分满足、待补证和未满足的项仍计入分母。</p>
    ${c?.total&&Number.isFinite(stats.rate)?`<p class="pol-example">完全满足 ${c.full} 项，共 ${c.total} 项。</p>`:""}
    <h4>含部分覆盖 · ${polPercent(stats.inclusiveRate)}</h4>
    <p>分母相同，在完全满足的基础上加计部分满足的项。部分满足的要求仍需跟进。</p>
    ${c?.total&&Number.isFinite(stats.inclusiveRate)?`<p class="pol-example">完全满足 ${c.full} 项 ＋ 部分满足 ${c.partial} 项，共覆盖 ${c.full+c.partial} / ${c.total} 项。</p>`:""}
    <p>同一外规按核对项去重。一个核对项可能涉及多份制度，各制度的项数不能直接相加。</p>
    <h4>AI 版本判断</h4><p>发起覆盖检查时，AI 根据可用资料判断制度在评估日是否现行。点击版本栏的 AI 标签可查看日期、理由和引文。原始登记单独保留。</p>
    ${text !== null ? `<h4>文本覆盖率 · ${polPercent(text)}</h4><p>仅对照上传条文，按完全覆盖的核对项数除以核对项总数单独计算。依据不足的项仍计入总数。</p>
      <p class="pol-example">${esc(polTextCount(stats))}。</p>` : ""}
    <p class="sub">“—”表示暂无可计算的结果。0% 表示已有对照，但没有完全覆盖的核对项。</p></div>`,
    button("close","知道了","","primary"));
}

function polCoverage(p) {
  const status = polFormalStatus(p);
  const color = ({"充分覆盖":"pol-good","部分覆盖":"pol-warn","需修订":"pol-bad"})[status] || "";
  const percent=Number.isFinite(p.rate) ? `<span>${polPercent(p.rate)}</span>` : "";
  const progress = percent ? `<progress aria-label="${esc(p.title)}的覆盖率" value="${esc(p.rate)}" max="100"></progress>` : "";
  const detail = Number.isFinite(p.inclusiveRate) && p.inclusiveRate!==p.rate ?
    `<small class="pol-suggested">含部分覆盖 ${polPercent(p.inclusiveRate)}</small>` : "";
  return `<div class="pol-cover ${color}"><div><span>${esc(status)}</span>${percent}</div>${progress}${detail}</div>`;
}

function polTextSummary(p) {
  if (!polHasText(p)) return "";
  const rate=polTextRate(p);
  if (rate !== null) return `<div class="pol-text-summary"><span>文本覆盖率 ${polPercent(rate)}</span>
    ${p.textGaps > 0 ? `<span>差异 ${esc(p.textGaps)} 项</span>` : ""}
    <small>${esc(polTextCount(p))}</small></div>`;
  if (!p.textCompared) return '<div class="pol-text-summary"><span>文本对照暂无结论</span></div>';
  const gaps = Number.isFinite(p.textGaps) ? `<span>差异 ${esc(p.textGaps)} 项</span>` : "";
  return `<div class="pol-text-summary"><span>文本对照 ${esc(p.textCompared)} 项</span>${gaps}</div>`;
}

function polMatchLinks(p) {
  const links = [];
  for (const [count,textOnly] of [[p.matched,false],[p.textExternals?.length,true]]) {
    if (!count) continue;
    const candidates = state.policies.batches?.filter(b=>!b.outdated && !!b.textOnly===textOnly && p.batches?.includes(b.id)) || [];
    const batch = candidates.find(b=>b.external===polFilter.external) || candidates[0];
    const action = batch ? attr("pm-ref",batch.id+"|"+p.id) : attr("pol-view",p.id);
    const label = textOnly ? "文本" : "正式";
    links.push(`<button class="pol-ref" type="button" ${action} title="查看${label}对照">${label} ${esc(count)} 份</button>`);
  }
  return links.join("") || "—";
}

function polRow(p, versions) {
  const linked=polHasBatch(p);
  const topic = p.topic || p.profile?.topic || p.number || "";
  const department = polDepartment(p);
  const suggestion = !p.issuer && p.profile?.department;
  const editor = linked && polNeedsFix(p) ? button("pol-revise","发起修订","","link mini",p.id) :
    button("pol-start",linked ? "重新匹配" : "匹配外规","","link mini",p.id);
  const gap = p.gaps > 0 ? `<span class="pol-gap ${p.high ? "pol-bad" : "pol-warn"}">${esc(p.gaps)} 项</span>` :
    linked && Number.isFinite(p.rate) ? "0 项" : "—";
  return `<tr class="${selectIds.has(p.id) ? "pol-picked" : ""}">
    <td><input type="checkbox" name="pol-choice" aria-label="选择 ${esc(p.title)} ${esc(polEdition(p))}"
      value="${esc(p.id)}" ${selectIds.has(p.id) ? "checked" : ""}></td>
    <td class="pol-name"><button type="button" ${attr("material",p.id)} title="查看原文">
      <span class="pol-icon">${icon("book",18)}</span><span>${esc(p.title)}${topic ? `<small>${esc(topic)}</small>` : ""}</span></button>
      ${polTextSummary(p)}</td>
    <td data-label="责任部门">${esc(department)}${suggestion ? '<small class="pol-suggested">AI 建议</small>' : ""}</td>
    <td data-label="版本"><button class="pol-edition" type="button" ${attr("pol-versions",p.id)}
      title="查看并管理 ${versions} 个版本"><span>${esc(polEdition(p))}</span>${icon("chevron",13)}</button>
      ${polDecisionLink(p) || polStatusHTML(p)}
      ${p.latest === false ? '<small class="pol-suggested">历史记录</small>' : ""}</td>
    <td data-label="生效日期">${esc(p.versionDecision?.effective || p.effective || "—")}
      ${p.versionDecision?.effective ? '<small class="pol-suggested">AI 判断</small>' : p.effective ? '<small class="pol-suggested">原登记</small>' : ""}</td>
    <td data-label="正式覆盖">${polCoverage(p)}</td>
    <td data-label="匹配外规">${polMatchLinks(p)}</td>
    <td data-label="正式差异">${gap}${p.high ? `<small class="pol-high">高风险 ${esc(p.high)} 项</small>` : ""}</td>
    <td class="pol-ops"><div>
      ${linked ? button("pol-view",polPastOnly(p) ? "历史匹配" : "查看匹配","","link mini",p.id) : button("material","查看原文","","link mini",p.id)}
      ${p.sample ? "" : button("pol-supplement","补充信息","","link mini",p.id)}
      ${editor}</div></td></tr>`;
}

function polTable(rows) {
  const groups=polGroups();
  const totalPages=Math.ceil(rows.length/polLimit);
  const start=(polFilter.page-1)*polLimit;
  const page=rows.slice(start,start+polLimit);
  return `<table class="pol-table" aria-label="制度及外规匹配情况">
    <thead><tr><th><input id="pol-all" type="checkbox" aria-label="全选当前页"></th>
    <th>制度名称</th><th>责任部门</th><th>版本</th><th>生效日期</th><th>正式覆盖</th><th>匹配外规</th><th>正式差异</th><th>操作</th></tr></thead>
    <tbody>${page.map(p=>polRow(p, groups.get(polSeries(p)).length)).join("")}</tbody></table>
    ${totalPages>1 ? `<nav class="pol-pager" aria-label="制度清单翻页">
    ${button("pol-page","上一页","back","light mini","-1",polFilter.page===1)}
    <span>${polFilter.page} / ${totalPages}</span>
    ${button("pol-page","下一页","next","light mini","1",polFilter.page===totalPages)}</nav>` : ""}`;
}

function policySyncSelection() {
  if (!$("policies")) return;
  const selected=polSelected(), boxes=$all('#pol-results [name="pol-choice"]');
  let visible=0;
  for (const box of boxes) {
    box.checked = selectIds.has(box.value);
    box.closest("tr").classList.toggle("pol-picked",box.checked);
    if (box.checked) visible++;
  }
  const n=selected.length, all=$("pol-all");
  if (all) {
    all.checked = visible>0 && visible===boxes.length;
    all.indeterminate = visible>0 && visible<boxes.length;
  }
  $("pol-chosen").textContent = n ? `已选 ${n} 份` + (n>visible ? `（含其他页或版本 ${n-visible} 份）` : "") : "";
  for (const b of $all('#policies [data-do="pol-clear"], #policies [data-do="batch-ask"]')) b.hidden=!n;
  const batch=document.querySelector('#policies [data-id="batch"]');
  batch.disabled = !polRows().length;
}

function redrawPolicies() {
  if (!$("policies")) return;
  const rows=polFilterRows(), f=polFilter;
  f.page=Math.max(1,Math.min(f.page,Math.ceil(rows.length/polLimit)));
  const filter=f.metric==="inclusiveRate" ? ["inclusiveRate","含部分覆盖"] : polMetrics.find(([key])=>key===f.metric);
  $("pol-count").textContent = [filter?.[1], f.version ? "共 "+rows.length+" 个版本" : "共 "+rows.length+" 份"].filter(Boolean).join(" · ");
  for (const b of $all("#policies .pol-metric")) b.setAttribute("aria-pressed", String(f.metric === b.dataset.id));
  const reset=document.querySelector('#policies [data-do="pol-reset"]');
  reset.disabled=!(f.metric || f.q || f.dept || f.cover || f.version || f.external);
  $("pol-results").innerHTML=rows.length ? polTable(rows) : polRows().length ?
    empty("search","未找到匹配的制度","试试其他关键词或清除筛选。",button("pol-reset","查看全部","","light mini")) :
    empty("book","还没有内部制度","上传文件或粘贴正文，保存后可匹配相关外规。",
      button("intake","上传制度","up","primary","internal")+button("paste","粘贴文字","edit","link","internal"));
  policySyncSelection();
}

function polChoose(ids) {
  if (ids.size > polLimit && ids.size >= selectIds.size) {
    toast("每次最多匹配 12 份制度。请分批选择。",true);
    policySyncSelection();
    return;
  }
  rememberQuery();
  rangeSelect([...ids]);
  policySyncSelection();
}

function policyMount() {
  const el=$("policies");
  if (!el) return;
  const search=$("pol-search");
  search.oninput=search.oncompositionend=e=>{
    if (e.isComposing) return;
    polFilter.q=search.value;
    polFilter.page=1;
    redrawPolicies();
  };
  el.onchange=e=>{
    const box=e.target;
    if (box.dataset.polFilter) {
      polFilter[box.dataset.polFilter]=box.value;
      polFilter.page=1;
      redrawPolicies();
    } else if (box.id==="pol-all" || box.name==="pol-choice") {
      const ids = new Set(polSelected());
      const inputs = box.id==="pol-all" ? $all('#pol-results [name="pol-choice"]') : [box];
      for (const item of inputs) box.checked ? ids.add(item.value) : ids.delete(item.value);
      polChoose(ids);
    }
  };
  redrawPolicies();
}

function polHistoryRow(p) {
  const advice = p.profile || {};
  const suggestions = [
    advice.title && advice.title!==p.title && "制度名称 "+advice.title,
    advice.version && advice.version!==p.version && "版本 "+advice.version,
    !p.effective && advice.effective && "生效日期 "+advice.effective,
    !p.issuer && advice.department && "责任部门 "+advice.department,
  ].filter(Boolean);
  return `<div class="pol-version">
    <div class="pol-version-info"><strong>${esc(polEdition(p))}</strong>${polDecisionLink(p)}${polStatusHTML(p)}
      <span>${p.effective ? "生效 "+esc(p.effective) : "生效日期未登记"}${p.until ? " · 失效 "+esc(p.until) : ""}</span>
      ${p.verification ? badge("已登记核实","green") : ""}</div>
    <div class="pol-notes">${esc([p.issuer,p.number,p.filename,p.created && "收录于 "+fmt(p.created)].filter(Boolean).join(" · "))}</div>
    ${polTextSummary(p)}
    ${suggestions.length ? `<div class="pol-notes">AI 建议 · ${esc(suggestions.join(" · "))}</div>` : ""}
    <div class="pol-actions">
      ${button("material","查看原文","","link mini",p.id)}
      ${button("download","下载原件","","link mini",p.id)}
      ${p.sample ? "" : button("pol-supplement","补充信息","","link mini",p.id)}
      ${p.sample ? "" : button("qc-register-form","手动登记版本","","link mini",p.id)}
      ${polHasBatch(p) ? button("pol-view",polPastOnly(p) ? "历史匹配" : "查看匹配","","link mini",p.id) : ""}
      ${button("pol-start",polHasBatch(p) ? "重新匹配" : "匹配外规","","link mini",p.id)}
    </div>
  </div>`;
}

function polVersions(id) {
  const list=[...polGroups().values()];
  const chosen=list.find(group=>group.some(p=>p.id===id));
  const groups=chosen ? [chosen] : list;
  const cards=groups.map(group=>{
    const head=group.find(p=>p.latest) || group[0];
    return `<details class="pol-history"${groups.length===1 ? " open" : ""}>
      <summary>${esc(head.title)}<span>${group.length} 个版本</span></summary>
      ${group.map(polHistoryRow).join("")}</details>`;
  }).join("");
  modal("版本管理",`<p class="sub">同一项目内的同名制度归为一组。匹配外规时，AI 会自动判断版本效力。点击 AI 标签可查看判断依据。</p>
    ${groups.length>1 ? '<input type="search" id="pol-find-version" aria-label="查找版本" placeholder="搜索制度名称、部门或版本">' : ""}
    <div class="pol-versions">${cards}</div><p id="pol-no-version" class="sub" ${groups.length?"hidden":""}>暂无符合条件的制度。</p>`,
    button("close","关闭","","light")+button("intake","上传新版","up","primary","internal"),"wide");
  const input=$("pol-find-version");
  if (input) input.oninput=()=>{
    const q=riSearchKey(input.value);
    let count=0;
    for (const [i,d] of $all(".pol-history").entries()) {
      d.hidden=!!q && !groups[i].some(p=>[p.title,p.number,polDepartment(p),polEdition(p),polStatus(p)].some(t=>riSearchKey(t).includes(q)));
      if (!d.hidden) count++;
    }
    $("pol-no-version").hidden=count>0;
  };
}

function policyAction(action,id) {
  switch (action) {
    case "pol-supplement":
      return polSupplement(id);
    case "pol-save-info":
      return polSaveInfo(id);
    case "pol-help":
      return polHelp();
    case "pol-decision":
      return polDecision(polRows().find(p=>p.id===id));
    case "pol-page":
      polFilter.page+=Number(id);
      redrawPolicies();
      $("pol-results").scrollIntoView({block:"nearest"});
      return;
    case "pol-metric":
    case "pol-reset": {
      const active=polFilter.metric;
      polFilter=polDefault();
      if (action==="pol-metric" && id!=="total" && id!==active) polFilter.metric=id;
      $("pol-search").value="";
      for (const field of $all("#policies [data-pol-filter]")) field.value="";
      redrawPolicies();
      return;
    }
    case "pol-versions":
      return polVersions(id);
    case "pol-clear":
      return polChoose(new Set());
    case "pol-check":
      return policyMatch(polSelected());
    case "pol-start":
      return policyMatch([id]);
    case "pol-view":
    case "pol-revise":
      return openPolicyMatrix(id, action==="pol-revise");
  }
}
