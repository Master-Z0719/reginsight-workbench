"use strict";
// 同一个分析批次可从制度、外规和差异分析清单进入。网址只记录范围，查看不触发模型。
let pmBatch = null, pmHash = "", pmJob = "", pmSetup = null;
const pmBatches = () => state.policies?.batches || [];
const pmRecords = () => state.policies?.rows || [];
const pmLookup = id => pmBatches().find(b=>b.id===id);
const pmCatalogs = () => files("external").filter(d=>d.themeCount && d.themeCount===d.themeTotal);
const pmGo = (id, policy="", revise=false) => route("gaps","matrix",id+(policy?"/"+policy:"")+(revise?"/revise":""));
// R 编号和 G 编号只在各自批次内定位，避免跳到同编号的另一份外规。
const pmRowHref = (batchId, rowId) => "#gaps/matrix/"+encodeURIComponent(batchId)+"/row/"+encodeURIComponent(rowId);
function pmHasConclusion(batch) {
  if (batch.textOnly) return false;
  const states = batch.rows?.map(row=>row.status) || Object.values(batch.codes || {});
  return states.length ? states.some(s=>["满足","部分满足","未满足"].includes(s)) : batch.total > batch.pending+(batch.execution?.failed||0);
}
function pmNewerBatch(batch) {
  const ids = new Set(batch.policies.map(p=>p.id));
  // 概览按新到旧排列。同范围优先跳至最新有结论的正式分析，文本结果仅作备选。
  let text;
  for (const b of pmBatches()) {
    if (b.id===batch.id) break;
    if (b.outdated || b.external!==batch.external || b.project!==batch.project || b.day!==batch.day ||
        b.policies.length!==ids.size || !b.policies.every(p=>ids.has(p.id))) continue;
    if (pmHasConclusion(b)) return b;
    if (!text && b.textOnly) text=b;
  }
  return pmHasConclusion(batch) ? undefined : text;
}
const pmModeName = b => b.textOnly ? (pmNewerBatch(b) ? "历史文本对照" : "上传文本对照") :
  b.legacy || pmNewerBatch(b) ? "历史对照" : "制度对照";
function pmTotals(b) {
  const c = mxCoverage(b);
  const failed=b.execution?.failed || 0;
  const missing=Math.max(0,b.total-b.textCompared-failed);
  const issues=b.focusSummary
    ? (b.focusSummary.actionCount?badge(b.focusSummary.actionCount+" 项需处理","amber"):"")+
      (b.focusSummary.watchCount?badge(b.focusSummary.watchCount+" 项建议关注"):"")+
      (b.focusSummary.reviewCount?badge(b.focusSummary.reviewCount+" 项待复核"):"")
    : (b.gaps ? badge(b.gaps+" 项差距","amber") : "");
  const totals = b.textOnly
    ? badge(`文本已判断 ${b.textCompared} / ${b.total} 项`) +
      badge(b.textGaps+" 项文本差异", b.textGaps ? "amber" : "") +
      (missing ? badge(missing+" 项依据不足") : "")
    : badge(b.total+(b.controlReview?" 个核对项":" 条监管重点")) + issues +
      (b.pending ? badge(b.pending+(b.controlReview?" 项待补证":" 项依据不足"),"amber") : "");
  const tasks = !b.textOnly && b.taskCount ?
    badge(`内化任务 ${b.taskCount} 项 · 已验证 ${b.verifiedCount || 0}`, "green") : "";
  return `<div class="pm-coverage"><b>${c.label} ${c.rate}</b><span>含部分覆盖 ${c.inclusive}</span></div>` +
    totals + (failed ? badge(failed+" 项复核未完成","amber") : "") + tasks + (b.execution ? `<span class="mx-caption">${esc(b.execution.risk)}</span>` : "") + (b.outdated ? badge("目录已更新","amber") : "");
}

function openPolicyMatrix(id, revise=false) {
  const d = pmRecords().find(p=>p.id===id);
  const candidates = (d?.batches||[]).map(pmLookup).filter(Boolean);
  const batch = candidates.find(b=>!b.outdated && (!revise || b.gaps)) || candidates[0];
  if (!batch) return policyMatch([id]);
  pmGo(batch.id,id,revise);
}
function pmFromLink(args={}) {
  const study = caseBy(args.record);
  const ext = args.single || args.ext || study?.refs?.join(",") || "";
  const found = args.record && pmBatches().find(b=>(b.id===args.record || b.record===args.record) && !b.outdated);
  if (found && !args.force) return pmGo(found.id);
  const ids = args.policies?.split(",").filter(Boolean) || study?.used || [];
  return policyMatch(ids,ext.split(",").filter(Boolean),false,args.project || study?.initiative || "",args.topic,study?.day);
}
const pmCriteria=()=>({topic:text("pm-topic"),role:text("pm-role"),extra:text("pm-extra"),day:text("pm-asof")});
function pmCheckDiscovery() {
  const box=$("pm-found");
  if (!box?.dataset.query) return;
  if (box.dataset.query!==JSON.stringify(pmCriteria())) {
    delete box.dataset.query;
    box.innerHTML=block("检索条件已改变，之前的选择已清除。请重新查找外规。","warn");
    return;
  }
  const next=box.querySelector('[data-do="pm-chosen"]');
  if (next) next.disabled=!pmChecked("pm-found-ids").length;
}
function pmDiscover() {
  modal("按业务找外规",
    field("pm-topic","业务领域","","例如，托管业务或关联交易",60)+
    field("pm-extra","补充关键词（选填）","","例如，资产隔离",150)+
    '<div class="twocol">'+field("pm-role","机构角色","商业银行","",100)+field("pm-asof","评估日",state.today,"",10,"date")+"</div>"+
    block("在已收录外规中查找相关原文。检索结果仅供选取范围，选择制度后可由 AI 核对。")+
    '<div id="pm-found" aria-live="polite"></div>',button("close","取消","","light")+button("pm-find","查找外规","search","primary"),"wide");
  const body=dlg.querySelector(".dbody");
  body.addEventListener("input",pmCheckDiscovery);
  body.addEventListener("change",pmCheckDiscovery);
  $("pm-topic").focus();
}
function pmHistory() {
  const batches = pmBatches().filter(b=>!activeProject || b.project===activeProject);
  const summary = b=>`<article class="pm-card">
    ${glyph("gaps")}<div class="pm-desc">
     <button class="recordtitle" ${attr("pm-view",b.id)}>${esc(b.title)}</button>
     <div class="meta pm-meta">${badge(pmModeName(b),b.textOnly?"pm-text-only":"")}<span>${esc(uiEdition(b.version))}</span><span>评估日 ${esc(b.day)}</span></div>
     <div class="meta pm-meta"><span>分析时间 ${esc(fmt(b.created))}</span><span>${esc(b.model)}</span></div>
      <details class="pm-files"><summary>查看参与对照的 ${b.policies.length} 份制度</summary>
        <div class="pm-refs">${b.policies.map(p=>`<button type="button" ${attr("pm-ref",b.id+"|"+p.id)} title="${esc(p.title)}">${esc(p.title)} · ${esc(uiEdition(p.version))}</button>`).join("")}</div>
      </details>
    </div>
    <div class="pm-totals">${pmTotals(b)}</div>
    <div class="toolbar">${button("pm-view",b.riskConfig&&!b.outdated?"查看重点":"查看矩阵","next","light mini",b.id)}
      ${mxHistoryActions(b)}</div></article>`;
  const other = state.studies.filter(s=>s.results && !pmBatches().some(b=>b.id===s.id) && (!activeProject || activeProject===s.initiative));
  return header("差异分析","每次覆盖检查都会保存为一个批次。先看重点问题，再根据条款影响和关联处罚核对风险与整改计划。",
     button("pm-create","发起覆盖检查","plus","primary"))+
    trOverview(batches)+
    `<section class="panel pm-history"><div class="headrow"><h3>分析批次 · ${batches.length}</h3>
    ${state.projects.length?`<select aria-label="所属项目" id="project-filter">${options(initList(true),activeProject)}</select>`:""}</div>
    ${batches.map(summary).join("") || empty("split","尚无分析批次","选择有条款目录的外规与内部制度，或由 AI 识别适用外规。",button("pm-create","选择制度","book","light"))}
    </section><div class="toolbar tr-links">${button("tr-archive","报告与草案","folder","link")}${button("intake","上传对照资料","up","link","gaps")}</div>`+
    (other.length?`<details class="panel pm-history"><summary>早期专项分析 · ${other.length}</summary>${other.map(studyRow).join("")}</details>`:"")+
    (files("gaps").length?`<details class="panel pm-history"><summary>上传的对照资料</summary>${materialList(false)}</details>`:"");
}
function pmEarlierBatch(batch, policy) {
  const newer = pmNewerBatch(batch);
  if (!newer && (batch.textOnly || !batch.versionNote || pmHasConclusion(batch) || batch.rows.some(r=>r.current))) return "";
  const action = newer
    ? button(policy?"pm-ref":"pm-view",newer.textOnly?"查看同范围文本对照":"查看最新差异分析","next","light mini",newer.id+(policy?"|"+policy:""))
    : button("pm-rematch","重新映射","split","light mini");
  const stamp=newer?.created ? " · "+esc(fmt(newer.created)) : "";
  if (newer && !newer.textOnly) return `<div class="pm-previous"><span>这是历史结果。同一评估日和制度范围已有正式差异分析${stamp}。</span>${action}</div>`;
  if (batch.textOnly) return `<div class="pm-previous"><span>这是历史结果。相同范围已有更新的文本对照${stamp}。</span>${action}</div>`;
  return `<div class="pm-previous"><span>本批次未形成正式覆盖结论。${newer ?
    "这是历史结果。同一评估日和制度范围已有文本对照结果"+stamp+"。" : "可重新映射，按已上传的制度文本查看差异和建议。"}</span>${action}</div>`;
}
function pmBatchBar(pid){
  const id=pmBatch.id, b=pmLookup(id);
  const choices=pmBatches().filter(x=>pid ? x.policies.some(p=>p.id===pid) : x.external===pmBatch.external);
  const picker=choices.length>1 ? `<select id="pm-switch" aria-label="切换分析批次">${choices.map(x=>{
    const heading=pmModeName(x)+" · "+fmt(x.created);
    const scope=pid ? x.title : x.policies.map(p=>p.title).join("、");
    return `<option value="${esc(x.id)}" data-heading="${esc(heading)}" ${x.id===id?"selected":""}>${esc(heading+" · "+scope)}</option>`;
  }).join("")}</select>` : "";
  const prior=pmEarlierBatch(pmBatch,pid);
  return (b?.outdated ? block("外规目录或内规版本信息已更新。当前为历史批次，请重新映射查看最新结果。","warn") : "")+
    `<div class="pm-switch"><span>${choices.length>1?"该"+(pid?"制度":"外规")+"参与 "+choices.length+" 批分析":"分析时间 "+esc(fmt(pmBatch.created))}</span>${picker}${button("pm-refresh-batches","刷新批次","","link mini")}</div>`+
    (prior||(!b?.outdated&&pmBatch.earlierChecks?'<p class="pm-prior-rule">本批保留升级前的核对结果。要用当前规则重新分析，请点「重新映射」。</p>':""));
}
// Only refresh the batch navigator. Preserve the selected historical row, draft and scroll.
let pmRefreshing=null;
const pmMarkup=new WeakMap();
async function pmRefreshBatches(manual=false){
  const page=location.hash, bar=$("pm-batch-info"), snapshot=state;
  if(!pmBatch || pmHash!==page || !bar || document.hidden || pmRefreshing===bar ||
      (!manual && (document.activeElement?.id==="pm-switch" || document.activeElement?.dataset?.choice==="pm-switch" ||
        bar.querySelector?.('[data-choice="pm-switch"][aria-expanded="true"]') || (typeof dlg!=="undefined" && dlg.open))))return;
  pmRefreshing=bar;
  const valid=()=>state===snapshot && pmHash===page && location.hash===page && bar===$("pm-batch-info");
  try{
    const fresh=await api("overview");
    if(!valid())return;
    const batches=fresh.policies?.batches;
    if(fresh.release!==state.release || fresh.area!==state.area || !batches?.some(x=>x.id===pmBatch.id)){
      bar.innerHTML=block("当前批次或工作台已更新，请刷新页面后重新选择批次。","warn");
      return;
    }
    const policy=page.split("/")[3],pid=pmBatch.policies.some(p=>p.id===policy)?policy:"";
    state.policies.batches=batches;
    const html=pmBatchBar(pid);
    const warning=$("pm-refresh-note");
    if(warning)warning.textContent="";
    if(html!==pmMarkup.get(bar)){
      bar.innerHTML=html;
      pmMarkup.set(bar,html);
      const picker=$("pm-switch");
      if(picker)picker.onchange=e=>pmGo(e.target.value,pid);
    }
    if(manual)toast("已更新批次列表，当前查看的结果未切换。");
  }catch(e){
    if(valid()){
      const warning=$("pm-refresh-note");
      if(warning)warning.textContent="未能更新批次列表。若已重启工作台，请刷新页面。";
      if(manual)toast(e.message,true);
    }
  }finally{if(pmRefreshing===bar)pmRefreshing=null;}
}
if(typeof window!=="undefined" && window.addEventListener){
  window.addEventListener("focus",()=>pmRefreshBatches());
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)pmRefreshBatches();});
}
function pmPage(){
  const [,mode,id,policy,intent]=location.hash.split("/");
  if (mode!=="matrix") {pmBatch=null;pmHash="";return pmHistory();}
  if (!pmBatch || pmHash!==location.hash) return '<div id="pm-loading" class="loading">正在读取差异矩阵…</div>';
  const pid = pmBatch.policies.some(p=>p.id===policy)?policy:"";
  const noteBar='<div id="pm-batch-info" aria-live="polite">'+pmBatchBar(pid)+'</div><div id="pm-refresh-note" role="status"></div>';
  const riskView=pmBatch.riskConfig&&!pmBatch.outdated&&!pmBatch.textOnly;
  if (riskView && (!policy || policy==="risk")) return noteBar+trRiskPage(pmBatch,intent);
  const back=riskView ? trBack(pmBatch) : (!pmBatch.outdated&&!pmBatch.textOnly&&!pmBatch.legacy?trUpgrade(pmBatch):"");
  return noteBar + back + matrixPage(pmBatch,pid,intent==="revise",policy==="row"?intent:"");
}
async function pmMount(){
  if ($("tr-risk")) {
    trRiskMount();
    if ($("pm-switch")) $("pm-switch").onchange=e=>pmGo(e.target.value);
    return;
  }
  if ($("mx")) {
    matrixMount();
    if ($("pm-switch")) $("pm-switch").onchange=e=>pmGo(e.target.value,mxView.initialPolicy);
    return;
  }
  const holder=$("pm-loading");
  if (!holder) return;
  const page=location.hash;
  try {
    const id=page.split("/")[2],only=pmBatches()[0];
    if(state.area==="trend-preview"&&!pmLookup(id)&&pmBatches().length===1&&only.model?.startsWith("内置演示")){
      return pmGo(only.id);
    }
    const b=await api("matrix-detail",{id});
    if (page!==location.hash || !holder.isConnected) return;
    const target = page.split("/")[3] === "row" && page.split("/")[4];
    pmBatch={...b,outdated:b.outdated || !!pmLookup(b.id)?.outdated};
    pmHash=page;
    const pending=page.split("/")[3]==="pending" && !b.textOnly;
    if (target || pending || mxView?.filter.fromPending) mxView=null;
    render();
    // 只在首次由外规清单进入时定位。后续刷新不能覆盖用户自己的筛选。
    if (pending && $("mx")) {
      mxView.filter.status="待补证";
      mxView.filter.fromPending=true;
      mxUpdate();
      $("mx-grid").scrollIntoView({block:"nearest"});
    }
    if (target) {
      if (!b.rows.some(r=>r.id===target || r.code===target || r.catalogCode===target))
        return toast("本批次未找到对应编号，请查看完整矩阵。",true);
      const selected = $("mx").clientWidth < 960 ? $("mx-details") : $("mx-grid").querySelector(".mx-on");
      selected?.scrollIntoView({block:"start"});
    }
  } catch(e) {
    if(holder.isConnected)holder.innerHTML=empty("info","无法打开分析批次",e.message,button("pm-back","返回差异分析","back","light"));
  }
}
function pmVersionCaption(d) {
  const v=d.status==="待核实" && d.versionDecision;
  return v?.state ? [v.day,"AI 判断为"+v.state].filter(Boolean).join(" ") :
    "登记为"+(d.status || d.versionLabel || "待核实");
}
function pmInputs(name,docs,ids,policy=false) {
  return `<div class="pm-options">${docs.map(d=>`<label><input type="checkbox" name="${name}" value="${esc(d.id)}" ${ids.includes(d.id)?"checked":""}>
    <span>${esc(d.title)}<small>${esc([uiEdition(d.version,d.displayVersion),policy?pmVersionCaption(d):d.themeCount+" 条监管重点",policy?d.department:d.issuer].filter(Boolean).join(" · "))}</small></span></label>`).join("")}</div>`;
}
const pmChecked=name=>Array.from(dlg.querySelectorAll('input[name="'+name+'"]:checked'),el=>el.value);
function pmEligibility(p,day){
  const v=p.versionDecision;
  if (p.status==="待核实" && (!v || v.day!==day)) return {
    state:"待核验",reason:v?.day?"上次评估日为 "+v.day+"，需核实本次效力":"尚无本次评估日的生效依据"
  };
  const known=p.status==="待核实" ? v.state : p.status;
  if (known!=="现行") return {state:known||"待核验",reason:v?.day===day?v.reason:""};
  const start=v?.day===day&&v.effective||p.effective, end=v?.day===day&&v.until||p.until;
  if(start && day<start)return {state:"未生效",reason:"生效日 "+start};
  if(end && end<=day)return {state:"已失效",reason:"失效日 "+end};
  return {state:"现行"};
}
function pmScopeSummary(ids,ext,day) {
  const a=ids.size,b=ext.size;
  const invalid=!day?"请选择评估日":!a || !b?"内规和外规至少各选 1 份":a>12 || b>20?"最多选 12 份内规和 20 份外规":"";
  const counts=`已选 ${a} 份内规、${b} 份外规`;
  const send=$("pm-send-count"), summary=$("pm-send-list");
  if (!send || !summary) return;
  const next=dlg.querySelector('[data-do="pm-start"]');
  if (next) next.disabled=!!invalid;
  send.textContent=counts+(invalid?" · "+invalid:"");
  const selected=(docs,set)=>docs.filter(d=>set.has(d.id)).map(d=>
    `<li>${esc([d.title,uiEdition(d.version,d.displayVersion)].filter(Boolean).join(" · "))}</li>`).join("");
  summary.innerHTML=`<strong>内规正文及版本依据 · ${a} 份</strong><ul>${selected(pmRecords(),ids)}</ul>
    <strong>外规目录及相关原文 · ${b} 份</strong><ul>${selected(pmCatalogs(),ext)}</ul>`;
}
function pmPreflight(){
  const el=$("pm-preflight");
  if(!el)return;
  const ids=new Set(pmChecked("pm-policies")), day=text("pm-day");
  pmScopeSummary(ids,new Set(pmChecked("pm-ext")),day);
  const period=$("pm-period");
  if(period && period.dataset.day!==day){period.dataset.day=day;period.innerHTML=trCoverage(day)}
  const docs=pmRecords().filter(p=>ids.has(p.id)).map(p=>({name:p.title,...pmEligibility(p,day)}));
  const pending=docs.filter(p=>p.state!=="现行"), ready=docs.length-pending.length;
  const unknown=pending.filter(p=>["待核验","依据不足","待核实"].includes(p.state)).length;
  const other=pending.length-unknown;
  const status=[ready&&ready+" 份现行",unknown&&unknown+" 份待核验",other&&other+" 份非现行"].filter(Boolean).join(" · ");
  const plan=(!day || !docs.length)?"":(unknown?"分析时将核实 "+unknown+" 份制度在本次评估日的生效依据。施行日期或适用版本不明确时，建议先补充制度信息。":"")+
    (!ready?"若无现行内规，将只做文本对照，不生成整改任务。":"仅使用本次评估日的现行内规计算正式覆盖率。");
  el.innerHTML='<b>'+esc(!day?"请选择评估日":!docs.length?"选择内规后预检版本":"按 "+day+" 预检 · "+status)+'</b><span>'+esc(plan)+'</span>'+
    (day&&pending.length?'<details><summary>查看待核验和非现行版本 · '+pending.length+' 份</summary>'+
      pending.map(p=>'<p>'+esc([p.name,p.state,p.reason].filter(Boolean).join(" · "))+'</p>').join("")+'</details>':"");
}
function policyMatch(ids=[],ext=[],redo=false,project=currentProject(),topic="",asof=""){
  const policies=pmRecords(), sources=pmCatalogs();
  if(!policies.length || !sources.length) {
    const noPolicy=!policies.length;
    modal("准备分析资料",block(noPolicy?"请先上传需要检查的内部制度。":"请先在外规中心完成至少一份外规的 AI 条款归纳。"),
      button("close","取消","","light")+(noPolicy?button("intake","上传制度","up","primary","internal"):button("pm-external","打开外规中心","next","primary")));
    return;
  }
  const auto=!ext.length;
  pmSetup={redo,project,model:state.model.generation,riskRev:state.riskRev||0};
  const selected=ids.length?ids:policies.filter(d=>d.latest && d.versionLabel==="现行").slice(0,12).map(d=>d.id);
  const included=auto?sources.slice(0,20).map(d=>d.id):ext;
  modal(redo?"重新映射":"发起覆盖检查",
    `<div class="pm-design">
    <div class="twocol">${field("pm-day","评估日",asof || state.today,"",10,"date")}${select("pm-mode","外规匹配方式",[["auto","AI 筛选相关外规后对照"],["direct","对照所选全部外规"]],auto?"auto":"direct")}</div>
    <div class="pm-picks"><section><h4>内部制度 · 最多 12 份${button("pm-clear","清空内规","","link mini","pm-policies")}</h4>${pmInputs("pm-policies",policies,selected,true)}</section>
    <section><h4>外规范围 · 最多 20 份${button("pm-clear","清空外规","","link mini","pm-ext")}</h4>${pmInputs("pm-ext",sources,included)}</section></div>
    <div class="pm-preflight" id="pm-preflight" role="status"></div>
    <div id="pm-period" aria-live="polite"></div>
    <details id="pm-send"><summary>本次发送的资料与处理方式</summary>
    <div id="pm-send-list"></div>
    ${block("每份匹配到的外规生成一个批次。AI 会核实版本、逐项比对，并在形成正式差距后处理风险和整改建议。")}
    ${trConsent()}
    ${state.model.configured?block("将所选资料、差距、风险与整改建议发送给 "+state.model.model+"。自动匹配、补核与任务规划可能计费。"+(redo?"本次会重新调用模型，保留旧批次。":"系统会检查是否可复用已有完整结果。"),"warn"):block("请先配置 DeepSeek 模型。","warn")}
    </details>
    </div>`,
    `<div class="pm-send-info"><b aria-live="polite" id="pm-send-count"></b>
    <span>${state.model.configured?"将发送至 "+esc(state.model.model)+" · 可能计费":"尚未配置模型"}</span>
    ${button("pm-summary","查看发送内容","","link mini")}</div>`+
    button("pm-restore","恢复初选","","link mini")+button("close","取消","","light")+
    (state.model.configured?button("pm-start","确认范围并分析","split","primary"):button("model","配置模型","","primary")),"wide pm-dialog");
  dlg.querySelector(".pm-design")?.addEventListener("change",pmPreflight);
  pmPreflight();
}
async function pmRun(body){
  const j=await api("policy-match",{riskRev:state.riskRev||0,...body,controlReview:true,consent:true});
  pmTrack(j,body.planBatch).catch(errorMessage);
}
async function pmTrack(job,planBatch=job.planBatch){
  const key=job.job;
  pmJob=key;
  let info=job, show=true;
  function paint(){
    modal(job.riskBatch?"AI 复核风险与整改计划":planBatch?"AI 规划内化任务":"AI 制度匹配",`<div id="pm-progress" role="status" data-job="${esc(key)}"></div><progress id="pm-meter" max="${job.count}" value="0"></progress><div class="pm-preflight" id="pm-version-run"></div>`+
      block(planBatch?"仅补充缺少任务的差距，不覆盖已有安排。":"可以先处理其他工作，已完成的批次会保存在差异分析中。"),
      button("pm-cancel","停止后续请求","","light",key)+button("close","后台运行","","primary"));
  }
  paint();
  while (info.state==="running") {
    if (!dlg.open || $("pm-progress")?.dataset.job!==key) show=false;
    if (show) {
      $("pm-progress").textContent=info.message;
      if(info.versionStage){
        const v=info.versionStage;
        $("pm-version-run").innerHTML='<b>评估日现行 '+v.current+' / '+v.total+' 份</b><span>'+esc(v.mode)+'</span>'+
          (v.reasons.length?'<details><summary>查看未采用的版本及原因</summary>'+v.reasons.map(r=>'<p>'+esc(r)+'</p>').join("")+'</details>':"");
      }
      $("pm-meter").value=info.completed;
    }
    await new Promise(resolve=>setTimeout(resolve,1100));
    info=await api("progress",{job:key});
  }
  if (pmJob===key) pmJob="";
  const front=show && dlg.open && $("pm-progress")?.dataset.job===key;
  if(front)finishModal();
  await refresh();
  if (front && info.output) {await material(info.output);toast("修订草案已保存到工作区");}
  else if (planBatch && current==="gaps" && pmBatch?.id===planBatch && !dlg.open && !$("asktext")?.matches(":focus")) {
    pmHash="";
    render();
    toast(info.message,info.state==="failed");
  }
  else if (front && info.ids?.length && info.state==="done") {
    pmHash="";
    pmGo(info.ids[0]);
  }
  else {
    if(!dlg.open && !document.activeElement?.matches("input,textarea,select,[contenteditable=true]")) {
      if(current==="gaps" && pmBatch && info.ids?.includes(pmBatch.id)) pmHash="";
      if(current==="tasks" || current==="internal" || current==="gaps" && (!pmBatch || !pmHash)) render();
    }
    toast(info.message,info.state==="failed");
  }
}
function pmMatrixCsv(b){
  const names=new Map(b.policies.map(p=>[p.id,p.title+" "+uiEdition(p.version)]));
  const c=mxCoverage(b);
  const versions=b.policies.filter(p=>p.versionDecision?.state).map(p=>{
    const v=p.versionDecision;
    return [mxPolicyName(p),v.state,v.effective && "生效 "+v.effective,v.until && "失效 "+v.until,
      v.reason,...(v.evidence||[]).map(e=>[e.source,mxVersionUrl(e.url)].filter(Boolean).join(" "))]
      .filter(Boolean).join(" · ");
  }).join("；");
  const columns=["批次","评估日","外规","版本","记录",b.controlReview?"核对项编号":"监管重点","标题","领域","外规要求","外规引文","内规范围","原文依据",
    ...(b.textOnly ? ["上传内规条文","文本差异","文本覆盖情况","风险提示","文本判断依据","修改建议","适用范围"] :
      ["内规现状","差距","满足度","差异风险","判断依据","整改建议","整改状态","任务编号","内化任务","维度","负责人",
        "优先级","截止日期","任务状态","进度","任务来源","整改步骤","验收标准","证明材料要求","验证结论","验证依据","验证时间","版本说明"]),
    "AI 版本判断",b.controlReview?"本批核对项数":"本批监管重点数","完全覆盖项数","部分覆盖项数",c.label+"（完全覆盖 / 全部）","含部分覆盖比例（完全及部分覆盖 / 全部）"];
  if (b.controlReview) columns.push("目录编号","目录主题","外规原文位置","外规完整段落","事实编号","执行模式","处罚研判情况","任务情况");
  const byFact=b.controlReview&&Number.isFinite(b.execution?.factRate);
  if(byFact)columns.push("原文事实数","完全覆盖事实数（同一核对项共用结论）","按原文事实折算的完全覆盖率");
  if (b.riskConfig) columns.push(...trCsvColumns);
  const rows=b.rows.map(r=>{
    const v=b.textOnly ? mxTextFields(r) : r;
    const tasks=mxTasks(r);
    const taskColumn=read=>tasks.map(t=>read(t)||"—").join("\n");
    return [b.id,b.day,b.title,b.version,r.id,r.code,r.title,r.domain,r.requirement,(r.quotes||[]).join("\n"),
      b.policies.map(p=>names.get(p.id)).join("\n"),(r.evidence||[]).map(t=>[names.get(t.policy),t.loc,t.quote].join("　")).join("\n"),
      v.current,v.gap,b.textOnly?mxTextStatus(r):mxFormalLabel(r),b.textOnly?mxTextLevel(r):r.level,
      r.reason,v.advice,...(b.textOnly?[mxTextScope(b)]:[
        ["部分满足","未满足"].includes(r.status)?mxRemediation(r):"",
        ...["code","title","dimension","owner","priority","due"].map(k=>taskColumn(t=>t[k])),
        taskColumn(mxTaskState),taskColumn(t=>mxProgress(t)+"%"),
        ...["origin","next","acceptance","evidence"].map(k=>taskColumn(t=>t[k])),
        ...["verdict","reason","at"].map(k=>taskColumn(t=>t.verification?.[k])),b.versionNote]),
      versions,c.total,c.full,c.partial,c.rate,c.inclusive,
      ...(b.controlReview?[r.catalogCode,r.catalogTitle,(r.sourceRefs||[]).map(v=>v.path||v.loc||v.sid).join("、"),(r.sourceRefs||[]).map(v=>b.sourceIndex?.[v.sid]).filter(Boolean).join("\n"),(r.factIds||[]).join("、"),b.execution.mode,b.execution.risk,b.execution.taskStatus]:[]),
      ...(byFact?[b.execution.facts,b.execution.factFull,b.execution.factRate+"%"]:[]),
      ...(b.riskConfig?trCsvValues(b,r):[])];
  });
  const cell=v=>{
    let raw=String(v??"");
    if (/^\s*[=+@-]/.test(raw))raw="'"+raw;
    return '"'+raw.replaceAll('"','""')+'"';
  };
  return "\ufeff"+[columns,...rows].map(row=>row.map(cell).join(",")).join("\r\n");
}
function pmExport(b){
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([pmMatrixCsv(b)],{type:"text/csv;charset=utf-8"}));
  link.download=(b.textOnly?"上传文本对照矩阵-":"差异分析矩阵-")+b.id+".csv";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),20000);
}
async function pmAction(a,id){
  const b=pmBatch, r=b?.rows.find(v=>v.id===id);
  if (b?.textOnly && ["pm-plan","pm-plan-ai","pm-task","pm-assign","pm-revise","pm-draft"].includes(a))
    return toast("本批次只对照上传文本，无法派发整改任务或生成正式修订草案。",true);
  switch(a){
    case "pm-find": {
      const box=$("pm-found"), criteria=pmCriteria(), key=JSON.stringify(criteria);
      box.dataset.query=key;
      box.innerHTML=block("正在检索已收录的外规…");
      let res;
      try {
        res=await api("discover",criteria);
      } catch (error) {
        if (box!==$("pm-found") || box.dataset.query!==key) return;
        box.innerHTML="";
        delete box.dataset.query;
        throw error;
      }
      // 用户可能在本地检索返回前修改业务、日期或关闭弹窗。
      if (box!==$("pm-found") || box.dataset.query!==key || key!==JSON.stringify(pmCriteria())) return;
      const ready=new Set(pmCatalogs().map(d=>d.id));
      box.innerHTML=`<h3>“${esc(criteria.topic)}”检索到 ${res.found} 份相关外规</h3>`+
        res.rows.filter(x=>x.suggested).map(x=>`<section class="preview">
        <label class="check"><input type="checkbox" name="pm-found-ids" value="${esc(x.id)}" ${ready.has(x.id)?"checked":"disabled"}>
        <b>${esc(x.title)}</b></label><div class="meta">${esc(x.relevance)}</div>
        ${(x.samples||[]).slice(0,1).map(s=>lines(s.text.slice(0,150))).join("")}
        ${ready.has(x.id)?`<a class="textlink" href="#external/read/${encodeURIComponent(x.id)}">查看条款目录</a>`:button("read-one","打开外规解读","","link",x.id)}</section>`).join("")+
        (res.rows.some(x=>x.suggested&&ready.has(x.id))?button("pm-chosen","用所选外规对照制度","next","light"):"");
      $("pm-found").scrollIntoView({block:"nearest"});return;
    }
    case "pm-chosen":{
      requireValue($("pm-found")?.dataset.query===JSON.stringify(pmCriteria()),"检索条件已改变，请重新查找外规。");
      const selected=pmChecked("pm-found-ids");
      requireValue(selected.length,"请选择有条款目录的外规。");
      return policyMatch([],selected,false,"",text("pm-topic"),text("pm-asof"));
    }
    case "pm-refresh-batches": return pmRefreshBatches(true);
    case "pm-view": return pmGo(id);
    case "pm-pending": return route("gaps","matrix",id+"/pending");
    case "pm-delete": {
      const target=b?.id===id?b:pmLookup(id);
      requireValue(target,"该批次已不存在，请刷新列表。");
      const scope=target.policies.map(p=>p.title+" · "+uiEdition(p.version)).join("、");
      return modal("删除这批差异分析？",
        "<h3>"+esc(target.title)+"</h3>"+lines(scope)+
        block(fmt(target.created)+"　·　"+(target.total??target.rows.length)+(target.controlReview?" 个核对项":" 条监管重点")+"　·　批次 "+target.id)+
        block("仅删除本批对照结果"+(target.legacy?"和关联的风险标记":"")+"，并重新统计覆盖率。删除后无法撤销。","warn")+
        lines("保留外规解读、内规原件、其他批次、已派发任务和已生成的交付物。"),
        button("close","取消","","light")+button("pm-delete-confirm","确认删除","trash","primary danger",id+"|"+target.rev));
    }
    case "pm-delete-confirm": {
      const [ref,rev]=id.split("|");
      await api("matrix-delete",{id:ref,rev:Number(rev),confirm:true});
      selectIds.delete(ref);
      if(mxView?.batch.id===ref) mxView=null;
      if(b?.id===ref) {
        pmBatch=null;pmHash="";resetChat();
        history.replaceState(null,"","#gaps");
      }
      return refreshed("已删除本批差异分析，原件和外规解读已保留。");
    }
    case "pm-ref": return pmGo(...id.split("|"));
    case "pm-back": return route("gaps");
    case "pm-external": return route("external");
    case "pm-create": return policyMatch();
    case "pm-clear":
    case "pm-restore":
      for (const box of dlg.querySelectorAll('input[name="pm-ext"],input[name="pm-policies"]')) {
        if (a==="pm-restore") box.checked=box.defaultChecked;
        else if (box.name===id) box.checked=false;
      }
      return pmPreflight();
    case "pm-summary": {
      const details=$("pm-send");
      details.open=true;
      details.querySelector("summary").focus({preventScroll:true});
      details.scrollIntoView({block:"start"});
      return;
    }
    case "pm-start": {
      const ids=pmChecked("pm-policies"), externals=pmChecked("pm-ext");
      requireValue(text("pm-day"),"请选择评估日。");
      requireValue(ids.length && ids.length<=12 && externals.length && externals.length<=20,"请选择 1 至 12 份制度和 1 至 20 份外规。");
      return pmRun({ids,externals,day:text("pm-day"),trendEnd:trCutoff(),auto:text("pm-mode")==="auto",autoTasks:true,redo:pmSetup.redo,project:pmSetup.project,generation:pmSetup.model,riskRev:pmSetup.riskRev});
    }
    case "pm-rematch": return policyMatch(b.policies.map(p=>p.id),[b.external],true,b.project,"",b.day);
    case "pm-export": return pmExport(b);
    case "pm-cancel": await api("cancel",{job:id}); return toast("正在停止后续请求");
    case "pm-report": {
      const d=await api("matrix-report",{id:b.id});
      await refresh();return material(d.id);
    }
    case "pm-plan": {
      requireValue(b?.id===id && !b.outdated,"当前批次的外规目录或内规版本信息已更新，请重新映射。");
      const missing=b.rows.filter(mxPending).length;
      requireValue(missing,"本批次没有需要补充的内化任务。");
      if (state.model.configured) {
        pmSetup={planBatch:id,model:state.model.generation};
        return modal("为 "+missing+" 项差距补生成内化任务",
          block("仅补充本批尚无任务的差距，已有任务和进度保持不变。任务只写入工作区，不发送外部消息。")+
          block("将对应外规要求、差异、内规依据、风险与整改建议发送给 "+state.model.model+"。规划任务可能计费。","warn"),
          button("close","取消","","light")+button("pm-plan-ai","生成任务","checklist","primary",id));
      }
      const result=await api("matrix-plan",{id,rev:b.rev});
      pmHash="";
      return refreshed("已按已有整改建议补充 "+result.created+" 项任务，未调用模型。");
    }
    case "pm-plan-ai":
      requireValue(pmSetup?.planBatch===id && b?.id===id && !b.outdated,"分析批次已变更，请重新选择。");
      return pmRun({planBatch:id,generation:pmSetup.model});
    case "pm-task": {
      const dept=r.suggestedOwner || (r.risk ? "" : b.policies.find(p=>r.policies.includes(p.id)&&p.department)?.department);
      return modal("派发整改任务",block(r.code+"　"+r.title)+lines(r.gap)+
        field("pm-owner","责任部门 / 负责人"+(r.ownerBasis?" · "+r.ownerBasis:""),dept||"","填写责任部门或负责人",90)+
        (r.risk?.planIssue?block(r.risk.planIssue,"warn")+
          area("pm-work","整改动作",r.advice||"","待修改的内规或操作",2,500)+
          area("pm-test","验收标准","","写明可验证的结果，逐一覆盖关联条款",2,500)+
          field("pm-proof","验收材料","","例如已生效的操作规程和执行记录",500):"")+
        '<div class="twocol">'+select("pm-priority","优先级",["高","中","低"],r.level==="待评估"?"中":r.level)+field("pm-due","截止日期","","",10,"date")+"</div>"+
        block("任务将写入当前工作区的任务中心，不向外部发送消息。"),
        button("close","取消","","light")+button("pm-assign","确认派发","checklist","primary",id));
    }
    case "pm-assign":{
      const detail=$("pm-work")?{next:text("pm-work"),acceptance:text("pm-test"),evidence:text("pm-proof")}:{};
      const result=await api("matrix-task",{id:b.id,row:id,owner:text("pm-owner"),priority:text("pm-priority"),due:text("pm-due"),...detail});
      await refresh();pmHash="";
      route("tasks",result.project,result.id);return;
    }
    case "pm-revise":
      return modal("生成制度修订草案",block(r.code+"　"+r.title)+lines(r.advice || r.gap)+block("将本条的内外规引文、差距及建议和制度名称发送给 "+(state.model.model||"所选模型")+"，可能计费。草案单独保存在当前工作区，原制度保持不变。","warn"),
        button("close","取消","","light")+(state.model.configured?button("pm-draft","生成草案","edit","primary",id):button("model","配置模型","","primary")));
    case "pm-draft": return pmRun({revision:b.id,row:id,generation:state.model.generation});
  }
}

