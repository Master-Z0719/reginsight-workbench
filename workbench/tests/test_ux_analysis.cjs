"use strict";
// 内存中的演示记录。只验证清单与发送前选择，不连接工作台或模型。
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const vm = require("node:vm");

function mock() {
  const box=vm.createContext({
    document:{addEventListener(){},getElementById:id=>box.nodes[id]||null}, nodes:{}, shapes:{},
    window:{addEventListener(){}}, state:{policies:{rows:[],batches:[]}}, docs:[],
    files:()=>box.docs, uiEdition:v=>v||"",readFilter:{state:""}, readBusy:()=>false, readRetry:()=>false,
    route:(...parts)=>parts.join("/"),modal:(...args)=>{box.content=args.join(" ")}
  });
  const source=name=>readFileSync(join(__dirname,"..","web",name+".js"),"utf8");
  const run=code=>vm.runInContext(code,box);
  const studio=source("studio");
  run(studio.slice(studio.indexOf("const icon ="),studio.indexOf("let state =")));
  for(const key of ["matching","library","policies"]) run(source(key));
  return {box,run};
}

test("评估日不同需重新核验，既有 AI 结论仍展示日期",()=>{
  const {run}=mock();
  run('const d={status:"待核实",versionDecision:{day:"2026-12-30",state:"现行"}}');
  assert.match(run('pmVersionCaption(d)'),/2026-12-30.*现行/);
  assert.equal(run('pmEligibility(d,"2026-12-30").state'),"现行");
  assert.equal(run('pmEligibility(d,"2026-12-31").state'),"待核验");
  assert.match(run('pmEligibility(d,"2026-12-31").reason'),/2026-12-30/);
  assert.equal(run('pmEligibility({status:"现行",until:"2026-12-31"},"2026-12-31").state'),"已失效");
});

test("清空、恢复初选与外发范围同步，空选项不能分析",async()=>{
  const {run,box}=mock();
  const buttons=[{name:"pm-policies",value:"P",checked:true,defaultChecked:true},
    {name:"pm-ext",value:"E",checked:true,defaultChecked:true}];
  const next={};
  box.dlg={querySelector:()=>next,querySelectorAll:selector=>selector.includes(":checked") ?
    buttons.filter(b=>b.checked&&selector.includes(b.name)) : buttons};
  box.docs=[{id:"E",title:"<法规>",themeCount:8,themeTotal:8}];
  box.state.policies.rows=[{id:"P",title:"实施细则",status:"现行"}];
  Object.assign(box.nodes,{"pm-send-count":{},"pm-send-list":{},"pm-day":{value:"2026-12-31"},"pm-preflight":{}});
  run('pmPreflight()');
  assert.equal(next.disabled,false);
  assert.match(box.nodes["pm-send-list"].innerHTML,/实施细则/);
  assert.match(box.nodes["pm-send-list"].innerHTML,/&lt;法规&gt;/);
  await run('pmAction("pm-clear","pm-policies")');
  assert.equal(next.disabled,true);
  assert.match(box.nodes["pm-send-count"].textContent,/0 份内规、1 份外规/);
  assert.doesNotMatch(box.nodes["pm-send-list"].innerHTML,/实施细则/);
  await run('pmAction("pm-restore")');
  assert.equal(next.disabled,false);
  assert.match(box.nodes["pm-send-count"].textContent,/1 份内规、1 份外规/);
});

test("外规待补证按展示批次统计份数及项数，从行内打开待补证清单",async()=>{
  const {run,box}=mock();
  box.docs=[{id:"A"},{id:"B"},{id:"C"}];
  box.state.policies.batches=[{id:"outdated",external:"A",total:10,pending:6,outdated:true},
    {id:"one",external:"A",total:45,pending:4,gaps:12},
    {id:"two",external:"B",total:82,pending:5,gaps:13},
    {id:"text",external:"C",textOnly:true,total:12,pending:12}];
  assert.match(run("riCurrentTab()"), /需补证外规.*2 份 · 9 项/);
  assert.equal(run('docs.filter(riListTab.proof[1]).length'),2);
  assert.match(run("libProof(docs[0])"),/pm-pending.*4 项待补证/);
  assert.equal(await run('pmAction("pm-pending","one")'),"gaps/matrix/one/pending");
  box.location={hash:"#gaps/matrix/one/pending"};
  box.mxView=null;
  box.empty=(_icon,_title,msg)=>{throw Error(msg)};
  box.nodes["pm-loading"]={isConnected:true};
  box.api=async(name,{id})=>{
    assert.equal(name,"matrix-detail");
    assert.equal(id,"one");
    return {id,textOnly:false};
  };
  box.render=()=>{
    box.nodes.mx={};
    box.nodes["mx-grid"]={scrollIntoView(){}};
    box.mxView={filter:{}};
  };
  box.mxUpdate=()=>{box.renderedStatus=box.mxView.filter.status};
  await run("pmMount()");
  assert.equal(box.renderedStatus,"待补证");
});

test("业务条件变化使旧选择失效，检索中途变化也不能恢复旧结果",async()=>{
  const {run,box}=mock();
  const found={dataset:{},innerHTML:""};
  Object.assign(box.nodes,{"pm-found":found,"pm-topic":{value:"代扣"}});
  run('nodes["pm-found"].dataset.query=JSON.stringify(pmCriteria());nodes["pm-topic"].value="供应链";pmCheckDiscovery()');
  assert.match(found.innerHTML,/已清除/);
  await assert.rejects(run('pmAction("pm-chosen")'),/重新查找/);
  box.api=async()=>{
    box.nodes["pm-topic"].value="代扣";
    run('pmCheckDiscovery()');
    return {found:1,rows:[{title:"供应链"}]};
  };
  await run('pmAction("pm-find")');
  assert.match(found.innerHTML,/重新查找/);
  assert.doesNotMatch(found.innerHTML,/供应链/);
});

test("正式覆盖和含部分覆盖显示同一分母，旧服务只在口径一致时补充",()=>{
  const {box,run}=mock();
  box.state.policies.stats={formalTotal:127,formalCovered:93,formalPartial:11,rate:73.2,inclusiveRate:81.9};
  assert.match(run("polMetricsHTML()"),/104 \/ 127 项.*93 \/ 127 项/s);
  run("polHelp()");
  assert.match(box.content,/完全满足 93 项 ＋ 部分满足 11 项/);
  box.state.policies.stats={matched:1,rate:50,inclusiveRate:100};
  box.state.policies.rows=[{id:"d",latest:true}];
  box.state.policies.batches=[{external:"r",controlReview:true,total:2,
    policies:[{id:"d",eligibility:"现行"}],codes:{a:"满足",b:"部分满足"}}];
  assert.match(run("polMetricsHTML()"),/2 \/ 2 项.*1 \/ 2 项/s);
  box.state.policies.stats.rate=25;
  assert.equal(run("polFormalCounts(state.policies.stats)"),null);
});
