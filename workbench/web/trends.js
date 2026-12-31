"use strict";
// The workbench receives the short list of issues from the server. It does not calculate ratings.
const trLevels = ["高","中","低"];
const trClass = v=>({"高":"high","中":"medium","低":"low"}[v]||"unknown");
const trGrade = v=>`<span class="tr-grade ${trClass(v)}">${esc(trLevels.includes(v)?v+"风险":"待评估")}</span>`;
const trUrl = (b,tail="")=>"#gaps/matrix/"+encodeURIComponent(b.id)+tail;
const trUrlRow = (batch,row)=>"#gaps/matrix/"+encodeURIComponent(batch)+"/risk/"+encodeURIComponent(row);
const trCount = n=>Number(n).toLocaleString("zh-CN");
const trOrigin = ()=>'<span class="tr-demo">RegLens · 模拟数据</span>';
const trBack = b=>`<div class="tr-back"><a class="textlink" href="${trUrl(b)}">${icon("back",16)} 返回重点问题</a>${trOrigin()}<span>原始对照记录保留全部依据，多个条款可对应同一个问题。</span></div>`;
const trUpgrade = b=>state.trendEnabled?`<div class="tr-back">历史结果，尚未结合近期处罚研判。${button("tr-rerate","AI 重新研判","split","link",b.id)}</div>`:"";
const trCsvColumns=["事项归属","处理安排","风险依据","关联业务主题","本期起","本期止","前期起","前期止","本期案件","前期案件","本期较重案件","处罚趋势","本期案例编号","前期案例编号","来源","评级说明","任务核对","冲突分支"];
const trHasNote=r=>Boolean(r.taskNote||r.risk?.assessmentNote||r.branchReview);
function trCsvValues(b,r) {
  const k=r.risk;
  if(!k)return trCsvColumns.map(()=>"");
  const t=k.trend,p=t.period,u=k.usable;
  return [r.focus?.parent||r.id,r.focus?.label||"待处理",k.impactReason,t.topics.join("、"),p.start,p.end,p.previousStart,p.previousEnd,
    u?t.current.cases:"",u?t.previous.cases:"",u?t.current.severe:"",k.trendReason,t.current.caseIds.join("、"),t.previous.caseIds.join("、"),k.source,
    k.assessmentNote||"",r.taskNote||"",r.branchConflict?r.conflictQuote:r.branchReview?"需复核冲突分支":""];
}
function trCoverage(day) {
  if(!state.trendEnabled||!day)return "";
  const lib=state.regLens||{}, days=state.trendWindow||90;
  if(lib.error || !lib.start || !lib.end)return block("未取得有效的模拟处罚库。仅按制度差距评估，本次不统计同类案件。","warn");
  const lag=Math.round((Date.parse(day)-Date.parse(lib.end))/86400000);
  const end=lag>0?lib.end:day;
  const fromEnd=n=>new Date(Date.parse(end)-n*86400000).toISOString().slice(0,10);
  if(!Number.isFinite(lag))return "";
  if(fromEnd(2*days-1)<lib.start)return block("模拟库从 "+lib.start+" 开始，不足两个完整观察期。仅按条款影响评估，不使用未来披露。","warn");
  const range="前期 "+fromEnd(2*days-1)+" 至 "+fromEnd(days)+"　·　本期 "+fromEnd(days-1)+" 至 "+end;
  if(lag<=0)return block("处罚库覆盖完整。"+range);
  return '<div class="tr-coverage"><strong>模拟处罚库截至 '+esc(end)+'，比评估日早 '+lag+' 天</strong>'+
    select("tr-cutoff","处罚研判依据",[[end,"使用截至 "+end+" 的两段完整数据"+(lag>=days?"（历史参考）":"")],[day,"仅按条款影响评估"]],lag>=days?day:end)+
    '<small>制度效力仍按 '+esc(day)+' 判断。可用区间为'+esc(range)+'。截止日以后的缺数不会记作零宗。</small></div>';
}
const trCutoff=()=>$("tr-cutoff")?.value || "";
function trConsent() {
  if(!state.trendEnabled)return block("本次仅按条款判断，正式差异自动生成内化任务。任务只保存在当前工作区。");
  return block("AI 将核对差异与近期同类处罚，合并重叠问题，优先提出需要处理的事项。模型会收到候选模拟处罚事实、标签、案由、去标识案例和统计摘要。处罚主体名称不发送。任务仅保存在当前工作区。");
}
function trDisposition(f) {
  if (!f) return "";
  return [[f.actionCount,"需处理"],[f.watchCount,"建议关注"],[f.reviewCount,"待复核"]]
    .filter(([count])=>count>0).map(([count,label])=>count+" 项"+label).join(" · ");
}
function trOverview(batches) {
  const b=batches.find(b=>b.riskConfig&&!b.outdated&&!b.textOnly);
  if(!b)return state.trendEnabled?`<div class="tr-back">${trOrigin()}<span>分析将参考近期同类处罚，归并重复问题并提出整改建议。</span>
    <a class="textlink" href="#penalty">查看处罚库 ↗</a></div>`:"";
  const f=b.focusSummary;
  return `<section class="panel tr-overview">
    <div><div class="tr-cap">最新有效批次　${trOrigin()}</div>
    <h2><a href="${trUrl(b)}">${esc(b.title)}</a></h2>
    <small>${esc(b.day)} 评估　·　${trDisposition(f)?esc(trDisposition(f))+"　·　":""}${esc(b.taskCount)} 项任务，已验证 ${b.verifiedCount} 项</small></div>
    <div class="tr-summary">${trLevels.map(l=>`<a href="${trUrl(b,"/risk/"+trClass(l))}" class="${trClass(l)}"><span>${l}风险</span><b>${b.riskCounts[l]}</b></a>`).join("")}</div>
    <a class="btn primary" href="${trUrl(b)}">查看重点 ${icon("next",16)}</a>
  </section>`;
}
function trArchive(id) {
  const docs=files("outputs").filter(d=>!id||d.project===id);
  modal("报告与草案",`<div class="tr-archive">${docs.map(d=>`<div><div><b>${esc(d.title)}</b><small>${esc(d.kind||d.version)} · ${esc(fmt(d.created))}</small></div><div class="toolbar">${button("material","查看","paper","link",d.id)}${button("download","下载","down","link",d.id)}</div></div>`).join("")||note("尚无报告。可以在差异分析中生成报告或修订草案。")}</div>`,
    button("close","关闭","","light")+button("make","生成文件","plus","primary"),"wide");
}
const trTaskOrder = ({t:a},{t:b})=> Number(taskState(a)==="已完成")-Number(taskState(b)==="已完成") ||
  Number(!!taskLate(b))-Number(!!taskLate(a)) ||
  (trLevels.indexOf(a.priority)-trLevels.indexOf(b.priority)) || (a.due||"9999").localeCompare(b.due||"9999") || a.code.localeCompare(b.code);
function trNext(rows) {
  const item=rows.find(({t})=>!t.taskReview && taskState(t)!=="已完成" && t.source.risk && !t.source.removed && !t.source.outdated);
  if (!item)return "";
  const {t,p}=item,v=t.verification;
  const next=taskLate(t)?"优先处理逾期任务":v?.verdict==="未通过"||v?.verdict==="依据不足"?"补齐验收证据":t.status==="待复核"?"核对已交证明":"建议先办";
  return `<aside class="tr-next"><div><div class="tr-cap">${next}　·　${esc(t.code)}　${trGrade(t.source.level)}</div>
    <strong>${esc(t.title)}</strong><p>${esc(v?.nextAction||v?.reason||t.next)}</p></div>
    <a href="${taskHref(p,t)}" class="btn light mini">进入任务 ${icon("next",15)}</a></aside>`;
}

function trTaskHint(s,compact) {
  const k=s.risk;
  if (!k)return "";
  const text=k.usable?`截至 ${k.period.end} 的 ${k.period.days} 天 ${k.current} 宗，前期 ${k.previous} 宗`:k.state||"未取得可比的同类处罚";
  if (compact)return `<small class="tr-tagline">${esc(s.level)}风险 · ${esc(text)} · 模拟</small>`;
  return `<div class="tr-tasknote"><b>${esc(text)} · RegLens 模拟</b><p>${esc(k.reason)}</p>
    ${s.related?.length?note("一并覆盖 "+s.related.join("、")):""}
    ${(s.relatedChecks||[]).map(v=>`<p>${esc(v.id)}　${esc(v.gap)}</p>`).join("")}
    ${!s.removed&&pmLookup(s.batch)&&!pmLookup(s.batch).outdated?`<a class="textlink" href="${trUrlRow(s.batch,s.row)}">查看风险依据 ↗</a>`:""}</div>`;
}

let trFocus=null;
function trRiskPage(b,preferred) {
  const c=b.riskConfig,f=b.focusSummary;
  const index=new Map(b.rows.filter(r=>r.risk).map(r=>[r.id,r]));
  const ids=f?.ordered||[...index.keys()];
  const rows=ids.map(id=>index.get(id)).filter(Boolean);
  const parent=index.get(preferred)?.focus?.parent||preferred;
  const target=rows.find(r=>r.id===parent),single=trLevels.find(l=>trClass(l)===preferred);
  const featured=f?.featured||ids.slice(0,3),core=f?.actionCount??rows.length;
  const selection=single||(target&&!featured.includes(target.id)?"all":"top");
  const pageSize=3;
  trFocus={id:b.id,rows,featured,mode:selection,active:target?.id||"",page:selection==="all"&&target?Math.floor(rows.indexOf(target)/pageSize):0,pageSize,
    jump:target?"evidence":single?"list":preferred?"missing":""};
  const pending=b.rows.filter(r=>!r.unavailable && r.status==="待补证").length;
  const incomplete=b.rows.filter(r=>r.unavailable).length;
  const notes=rows.filter(trHasNote).length;
  const pendingPlans=rows.filter(r=>r.risk.needsReview).length;
  const moreHigh=rows.filter(r=>r.level==="高"&&!featured.includes(r.id)).length;
  const caption=trDisposition(f) || (core ? core+" 项需处理" : "暂无明确差异");
  return `<div id="tr-risk">
    <div class="tr-top"><a class="textlink" href="#gaps">${icon("back",16)} 分析批次</a>
      <div class="toolbar">${mxCompareButton(b)}<a class="btn link" href="${trUrl(b,"/all")}">原文对照 · ${b.rows.length} 项</a>
        ${button("pm-export","导出明细","down","link")}${button("pm-report","生成摘要","paper","link")}</div></div>
    <div class="tr-title"><div><h1>${esc(b.title)}</h1>
      <div class="tr-cap">${trOrigin()}<span>分析时间 ${esc(fmt(b.created))}</span><span>评估日 ${esc(b.day)}</span><span>${b.controlReview?"核对项":""}覆盖率 ${esc(b.coverageRate)}%${b.controlReview?"（"+mxCoverage(b).full+" / "+b.rows.length+"）":""}</span>
      ${pending?`<span>${pending} 项待补证</span>`:""}${incomplete?`<span>${incomplete} 项复核未完成</span>`:""}</div></div>
      <div class="toolbar">${button("pm-rematch","重新映射","split","light")}${button("tr-rerate","AI 重新研判","split","light",b.id,!rows.length)}
        <a class="btn primary" href="#tasks${b.project?"/"+encodeURIComponent(b.project):""}">跟进整改 ${icon("next",16)}</a></div>
    </div>
    <section class="tr-summarybar">
      <div><strong>${f?.mergedCount?"合并后共":"本次发现"} ${rows.length} 个问题</strong><small>${esc(caption)}</small></div>
      <div id="tr-chips" role="group" aria-label="按风险等级查看">${trChips()}</div>
    </section>
    ${f?.mergedCount?`<p class="tr-merge-info">原文对照中有 ${index.size} 项风险记录，已合并 ${f.mergedCount} 条重复记录。覆盖率仍按${b.controlReview?"核对项":"监管重点"}计算。</p>`:""}
    ${mxExecution(b)}
    ${c.warning?block(c.warning+"。本轮未引入处罚趋势。可用“AI 重新研判”调整处罚期间，若要重新核对原文，请选“重新映射”。","warn"):""}
    ${pendingPlans||notes?`<div class="tr-rel">
      ${pendingPlans?button("tr-level","查看待复核计划 · "+pendingPlans,"","link","plans"):""}
      ${notes?button("tr-level","查看核对提示 · "+notes,"","link","notes"):""}
      ${notes?"提示涉及评级依据、适用分支或历史任务。":"已保留原文和判断依据。"}
    </div>`:""}
    ${moreHigh?`<div id="tr-more-high" class="tr-rel">另有 ${moreHigh} 项高风险问题。${button("tr-level","查看高风险","","link","高")}</div>`:""}
    ${trFocus.jump==="missing"?block("本批次找不到指定的风险记录。下方显示本次重点，请重新核对编号。","warn"):""}
    <div id="tr-work" tabindex="-1"></div>
    <div class="tr-foot">${b.demo&&!c.model?"本次为虚构演示，使用预置条文对照和整改建议。":"处罚数据为虚构演示。"}同一案件涉及机构与个人时只计一次。<a class="textlink" href="#penalty">查看处罚库 ↗</a></div>
  </div>`;
}
function trChips() {
  const {mode,rows}=trFocus;
  const chip=(id,label,count,cls="")=>`<button type="button" class="${cls}" ${attr("tr-level",id)} aria-pressed="${mode===id}"><span>${esc(label)}</span><b>${count}</b></button>`;
  const uncertain=rows.filter(r=>!trLevels.includes(r.level)).length;
  return trLevels.map(l=>chip(l,l+"风险",rows.filter(r=>r.level===l).length,trClass(l))).join("")+
    (uncertain?chip("待评估","待评估",uncertain,"unknown"):"")+
    `<button type="button" class="tr-all" ${attr("tr-level","top")} aria-pressed="${mode==="top"}">优先查看</button>`;
}
function trRiskMount() {
  const {mode,rows,featured,pageSize}=trFocus;
  const found=mode==="top"?featured.map(id=>rows.find(r=>r.id===id)).filter(Boolean):rows.filter(r=>mode==="all"||r.level===mode||(mode==="plans"&&r.risk.needsReview)||(mode==="notes"&&trHasNote(r)));
  const pages=Math.max(1,Math.ceil(found.length/pageSize));
  trFocus.page=Math.max(0,Math.min(pages-1,trFocus.page));
  if (trFocus.jump==="evidence") {
    const pos=found.findIndex(r=>r.id===trFocus.active);
    if (pos>=0) trFocus.page=Math.floor(pos/pageSize);
  }
  const p=trFocus.page,shown=found.slice(p*pageSize,p*pageSize+pageSize);
  const active=shown.find(r=>r.id===trFocus.active)||shown[0];
  trFocus.active=active?.id||"";
  const chips=$("tr-chips");
  if (!chips.childElementCount) chips.innerHTML=trChips();
  else for(const chip of chips.querySelectorAll("button")) chip.setAttribute("aria-pressed",String(chip.dataset.id===mode));
  if ($("tr-more-high")) $("tr-more-high").hidden=mode!=="top";
  const caption=mode==="notes"?"核对提示":mode==="plans"?"计划待复核":mode==="top"?"本次重点":mode==="all"?"按优先顺序":mode==="待评估"?mode:mode+"风险";
  $("tr-work").innerHTML=`<div class="tr-viewbar"><span role="status">${caption}　·　${found.length} 项${pages>1?"　·　当前显示 "+(p*pageSize+1)+"–"+(p*pageSize+shown.length)+" 项":""}</span><div class="toolbar">
    ${pages>1?button("tr-group","上一组","back","link",p-1,!p)+note((p+1)+" / "+pages)+button("tr-group","下一组","chevron","link",p+1,p+1>=pages):""}
    ${mode!=="top"?button("tr-level","返回重点","","link","top"):(found.length<rows.length?button("tr-level","查看全部问题 · "+rows.length,"chevron","link","all"):"")}</div></div>`+
    (active?`<div class="tr-space">
      <nav aria-label="风险清单" class="tr-list">${shown.map(r=>trListItem(r,active===r)).join("")}</nav>
      <section class="tr-detail" id="tr-selected" aria-label="选中问题与依据">${trDetail(pmBatch,active)}</section>
    </div>`:empty("split",rows.length?"当前等级没有问题":"本批没有已确认的问题",rows.length?"可返回查看本次重点。":"可查看已满足和待补证的核对项。",rows.length?"":`<a class="btn light" href="${trUrl(pmBatch,"/all")}">原文对照</a>`));
  const jump=trFocus.jump;
  trFocus.jump="";
  if (jump==="evidence" || jump==="list") {
    const work=$("tr-work"), page=location.hash;
    requestAnimationFrame(()=>{
      if (!work.isConnected || location.hash!==page) return;
      const selected=work.querySelector('.tr-item[aria-current="true"]');
      // Reveal a non-leading item in the narrow horizontal list without moving the whole page twice.
      if (selected && selected.parentElement.scrollWidth>selected.parentElement.clientWidth)
        selected.parentElement.scrollLeft+=selected.getBoundingClientRect().left-selected.parentElement.getBoundingClientRect().left;
      const el=jump==="evidence" && work.querySelector(".tr-why") || work;
      el.focus({preventScroll:true});
      el.scrollIntoView({block:"start",behavior:"instant"});
    });
  }
}
function trListItem(r,on) {
  const k=r.risk,t=k.trend;
  return `<button type="button" class="tr-item ${trClass(r.level)}" ${attr("tr-row",r.id)} aria-current="${on}">
    <span class="tr-line"><span>${esc(r.id)} · ${esc(r.focus?.label||r.status)}</span>${trGrade(r.level)}</span>
    <b>${esc(r.title)}</b>
    <span class="tr-snippet">${esc(r.focus?.consequence||r.gap)}</span>
    <span class="tr-line"><span>${k.usable?"本期 "+t.current.cases+" 宗":"仅条款依据"}</span>
      <span>${r.tasks.length?r.tasks.length+" 项任务":esc(r.remediation||"建议关注")}</span></span></button>`;
}
function trDetail(b,r) {
  const k=r.risk,t=k.trend,p=t.period,watch=r.focus?.kind==="watch";
  const bar=(label,part,start,end,now)=>`<div class="tr-bar ${now?"now":""}"><span>${label}<small>${esc(start.slice(5))} 至 ${esc(end.slice(5))}</small></span>
    <div><i style="width:${100*part.cases/Math.max(t.current.cases,t.previous.cases,1)}%"></i></div><b>${part.cases} 宗</b></div>`;
  const rowTasks=r.tasks.map(task=>`<a class="tr-task" href="${taskHref({id:task.project},task)}">
    <span>${esc(task.code)}</span><strong>${esc(task.title)}<small>${esc(task.owner||"职能待定")}　·　${esc(task.due||"待定")} 前</small></strong>
    <span>${esc(taskStateName(taskState(task)))}</span>${icon("chevron",16)}</a>`).join("");
  const suggested=k.planBy==="AI"?"AI 整改建议":b.demo&&!b.riskConfig.model?(watch?"优化建议 · 示例":"整改建议 · 示例"):watch?"优化建议":"整改建议";
  const members=(r.focus?.members||[]).map(id=>b.rows.find(v=>v.id===id)).filter(Boolean);
  const reason=r.focus?.consequence||k.impactReason;
  return `<div class="tr-details-head"><div>
      <div class="tr-cap"><a class="textlink" href="${trUrl(b,"/row/"+encodeURIComponent(r.id))}" title="查看这条记录的内外规原文及对照依据">原文对照　${esc(r.code)} → ${esc(r.id)} ↗</a><span>${esc(r.status)}</span>${members.length?`<span>另含 ${members.length} 条相关记录</span>`:""}</div>
      <h2>${esc(r.title)}</h2></div>${trGrade(r.level)}</div>
    <p class="tr-gap">${esc(r.gap)}</p>
    ${r.branchConflict?block("该项包含明确冲突的分支。请核对引用的相反规定。","warn"):r.branchReview?block("该项有潜在分支冲突，需核对内规原句。","warn"):""}
    <section class="tr-plan">
      <div class="tr-line"><h3>${icon("checklist",18)} ${suggested}</h3>${!watch?button("pm-revise","生成修订草案","edit","link",r.id):""}</div>
      <p>${esc(r.advice||"本次未取得可靠的建议，可重新研判。")}</p>
      ${k.needsReview?block(k.planIssue?k.planIssue+" 未自动派发新任务，可重新研判或手动补充。":"原计划待复核，已有任务及执行记录保留。","warn"):""}
    </section>
    <article class="tr-why" tabindex="-1">
      <div class="tr-line"><h3>${watch?"为什么建议关注":"风险依据"} · ${esc(r.id)}</h3>${k.usable?button("tr-cases","查关联案件","fileSearch","link",r.id):""}</div>
      <div class="tr-evidence-meta">${mxReturnToTask(b,r)}<span>${esc(fmt(b.created))} 分析 · 模拟处罚</span>
        <a class="textlink" href="${pmRowHref(b.id,r.id)}">核对原文 ↗</a>${mxCompareButton(b)}</div>
      ${reason?`<p>${esc(reason)}</p>`:""}
      ${k.usable?`<div class="tr-bars"><div>${bar("本期",t.current,p.start,p.end,true)}${bar("前期",t.previous,p.previousStart,p.previousEnd,false)}</div>
          <div class="tr-delta"><b>${esc(t.direction)}</b><small>本期较重 ${t.current.severe} 宗</small></div></div>`:""}
      <p>${esc(k.trendReason)}</p>
      ${k.assessmentNote?block(k.assessmentNote,"warn"):""}
      <small>${esc(k.state)}${k.usable?" · 本期截至 "+esc(p.end):""}</small>
      ${k.matchReason&&k.matchReason!==k.state?'<small>'+(k.usable?"关联理由":"未采用依据")+'　'+esc(k.matchReason)+'</small>':""}
      ${k.usable&&k.caseRefs?.length?'<div class="tr-linked">引用案例　'+k.caseRefs.map(id=>'<b>'+esc(id)+'</b>').join('　')+'</div>':""}
    </article>
    <details class="tr-sources"><summary>核对条款和制度原文 <small>${members.length+1} 条对照记录</small></summary>
      ${[r,...members].map(row=>`<div class="tr-ref">
      <a href="#external/read/${encodeURIComponent(b.external)}/${encodeURIComponent(row.code || row.catalogCode)}/${encodeURIComponent(b.id)}" class="textlink">外规 · ${esc(row.code)}　${esc(row.title)} ↗</a>
      ${row.id!==r.id?`<p>${esc(row.id)} · ${esc(row.status)}　${trGrade(row.level)}<br>${esc(row.gap)}</p>`:""}
      ${row.quotes.map(v=>`<blockquote>${esc(v)}</blockquote>`).join("")}
      ${row.evidence.map(v=>`<div>${button("material","内规 · "+(b.policies.find(p=>p.id===v.policy)?.title||v.policy),"book","link",v.policy)}　${esc(v.loc)}</div><blockquote>${esc(v.quote)}</blockquote>`).join("")}</div>`).join("")}
    </details>
    ${r.taskNote?block(r.taskNote,"warn"):""}
    ${rowTasks?`<div class="tr-workhead"><b>内化任务 · ${r.tasks.length}</b><small>${esc(r.remediation)}</small></div>${rowTasks}`:
      `<div class="tr-line">${note(watch?"建议在下一次例行修订中一并处理。":"尚未单独派发任务。")}${button("pm-task","单独派发","plus","light mini",r.id)}</div>`}`;
}
function trRerate(id) {
  return modal("AI 重新研判",block("保留原覆盖结论。AI 将核对同类处罚、筛选重点问题、归并重复事项并生成整改建议。仅更新尚未启动和编辑的自动任务。若需复核漏判或补证，请使用重新映射。")+trCoverage(pmBatch.day)+
    block(`将本批差异、关联内外规引文、责任部门、候选模拟处罚事实和去标识统计摘要发送至 ${state.model.model||"所选模型"}。可能产生费用。`,"warn"),
    button("close","取消","","light")+(state.model.configured?button("tr-confirm","确认范围并研判","split","primary",id):button("model","配置模型","cog","primary")));
}
// Locate the exact decisions from a frozen batch, even if the user changes the global filters.
let trData=null, trScope=null, trFiltered=[], trPage=1;
let trWide=false;
const trFields=[["company","公司 / 分行"],["individuals","被处罚个人"],["target","处罚对象"],["institution","机构类型"],["province","地区"],["document_no","文号"],["facts","违法违规事实"],["risks","合规风险点"],["causes","处罚案由"],["sanctions","处罚类型"],["fine_yuan","罚款金额"],["agency","处罚机关"],["published","发布日期"]];
const trAdditional=[["case_id","案件编号"],["record_id","记录编号"],["topic","业务主题"],["source","数据标识"]];
// Export still uses the original field order. Switching layouts never changes the search or current page.
const trBriefFields=[["company","处罚对象"],["facts","违法违规事实"],["fine_yuan","罚款金额"],["published","发布日期"]];
const trAmount=r=>r.fine_yuan==null?(r.sanctions.includes("罚款")?"待解析":"—"):(r.fine_yuan/10000).toLocaleString("zh-CN",{minimumFractionDigits:1,maximumFractionDigits:4})+"万";
const trValue=(r,k)=>k==="company"?[r.company,r.branch].filter(Boolean).join(" · "):k==="fine_yuan"?trAmount(r):Array.isArray(r[k])?r[k].join("、")||"—":r[k]||(k==="document_no"?"待补":"—");
const trTags=(values,cls="")=>`<span class="tr-tags ${cls}">${esc(values.join("、")||"—")}</span>`;
function trPenalties() {
  const own=location.hash==="#penalty/files";
  const tabs=`<div class="tr-tabs"><a href="#penalty" aria-current="${!own}">RegLens 模拟库</a><a href="#penalty/files" aria-current="${own}">自有附件 · ${files("penalty").length}</a></div>`;
  if (own)return header("监管处罚","你上传的资料单独列出，可按年份统计和提问，不混入模拟处罚趋势。",
    button("paste","粘贴文字","edit","light","penalty")+button("intake","上传案例","up","primary","penalty"))+tabs+
    `<div class="content">${materialArea()}</div>`;
  return header("监管处罚",`虚构数据，共 ${trCount(state.regLens.cases)} 宗案件、${trCount(state.regLens.decisions)} 条处罚明细。同案机构和个人分行展示，计入趋势时合并。`,
    '<a class="btn light" href="#gaps">'+icon("split")+'差异分析</a>')+tabs+
    `<div id="tr-table-root"><div class="loading">正在读取处罚资料…</div></div>`;
}
async function trRead() {
  if(!trData||trData.meta.revision!==state.regLens.revision)trData=await api("reglens-query");
  return trData;
}
async function trPenaltiesMount() {
  const root=$("tr-table-root");
  if(!root)return;
  const [,mode,bid,rid]=location.hash.split("/");
  const data=await trRead();
  if(!root.isConnected)return;
  if(data.meta.error){root.innerHTML=block(data.meta.error,"warn");return;}
  trScope=null;
  if(mode==="linked"&&bid&&rid) {
    try {
      const b=await api("matrix-detail",{id:bid});
      if(!root.isConnected)return;
      const row=b.rows.find(r=>r.id===rid);
      const k=row?.risk;
      if(!k?.usable||k.feedRevision!==data.meta.revision)throw Error("案例版本变更，请回到差异分析核对当时的快照。");
      trScope={bid,rid,row,ids:new Set([...k.trend.current.caseIds,...k.trend.previous.caseIds])};
    } catch(e) {
      if(root.isConnected)root.innerHTML=block(e.message,"warn")+'<a class="textlink" href="#penalty">返回全部处罚</a>';
      return;
    }
  }
  const getFilter=(name,key)=>`<select id="tr-q-${key}" aria-label="${name}">${options([["","全部"+name],...new Set(data.rows.flatMap(r=>r[key]))],"")}</select>`;
  root.innerHTML=`${trScope?`<div class="tr-rel"><a class="textlink" href="${trUrlRow(bid,rid)}">${icon("back",15)} ${esc(rid)}　${esc(trScope.row.title)}</a>
    <span>仅显示本次评估的两期关联案件</span><a class="textlink" href="#penalty">清除限定</a></div>`:""}
    <section class="panel tr-filters" aria-label="处罚筛选">
    <label class="find">${icon("search",17)}<input type="search" id="tr-q-text" aria-label="关键词" placeholder="公司、案号、违规事实或案由"></label>
    ${getFilter("机构类型","institution")}${getFilter("地区","province")}${getFilter("处罚对象","target")}
    ${getFilter("风险点","risks")}${getFilter("业务主题","topic")}
    <div class="tr-dates">发布日期 <input type="date" id="tr-q-after" aria-label="起始日期" min="${esc(data.meta.start)}" max="${esc(data.meta.end)}">至
    <input type="date" id="tr-q-before" aria-label="截止日期" min="${esc(data.meta.start)}" max="${esc(data.meta.end)}"></div>
    ${button("tr-q-reset","重置","","link")}</section>
    <section class="panel tr-results"><div class="tr-line"><div><h2>筛选结果</h2><p id="tr-count" aria-live="polite"></p></div>
      <div class="toolbar tr-display"><div class="tr-mode" role="group" aria-label="明细列显示方式">
        <button type="button" ${attr("tr-mode","brief")} aria-pressed="${!trWide}">精简列</button>
        <button type="button" ${attr("tr-mode","wide")} aria-pressed="${trWide}">完整列</button>
      </div>${button("tr-export","导出筛选结果","down","light")}</div></div>
      <div id="tr-body"></div></section>`;
  for(const el of root.querySelectorAll(".tr-filters input, .tr-filters select"))el.oninput=trFilter;
  trFilter();
}
function trFilter() {
  const query=k=>text("tr-q-"+k),from=query("after"),to=query("before");
  const words=query("text").toLowerCase().split(/\s+/).filter(Boolean);
  trFiltered=trData.rows.filter(r=>{
    if(trScope&&!trScope.ids.has(r.case_id))return false;
    if((from&&r.published<from)||(to&&r.published>to))return false;
    for(const k of ["institution","province","target","topic","risks"]){
      const q=query(k);
      if(q&&!(Array.isArray(r[k])?r[k].includes(q):r[k]===q))return false;
    }
    if(!words.length)return true;
    const value=Object.values(r).flat().join(" ").toLowerCase();
    return words.every(w=>value.includes(w));
  });
  trPage=1;
  $("tr-count").textContent=from&&to&&from>to?"起始日期不能晚于截止日期":`共 ${trCount(trFiltered.length)} 条记录　·　${trCount(new Set(trFiltered.map(r=>r.case_id)).size)} 宗案件`;
  document.querySelector('[data-do="tr-export"]').disabled=!trFiltered.length;
  trDrawTable();
}
function trCell(r,k) {
  if(k==="case")return `<button type="button" class="textlink tr-case-open" ${attr("tr-record",r.record_id)} aria-label="查看同案 ${esc(r.case_id)}">查看同案 ${icon("chevron",14)}</button>`;
  if(!trWide && k==="company") {
    const name=r.target==="个人"?trValue(r,"individuals"):r.company;
    const org=r.target==="个人"?trValue(r,"company"):r.branch;
    return `<button type="button" class="tr-company" ${attr("tr-record",r.record_id)}>${esc(name)}${org?`<small>${esc(org)}</small>`:""}</button>`;
  }
  if(!trWide && k==="facts")return `<div class="tr-fact-brief" title="${esc(r.facts)}">${esc(r.facts)}</div><small>案号 ${esc(r.case_id)}</small>`;
  if(k==="company")return `<button type="button" class="tr-company" ${attr("tr-record",r.record_id)}>${esc(r.company)}${r.branch?`<small>${esc(r.branch)}</small>`:""}</button>`;
  if(k==="risks"||k==="causes")return trTags(r[k],k);
  if(k==="fine_yuan")return `<span class="tr-money">${esc(trAmount(r))}</span>`;
  return esc(trValue(r,k));
}
function trDrawTable() {
  const pages=Math.max(1,Math.ceil(trFiltered.length/8)),i=(trPage-1)*8;
  const fields=trWide?[trFields[0],trAdditional[0],...trFields.slice(1)]:[...trBriefFields];
  fields.push(["case","操作"]);
  $("tr-body").innerHTML=trFiltered.length?`<div class="tr-scroll${trWide?"":" tr-brief-scroll"}" tabindex="0" role="region" aria-label="${trWide?"可横向滚动的模拟处罚明细":"精简模拟处罚明细"}">
    <table class="tr-table ${trWide?"tr-wide":"tr-brief"}"><thead><tr>${fields.map(([k,title])=>`<th scope="col" class="c-${k}">${title}</th>`).join("")}</tr></thead>
    <tbody>${trFiltered.slice(i,i+8).map(r=>`<tr>${fields.map(([k])=>`<td class="c-${k}">${trCell(r,k)}</td>`).join("")}</tr>`).join("")}</tbody></table>
    </div><div class="tr-pager"><span>${trPage} / ${pages}　·　每页 8 条</span><small>导出包含全部字段</small>
      <div class="toolbar">${button("tr-page","上一页","back","light mini",trPage-1,trPage===1)}${button("tr-page","下一页","chevron","light mini",trPage+1,trPage===pages)}</div></div>`:
      empty("search","未找到匹配记录","调整日期范围或筛选条件后重试。");
}
function trExport() {
  if(!trFiltered.length)return;
  const fields=[...trFields,...trAdditional,["fine_yuan","罚款金额（元）"]];
  const quote=v=>{let s=String(v??"");if(/^\s*[=+\-@]/.test(s)&&s!=="—")s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
  const rows=[fields.map(([k,label])=>label),...trFiltered.map(r=>fields.map(([k],i)=>i===fields.length-1?r.fine_yuan:trValue(r,k)))];
  const href=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(quote).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));
  let a=document.createElement("a");a.href=href;a.download="RegLens-虚构模拟处罚-筛选结果.csv";a.click();setTimeout(()=>URL.revokeObjectURL(href),20000);
}
function trRecord(id) {
  const r=trData.rows.find(v=>v.record_id===id);
  if(!r)return;
  const same=trData.rows.filter(v=>v.case_id===r.case_id);
  modal("处罚案件 · "+r.case_id,`<div class="tr-case">
    <div class="tr-cap">${trOrigin()}<span>${esc(r.published)}</span><span>${esc(r.agency)}</span></div>
    <h2>${esc(trValue(r,"company"))}</h2><p>${esc(r.facts)}</p>
    ${trTags(r.risks)} ${trTags(r.causes,"causes")}
    <div class="tr-cap">${esc(r.topic)} · ${esc(r.province)} · ${esc(r.institution)}</div>
    ${same.map(v=>`<article><b>${esc(v.target)} · ${esc(v.target==="个人"?trValue(v,"individuals"):v.company)}</b>
      <div class="tr-line"><span>${esc(trValue(v,"sanctions"))}</span><b class="tr-money">${esc(trAmount(v))}</b></div>
      <small>文号 ${esc(trValue(v,"document_no"))}　·　记录 ${esc(v.record_id)}</small></article>`).join("")}
    <small>共 ${same.length} 条明细，在趋势统计中计为 1 宗案件。所有机构、人员、文号和决定均属虚构。</small></div>`,
    button("close","关闭","","light"),"wide");
}
async function trCases(rid) {
  const b=pmBatch,r=b.rows.find(v=>v.id===rid),k=r.risk,t=k.trend;
  const data=await trRead();
  if(pmBatch!==b)return;
  const current=data.meta.revision===k.feedRevision;
  const show=(part,label,from,to)=>`<section class="tr-samples"><h3>${label} ${part.cases} 宗　<small>${esc(from)} 至 ${esc(to)}</small></h3>
    <p>${part.decisions} 条处罚明细 · 较重 ${part.severe} 宗 · 已解析罚款 ${trAmount({fine_yuan:part.fineYuan})}${part.unknownFines?" · 另有 "+part.unknownFines+" 条罚款待解析":""}</p>
    ${part.caseIds.map(id=>{
      const a=current&&data.rows.find(d=>d.case_id===id);
      return a?`<details><summary>${k.caseRefs.includes(id)?badge("AI 引用","green"):""}<b>${esc(id)}</b>　${esc(a.published)}　${esc(a.facts)}</summary>${data.rows.filter(d=>d.case_id===id).map(d=>`<div>${esc(d.company)} · ${esc(d.target)} · ${esc(trValue(d,"sanctions"))} · ${esc(trAmount(d))}</div>`).join("")}</details>`:`<div>${esc(id)}</div>`;
    }).join("")}</section>`;
  modal(r.id+" · 关联案件",`<div class="tr-case">${trOrigin()}　${esc(t.topics.join("、"))}
    <p>${esc(k.matchReason)}</p>${current?"":block("资料库已更换，仅展示评估时保存的编号与汇总。","warn")}
    ${show(t.current,"本期",t.period.start,t.period.end)}${show(t.previous,"前期",t.period.previousStart,t.period.previousEnd)}</div>`,
    button("close","返回差异","","light")+(current?`<a class="btn primary" href="#penalty/linked/${encodeURIComponent(b.id)}/${encodeURIComponent(r.id)}">查看全部明细 ${icon("next",16)}</a>`:""),"wide");
}


async function trAction(action,id) {
  switch(action) {
    case "tr-group":
      trFocus.page=Number(id);trFocus.active="";trRiskMount();
      motionIn($("tr-work"));
      $("tr-work").querySelector(".tr-item")?.focus({preventScroll:true});
      return;
    case "tr-level":
      trFocus.mode=id;trFocus.active="";trFocus.page=0;
      if (location.hash!==trUrl(pmBatch)) {
        history.replaceState(null,"",trUrl(pmBatch));pmHash=location.hash;
      }
      trRiskMount();
      motionIn($("tr-work"));
      if (document.activeElement===document.body)
        ($("tr-chips").querySelector('[aria-pressed="true"]') || $("tr-work").querySelector(".tr-item"))?.focus({preventScroll:true});
      return;
    case "tr-row": {
      const row = trFocus.rows.find(r=>r.id===id);
      const detail = $("tr-selected");
      if (!row || !detail) return;
      trFocus.active=id;
      history.replaceState(null,"",trUrlRow(pmBatch.id,id));pmHash=location.hash;
      for (const item of $("tr-work").querySelectorAll(".tr-item"))
        item.setAttribute("aria-current",String(item.dataset.id===id));
      detail.innerHTML = trDetail(pmBatch,row);
      detail.scrollTop = 0;
      motionIn(detail);
      if (window.matchMedia("(max-width: 960px)").matches || detail.getBoundingClientRect().top < 0)
        detail.scrollIntoView({block:"start",behavior:riReduce.matches?"instant":"smooth"});
      return;
    }
    case "tr-cases":return trCases(id);

    case "tr-archive":return trArchive();
    case "tr-rerate":return trRerate(id);
    case "tr-confirm":
      requireValue(pmBatch?.id===id,"批次已切换，请重新选择。");
      return pmRun({riskBatch:id,rev:pmBatch.rev,generation:state.model.generation,riskRev:state.riskRev||0,trendEnd:trCutoff()});
    case "tr-record":return trRecord(id);
    case "tr-mode":
      trWide=id==="wide";
      for(const control of $("tr-table-root").querySelectorAll('[data-do="tr-mode"]'))
        control.setAttribute("aria-pressed",String(control.dataset.id===id));
      trDrawTable();return;
    case "tr-q-reset":
      for (const el of $("tr-table-root").querySelectorAll(".tr-filters input, .tr-filters select"))el.value="";
      return trFilter();
    case "tr-page": {
      trPage=Math.min(Math.max(1,Number(id)),Math.ceil(trFiltered.length/8));
      const offset=$("tr-body").querySelector(".tr-scroll")?.scrollLeft||0;
      trDrawTable();$("tr-body").querySelector(".tr-scroll").scrollLeft=offset;
      $("tr-count").scrollIntoView({block:"nearest"});return;
    }
    case "tr-export":return trExport();
  }
}
