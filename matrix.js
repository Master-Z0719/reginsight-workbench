"use strict";
// 整个批次共用一份对照结果。筛选只改变本页视图，不修改原记录或再次请求模型。
let mxView = null;
const mxPageSize = 20;
const mxFailure = "复核未完成";
const mxStatuses = ["满足", "部分满足", "未满足", "待补证", mxFailure];
const mxLevels = ["高", "中", "低", "待评估"];
// 文本对照和正式结论分别取值。原始记录始终保留，导出也使用同一套文本口径。
const mxTextLabels = new Map([["满足","文本覆盖"], ["部分满足","部分覆盖"], ["未满足","条文冲突"],
  ["未见相关条文","未见相关条文"], ["依据不足","依据不足"],[mxFailure,mxFailure]]);
const mxTextStatus = row => row.unavailable ? mxFailure : mxTextLabels.get(row.textStatus) || "依据不足";
const mxTextLevel = row => mxLevels.includes(row.textLevel) ? row.textLevel : "待评估";
const mxTextScope = batch => batch.versionNote || "本批次只对照上传文本。正式覆盖结论需有评估日有效的制度版本支持。";
const mxTextFields = row => ({
  current: row.current || row.evidence?.find(e => e.quote)?.quote ||
    (row.textStatus === "未见相关条文" ? "在所选文本中未找到相关条文" : "暂无可引用的内规条文"),
  gap: row.gap || (row.textStatus === "满足" ? "所引条文已覆盖" : "未能确定具体差异"),
  advice: row.advice || (row.textStatus === "满足" ? "无需修改" : "暂无具体建议"),
});
const mxFormalStatus = row => row.unavailable ? mxFailure : mxStatuses.includes(row.status) ? row.status : "待补证";
const mxStatus = row => mxView.batch.textOnly ? mxTextStatus(row) : mxFormalStatus(row);
// 保留原始筛选值；有具体分析时用中性结论，不将证据局限显示成人工待办。
const mxExplained = row => !row.unavailable && row.status === "待补证" && row.reviewState!=="需补证" && !!(row.current?.trim() || row.gap?.trim());
const mxFormalLabel = row => mxExplained(row) ? "依据不足" : mxFormalStatus(row);
const mxPendingLabel = rows => rows.some(mxExplained) ? "依据不足" : "待补证";
const mxLevel = row => mxView.batch.textOnly ? mxTextLevel(row) : mxLevels.includes(row.level) ? row.level : "待评估";
const mxGap = row => !mxView.batch.textOnly && ["部分满足", "未满足"].includes(row.status);
const mxMapped = row => row.mapped ?? !!row.evidence?.length;
// 新批次可按制度、流程、系统及控制点分多项工作。旧批次仍可只含 task。
const mxTasks = row => row.tasks?.length ? row.tasks : row.task ? [row.task] : [];
const mxRemediation = row => row.remediation || (!mxTasks(row).length ? "待生成" :
  mxTasks(row).every(t => t.status === "已完成") ? "待验证" :
  mxTasks(row).some(t => t.progress || t.status === "进行中") ? "整改中" : "待执行");
const mxPending = row => mxGap(row) && !mxTasks(row).length && (!row.focus||row.focus.kind==="action");
const mxStages = ["待生成","待执行","整改中","待验证","已验证","已处理"];
const mxTaskLink = t => "#tasks/" + encodeURIComponent(t.project) + "/" + encodeURIComponent(t.id);
const mxTaskState = t => t.status === "待复核" || (t.status==="已完成" && t.verification?.verdict!=="通过") ? "待验证" : t.status;
const mxProgress = t => Math.max(0, Math.min(100, Number(t.progress) || (t.status === "已完成" ? 100 : 0)));
const mxStageColor = stage => stage === "已验证" ? "green" : stage === "待验证" ? "amber" : "";
const mxRank = level => level === "待评估" ? "风险待评估" : level + (mxView.batch.textOnly ? "风险提示" : "风险");
const mxStatusLabel = row => badge(mxView.batch.textOnly ? mxTextStatus(row) : mxFormalLabel(row),
  ({"满足":"green","部分满足":"amber","未满足":"red","文本覆盖":"green","部分覆盖":"amber",
    "条文冲突":"red","未见相关条文":"amber"})[mxStatus(row)] || "");
const mxRiskLabel = row => !mxGap(row) && mxLevel(row) === "待评估" ? "" : badge(mxRank(mxLevel(row)),
  ({"高":"red","中":"amber","低":"green"})[mxLevel(row)] || "");
const mxPolicyName = p => [p.title, p.version && uiEdition(p.version)].filter(Boolean).join(" · ");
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
    <span>按整批${batch.controlReview?"独立核对项":"监管重点"}计算，筛选不影响比例。</span>
  </div>`;
}

// Same scope as task reconciliation. Keep text-only results and formal assessments separate.
function mxScopeKey(b) {
  return JSON.stringify([b.external,b.version||"",b.project||"",b.day,!!b.textOnly,
    b.policies.map(p=>[p.id,p.version||""]).sort((a,c)=>a[0].localeCompare(c[0]))]);
}
function mxPrevious(b) {
  if (!b.external || !b.day || typeof pmBatches!=="function") return;
  const batches=pmBatches(), pos=batches.findIndex(v=>v.id===b.id);
  if (pos<0) return;
  const key=mxScopeKey(b);
  return batches.slice(pos+1).find(v=>mxScopeKey(v)===key);
}
function mxCompareButton(b) {
  const prior=mxPrevious(b);
  return prior ? `<button type="button" class="btn link mini mx-compare-btn" ${attr("mx-compare",b.id)}
    title="比较同一评估日、外规和内规版本的上一批（${esc(fmt(prior.created))}）">与上批比较</button>` : "";
}
function mxHistoryActions(b) {
  return mxCompareButton(b)+`<details class="mx-batch-more" name="mx-batch-menu">
    <summary title="更多批次操作">更多</summary>
    ${button("pm-delete","删除批次","trash","light mini danger",b.id)}</details>`;
}
function mxReturnToTask(b,r) {
  const recent=typeof tiRecent!=="undefined" && tiRecent;
  const src=recent?.t?.source;
  if (!src || src.batch!==b.id || (src.row!==r.id && !r.focus?.members?.includes(src.row))) return "";
  return `<a class="textlink" href="${esc(taskHref(recent.p,recent.t))}">${icon("back",15)} 返回 ${esc(recent.t.code)}</a>`;
}
if (typeof document!=="undefined" && document.addEventListener) {
  document.addEventListener("click",e=>{
    const current=document.querySelector(".mx-batch-more[open]");
    if (current && !current.querySelector("summary").contains(e.target)) current.open=false;
    const jump=e.target.closest(".mx-comparison a");
    if (jump && jump.hash===location.hash) finishModal();
  });
  document.addEventListener("keydown",e=>{
    if (e.key!=="Escape") return;
    const current=document.querySelector(".mx-batch-more[open]");
    if (current) {current.open=false;current.querySelector("summary").focus();}
  });
}
// A display number may be reused for a different obligation after a split or merge.
// Compare only unique matches, keeping unmatched records on their own side.
function mxAnchor(row) {
  const normalize=s=>String(s||"").normalize("NFKC").trim().replace(/\s+/g," ");
  const quotes=(row.quotes||[]).map(normalize).filter(Boolean).sort();
  if (!quotes.length && row.requirement) quotes.push(normalize(row.requirement));
  if (!quotes.length) return "";
  return JSON.stringify([[...(row.factIds||[])].sort(),quotes]);
}
function mxOutcome(batch,row) {
  const verdict=batch.textOnly?mxTextStatus(row):mxFormalLabel(row);
  const risk=batch.textOnly?mxTextLevel(row):row.level;
  const trend=row.risk?.usable && row.risk.trend;
  return [verdict,["高","中","低"].includes(risk)?risk+"风险":"",
    trend?`本期 ${trend.current.cases} 宗，前期 ${trend.previous.cases} 宗`:""].filter(Boolean).join(" · ");
}
// A fixed total can hide a change in the actual cases. Compare the saved sets
// only when complete. A missing assessment is not a zero.
function mxTrendKey(row) {
  const risk=row.risk,trend=risk?.trend;
  if(!trend || !risk.usable)return "";
  const canon=ids=>[...new Set(ids||[])].sort();
  const p=trend.period||{};
  return JSON.stringify([risk.feedRevision,p.start,p.end,p.previousStart,p.previousEnd,
    canon(trend.current?.caseIds),canon(trend.previous?.caseIds),canon(trend.facts),canon(trend.topics)]);
}
function mxTrendDelta(oldRow,newRow) {
  const a=oldRow.risk||{},b=newRow.risk||{};
  const old=a.trend||{},now=b.trend||{};
  if(!a.usable&&!b.usable)return null;
  if(!a.usable||!b.usable)return {unavailable:(a.usable?"本批":"上批")+"未取得可比处罚数据，不能按 0 宗计算。"};
  const windowKeys=["start","end","previousStart","previousEnd"];
  const dates=windowKeys.every(k=>old.period?.[k]&&now.period?.[k]);
  const window=dates?windowKeys.every(k=>old.period[k]===now.period[k]):null;
  const feed=a.feedRevision&&b.feedRevision?a.feedRevision===b.feedRevision:null;
  function diff(left,right){
    const x=new Set(left),y=new Set(right);
    return {added:[...y].filter(v=>!x.has(v)),removed:[...x].filter(v=>!y.has(v)),
            same:[...x].filter(v=>y.has(v))};
  }
  const facts=Array.isArray(old.facts)&&Array.isArray(now.facts)?diff(old.facts,now.facts):null;
  const periods=["current","previous"].map((key,i)=>{
    const x=old[key],y=now[key],label=i?"前期":"本期";
    const complete=v=>v&&Array.isArray(v.caseIds)&&v.caseIds.every(id=>typeof id==="string" && id)
      && new Set(v.caseIds).size===v.cases;
    if(feed!==true||!complete(x)||!complete(y))return {key,label,unknown:true};
    return {key,label,...diff(x.caseIds,y.caseIds)};
  });
  return {window,feed,facts,periods};
}
function mxChangeEvidence(before,after,left,right,library) {
  if(mxTrendKey(left)===mxTrendKey(right) && mxOutcome(before,left)===mxOutcome(after,right))return "";
  const delta=mxTrendDelta(left,right);
  if(!delta)return "";
  const a=left.risk||{}, b=right.risk||{};
  const context=(batch,row,label)=>{
    const r=row.risk||{}, span=r.trend?.period;
    const days=span?.start&&span?.end?`本期 ${span.start} 至 ${span.end} · 前期 ${span.previousStart} 至 ${span.previousEnd}`:"";
    const reason=[r.matchReason,r.assessmentNote||(!r.usable&&r.state),r.impactReason].filter(Boolean).join(" ");
    const topics=(r.trend?.topics||[]).join("、");
    return `<section><b>${label} · ${esc(fmt(batch.created))}</b><small>${esc(days)}</small>
      ${topics?`<small>主题　${esc(topics)}</small>`:""}<p>${esc(reason||"本批未记录具体匹配理由。")}</p>
      ${r.usable?`<a class="textlink" href="#penalty/linked/${encodeURIComponent(batch.id)}/${encodeURIComponent(row.id)}">查看${label}案例 ↗</a>`:""}</section>`;
  };
  const rationale=`<details><summary>两批匹配理由与统计日期</summary>
    <div class="mx-pair">${context(before,left,"上批")}${context(after,right,"本批")}</div></details>`;
  if(delta.unavailable)return `<div class="mx-proof">${esc(delta.unavailable)}${rationale}</div>`;
  const {window,feed,facts,periods}=delta;
  const setChanged=facts&&(facts.added.length||facts.removed.length);
  const changed=periods.some(x=>!x.unknown&&(x.added.length||x.removed.length));
  if(!changed && !setChanged && mxTrendKey(left)===mxTrendKey(right))return "";
  const summary=[window===true?"统计日期相同":window===false?"统计日期有变化":"统计日期不完整",
    feed===true?"模拟处罚库版本相同":feed===false?"模拟处罚库版本已变化":"未记录处罚库版本",
    setChanged?"匹配的处罚事实有变化":facts?"匹配事实相同":"缺少匹配事实清单"].join("，")+"。";
  const factList=(label,values)=>!values?.length?"":`<div class="mx-fact"><span>${label}</span>
    <div>${values.map(v=>`<p>${esc(v)}</p>`).join("")}</div></div>`;
  const outcomes=periods.map(x=>{
    if(x.unknown)return `<p>${x.label}未能逐案对齐，${feed===true?"保存的案例编号不完整。":"无法核实两批编号指向同一案件。"}</p>`;
    const {added,removed,same,label}=x;
    if(!added.length&&!removed.length)return `<p>${label}案例一致，共 ${same.length} 宗。</p>`;
    const show=(label,ids,risk)=>!ids.length?"":`<div><b>${label} · ${ids.length} 宗</b>
      ${ids.map(id=>{
        const records=library?.meta?.revision===risk.feedRevision?library.rows.filter(d=>d.case_id===id):[];
        const details=[...new Set(records.map(d=>d.published+"　"+d.facts))];
        return `<p><span>${esc(id)}</span> ${esc(details.join(" / "))}</p>`;
      }).join("")}</div>`;
    const n=added.length-removed.length;
    return `<details class="mx-case-delta"><summary>${label}${!n?"总数相同":n>0?"多 "+n+" 宗":"少 "+(-n)+" 宗"} · 共同 ${same.length} 宗 · 新纳入 ${added.length} 宗 · 移出 ${removed.length} 宗</summary>
      ${show("仅上批纳入",removed,a)}${show("仅本批纳入",added,b)}
      ${same.length?`<p>两批均纳入　${esc(same.join("、"))}</p>`:""}</details>`;
  }).join("");
  const limitation=window===true&&feed===true&&setChanged?"两批选取的案例范围不同，不能据此判断实际风险升降。":
    window===false||feed===false?"日期或数据版本发生变化，不能把差额归因于单一因素。":
    !setChanged&&changed?"现有记录不足以解释为何选取了不同案例，请核对下方匹配理由。":"";
  return `<div class="mx-proof"><strong>处罚统计为何不同</strong><p>${esc(summary)}</p>
    ${factList("仅上批匹配",facts?.removed)}${factList("仅本批匹配",facts?.added)}${outcomes}
    ${limitation?`<small>${esc(limitation)}</small>`:""}${rationale}</div>`;
}
function mxCompareRows(before,after) {
  const unique=b=>{
    const map=new Map();
    for (const r of b.rows) {
      const k=mxAnchor(r);
      if (k) map.set(k,map.has(k)?null:r);
    }
    return map;
  };
  const prev=unique(before), next=unique(after);
  const paired=new Set(), changed=[], added=[];
  for (const r of after.rows) {
    const key=mxAnchor(r), prior=prev.get(key);
    if (!prior || !next.get(key)) {added.push(r);continue;}
    paired.add(prior);
    if (mxOutcome(before,prior)!==mxOutcome(after,r) || mxTrendKey(prior)!==mxTrendKey(r)) changed.push([prior,r]);
  }
  return {count:paired.size,changed,added,removed:before.rows.filter(r=>!paired.has(r))};
}
function mxComparison(before,after,library=null,pin="") {
  const {count,changed,added,removed}=mxCompareRows(before,after);
  if(pin)changed.sort((a,b)=>Number(b[1].id===pin)-Number(a[1].id===pin));
  const head=(b,label)=>{
    const c=mxCoverage(b), period=b.riskConfig?.period;
    return `<section><div>${label} · ${esc(fmt(b.created))}</div>
      <strong>${c.label} ${esc(c.rate)}</strong>
      <div>完全覆盖 ${c.full} / ${c.total} 项 · 部分覆盖 ${c.partial} 项</div>
      ${period?.start&&period?.end?`<small>处罚本期 ${esc(period.start)} 至 ${esc(period.end)}</small>`:""}
      <a href="${trUrl(b,"/all")}" class="textlink">查看${label}矩阵 ↗</a></section>`;
  };
  const line=(b,r)=>`<a class="mx-jump" href="${pmRowHref(b.id,r.id)}">${esc(r.id)} ↗</a> ${esc(mxOutcome(b,r))}`;
  const unmatched=(b,rows,label)=>!rows.length?"":`<details><summary>${label} · ${rows.length} 项未一一对应</summary>
    ${rows.map(r=>`<div class="mx-diff-item"><b>${esc(r.title)}</b><div>${line(b,r)}</div></div>`).join("")}</details>`;
  return `<div class="mx-comparison"><h3>${esc(after.title)}</h3>
    <details class="mx-same-scope"><summary>评估日 ${esc(after.day)} · 相同外规及 ${after.policies.length} 份内规版本</summary>
      ${after.policies.map(p=>`<div>${esc(mxPolicyName(p))}</div>`).join("")}</details>
    <div class="mx-pair">${head(before,"上批")}${head(after,"本批")}</div>
    ${added.length||removed.length?block("两批的核对项存在增减或拆分合并，不能只用覆盖率判断整改成效。","warn"):""}
    <h4>对齐 ${count} 项，${changed.length} 项结论、风险或处罚依据有变化</h4>
    ${changed.map(([p,r])=>`<div class="mx-diff-item"><b>${esc(r.title)}</b>
        <div class="mx-pair"><div>上批　${line(before,p)}</div><div>本批　${line(after,r)}</div></div>
        ${mxChangeEvidence(before,after,p,r,library)}</div>`).join("")}
    ${unmatched(after,added,"本批")}${unmatched(before,removed,"上批")}
    <small>按外规原句及已有事实编号逐一匹配。未对齐的条目可能经过拆分或合并，不能据此认定已整改。${before.riskConfig||after.riskConfig?"处罚数据为模拟数据。":""}</small>
  </div>`;
}
async function mxCompare(id) {
  const [batch,pin]=id.split(",");
  const b=pmLookup(batch), prior=b&&mxPrevious(b), page=location.hash;
  if (!prior) return toast("未找到同一评估日和相同版本的上一批结果。",true);
  const [before,after]=await Promise.all([prior,b].map(item=>api("matrix-detail",{id:item.id})));
  if (page!==location.hash) return;
  if (mxScopeKey(before)!==mxScopeKey(after)) return toast("分析范围有变化，请刷新批次后重试。",true);
  let library=null;
  if(state.regLens?.revision && typeof trRead==="function" &&
      after.rows.some(r=>r.risk?.usable && r.risk.feedRevision===state.regLens.revision)){
    try{library=await trRead()}catch{/* Historical identifiers remain available offline. */}
  }
  if(page!==location.hash)return;
  return modal("与上批比较",mxComparison(before,after,library,pin),button("close","关闭","","light"),"wide");
}

function mxExecution(batch) {
  const x=batch.execution;
  if (!x) return "";
  const progress=batch.controlReview ? x.topics+" 个主题 · "+x.checks+" 个核对项" : x.checks+" 个监管重点";
  const steps=["现行内规 "+x.current+" / "+x.selected+" 份",progress];
  if(Number.isFinite(x.factRate)&&x.facts!==x.checks)
    steps.push("按原文事实折算 "+x.factFull+" / "+x.facts+" 完全覆盖（"+x.factRate+"%），同一核对项共用结论");
  steps.push(x.risk,x.taskStatus);
  return '<div class="mx-run" aria-label="本批执行情况"><strong>'+esc(x.mode)+'</strong>'+steps.map(s=>'<span>'+esc(s)+'</span>').join("")+
    (x.failed?'<span class="mx-caution">'+esc(x.failed)+' 项复核未完成，可重新映射。未生成相关任务</span>':"")+'</div>';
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
  gaps: mxGap,
  ...Object.fromEntries(mxStages.map(stage => [stage, row => mxGap(row) && mxRemediation(row) === stage])),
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
  const share = value => n > pending + count(mxFailure) ? Number((100 * value / n).toFixed(1)) + "%" : "—";
  const kind=mxView.batch.controlReview ? "独立核对项" : "监管重点";
  const hint=mxView.batch.controlReview ? "按义务分项核对" : "按 R 编号统计";
  const cards = mxView.batch.textOnly ? [
    ["", kind, "paper", n, hint, "green"],
    ["differences", "文本差异", "split", where(mxModes.differences), "部分覆盖、冲突或未见", "blue"],
    ["文本覆盖", "文本覆盖", "shield", count("文本覆盖"), "所引条文已覆盖", "green"],
    ["部分覆盖", "部分覆盖", "stack", count("部分覆盖"), "仅覆盖部分要求", "amber"],
    ["条文冲突", "条文冲突", "scale", count("条文冲突"), "与外规要求不一致", "red"],
    ["未见相关条文", "未见相关条文", "fileSearch", count("未见相关条文"), "限本批上传文本", "amber"],
    ["依据不足", "依据不足", "checklist", count("依据不足"), "未能判断文本覆盖", "violet"]
  ] : [
    ["", kind, "paper", n, pending ? pending + " 项" + mxPendingLabel(scope) : hint, "green"],
    ["mapped", "已映射", "split", where(mxMapped), "找到内规依据", "blue"],
    ["满足", "满足", "shield", count("满足"), share(count("满足")), "green"],
    ["部分满足", "部分满足", "stack", count("部分满足"), share(count("部分满足")), "amber"],
    ["未满足", "未满足", "fileSearch", count("未满足"), share(count("未满足")), "red"],
    ["high", "高风险差异", "scale", where(mxModes.high), "部分或未满足", "red"],
    ["gaps", "内化任务", "checklist", scope.filter(mxGap).flatMap(mxTasks).length,
      where(mxPending) ? where(mxPending)+" 项差距待生成" : where(mxGap)+" 项差距，已验证 "+where(mxModes["已验证"]), "violet"]
  ];
  return cards.map(([mode, title, symbol, total, detail, hue]) => {
    const selected = mode === (f.mode || f.status);
    return `<button type="button" ${attr("mx-mode",mode)} class="mx-metric mx-${hue}"
      aria-pressed="${selected}" title="${mode ? "筛选" + title : "查看当前制度范围内全部核对项"}">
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
      placeholder="${batch.textOnly ? "搜索编号、条款或差距" : "R / G / T 编号或关键词"}" value="${esc(f.term)}"></label>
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
  const mode = {mapped:"已映射",high:"高风险差异",gaps:"全部整改差距",differences:"文本差异"}[f.mode];
  const pending = mxScope().filter(row => mxStatus(row) === "待补证").length;
  const failed = mxScope().filter(row=>mxStatus(row)===mxFailure).length;
  return `<div class="mx-count"><h2>${batch.textOnly ? "文本对照矩阵" : "对照矩阵"} <small aria-live="polite">${total} 项</small></h2>
      ${selected ? `<button type="button" class="mx-chip" ${attr("mx-all")} title="查看整批制度">${esc(mxPolicyName(selected))}${icon("close",13)}</button>` : ""}
      ${mode ? `<button type="button" class="mx-chip" ${attr("mx-mode", f.mode)}>${mode}${icon("close",13)}</button>` : ""}
      ${pending ? button("mx-mode",mxPendingLabel(mxScope())+" "+pending+" 项","","link","待补证") : ""}
      ${failed ? button("mx-mode",mxFailure+" "+failed+" 项","","link",mxFailure) : ""}
    </div>` + mxTracking();
}

function mxTracking() {
  const {batch,filter:f} = mxView;
  const gaps = mxScope().filter(mxGap);
  if (!gaps.length) return "";
  const filters = mxStages.filter(s=>s!=="已处理"||mxView.batch.rows.some(r=>mxRemediation(r)===s)).map(stage => {
    const n = gaps.filter(mxModes[stage]).length;
    return n || f.mode === stage ? `<button type="button" ${attr("mx-mode",stage)}
      aria-pressed="${f.mode === stage}" title="按差距筛选">${stage} <b>${n}</b></button>` : "";
  }).join("");
  const missing = !batch.outdated && batch.rows.some(mxPending);
  return `<div class="mx-tracking"><span>差距整改</span>${filters}
    ${missing ? button("pm-plan","整批补生成任务","checklist","primary mini",batch.id) : ""}
  </div>`;
}

function mxPointers(row) {
  const tasks = mxTasks(row).filter(t => t.project && t.id && t.code);
  if (!mxGap(row) || !tasks.length) return "";
  return `<div class="mx-pointers">${tasks.slice(0,2).map(t =>
    `<button type="button" ${attr("mx-task",t.id)} title="${esc(t.title)}" aria-label="查看任务 ${esc(t.code)} ${esc(t.title)}">${esc(t.code)}</button>`).join("")}
    ${tasks.length > 2 ? `<span>等 ${tasks.length} 项</span>` : ""}</div>`;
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
  const [current, gap, advice] = textOnly ? ["内规条文","文本差异","修改建议"] : ["内规现状","实质差异","整改建议"];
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
        <span class="mx-excerpt">${esc(row.requirement)}</span>${mxPointers(row)}</td>
      ${td(current,fields.current)}
      ${td(gap,fields.gap)}
      <td class="mx-judgment">${mxStatusLabel(row)}${mxRiskLabel(row)}</td>
      ${td(advice,fields.advice)}
      <td class="mx-more">${mxGap(row) ? badge(mxRemediation(row),mxStageColor(mxRemediation(row))) : ""}
        ${button("mx-view","详情","chevron","link",row.id)}</td>
    </tr>`;
  };
  return `<table class="mx-table" aria-label="外规与内规对照矩阵">
    <thead><tr><th scope="col">编号 / 领域</th><th scope="col">外规要求</th>
      <th scope="col">${current}</th><th scope="col">${gap}</th>
      <th scope="col">${textOnly ? "覆盖 / 风险提示" : "满足度 / 风险"}</th><th scope="col">${advice}</th><th scope="col">${textOnly ? "操作" : "整改"}</th>
    </tr></thead><tbody>${rows.slice(start,start + mxPageSize).map(item).join("")}</tbody></table>
    ${pages > 1 ? `<div class="mx-pages">${button("mx-page","上一页","back","light mini","prev",!f.page)}
      <span>${f.page+1} / ${pages}</span>${button("mx-page","下一页","next","light mini","next", f.page+1 >= pages)}</div>` : ""}`;
}

function mxTaskPanel(row) {
  if (!mxGap(row)) return "";
  const tasks = mxTasks(row);
  if (!tasks.length && row.focus && row.focus.kind!=="action"){
    const parent=row.focus.parent;
    return `<section class="mx-part mx-tasks"><h4>${esc(row.focus.label)}</h4>
      ${parent?`<a class="textlink" href="${trUrlRow(mxView.batch.id,parent)}">与 ${esc(parent)} 一并跟进 ↗</a>`:
      `<p>${esc(row.risk?.planIssue||(row.focus.kind==="watch"?"建议随例行修订一并完善。":"待确认影响后再安排任务。"))}</p>${mxView.batch.outdated?"":button("pm-task","单独派发","","link mini",row.id)}`}
    </section>`;
  }
  if (!tasks.length) return mxView.batch.outdated ? "" : `<section class="mx-part mx-tasks">
    <h4>监管内化任务</h4>
    <p>整批补生成只处理尚无任务的差距，已有任务保持不变。</p>
    <div>${button("pm-plan","补生成任务","checklist","primary mini",mxView.batch.id)}
      ${button("pm-task","手动派发本项","","link mini",row.id)}</div>
  </section>`;
  const cards = tasks.map(t => {
    const header = [t.code,t.dimension].filter(Boolean).join(" · ");
    const detail = [t.owner,t.due && t.due+" 截止",t.origin].filter(Boolean).join(" · ");
    const content = `<span class="mx-task-top"><b>${esc(header || "内化任务")}</b>
        <span>${esc(mxTaskState(t))}${t.targetCode?" → "+esc(t.targetCode):t.taskReview?.kind==="closed"?"":" · "+mxProgress(t)+"%"}</span></span>
      ${t.title ? `<strong>${esc(t.title)}</strong>` : ""}
      ${detail ? `<small>${esc(detail)}</small>` : ""}
      ${t.verification?.verdict ? `<small>AI 验证 · ${esc(t.verification.verdict)}</small>` : ""}`;
    return t.id && t.project
      ? `<a class="mx-task-card" href="${esc(mxTaskLink(t))}"><span>${content}</span>${icon("chevron",15)}</a>`
      : `<div class="mx-task-card"><span>${content}</span></div>`;
  }).join("");
  const stage = mxRemediation(row);
  return `<section class="mx-part mx-tasks">
    <h4>监管内化任务 · ${tasks.length} 项 ${badge(stage,mxStageColor(stage))}</h4>
    ${cards}
    <div class="mx-caption">任务进度单独统计，覆盖率保留分析时的结果。</div>
  </section>`;
}

function mxDetails(row) {
  if (!row) return "";
  const {batch} = mxView;
  const quotes = row.quotes || [], evidence = row.evidence || [];
  const section = (label, content, links = "") => (content || links) ?
    `<section class="mx-part"><h4>${label}</h4>${content ? `<p>${esc(content)}</p>` : ""}${links}</section>` : "";
  const articles=(row.sourceRefs||[]).filter(s=>batch.sourceIndex?.[s.sid]);
  const sources = articles.length ? `<details class="mx-sources"><summary>监管原文 · ${articles.length} 处</summary>${articles.map(s=>`<div class="mx-proof"><b>${esc([s.appendix?"附件或附录":"正文",s.path,s.loc].filter(Boolean).join(" · "))}</b><blockquote>${esc(batch.sourceIndex[s.sid])}</blockquote></div>`).join("")}</details>` : quotes.length ? `<details class="mx-sources">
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
  const rule = !batch.outdated && batch.external && fileBy(batch.external) ?
    `<a href="#external/read/${encodeURIComponent(batch.external)}/${encodeURIComponent(row.code || row.catalogCode)}/${encodeURIComponent(batch.id)}"
       title="在外规条款目录中查看 ${esc(row.catalogCode || row.code)}">${esc(row.code)} ↗</a>` : esc(row.code);
  const actions = mxGap(row) && !batch.outdated ? button("pm-revise","生成修订条款","edit","light",row.id) : "";
  const needsProof = mxStatus(row) === "待补证";
  return `<div class="mx-detail-title">
      <span class="mx-caption">${batch.textOnly ? "文本对照 · " : ""}${esc(row.id)} · ${esc(row.domain || "对照详情")}</span>
      <div>${mxStatusLabel(row)}${mxRiskLabel(row)}</div>
    </div>
    <h3>${rule}　${esc(row.title)}</h3>
    <div class="mx-evidence-jumps">${mxReturnToTask(batch,row)}
      ${row.risk && !batch.outdated?`<a class="textlink" href="${trUrlRow(batch.id,row.id)}">查看风险依据 ↗</a>`:""}</div>
    ${mxTaskPanel(row)}
    ${row.taskNote?section("任务核对",row.taskNote):""}
    ${section("外规要求", row.requirement, sources)}
    ${row.sourceRefs?.length?`<p class="mx-caption">原文位置　${esc([...new Set(row.sourceRefs.map(s=>s.path||s.loc||s.sid))].join("、"))}</p>`:""}
    ${section(batch.textOnly ? "上传内规条文" : "内规现状", fields.current || (evidence.length ? "" : "本批次暂无可引用的内规依据。"), proofs)}
    ${row.unavailable ? '<p class="mx-caption">本项未通过完整性或原文校验。请重新映射后核对结论，暂不计为已确认差异。</p>' : section(batch.textOnly ? "文本差异" : needsProof ? "无法判定的内容" : "实质差异", fields.gap)}
    ${section(row.unavailable ? "复核未完成的原因" : batch.textOnly ? "文本判断依据" : mxGap(row) ? "条款判断依据" : "判断依据", row.reason)}
    ${row.branchConflict?section("直接冲突的内规分支",row.conflictQuote):row.branchReview?section("分支核对","请核对内规的具体适用情形及相反规定。"):""}
    ${row.risk?section("差异风险依据",[row.risk.impactReason,row.risk.state,row.risk.trendReason,row.risk.assessmentNote].filter(Boolean).join("　")):""}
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

function matrixPage(batch, policyId = "", revise = false, target = "") {
  const reset = !mxView || mxView.batch.id !== batch.id || mxView.batch.textOnly !== batch.textOnly ||
    mxView.initialPolicy !== policyId || mxView.revise !== revise || mxView.target !== target;
  const policy = batch.policies.some(p => p.id === policyId) ? policyId : "";
  const filter = reset ? mxFilterDefaults(policy) : mxView.filter;
  const search = new Map(batch.rows.map(row => [row.id, mxKey([
    row.id, row.code, row.catalogCode, row.catalogTitle, row.title, row.domain, row.requirement, row.current, row.gap, row.reason, row.advice,
    batch.textOnly ? mxTextStatus(row) : mxFormalLabel(row),
    ...mxTasks(row).flatMap(t => [t.code,t.title,t.owner,t.dimension,mxTaskState(t)]),
    ...(row.quotes || []), ...(row.evidence || []).flatMap(e => [e.loc, e.quote]),
  ].join(" "))]));
  mxView = {batch, search, filter, initialPolicy:policyId, revise, target, selected:reset ? "" : mxView.selected};
  const rows = mxResults();
  if (target && reset) mxView.selected = (rows.find(r => r.id === target || r.code === target) || rows.find(r=>r.catalogCode===target))?.id;
  else if (reset && !batch.textOnly) {
    // 首屏优先展示需要处理的差距，保持矩阵原有编号和顺序。
    const open = (revise ? rows : rows.slice(0,mxPageSize)).filter(r => mxGap(r) && !["已处理","已验证"].includes(mxRemediation(r)));
    mxView.selected = (open.find(mxModes.high) || open[0] || (revise && rows.find(mxGap)))?.id;
  }
  const selected = mxSelect(rows);
  const title = [batch.title,uiEdition(batch.version)].filter(Boolean).join(" · ");
  const batchInfo = [batch.id, batch.model].filter(Boolean).join(" · ");
  return `<section id="mx" aria-label="差异分析批次"${batch.textOnly ? ' class="mx-text"' : ""}>
    <div class="mx-header">
      <div>${button("pm-back","全部批次","back","link")}<h1>差异分析</h1></div>
      <div class="toolbar">
        ${mxHistoryActions(batch)}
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
    ${mxExecution(batch)}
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
      if (key === "level" || key === "status" || (key === "policy" && mxStages.includes(f.mode))) f.mode = "";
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
  if (action === "mx-compare") return mxCompare(id);
  if (!$("mx") || !mxView) return;
  const f = mxView.filter;
  if (action === "mx-task") {
    const row = mxResults().find(r => mxTasks(r).some(t => t.id === id));
    const task = row && mxTasks(row).find(t => t.id === id);
    if (task?.project) {
      mxView.selected = row.id;
      location.hash = mxTaskLink(task);
    }
    return;
  }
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
    if (typeof motionIn === "function") motionIn(box);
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
    Array.from($("mx").querySelectorAll('[data-do="mx-mode"]')).find(b => b.dataset.id === id)?.focus({preventScroll:true});
}
