"use strict";
// 同一个分析批次可从制度、外规和差异分析清单进入。网址只记录范围，查看不触发模型。
let pmBatch = null, pmHash = "", pmJob = "", pmSetup = null;
const pmBatches = () => state.policies?.batches || [];
const pmRecords = () => state.policies?.rows || [];
const pmLookup = id => pmBatches().find(b=>b.id===id);
const pmCatalogs = () => files("external").filter(d=>d.themeCount && d.themeCount===d.themeTotal);
const pmGo = (id, policy="", revise=false) => route("gaps","matrix",id+(policy?"/"+policy:"")+(revise?"/revise":""));
const pmChat = () => '<div class="pm-chat">'+assistantPanel(false)+'</div>';
function pmHasConclusion(batch) {
  if (batch.textOnly) return false;
  const states = batch.rows?.map(row=>row.status) || Object.values(batch.codes || {});
  return states.length ? states.some(s=>["满足","部分满足","未满足"].includes(s)) : batch.total > batch.pending;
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
  const totals = b.textOnly
    ? badge(`文本已判断 ${b.textCompared} / ${b.total} 项`) +
      badge(b.textGaps+" 项文本差异", b.textGaps ? "amber" : "") +
      (b.total > b.textCompared ? badge((b.total-b.textCompared)+" 项依据不足") : "")
    : badge(b.total+" 条监管重点") + (b.gaps ? badge(b.gaps+" 项差距","amber") : "") +
      (b.pending ? badge(b.pending+" 项依据不足","amber") : "");
  return `<div class="pm-coverage"><b>${c.label} ${c.rate}</b><span>含部分覆盖 ${c.inclusive}</span></div>` +
    totals + (b.outdated ? badge("目录已更新","amber") : "");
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
function pmDiscover() {
  modal("按业务找外规",
    field("pm-topic","业务领域","","例如，托管业务或关联交易",60)+
    field("pm-extra","补充关键词（选填）","","例如，资产隔离",150)+
    '<div class="twocol">'+field("pm-role","机构角色","商业银行","",100)+field("pm-asof","评估日",state.today,"",10,"date")+"</div>"+
    block("在已收录外规中查找相关原文。检索结果仅供选取范围，选择制度后可由 AI 核对。")+
    '<div id="pm-found"></div>',button("close","取消","","light")+button("pm-find","查找外规","search","primary"),"wide");
  $("pm-topic").focus();
}
function pmHistory() {
  const batches = pmBatches().filter(b=>!activeProject || b.project===activeProject);
  const summary = b=>`<article class="pm-card">
    ${glyph("gaps")}<div class="pm-desc">
     <button class="recordtitle" ${attr("pm-view",b.id)}>${esc(b.title)}</button>
     <div class="meta">${badge(pmModeName(b),b.textOnly?"pm-text-only":"")} ${esc(uiEdition(b.version))}　·　${esc(b.day)} 评估　·　${esc(b.model)}　·　${esc(fmt(b.created))}</div>
     <div class="pm-refs">${b.policies.map(p=>`<button type="button" ${attr("pm-ref",b.id+"|"+p.id)} title="${esc(p.title)}">${esc(p.title)} · ${esc(p.version)}</button>`).join("")}</div>
    </div>
    <div class="pm-totals">${pmTotals(b)}</div>
    <div class="toolbar">${button("pm-view","查看矩阵","next","light mini",b.id)}
      ${button("pm-delete","删除批次","trash","light mini danger",b.id)}</div></article>`;
  const other = state.studies.filter(s=>s.results && !pmBatches().some(b=>b.id===s.id) && (!activeProject || activeProject===s.initiative));
  return header("差异分析","AI 按评估日判断制度版本。覆盖率按完全覆盖的监管重点占比计算，文本覆盖率单独列示。",
     button("intake","上传对照资料","up","light","gaps")+button("pm-create","发起覆盖检查","plus","primary"))+
    `<section class="panel pm-history"><div class="headrow"><h3>分析批次 · ${batches.length}</h3>
    ${state.projects.length?`<select aria-label="所属项目" id="project-filter">${options(initList(true),activeProject)}</select>`:""}</div>
    ${batches.map(summary).join("") || empty("split","尚无分析批次","选择有条款目录的外规与内部制度，或由 AI 识别适用外规。",button("pm-create","选择制度","book","light"))}
    </section>`+
    (other.length?`<details class="panel pm-history"><summary>早期专项分析 · ${other.length}</summary>${other.map(studyRow).join("")}</details>`:"")+
    (files("gaps").length?`<details class="panel pm-history"><summary>上传的对照资料</summary>${materialList(false)}</details>`:"");
}
function pmEarlierBatch(batch, policy) {
  const newer = pmNewerBatch(batch);
  if (!newer && (batch.textOnly || !batch.versionNote || pmHasConclusion(batch) || batch.rows.some(r=>r.current))) return "";
  const action = newer
    ? button(policy?"pm-ref":"pm-view",newer.textOnly?"查看同范围文本对照":"查看最新差异分析","next","light mini",newer.id+(policy?"|"+policy:""))
    : button("pm-rematch","重新映射","split","light mini");
  if (newer && !newer.textOnly) return `<div class="pm-previous"><span>这是历史结果。同一评估日和制度范围已有正式差异分析。</span>${action}</div>`;
  if (batch.textOnly) return `<div class="pm-previous"><span>这是历史结果。相同范围已有更新的文本对照。</span>${action}</div>`;
  return `<div class="pm-previous"><span>本批次未形成正式覆盖结论。${newer ?
    "同一评估日和制度范围已有文本对照结果。" : "可重新映射，按已上传的制度文本查看差异和建议。"}</span>${action}</div>`;
}
function pmPage(){
  const [,mode,id,policy,intent]=location.hash.split("/");
  if (mode!=="matrix") {pmBatch=null;pmHash="";return pmHistory()+pmChat();}
  if (!pmBatch || pmHash!==location.hash) return '<div id="pm-loading" class="loading">正在读取差异矩阵…</div>';
  const b = pmLookup(id), pid = pmBatch.policies.some(p=>p.id===policy)?policy:"";
  const choices=pmBatches().filter(x=>pid ? x.policies.some(p=>p.id===pid) : x.external===pmBatch.external);
  const noteBar = (b?.outdated ? block("外规目录有更新，当前为历史批次。请重新映射以查看最新结果。","warn") : "")+
    (choices.length>1?`<div class="pm-switch"><span>该${pid?"制度":"外规"}参与 ${choices.length} 批分析</span><select id="pm-switch" aria-label="切换分析批次">${options(choices.map(x=>[x.id,pmModeName(x)+" · "+fmt(x.created)+" · "+(pid ? x.title : x.policies.map(p=>p.title).join("、"))]),id)}</select></div>`:"")+
    pmEarlierBatch(pmBatch,pid);
  return noteBar + matrixPage(pmBatch,pid,intent==="revise") + pmChat();
}
async function pmMount(){
  if ($("mx")) {
    matrixMount();
    if ($("pm-switch")) $("pm-switch").onchange=e=>pmGo(e.target.value,location.hash.split("/")[3]);
    return;
  }
  const holder=$("pm-loading");
  if (!holder) return;
  const page=location.hash;
  try {
    const b=await api("matrix-detail",{id:page.split("/")[2]});
    if (page!==location.hash || !holder.isConnected) return;
    pmBatch=b;pmHash=page;render();
  } catch(e) {
    if(holder.isConnected)holder.innerHTML=empty("info","无法打开分析批次",e.message,button("pm-back","返回差异分析","back","light"));
  }
}
function pmInputs(name,docs,ids,policy=false) {
  return `<div class="pm-options">${docs.map(d=>`<label><input type="checkbox" name="${name}" value="${esc(d.id)}" ${ids.includes(d.id)?"checked":""}>
    <span>${esc(d.title)}<small>${esc([d.version,policy?d.versionLabel:d.themeCount+" 条监管重点",policy?d.department:d.issuer].filter(Boolean).join(" · "))}</small></span></label>`).join("")}</div>`;
}
const pmChecked=name=>Array.from(dlg.querySelectorAll('input[name="'+name+'"]:checked'),el=>el.value);
function policyMatch(ids=[],ext=[],redo=false,project=currentProject(),topic="",asof=""){
  const policies=pmRecords(), sources=pmCatalogs();
  if(!policies.length || !sources.length) {
    const noPolicy=!policies.length;
    modal("准备分析资料",block(noPolicy?"请先上传需要检查的内部制度。":"请先在外规中心完成至少一份外规的 AI 条款归纳。"),
      button("close","取消","","light")+(noPolicy?button("intake","上传制度","up","primary","internal"):button("pm-external","打开外规中心","next","primary")));
    return;
  }
  const auto=!ext.length;
  pmSetup={redo,project,model:state.model.generation};
  const selected=ids.length?ids:policies.filter(d=>d.latest && d.versionLabel==="现行").slice(0,12).map(d=>d.id);
  const included=auto?sources.slice(0,20).map(d=>d.id):ext;
  modal(redo?"重新映射":"发起覆盖检查",
    `<div class="pm-design">
    <div class="twocol">${field("pm-day","评估日",asof || state.today,"",10,"date")}${select("pm-mode","外规匹配方式",[["auto","AI 筛选相关外规后对照"],["direct","对照所选全部外规"]],auto?"auto":"direct")}</div>
    <div class="pm-picks"><section><h4>内部制度 · 最多 12 份</h4>${pmInputs("pm-policies",policies,selected,true)}</section>
    <section><h4>外规范围 · 最多 20 份</h4>${pmInputs("pm-ext",sources,included)}</section></div>
    ${block("每份外规生成一个批次。AI 会按评估日自动判断制度版本，列出依据。有现行制度时计算正式覆盖率，无法确认现行版本时计算文本覆盖率。两种覆盖率都只计完全覆盖的监管重点，另列含部分覆盖的比例。")}
    ${state.model.configured?block("将所选内规正文、版本依据、外规目录与对应原文发送给 "+state.model.model+"，自动识别、匹配和补核可能产生费用。"+(redo?"本次会重新调用模型，保留旧批次。":"相同范围的完整结果可直接复用。"),"warn"):block("请先配置 DeepSeek 模型。","warn")}
    </div>`,
    button("close","取消","","light")+(state.model.configured?button("pm-start","确认范围并分析","split","primary"):button("model","配置模型","","primary")),"wide");
}
async function pmRun(body){
  const j=await api("policy-match",{...body,consent:true});
  pmTrack(j).catch(errorMessage);
}
async function pmTrack(job){
  const key=job.job;
  pmJob=key;
  let info=job, show=true;
  function paint(){
    modal("AI 制度匹配",`<div id="pm-progress" role="status"></div><progress id="pm-meter" max="${job.count}" value="0"></progress>`+
      block("可以先处理其他工作，已完成的批次会保存在差异分析中。"),
      button("pm-cancel","停止后续请求","","light",key)+button("close","后台运行","","primary"));
  }
  paint();
  while (info.state==="running") {
    if (!dlg.open || !$("pm-progress")) show=false;
    if (show) {
      $("pm-progress").textContent=info.message;
      $("pm-meter").value=info.completed;
    }
    await new Promise(resolve=>setTimeout(resolve,1100));
    info=await api("progress",{job:key});
  }
  pmJob="";
  const front=show && dlg.open && !!$("pm-progress");
  if(front)finishModal();
  await refresh();
  if (front && info.output) {route("outputs",fileBy(info.output)?.project);toast("修订草案已保存到交付物中心");}
  else if (front && info.ids?.length && info.state==="done") pmGo(info.ids[0]);
  else {
    if(current==="internal" && !dlg.open && !$("asktext")?.matches(":focus"))render();
    if(current==="gaps" && !pmBatch && !dlg.open && !$("asktext")?.matches(":focus"))render();
    toast(info.message,info.state==="failed");
  }
}
function pmMatrixCsv(b){
  const names=new Map(b.policies.map(p=>[p.id,p.title+" "+p.version]));
  const c=mxCoverage(b);
  const versions=b.policies.filter(p=>p.versionDecision?.state).map(p=>{
    const v=p.versionDecision;
    return [mxPolicyName(p),v.state,v.effective && "生效 "+v.effective,v.until && "失效 "+v.until,
      v.reason,...(v.evidence||[]).map(e=>[e.source,mxVersionUrl(e.url)].filter(Boolean).join(" "))]
      .filter(Boolean).join(" · ");
  }).join("；");
  const columns=["批次","评估日","外规","版本","记录","监管重点","标题","领域","外规要求","外规引文","内规范围","原文依据",
    ...(b.textOnly ? ["上传内规条文","文本差异","文本覆盖情况","风险提示","文本判断依据","修改建议","适用范围"] :
      ["内规现状","差距","满足度","风险","判断依据","整改建议","任务状态","版本说明"]),
    "AI 版本判断","本批监管重点数","完全覆盖项数","部分覆盖项数",c.label+"（完全覆盖 / 全部）","含部分覆盖比例（完全及部分覆盖 / 全部）"];
  const rows=b.rows.map(r=>{
    const v=b.textOnly ? mxTextFields(r) : r;
    return [b.id,b.day,b.title,b.version,r.id,r.code,r.title,r.domain,r.requirement,(r.quotes||[]).join("\n"),
      b.policies.map(p=>names.get(p.id)).join("\n"),(r.evidence||[]).map(t=>[names.get(t.policy),t.loc,t.quote].join("　")).join("\n"),
      v.current,v.gap,b.textOnly?mxTextStatus(r):mxFormalLabel(r),b.textOnly?mxTextLevel(r):r.level,
      r.reason,v.advice,...(b.textOnly?[mxTextScope(b)]:[r.task?.status,b.versionNote]),
      versions,c.total,c.full,c.partial,c.rate,c.inclusive];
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
  if (b?.textOnly && ["pm-task","pm-assign","pm-revise","pm-draft"].includes(a))
    return toast("本批次只对照上传文本，无法派发整改任务或生成正式修订草案。",true);
  switch(a){
    case "pm-find": {
      const res=await api("discover",{topic:text("pm-topic"),role:text("pm-role"),extra:text("pm-extra"),day:text("pm-asof")});
      const ready=new Set(pmCatalogs().map(d=>d.id));
      $("pm-found").innerHTML=`<h3>检索到 ${res.found} 份相关外规</h3>`+
        res.rows.filter(x=>x.suggested).map(x=>`<section class="preview">
        <label class="check"><input type="checkbox" name="pm-found-ids" value="${esc(x.id)}" ${ready.has(x.id)?"checked":"disabled"}>
        <b>${esc(x.title)}</b></label><div class="meta">${esc(x.relevance)}</div>
        ${(x.samples||[]).slice(0,1).map(s=>lines(s.text.slice(0,150))).join("")}
        ${ready.has(x.id)?`<a class="textlink" href="#external/read/${encodeURIComponent(x.id)}">查看条款目录</a>`:button("read-one","打开外规解读","","link",x.id)}</section>`).join("")+
        (res.rows.some(x=>x.suggested&&ready.has(x.id))?button("pm-chosen","用所选外规对照制度","next","light"):"");
      $("pm-found").scrollIntoView({block:"nearest"});return;
    }
    case "pm-chosen":{
      const selected=pmChecked("pm-found-ids");
      requireValue(selected.length,"请选择有条款目录的外规。");
      return policyMatch([],selected,false,"",text("pm-topic"),text("pm-asof"));
    }
    case "pm-view": return pmGo(id);
    case "pm-delete": {
      const target=b?.id===id?b:pmLookup(id);
      requireValue(target,"该批次已不存在，请刷新列表。");
      const scope=target.policies.map(p=>p.title+" · "+uiEdition(p.version)).join("、");
      return modal("删除这批差异分析？",
        "<h3>"+esc(target.title)+"</h3>"+lines(scope)+
        block(fmt(target.created)+"　·　"+(target.total??target.rows.length)+" 条监管重点　·　批次 "+target.id)+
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
    case "pm-start": {
      const ids=pmChecked("pm-policies"), externals=pmChecked("pm-ext");
      requireValue(ids.length && ids.length<=12 && externals.length && externals.length<=20,"请选择 1 至 12 份制度和 1 至 20 份外规。");
      return pmRun({ids,externals,day:text("pm-day"),auto:text("pm-mode")==="auto",redo:pmSetup.redo,project:pmSetup.project,generation:pmSetup.model});
    }
    case "pm-rematch": return policyMatch(b.policies.map(p=>p.id),[b.external],true,b.project,"",b.day);
    case "pm-export": return pmExport(b);
    case "pm-cancel": await api("cancel",{job:id}); return toast("正在停止后续请求");
    case "pm-report": {
      const d=await api("matrix-report",{id:b.id});
      await refresh();return material(d.id);
    }
    case "pm-task": {
      const dept=b.policies.find(p=>r.policies.includes(p.id)&&p.department)?.department;
      return modal("派发整改任务",block(r.code+"　"+r.title)+lines(r.gap)+
        field("pm-owner","责任部门 / 负责人",dept||"","填写责任部门或负责人",90)+
        '<div class="twocol">'+select("pm-priority","优先级",["高","中","低"],r.level==="待评估"?"中":r.level)+field("pm-due","截止日期","","",10,"date")+"</div>"+
        block("任务将写入当前工作区的监管内化任务中心，不向外部发送消息。"),
        button("close","取消","","light")+button("pm-assign","确认派发","checklist","primary",id));
    }
    case "pm-assign":{
      const result=await api("matrix-task",{id:b.id,row:id,owner:text("pm-owner"),priority:text("pm-priority"),due:text("pm-due")});
      await refresh();pmHash="";
      route("tasks",result.project,result.id);return;
    }
    case "pm-revise":
      return modal("生成制度修订草案",block(r.code+"　"+r.title)+lines(r.advice || r.gap)+block("将本条的内外规引文、差距及建议和制度名称发送给 "+(state.model.model||"所选模型")+"，可能计费。草案单独保存到交付物中心，原制度保持不变。","warn"),
        button("close","取消","","light")+(state.model.configured?button("pm-draft","生成草案","edit","primary",id):button("model","配置模型","","primary")));
    case "pm-draft": return pmRun({revision:b.id,row:id,generation:state.model.generation});
  }
}

