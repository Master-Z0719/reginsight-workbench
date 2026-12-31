"use strict";
// One composer for all modules. Drafts and scroll offsets live only in this tab.
const qa = {open:false, wide:false, returnTo:null, key:"", drafts:new Map(), unread:false};
const qaKey = () => [current,currentProject(),activeTask,readingTarget,
  current==="gaps" && location.hash.startsWith("#gaps/matrix/") ? location.hash.split("/")[2] : ""].join("|");
// Restore a message and its offset, not the pixel height of every past turn.
// A wider drawer or a smaller screen can reflow an entire conversation.
function qaPosition(log=$("chat-log")){
  if(!log?.lastElementChild||!log.clientHeight)return null;
  if(log.scrollHeight-log.clientHeight-log.scrollTop<=8)return {end:true};
  const top=log.getBoundingClientRect().top;
  const items=Array.from(log.children);
  const index=items.findIndex(el=>el.getBoundingClientRect().bottom>top+2);
  if(index<0)return null;
  const item=items[index].getBoundingClientRect();
  return {index,offset:Math.max(0,top-item.top),height:item.height};
}
function qaPositionAt(log,position){
  if(!log?.lastElementChild||!position)return;
  if(position.end){log.scrollTop=log.scrollHeight;return}
  const item=log.children[position.index]?.getBoundingClientRect();
  if(!item)return;
  const fraction=position.offset/Math.max(1,position.height);
  log.scrollTop+=item.top-log.getBoundingClientRect().top+Math.round(fraction*item.height);
}
function qaLatest(log){
  const item=log?.lastElementChild;
  if(!item)return;
  log.scrollTop+=item.getBoundingClientRect().top-log.getBoundingClientRect().top-2;
}
function qaRemember() {
  if (!qa.key || !state.files) return;
  rememberQuery();
  const modes=qa.drafts.get(qa.key)||{};
  modes.active=general?"free":"docs";
  modes[modes.active]={query,reply,chatTrail:[...chatTrail],general,ids:[...selectIds],
    clause:riAsk,scroll:qaPosition(),scope:chatScope()};
  qa.drafts.delete(qa.key);
  qa.drafts.set(qa.key,modes);
  if(qa.drafts.size>16)qa.drafts.delete(qa.drafts.keys().next().value);
}
function qaLoad(cache) {
  if(!cache)return false;
  const available=new Set(sourcesAvailable().map(x=>x.id));
  if(cache.ids.some(ref=>!available.has(ref)))return false;
  const valid=a=>a&&(a.transient||state.questions.some(v=>v.id===a.id));
  selectIds=new Set(cache.ids);
  general=cache.general;
  riAsk=cache.clause;
  query=cache.query;
  if(valid(cache.reply)){
    reply=cache.reply;
    chatTrail=cache.chatTrail.filter(valid);
  }
  return true;
}
function qaRestore() {
  const key=qaKey();
  if(qa.key===key)return;
  qa.key=key;
  const modes=qa.drafts.get(key);
  if(modes)qaLoad(modes[modes.active]);
}
function qaSwitch(free,focus=true){
  if(general===free)return;
  qaRemember();
  const cache=qa.drafts.get(qa.key)?.[free?"free":"docs"];
  const draft=query;
  clearThread();
  riAsk=null;
  general=free;
  selectIds=new Set(!free&&readingTarget?[readingTarget]:[]);
  if(!qaLoad(cache))query=draft;
  else if(!query&&!cache.reply)query=draft;
  $all('[name="pickrow"]').forEach(x=>{x.checked=selectIds.has(x.value)});
  qaRender(focus);
}
function qaRememberAnswer(run,a){
  for(const modes of qa.drafts.values())for(const cache of [modes.docs,modes.free]){
    if(cache?.scope!==run.scope)continue;
    if(cache.reply && cache.reply.id===a.parent)cache.chatTrail.push(cache.reply);
    cache.reply=a;
    cache.scope=chatScope({...a,parent:a.id});
    cache.scroll=null;
  }
}
function qaButton(){
  return `<button type="button" class="btn qa-trigger" data-do="qa-open" aria-label="${qa.open?"收起 AI 助手":"打开 AI 助手"}" aria-controls="qa-drawer" aria-expanded="${qa.open}" aria-keyshortcuts="Alt+/" title="AI 助手 · Alt+/">${icon("chat",16)}<span>AI 助手</span></button>`;
}
function qaLabels(){
  for(const b of document.querySelectorAll('[data-do="qa-open"]')){
    b.setAttribute("aria-expanded",String(qa.open));
    b.setAttribute("aria-label",qa.open?"收起 AI 助手":"打开 AI 助手");
    b.classList.toggle("qa-unread",qa.unread);
  }
  qaFloat();
}
function qaFloat(){
  const button=$("qa-float");
  if(!button)return;
  const trigger=$("mast")?.querySelector('[data-do="qa-open"]');
  const box=trigger?.getBoundingClientRect();
  const visible=box?.height>0 && box.top>=-4 && box.bottom<=innerHeight+4;
  button.hidden=qa.open || visible || !!riSide || !state.files;
}
function qaLayout(){
  const panel=$("qa-drawer");
  if(!panel)return;
  const backdrop=qa.open && (qa.wide || innerWidth<1180);
  document.body.classList.toggle("qa-docked",qa.open && !backdrop);
  document.body.classList.toggle("qa-expanded",qa.open && qa.wide);
  document.body.classList.toggle("qa-overlay",backdrop);
  document.querySelector(".shell").inert=backdrop;
  $("qa-cover").hidden=!backdrop;
  panel.hidden=!qa.open;
  if(current==="tasks"&&$("ti-detail"))tiUpdateLayout();
  panel.setAttribute("role",backdrop?"dialog":"complementary");
  if(backdrop)panel.setAttribute("aria-modal","true");
  else panel.removeAttribute("aria-modal");
  qaLabels();
}
function qaOpen(focus=true){
  if(!qa.open)qa.returnTo=document.activeElement;
  if(riSide)riClose(true);
  if(document.body.classList.contains("menu-open"))navOpen(false,true);
  const wasOpen=qa.open;
  qa.open=true;
  qa.unread=false;
  qaLayout();
  qaRender(focus);
  if(!wasOpen)motionIn($("qa-drawer"),"drawer");
}
function qaClose(restore=true){
  if(!qa.open)return;
  qaRemember();
  qa.open=false;
  qa.wide=false;
  $("qa-drawer")?.replaceChildren();
  qaLayout();
  if(restore){
    const previous=qa.returnTo;
    const dest=previous?.isConnected && previous!==document.body && !previous.hidden ? previous :
      document.querySelector('[data-do="qa-open"]:not([hidden])');
    dest?.focus({preventScroll:true});
  }
  qa.returnTo=null;
}
function qaInit(){
  const float=$("qa-float");
  if(!float)return;
  float.innerHTML=icon("chat",19)+"<span>AI 助手</span>";
  window.addEventListener("scroll",qaFloat,{passive:true});
  window.addEventListener("resize",()=>{
    if(qa.open)qaLayout();
    else {
      qaFloat();
      if(current==="tasks"&&$("ti-detail"))tiUpdateLayout();
    }
  });
  document.addEventListener("keydown",e=>{
    if(e.defaultPrevented || dlg.open || e.isComposing || !state.files)return;
    if(e.altKey && (e.code==="Slash" || e.key==="/")){
      e.preventDefault();
      qa.open?qaClose():qaOpen();
    }else if(e.key==="Escape" && qa.open && !riSide){
      e.preventDefault();
      qaClose();
    }
  });
}
function qaRender(focus=false){
  const panel=$("qa-drawer");
  if(!panel)return;
  const key=qaKey();
  const old=$("chat-log");
  const same=panel.dataset.key===key && panel.dataset.reply===(reply?.id||"") && panel.dataset.mode===String(general);
  const cache=qa.drafts.get(key)?.[general?"free":"docs"];
  const y=same && old&&!panel.hidden ? qaPosition(old) : cache?.reply?.id===reply?.id?cache?.scroll:null;
  qa.key=key;
  qaLabels();
  if(!qa.open){
    panel.replaceChildren();
    return;
  }
  const active=document.activeElement;
  const editing=active && active===$("asktext");
  const caret=editing?[active.selectionStart,active.selectionEnd]:null;
  panel.dataset.mode=String(general);
  panel.dataset.key=key;
  panel.dataset.reply=reply?.id||"";
  panel.innerHTML=`<header class="qa-head"><div>${icon("chat",19)}<h2>AI 助手</h2></div>
      <div>${ib("fresh","新对话","plus")}${ib("questions","查看问答记录","history")}
      ${ib("qa-wide",qa.wide?"恢复侧栏宽度":"加宽侧栏",qa.wide?"contract":"expand","","qa-width")}
      ${ib("qa-close","关闭 AI 助手","close")}</div></header>
      ${assistantPanel(false)}`;
  wireChat();
  const log=$("chat-log");
  qaPositionAt(log,y);
  if(editing || focus){
    $("asktext").focus({preventScroll:true});
    if(caret)$("asktext").setSelectionRange(...caret);
    else if(focus)$("asktext").setSelectionRange(query.length,query.length);
  }
}
function qaPromptList(){
  const t=chatTask();
  if(general)return ["把下面这段话改成通俗的表达","用一个例子解释什么是内部控制"];
  const suggestions=all[current].suggest;
  if(t)return ["这项任务由谁负责，哪天截止？","验收需要提供哪些材料？","把整改要求改写成一段给同事的消息。"];
  if(current==="external" && (riAsk || readingTarget))return suggestions;
  return [...(!selectIds.size ? ["今天我上传了什么资料？"] : []), ...suggestions].slice(0,3);
}
function qaIntro(){
  const t=chatTask();
  const title=general?"想聊点什么？":t?"关于 "+t.code:riAsk?"关于所选条款":"有什么想了解的？";
  const detail=general?"可以写作、翻译或讨论。不会读取工作区资料。":
    t?"可查这项任务的分工和验收要求，也可以输入其他任务编号做比较。":"直接输入问题，也可以指定条款、任务编号或回答方式。";
  return `<section class="qa-intro"><h3>${esc(title)}</h3><p>${esc(detail)}</p>
    <div class="qa-suggestions">${qaPromptList().map((v,i)=>`<button type="button" ${attr("qa-prompt",i)}>${esc(v)}${icon("next",15)}</button>`).join("")}</div>
    ${!general&&!selectIds.size&&!t&&!riAsk?`<small>上传记录按入库时间统计，范围为${currentProject()?"本项目":"全工作区"}。</small>`:""}</section>`;
}
function qaCatalogAnswer(a){
  const list=a.citations.map((ref,i)=>`<button class="qa-file" type="button" ${attr("material",ref.ref)}>
    <span>${i+1+(a.inventory.offset||0)}</span><span><b>${esc(ref.title)}</b><small>${esc(ref.center)} · ${esc(ref.text.split("入库时间 ").at(-1).slice(0,16))}</small></span>${icon("next",15)}</button>`).join("");
  return `<div class="qa-catalog">${lines(a.inventory.summary)}${list}
    ${!a.inventory.countOnly && a.inventory.lastDay && reply?.id===a.id?button("qa-last","查看 "+a.inventory.lastDay+" 的清单","next","link mini",a.id):""}
    ${!a.inventory.countOnly && a.inventory.count>a.inventory.offset+30?button("qa-next","下一页","next","link mini",a.id):""}</div>`;
}
function qaAction(action,id){
  switch(action){
    case "qa-open": return qa.open?qaClose():qaOpen();
    case "qa-close": return qaClose();
    case "qa-wide":{
      const at=qaPosition();
      qa.wide=!qa.wide;
      qaLayout();
      const toggle=$("qa-drawer").querySelector('[data-do="qa-wide"]');
      toggle.title=qa.wide?"恢复侧栏宽度":"加宽侧栏";
      toggle.setAttribute("aria-label",toggle.title);
      toggle.innerHTML=icon(qa.wide?"contract":"expand",16);
      qaPositionAt($("chat-log"),at);
      toggle.focus({preventScroll:true});
      return;
    }
    case "qa-prompt":query=qaPromptList()[+id];return qaOpen();
    case "qa-free":return qaSwitch(true);
    case "qa-docs":return qaSwitch(false);
    case "qa-lookup":{
      const prompt=displayedAnswer(id).question;
      qaSwitch(false,false);
      // A clause-only thread cannot accept a catalog request. Keep the visible
      // document selection and drop the old parent if the scope changed.
      if(riAsk)clearThread();
      riAsk=null;
      query=prompt;
      qaRender(true);
      return send(false,true);
    }
    case "qa-config":{
      query=displayedAnswer(id).question;
      if(state.model.configured){
        askMode="ai";
        return qaRender(true);
      }
      qaRender(false);
      return modelDialog();
    }
    case "qa-again":query=displayedAnswer(id).question;return qaOpen();
    case "qa-last":
      if(reply?.id!==id||!reply.inventory?.lastDay)return;
      query="查看 "+reply.inventory.lastDay+" 的清单";
      qaRender(true);
      return send(false,true);
    case "qa-next":
      if(reply?.id===id){query="下一页";qaRender(true);return send(false,true)}
      return toast("请回到最新一条清单继续翻页。");
  }
}

// Count the same rows shown on the task board. A count over top-ranked
// search snippets is never a total. Only handle explicit, supported fields.
const qaTaskWords=/任务|待办|工作项|待处理|待核对|优先级|到期|逾期|没(?:做|办|完)|未(?:完成|办结)|截止|负责人/;
function qaProjectMatches(text,projects){
  // Resolve short names from the projects themselves, including a newly named project.
  const names=projects.map(p=>[p,p.business || p.title.split(" · ")[0]]);
  const matches=names.filter(([,name])=>{
    if(name && text.includes(name))return true;
    for(let i=0;i<name.length-1;i++){
      const term=name.slice(i,i+2);
      if(/^[\u3400-\u9fff]+$/.test(term) && !/管理|项目|工作|个人|业务|制度|任务|整改|合规|要求|公司|银行|系统/.test(term) &&
        text.includes(term) && names.filter(([,n])=>n.includes(term)).length===1)return true;
    }
    return false;
  });
  return matches.map(([p])=>p.id);
}
function qaTaskPlan(input,snapshot,prior){
  if(input.deep || input.general || input.clause || !["tasks","home"].includes(input.module))return null;
  const q=input.question.normalize("NFKC").replace(/\s/g,"");
  const knownOwners=[...new Set((snapshot.projects||[]).flatMap(p=>p.work.map(t=>t.owner).filter(Boolean)))];
  // Department names may themselves contain words such as 风险 or 计划.
  const prevRank=prior?.taskView?.filter?.rank;
  const ordinal=prevRank && /^(?:那|那么|再|接下来|还有)?第([一二两三四五六七八九十\d]+)[件个项](?:任务|待办)?(?:呢|是哪个|是什么)?[?。!]*$/.exec(q);
  const sequence=prevRank && /^(?:那|再|然后|接下来)?(?:下一个|下一项|下一件|然后|接下来|再然后|接着办哪个)(?:任务|待办)?(?:呢|是什么)?[?。!]*$/.test(q);
  const ranking=!!(ordinal||sequence||/(?:最?先|优先)(?:去|来|要|该)?(?:处理|做|办|完成|推进|跟进|解决|着手)(?:哪|什么|啥|一件|一项|[?。!]|$)|哪(?:个|件|项|一[个项件])(?:任务|待办)?(?:应该|要|该|得|建议|需要)?(?:最?先|优先)(?:处理|做|办|推进|跟进|完成)|最(?:紧)?急的?(?:是|有)?哪|(?:先从|从)哪[个项件]开始/.test(q));
  const rank=ordinal?Number(ordinal[1])||"〇一二三四五六七八九十".indexOf(ordinal[1].replace("两","二")):sequence?prevRank+1:1;
  const intent=knownOwners.reduce((text,name)=>text.replaceAll(name,""),q.toLowerCase())
    .replace(ranking?/应该|建议(?=优先|先办|先做|先处理)/g:/$^/,"");
  if(/上传|入库|导入|第.{1,3}(份|条)|条例|原文|文件|附件|外规|内规|处罚|交付件|[trg]-?\d+|如何|怎么办|什么原因|为什么|解释|说明|建议(?!截止|日期|到期)|应该|能否|分析|写|草稿|通知|提醒|翻译|协作|参与|合并|验收|争议|证据|风险|证明|举例|计划|预估|占比|百分比|平均|工时|比较|相比|增加|减少|最多的是|重复|明年|下个?月|[年月周]内|[0-9]号|[0-9]月/.test(intent))return null;
  const projects=snapshot.projects || [];
  const scope=projects.filter(p=>(!input.project||input.project===p.id)&&(!input.ids.length||input.ids.includes(p.id)));
  if(!scope.length)return null;
  const old=prior?.taskView?.filter;
  if(!old && (prior?.inventory || prior?.readRefs) && !/任务|待办|工作项|项目进度/.test(q))return null;
  const allOwners=knownOwners.filter(name=>scope.some(p=>p.work.some(t=>t.owner===name)));
  if(knownOwners.some(name=>q.includes(name)&&!allOwners.includes(name)))return null;
  const owners=allOwners.filter(o=>q.includes(o)&&!allOwners.some(v=>v!==o&&q.includes(v)&&v.includes(o)));
  if(/排除|别算|不算|剔除|不含|去掉|不要把/.test(q)&&owners.some(name=>
    /(?:排除|别算|不算|剔除|不含|去掉|不要把)(?:掉|了)?$/.test(q.slice(0,q.indexOf(name)))))return null;
  const continuation=!!old && !/先放下|不看上|不管上|换个话题|换个问题|重新统计|重新算|所有任务|全部任务|回到全局/.test(q);
  if(continuation && !ranking && !qaTaskWords.test(q) && !owners.length &&
      !/其中|这[些几一二两三四五六七八九十\d]|那[些几一二两三四五六七八九十\d]|优先|编号|日期|剩下|其余|多少项|几项|负责|项目|部门|每组|排序|列|按.{0,4}分|从[早晚近远]|[高低中](?:等)?(?:的|呢)|统计|前[一二两三四五六七八九十\d]|同样|照旧|倒过来/.test(q))return null;
  const keep=continuation ? old : {};
  const hasContext=owners.length || qaTaskWords.test(q) || continuation || (ranking && input.module==="tasks");
  // "这几项" refers to rows. It is not a request to count them.
  const quantity=q.replace(/(?:这|那|哪|前|后|刚才|上述|上面)(?:个)?几[项个条件]/g,"");
  const count=/几[项个条件]|多少|数量|总数|只(?:给|报|要)数字/.test(quantity);
  if(/怎么|谁(?:来|能|该|负责|跟进|牵头)|归谁|给谁|交什么|说说|问一下原因|做什么|有没有必要|合理吗|能不能|可不可以|为什么|要不要|还有什么|区别|要点|重点是|判断|评价|梳理|总结|概括/.test(intent))return null;
  // Retain the grouping dimension on short filter-only follow-ups.
  const split=q.replace(/不分(项目|部门|优先级|状态)/g,"");
  const dimension=/(?:按(?:照)?|分)(项目|部门|责任方|负责人|优先级|状态)(?=拆|分|统|看|各|算|列|汇总|呢|[?。!,]|$)|(?:每|各)个?(项目|部门|优先级|状态)(?=各|分|有|几|呢|[?。!,]|$)/.exec(split);
  const shortPriority=continuation ? /(?:^|那|看|成|换|要|留|算|列|只|限)([高中低])(?:等)?(?:的|优|呢|[?。!,]|$)/.exec(q)?.[1]:"";
  const requestedGroup=dimension?.[1]||dimension?.[2]||(/(?:两个项目|各项目|按项目)(?:各自|分别)/.test(split)?"项目":/各有几项/.test(split)?"部门":"");
  const grouping=requestedGroup||((shortPriority||/优先级|照旧|同样|仍然|不变|还是|一样/.test(q))&&!/表格|编号|日期|哪几|哪些|明细|排序|只给数字|不分/.test(q)&&keep.grouping!=="优先级"?keep.grouping:"");
  const group=!!grouping;
  const byOwner=/部门|责任方|负责人/.test(grouping);
  const byProject=grouping==="项目";
  const list=/哪些|哪几|列出|列表|表格|两列|三列|编号|日期|从早|从晚|升序|降序|最早|最晚|到期顺序|排序|到期的|截止日|^只看|^那.+呢|分组/.test(q) || continuation && /(?:只保留|只要|只算|只列|换成|改成|倒过来|照旧|一样|同样|还是|呢[?。]*$)/.test(q);
  if(!hasContext || !(ranking||count||list||group||shortPriority) || (!ranking&&!owners.length&&!continuation&&!/任务|待办|工作项|优先级|逾期|待核对/.test(q)))return null;
  if(!owners.length && /[\u3400-\u9fff]{2,}部(?!门|分|署|队|下)|[\u3400-\u9fff]{2,}中心|我负责|我名下|我的|我手里|分给我|派给我/.test(q.replace(/全部|内部|外部/g,"")))return null;
  if(/各有几项|分别有几项/.test(q)&&!group&&!owners.length)return null;
  const identified=qaProjectMatches(q,projects);
  if(identified.some(id=>!scope.some(p=>p.id===id)))return null;
  const allProjects=/项目合|所有项目|全部项目|不分项目|不[限分]项目|两个项目|跨项目|两边/.test(q);
  if(!identified.length&&!allProjects&&/[\u3400-\u9fff]{2}项目/.test(q)&&!/本项目|这个项目|各个项目|每个项目|当前项目|按项目|所有项目|各项目|分项目/.test(q))return null;
  const exclude=/排除|不要算|不含|剔除|别算|不计|不要把|不算|去掉|忽略/.test(q);
  const active=q.replace(/(?:排除|不要算|不含|剔除|别算|不计|不要把|不算|去掉|忽略)[^。,?；;]*/g,"");
  if(/历史|已处理|待核对|待复核|待协同|已完成|进行中|全部记录|所有记录|包括|包含|加上|也算/.test(active))return null;
  if(exclude && /(?:排除|不要算|不含|剔除|别算|不计|不算|去掉|忽略)(?:高|中|低|.*项目)/.test(q))return null;
  const prio=/(高|中|低)(?:优先|的那|的有|的几|的呢)/.exec(active)?.[1] || /优先级(?:为|是|最)?([高中低])/.exec(active)?.[1] || shortPriority;
  const rest=continuation && /其[余他]的|剩下|剩余|其他几项/.test(q);
  if(rest&&!keep.subset)return null;
  // A priority is a row filter unless the question independently asks for
  // the overall total and a breakdown. Word order alone cannot imply both.
  const numberOnly=/(?:只|仅)(?:回答|给|报|说|要|输出|返回|回复)(?:我)?(?:一个)?(?:总数|数字|数量|数)/.test(q)||
    (!!keep.numberOnly&&!ranking&&!group&&(!!shortPriority||/^(?:那|换|改|再看|还是|同样|照旧)|呢[?。]*$/.test(q))&&!/不用只|不要只|别只|表格|编号|列表|列出|清单|分开|显示|哪些|哪几|名称|明细|日期|详情|排序|几列|加上|列出来/.test(q));
  const beforePriority=prio?quantity.split(prio)[0]:"";
  const asksBoth=/(?:几[项个条件]|多少|总数)[^高中低]*(?:[?，,。！!、]|其中|里面|以及|再|并|分别|还要)/.test(beforePriority)||
    (/(?:几[项个条件]|多少|总数)/.test(beforePriority)&&/也列|也报|再列|再报/.test(active));
  const subgroup=continuation&&/(?:这|那)[几些一二两三四五六七八九十\d]+(?:项|条|个)[中里]|^(?:那)?其中/.test(q);
  const subcount=!!prio&&count&&!numberOnly&&!group&&(asksBoth||subgroup);
  const only=/(?:只|仅)(?:想|需要)?(?:看|要|算|列|留|保留|统计|给|显示|输出)|就行|即可/.test(active);
  const dateOrder=/倒过来|反过来|倒一下/.test(q)?-(keep.order||1):/最晚|从晚|由晚|倒序|降序|从远/.test(q)?-1:/最早|从早|由早|正序|升序|日期|截止|到期|从近/.test(q)?1:(keep.order||1);
  const filter={
    projects:identified.length?identified:allProjects||group&&byProject?[]:keep.projects||[],
    owners:owners.length?owners:byOwner||/所有部门|全部部门|不分部门|不限部门|全部门/.test(q)?[]:keep.owners||[],
    subset:prio||"",
    excludePriority:prio?"":rest?keep.subset:/所有优先级|不限优先级|全部优先级|不分优先级/.test(q)?"":keep.excludePriority||"",
    priority:prio?(subcount?"":prio):rest||/所有优先级|不限优先级|全部优先级|不分优先级/.test(q)?"":keep.priority||"",
    period:ranking && !/到期|截止|逾期|过期/.test(active)?keep.period||"":/逾期|过期/.test(active)?"late":/七天|7天|一周|本周|这周|今天|明天/.test(active)?active.match(/七天|7天|一周|本周|这周|今天|明天/)[0]:/不限日期|全部日期|不分时间/.test(q)?"":keep.period||"",
    order:dateOrder,columns:numberOnly?undefined:keep.columns,grouping,numberOnly
  };
  if(!ranking && !count && !group && !filter.owners.length && !continuation && !filter.priority && !filter.period && !/任务.*(?:表格|编号|排序|日期|从早|从晚)/.test(q))return null;
  if(/未来|下周|上周|昨天|后天|\d+[天日](?:以内|之内|内)|本月|下月|工作日|未逾期|还没过期/.test(active.replace(/(?<!\d)7天内/g,"")))return null;
  const today=Date.parse(snapshot.today), mon=today-((new Date(today).getUTCDay()+6)%7)*86400000;
  const inPeriod=t=>{
    if(!filter.period)return true;
    const d=Date.parse(t.due), days=(d-today)/86400000;
    if(filter.period==="late")return days<0;
    if(filter.period==="今天")return days===0;
    if(filter.period==="明天")return days===1;
    if(/本周|这周/.test(filter.period))return d>=mon&&d<mon+604800000;
    return days>=0&&days<7;
  };
  const selected=scope.filter(p=>!filter.projects.length||filter.projects.includes(p.id));
  const rows=selected.flatMap(p=>p.work.filter(t=>!t.taskReview&&t.status!=="已完成"&&
    (!filter.owners.length||filter.owners.includes(t.owner))&&(!filter.priority||filter.priority===t.priority)&&filter.excludePriority!==t.priority&&inPeriod(t))
    .map(t=>({p,t}))).sort((a,b)=>Number(!a.t.due)-Number(!b.t.due)||
      dateOrder*(a.t.due||"").localeCompare(b.t.due||"")||a.t.code.localeCompare(b.t.code));
  const summary=[filter.owners.join("、"),filter.projects.length?selected.map(p=>p.business||p.title).join("、"):"",
    filter.priority?filter.priority+"优先级":filter.excludePriority?"排除"+filter.excludePriority+"优先级":"",filter.period==="late"?"逾期":filter.period?filter.period+"到期":""].filter(Boolean).join(" · ");
  const marked=rows.filter(r=>r.t.priority===prio);
  let answer=(summary?summary+"，":"")+"当前未完成 "+rows.length+" 项。", shown=rows;
  if(numberOnly)answer=String(rows.length);
  else if(ranking && !group){
    // The board and the assistant must agree on the order of actionable items.
    const ordered=rows.filter(({t})=>!t.source?.removed&&!t.source?.outdated).sort(trTaskOrder);
    filter.rank=rank;
    shown=ordered.slice(rank-1,rank);
    if(!shown.length){
      if(rows.length)answer+=ordered.length?"当前可办理的任务只有 "+ordered.length+" 项。":"来源已变更，请先核对任务依据。";
    }else{
      const {t}=shown[0], suggest=taskSuggested(t)?"建议":"";
      const details=[taskLate(t)?"已逾期":"",t.priority?t.priority+"优先级":"",
        t.due?suggest+"截止 "+t.due:"",t.owner?suggest+"责任方 "+t.owner:""].filter(Boolean);
      answer+="\n"+(rank===1?"建议先办":"第 "+rank+" 项")+" "+t.code+" "+t.title+"。";
      if(details.length)answer+="\n"+details.join("，")+"。";
      const next=t.verification?.nextAction||t.next;
      if(next)answer+="\n下一步"+(next.startsWith("，")?"":"，")+next;
    }
  }else if(subcount){
    answer+="其中"+prio+"优先级 "+marked.length+" 项"+(marked.length?"，"+marked.map(r=>r.t.code).join("、"):"")+"。";
  }else if(group){
    const [label,key]=byOwner?["责任方",r=>r.t.owner||"未分派"]:grouping==="状态"?["状态",r=>r.t.status]:grouping==="优先级"?["优先级",r=>r.t.priority||"未定"]:
      byProject?["项目",r=>r.p.business||r.p.title]:["责任方",r=>r.t.owner||"未分派"];
    const tally=new Map();
    for(const r of rows)tally.set(key(r),(tally.get(key(r))||0)+1);
    if(rows.length){
      // Keep equally sized groups in a stable order. A total remains visible
      // when the answer is copied out of the drawer without the scope label.
      const entries=Array.from(tally);
      if(label==="优先级"){
        const order=["高","中","低","未定"];
        entries.sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]));
      }
      if(label==="责任方"||label==="项目"){
        const ascending=/从少到多|升序|由少到多/.test(q);
        entries.sort((a,b)=>ascending?a[1]-b[1]:b[1]-a[1]);
      }
      if(!/(?:不|别|免|去掉|省略|隐藏).{0,5}(?:合计|总数|汇总行)/.test(q))entries.push(["合计",rows.length]);
      answer=qaTable([label,"未完成"],entries);
    }
  }else if(list&&rows.length&&(!count || /哪些|哪几|列出|列表|表格|几列|编号|日期|明细|分行|展示/.test(q))){
    const fieldList=q.split(/(?:表格|[一二两三四五六\d]列|(?:只|仅)(?:想|需要)?(?:留|给|要|显示|保留|输出)|列出|列(?=编号|日期)|字段(?:为)?)/).at(-1);
    const codeOnly=only&&/(编号|序号|代号|代码)/.test(fieldList)&&!/(日期|截止|名称|标题|负责人|优先级|项目|状态)/.test(fieldList);
    const available=[[/(?:编号|序号|代码|代号)/,"编号",r=>r.t.code],[/名称|任务名|标题|事项/,"任务",r=>r.t.title],
      [/建议截止|截止|期限|日期|到期/,"日期",r=>r.t.due||"未定"],[/责任|负责|部门/,"责任方",r=>r.t.owner||"未分派"],
      [/优先级/,"优先级",r=>r.t.priority],[/项目/,"项目",r=>r.p.business||r.p.title],[/状态/,"状态",r=>r.t.status]];
    let columns=available.filter(([re])=>re.test(fieldList)).sort(([a],[b])=>fieldList.search(a)-fieldList.search(b));
    if(codeOnly)columns=[available[0]];
    else if(keep.columns && (columns.length<2 && !/仅(?:要|留)|只(?:保留|留|给|显示|输出)(?:编号|代号)/.test(q) || /原样|不变|同样|还是|照旧|保持/.test(q))){
      columns=keep.columns.map(name=>available.find(([,label])=>label===name)).filter(Boolean);
    }
    if(!columns.length || (columns.length===1 && columns[0][1]!=="编号"))columns=available.slice(0,3);
    filter.columns=columns.map(c=>c[1]);
    const first=/(?:前|最早|最晚)([一二两三四五六七八九十]|\d+)(?:项|个|条)/.exec(q)?.[1];
    const n=first?(Number(first)||"〇一二三四五六七八九十".indexOf(first.replace("两","二"))):/最[早晚].{0,6}(?:哪个|哪一|那一|那项)|只看最[早晚]/.test(q)?1:0;
    const index=/(?:第)([一二两三四五六七八九十]|\d+)(?:项|个|行)/.exec(q)?.[1];
    if(index){
      const position=Number(index)||"〇一二三四五六七八九十".indexOf(index.replace("两","二"));
      if(position<1||position>rows.length)return null;
      shown=[rows[position-1]];
    }else if(n)shown=rows.slice(0,n);
    answer=columns.length===1?shown.map(r=>r.t.code).join("、"):qaTable(columns.map(c=>c[1]),shown.map(r=>columns.map(c=>c[2](r))));
  }
  return {filter,answer,summary,total:rows.length,rows:shown};
}
function qaTable(head,rows){
  const line=values=>"| "+values.map(s=>String(s).replace(/\|/g,"｜").replace(/\s+/g," ")).join(" | ")+" |";
  return [line(head),line(head.map(()=>"---")),...rows.map(line)].join("\n");
}
function qaTaskAnswer(input,view,previous){
  const {rows,filter,summary,total,answer}=view;
  const refs=rows.map(({p,t})=>({project:p.id,id:t.id,code:t.code,title:t.title,owner:t.owner,due:t.due,priority:t.priority}));
  const suggested=rows.some(({t})=>taskSuggested(t));
  return {module:input.module,ids:input.ids,task:input.task,project:input.project,general:false,clause:null,
    id:"stats-"+crypto.randomUUID(),parent:input.parent,question:input.question,
    transient:true,model:"本机任务统计",mode:"local",citations:[],action:"none",answer,
    taskView:{filter,summary,total,refs,serverParent:previous?.taskView?.serverParent??input.parent},
    notice:"按当前未完成任务统计，已排除历史和待核对。"+(suggested?"含建议分工或建议日期。":"")+"未调用模型。"};
}
function qaSelectionDetails(a){
  const selected=a.scope?.selectedTasks||[];
  if(!selected.length && !a.contextNote)return "";
  const label=selected.length===1?"上轮筛选 · "+selected[0].code:"上轮筛选 · "+selected.length+" 项任务";
  const items=selected.slice(0,12).map(t=>[t.code,t.title].filter(Boolean).join(" · "));
  if(selected.length>items.length)items.push("另有 "+(selected.length-items.length)+" 项。");
  return '<details class="qa-context"><summary>'+esc(selected.length?label:"本轮带入的上下文")+
    '</summary>'+(a.contextNote?lines(a.contextNote):"")+(items.length?lines(items.join("\n")):"")+'</details>';
}
function qaTaskLinks(view){
  if(!view.refs.length)return "";
  return '<details class="citations qa-task-links"><summary>查看对应任务（'+view.refs.length+'）</summary>'+
    view.refs.map(r=>'<a href="'+taskHref({id:r.project},r)+'">'+esc(r.code+" · "+r.title)+"</a>").join("")+"</details>";
}

// A local task result is ephemeral. The server revalidates row IDs against the
// selected project and material scope before building the next model request.
async function qaPrepare(run){
  const input=run.input,prev=reply?.id===input.parent && inChat(run)?reply:null;
  let snapshot=state;
  const parent=prev?.taskView?.serverParent??input.parent;
  const wire={...input,parent,multiTurn:true};
  run.wireParent=parent;
  run.readCheck=qaReadingCheck(input,prev);
  if(qaTaskPlan(input,snapshot,prev)){
    // Re-read before reporting totals, including changes made in another tab.
    snapshot=await api("overview");
    if(run.stopping)throw Error("已停止查询。");
    const result=qaTaskPlan(input,snapshot,prev);
    if(result)return {local:qaTaskAnswer(input,result,prev)};
  }
  if(prev?.taskView && !input.deep && !input.general && !input.clause &&
      !/先放下|先不管|重新统计|换个问题|换个话题|上传|入库|回到本页|切回当前|(?:T|TASK|R|G)[-－]?\d+/i.test(input.question)){
    const items=prev.taskView.refs;
    if(!items.length && /这些|那几[项个]|这几[项个]|这[一两]?[项个]|上面|刚才|其中|它们|它[应要是的怎由谁]|最[早晚后]|第[一二三四五六七八九十\d]+[行个项]|谁负责/.test(input.question))
      throw Error("上一轮没有匹配的任务。请先换个筛选条件，或直接告诉我任务编号。");
    if(items.length && items.length<=120)wire.taskSelection=items.map(r=>r.id);
    else if(items.length>120)throw Error("任务较多，请先按项目、部门或优先级缩小范围再追问。");
  }
  return {wire};
}

// Check the preview before a paid request, including when the current page is a
// task board and the user is reading another module's document from a local list.
function qaReadingCheck(input,prev){
  if(input.deep||input.general||input.clause||input.ids.length||input.mode!=="ai"||!prev?.readRefs?.length)return null;
  const text=input.question;
  if(/(?:T|TASK|R|G)[-－]?\d+|任务|待办|回到(?:项目|本页)|放下|另一个话题|先不谈|不[看读]这份|上传|入库|导入|板块|清单|[几多]份|再列|哪天传|^(?:今天几号|现在几点|你好|你能做什么)/i.test(text))return null;
  if(/(?:名称|名字|标题|文件名|原名|叫什么)/.test(text)&&!/第.{1,4}条|解读|逐字|适用|原句|更正|当成|(?:别|不).{0,5}标题/.test(text))return null;
  const multiple=/第.{1,4}份|(?:上|下|另)一份|前者|后者|最后一份|两份|几份|另一份|这批文件|这些(?:材料|文件|资料|办法)|它们/.test(text);
  if(!multiple&&!/这份|那份|刚才|这条|条款|第.+条|第几条|原句|原文|逐字|适用|上述|这些条件|那些条件|你说的|标题.{0,8}(?:条件|当成|理解)|(?:别|不).{0,4}标题/.test(text))return null;
  return {multiple,refs:prev.readRefs};
}
function qaPlanMatches(result,focus){
  if(!focus||result.fallback||result.offerLookup||result.offerModel)return true;
  if(!result.plan)return !!result.readRefs?.length;
  if(!result.scope?.reading?.length)return false;
  if(focus.multiple)return true;
  const shown=result.scope.reading,docs=focus.refs.map(fileBy);
  return shown.length===docs.length && docs.every(d=>d&&shown.some(row=>
    row.title===d.title||row.title.startsWith(d.title+" · ")));
}
function qaExactRequest(wire){
  if(wire.general||wire.deep||wire.clause||!wire.multiTurn)return "";
  const q=wire.question;
  if(!/第[一二三四五六七八九十百零\d]+条/.test(q)||!/原句|原文|原话|逐字|全文|照抄/.test(q))return "";
  // “不要解释” qualifies an exact lookup. Remove this presentation hint
  // only in a local probe; keep the question untouched for display and AI.
  const probe=q.replace(/(?:不要|不用|别|不必|禁止|无需|不需要|不)(?:另外|再|额外|作任何|任何|做|作|加|附加)?(?:解释|解读|分析|说明|补充|评价|推断|评论|概括|总结|改写|翻译|举例)(?=$|[，,。？?！!、\s])/g,"");
  if(probe===q||/漏掉|推断|限定词|指出|标出|改写|解释|解读|判断|为什么|还要|再把|请说|区别|举例|点评/.test(probe))return "";
  return probe;
}
function qaCompoundLookup(wire,local){
  if(wire.mode!=="ai"||wire.deep||wire.general||wire.clause||local.plan||local.model!=="本机全文核对"||!local.citations?.length)return false;
  const q=wire.question;
  if(/(?:不要|不用|别|不必|禁止|无需)(?:另外|再|额外|任何)?(?:解释|解读|分析|说明|补充|评价|推断|评论)|只(?:贴|要|给|看)(?:我)?(?:原文|原句|原话)/.test(q))return false;
  // An exact hit answers a lookup, not a second request about its meaning.
  return /限定(?:词|语|条件|范围)|漏[了掉]|遗漏|省略了|错在哪|推断|推论|有何|有什么区别|意味着|怎么说给|指出|点出|说明理由|是否准确|是不是真的|用.{0,5}话说|[，。？;；](?:同时|还要|再|然后|并且|另外)(?:帮我|给我|把|请)?(?:说|讲|改|写|分析|说明|归纳|判断|列出|指出|对照|解释|提炼|总结|点评|举|标出|告诉)/.test(q);
}
function qaPlanHasSource(plan,local){
  if(!plan?.plan || plan.kind!=="ask" || plan.preview?.length!==1 || !plan.preview[0]?.sourceText)return false;
  const evidence=plan.preview[0].input?.evidence||[];
  const clean=s=>String(s||"").replace(/\s/g,"");
  return local.citations.every(c=>evidence.some(e=>e.loc===c.loc && c.title &&
    (e.title===c.title||e.title?.startsWith(c.title+" · "))&&clean(c.text)&&clean(e.text).includes(clean(c.text))));
}
async function qaScopedPlan(run,wire){
  const exact=wire.mode==="ai"||run.readCheck||wire.ids?.length===1||reply?.readRefs?.length===1?qaExactRequest(wire):"";
  let result;
  if(exact){
    const probe=await api("ask",{...wire,question:exact});
    if(!probe.plan && probe.model==="本机全文核对" && probe.transient)result={...probe,question:wire.question};
    else if(probe.plan)await api("discard",{plan:probe.plan});
    else if(wire.mode==="local")result={...probe,question:wire.question};
    if(run.stopping)throw Error("已停止查询。");
  }
  if(!result)result=await api("ask",wire);
  if(!run.stopping && qaCompoundLookup(wire,result)){
    // In v3 only the structured history request bypasses extract-only mode.
    // Keep the exact question and parent, and require the same verbatim source
    // in the preview. Both lookups are local; only a verified plan can run.
    const analysis=await api("ask",{...wire,multiTurn:false});
    if(qaPlanHasSource(analysis,result))result=analysis;
    else{
      if(analysis.plan)await api("discard",{plan:analysis.plan});
      result={...result,partial:true};
    }
  }
  if(qaPlanMatches(result,run.readCheck))return result;
  if(result.plan)await api("discard",{plan:result.plan});
  throw Error("没有定位到刚才那份文件，已暂停发送。请在提问范围里选中原件，或重新列出清单。");
}
// The API keeps failed responses transient. Build a readable local answer
// from the task card only when every card matches a cited, unambiguous task.
// Keep the stored turn untouched and apply the same view when copying.
function qaPresentedAnswer(a){
  if(a.mode==="ai" && !a.draft && !a.general && /(?:一|两|二|[12])句/.test(a.question)){
    const cap=/(?:一|1)句/.test(a.question)?1:2;
    if((a.answer.match(/[。！？]/g)||[]).length>cap){
      const text=a.answer.replace(/^(不会|不能|能|不能直接验收|不可以|可以|不一定|是|不是|不适用|适用)。[ \t]*(?=[\u3400-\u9fff])/,"$1，");
      if(text!==a.answer)return {...a,answer:text};
    }
  }
  if(a.fallback && a.scope?.taskCards?.length){
    const cards=a.scope.taskCards, refs=a.citations||[];
    if(cards.length<=2 && cards.length===refs.length &&
      cards.every(t=>t.proof && t.acceptance && refs.filter(r=>r.loc===t.code).length===1) &&
      new Set(cards.map(t=>t.code)).size===cards.length){
      const reason=String(a.answer||"").split("\n")[0];
      const body=cards.map(t=>t.code+" · "+t.title+"\n需提交"+t.proof+"\n\n验收时需核对\n"+t.acceptance);
      return {...a,model:"本机任务卡",answer:body.join("\n\n"),cardSummary:true,
        notice:reason+"上面列的是任务要求，实际提交的证明仍需核验。未自动重试。"};
    }
  }
  if(a.draft && /随意|别像公文|口语|别太正式|自然点|同事之间|轻松/.test(a.question)){
    // Remove a bare placeholder salutation, never a named recipient.
    const text=a.answer.replace(/^(?:负责人|相关负责人|任务负责人)[，,]\s*(?=请|麻烦|记得|别忘|辛苦)/,"");
    if(text!==a.answer)return {...a,answer:text};
  }
  return a;
}
// A short answer may omit the noun qualified by “以…为…的…”. Show
// the actual phrase verbatim. Never infer an exception from a filename.
function qaScopeLimit(a){
  if(a.mode!=="ai"||a.draft||!a.citations?.length||!/不适用|不在.+范围|不属于|排除|不包括/.test(a.answer))return "";
  for(const c of a.citations){
    if(!/第[一二三四五六七八九十百零\d]+条/.test(c.loc||""))continue;
    const sentences=String(c.text||"").split(/[。！？\n]/);
    for(const sentence of sentences.filter(s=>/不适用|除外|不包括|不属于/.test(s))){
      const groups=sentence.matchAll(/以([^，。、；\s]{2,14}?)为([^，。、；\s]{1,9}?)的([^，。、；\s]{2,18}?)(?=，|、|；|以及|或者|$)/g);
      for(const [phrase,subject,role,kind] of groups){
        if(a.answer.includes(subject)&&a.answer.includes(role)&&!a.answer.includes(kind)){
          return c.loc.split(" · ").at(-1)+"的原文限定为“"+phrase+"”。";
        }
      }
    }
  }
  return "";
}
function qaTaskCaveat(a){
  if(!a.scope?.taskCards?.length||a.cardSummary||a.draft||!a.citations?.length)return "";
  if(a.scope.taskCards.some(t=>t.suggested) &&
      /(?:20\d\d[-年]\d{1,2}|到期|截止|负责|牵头)/.test(a.answer) && !/建议(?:安排|日期|期限|分工|截止|由)/.test(a.answer))
    return "分工和日期含建议安排，需确认后执行。";
  if(/(?:就能|就可以|即可|一定能|肯定能|保证)(?:验收|通过|过|达标)/.test(a.answer))
    return "实际通过情况以验收结果为准。";
  return "";
}
function qaProofDetails(a){
  if(a.cardSummary)return "";
  if(!a.citations?.length||a.inventory||!/(交什么|提交|证明|要交|要准备|交付|验收|缺什么)/.test(a.question))return "";
  const unique=new Map();
  for(const c of a.citations){
    if(!/^(?:TASK|T)-\d+$/.test(c.loc)||!c.text)continue;
    const candidates=(a.scope?.taskCards||[]).filter(t=>t.code===c.loc);
    const card=candidates.length===1?candidates[0]:null;
    const proof=card?.proof||c.text.match(/证明要求\s+([\s\S]+?)(?:。外规要求|。内规现状|$)/)?.[1]?.trim();
    const test=card?.acceptance||c.text.match(/验收标准\s+([\s\S]+?)\s+验证结果/)?.[1]?.trim();
    if(!proof||!test)continue;
    unique.set(c.ref+"/"+c.loc,'<div><strong>'+esc(c.loc)+'</strong><p>要交的证明</p>'+lines(proof)+'<p>验收标准</p>'+lines(test)+'</div>');
  }
  return unique.size?'<details class="citations qa-proof"><summary>核对任务卡的证明和验收标准</summary>'+[...unique.values()].join("")+'</details>':"";
}
function qaCopyBody(a){
  const keys=new Set((a.citations||[]).map(c=>c.eid));
  const limit=qaScopeLimit(a);
  const text=String(qaPresentedAnswer(a).answer||"")+(limit?"\n\n"+limit:"");
  const loc=a.model==="本机全文核对"&&a.citations?.length===1?a.citations[0].loc+"\n":"";
  const body=loc&&text.startsWith(loc)?text.slice(loc.length):text;
  return body.replace(/[ \t]*[\[【](S\d+)[\]】]/g,(token,id)=>keys.has(id)?"":token).trim();
}
