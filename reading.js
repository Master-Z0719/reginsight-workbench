"use strict";
// 文件被服务接收后，由服务独立执行。轮询只读进度，离开或关闭网页不会取消工作。
let readingTarget = "",
  readingInfo = null,
  readingItem = "",
  readingPending = null,
  readingTab = "themes",
  readingTabChosen = false,
  readFilter = { q: "", org: "", year: "", effect: "", state: "", order: "new" },
  readUpload = 0,
  readFetch = 0,
  readPollBusy = false,
  readPolling = null,
  readNoticeTimer,
  readListPage = 1,
  readLinkFailure = 0;
const readActive = (r) => ["queued", "running", "stopping"].includes(r?.state);
const auditRunning = (r) => r?.autoAudit?.state === "running";
const readBusy = (r) => readActive(r) || auditRunning(r) || r?.themeJob?.state === "running";
function readIncomplete(r) {
  const count = r?.autoAudit?.incompleteParts ?? r?.incompleteParts;
  return count > 0 ? `有 ${count} 段未形成可靠结论，已保留原文。` : "";
}
const readRetry = (r) => ["failed", "partial", "cancelled", "interrupted"].includes(r?.state);
// 自动补读仍是原任务的一部分。退出运行态后不再显示上轮计数。
const readAuto = (r) => r?.state === "running" && r.autoRound > 0;
const readAutoText = (r) => `第 ${r.autoRound} 轮${r.rejected ? " · 剩 " + r.rejected + " 段" : ""}`;
const readTitles = {
  queued: "排队中",
  running: "解读中",
  stopping: "正在停止",
  done: "已解读",
  partial: "部分已解读",
  failed: "解读失败",
  interrupted: "已中断",
  cancelled: "已停止",
  legacy: "重点速读",
  idle: "待解读",
};
const readOld = (d) =>
  state.questions.some(
    (q) =>
      q.module === "external" &&
      q.mode === "ai" &&
      q.ids?.length === 1 &&
      q.ids[0] === d.id &&
      q.question.startsWith("外规五维速读｜"),
  );
function readState(d) {
  return d.reading?.state || (readOld(d) ? "legacy" : "idle");
}
function readReady(d) {
  return !!(d.reading?.preview || d.reading?.record || d.reading?.completed || readOld(d));
}
function readStatus(d) {
  const k = readState(d),
    r = d.reading || {};
  if (auditRunning(r)) return '<span class="read-status running">整理原文依据中</span>';
  if (r.themeJob?.state === "running") return '<span class="read-status running">AI 归纳中</span>';
  if (readThemesPending(d)) return '<span class="read-status partial">AI 归纳未完成</span>';
  const title = readAuto(r) ? "自动补读中" : readTitles[k];
  const show = readAuto(r) ? readAutoText(r) :
    k === "running"
      ? r.completed
        ? `已处理 ${r.completed} / ${r.count} 段`
        : r.preview
          ? "正在提取条款依据"
          : "正在识别文件"
      : k === "queued"
        ? "等待前一份完成"
        : k === "partial"
          ? `${r.rejected} 段未能解读`
          : "";
  return `<span class="read-status ${k}">${esc(title)}</span>${show ? `<small>${esc(show)}</small>` : ""}`;
}
function readDisclosure() {
  return state.model.configured
    ? `<span>导入后仅将所选外规和提炼结果发给 <b>${esc(state.model.model)}</b> 提取原文依据、自动核对并补充遗漏，生成条款目录和五维解读。自动补读、核对和归纳会产生额外请求，调用可能计费。</span>`
    : `<span>尚未配置模型。选择文件后按提示配置，或${button("model", "先设置模型", "", "link rd-min")}。</span>`;
}
function pickReading() {
  const picker = $("rd-picker");
  picker.value = "";
  picker.onchange = () => chooseReading(picker.files);
  picker.click();
}
function chooseReading(files) {
  const selected = Array.from(files);
  if (!selected.length) return;
  if (selected.length > 12 || selected.reduce((n, f) => n + f.size, 0) > 8 * 1024 * 1024)
    return toast("一次最多导入 12 份文件，合计 8 MB。", true);
  if (selected.some((f) => !/\.(txt|md|pdf|docx)$/i.test(f.name)))
    return toast("支持文字版 PDF、DOCX、TXT 和 MD 文件。", true);
  startReading({ selected });
}
function startReading(request) {
  if (!state.model.configured) {
    readingPending = request;
    modelDialog();
    return;
  }
  submitReading(request).catch(errorMessage);
}
async function submitReading(request) {
  const model = state.model,
    count = request.pack?.length || request.selected?.length || request.ids?.length || 1;
  readUpload += count;
  paintReading();
  try {
    const data = { consent: true, generation: model.generation, synthesis: true, autoAudit: true };
    if (request.pack) data.pack = request.pack;
    else if (request.id || request.ids) {
      data.ids = request.ids || [request.id];
      data.retry = true;
    } else if (request.text) data.files = [{ text: request.text }];
    else
      data.files = await Promise.all(
        request.selected.map(async (f) => ({ filename: f.name, file: await encodeFile(f) })),
      );
    const result = await api("interpret", data);
    if (current === "external" && !readingTarget && (data.files || data.pack)) {
      libReset();
    }
    await refresh();
    paintReading(true);
    readNotices();
    if (request.ids) {
      libPicked.clear();
      paintReading();
    }
    if (readingTarget && result.ids.includes(readingTarget)) await getReading(readingTarget);
    toast(
      result.queued.length
        ? `已接收 ${result.queued.length} 份外规。请保持标签页打开，完成后会通知你。${result.existing.length ? "重复文件已跳过。" : ""}`
        : "已在清单中，未重复调用模型。",
    );
    scheduleRead(900);
  } catch (e) {
    if (/模型设置已更换|请先配置或确认模型/.test(e.message)) {
      await refresh();
      readingPending = request;
      modelDialog();
      return;
    }
    throw e;
  } finally {
    readUpload -= count;
    paintReading();
  }
}
function showReadPaste(value = "") {
  modal(
    "粘贴外规正文",
    area("rd-raw", "监管文件原文", value, "请粘贴包含文件标题的完整正文", 10, 120000) +
      `<div class="rd-disclose">${readDisclosure()}</div>`,
    button("close", "取消", "", "light") + button("rd-pasted", "导入并解读", "up", "primary"),
    "wide",
  );
}

function readDetailPath(id) {
  if (id !== readingTarget) {
    readerLeave();
    readingInfo = null;
    readingItem = "";
    readingTab = "themes";
    thReset();
    if (readingTarget || id) resetChat();
    if (id) selectIds = new Set([id]);
    readingTarget = id;
    readerEnter(id);
    readingTabChosen = readingTab !== "themes";
  }
}
async function getReading(id, mark = false) {
  const serial = ++readFetch;
  let data;
  try {
    data = await api("reading-detail", { id });
  } catch (e) {
    if ($("rd-detail") && id === readingTarget)
      $("rd-detail").innerHTML = empty(
        "info",
        "暂时无法读取解读",
        e.message,
        button("rd-list", "返回外规清单", "back", "light"),
      );
    return;
  }
  if (serial !== readFetch || readingTarget !== id || !$("rd-detail")) return;
  const first = !readingInfo,
    old = readingInfo?.reading || {};
  readingInfo = data;
  let doc = fileBy(id);
  if (!doc) {
    await refresh();
    doc = fileBy(id);
  }
  if (!doc || readingTarget !== id || !$("rd-detail")) return;
  if (data.reading?.job) doc.reading = data.reading;
  doc.review = data.review;
  if (first && riJump?.id === id) {
    readingTab = "themes";
    readingTabChosen = true;
    const target = riJump.item || (riJump.focus && data.matches?.find(m =>
      riJump.focus === "proof" ? m.status === "待补证" : ["部分覆盖","冲突"].includes(m.status))?.id);
    if (target) {
      readingItem = target;
      thFollow(target);
    }
    riJump = null;
  }
  if (first && !readingTabChosen && !data.themes && readActive(doc.reading) && data.profile.summary)
    readingTab = "quick";
  if (readingTab === "quick" && !data.profile.highlights?.length && !data.profile.summary)
    readingTab = "themes";
  if (!first && !readingTabChosen && old.state !== "done" && data.themes)
    readingTab = "themes";
  paintDetail(first);
  if (mark && doc.reading?.unread) await readAck(id);
}
function readingEntries(full) {
  const data = readingInfo;
  if (!full) return data.profile.highlights || [];
  const parts = new Map(data.parts.map((p) => [p.sid, p]));
  return data.coverage.flatMap((g) => {
    const p = parts.get(g.sid) || {};
    return g.items.map((t) => ({
      ...t,
      sid: g.sid,
      path: p.path,
      chapter: p.chapter,
      loc: p.loc,
      excerpt: p.text,
      scope: g.status,
      reason: g.reason,
      blocked: g.audit?.blocked,
      notes: g.audit?.notes || [],
    }));
  });
}
function rdFields(pairs) {
  return `<dl class="rd-dl">${pairs
    .filter(([, v]) => v)
    .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`)
    .join("")}</dl>`;
}
const readThemesPending = (d) => d.reading?.state === "done" && (
  d.themeTotal > d.themeCount || (!d.themeCount && d.reading.obligations > 0) || ["failed","cancelled","partial"].includes(d.reading.themeJob?.state)
);
const rdNews = () =>
  files("external")
    .filter((d) => d.reading?.unread && !readBusy(d.reading))
    .sort((a, b) => b.reading.updated.localeCompare(a.reading.updated));
const rdQueue = () => files("external").filter((d) => readBusy(d.reading));
const rdNoticeKey = (d) => {
  const r = d.reading;
  return [r.job, r.themeJob?.id, r.autoAudit?.id, r.autoAudit?.state].join(":");
};
const rdSeen = new Set();
function readNotices() {
  if (!$("rd-bell") || !state.files) return;
  const list = rdNews(),
    active = rdQueue(),
    watch = libWatchIds().size,
    count = list.length + watch;
  const bell = $("rd-bell");
  bell.innerHTML = `<button type="button" class="ib rd-bell" data-do="rd-notices" aria-label="解读通知，${list.length} 条未读，${active.length} 份处理中，${watch} 份订阅更新" title="解读通知与生效提醒">${icon("bell", 19)}${count ? `<span>${count}</span>` : active.length ? "<i></i>" : ""}</button>`;
  const next = list.find((d) => !rdSeen.has(rdNoticeKey(d)) && !(readingTarget === d.id && !readingInfo));
  const el = $("rd-popup");
  if (!el) return;
  if (!list.some((d) => d.id === el.dataset.id)) motionShow(el, false, "popup");
  if (!next) return;
  for (const d of list) rdSeen.add(rdNoticeKey(d));
  clearTimeout(readNoticeTimer);
  el.dataset.id = next.id;
  const done = next.reading.state === "done" && !readThemesPending(next);
  const title = done ? (next.themeCount ? "条款目录可查看" : "外规解读已更新") :
    readThemesPending(next) ? "条款目录尚未完整生成" : "外规解读进度更新";
  el.innerHTML = `<span class="rd-bubble">${icon(done ? "tick" : "info", 20)}</span><div><strong>${title}</strong><p>${esc(crop(next.title, 48))}${count > 1 ? ` · 共 ${count} 条未读` : ""}</p>${button(count > 1 ? "rd-notices" : "rd-open", count > 1 ? "查看全部通知" : done || next.themeCount ? "查看解读" : "查看进度", "next", "link rd-min", next.id)}</div>${ib("rd-hide", "收起通知", "close")}`;
  motionShow(el, true, "popup");
  readNoticeTimer = setTimeout(() => motionShow(el, false, "popup"), 8500);
}
function readNoticeText(d) {
  const r = d.reading;
  if (auditRunning(r)) return "正在整理原文依据";
  if (r.themeJob?.state === "running") return "AI 正在生成条款目录";
  if (readThemesPending(d)) return r.themeJob?.message || "条款目录尚未完整生成";
  if (r.state === "done") return readIncomplete(r) || (d.themeCount ? `条款目录共 ${d.themeCount} 条` : "已保留原文依据");
  if (r.state === "partial") return "尚未生成目录，已保留可用的解读内容。";
  return r.message;
}
function readInbox() {
  const notes = [...rdNews(), ...rdQueue()],
    watch = libWatchIds().size;
  const soon = files("external")
    .filter((d) => d.effectStatus === "即将生效")
    .sort((a, b) => a.daysUntil - b.daysUntil);
  const extra =
    (watch
      ? `<div class="rd-inbox"><div><h4>当前订阅有 ${watch} 份更新</h4><small>有新收录、校正或可导入的文件</small></div>${riLink("lib-watch", "查看订阅提醒")}</div>`
      : "") +
    (soon.length
      ? `<h3 class="ri-notice-title">30 天内生效 · ${soon.length} 份</h3>${soon.map((d) => `<div class="rd-inbox"><div><h4>${esc(riFileTitle(d))}</h4><small>${esc(d.effective)} · 还有 ${d.daysUntil} 天${d.status === "待核实" ? " · 版本待核实" : ""}</small></div>${riLink("rd-open", readReady(d) ? "查看解读" : "查看文件", d.id)}</div>`).join("")}`
      : "");
  modal(
    "解读通知",
    (notes.length
      ? notes
          .map(
            (d) =>
              `<div class="rd-inbox"><div>${readStatus(d)}<h4>${esc(d.title)}</h4><small>${esc(readNoticeText(d))} · ${fmt(d.reading.updated)}</small></div><div class="toolbar">${button("rd-open", readReady(d) ? "查看解读" : "查看进度", "", "light", d.id)}${d.reading.unread ? button("rd-ack", "标为已读", "", "link", d.id) : ""}</div></div>`,
          )
          .join("")
      : extra
        ? ""
        : empty("bell", "暂无新通知", "解读完成后这里会提醒你，历史结果保留在外规清单。")) + extra,
    button("rd-list", "前往外规中心", "fileSearch", "light"),
  );
}
async function readAck(id) {
  const r = fileBy(id)?.reading;
  if (r?.unread) {
    await api("read-notice", { id, job: r.job });
    r.unread = false;
    const latest = fileBy(id)?.reading;
    if (latest?.job === r.job) latest.unread = false;
    readNotices();
    paintReading();
  }
}
function scheduleRead(ms = 0) {
  clearTimeout(readPolling);
  if (!$("rd-popup")) return;
  readPolling = setTimeout(pollReading, ms || (rdQueue().length ? 2300 : 9500));
}
async function pollReading() {
  if (readPollBusy || !state.files || !$("rd-popup")) return;
  readPollBusy = true;
  try {
    const before = fileBy(readingTarget)?.reading;
    const beforeRev = fileBy(readingTarget)?.review?.rev,
      metaRev = fileBy(readingTarget)?.metaRev;
    const status = await api("reading-status");
    const changed =
      status.today !== state.today ||
      status.watchRev !== state.watchRev ||
      status.packStamp !== state.packStamp ||
      status.rows.length !== files("external").length ||
      status.generation !== state.model.generation ||
      status.rows.some(
        (r) =>
          !fileBy(r.id) ||
          fileBy(r.id)?.metaRev !== r.metaRev ||
          (fileBy(r.id)?.review?.rev || 0) !== r.rev ||
          JSON.stringify(r.reading) !== JSON.stringify(fileBy(r.id)?.reading || null),
      );
    if (changed) {
      const oldGeneration = state.model.generation;
      const oldOrgs = files("external")
        .map((d) => [d.issuer, d.date].join(":"))
        .join("|");
      await refresh();
      const diff =
        oldOrgs !==
        files("external")
          .map((d) => [d.issuer, d.date].join(":"))
          .join("|");
      if (oldGeneration !== state.model.generation) nav();
      else if ($("rd-bell")) readNotices();
      paintReading(diff && !$("rd-controls")?.contains(document.activeElement));
      const after = fileBy(readingTarget)?.reading;
      if (
        readingTarget &&
        (before?.job !== after?.job ||
          before?.preview !== after?.preview ||
          before?.completed !== after?.completed ||
          before?.rejected !== after?.rejected ||
          before?.autoRound !== after?.autoRound ||
          before?.autoCalls !== after?.autoCalls ||
          (after?.state === "running" && before?.message !== after?.message) ||
          before?.state !== after?.state ||
          before?.themeCompleted !== after?.themeCompleted ||
          before?.themeTotal !== after?.themeTotal ||
          JSON.stringify(before?.autoAudit) !== JSON.stringify(after?.autoAudit) ||
          before?.themeJob?.id !== after?.themeJob?.id ||
          before?.themeJob?.state !== after?.themeJob?.state ||
          before?.themeJob?.completed !== after?.themeJob?.completed ||
          before?.themeJob?.total !== after?.themeJob?.total ||
          metaRev !== fileBy(readingTarget)?.metaRev ||
          beforeRev !== fileBy(readingTarget)?.review?.rev)
      )
        if (dlg.open && (dlg.querySelector("[data-edit]") || dlg.querySelector("#proof-reason"))) {
          toast("分析记录已更新，刷新可查看最新结果。", true);
        } else await getReading(readingTarget);
      if (readingTarget && readingInfo && after?.themeJob?.state === "running" &&
          readingInfo.reading?.themeJob?.id === after.themeJob.id) {
        readingInfo.reading.themeJob = after.themeJob;
        if ($("th-progress")) $("th-progress").textContent = after.themeJob.message;
      }
      if ($("dlg")?.open && $("dlg-heading")?.textContent === "解读通知") readInbox();
    }
    readLinkFailure = 0;
  } catch (e) {
    readLinkFailure++;
    if (readLinkFailure === 2) toast("暂时无法更新进度，请保持此标签页打开。", true);
  } finally {
    readPollBusy = false;
    scheduleRead();
  }
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) scheduleRead(100);
});
async function readAction(a, id) {
  switch (a) {
    case "rd-import":
      return pickReading();
    case "rd-paste":
      return showReadPaste();
    case "rd-pasted": {
      const raw = text("rd-raw");
      requireValue(raw, "请先粘贴正文。");
      finishModal();
      return startReading({ text: raw });
    }
    case "rd-start": {
      finishModal();
      const prev = fileBy(id)?.reading;
      if (prev?.model && state.model.configured && prev.model !== state.model.model) {
        modal(
          "更换模型后重新解读？",
          block(
            "上次使用 " +
              prev.model +
              "。本次会向 " +
              state.model.model +
              " 重新发送全部外规，可能计费。",
          ),
          button("close", "取消", "", "light") + button("rd-full", "重新解读", "", "primary", id),
        );
        return;
      }
      return startReading({ id });
    }
    case "rd-full":
      finishModal();
      return startReading({ id });
    case "rd-stop":
      return modal(
        "停止这份外规的解读？",
        block("保留文件及已完成的内容。发给模型的请求可能仍会计费，剩余部分可稍后继续。"),
        button("close", "返回", "", "light") +
          button("rd-stop-yes", "停止解读", "", "primary danger", id),
      );
    case "rd-stop-yes":
      await api("stop-reading", { id, job: fileBy(id).reading.job, confirm: true });
      finishModal();
      await pollReading();
      return;
    case "rd-open":
      finishModal();
      motionShow($("rd-popup"), false, "popup");
      return route("external", "read", id);
    case "rd-list":
      finishModal();
      return route("external");
    case "rd-notices":
      motionShow($("rd-popup"), false, "popup");
      return readInbox();
    case "rd-hide":
      motionShow($("rd-popup"), false, "popup");
      return;
    case "rd-ack":
      await readAck(id);
      return readInbox();
    case "rd-filter":
      return libFilter(id);
    case "rd-reset":
      libReset();
      return paintReading(true);
    case "rd-page":
      readListPage = Number(id);
      paintReading();
      return $("rd-controls").scrollIntoView({ block: "nearest" });
    case "rd-download":
      return libExport([id || readingTarget]);
    case "rd-tab":
      return readerTab(id);
    case "rd-clause":
      return readerPick(id);
    case "rd-compare":
      return analysisLink({ record: id, step: caseBy(id)?.results ? 4 : 3 });
    case "rd-ask":
      return leadAsk(readingTarget, "external");
  }
}
