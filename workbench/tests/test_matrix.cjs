"use strict";
// 仅渲染内存中的模拟批次，不访问已上传文件或模型服务。
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const vm = require("node:vm");
const source = file => readFileSync(join(__dirname, "..", "web", file), "utf8");

function matrix() {
  const policies = [{id:"p",title:"制度甲",version:"草稿"}];
  const statuses = ["满足","部分满足","未满足","未见相关条文","依据不足"];
  const rows = Array.from({length:14}, (_,i)=>{
    const n=String(i+1).padStart(3,"0"), status=statuses[i%5];
    return {id:"G-"+n,code:"R-"+n,title:"重点"+n,domain:"托管",requirement:"要求"+n,quotes:["外规原文"+n],
      policies:["p"],status:"待补证",level:"待评估",textStatus:status,textLevel:status==="未满足"?"高":"待评估",
      evidence:i%5<3?[{policy:"p",loc:"第"+n+"条",quote:"<条文>"+n}]:[],
      current:"现状"+n,reason:"判断"+n,gap:i%5?"差异"+n:"",advice:i%5?"建议"+n:""};
  });
  const batch={id:"new",title:"托管要求",version:"1",external:"ext",day:"2026-01-01",project:"project",
    policies,rows,total:14,pending:14,textOnly:true,textCompared:12,textGaps:9,versionNote:"样本待核实，不计入正式覆盖率。"};
  const old={...batch,id:"old",textOnly:false,rows:rows.map(r=>({...r,evidence:[],current:"",gap:"",advice:""}))};
  const nodes = {};
  const context=vm.createContext({
    batch,old,nodes,URL,shapes:{},fileBy:()=>null,uiEdition:s=>s,assistantPanel:()=>"",location:{hash:"#gaps/matrix/old/p"},
    state:{policies:{batches:[batch,old]}},toast:m=>m,
    document:{getElementById:id=>nodes[id]??={value:"",children:[],clientWidth:1200,querySelectorAll:()=>[]}}
  });
  const run = expr=>vm.runInContext(expr,context);
  const studio=source("studio.js");
  run(studio.slice(studio.indexOf("const icon ="),studio.indexOf("const select =")));
  run(source("matrix.js"));
  run(source("matching.js"));
  run(source("trends.js"));
  return run;
}

test("旧详情刷新批次时保留网址与文本草稿，跳转提示含新批次时间",async()=>{
  const run=matrix();
  run('pmBatch=old;pmHash=location.hash;state.policies.batches=[old];nodes.draft={value:"尚未提交"};batch.created="2025-02-04T13:56:21";var api=async n=>{if(n!=="overview")throw Error(n);return {policies:{batches:[batch,old]}}}');
  await run('pmRefreshBatches()');
  assert.match(run('nodes["pm-batch-info"].innerHTML'),/历史结果.*2025-02-04 13:56.*同范围文本对照/);
  assert.equal(run('pmBatch.id'),"old");
  assert.equal(run('location.hash'),"#gaps/matrix/old/p");
  assert.equal(run('nodes.draft.value'),"尚未提交");
  assert.equal(run('pmBatches().length'),2);
});
test("切换页面后丢弃过期返回，重启连接异常提示刷新",async()=>{
  const run=matrix();
  run('pmBatch=old;pmHash=location.hash;state.policies.batches=[old];var api=async()=>{location.hash="#tasks";return {policies:{batches:[batch,old]}}}');
  await run('pmRefreshBatches()');
  assert.equal(run('pmBatches().length'),1);
  run('location.hash=pmHash;api=async()=>{throw Error("offline")}');
  await run('pmRefreshBatches()');
  assert.match(run('nodes["pm-refresh-note"].textContent'),/刷新页面/);
  run('api=async()=>({policies:{batches:[batch,old]}})');
  await run('pmRefreshBatches()');
  assert.equal(run('nodes["pm-refresh-note"].textContent'),"");
});
test("按原文事实折算仅用于完整分组，导出中保留两种分母",()=>{
  const run=matrix();
  run('batch.controlReview="in-memory";batch.execution={checks:14,topics:8,facts:16,factFull:4,factRate:25,mode:"文本",taskStatus:"无任务"}');
  assert.match(run('mxExecution(batch)'),/4 \/ 16 完全覆盖（25%）/);
  const csv=run('pmMatrixCsv(batch)');
  assert.match(csv,/原文事实数/);
  assert.match(csv,/"16","4","25%"/);
  assert.equal(csv.split("\r\n")[0].split('","').length,csv.split("\r\n")[1].split('","').length);
  run('batch.execution.facts=14');
  assert.doesNotMatch(run('mxExecution(batch)'),/原文事实折算/);
});
test("系统复核未完成和资料待补证可以单独筛选及导出",()=>{
  const run=matrix();
  const content=run('old.rows[0].unavailable=true;old.rows[1].status="满足";matrixPage(old)');
  assert.match(content,/复核未完成 1 项/);
  assert.match(content,/待补证 12 项/);
  run('matrixMount();matrixAction("mx-mode","复核未完成")');
  assert.equal(run('mxResults().length'),1);
  assert.equal(run('mxResults()[0].id'),"G-001");
  assert.equal(run('mxGap(mxResults()[0])'),false);
  assert.equal(run('matrixAction("mx-mode","待补证");mxResults().length'),12);
  assert.equal((run('pmMatrixCsv(old)').match(/复核未完成/g)||[]).length,1);
  assert.match(run('pmTotals({...old,pending:12,execution:{failed:1,risk:"仅条款影响"}})'),/1 项复核未完成/);
});

test("文本对照的技术失败不计入依据不足，覆盖率仍按整批算",()=>{
  const run=matrix();
  run('batch.rows[4].unavailable=true;matrixPage(batch);matrixMount()');
  assert.equal(run('matrixAction("mx-mode","复核未完成");mxResults().length'),1);
  assert.equal(run('matrixAction("mx-mode","依据不足");mxResults().length'),1);
  assert.equal(run('mxCoverage(batch).rate'),"21.4%");
  assert.match(run('pmMatrixCsv(batch)'),/复核未完成/);
});

test("上传文本批次显示 14 行及逐项依据，不把正式待补证当作文本分析",()=>{
  const run = matrix();
  const html = run("matrixPage(batch)");
  assert.equal((html.match(/<tr class=/g)||[]).length,14);
  assert.match(html,/仅对照上传文本.*样本待核实，不计入正式覆盖率/);
  assert.match(html,/所引条文已覆盖.*无需修改/s);
  assert.match(html,/生成文本对照报告/);
  assert.doesNotMatch(html,/待补证|待派发任务|pm-task|pm-revise|<条文>/);
  assert.match(run("pmTotals(batch)"),/12 \/ 14 项.*9 项文本差异.*2 项依据不足/);
  for(let i=1;i<=14;i++) {
    const n=String(i).padStart(3,"0");
    const detail=run(`matrixAction("mx-view","G-${n}");nodes["mx-details"].innerHTML`);
    assert.ok(detail.includes("外规原文"+n) && detail.includes("判断"+n) && detail.includes("现状"+n));
    if ((i-1)%5<3) assert.ok(detail.includes("&lt;条文&gt;"+n));
  }
  assert.ok(run('batch.rows.every(r=>r.status==="待补证" && r.level==="待评估")'));
});

test("矩阵统计和筛选使用文本状态和风险提示，缺失字段一律保留为依据不足",()=>{
  const run=matrix();
  run("matrixPage(batch);matrixMount()");
  for (const [label,n] of [["文本覆盖",3],["部分覆盖",3],["条文冲突",3],["未见相关条文",3],["依据不足",2],["文本差异",9]]) {
    const id=label==="文本差异"?"differences":label;
    assert.equal(run(`matrixAction("mx-mode","${id}");mxResults().length`),n);
  }
  run('matrixAction("mx-reset");nodes["mx-level"].onchange({target:{value:"高"}})');
  assert.equal(run("mxResults().length"),3);
  assert.ok(run('mxResults().every(r=>mxStatus(r)==="条文冲突")'));
  assert.equal(run('mxStatus({status:"满足"})'),"依据不足");
});

test("同范围旧批次可以切换文本对照；评估日或制度不同则提示重新映射",()=>{
  const run=matrix();
  const page=run('pmBatch=old;pmHash=location.hash;pmPage()');
  assert.match(page,/切换分析批次.*上传文本对照.*new\|p.*查看同范围文本对照/s);
  assert.match(page,/待补证/);
  assert.doesNotMatch(run('batch.day="2027-01-01";pmEarlierBatch(old,"")'),/同范围文本对照/);
  assert.match(run('batch.day=old.day;batch.policies=[{id:"q"}];pmEarlierBatch(old,"")'),/重新映射/);
});

test("同一范围历史文本对照只指向新批次，不回跳到旧结论",()=>{
  const run=matrix();
  assert.equal(run("old.textOnly=true;pmModeName(old)"),"历史文本对照");
  assert.match(run('pmEarlierBatch(old,"")'),/历史结果.*查看同范围文本对照/);
  assert.equal(run('pmEarlierBatch(batch,"")'),"");
  assert.equal(run('old.project="different";pmEarlierBatch(old,"")'),"");
});

test("旧空白和文本批次优先跳到同一范围最新有效正式分析，并保留内规筛选",async()=>{
  const run=matrix();
  run(`const target={...old,rows:undefined,id:"final",pending:2,codes:{"R-001":"部分满足"}};
    const ignored={...target,id:"ignore"};
    const newerText={...batch,id:"otherText"};
    state.policies.batches=[{...ignored,outdated:true},{...ignored,day:"2027-03-01"},
      {...ignored,project:"other"},{...ignored,external:"ext2"},{...ignored,policies:[{id:"q"}]},
      {...ignored,pending:14,codes:{"R-001":"待补证"}},newerText,target,{...target,id:"earlier"},batch,old];
    const route=(...args)=>args.join("/");`);
  assert.match(run('pmEarlierBatch(old,"")'),/pm-view.*data-id="final".*查看最新差异分析/);
  assert.match(run('pmEarlierBatch(batch,"p")'),/pm-ref.*data-id="final\|p".*查看最新差异分析/);
  assert.equal(await run('pmAction("pm-ref","final|p")'),"gaps/matrix/final/p");
  assert.equal(run('pmEarlierBatch({...target,rows:[{status:"部分满足"}]},"p")'),"");
  assert.equal(run('pmEarlierBatch(newerText,"")'),"");
});

test("正式覆盖 0% 与含部分覆盖 85.7% 明示计数，有解释的待补证以依据不足展示并保留筛选值",()=>{
  const run=matrix();
  const page=run(`old.rows.forEach((r,i)=>{r.status=i<12?"部分满足":"待补证";r.current=i<12?"已约定管理职责":"制度原文未明确适用主体";r.gap="适用范围不明确";});
    old.pending=2;old.gaps=12;old.coverageRate=0;old.inclusiveRate=85.7;
    matrixPage(old)`);
  assert.match(page,/正式覆盖率.*0%.*完全覆盖 0 \/ 14 项.*含部分覆盖.*85\.7%.*部分覆盖 12 项，共 12 \/ 14 项/s);
  assert.match(page,/2 项依据不足/);
  assert.match(page,/<option value="待补证"[^>]*>依据不足<\/option>/);
  assert.doesNotMatch(page,/>待补证<|补证建议|待补充依据/);
  run('matrixMount();nodes["mx-status"].onchange({target:{value:"待补证"}})');
  assert.equal(run("mxResults().length"),2);
  assert.ok(run('mxResults().every(r=>r.status==="待补证")'));
  assert.match(run('nodes["mx-details"].innerHTML'),/依据不足.*制度原文未明确适用主体/s);
  assert.doesNotMatch(run('nodes["mx-details"].innerHTML'),/pm-task|pm-revise|补证建议/);
  assert.match(run("pmMatrixCsv(old)"),/"依据不足"/);
  assert.match(run('pmTotals(old)'),/含部分覆盖 85\.7%.*2 项依据不足/);
});

test("文本模式禁派单和修订，导出保留限定、原文和建议，正式批次仍按正式状态操作",async()=>{
  const run=matrix();
  run('pmBatch=batch;batch.rows[0].status="未满足";matrixPage(batch)');
  for(const name of ["pm-task","pm-assign","pm-revise","pm-draft"])
    assert.match(await run(`pmAction("${name}","G-001")`),/无法派发/);
  const csv=run('pmMatrixCsv(batch)');
  assert.equal(csv.split("\r\n").length,15);
  assert.match(csv,/文本覆盖情况.*风险提示.*适用范围/);
  assert.match(csv,/<条文>001.*所引条文已覆盖.*无需修改.*不计入正式覆盖率/);
  assert.doesNotMatch(csv,/任务状态|待补证/);
  const formal=run('old.rows[0].status="未满足";old.rows[0].level="高";matrixPage(old)');
  assert.match(formal,/未满足.*高风险.*pm-task.*pm-revise/s);
  assert.doesNotMatch(formal,/文本覆盖|条文冲突|生成文本对照报告/);
  assert.match(run("pmMatrixCsv(old)"),/满足度.*任务状态/);
});

test("文本覆盖率按整批 14 项计算，含部分覆盖另列，列表、筛选和 CSV 使用同一分母",()=>{
  const run = matrix();
  assert.match(run("matrixPage(batch)"),/文本覆盖率.*21\.4%.*完全覆盖 3 \/ 14 项.*含部分覆盖.*42\.9%.*6 \/ 14 项/s);
  run('matrixAction("mx-mode","部分覆盖")');
  assert.equal(run("mxResults().length"),3);
  assert.match(run("mxCoverageLine(mxView.batch)"),/21\.4%.*42\.9%/s);
  assert.match(run('pmTotals({...batch,rows:undefined,textCodes:Object.fromEntries(batch.rows.map(r=>[r.code,r.textStatus]))})'),
    /文本覆盖率 21\.4%.*含部分覆盖 42\.9%/);
  const csv = run("pmMatrixCsv(batch)");
  assert.match(csv,/文本覆盖率（完全覆盖 \/ 全部）.*含部分覆盖比例/);
  assert.match(csv,/"14","3","3","21\.4%","42\.9%"/);
});

test("正式覆盖率仅计满足，分母包括待补证，旧批次无依据时不伪造 AI 版本判断",()=>{
  const run=matrix();
  const page=run(`old.rows=old.rows.slice(0,4);
    old.rows[0].status="满足";old.rows[1].status="部分满足";old.rows[2].status="未满足";
    old.versionNote="按评估日版本统计。";matrixPage(old)`);
  assert.match(page,/正式覆盖率.*25%.*含部分覆盖.*50%.*按评估日版本统计。/s);
  assert.doesNotMatch(page,/AI 版本依据|文本覆盖率/);
  assert.match(run('pmTotals({total:4,codes:{a:"满足",b:"部分满足",c:"未满足",d:"待补证"}})'),/正式覆盖率 25%.*含部分覆盖 50%/);
  assert.match(run("pmMatrixCsv(old)"),/正式覆盖率.*按评估日版本统计。.*"4","1","1","25%","50%"/s);
  assert.equal(run('mxCoverage({rows:[{status:"待补证"}]}).rate'),"0%");
  assert.equal(run('mxCoverage({rows:[]}).rate'),"—");
  assert.equal(run('mxCoverage({total:5}).rate'),"—");
});

test("版本说明保留出处、摘录和日期，文本和正式模式都可展开，外链限于支持的 HTTPS 来源",()=>{
  const run=matrix();
  run(`batch.policies[0].versionDecision={state:"现行",reason:"按<发文>认定",effective:"2025-05-01",until:"2028-01-01",
    evidence:[{source:"上传内规",quote:"<正文>第十条"},{source:"官网",quote:"第一版",url:"https://www.nbcb.com.cn/about_nbcb/investor_relations/rules_regulations/"},
      {source:"未给引文"},{source:"外部伪造",quote:"假摘录",url:"https://www.sse.com.cn.example.org/a"},
      {source:"异常",quote:"假摘录",url:"javascript:alert(1)"},{quote:"缺失来源"}]};`);
  for(const id of ["old","batch"]){
    const page=run("matrixPage("+id+")");
    assert.match(page,/<details class="mx-sources mx-versions"><summary>AI 版本依据.*制度甲.*现行.*生效日 2025-05-01.*失效日 2028-01-01/s);
    assert.match(page,/按&lt;发文&gt;认定.*上传内规.*&lt;正文&gt;第十条.*href="https:\/\/www\.nbcb\.com\.cn\/about_nbcb.*noopener noreferrer.*第一版/s);
    assert.doesNotMatch(page,/假摘录|缺失来源|未给引文|javascript:|<发文>|<正文>/);
  }
  for(const url of ["https://static.cninfo.com.cn/a","https://disc.static.szse.cn/a","https://www.szse.cn/a","https://www.sse.com.cn/a","https://www.gov.cn/a"])
    assert.ok(run("mxVersionUrl("+JSON.stringify(url)+")"));
  for(const url of ["http://www.sse.com.cn/a","https://www.gov.cn@other.org/a","https://x@www.gov.cn/a","https://www.sse.com.cn:444/a","//www.nbcb.com.cn/a","file:///private"])
    assert.equal(run("mxVersionUrl("+JSON.stringify(url)+")"),null);
});
