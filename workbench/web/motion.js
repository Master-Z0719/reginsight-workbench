"use strict";
/* 单一过渡节奏。业务数据即时生效，动画只改变呈现，取消时不执行过时的回调。 */
const riReduce = matchMedia("(prefers-reduced-motion: reduce)");
const riEase = "cubic-bezier(.22,.72,.25,1)";
const riShift = new WeakMap();
const riOpening = {
  page: [
    { opacity: 0.15, transform: "translateY(5px)" },
    { opacity: 1, transform: "none" },
  ],
  flow: [
    { opacity: 0.35, transform: "translateY(3px)" },
    { opacity: 1, transform: "none" },
  ],
  drawer: [
    { opacity: 0, transform: "translateX(14px)" },
    { opacity: 1, transform: "none" },
  ],
  popup: [
    { opacity: 0, transform: "translateY(-4px) scale(.992)" },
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
  motionRun(el, riOpening[kind] || riOpening.flow, kind === "page" ? 200 : 170);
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
  motionRun(el, on ? frames : [...frames].reverse(), on ? (kind === "drawer" ? 220 : 190) : 160, finish);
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
  motionRun(shade, [{ opacity: 1 }, { opacity: 0 }], 155, () => shade.remove());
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
  motionRun(duplicate, [...riOpening.popup].reverse(), 150, () => duplicate.remove());
}
// 切换窗口宽度时直接采用适配布局。只有用户导航和按键收放才驱动面板动画。
const railMobile = matchMedia("(max-width: 1080px)");
let railTimer,
  railReady = false;
function railMove() {
  if (riReduce.matches || document.hidden) return;
  clearTimeout(railTimer);
  document.body.classList.add("ri-rail-motion");
  // 仅清除过渡标记，侧栏从点击当帧开始动作。
  railTimer = setTimeout(() => document.body.classList.remove("ri-rail-motion"), 242);
}
function restoreRail(mini = false) {
  let folded = mini;
  try {
    const choice = localStorage.getItem("ri.nav.fold");
    folded = choice ? choice === "yes" : mini;
  } catch {}
  if (railReady && !railMobile.matches && folded !== document.body.classList.contains("ri-folded"))
    railMove();
  document.body.classList.toggle("ri-folded", folded);
  railReady = true;
}
function toggleRail() {
  railMove();
  const on = document.body.classList.toggle("ri-folded");
  const t = document.querySelector(".ri-rail-toggle");
  t?.setAttribute("aria-expanded", String(!on));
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
  motionRun(d, [{ height: before + "px" }, { height: after + "px" }], on ? 205 : 175, () => {
    if (!on) d.open = false;
    d.style.removeProperty("overflow");
    delete d.dataset.collapse;
  });
});
document.addEventListener(
  "click",
  (e) => {
    const b = e.target.closest("button:not(:disabled),.navitem,[role='button']");
    if (!b || riReduce.matches || !b.animate || b.closest("#ri-pdf-high")) return;
    if (e.detail === 0 || b.matches(".ib,.btn,.square,.navitem,.ri-tab,.ri-item")) {
      b.animate([{ scale: ".988" }, { scale: "1" }], { duration: 155, easing: riEase });
    }
  },
  true,
);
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
