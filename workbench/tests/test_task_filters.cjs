"use strict";
// Exercise the real row filters and labels using only in-memory projects.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const vm=require("node:vm");
const source=name=>readFileSync(join(__dirname,"..","web",name),"utf8");
const studio=source("studio.js");
const matrix=source("matrix.js");
const trends=source("trends.js");

function task(code, overrides={}) {
  return {
    id:"id-"+code, code, title:"核对记录 "+code, owner:"运营部",
    source:{batch:"batch",code:"R-001",row:"G-001",regulation:"测试办法",level:"高"},
    dimension:"制度", due:"2027-01-08", priority:"高", progress:0, status:"待处理", ...overrides,
  };
}
function queue(){
  const done={status:"已完成",progress:100,verification:{verdict:"通过"}};
  const projects=[
    {id:"loan",title:"贷款项目",work:[
      task("T-001",{due:"2027-01-01"}),
      task("T-002",{priority:"中"}),
      task("T-003",done),
      task("T-004",{taskReview:{kind:"review"}}),
    ]},
    {id:"pay",title:"代扣项目",work:[
      task("T-011"),
      task("T-012",{priority:"低"}),
      task("T-013",{taskReview:{kind:"history"}}),
      task("T-014",{taskReview:{kind:"history"},...done}),
    ]},
  ];
  const nodes={dlg:{addEventListener(){}},screen:{},"ti-results":{}};
  const context=vm.createContext({
    projects,pmLookup:()=>null,motionIn(){},
    document:{getElementById:id=>nodes[id],querySelector:()=>({content:"",focus(){}}),addEventListener(){}},
    railMobile:{addEventListener(){}},window:{addEventListener(){}},
  });
  const run=code=>vm.runInContext(code,context);
  run(source("task-flow.js"));
  run(matrix);
  run(trends);
  run(studio.slice(0,studio.lastIndexOf("boot();")));
  run('current="tasks";state={projects,today:"2026-12-31"};');
  const show=fields=>{
    context.fields=fields;
    return run("tiReset();Object.assign(taskFields,fields);taskResults(taskQueue())");
  };
  show.click=async(action,id)=>{
    await context.act(action,id);
    return nodes["ti-results"].innerHTML;
  };
  return show;
}
function visible(html){
  return [...html.matchAll(/data-row="id-([^"]+)"/g)].map(m=>m[1]).sort();
}
function recommended(html){
  return [...html.matchAll(/<a href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g)]
    .filter(([, ,body])=>body.includes("建议先办")).map(([,href])=>href);
}
function scope(html,key){
  const button=[...html.matchAll(/<button\b([^>]*)>([^<]*)<\/button>/g)].find(([,attrs])=>
    attrs.includes('data-do="ti-scope"')&&attrs.includes('data-id="'+key+'"'));
  assert.ok(button,"missing scope "+key);
  return {selected:button[1].includes('aria-pressed="true"'),count:Number(button[2].match(/\d+$/)?.[0])};
}

test("搜索高优先级仅展示当前的高优先级记录，不混入其他来源或普通优先级",()=>{
  const html=queue()({term:"高优先级"});
  assert.deepEqual(visible(html),["T-001","T-003","T-011"]);
  assert.deepEqual(scope(html,"active"),{selected:true,count:3});
  assert.doesNotMatch(html,/建议先办/);
});

test("当前范围搜到待核对编号，能自动切到待核对并展示唯一命中",()=>{
  const html=queue()({scope:"active",term:"T-004"});
  assert.deepEqual(scope(html,"review"),{selected:true,count:1});
  assert.deepEqual(visible(html),["T-004"]);
  assert.doesNotMatch(html,/建议先办/);
});

test("项目筛选后，建议先办也只指向选中的项目",()=>{
  const show=queue();
  assert.deepEqual(recommended(show({})),["#tasks/loan/id-T-001"]);
  const html=show({project:"pay"});
  assert.deepEqual(visible(html),["T-011","T-012"]);
  assert.doesNotMatch(html,/#tasks\/loan\//);
  assert.deepEqual(recommended(html),["#tasks/pay/id-T-011"]);
});

test("快捷筛选高优先级未完成后，各来源计数与列表一致，切换来源保留筛选",async()=>{
  const show=queue();
  const all=show({});
  assert.equal(scope(all,"active").count,5);
  assert.equal(scope(all,"all").count,8);
  const high=await show.click("ti-pick","high");
  assert.deepEqual(scope(high,"active"),{selected:true,count:2});
  assert.equal(scope(high,"all").count,4);
  assert.equal(scope(high,"review").count,1);
  assert.equal(scope(high,"history").count,1);
  assert.deepEqual(visible(high),["T-001","T-011"]);
  const switched=await show.click("ti-scope","all");
  assert.deepEqual(scope(switched,"all"),{selected:true,count:4});
  assert.deepEqual(visible(switched),["T-001","T-004","T-011","T-013"]);
});

test("全部记录应用高优先级未完成，排除当前和历史中已通过验证的工作",()=>{
  const show=queue();
  assert.deepEqual(visible(show({pick:"high",scope:"all"})),["T-001","T-004","T-011","T-013"]);
  const pay=show({project:"pay",pick:"high",scope:"all"});
  assert.deepEqual(visible(pay),["T-011","T-013"]);
  assert.equal(scope(pay,"active").count,1);
  assert.deepEqual(scope(pay,"all"),{selected:true,count:2});
});

test("收起筛选后仍看得见部门与优先级，重置后恢复清单",()=>{
  const list=queue();
  const html=list({more:false,owner:"运营部",priority:"低"});
  assert.deepEqual(visible(html),["T-012"]);
  assert.match(html,/class="ti-applied">运营部　·　低优先级/);
  const reset=list({});
  assert.doesNotMatch(reset,/class="ti-applied"/);
  assert.deepEqual(visible(reset),["T-001","T-002","T-003","T-011","T-012"]);
});
