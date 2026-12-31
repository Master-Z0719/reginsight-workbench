"use strict";

// Screenshots stay in this dialog. The document parser receives reviewed plain text.
function tiClipboard(e) {
  const pick=$("pickfiles");
  if(!pick || !uploadState?.proofDraft || !dlg.open || working) return;
  const images=[...(e.clipboardData?.files||[])].filter(f=>/^image\/(png|jpeg)$/i.test(f.type));
  if(!images.length) return;
  e.preventDefault();
  const transferred=new DataTransfer();
  const added=[...pick.files,...images];
  if(added.length>12 || added.reduce((n,f)=>n+f.size,0)>8*1024*1024)
    return errorMessage(Error("粘贴后超出上限。每批最多 12 份，共 8 MB。"));
  for(const file of added)transferred.items.add(file);
  pick.files=transferred.files;
  pick.dispatchEvent(new Event("change",{bubbles:true}));
}
function tiTrackFiles() {
  const pick=$("pickfiles");
  if(!pick)return;
  pick.onchange=()=>{
    const feedback=$("ti-file-count");
    if(!feedback)return;
    const files=[...pick.files];
    feedback.textContent=files.length?`已选 ${files.length} 份 · ${files.map(f=>f.name).join("、")}`:"";
    if($("alert"))$("alert").hidden=true;
  };
  pick.onchange();
}
async function tiReadImage(u,file,n){
  const cache=u.proofDraft.images??=new WeakMap();
  let image=cache.get(file);
  if(!image){
    const data=await encodeFile(file);
    const format=data.startsWith("iVBOR")?"png":data.startsWith("/9j/")?"jpeg":"";
    requireValue(format,"无法识别 "+file.name+"，请重新保存成 PNG 或 JPG。");
    image={name:file.name,src:"data:image/"+format+";base64,"+data,text:""};
    // Keep screenshots in the client. Only send the reviewed transcription.
    if(typeof window!=="undefined" && typeof window.riReadImage==="function"){
      try{ image.text=await window.riReadImage(file); }catch{ image.text=""; }
    }
    if(!image.text) image.warning="请对照原图输入或粘贴文字，核对后再提交。";
    cache.set(file,image);
  }
  const title=image.title||file.name.replace(/\.[^.]+$/,"");
  const automatic=/^(?:image|screenshot|(?:codex-)?clipboard)(?:[-_ .][a-f0-9-_ .]+)?$/i.test(title);
  const task=projectBy(u.project)?.work.find(x=>x.id===u.taskId);
  return {image,title:automatic?((task?.code||"整改")+" 截图记录 "+(n+1)):title};
}
function tiImageEditor(image,i){
  return `<div class="ti-ocr">
    <div class="ti-original"><div class="headrow"><b>原图</b>
     <button type="button" class="btn link mini" data-do="ti-zoom" data-id="${i}" aria-pressed="false">查看原尺寸</button></div>
     <div tabindex="0" role="region" aria-label="第 ${i+1} 张截图" id="ti-img${i}"><img alt="${esc(image.name)}" src="${image.src}"></div></div>
    <div>${image.warning?block(image.warning,"warn"):""}
      ${area("ti-ocr"+i,image.warning?"手动转写":"识别文字 · 可修改",image.text,"对照原图填入文字，注意金额、日期、参数和符号。",8,120000)}
      <label class="ti-proof-option"><input type="checkbox" id="ti-confirm${i}" ${image.checked?"checked":""}>已对照原图核实以上文字</label>
    </div></div>`;
}
function tiProofCarry(u,t) {
  const docs=taskProofs(t), latest=tiLatestProofs(t,docs);
  u.prior=docs;
  if(!docs.length)return "";
  return `<details class="ti-carry" ${docs.length<=3?"open":""}>
    <summary>沿用已有证明 <span id="ti-carry-count">本次共 ${u.items.length} 份</span></summary>
    <p>原证明保留在历史中。勾选后可与新材料一起验证，合计最多 12 份。</p>
    ${docs.map((d,i)=>`<label class="ti-proof-option"><input type="checkbox" id="ti-old${i}" ${u.proofDraft?.carry?.has(d.id)?"checked":""}>
      <span>${esc(d.title)} <small>${esc([d.version,fmt(d.created),latest.includes(d)?"上次送验":""].filter(Boolean).join(" · "))}</small></span></label>`).join("")}
  </details>`;
}
function tiProofInputs(u){
  const reminder=$("ti-image-reminder");
  const updateImages=()=>{
    if(!reminder)return;
    const n=u.items.filter((item,i)=>item.image&&(!$("ti-confirm"+i)?.checked||!text("ti-ocr"+i))).length;
    reminder.textContent=n?"还有 "+n+" 张待核对":"已核对全部截图";
    reminder.hidden=!n;
    for(const b of dlg.querySelectorAll('[data-do="save-files"],[data-do="ti-local-save"]'))b.disabled=!!n;
  };
  u.items.forEach(({image},i)=>{
    if(!image)return;
    const input=$("ti-ocr"+i), checked=$("ti-confirm"+i);
    if(!input || !checked)return;
    checked.disabled=!input.value.trim();
    input.oninput=()=>{image.text=input.value;image.checked=checked.checked=false;checked.disabled=!image.text.trim();updateImages()};
    checked.onchange=()=>{image.checked=checked.checked;updateImages()};
    $("upTitle"+i).oninput=e=>{image.title=e.target.value};
  });
  updateImages();
  const count=$("ti-carry-count");
  if(!count)return;
  const update=()=>{
    const selected=u.prior.filter((d,i)=>$("ti-old"+i)?.checked);
    u.proofDraft.carry=new Set(selected.map(d=>d.id));
    const n=u.items.length+selected.length;
    count.textContent=`本次共 ${n} 份 · 沿用 ${selected.length} 份`;
    u.prior.forEach((d,i)=>{const node=$("ti-old"+i);if(node)node.disabled=!node.checked&&n>=12});
  };
  u.prior.forEach((d,i)=>{$("ti-old"+i).onchange=update});
  update();
}
async function tiReviewImages(u){
  for(const [i,item] of u.items.entries()){
    if(!item.image)continue;
    const value=text("ti-ocr"+i);
    if(!value || !$("ti-confirm"+i)?.checked){
      $(value?"ti-confirm"+i:"ti-ocr"+i)?.focus();
      throw Error("请对照第 "+(i+1)+" 份截图"+(value?"核实文字并勾选确认。":"补充实际文字。"));
    }
    requireValue(!value.includes("【待填写】"),"请补全截图中的实际内容。");
    item.raw={text:value};
    item.p=await api("parse",item.raw);
  }
}

function tiResolutionFields(reason=""){
  return `<div class="ti-sign">${field("ti-reviewer","核对人或部门","","填写实际核对方",60)}
    ${area("ti-reason","核对依据与安排",reason,"请说明核对的条款、分工或后续安排",2,400)}</div>`;
}
function tiResolutionNotes(t){
  const history=t.resolutionLog||[];
  if(!history.length)return "";
  return `<details class="ti-decisions"><summary>核对历史 · ${history.length} 条</summary>
    ${[...history].reverse().map(d=>`<section><b>${esc(d.label+(d.targetCode?" → "+d.targetCode:"")+(d.previous?" · "+d.previous:""))}</b>
    <small>${esc([d.reviewer,fmt(d.at)].filter(Boolean).join(" · "))}</small>
    ${d.reason?lines(d.reason):""}</section>`).join("")}</details>`;
}
function tiResolutionLinks(t){
  const p=project(), d=t.resolution, closed=tiKind(t)==="closed";
  const target=closed && d?.target && p.work.find(v=>v.id===d.target);
  const old=p.work.filter(v=>tiKind(v)==="closed"&&v.resolution?.target===t.id);
  if(!d&&!old.length)return "";
  return `<div class="ti-links">${d?`<div>${!closed?badge(t.taskReview?.stale?"结论需复核":d.label):""}
    <span>${esc(d.reviewer)} · ${esc(d.reason)}</span>
    ${target?`<a class="textlink" href="${taskHref(p,target)}">前往 ${esc(target.code)} ↗</a>`:""}
    ${button("ti-undo","撤销核对","","link mini",t.id)}</div>`:""}
    ${old.length?`<div>已归入 ${old.length} 项历史任务　${old.map(v=>`<a class="textlink" href="${taskHref(p,v)}">${esc(v.code)} ↗</a>`).join("　")}</div>`:""}</div>`;
}
function tiAllowed(p,t){
  const ids=t.taskReview?.targets||[];
  return p.work.filter(x=>x.id!==t.id && x.source && !x.taskReview && ids.includes(x.id));
}
function tiReviewEditor(id){
  const p=project(),t=p?.work.find(x=>x.id===id&&x.taskReview);
  requireValue(t&&tiKind(t)!=="closed"&&t.verification?.verdict!=="通过","任务信息已变更，请刷新后再核对。");
  const targets=tiAllowed(p,t);
  const choices=[["","请选择核对结论"],...(targets.length?[["merge","归并到当前任务"]]:[]),
    ["resume","继续独立办理"],["defer","暂缓，待补依据"],["archive","仅归档旧任务"]];
  const proposed=targets.find(x=>x.id===t.taskReview.suggestion);
  modal("核对 "+t.code+" 的依据与分工",
    `<strong>${esc(tiTitle(t))}</strong>
     ${block(t.taskReview.message)}
     <details><summary>原始依据和进展</summary>
       ${taskFacts([["原外规要求",t.source.requirement],["原内规现状",tiSourceText(t.source.current).description],["已记录的进展",t.note]])}</details>
     ${select("ti-decision","核对结论",choices,proposed?"merge":"")}
     <div id="ti-forward" ${proposed?"":"hidden"}>
      ${select("ti-target","由哪项当前任务跟进",[["","选择同一依据的当前任务"],...targets.map(x=>[x.id,x.code+" "+tiTitle(x)])],proposed?.id||"")}
      <div id="ti-comparison"></div>
     </div>
     <div id="ti-effect" class="note"></div>
     ${tiResolutionFields()}
     ${note("保留原进展、证明和核对历史。归并或归档后可撤销，均不算通过验收。")}`,
    button("close","取消","","light")+button("ti-save-review","确认保存结论","tick","primary",id),"wide");
  const decision=$("ti-decision"), target=$("ti-target");
  decision.dataset.rev=p.rev;
  const validate=()=>{
    const submit=dlg.querySelector('[data-do="ti-save-review"]');
    if(submit)submit.disabled=!decision.value||!text("ti-reviewer")||!text("ti-reason")||
      (decision.value==="merge"&&!targets.some(t=>t.id===target.value));
  };
  const draw=()=>{
    if(!$("ti-forward"))return;
    const kind=decision.value, next=targets.find(t=>t.id===target.value);
    $("ti-forward").hidden=kind!=="merge";
    $("ti-comparison").innerHTML=next?tiPair(t,next):"";
    validate();
    $("ti-effect").textContent=({
      merge: "后续在接手任务办理。旧任务移入「已处理」，不覆盖接手任务的进度或证明。",
      resume: "本任务回到「当前任务」，可单独分工和验证。",
      defer: "保留在「待核对」，记录需要补充的依据。",
      archive: "本任务移入「已处理」，不再显示到期提醒。"
    })[kind]||(targets.length?"只列出本项目中同一依据的当前任务。":"没有找到同一依据的当前任务，本次不能归并。");
  };
  decision.onchange=draw;
  if($("ti-reviewer"))$("ti-reviewer").oninput=$("ti-reason").oninput=validate;
  if(target)target.onchange=draw;
  draw();
}
function tiPair(t,next) {
  const task=(x,label)=>`<div><small>${label} · ${esc(x.code)} · ${esc(tiBatchLabel(x))}</small>
    <b>${esc(tiTitle(x))}</b><span>${esc([x.dimension,x.owner,x.due].filter(Boolean).join(" · "))}</span></div>`;
  return `<div class="ti-pair">${task(t,"原任务")}${icon("next",16)}${task(next,"接手任务")}</div>
     <details><summary>核对条款与整改行动</summary>
       ${taskFacts([["原外规要求",t.source.requirement],["本次要求",next.source.requirement],
         ["原整改行动",t.next||t.source.advice],["本次行动",next.next||next.source.advice]])}</details>`;
}
function tiMergeEditor(ids){
  const [pid,...taskIds]=ids.split(",");
  const p=projectBy(pid);
  const pairs=taskIds.map(id=>{
    const t=p?.work.find(x=>x.id===id);
    const next=t&&tiAllowed(p,t).find(x=>x.id===t.taskReview.suggestion);
    requireValue(next,"归并建议已有变化，请刷新后重试。");
    return {t,next};
  });
  modal("核对归并建议 · "+pairs.length+" 组",
    `<strong>${esc(p.title)}</strong>
      <div class="note">每组的内外规原文依据、责任方和整改维度一致。请核对行动和期限，再选择由新任务接手的记录。</div>
      ${tiResolutionFields("同一依据、责任方和整改维度，后续由所选当前任务跟进。")}
      <label class="ti-proof-option"><input id="ti-all-pairs" type="checkbox"><b>全选本页建议</b><span id="ti-pair-count" role="status"></span></label>
      ${pairs.map(({t,next},i)=>`<section class="ti-pair-box">
        <label class="ti-proof-option"><input type="checkbox" id="ti-pair${i}" data-from="${esc(t.id)}" data-to="${esc(next.id)}"><b>将 ${esc(t.code)} 归并到 ${esc(next.code)}</b></label>
        ${tiPair(t,next)}</section>`).join("")}
      ${note("旧任务移入「已处理」，可逐条撤销。原进展、证明保留，接手任务不变。归并不计为通过验收。")}`,
    button("close","取消","","light")+button("ti-save-pairs","确认归并","","primary",pid,true),"wide ti-merge-dialog");
  const all=$("ti-all-pairs"), submit=dlg.querySelector('[data-do="ti-save-pairs"]');
  all.dataset.rev=p.rev;
  const checks=pairs.map((_,i)=>$("ti-pair"+i));
  const update=()=>{
    const n=checks.filter(x=>x.checked).length;
    all.checked=n===pairs.length;
    all.indeterminate=n>0 && n<pairs.length;
    submit.disabled=!n||!text("ti-reviewer")||!text("ti-reason");
    submit.textContent=n?"确认归并 "+n+" 组":"确认归并";
    $("ti-pair-count").textContent="已选 "+n+" 组";
  };
  all.onchange=()=>{checks.forEach(x=>x.checked=all.checked);update()};
  $("ti-reviewer").oninput=$("ti-reason").oninput=update;
  checks.forEach(x=>x.onchange=update);
  update();
}
function tiUndoEditor(id){
  const p=project(), t=p?.work.find(x=>x.id===id&&x.resolution);
  requireValue(t,"结论已有变化，请刷新后重试。");
  modal("撤销 "+t.code+" 的核对结论",
   `<p>${esc(t.resolution.label)}　${esc(t.resolution.targetCode||"")}</p>
    ${lines(t.resolution.reason)}${note("按最新依据重新判断任务分组。核对历史和已保存的进展、证明均保留。")}`,
    button("close","取消","","light")+button("ti-confirm-undo","确认撤销","","primary",id));
  dlg.querySelector('[data-do="ti-confirm-undo"]').dataset.rev=p.rev;
}
async function tiSaveReview(id,mode="one",btn){
  const batch=mode==="batch", undo=mode==="undo";
  const p=batch?projectBy(id):project();
  requireValue(p,"项目已更新，请刷新。");
  const rev=Number((undo?btn:$(batch?"ti-all-pairs":"ti-decision")).dataset.rev);
  const reviewer=text("ti-reviewer"), reason=text("ti-reason"), decisions=[];
  if(undo)decisions.push({task:id,kind:"undo"});
  else if(batch){
    for(const el of dlg.querySelectorAll(".ti-pair-box input:checked"))
      decisions.push({task:el.dataset.from,target:el.dataset.to,kind:"merge",reviewer,reason});
    requireValue(decisions.length,"请至少选择一组归并建议。");
  }else{
    const t=p.work.find(x=>x.id===id&&x.taskReview);
    requireValue(t&&tiKind(t)!=="closed","任务信息已变更，请刷新后重试。");
    const kind=text("ti-decision");
    requireValue(["merge","resume","archive","defer"].includes(kind),"请选择核对结论。");
    const target=kind==="merge"?text("ti-target"):"";
    requireValue(kind!=="merge"||tiAllowed(p,t).some(x=>x.id===target),"请选择接手的当前任务。");
    decisions.push({task:id,kind,target,reviewer,reason});
  }
  if(!undo)requireValue(reviewer&&reason,"请填写核对人或部门、核对依据与安排。");
  await api("resolve-tasks",{project:p.id,rev,decisions,suggested:batch,confirm:true});
  finishModal();
  await refresh();
  if(batch || activeTask===id)render();
  else route("tasks",p.id,id);
  toast(undo?"已撤销核对结论，分组已更新。":batch?"已归并 "+decisions.length+" 项。可在「已处理」逐条撤销。":"已保存核对结论，任务分组已更新。");
}
function tiSetSection(section){
  const detail=$("ti-detail");
  for(const el of detail.querySelectorAll("[data-ti-pane]"))el.hidden=el.dataset.tiPane!==section;
  for(const el of detail.querySelectorAll('.ti-sections [data-do="ti-section"]'))el.setAttribute("aria-pressed",String(el.dataset.id===section));
}

let tiLayoutFrame=0;
function tiUpdateLayout(){
  if(tiLayoutFrame)return;
  tiLayoutFrame=requestAnimationFrame(()=>{
    tiLayoutFrame=0;
    tiKeepSelection(true);
  });
}
function tiKeepSelection(switched){
  const active=document.querySelector(".ti-list [aria-current]");
  if(!active)return;
  const list=active.parentElement, bounds=list.getBoundingClientRect();
  const horizontal=getComputedStyle(list).gridAutoFlow.startsWith("column");
  if(horizontal)list.style.removeProperty("max-height");
  else {
    const height=Math.max(180,innerHeight-Math.max(18,bounds.top)-22);
    list.style.maxHeight=height+"px";
  }
  const a=active.getBoundingClientRect(),r=list.getBoundingClientRect();
  if(!horizontal&&(!switched||a.top<r.top||a.bottom>r.bottom-2))
    list.scrollTop+=a.top-r.top-Math.max(0,(r.height-a.height)*.27);
  if(horizontal&&(a.left<r.left||a.right>r.right))list.scrollLeft+=a.left-r.left-3;
}
