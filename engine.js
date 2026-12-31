"use strict";
const stage=(stage,value)=>postMessage({stage,value});
// Authenticated requests go from this tab to the selected official endpoint only.
self.riPost = (url,key,body,timeoutMillis) => {
  if (!["https://api.deepseek.com/chat/completions","https://api.deepseek.com/v1/chat/completions"].includes(url))
    throw Error("Invalid API endpoint");
  const req=new XMLHttpRequest();
  req.open("POST",url,false);
  const budget = Math.max(1000, Number(timeoutMillis) || 90000);
  req.timeout = budget >= 90000 ? 210000 : budget;
  req.setRequestHeader("Accept","application/json");
  req.setRequestHeader("Content-Type","application/json");
  req.setRequestHeader("Authorization","Bearer "+key);
  req.send(body);
  if (req.responseURL && req.responseURL!==url) throw Error("Unexpected destination");
  return JSON.stringify({status:req.status,text:req.responseText,retryAfter:req.getResponseHeader("Retry-After")||""});
};
async function init(){
  stage("正在加载 Python 运行环境…",10);
  const base=new URL("./runtime/",self.location.href).href;
  const nativeFetch=self.fetch.bind(self);
  // GitHub Pages serves the compressed interpreter as a static asset.
  self.fetch=async (input,opts)=>{
    const url=new URL(input instanceof Request?input.url:input,self.location.href);
    if(url.href!==base+"pyodide.asm.wasm")return nativeFetch(input,opts);
    const r=await nativeFetch(base+"python.wasm.gz",opts);
    if(!r.ok)throw Error("Missing WebAssembly");
    const buf=new Uint8Array(await r.arrayBuffer());
    const bytes=buf[0]===31 && buf[1]===139 ?
      new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip")) : buf;
    return new Response(bytes,{headers:{"Content-Type":"application/wasm"}});
  };
  importScripts("./runtime/pyodide.js");
  const archive=fetch("./app.zip?v=21c05e4b068c").then(r=>{if(!r.ok)throw Error("Missing archive");return r.arrayBuffer()});
  const [py,raw]=await Promise.all([loadPyodide({indexURL:base}),archive]);
  self.fetch=nativeFetch;
  stage("正在启动文档解析和分析模块…",70);
  py.unpackArchive(new Uint8Array(raw),"zip",{extractDir:"/app"});
  py.runPython("import sys\nsys.path.insert(0, '/app')\nimport bridge");
  stage("正在准备示例资料…",90);
  py.runPython("bridge.start()");
  const bridge=py.pyimport("bridge");
  stage("工作区已就绪",100);
  return bridge;
}
let queued=false;
function tick(bridge){
  if(queued||!bridge.has_pending())return;
  queued=true;
  setTimeout(()=>{
    queued=false;
    try {bridge.run_next();tick(bridge)}
    catch {postMessage({failure:"当前分析中断，请重新打开体验页。"})}
  },50);
}
const ready=init().catch(()=>{postMessage({failure:"工作台初始化失败。请检查网络，用新版 Edge 或 Chrome 刷新重试。"});return null});
self.onmessage=async ({data:{id,method,body}})=>{
  const bridge=await ready;
  if(!bridge)return;
  try{
    const reply=bridge.request(method,body);
    postMessage({id,reply,stopped:method==="stop"&&JSON.parse(reply).status===200});
    tick(bridge);
  }catch{
    postMessage({id,reply:JSON.stringify({status:500,body:{error:"操作失败，请重试。"}})});
  }
};
