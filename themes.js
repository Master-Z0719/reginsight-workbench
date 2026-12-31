"use strict";
// 一条 AI 归纳对应一个目录编号。原文定位和制度对照仍按内部要求 ID 查询。
let thSelected = "", thQuery = "", thLevel = "", thList = [], thVisible = [], thConsent = null;
let thLocated = "";
function thReset() {
  thSelected = thQuery = thLevel = "";
  thList = thVisible = [];
  thConsent = null;
  thLocated = "";
}
function thFollow(id) {
  const group = readingInfo.themes?.groups.find(g => g.ids.includes(id));
  if (group) {
    thSelected = group.ids[0];
    thQuery = thLevel = "";
  }
}
const thActive = () => thVisible.find(g => g.id === thSelected);
const thCode = (g,index) => g.code || "R-"+String(index+1).padStart(3,"0");
const thChoice = g => [g.id, g.code+"　"+g.title+" · "+thRank(g)];
const thRank = g => g.level === "待评估" ? "固有风险待评估" : "固有"+g.level + "风险";
const thHue = g => ({高:"high",中:"medium",低:"low"})[g.level] || "unknown";
const thBadge = (g,compact=false) => `<span class="th-risk ${thHue(g)}">${esc(compact ? thRank(g).replace(/^固有/,"") : "条款固有风险 · "+thRank(g).replace(/^固有/,""))}</span>`;
function thCount(data) {
  const n = data.groups.length;
  return data.partial && data.total > n ? n + " / " + Number(data.total) : n;
}
function thGenerateLabel(data, job) {
  if (data.reworking && data.reworking.compact !== false) return "继续 AI 归纳";
  if (data.compact === false && data.groups.length) return "按原文重新归纳";
  if (data.stale || (data.groups.length && !data.partial)) return "重新归纳";
  return data.total || data.groups.length || ["failed","cancelled","partial"].includes(job?.state)
    ? "继续 AI 归纳" : "用 AI 归纳";
}
function thShell() {
  const data = readingInfo.themes, job = readingInfo.reading.themeJob || {};
  const chapters = !!data.chapters?.length;
  const heading = "条款目录";
  const search = chapters ? "搜索编号、标题或章节" : "搜索编号、标题或标签";
  const running = readBusy(readingInfo.reading);
  const interrupted = !running && ["failed","cancelled","partial"].includes(job.state) && !data.stale;
  const label = thGenerateLabel(data,job);
  const previous = data.groups.length && !data.partial && (data.reworking || running || interrupted);
  const update = data.reworking;
  const progress = update?.total && update.compact !== false
    ? `新目录已完成 ${esc(update.completed)} / ${esc(update.total)} 条。` : "";
  const version = previous
    ? `<span>当前显示上一版目录，共 ${data.groups.length} 条。${progress}${running ? "完成后将自动更新。" : progress ? "" : "本次归纳尚未完成。"}</span>` : "";
  const feedback = auditRunning(readingInfo.reading) ? "" : job.state === "running"
    ? `<div class="ri-hint ri-between" role="status"><span>${version}<span id="th-progress">${esc(job.message || "AI 正在生成条款目录")}</span></span>${riLink("rv-th-stop","停止归纳",job.id)}</div>`
    : previous
      ? `<div class="ri-hint ri-between" role="status"><div>${version}${job.message ? `<details class="th-reason"><summary>查看原因</summary>${esc(job.message)}</details>` : ""}</div>${button("rv-th-generate",label,"","primary")}</div>`
    : interrupted && job.message ? `<div class="ri-warning" role="status">${esc(job.message)}</div>` : "";
  if (!data.groups.length && !chapters) {
    const title = auditRunning(readingInfo.reading) ? "AI 正在核对原文并更新条款目录" : running ? "AI 正在生成条款目录" : data.stale ? "条款目录待更新"
      : data.total ? `已拟定 ${data.total} 条，五维解读待完成` : "条款目录尚未生成";
    const note = running ? "通过校验的条款会陆续显示。"
      : data.stale ? "解读依据已变更，重新归纳后可查看新目录。"
      : "AI 将按监管重点合并相关要求，为每条生成五维解读、业务标签和风险等级。";
    return feedback + empty("book", title, note,
      running || !readingInfo.record ? "" : button("rv-th-generate",label,"","primary"));
  }
  const status = data.partial && !running
    ? `<div class="ri-hint ri-between" role="status"><span>条款目录已完成 ${esc(thCount(data))} 条。${data.pending ? "还有 " + esc(data.pending) + " 条待完成。" : ""}</span>
      ${button("rv-th-generate",label,"","primary")}</div>` : "";
  return `${feedback}${status}
    <div class="ri-body th-layout">
    <nav class="ri-directory" aria-label="${heading}">
      <div class="ri-directory-controls">
        <div class="ri-between"><h3>${heading}</h3><small id="th-total"></small></div>
        <label class="ri-search">${icon("search",16)}<input type="search" aria-label="${search}" id="th-search" placeholder="${search}" value="${esc(thQuery)}"></label>
        <select id="th-level" aria-label="按条款风险等级筛选">${options([["","全部条款固有风险"],...["高","中","低","待评估"].filter(k=>data.groups.some(g=>g.level===k)).map(k=>[k, thRank({level:k})])],thLevel)}</select>
      </div>
      <div id="th-list" role="${chapters ? "group" : "listbox"}" aria-label="${heading}"></div>
      <select id="th-switch" aria-label="选择条款"></select>
      <div class="th-origin">
        <span>${data.model?.startsWith("内置演示") ? "示例" : "AI 归纳"}${data.model ? " · " + esc(data.model) : ""}</span>
        ${running || data.partial || previous ? "" : riLink("rv-th-generate",label)}
      </div>
    </nav>
    <article class="ri-article th-article" id="th-article"></article>
    <aside class="ri-aside th-aside" id="th-aside"></aside></div>`;
}
// 目录补齐时可能插入新条款，保留已选节点、检索焦点和引文展开状态。
function thSnapshot() {
  const input = $("th-search");
  return {id:thActive()?.id, top:$("th-list").scrollTop, open:$("th-sources")?.open,
    expansion:new Map(Array.from($("th-list").querySelectorAll("details.th-chapter"),el=>[el.dataset.chapter,el.open])),
    caret:document.activeElement === input ? [input.selectionStart,input.selectionEnd] : null};
}
function thTrace() {
  const [area,route,doc,code,id] = (globalThis.location?.hash || "").split("/");
  if (area!=="#external" || route!=="read" || doc!==readingTarget || !code) return {};
  const batch = id && pmLookup(id);
  if (id && (!batch || batch.outdated || batch.external!==doc || batch.record!==readingInfo.record)) return {};
  const parent=batch && Object.keys(batch.catalogResults||{}).find(key=>batch.catalogResults[key].some(s=>s.code===code));
  const row=parent && batch.catalogResults[parent].find(s=>s.code===code);
  return {code:parent||code,batch,row};
}
function thMount(previous) {
  if (!readingInfo.themes.groups.length && !readingInfo.themes.chapters?.length) {
    thSelected = thQuery = thLevel = "";
    thList = thVisible = [];
    return;
  }
  const map = new Map(riEntries.map(t=>[t.id,t]));
  thList = readingInfo.themes.groups.map((g,index)=>{
    const code=thCode(g,index);
    const items = g.ids.map(k=>map.get(k)).filter(Boolean);
    const refs = [...new Set(items.map(t=>t.articleLabel || riPath(t)))];
    const keywords = [code,code.replace("-",""),g.title,g.chapter,g.takeaway,g.intent,...g.tags, g.requirement, g.subject, ...refs,
      ...Object.values(g.detail || {}).flat(),
      ...items.flatMap(t=>[t.quote,t.task,t.target,t.condition,t.deadline])];
    return {...g,code,id:g.ids[0],items,refs,keywords:keywords.map(riClauseKey)};
  });
  const trace=thTrace(), path=globalThis.location?.hash || "";
  const target=trace.code && thList.find(g=>g.code===trace.code);
  const locate=target && thLocated!==path;
  if (locate) {
    thSelected=target.id;
    thQuery=thLevel="";
    $("th-search").value="";
    $("th-level").value="";
    previous=null;
    thLocated=path;
    readingItem=target.items.find(t=>trace.row?.factIds?.includes(t.id))?.id||target.id;
  }
  if (!thSelected) {
    try { thSelected = localStorage.getItem(riMemory()+".topic") || ""; } catch {}
  }
  const field = $("th-search");
  field.oninput = field.oncompositionend = e=>{
    if (!e.isComposing) { thQuery = field.value; thFilter(); }
  };
  const sel = $("th-level");
  if (!Array.from(sel.options).some(o=>o.value===thLevel)) sel.value="";
  thLevel = sel.value;
  sel.onchange = ()=>{ thLevel = sel.value; thFilter(); };
  $("th-switch").onchange = e=>{
    const value=e.target.value;
    if (value.startsWith("source:")) {
      e.target.value=thActive()?.id || "";
      thAction("rv-th-chapter",value.slice(7)).catch(errorMessage);
    } else thPick(value);
  };
  thFilter(false, previous);
  if (previous?.caret) {
    field.focus({preventScroll:true});
    field.setSelectionRange(...previous.caret);
  }
  if (previous?.open && previous.id === thActive()?.id && $("th-sources")) $("th-sources").open = true;
  if (locate && trace.row) {
    const hit=$("th-article").querySelector(".th-hit, .th-trace") || $("th-sources");
    if (hit) requestAnimationFrame(()=>{
      if (!hit.isConnected || location.hash!==path || thSelected!==target.id) return;
      const control=hit.querySelector('button[data-do="rv-th-source"], summary');
      control?.focus({preventScroll:true});
      hit.scrollIntoView({block:"center",behavior:"instant"});
    });
  }
}
function thOption(g) {
  const meta=[g.code+" "+g.title,thRank(g),...(g.tags||[])].join(" · ");
  return `<button type="button" class="ri-item th-item" role="option" title="${esc(meta)}"
    aria-selected="${g.id===thSelected}" tabindex="${g.id===thSelected?0:-1}" ${attr("rv-th-show",g.id)}>
    <span class="th-code">${esc(g.code)}</span> <span class="th-name">${esc(g.title)}</span>${thBadge(g,true)}
  </button>`;
}
// 目录顺序和归属来自同一份文件的原文章节及 AI 分配。只筛选显示，不改变任何要求的归属。
function thChapters(chapters,query,previous) {
  const sections=[], choices=[];
  for (const ch of chapters) {
    const groups=thVisible.filter(g=>g.chapter===ch.title);
    if (!groups.length) {
      if (thLevel || thList.some(g=>g.chapter===ch.title)) continue;
      if (query && ![ch.title,...(ch.refs||[])].some(v=>riClauseKey(v).includes(query))) continue;
      const note=ch.total ? "待归纳" : "仅原文";
      sections.push(`<div class="th-chapter th-text-only">
        <span>${esc(ch.title)}</span><small>${note}</small>
        ${ch.sid ? riLink("rv-th-chapter","查看原文",ch.sid) : ""}</div>`);
      if (ch.sid) choices.push(options([["source:"+ch.sid,ch.title+" · 查看原文"]],thSelected));
      continue;
    }
    const selected=groups.some(g=>g.id===thSelected);
    const restored=previous?.id===thSelected ? previous?.expansion?.get(ch.title) : undefined;
    const open=restored ?? (thList.length<=12 || !!query || !!thLevel || selected);
    const count=!query && !thLevel && ch.total>groups.length ? groups.length+" / "+Number(ch.total) : groups.length;
    sections.push(`<details class="th-chapter" data-chapter="${esc(ch.title)}"${open?" open":""}>
      <summary><span>${esc(ch.title)}</span><small>${count} 条</small></summary>
      <div role="listbox" aria-label="${esc(ch.title)}">${groups.map(thOption).join("")}</div></details>`);
    choices.push(`<optgroup label="${esc(ch.title)}">${options(groups.map(thChoice),thSelected)}</optgroup>`);
  }
  if (!thVisible.length) choices.unshift('<option value="" selected disabled>选择章节查看原文</option>');
  return {html:sections.join(""), choices:choices.join(""), count:sections.length};
}
function thFilter(animate=true, previous) {
  if (animate && riSide==="source") riClose();
  const query = riClauseKey(thQuery);
  thVisible = thList.filter(g=>(!thLevel || g.level===thLevel) &&
    (!query || g.keywords.some(s=>s.includes(query))));
  if (!thActive() && thVisible.length) thSelected = thVisible[0].id;
  const chapters=readingInfo.themes.chapters;
  const grouped=chapters?.length ? thChapters(chapters,query,previous) : null;
  $("th-total").textContent = thVisible.length + " 条";
  $("th-list").innerHTML = (grouped ? grouped.html : thVisible.map(thOption).join("")) || '<p class="ri-secondary">没有匹配条款</p>';
  $("th-switch").innerHTML = grouped ? grouped.choices : options(thVisible.map(thChoice),thSelected);
  if (previous?.top) $("th-list").scrollTop = previous.top;
  thPaint(animate);
}
function thPick(id,focus=false) {
  if (!thVisible.some(g=>g.id===id)) return;
  if (riSide==="source") riClose();
  thSelected = id;
  $("th-switch").value = id;
  for(const el of $("th-list").querySelectorAll('[role="option"]')){
    const on = el.dataset.id===id;
    el.setAttribute("aria-selected",String(on));
    el.tabIndex = on ? 0 : -1;
    const chapter=el.closest(".th-chapter");
    if (on && chapter) chapter.open = true;
    if(on && focus) el.focus({preventScroll:true});
  }
  thPaint(true);
  if ($("th-article").getBoundingClientRect().top < 35)
    document.querySelector(".ri-tabs-main")?.scrollIntoView({block:"start"});
}
function thStep(delta,focus=false) {
  const index = thVisible.indexOf(thActive());
  if (index>=0 && thVisible[index+delta]) thPick(thVisible[index+delta].id,focus);
}
function thPaint(animate) {
  const a=$("th-article"), b=$("th-aside"), g=thActive();
  if(!g) {
    a.innerHTML=$("th-list").querySelector(".th-text-only")
      ? empty("book","当前章节可查看原文","点击章节旁的「查看原文」定位到该章。",thQuery?riLink("rv-th-reset","显示全部章节"):"")
      : empty("search","没有符合条件的条款","试试其他编号、业务标签或风险等级。",riLink("rv-th-reset","显示全部"));
    b.innerHTML="";
    return;
  }
  const chosen = $("th-list").querySelector('[aria-selected="true"]');
  if(chosen && chosen.getClientRects().length){
    const rect = chosen.getBoundingClientRect(), list=$("th-list"), clip=list.getBoundingClientRect();
    if (rect.top<clip.top || rect.bottom>clip.bottom) list.scrollTop+=rect.top-clip.top-clip.height*0.35;
  }
  const t = g.items.find(t=>t.id===readingItem) || g.items[0];
  readingItem = t?.id || g.id;
  try {localStorage.setItem(riMemory()+".topic",g.id);}catch{}
  readerRemember();
  a.innerHTML=thArticle(g);
  b.innerHTML=thAside(g);
  thSyncNav();
  const accordion = $("th-sources");
  if (accordion) accordion.addEventListener("toggle",()=>{
    if(accordion.open) motionIn(accordion.querySelector(".th-quotes"),"flow");
  });
  if(animate){motionIn(a,"flow"); motionIn(b,"flow");}
}
const thLabels = ["监管意图","监管要求","适用对象","操作要求","检查重点"];
const thSigns = ["shield","paper","book","split","fileSearch"];
const thOrdinal = ["一","二","三","四","五"];
function thSyncNav() {
  if (readingTab !== "themes") return;
  const bar = $("th-nav");
  if (!bar) return;
  const blocks = bar.parentElement.querySelectorAll(".th-dim");
  const line = bar.getBoundingClientRect().bottom + 45;
  let active = 0;
  blocks.forEach((el,i)=>{ if (el.getBoundingClientRect().top <= line) active=i; });
  if (window.innerHeight+window.scrollY>=document.documentElement.scrollHeight-2) active=4;
  for(const [i,el] of Array.from(bar.children).entries()){
    if(i===active) el.setAttribute("aria-current","location");
    else el.removeAttribute("aria-current");
  }
}
let thFrame = null;
window.addEventListener("scroll",()=>{
  if(!readingTarget || readingTab!=="themes" || thFrame!==null) return;
  thFrame = requestAnimationFrame(()=>{ thFrame=null; thSyncNav(); });
},{passive:true});
function thJump(i){
  const target = $("th-article")?.querySelectorAll(".th-dim")[Number(i)];
  if(!target) return;
  const reduce=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({block:"start",behavior:reduce?"instant":"smooth"});
  target.querySelector("h3")?.focus({preventScroll:true});
}
function thRuleContent(text) {
  if (text.length<160) return riPlain(text);
  // 仅在完整句末分段，保留紧随句号的引号、所有限定语和末句。
  return text.match(/[^。]*。[”’」』]*|[^。]+$/gu).map(s=>`<p>${riPlain(s)}</p>`).join("");
}
function thFields(pairs, variant=""){
  return `<dl class="th-fields ${variant}">${pairs.filter(([k,v])=>v).map(([k,v,kind])=>{
    const value = kind==="source" ? v : kind==="th-content" ? thRuleContent(v) : riPlain(v);
    return `<div class="${kind || ""}"><dt>${esc(k)}</dt><dd>${value}</dd></div>`;
  }).join("")}</dl>`;
}
function thDimension(n,body,note) {
  const title=thLabels[n-1];
  return `<section class="th-dim"><div class="th-dim-head"><span class="th-symbol">${icon(thSigns[n-1],18)}</span>
    <h3 tabindex="-1"><small>维度${thOrdinal[n-1]}</small>${title}</h3>
    ${note?`<small>${note}</small>`:""}</div>${body}</section>`;
}
const thTakeaway = g => g.takeaway?.trim() || g.intent;
function thSourceLinks(g) {
  const sources = new Map();
  for(const t of g.items) {
    const label=t.articleLabel || riPath(t);
    if (!sources.has(label)) sources.set(label,t.id);
  }
  return Array.from(sources,([label,id])=>riLink("rv-th-source",label,id,"th-ref"));
}
function thDetails(g) {
  const d=g.detail;
  const links=thSourceLinks(g);
  const refs=links.length>5 ? `<details class="th-all-refs"><summary>共 ${links.length} 处，展开定位原文</summary><div>${links.join("")}</div></details>` : links.join("");
  const lead=riSearchKey(thTakeaway(g)).replace(/。$/u,"");
  const goal=lead.includes(riSearchKey(g.intent).replace(/。$/u,"")) ? "" : g.intent;
  const first=thFields([["业务背景",g.background],["监管目标",goal],["风险关切",g.risk],["预期效果",g.outcome]]);
  // 早期 AI 结果只有各维的整段摘要，直接显示原摘要，不拆写或补齐细项。
  const rule=thFields([["原文条号",refs,"source"],...(d
    ? [["类型",d.kind],["主体",d.owner],["动作",d.action],["内容",d.content,"th-content"],["时限",d.deadline,"th-deadline"]]
    : [["内容",g.requirement,"th-content"]])]);
  const scope=thFields(d ? [["直接适用机构",d.direct],["间接适用机构",d.indirect],["重点场景",d.scenarios],
    ["豁免对象",d.exemption]] : [["适用范围",g.subject]],"th-wide");
  const how=d ? thFields(d.steps.map((s,i)=>["步骤 "+(i+1),s]),"th-steps") : thFields([["操作建议",g.operation]]);
  const audit=thFields(d ? [["控制点",d.control],["潜在违规表现",d.redFlags],["检查方法",d.method]] : [["检查建议",g.inspection]],"th-wide");
  return `<nav id="th-nav" aria-label="跳转至解读维度">${thLabels.map((label,i)=>
    `<button type="button" ${attr("rv-th-jump",i)}>${label}</button>`).join("")}</nav>`+
    thDimension(1,first,d?"AI 分析":"已有 AI 摘要")+
    thDimension(2,rule,"原文归纳")+
    thDimension(3,scope,"适用范围")+
    thDimension(4,how,"落实建议")+
    thDimension(5,audit,"检查建议");
}
function thArticle(g) {
  const i=thVisible.indexOf(g);
  const trace=thTrace(), row=trace.code===g.code && trace.row;
  const factIds=new Set(row?.factIds||[]);
  const quotes=new Map();
  for(const t of g.items) {
    const k=t.sid+"|"+t.quote;
    if(!quotes.has(k)||factIds.has(t.id)) quotes.set(k,t);
  }
  const labels = g.refs.length>4 ? g.refs.slice(0,3).join("、")+" 等 "+g.refs.length+" 处" : g.refs.join("、");
  const standards=(g.standards||[]).map(s=>`<small>${esc(s.label)} · 前款标准</small><blockquote>${esc(s.text)}</blockquote>`).join("");
  const byArticle=new Map();
  for (const t of quotes.values()) {
    const label=t.articleLabel||riPath(t);
    if (!byArticle.has(label)) byArticle.set(label,[]);
    byArticle.get(label).push(t);
  }
  const hit=t=>factIds.has(t.id);
  const firstHit=[...quotes.values()].find(hit);
  const back=row && typeof mxReturnToTask==="function"?mxReturnToTask(trace.batch,row):"";
  const origin=row?`<div class="th-trace"><strong>${esc(row.code)} · 关联原文</strong>
    <a class="textlink" href="${esc(pmRowHref(trace.batch.id,row.id))}">查看 ${esc(row.id)} ↗</a>${back}</div>`:"";
  const renderQuote=t=>`<div class="th-quote${hit(t)?" th-hit":""}">${t===firstHit?origin:""}
    <div class="ri-between"><small>${esc(riLoc(t))}</small>${riLink("rv-th-source","定位原件",t.id)}</div>
    <blockquote><button type="button" ${attr("rv-th-source",t.id)}>${esc(t.quote)}</button></blockquote></div>`;
  const fold=quotes.size>6 && byArticle.size>1;
  const quoteRows=Array.from(byArticle,([label,items])=>fold
    ? `<details class="th-quote-group"${items.some(hit)||thMatchesRef(label)?" open":""}><summary>${esc(label)}<b>${items.length} 处引文</b></summary>${items.map(renderQuote).join("")}</details>`
    : items.map(renderQuote).join("")).join("");
  const fallback=row&&!firstHit?origin+'<small class="th-unlocated">仅定位到目录条款，未匹配到单独原句。请核对以下引文。</small>':"";
  const cite=`<details id="th-sources"${row?" open":""}><summary><span>监管原文</span> ${esc(labels)}<b>${quotes.size+(g.standards?.length||0)} 处引文</b></summary>
    <div class="th-quotes">${fallback}${standards}${quoteRows}</div></details>`;

  const chapter=g.chapter ? readingInfo.themes.chapters?.find(ch=>ch.title===g.chapter) : null;
  const code=g.code || thCode(g,Math.max(0,thList.indexOf(g)));
  return `<header class="th-intro">
    ${g.chapter ? `<div class="th-parent"><span>${esc(g.chapter)}</span>${chapter?.sid ? riLink("rv-th-chapter","查看本章原文",chapter.sid):""}</div>` : ""}
    <div class="ri-between"><div class="th-title"><span class="th-code">${esc(code)}</span><h2>${esc(g.title)}</h2></div>${thBadge(g)}</div>
    ${thTakeaway(g) ? `<p class="th-core"><strong>监管意图</strong>${riPlain(thTakeaway(g))}</p>` : ""}
    <div class="th-tags">${g.tags.map(tag=>`<span>${esc(tag)}</span>`).join("")}</div></header>
    ${cite}
    ${thDetails(g)}
    <small class="th-foot">AI 解读仅供参考，具体适用条件、时限及例外以原文为准。</small>
    <div class="ri-tail">${button("rv-th-prev","上一条","back","link ri-link","",i===0)}<span>${i+1} / ${thVisible.length}</span>${button("rv-th-next","下一条","next","link ri-link","",i===thVisible.length-1)}</div>`;
}
function thMatchesRef(label) {
  const query=riClauseKey(thQuery);
  return /^第?\d+条/.test(query) && riClauseKey(label).includes(query);
}
function thAside(g) {
  // 展示这个条款实际涉及的状态，不用单条结果推断整个条款已覆盖。
  const statuses = new Set();
  const evidence = new Map();
  const trace = thTrace(), source = trace.batch;
  const relatedBatch = b => b.record === readingInfo.record && (b.catalogResults?.[g.code]?.length || b.codes?.[g.code] || b.textCodes?.[g.code]);
  const batch = readingInfo.record && (source && relatedBatch(source) ? source : riLatestBatch(relatedBatch));
  const checks=batch?.catalogResults?.[g.code]||[];
  for (const t of g.items) {
    const m = riMatchMap.get(t.id);
    statuses.add(m?.status || "未对标");
    for (const key of [m?.evidence,...(m?.choices||[])]) {
      const e = readingInfo.proofs?.[key];
      if (e?.title && e.doc) evidence.set(e.doc,e.title);
    }
  }
  if(batch){
    statuses.clear();
    if (checks.length) {
      const names={"满足":"文本覆盖","部分满足":"部分覆盖","未满足":"条文冲突"};
      for (const r of checks) statuses.add(batch.textOnly ? (names[r.status]||r.status) : r.status);
    } else if (batch.textOnly) {
      const labels = {"满足":"文本覆盖", "部分满足":"部分覆盖", "未满足":"条文冲突", "未见相关条文":"未见相关条文"};
      statuses.add(labels[batch.textCodes?.[g.code]] || "依据不足");
    } else statuses.add(batch.codes[g.code]);
    evidence.clear();
    for(const p of batch.policies) if(!batch.controlReview||checks.some(r=>r.policies?.includes(p.id))) evidence.set(p.id,p.title);
  }
  const related = Array.from(evidence,([id,title])=>riLink("material",title.replace(/^内规[-－_ ]/,""),id)).join("");
  const matched = Array.from(statuses).some(s=>s!=="未对标");
  const links=thSourceLinks(g);
  const refs=links.slice(0,6).join("")+(links.length>6
    ? `<details class="th-more-refs"><summary>其余 ${links.length-6} 处</summary><div class="th-locations">${links.slice(6).join("")}</div></details>` : "");
  return `<h3>${batch?.textOnly ? "制度文本对照" : "制度对照"}</h3>
   <div class="th-status">${Array.from(statuses,s=>riFlag(s)).join("")}</div>
   ${batch?.textOnly ? '<p class="ri-secondary">仅比较所选版本的条文。评估日的现行制度覆盖情况仍待补证。</p>' : ""}
   ${statuses.has("待补证")?'<p class="ri-secondary">现有依据不足，部分内容尚无法判断覆盖情况。</p>':""}
   ${related ? `<div class="th-related"><small>${batch?.controlReview?"引用内规":batch?"本批内规":"相关内规"} · ${evidence.size} 份</small>${related}</div>` : ""}
   ${batch?.controlReview&&checks.length?`<div class="th-checks"><h3>${batch.textOnly?"文本核对":"分项核对"} · ${checks.length} 项</h3>${checks.map(r=>`<a href="${esc(pmRowHref(batch.id,r.id))}"${trace.row===r?' aria-current="location"':""}><b>${esc(r.title)}</b><small>${esc(r.id)} · ${esc(batch.textOnly?({"满足":"文本覆盖","部分满足":"部分覆盖","未满足":"条文冲突"}[r.status]||r.status):r.status)}${["高","中","低"].includes(r.level)?" · "+esc(r.level)+(batch.textOnly?"风险提示":"风险"):""} ↗</small></a>`).join("")}</div>`:batch ? `<a class="textlink" href="${esc(pmRowHref(batch.id,g.code))}">${batch.textOnly ? "查看文本对照 →" : "查看差异分析 →"}</a>`
      : readingInfo.record ? riLink("rd-compare",matched?"查看差异分析 →":"选择内规进行对照 →",readingInfo.record):""}
   ${refs ? `<div class="th-basis"><h3>原文位置</h3><div class="th-locations">${refs}</div></div>` : ""}
   <div class="th-about"><h3>条款固有风险</h3><p>${g.level==="待评估"?"现有信息不足以评定风险等级。":"等级反映未落实本条款时的潜在影响。"}差异风险还取决于内规实际缺口和可关联的近期处罚，两个等级可能不同。</p></div>`;
}
async function thAction(action,id) {
  switch(action){
    case "rv-th-jump": return thJump(id);
    case "rv-th-show": return thPick(id,true);
    case "rv-th-prev": return thStep(-1);
    case "rv-th-next": return thStep(1);
    case "rv-th-reset": thQuery=thLevel=""; return paintDetail();
    case "rv-th-source": return sourceFor(riEntries.find(t=>t.id===id));
    case "rv-th-chapter": {
      const part=riPartMap.get(id);
      return sourceFor(part ? {...part,quote:part.text} : null);
    }
    case "rv-th-generate": {
      const current=readingInfo.reading.themeJob;
      if (!readingInfo.record || readBusy(readingInfo.reading)) return;
      if (!state.model.configured) return modelDialog();
      thConsent={id:readingTarget,record:readingInfo.record,rev:readingInfo.rev,generation:state.model.generation,previous:current?.id||"",consent:true};
      const data=readingInfo.themes, label=thGenerateLabel(data,current);
      const draft=data.reworking || (data.partial ? data : null);
      const resume=draft?.total && draft.compact !== false && draft.model === state.model.model && !data.stale;
      const note=resume
        ? "将保留本次已通过校验的 "+(draft.completed ?? data.groups.length)+" 条，继续处理剩余 "+draft.pending+" 条。"
          : draft?.model && draft.model !== state.model.model
          ? "模型已更换，将使用新模型重新归纳。"
          : "AI 将按原文章节合并相近要求，生成条款目录和五维解读。无章节时按全文归纳。";
      return modal(label,
        block(note+"将这份外规的标题、条文位置、相关引文（含明确引用的前款标准）和对应要求发给 "+state.model.model+"。"+
          (data.estimate && !resume ? "预计约 "+data.estimate+" 次请求，补正可能增加请求次数。" : "")+"调用可能计费。请确认这些内容可发给该模型。")+
        "<p>不发送内规、对照结果或复核备注。原文依据保持不变。</p>",
        button("close","取消","","light")+button("rv-th-confirm",label,"","primary"));
    }
    case "rv-th-confirm": {
      if (readBusy(readingInfo.reading)) return finishModal();
      if(!thConsent||thConsent.id!==readingTarget) throw Error("请重新选择外规。");
      await api("generate-themes",thConsent);
      thConsent=null; finishModal();
      await getReading(readingTarget);
      scheduleRead(600);
      return;
    }
    case "rv-th-stop":
      await api("cancel-themes",{id:readingTarget,job:id,confirm:true});
      return toast("正在停止，已发送的请求可能仍会计费。");
  }
}
document.addEventListener("keydown",e=>{
  if(!readingTarget || readingTab!=="themes" || dlg.open || riSide || e.ctrlKey || e.metaKey || e.altKey || e.isComposing ||
    !["ArrowUp","ArrowDown"].includes(e.key) || e.target.closest("input,textarea,select,[contenteditable],summary")) return;
  e.preventDefault(); thStep(e.key==="ArrowUp"?-1:1,!!e.target.closest("#th-list"));
});
