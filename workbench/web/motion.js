"use strict";
/* 单一过渡节奏。业务数据即时生效，动画只改变呈现，取消时不执行过时的回调。 */
const riReduce = matchMedia("(prefers-reduced-motion: reduce)");
const riEase = "cubic-bezier(.2,.68,.28,1)";
const riShift = new WeakMap();
const riOpening = {
  page: [
    { opacity: 0.62 },
    { opacity: 1 },
  ],
  flow: [
    { opacity: 0.55 },
    { opacity: 1 },
  ],
  drawer: [
    { opacity: 0.5, transform: "translateX(22px)" },
    { opacity: 1, transform: "none" },
  ],
  popup: [
    { opacity: 0, transform: "translateY(4px)" },
    { opacity: 1, transform: "none" },
  ],
  fade: [{ opacity: 0 }, { opacity: 1 }],
};
function uiEdition(v, alt = "导入版本") {
  return /^导入-[0-9a-f]{8,}$/i.test(v) ? alt || "导入版本" : v || "版本待核实";
}
function motionStop(el) {
  const a = riShift.get(el);
  if (a) {
    a.onfinish = null;
    a.cancel();
    riShift.delete(el);
  }
}
function motionRun(el, frames, ms = 180, after) {
  if (!el) return;
  motionStop(el);
  if (!el.animate || riReduce.matches || document.hidden || !el.isConnected) {
    after?.();
    return;
  }
  const anim = el.animate(frames, { duration: ms, easing: riEase });
  riShift.set(el, anim);
  anim.onfinish = () => {
    if (riShift.get(el) !== anim) return;
    riShift.delete(el);
    after?.();
  };
}
function motionIn(el, kind = "flow") {
  if (!el || el.hidden) return;
  motionRun(el, riOpening[kind] || riOpening.flow, kind === "page" ? 155 : 135);
}
function motionShow(el, on, kind = "fade", immediate = false, after) {
  if (!el) return;
  const closing = el.dataset.closing === "1";
  if (!immediate && ((on && !el.hidden && !closing) || (!on && (el.hidden || closing)))) return;
  const before = el.getBoundingClientRect().height;
  motionStop(el);
  if (on) el.hidden = false;
  el.inert = !on;
  if (on) delete el.dataset.closing;
  else el.dataset.closing = "1";
  const finish = () => {
    if (!on) el.hidden = true;
    delete el.dataset.closing;
    if (kind === "height") el.style.removeProperty("overflow");
    after?.();
  };
  if (immediate) {
    finish();
    return;
  }
  let frames = riOpening[kind] || riOpening.fade;
  if (kind === "height") {
    el.style.overflow = "hidden";
    const height = el.getBoundingClientRect().height;
    frames = [
      { height: (on ? before : 0) + "px", opacity: 0, paddingBlock: 0, marginBlock: 0 },
      { height: height + "px", opacity: 1 },
    ];
  }
  motionRun(el, on ? frames : [...frames].reverse(), on ? (kind === "drawer" ? 185 : 150) : 115, finish);
}
function motionResize(el, apply) {
  if (!el) {
    apply();
    return;
  }
  const before = el.getBoundingClientRect().height;
  motionStop(el);
  apply();
  const after = el.getBoundingClientRect().height;
  el.style.overflow = "hidden";
  motionRun(
    el,
    [
      { height: before + "px", opacity: 0.72 },
      { height: after + "px", opacity: 1 },
    ],
    200,
    () => {
      el.style.removeProperty("overflow");
    },
  );
}
function motionDismissDialog(dialog) {
  if (!dialog) return;
  riPickers.close();
  if (!dialog.open) {
    dialog.replaceChildren();
    return;
  }
  const scrolls = Array.from(dialog.querySelectorAll(".dbody,.body,.modalBody,.proof-results")).map(
    (e) => e.scrollTop,
  );
  const r = dialog.getBoundingClientRect();
  const duplicate = !riReduce.matches && !document.hidden && r.height && dialog.cloneNode(true);
  motionStop(dialog);
  dialog.close();
  dialog.replaceChildren();
  if (!duplicate) return;
  // 立即释放焦点和业务表单，离场画面不含可操作的表单或重复的 DOM 标识。
  duplicate.inert = true;
  duplicate.setAttribute("aria-hidden", "true");
  duplicate.classList.add("ri-exit");
  for (const e of [duplicate, ...duplicate.querySelectorAll("[id]")]) e.removeAttribute("id");
  for (const e of duplicate.querySelectorAll("[data-do],[data-act]")) {
    e.removeAttribute("data-do");
    e.removeAttribute("data-act");
  }
  for (const e of duplicate.querySelectorAll("input[type=password]")) {
    e.value = "";
    e.removeAttribute("value");
  }
  for (const e of duplicate.querySelectorAll("[name]")) e.removeAttribute("name");
  const shade = document.createElement("div");
  shade.className = "ri-dim-exit";
  shade.ariaHidden = "true";
  document.body.append(shade);
  motionRun(shade, [{ opacity: 1 }, { opacity: 0 }], 105, () => shade.remove());
  Object.assign(duplicate.style, {
    position: "fixed",
    margin: 0,
    top: r.top + "px",
    left: r.left + "px",
    width: r.width + "px",
    height: r.height + "px",
    zIndex: "400",
    pointerEvents: "none",
  });
  document.body.append(duplicate);
  duplicate.querySelectorAll(".dbody,.body,.modalBody,.proof-results").forEach((e, i) => {
    e.scrollTop = scrolls[i] || 0;
  });
  motionRun(duplicate, [...riOpening.popup].reverse(), 105, () => duplicate.remove());
}
// 桌面导航的收放是用户的全局偏好，移动端抽屉与该偏好相互独立。
const railMobile = matchMedia("(max-width: 1080px)");
let railTimer;
function railMove() {
  if (riReduce.matches || document.hidden) return;
  clearTimeout(railTimer);
  document.body.classList.add("ri-rail-motion");
  // 仅清除过渡标记，侧栏从点击当帧开始动作。
  railTimer = setTimeout(() => document.body.classList.remove("ri-rail-motion"), 242);
}
function restoreRail() {
  try {
    document.body.classList.toggle("ri-folded", localStorage.getItem("ri.nav.fold") === "yes");
  } catch {}
}
function labelRail() {
  const btn = document.querySelector(".ri-rail-toggle");
  if (!btn) return;
  const expanded = !document.body.classList.contains("ri-folded");
  btn.setAttribute("aria-expanded", String(expanded));
  btn.setAttribute("aria-controls", "rail");
  btn.title = expanded ? "收起侧栏" : "展开侧栏";
  btn.setAttribute("aria-label", btn.title);
}
function toggleRail() {
  if (railMobile.matches) return;
  railMove();
  const on = document.body.classList.toggle("ri-folded");
  labelRail();
  try {
    localStorage.setItem("ri.nav.fold", on ? "yes" : "no");
  } catch {}
}
// 使用浏览器原生 details 跟踪展开状态，在不支持尺寸插值的内核中也平滑开合。
document.addEventListener("click", (e) => {
  const summary = e.target.closest("summary");
  if (
    !summary ||
    e.defaultPrevented ||
    e.target.closest("a,button,input,select,textarea") ||
    riReduce.matches
  )
    return;
  const d = summary.parentElement;
  if (!d || d.localName !== "details" || e.ctrlKey || e.metaKey) return;
  e.preventDefault();
  const before = d.getBoundingClientRect().height;
  const on = !d.open || d.dataset.collapse === "true";
  motionStop(d);
  d.style.overflow = "clip";
  d.open = true;
  d.dataset.collapse = on ? "false" : "true";
  const br = window.getComputedStyle(d);
  const dx = ["paddingTop", "paddingBottom", "borderTopWidth", "borderBottomWidth"]
    .map((k) => parseFloat(br[k]) || 0)
    .reduce((a, v) => a + v, 0);
  const after = on ? d.getBoundingClientRect().height : summary.getBoundingClientRect().height + dx;
  motionRun(d, [{ height: before + "px" }, { height: after + "px" }], on ? 165 : 125, () => {
    if (!on) d.open = false;
    d.style.removeProperty("overflow");
    delete d.dataset.collapse;
  });
});
if (document.body?.classList.contains("analysis-app")) {
  const root = document.getElementById("main");
  const regions = [
    "work",
    "inspect",
    "results",
    "review",
    "case",
    "snapshot",
    "policy",
    "compare",
    "overview",
  ];
  let frame = 0;
  const touched = new Set();
  const observer = new MutationObserver((records) => {
    for (const r of records) {
      const t = r.target;
      if (t !== root && !regions.includes(t.id)) continue;
      if (t.contains(document.activeElement) && document.activeElement?.matches("input,textarea,select"))
        continue;
      if (r.addedNodes.length) touched.add(t);
    }
    if (!frame && touched.size)
      frame = requestAnimationFrame(() => {
        frame = 0;
        const arr = [...touched].filter((t) => t.isConnected);
        touched.clear();
        for (const el of arr)
          if (!arr.some((outer) => el !== outer && outer.contains(el)))
            motionIn(el, el === root ? "page" : "flow");
      });
  });
  if (root) observer.observe(root, { childList: true, subtree: true });
}

/* 工作台共用选择器。保留页面的真实字段作唯一数据源，菜单浮在滚动容器和弹窗之上。 */
const riPickers = (() => {
  const fields = new WeakMap(), byButton = new WeakMap();
  const selector = 'select:not([multiple]),input[type="date"]';
  let active = null, uid = 0, frame = 0;

  function node(tag, cls, text) {
    const el = document.createElement(tag);
    el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }
  function symbol(path) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox","0 0 20 20");
    svg.setAttribute("aria-hidden","true");
    const p = document.createElementNS(svg.namespaceURI, "path");
    p.setAttribute("d",path);
    svg.append(p);
    return svg;
  }
  function labelFor(el) {
    const caption = el.closest("label")?.querySelector(":scope > span")?.firstChild?.textContent;
    return el.getAttribute("aria-label") || caption?.trim() || el.title || "选择";
  }
  function sync(field) {
    const item = fields.get(field);
    if (!item) return;
    const {button, caption, date} = item;
    const label = labelFor(field);
    const value = date ? field.value : field.selectedOptions[0]?.label;
    const name = value || (date ? (field.placeholder || "选择日期") : "请选择");
    if (caption.textContent !== name) caption.textContent = name;
    button.title = label === name ? name : label + " · " + name;
    button.setAttribute("aria-label",label);
    const locked = field.matches(":disabled") || (date && field.readOnly);
    if (button.disabled !== locked) button.disabled = locked;
    button.hidden = field.hidden;
    button.classList.toggle("ri-empty", !value);
    const filter = field.matches("[data-pol-filter],[data-filter],[data-ti],.mx-filters select,.tr-filters select,#project-filter,#th-level");
    button.classList.toggle("ri-filtered", filter && field.selectedIndex > 0 || date && !!value && !!field.closest(".tr-dates"));
    if (active?.field === field && (locked || field.hidden)) close();
  }
  function enhance(field) {
    if (!field.isConnected || field.closest(".ri-exit") || field.size > 1 && field.tagName === "SELECT") return;
    if (fields.has(field)) return sync(field);
    const date = field.tagName === "INPUT";
    const button = node("button",date ? "ri-choice ri-date" : "ri-choice");
    const caption = node("span","ri-current");
    button.type = "button";
    button.dataset.choice = field.id || field.dataset.ti || "";
    caption.id = "ri-choice-" + ++uid;
    button.setAttribute("aria-describedby",caption.id);
    button.setAttribute("aria-haspopup",date ? "dialog" : "listbox");
    button.setAttribute("aria-expanded","false");
    if (!date) button.setAttribute("role","combobox");
    button.append(caption, symbol(date
      ? "M5 4.5h10q2 0 2 2V15q0 2-2 2H5q-2 0-2-2V6.5q0-2 2-2ZM6.6 2.5v4m6.8-4v4M3 8.5h14"
      : "m5.5 8 4.5 4.5L14.5 8"));
    if (field.classList.contains("project-control")) button.classList.add("project-control");
    const item = {field, button, caption, date};
    fields.set(field,item);
    byButton.set(button,item);
    field.before(button);
    field.setAttribute("data-ri-source","");
    field.setAttribute("aria-hidden","true");
    field.tabIndex = -1;
    // 原有的清空筛选、版本补填、字段联动会直接写 value，且不会触发 change。
    // 只在当前控件的实例上同步，保留原生值校验和事件时序。
    for (const key of date ? ["value"] : ["value","selectedIndex"]) {
      const prop = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field),key);
      if (!prop?.set || Object.hasOwn(field,key)) continue;
      Object.defineProperty(field,key,{
        configurable:true,enumerable:prop.enumerable,get:prop.get,
        set(v) { prop.set.call(this,v); sync(this); }
      });
    }
    field.addEventListener("input",()=>sync(field));
    field.addEventListener("change",()=>sync(field));
    button.addEventListener("click",e=>{
      e.preventDefault();
      if (active?.button === button) close(true);
      else show(item);
    });
    sync(field);
    if (document.activeElement === field) button.focus({preventScroll:true});
  }
  function scan(root) {
    if (root.nodeType !== Node.ELEMENT_NODE || root.closest(".ri-exit,.ri-picker")) return;
    if (root.matches(selector)) enhance(root);
    if (root.childElementCount) root.querySelectorAll(selector).forEach(enhance);
  }
  const observer = new MutationObserver(records=>{
    const updates = new Set();
    for (const r of records) {
      if (r.target.nodeType === 1) {
        const field = r.target.closest(selector);
        if (field) updates.add(field);
        if (r.target.matches("fieldset") && r.type === "attributes") scan(r.target);
      }
      for (const el of r.addedNodes) scan(el);
    }
    for (const field of updates) {
      if (!field.isConnected) continue;
      if (active?.field === field) close();
      enhance(field);
    }
    if (active && (!active.button.isConnected || !active.field.isConnected || !active.panel.isConnected))
      close();
  });
  observer.observe(document.body,{childList:true,subtree:true,attributes:true,
    attributeFilter:["selected","disabled","readonly","hidden","label","min","max","value"]});
  scan(document.body);
  document.addEventListener("reset",e=>queueMicrotask(()=>e.target.querySelectorAll(selector).forEach(sync)));

  function close(restore = false) {
    const entry = active;
    if (!entry) return;
    active = null;
    const {panel,button} = entry;
    motionStop(panel);
    button.removeAttribute("aria-controls");
    button.removeAttribute("aria-activedescendant");
    button.setAttribute("aria-expanded","false");
    panel.remove();
    if (restore && button.isConnected && !button.disabled) button.focus({preventScroll:true});
  }
  function commit(value) {
    const {field,date} = active;
    const key = date ? "value" : "selectedIndex";
    const changed = field[key] !== value;
    close(true);
    if (!changed || !field.isConnected || field.matches(":disabled")) return;
    field[key] = value;
    field.dispatchEvent(new Event("input",{bubbles:true}));
    field.dispatchEvent(new Event("change",{bubbles:true}));
    sync(field);
  }
  function position() {
    frame = 0;
    if (!active) return;
    const {button,panel,date} = active;
    const r = button.getBoundingClientRect();
    const view = window.visualViewport;
    const x = view?.offsetLeft || 0, y = view?.offsetTop || 0;
    const w = Math.min(document.documentElement.clientWidth,view?.width || innerWidth);
    const h = view?.height || innerHeight, margin = 9, gap = 5;
    if (!r.width || !r.height || r.bottom < y || r.top > y+h || r.right < x || r.left > x+w) return close();
    const below = y+h-r.bottom-gap-margin, above = r.top-y-gap-margin;
    const width = Math.min(w-margin*2,Math.max(date?306:176,r.width));
    const cap = Math.min(w-margin*2,Math.max(width,date?306:button.dataset.choice==="pm-switch"?660:420));
    Object.assign(panel.style,{minWidth:width+"px",maxWidth:cap+"px",maxHeight:Math.min(h-margin*2, date?426:366)+"px"});
    const natural = panel.offsetHeight;
    const up = below < natural && above > below;
    const room = Math.max(above,below);
    const overlay = room < Math.min(natural, date ? 310 : 145);
    if (!overlay) panel.style.maxHeight = Math.min(up?above:below,natural)+"px";
    const top = overlay ? y+(h-panel.offsetHeight)/2 : up ? r.top-panel.offsetHeight-gap : r.bottom+gap;
    panel.style.top = Math.round(top)+"px";
    panel.style.left = Math.round(Math.max(x+margin,Math.min(x+w-margin-panel.offsetWidth,r.left)))+"px";
    panel.dataset.above = String(up);
  }
  function align() {
    if (active && !frame) frame = requestAnimationFrame(position);
  }
  function show(item, initial = "") {
    close();
    sync(item.field);
    if (item.button.disabled) return;
    const {field,button,date} = item;
    const panel = node("div","ri-picker "+(date?"ri-calendar":"ri-menu-list"));
    panel.id = "ri-picker-" + ++uid;
    const ctx = active = {...item,panel};
    button.setAttribute("aria-expanded","true");
    if (date) calendar(ctx);
    else choices(ctx,initial);
    if (typeof panel.showPopover === "function") panel.setAttribute("popover","manual");
    const modal = field.closest("dialog[open]");
    (modal || document.body).append(panel);
    if (panel.showPopover) {
      try { panel.showPopover(); } catch { panel.removeAttribute("popover"); }
    }
    position();
    if (ctx !== active) return;
    // 搜索时保持输入框的位置。尤其是向上展开的菜单，不能跟着结果数上下跳动。
    if (ctx.search) {
      panel.style.width = panel.offsetWidth+"px";
      panel.style.height = panel.offsetHeight+"px";
    }
    ctx.focus?.();
    const dy = panel.dataset.above==="true" ? 3 : -3;
    motionRun(panel,[{opacity:.2,transform:"translateY("+dy+"px)"},{opacity:1,transform:"none"}],125);
  }
  const normal = s=>String(s).normalize("NFKC").toLocaleLowerCase().replace(/\s+/g,"");
  function choices(ctx,initial) {
    const {panel,button,field} = ctx;
    const options = Array.from(field.options);
    const search = options.length >= 8 || (options.length >= 5 && options.some(o=>o.label.length>22));
    const list = node("div","ri-options");
    list.id = panel.id+"-list";
    list.setAttribute("role","listbox");
    list.setAttribute("aria-label",labelFor(field));
    button.setAttribute("aria-controls",list.id);
    let input = null;
    if (search) {
      const bar = node("div","ri-option-search");
      input = node("input","ri-option-query");
      input.type="text";
      input.autocomplete="off";
      ctx.search=input;
      input.placeholder=field.id==="pm-switch" ? "搜索日期、外规或制度名称" : "搜索选项";
      input.setAttribute("aria-label","搜索"+labelFor(field));
      input.setAttribute("role","combobox");
      input.setAttribute("aria-expanded","true");
      input.setAttribute("aria-controls",list.id);
      input.setAttribute("aria-autocomplete","list");
      input.value=initial;
      bar.append(symbol("M14.5 8.5a6 6 0 1 1-12 0 6 6 0 1 1 12 0ZM13 13l4.5 4.5"),input);
      panel.append(bar);
      input.oninput = e=>{if (!e.isComposing) draw(true);};
      input.oncompositionend = ()=>draw(true);
    }
    panel.append(list);
    const empty = node("div","ri-choice-none","没有匹配的选项");
    empty.setAttribute("role","status");
    panel.append(empty);
    let available = [], cursor = -1, current = null;
    const disabled = opt=>opt.disabled || opt.parentElement.disabled;
    function point(i,reveal=true) {
      if (current) current.classList.remove("ri-point");
      cursor = i;
      current = available[cursor] || null;
      for (const control of [button,input]) {
        if (!control) continue;
        if (current) control.setAttribute("aria-activedescendant",current.id);
        else control.removeAttribute("aria-activedescendant");
      }
      if (!current) return;
      current.classList.add("ri-point");
      if (!reveal) return;
      const r = current.getBoundingClientRect(), clip = list.getBoundingClientRect();
      if (r.top < clip.top+4) list.scrollTop += r.top-clip.top-4;
      else if (r.bottom > clip.bottom-4) list.scrollTop += r.bottom-clip.bottom+4;
    }
    function draw(typed=false) {
      const frag=document.createDocumentFragment();
      const query=normal(input?.value || "");
      available=[];
      let group=null, selected=-1;
      for (const opt of options) {
        const parent=opt.parentElement;
        const section=parent.tagName==="OPTGROUP"?parent:null;
        if (opt.hidden || section?.hidden || query && !normal(opt.label+" "+(section?.label||"")).includes(query)) continue;
        if (section && group!==section) frag.append(node("div","ri-choice-group",section.label));
        group=section;
        const row=node("div","ri-option");
        row.setAttribute("role","option");
        row.setAttribute("aria-selected",String(opt.selected));
        row.id=list.id+"-"+opt.index;
        row.dataset.index=String(opt.index);
        const label=node("span","",opt.label);
        const heading=opt.dataset.heading;
        if (heading && opt.label.startsWith(heading+" · ")) {
          label.className="ri-option-lines";
          label.replaceChildren(node("strong","",heading),node("small","",opt.label.slice(heading.length+3)));
          row.setAttribute("aria-label",opt.label);
        }
        row.append(label,symbol("m4.5 10.5 3.5 3.3 7.5-8"));
        if (disabled(opt)) row.setAttribute("aria-disabled","true");
        else {
          if (opt.selected) selected=available.length;
          available.push(row);
        }
        frag.append(row);
      }
      list.replaceChildren(frag);
      list.scrollTop=0;
      empty.hidden=!!list.childElementCount;
      list.hidden=!empty.hidden;
      if (typed) position();
      point(selected>=0 && !query ? selected : 0);
    }
    function choose(row) {
      if (!row) return;
      const opt = options[Number(row.dataset.index)];
      if (opt && !disabled(opt) && opt.closest("select")===field) commit(opt.index);
    }
    list.onpointermove = e=>{
      if (e.pointerType==="touch") return;
      const row=e.target.closest(".ri-option");
      const i=available.indexOf(row);
      if (i>=0 && i!==cursor) point(i,false);
    };
    list.onmousedown=e=>{if (e.target.closest(".ri-option")) e.preventDefault();};
    list.onclick=e=>choose(e.target.closest(".ri-option"));
    draw();
    ctx.focus=()=>{
      const focusInput=input && (initial || !matchMedia("(pointer: coarse)").matches);
      (focusInput ? input : button).focus({preventScroll:true});
      point(cursor);
    };
    let prefix="",last=0;
    ctx.key=e=>{
      const n=available.length;
      if (e.key==="Enter" || (e.key===" " && e.target!==input)) choose(current);
      else if (e.key==="ArrowDown" || e.key==="ArrowUp") {
        if (n) point((cursor+(e.key==="ArrowDown"?1:-1)+n)%n);
      } else if (e.key==="Home" && (!input || !input.value)) point(0);
      else if (e.key==="End" && (!input || !input.value)) point(n-1);
      else if (e.key==="PageUp" || e.key==="PageDown") point(Math.max(0,Math.min(n-1,cursor+(e.key==="PageUp"?-6:6))));
      else if (e.key.length===1 && !e.metaKey && !e.ctrlKey && !e.altKey && e.target!==input) {
        if (input) {
          input.focus({preventScroll:true});
          input.value+=e.key;
          draw(true);
        } else {
          const now=performance.now();
          prefix=(now-last<650?prefix:"")+normal(e.key);
          last=now;
          const i=available.findIndex(o=>normal(o.textContent).includes(prefix));
          if (i>=0) point(i);
        }
      } else return false;
      return true;
    };
  }

  // 与下拉菜单共用弹出层和关闭规则。日历只写回 ISO 日期，不做时区换算。
  function calendar(ctx) {
    const {panel,button,field} = ctx;
    const pad=n=>String(n).padStart(2,"0");
    const dayKey=(y,m,d)=>String(y).padStart(4,"0")+"-"+pad(m)+"-"+pad(d);
    const key=d=>dayKey(d.getFullYear(),d.getMonth()+1,d.getDate());
    const parse=s=>new Date(s+"T12:00:00");
    const today=key(new Date());
    const min=field.min || "0001-01-01", max=field.max || "9999-12-31";
    const clamp=s=>s>max ? max : s<min ? min : s;
    let cursor=clamp(field.value || today);
    const label=labelFor(field);
    panel.setAttribute("role","dialog");
    panel.setAttribute("aria-label",label);
    button.setAttribute("aria-controls",panel.id);
    function action(caption,fn,cls="") {
      const b=node("button",cls,caption);
      b.type="button";
      b.onclick=fn;
      return b;
    }
    function moveDate(s,n,months=false) {
      const date=parse(s), d=date.getDate();
      if (months) {
        date.setDate(1);
        date.setMonth(date.getMonth()+n);
        const end=new Date(date);
        end.setMonth(date.getMonth()+1,0);
        date.setDate(Math.min(d,end.getDate()));
      } else date.setDate(d+n);
      if (date.getFullYear()<1) return min;
      if (date.getFullYear()>9999) return max;
      return clamp(key(date));
    }
    const entry=node("div","ri-date-entry"), input=node("input","ri-date-text");
    input.type="text";
    input.inputMode="numeric";
    input.autocomplete="off";
    input.value=field.value;
    input.placeholder="年-月-日";
    input.setAttribute("aria-label","输入"+label);
    const notice=node("div","ri-date-warning");
    notice.setAttribute("role","status");
    function typed() {
      const text=input.value.trim();
      if (!text && !field.required) return commit("");
      const parts=text.match(/^(\d{4})(?:[-/.年](\d{1,2})[-/.月](\d{1,2})日?|(\d{2})(\d{2}))$/);
      const iso=parts && dayKey(+parts[1],+(parts[2]||parts[4]),+(parts[3]||parts[5]));
      notice.textContent=!iso || key(parse(iso))!==iso ? "请按年、月、日输入有效日期" :
        iso<min? "日期不能早于 "+min : iso>max ? "日期不能晚于 "+max : "";
      if (!notice.textContent) return commit(iso);
      input.setAttribute("aria-invalid","true");
      input.focus({preventScroll:true});
      position();
    }
    input.oninput=()=>{input.removeAttribute("aria-invalid");notice.textContent="";};
    entry.append(input,action("确定",typed,"ri-calendar-action"));
    const head=node("div","ri-calendar-head"),title=node("b","");
    title.setAttribute("aria-live","polite");
    const arrows=[];
    function arrow(n,name) {
      const b=action("",()=>jump(moveDate(cursor,n,true),false),"ri-calendar-arrow");
      b.append(symbol((n<0 ? "M12.5 5.5 8 10l4.5 4.5" : "M7.5 5.5 12 10l-4.5 4.5")+
        (Math.abs(n)===12?(n<0?"M8.5 5.5 4 10l4.5 4.5":"M11.5 5.5 16 10l-4.5 4.5"):"")));
      b.title=name;
      b.setAttribute("aria-label",name);
      arrows.push([b,n]);
      return b;
    }
    head.append(arrow(-12,"上一年"),arrow(-1,"上个月"),title,arrow(1,"下个月"),arrow(12,"下一年"));
    const week=node("div","ri-calendar-week");
    week.setAttribute("aria-hidden","true");
    for (const ch of "一二三四五六日") week.append(node("span","",ch));
    const days=node("div","ri-calendar-days");
    days.setAttribute("role","group");
    const foot=node("div","ri-calendar-foot");
    const now=action("今天",()=>commit(today),"ri-calendar-action");
    now.disabled=clamp(today)!==today;
    const clear=action("清空",()=>commit(""),"ri-calendar-action");
    clear.disabled=!field.value || field.required;
    foot.append(clear,now);
    panel.append(entry,notice,head,week,days,foot);
    const focusDay=()=>days.querySelector('[tabindex="0"]')?.focus({preventScroll:true});
    function jump(iso,focus=true) {
      cursor=iso;
      const date=parse(cursor);
      const year=date.getFullYear(), month=date.getMonth()+1;
      date.setDate(1);
      const offset=(date.getDay()+6)%7;
      title.textContent=year+" 年 "+month+" 月";
      days.setAttribute("aria-label",title.textContent);
      for (const [b,n] of arrows)
        b.disabled=moveDate(cursor,n,true).slice(0,7)===cursor.slice(0,7);
      const fragment=document.createDocumentFragment();
      date.setDate(1-offset);
      for (let i=0;i<42;i++,date.setDate(date.getDate()+1)) {
        const s=key(date), d=action(date.getDate(),()=>commit(s),"ri-calendar-day");
        d.disabled=clamp(s)!==s || date.getFullYear()<1 || date.getFullYear()>9999;
        d.tabIndex=s===cursor?0:-1;
        d.setAttribute("aria-label",s);
        d.setAttribute("aria-pressed",String(s===field.value));
        if (s===today) d.setAttribute("aria-current","date");
        if (date.getMonth()+1!==month) d.classList.add("ri-adjacent");
        fragment.append(d);
      }
      days.replaceChildren(fragment);
      if (focus) focusDay();
    }
    jump(cursor,false);
    ctx.focus=focusDay;
    ctx.key=e=>{
      if (e.target===input && e.key==="Enter") typed();
      else if (e.target===input && e.key==="ArrowDown") focusDay();
      else if (e.target===input) return false;
      else if (/^[0-9]$/.test(e.key) && !e.ctrlKey && !e.altKey && !e.metaKey) {
        input.focus({preventScroll:true});input.value=e.key;
      } else if (e.key==="PageUp" || e.key==="PageDown")
        jump(moveDate(cursor,(e.shiftKey?12:1)*(e.key==="PageUp"?-1:1),true));
      else if (days.contains(e.target)) {
        const weekday=(parse(cursor).getDay()+6)%7;
        const steps={ArrowUp:-7,ArrowDown:7,ArrowLeft:-1,ArrowRight:1,Home:-weekday,End:6-weekday};
        if (!Object.hasOwn(steps,e.key)) return false;
        jump(moveDate(cursor,steps[e.key]));
      } else return false;
      return true;
    };
  }
  function outside(e) {
    if (active && !active.panel.contains(e.target) && !active.button.contains(e.target))
      close();
  }
  document.addEventListener("pointerdown",outside,true);
  document.addEventListener("focusin",outside,true);
  document.addEventListener("keydown",e=>{
    if (e.isComposing || e.keyCode === 229) return;
    if (active) {
      if (e.key==="Tab") {
        if (active.date) {
          const items=Array.from(active.panel.querySelectorAll("button:not(:disabled):not([tabindex='-1']),input"));
          if (e.target!==(e.shiftKey?items[0]:items.at(-1))) return;
        }
        close(true);
        return;
      }
      if (e.key==="Escape" || (e.altKey && e.key==="ArrowUp")) close(true);
      else if (!active.key(e)) return;
    } else {
      const item=byButton.get(e.target);
      if (!item || item.button.disabled) return;
      const type=e.key.length===1 && e.key!==" " && !e.ctrlKey && !e.altKey && !e.metaKey;
      if (!["ArrowDown","ArrowUp","Enter"," "].includes(e.key) && !type) return;
      show(item,type?e.key:"");
      if (type && active && document.activeElement===item.button) active.key(e);
    }
    e.preventDefault();
    e.stopPropagation();
  },true);
  document.addEventListener("scroll",e=>{
    if (active && e.target instanceof Node && !active.panel.contains(e.target)) align();
  },true);
  window.addEventListener("resize",align);
  window.visualViewport?.addEventListener("resize",align);
  window.visualViewport?.addEventListener("scroll",align);
  window.addEventListener("blur",()=>close());
  window.addEventListener("hashchange",()=>close());
  return { close };
})();

/* 仅给无文字的常用操作提供提示。提示不拦截指针，也不进入键盘顺序。 */
(() => {
  let source, tip, timer, title;
  function hide() {
    clearTimeout(timer);
    tip?.remove();
    if (source && title && !source.title) source.title = title;
    source=tip=title=null;
  }
  function hint(e) {
    if (e.pointerType === "touch" || !e.target.closest) return;
    const target=e.target.closest("#rail .navitem,#rail .railend button,#mast .ib,.compose-actions .ib,.ri-choice");
    if (source && source===target) return;
    hide();
    if (!target || target.disabled || document.querySelector("dialog[open]")) return;
    const rail=target.closest("#rail");
    if (rail && (railMobile.matches || !document.body.classList.contains("ri-folded"))) return;
    const caption=target.querySelector(".ri-current");
    if (caption && (target.getAttribute("aria-expanded")==="true" || caption.scrollWidth<=caption.clientWidth+1)) return;
    const label=caption?.textContent || target.getAttribute("aria-label") || target.title;
    if (!label) return;
    source=target;
    title=target.title;
    target.removeAttribute("title");
    timer=setTimeout(()=>{
      if (source!==target || !target.isConnected || !target.getClientRects().length) return hide();
      tip=document.createElement("div");
      tip.className="ri-tip";
      tip.ariaHidden="true";
      tip.textContent=label;
      document.body.append(tip);
      const r=target.getBoundingClientRect();
      const x=rail?r.right+13:(r.left+r.right-tip.offsetWidth)/2;
      const y=rail?(r.top+r.bottom-tip.offsetHeight)/2:r.bottom+7;
      tip.style.left=Math.max(8,Math.min(x,document.documentElement.clientWidth-tip.offsetWidth-8))+"px";
      tip.style.top=Math.max(5,y+tip.offsetHeight>innerHeight-6?r.top-tip.offsetHeight-7:y)+"px";
      motionRun(tip,riOpening.fade,105);
    },e.type==="focusin"?80:300);
  }
  document.addEventListener("pointerover",hint);
  document.addEventListener("focusin",e=>{if (e.target.matches(":focus-visible")) hint(e);});
  for (const name of ["pointerout","focusout"])
    document.addEventListener(name,e=>{if (source && (!(e.relatedTarget instanceof Node) || !source.contains(e.relatedTarget))) hide();});
  for (const name of ["pointerdown","scroll","keydown"]) document.addEventListener(name,hide,true);
  for (const name of ["blur","resize","hashchange"]) window.addEventListener(name,hide);
})();
