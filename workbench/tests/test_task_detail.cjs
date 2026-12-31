"use strict";
// Exercise the actual task view and dialog actions with in-memory records only.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const vm=require("node:vm");
const source=readFileSync(join(__dirname,"..","web","studio.js"),"utf8");
function taskView(){
  const nodes={dlg:{addEventListener(){}},screen:{}};
  const context=vm.createContext({
    nodes,
    document:{getElementById:id=>nodes[id],querySelector:()=>({content:""}),addEventListener(){}},
    railMobile:{addEventListener(){}},window:{addEventListener(){}},trTaskHint:()=>"",pmLookup:()=>null,
    events:[],
  });
  const run=code=>vm.runInContext(code,context);
  run(readFileSync(join(__dirname,"..","web","task-flow.js"),"utf8"));
  run(source.slice(0,source.lastIndexOf("boot();")));
  run('var task={id:"t",code:"T-001",title:"R-001 检查日期",origin:"差异建议",owner:"部门甲",status:"待处理",progress:0,historyCount:0,note:"原进展",priority:"高",due:"2027-02-11",source:{title:"检查日期",code:"R-001",row:"G-001",external:"ext",batch:"b",advice:"调整检查日。",requirement:"两日期取较早日期执行",current:"D12345678901234567890 P0007 规定旧期限"},next:"调整检查日。",evidence:"能够证明该项差距已整改的制度原文或执行记录",acceptance:"调整检查日"};');
  run('var p={id:"p",rev:3,title:"贷款项目",work:[task]};activeProject=p.id;current="tasks";state={projects:[p],files:[{id:"D12345678901234567890",title:"内规甲"}],model:{configured:true,model:"model",generation:2},today:"2026-12-31"};');
  run('var form; modal=(title,body,buttons)=>{form={title,body,buttons}};api=async (name,body)=>{events.push({name,body});if(name==="parse")return {filename:"证明.txt",text:body.text,warnings:[],count:1,length:5,digest:"d"};return []};refresh=async()=>{};route=toast=finishModal=()=>{};');
  run('function fieldNode(id,value){nodes[id]={value,dataset:{},focus(){},setSelectionRange(){},maxLength:120000}}');
  return run;
}
test("旧标准的展示不重复动作，不修改原记录，解析文档可读引用",()=>{
  const run=taskView(), initial=run("JSON.stringify(task)");
  assert.match(run("tiCriteria(task).criteria"),/均按较早日期执行/);
  assert.equal(run("tiCriteria(task).advice"),"");
  assert.match(run("tiCriteria(task).proof"),/条款号/);
  const html=run("taskDetail(task)");
  assert.match(html,/内规甲》第 7 段/);
  assert.doesNotMatch(html,/D12345678901234567890 P0007/);
  assert.match(html,/建议责任方/);
  assert.match(html,/建议截止日/);
  assert.match(html,/查看原始验收要求/);
  assert.equal(run("JSON.stringify(task)"),initial);
  assert.equal(run("taskSuggested({...task,origin:'手动派发'})"),false);
});
test("截图场景保留原始要求并给出转写模板，未填模板不能送验",async()=>{
  const run=taskView();
  run('task.dimension="系统";task.acceptance="系统配置截图或测试记录显示清理策略至少六年，冻结中不清理。";task.evidence="配置变更单及测试截图"');
  assert.equal(run("tiCriteria(task).criteria"),"清理策略至少六年，冻结中不清理。");
  assert.match(run("tiProofTemplate(task)"),/冻结/);
  run('tiProofIntake(p,task,true);fieldNode("pasteText","");fieldNode("uploadProject","p");fieldNode("uploadModule","tasks");fieldNode("attachTask","t")');
  assert.match(run("form.title"),/T-001/);
  assert.doesNotMatch(run("form.body"),/关联任务（选填）/);
  await run('act("ti-proof-template","t")');
  await assert.rejects(run("previewFiles()"),/模板尚未填完/);
  assert.equal(run("events.length"),0);
});
test("归并须指定同依据的接手任务，独立记录核对结论，保留进展",async()=>{
  const run=taskView();
  run('task.taskReview={kind:"review",message:"先核对",targets:["t2"]};p.work.push({...task,taskReview:null,id:"t2",code:"T-002"});fieldNode("ti-decision","merge");fieldNode("ti-reviewer","负责人");fieldNode("ti-reason","核对分工");fieldNode("ti-owner","部门甲");tiReviewEditor("t")');
  assert.match(run("taskDetail(task)"),/核对并记录分工/);
  await assert.rejects(run('tiSaveReview("t")'),/请选择接手/);
  assert.equal(run("events.length"),0);
  run('fieldNode("ti-target","t2")');
  await run('tiSaveReview("t")');
  const {name,body}=run("events[0]");
  assert.equal(name,"resolve-tasks");
  assert.equal(body.rev,3);
  assert.equal(body.project,"p");
  assert.equal(body.confirm,true);
  assert.deepEqual(JSON.parse(JSON.stringify(body.decisions)),[{task:"t",kind:"merge",target:"t2",reviewer:"负责人",reason:"核对分工"}]);
  assert.equal(run("task.note"),"原进展");
});
test("新证明预览仅列本批，选择工作区保存时不发送验证授权",async()=>{
  const run=taskView();
  run('state.files.push({module:"tasks",linkedTask:"t",id:"old",title:"旧记录"},{module:"tasks",linkedTask:"t",id:"new",title:"本期"});task.proofIds=["new"];');
  assert.equal(run("tiLatestProofs(task).map(x=>x.id).join()"),"new");
  run('tiProofIntake(p,task,true);fieldNode("pasteText","已执行的正式记录");fieldNode("uploadProject","p");fieldNode("uploadModule","tasks");fieldNode("attachTask","t")');
  await run("previewFiles()");
  assert.match(run("form.body"),/原证明保留在历史/);
  assert.match(run("form.buttons"),/仅保存到工作区/);
  assert.match(run("form.buttons"),/可能计费/);
  await run('act("ti-local-save","")');
  const {name,body}=run("events[1]");
  assert.equal(name,"intake");
  assert.equal(body.task,"t");
  assert.equal(body.project,"p");
  assert.equal(body.verify,undefined);
  assert.equal(body.consent,undefined);
});

test("提问关联来自当前显示的任务，项目对话、自由讨论和文件范围不会串入默认任务",async()=>{
  const run=taskView();
  assert.equal(run('chatTask()?.code'),"T-001");
  assert.ok(!run('reply={id:"old"};chatTask()'));
  assert.ok(!run('reply=null;general=true;chatTask()'));
  assert.ok(!run('general=false;selectIds.add("d");chatTask()'));
  assert.ok(!run('selectIds.clear();subview="files";chatTask()'));
  run('subview="remediate";rerenderChat=()=>{};fieldNode("asktext","请用两句话解释");reply={id:"answer",task:"t"}');
  await run('act("ask-task","t")');
  assert.equal(run('query'),"请用两句话解释");
  assert.equal(run('reply?.id'),"answer");
});

test("补交证明允许选旧记录，截图须核实，入库仅使用核实后的文字",async()=>{
  const run=taskView();
  run('state.files.push({module:"tasks",linkedTask:"t",id:"old",title:"附件一"});tiProofIntake(p,task,true);uploadState.proofDraft.carry=new Set(["old"]);uploadState.items=[{image:{name:"example.jpg",src:"data:image/jpeg;base64,x",text:"初始"}}];fieldNode("ti-ocr0","核实后的测试记录");fieldNode("ti-confirm0","");fieldNode("upTitle0","测试")');
  await assert.rejects(run("saveFiles()"),/核实文字/);
  assert.equal(run("events.length"),0);
  run("nodes['ti-confirm0'].checked=true");
  await run("saveFiles(true)");
  const captured=run("events");
  assert.equal(captured[0].name,"parse");
  assert.equal(captured[0].body.text,"核实后的测试记录");
  const intake=captured[1].body;
  assert.equal(intake.proofRev,3);
  assert.equal(intake.carryProofs.join(","),"old");
  assert.equal(intake.files[0].text,"核实后的测试记录");
  assert.equal(intake.files[0].digest,"d");
  assert.doesNotMatch(JSON.stringify(intake),/image\/jpeg|初始|base64|example.jpg/);
});
test("已归并任务保留原记录和撤销入口，排除在进度和到期提醒外",async()=>{
  const run=taskView();
  run('task.due="2020-01-01";task.taskReview={kind:"closed",message:"已归并到 T-002",label:"已归并"};task.resolution={kind:"merge",target:"t2",targetCode:"T-002",reviewer:"甲",reason:"同依据"};task.resolutionLog=[task.resolution];p.work.push({...task,id:"t2",code:"T-002",taskReview:null,resolution:null,resolutionLog:[]})');
  assert.equal(run("tiOpen(task)"),false);
  assert.equal(run("tiPicks.done[1](task)"),false);
  assert.equal(run("taskLate(task)"),false);
  assert.equal(run("tiDefault([task])"),"closed");
  assert.match(run('taskDetail(task)'),/前往 T-002/);
  assert.match(run('taskDetail(task)'),/撤销核对/);
  assert.match(run('taskDetail(p.work[1])'),/已归入 1 项历史任务/);
  assert.doesNotMatch(run("taskDetail(task)"),/上传整改证明|更新任务|提交新证明|验证最新证明/);
  await run('tiSaveReview("t","undo",{dataset:{rev:3}})');
  assert.equal(run("events[0].body.decisions[0].kind"),"undo");
});
