"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {readFileSync}=require("node:fs");
const {join}=require("node:path");
const vm=require("node:vm");
const read=name=>readFileSync(join(__dirname,"..","web",name),"utf8");

function drawer(){
  const nodes={dlg:{addEventListener(){}},screen:{}};
  const ctx=vm.createContext({nodes,
    location:{hash:"#tasks"},
    document:{getElementById:id=>nodes[id],querySelector:()=>({content:""}),querySelectorAll:()=>[],
      addEventListener(){}},
    window:{addEventListener(){}},pmBatches:()=>[],railMobile:{addEventListener(){}},riAsk:null,riSide:"",
    readingTarget:"",riRenderMessage:a=>a.answer});
  const run=s=>vm.runInContext(s,ctx);
  run(read("trends.js"));
  run(read("assistant-ui.js"));
  const studio=read("studio.js");
  run(studio.slice(0,studio.lastIndexOf("boot();")));
  run(`state={files:[{id:"a",title:"制度",module:"internal",displayVersion:"V1"}],
    questions:[],projects:[],studies:[],model:{configured:false}};
    current="internal";qa.key=qaKey();qaRender=()=>{};`);
  return run;
}

test("关闭侧栏、切页再返回，保留临时查询和输入内容",()=>{
  const run=drawer();
  run('query="接着问";reply={id:"quick",transient:true};qaRemember();resetChat();current="tasks";qaRestore()');
  assert.equal(run("query"),"");
  assert.equal(run("reply"),null);
  run('query="另一个页面";qaRemember();resetChat();current="internal";qaRestore()');
  assert.equal(run("reply.id"),"quick");
  assert.equal(run("query"),"接着问");
  assert.equal(run('syncQuestions(reply);state.questions.length'),0);
});
test("资料与自由讨论的范围、条款和对话互相隔离，切回可继续",()=>{
  const run=drawer();
  run('selectIds.add("a");riAsk={sid:"s",quote:"原句"};state.questions=[{id:"old"},{id:"free"}];reply={id:"old"};qaSwitch(true)');
  assert.equal(run("general"),true);
  assert.equal(run("selectIds.size"),0);
  assert.equal(run("riAsk"),null);
  assert.equal(run("reply"),null);
  run('reply={id:"free"};qaSwitch(false)');
  assert.equal(run("riAsk.quote"),"原句");
  assert.equal(run('[...selectIds].join()'),"a");
  assert.equal(run("reply.id"),"old");
  assert.equal(run("qaSwitch(true);reply.id"),"free");
});
test("删除原件后不会从缓存恢复失效的选择或答案",()=>{
  const run=drawer();
  run('selectIds.add("a");reply={id:"old",transient:true};qaSwitch(true);state.files=[];qaSwitch(false)');
  assert.equal(run("selectIds.size"),0);
  assert.equal(run("reply"),null);
});
test("异步回答只回到原页面和原范围",()=>{
  const run=drawer();
  run('const prev={scope:chatScope()};qaRemember();resetChat();current="tasks";qaRestore();qaRememberAnswer(prev,{id:"delayed",module:"internal",ids:[],transient:true})');
  assert.equal(run("reply"),null);
  assert.equal(run('current="internal";qaRestore();reply.id'),"delayed");
});
test("记录卡片转义标题、打开原件，0 份时可以直接跳到上次有上传的日期",()=>{
  const run=drawer();
  const html=run(`reply={id:"one",model:"本机记录",transient:true,inventory:{count:1,offset:0,summary:"1 份"},
    question:"列文件",citations:[{ref:"a",text:"入库时间 2026-12-30",title:"<测试>",center:"内规"}]};answerHTML(reply)`);
  assert.match(html,/data-do="material" data-id="a".*&lt;测试&gt;/s);
  assert.doesNotMatch(html,/<测试>|存为交付物/);
  assert.match(run('reply.citations=[];reply.inventory={lastDay:"2026-12-30",count:0,summary:"0 份"};qaCatalogAnswer(reply)'),/查看 2026-12-30 的清单/);
});

function tasks(){
  const run=drawer();
  run('current="tasks";state.today="2026-12-31"; state.projects=['+
    '{id:"bank",title:"代扣项目",business:"公用事业费代扣",work:[]},'+
    '{id:"loan",title:"贷款项目",business:"经营贷款",work:[]}];'+
    'function add(p,code,owner,priority,due,extra={}){state.projects[p].work.push({code:"T-"+code,id:"w"+code,owner,priority,due,title:"任务"+code,status:"待处理",...extra})}'+
    'add(0,"007","运营管理部","高","2027-01-09");add(0,"003","运营管理部","中","2027-01-02");'+
    'add(1,"005","运营管理部","低","2027-01-03");add(1,"006","运营管理部","高","2027-01-04");'+
    'add(1,"008","其他部门","高","2026-12-09");add(1,"009","运营管理部","高","2027-01-01",{status:"已完成"});'+
    'add(1,"010","运营管理部","高","2026-12-29",{taskReview:{kind:"review"}});'+
    'add(1,"022","运营管理部","高","2026-12-29",{taskReview:{kind:"history"}});'+
    'function search(question,extra={}){const q={module:current,question,ids:[],project:"",parent:reply?.id||"",task:"",general:false,...extra};const view=qaTaskPlan(q,state,reply);if(view)reply={id:"old",taskView:view};return view?.answer}');
  return run;
}
test("跨项目统计后只改项目和优先级，保留表格列并按建议日期排序",()=>{
  const run=tasks();
  const count=run('search("两个项目合起来，运营管理部还有几项没做完？排除历史和待核对，列高优先级的编号。")');
  assert.match(count,/未完成 4 项.*高优先级 2 项.*T-006.*T-007/);
  assert.doesNotMatch(count,/008|009|010|022/);
  const one=run('search("那这四项里只看代扣项目，按建议截止日从早到晚排。表格就两列，编号和日期。")');
  assert.equal(one,"| 编号 | 日期 |\n| --- | --- |\n| T-003 | 2027-01-02 |\n| T-007 | 2027-01-09 |");
  const other=run('search("换成贷款项目，还是这两列。")');
  assert.match(other,/T-005[\s\S]*T-006/);
  assert.doesNotMatch(other,/T-003|T-007|任务/);
  assert.equal(run('search("只要高优先级的呢？")'),"| 编号 | 日期 |\n| --- | --- |\n| T-006 | 2027-01-04 |");
});
test("任务汇总限定资料范围，开放问题和写作交回模型",()=>{
  const run=tasks();
  assert.equal(run('search("运营管理部有几项未完成任务？只给数字",{project:"bank"})'),"2");
  assert.equal(run('search("运营管理部有几项未完成任务？只给数字",{ids:["loan"]})'),"2");
  for(const opts of [{ids:["unrelated"]},{module:"external"},{general:true},{deep:true},{clause:{sid:"1"}}]){
    assert.equal(run('search("当前任务还有多少？",'+JSON.stringify(opts)+')'),undefined);
  }
  for(const q of ["评价这几个项目，哪些风险最大？","哪些任务应该合并？","帮我写一段微信提醒","我上传的资料有哪些？","T-007 还有几项要交？"]){
    assert.equal(run("search("+JSON.stringify(q)+")"),undefined);
  }
});
test("没有命中安全的统计时不擅自报告全项目总计",()=>{
  const run=tasks();
  assert.equal(run('search("市场财务部还有几项任务？")'),undefined);
  assert.equal(run('search("运营管理部有几项逾期任务？只给数字")'),"0");
});

test("统计保留补集、当前部门和字段，排除名称里的歧义词",()=>{
  const run=tasks();
  run('add(1,"101","风险管理部","中","2027-01-06")');
  assert.equal(run('search("风险管理部现在有多少项未完成任务？只给数字")'),"1");
  assert.equal(run('search("只算运营管理部有多少项任务？")'),"运营管理部，当前未完成 4 项。");
  assert.match(run('search("这四项中有几项高优先级？")'),/其中高优先级 2 项/);
  const answer=run('search("剩下的按截止日期排序，表格只给编号和日期。")');
  assert.match(answer,/T-003[\s\S]*T-005/);
  assert.doesNotMatch(answer,/T-007|T-006/);
  assert.equal(run('search("那只给编号就行")'),"T-003、T-005");
  assert.equal(run('search("换个话题，几颗糖能分给几个孩子？")'),undefined);
});
test("发送前发现文件上下文变成项目资料会丢弃预览，不运行模型",async()=>{
  const run=drawer();
  run('const apiCalls=[];api=async (action,body)=>{apiCalls.push(action);return {plan:"p",scope:{modules:{"任务":1}}}}');
  await assert.rejects(run('qaScopedPlan({readCheck:{refs:["a"]}},{question:"这份文件第几条？"})'),/没有定位/);
  assert.equal(run("apiCalls.join()"),"ask,discard");
  assert.equal(run('qaPlanMatches({plan:"p",scope:{reading:[{title:"制度 · V1"}]}},{refs:["a"]})'),true);
  assert.equal(run('qaReadingCheck({general:true,question:"第几条？"},{readRefs:["a"]})'),null);
});
test("按已有任务表追问不改写用户原话，只提交本次选中的行标识",async()=>{
  const run=tasks();
  run('reply={id:"in-tab",taskView:{serverParent:"saved",refs:[{id:"w003"}]}};inChat=()=>true');
  const wire=await run('qaPrepare({input:{question:"这一个要提供什么证明？",module:"tasks",ids:[],parent:reply.id,mode:"ai"}})');
  assert.equal(wire.wire.question,"这一个要提供什么证明？");
  assert.equal(wire.wire.multiTurn,true);
  assert.equal(wire.wire.parent,"saved");
  assert.equal(wire.wire.taskSelection.join(),"w003");
});
test("复制时只移除已核对的出处标签，核对面板对原始字段做转义",()=>{
  const run=drawer();
  assert.equal(run('qaCopyBody({answer:"按约办理 [S1]。保留原符号 [S9]",citations:[{eid:"S1"}]})'),"按约办理。保留原符号 [S9]");
  const view=run('qaProofDetails({question:"要交什么证明？",citations:[{ref:"p",text:"已核对",loc:"T-001"}],scope:{taskCards:[{code:"T-001",proof:"<材料>",acceptance:"确认"}]}})');
  assert.match(view,/&lt;材料&gt;/);
  assert.doesNotMatch(view,/<材料>/);
});

test("部门统计显示真实合计并排除历史、已完成和待核对任务",()=>{
  const run=tasks();
  const grouped=run('search("把各部门未完成任务按部门统计，当前有几项？")');
  assert.equal(grouped,"| 责任方 | 未完成 |\n| --- | --- |\n| 运营管理部 | 4 |\n| 其他部门 | 1 |\n| 合计 | 5 |");
  assert.equal(run('reply.taskView.rows.length'),5);
  const reverse=run('search("按部门统计未完成任务，从少到多，不要合计")');
  assert.match(reverse,/其他部门[\s\S]*运营管理部/);
  assert.doesNotMatch(reverse,/合计/);
});

test("模型没有完整文字时优先呈现已定位的任务证明和标准，原记录不变",()=>{
  const run=drawer();
  run('const a={fallback:true,transient:true,answer:"模型没有返回完整答复。\\n\\n大段无关内容",scope:{taskCards:[{code:"T-009",title:"验收",proof:"修订件或批复。",acceptance:"确认日期。"}]},citations:[{loc:"T-009",eid:"S3"}]}');
  assert.match(run('qaPresentedAnswer(a).notice'),/模型没有返回完整答复。.*未自动重试/);
  assert.equal(run('qaPresentedAnswer(a).model'),"本机任务卡");
  assert.equal(run('qaCopyBody(a)'),"T-009 · 验收\n需提交修订件或批复。\n\n验收时需核对\n确认日期。");
  assert.equal(run('qaProofDetails(qaPresentedAnswer(a))'),"");
  assert.match(run('a.answer'),/大段无关内容/);
  assert.match(run('qaCopyBody({...a,citations:[{loc:"T-010"}]})'),/大段无关内容/);
  assert.match(run('qaCopyBody({...a,scope:{taskCards:[...a.scope.taskCards,...a.scope.taskCards]}})'),/大段无关内容/);
});
test("草稿只去掉直呼职务的占位称呼，保留指定称呼和建议安排说明",()=>{
  const run=drawer();
  run('const d={draft:true,question:"给负责人写条微信，别像公文",answer:"负责人，请带上表格。"}');
  assert.equal(run('qaCopyBody(d)'),"请带上表格。");
  assert.equal(run('qaCopyBody({...d,answer:"林负责人，请带上表格。"})'),"林负责人，请带上表格。");
  assert.equal(run('qaCopyBody({...d,draft:false})'),"负责人，请带上表格。");
  assert.match(run('qaTaskCaveat({scope:{taskCards:[{suggested:true}]},citations:[{}],answer:"截止 2027-01-03。" })'),/建议/);
  assert.equal(run('qaTaskCaveat({scope:{taskCards:[{suggested:false}]},citations:[{}],answer:"截止 2027-01-03。" })'),"");
});
test("较长等待显示已用秒数，停止时优先显示停止状态",()=>{
  const run=drawer();
  assert.match(run('chatStatus({started:Date.now()-10300})'),/10 秒/);
  assert.match(run('chatStatus({stopping:true,started:Date.now()-10300})'),/正在停止/);
});

test("改分组后口语化更换优先级，无需再次询问或提交整张表",()=>{
  const run=tasks();
  run('search("把各部门未完成任务按部门统计，当前有几项？")');
  assert.match(run('search("那换成按优先级呢？")'),/高 \| 3 \|[\s\S]*中 \| 1 \|[\s\S]*低 \| 1/);
  assert.match(run('search("就看高的，分项目算，别算历史。")'),/经营贷款 \| 2 \|[\s\S]*公用事业费代扣 \| 1 \|[\s\S]*合计 \| 3/);
  assert.equal(run('search("那中等的呢？")'),"| 项目 | 未完成 |\n| --- | --- |\n| 公用事业费代扣 | 1 |\n| 合计 | 1 |");
  assert.match(run('search("那低的呢？")'),/经营贷款 \| 1/);
  assert.equal(run('search("那为什么高的多？")'),undefined);
});
test("纯核对的否定要求不会触发付费分析，界面保留原问题",async()=>{
  const run=drawer();
  run('const literalQuery="现在我只要这份第二条的原文，不要解释。";const req={question:literalQuery,mode:"ai",multiTurn:true}; const calls=[];api=async (k,p)=>{calls.push([k,p]);return {transient:true,model:"本机全文核对",answer:"摘录",citations:[{title:"本行办法",loc:"第二条",text:"摘录"}]}}');
  const local=await run('qaScopedPlan({},req)');
  assert.equal(local.question,run("literalQuery"));
  assert.equal(run('calls.length'),1);
  assert.equal(run('calls[0][1].question.includes("解释")'),false);
  assert.equal(run('qaExactRequest({...req,question:"第二条原文是什么？不要分析，再把你漏掉的限定词指出来。"})'),"");
  assert.equal(run('qaExactRequest({...req,general:true})'),"");
});
test("引用并追问适用限定时，必须有同文件同位置的文本才能继续解释",async()=>{
  const run=drawer();
  run('const req={question:"第二条真的这么写吗？逐字引一句，再把你漏掉的限定词点出来。",mode:"ai",parent:"prev",multiTurn:true}; const ref={title:"办法",loc:"第6段 · 第二条",text:"第二条  本项不适用。"}; const local={model:"本机全文核对",citations:[ref]};const plan={plan:"p",kind:"ask",preview:[{sourceText:true,input:{evidence:[{...ref,title:"办法 · V1",text:"第二条 本项不适用。"}]}}]};const calls=[];api=async(k,p)=>{calls.push([k,p]);return p.multiTurn?local:plan}');
  assert.equal((await run('qaScopedPlan({},req)')).plan,"p");
  assert.equal(run('calls[1][1].question===req.question && calls[1][1].parent===req.parent'),true);
  assert.equal(run('qaCompoundLookup({...req,mode:"local"},local)'),false);
  assert.equal(run('qaCompoundLookup({...req,question:"把第二条的原话贴出来，不要解释。"},local)'),false);
  for(const modification of [{title:"另一份"},{loc:"第3段"},{text:"另一句"}]){
    run('plan.preview[0].input.evidence=[{...ref,...'+JSON.stringify(modification)+'}]');
    const declined=await run('qaScopedPlan({},req)');
    assert.equal(declined.partial,true);
    assert.equal(run('calls.at(-1)[0]'),"discard");
  }
  assert.equal(run('calls.some(c=>c[0]==="run")'),false);
});
test("法律适用的概括不应掩盖已引用的对象限定，拷贝仍带原句",()=>{
  const run=drawer();
  run('const a={mode:"ai",answer:"不适用。第二条写明甲方为承租人不在范围内。",question:"一句话说明是否适用。",citations:[{loc:"第6段 · 第二条",text:"第二条 以甲方为承租人的短期租赁、其他业务，不适用本办法。"}]}');
  assert.match(run('qaCopyBody(a)'),/^不适用，第二条写明.+\n\n第二条的原文限定为“以甲方为承租人的短期租赁”。/);
  assert.equal(run('qaScopeLimit({...a,answer:"第二条明确以甲方为承租人的短期租赁不适用。" })'),"");
  assert.equal(run('qaScopeLimit({...a,citations:[]})'),"");
});

test("完整筛选数不受检索编号截断影响，重开历史仍显示筛选对象",()=>{
  const run=tasks();
  run('reply={id:"x",scope:{references:Array(24).fill("T-003"),selectedTasks:Array(26).fill({code:"T-003",title:"<核验>"})}}');
  assert.equal(run("qaScopeText()"),"上轮筛选 · 26 项任务");
  const details=run("qaSelectionDetails(reply)");
  assert.match(details,/上轮筛选 · 26 项任务.*&lt;核验&gt;.*另有 14 项/s);
  assert.doesNotMatch(details,/<核验>/);
  assert.equal(run('reply.focusCodes=["T-003"];qaScopeText()'),"正在讨论 · T-003");
  assert.equal(run('qaSelectionDetails({})'),"");
});
test("空表后追问指代任务不会意外改查全部项目，明确编号仍可切换",async()=>{
  const run=tasks();
  run('reply={id:"empty",taskView:{serverParent:"",refs:[],filter:{period:"late",owners:["运营管理部"]}}};inChat=()=>true');
  await assert.rejects(run('qaPrepare({input:{question:"这几项谁负责？",module:"tasks",ids:[],parent:reply.id,mode:"ai"}})'),/上一轮没有匹配的任务/);
  const req=await run('qaPrepare({input:{question:"那改问 T-003 谁负责？",module:"tasks",ids:[],parent:reply.id,mode:"ai"}})');
  assert.equal(req.wire.question,"那改问 T-003 谁负责？");
  assert.equal(req.wire.taskSelection,undefined);
});

test("这几项是指代，不把解释性追问当作询问数量",()=>{
  const run=tasks();
  run('search("运营管理部几项任务未完成？")');
  for(const q of ["那几项谁负责？","这几项该交什么？","前几项能不能合并？","那几项怎么排才能省时间？","这几项有什么区别？"]){
    assert.equal(run("search("+JSON.stringify(q)+")"),undefined,q);
  }
  assert.match(run('search("这几项里有几项高优先级的？")'),/高优先级 2 项/);
});

test("单问某优先级无论语序都只查对应任务，数量、链接和后续引用一致",()=>{
  for(const [p,n] of [["高",3],["中",1],["低",1]]){
    const run=tasks();
    for(const q of ["目前有多少项"+p+"优先级任务？只要数字。",p+"优先级任务有几项？只给我一个数字。","未完成任务中，优先级为"+p+"的有多少？只输出数量。","现在有几项是"+p+"优先级的任务？只给数字。"]){
      assert.equal(run('reply=null;search('+JSON.stringify(q)+')'),String(n));
      assert.equal(run('reply.taskView.rows.length'),n);
      assert.equal(run('reply.taskView.rows.every(r=>r.t.priority==="'+p+'")'),true);
    }
  }
});
test("零条后仍能改条件，沿用数字格式，换成编号后不再只报数字",()=>{
  const run=tasks();
  assert.equal(run('search("其他部门有多少项低优先级任务？只要数字。")'),"0");
  assert.equal(run('reply.taskView.rows.length'),0);
  assert.equal(run('search("那高的呢？")'),"1");
  assert.equal(run('search("列出编号")'),"T-008");
});

test("空板块仍可看全部问答，切换只影响对话列表，不修改提问范围",()=>{
  const run=drawer();
  run('state.questions=[{id:"other",module:"home",question:"<跨板块提问>",model:"演示",created:"2026-12-31T10:00:00"}];current="tasks"');
  const here=run('qaHistoryView()');
  assert.match(here,/本板块 · 0[\s\S]*全部问答 · 1/);
  assert.match(here,/本板块还没有保存的问答/);
  assert.doesNotMatch(here,/跨板块提问/);
  const globalList=run('qaHistoryView(true)');
  assert.match(globalList,/&lt;跨板块提问&gt;/);
  assert.match(globalList,/data-do="load-answer" data-id="other"/);
  assert.equal(run('current'),"tasks");
  assert.equal(run('state.questions.length'),1);
  assert.equal(run('reply'),null);
});

test("一起问数量和建议先办时按看板顺序回答，后续只保留所指任务",()=>{
  const run=tasks();
  const first=run('search("我手上还有几个没完成的任务，最先办哪件？")');
  assert.match(first,/未完成 5 项[\s\S]*建议先办 T-008[\s\S]*已逾期/);
  assert.equal(run("reply.taskView.rows.length"),1);
  assert.match(run('search("那第二件呢？")'),/第 2 项 T-006/);
  assert.match(run('search("接下来呢？")'),/第 3 项 T-007/);
  assert.match(run('search("今天应该优先推进哪些任务？")'),/建议先办 T-008/);
  assert.match(run('search("那我先办哪件？")'),/建议先办 T-008/);
  assert.match(run('search("运营管理部还有多少任务，只给数字")'),/^4$/);
  assert.match(run('search("先做哪个？")'),/建议先办 T-006/);
  assert.doesNotMatch(run('search("谁负责的任务先做哪个？")')||"",/建议先办/);
  assert.equal(run('search("通知一下先做哪个任务")'),undefined);
  assert.equal(run('search("最先办哪件？",{general:true})'),undefined);
});
