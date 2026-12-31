"use strict";

// 内规补录只读本次解析得到的文字和文件名，不向外部模型发送原文。
// 同一类证据中有不同答案时保留候选，不按出现顺序猜一个。
const polFields = [
  ["title","Title","制度名称",160],
  ["issuer","Issuer","责任部门",130],
  ["number","No","文号",120],
  ["version","Version","版本",50],
  ["topic","Topic","业务标签",100],
  ["date","Date","发布日期",10],
  ["effective","Effective","生效日",10],
  ["until","Until","失效日",10],
  ["status","Status","登记状态",0],
];
const polBasis = new Set(["title","version","status","effective","until"]);
const polImported = v => /^导入-[0-9a-f]{8,}$/i.test(v || "");
const polLocalRead = (() => {
  const labels = {
    title:"制度名称|文件名称|规章名称|文件标题|制度标题|标题|名称",
    issuer:"主责部门|责任部门|主管部门|归口(?:管理)?部门|牵头部门|管理部门|制度所有部门|发布部门|印发部门|发文部门|制定部门|发布单位|发文单位|部门",
    number:"发文字号|文件编号|制度编号|发文编号|文号",
    version:"制度版本|文件版本|版本号|版本|版次",
    topic:"业务标签|业务领域|业务类别|适用业务|所属业务|主题词|关键词",
    date:"(?:发布|发文|公布|颁布|印发)(?:日期|时间|日)",
    effective:"(?:生效|施行|执行|实施|启用)(?:日期|时间|日)",
    until:"(?:失效|废止|终止)(?:日期|时间|日)",
    status:"效力状态|有效状态|制度状态|文件状态|版本状态|登记状态",
  };
  const label = Object.values(labels).join("|");
  const field = new RegExp("^("+label+")(?:\\s*[:：|｜]\\s*|\\s+|$)(.*)$");
  const pair = new RegExp("(^|[\\s,，、;；。:：])("+label+")\\s*[:：]","g");
  const dateRE = /(?<!\d)([\d零〇○一二三四五六七八九]{4})[年.\/-]([\d零〇一二三四五六七八九十]{1,3})[月.\/-]([\d零〇一二三四五六七八九十]{1,3})(?!\d)[日号]?/g;
  const issued = "(?:发布|公布|颁布|印发|颁发|下发)";
  const own = /本(?:办法|制度|细则|规程|规定|指引|规则|标准|通知|文件|规范|指令|方案|手册|版|次修订)/;
  const publishedBy = new RegExp("^"+own.source+"(?:由|经)");
  const historical = /(?:^|[，,。；;])(?:原|旧|此前|前版|上版|历次)|原(?:制度|文件|办法|版本|规定)|修订前|被替代|历史版本|参照|根据|依据|引用|依照|另见|详见|按照|例[：:]|示例|附件[一二三\d]+[：:]/;
  const conditional = /拟自|拟于|拟定|预计|计划于|暂定|如经|如果|若经|尚待|另行通知|未生效|待批准|以.{0,18}为准/;
  const suffix = /(?:办法|细则|规定|规程|规范|制度|守则|指引|指令|规则|流程|章程|标准|政策|手册|预案|方案|条例|通知|意见|指南|准则|要求|办法汇编)$/;
  const versionRE = /(?:^|[（(\s_【-])((?:[vV]\s*\d+(?:\.\d+){0,4}|第[一二三四五六七八九十\d]+版|\d{4}年(?:\d{1,2}月)?(?:修订版?|修正版?|版)|\d+(?:\.\d+){1,3}版))(?=$|[)）】\s_-])/;
  const unit = "[\\u3400-\\u9fffA-Za-z0-9]{1,25}?(?:中心|委员会|办公室|事业部|部门|分行|总部|部|处|局|室)";
  const units = unit+"(?:(?:与|、|及|和|会同)"+unit+"){0,3}";
  const publisher = new RegExp("^(?:由)?("+units+")(?:于.{5,15}?[日号\\d])?(?:共同|联合|正式)?"+issued+"(?:$|施行|实施|执行)");
  const responsible = new RegExp("(?:由|归口于)("+units+")(?:牵头|统一|共同|归口|负责|承担){1,2}(?:管理|解释|修订|起草|组织|维护|制定)");
  const normalize = s => s.replace(/[０-９／．－Ｖｖ]/g,x=>String.fromCharCode(x.charCodeAt(0)-65248))
    .replace(/[\u200b\ufeff]/g,"").replace(/\*\*|__|^#{1,6}\s*/g,"").replace(/\s+/g," ").trim();
  const short = s => s.replace(/\s+/g,"");
  const toNumber = s => {
    const parts = s.replace(/[零〇○一二三四五六七八九]/g,c=>String(Math.max(0,"零一二三四五六七八九".indexOf(c)))).split("十");
    return parts.length===1 ? +parts[0] : parts.length===2 ? (+parts[0]||1)*10 + +parts[1] : NaN;
  };
  function calendar(match) {
    const [y,m,d] = match.slice(1,4).map(toNumber);
    const t = new Date(Date.UTC(y,m-1,d));
    return y >= 1000 && t.getUTCFullYear()===y && t.getUTCMonth()+1===m && t.getUTCDate()===d
      ? t.toISOString().slice(0,10) : "";
  }
  const keyFor = name => Object.keys(labels).find(k=>new RegExp("^(?:"+labels[k]+")$").test(name));
  const asTitle = v => v.replace(/^《([^》]+)》$/,"$1").trim();
  const numberRE = /(?:^|[\s:：])([\u3400-\u9fffA-Za-z]{1,20}\s*[〔【\[(（]\s*\d{4}\s*[〕】\])）]\s*(?:第\s*)?\d{1,6}\s*号)(?:$|[，,。；;\s])/;
  const max = Object.fromEntries(polFields.map(([k,,,n])=>[k,n]));
  return function extract(p) {
    const rows = p.text.split(/[\r\n]+/).map(normalize).filter(Boolean);
    const found = {}, fields = {}, conflicts = {};
    let relative = "", currentClaim = "";
    function put(key, value, evidence, rank=2, origin="原文") {
      const val = (value||"").trim().replace(/[。；;，,]+$/,"");
      if (!val || val.length > (max[key]||20) || /^(?:待定|待补充?|暂无|不详|待核实|无|未注明|未标注|未知|待填写|另行通知|无固定期限|长期有效|[—_./-]+|N\/A)$/i.test(val)) return;
      const list = found[key] ||= new Map();
      const id = short(val).toLowerCase();
      if (!list.has(id) || list.get(id).rank < rank) {
        list.set(id, {value:val, evidence:evidence.slice(0,180), origin, rank});
      }
    }
    function stateOf(value, evidence, explicit=false) {
      if (/征求意见稿|草案(?:$|[)）】])|讨论稿|送审稿|待审稿|未定稿|审议稿/.test(value))
        put("status","草案",evidence);
      else if ((explicit && /^(?:已)?(?:废止|失效)$/.test(value)) || /^本(?:办法|制度|文件|版|规程|细则)已(?:废止|失效)$/.test(value))
        put("status","已失效",evidence);
      else if ((explicit && /^(?:有效|现行|现行有效)$/.test(value)) || /^(?:本版|全行|本制度)?现行有效$/.test(value))
        currentClaim=evidence;
    }
    function dates(value,evidence,kind="") {
      const s = short(value);
      if (conditional.test(s) || historical.test(s)) return;
      const starts = /(?:自|从)(?:本通知|本文件)?(?:正式)?(?:发布|印发|公布|颁布|发文)(?:之日|当日|日)(?:起)?(?:正式)?(?:生效|施行|执行|实施)/;
      if (starts.test(s) || (kind==="effective" && /^(?:自)?(?:印发|发布|公布|发文)(?:之日|当日|日)(?:起)?$/.test(s))) relative=evidence;
      for (const hit of s.matchAll(dateRE)) {
        const value=calendar(hit);
        if (!value) continue;
        const before=s.slice(0,hit.index), after=s.slice(hit.index+hit[0].length);
        const dateKind = kind && !before ? kind :
          /^(?:起|开始|正式|正式开始){0,2}(?:生效|施行|实施|执行|启用)(?!日|时间)/.test(after) ||
          /(?:生效|施行|实施|执行)(?:日期|时间|日)?[为:：]?自?$/.test(before) ? "effective" :
          /^(?:起|正式){0,2}(?:失效|废止)/.test(after) || /(?:失效|废止)(?:日期|时间|日)[为:：]?$/.test(before) ? "until" :
          /^(?:联合|正式|共同)?(?:发布|印发|公布|颁布|下发|颁发)/.test(after) ||
          /(?:发布|公布|颁布|发文|印发)(?:时间|日期|日)?(?:为|于|:|：)$/.test(before) ? "date" : "";
        if (dateKind) put(dateKind,value,evidence);
      }
    }
    function tagged(k,v,proof,name) {
      const s = v.split(/[。；;|｜]/)[0].trim().replace(/[，,]$/,"");
      if (["date","effective","until"].includes(k)) return dates(s,proof,k);
      if (k==="status") return stateOf(s,proof,true);
      if (k==="title") return put(k,asTitle(s),proof,4);
      if (k==="issuer" && /应当|负责|不得|必须|报送/.test(s)) return;
      if (k==="issuer") return put(k,s,proof,/发文|发布|印发/.test(name) ? 3 : 4);
      put(k,s,proof,4);
    }
    let header=true, awaiting="";
    for (const [index,row] of rows.entries()) {
      if (index>=18 || /^第.{1,7}[章条节]/.test(row)) header=false;
      const pieces=row.replace(/[|｜]\s*/g,":").replace(/^:|:$/g,"")
        .replace(pair,"$1\n$2：").split("\n");
      // Word 表格经解析后，字段名和值也可能各占一行。
      if (awaiting && !field.test(row) && !/^第.{1,7}[章条节]/.test(row) && row.length<=160) {
        tagged(keyFor(awaiting),row,awaiting+"　"+row,awaiting);
      }
      awaiting="";
      for (const piece of pieces) {
        const hit=piece.trim().match(field);
        if (!hit) continue;
        if (!hit[2] && header) awaiting=hit[1];
        else if (hit[2]) tagged(keyFor(hit[1]),hit[2],row,hit[1]);
      }
      if (header && row.length<=180 && !historical.test(row)) {
        const title = asTitle(row.replace(/^附件\s*[一二三\d]*[：: ]+/,"")
          .replace(/[（(【]([^（(【]{1,30})[）)】]$/,(all,v)=>versionRE.test(v) ? "" : all)
          .replace(/\s+[vV]\d+(?:\.\d+)*$/,"").trim());
        if (!field.test(row) && !/[，。；:：]/.test(title) && !/^(?:根据|参见|适用|执行|关于修订《)/.test(title)
            && (suffix.test(title.replace(/[（(](?:试行|暂行|征求意见稿|草案|送审稿)[）)]$/,"")) || /^《[^》]+》$/.test(row)))
          put("title",title,row,/^附件/.test(row) ? 2 : index < 4 ? 3 : 2);
        else if (index===0 && row.length>=3 && row.length<=62 &&
            !/[，,。；:：！!？?〔〕\d年月日]/.test(row) && !/应当|必须|不得|负责|发布|印发|生效|版本|部门|银行$|公司$|内部资料|机密|严禁/.test(row))
          put("title",asTitle(row),row,1,"正文首行");
        const version=row.match(versionRE);
        if (version && !/历史|上一版|旧版|原版|参见|[。；]/.test(row)) put("version",version[1],row);
        const n=row.match(numberRE);
        if (n && !/《|废止|替代|参见|转发/.test(row)) put("number",short(n[1]),row);
        if (index<4 && !row.includes("《原") && !/[，；。]/.test(row)) stateOf(row,row);
      }
      for (const sentence of row.split(/[。；;！？]/)) {
        const s=short(sentence).replace(/^第[\d一二三四五六七八九十百零]+条/,"").replace(/^[（(](.+)[）)]$/,"$1");
        if (!s) continue;
        const clauses=s.split(/[，,]/);
        let linked=false, reference=false;
        for (const clause of clauses) {
          // 同一句常同时包含本版施行和旧版废止。只让明确的本版主语恢复取值。
          if (own.test(clause)) reference=false;
          if (historical.test(clause) || conditional.test(clause) || /《[^》]+》/.test(clause) ||
              /(?:合同|协议|业务|产品|条款|本条|第.{1,6}条|订单|通知书)(?:于|自|将于|有效期|生效|发布|失效)/.test(clause)) {
            reference=true;
            linked=false;
          }
          if (reference) continue;
          const manager=clause.match(responsible);
          if (manager && (own.test(s) || /^由/.test(s))) put("issuer",manager[1],sentence,1,"解释或管理部门");
          const publisherMatch=clause.replace(publishedBy,"").match(publisher);
          if (publisherMatch) put("issuer",publisherMatch[1],sentence,2,"发文部门");
          const subject = own.test(clause) || publisherMatch || /^(?:自|从|于|即日|[\d零〇二]{4}[年.\/-])/.test(clause);
          if (subject || linked || (header && /^(?:发布|印发|失效|生效|实施|施行|废止)(?!部门|日期|时间|日)/.test(clause))) {
            dates(clause,sentence);
            linked = true;
          }
          if (header || own.test(clause)) stateOf(clause,sentence);
        }
      }
    }
    if (p.kind!=="文本" && p.filename) {
      const stem=normalize(p.filename.replace(/\.[^.]+$/,""));
      const version=stem.match(versionRE);
      if (version) put("version",version[1],p.filename,1,"文件名");
      if (!found.title) put("title",stem,p.filename,1,"文件名");
    }
    function decide(k) {
      if (!found[k]) return;
      const choices=[...found[k].values()];
      const best=Math.max(...choices.map(v=>v.rank));
      const group=choices.filter(v=>v.rank===best);
      if (group.length===1) fields[k]=group[0];
      else conflicts[k]=group.slice(0,4);
    }
    decide("date");
    if (relative && fields.date) put("effective",fields.date.value,relative,2,"按发布日");
    for (const [key] of polFields) if (key!=="date") decide(key);
    if (fields.effective && fields.until && fields.until.value <= fields.effective.value) {
      for (const k of ["effective","until"]) {
        conflicts[k]=[fields[k]];
        delete fields[k];
      }
    }
    if (currentClaim && fields.status) {
      conflicts.status=[fields.status,{value:"现行",evidence:currentClaim}];
      delete fields.status;
    }
    if (conflicts.effective || conflicts.until || conflicts.date) currentClaim="";
    if (fields.title && !found.topic && fields.title.origin==="原文") {
      const subject=fields.title.value.replace(/[（(][^）)]{1,24}[）)]$/,"").replace(suffix,"").replace(/管理$/,"");
      if (subject.length>=3 && subject.length<=32 && !/^(?:关于|印发|转发)/.test(subject)) {
        put("topic",subject,fields.title.evidence,1,"取自标题");
        decide("topic");
      }
    }
    return {fields,conflicts,currentClaim};
  };
})();


// 已保存的值优先。已主动清空的字段不在下次打开时擅自填回。
function polDraft(p, index, edit=false) {
  const {fields, conflicts, currentClaim} = polLocalRead(p);
  const saved = edit ? p : {};
  const manual = new Set(saved.manualFields || []);
  const items = polFields.map(([key,suffix,label,size])=>{
    const id = "up"+suffix+index;
    const locked = !!saved.verification && polBasis.has(key);
    const placeholder = key==="version" && polImported(saved.version) ||
      key==="title" && /^未命名制度 · [a-f0-9]{8,}$/i.test(saved.title || "");
    const existing = !placeholder && saved[key] || "";
    const suggestion = fields[key];
    const read = !existing && !manual.has(key) && !locked ? suggestion : null;
    const value = existing || read?.value || (key==="status" ? "待核实" : "");
    const origin = read?.origin || (existing ? "已登记" : "");
    const conflict = (!existing || (key==="status" && existing==="待核实")) && !locked && conflicts[key];
    return {key, id, label, size, value, origin, conflict, locked, existing, suggestion,
      optional:!locked && (!value || !!conflict)};
  });
  return {p, index, edit, items, currentClaim, saved};
}

function polInput(row) {
  const {key,id,label,value,size,origin,conflict,locked,existing,suggestion}=row;
  const mode = size===10 ? "date" : "text";
  const hint = key==="version" ? "可留空，显示为导入版本" :
    key==="title" ? "可留空，暂用未命名制度" : "可留空";
  const labelText = conflict ? "请核对" : locked ? "已核实" : origin;
  const control = key==="status" ?
    `<select id="${id}" ${locked ? "disabled" : ""}>${options([["待核实","待核实 · 匹配时判断"],"现行","草案","已失效"],value)}</select>` :
    `<input id="${id}" type="${mode}" value="${esc(value)}" placeholder="${hint}" maxlength="${size}" ${locked ? "readonly" : ""}>`;
  const choices = conflict || (!locked && existing && suggestion && suggestion.value!==value &&
    !["文件名","正文首行","取自标题"].includes(suggestion.origin) ? [suggestion] : []);
  const optionsHTML = choices.length ? `<div class="pfill-choices">${conflict ? (choices.length===1 ? "日期前后不一致" : "发现不同写法") : "原文另有"}
    ${choices.map(c=>`<button type="button" data-pfill-use="${id}" title="${esc(c.evidence)}" data-value="${esc(c.value)}">${esc(c.value)}</button>`).join("")}</div>` : "";
  const trace = suggestion && value===suggestion.value && suggestion.evidence!==value
    ? `<details class="pfill-proof"><summary>识别依据</summary>${esc(suggestion.evidence)}</details>` : "";
  return `<div class="pfill-item${key==="title" ? " pfill-name" : ""}">
    <label class="field"><span>${esc(label)}${labelText ? `<small class="${conflict?"uncertain":""}">${esc(labelText)}</small>` : ""}</span>
    ${control}</label>${optionsHTML}${trace}</div>`;
}

function polForm(draft, count) {
  const {index,p,items,edit,currentClaim}=draft;
  const pending=items.filter(r=>r.optional);
  const filled=items.filter(r=>!r.optional);
  const newly=items.filter(r=>r.origin && r.origin!=="已登记").length;
  const name=items.find(r=>r.key==="title").value || "未命名制度";
  const highlights=items.filter(r=>["issuer","number","effective"].includes(r.key) && r.value)
    .map(r=>(r.key==="effective"?"生效 ":"")+r.value);
  const warning=items.some(r=>r.conflict);
  const headline=edit ? (newly ? `可补入 ${newly} 项` : "已登记") : `已填 ${newly} 项`;
  const sub=highlights.length ? highlights.join(" · ") : p.filename;
  return `<details class="pfill-doc" id="pfill-doc-${index}" ${!index ? "open" : ""}>
    <summary><span class="pfill-icon">${count>1 ? String(index+1).padStart(2,"0") : icon("book",18)}</span>
      <span class="pfill-summary"><strong>${esc(name)}</strong><small>${esc(sub)}</small></span>
      <span class="pfill-count${warning || p.warnings?.length ? " uncertain" : ""}">${esc(headline)}${warning ? " · 有冲突" : p.warnings?.length ? " · 有提示" : ""}</span>
      ${icon("chevron",16)}</summary>
    <div class="pfill-body">
      ${(p.warnings||[]).map(x=>block(x,"warn")).join("")}
      ${pending.length ? `<div class="pfill-caption">可选补充<span>${pending.length} 项</span></div>
        <div class="pfill-grid">${pending.map(polInput).join("")}</div>` : ""}
      <details class="pfill-filled" ${edit || !pending.length ? "open":""}><summary>${edit ? "登记信息" : "已填信息与登记状态"}<span>查看及修改</span></summary>
        <div class="pfill-grid">${filled.map(polInput).join("")}</div>
        ${currentClaim && items.some(r=>r.key==="status" && r.value==="待核实") ?
          `<p class="pfill-hint">原文标有“现行有效”。匹配时会按评估日核实效力。</p>` : ""}
        ${p.verification ? `<p class="pfill-hint">版本已经核实。如需变更版本依据，请通过版本管理另行登记。</p>` : ""}
      </details>
      <details class="pfill-text"><summary>原文预览<span>${esc(p.filename)} · ${p.count} 段</span></summary>
        <div class="scrolltext">${lines(p.text)}</div></details>
    </div></details>`;
}

function polShowDrafts(drafts, project="", matchHTML="") {
  const edit=drafts[0].edit;
  const missing=drafts.some(d=>d.items.some(r=>r.optional));
  const hint=edit ? "已保留原登记值。补全空白项后可直接保存，原件不变。" :
    "识别在工作区内完成。缺失项可留空，入库后仍可在制度清单中补充。";
  const lastTitle=edit ? "保存修改" : missing ? "跳过补充，直接入库" : "直接入库";
  const header=edit ? "补充制度信息" : "补充制度信息"+(drafts.length>1 ? " · "+drafts.length+" 份":"");
  modal(header,
    `<div class="pfill-intro">${icon("tick",16)}<span>${hint}${project ? " 关联项目为"+esc(project)+"。" : ""}</span></div>
    <div class="pfill-stack">${drafts.map(d=>polForm(d,drafts.length)).join("")}</div>
    ${matchHTML ? `<div class="pfill-match">${matchHTML}</div>` : ""}
    <p id="pfill-rematch" class="pfill-hint" hidden>版本依据有变动。原批次会保留在历史匹配中，请重新匹配后查看最新结果。</p>`,
    button("close","取消","","light")+
    button(edit ? "pol-save-info" : "save-files",lastTitle,"tick","primary",edit ? drafts[0].p.id : ""),"wide pfill-dialog");
  const stack=dlg.querySelector(".pfill-stack");
  const save=dlg.querySelector(".dfoot .primary");
  function update() {
    const changed=drafts.some(d=>d.items.some(r=>text(r.id)!==r.value));
    const run=$("pm-auto-import")?.checked;
    if ($("pfill-period")) $("pfill-period").hidden=!run;
    const title=edit ? lastTitle : run ? "入库并开始匹配" : changed ? "保存并入库" : lastTitle;
    save.innerHTML=icon("tick")+esc(title);
    if (edit) {
      const d=drafts[0];
      const diff=d.items.filter(r=>!r.locked && text(r.id)!==r.existing && !(r.key==="status" && !r.existing));
      save.disabled=!diff.length;
      $("pfill-rematch").hidden=!(polRows().find(p=>p.id===d.p.id)?.batches?.length && diff.some(r=>polBasis.has(r.key)));
    }
  }
  stack.addEventListener("click",ev=>{
    const use=ev.target.closest("[data-pfill-use]");
    if (!use) return;
    const input=$(use.dataset.pfillUse);
    input.value=use.dataset.value;
    input.dispatchEvent(new Event("input",{bubbles:true}));
    (input.closest(".field")?.querySelector(".ri-choice") || input).focus();
  });
  stack.addEventListener("input",ev=>{
    const row=ev.target.closest(".pfill-item");
    const item=drafts.flatMap(d=>d.items).find(r=>r.id===ev.target.id);
    if (item && row) {
      const tag=row.querySelector(".field small");
      if (tag) tag.textContent=text(item.id)!==item.value ? "已修改" : item.conflict ? "请核对" : item.locked ? "已核实" : item.origin;
      const evidence=row.querySelector(".pfill-proof");
      if (evidence) evidence.hidden=text(item.id)!==item.value;
    }
    update();
  });
  if ($("pm-auto-import")) $("pm-auto-import").onchange=update;
  update();
}

function polCollect(draft) {
  const {items,index,edit}=draft;
  function invalid(row, msg) {
    const el=$(row.id);
    for (let node=el.parentElement; node && node!==dlg; node=node.parentElement)
      if (node.tagName==="DETAILS") node.open=true;
    el.focus();
    throw Error((edit ? "" : "第 "+(index+1)+" 份制度，")+msg);
  }
  const values={},manualFields=[];
  for (const row of items) {
    if (row.locked) continue;
    const value=text(row.id);
    if (!$(row.id).validity.valid) invalid(row,"请核对"+row.label+"。");
    if (value!==row.value) manualFields.push(row.key);
    if (!edit || value!==row.existing) values[row.key]=value;
  }
  const start=text("upEffective"+index), end=text("upUntil"+index);
  if (start && end && end<=start) invalid(items.find(r=>r.key==="until"),"失效日应晚于生效日。");
  if (edit) {
    for (const k of ["title","version"]) if (values[k]==="") invalid(items.find(r=>r.key===k),"请保留原有的"+(k==="title"?"名称":"版本")+"，或填写新的值。");
    return values;
  }
  return {...values,manualFields};
}

function polPreview(u, catalogs) {
  const drafts = u.items.map(({p},i)=>polDraft(p,i));
  u.policyDrafts=drafts;
  const matchHTML = !u.matchScope ? "" :
    check("pm-auto-import","保存后自动匹配并生成内化任务。将本批制度、版本依据、"+catalogs.length+" 份外规的条款目录、相关原文和差异"+
      (state.trendEnabled?"，以及候选模拟处罚事实、去标识案例和统计摘要":"")+"发送给 "+state.model.model+"，可能计费。任务只写入当前工作区。")+
    (state.trendEnabled?'<div id="pfill-period" hidden>'+trCoverage(state.today)+'</div>':"");
  polShowDrafts(drafts,projectBy(u.project)?.title || "",matchHTML);
}

let polEditDraft = null;
async function polSupplement(id) {
  const p=await api("material",{id});
  requireValue(p.module==="internal" && !p.sample,"请选择可编辑的内部制度。");
  polEditDraft=polDraft(p,0,true);
  polShowDrafts([polEditDraft]);
}
async function polSaveInfo(id) {
  const draft=polEditDraft;
  requireValue(draft?.p.id===id,"制度已变化，请重新打开。");
  const fields=polCollect(draft);
  if (!Object.keys(fields).length) return finishModal();
  await api("update-policy",{id,rev:draft.p.metaRev||0,fields});
  const changed=!$("pfill-rematch").hidden;
  await refreshed(changed ? "已保存。请重新匹配，历史批次已保留。" : "制度信息已保存，原件未变。");
}
