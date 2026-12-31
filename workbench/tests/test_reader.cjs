"use strict";
// 可选的开发验收。只用 Node 内置测试库，不启动网页，也不加载客户资料。
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const vm = require("node:vm");
const code = readFileSync(join(__dirname, "..", "web", "source-view.js"), "utf8");
function reader() {
  const sandbox = {};
  vm.runInNewContext(code, sandbox, { filename: "source-view.js" });
  return sandbox;
}
test("同一条款的多处引文保留定位，原文只列出不同目录编号", () => {
  const r=reader();
  r.thCode = g => g.code;
  const entries=r.srcCatalog({parts:[{sid:"p",loc:"第二条"}],
    themes:{groups:[{code:"R-001",title:"备案",ids:["a","b"]},{code:"R-006",title:"留存",ids:["c"]}]},
    coverage:[{sid:"p",items:["a","b","c","d"].map(id=>({id,title:"细项",quote:id}))}]});
  assert.equal(entries.length,3);
  assert.equal(r.srcClauses(entries).map(x=>x.title).join("/"), "R-001　备案/R-006　留存");
});
test("排版空格可忽略，否定词和期限仍需逐字相符", () => {
  const r = reader(),
    sentence = r.srcClean("第二条　不得\n少于 5  年。");
  assert.equal(r.srcOffset(sentence, "不得少于5年"), 3);
  assert.equal(r.srcOffset(sentence, "不得少于6年"), -1);
  assert.equal(r.srcUnique(sentence, ""), -1);
});
test("重复引文只有上下文唯一时才定位", () => {
  const r = reader(),
    txt = "甲应当核实。乙应当核实。";
  assert.equal(r.srcOffset(txt, "应当核实"), -1);
  assert.equal(r.srcOffset(txt, "应当核实", "乙应当核实。"), txt.lastIndexOf("应当核实"));
  assert.equal(r.srcOffset(txt + txt, "应当核实", "乙应当核实。"), -1);
  assert.equal(r.srcOffset("核实核实", "核实", "核实核实"), -1);
});
test("交叠原句保留所有可跳转要求，选中项单独着色", () => {
  const r = reader();
  const rows = r.srcBands([
    { id: "甲", from: 0, to: 14 },
    { id: "乙", from: 6, to: 20 },
    { id: "", high: true, from: 6, to: 20 },
  ]);
  const actual = JSON.parse(JSON.stringify(rows));
  assert.deepEqual(
    actual.map((x) => [x.from, x.to, x.ids, x.high]),
    [
      [0, 6, ["甲"], false],
      [6, 14, ["甲", "乙"], true],
      [14, 20, ["乙"], true],
    ],
  );
});
function range(pages, quote) {
  return {
    seek: 0,
    words: new Map(pages.map((v, i) => [i + 1, v])),
    pdf: { numPages: pages.length },
    target: { sid: "段落", loc: "第1页 · 第2段 至 第" + pages.length + "页 · 第3段", quote },
    parts: [{ sid: "段落", text: pages.join(" ") }],
  };
}
function seek(ctx, s) {
  ctx.site = s;
  return vm.runInNewContext("srcActive=site;srcPage=n=>n;srcSeek(site)", ctx);
}
test("跨页段落从真正包含引文的页开始，原句跨页时从前一页读起", async () => {
  const r = reader(),
    pages = ["第三条依照以下程序办理。", "（一）核实身份。", "（二）保留相关原件。"];
  assert.equal(await seek(r, range(pages, "核实身份")), 2);
  assert.equal(await seek(r, range(pages, "保留相关原件")), 3);
  assert.equal(await seek(r, range(pages, "核实身份。（二）")), 2);
  assert.equal(await seek(r, range(pages, "缺少的原句")), 1);
});
test("早期的异步定位请求不能抢回刚切换的页", async () => {
  const r = reader(),
    s = range(["完整", "原文"], "原文");
  const pending = seek(r, s);
  s.seek++;
  assert.equal(await pending, undefined);
});

function dashboard() {
  const host = { addEventListener() {} };
  const box = vm.createContext({
    document: host,
    window: host,
    icon: (name) => name,
    button: (a, label, icon, sty, id) => a + " " + label + " " + id,
    esc: (v) =>
      String(v ?? "")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;"),
    files: () => [],
  });
  for (const filename of ["reading.js", "library.js", "reader.js", "themes.js"])
    vm.runInContext(readFileSync(join(__dirname, "..", "web", filename), "utf8"), box, { filename });
  return (expression) => vm.runInContext(expression, box);
}
function catalog() {
  const run = dashboard();
  run(`
    const nodes={}, $=id=>nodes[id]||null, attr=(a,k)=>a+"="+k;
    const options=rows=>rows.map(([k,v])=>k+" "+esc(v)).join("|");
    for (const id of ["th-list","th-switch","th-article","th-aside","th-search","th-total","th-level"])
      nodes[id]={querySelector:()=>null,querySelectorAll:()=>[],value:"",options:[{value:""}],getBoundingClientRect:()=>({top:60})};
    const motionIn=()=>{}, empty=(icon,title)=>title;
    readingTab="themes";
    riEntries=[
      {id:"a",sid:"A",path:"第一百一十条",task:"留存检查结果",deadline:"15 个工作日",quote:"留存检查结果。"},
      {id:"b",sid:"B",path:"第一百一十一条",task:"修改制度",quote:"修改制度。"},
      {id:"c",sid:"C",path:"第一百一十二条",task:"定期检查",quote:"定期检查。"}];
    readingInfo={profile:{summary:"概览"},reading:{state:"done"},record:"doc",themes:{compact:true,groups:[
      {ids:["a"],title:"保存记录",tags:["留痕"],intent:"便于检查",level:"高"},
      {ids:["b","c"],title:"制度衔接",tags:["流程"],intent:"内控",level:"中",code:"R-028"}]}};
    thMount()`);
  return run;
}
test("目录支持全角条号和中文序号，期限、金额仍按文字查找", () => {
  const run = catalog();
  assert.ok(run('riClauseKey("第１１０条") === riClauseKey("第一百一十条")'));
  assert.ok(run('riClauseKey("第1302条") === riClauseKey("第一千三百零二条")'));
  assert.ok(run('riClauseKey("第五十五条第十一款")===riClauseKey("第55条 第11款")'));
  assert.ok(run('riClauseKey("第十五条 15 个工作日")===riClauseKey("第15条15个工作日")'));
  assert.equal(run('riClauseKey("十五万元")'), "十五万元");
  assert.equal(run('riSearchKey("星金规〔２０２６〕１２号")'), "星金规202612号");
  for (const q of ["第110条", "第１１０条", "一百一十条", "15个工作日", "结果"])
    assert.equal(
      run("thQuery="+JSON.stringify(q)+';thFilter(false);thVisible.map(t=>t.id).join(",")'),
      "a",
    );
});
test("AI 条款是唯一目录，手机与正文使用相同编号，切换筛选不会重新编号", () => {
  const run = catalog();
  const html = run("riTabs()+thShell()");
  assert.match(html,/条款目录/);
  assert.match(html,/rd-tab=themes/);
  assert.match(html,/rd-tab=quick/);
  assert.doesNotMatch(html,/rd-tab=full|逐条解读|查看单项/);
  assert.equal(run('$("th-total").textContent'), "2 条");
  assert.match(run('$("th-list").innerHTML'),/th-risk medium">中风险/);
  assert.match(run('$("th-switch").innerHTML'),/R-001.*保存记录.*R-028.*制度衔接/);
  assert.match(run('$("th-article").innerHTML'),/R-001.*保存记录/);
  for (const q of ["R-028", "r028", "流程", "第112条"]) {
    run("thQuery="+JSON.stringify(q)+";thFilter(false)");
    assert.equal(run("thVisible.length"),1);
    assert.equal(run("thActive().code"),"R-028");
    assert.match(run('$("th-list").innerHTML'),/R-028.*制度衔接/);
    assert.doesNotMatch(run('$("th-list").innerHTML'),/R-001|修改制度|项要求/);
  }
  run('thQuery="";thLevel="中";thFilter(false)');
  assert.match(run('$("th-article").innerHTML'),/R-028.*制度衔接/);
  assert.doesNotMatch(run('$("th-aside").innerHTML'),/关联要求|rv-th-item|修改制度|定期检查/);
  run('thQuery="制度";thFollow("c");thMount()');
  assert.equal(run("thQuery+thLevel"),"");
  assert.equal(run("thActive().code"),"R-028");
  run('delete readingInfo.themes.groups[1].code;thMount();thLevel="中";thFilter(false)');
  assert.equal(run("thActive().code"),"R-002");
});
test("速读和旧单项链接只定位对应 AI 条款，缺失目录时不展示散项", () => {
  const run = catalog();
  run('readingInfo.profile.highlights=[{task:"历史单项动作",quote:"旧原文"}]');
  const quick = run("riQuick()");
  assert.match(quick,/R-001.*保存记录/);
  assert.match(quick,/R-028.*制度衔接/);
  assert.doesNotMatch(quick,/历史单项动作|旧原文|逐条解读/);
  run('paintDetail=()=>thMount(); readerTab("full")');
  assert.equal(run("readingTab"),"themes");
  run('readingTab="quick"; thQuery="保存"; thLevel="高"; readerPick("c",false,true)');
  assert.equal(run("readingTab"),"themes");
  assert.equal(run("thActive().code"),"R-028");
  assert.equal(run("thQuery+thLevel"),"");
  run("readingInfo.themes=null");
  assert.doesNotMatch(run("riQuick()+riTabs()"),/历史单项动作|旧原文|rd-tab=full|逐条解读/);
});
test("外规列表不再单列核对任务，旧结果可读，后台工作仍能显示进度", () => {
  const run = dashboard();
  assert.equal(
    run(`const d={effectStatus:"即将生效",review:{remaining:11,proof:31,gaps:0},reading:{state:"done"}};
 Object.keys(riListTab).filter(key=>key && riListTab[key][1](d)).join("/")`),
    "proof/soon/done",
  );
  assert.equal(run('Object.hasOwn(riListTab, "check")'), false);
  assert.ok(run('d.reading.autoAudit={state:"partial",unresolved:2};riListTab.done[1](d)'));
  assert.ok(run('d.reading.autoAudit={state:"done",issues:1};riListTab.done[1](d)'));
  assert.ok(run('d.reading.autoAudit={state:"running"};riListTab.busy[1](d) && !riListTab.done[1](d)'));
  assert.ok(run('libOngoing({reading:{state:"running",count:31,completed:12}}).includes("12 / 31 段")'));
});
test("未通过提示按原文段落计数并保留定位，非阻断提示不计入补读", () => {
  const run = dashboard();
  const html = run(`readingInfo={matches:[],parts:[
 {sid:"C001",path:"第一条"},{sid:"A1-002",path:"附件 1 第二段"},{sid:"N003",path:"第一章"}
 ],coverage:[
 {sid:"C001",items:[],status:"失败",reason:"原文对应不上 <内容>"},
 {sid:"A1-002",items:[],status:"适用",errors:[{level:"阻断",message:"缺少原文"},{level:"阻断",message:"缺少原文"}]},
 {sid:"N003",items:[],status:"参考",errors:[{level:"核对",message:"核实适用主体"}]}
 ]};
 riIndex();riProgress({reading:{state:"partial",rejected:2,count:3,completed:3}})`);
  assert.match(html, /1 \/ 3 段已解读/);
  assert.equal((html.match(/定位原文/g) || []).length, 2);
  assert.equal((html.match(/缺少原文/g) || []).length, 1);
  assert.ok(!html.includes("核实适用主体") && html.includes("&lt;内容&gt;"));
  assert.equal(
    run('riMasked("见 A1-002、N003 和 C001，详阅 E1")'),
    "见 附件 1 第二段、第一章 和 第一条，详阅 候选依据 1",
  );
});

test("概览说明仅在文件信息内，保留转义后的长回答，不显示核对任务", () => {
  const run = dashboard();
  const html = run(`
    const $=()=>null;
    const doc={title:"文件",reading:{state:"done",completed:26,count:26}};
    readingInfo={reading:doc.reading,profile:{
      warnings:["未识别<范围>","未识别<范围>","",null],
      roleFull:"<script>主体</script>",scopeFull:"<范围>",role:"机构",topic:"债券"
    }};
    riHeader(doc)`);
  assert.match(html, /<section id="ri-details" hidden>.*概览说明/s);
  assert.doesNotMatch(html, /概览待核实/);
  assert.match(html, /未识别&lt;范围&gt;/);
  assert.match(html, /适用主体（模型原回答）.*&lt;script&gt;主体/);
  assert.match(html, /业务范围（模型原回答）.*&lt;范围&gt;/);
  assert.match(html, /26 \/ 26 段/);
  assert.doesNotMatch(html, /<script>|<范围>|解读失败/);
  assert.equal(run("riProgress(doc)"), "");
  assert.doesNotMatch(run("readingInfo.profile={};riHeader(doc)"), /概览待核实|模型原回答/);
});

test("概览失败且无进度时重试，有概览或已读段落才继续", () => {
  const run = dashboard();
  run(`
    const $=()=>null;
    const doc={title:"文件",reading:{state:"failed",completed:0,preview:false}};
    readingInfo={reading:doc.reading,profile:{}};`);
  assert.match(run("riHeader(doc)"), /重试解读/);
  assert.match(run("doc.reading.preview=true;riHeader(doc)"), /继续解读/);
  assert.match(run("doc.reading.preview=false;doc.reading.completed=5;riHeader(doc)"), /继续解读/);
  assert.match(run("delete doc.reading;riHeader(doc)"), /开始解读/);
});

test("重启后补配模型，只有模型名称变更的续读才要求重读确认", async () => {
  const run = dashboard();
  const file = readFileSync(join(__dirname, "..", "web", "studio.js"), "utf8");
  const save = file.slice(
    file.indexOf("async function saveModel()"),
    file.indexOf("let lastJob", file.indexOf("async function saveModel()")),
  );
  run(`
    let state={model:{configured:false}}, askMode="ai", currentName="原模型";
    const errorMessage=e=>{throw e;},$=()=>({checked:true,value:""}),text=()=>"",events=[];
    const fileBy=k=>({reading:{model:"原模型"}});
    const api=async()=>({configured:true,model:currentName});
    const finishModal=()=>{readingPending=null;},nav=()=>{},rerenderChat=()=>{},toast=()=>{},block=x=>x;
    const modal=(a)=>events.push(a);
    paintReading=()=>{};submitReading=async()=>events.push("入队");
    ${save}
  `);
  for (const op of ["{id:'甲'}", "{ids:['甲','乙']}"]) {
    await run(`currentName="原模型";readingPending=${op};saveModel()`);
    assert.equal(run("events.splice(0).join()"), "入队");
    await run(`currentName="新模型";readingPending=${op};saveModel()`);
    assert.match(run("events.splice(0).join()"), /^更换模型后(继续|重新解读？)$/);
  }
});
test("同一条跨段时右栏只出现一次条号，风险与制度覆盖分开统计", () => {
  const run = dashboard();
  const html = run(`
    const attr=(action,id)=>action+"="+id;
    readingInfo={proofs:{},record:"sample"};
    riMatchMap.set("one",{status:"待补证"});
    riMatchMap.set("two",{status:"已覆盖"});
    thAside({items:[
      {sid:"A",id:"one",articleLabel:"第三条",task:"汇总资料"},
      {sid:"B",id:"two",articleLabel:"第三条",task:"报送资料"}
    ]})`);
  assert.equal((html.match(/rv-th-source 第三条/g)||[]).length,1);
  assert.doesNotMatch(html,/rv-th-item|汇总资料|报送资料|项要求/);
  assert.match(html,/待补证/);
  assert.match(html,/已覆盖/);
  assert.doesNotMatch(html,/已认定违规/);
});
test("无可用 AI 解读时保留归纳入口，旧目录与旧摘要不回落为逐条解读", () => {
  const run = dashboard();
  const shell = run(`
    const empty=(kind,title,note,buttons)=>[title,note,buttons].join(" ");
    readingInfo={record:"r",themes:{source:"ai",groups:[],partial:true,total:0},
                 reading:{state:"done",themeJob:{state:"failed",message:"未完成"}}};
    thSelected="old"; thList=thVisible=[{title:"旧标题"}];
    thMount(); thShell()`);
  assert.match(shell,/条款目录尚未生成/);
  assert.match(shell,/继续 AI 归纳/);
  assert.doesNotMatch(shell,/旧标题|本地归类|本地整理|逐条解读|rd-tab/);
  assert.equal(run("thList.length + thVisible.length"),0);
  assert.equal(run("thSelected"),"");
  assert.match(run("readingInfo.themes.stale=true;thShell()"),/条款目录待更新/);
  assert.doesNotMatch(run('readingInfo.reading.state="running";thShell()'),/rv-th-generate/);
});
test("已通过主题按模型目录总数显示进度，单个缺项保留续跑", () => {
  const run=dashboard();
  const html=run(`
    const options=()=>"";
    readingInfo={reading:{state:"done"},themes:{source:"ai",model:"deepseek-flash",partial:true,
      total:47,pending:35,groups:Array.from({length:12},()=>({level:"中"}))}};
    thShell()`);
  assert.match(html,/12 \/ 47/);
  assert.match(html,/deepseek-flash/);
  assert.match(html,/继续 AI 归纳/);
  assert.doesNotMatch(html,/本地归类|本地整理/);
  assert.doesNotMatch(run('readingInfo.reading.themeJob={state:"running",id:"T"};thShell()'),/rv-th-generate/);
});
test("监管重点默认展开短目录，长目录聚焦当前章，空章和手机菜单可追溯", () => {
  const run=dashboard();
  const result=run(`
    const attr=(a,key)=>a+"="+key, options=rows=>rows.map(([k,v])=>k+" "+esc(v)).join("");
    const chapters=[
      {title:"第一章 总则",sid:"A",total:0,refs:["第一条"]},
      {title:"第二章 托管职责",sid:"B",total:2,refs:["第二条"]},
      {title:"第三章 <检查>",sid:"C",total:1,refs:["第三条"]},
      {title:"第四章 附则",sid:"D",total:1,refs:["第四条"]}
    ];
    thSelected="t2";
    thList=thVisible=[
      {chapter:chapters[1].title,id:"t2",code:"R-002",ids:["t2"],level:"高",title:"划清职责边界"},
      {chapter:chapters[2].title,id:"t3",code:"R-003",ids:["t3"],level:"中",title:"落实检查要求"}];
    thChapters(chapters,"")`);
  assert.equal(result.count,4);
  assert.match(result.html,/data-chapter="第二章 托管职责" open/);
  assert.match(result.html,/1 \/ 2 条/);
  assert.match(result.html,/R-002.*划清职责边界/);
  assert.match(result.choices,/R-003.*落实检查要求/);
  assert.equal((result.html.match(/ open>/g)||[]).length,2);
  assert.equal(run('thList=Array(13).fill(thVisible[0]);thChapters(chapters,"").html.match(/ open>/g).length'),1);
  run('thList=thVisible');
  assert.match(result.html,/仅原文[^]*查看原文[^]*待归纳[^]*查看原文/);
  assert.doesNotMatch(result.html,/<检查>/);
  assert.match(result.choices,/source:A[^]*<optgroup label="第二章 托管职责">[^]*source:D/);
  assert.match(run('thVisible=thList.slice(1);thChapters(chapters,"检查").html'),/第三章 &lt;检查&gt;" open/);
  assert.equal(run('thVisible=[];thChapters(chapters,"第4条").count'),1);
  assert.equal(run('thLevel="高";thChapters(chapters,"").count'),0);
});
test("新一轮归纳未完成时标明上版目录，续做只计入新草稿", () => {
  const run=dashboard();
  const html=run(`
    const options=()=>"",saved={compact:false,groups:Array.from({length:47},()=>({level:"中"})),partial:false,total:47};
    readingInfo={reading:{themeJob:{state:"failed",message:"请核对编号"}},record:"r",themes:saved};
    thShell()`);
  assert.match(html,/当前显示上一版目录，共 47 条/);
  assert.match(html,/<h3>条款目录<\/h3>/);
  assert.match(html,/按原文重新归纳/);
  const draft=run('saved.reworking={total:8,completed:7,pending:1,model:"deepseek-flash"};thShell()');
  assert.equal(run('thCount(saved)'),47);
  assert.match(draft,/新目录已完成 7 \/ 8 条/);
  assert.match(draft,/继续 AI 归纳/);
  assert.doesNotMatch(draft,/按原文重新归纳/);
});
test("多处依据可定位原文，右侧折叠多余条号，不显示零散的要求列表", () => {
  const run=dashboard();
  const html=run(`
    const attr=(a,k)=>a+"="+k;
    readingInfo={record:"r"};
    const broad={title:"办理条件",tags:[],code:"R-004",level:"高",intent:"原文合并",
      items:Array.from({length:9},(_,i)=>({id:"a"+i,sid:"S"+i,articleLabel:"第"+(i+1)+"条",task:"办理要求",quote:"原句"+i}))};
    broad.refs=broad.items.map(t=>t.articleLabel);
    thAside(broad)`);
  assert.doesNotMatch(html,/<details open/);
  assert.equal((html.match(/rv-th-source/g)||[]).length,9);
  assert.match(html,/其余 3 处/);
  assert.doesNotMatch(html,/rv-th-item|办理要求|单项依据/);
  assert.match(run('thQuery="第八条";thArticle(broad)'),/<details class="th-quote-group" open><summary>第8条/);
});
test("主题合并重复引文，保留完整五维和转义后的模型内容", () => {
  const run=dashboard();
  const html=run(`
    const attr=(action,id)=>action+"="+id;
    readingInfo={themes:{source:"ai"}};
    const g={ids:["one","two"], title:"<script>abc</script>", tags:["留痕"], refs:["第二条"],
        items:[{id:"one",sid:"A",quote:"应留痕并报送。"}, {id:"two",sid:"A",quote:"应留痕并报送。"}],
        intent:"可追溯",risk:"无法核实",level:"中",subject:"银行",requirement:"留痕后报送",
        operation:"建议保存记录",inspection:"核对记录",
        detail:{kind:"强制性要求",owner:"业务部门",action:"保存并报送",content:"保存记录",deadline:"办理后五个工作日内",
          direct:"商业银行",indirect:"接收机构",scenarios:"申请受理",exemption:"无明确豁免",steps:["取得凭证","保存材料","报送记录"],
          control:"记录完整",redFlags:"<script>恶意字段</script>",method:"交叉比对收件日期"}};
    thVisible=[g]; thArticle(g)`);
  assert.equal((html.match(/<blockquote>/g)||[]).length,1);
  assert.equal((html.match(/<section class="th-dim">/g)||[]).length,5);
  assert.ok(html.includes("&lt;script&gt;") && !html.includes("<script>"));
  assert.match(html,/中风险/);
  for(const label of ["类型","主体","动作","内容","时限","直接适用机构","间接适用机构","重点场景","豁免对象","步骤 1","步骤 2","步骤 3","控制点","潜在违规表现","检查方法"])
    assert.ok(html.includes("<dt>"+label+"</dt>"),label);
  assert.ok(html.includes("办理后五个工作日内") && html.includes("&lt;script&gt;恶意字段"));
  assert.match(html,/<strong>监管意图<\/strong>可追溯<\/p>/);
  assert.equal((html.match(/可追溯/g)||[]).length,1);
  const focus=run('thArticle({...g,takeaway:"核实<操作记录>，防止漏报"})');
  assert.match(focus,/<strong>监管意图<\/strong>核实&lt;操作记录&gt;，防止漏报<\/p>/);
  assert.match(focus,/<dt>监管目标<\/dt><dd>可追溯<\/dd>/);
  assert.match(focus,/<dt>动作<\/dt><dd>保存并报送<\/dd>/);
  assert.equal((html.match(/rv-th-jump=/g)||[]).length,5);
});

test("长监管要求仅在句号后分段，保留引号、时限、豁免、尾句和转义", () => {
  const run=dashboard();
  const text="应当完成核对并留存记录，法律另有规定的除外。".repeat(8)+"原文为“确认后 2.5 个工作日内报送。”<异常>不得隐瞒";
  const html=run("thRuleContent("+JSON.stringify(text)+")");
  assert.equal((html.match(/<p>/g)||[]).length,10);
  assert.match(html,/2\.5 个工作日内报送。”<\/p><p>&lt;异常&gt;不得隐瞒<\/p>/);
  assert.equal(html.replace(/<\/?p>/g,""),text.replace("<","&lt;").replace(">","&gt;"));
});

test("后台补读期间显示轮次和已通过进度，无需手动续读", () => {
  const run = dashboard();
  run(`
    const $=()=>null;
    const doc={id:"文件",title:"文本",reading:{state:"running",completed:26,count:26,synthesis:true,
      autoRound:2,autoCalls:4,rejected:1,message:"正在处理<段落>"}};
    readingInfo={reading:doc.reading,profile:{}};
  `);
  for (const view of ["readStatus(doc)", "libOngoing(doc)", "riProgress(doc)"]) {
    const html = run(view);
    assert.match(html, /自动补读中/);
    assert.match(html, /第 2 轮/);
    assert.doesNotMatch(html, /生成条款目录|继续解读|待补读|<段落>/);
  }
  assert.match(run("libOngoing(doc)"), /max="26" value="25"/);
  assert.match(run("riProgress(doc)"), /&lt;段落&gt;/);
  assert.doesNotMatch(run("riHeader(doc)"), /继续解读|重试解读/);
  assert.match(run('doc.reading.state="partial";riHeader(doc)'), /继续解读/);
  assert.doesNotMatch(run('doc.reading.state="done";libOngoing(doc)'), /补读|继续解读/);
  assert.equal(run('riProgress(doc)'), "");
  assert.match(run('Object.assign(doc.reading,{autoRound:0,state:"running",rejected:0});libOngoing(doc)'), /生成条款目录/);
});

test("补读轮次和待校验数变化时无需刷新，独立归纳消息在切换标签后保留", async () => {
  const run = dashboard();
  run(`
    let doc={id:"目标",reading:{job:"J",state:"running",completed:26,count:26,rejected:2,autoRound:1}};
    const state={model:{generation:"G"},files:[doc]},dlg={open:false}, progress={textContent:""};
    const $=id=>id==="rd-popup"?{}:id==="th-progress"?progress:null;
    const fileBy=()=>doc, events=[];
    files=()=>[doc];
    let next;
    const api=async(name)=>{events.push(name);return {generation:"G",rows:[{id:"目标",reading:next,rev:0}]};};
    const refresh=async()=>{doc={...doc,reading:next}};
    scheduleRead=()=>{};
    getReading=async id=>{events.push(id);readingInfo={reading:doc.reading}};
    readingTarget="目标";
    readingInfo={reading:doc.reading};
  `);
  for(const changes of ["autoRound:2","autoCalls:6","rejected:1",'state:"done",themeJob:{id:"T",state:"running",message:"归纳中"}']) {
    await run(`next={...doc.reading,${changes}};pollReading()`);
    assert.equal(run("events.splice(0).join()"), "reading-status,目标");
  }
  await run('next={...doc.reading,themeJob:{id:"T",state:"running",message:"补齐主题归属"}};pollReading()');
  assert.equal(run("events.splice(0).join()"), "reading-status");
  assert.equal(run("progress.textContent"),"补齐主题归属");
  assert.equal(run("readingInfo.reading.themeJob.message"),"补齐主题归属");
});

test("新导入启用自动核对和 AI 归纳，不需要额外确认步骤", async () => {
  const run=dashboard();
  run(`const state={model:{configured:true,generation:"G",model:"DeepSeek"}}, current="external", calls=[];
    const api=async (name,payload)=>{calls.push({name,...payload});return {ids:["doc"],queued:["doc"],existing:[]}};
    const refresh=async()=>{},toast=()=>{},$=()=>null;
    libReset=paintReading=scheduleRead=()=>{};`);
  await run('submitReading({text:"测试文件"})');
  assert.deepEqual(JSON.parse(run("JSON.stringify(calls)")), [
    {name:"interpret",consent:true,generation:"G",synthesis:true,autoAudit:true,files:[{text:"测试文件"}]},
  ]);
  assert.match(run("readDisclosure()"), /DeepSeek.*自动核对.*可能计费/);
});

test("有目录时直接对照内规，历史解读与旧核对入口不重复调用模型", async () => {
  const run = dashboard();
  run(`const calls=[], api=async (...args)=>calls.push(args), modal=(...args)=>calls.push(args);
    const $=()=>null, attr=(a,id)=>a+"="+id;
    const doc={id:"f",title:"外规",themeCount:3,reading:{state:"done",job:"job",record:"R"}};
    readingTarget="f";
    readingInfo={record:"R",rev:7,profile:{},matches:[],reading:doc.reading,themes:{groups:[{}]},
      coverage:[{sid:"a",audit:{notes:[{kind:"时限遗漏",message:"旧提示"}]}}]};`);
  for (const audit of ["undefined", '{state:"partial",unresolved:4,issues:22,message:"旧提示"}',
                       '{state:"done",issues:1}', '{state:"failed",message:"核对未完成"}']) {
    const html = run(`doc.reading.autoAudit=${audit}; riHeader(doc)+riProgress(doc)+readStatus(doc)+readNoticeText(doc)+libOngoing(doc)`);
    assert.match(html,/rd-compare 对照内规 R/);
    assert.doesNotMatch(html,/rd-audit|待核对|人工复核|疑似漏项|校验提示|旧提示|核对未完成|AI 核对完成/);
  }
  assert.match(run('readingInfo.matches=[{}];riHeader(doc)'), /查看差异分析/);
  await run('readAction("rd-audit","f")');
  await run('readAction("rd-audit-confirm")');
  assert.equal(run("calls.length"),0);
});

test("原文整理在后台运行，通知和列表不显示工程提示或核对计数", () => {
  const run=dashboard();
  run(`const doc={id:"f",reading:{state:"done",unread:true,job:"J",record:"R",
    autoAudit:{state:"running",checked:16,total:28,message:"核对疑似漏项 16/28"}}};
    files=()=>[doc];`);
  assert.equal(run("rdQueue().length"),1);
  assert.equal(run("rdNews().length"),0);
  const active=run("riProgress(doc)+readStatus(doc)+libOngoing(doc)+readNoticeText(doc)");
  assert.match(active,/整理原文依据/);
  assert.doesNotMatch(active,/核对|疑似漏项|16|28|停止解读|rd-audit/);
  assert.match(run('doc.reading.state="running";riProgress(doc)'),/停止解读/);
  run('doc.reading.state="done";doc.reading.autoAudit.state="done"');
  assert.equal(run("rdQueue().length"),0);
  assert.equal(run("rdNews().length"),1);
  assert.equal(run("riProgress(doc)"),"");
});

test("第三十一条只展示仍有效的原文说明，隐藏早期主体推断和已过期说明", () => {
  const run = dashboard();
  run(`const doc={id:"f",reading:{state:"done",record:"R",autoAudit:{state:"done",limitations:1}}};
    const src={rid:"r",kind:"主体待核",message:"内部检测提示"};
    readingInfo={record:"R",themes:{groups:[{title:"记录"}]},coverage:[
      {sid:"a",path:"第三十一条",audit:{notes:[src]},aiAudit:{pending:[
        {source:src,quote:"<资料>保存期限不得少于十年。",reason:"保存期至少十年，原文未明确保管人。"},
        {source:{rid:"s",kind:"主体待核"},reason:"过期一"},
        {source:{rid:"r",kind:"时限遗漏"},reason:"过期二"}],
        rows:[{source:src,kind:"verified",reason:"初步判断"}]}}
    ]};`);
  const html = run("riProgress(doc)");
  assert.match(html,/<details class="ri-more ri-audit"><summary>AI 解读依据.*第三十一条.*src-audit 定位原文 a.*至少十年，原文未明确保管人。.*&lt;资料&gt;/s);
  assert.doesNotMatch(html,/rd-audit|主体待核|内部检测提示|初步判断|过期|<资料>|已验证/);
  assert.equal(run('doc.reading.autoAudit.state="partial";riProgress(doc)'),html);
  assert.equal(run('readingInfo.coverage[0].audit.notes=[];riProgress(doc)'),"");
});

test("少数段落无可靠结论时说明范围、可查看原文，不派发人工核对", () => {
  const run = dashboard();
  run(`const doc={id:"f",themeCount:1,reading:{state:"done",record:"R",autoAudit:{state:"done",incompleteParts:1}}};
    readingInfo={coverage:[{sid:"a",path:"第二条",extractionIncomplete:true}]};`);
  const html = run("riProgress(doc)");
  assert.match(html,/有 1 段未形成可靠结论，已保留原文。.*第二条.*src-audit 定位原文 a/s);
  assert.match(run("readNoticeText(doc)"),/未形成可靠结论/);
  assert.doesNotMatch(html,/核对|复核|重试|rd-start|rd-audit|已验证/);
});

test("回答中的小标题、分项与表格可读，正文仅允许已核对的引用产生交互",()=>{
  const run=dashboard();
  const answer=["## 适用对象","- **经营者** [S3]","- <b>原样展示</b>","","| 要求 | 时限 |","|:---|---:|","| 传送 | 2 日 |","```","<p>测试文本</p>","```"].join("\n");
  const model={id:"a",mode:"ai",answer,citations:[{ref:"doc",eid:"S3"}]};
  const html=run("riRenderMessage("+JSON.stringify(model)+")");
  assert.match(html,/<h4>适用对象<\/h4>/);
  assert.match(html,/<li><strong>经营者<\/strong> source \[1\] a\/0/);
  assert.match(html,/<table>.*<td>2 日<\/td>/s);
  assert.match(html,/&lt;b&gt;原样展示&lt;\/b&gt;/);
  assert.match(html,/<pre><code>&lt;p&gt;测试文本/);
  assert.doesNotMatch(html,/<b>原样展示|<p>测试文本/);
  assert.match(run("riRenderMessage("+JSON.stringify({...model,mode:"local"})+")"),/\*\*经营者\*\*/);
});

test("从其他板块的原文定位也能返回全局助手，留在加宽后的会话",()=>{
  const run=dashboard();
  const result=run(`
    const current="tasks", state={externalLocal:true},qa={open:false,wide:false};
    const $=id=>({dataset:{fromWide:"1"}});
    const qaOpen=()=>{qa.open=true};
    readerAction("rv-return-chat");
    qa.open && qa.wide
  `);
  assert.equal(result,true);
});

test("全文核对的导入段号可在解读原文中按位置与文字重定位",()=>{
  const r=reader(), parts=[
    {sid:"C005",loc:"第5段 · 第一条",text:"第一条 授信前需核对。"},
    {sid:"C006",loc:"第6段 · 第二条",text:"第二条 受理后原适用范围不变。"},
    {sid:"C007",loc:"第7段 · 第三条",text:"第三条 授信前需核对。"}];
  const result=r.srcResolveAnchor(parts,{sid:"P0006",loc:parts[1].loc,quote:parts[1].text});
  assert.equal(result.sid,"C006");
  assert.equal(r.srcResolveAnchor(parts,{quote:"原适用范围不变"}).sid,"C006");
  assert.equal(r.srcResolveAnchor(parts,{quote:"授信前需核对"}).sid,undefined);
  assert.equal(r.srcResolveAnchor(parts,{loc:parts[2].loc,quote:"授信前需核对"}).sid,"C007");
});

test("多行引述排版为原文块，保留证据入口并转义内容",()=>{
  const run=dashboard();
  const model={id:"a",mode:"ai",answer:"> <原句>\n> 后一句 [S1]\n\n解读",citations:[{ref:"doc",eid:"S1"}]};
  const html=run("riRenderMessage("+JSON.stringify(model)+")");
  assert.match(html,/<blockquote>&lt;原句&gt;<br>后一句 source \[1\] a\/0<\/blockquote><p>解读<\/p>/);
});
