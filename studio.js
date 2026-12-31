"use strict";
const modules = {
  external: {
    title: "外规中心",
    icon: "fileSearch",
    color: "blue",
    intro: "按条款目录阅读监管重点，查看五维解读和原文依据。",
    unit: "份外规",
    small: "条款目录、五维解读与自动核对",
    noun: "外规",
    bot: "外规解读助手",
    suggest: ["这些外规要求谁做什么？", "哪些要求有时限或例外？", "把关键要求拆成检查清单。"],
  },
  internal: {
    title: "内部制度中心",
    icon: "book",
    color: "green",
    intro: "管理制度版本，跟踪外规覆盖情况与修订任务。",
    unit: "份内规",
    small: "版本、覆盖率与制度修订",
    noun: "内规",
    bot: "制度梳理助手",
    suggest: ["哪些制度应优先修订？", "查找涉及系统留痕的制度", "这些制度引用了哪些外规？"],
  },
  penalty: {
    title: "监管处罚",
    icon: "scale",
    color: "amber",
    intro: "检索同类案件，查看差异风险分级的依据。",
    unit: "条模拟明细",
    small: "RegLens 模拟库与自有附件",
    noun: "案例",
    bot: "处罚分析助手",
    suggest: [
      "已有案例里哪些事由反复出现？",
      "近三年处罚材料有哪些变化？",
      "区分处罚事由、依据和处罚结果。",
    ],
  },
  gaps: {
    title: "差异分析",
    icon: "split",
    color: "purple",
    intro: "按外规条款对照内规证据，定位差距并跟进整改。",
    unit: "条记录",
    small: "处罚趋势、风险分级与整改建议",
    noun: "对照资料",
    bot: "差异分析助手",
    suggest: ["最需要先整改哪些问题？请合并重复事项，简述后果和改法。", "近期同类处罚怎样影响了风险判断？", "哪些要求还缺少直接的制度依据？"],
  },
  tasks: {
    title: "监管内化任务",
    icon: "checklist",
    color: "cyan",
    intro: "选择任务，查看整改要求和原文依据。完成整改后提交证明，由 AI 验证。",
    unit: "个项目",
    small: "差距整改、任务进度与证明验证",
    noun: "项目资料",
    bot: "任务编排助手",
    suggest: ["今天应该优先推进哪些任务？", "验收还缺什么证据，下一步该怎么做？", "帮我写一段管理层汇报。"],
  },
  outputs: {
    title: "报告与草案",
    icon: "folder",
    color: "olive",
    intro: "生成并留存报告、对照表、整改清单与制度修订草案。",
    unit: "份文件",
    small: "报告、清单与修订草稿",
    noun: "交付件",
    bot: "报告助手",
    suggest: ["归纳这次报告的主要发现。", "把已确认的问题整理成一页汇报。", "这两版有哪些变化？"],
  },
};
const home = {
  title: "首页",
  icon: "grid",
  bot: "跨板块助手",
  suggest: ["找出适用于这项业务的外规", "对照内外规，给出修改建议", "今天应优先处理哪些任务？"],
};
const all = { home, ...modules },
  keys = Object.keys(modules).filter(k=>k!=="outputs");
const shapes = {
  expand:"M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5M4 4l6 6m10 10-6-6",
  contract:"M4 10h6V4m10 10h-6v6M4 4l6 6m10 10-6-6",
  minus: "M5 12h14",
  panel: "M3 4h18v16H3zM9 4v16",
  bell: "M18 8a6 6 0 1 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21q2 2 4 0",
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  fileSearch:
    "M15 22H5a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9l6 6v4 M14 2v6h6 M16 15.5a4 4 0 1 1-8 0a4 4 0 1 1 8 0 M15 18.5l5 4",
  book: "M12 6C9 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2z M12 6v15",
  scale:
    "M12 2v19 M6 21h12 M3 6l9-2 9 2 M5 6l-4 9a5 5 0 0 0 8 0L5 6M1 15h8 M19 6l-4 9a5 5 0 0 0 8 0l-4-9 M15 15h8",
  split:
    "M9 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M21 19a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M6 8v7a4 4 0 0 0 4 4h1 M18 16V9a4 4 0 0 0-4-4h-1",
  checklist:
    "M9 4H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-4 M9 2h6v4H9z M7 12l1.5 1.5L11 10 M14 12h3 M7 17h10",
  folder:
    "M2 7V5a2 2 0 0 1 2-2h5l2.5 3H20a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2zM2 10h20 M9 15h6",
  cog: "M4 7h12m4 0h1M4 17h1m4 0h12M16 5v4h4V5zM5 15v4h4v-4z",
  next: "M5 12h14m-6-6 6 6-6 6",
  back: "M19 12H5m6-6-6 6 6 6",
  send: "M12 20V4M5 11l7-7 7 7",
  plus: "M12 5v14M5 12h14",
  close: "m6 6 12 12M6 18 18 6",
  info: "M22 12a10 10 0 1 0-20 0a10 10 0 1 0 20 0M12 16v-4M12 8h.01",
  shield: "M12 22S3 18 3 11V5l9-3 9 3v6c0 7-9 11-9 11M8 12l3 3 5-6",
  up: "M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3M12 3v13m-6-7 6-6 6 6",
  down: "M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3M12 3v13m-6-6 6 6 6-6",
  clip: "m20 11-8 8a6 6 0 0 1-8.5-8.5L12 2a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l8-8",
  chat: "M22 11a9 9 0 0 1-9 9H9l-6 2 1.3-5a9 9 0 0 1 7-15H13a9 9 0 0 1 9 9ZM7 11h.1m4.9 0h.1m4.9 0h.1",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0a7.5 7.5 0 1 1 15 0M16 16l5.5 5.5",
  tick: "M4 12l5 5 11-11",
  trash: "M4 6h16M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7M14 10v7",
  work: "M3 6h18v15H3zM8 6V3h8v3M3 11a22 22 0 0 0 18 0M12 11v3",
  edit: "M15 5l4 4M4 20l4-1L21 6l-4-4L4 15zM12 20h9",
  paper: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 12h8M8 16h7",
  chevron: "M9 6l6 6-6 6",
  history: "M3 12a9 9 0 1 0 2-6M3 2v6h6 M12 7v5l3 2",
  menu: "M3 6h18M3 12h18M3 18h18",
  stack: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5 M2 17l10 5 10-5",
  box: "M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 5 9-5M12 12v9",
  clock: "M22 12a10 10 0 1 0-20 0a10 10 0 0 0 20 0 M12 7v5l4 2",
  refresh: "M20 10a8 8 0 0 0-13.6-4L4 8.5 M4 4v4.5h4.5 M4 14a8 8 0 0 0 13.6 4l2.4-2.5 M20 20v-4.5h-4.5",
};
const icon = (name, n = 18) =>
  `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${shapes[name] || shapes.paper}"/></svg>`;
const $ = (id) => document.getElementById(id),
  $all = (q) => Array.from(document.querySelectorAll(q));
const esc = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[m],
  );
const text = (id) => $(id)?.value?.trim() || "";
const crop = (s, n = 100) => (String(s || "").length > n ? s.slice(0, n) + "…" : s || "");
const fmt = (s) =>
  String(s || "")
    .slice(0, 16)
    .replace("T", " ");
const lines = (s) => `<div class="paragraphs">${esc(s)}</div>`;
const attr = (a, v = "") => `data-do="${a}" data-id="${esc(v)}"`;
const button = (a, t, i = "", c = "", id = "", disabled = false) =>
  `<button type="button" ${attr(a, id)} class="btn ${c}" ${disabled ? "disabled" : ""}>${i ? icon(i) : ""}${esc(t)}</button>`;
const ib = (a, n, i, id = "", c = "") =>
  `<button type="button" class="ib ${c}" aria-label="${esc(n)}" title="${esc(n)}" ${attr(a, id)}>${icon(i)}</button>`;
const badge = (t, c = "") => `<span class="badge ${c}">${esc(t)}</span>`;
const tag = (t, c = "") => `<span class="label ${c}">${esc(t)}</span>`;
const block = (t, color = "note") => `<div class="${color}">${esc(t)}</div>`;
const field = (id, label, val = "", ph = "", limit = 140, type = "text") =>
  `<label class="field"><span>${esc(label)}</span><input id="${id}" type="${type}" value="${esc(val)}" placeholder="${esc(ph)}" maxlength="${limit}" ${type === "password" ? 'autocomplete="new-password" spellcheck="false"' : ""}></label>`;
const area = (id, label, val = "", ph = "", n = 3, limit = 600) =>
  `<label class="field"><span>${esc(label)}</span><textarea id="${id}" rows="${n}" placeholder="${esc(ph)}" maxlength="${limit}">${esc(val)}</textarea></label>`;
const options = (ls, val) =>
  ls
    .map((x) => {
      let [k, t] = Array.isArray(x) ? x : [x, x];
      return `<option value="${esc(k)}" ${String(k) === String(val) ? "selected" : ""}>${esc(t)}</option>`;
    })
    .join("");
const select = (id, label, ls, val) =>
  `<label class="field"><span>${esc(label)}</span><select id="${id}">${options(ls, val)}</select></label>`;
const check = (id, label, on = false) =>
  `<label class="check"><input type="checkbox" id="${id}" ${on ? "checked" : ""}><span>${esc(label)}</span></label>`;
const note = (x) => `<span class="muted">${esc(x)}</span>`;
const glyph = (k, size = 23) =>
  `<span class="tile-icon ${modules[k].color}">${icon(modules[k].icon, size)}</span>`;
const section = (title, body, tail = "") =>
  `<section class="panel"><div class="headrow"><h3>${esc(title)}</h3>${tail}</div>${body}</section>`;
const requireValue = (condition, msg) => {
  if (!condition) throw Error(msg);
};
let state = {},
  current = "home",
  activeProject = "",
  subview = "",
  selectIds = new Set(),
  reply = null,
  query = "",
  askMode = "local",
  general = false,
  queryFilter = "",
  taskFilter = "",
  activeTask = "",
  working = false,
  lastDialog = "",
  chatRun = null,
  chatFailure = null,
  chatTrail = [],
  notifyTimer;
const webSession = typeof window!=="undefined" && typeof window.riRequest==="function";
const token = document.querySelector('meta[name="workspace"]').content;
const project = () => state.projects.find((p) => p.id === activeProject);
const projectBy = (id) => state.projects.find((p) => p.id === id);
const fileBy = (id) => state.files.find((x) => x.id === id);
const files = (k) => state.files.filter((x) => x.module === k);
const caseBy = (id) => state.studies.find((c) => c.id === id);
const currentProject = () =>
  ["tasks", "outputs", "home", "gaps"].includes(current) ? activeProject : "";
const associated = (item, id) => !id || item.project === id || projectBy(id)?.linked.includes(item.id);
function toast(msg, bad = false) {
  const node = $("notice");
  node.className = bad ? "bad" : "";
  node.textContent = msg;
  clearTimeout(notifyTimer);
  notifyTimer = setTimeout(
    () => {
      node.className = "off";
    },
    bad ? 6100 : 3200,
  );
}
async function api(method, body = {}, download = false) {
  let r;
  try {
    const options = {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json", "X-Workspace": token },
      body: JSON.stringify(body),
    };
    r = await (webSession ? window.riRequest(method,options) : fetch("/api/" + method,options));
  } catch (e) {
    throw Error(webSession?"当前标签页暂时无法响应，请检查浏览器。":"工作台连接中断，请检查 Codespace 和工作台服务是否运行。");
  }
  if (!r.ok) {
    let d = await r.json().catch(() => ({}));
    throw Error(d.error || "操作未完成，请刷新后再试。");
  }
  if (download === "bytes") return new Uint8Array(await r.arrayBuffer());
  if (!download) return r.json();
  const filename = decodeURIComponent(
    (r.headers.get("Content-Disposition") || "").split("''")[1] || "RegInsight.txt",
  );
  const href = URL.createObjectURL(await r.blob());
  let a = document.createElement("a");
  a.download = filename;
  a.href = href;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 20000);
}
const dlg = $("dlg");
function modal(title, body, actions = "", size = "") {
  dlg.className = size;
  dlg.innerHTML = `<div class="dhead"><h2 id="dlg-heading">${esc(title)}</h2>${ib("close", "关闭", "close")}</div><div class="dbody">${body}</div><div id="alert" role="alert" hidden></div>${actions ? `<div class="dfoot">${actions}</div>` : ""}`;
  if (!dlg.open) {
    dlg.showModal();
    motionIn(dlg, "popup");
  } else motionIn(dlg.querySelector(".dbody"), "flow");
  dlg.querySelector(".dbody").scrollTop = 0;
}
function finishModal() {
  polEditDraft = null;
  qcDraft = null;
  proofSeq++;
  readingPending = null;
  motionDismissDialog(dlg);
}
function errorMessage(err) {
  let message = err.message || String(err);
  if (dlg.open && $("alert")) {
    $("alert").textContent = message;
    $("alert").hidden = false;
  } else toast(message, true);
}
async function refresh() {
  const gen = state.model?.generation;
  state = await api("overview");
  if (gen !== state.model.generation || !state.model.configured)
    askMode = state.model.configured ? "ai" : "local";
  if (activeProject && !projectBy(activeProject)) activeProject = "";
}
function route(mod, proj = "", focus = "") {
  const hash = "#" + mod + (proj ? "/" + proj : "") + (focus ? "/" + focus : "");
  if (location.hash === hash) renderPath();
  else location.hash = hash;
}
function clearThread() {
  reply = null;
  chatTrail = [];
  chatFailure = null;
}
function resetChat() {
  riAsk = null;
  selectIds.clear();
  clearThread();
  general = false;
  query = "";
}
function renderPath() {
  if (!state.files) return;
  qaRemember();
  finishModal();
  navOpen(false);
  if ($("rd-rows")) {
    libScroll = window.scrollY;
    libSave();
  }
  riClose(true);
  const [m, id, focus] = location.hash.slice(1).split("/");
  if (m==="outputs") {
    history.replaceState(null,"","#gaps");
    renderPath();
    return trArchive(id);
  }
  const old = current,
    oldp = activeProject, priorTask=activeTask;
  current = m in all && Object.hasOwn(all, m) ? m : "home";
  activeProject = projectBy(id)?.id || "";
  if(current==="gaps" && id==="matrix" && (old!=="gaps" || pmHash!==location.hash)) pmBatch=null;
  activeTask = project()?.work.find((t) => t.id === focus)?.id || "";
  if (old !== current || oldp !== activeProject || (m==="tasks" && priorTask!==activeTask)) {
    resetChat();
    subview = "";
    queryFilter = "";
    taskFilter = "";
  }
  if (current === "tasks" && !activeProject)
    subview = ["projects","files","remediate"].includes(id) ? id : "";
  if(current==="tasks" && !activeProject && oldp && tiReturn && (!id || id==="remediate"))
    taskFields.scope=tiReturn.scope;
  if (current === "tasks" && activeTask) {
    tiRecent={p:project(),t:project().work.find(t=>t.id===activeTask)};
    subview = project().work.find(t => t.id === activeTask)?.source ? "remediate" : "tasks";
    taskFilter = "";
    if(old===current && oldp===activeProject)qaRestore();
    if (old === current && oldp === activeProject && subview === "remediate" && switchTaskInPlace())
      return;
  }
  if(current==="gaps" && id==="matrix" && pmLookup(focus) && pmHash!==location.hash) {
    resetChat();
    selectIds.add(focus);
  } else if (current==="gaps" && id!=="matrix" && pmBatch) resetChat();
  readDetailPath(current === "external" && id === "read" && focus ? focus : "");
  qaRestore();
  render(true);
  if (!$("rd-rows")) window.scrollTo({ top: 0, behavior: "instant" });
  if (current === "tasks" && activeTask) revealTask();
  if (current==="tasks" && !activeProject && oldp && tiReturn && $("ti-results")){
    const saved=tiReturn;
    tiReturn=null;
    const row=Array.from(document.querySelectorAll("[data-row]")).find(a=>a.dataset.row===saved.id);
    if(row)requestAnimationFrame(()=>{
      if(!row.isConnected)return;
      const offset=row.getBoundingClientRect().top+window.scrollY-saved.top;
      window.scrollTo({top:Math.max(0,offset),behavior:"instant"});
      row.focus({preventScroll:true});
      row.classList.add("ti-returned");
      const rect=row.getBoundingClientRect();
      if(rect.top<44 || rect.bottom>innerHeight)row.scrollIntoView({block:"center",behavior:"instant"});
    });
  }
}
function navOpen(open, immediate = false) {
  const visible = document.body.classList.contains("menu-open");
  if (visible !== open && !immediate && railMobile.matches) railMove();
  document.body.classList.toggle("menu-open", open);
  document.querySelector(".surface").inert = open;
  const toggle = document.querySelector(".hamburger");
  toggle?.setAttribute("aria-expanded", String(open));
  motionShow($("screen"), open, "fade", immediate);
  if (open && !visible) {
    $("rail").querySelector('[aria-current="page"]')?.focus({ preventScroll: true });
  } else if (!open && visible && !immediate && $("rail").contains(document.activeElement)) {
    toggle?.focus({ preventScroll: true });
  }
}
railMobile.addEventListener("change", () => {
  document.body.classList.remove("ri-rail-motion");
  navOpen(false, true);
});
document.addEventListener("keydown", (e) => {
  if (
    e.key === "Escape" &&
    !e.defaultPrevented &&
    !dlg.open &&
    document.body.classList.contains("menu-open")
  ) {
    navOpen(false);
    e.preventDefault();
  }
});
function analysisLink(args = {}) {
  return pmFromLink(args);
}
function nav() {
  const practice = state.area === "practice";
  document.title = (practice ? "练习 · " : "") + all[current].title + " · RegInsight";
  const navitem = (k) =>
    `<a class="navitem" title="${esc(all[k].title)}" aria-label="${esc(all[k].title)}" href="#${k}" ${current === k ? 'aria-current="page"' : ""}>${icon(all[k].icon, 20)}<span>${all[k].title}</span></a>`;
  if (!$("rail").querySelector("nav"))
    $("rail").innerHTML =
      `<a class="brand" href="#home" title="RegInsight 首页" aria-label="RegInsight 首页"><img src="./mark.svg" width="37" height="37" alt=""><span>RegInsight<span class="dot">.</span></span></a>
 <nav><div class="navgroup">${navitem("home")}</div><div class="navgroup"><small>资料与解读</small>${keys.slice(0, 3).map(navitem).join("")}</div><div class="navgroup"><small>分析与整改</small>${keys.slice(3).map(navitem).join("")}</div></nav>
 <div class="railend"><button data-do="help" title="使用指南" aria-label="使用指南">${icon("info", 19)}<span>使用指南</span></button><div class="localtag"><i></i><span>${practice ? "独立练习区" : webSession ? "在线体验版" : "私有云工作区"}</span><small>v${esc(state.release)}</small></div></div>`;
  for (const a of $("rail").querySelectorAll("a.navitem")) {
    if (a.hash === "#" + current) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  $("mast").innerHTML =
    `<div class="bread">${ib("rail", "展开或收起侧栏", "panel", "", "ri-rail-toggle")}${ib("nav", "打开导航", "menu", "", "hamburger")}<a href="#home" class="mobilebrand"><img src="./mark.svg" width="28" height="28" alt="">${practice ? "独立练习区" : "RegInsight"}</a><a class="fullbrand" href="#home">${practice ? "独立练习区" : "RegInsight<span>.</span>"}</a>${readingTarget && state.externalLocal ? button("rd-list", "外规清单", "back", "link ri-link ri-breadcrumb") : `<strong>${all[current].title}</strong>`}</div>
 <div class="toolbar">${webSession?'<small class="ri-online-note" title="资料、问答及模型设置只在当前标签页内临时保留">在线体验 · 刷新清空</small>':""}<span id="ri-mast-actions"></span><span id="rd-bell"></span>${qaButton()}${ib("questions", "问答记录", "history")}${ib("refresh", "更新工作区记录", "refresh", "", "refreshbtn")}<button class="btn light model" data-do="model"><i class="dotlight ${state.model.configured ? "on" : ""}"></i>${state.model.configured ? esc(crop(state.model.model, 22)) : "模型设置"}${icon("cog", 17)}</button></div>`;
  labelRail();
  const navToggle = document.querySelector(".hamburger");
  navToggle?.setAttribute("aria-expanded", String(document.body.classList.contains("menu-open")));
  navToggle?.setAttribute("aria-controls", "rail");
  if (current === "external" && readingTarget && readingInfo && fileBy(readingTarget))
    riHeader(fileBy(readingTarget));
  readNotices();
}
function render(navigated = false) {
  const wasLoading = !!$("pm-loading");
  nav();
  document.body.dataset.module = current;
  document.body.classList.toggle(
    "ri-reading",
    current === "external" && !!readingTarget && state.externalLocal,
  );
  $("main").innerHTML = current === "home" ? dashboard() : center();
  if ((navigated || wasLoading) && !readingTarget && !$("pm-loading")) motionIn($("main"), "page");
  wire();
  if(current==="tasks"&&$("ti-detail"))tiUpdateLayout();
}
function header(title, desc, tools = "") {
  return `<div class="pagehead"><div><h1>${esc(title)}</h1><p class="sub">${esc(desc)}</p></div><div class="toolbar">${tools}</div></div>`;
}
function dashboard() {
  const batches = pmBatches();
  const stats = {
    external: files("external").length,
    internal: state.policies?.stats?.total ?? files("internal").length,
    penalty: state.regLens?.decisions||0,
    gaps: batches.length,
    tasks: state.projects.length,
    outputs: files("outputs").length,
  };
  const modulesHTML = keys.map(k => {
    const m = modules[k];
    return `<a class="desk-link" href="#${k}" title="${esc(m.small)}">
      <span>${icon(m.icon,18)}${esc(m.title)}${icon("chevron",14)}</span>
      <strong>${Number(stats[k]).toLocaleString("zh-CN")}</strong><small>${esc(k==="gaps"?"个批次":m.unit)}${k==="tasks" && files(k).length?" · "+files(k).length+" 份附件":""}</small>
      <span class="desk-use">${esc(m.small)}</span>
    </a>`;
  }).join("");
  // 同一份外规只给一个最近入口，全部分析仍从批次列表进入。
  const seen = new Set();
  const recent = batches.filter(b=>{
    if (seen.has(b.external)) return false;
    seen.add(b.external);
    return true;
  }).slice(0,3);
  const rows = recent.map(b=>`<a class="desk-batch" href="#gaps/matrix/${encodeURIComponent(b.id)}">
    <strong>${esc(b.title)}</strong>${icon("chevron",16)}
    <small>${esc(fmt(b.created))}　·　${esc(b.outdated?"历史批次":pmModeName(b))}　·　${b.policies.length} 份制度</small>
    <small>${esc(mxCoverage(b).label)} ${esc(mxCoverage(b).rate)}${!b.textOnly && trDisposition(b.focusSummary)?"　·　"+esc(trDisposition(b.focusSummary)):""}</small>
  </a>`).join("");
  const projects=state.projects.slice(0,3).map(projectRow).join("");
  const start = !state.files.length && !batches.length && !state.projects.length;
  return `<div class="landing">
    <div class="pagehead"><div><h1>监管内化工作台</h1>
      <p class="sub">${state.area==="practice" ? "独立练习区 · 练习资料单独保存。 " : ""}${start?"先导入外规和内部制度，发起对照后查看差异，再跟进整改。":webSession?"含虚构演示，刷新或关闭页面会清空临时资料、问答和模型设置。":esc(state.today)+"　·　查看任务、查阅原文或发起新的对照。"} ${button("help","使用指南","info","link mini")}</p></div>
      <div class="toolbar">${button("intake","上传资料","up","light","home")}${button("analyse","外规与内规对照","split","primary")}</div>
    </div>
    ${tiDashboard()}
    <nav class="desk-links" aria-label="业务中心">${modulesHTML}</nav>
    <div class="desk-recent">
      ${section(start?"开始工作":"最近项目",projects || `<div class="desk-blank">${start?
        '导入监管文件后，可查阅条款并与内部制度对照。' : '建立项目后，可在这里继续跟进整改和验证。'}
        ${start?'<a class="textlink" href="#external">打开外规中心</a>':button("new-project","新建项目","plus","link")}</div>`,
        projects?'<a class="link" href="#tasks/projects">全部项目</a>':"")}
      ${section("最近分析",rows || '<div class="desk-blank">完成首次对照后，这里会显示分析结果。<a class="textlink" href="#internal">查看内部制度</a></div>',
        rows?'<a class="link" href="#gaps">全部批次</a>':"")}
    </div>
  </div>`;
}
function center() {
  if (current === "internal") return policyPage();
  if (current === "gaps") return pmPage();
  if (current === "penalty") return trPenalties();
  if (current === "external" && state.externalLocal) return readHub();
  const info = all[current];
  let tools = button("intake", "上传资料", "up", "light", current);
  if (current === "tasks")
    tools = '<a class="btn light" href="#gaps">'+icon("split")+'差异分析</a>' +
      tools + button("new-project", "新建项目", "plus", "primary");
  else if (current === "gaps") tools += button("analyse", "新建分析", "plus", "primary");
  else if (current === "external") tools += button("analyse", "按业务找外规", "fileSearch", "primary");
  else
    tools =
      button("paste", "粘贴文字", "edit", "light", current) +
      button("intake", "上传" + info.noun, "up", "primary", current);
  const inner = current === "tasks" ? taskArea() : materialArea();
  if (current === "tasks" && (!project() || project().work.some(t => t.source)))
    return (project()?"":header(info.title, "", tools)) + '<div class="content">'+inner+'</div>';
  return (
    header(info.title, info.intro, tools) +
    `<div class="content">${inner}</div>`
  );
}

function sourcesAvailable() {
  let id = currentProject(),
    p = projectBy(id);
  const allow = new Set([...(p?.linked || []), ...(p?.studies || []), id]);
  if (id)
    for (let c of state.studies.filter((s) => s.initiative === id))
      for (let ref of c.refs.concat(c.used)) allow.add(ref);
  const scopeMatch = (k, ref) =>
    (current === "home" || current === k || (current === "tasks" && id)) && (!id || allow.has(ref));
  return [
    ...state.projects
      .filter((p) => scopeMatch("tasks", p.id))
      .map((p) => ({ id: p.id, name: p.title, detail: `${p.metrics.total} 项任务`, module: "tasks" })),
    ...pmBatches().filter(b=>!b.legacy && (current==="gaps" || current==="home") && (!id || b.project===id))
      .map(b=>({id:b.id,name:b.title,detail:"差异矩阵 · "+fmt(b.created),module:"gaps"})),
    ...state.studies
      .filter((c) => scopeMatch("gaps", c.id) || (current === "external" && !c.results))
      .map((c) => ({ id: c.id, name: c.title, detail: `分析记录 · ${fmt(c.updated)}`, module: "gaps" })),
    ...state.files
      .filter((d) => scopeMatch(d.module, d.id))
      .map((d) => ({
        id: d.id,
        name: d.title,
        detail: d.displayVersion || uiEdition(d.version),
        module: d.module,
      })),
  ];
}
// Only the originating scope can receive an answer. Never move the user to another file on completion.
function chatTask(){
  if(current!=="tasks" || general || !activeProject || (selectIds.size&&!selectIds.has(activeProject)))return null;
  const work=project()?.work || [];
  // A transcript from a previous session keeps its original scope, including project-wide chats.
  if(reply)return work.find(t=>t.id===reply.task);
  if(subview==="files")return null;
  const tracked=work.filter(t=>t.source);
  if(tracked.length && subview!=="tasks")
    return tracked.find(t=>t.id===activeTask) || tracked.find(t=>!t.taskReview) || tracked[0];
  const jobs=work.filter(t=>!t.source && (!taskFilter||taskFilter==="全部"||t.skill===taskFilter));
  return jobs.find(t=>t.id===activeTask)||jobs[0];
}
function chatScope(q) {
  const values = q || {
    module: current,
    project: currentProject(),
    ids: selectIds,
    clause: riAsk,
    general,
    parent: reply?.id,
    task: chatTask()?.id,
  };
  return JSON.stringify([
    values.module,
    values.project || "",
    [...values.ids].sort(),
    !!values.general,
    values.clause?.sid || "",
    values.clause?.quote || "",
    values.parent || "",
    values.task || "",
  ]);
}
function inChat(run) {
  return run && run.scope === chatScope() && run.target === readingTarget;
}
function chatFooter() {
  const conf = state.model.configured,
    ai = conf && (general || askMode === "ai");
  const hint =
    chatRun && !inChat(chatRun)
      ? "正在回答另一条问题，请稍候"
      : ai
        ? (general ? "仅发送对话" : "发送问题和相关资料") + "至 " + state.model.model + " · 可能计费"
        : general
          ? "自由讨论需连接 AI"
          : "仅查工作区记录。写作、改写需连接 AI。";
  const context=reply?.inventory?.count&&ai?"追问清单内容会发送相关资料。":"";
  return `<span>${esc(context+hint)}</span>${!chatRun && selectIds.size && conf && !riAsk ? button("deep", "AI 逐段通读", "", "link") : !conf ? button("model", "连接 AI", "", "link") : ""}`;
}
function chatStatus(run) {
  if (run.stopping) return webSession && run.job ? "正在停止，已发出的请求可能仍会计费…" : "正在停止…";
  if (run.input?.mode === "local") return "正在查找资料";
  const job = run.job;
  const seconds = run.started ? Math.floor((Date.now()-run.started)/1000) : 0;
  return job?.count > 1
    ? `正在通读第 ${Math.min(job.completed + 1, job.count)} / ${job.count} 批`
    : seconds>=5 ? "正在等待模型 · "+seconds+" 秒" : "正在思考";
}
function chatHTML() {
  const cards = reply ? [...chatTrail, reply].map(answerHTML).join("") : "";
  if (inChat(chatRun)) {
    return (
      cards +
      `<section class="reply chat-pending" aria-busy="true">
      ${chatRun.input ? `<div class="question">${esc(chatRun.input.question)}</div>` : ""}
      <div class="chat-wait"><span class="thinking">${icon("chat", 17)}<span id="chat-step">${esc(chatStatus(chatRun))}</span><span class="chat-dots" aria-hidden="true"><i></i><i></i><i></i></span></span>
      ${button("cancel-chat", chatRun.stopping ? "正在停止" : "停止", "", "link mini", "", chatRun.stopping)}</div></section>`
    );
  }
  if (inChat(chatFailure))
    return (
      cards +
      `<section class="reply chat-error"><div class="question">${esc(chatFailure.input?.question || "上一条提问")}</div><div role="alert">${esc(chatFailure.message)}</div></section>`
    );
  return cards;
}
function chatPlaceholder(full) {
  if (inChat(chatRun)) return "可以先写下一个问题…";
  if (reply) return "继续追问…";
  if(general)return "直接说你想讨论、撰写或改写的内容，不附带工作区资料…";
  if(chatTask())return "直接问这条任务，也可以指定其他编号、比较差异或换一种说法…";
  return full ? "用自己的话提问，或选择几份资料一起比较…" : "输入你的问题，可指定范围、受众和回答方式…";
}
function qaScopeText(){
  const task=chatTask();
  if(general)return "仅本次对话，不读取工作区资料";
  if(reply?.inventory?.scope)return "入库清单 · "+reply.inventory.scope;
  if(reply?.taskView)return (reply.taskView.summary||"当前未完成任务")+" · "+reply.taskView.total+" 项";
  if(reply?.readRefs?.length){
    const docs=reply.readRefs.map(ref=>fileBy(ref)?.title).filter(Boolean);
    if(docs.length)return docs.length===1?"正在查看 · "+docs[0]:"正在查看清单里的 "+docs.length+" 份资料";
  }
  const selection=reply?.scope?.selectedTasks;
  if(!reply?.focusCodes?.length&&selection?.length>1)return "上轮筛选 · "+selection.length+" 项任务";
  const focused=reply?.focusCodes||reply?.scope?.references;
  if(focused?.length && focused.every(code=>/^(?:TASK|T)-\d+$/.test(code))){
    const codes=focused.slice(0,3).join("、");
    return "正在讨论 · "+codes+(focused.length>3?" 等 "+focused.length+" 项":"");
  }
  if(task)return task.code+" · "+tiTitle(task);
  return current==="home"?"全部板块":all[current].title;
}
function assistantPanel() {
  const conf = state.model.configured;
  const refs = sourcesAvailable();
  const range = riAsk
    ? "当前条款"
    : general
      ? "不附资料"
      : selectIds.size
        ? `已选 ${selectIds.size} 项`
        : currentProject()
          ? "本项目资料"
          : current === "home"
            ? "全部板块"
            : "本板块资料";
  const task=chatTask();
  const scopeLabel=qaScopeText();
  return `<div id="assistant">
   <div class="qa-scope">
     <div class="qa-modes" role="group" aria-label="对话模式">
       <button type="button" data-do="qa-docs" aria-pressed="${!general}">资料问答</button>
       <button type="button" data-do="qa-free" aria-pressed="${general}" title="只发送这次对话，不附工作区资料">自由讨论</button>
     </div>
     <div class="qa-current" id="qa-current" title="${esc(scopeLabel)}">${icon(general?"chat":task?"checklist":"stack",15)}<span>${esc(scopeLabel)}</span></div>
     ${current==="external" && state.externalLocal && readingTarget && !general?riChatHead():""}
   </div>
   <div class="qa-body">
     <div id="chat-log" role="log" aria-label="当前对话" aria-live="polite" aria-relevant="additions text">${chatHTML()}</div>
     ${qaIntro()}
   </div>
   <div class="qa-bottom">
 <div class="compose">
 ${
   selectIds.size
     ? `<div class="chips">${refs
         .filter((f) => selectIds.has(f.id))
         .slice(0, 6)
         .map(
           (f) =>
             `<button type="button" class="sourcechip" ${attr("unpick", f.id)}>${esc(crop(f.name, 18))}${icon("close", 13)}</button>`,
         )
         .join("")}${selectIds.size > 6 ? badge("+" + (selectIds.size - 6)) : ""}</div>`
     : ""
 }
 <label class="sr" for="asktext">输入问题</label><textarea id="asktext" rows="3" maxlength="1600" aria-keyshortcuts="Enter" placeholder="${chatPlaceholder(current==='home')}">${esc(query)}</textarea>
 <div class="compose-actions">
 ${ib("intake", "添加资料", "plus", current, "add")}
 <button type="button" class="range" data-do="scope" title="选择提问范围">${icon("stack", 16)}<span id="qa-range" data-base="${esc(range)}">${esc(range)}</span></button>
 <button type="button" class="engine" data-do="${conf && !general ? "toggle-mode" : "model"}" title="${conf && !general?"切换工作区检索与 AI":"配置 AI 模型"}">${conf && (askMode === "ai" || general) ? icon("chat", 15) + "AI 问答" : general ? "配置 AI" : "本机检索"}</button>
 ${ib("ask", "发送问题", "send", "", "send")}
 </div></div>
 <div class="askmeta" id="chat-note">${chatFooter()}</div></div></div>`;
}
function answerHTML(a) {
  a=qaPresentedAnswer(a);
  const literal=a.model==="本机全文核对",direct=literal&&a.citations.length===1&&fileBy(a.citations[0].ref)?.module==="external";
  const limit=qaScopeLimit(a), note=qaTaskCaveat(a);
  const notice=a.partial?"只返回原文。模型预览未完整包含本条，未发送解释请求。":literal&&a.scope?.total?"已核对全文 "+a.scope.total+" 段 · 未调用模型。":
    note||a.notice;
  const meta = a.scope,
    stats = meta?.total ? `${meta.basis} · ${meta.count} / ${meta.total} 段` : "未引用本地资料";
  return `<section class="reply"><div class="question">${esc(a.question)}</div>
 ${qaSelectionDetails(a)}
 <div class="chat-model">${icon("chat", 16)}${esc(a.model)}</div>
 <div class="answerbody${a.taskView?.filter?.grouping&&a.answer?.includes("| 合计 |")?" qa-task-tally":""}">${a.inventory?qaCatalogAnswer(a):riRenderMessage(a)}</div>
 ${limit?`<div class="qa-limit">${esc(limit)}</div>`:""}
 <div class="sub">${a.transient||a.inventory||a.model==="本机日期"?"":esc(stats)+"　"}${esc(notice)}${a.transient&&!a.offerLookup&&!a.offerModel&&!literal?" 仅本次对话。":""}</div>
 ${a.taskView?qaTaskLinks(a.taskView):qaProofDetails(a)}
 ${!a.inventory&&!direct&&a.citations.length ? `<details class="citations"><summary>核对依据（${a.citations.length}）</summary>${a.citations.map((r, n) => `<div><button class="textlink" ${attr("source", a.id + "/" + n)}>${esc(n + 1 + " · " + r.title)}</button><small>${esc(r.center + " / " + r.loc)}</small>${lines(crop(r.quote, 520))}</div>`).join("")}</details>` : ""}
 <div class="toolbar">${a.nextLabel && a.action !== current ? button("next-step", a.nextLabel, "next", "light mini", a.action) : ""}${!a.transient?button("save-answer","存为交付物","folder","link",a.id):""}${a.offerLookup?button("qa-lookup","切到资料问答并查询","stack","primary mini",a.id):a.offerModel?button("qa-config",state.model.configured?"改用 AI 问答":"保留问题并配置模型","cog","light mini",a.id):button("copy-answer","复制","","link",a.id)}${!a.offerModel?button("qa-again","重新编辑","","link",a.id):""}</div></section>`;
}
// Update the transcript independently of the composer, including during IME input.
function updateComposer() {
  const btn = document.querySelector('#assistant [data-do="ask"]');
  if (!btn) return;
  btn.disabled = !!chatRun;
  btn.title = chatRun ? "正在等待回答" : "发送问题 (Enter) · Shift + Enter 换行";
  $("asktext").placeholder = chatPlaceholder(current === "home");
  $("chat-note").innerHTML = chatFooter();
  const currentScope=$("qa-current"), range=$("qa-range");
  if(currentScope)currentScope.querySelector("span").textContent=currentScope.title=qaScopeText();
  if(range)range.textContent=reply?.inventory||reply?.readRefs||reply?.taskView?"提问范围":range.dataset.base;
}
function paintChat(reveal = false) {
  const log = $("chat-log");
  if (!log) return;
  const last = log.lastElementChild;
  const nearEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 48;
  const top = log.scrollTop;
  log.innerHTML = chatHTML();
  motionIn(log.lastElementChild, "flow");
  updateComposer();
  if (!log.lastElementChild) return;
  if (reveal || !last || nearEnd) {
    qaLatest(log);
  } else log.scrollTop = top;
}
function rerenderChat(focus = false) {
  if ($("policies")) policySyncSelection();
  if(focus)qaOpen();
  else qaRender(false);
}
function wireChat() {
  const input = $("asktext");
  if (!input) return;
  updateComposer();
  const log = $("chat-log");
  qaLatest(log);
  input.addEventListener("input", () => {
    query = input.value;
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      if (!e.repeat && !chatRun) document.querySelector('#assistant [data-do="ask"]')?.click();
    }
  });
}
function scopeDialog() {
  const refs = sourcesAvailable();
  modal(
    "选择提问范围",
    `<p class="sub">只会查找这次选中的资料。未勾选时检索${currentProject() && current === "tasks" ? "本项目的任务和任务附件。需要分析原件或交付物时，请在下方勾选" : currentProject() ? "当前项目内的本板块记录" : current === "home" ? "所有板块" : "当前板块"}。上传清单按实际入库时间查询，未勾选时查本项目或全工作区。自由讨论不附带资料。</p>
 ${check("general", "自由讨论，不附带工作区材料", general)}
 ${
   refs.length
     ? `<div class="headrow"><b>可选 ${refs.length} 项</b>${button("clear-scope", "取消勾选", "", "link")}</div>
 <div class="choosebox" id="chooseBox">${refs.map((x) => `<label class="pickline"><input type="checkbox" value="${esc(x.id)}" name="scope" ${selectIds.has(x.id) ? "checked" : ""}><span>${esc(x.name)}<small>${esc(modules[x.module].title + " · " + x.detail)}</small></span></label>`).join("")}</div>`
     : block("该范围暂时为空，可以先上传或粘贴文字。")
 }`,
    button("intake", "添加资料", "plus", "light", current) +
      button("apply-scope", "使用此范围", "tick", "primary"),
  );
  const toggle = () => {
    $all('[name="scope"]').forEach((x) => (x.disabled = $("general").checked));
  };
  $("general").onchange = toggle;
  toggle();
}
function rememberQuery() {
  if ($("asktext")) query = $("asktext").value;
}
function qaHistoryView(showAll=false) {
  const project=currentProject();
  const scopeName=project?"本项目":"本板块";
  const here = state.questions.filter(
    (v) =>
      (current === "home" || v.module === current) &&
      (!project || v.project === project),
  );
  const ls=showAll?state.questions:here;
  const options=current==="home"&&!project
    ? '<p class="sub">全部问答 · '+ls.length+' 条</p>'
    : `<div class="qa-modes qa-history-range" role="group" aria-label="问答记录范围">
        <button type="button" ${attr("question-range","here")} aria-pressed="${!showAll}">${scopeName} · ${here.length}</button>
        <button type="button" ${attr("question-range","all")} aria-pressed="${showAll}">全部问答 · ${state.questions.length}</button>
      </div>`;
  const empty=state.questions.length?`${scopeName}还没有保存的问答。可以切到「全部问答」查看其他记录。`:
    "还没有保存的问答。日期、上传清单等临时查询只在当前会话显示。";
  return options + (ls.length
      ? ls
          .map(
            (
              v,
            ) => `<div class="flexrow"><button class="listask" ${attr("load-answer", v.id)}><strong>${esc(crop(v.question, 120))}</strong><small>${esc(all[v.module].title)} · ${esc(v.model)} · ${fmt(v.created)}</small></button>
 ${ib("forget", "删除这条问答", "trash", v.id)}</div>`,
          )
          .join("")
      : block(empty));
}
function questions(showAll=false) {
  modal("问答记录",qaHistoryView(showAll),button("close", "关闭", "", "light"));
}
function modelDialog() {
  const d = state.model;
  modal(
    readingPending ? "请先配置 AI 模型" : "模型与工作区设置",
    `${readingPending ? block("已保留所选外规。保存后将发送正文和提炼结果，分批核对并补充遗漏、生成条款目录及五维解读，可能计费。") : ""}<p class="sub">${webSession?"当前标签页直接连接":"当前私有 Codespace 连接"} DeepSeek 官方接口。各板块共用本次设置，导入外规后可能自动调用模型。</p>
 <input type="hidden" id="modelEndpoint" value="${esc(d.endpoint || "https://api.deepseek.com")}">
 ${field("modelName", "模型名称", d.model || "deepseek-v4-pro", "填写 DeepSeek 模型标识", 128)}
 ${field("modelKey", "API Key（临时使用）", "", "密钥不会回显或保存到文件", 4096, "password")}
 ${check("jsonMode", "请求 JSON 格式（模型不支持时可取消）", d.json_mode)}
 ${block((webSession?"资料与密钥仅在此标签页临时保留，刷新或关闭页面会清空。模型密钥只发送给 DeepSeek。":"密钥仅保留在当前私有 Codespace 的进程内存中，关闭网页不会清除。请勿公开转发端口。")+"调用模型可能计费，只使用获准的脱敏材料。测试连接只发送测试消息。", "warn")}
 ${readingPending?"":`<details class="ri-more"><summary>工作区管理</summary><p>${webSession?"结束体验会清空当前标签页的数据和密钥，请提前导出所需结果。":"停止服务后模型连接断开，已保存的资料会保留。"}</p>${button("stop",webSession?"结束本次体验":"停止工作台服务","","light danger")}</details>`}
 ${d.configured ? `<div class="toolbar">${button("ping", "测试当前连接", "tick", "light")}${button("clear-model", "清除设置", "trash", "link")}</div>` : ""}`,
    button("close", "取消", "", "light") +
      button("save-model", readingPending ? "保存并解读" : "保存设置", "tick", "primary"),
  );
}
async function saveModel() {
  const auto = readingPending;
  const d = await api("model", {
    base: text("modelEndpoint"),
    model: text("modelName"),
    key: text("modelKey"),
    json_mode: $("jsonMode").checked,
  });
  $("modelKey").value = "";
  state.model = d;
  askMode = "ai";
  finishModal();
  nav();
  rerenderChat();
  paintReading();
  // 重启后先补配模型。切换模型会重跑全文，仍需给出与清单续读相同的提醒。
  if (auto?.id) return readAction("rd-start", auto.id);
  if (auto?.ids) return libQueueBatch(auto.ids);
  if (auto) return startReading(auto);
  if (current === "tasks") {
    renderTaskDetail();
    return toast("已配置模型，可验证任务的最新证明。");
  }
  toast("已配置模型，导入外规即可后台解读。");
}
let lastJob = "";
async function progress(job) {
  lastJob = job.job;
  const paint = (x) => {
    modal(
      "AI 正在处理",
      `<p>第 ${Math.min(x.completed + 1, x.count)} / ${x.count} 批 · 已完成 ${x.completed} 批</p><progress max="${x.count}" value="${x.completed}"></progress>${block("此时关闭页面，已提交的请求仍可能继续执行。停止后续批次无法撤回已发出的内容。")}`,
      button("stop-batches", "停止后续批次", "", "light"),
    );
  };
  paint(job);
  while (true) {
    await new Promise((r) => setTimeout(r, 620));
    const info = await api("progress", { job: lastJob });
    if (info.state === "running") {
      if (!dlg.open) break;
      if (info.completed !== job.completed) {
        job = info;
        paint(info);
      }
      continue;
    }
    lastJob = "";
    finishModal();
    if (info.state === "failed") throw Error(info.message);
    analysisLink({ record: info.id });
    break;
  }
}
function send(deep = false,localOnce = false) {
  if (chatRun) {
    toast("上一条问题还在处理中。");
    return;
  }
  if (deep && !state.model.configured) {
    modelDialog();
    return;
  }
  rememberQuery();
  if (!deep && !query.trim()) {
    $("asktext").focus();
    throw Error("先写下你想问的问题。");
  }
  const mode = localOnce?"local":deep || (general && state.model.configured) ? "ai" : askMode;
  const input = {
    module: current,
    mode,
    quickLookup:true,
    plainDiscussion:general,
    deep,
    project: currentProject(),
    ids: [...selectIds],
    clause: riAsk,
    question:
      query.trim() ||
      (current === "external"
        ? "逐条提炼要求、主体、条件、时限和风险，并标注依据。"
        : "逐段分析所选材料，列出关键内容、待核事项和对应依据。"),
    generation: state.model.generation,
    general,
    parent: reply?.id || "",
    task: chatTask()?.id || "",
  };
  chatFailure = null;
  chatRun = { input, scope: chatScope(input), target: readingTarget, model: state.model.model, started: Date.now() };
  query = "";
  if ($("asktext")) {
    $("asktext").value = "";
    $("asktext").focus({ preventScroll: true });
  }
  paintChat(true);
  void answerChat(chatRun);
}
// Keep only an opaque job number so refreshing this tab never resends a paid request.
const chatTicket = "reginsight.pendingAsk";
function ticket(value) {
  if (webSession) return null;
  try {
    if (value === null) sessionStorage.removeItem(chatTicket);
    else if (value) sessionStorage.setItem(chatTicket, value);
    return sessionStorage.getItem(chatTicket);
  } catch {
    return null;
  }
}
function syncQuestions(a) {
  if(a.transient)return;
  const { id, module, question, project, created, model, mode, ids, parent, general } = a;
  state.questions = [
    { id, module, question, project, created, model, mode, ids, parent, general },
    ...state.questions.filter((q) => q.id !== id),
  ];
}
async function waitAnswer(run) {
  let failures = 0;
  while (true) {
    let job;
    try {
      job = await api("progress", { job: run.job.job });
      failures = 0;
    } catch (err) {
      // Only a read can be retried. Issuing a second run could double-charge the user.
      if (++failures > 2) throw err;
      await new Promise((resolve) => setTimeout(resolve, 650 * failures));
      continue;
    }
    run.job = job;
    if (job.state === "failed") throw Error(job.message);
    if (job.state === "done") return job.temporary || api("answer", { id: job.id });
    if (inChat(run) && $("chat-step")) {
      const label = chatStatus(run);
      if ($("chat-step").textContent !== label) $("chat-step").textContent = label;
    }
    await new Promise((resolve) => setTimeout(resolve, 480));
  }
}
async function askOnce(run) {
  const {local,wire}=await qaPrepare(run);
  if(run.stopping)throw Error("已停止，本次问题没有发送给模型。");
  if(local)return local;
  const result = await qaScopedPlan(run,wire);
  if (!result.plan) return result;
  try {
    if (run.stopping) throw Error("已停止，本次问题没有发送给模型。");
    if (
      result.kind !== "ask" ||
      result.model !== run.model ||
      state.model.generation !== run.input.generation
    )
      throw Error("模型设置已变更，请核对设置后重新发送。");
    // Send is the single user action. The local service still validates scope and the one-use plan.
    run.job = await api("run", { plan: result.plan, consent: true });
  } catch (err) {
    void api("discard", { plan: result.plan }).catch(() => {});
    throw err;
  }
  ticket(run.job.job);
  if (run.stopping)
    await api("cancel", { job: run.job.job }).catch(() => {
      run.stopping = false;
    });
  if (!webSession) return waitAnswer(run);
  // A synchronous model response can occupy the Python worker for a while.
  const elapsed = setInterval(() => {
    if (inChat(run) && $("chat-step")) $("chat-step").textContent = chatStatus(run);
  }, 1000);
  try {
    return await waitAnswer(run);
  } finally {
    clearInterval(elapsed);
  }
}
async function stopChat() {
  const run = chatRun;
  if (!run || run.stopping || !inChat(run)) return;
  run.stopping = true;
  paintChat();
  if (!run.job) return;
  try {
    await api("cancel", { job: run.job.job });
  } catch (err) {
    if (chatRun !== run) return;
    run.stopping = false;
    if (inChat(run)) paintChat();
    toast(err.message, true);
  }
}
async function answerChat(run) {
  let delivered = false;
  try {
    let a = await (run.job ? waitAnswer(run) : askOnce(run));
    syncQuestions(a);
    // A local task table is an in-tab turn and does not have a server id.
    if(run.input && a.parent===run.wireParent && a.parent!==run.input.parent)a={...a,parent:run.input.parent};
    if (
      inChat(run) &&
      (run.scope === chatScope(a) ||
        (run.resume &&
          !reply &&
          a.module === current &&
          (a.project || "") === currentProject() &&
          (!a.task || a.task === chatTask()?.id) &&
          (!readingTarget || (a.ids.length === 1 && a.ids[0] === readingTarget))))
    ) {
      if (reply && a.parent === reply.id) chatTrail.push(reply);
      else chatTrail = [];
      reply = a;
      delivered = true;
      if (run.resume) {
        selectIds = new Set(a.ids);
        riAsk = a.clause || null;
        general = !!a.general;
        if (general && state.model.configured) askMode = "ai";
        rememberQuery();
      }
      chatFailure = null;
    } else {
      qaRememberAnswer(run,a);
      toast(a.transient?"工作区查询完成，返回上个页面即可查看。":"回答已完成，可在「问答记录」查看。");
    }
    if(!qa.open){qa.unread=true;qaLabels()}
  } catch (err) {
    if (inChat(run)) {
      chatFailure = {
        scope: run.scope,
        target: run.target,
        input: run.input,
        message: err.message || "未收到回答，请查看问答记录。",
      };
      const field = $("asktext");
      if (field && !field.value && run.input) field.value = query = run.input.question;
    } else toast(err.message, true);
  } finally {
    if (run.job && ticket() === run.job.job) ticket(null);
    chatRun = null;
    if (run.resume && delivered) rerenderChat();
    else if (delivered || inChat(run)) paintChat();
    else updateComposer();
  }
}
function resumeChat(active) {
  const id = ticket();
  if (!id && active?.kind !== "ask") return;
  const job = active?.kind === "ask" ? active : { job: id };
  const own = job.job === id;
  chatRun = { job, scope: own ? chatScope() : null, target: readingTarget, resume: true };
  paintChat();
  void answerChat(chatRun);
}
async function showReply(a) {
  await refresh();
  finishModal();
  if (
    current !== a.module ||
    currentProject() !== a.project ||
    (a.module==="tasks" && (a.task||"")!==(chatTask()?.id||"")) ||
    (readingTarget && (a.ids.length !== 1 || a.ids[0] !== readingTarget))
  ) {
    history.pushState(null, "", "#" + a.module + (a.project ? "/" + a.project : "") + (a.task ? "/" + a.task : ""));
    renderPath();
  }
  clearThread();
  const {trail,...answer}=a;
  reply = answer;
  chatTrail=Array.isArray(trail)?trail:[];
  riAsk = a.clause || null;
  selectIds = new Set(a.ids);
  query = "";
  general = !!a.general;
  if (general && state.model.configured) askMode = "ai";
  render();
  qaOpen();
}
function displayedAnswer(id) {
  const answer = [reply, ...chatTrail].find((a) => a && a.id === id);
  requireValue(answer, "请在问答记录中重新打开这条回答。");
  return answer;
}
async function viewCitation(id) {
  const [answerId, n] = id.split("/");
  const ref = displayedAnswer(answerId).citations[n];
  if (ref.loc!=="入库记录" && fileBy(ref.ref)?.module === "external" && state.externalLocal) {
    return sourceFor(
      { sid: ref.sid, loc: ref.loc, quote: ref.quote || ref.text, title: ref.title },
      ref.ref,
    );
  }
  modal(
    ref.loc==="入库记录"?"资料入库信息":"核对引用",
    `<h3>${esc(ref.title)}</h3><div class="sub">${esc(ref.center + " · " + ref.loc)}</div>${lines(ref.text)}${ref.loc==="入库记录"?"":block("问答中保存的是当时引用的片段。原始记录可能已有更新。")}`,
    (fileBy(ref.ref)
      ? button("material", "打开资料", "paper", "primary", ref.ref)
      : pmLookup(ref.ref) ? button("pm-view","查看差异矩阵","split","primary",ref.ref)
      : caseBy(ref.ref)
        ? button("open-case", "继续分析", "split", "primary", ref.ref)
        : projectBy(ref.ref)
          ? button("open-project", "查看项目", "work", "primary", ref.ref)
          : "") + button("close", "关闭", "", "light"),
  );
}

const formats = {
  html: "分析报告（可打印）",
  xlsx: "对照与整改工作簿（Excel）",
  actions: "整改与补证清单",
  responsibility: "责任分工表",
  revision: "制度修订草案",
  brief: "管理层简报",
  json: "结构化分析记录（JSON）",
};
const initList = (withAll = false) => [
  ...(withAll ? [["", "全部项目"]] : []),
  ...state.projects.map((p) => [p.id, p.title + (p.updated ? " · " + fmt(p.updated) : "")]),
];
const empty = (iconName, lead, body, cta = "") =>
  `<div class="empty"><span class="emptymark">${icon(iconName, 27)}</span><h3>${esc(lead)}</h3><p>${esc(body)}</p><div class="toolbar">${cta}</div></div>`;
const searchInput = () =>
  `<label class="find">${icon("search", 17)}<input id="filter" type="search" value="${esc(queryFilter)}" placeholder="搜索名称、业务、版本或标签" aria-label="筛选当前记录"></label>`;
function subnav(tabs, selected) {
  return `<div class="subnav">${tabs.map(([k, label]) => `<button ${attr("subnav", k)} aria-pressed="${k === selected}">${esc(label)}</button>`).join("")}</div>`;
}
function penaltyChart() {
  let rows = files("penalty").filter((d) => matchFile(d));
  if (!rows.length) return "";
  const seen = {},
    business = {};
  let n = 0;
  for (let d of rows) {
    let y = d.date.slice(0, 4);
    if (y) {
      seen[y] = (seen[y] || 0) + 1;
      n++;
    }
    for (let t of d.tags || []) business[t] = (business[t] || 0) + 1;
  }
  let years = Object.keys(seen).sort(),
    topics = Object.entries(business)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4);
  return section(
    "已收集的处罚材料",
    `<div class="meta">共 ${rows.length} 份　·　${n} 份已填处罚日期　·　${rows.length - n} 份日期待核</div>
 <div class="twocol pstats"><div><h4>按决定年份</h4>${years.map((y) => `<div class="chartrow"><span>${esc(y)}</span><progress max="${Math.max(...Object.values(seen))}" value="${seen[y]}"></progress><b>${seen[y]}</b></div>`).join("") || note("填写处罚决定日期后可统计。")}</div>
 <div><h4>常见标签</h4><div class="chips">${topics.map(([k, n]) => tag(k + "  " + n)).join("") || note("暂无可归类标签")}</div></div></div>
 <p class="sub">按文件计数，同一案件的多份材料可能重复。标签可重叠，不代表行业总体趋势。</p>`,
    button("trend", "问处罚趋势", "chat", "link"),
  );
}
function matchFile(d) {
  return [d.title, d.version, d.topic, d.issuer, d.date, d.number, ...(d.tags || [])]
    .join(" ")
    .toLowerCase()
    .includes(queryFilter.toLowerCase());
}
function materialArea() {
  const isGap = current === "gaps",
    isExternal = current === "external";
  const showStudy = isGap ? subview !== "files" : isExternal && subview === "readings";
  const tr = isGap
    ? [
        ["studies", "分析记录"],
        ["files", "上传的对照资料"],
      ]
    : isExternal
      ? [
          ["files", "监管文件"],
          ["readings", "提炼草稿"],
        ]
      : [];
  let selector =
    ["gaps", "outputs"].includes(current) && state.projects.length
      ? `<select class="project-control" aria-label="筛选所属项目" id="project-filter">${options(initList(true), activeProject)}</select>`
      : "";
  return `${isGap ? `<div class="sequence">${["选外规", "提炼要求", "匹配内规", "复核与导出"].map((t) => `<span>${t}</span>`).join(icon("chevron", 15))}</div>` : ""}
 ${current === "penalty" ? '<div id="penaltyChart">' + penaltyChart() + "</div>" : ""}
 <section class="panel files">
 ${tr.length ? subnav(tr, showStudy ? (isGap ? "studies" : "readings") : "files") : ""}
 <div class="filecontrols">${searchInput()}${selector}</div>
 <div id="items">${materialList(showStudy)}</div></section>`;
}
function materialList(showStudy) {
  if (showStudy) {
    const studies = state.studies.filter(
      (c) =>
        (current !== "external" || !c.results) &&
        (!currentProject() || c.initiative === activeProject) &&
        [c.title, c.businessName, c.role, c.scope, c.id]
          .join(" ")
          .toLowerCase()
          .includes(queryFilter.toLowerCase()),
    );
    if (!studies.length)
      return empty(
        "split",
        queryFilter ? "没有匹配记录" : "还没有分析记录",
        queryFilter
          ? "可以缩短关键词再找。"
          : "先在外规中心查看条款目录，再选内规进行对照。",
        button("analyse", "开始分析", "next", "primary mini") +
          button("subnav", current === "external" ? "查看监管文件" : "看上传资料", "", "link", "files"),
      );
    return `<div class="listhead">共 ${studies.length} 条记录</div>` + studies.map(studyRow).join("");
  }
  if (current === "tasks" && project()) {
    const data = projectSources(project());
    if (data.length) {
      const visible = data.filter(matchFile);
      const sections = [
        ["关联的分析原件", (d) => d.module === "external" || d.module === "internal"],
        ["参考与对照材料", (d) => d.module === "penalty" || d.module === "gaps"],
        ["任务附件", (d) => d.module === "tasks"],
      ];
      return (
        `<div class="listhead"><span>共 ${visible.length} 份</span><span>${selectIds.size ? button("batch-ask", "提问所选资料", "chat", "link") : "勾选可限定提问范围"}</span></div>` +
        (visible.length
          ? sections
              .map(([name, filter]) => {
                const group = visible.filter(filter);
                return group.length
                  ? `<h4 class="srcset">${name} · ${group.length} 份</h4>` + group.map(fileRow).join("")
                  : "";
              })
              .join("")
          : block("没有匹配的项目材料。"))
      );
    }
  }
  const docs = files(current).filter((x) => associated(x, currentProject()) && matchFile(x));
  if (!docs.length) {
    const k = current;
    const helper = {
      external: "导入监管文件后，AI 会归纳条款目录并核对原文依据。",
      internal: "批量上传或粘贴制度正文。发起匹配时，AI 会自动判断制度版本并计算覆盖率。",
      penalty: "上传处罚决定书、案例说明，或直接粘贴原文。",
      tasks: "这里仅显示单独上传的附件。已关联的外规和内规保留在各项目的「项目资料」中。",
      gaps: "上传已有对照表的文字版或分析底稿，针对原文提问。",
      outputs: "从已有分析生成文件，或上传一份自己的报告。",
    };
    return empty(
      modules[k].icon,
      queryFilter ? "没有找到匹配资料" : k==="tasks"?"还没有单独上传的补充材料":"还没有" + modules[k].noun,
      queryFilter ? "请调整关键词或选择其他项目。" : helper[k],
      button("intake", "选择文件", "up", "light mini", k) +
        button("paste", "粘贴文字", "edit", "link", k)+(k==="tasks"?'<a class="textlink" href="#tasks/projects">按项目查看原件 ↗</a>':""),
    );
  }
  return (
    `<div class="listhead"><span>共 ${docs.length} 份</span><span>${selectIds.size ? button("batch-ask", "提问所选资料", "chat", "link") : "勾选可限定提问范围"}</span></div>` +
    docs.map(fileRow).join("")
  );
}
function chooseRow(ref, name) {
  return `<input type="checkbox" name="pickrow" value="${esc(ref)}" ${selectIds.has(ref) ? "checked" : ""} aria-label="${esc("提问范围 " + name)}">`;
}
function fileRow(d) {
  const k = d.module;
  const dateText = d.date || d.created.slice(0, 10);
  return `<article class="record">
 <div class="flexrow top">${chooseRow(d.id, d.title)}
 <div class="grow"><button class="recordtitle" ${attr("material", d.id)}>${esc(d.title)}</button>
 <div class="meta">${esc([uiEdition(d.version, d.displayVersion), d.kind, k === "internal" ? "原登记 " + d.status : d.status, d.number, d.issuer, dateText].filter(Boolean).join("　·　"))}</div>
 <div class="chips">${current === "tasks" ? tag(modules[k].title) : ""}${(d.tags || [])
   .slice(0, 4)
   .map((x) => tag(x))
   .join("")}${d.warnings.length ? tag("有提示", "amber") : ""}</div>
 ${d.project ? `<a class="micro" href="#tasks/${d.project}">${esc(projectBy(d.project)?.title || "关联项目")}</a>` : ""}</div>
 ${ib("download", "下载 " + d.title, "down", d.id)}</div>
 <div class="recordactions">${button("material", "查看" + (k === "penalty" ? "案情" : "原文"), "paper", "link", d.id)}
 ${k === "internal" && !d.sample ? button("qc-register-form", "手动登记版本", "edit", "link", d.id) : ""}${k === "external" ? button("read-one", "提炼外规", "fileSearch", "link", d.id) : ""}${button("ask-one", "就此提问", "chat", "link", d.id)}${button("deep-one", "AI 拆解", "fileSearch", "link", d.id)}</div>
 </article>`;
}
function studyRow(c) {
  const scope = `${c.total} 项要求　·　${c.results} 项对照　·　${c.reviewed} 项已复核`;
  return `<article class="record"><div class="flexrow top">${chooseRow(c.id, c.title)}
 <div class="grow"><button class="recordtitle" ${attr("open-case", c.id)}>${esc(c.title)}</button>
 <div class="meta">${esc(c.role)} · ${esc(c.businessName)} · ${fmt(c.updated)}</div>
 <p class="sub">${scope}</p><div class="chips">${badge(c.results ? "已对照" : "提炼草稿", c.results ? "green" : "")}${c.missing ? badge("疑似漏项 " + c.missing, "amber") : ""}${badge("内规 " + c.internal.length + " 份")}</div></div></div>
 <div class="recordactions">${button("open-case", "继续分析", "next", "link", c.id)}${button("ask-study", "针对结果提问", "chat", "link", c.id)}
 ${button("open-project", "查看任务", "checklist", "link", c.initiative)}${button("case-output", "生成交付物", "folder", "link", c.id)}</div></article>`;
}
function detailFact(title, rows) {
  return `<details ${rows.length ? "open" : ""}><summary>${esc(title)} · ${rows.length} 段</summary>${rows.map((x) => `<small>${esc(x.loc)}</small>${lines(x.text)}`).join("") || note("正文中未识别到明显线索。")}</details>`;
}
async function material(id) {
  const d = await api("material", { id });
  const facts = d.facts;
  const details = `<div class="headrow"><h3>${esc(d.title)}</h3>${badge(d.module === "internal" ? "原登记 " + d.status : d.status)}</div>
 <div class="meta">${esc([uiEdition(d.version, d.displayVersion), d.kind, d.issuer, d.number, d.date].filter(Boolean).join(" · "))} · ${d.count} 段</div>
 ${d.created&&!d.format?note("入库时间 "+fmt(d.created)+(d.filename?"　·　"+esc(d.filename):"")):""}
 ${d.module === "internal" ? `<div class="ri-between">${polDecisionLink(polRows().find(p=>p.id===d.id) || {}) || note(d.status === "待核实" ? "AI 将在匹配外规时自动判断版本效力。" : "匹配时按登记状态和评估日判断版本效力。")}${d.sample ? "" : button("qc-register-form", "手动登记版本", "edit", "link", d.id)}</div>
 ${d.effective || d.until ? note(esc([d.effective && "登记生效日 " + d.effective,d.until && "登记失效日 " + d.until].filter(Boolean).join(" · "))) : ""}
 ${d.verification ? `<div class="ri-hint">${esc(d.verification.reviewer)} · ${fmt(d.verification.at)} · 由 ${esc(d.verification.fromVersion)} 核实登记<br>${esc(d.verification.basis)}</div>` : ""}` : ""}
 ${d.project ? `<div><a class="textlink" href="#tasks/${d.project}">关联项目 · ${esc(projectBy(d.project)?.title)}</a></div>` : ""}
 <div class="chips">${d.tags.map((x) => tag(x)).join("")}</div>
 ${d.warnings.map((x) => block(x, "warn")).join("")}
 ${facts ? `<h4>处罚要素 · 按原文关键词初筛</h4>${detailFact("事由", facts.causes)}${detailFact("处罚依据", facts.basis)}${detailFact("处罚结果", facts.outcomes)}` : ""}
 ${d.references?.length ? `<div><h4>原文提及的文件</h4>${esc(d.references.map((s) => "《" + s + "》").join("、"))}</div>` : ""}
 ${d.links?.length ? `<div><h4>在外规中心找到对应文件</h4>${d.links.map((r) => `<div class="refline"><button class="textlink" ${attr("material", r.id)}>${esc(r.title)}　${esc(uiEdition(r.version))}</button><small>${esc(r.loc)} · ${esc(r.reason)}</small></div>`).join("")}</div>` : ""}
 ${d.matrixId ? button("pm-view","回到差异矩阵","split","link",d.matrixId):""}
 ${d.removedMatrix ? block("来源差异分析已删除，本份交付物保留归档时的内容。") : d.study ? `<div>${button("open-case", "回到来源分析", "", "link", d.study)}　${note("归档时为第 " + d.revision + " 版，请注意后续变更。")}</div>` : ""}
 <h4>${d.format ? "归档内容索引" : "分段原文"}</h4>
 ${d.segments.map((r) => `<div class="excerpt"><small>${esc(r.loc)}</small>${lines(r.text)}</div>`).join("")}`;
  modal(
    modules[d.module].title + " · 资料详情",
    details,
    ib("remove-file", "移除资料", "trash", d.id, "danger") +
      button("download", "下载原件", "down", "light", id) +
      (d.module === "internal" && !d.sample ? button("pol-supplement", "补充信息", "edit", "light", id) : "") +
      (d.module === "external"
        ? button(
            "read-one",
            readReady(d) ? "查看解读" : readActive(d.reading) ? "查看进度" : "AI 解读",
            "fileSearch",
            "light",
            id,
          )
        : "") +
      button("ask-one", "就此提问", "chat", "primary", id) +
      (d.module === "external" ? "" : button("deep-one", "AI 拆解", "fileSearch", "light", id)),
    "wide",
  );
}
let uploadState = null;
dlg.addEventListener("paste",e=>tiClipboard(e));
function tiProofTemplate(t) {
  const system=t.dimension==="系统" || tiCriteria(t).visual;
  const fields=system ? ["变更单号、环境及生效时间","参数名称、实际值及起算规则","测试场景与输入数据","实际结果及记录位置"] :
    ["文件或记录名称、版本与生效日","条款号或执行时间","修订后原文或实际执行结果","记录出处与核对结果"];
  const requirement=[t.acceptance,t.next,t.source.requirement].join("");
  if(system&&/冻结/.test(requirement))fields.push("冻结及解除冻结的测试记录");
  if(/取早|较早|孰早/.test(requirement))fields.push("两种日期先后顺序的实际结果");
  return [t.code+" 整改证明",...fields.map(x=>x+"　【待填写】")].join("\n");
}
function tiProofIntake(p,t,paste,draft={}) {
  uploadState={module:"tasks",project:p.id,taskId:t.id,paste,items:[],proofDraft:draft,proofRev:draft.rev??=p.rev};
  const help=tiCriteria(t).proof;
  const context=t.taskReview?`<div class="ti-checknote">${esc(t.taskReview.message)}</div>`:"";
  modal("上传 "+t.code+" 整改证明",
    `<input id="uploadModule" type="hidden" value="tasks">
     <input id="uploadProject" type="hidden" value="${esc(p.id)}">
     <input id="attachTask" type="hidden" value="${esc(t.id)}">
     <div class="ti-proof-target"><strong>${esc(tiTitle(t))}</strong>
       <span>${esc(p.title)}</span></div>
     ${context}
     <div class="ti-proof-help"><b>建议材料</b>　${esc(help)}</div>
     ${paste?`<div class="toolbar">${button("ti-proof-template","插入文字模板","edit","link mini",t.id)}${note("请根据实际情况填写并脱敏。")}</div>
      ${area("pasteText","证明正文",draft.pasted||"","请粘贴实际条文或执行记录，最多 12 万字。",6,120000)}`:
      `<label class="drop ti-proof-drop" for="pickfiles"><strong>选择文件、拖入或粘贴截图</strong>
        <span class="sub">PNG、JPG、DOCX、文字版 PDF、TXT、MD · 最多 12 份，共 8 MB</span>
        <input type="file" id="pickfiles" multiple accept=".png,.jpg,.jpeg,.txt,.docx,.pdf,.md">
        <span id="ti-file-count" role="status"></span></label>
        ${note("按 Ctrl + V 可连续添加截图。请对照原图核对并填写文字，原图留在浏览器，不发送给模型。")}`}
     <div id="uploadNotice" class="note">先预览再确认保存。${esc(taskUploadNotice(t,true))}</div>`,
    button("switch-intake",paste?"改为上传文件":"改为粘贴文字",paste?"up":"edit","link")+
      button("preview-files","解析并预览","next","primary"),"ti-proof-dialog");
  if(!paste){wireFileDrop(draft.files);tiTrackFiles()}
}
function intake(module, paste = false, taskId = "", chosenProject = currentProject()) {
  if (module === "external" && state.externalLocal) {
    finishModal();
    if (current !== "external" || readingTarget) {
      history.pushState(null, "", "#external");
      renderPath();
    }
    if (paste) showReadPaste();
    else pickReading();
    return;
  }
  rememberQuery();
  const k = module in modules ? module : "external";
  if (module === "home" && state.externalLocal) {
    modal(
      "选择资料类型",
      `<div class="rd-types">${keys.map((m) => button("intake", modules[m].title, modules[m].icon, "light", m)).join("")}</div>${block("外规导入后会自动发送给已配置的 AI 解读，可能计费。其他资料仍可先预览并选择保存范围。")}`,
    );
    return;
  }
  const p=projectBy(chosenProject);
  const t=k==="tasks" && taskId && p?.work.find(v=>v.id===taskId);
  if(t?.source)return tiProofIntake(p,t,paste);
  uploadState = { module: k, paste, taskId, items: [] };
  modal(
    "加入资料",
    `<div class="twocol">
 ${select(
   "uploadModule",
   "放入哪个板块",
   keys.map((m) => [m, modules[m].title]),
   k,
 )}
 ${select("uploadProject", "关联项目（选填）", [["", "暂不关联"], ...initList()], chosenProject)}</div>
 <div id="taskAttachment"></div>
 ${
   paste
     ? area("pasteText", "粘贴正文", "", "请输入有权使用的文字，最多 12 万字。", 9, 120000)
     : `<label class="drop" for="pickfiles">${icon("up", 28)}<strong>选择一个或多个文件</strong>
 <span class="sub">DOCX、文字版 PDF、TXT、MD · 每批至多 12 份，合计 8 MB</span>
 <input type="file" id="pickfiles" multiple accept=".txt,.docx,.pdf,.md"></label>`
 }
 <div id="uploadNotice" class="note"></div>
 `,
    button("switch-intake", paste ? "改为上传文件" : "改为粘贴文字", paste ? "up" : "edit", "link") +
      button("preview-files", "解析并预览", "next", "primary"),
  );
  const wireTarget = () => {
    const p = projectBy(text("uploadProject"));
    const internal = text("uploadModule") === "internal";
    dlg.querySelector('[data-do="preview-files"]').innerHTML = icon("next")+ (internal ? "识别制度信息" : "解析并预览");
    const disclosure = internal
      ? "工作台会读取制度并预填信息，没找到的可以跳过。发起 AI 匹配时会向模型发送资料。请使用获准的脱敏材料。"
      : "先预览，再确认保存。请使用有权处理的已脱敏材料，上传前检查文件内的客户信息。";
    $("taskAttachment").innerHTML =
      p && text("uploadModule") === "tasks"
        ? select(
            "attachTask",
            "关联任务（选填）",
            [["", "跟随整个项目"], ...p.work.map((t) => [t.id, t.code + " " + t.title])],
            taskId,
          )
        : "";
    const describe = () => {
      const t = p?.work.find(r => r.id === text("attachTask"));
      $("uploadNotice").textContent = t?.source ? "仅本批文件参与验证，截图请附可解析文字。"+taskUploadNotice(t,true) : disclosure;
    };
    if ($("attachTask")) $("attachTask").onchange = describe;
    describe();
  };
  $("uploadProject").onchange = wireTarget;
  $("uploadModule").onchange = () => {
    if (text("uploadModule") === "external" && state.externalLocal) {
      const chosen = Array.from($("pickfiles")?.files || []),
        pasted = text("pasteText");
      finishModal();
      history.pushState(null, "", "#external");
      renderPath();
      if (paste) showReadPaste(pasted);
      else if (chosen.length)
        modal(
          "导入外规并解读",
          block("已选择 " + chosen.length + " 份文件。导入后会将正文发送给配置的模型，可能计费。"),
          button("close", "取消", "", "light") +
            '<button id="rd-chosen" class="btn primary">导入并解读</button>',
        );
      if ($("rd-chosen"))
        $("rd-chosen").onclick = () => {
          finishModal();
          chooseReading(chosen);
        };
      return;
    }
    wireTarget();
  };
  wireTarget();
  wireFileDrop();
}
function wireFileDrop(previous) {
  if ($("pickfiles")) {
    const pick = $("pickfiles"),
      drop = pick.parentElement;
    if(previous?.length)pick.files=previous;
    drop.ondragover = (e) => {
      e.preventDefault();
      drop.classList.add("over");
    };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => {
      e.preventDefault();
      drop.classList.remove("over");
      if (e.dataTransfer.files.length){
        pick.files = e.dataTransfer.files;
        pick.dispatchEvent(new Event("change",{bubbles:true}));
      }
    };
  }
}
function encodeFile(f) {
  return new Promise((ok, no) => {
    let r = new FileReader();
    r.onload = () => ok(String(r.result).split(",")[1]);
    r.onerror = () => no(Error("无法读取该文件。"));
    r.readAsDataURL(f);
  });
}
async function previewFiles() {
  const u = uploadState;
  u.module = text("uploadModule");
  u.project = text("uploadProject");
  u.taskId = text("attachTask");
  const attached = u.module === "tasks" && projectBy(u.project)?.work.find(t => t.id === u.taskId && t.source);
  if(u.proofDraft)requireValue(attached,"原任务已不可用，请返回任务总览重新选择。");
  const raw = [];
  if (u.paste) {
    requireValue(text("pasteText"), "请先粘贴正文。");
    if(attached) {
      requireValue(!text("pasteText").includes("【待填写】"),"文字模板尚未填完，请补全实际记录或移除不适用的字段。");
      (u.proofDraft??={}).pasted=$("pasteText").value;
    }
    raw.push({ text: text("pasteText") });
  } else {
    const ls = [...$("pickfiles").files];
    requireValue(ls.length && ls.length <= 12, "请选择 1 至 12 份材料。");
    if(attached){
      requireValue(ls.every(f=>/\.(txt|docx|pdf|md|png|jpe?g)$/i.test(f.name)),"请使用 PNG、JPG、DOCX、文字版 PDF、TXT 或 MD。");
      (u.proofDraft??={}).files=$("pickfiles").files;
    }
    requireValue(ls.reduce((x, f) => x + f.size, 0) <= 8 * 1024 * 1024, "本批文件总大小不能超过 8 MB。");
    for(const f of ls){
      if(attached&&/\.(png|jpe?g)$/i.test(f.name))raw.push(await tiReadImage(u,f,raw.length));
      else raw.push({filename:f.name,file:await encodeFile(f)});
    }
  }
  u.items = [];
  for (const x of raw) {
    if(x.image){u.items.push(x);continue}
    let p = await api("parse", x);
    let title = x.filename ? x.filename.replace(/\.[^.]+$/, "") : crop(p.text.split(/\r?\n/)[0], 52);
    u.items.push({ raw: x, p, title });
  }
  const m = u.module;
  u.verify = attached && state.model.configured ? {verify:true, consent:true, generation:state.model.generation} : null;
  const catalogs = m === "internal" && state.model.configured ? pmCatalogs() : [];
  u.matchScope = catalogs.length && catalogs.length <= 20
    ? {externals:catalogs.map(d=>d.id),generation:state.model.generation,riskRev:state.riskRev||0} : null;
  if (m === "internal") return polPreview(u, catalogs);
  if(attached){
    u.proofDraft??={};
    u.proofRev??=projectBy(u.project).rev;
  }
  const proofSummary=attached&&[
    attached.verification?.verdict==="通过"&&"保存新证明会重新打开此任务并替换上次验证结论。",
    u.items.some(x=>x.image)?"只保存核对后的文字。请对照原图检查数字、日期和符号，原图不会发给模型。":"请核对解析文字，确保条文、参数和测试结果完整。"].filter(Boolean).join("\n");
  modal(
    attached ? attached.code+" · 核对本批 "+u.items.length+" 份证明" : "预览 " + u.items.length + " 份" + modules[m].noun,
    `<div class="headrow">${badge(modules[m].title, "green")}${note(projectBy(u.project)?.title || "未关联项目")}</div>
 ${attached
    ? `<strong>${esc(tiTitle(attached))}</strong>
       <div class="ti-proof-help">${esc(proofSummary)}</div>${tiProofCarry(u,attached)}`
    : block("保存前请核对标题、版本和资料状态。", "warn")}
 ${u.items
   .map(
     ({ p, title, image }, i) => `<section class="preview">${image&&u.items.length===1?"":`<h4>${i + 1}　${esc(image?.name||p?.filename||title)}</h4>`}
 ${field("upTitle" + i, "资料名称", title, "请填写名称", 160)}
 ${attached?"<details><summary>版本与资料信息</summary>":""}
 <div class="twocol">
 ${field("upVersion" + i, "版本", "V1", "例如 2026 年修订版", 50)}
  ${select("upStatus" + i, "资料状态", ["待核实", "现行", "草案", "已失效"], "待核实")}
 ${field("upTopic" + i, "业务标签", "", "例如个人贷款、托管", 100)}
 ${field("upDate" + i, m === "penalty" ? "处罚决定日期" : "发布日期", "", "", 10, "date")}</div>
 <details><summary>更多信息 · 机关、文号和有效期</summary>
  <div class="twocol">${field("upIssuer" + i, "发文机关", "", "", 130)}${field("upNo" + i, "文号", "", "", 120)}
 ${field("upEffective" + i, "生效日", "", "", 10, "date")}${field("upUntil" + i, "失效日", "", "", 10, "date")}</div></details>
 ${attached?"</details>":""}
 ${image?tiImageEditor(image,i):`${p.warnings.map((x)=>block(x,"warn")).join("")}
 <details ${u.items.length===1?"open":""}><summary>解析预览 · ${p.count} 段 · ${p.length} 字</summary><div class="scrolltext">${lines(p.text)}</div></details>`}</section>`,
   )
    .join("")}`,
    attached ? `${u.items.some(x=>x.image)?'<button type="button" class="btn link mini ti-review-reminder" data-do="ti-unchecked" id="ti-image-reminder"></button>':""}${u.verify?`<span class="ti-send-note">${esc(taskUploadNotice(attached))}</span>`:""}
      ${button("ti-proof-back","返回修改","back","link",attached.id)}
      ${u.verify?button("ti-local-save","仅保存到工作区","","light"):""}
      ${button("save-files",u.verify?"保存并发送验证":"确认保存到工作区","tick","primary")}`
      : button("close", "取消", "", "light") + button("save-files","确认保存到工作区","tick","primary"),
    attached?"wide ti-preview":"wide",
  );
  if(attached)tiProofInputs(u);
}
async function saveFiles(localOnly=false) {
  const u = uploadState;
  if(u.proofDraft)await tiReviewImages(u);
  const matchAfterSave = $("pm-auto-import")?.checked && u.matchScope ? {...u.matchScope,day:state.today,trendEnd:trCutoff()} : null;
  const batch = u.items.map(({ raw, p }, n) => u.module === "internal" ? {
    ...raw, digest:p.digest, ...polCollect(u.policyDrafts[n]),
  } : ({
    ...raw,
    digest: p.digest,
    title: text("upTitle" + n),
    version: text("upVersion" + n),
    status: text("upStatus" + n),
    topic: text("upTopic" + n),
    date: text("upDate" + n),
    issuer: text("upIssuer" + n),
    number: text("upNo" + n),
    effective: text("upEffective" + n),
    until: text("upUntil" + n),
  }));
  const saved = await api("intake", {
    module: u.module,
    project: u.project,
    task: u.taskId,
    files: batch,
    confirm: true,
    ...(u.proofDraft?{proofRev:u.proofRev,carryProofs:[...(u.proofDraft.carry||[])]}:{}),
    ...(localOnly?{}:u.verify),
  });
  const docs = Array.isArray(saved) ? saved : saved.docs;
  finishModal();
  await refresh();
  uploadState = null;
  const fromHome = current === "home";
  if (u.module === "tasks" && projectBy(u.project)?.work.some(t => t.id === u.taskId && t.source)) {
    route("tasks", u.project, u.taskId);
    if (saved.verifyJob) {
      toast("已保存整改证明，AI 正在验证。");
      taskVerifyTrack(saved.verifyJob).catch(errorMessage);
    } else toast(saved.verifyMessage || (state.model.configured?"已保存到工作区。可在任务中验证最新证明。":"已保存证明。配置模型后即可验证。"));
    return;
  }
  if (fromHome) {
    selectIds = new Set([
      ...(selectIds.size + docs.length <= 60 ? selectIds : []),
      ...docs.map((d) => d.id),
    ]);
    general = false;
    clearThread();
    render();
  } else {
    let proj = ["gaps", "outputs", "tasks"].includes(u.module) ? u.project : "";
    history.pushState(null, "", "#" + u.module + (proj ? "/" + proj : ""));
    current = u.module;
    activeProject = proj;
    activeTask = u.taskId;
    taskFilter = "";
    queryFilter = "";
    subview = "files";
    resetChat();
    selectIds = new Set(docs.map((x) => x.id));
    render();
    window.scrollTo(0, 0);
  }
  toast(u.module === "internal"
    ? `已保存 ${docs.length} 份制度。` + (matchAfterSave ? "正在发起 AI 匹配。" : "可在内部制度中心点击「补充信息」。")
    : `已保存 ${docs.length} 份资料，已选作提问范围。`);
  if(matchAfterSave && u.module==="internal")await pmRun({...matchAfterSave,ids:docs.map(d=>d.id),auto:true,autoTasks:true});
}

function projectRow(p) {
  const m = p.metrics,
    phase = p.phases.find((x) => x.total && x.status !== "已完成");
  const counts=["review","history","closed"].map(k=>p.work.filter(t=>t.taskReview?.kind===k).length);
  const summary=counts.some(Boolean) ? ["当前 "+m.total+" 项",...counts.map((n,i)=>n&&(["待核对","历史待办","已处理"][i]+" "+n+" 项"))].filter(Boolean).join(" · ") : m.total+" 项工作";
  return `<a class="projectrow" href="#tasks/${p.id}"><span class="grow"><strong>${esc(p.title)}</strong><small>${esc(p.business)} · ${esc(p.owner || "负责人待定")}</small><small>${summary}</small></span>
 <span class="progresscell"><small>${esc(m.total ? phase?.name || "全部完成" : "未安排工作")} · ${m.total ? m.average + "%" : "—"}</small><progress max="100" value="${m.average}"></progress></span>${icon("chevron", 17)}</a>`;
}
// Keep task identity in the route. R/G are display codes scoped to a regulation and batch.
const taskHref = (p,t) => "#tasks/"+encodeURIComponent(p.id)+"/"+encodeURIComponent(t.id);
// 老版可手动勾选完成。这些记录保留原始进度，但只有带验收依据的任务才计入内化完成率。
const taskState = t => t.taskReview?.kind==="closed"?(t.taskReview.label||"已处理"):t.status === "已完成" && t.verification?.verdict !== "通过" ? "待复核" : t.status;
const taskLate = t => tiOpen(t) && t.due && t.due < state.today;
const taskPriority = t => badge(t.priority+"优先级", t.priority === "高" ? "red" : t.priority === "中" ? "amber" : "");
const taskStateName = status => status === "待复核" ? "待验证" : status;
const taskStatus = t => badge(taskStateName(taskState(t)), taskState(t) === "已完成" ? "green" : taskLate(t) ? "red" : "");
const taskProofs = t => files("tasks").filter(d => d.linkedTask === t.id);
const taskFields = {term:"",status:"",project:"",dimension:"",scope:"",owner:"",priority:"",pick:"",until:"",sort:"",more:""};
const tiKind = t=>t.taskReview?.kind||"active";
const tiBadge = t=>tiKind(t)==="closed"?taskStatus(t):t.taskReview ? badge(tiKind(t)==="history"?"历史待办":"待核对",tiKind(t)==="history"?"":"amber") : "";
function tiSwitch(tasks, selected) {
  if(!tasks.some(t=>t.taskReview) && !tasks.length)return "";
  const counts=[["active","当前任务"],["review","待核对"],["history","历史待办"],
    ...(tasks.some(t=>tiKind(t)==="closed")?[["closed","已处理"]]:[]),["all","全部记录"]];
  return '<div class="ti-scope" role="group" aria-label="按任务来源筛选">'+counts.map(([key,label])=>{
    const n=tasks.filter(t=>key==="all"||tiKind(t)===key).length;
    return '<button class="btn mini '+(selected===key?'primary':'light')+'" type="button" data-do="ti-scope" data-id="'+key+'" aria-pressed="'+(selected===key)+'" '+(!n?'disabled':'')+'>'+label+' · '+n+'</button>';
  }).join("")+'</div>';
}
function tiDefault(tasks,requested) {
  if (requested==="all")return "all";
  return [requested,"active","review","history","closed"].find(k=>k&&tasks.some(t=>tiKind(t)===k))||"all";
}
const taskQueue = () => state.projects.flatMap(p => p.work.filter(t => t.source).map(t => ({p,t}))).sort(trTaskOrder);
const taskChain = t => [t.source.code,t.source.row,t.code].map(esc).join(" → ");

// Scope and filters are applied before counts and recommendations. No global
// recommendation outside the list: a promoted item is still a normal row.
let tiRecent=null, tiReturn=null;
const tiLabel = {active:"当前任务",review:"待核对",history:"历史待办",closed:"已处理",all:"全部记录"};
const tiTitle = t => t.title.replace(/^R-\d+(?:\.\d+)*\s+/i,"") || t.title;
const tiOpen = t => tiKind(t)!=="closed" && taskState(t)!=="已完成";
const tiSoon = t => tiOpen(t) && t.due && t.due>=state.today && Date.parse(t.due)-Date.parse(state.today)<7*86400000;
const tiPicks = {
  high:["高优先级未完成",t=>tiOpen(t)&&t.priority==="高"],
  soon:["7 天内到期",tiSoon],
  late:["已逾期",taskLate],
  done:["已完成",t=>taskState(t)==="已完成"]
};
function tiBatchLabel(t) {
  const b=pmLookup(t.source.batch);
  return b?fmt(b.created):"原批次不可用";
}
function taskLineage(t) {
  const p=project(), s=t.source;
  if(!s || !p) return "";
  // Display codes are local to one regulation. Never join unrelated projects.
  const linked=p.work.filter(v=>v.source && v.source.external===s.external &&
    (v.source.code===s.code || v.source.related?.includes(s.row) || s.related?.includes(v.source.row)));
  const order=["active","review","history","closed"];
  if(!linked.some(v=>v.source.batch!==s.batch))return "";
  linked.sort((a,b)=>order.indexOf(tiKind(a))-order.indexOf(tiKind(b))||tiBatchLabel(b).localeCompare(tiBatchLabel(a)));
  const active=linked.filter(v=>!v.taskReview);
  const others=linked.filter(v=>v.taskReview&&tiKind(v)!=="closed");
  const summary=others.length?"同一依据涉及 "+others.length+" 项历史或待核对记录，请先核对分工":"同一依据涉及多个批次，请先核对分工";
  return `<details class="ti-versions"><summary>${t.taskReview&&active.length?"查看对应当前任务 "+active.map(v=>esc(v.code)).join("、"):summary}</summary>
    <p>以下按同一项目、外规和编号关联。编号相同仍可能涉及不同分工。各批次分别匹配模拟处罚，核对范围可能变化，宗数不可相加。</p>
    ${linked.map(v=>{
      const r=v.source.risk, b=pmLookup(v.source.batch);
      const trend=r?.usable?` · 本期 ${r.current} 宗 / 前期 ${r.previous} 宗`:"";
      return `<div><a href="${taskHref(p,v)}" ${t===v?'aria-current="page"':""}>${esc(tiLabel[tiKind(v)])} · ${esc(v.code)}　${esc(tiTitle(v))}</a>
        <small>${esc(tiBatchLabel(v))}${b?" · "+b.policies.length+" 份内规":""}${esc(trend)}${b?'　<a href="'+trUrlRow(b.id,v.source.row)+'">查本批依据 ↗</a>':""}
        ${b&&mxPrevious(b)?button("mx-compare","与上批比较","","link mini",b.id+","+v.source.row):""}</small></div>`;
    }).join("")}</details>`;
}
function tiReset(){
  for (const field of Object.keys(taskFields)) taskFields[field]="";
  tiReturn=null;
}
function tiDashboard(){
  const all=taskQueue(), rows=all.filter(r=>!r.t.taskReview);
  if(!all.length)return "";
  const last=tiRecent && all.find(({t})=>tiRecent.t.id===t.id);
  const item=last || rows.find(({t})=>tiOpen(t)&&!t.source.outdated&&!t.source.removed);
  const picks=["high","soon","late","review"].map(k=>{
    const n=k==="review"?all.filter(({t})=>tiKind(t)==="review").length:rows.filter(({t})=>tiPicks[k][1](t)).length;
    return `<button data-do="ti-home" data-id="${k}" ${n?"":"disabled"}><span>${k==="review"?"待核对":tiPicks[k][0]}</span><strong>${n}</strong>${icon("chevron",15)}</button>`;
  }).join("");
  return `<section class="ti-home"><div class="ti-home-metrics">${picks}</div>
    ${item?`<a class="ti-resume" href="${taskHref(item.p,item.t)}"><span>${last?"继续查看":"建议先办"}　${esc(item.t.code)}${item.t.taskReview?" · "+tiLabel[tiKind(item.t)]:""}</span><strong>${esc(tiTitle(item.t))}</strong><small>${esc(item.p.business||item.p.title)} · ${taskSuggested(item.t)?"建议 ":""}${esc(item.t.owner||"责任方待定")} · ${esc(item.t.due||"期限待定")}</small>${icon("next",17)}</a>`:""}</section>`;
}
function taskOverview() {
  const rows=taskQueue();
  if (!rows.length) return empty("checklist","当前没有从差异分析生成的任务",
    "完成内外规对照后，系统会为部分满足和未满足的事项生成整改任务。",
    '<a class="btn primary mini" href="#gaps">查看差异分析</a>');
  const values=key=>[...new Set(rows.map(({t})=>t[key]).filter(Boolean))];
  const choices = {
    project: [["","全部项目"],...[...new Set(rows.map(r=>r.p))].map(p=>[p.id,p.title])],
    owner: [["","全部责任方"],...values("owner").map(v=>[v,v]),["-","未指定"]],
    priority: [["","全部优先级"],...["高","中","低"].map(v=>[v,v+"优先级"])],
    dimension: [["","全部维度"],...values("dimension").map(v=>[v,v])]
  };
  choices.status=[["","全部状态"],...[...new Set(rows.map(({t})=>taskState(t)))].map(v=>[v,taskStateName(v)]),["late","已逾期"]];
  const selectField=key=>{
    const opts=choices[key];
    if (!opts.some(([v])=>v===taskFields[key])) taskFields[key]="";
    return `<select data-ti="${key}" aria-label="${opts[0][1]}">${options(opts,taskFields[key])}</select>`;
  };
  return `<div class="ti-tools">
      <label class="find">${icon("search",17)}<input type="search" data-ti="term" value="${esc(taskFields.term)}" placeholder="任务、编号或责任方" aria-label="搜索任务"></label>
      <div id="ti-standard">${["project","owner","priority"].map(selectField).join("")}</div>
      <button class="btn light" data-do="ti-more" aria-expanded="${!!taskFields.more}" aria-controls="ti-standard ti-extra">${icon("cog",16)}<span class="ti-more-full">${taskFields.more?"收起筛选":"更多筛选"}</span><span class="ti-more-short">${taskFields.more?"收起":"筛选"}</span></button>
      ${button("ti-reset","重置","","link")}
    </div>
    <div id="ti-extra" ${taskFields.more?"":"hidden"}>${selectField("dimension")}${selectField("status")}
      <label>截止至<input type="date" aria-label="截止至" data-ti="until" value="${esc(taskFields.until)}"></label>
    </div><div id="ti-results">${taskResults(rows)}</div>`;
}
function tiSuggestionButtons(rows){
  const groups=new Map();
  for(const {p,t} of rows){
    if(!t.taskReview?.suggestion)continue;
    if(!groups.has(p))groups.set(p,[]);
    groups.get(p).push(t.id);
  }
  return [...groups].map(([p,ids])=>button("ti-merge",(groups.size>1?crop(p.title,10)+" · ":"")+"归并建议 "+ids.length+" 组","split","link mini ti-merge-btn",[p.id,...ids.slice(0,100)].join(","))).join("");
}
function taskResults(rows) {
  const {term,status,project,dimension,owner,priority,until,pick}=taskFields;
  const key=mxKey(term);
  const matched=rows.filter(({p,t})=>{
    const s=t.source;
    return (!project || p.id===project) && (!dimension || t.dimension===dimension)
      && (!owner || (t.owner||"-")===owner) && (!priority || t.priority===priority)
      && (!until || t.due && t.due<=until)
      && (!status || (status==="late" ? taskLate(t) : status===taskState(t)))
      && (!key || [t.code,t.legacyCode,t.title,t.owner,p.title,s.code,s.row,s.title,s.regulation,s.gap,t.priority+"优先级",t.dimension,t.due,taskStateName(taskState(t)),s.level+"风险"]
          .some(value=>mxKey(value).includes(key)));
  });
  const list=matched.map(v=>v.t),scope=tiDefault(list,taskFields.scope);
  const base=matched.filter(({t})=>scope==="all"||tiKind(t)===scope);
  const filtered=pick?matched.filter(({t})=>tiPicks[pick][1](t)):matched;
  const found=filtered.filter(({t})=>scope==="all"||tiKind(t)===scope);
  const focus=!key && (scope==="active"||scope==="all") && !pick &&
    found.find(({t})=>!t.taskReview && tiOpen(t) && !t.source.removed && !t.source.outdated);
  const quick=[["","全部",()=>true],...Object.entries(tiPicks).map(([k,[n,fn]])=>[k,n,fn])];
  const summary=quick.map(([k,label,fn])=>{
    const n=base.filter(({t})=>fn(t)).length;
    return `<button type="button" data-do="ti-pick" data-id="${k}" aria-pressed="${pick===k}" ${!n&&pick!==k?"disabled":""}>${label} <strong>${n}</strong></button>`;
  }).join("");
  const labels=[projectBy(project)?.title,owner,priority&&priority+"优先级",dimension,
    status&&taskStateName(status==="late"?"已逾期":status),until&&"截止至 "+until].filter(Boolean);
  const actionable=found.filter(({t})=>tiKind(t)!=="closed");
  const suggestions=tiSuggestionButtons(filtered);
  const filters=`<div class="ti-over"><div class="ti-quick" aria-label="快捷筛选">${summary}</div>
    <span class="ti-number" aria-live="polite">${found.length} 项${actionable.length&&!pick?" · 完成率 "+Math.round(100*actionable.filter(({t})=>!tiOpen(t)).length/actionable.length)+"%":""}</span></div>
    ${labels.length?'<div class="ti-applied">'+esc(labels.join("　·　"))+'</div>':""}
    <div class="ti-groupbar">${tiSwitch(filtered.map(({t})=>t),scope)}${suggestions||'<small>建议日期也计入到期提醒</small>'}</div>`;
  if(!found.length)return filters+empty("search","没有匹配的任务","请调整筛选条件或查看其他任务来源。",button("ti-reset","清除全部筛选","","light"));
  const renderRow=row=>{
    const {p,t}=row, proposed=taskSuggested(t);
    const kit=focus===row?'<span class="ti-first">建议先办</span>':"";
    const line=tiKind(t)!=="active"?tiBatchLabel(t)+" · ":"";
    const fields=esc([t.code,t.dimension, t.source.regulation||p.title].filter(Boolean).join("  ·  "));
    return `<a href="${taskHref(p,t)}" data-row="${esc(t.id)}" class="ti-line" title="${esc(t.title+" · "+p.title)}">
      <span class="ti-title"><b>${kit}${esc(tiTitle(t))}</b><small>${esc(line)}${fields}</small></span>
      <span>${taskPriority(t)}</span>
      <span>${esc(t.owner||"未指定")}${proposed&&t.owner?'<small>建议分工</small>':""}</span>
      <span>${esc(t.due||"未设期限")}${taskLate(t)?badge("已逾期","red"):proposed&&t.due?'<small>建议日期</small>':""}</span>
      <span>${taskStatus(t)}${t.progress>0&&t.progress<100?`<small>${t.progress}%</small><progress aria-label="任务进度" max="100" value="${t.progress}"></progress>`:""}</span>
      ${icon("chevron",16)}</a>`;
  };
  const columns=`<div class="ti-line ti-legend"><span>任务 / 来源</span><span>优先级</span><span>责任方</span>
    <button data-do="ti-sort" title="切换截止日排序">截止日期 ${({asc:"↑",desc:"↓"})[taskFields.sort]||"↕"}</button>
    <span>状态</span><span></span></div>`;
  const body=["active","review","history","closed"].map(k=>{
    const group=found.filter(({t})=>tiKind(t)===k);
    if(!group.length)return "";
    if(taskFields.sort)group.sort(({t:a},{t:b})=>!a.due||!b.due?Number(!a.due)-Number(!b.due):(taskFields.sort==="asc"?1:-1)*a.due.localeCompare(b.due));
    return (scope==="all"||k!=="active"?`<h3 class="ti-band">${tiLabel[k]} · ${group.length}${k==="history"?"　先看较新判断，避免重复执行":k==="review"?"　请先核对原文和分工":""}</h3>`:"")+group.map(renderRow).join("");
  }).join("");
  return filters+'<div class="ti-index">'+columns+body+'</div>';
}

function tiCard(t) {
  return `<span class="headrow"><small>${esc(t.code)} · ${esc(t.dimension||"整改")}</small>${tiBadge(t)||taskStatus(t)}</span>
    <b>${esc(tiTitle(t))}</b>`;
}
function taskProject(p, tasks) {
  const links=projectSources(p);
  const others=p.work.filter(t=>!t.source);
  const view=subview==="files" ? "files" : subview==="tasks" && others.length ? "tasks" : "remediate";
  const tabs=subnav([["remediate","差距整改 · "+tasks.length],
    ...(others.length?[["tasks","其他任务 · "+others.length]]:[]),["files","项目资料 · "+links.length]],view);
  const nav=`<div class="headrow ti-projecthead"><a class="textlink" href="#tasks">${icon("back",16)} 任务总览</a>
    <h2>${esc(p.title)}</h2>
    <div class="toolbar">${button("intake","上传资料","up","link","tasks")}${button("edit-task","添加任务","plus","link")}${button("edit-project","项目设置","cog","link",p.id)}</div></div>
    ${tabs}`;
  if (view==="files") return `<section class="panel">${nav}${searchInput()}<div id="items">${materialList(false)}</div></section>`;
  if (view==="tasks") return `<section class="panel">${nav}${taskRows({...p,work:others})}</section>`;
  const chosen=tasks.find(t=>t.id===activeTask) || tasks.find(t=>!t.taskReview) || tasks[0];
  const scope=taskFields.scope==="all"?"all":tiKind(chosen);
  const shown=tasks.filter(t=>scope==="all"||tiKind(t)===scope);
  return `<section class="panel ti-workspace">${nav}
    <div class="ti-groupbar">${tiSwitch(tasks,scope)}${tiSuggestionButtons(tasks.map(t=>({p,t})))}</div>
    <div class="ti-split">
      <nav aria-label="项目整改任务" class="ti-list">${shown.map(t=>
        `<a href="${taskHref(p,t)}" ${chosen===t?'aria-current="true"':""}>${tiCard(t)}</a>`).join("")}</nav>
      <article id="ti-detail" data-task="${esc(chosen.id)}">${taskDetail(chosen)}</article>
    </div></section>`;
}
// Keep legacy recommendation snapshots intact for AI verification and export.
// Show the underlying obligation when older plans repeat the action as acceptance.
function taskSuggested(t) {
  return !!t.source && tiKind(t)!=="closed" && t.origin!=="手动派发" && !t.historyCount && t.verification?.verdict!=="通过";
}
function tiCriteria(t) {
  const s=t.source;
  const normalize=x=>String(x||"").replace(/[\s，。！？；：、,.!?:;]+/g,"");
  const same=(a,b)=>!!a && normalize(a)===normalize(b);
  const legacy=!t.acceptance || same(t.acceptance,t.next) || same(t.acceptance,s.advice);
  const visual=/截图|截屏|屏幕快照/.test([t.acceptance,t.evidence].join(""));
  const generic=!t.evidence || same(t.evidence,"能够证明该项差距已整改的制度原文或执行记录")
    || same(t.evidence,t.acceptance) || same(t.evidence,t.next);
  let criteria=t.acceptance, proof=t.evidence;
  if(legacy){
    criteria=s.requirement ? "核对修订后的条文或执行记录，确认以下要求已落实。\n"+s.requirement :
      "对照原始差距，逐项记录修订前后变化及实际执行结果。";
    if(/较早|取早|孰早/.test(s.requirement||""))
      criteria+="\n分别测试两个日期先到的情形，确认两次均按较早日期执行。";
  }
  if(generic)proof="修订文本请注明制度名、条款号和生效日。提交执行记录时请列出实际日期、操作及结果。";
  if(visual) {
    criteria=criteria?.replace(/^(?:系统配置|配置|参数|测试|日志)?(?:截图|截屏|屏幕快照)(?:或测试记录)?(?:显示|表明|证明)(?=.{5,})/,"");
    proof=(proof||"")+"\n送验前请核对截图文字并保留原图。";
  }
  const advice=t.next && !same(s.advice,t.next)&&!same(s.advice,t.acceptance)?s.advice:"";
  return {criteria,proof,advice,visual,derived:legacy||generic||visual};
}
function tiSourceText(text) {
  const refs=new Map();
  const description=(text||"").replace(/\b(D[0-9a-f]{20})\s*(?:P(\d{4,}))?/gi,(_,id,n)=>{
    const doc=fileBy(id);
    if(doc)refs.set(id,doc.title);
    return (doc?"《"+doc.title+"》":"关联内规")+(n?"第 "+Number(n)+" 段":"");
  });
  return {description,refs};
}
function tiLatestProofs(t,docs=taskProofs(t)) {
  return t.proofIds ? docs.filter(d=>t.proofIds.includes(d.id)) : docs.slice(0,12);
}
function taskDetail(t) {
  const s=t.source, v=t.verification, docs=taskProofs(t);
  const batch=pmLookup(s.batch);
  const live=!s.removed && batch;
  const current=live && !s.outdated && !batch.outdated && fileBy(s.external);
  const url=current && "#external/read/"+[s.external,s.code,s.batch].map(encodeURIComponent).join("/");
  const codeLink=(url,label)=>url?`<a class="textlink" href="${esc(url)}">${esc(label)} ↗</a>`:`<span>${esc(label)}</span>`;
  const busy=v?.verdict==="正在验证" || checkingTasks.has(t.id);
  const verified=v?.verdict==="通过";
  const review=busy?"正在验证":v?.verdict;
  const latest=tiLatestProofs(t,docs);
  const past=docs.filter(d=>!latest.includes(d));
  const closed=tiKind(t)==="closed";
  const model=state.model.configured, canVerify=!closed && latest.length && !busy && !verified;
  const proof=v?.docId && docs.find(d=>d.id===v.docId);
  const suggested=taskSuggested(t);
  const info=tiCriteria(t), source=tiSourceText(s.current);
  const reviewable=!!t.taskReview && !verified && !closed;
  const recentReview=t.note?.split("\n").find(line=>line.startsWith("【核对记录 "));
  const actions=(reviewable ? button("ti-review",recentReview?"复查核对记录":"核对并记录分工","checklist","primary mini",t.id,busy):"")+
    (!closed?button("task-attach",verified?"提交新证明":"上传整改证明","up",reviewable?"light mini":"primary mini",t.id,busy):"")+
    (!closed&&!verified?button("edit-task","更新任务","edit","light mini",t.id,busy):"")+
    button("ask-task","问助手","chat","link",t.id);
  return `<div class="ti-heading">
      <div class="headrow"><h2><span>${esc(t.code)}</span> ${esc(tiTitle(t))}</h2><div class="chips">${tiBadge(t)}${closed?"":taskPriority(t)+taskStatus(t)}</div></div>
      <div class="ti-chain">${codeLink(url,"外规 "+s.code)}<span> · </span>${codeLink(live&&pmRowHref(s.batch,s.row),"差异 "+s.row)}<span> · ${esc(t.dimension||"整改")} · ${esc(t.progress)}%</span><a class="ti-back" href="#tasks">${icon("back",14)} 返回清单</a></div>
    </div>
    ${t.taskReview ? `<div class="ti-checknote">${esc(t.taskReview.message)}
      ${t.taskReview.latest&&pmLookup(t.taskReview.latest)?codeLink("#gaps/matrix/"+encodeURIComponent(t.taskReview.latest),"查看同范围分析"):""}
      ${recentReview?`<p>${esc(recentReview)}</p>`:""}</div>` : ""}
    ${tiResolutionLinks(t)}
    <div class="ti-meta"><span>${suggested?"建议责任方":"责任方"} <b>${esc(t.owner || "未指定")}</b></span>
      <span>${suggested?"建议截止日":"截止日"} <b>${esc(t.due || "未设期限")}</b> ${taskLate(t)?badge("已逾期","red"):""}</span>
      ${t.partners?`<span>协作方 <b>${esc(t.partners)}</b></span>`:""}
      ${t.origin?badge(t.origin):""}</div>
    ${t.progress?`<progress aria-label="整改进度" value="${t.progress}" max="100"></progress>`:""}
    ${t.legacyCode?note("原任务编号 "+t.legacyCode+"，沿用原有进度，通过 AI 验证后计入完成率。"):""}
    <div class="toolbar">${actions}</div>
    <div class="ti-sections" role="group" aria-label="任务详情">
      ${[["plan","办理要点"],["basis","依据与批次"],["updates","证明与进展"+(docs.length?" · "+docs.length:"")]].map(([k,n])=>
      `<button type="button" ${attr("ti-section",k)} aria-pressed="${k==="plan"}" aria-controls="ti-pane-${k}">${n}</button>`).join("")}
    </div>
    <section data-ti-pane="plan" id="ti-pane-plan">
     ${v?.verdict && !closed?`<div class="ti-verdict"><b>AI 验证 · ${esc(review)}</b> ${esc(!busy&&!verified?crop(v.nextAction||v.reason,110):"")}
       ${button("ti-section","查看验证记录","","link mini","updates")}</div>`:""}
     ${taskFacts([["整改行动",t.next||s.advice],["验收标准",info.criteria],["建议材料",info.proof]])}
     ${t.note?`<details><summary>最近进展</summary>${lines(t.note)}</details>`:""}
    </section>
    <section data-ti-pane="basis" id="ti-pane-basis" hidden>
    ${taskLineage(t)}
    <div class="ti-source">
      <div class="headrow"><b>${esc(s.regulation)}</b>${s.level?badge(s.level+"风险",s.level==="高"?"red":""):""}</div>
      <p>${esc(s.gap)}</p>
      <details><summary>查看外规要求和内规现状</summary>
        ${taskFacts([["外规要求",s.requirement],["内规现状",source.description],["整改建议",info.advice]])}
        ${[...source.refs].map(([id,name])=>button("material","查看《"+name+"》原文","paper","link mini",id)).join("")}
      </details>
      ${info.derived ? `<details><summary>查看原始验收要求</summary>${note("上方按外规和可解析的材料整理核对要点。AI 验证仍采用原始要求。")}${taskFacts([["原验收标准",t.acceptance],["原材料要求",t.evidence]])}</details>`:""}
      ${trTaskHint(s,false)}
      ${live&&mxPrevious(batch)?button("mx-compare","查看与上批的依据变化","split","link mini",batch.id+","+s.row):""}
      ${!live?note("原批次已移除，保留生成任务时的差异记录。"):s.outdated || batch.outdated ? note("外规目录或内规版本信息已更新，上述依据来自历史批次。"):""}
    </div>
    </section>
    <section data-ti-pane="updates" id="ti-pane-updates" hidden>
    <div class="toolbar">${t.historyCount?button("task-log","进展历史","history","link",t.id):""}
      ${closed?note("此处保留原任务的进展和证明。"):""}</div>
    ${tiResolutionNotes(t)}
    ${t.note?taskFacts([["进展说明",t.note]]):""}
    <section class="ti-evidence" aria-live="polite">
      <div class="headrow"><h3>AI 验证</h3>
      ${badge(review || (docs.length?"等待验证":"未提交证明"),busy?"":verified?"green":review?"amber":"")}</div>
      ${!busy && v?.reason ? lines(v.reason) : ""}
      ${!busy && !verified && v?.nextAction ? `<div class="tr-follow"><b>下一步</b>${lines(v.nextAction)}</div>` : ""}
      ${!busy && v?.quote ? `<blockquote>${esc(v.quote)}${proof?`<small>引自《${esc(proof.title)}》</small>`:""}</blockquote>`:""}
      ${!busy && v?.at ? note(fmt(v.at)):""}
      ${!closed&&!latest.length ? note("上传已脱敏的整改证明，配置模型后可由 AI 对照验收标准验证。"):""}
      ${canVerify ? `<div class="toolbar">${model ? button("ti-verify","验证最新证明","shield","light mini",t.id)
        :button("model","配置模型","cog","light mini")}${note(taskUploadNotice(t))}</div>`:""}
      ${latest.length?`<div class="toolbar"><b>本次证明</b>${latest.map(d=>button("material",d.title,"clip","link",d.id)).join("")}</div>`:""}
      ${past.length?`<details><summary>历史证明 · ${past.length} 份</summary><div class="toolbar">${past.map(d=>button("material",d.title,"clip","link",d.id)).join("")}</div></details>`:""}
    </section></section>`;
}
function taskFacts(fields) {
  return `<dl class="ti-facts">${fields.filter(([,v])=>v).map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>`;
}
// 同一个项目内翻阅任务时保留左栏、草稿和滚动位置，仍通过 URL 支持前进/后退。
function switchTaskInPlace() {
  const box = $("ti-detail");
  const list = document.querySelector(".ti-list");
  const task = project()?.work.find(t => t.id === activeTask);
  if (!box || !list || !task?.source) return false;
  const desired = taskFields.scope === "all" ? "all" : tiKind(task);
  const scope = document.querySelector(".ti-scope [aria-pressed=true]");
  const link = [...list.querySelectorAll("a")].find(a => a.hash === taskHref(project(), task));
  if (!link || (scope && scope.dataset.id !== desired)) {
    render();
    document.querySelector(".ti-scope [aria-pressed=true]")?.focus({preventScroll:true});
    motionIn($("ti-detail"));
    revealTask(true);
    return true;
  }
  list.querySelector("[aria-current]")?.removeAttribute("aria-current");
  link.setAttribute("aria-current", "true");
  link.innerHTML = tiCard(task);
  if (list.contains(document.activeElement)) link.focus({preventScroll:true});
  box.dataset.task = task.id;
  box.innerHTML = taskDetail(task);
  rerenderChat();
  motionIn(box);
  revealTask(true);
  return true;
}
function revealTask(switched = false) {
  const detail=$("ti-detail");
  if (detail) {
    tiKeepSelection(switched);
    const top = detail.getBoundingClientRect().top;
    if (top < 0 || top > window.innerHeight * (switched ? .75 : .55))
      detail.scrollIntoView({block:"start",behavior:switched && !riReduce.matches ? "smooth" : "instant"});
  } else $("t-"+activeTask)?.scrollIntoView({block:"nearest"});
}
function renderTaskDetail() {
  const target=$("ti-detail");
  const task=target && project()?.work.find(t=>t.id===target.dataset.task);
  if (task) target.innerHTML=taskDetail(task);
}
function taskUploadNotice(t,upload=false) {
  const revision=upload && t.verification?.verdict==="通过"
    ? "保存新证明会重新打开任务并替换上次验证结论。" : "";
  return revision+(state.model.configured
    ? "验证时将把本批证明文字、标题、版本信息、任务要求与来源差异发送给 "+state.model.model+"，可能计费。请仅提交获准的脱敏资料。"
    : "当前没有配置模型，可先保存证明，配置后再验证。");
}
const checkingTasks=new Set();
async function taskVerifyTrack(job) {
  const id=job.verifyTask, key=job.job;
  if (checkingTasks.has(id)) return;
  checkingTasks.add(id);
  renderTaskDetail();
  try {
    while (job.state==="running") {
      await new Promise(resolve=>setTimeout(resolve,1100));
      job=await api("progress",{job:key});
    }
    await refresh();
    toast(job.message || "验证已结束。",job.state==="failed");
  } finally {
    checkingTasks.delete(id);
    if (current==="tasks" && !dlg.open && !$("asktext")?.matches(":focus")) render();
    else renderTaskDetail();
    if (current==="gaps" && pmBatch && !dlg.open && !$("asktext")?.matches(":focus")) {
      pmBatch=null;
      render();
    }
  }
}
function taskArea() {
  const p = project();
  if (!p) {
    const count=taskQueue().length;
    const selected=["files","projects","remediate"].includes(subview) ? subview :
      !count && state.projects.length ? "projects" : "remediate";
    let tabs = subnav(
      [
        ["remediate", "整改清单"],
        ["projects", "全部项目 · "+state.projects.length],
        ["files", "补充材料"],
      ],
      selected,
    );
    if (selected==="remediate") return `<section class="panel ti-queue">${tabs}${taskOverview()}</section>`;
    if (subview === "files")
      return `<section class="panel">${tabs}${searchInput()}<div id="items">${materialList(false)}</div></section>`;
    const board = state.projects.length
      ? `${totals(state.projects)}${state.projects.map(projectRow).join("")}`
      : empty(
          "checklist",
          "还没有内化项目",
          "从一项业务开始，选择要核对的外规和内规，也可以先安排团队分工。",
          button("new-project", "创建第一个项目", "plus", "primary mini"),
        );
    return `<section class="panel">${tabs}${board}</section>`;
  }
  const tracked=p.work.filter(t=>t.source);
  if (tracked.length) return taskProject(p,tracked);
  const links = projectSources(p);
  const status = p.phases.findIndex((k) => k.total && k.status !== "已完成");
  const bar = `<ol class="milestones">${p.phases.map((v, n) => `<li class="${v.status === "已完成" ? "complete" : n === status ? "live" : ""}"><span>${v.status === "已完成" ? icon("tick", 16) : n + 1}</span><div><b>${esc(v.name)}</b><small>${esc(v.status)} ${v.total ? v.done + "/" + v.total : ""}</small></div></li>`).join("")}</ol>`;
  const info = `<div class="briefgrid"><div><small>当前外规</small><b>${esc(crop(p.external.join("、") || "尚未选定", 74))}</b></div>
 <div><small>业务领域</small><b>${esc(p.business)}</b></div><div><small>制度范围</small><b>${p.internal.length ? p.internal.length + " 份内规" : "尚未选定"}</b></div>
 <div><small>人工标记高风险差距</small><b>${p.activeRisks.map((k) => esc(k.code)).join("、") || "尚未标记"}</b></div>
 <div class="spanfull"><small>交付目标</small><b>${esc(p.goal || "待确认")}</b></div></div>`;
  const details = `<details><summary>核对项目范围和关联分析</summary>
 <div class="vstack">${lines("项目负责人　" + (p.owner || "待分派") + "\n业务角色　" + (p.role || "待确认") + "\n范围说明　" + (p.boundary || "待确认") + "\n外规　" + (p.external.join("、") || "尚未选定") + "\n内规　" + (p.internal.join("、") || "尚未选定"))}
 ${p.activeRisks.map((r) => block(r.code + "　" + r.title, "warn")).join("")}
 ${
   p.studies.length
     ? p.studies
         .map((s) => {
           let c = caseBy(s);
           return c
             ? `<button class="textlink" ${attr("open-case", s)}>${s === p.current ? "当前 · " : ""}${esc(c.title)} · ${fmt(c.updated)}</button>`
             : "";
         })
         .join("")
     : ""
 }
 ${button("add-analysis", "为此项目新建分析", "plus", "link", p.id)}
 </div></details>`;
  const head = `<section class="panel"><div class="headrow"><a href="#tasks" class="textlink">${icon("back", 15)}全部项目</a>${button("edit-project", "项目设置", "edit", "link", p.id)}</div>
 <h2>${esc(p.title)}</h2>${bar}${info}${details}
 <div class="toolbar">${button("continue", p.current ? "继续分析" : "开始分析", "split", "primary mini", p.id)}
 ${button("risk", "标记高风险", "", "light mini", p.id, !p.hasMatches)}
 ${button("view-output", "查看交付物（" + p.artifacts + "）", "folder", "light mini", p.id)}</div></section>`;
  const nav = subnav(
    [
      ["tasks", "项目分工"],
      ["files", `项目资料（${links.length}）`],
    ],
    subview === "files" ? "files" : "tasks",
  );
  const tasklist = `<div class="headrow"><h3>按工作阶段筛选</h3>${button("edit-task", "添加任务", "plus", "link")}</div>
 <div class="filters">${["全部", ...state.labels.skills].map((k) => `<button ${attr("task-filter", k)} aria-pressed="${(taskFilter || "全部") === k}">${esc(k)}</button>`).join("")}</div>
 ${taskRows(p)}`;
  return `${head}${totals([p])}<section class="panel">${nav}${subview === "files" ? `${searchInput()}<div id="items">${materialList(false)}</div>` : tasklist}</section>`;
}
function projectSources(p) {
  const ids = new Set(p.linked);
  for (const c of state.studies.filter((s) => s.initiative === p.id)) {
    for (const ref of c.refs.concat(c.used)) ids.add(ref);
  }
  return state.files.filter((d) => d.module !== "outputs" && ids.has(d.id));
}
function totals(projects) {
  let work = projects.flatMap((p) => p.work).filter(t=>!t.taskReview);
  let metrics = [
    ["当前任务总数", work.length],
    ["高优先级", work.filter((t) => t.priority === "高").length],
    ["进行或待处理", work.filter((t) => t.status !== "已完成").length],
    [
      "平均进度",
      work.length ? Math.round(work.reduce((x, t) => x + t.progress, 0) / work.length) + "%" : "—",
    ],
  ];
  return `<div class="metrics">${metrics.map(([k, v]) => `<div><small>${k}</small><strong>${v}</strong></div>`).join("")}</div>`;
}
function taskRows(p) {
  let jobs = p.work.filter((t) => !taskFilter || taskFilter === "全部" || taskFilter === t.skill);
  if (!jobs.length)
    return empty(
      "checklist",
      "这里还没有任务",
      "可以为同一步骤添加多项工作。",
      button("edit-task", "添加一项", "", "light mini"),
    );
  let chosen = jobs.find((t) => t.id === activeTask) || jobs[0];
  return `<div class="joblist">${jobs
    .map((t) => {
      const show = chosen.id === t.id;
      let late = t.status !== "已完成" && t.due && t.due < state.today;
      const attached = files("tasks").filter((d) => d.linkedTask === t.id);
      return `<article class="job ${show ? "chosen" : ""}" id="t-${t.id}">
  <button type="button" class="jobmain" ${attr("view-task", t.id)} aria-expanded="${show}">
   <span class="headrow"><strong>${esc(t.title)}</strong>${badge(t.priority + "优先级", t.priority === "高" ? "red" : t.priority === "中" ? "amber" : "")}</span>
   <span class="meta">${esc([t.code, t.skill, t.owner || "待分派", t.status].join(" · "))}</span>
   <progress max="100" value="${t.progress}"></progress><span class="headrow"><small>${t.progress}%</small><small>${late ? "已逾期　" : ""}${esc(t.due || "未填截止日")}</small></span>
  </button>
  ${
    show
      ? `<div class="jobdetails">
   <div class="meta">所属步骤　${esc(t.phase)}　 ·　协作方　${esc(t.partners || "待确认")}</div>
   ${t.note ? lines(t.note) : ""}<b>下一步</b><p>${esc(t.next || "待安排")}</p>
   ${attached.map((d) => button("material", d.title, "clip", "link", d.id)).join("")}
   <div class="toolbar">${button("edit-task", "更新任务", "edit", "light mini", t.id)}${button("task-attach", "添加材料", "clip", "link", t.id)}${t.historyCount ? button("task-log", "进展历史", "", "link", t.id) : ""}${button("ask-task", "问助手", "chat", "link", t.id)}</div>
   <div class="toolbar">${button("continue", "继续分析", "next", "link", p.id)}${button("view-output", "查看交付物", "folder", "link", p.id)}</div>
  </div>`
      : ""
  }</article>`;
    })
    .join("")}</div>`;
}
function openProjectEditor(edit) {
  const p = edit ? project() : null;
  const assets = state.files.filter(
    (f) => ["external", "internal", "penalty"].includes(f.module) && (!f.project || f.project === p?.id),
  );
  modal(
    edit ? "项目设置" : "新建内化项目",
    `<p class="sub">项目名称和业务领域为必填项。其余信息可以稍后补充。</p>
 ${field("pTitle", "项目名称（必填）", p?.title, "例如 个人贷款审批制度检查")}
 <div class="twocol">${field("pBusiness", "业务领域（必填）", p?.business, "例如 个人贷款", 100)}
 ${field("pRole", "机构角色", p?.role, "例如 贷款人", 100)}</div>
 ${field("pOwner", "项目负责人", p?.owner, "团队或人员简称", 90)}
 ${area("pGoal", "交付目标", p?.goal, "希望最终拿到什么？", 2)}
 ${area("pBoundary", "业务范围说明", p?.boundary, "涉及的产品、客户、流程或例外", 2)}
 ${
   p && p.studies.length
     ? select(
         "pCurrent",
         "当前分析",
         p.studies.map((ref) => [
           ref,
           (caseBy(ref)?.title || "分析") + " · " + fmt(caseBy(ref)?.updated),
         ]),
         p.current,
       )
     : ""
 }
 ${
   assets.length
     ? `<details><summary>关联已有资料（${assets.length} 份可选）</summary><div class="choosebox">${assets
         .map(
           (d) => `<label class="pickline">
 <input type="checkbox" name="project-file" value="${d.id}" ${p?.linked.includes(d.id) ? "checked" : ""} ${d.project ? "disabled" : ""}><span>${esc(d.title)}<small>${esc(modules[d.module].title + " · " + uiEdition(d.version, d.displayVersion))}</small></span></label>`,
         )
         .join("")}</div></details>`
     : ""
 }
 ${!p ? `<details class="ti-blueprint"><summary>预览标准流程的 6 项待办</summary><ol>${(state.labels.blueprint||["确认适用外规和范围","拆解监管要求并核对漏项","核对外规与内规的对应关系","复核差异和待补材料","确认修订建议和责任分工","生成并核对交付物"]).map(t=>"<li>"+esc(t)+"</li>").join("")}</ol></details>` : block("选定当前分析后，项目概况显示这次分析实际使用的文件。其他历史分析仍可回查。")}`,
    (!p?check("standard","同时创建 6 项标准待办",true):"")+button("close", "取消", "", "light") +
      button("save-project", p ? "保存设置" : "创建项目", "tick", "primary", p?.id || ""),
  );
}
async function saveProject(id) {
  const p = projectBy(id);
  for(const key of ["pTitle","pBusiness"])if(!text(key)){
    $(key).focus();
    throw Error(key==="pTitle"?"请填写项目名称。":"请填写业务领域。");
  }
  const res = await api(p ? "edit-project" : "new-project", {
    id,
    rev: p?.rev,
    title: text("pTitle"),
    business: text("pBusiness"),
    role: text("pRole"),
    owner: text("pOwner"),
    goal: text("pGoal"),
    boundary: text("pBoundary"),
    current: text("pCurrent"),
    standard: $("standard")?.checked === true,
    files: $all('[name="project-file"]:checked').map((r) => r.value),
  });
  await refresh();
  finishModal();
  subview = "";
  route("tasks", res.id);
}
function taskEditor(id) {
  const p = project();
  let t = p.work.find((x) => x.id === id);
  const labels = state.labels;
  const states=t?.source ? labels.states.filter(s=>s!=="已完成" && (s!=="可生成" || s===t.status))
    .map(s=>[s,taskStateName(s)]) : labels.states;
  const plan=`
 ${field("tTitle", "任务名称", t?.title, "写清具体要完成的工作", 120)}
 <div class="twocol">
 ${select("tSkill", "工作阶段", labels.skills, t?.skill || (taskFilter === "全部" ? "" : taskFilter))}
 ${select("tPhase", "项目步骤", labels.phases, t?.phase)}
 ${field("tOwner", "负责人", t?.owner, p.owner || "部门或人员简称", 90)}
 ${field("tPartner", "协作方", t?.partners, "例如 合规部、科技部", 160)}
 ${select("tPriority", "优先级", labels.priorities, t?.priority || "中")}
 ${field("tDue", "截止日期", t?.due, "", 10, "date")}
 </div>`;
  modal(
    t ? "更新 " + t.code : "添加任务",
    `${t?.source ? `<strong>${esc(tiTitle(t))}</strong>` : plan}
 <div class="twocol">
 ${select("tStatus", "任务状态", states, t?.source ? taskState(t) : t?.status)}
 ${field("tProgress", t?.source ? "进度（0–99%）" : "进度（0–100%）", t?.source ? Math.min(t.progress,99) : t?.progress ?? 0, "", 3, "number")}
 </div>
 ${t?.source ? note("AI 验证通过后进度自动变为 100%。未通过时按反馈补交证明，模型不可用时可先保存，恢复后再验证。") : ""}
 ${area("tNote", "进展说明", t?.note, t?.source ? "记录整改进度" : "完成时需要填写实际成果", 2, 1000)}
 ${area("tNext", "下一步", t?.next, "接下来由谁做什么", 2, 500)}
 ${t?.source?`<details class="ti-plan"><summary>调整分工与计划　${esc(t.owner||"责任方待定")} · ${esc(t.due||"日期待定")}</summary>${plan}</details>`:""}
 ${t?.source && t.verification?note("修改任务名称或下一步后，应重新验证现有证明。"):""}`,
    button("close", "取消", "", "light") + button("save-task", "保存任务", "tick", "primary", id),
  );
  $("tTitle").dataset.rev = p.rev;
  $("tProgress").min = 0;
  $("tProgress").max = t?.source ? 99 : 100;
  $("tStatus").onchange = () => {
    if (text("tStatus") === "已完成") $("tProgress").value = 100;
    else if (text("tProgress") === "100") $("tProgress").value = 0;
  };
}
async function saveTask(id) {
  const p = project();
  requireValue(text("tProgress") !== "", "请填写任务进度。");
  if(!text("tTitle")){
    const plan=$("tTitle").closest("details");
    if(plan)plan.open=true;
    $("tTitle").focus();
    throw Error("请填写任务名称。");
  }
  requireValue($("tProgress").checkValidity(),"请填写 0 至 "+$("tProgress").max+" 的整数进度。");
  const res = await api("work-item", {
    id: p.id,
    rev: Number($("tTitle").dataset.rev),
    task: id,
    title: text("tTitle"),
    skill: text("tSkill"),
    phase: text("tPhase"),
    owner: text("tOwner"),
    partners: text("tPartner"),
    priority: text("tPriority"),
    due: text("tDue"),
    status: text("tStatus"),
    progress: Number(text("tProgress")),
    note: text("tNote"),
    next: text("tNext"),
  });
  activeTask = id || res.work.at(-1).id;
  taskFilter = "";
  if (p.work.some(t=>t.source)) {
    await refresh();
    route("tasks",p.id,activeTask);
    toast("任务已更新。");
    return;
  }
  await refreshed("任务已更新。");
  $("t-" + activeTask)?.scrollIntoView({ block: "nearest" });
}
async function riskEditor() {
  const p = await api("project", { id: activeProject });
  modal(
    "人工标记高风险差距",
    `<p class="sub">只列出本次仍需处理的对照结果。高风险标记由你确认，结果随所属分析保留。</p>
 ${
   p.issues.length
     ? p.issues
         .map(
           (
             v,
           ) => `<label class="pickline"><input type="checkbox" name="risks" value="${esc(v.id)}" ${p.activeRisks.some((x) => x.rid === v.id) ? "checked" : ""}>
 <span>${esc(v.code + "　" + v.title)}<small>${esc(v.status + " · " + v.reason)}</small></span></label>`,
         )
         .join("")
     : block("没有可标记的待核差距。")
 }`,
    button("close", "取消", "", "light") + button("save-risks", "保存标记", "tick", "primary", p.rev),
  );
}
function outputEditor(study = "") {
  if (!state.projects.length) {
    modal(
      "生成交付物",
      empty(
        "folder",
        "还没有项目",
        "可以先建立项目并安排工作，或完成一次对照分析。已有报告也可直接上传。",
        button("new-project", "新建项目", "plus", "primary") +
          button("analyse", "开始分析", "", "light"),
      ),
    );
    return;
  }
  let pid = caseBy(study)?.initiative || activeProject || state.projects[0].id;
  modal(
    "生成交付物",
    `${select("outProject", "关联项目", initList(), pid)}<div id="outStudy"></div><div id="outOptions"></div>
 ${block("生成后会保存一份独立版本，后续修改项目不会改变这份文件。请先核实引用、待补材料和复核状态。")}`,
    button("close", "取消", "", "light") + button("publish", "生成并保存", "folder", "primary"),
  );
  const choices = () => {
    const c = caseBy(text("outCase"));
    const ls = Object.entries(formats).filter(
      ([k]) =>
        ["responsibility", "brief"].includes(k) ||
        (c && (!["revision", "actions"].includes(k) || c.results)),
    );
    $("outOptions").innerHTML =
      select("outFormat", "文件类型", ls, ls[0][0]) +
      (!c
        ? block(
            "目前可输出责任分工表和管理层简报。提炼外规后可生成工作簿，完成对照后可生成整改清单和修订草案。",
            "warn",
          )
        : !c.results
          ? block("这份分析还没有对照结果，只能导出提炼和进度信息。", "warn")
          : "");
  };
  const draw = () => {
    let p = projectBy(text("outProject"));
    $("outStudy").innerHTML = p.studies.length
      ? select(
          "outCase",
          "来源记录",
          p.studies.map((id) => {
            const c = caseBy(id);
            return [id, `${c.title} · ${c.results ? "已对照" : "仅提炼"} · ${fmt(c.updated)}`];
          }),
          p.studies.includes(study) ? study : p.current,
        )
      : "";
    if ($("outCase")) $("outCase").onchange = choices;
    choices();
  };
  $("outProject").onchange = draw;
  draw();
}
async function made(d) {
  await refresh();
  finishModal();
  queryFilter = "";
  render();
  modal(
    "已保存到工作区",
    `<h3>${esc(d.title)}</h3>${note(uiEdition(d.version,d.displayVersion) + " · " + d.kind + " · " + fmt(d.created))}${block("下载的副本未加密，请妥善保管。", "warn")}`,
    button("close", "返回", "", "light") +
      button("material", "查看内容", "paper", "light", d.id) +
      button("download", "下载文件", "down", "primary", d.id),
  );
}

function wire() {
  if (current==="penalty") trPenaltiesMount().catch(errorMessage);
  if (current==="internal") policyMount();
  if (current==="gaps") pmMount().catch(errorMessage);
  $all("[data-ti]").forEach(el=>{
    const filter=()=>{
      taskFields[el.dataset.ti]=el.value;
      if(el.dataset.ti==="term" && el.value)taskFields.pick="";
      if(["priority","status"].includes(el.dataset.ti))taskFields.pick="";
      $("ti-results").innerHTML=taskResults(taskQueue());
    };
    if (el.tagName==="SELECT" || el.type==="date") el.onchange=filter;
    else el.oninput=filter;
  });
  wireRead();
  qaRender(false);
  const f = $("filter");
  if (f)
    f.addEventListener("input", () => {
      queryFilter = f.value;
      $("items").innerHTML = materialList(
        current === "gaps" ? subview !== "files" : current === "external" && subview === "readings",
      );
      if ($("penaltyChart")) $("penaltyChart").innerHTML = penaltyChart();
    });
  if ($("project-filter")) $("project-filter").onchange = () => route(current, text("project-filter"));
}
function rangeSelect(refs) {
  riAsk = null;
  general = false;
  clearThread();
  selectIds = new Set(refs);
  $all('[name="pickrow"]').forEach((x) => {
    x.checked = selectIds.has(x.value);
  });
  const spot = $("items")?.querySelector(".listhead span:last-child");
  if (spot)
    spot.innerHTML = selectIds.size
      ? button("batch-ask", "提问所选资料", "chat", "link")
      : "勾选可限定提问范围";
  rerenderChat();
}
function leadAsk(id, center) {
  finishModal();
  if (
    !(current === "tasks" && currentProject() && sourcesAvailable().some((x) => x.id === id)) &&
    (current !== center ||
      (currentProject() &&
        center === "tasks" &&
        fileBy(id)?.project &&
        fileBy(id).project !== activeProject))
  ) {
    const targetProject = ["tasks", "outputs", "gaps"].includes(center) ? fileBy(id)?.project || "" : "";
    history.pushState(null, "", "#" + center + (targetProject ? "/" + targetProject : ""));
    renderPath();
  }
  rangeSelect([id]);
  query = "";
  rerenderChat(true);
}
function guide() {
  modal(
    "使用指南",
    `<div class="vstack ri-help"><h3>从外规到修改建议</h3><ol>
  <li><b>读文件。</b>在「外规中心」点「导入外规」，选文件或粘贴正文。已配置的模型会自动识别业务范围并解读。${webSession?"请保持此标签页打开。":"处理期间请保持 Codespace 运行。"}</li>
  <li><b>查看条款目录。</b>点「查看解读」，从目录选择一条查看五维解读。每个监管重点有一个编号，如 R-001。展开「监管原文」查看引文和正式条号。「重点速读」可浏览文件概况。</li>
  <li><b>导入制度。</b>上传文件或粘贴文字后，点「识别制度信息」。工作台读取原文，未找到或有冲突的信息可以跳过。入库后，在制度清单点「补充信息」即可修改。变更版本依据后要重新匹配，原件和历史批次保留。</li>
  <li><b>查制度。</b>选择「发起覆盖检查」并确认发送范围。AI 会按评估日核对效力，用现行内规逐项对照并反向查证。没有可用现行内规时只计算文本覆盖率，跳过处罚研判与任务生成。</li>
  <li><b>查看重点。</b>AI 结合本次制度差异与近期同类处罚评估风险，同一整改可以解决的问题合并呈现。同一目录主题下可以有多个核对项，点「原文对照」查看全部依据。差异风险和外规条款固有风险分别判断。点 T 编号跟进任务。</li>
  <li><b>核对处罚。</b>RegLens 目前使用虚构演示数据。机构和个人的同案处罚合并计数，两期都按发布日期统计。手工上传的附件与模拟库分开，不混入趋势。</li>
  <li><b>跟踪整改。</b>从问题详情点 T 编号查看验收标准，或从任务点 R、G 回看依据。配置模型后提交证明会自动验证。所有关联任务均通过时，差距标为已验证。原批次覆盖率保留，制度修订后重新映射以获取新覆盖率。</li></ol>
  <details class="ri-more"><summary>怎样补交截图、核对旧任务和比较批次？</summary>
  <p>在任务里点「上传整改证明」，可用 Ctrl + V 粘贴截图。请逐张对照原图修改识别文字并勾选确认。只保存核实后的文字，请另存原图。要和之前的证明一起验证，请在上传时勾选同一任务的旧证明。</p>
  <p>从「归并建议」检查同一依据下的任务，勾选要归并的记录后填写核对人和理由。也可单独核对、暂缓、归档或继续独立办理。「已处理」里能撤销归并和归档，原进展、证明和核对历史都会保留。</p>
  <p>在「依据与批次」点「查看与上批的依据变化」。两批案件记录完整且模拟库版本相同时，可展开查看共同、新纳入和移出的案例。样本变化本身无法证明实际风险升降。</p></details>
  <details class="ri-more"><summary>怎样试用样本？遇到待补读怎么办？</summary>
  <p>在外规中心选择一份文件，展开「版本与出处」核对信息。调用模型会发送相关资料，可能计费。示例仅供练习。</p>
  <p>如果一部分结果没通过自动校验，点「查看未通过原因」核对原文，再点「继续解读」。同一模型会保留已通过的结果，补读时可能一并发送相邻条文和定义。改用其他模型需重读全文。</p></details>
  <details class="ri-more"><summary>AI 如何自动核对？</summary>
  <p>新导入的外规会自动核对。AI 对照原文，识别已覆盖和无需单列的事项，补入遗漏的要求，随后更新条款目录。展开核对结果可查看原文和判断理由。</p>
  <p>历史文件可选「AI 自动核对」。模型无法确定的内容会单独标明，已有结果会保留。再次调用模型可能计费。</p></details>
  <details class="ri-more"><summary>版本、日期和订阅怎么用？</summary>
  <p>点清单里的「编辑」校正信息。不同标题或机构的文件如确属同一法规，可给各个版本填相同的归档名称，再查看「版本对比」。内规匹配后，点击 AI 版本标签可查看判断依据。另有签发材料时，也可在「版本管理」手动登记，保留历史记录。</p>
  <p>「订阅提醒」跟踪工作区导入或更正的文件。铃铛里能看未来 30 天内生效的外规。正式 RegWiki 尚未连接。业务线索、处罚统计都只覆盖已收录的资料。</p></details>
  <details class="ri-more"><summary>条款怎样编号和归纳？</summary>
  <p>每份文件独立编号。AI 将相关要求归纳为监管重点，按原文章节组成「条款目录」。无明确章节时按全文归纳。可按编号、标题、标签或原文条号查找。筛选后编号不变。导出解读沿用同一目录和编号。</p>
  <p>归纳中断后可点「继续 AI 归纳」，使用同一模型处理未完成的条款。更改原文或要求后可重新归纳。归纳只向模型发送所选外规和相关提炼结果，不发送内规。</p></details>
  <details class="ri-more"><summary>怎样提问？哪些内容会发给模型？</summary>
  <p>点右上角「AI 助手」或按 Alt + /，滚动长列表时也可点右下角的 AI 按钮。按 Esc 收起，Enter 发送，Shift + Enter 换行。随时可用自己的话提问、指定格式或连续追问。</p>
  <p>在「资料问答」中可问“今天我上传了什么资料”，再问“那昨天呢”或“其中哪些是外规”。上传清单按入库时间统计当前保留的资料，优先按所选资料或当前项目筛选。未限定时查全工作区。日期和入库清单可在工作区查询，不调用模型，只在当前会话显示。</p>
  <p>在任务页可直接问当前任务，也可以指定编号比较。AI 问答会发送问题、相关材料和同一范围内最多 16 轮对话中的相关内容。任务数量和排序可直接查工作区，不调用模型。追问清单内文件的内容时，会检索对应正文，可能跨板块。点引用可核对原句。自由讨论只用对话内容，不附工作区资料。</p>
  <p>解读和逐段通读会分批发送资料，对照内规前可检查发送范围。调用可能计费，请只使用获准的材料。</p></details>
  <details class="ri-more"><summary>数据位置与模型密钥</summary>
  <p>${webSession?"文件、问答和模型密钥仅保留在这个标签页中。请及时导出，刷新和关闭都会清空。":"文件与问答保存在当前私有 Codespace，密钥仅在工作台进程内存中。关闭网页不会停止服务，删除或重建环境前请先导出结果。请勿公开端口。"}</p>
  ${webSession?"":block(state.dir)}${block("单人试验版。同一工作区里的项目共享资料，请勿混放不同客户的敏感文件。导出副本未加密。", "warn")}</details></div>`,
    button("close", "明白了", "tick", "primary"),
    "wide",
  );
}
async function refreshed(s = "") {
  await refresh();
  finishModal();
  render();
  if (s) toast(s);
}
async function act(a, id, btn) {
  if (a.startsWith("qa-")) return qaAction(a,id);
  if (a.startsWith("tr-")) return trAction(a,id,btn);
  if (a.startsWith("pm-")) return pmAction(a,id);
  if (a.startsWith("pol-")) return policyAction(a,id);
  if (a.startsWith("mx-")) return matrixAction(a,id);
  if (a.startsWith("rd-")) return readAction(a, id);
  if (a.startsWith("lib-")) return libAction(a, id);
  if (a.startsWith("rv-")) return readerAction(a, id);
  if (a.startsWith("qc-")) return qcAction(a, id);
  if (a.startsWith("src-")) return srcAction(a, id);
  switch (a) {
    case "close":
      finishModal();
      uploadState = null;
      return;
    case "rail":
      toggleRail();
      return;
    case "nav":
      navOpen(true);
      return;
    case "refresh":
      btn.setAttribute("aria-busy","true");
      try {await refreshed("已更新工作区记录。");}
      finally {btn.removeAttribute("aria-busy");}
      return;
    case "help":
      guide();
      return;
    case "stop":
      modal(
        webSession?"结束本次体验？":"停止工作台服务？",
        block(webSession?"结束前请导出需要的资料和结果。本次临时数据和密钥会被清空。":"已保存的资料将保留，模型密钥会被清除。请在 GitHub 中停止 Codespace 以结束计算用量。"),
        button("close", "取消", "", "light") + button("stop-confirm", "确认停止", "", "primary danger"),
      );
      return;
    case "stop-confirm":
      await api("stop", { confirm: true });
      finishModal();
      document.body.innerHTML = `<main>${empty("shield", webSession?"本次体验已结束":"服务已停止", webSession?"刷新页面即可重新体验。":"请在 GitHub 中停止当前 Codespace。下次启动同一个环境即可继续。")}</main>`;
      return;
    case "show-steps":
      analysisLink({ project: currentProject() });
      return;
    case "analyse": {
      if (current==="external" && files("external").length) return pmDiscover();
      if (state.externalLocal && !files("external").length) {
        modal(
          "先选择一份外规",
          block("外规中心还没有文件。请先导入监管文件，查看条款目录后可选择内规进行对照。"),
          button("show-steps", "先看分析流程", "", "link") +
            button("paste", "粘贴文字", "edit", "light", "external") +
            button("intake", "上传外规", "up", "primary", "external"),
        );
        return;
      }
      const selected = [...selectIds]
        .map(fileBy)
        .filter((d) => d && ["external", "internal"].includes(d.module));
      const refs = (k) => selected.filter((d) => d.module === k).map((d) => d.id);
      const topics = [...new Set(selected.map((d) => d.topic).filter(Boolean))];
      if (!topics.length) {
        const q = reply?.question || query || "";
        const typed = ["托管业务", "个人贷款", "操作风险管理", "消费者权益保护"].filter((k) =>
          q.includes(k),
        );
        if (typed.length === 1) topics.push(...typed);
      }
      if (refs("external").length > 20 || refs("internal").length > 12)
        throw Error("这次选择的材料过多。请在提问范围内选取不超过 20 份外规和 12 份内规，分批对照。");
      analysisLink({
        project: currentProject(),
        ext: refs("external").join(","),
        policies: refs("internal").join(","),
        topic: topics.length === 1 ? topics[0].slice(0, 60) : "",
      });
      return;
    }
    case "add-analysis":
      analysisLink({ project: id });
      return;
    case "continue": {
      let p = projectBy(id);
      analysisLink({ project: p.id, record: p.current });
      return;
    }
    case "read-one":
      if (state.externalLocal) {
        finishModal();
        if (readReady(fileBy(id)) || readActive(fileBy(id).reading)) route("external", "read", id);
        else startReading({ id });
        return;
      }
      analysisLink({ single: id, project: fileBy(id)?.project || activeProject });
      return;
    case "open-case":
      analysisLink({ record: id });
      return;
    case "open-project":
      route("tasks", id);
      finishModal();
      return;
    case "view-output":
      return trArchive(id);
    case "new-project":
      openProjectEditor(false);
      return;
    case "edit-project":
      openProjectEditor(true);
      return;
    case "save-project":
      return saveProject(id);
    case "ti-section":
      return tiSetSection(id);
    case "ti-merge":
      return tiMergeEditor(id);
    case "ti-save-pairs":
      return tiSaveReview(id,"batch");
    case "ti-undo":
      return tiUndoEditor(id);
    case "ti-confirm-undo":
      return tiSaveReview(id,"undo",btn);
    case "ti-review":
      return tiReviewEditor(id);
    case "ti-save-review":
      return tiSaveReview(id);
    case "edit-task":
      taskEditor(id);
      return;
    case "save-task":
      return saveTask(id);
    case "ti-home":
      tiReset();
      if(id==="review")taskFields.scope="review";
      else taskFields.pick=id;
      return route("tasks");
    case "ti-pick":
    case "ti-sort": {
      if(a==="ti-sort")taskFields.sort=({asc:"desc",desc:""})[taskFields.sort]??"asc";
      else taskFields.pick=taskFields.pick===id?"":id;
      $("ti-results").innerHTML=taskResults(taskQueue());
      document.querySelector(a==="ti-sort"?'[data-do="ti-sort"]':'.ti-quick [aria-pressed="true"]')?.focus({preventScroll:true});
      return;
    }
    case "ti-more":
      taskFields.more=!taskFields.more;
      $("ti-extra").hidden=!taskFields.more;
      btn.setAttribute("aria-expanded",String(taskFields.more));
      btn.querySelector(".ti-more-full").textContent=taskFields.more?"收起筛选":"更多筛选";
      btn.querySelector(".ti-more-short").textContent=taskFields.more?"收起":"筛选";
      return;
    case "ti-scope": {
      taskFields.scope=id;
      const p=project();
      if(!p&&$("ti-results")){
        $("ti-results").innerHTML=taskResults(taskQueue());
        document.querySelector(".ti-scope [aria-pressed=true]")?.focus({preventScroll:true});
        motionIn(document.querySelector(".ti-index"));
        return;
      }
      const target=p?.work.find(t=>t.source&&tiKind(t)===id);
      if(target&&target.id!==activeTask){route("tasks",p.id,target.id);return;}
      render();
      document.querySelector(".ti-scope [aria-pressed=true]")?.focus({preventScroll:true});
      return;
    }
    case "ti-reset":
      tiReset();
      render();
      return;
    case "ti-verify":
    case "ti-confirm-verify": {
      const p=project(), t=p?.work.find(t=>t.id===id && t.source);
      const latest=t && tiLatestProofs(t);
      requireValue(latest?.length,"请先提交整改证明。");
      if (!state.model.configured) return modelDialog();
      if(a==="ti-verify"){
        modal("确认验证 "+t.code+" 的最新证明",
          `<strong>${esc(tiTitle(t))}</strong>
           <div class="ti-proof-help"><b>本次送验 ${latest.length} 份</b>\n${esc(latest.map(d=>d.title).join("\n"))}</div>
           ${block(taskUploadNotice(t),"warn")}`,
          button("close","取消","","light")+button("ti-confirm-verify","确认发送验证","shield","primary",id));
        const confirm=dlg.querySelector('[data-do="ti-confirm-verify"]');
        confirm.dataset.rev=p.rev;
        confirm.dataset.generation=state.model.generation;
        return;
      }
      requireValue(btn.dataset.rev===String(p.rev) && btn.dataset.generation===String(state.model.generation),"验证范围已变化，请返回重新核对。");
      const job=await api("policy-match",{project:p.id,verifyTask:id,consent:true,generation:state.model.generation});
      finishModal();
      taskVerifyTrack(job).catch(errorMessage);
      return;
    }
    case "task-filter":
      taskFilter = id;
      activeTask = "";
      render();
      return;
    case "view-task":
      if(chatTask()?.id!==id)clearThread();
      activeTask = id;
      render();
      $("t-" + id)?.scrollIntoView({ block: "nearest" });
      return;
    case "task-log": {
      const history = await api("task-log", { id: activeProject, task: id });
      modal(
        "以往任务记录",
        history
          .reverse()
          .map(
            (t) => `<section class="preview"><h4>${esc(t.title)} · ${fmt(t.updated)}</h4>
     <p>${esc([t.skill, t.phase, t.owner || "待分派", t.status, t.progress + "%", t.due].filter(Boolean).join(" · "))}</p>${lines(t.note || "尚无进展说明")}${lines("下一步　" + (t.next || "待定"))}</section>`,
          )
          .join(""),
        button("close", "返回", "", "light"),
      );
      return;
    }
    case "task-attach":
      intake("tasks", false, id);
      return;
    case "risk":
      return riskEditor();
    case "save-risks": {
      const p = project();
      await api("risks", {
        id: p.id,
        rev: Number(id),
        study: p.current,
        selected: $all('[name="risks"]:checked').map((v) => v.value),
      });
      return refreshed("已按你的选择更新高风险标记。");
    }
    case "case-output":
      outputEditor(id);
      return;
    case "make":
      outputEditor();
      return;
    case "publish": {
      const p = projectBy(text("outProject"));
      const d = await api("publish", {
        project: p.id,
        rev: p.rev,
        study: text("outCase"),
        format: text("outFormat"),
      });
      return made(d);
    }
    case "subnav":
      subview = id;
      queryFilter = "";
      if (current === "tasks" && !activeProject)
        history.replaceState(null,"","#tasks/"+id);
      render();
      document.querySelector('.subnav [aria-pressed="true"]')?.focus({preventScroll:true});
      motionIn(document.querySelector(".subnav")?.parentElement);
      return;
    case "intake":
      intake(id);
      return;
    case "paste":
      intake(id, true);
      return;
    case "ti-unchecked": {
      const input=dlg.querySelector(".ti-ocr input:not(:checked)");
      const target=input?.disabled?input.closest(".ti-ocr").querySelector("textarea"):input;
      target?.scrollIntoView({block:"center"});
      target?.focus({preventScroll:true});
      return;
    }
    case "ti-zoom": {
      const box=$("ti-img"+id);
      const zoom=box.classList.toggle("full");
      btn.setAttribute("aria-pressed",String(zoom));
      btn.textContent=zoom?"适应宽度":"查看原尺寸";
      return;
    }
    case "ti-proof-template": {
      const t=projectBy(uploadState.project)?.work.find(x=>x.id===id && x.source);
      requireValue(t && $("pasteText"),"未找到当前任务。");
      const input=$("pasteText"), template=tiProofTemplate(t);
      requireValue(!input.value.includes("【待填写】"),"已插入模板，请填写实际内容。");
      requireValue(input.value.length+template.length+1<=input.maxLength,"正文较长，无法插入模板。");
      input.value=(input.value?input.value+"\n":"")+template;
      const index=input.value.indexOf("【待填写】");
      input.focus();
      input.setSelectionRange(index,index+5);
      return;
    }
    case "ti-proof-back": {
      const u=uploadState, p=projectBy(u.project), t=p?.work.find(x=>x.id===id&&x.source);
      requireValue(t,"未找到当前任务。");
      return tiProofIntake(p,t,u.paste,u.proofDraft);
    }
    case "ti-local-save":
      return saveFiles(true);
    case "switch-intake": {
      const target = text("uploadModule"),
        proj = text("uploadProject"),
        tid = text("attachTask");
      const p=projectBy(proj), t=target==="tasks" && p?.work.find(x=>x.id===tid&&x.source);
      if(t) {
        const draft=uploadState.proofDraft||{};
        if(uploadState.paste)draft.pasted=$("pasteText").value;
        else draft.files=$("pickfiles").files;
        return tiProofIntake(p,t,!uploadState.paste,draft);
      }
      intake(target, !uploadState.paste, tid, proj);
      return;
    }
    case "preview-files":
      return previewFiles();
    case "save-files":
      return saveFiles();
    case "material":
      return material(id);
    case "remove-file": {
      const plan = await api("removal-preview", { id });
      const name = `<h3>${esc(plan.title)}</h3>`;
      if (plan.blockers.length) {
        const refs = plan.blockers.map(v => block(v.message, "warn") +
          (v.batch && pmLookup(v.batch) ? button("pm-view", "查看对应批次", "split", "link", v.batch)
            : v.project ? button("open-project", "查看关联项目", "folder", "link", v.project) : "")).join("");
        return modal("这份资料仍被引用", name + refs, button("close", "关闭", "", "light"));
      }
      const reading = plan.reading, count = reading?.total;
      const warning = reading
        ? `将从外规中心移除这份副本和它的 AI 解读${count ? "，包括 " + count + " 条监管重点" : ""}。移除后无法撤销。`
        : "将移除当前工作区中的这份副本。移除后无法撤销。";
      modal(
        reading ? "移除外规及其解读？" : "确认移除这份资料？",
        name + block(warning, "warn") + lines("源文件、项目任务、已保存的问答和导出副本会保留。"),
        button("close", "取消", "", "light") +
          button("confirm-remove", reading ? "移除外规及解读" : "确认移除", "trash", "primary danger",
                 JSON.stringify({id, reading})),
      );
      return;
    }
    case "confirm-remove": {
      const {id: ref, reading} = JSON.parse(id);
      await api("delete", { type: "file", id: ref, reading, confirm: true });
      selectIds.delete(ref);
      libPicked.delete(ref);
      if (reading) selectIds.delete(reading.record);
      clearThread();
      const message = reading ? "已移除这份外规和对应解读。" : "工作区内的资料副本已移除。";
      if (readingTarget === ref) {
        await refresh();
        history.replaceState(null, "", "#external");
        renderPath();
        return toast(message);
      }
      return refreshed(message);
    }
    case "download":
      await api("download", { id }, true);
      toast("下载文件已交给浏览器。");
      return;
    case "model":
      modelDialog();
      return;
    case "save-model":
      return saveModel();
    case "clear-model":
      state.model = await api("clear-model");
      askMode = "local";
      finishModal();
      nav();
      rerenderChat();
      paintReading();
      if (current === "tasks") renderTaskDetail();
      toast("本次模型设置已清除。");
      return;
    case "ping":
      modal(
        "测试已保存的连接",
        `${block("将向已保存的模型地址发送一条固定测试消息，可能计费。不会发送文件和对话。")}<div>${esc(state.model.endpoint)}</div>`,
        button("close", "取消", "", "light") + button("ping-now", "发送测试消息", "chat", "primary"),
      );
      return;
    case "ping-now":
      await api("ping", { generation: state.model.generation, consent: true });
      finishModal();
      toast("已收到有效测试回复。");
      return;
    case "chat-free":
      return qaSwitch(!general);
    case "scope":
      scopeDialog();
      return;
    case "clear-scope":
      $all('[name="scope"]').forEach((x) => (x.checked = false));
      return;
    case "apply-scope": {
      const gen = $("general").checked;
      const s = gen ? [] : $all('[name="scope"]:checked').map((x) => x.value);
      requireValue(s.length <= 60, "一次最多勾选 60 项。");
      finishModal();
      if(gen)return qaSwitch(true);
      if(general)qaRemember();
      rangeSelect(s);
      rerenderChat(true);
      return;
    }
    case "unpick":
      rangeSelect([...selectIds].filter((s) => s !== id));
      return;
    case "toggle-mode":
      if (general) {
        toast("自由讨论使用 AI。需要查工作区时，请先在范围中选取资料。");
        return;
      }
      askMode = askMode === "ai" ? "local" : "ai";
      rerenderChat();
      return;
    case "questions":
      questions();
      return;
    case "question-range":
      questions(id==="all");
      dlg.querySelector('.qa-history-range [aria-pressed="true"]')?.focus({preventScroll:true});
      return;
    case "ask-study":
      leadAsk(id, current === "external" ? "external" : "gaps");
      return;
    case "ask-one":
      leadAsk(id, fileBy(id).module);
      return;
    case "ask-task": {
      rememberQuery();
      if(chatTask()?.id!==id){
        activeTask=id;
        rangeSelect([activeProject]);
      }
      rerenderChat(true);
      return;
    }
    case "deep-one":
      leadAsk(id, fileBy(id).module);
      return send(true);
    case "deep":
      return send(true);
    case "batch-ask":
      rerenderChat(true);
      return;
    case "prompt":
      query = all[current].suggest[+id];
      rerenderChat(true);
      return;
    case "trend":
      query = all.penalty.suggest[1];
      rerenderChat(true);
      return;
    case "ask":
      return send(false);
    case "cancel-chat":
      void stopChat();
      return;
    case "fresh":
      clearThread();
      query = "";
      rerenderChat(true);
      return;
    case "source":
      return viewCitation(id);
    case "load-answer":
      return showReply(await api("answer", { id,withHistory:true }));
    case "save-answer": {
      const answer = displayedAnswer(id);
      modal(
        "保存问答纪要",
        `${field("memoTitle", "交付名称", crop(answer.question, 60) + " · 问答纪要", "", 180)}
   ${answer.project ? note("已关联 " + (projectBy(answer.project)?.title || "本项目")) : select("answerProject", "关联项目（选填）", [["", "暂不关联"], ...initList()], "")}
    ${block("将问题、回答和原文依据保存在当前工作区的报告与草案中。")}`,
        button("close", "取消", "", "light") +
          button("archive-answer", "保存问答纪要", "folder", "primary", id),
      );
      return;
    }
    case "archive-answer": {
      const answer = displayedAnswer(id);
      return made(
        await api("publish", {
          format: "response",
          answer: answer.id,
          project: answer.project || text("answerProject"),
          title: text("memoTitle"),
        }),
      );
    }
    case "copy-answer":
      await navigator.clipboard.writeText(qaCopyBody(displayedAnswer(id)));
      toast("已复制回答。");
      return;
    case "forget":
      modal(
        "删除这条问答？",
        block("已保存的副本不会一起删除。"),
        button("close", "取消", "", "light") +
          button("forget-now", "删除记录", "trash", "primary danger", id),
      );
      return;
    case "forget-now":
      await api("forget", { id, confirm: true });
      if (reply?.id === id) clearThread();
      else chatTrail = chatTrail.filter((q) => q.id !== id);
      await refreshed();
      questions();
      return;
    case "next-step":
      if (id === "analyse") return act("analyse", "");
      if (id === "project") return openProjectEditor(false);
      if (id === "outputs" && state.projects.length) return outputEditor();
      if (keys.includes(id))
        route(id, ["tasks", "gaps", "outputs"].includes(id) ? currentProject() : "");
      return;
  }
}
document.addEventListener("change", (ev) => {
  if (ev.target.name === "pickrow") {
    const ids = new Set(selectIds);
    if (ev.target.checked) ids.add(ev.target.value);
    else ids.delete(ev.target.value);
    if (ids.size > 60) {
      ev.target.checked = false;
      toast("最多同时勾选 60 项。", true);
      return;
    }
    rangeSelect([...ids]);
  }
});
document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-do]");
  if (!btn) {
    const link=e.target.closest("a");
    // Capture the row before native hash navigation can change the scroll position.
    if(link?.dataset.row && link.closest("#ti-results") && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey)
      tiReturn={id:link.dataset.row,top:link.getBoundingClientRect().top,scope:taskFields.scope};
    if (link) navOpen(false);
    return;
  }
  e.preventDefault();
  const key = btn.dataset.do;
  if (key === "stop-batches" && lastJob) {
    btn.disabled = true;
    try {
      await api("cancel", { job: lastJob });
      btn.textContent = "正在停止…";
    } catch (err) {
      errorMessage(err);
    }
    return;
  }
  if (working || btn.disabled) return;
  working = true;
  let delay;
  try {
    if ($("alert")) $("alert").hidden = true;
    if (!["ask", "cancel-chat", "deep", "deep-one", "close"].includes(key))
      delay = setTimeout(() => {
        $("waiting").hidden = false;
        document.body.classList.add("is-loading");
      }, 320);
    await act(key, btn.dataset.id || "", btn);
  } catch (err) {
    errorMessage(err);
  } finally {
    working = false;
    clearTimeout(delay);
    $("waiting").hidden = true;
    document.body.classList.remove("is-loading");
  }
});
dlg.addEventListener("cancel", (e) => {
  e.preventDefault();
  if (!working) {
    finishModal();
    uploadState = null;
  }
});
$("screen").onclick = () => navOpen(false);
window.addEventListener("hashchange", renderPath);
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
async function boot() {
  try {
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    // 只在打开工作台时读取偏好。切换页面、刷新分析结果都保持用户选择。
    restoreRail();
    qaInit();
    await refresh();
    const legacy=location.pathname==="/analysis" && !location.hash;
    const params=legacy?Object.fromEntries(new URLSearchParams(location.search)):null;
    if(legacy)history.replaceState(null,"","./#gaps");
    renderPath();
    if(legacy && (params.record||params.ext||params.policies||params.single))analysisLink(params);
    scheduleRead();
    if (state.active?.verifyTask) taskVerifyTrack(state.active).catch(errorMessage);
    else if (state.active?.kind==="policy") pmTrack(state.active).catch(errorMessage);
    else if (state.active && state.active.kind !== "ask") await progress(state.active);
    else resumeChat(state.active);
  } catch (err) {
    $("main").innerHTML = empty(
      "info",
      "暂时不能打开工作区",
      err.message,
      `<a href="./" class="btn light">重新连接</a>`,
    );
  }
}
boot();
