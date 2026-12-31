// 离线测试。运行 node workbench/tests/test_policy_intake.cjs 即可，无需安装额外包。
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const code = fs.readFileSync(path.join(__dirname, "../web/policy-intake.js"),"utf8");
const extract = vm.runInNewContext(code+"\npolLocalRead", {});
const read = (text, filename="")=>extract({text,filename,kind:filename?"DOCX":"文本"});
let tested = 0;
function check(source, expected, conflicts=[], filename="") {
  const result = read(source,filename);
  for (const [k,v] of Object.entries(expected))
    assert.equal(result.fields[k]?.value || "", v, k+" in "+source.slice(0,96)+" | "+JSON.stringify(result.fields[k]));
  assert.deepEqual(Object.keys(result.conflicts).sort(),conflicts.sort());
  tested++;
}

check("数字资产保管办法\n某城市银行　城银发〔2025〕48号\n科技部于2025年5月3日印发，自2025年6月1日起施行，原规章同时废止。",{
 title:"数字资产保管办法",issuer:"科技部",number:"城银发〔2025〕48号",date:"2025-05-03",
 effective:"2025-06-01",version:"",until:"",status:""} ,[],"01 测试材料.docx");
check("# 《信息安全指引》（2025年修订版）\n责任部门：信息安全部　版本号：V2.1　文号：安管〔2025〕10号　发布日期：二〇二五年十二月三十一日\n本指引自发布之日起执行。",{
 title:"信息安全指引",version:"V2.1",issuer:"信息安全部",number:"安管〔2025〕10号",date:"2025-12-31",effective:"2025-12-31"});
check("## 交易管理制度\n| 制度版本 | v3.0 |\n| 责任部门 | 稽核处 |\n| 业务标签 | 支付清算、稽核 |\n| 生效日期 | ２０２４／２／２９ |",{
 version:"v3.0",issuer:"稽核处",topic:"支付清算、稽核",effective:"2024-02-29"});
check("标题\n数据运维规程\n归口管理部门\n信息管理处\n发文字号\n甲字〔2026〕21号\n发布日期\n2026.5.6\n本规程自印发之日起施行。",{
 title:"数据运维规程",issuer:"信息管理处",number:"甲字〔2026〕21号",date:"2026-05-06",effective:"2026-05-06"});
check("项目运营办法\n第一条 适用于各分支机构。数字中心与合规部联合印发。\n第二条 本办法自2025年11月21日施行，原《项目运营办法》同时废止。",{
 issuer:"数字中心与合规部",effective:"2025-11-21",until:"",status:""});
check("第一条 合同自2026年1月3日起生效。\n第二条 按照《支付规则》，自2026年9月9日起实施。\n首次投诉的答复应于2026年3月1日发布。",{
 title:"",date:"",effective:"",issuer:"",version:"",number:"",status:""});
check("项目分级办法（征求意见稿）\n拟自2026年2月1日施行。\n旧版于2020年3月1日发布，原制度同时废止。",{status:"草案",effective:"",date:"",until:""});
check("预算管理细则\n生效日期：2025-01-01\n本细则于2025年3月1日起施行。\n本细则由财会管理部负责解释。",{effective:"",issuer:"财会管理部"},["effective"]);
check("版本：V1\n版本：V2\n生效日期：2025年2月29日\n发布日期：2025-02-28",{effective:"",date:"2025-02-28",version:""},["version"]);
check("印发日期：2025年4月30日\n效力状态：现行有效\n生效日期：2025/7/3\n失效日期：2025/7/2",{status:"",until:"",effective:""},["effective","until"]);
check("第十三条 本制度自2024年7月2日生效。自2027年7月2日失效。",{effective:"2024-07-02",until:"2027-07-02",status:""});
check("材料保管规程\n原规章于2019-04-01印发，2020-01-01施行。\n第一条 本规程由法规部印发。\n第二条 归档日期仅在操作台登记。",{date:"",issuer:"法规部",effective:""});
check("内审抽查实施方案\n本方案由内审部和风险部联合发布。\n原内审〔2019〕12号同时废止。",{issuer:"内审部和风险部",status:"",number:"",until:""});
check("第一条 定期清点经办人员签收记录，确保原始凭证完整。",{title:"审计复核流程_V3.0",version:"V3.0",date:"",status:""},[],"审计复核流程_V3.0.docx");
check("文件名称：业务授权规则\n制度版本：第二版\n责任部门：管理部\n生效日期：待定\n失效日期：长期有效",{title:"业务授权规则",version:"第二版",issuer:"管理部",effective:"",until:""});
check("第一条 本办法适用财务管理。\n第二条 本办法自二〇二六年十一月二十日起施行。",{effective:"2026-11-20"});
check("空白制度\n效力状态：已废止\n原规〔2021〕6号已废止。",{status:"已失效",number:"",date:""});
check("版本：未注明\n第一条 资料按期保管。\n"+"限".repeat(119000), {version:"",date:"",issuer:"",title:""});
console.log(tested+" local intake cases passed");
