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
    intro: "整理处罚决定，找出已有案例中的常见问题。",
    unit: "份案例",
    small: "处罚原因与风险趋势",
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
    small: "内外规对照与修改建议",
    noun: "对照资料",
    bot: "差异分析助手",
    suggest: ["哪些要求还找不到内规依据？", "为什么这一项只覆盖了一部分？", "按证据给出条款修订草案。"],
  },
  tasks: {
    title: "监管内化任务",
    icon: "checklist",
    color: "cyan",
    intro: "从外规识别到报告输出，跟进每个项目的分工和进度。",
    unit: "个项目",
    small: "项目进度、分工与下一步",
    noun: "项目资料",
    bot: "任务编排助手",
    suggest: ["今天应该优先推进哪些任务？", "哪些任务需要跨部门协作？", "帮我写一段管理层汇报。"],
  },
  outputs: {
    title: "交付物中心",
    icon: "folder",
    color: "olive",
    intro: "生成并留存报告、对照表、整改清单与制度修订草案。",
    unit: "份文件",
    small: "报告、清单与修订草稿",
    noun: "交付件",
    bot: "交付物助手",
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
  keys = Object.keys(modules);
const shapes = {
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
    r = await fetch("/api/" + method, {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json", "X-Workspace": token },
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw Error("工作台连接中断，请检查 Codespace 和工作台服务是否运行。");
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
  finishModal();
  navOpen(false);
  if ($("rd-rows")) {
    libScroll = window.scrollY;
    libSave();
  }
  riClose(true);
  const [m, id, focus] = location.hash.slice(1).split("/");
  const old = current,
    oldp = activeProject;
  current = m in all && Object.hasOwn(all, m) ? m : "home";
  activeProject = projectBy(id)?.id || "";
  if(current==="gaps" && id==="matrix" && pmHash!==location.hash) pmBatch=null;
  activeTask = project()?.work.find((t) => t.id === focus)?.id || "";
  if (old !== current || oldp !== activeProject) {
    resetChat();
    subview = "";
    queryFilter = "";
    taskFilter = "";
  }
  if(current==="gaps" && id==="matrix" && pmLookup(focus) && pmHash!==location.hash) {
    resetChat();
    selectIds.add(focus);
  } else if (current==="gaps" && id!=="matrix" && pmBatch) resetChat();
  readDetailPath(current === "external" && id === "read" && focus ? focus : "");
  render();
  if (!$("rd-rows")) window.scrollTo({ top: 0, behavior: "instant" });
}
function navOpen(open, immediate = false) {
  const visible = document.body.classList.contains("menu-open");
  if (visible !== open && !immediate && railMobile.matches) railMove();
  document.body.classList.toggle("menu-open", open);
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
  restoreRail(current === "external");
  const practice = state.area === "practice";
  document.title = (practice ? "练习 · " : "") + all[current].title + " · RegInsight";
  const navitem = (k) =>
    `<a class="navitem" title="${esc(all[k].title)}" aria-label="${esc(all[k].title)}" href="#${k}" ${current === k ? 'aria-current="page"' : ""}>${icon(all[k].icon, 20)}<span>${all[k].title}</span></a>`;
  if (!$("rail").querySelector("nav"))
    $("rail").innerHTML =
      `<a class="brand" href="#home" title="RegInsight 首页" aria-label="RegInsight 首页"><img src="/mark.svg" width="37" height="37" alt=""><span>RegInsight<span class="dot">.</span></span></a>
 <nav><div class="navgroup">${navitem("home")}</div><div class="navgroup"><small>资料与解读</small>${keys.slice(0, 3).map(navitem).join("")}</div><div class="navgroup"><small>分析与交付</small>${keys.slice(3).map(navitem).join("")}</div></nav>
 <div class="railend"><button data-do="help" title="使用指南" aria-label="使用指南">${icon("info", 19)}<span>使用指南</span></button><div class="localtag"><i></i><span>${practice ? "独立练习区" : "私有云工作区"}</span><small>v${esc(state.release)}</small></div></div>`;
  for (const a of $("rail").querySelectorAll("a.navitem")) {
    if (a.hash === "#" + current) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  $("mast").innerHTML =
    `<div class="bread">${ib("rail", "展开或收起侧栏", "panel", "", "ri-rail-toggle")}${ib("nav", "打开导航", "menu", "", "hamburger")}<a href="#home" class="mobilebrand"><img src="/mark.svg" width="28" height="28" alt="">${practice ? "独立练习区" : "RegInsight"}</a><a class="fullbrand" href="#home">${practice ? "独立练习区" : "RegInsight<span>.</span>"}</a>${readingTarget && state.externalLocal ? button("rd-list", "外规清单", "back", "link ri-link ri-breadcrumb") : `<strong>${all[current].title}</strong>`}</div>
 <div class="toolbar"><span id="ri-mast-actions"></span><span id="rd-bell"></span>${ib("questions", "问答记录", "history")}${ib("refresh", "刷新工作区记录", "clock", "", "refreshbtn")}<button class="btn light model" data-do="model"><i class="dotlight ${state.model.configured ? "on" : ""}"></i>${state.model.configured ? esc(crop(state.model.model, 22)) : "模型设置"}${icon("cog", 17)}</button></div>`;
  document
    .querySelector(".ri-rail-toggle")
    ?.setAttribute("aria-expanded", String(!document.body.classList.contains("ri-folded")));
  const navToggle = document.querySelector(".hamburger");
  navToggle?.setAttribute("aria-expanded", String(document.body.classList.contains("menu-open")));
  navToggle?.setAttribute("aria-controls", "rail");
  if (current === "external" && readingTarget && readingInfo && fileBy(readingTarget))
    riHeader(fileBy(readingTarget));
  readNotices();
}
function render() {
  nav();
  document.body.dataset.module = current;
  document.body.classList.toggle(
    "ri-reading",
    current === "external" && !!readingTarget && state.externalLocal,
  );
  $("main").innerHTML = current === "home" ? dashboard() : center();
  if (!readingTarget) motionIn($("main"), "page");
  wire();
}
function header(title, desc, tools = "") {
  return `<div class="pagehead"><div><h1>${esc(title)}</h1><p class="sub">${esc(desc)}</p></div><div class="toolbar">${tools}</div></div>`;
}
function dashboard() {
  const stats = {
    external: files("external").length,
    internal: state.policies?.stats?.total ?? files("internal").length,
    penalty: files("penalty").length,
    gaps: pmBatches().length,
    tasks: state.projects.length,
    outputs: files("outputs").length,
  };
  const cards = keys
    .map((k) => {
      let m = modules[k];
      return `<a class="module" href="#${k}"><div class="tilehead">${glyph(k)}<span class="move">${icon("next", 19)}</span></div><h3>${m.title}</h3><span class="sub">${m.small}</span><div class="tilefoot">${stats[k]} ${m.unit}${k === "tasks" && files(k).length ? " · " + files(k).length + " 份附件" : ""}</div></a>`;
    })
    .join("");
  return `<div class="landing">
 <div class="welcome"><div class="kicker">${icon("chat", 18)}${state.area === "practice" ? "独立练习区 · 资料单独保存" : "REGINSIGHT"}</div><h1>今天想分析什么业务？</h1><p class="sub">${state.files.length || state.projects.length ? "直接提问，或选择资料核对监管要求。" : "先添加一份外规。读懂要求后，再与自己的制度逐条对照。"}</p></div>
 ${assistantPanel(true)}
 <div class="headrow suite"><h2>业务中心</h2><div class="toolbar">${button("intake", "上传资料", "up", "light mini", "home")}${button("analyse", "外规与内规对照", "split", "link")}</div></div>
 <div class="modulegrid">${cards}</div>
 ${
   state.projects.length
     ? section(
         "最近项目",
         state.projects
           .slice(0, 3)
           .map((p) => projectRow(p))
           .join(""),
         `<a class="link" href="#tasks">全部项目</a>`,
       )
     : ""
 }</div>`;
}
function center() {
  if (current === "internal") return policyPage()+pmChat();
  if (current === "gaps") return pmPage();
  if (current === "external" && state.externalLocal) return readHub();
  const info = all[current];
  let tools = button("intake", "上传资料", "up", "light", current);
  if (current === "tasks") tools += button("new-project", "新建项目", "plus", "primary");
  else if (current === "outputs") tools += button("make", "生成交付物", "plus", "primary");
  else if (current === "gaps") tools += button("analyse", "新建分析", "plus", "primary");
  else if (current === "external") tools += button("analyse", "按业务找外规", "fileSearch", "primary");
  else
    tools =
      button("paste", "粘贴文字", "edit", "light", current) +
      button("intake", "上传" + info.noun, "up", "primary", current);
  const inner = current === "tasks" ? taskArea() : materialArea();
  return (
    header(info.title, info.intro, tools) +
    `<div class="columns"><div class="content">${inner}</div><aside class="questionarea">${assistantPanel(false)}</aside></div>`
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
        detail: d.displayVersion || d.version,
        module: d.module,
      })),
  ];
}
// Only the originating scope can receive an answer. Never move the user to another file on completion.
function chatScope(q) {
  const values = q || {
    module: current,
    project: currentProject(),
    ids: selectIds,
    clause: riAsk,
    general,
    parent: reply?.id,
  };
  return JSON.stringify([
    values.module,
    values.project || "",
    [...values.ids].sort(),
    !!values.general,
    values.clause?.sid || "",
    values.clause?.quote || "",
    values.parent || "",
  ]);
}
function inChat(run) {
  return run && run.scope === chatScope() && run.target === readingTarget;
}
function chatFooter() {
  const conf = state.model.configured,
    ai = conf && (current === "external" || askMode === "ai");
  const hint =
    chatRun && !inChat(chatRun)
      ? "正在回答另一条问题，请稍候"
      : ai
        ? (general ? "仅发送对话" : "发送问题和相关资料") + "至 " + state.model.model + " · 可能计费"
        : current === "external" || general
          ? "提问前请配置模型"
          : "当前使用工作区检索";
  return `<span>${esc(hint)}</span>${!chatRun && (reply || chatFailure) ? button("fresh", "新对话", "", "link") : !chatRun && selectIds.size && conf && !riAsk ? button("deep", "AI 逐段通读", "", "link") : !conf ? button("model", "连接 AI", "", "link") : ""}`;
}
function chatStatus(run) {
  if (run.stopping) return "正在停止…";
  if (run.input?.mode === "local") return "正在查找资料";
  const job = run.job;
  return job?.count > 1
    ? `正在通读第 ${Math.min(job.completed + 1, job.count)} / ${job.count} 批`
    : "正在思考";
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
  return full ? "例如，帮我检查个人贷款审批要求，找出内规里还需要补充的内容…" : "针对当前板块提问…";
}
function assistantPanel(full) {
  const conf = state.model.configured;
  const suggest = all[current].suggest;
  let refs = sourcesAvailable();
  const range = riAsk
    ? "当前条款"
    : general
      ? "一般咨询"
      : selectIds.size
        ? `已选 ${selectIds.size} 项`
        : currentProject()
          ? "本项目资料"
          : current === "home"
            ? "全部板块"
            : "本板块资料";
  const prompts = suggest
    .map(
      (s, i) =>
        `<button type="button" class="hint" ${attr("prompt", i)}>${esc(s)}${full ? "" : icon("next", 15)}</button>`,
    )
    .join("");
  return `<div id="assistant" class="${full ? "homeask" : "sideask panel"}">
 ${full ? "" : `<div class="headrow"><h3>${icon("chat", 19)}${all[current].bot}</h3>${ib("questions", "查看问答记录", "history")}</div>`}
 <div id="chat-log" role="log" aria-label="当前对话" aria-live="polite" aria-relevant="additions text">${chatHTML()}</div>
 ${!full ? `<div class="sub intro">${conf ? "选中具体资料，或直接问当前板块。" : "配置模型后可以用 AI 解读和追问。"}</div>` : ""}
 ${!full ? `<div class="hints">${prompts}</div>` : ""}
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
 <label class="sr" for="asktext">输入问题</label><textarea id="asktext" rows="${full ? 2 : 4}" maxlength="1600" aria-keyshortcuts="Enter" placeholder="${chatPlaceholder(full)}">${esc(query)}</textarea>
 <div class="compose-actions">
 ${ib("intake", "添加资料", "plus", current, "add")}
 <button type="button" class="range" data-do="scope">${icon("stack", 16)}${esc(range)}</button>
 ${current === "external" ? `<button type="button" class="engine" data-do="model">${icon("chat", 15)}${conf ? "AI 分析" : "配置模型"}</button>` : `<button type="button" class="engine" data-do="${conf ? "toggle-mode" : "model"}" title="${conf ? "切换工作区检索与 AI" : "配置 AI 模型"}">${askMode === "ai" && conf ? icon("chat", 15) + "AI 分析" : "工作区检索"}</button>`}
 ${ib("ask", "发送问题", "send", "", "send")}
 </div></div>
 ${full ? `<div class="hints">${prompts}</div>` : ""}
 <div class="askmeta" id="chat-note">${chatFooter()}</div></div>`;
}
function answerHTML(a) {
  const meta = a.scope,
    stats = meta?.total ? `${meta.basis} · ${meta.count} / ${meta.total} 段` : "未引用工作区资料";
  return `<section class="reply"><div class="question">${esc(a.question)}</div>
 <div class="chat-model">${icon("chat", 16)}${esc(a.model)}</div>
 <div class="answerbody">${riRenderMessage(a)}</div>
 <div class="sub">${esc(stats)}　${esc(a.notice)}</div>
 ${a.citations.length ? `<details class="citations"><summary>核对依据（${a.citations.length}）</summary>${a.citations.map((r, n) => `<div><button class="textlink" ${attr("source", a.id + "/" + n)}>${esc(n + 1 + " · " + r.title)}</button><small>${esc(r.center + " / " + r.loc)}</small>${lines(crop(r.quote, 520))}</div>`).join("")}</details>` : ""}
 <div class="toolbar">${a.nextLabel && a.action !== current ? button("next-step", a.nextLabel, "next", "light mini", a.action) : ""}${button("save-answer", "存为交付物", "folder", "link", a.id)}${button("copy-answer", "复制", "", "link", a.id)}</div></section>`;
}
// Update the transcript independently of the composer, including during IME input.
function updateComposer() {
  const btn = document.querySelector('#assistant [data-do="ask"]');
  if (!btn) return;
  btn.disabled = !!chatRun;
  btn.title = chatRun ? "正在等待回答" : "发送问题 (Enter) · Shift + Enter 换行";
  $("asktext").placeholder = chatPlaceholder(current === "home");
  $("chat-note").innerHTML = chatFooter();
}
function paintChat(reveal = false) {
  const log = $("chat-log");
  if (!log) return;
  const last = log.lastElementChild;
  const nearEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 48;
  const bounds = log.getBoundingClientRect();
  const visible = !dlg.open && bounds.bottom > 0 && bounds.top < innerHeight;
  const top = log.scrollTop;
  log.innerHTML = chatHTML();
  motionIn(log.lastElementChild, "flow");
  updateComposer();
  if (!log.lastElementChild) return;
  if (reveal || !last || nearEnd) {
    const item = log.lastElementChild;
    log.scrollTop = log.scrollHeight - Math.max(item.offsetHeight, log.clientHeight);
    if (reveal || (visible && !document.hidden)) {
      if (reveal) $("assistant").querySelector(".compose").scrollIntoView({ block: "nearest" });
      if (!dlg.open) log.scrollIntoView({ block: "nearest" });
    }
  } else log.scrollTop = top;
}
function rerenderChat(focus = false) {
  if ($("policies")) policySyncSelection();
  let box = $("assistant");
  if (current === "external" && state.externalLocal) {
    if (focus || riSide === "chat") riOpenChat(focus);
    return;
  }
  if (!box) return;
  box.outerHTML = assistantPanel(current === "home");
  wireChat();
  if (focus) {
    $("asktext").focus();
    $("asktext").scrollIntoView({ block: "nearest" });
  }
}
function wireChat() {
  const input = $("asktext");
  if (!input) return;
  updateComposer();
  const log = $("chat-log");
  if (log.lastElementChild)
    log.scrollTop = log.scrollHeight - Math.max(log.clientHeight, log.lastElementChild.offsetHeight);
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
    `<p class="sub">只会查找这次选中的资料。未勾选时检索${currentProject() && current === "tasks" ? "本项目的任务和任务附件。需要分析原件或交付物时，请在下方勾选" : currentProject() ? "当前项目内的本板块记录" : current === "home" ? "所有板块" : "当前板块"}。选“仅一般咨询”可不附带资料。</p>
 ${check("general", "仅一般咨询，不附带工作区材料", general)}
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
function questions() {
  const ls = state.questions.filter(
    (v) =>
      (current === "home" || v.module === current) &&
      (!currentProject() || v.project === currentProject()),
  );
  modal(
    "问答记录",
    ls.length
      ? ls
          .map(
            (
              v,
            ) => `<div class="flexrow"><button class="listask" ${attr("load-answer", v.id)}><strong>${esc(crop(v.question, 120))}</strong><small>${esc(all[v.module].title)} · ${esc(v.model)} · ${fmt(v.created)}</small></button>
 ${ib("forget", "删除这条问答", "trash", v.id)}</div>`,
          )
          .join("")
      : block("还没有问答记录。提问后会保存在当前工作区，可回到这里查看。"),
    button("close", "关闭", "", "light"),
  );
}
function modelDialog() {
  const d = state.model;
  modal(
    readingPending ? "请先配置 AI 模型" : "模型设置",
    `${readingPending ? block("已保留所选外规。保存后将发送正文和提炼结果，分批核对并补充遗漏、生成条款目录及五维解读，可能计费。") : ""}<p class="sub">云端仅支持 DeepSeek 官方接口。请填写自己的 API Key，六个板块共用本次设置。导入外规后会自动调用模型。</p>
 ${field("modelEndpoint", "服务地址", d.endpoint || "https://api.deepseek.com", "https://api.deepseek.com", 400)}
 ${field("modelName", "模型名称", d.model || "deepseek-v4-pro", "填写 DeepSeek 模型标识", 128)}
 ${field("modelKey", "DeepSeek API Key", "", "密钥不会回显或保存到文件", 4096, "password")}
 ${check("jsonMode", "请求 JSON 格式（模型不支持时可取消）", d.json_mode)}
 ${block("密钥仅保留在当前私有 Codespace 的工作台进程内存中，关闭网页不会清除，服务重启后需重新填写。请勿公开转发端口。模型调用可能计费，请只发送获准的文件。测试连接只发送测试消息。", "warn")}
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
function send(deep = false) {
  if (chatRun) {
    toast("上一条问题还在处理中。");
    return;
  }
  if ((deep || current === "external") && !state.model.configured) {
    modelDialog();
    return;
  }
  rememberQuery();
  if (!deep && !query.trim()) {
    $("asktext").focus();
    throw Error("先写下你想问的问题。");
  }
  const mode = deep || current === "external" || (general && state.model.configured) ? "ai" : askMode;
  if (general && !state.model.configured) {
    modelDialog();
    return;
  }
  const input = {
    module: current,
    mode,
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
  };
  chatFailure = null;
  chatRun = { input, scope: chatScope(input), target: readingTarget, model: state.model.model };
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
  try {
    if (value === null) sessionStorage.removeItem(chatTicket);
    else if (value) sessionStorage.setItem(chatTicket, value);
    return sessionStorage.getItem(chatTicket);
  } catch {
    return null;
  }
}
function syncQuestions(a) {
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
    if (job.state === "done") return api("answer", { id: job.id });
    if (inChat(run) && $("chat-step")) $("chat-step").textContent = chatStatus(run);
    await new Promise((resolve) => setTimeout(resolve, 480));
  }
}
async function askOnce(run) {
  const result = await api("ask", run.input);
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
  return waitAnswer(run);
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
    const a = await (run.job ? waitAnswer(run) : askOnce(run));
    syncQuestions(a);
    if (
      inChat(run) &&
      (run.scope === chatScope(a) ||
        (run.resume &&
          !reply &&
          a.module === current &&
          (a.project || "") === currentProject() &&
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
    } else toast("回答已完成，可在「问答记录」查看。");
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
    (readingTarget && (a.ids.length !== 1 || a.ids[0] !== readingTarget))
  ) {
    history.pushState(null, "", "#" + a.module + (a.project ? "/" + a.project : ""));
    renderPath();
  }
  clearThread();
  reply = a;
  riAsk = a.clause || null;
  selectIds = new Set(a.ids);
  query = "";
  general = !!a.general;
  if (general && state.model.configured) askMode = "ai";
  if (current === "external" && state.externalLocal) riOpenChat();
  else {
    render();
    $("assistant")?.scrollIntoView({ block: "nearest" });
  }
}
function displayedAnswer(id) {
  const answer = [reply, ...chatTrail].find((a) => a && a.id === id);
  requireValue(answer, "请在问答记录中重新打开这条回答。");
  return answer;
}
async function viewCitation(id) {
  const [answerId, n] = id.split("/");
  const ref = displayedAnswer(answerId).citations[n];
  if (fileBy(ref.ref)?.module === "external" && state.externalLocal) {
    return sourceFor(
      { sid: ref.sid, loc: ref.loc, quote: ref.quote || ref.text, title: ref.title },
      ref.ref,
    );
  }
  modal(
    "核对引用",
    `<h3>${esc(ref.title)}</h3><div class="sub">${esc(ref.center + " · " + ref.loc)}</div>${lines(ref.text)}${block("问答中保存的是当时引用的片段。原始记录可能已有更新。")}`,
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
        ["分析原件", (d) => d.module === "external" || d.module === "internal"],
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
      tasks: "可上传分工安排、复核凭证和处理记录。",
      gaps: "上传已有对照表的文字版或分析底稿，针对原文提问。",
      outputs: "从已有分析生成文件，或上传一份自己的报告。",
    };
    return empty(
      modules[k].icon,
      queryFilter ? "没有找到匹配资料" : "还没有" + modules[k].noun,
      queryFilter ? "请调整关键词或选择其他项目。" : helper[k],
      button("intake", "选择文件", "up", "light mini", k) +
        button("paste", "粘贴文字", "edit", "link", k),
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
function intake(module, paste = false, taskId = "") {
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
  uploadState = { module: k, paste, taskId, items: [] };
  const chosenProject = currentProject();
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
    $("uploadNotice").textContent = text("uploadModule") === "internal"
      ? "制度会上传至当前私有 Codespace 进行预览和保存。发起 AI 匹配时，所选资料会发送给 DeepSeek 判断版本效力。请只上传获准的已脱敏材料。"
      : "文件会上传至当前私有 Codespace 供预览，确认后保存。请只上传获准的已脱敏材料。";
    $("taskAttachment").innerHTML =
      p && text("uploadModule") === "tasks"
        ? select(
            "attachTask",
            "关联任务（选填）",
            [["", "跟随整个项目"], ...p.work.map((t) => [t.id, t.code + " " + t.title])],
            taskId,
          )
        : "";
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
  if ($("pickfiles")) {
    const pick = $("pickfiles"),
      drop = pick.parentElement;
    drop.ondragover = (e) => {
      e.preventDefault();
      drop.classList.add("over");
    };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => {
      e.preventDefault();
      drop.classList.remove("over");
      if (e.dataTransfer.files.length) pick.files = e.dataTransfer.files;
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
  const raw = [];
  if (u.paste) {
    requireValue(text("pasteText"), "请先粘贴正文。");
    raw.push({ text: text("pasteText") });
  } else {
    const ls = [...$("pickfiles").files];
    requireValue(ls.length && ls.length <= 12, "请选择 1 至 12 份材料。");
    requireValue(ls.reduce((x, f) => x + f.size, 0) <= 8 * 1024 * 1024, "本批文件总大小不能超过 8 MB。");
    for (const f of ls) raw.push({ filename: f.name, file: await encodeFile(f) });
  }
  u.items = [];
  for (const x of raw) {
    let p = await api("parse", x);
    let title = x.filename ? x.filename.replace(/\.[^.]+$/, "") : crop(p.text.split(/\r?\n/)[0], 52);
    u.items.push({ raw: x, p, title });
  }
  const m = u.module;
  const catalogs = m === "internal" && state.model.configured ? pmCatalogs() : [];
  u.matchScope = catalogs.length && catalogs.length <= 20
    ? {externals:catalogs.map(d=>d.id),generation:state.model.generation} : null;
  modal(
    "预览 " + u.items.length + " 份" + modules[m].noun,
    `<div class="headrow">${badge(modules[m].title, "green")}${note(projectBy(u.project)?.title || "未关联项目")}</div>
 ${m === "internal"
    ? block("登记状态可保留「待核实」。匹配外规时，AI 会按评估日自动判断版本效力。确认现行且有依据时计算正式覆盖率，无法确认现行时仍计算文本覆盖率。")
    : block("保存前请核对标题、版本和资料状态。", "warn")}
 ${u.items
   .map(
     ({ p, title }, i) => `<section class="preview"><h4>${i + 1}　${esc(p.filename)}</h4>
 ${field("upTitle" + i, "资料名称", title, "请填写名称", 160)}
 <div class="twocol">
 ${field("upVersion" + i, "版本", "V1", "例如 2026 年修订版", 50)}
 ${select("upStatus" + i, m === "internal" ? "登记状态" : "资料状态", ["待核实", "现行", "草案", "已失效"], "待核实")}
 ${field("upTopic" + i, "业务标签", "", "例如个人贷款、托管", 100)}
 ${field("upDate" + i, m === "penalty" ? "处罚决定日期" : "发布日期", "", "", 10, "date")}</div>
 <details><summary>更多信息 · 机关、文号和有效期</summary>
 <div class="twocol">${field("upIssuer" + i, m === "internal" ? "部门" : "发文机关", "", "", 130)}${field("upNo" + i, "文号", "", "", 120)}
 ${field("upEffective" + i, "生效日", "", "", 10, "date")}${field("upUntil" + i, "失效日", "", "", 10, "date")}</div></details>
 ${p.warnings.map((x) => block(x, "warn")).join("")}
 <details ${u.items.length === 1 ? "open" : ""}><summary>解析预览 · ${p.count} 段 · ${p.length} 字</summary><div class="scrolltext">${lines(p.text)}</div></details></section>`,
   )
   .join("")}
   ${m !== "internal" ? "" : u.matchScope
     ? check("pm-auto-import","保存后自动匹配外规。将本批制度正文、可用的版本依据与 "+catalogs.length+" 份外规的条款目录和相关原文发送给 "+state.model.model+"，可能计费。")
     : note(!state.model.configured ? "可先保存制度。配置模型后，在内部制度中心发起覆盖检查。"
       : !catalogs.length ? "可先保存制度。外规中心生成条款目录后，即可发起覆盖检查。"
       : "可用外规超过 20 份。保存后点击「发起覆盖检查」，每次可选最多 20 份外规。")}`,
    button("close", "取消", "", "light") + button("save-files", "确认保存到工作区", "tick", "primary"),
    "wide",
  );
}
async function saveFiles() {
  const u = uploadState;
  const matchAfterSave = $("pm-auto-import")?.checked ? u.matchScope : null;
  const batch = u.items.map(({ raw, p }, n) => ({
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
  const docs = await api("intake", {
    module: u.module,
    project: u.project,
    task: u.taskId,
    files: batch,
    confirm: true,
  });
  finishModal();
  await refresh();
  uploadState = null;
  const fromHome = current === "home";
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
    ? `已保存 ${docs.length} 份制度。` + (matchAfterSave ? "正在发起 AI 匹配。" : "可在内部制度中心发起覆盖检查。")
    : `已保存 ${docs.length} 份资料，已选作提问范围。`);
  if(matchAfterSave && u.module==="internal")await pmRun({...matchAfterSave,ids:docs.map(d=>d.id),day:state.today,auto:true});
}

function projectRow(p) {
  const m = p.metrics,
    phase = p.phases.find((x) => x.status !== "已完成");
  return `<a class="projectrow" href="#tasks/${p.id}"><span class="grow"><strong>${esc(p.title)}</strong><small>${esc(p.business)} · ${esc(p.owner || "负责人待定")} · ${m.total} 项工作</small></span>
 <span class="progresscell"><small>${esc(m.total ? phase?.name || "全部完成" : "未安排工作")} · ${m.total ? m.average + "%" : "—"}</small><progress max="100" value="${m.average}"></progress></span>${icon("chevron", 17)}</a>`;
}
function taskArea() {
  const p = project();
  if (!p) {
    let tabs = subnav(
      [
        ["projects", "项目与任务"],
        ["files", "上传的项目资料"],
      ],
      subview === "files" ? "files" : "projects",
    );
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
  let work = projects.flatMap((p) => p.work);
  let metrics = [
    ["任务总数", work.length],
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
    `<p class="sub">先确定要检查的业务。文件、成员和交付目标都可稍后补充。</p>
 ${field("pTitle", "项目名称", p?.title, "例如 个人贷款审批制度检查")}
 <div class="twocol">${field("pBusiness", "业务领域", p?.business, "例如 个人贷款", 100)}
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
 ${!p ? check("standard", "按流程建立六项待办，可以再按实际分工调整", true) : block("选定当前分析后，项目概况显示这次分析实际使用的文件。其他历史分析仍可回查。")}`,
    button("close", "取消", "", "light") +
      button("save-project", p ? "保存设置" : "创建项目", "tick", "primary", p?.id || ""),
  );
}
async function saveProject(id) {
  const p = projectBy(id);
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
  modal(
    t ? "更新 " + t.code : "添加任务",
    `
 ${field("tTitle", "任务名称", t?.title, "写清具体要完成的工作", 120)}
 <div class="twocol">
 ${select("tSkill", "工作阶段", labels.skills, t?.skill || (taskFilter === "全部" ? "" : taskFilter))}
 ${select("tPhase", "项目步骤", labels.phases, t?.phase)}
 ${field("tOwner", "负责人", t?.owner, p.owner || "部门或人员简称", 90)}
 ${field("tPartner", "协作方", t?.partners, "例如 合规部、科技部", 160)}
 ${select("tPriority", "优先级", labels.priorities, t?.priority || "中")}
 ${field("tDue", "截止日期", t?.due, "", 10, "date")}
 ${select("tStatus", "任务状态", labels.states, t?.status)}
 ${field("tProgress", "进度（0–100%）", t?.progress ?? 0, "", 3, "number")}
 </div>
 ${area("tNote", "进展说明", t?.note, "完成时需要填写实际成果", 2, 1000)}
 ${area("tNext", "下一步", t?.next, "接下来由谁做什么", 2, 500)}`,
    button("close", "取消", "", "light") + button("save-task", "保存任务", "tick", "primary", id),
  );
  $("tStatus").onchange = () => {
    if (text("tStatus") === "已完成") $("tProgress").value = 100;
    else if (text("tProgress") === "100") $("tProgress").value = 0;
  };
}
async function saveTask(id) {
  const p = project();
  requireValue(text("tProgress") !== "", "请填写任务进度。");
  const res = await api("work-item", {
    id: p.id,
    rev: p.rev,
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
  const back = d.project ? "#outputs/" + d.project : "#outputs";
  history.pushState(null, "", back);
  renderPath();
  queryFilter = "";
  render();
  modal(
    "已保存到交付物中心",
    `<h3>${esc(d.title)}</h3>${note(d.version + " · " + d.kind + " · " + fmt(d.created))}${block("下载的副本未加密，请妥善保管。", "warn")}`,
    button("close", "返回", "", "light") +
      button("material", "查看内容", "paper", "light", d.id) +
      button("download", "下载文件", "down", "primary", d.id),
  );
}

function wire() {
  if (current==="internal") policyMount();
  if (current==="gaps") pmMount().catch(errorMessage);
  wireRead();
  wireChat();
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
  <li><b>读文件。</b>在「外规中心」点「导入外规」，上传文件或粘贴正文。已配置的模型会自动识别业务范围并解读。处理期间请保持 Codespace 运行。</li>
  <li><b>查看条款目录。</b>点「查看解读」，从目录选择一条查看五维解读。每个监管重点有一个编号，如 R-001。展开「监管原文」查看引文和正式条号。「重点速读」可浏览文件概况。</li>
  <li><b>查制度。</b>在内部制度中心上传制度，选择「发起覆盖检查」并确认发送范围。AI 会按评估日判断版本效力。现行且有依据的制度计入正式覆盖率，无法确认现行时仍计算文本覆盖率。</li>
  <li><b>找差距。</b>从内规清单点「查看匹配」，可直接查看相关批次。点「查看整批」核对其他制度的共同依据。待补证表示依据不足。明确的差距可以派发任务或生成修订草案。</li>
  <li><b>分工与交付。</b>到「监管内化任务」确定责任人、截止日与下一步。在「交付物中心」生成报告、修改草案和清单，按项目回看。</li></ol>
  <details class="ri-more"><summary>怎样试用？遇到待补读怎么办？</summary>
  <p>在右上角打开「模型设置」，填写自己的 DeepSeek API Key 并保存。重新打开设置可测试连接。请使用获准的公开外规试用，调用模型可能计费。</p>
  <p>如果一部分结果没通过自动校验，点「查看未通过原因」核对原文，再点「继续解读」。同一模型会保留已通过的结果，补读时可能一并发送相邻条文和定义。改用其他模型需重读全文。</p></details>
  <details class="ri-more"><summary>AI 如何自动核对？</summary>
  <p>新导入的外规会自动核对。AI 对照原文，识别已覆盖和无需单列的事项，补入遗漏的要求，随后更新条款目录。展开核对结果可查看原文和判断理由。</p>
  <p>历史文件可选「AI 自动核对」。模型无法确定的内容会单独标明，已有结果会保留。再次调用模型可能计费。</p></details>
  <details class="ri-more"><summary>版本、日期和订阅怎么用？</summary>
  <p>点清单里的「编辑」校正信息。不同标题或机构的文件如确属同一法规，可给各个版本填相同的归档名称，再查看「版本对比」。内规匹配后，点击 AI 版本标签可查看判断依据。另有签发材料时，也可在「版本管理」手动登记，保留历史记录。</p>
  <p>「订阅提醒」跟踪当前工作区导入或更正的文件。铃铛里能看未来 30 天内生效的外规。正式 RegWiki 尚未连接。业务线索、处罚统计都只覆盖已收录的资料。</p></details>
  <details class="ri-more"><summary>条款怎样编号和归纳？</summary>
  <p>每份文件独立编号。AI 将相关要求归纳为监管重点，按原文章节组成「条款目录」。无明确章节时按全文归纳。可按编号、标题、标签或原文条号查找。筛选后编号不变。导出解读沿用同一目录和编号。</p>
  <p>归纳中断后可点「继续 AI 归纳」，使用同一模型处理未完成的条款。更改原文或要求后可重新归纳。归纳只向模型发送所选外规和相关提炼结果，不发送内规。</p></details>
  <details class="ri-more"><summary>怎样提问？哪些内容会发给模型？</summary>
  <p>在外规解读页可对这份文件提问。点发送或按 Enter 提交，Shift + Enter 换行。点回答中的引用可核对原句。</p>
  <p>模型会收到问题、相关材料和追问需要的上轮内容。解读和逐段通读会分批发送资料，对照内规前可检查发送范围。调用可能计费，请只使用获准的材料。</p></details>
  <details class="ri-more"><summary>云端数据位置与模型密钥</summary>
  <p>文件和问答保存在当前私有 Codespace 内。删除或重建环境前请先导出所需结果。密钥仅保留在工作台进程内存中，关闭网页不会清除，服务重启后需重新填写。请勿公开转发端口。</p>
  ${block(state.dir)}${block("单人试验版。同一工作区里的项目共享资料，请勿混放不同客户的敏感文件。导出副本未加密。", "warn")}</details></div>`,
    button("stop", "停止工作台服务", "", "light danger") + button("close", "明白了", "tick", "primary"),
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
      await refreshed("已刷新私有云工作区。");
      return;
    case "help":
      guide();
      return;
    case "stop":
      modal(
        "停止这版工作台？",
        block("已保存的资料将保留，模型设置和密钥将清除。此操作仅关闭工作台服务，Codespace 仍在运行。请在 GitHub 中停止 Codespace 以结束计算用量。"),
        button("close", "取消", "", "light") + button("stop-confirm", "确认停止", "", "primary danger"),
      );
      return;
    case "stop-confirm":
      await api("stop", { confirm: true });
      finishModal();
      document.body.innerHTML = `<main>${empty("shield", "服务已停止", "请在 GitHub 中停止当前 Codespace。下次启动同一 Codespace 后可重新打开工作台。")}</main>`;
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
      route("outputs", id);
      finishModal();
      return;
    case "new-project":
      openProjectEditor(false);
      return;
    case "edit-project":
      openProjectEditor(true);
      return;
    case "save-project":
      return saveProject(id);
    case "edit-task":
      taskEditor(id);
      return;
    case "save-task":
      return saveTask(id);
    case "task-filter":
      taskFilter = id;
      activeTask = "";
      render();
      return;
    case "view-task":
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
      render();
      return;
    case "intake":
      intake(id);
      return;
    case "paste":
      intake(id, true);
      return;
    case "switch-intake": {
      const target = text("uploadModule"),
        proj = text("uploadProject"),
        tid = text("attachTask");
      intake(target, !uploadState.paste, tid);
      $("uploadProject").value = proj;
      $("uploadProject").onchange();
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
        : "将移除私有云工作区中的这份副本。移除后无法撤销。";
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
      rangeSelect(s);
      general = gen;
      if (gen && state.model.configured) askMode = "ai";
      rerenderChat(true);
      return;
    }
    case "unpick":
      rangeSelect([...selectIds].filter((s) => s !== id));
      return;
    case "toggle-mode":
      if (general) {
        toast("一般咨询使用 AI。需要工作区检索时，请先在范围中选取资料。");
        return;
      }
      askMode = askMode === "ai" ? "local" : "ai";
      rerenderChat();
      return;
    case "questions":
      questions();
      return;
    case "ask-study":
      leadAsk(id, current === "external" ? "external" : "gaps");
      return;
    case "ask-one":
      leadAsk(id, fileBy(id).module);
      return;
    case "ask-task": {
      const p = project(),
        t = p.work.find((x) => x.id === id);
      rangeSelect([p.id]);
      query = `${t.code} ${t.title} 下一步要做什么，谁需要一起处理？`;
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
      return showReply(await api("answer", { id }));
    case "save-answer": {
      const answer = displayedAnswer(id);
      modal(
        "保存问答纪要",
        `${field("memoTitle", "交付名称", crop(answer.question, 60) + " · 问答纪要", "", 180)}
   ${answer.project ? note("已关联 " + (projectBy(answer.project)?.title || "本项目")) : select("answerProject", "关联项目（选填）", [["", "暂不关联"], ...initList()], "")}
   ${block("将问题、回答和原文依据保存到交付物中心。")}`,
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
      await navigator.clipboard.writeText(displayedAnswer(id).answer);
      toast("已复制回答。");
      return;
    case "forget":
      modal(
        "删除这条问答？",
        block("已保存到交付物中心的副本不会一起删除。"),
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
    if (e.target.closest("a")) navOpen(false);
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
    // 先按目标页面确定导航宽度，避免等资料加载完再收起侧栏。
    restoreRail(location.hash.slice(1).split("/")[0] === "external");
    await refresh();
    const legacy=location.pathname==="/analysis" && !location.hash;
    const params=legacy?Object.fromEntries(new URLSearchParams(location.search)):null;
    if(legacy)history.replaceState(null,"","/#gaps");
    renderPath();
    if(legacy && (params.record||params.ext||params.policies||params.single))analysisLink(params);
    scheduleRead();
    if (state.active?.kind==="policy") pmTrack(state.active).catch(errorMessage);
    else if (state.active && state.active.kind !== "ask") await progress(state.active);
    else resumeChat(state.active);
  } catch (err) {
    $("main").innerHTML = empty(
      "info",
      "暂时不能打开工作区",
      err.message,
      `<a href="/" class="btn light">重新连接</a>`,
    );
  }
}
boot();
