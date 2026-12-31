"use strict";
// In-memory snapshots only. No upload, service or model calls.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const vm=require("node:vm");
const read=file=>readFileSync(join(__dirname,"..","web",file),"utf8");
function setup() {
  const policies=[{id:"p1",version:"v1",title:"制度 1"},{id:"p2",version:"v1",title:"制度 2"}];
  const row={id:"G-1",code:"R-1",title:"<测试>",status:"满足",factIds:["a","b"],quotes:["A","B"]};
  const current={id:"now",external:"D",version:"V1",project:"pr",day:"2026-12-31",title:"外规",policies,
    rows:[row],created:"2026-12-31T11:00"};
  const prior={...current,id:"prev",policies:[...policies].reverse(),created:"2026-12-31T10:00",
    rows:[{...row,id:"G-2",quotes:["B","A"],status:"未满足"}]};
  const nodes={"tr-body":{},"tr-table-root":{querySelectorAll:()=>[]}};
  const context=vm.createContext({current,prior,nodes,shapes:{},uiEdition:v=>v,modal:(title,body)=>body,
    state:{policies:{batches:[current,prior]}},location:{hash:"#gaps"},
    document:{getElementById:id=>nodes[id]},calls:[]});
  const run=code=>vm.runInContext(code,context),studio=read("studio.js");
  run(studio.slice(studio.indexOf("const icon ="),studio.indexOf("const select =")));
  for(const file of ["matrix.js","matching.js","trends.js"]) run(read(file));
  run('const api=async(method,{id})=>{calls.push(method);return pmLookup(id)}');
  return run;
}
test("比较仅在评估日、项目、文件版本和分析模式相同时启用",async()=>{
  const run=setup();
  assert.equal(run("mxPrevious(current).id"),"prev");
  for (const change of ['day:"2027"','project:"other"','external:"other"','version:"V2"','textOnly:true',
    'policies:prior.policies.slice(0,1)','policies:prior.policies.map(p=>({...p,version:"v2"}))']) {
    assert.equal(run("state.policies.batches=[current,{...prior,"+change+"}];mxPrevious(current)"),undefined);
  }
  run("state.policies.batches=[current,prior]");
  assert.match(run("mxHistoryActions(current)"),/与上批比较.*<details.*更多.*pm-delete/s);
  assert.doesNotMatch(run("mxHistoryActions(prior)"),/与上批比较/);
  const html=await run('matrixAction("mx-compare","now")');
  assert.match(html,/完全覆盖 0 \/ 1.*完全覆盖 1 \/ 1.*对齐 1 项，1 项.*&lt;测试&gt;.*prev\/row\/G-2.*now\/row\/G-1/s);
  assert.equal(run('calls.join(",")'),"matrix-detail,matrix-detail");
});
test("不以编号相同推断相同条目，重复或拆分的记录分开展示",()=>{
  const run=setup();
  run('prior.rows[0].id="G-1";prior.rows[0].factIds=["a"]');
  assert.equal(run("mxCompareRows(prior,current).count"),0);
  assert.match(run("mxComparison(prior,current)"),/本批 · 1 项未一一对应.*上批 · 1 项未一一对应/s);
  run("prior.rows=[...current.rows,...current.rows]");
  assert.equal(run("mxCompareRows(prior,current).count"),0);
});
test("同一要求结论相同但处罚宗数变化仍作提示",()=>{
  const run=setup();
  run(`current.rows[0].risk={usable:true,trend:{current:{cases:3},previous:{cases:1}}};
    prior.rows[0].status="满足";prior.rows[0].risk={usable:true,trend:{current:{cases:7},previous:{cases:2}}};`);
  assert.match(run("mxComparison(prior,current)"),/本期 7 宗，前期 2 宗.*本期 3 宗，前期 1 宗/s);
});
test("精简及完整列切换保留页码、案件、金额和同案入口，导出列不变",async()=>{
  const run=setup();
  run(`const before=JSON.stringify(trFields);trPage=2;
    trFiltered=Array.from({length:9},(_,i)=>({record_id:"id"+i,case_id:"SIM-"+i,company:"银行",branch:"分行",
      facts:"<事实>",target:"个人",individuals:["甲"],fine_yuan:200000,published:"2026-12-04",risks:[],causes:[]}));
    trDrawTable();`);
  const compact=run("nodes['tr-body'].innerHTML");
  assert.match(compact,/精简模拟处罚明细.*甲.*&lt;事实&gt;.*SIM-8.*20.0万.*2026-12-04.*查看同案/s);
  assert.doesNotMatch(compact,/SIM-1|处罚机关/);
  await run('trAction("tr-mode","wide")');
  assert.match(run("nodes['tr-body'].innerHTML"),/处罚机关.*SIM-8.*查看同案/s);
  assert.equal(run("before===JSON.stringify(trFields)&&trPage===2"),true);
});
test("只给任务来源匹配的依据提供最近任务回链",()=>{
  const run=setup();
  run('const tiRecent={p:{id:"P"},t:{code:"T-1",source:{batch:"now",row:"G-1"}}},taskHref=()=>"#tasks/P/T1"');
  assert.match(run("mxReturnToTask(current,current.rows[0])"),/返回 T-1/);
  assert.equal(run("mxReturnToTask(prior,current.rows[0])"),"");
  assert.equal(run("mxReturnToTask(current,prior.rows[0])"),"");
});
test("阅读深链按批次和事实编号展开对应原文，目录过期不误指其他句子",()=>{
  const run=setup();
  run(`const window={addEventListener(){}};
    document.addEventListener=()=>{};
    const readingTarget="D",readingInfo={record:"reading"},riPlain=esc;
    const riLoc=t=>t.articleLabel,riLink=(action,title,id)=>title+" "+id;
    current.record="reading"; current.catalogResults={"R-1":[{id:"G-1",code:"R-1.2",factIds:["b"]}]};
    location.hash="#external/read/D/R-1.2/now";
    const tiRecent={p:{id:"P"},t:{code:"T-1",source:{batch:"now",row:"G-1"}}},taskHref=()=>"#tasks/P/T1";
    const g={code:"R-1",tags:[],refs:["第十四条"],title:"报送要求",intent:"按月报送",level:"中",items:[
      {id:"a",sid:"s",articleLabel:"第十四条",quote:"制表人确认"},
      {id:"b",sid:"s",articleLabel:"第十四条",quote:"独立复核"}]};`);
  run(read("themes.js"));
  run('thDetails=()=>"";thVisible=[g]');
  assert.equal(run("thTrace().code"),"R-1");
  const html=run("thArticle(g)");
  assert.match(html,/<details id="th-sources" open>.*制表人确认.*th-hit.*R-1\.2.*返回 T-1.*独立复核/s);
  assert.equal((html.match(/th-hit/g)||[]).length,1);
  assert.match(run('current.catalogResults["R-1"][0].factIds=[];thArticle(g)'),/仅定位到目录条款/);
  assert.doesNotMatch(run('current.outdated=true;thArticle(g)'),/th-hit|返回 T-1|未匹配到单独原句/);
});

test("同宗数换案也要标出，事实和案件按集合比对，只补充同版模拟库的明细",()=>{
  const run=setup();
  run(`const risk=(ids,facts)=>({usable:true,feedRevision:"r1",trend:{
    period:{start:"2026-01-01",end:"2026-12-01",previousStart:"2025-01-01",previousEnd:"2025-12-01"},
    current:{cases:ids.length,caseIds:ids},previous:{cases:0,caseIds:[]},facts}});
    current.rows[0].status=prior.rows[0].status;
    current.rows[0].risk=risk(["a","b"],["甲"]);
    prior.rows[0].risk=risk(["c","b"],["乙"]);
    const lib={meta:{revision:"r1"},rows:[{case_id:"c",published:"2026-01-21",facts:"<原处罚事实>"}]};`);
  assert.equal(run("mxCompareRows(prior,current).changed.length"),1);
  const html=run("mxComparison(prior,current,lib)");
  assert.match(html,/仅上批匹配.*乙.*仅本批匹配.*甲.*本期总数相同.*共同 1 宗.*新纳入 1 宗.*移出 1 宗.*&lt;原处罚事实&gt;/s);
  assert.doesNotMatch(html,/<原处罚事实>/);
  assert.doesNotMatch(run('lib.meta.revision="unknown";mxComparison(prior,current,lib)'),/原处罚事实/);
  assert.match(run('prior.rows[0].risk.feedRevision="r0";mxComparison(prior,current,lib)'),/模拟处罚库版本已变化.*无法核实两批编号/s);
  assert.doesNotMatch(run('mxComparison(prior,current,lib)'),/移出 1 宗/);
  assert.match(run('prior.rows[0].risk.usable=false;mxComparison(prior,current,lib)'),/上批未取得可比处罚数据，不能按 0 宗/);
});
test("没有完整的案件编号或统计期，不能由数字推断原因",()=>{
  const run=setup();
  run(`current.rows[0].risk={usable:true,feedRevision:"v",trend:{current:{cases:2,caseIds:["a"]},previous:{cases:0}}};
    prior.rows[0].risk={usable:true,feedRevision:"v",trend:{current:{cases:3,caseIds:["a","b","c"]},previous:{cases:0}}}`);
  const html=run("mxComparison(prior,current)");
  assert.match(html,/统计日期不完整.*保存的案例编号不完整/s);
  assert.doesNotMatch(html,/移出 2 宗/);
});
