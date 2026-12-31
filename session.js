// Each tab has its own interpreter, in memory only.
(() => {
  const views = new Map();
  window.riViewState = {
    setItem: (k,v)=>views.set(k,String(v)),
    removeItem: k=>views.delete(k),
    getItem: k=>views.get(k) ?? null
  };
  const pending = new Map();
  const worker = new Worker("./engine.js?v=cece864053e0");
  let next = 0, failure = "", resources;
  const json = (data, status) => new Response(JSON.stringify(data), {
    status, headers: { "Content-Type": "application/json; charset=utf-8" }
  });
  function fail(message) {
    failure = message;
    for (const resolve of pending.values()) resolve(json({error:message},503));
    pending.clear();
    worker.terminate();
  }
  const bytes = (s) => {
    const bin = atob(s);
    const out = new Uint8Array(bin.length);
    for(let i=0;i<bin.length;i++) out[i]=bin.charCodeAt(i);
    return out;
  };
  async function resource(name) {
    if (!resources) resources = fetch('./pdfjs/resources.json').then(r => {
      if (!r.ok) throw Error("无法加载 PDF 字体资源");
      return r.json();
    }).catch(e=>{ resources=null;throw e; });
    const data=(await resources)[name];
    if (!data) throw Error("缺少 PDF 字体资源");
    return bytes(data);
  }
  window.RiCMapReader = class {
    async fetch({name}) {
      return { cMapData:await resource("cmaps/"+name+".bcmap"), isCompressed:true, compressionType:1 };
    }
  };
  window.RiFontReader = class {
    fetch({filename}) {return resource("standard_fonts/"+filename);}
  };
  worker.onerror = () => fail("加载失败，请检查网络后重新打开。如使用内置浏览器，请改用新版 Edge 或 Chrome。");
  worker.onmessage = ({data}) => {
    if (data.failure) return fail(data.failure);
    if (data.stage) {
      const label = document.getElementById('ri-boot-status');
      const progress = document.getElementById('ri-load');
      if(label) label.textContent=data.stage;
      if(progress) progress.value=data.value;
      return;
    }
    const done=pending.get(data.id);
    if(!done)return;
    pending.delete(data.id);
    try {
      const reply=JSON.parse(data.reply);
      done(typeof reply.base64 === "string" ? new Response(bytes(reply.base64),{
        status:reply.status,headers:{"Content-Type":reply.mime||"application/octet-stream",
        "Content-Disposition":"attachment; filename*=UTF-8''"+encodeURIComponent(reply.filename||"RegInsight.txt")}
      }) : json(reply.body,reply.status));
      if(data.stopped) fail("本次体验已结束，请刷新页面。");
    } catch {
      done(json({error:"返回内容无法读取，请重试。"},500));
    }
  };
  window.riRequest = function(method, opts) {
    if(failure)return Promise.resolve(json({error:failure},503));
    const id=++next;
    return new Promise(resolve=>{
      pending.set(id,resolve);
      worker.postMessage({id,method,body:opts.body});
    });
  };
  window.riReadImage = async (file) => {
    if (!("TextDetector" in window) || !window.createImageBitmap) return "";
    const bitmap = await createImageBitmap(file);
    try {
      const lines = await new TextDetector().detect(bitmap);
      return lines.map(line => line.rawValue).join("\n").trim();
    } finally {
      bitmap.close();
    }
  };
  // Workers and private session state must not survive a back/forward navigation.
  window.addEventListener("pagehide",()=>worker.terminate(),{once:true});
  window.addEventListener("pageshow",e=>{ if (e.persisted) location.reload(); });
})();
