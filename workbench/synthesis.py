"""由模型按业务目的跨条归并。主题逐个校验，已通过的结果可独立保存和续用。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from math import ceil

from .brief import consolidate, document_sections
from .anchors import align_outline
from .dimensions import preceding_standards
from .inference import SYSTEM, RecoverableReply, batches
from .signals import MODAL, NEG, NUM, PERMIT, flipped_prohibition
from .topics import custom_tags
from .util import UserError, check, clean, compact, dumps, source_quote


OUTLINE = SYSTEM + """
归纳仅用于阅读导航。保留每一项原始义务的适用范围、条件和例外。正文和附件同等核查。附件或字段说明明确指向某一正文义务时，随该义务归属，勿归入临近的实施条款。独立的检查周期、档案保管、数据报送等不能因部门相同就共用结论。
先把同一外规的可核查动作 rows 归并成工作笔记，供下一步通读全篇、提炼少量解读重点。
先通读全部行，找出各动作共同服务的业务对象、控制目的和业务事件，再为每个主题拟一个简洁、具体的中文标题。
同一控制点的步骤、例外、补救、留痕和不同主体分工应整合，即使分散在不相邻条款。不要逐项照抄动作作标题，
也不能按原文条号、执行部门、动作动词简单分堆。仅因都要留存或都由银行负责，不能归并无关业务。
例如同一事项的初次报送、变更补报、取消补报可归入“重大关联交易报送与变更管理”；
同一条中的定价管理与表决回避应分别归组。标题应能概括合并后的全部内容，如“建立托管资产隔离机制”。
不要用泛称、编号、罗列关键词或把整部法规当一个标题。尽量用短动宾句，标题宜在 8 至 14 字。
previous 是已核对的标题，业务目的相同时逐字复用该标题，其他主题另拟标题。标题控制在 48 字以内。
只分配当前 rows 的 id。逐行核销，不能因为两个动作表述相似就删掉其中一个编号。先确定每个编号的唯一归属，再合并同名主题。
输出前核对每个 id 在所有组中恰好出现一次，ids 总长度等于 rows 长度。编号可能不连续，不补号、不改号、不照抄示例编号。
只返回 JSON 对象，格式如下：
{"groups":[{"title":"概括后的业务标题","ids":["1","3"]},{"title":"另一业务标题","ids":["2"]}]}
"""

WRITE = SYSTEM + """
区分原文、解读、建议。监管要求中的每个动作、条件、禁止、例外都必须有对应原句。逐一核对 items.condition，保留触发前提，不能将有条件的要求概括为无条件。禁止把建议的质量标准、系统字段、检查方法或监管方职权补写成机构义务。不同主体、不同起算点或不同业务阶段分别说清。引用附录时明确其补充的正文要求。
面向银行业务经理，按同一份外规的核心事项撰写五维解读。每个 key 只写一份完整说明。
先读所属原文章节、本组标题和全部材料，找出业务经理要把握的监管目的。五个维度沿同一条业务主线展开，
依次回答为什么管、谁必须做什么、何时适用、实际怎样办、拿什么核查。输入再多也不另设子标题。
items 中 quote 是连续的外规原句，其余是已提炼的动作和条件。若收到 sections，跨段合并重复事实并重写成连贯的说明。
关联要求已逐项保留原文。将目的相同的细项合成一句，按业务环节衔接，避免按条号复述或逐条拼接摘要。
遇到“前款标准”时，priorQuote 是本条前款的原文，仅用于补充所指的标准。缺少前款时请提示核对原文，严禁猜测门槛。
先核对原句，再把同一业务在不同条款中的触发情形、处理方式及后续变化串起来，区分一般情形与例外。
覆盖所有实质义务、许可与禁止事项。区分“应当”“不得”“可以”，不得把建议、许可或接收方的身份写成义务。
不得编造政策沿革、制度现状、机构、分工、罚则、时限、比例、抽样数量。检查方法只描述抽取哪些记录，原文没有抽样数量时，连“抽取一笔”也不要写。不给空泛的“加强管理”“落实要求”。
用自然中文短句，不用 Markdown、资料内部编号。每个字段各答一件事，不在值中重复字段名或标题。

一、监管意图是分析。background 交代与本主题直接相关的业务背景，intent 解释为何要设置这一控制，
outcome 描述控制生效后应能观察到的结果。风险关切写在 risk。
二、监管要求只归纳原文。detail.kind 为义务、禁止、许可、例外等类型，混合时说明分别对应什么。
owner 只写负有责任或享有授权的主体，多主体写清分工，收件人不等于报送人。
action 用简短动词短语概括核心动作，保留禁止方向。content 首句点明责任主体、业务对象和核心要求，
再写关键环节、触发条件、禁止事项和例外，区分必须做与允许做。多项要求宜合为 3 至 5 句，约 120 至 220 字。
简单事项不凑字数。涉及不同责任主体、报送要素、门槛、时限或例外时可适当延长，不为缩短篇幅丢失实质要求。
保留原文数值和单位，同组不同门槛分别说明。不同事项的适用条件、禁止范围不得相互套用。
deadline 把每种动作的起算事件与期限、频率对应写清。初报、补报不能共用一个时限。不同期限按“动作　起算事件与期限”在同一字符串里用 JSON 换行符分行。原文只说“及时”则保留该词，
不换算成天数。没有时限写“所引条文未规定具体时限”，不得照抄其他情形的期限。贷款期限分档、统计或测算周期属于业务条件，写入 content，不当成办事时限。
原文 quote 优先于提取提示。区分选取对象所属期间与完成时点。检查某一期间形成的记录不能推出必须在该期间完成检查。仅对原文明示的履行期限填写 deadline。
三、适用对象以原文为限。direct 写直接适用机构或角色及其业务边界，不推定未点名的机构均适用。
indirect 写收件方、协作方或间接涉及的机构及角色，标出谁负责接收、谁仅配合；没有依据写“所引条文未指明其他相关方”。
scenarios 写执行人员能识别的具体事件或业务场景。exemption 写明谁在什么条件下可豁免哪些环节、哪些义务仍保留；
逐项检查本组的 quote、condition 或各段 exemption。法定但书、职责例外和适用范围排除也属于例外，
即使没有点名豁免机构，也要在 exemption 中写明对应动作并保留原文限定语。仅对有例外的一项说明边界，
不要扩展到同组其他事项。只有本组全部事项都没有例外，才写“所引条文未列明豁免情形”。
“可以”或“最多可”表示权限及其上限，条件不再具备时“不得”表示禁止。不得将许可写成必做义务，不得把禁止行使权限写成豁免义务。豁免须有明确原文，必要时分别表述允许条件、禁止边界与真正免办的情形。
四、操作要求为供复核的实施建议。steps 用 2 至 5 条不重复、有先后次序的短句，优先写 3 步。
每步用具体动词开头，写清处理的对象、使用的材料或留下的记录，宜在 40 字内。不要给每步重复添加相同的管理套话。
不编号，不把建议说成法定义务，区分正常流程和异常处理。不要凭空指定部门、系统或截止日。
五、检查重点为供复核的建议。围绕本组最重要的失效场景，control 写可核验的控制点。
redFlags 写检查时能观察到的异常迹象，不重复风险后果，不判定已违规。
原文允许免办、无适用对象或未触发义务时，除非另有明文要求记录该情形，不得把未作记录、未出具证明、未报零值列为缺口。自选留痕可写作建议，不能列为强制检查依据。
method 写从哪些业务抽样、取哪些记录、怎样交叉比对以及如何识别异常，勿复述操作步骤。

tags 独立提炼 2 至 4 个不超过 24 字的具体业务标签，便于跨文件检索，避免“要求”“管理”等泛词。
level 评估主题未落实时的潜在业务风险，非实际违规结论。高：可能直接造成重大资金、客户权益或关键控制失效；
中：可能造成流程失效、漏报或较明显的证据缺口；低：主要是局部管理偏差且后果有限；根据不足时填待评估。
risk 指出最关键的失效场景、后果和分级依据；不得推断当前机构已有缺口或武断给置信度。
每个 key 恰好一次，不得新建、改名或删除主题。按 key 分别核对金额、比例、期限、频率和例外，
时限使用各自原文的数字和单位，不得从其他组借用，也不能在步骤或检查方法中增加数量。
除 content、deadline、exemption 和复杂适用边界外，普通文本字段尽量用一句话说清，控制在 60 字以内。
只返回以下 JSON 结构，各字段必填。tags 和 detail.steps 必须为字符串数组，每步不超过 220 字。其余字段都用非空字符串，多个主体用顿号分隔。替换全部示意词。
{"groups":[{"key":"T1","tags":["业务对象","关键控制"],"level":"中","risk":"风险理由","intent":"监管目标",
"background":"业务背景","outcome":"预期效果","detail":{"kind":"类型","owner":"责任主体","action":"动作",
"content":"具体要求","deadline":"时限","direct":"直接适用机构","indirect":"间接适用机构或协同方",
"scenarios":"重点场景","exemption":"豁免对象及边界","steps":["操作步骤甲","操作步骤乙"],
"control":"关键控制点","redFlags":"潜在违规表现","method":"检查方法"}}]}
"""

# 提纲仅用短摘要；在大文件跨批时带上已出现的标题。第二阶段按完整业务主题分批。
OUTLINE_SIZE = 24000
# 限制一轮需要精确分配的编号数。后续轮次仍能复用 previous 中的全局主题。
OUTLINE_COUNT = 48
MAX_OUTLINE_REPAIRS = 2
DETAIL_SIZE = 15500
# 每主题含 13 项结构化明细，限制单次回复大小，避免长摘要被截断。
PER_BATCH = 3
# 不重跑整个批次。分段与最终合成共享预算，同一主题最多补正一次。
MAX_REPAIRS = 3
FACTS = ("task", "subject", "target", "condition", "deadline")
FIELDS = {
    "intent": ("监管意图", 500),
    "risk": ("风险理由", 500),
    "background": ("业务背景", 400),
    "outcome": ("预期效果", 400),
}
DETAIL_FIELDS = {
    "kind": ("要求类型", 180),
    "owner": ("责任主体", 360),
    "action": ("监管动作", 300),
    "content": ("具体要求", 1200),
    "deadline": ("时限", 500),
    "direct": ("直接适用机构", 360),
    "indirect": ("间接适用机构或协同方", 360),
    "scenarios": ("重点场景", 420),
    "exemption": ("豁免对象及边界", 500),
    "control": ("关键控制点", 420),
    "redFlags": ("潜在违规表现", 420),
    "method": ("检查方法", 600),
}


_PERIOD_NAME = r"(?:当|本|上|该)(?:年度|季度|月份|周期|月|周|季|年|日|期)"
_POPULATION = re.compile(r"(?:对|从|在|以|抽取|检查|核对|选取|统计|纳入|覆盖|涉及|仅限于?)("+_PERIOD_NAME+r")(?:(?:已|新|所|发生|生成|产生|形成|受理|办理|完成的|新增|签发|出具|入库|结清|记录的|到期的)|(?=[^内前末底于，。；]{2,16}(?:抽查|核对|检查|抽样|样本)))")


def _populations(source):
    return {v for v in _POPULATION.findall(compact(source)) if not re.search(
        r"(?:应|须|应当|必须)(?:在|于)?" + v + r"(?:内|完成|办理)|" + v + r"(?:内|之内|底前|末前|结束前|届满前|最后)",compact(source))}


def _records(case):
    """白名单投影。禁止把 case、内规、项目、匹配结果、复核意见或旧解读整块传给模型。"""
    from .auto_audit import subject_for
    parts = {p["sid"]: p for p in case["reg"]["parts"]}
    standards = preceding_standards(case)
    records, origins = {}, {}
    for group in case["coverage"]:
        part = parts.get(group["sid"])
        for item in group["items"]:
            rid = item.get("id")
            check(isinstance(rid, str) and rid and rid not in origins, "监管要求编号缺失或重复。")
            quote = source_quote(part["text"], item.get("quote")) if part else ""
            check(quote, "个别要求的引文未能匹配原文，请先复核后再归并。")
            alias = str(len(records) + 1)
            origins[rid] = alias
            row = dict(id=alias, article=part.get("path", ""), quote=quote)
            if "前款标准" in quote and part["sid"] in standards:
                row["priorQuote"] = standards[part["sid"]]["text"]
            for k in FACTS:
                if item.get(k):
                    row[k] = item[k]
            if row.get("subject"):
                row["subject"] = subject_for(group, item)
            if row.get("deadline") in _populations(quote):
                row.pop("deadline")
            records[alias] = row
    return records, {alias: rid for rid, alias in origins.items()}


def _outlines(records):
    rows = []
    for r in records.values():
        row = dict(
            id=r["id"],
            article=r["article"][:36],
            task=(r.get("task") or r["quote"])[:90],
            subject=r.get("subject", "")[:32],
            target=r.get("target", "")[:36],
        )
        # “暂停办理”“再行处理”等短动作脱离上下文无法辨识业务对象。
        if len(row["task"]) < 10 or not row["target"] or r.get("condition"):
            row["context"] = (r.get("condition") or r["quote"])[:68]
        rows.append(row)
    return list(batches(rows, OUTLINE_COUNT, OUTLINE_SIZE))


def estimate(case):
    """估计初步分组、每章提炼、五维和全篇校对的正常请求数，补正另计。"""
    count, length, outline = 0, 0, 0
    for group in case.get("coverage", []):
        for item in group.get("items", []):
            count += 1
            length += 90 + sum(len(item.get(k) or "") for k in (*FACTS, "quote"))
            outline += 115 if len(item.get("task", "")) >= 10 and item.get("target") else 150
    windows = max(ceil(count / OUTLINE_COUNT), ceil(outline / OUTLINE_SIZE))
    chapters, owners = document_sections(case)
    section_count = len(set(owners.values())) if chapters else int(count > 3)
    details = min(count, 2 * section_count if chapters else 5)
    return windows + section_count + max(ceil(details / PER_BATCH), ceil(length / DETAIL_SIZE)) + int(count > 3)


def _request(provider, stop, progress, message, instruction, payload):
    check(not stop.is_set(), "已停止主题解读。", 409)
    if progress:
        progress(message)
    check(not stop.is_set(), "已停止主题解读。", 409)
    answer = provider.chat(dict(instruction=instruction, input=payload, fast=True))
    check(not stop.is_set(), "已停止主题解读。", 409)
    result = answer.get("groups") if isinstance(answer, dict) else None
    if payload["stage"] in ("outline", "synthesis") and isinstance(result, list):
        # 单个格式错误的条目不能使同批中能独立匹配的主题作废。
        result = [g for g in result if isinstance(g, dict)]
    if not (isinstance(result, list) and result and all(isinstance(g, dict) for g in result)):
        raise RecoverableReply("模型未返回有效的业务主题列表。")
    return result


def _plan(records, title, provider, stop, progress, prior=None, save=None, *, short=False):
    assigned = dict(prior or {})
    names = {compact(name).casefold().rstrip("。"): name for name in assigned.values()}
    unexpected = False

    def assign(rows, message, instruction):
        nonlocal unexpected
        payload = dict(stage="outline", title=title, rows=rows, previous=list(names.values())[-300:])
        if short:
            instruction += ("\n本次为同一份无章节短文件。按业务目的直接归纳为 1 至 3 条核心监管重点，"
                            "标题简明，步骤、材料、例外并入对应重点，避免按每个操作单独列项。"
                            "所有编号都必须保留。")
        instruction += "\n本次唯一允许的编号清单为 " + dumps([r["id"] for r in rows]) + "。请逐个使用清单内的编号，不得引用其他批次编号。" 
        answer = _request(provider, stop, progress, message, instruction, payload)
        wanted = {r["id"] for r in rows}
        choices = {}
        for group in answer:
            try:
                name = clean(group.get("title"), "业务主题标题", 48)
            except UserError:
                name = ""
            identity = compact(name).casefold().rstrip("。")
            bad_title = len(identity) < 2 or re.fullmatch(
                r"第[〇零一二三四五六七八九十百千\d]+条|\d+|[a-z]-?\d+", identity)
            ids = group.get("ids")
            if not isinstance(ids, list) or not ids:
                continue
            aliases = [str(v) if type(v) is int else v.strip() if isinstance(v, str) else "" for v in ids]
            invalid = any(a not in wanted for a in aliases)
            unexpected |= invalid
            for alias in aliases:
                if alias in wanted:
                    # 含外来编号的组整组隔离，不接受部分绑定。其他合格组不用重做。
                    choices[alias] = None if invalid or bad_title or alias in choices else (identity, name)
        for alias, choice in choices.items():
            if choice:
                identity, name = choice
                assigned[alias] = names.setdefault(identity, name)

        if save and assigned and not stop.is_set():
            save(dict(assigned=dict(assigned)))

    windows = _outlines({k: v for k, v in records.items() if k not in assigned})
    used = 0
    for n, rows in enumerate(windows, 1):
        try:
            assign(rows, f"AI 正在生成条款目录（{n}/{len(windows)}）", OUTLINE)
        except RecoverableReply as err:
            if used >= MAX_OUTLINE_REPAIRS or stop.wait(err.delay):
                raise
            used += 1
            assign(rows, f"AI 正在重新读取第 {n} 批主题目录", OUTLINE)

    # 合并各批遗留的编号，只重发未定归属的原行和已通过校验的标题。全文件共享上限。
    pending = [r for rows in windows for r in rows if r["id"] not in assigned]
    for n in range(used + 1, MAX_OUTLINE_REPAIRS + 1):
        if not pending:
            break
        rows = next(batches(pending, OUTLINE_COUNT, OUTLINE_SIZE))
        message = f"AI 正在补齐 {len(rows)} 项要求的主题归属（第 {n} 次）"
        assign(rows, message, OUTLINE + "\n本次只处理遗漏或归属冲突的编号，其他编号已核对。不要重复输出已分组的要求。")
        pending = [r for r in pending if r["id"] not in assigned]
    if pending and unexpected:
        raise RecoverableReply(f"模型引用了本批以外的编号，仍有 {len(pending)} 项待归类。已保留有效归属。")
    if pending:
        raise RecoverableReply(f"补正后仍有 {len(pending)} 项要求的主题归属缺失或冲突，已保留有效归属。")
    # 不依赖模型的返回顺序，按原文首次出现的位置排序；同名主题始终只有一个。
    groups = {}
    for alias, record in records.items():
        groups.setdefault(assigned[alias], []).append(record)
    return groups


_QUANTITY = re.compile(
    rf"([0-9]+\.[0-9]+[十百千万亿]{{0,2}}|{NUM})"
    r"(个?工作日|个?交易日|个?自然日|个?小时|个月|分钟|个?季度|个?星期|日|天|周|月|年|元|%|倍)"
)
_DIGITS = str.maketrans("零〇一二两三四五六七八九", "001223456789")
_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "亿": 100000000}


def _number(value):
    """归一外规中常见的中阿混写，如一千万元、1000万元；单位由调用方独立校验。"""
    raw = value.translate(_DIGITS)
    if len(raw) > 64 or not re.search(r"[0-9十]", raw):
        return raw
    if "." in raw:
        decimal = re.fullmatch(r"(\d+)\.(\d+)([十百千万亿]{0,2})", raw)
        if not decimal:
            return raw
        left, right, unit = decimal.groups()
        # 移动小数点，避免用浮点数比较金额。
        shift = sum(len(str(_UNITS[ch])) - 1 for ch in unit)
        whole = str(int(left + right[:shift].ljust(shift, "0")))
        fraction = right[shift:].rstrip("0")
        return whole + ("." + fraction if fraction else "")
    total = section = 0
    digits = ""
    for char in raw:
        if char.isdigit():
            digits += char
            continue
        if char in "十百千":
            section += int(digits or "1") * _UNITS[char]
        else:
            section += int(digits or "0")
            total = (total + section) * _UNITS[char] if char == "亿" else total + section * _UNITS[char]
            section = 0
        digits = ""
    return str(total + section + int(digits or "0"))


def _quantity_text(s):
    text = re.sub(r"(?<=\d)[,，](?=\d{3}(?!\d))", "", compact(s).replace("％", "%"))
    return re.sub(rf"百分之({NUM})", r"\1%", text)


def _quantity(value, unit):
    # “5工作日”和“五个工作日”等价，工作日、交易日、自然日仍分开核验。
    unit = unit.removeprefix("个") if unit != "个月" else unit
    return _number(value) + {"天": "日", "星期": "周"}.get(unit, unit)


def _quantities(s):
    return {_quantity(value, unit) for value, unit in _QUANTITY.findall(_quantity_text(s))}


_STEP_PREFIX = re.compile(
    r"^(?:步骤\s*)?(?:[（(][1-5一二三四五][）)]|[1-5一二三四五](?:[、:：）)]|\.(?!\d)))\s*"
)
_FREQUENCY = re.compile(r"(?:每|按)个?(工作日|交易日|自然日|半年|季度|年度|星期|季|周|月|年|日|天)")
_SAMPLE_COUNT = re.compile(rf"(?:抽查|抽取|抽检|抽样|选取|调取)(?:至少|不少于|约)?({NUM})(笔|份|家|件|条)")
_EXCEPTION = re.compile(r"(?<!不)(?<!不得)(?<!不予)(?:免于|豁免|除外|可免)")
_NO_EXCEPTION = re.compile(
    r"(?:未(?:明确|列明|规定|提及|指明|说明|设置|见)|没有|无|不存在)"
    r"(?:任何|明确|具体|其他|相关|的){0,3}(?:豁免|例外)"
)
_LAW_EXCEPTION = re.compile(r"法律另有规定的?除外")


def _exception_source(item):
    # 原文中可能有明确但书，提炼阶段未必另填 condition。
    text = compact(item.get("condition", "") + "。" + item.get("quote", ""))
    return _NO_EXCEPTION.sub("", text)


def _write_prompt(batch):
    reminders = []
    for job in batch:
        items = job.get("items", [])
        if any(r.get("subject") in ("主体待核", "所引原文未明确履责人") for r in items):
            reminders.append(f"{job['key']} 中有要求未写明履责人。仍输出完整五维，写明原文规定的动作和时限。"
                             "不推断责任人，不套用其他要求的主体，不输出待办或要求人工确认。")
        # 只将本次输入的程序编号写入指令，外规文字仍留在不可信数据区。
        exceptions = [r["id"] for r in items if _EXCEPTION.search(_exception_source(r))]
        deadlines = [r["id"] for r in items if r.get("deadline") or any(_task_limits(r))]
        if exceptions:
            reminders.append(f"{job['key']} 的 {','.join(exceptions)} 含例外，请将限定原句及对应事项写入 exemption，不能填无豁免。")
        if deadlines:
            reminders.append(f"{job['key']} 的 {','.join(deadlines)} 有时限或门槛，请逐项核对 deadline 和 content。")
    return "\n".join([WRITE, *reminders])


def _frequencies(text):
    same = {"季": "季度", "年度": "年", "天": "日", "星期": "周"}
    return {same.get(k, k) for k in _FREQUENCY.findall(compact(text))}


def _samples(text):
    return {(_number(n), unit) for n, unit in _SAMPLE_COUNT.findall(compact(text))}


def _text(value, label, size, sep="；"):
    # 模型有时返回多项文本。只合并纯文本，完整校验合并后的值，不截断条件或时限。
    if isinstance(value, list) and value and all(isinstance(t, str) and t.strip() for t in value):
        value = sep.join(t.strip() for t in value)
    return clean(value, label, size)


def _tags(raw):
    if isinstance(raw, str):
        raw = re.split(r"[、,，；;|\s]+", raw)
    tags = []
    for value in raw if isinstance(raw, list) else []:
        try:
            tag = clean(value, "标签", 24)
        except UserError:
            continue
        if tag not in tags:
            tags.append(tag)
        if len(tags) == 6:
            break
    check(tags, "模型未提供有效的业务标签。", 502)
    return custom_tags(tags)


def _detail(value):
    check(isinstance(value, dict), "模型未提供结构化的主题解读。", 502)
    detail = {
        k: _text(value.get(k), label, size, "\n" if k == "deadline" else "；")
        for k, (label, size) in DETAIL_FIELDS.items()
    }
    for k, text in detail.items():
        check(
            compact(text) not in ("-", "—", "无", "暂无", "略", "不详", "未提及", DETAIL_FIELDS[k][0]),
            f"模型未说明{DETAIL_FIELDS[k][0]}，请重新归纳。",
            502,
        )
    steps = value.get("steps")
    if isinstance(steps, str):
        # 只按明确换行或带序号的边界拆分，不把动作中的并列词拆成独立步骤。
        steps = [s.strip() for s in re.split(
            r"[\r\n]+|[；;]\s*(?=(?:步骤\s*)?[1-5一二三四五][、:：）).])", steps
        ) if s.strip()]
    check(isinstance(steps, list) and 2 <= len(steps) <= 5, "操作要求需要 2 至 5 个步骤。", 502)
    detail["steps"] = []
    seen = set()
    for line in steps:
        step = _STEP_PREFIX.sub("", clean(line, "操作步骤", 220))
        key = compact(step).casefold().removeprefix("建议").strip("。；;，, .")
        check(key and key not in seen, "操作步骤为空或重复，请重新归纳。", 502)
        seen.add(key)
        detail["steps"].append(step)
    return detail


def _join(*values):
    return "。".join(dict.fromkeys(v.rstrip("，,；;。 ") for v in values)) + "。"


def _check_meaning(detail, items):
    """Prevent polarity flips and duties inferred from population qualifiers."""
    clauses = [compact(v.get(k,"")) for v in items for k in ("quote","condition","priorQuote") if v.get(k)]
    source = "。".join(clauses)
    for period in _populations(source):
        check(not re.search(period+r"(?:内|之内|底前|末前|结束前|届满前|必须|须|应|完成)", compact(detail.get("deadline","")+"。"+detail.get("content",""))),
              "请区分样本或统计对象的所属期间与办理时限，删除原文没有规定的完成期限。",502)
    optional = re.findall(r"(?:最多|至多|仅)?可(?:以)?(?:再|自行|选择|予以|继续)?([\u4e00-\u9fff]{2,14})",source)
    prohibited = re.findall(r"(?:不得|禁止|严禁|不可)(?:再|继续|进行)?([\u4e00-\u9fff]{2,14})",source)
    exemption = compact(detail.get("exemption",""))
    for phrase in prohibited:
        action = phrase[:2]
        if any(action in q for q in optional) and not re.search(
                r"(?:免于|豁免|无需|无须|不必)[^。；，]{0,12}"+re.escape(action),source):
            check(not re.search(r"(?<!不)(?:豁免|免于|免除|不必|无需|无须)[^，。；]{0,14}"+re.escape(action)+r"(?:的)?(?:操作|行为)?(?:义务|要求)?",exemption),
                  "将有限许可及禁止条件写成了义务豁免。请分别写明何时允许、何时禁止，不得虚构必须执行的义务。",502)
    if re.search(r"无需|无须|免于|豁免|可免|可以不|不必",source):
        for phrase in re.split(r"[。；;、\n]",compact(detail.get("redFlags",""))):
            marker = re.search(r"(?:无|没有|零|未发生|不存在|免于|无需)([^，,。；]{1,14}?)(?:的|[，,]|但|却|时|仍|而|未)(?:却|仍|但|而|未|没有)*"
                               r"(?:按规定|对其|单独|另行|专门|进行)?(?:记录|登记|留痕|出具证明|保留凭证|报零)",phrase)
            if not marker or marker[1] not in source:
                continue
            condition = re.escape(marker[1])
            if re.search(condition+r"[^。；]{0,18}(?:无须|无需|免于|豁免|可免|可以不|不必)",source):
                check(re.search(condition+r"[^。；]{0,42}(?:仍须|仍应|须|应|必须|同时|但需)[^。；]{0,14}(?:记录|登记|留痕|证明|凭证|报零)",source),
                      "免办情形没有另列的记录义务，不能把没有记录免办情形列作异常。",502)


def _check_duties(detail, items):
    _check_meaning(detail, items)
    content = detail["content"]
    quotes = [r["quote"] for r in items]
    if all(NEG.search(r.get("task", "")) for r in items):
        check(not flipped_prohibition("。".join(quotes), content), "主题解读可能改变了禁止方向。", 502)
    if all(PERMIT.search(q) and not MODAL.search(q) for q in quotes):
        check(
            not re.search(r"应当|必须|务必|强制性义务", content + detail["kind"]),
            "主题解读可能将许可写成了义务。",
            502,
        )
    exceptions = [_exception_source(r) for r in items]
    if any(_EXCEPTION.search(s) for s in exceptions):
        boundary = compact(detail["exemption"])
        # “法律另有规定的除外，其他事项未列明豁免”保留了例外，不能因后半句误拒。
        if any(_LAW_EXCEPTION.search(s) for s in exceptions):
            check(
                re.search(r"法律(?:另有(?:明确)?规定|有其他规定)", boundary),
                "主题解读遗漏了豁免条件。请在 exemption 中保留“法律另有规定的除外”及适用事项。",
                502,
            )
        check(
            not _NO_EXCEPTION.search(boundary)
            or _EXCEPTION.search(_NO_EXCEPTION.sub("", boundary))
            or re.search(r"除法律另有规定的?外", boundary),
            "主题解读可能遗漏了原有的豁免条件。",
            502,
        )
    subjects = {compact(r.get("subject", "")) for r in items} - {""}
    if len(subjects) == 1:
        owner = compact(detail["owner"])
        for item in items:
            target = compact(item.get("target", ""))
            if target and target == owner and target not in subjects:
                routed = re.search(r"(?:向|报送至|提交给)" + re.escape(target), compact(item["quote"]))
                check(not routed, "主题解读可能将接收方写成了责任主体。", 502)


_CITATION_YEAR = re.compile(r"[0-9零〇一二三四五六七八九]{4}年(?=第[^号。，；]{1,10}号|版|修订|修正)")
_TASK_DATE = re.compile(rf"(?:{NUM}年)?{NUM}月{NUM}日(?=前|后|起|止|届满|截止)")
_NO_DEADLINE = re.compile(
    r"(?:所引条文|本条|条文|原文|本项)?(?:未(?:明确|规定|列明|说明|提及|指明)|没有|无)"
    r"(?:明确|规定|具体|固定|的){0,3}(?:时限|期限|时间要求|频率)[。.]?"
)


def _task_clocks(task):
    # 精简事实可能只把期限写在动作里。排除文号、金额和“近三年内”等准入条件。
    text = _quantity_text(task)
    for date in _TASK_DATE.finditer(text):
        yield from _quantities(date.group())
    for match in _QUANTITY.finditer(text):
        value, unit = match.groups()
        before, after = text[:match.start()], text[match.end():]
        if unit in ("元", "%", "倍") or before.endswith(("近", "过去", "此前")):
            continue
        # “期限一年以内的贷款”等描述适用对象的分档条件，不是办事期限。
        if re.match(r"以[内上下]的", after):
            continue
        # “保存2025年度报表”里的年份属于报表，不能当作保存年限。
        if (unit == "年" and len(value) == 4 and not after.startswith(("前", "后", "起", "止"))
                or unit == "月" and after.startswith(("份", "度"))):
            continue
        if (after.startswith(("内", "前", "后", "届满", "期满"))
                or re.search(r"(?:保存|留存|保管|期限)(?:为|至少|不少于|不得少于|不超过)?$", before)):
            yield _quantity(value, unit)


def _task_limits(item):
    # 只校验有本项引文支持的办事时间。测算用的统计期间不能变成新增报送频率。
    task = item.get("task", "")
    evidence = "。".join(item.get(k, "") for k in ("quote", "condition", "priorQuote"))
    interval = re.sub(r"(?:按)?每(?:年|季|月|周|日)的?[^，。；]{0,16}作为(?:计算|统计|测算)周期", "", task)
    return set(_task_clocks(task)) & _quantities(evidence), _frequencies(interval) & _frequencies(evidence)


def _check_limits(detail, items):
    clocks, thresholds, frequencies = set(), set(), set()
    for item in items:
        # 旧数据有时把金额、比例或文号放进时限。门槛可以写在正文。
        deadline = _CITATION_YEAR.sub("", compact(item.get("deadline")))
        for limit in _quantities(deadline):
            (thresholds if limit.endswith(("元", "%", "倍")) else clocks).add(limit)
        frequencies.update(_frequencies(deadline))
        times, rates = _task_limits(item)
        clocks.update(times)
        frequencies.update(rates)
    if (clocks or frequencies) and len(items) == 1 and _NO_DEADLINE.fullmatch(compact(detail["deadline"])):
        # 仅在单项且原句可精确回查时恢复时间。多项歧义或冲突留给模型单独补正。
        item = items[0]
        for field in ("deadline", "task"):
            phrase = source_quote(item["quote"], item.get(field))
            if (phrase and len(phrase) <= DETAIL_FIELDS["deadline"][1]
                    and clocks <= _quantities(phrase) <= _quantities(item["quote"])
                    and frequencies <= _frequencies(phrase) <= _frequencies(item["quote"])):
                detail["deadline"] = phrase
                break
    check(clocks <= _quantities(detail["deadline"]), "主题解读遗漏了原有时限。请在 deadline 中保留对应动作的期限。", 502)
    check(frequencies <= _frequencies(detail["deadline"]), "主题解读遗漏了原有频率。请在 deadline 中保留执行频率。", 502)
    check(thresholds <= _quantities(_join(detail["content"], detail["deadline"])), "主题解读遗漏了触发门槛。", 502)


def _analysis(row, items, *, check_limits=True):
    level = row.get("level")
    if isinstance(level, list) and len(level) == 1:
        level = level[0]
    level = level.strip().removesuffix("风险") if isinstance(level, str) else ""
    detail = _detail(row.get("detail"))
    result = dict(tags=_tags(row.get("tags")), level=level if level in ("高", "中", "低") else "待评估",
                  detail=detail)
    for k, (label, size) in FIELDS.items():
        try:
            result[k] = _text(row.get(k), label, size)
        except UserError:
            if k != "risk":
                raise
            result[k] = ""
    if result["risk"] in ("", "无", "—", "-", "待评估", "风险理由", "暂无", "未知"):
        result.update(level="待评估", risk="缺少有效的风险评估依据，请结合原文复核。")
    # 建议和风险分析也不允许编造量化门槛。数字只能来自本主题，不能借用其他组的时限。
    source = "。".join(r.get(k, "") for r in items for k in ("quote", "priorQuote", "condition", "deadline", "target"))
    text = "。".join([*(result[k] for k in FIELDS), *(detail[k] for k in DETAIL_FIELDS), *detail["steps"]])
    check(not (_quantities(text) - _quantities(source)), "主题解读含未核实的数值或时限。", 502)
    check(
        _samples(text) <= _samples(source),
        "主题解读自行设定了抽样数量。",
        502,
    )
    check(not (_frequencies(detail["deadline"]) - _frequencies(source)), "主题解读含未核实的频率。", 502)
    if check_limits:
        _check_limits(detail, items)
        _check_duties(detail, items)
    # 兼容旧阅读和导出接口。与展开明细共用一份事实，避免模型重复生成相互冲突的版本。
    result.update(
        requirement=_join(detail["content"], detail["deadline"]),
        subject=_join(*(detail[k] for k in ("direct", "indirect", "scenarios", "exemption"))),
        operation=_join(*detail["steps"]),
        inspection=_join(*(detail[k] for k in ("control", "redFlags", "method"))),
    )
    return result


HEADLINES = SYSTEM + """
你是银行监管解读编辑，读者是第一次打开这份文件的业务负责人。左栏让人快速看出这个领域有几项监管重点，
点开某个重点，读者要马上知道监管为什么管、想防住哪种具体风险。通读这份文件所有重点，对照原文章节及每组事实再写。
对每个 key 输出两项。topic 是草稿，应根据 facts 独立重写。
title 抓住一个上位概念，像目录里的短标题，用自然的名词短语，通常 5 到 10 字，最多 14 字。
不要用“与”串接无关名词，不反复在每个标题加“管理”“边界”。例如“银行开办条件”和“客户准入审查”关注不同主体。
不要照搬章名，不要以加强、规范、落实、夯实、筑牢等套话开头，不罗列动作。各标题互不重复。
takeaway 用通俗中文，35 至 60 字。先交代具体的业务风险，再解释管住哪个环节能保护谁。
可以用“如果……就可能……，因而……”的因果关系组织内容，不要所有句子使用同一模板。
严禁写成“监管要求银行应当……不得……”的义务清单，细节会在下方展示。
例如某文件要求离职时收回账号，意图可以写“员工离职后仍能登录系统，客户资料就可能外泄。及时收回权限可以切断这条访问路径。”
只解释背后的理由，不虚构政策历史、已发生违规、内部职责或处罚。不写任何数字、起止日期、频率或时限。
仅依据该组事实，不把示例当成事实。不用缩写或行业黑话。
不得重新分配条款或改写编号。每个 key 返回一次。只返回 JSON 对象，groups 数组包含 key、title、takeaway。
"""


def focus_titles(case, groups, provider, stop, progress):
    """按整份外规核对短标题和监管意图。只附加阅读信息，不更改已通过的事实或归属。"""
    chapters, chapter_of = document_sections(case)
    if not chapters and len(groups) <= 3:
        return groups
    records, origins = _records(case)
    by_id = {origins[k]: row for k, row in records.items()}
    result = [dict(g) for g in groups]
    requests = []
    for i, group in enumerate(groups, 1):
        rows = [by_id[rid] for rid in group["ids"]]
        actions = list(dict.fromkeys((row.get("task") or row["quote"])[:90] for row in rows))
        # 长组均匀取样，保留首尾业务。绝不传送内部对照、人工复核或上轮风险判断。
        if len(actions) > 48:
            actions = [actions[n * (len(actions) - 1) // 47] for n in range(48)]
        requests.append(dict(key=f"T{i}", chapter=chapter_of[group["ids"][0]],
                             topic=group["title"], facts=actions))
    names = {compact(g["title"]) for g in groups}
    for batch in batches(requests, 20, 22000):
        payload = dict(stage="priorities", title=case["reg"].get("title", ""), groups=batch)
        try:
            answer = _request(provider, stop, progress, "AI 正在提炼监管重点和监管意图", HEADLINES, payload)
        except UserError:
            # 文案润色失败不影响已经核对的 AI 目录及其五维内容。
            check(not stop.is_set(), "已停止主题解读。", 409)
            break
        for job in batch:
            matches = [row for row in answer if row.get("key") == job["key"]]
            if len(matches) != 1:
                continue
            item = result[int(job["key"][1:]) - 1]
            try:
                title = clean(matches[0].get("title"), "重点标题", 14)
            except UserError:
                title = ""
            old, new = compact(item["title"]), compact(title)
            if len(new) >= 4 and (new == old or new not in names) and not _quantities(title):
                names.discard(old)
                names.add(new)
                item.update(title=title)
            try:
                why = clean(matches[0].get("takeaway"), "监管意图", 100)
            except UserError:
                continue
            if len(why) >= 12 and not _quantities(why) and not _frequencies(why):
                item.update(takeaway=why)
    return result


def synthesize(case, provider, stop, progress=None, *, draft=None, save=None):
    """整合已提炼的外规，按原编号精确挂接。调用方负责确认授权、保存和失效判断。"""
    check(not stop.is_set(), "已停止主题解读。", 409)
    records, origins = _records(case)
    if not records:
        return []
    title = case["reg"].get("title", "")
    # 续用同一份文件、同一模型的已验证目录。只按当前原文重建输入，不把草稿中的分析传回模型。
    draft = draft or {}
    plan = draft.get("plan")
    if plan:
        groups = {name: [records[i] for i in aliases] for name, aliases in plan.items()}
        if progress:
            progress(f"已恢复条款目录和 {len(draft['valid'])} 条已完成解读")
    else:
        groups = _plan(records, title, provider, stop, progress, draft.get("assigned"), save,
                       short=not document_sections(case)[0] and len(records) <= OUTLINE_COUNT)
        assigned = {r["id"]: name for name, rows in groups.items() for r in rows}

        def save_sections(finished):
            if save and not stop.is_set():
                save(dict(assigned=assigned, sections=finished))

        groups = consolidate(case, groups, origins,
                             lambda prompt, data, msg: _request(provider, stop, progress, msg, prompt, data),
                             finished=draft.get("sections"), save=save_sections)
        groups = align_outline(case, groups, origins)
        plan = {name: [r["id"] for r in rows] for name, rows in groups.items()}
    analyses = dict(draft.get("valid", {}))

    def checkpoint():
        if save and not stop.is_set():
            save(dict(plan=plan, valid=dict(analyses)))

    checkpoint()
    jobs, members = [], {}
    _, chapter_of = document_sections(case)
    for i, (name, items) in enumerate(groups.items(), 1):
        key = f"T{i}"
        members[key] = items
        jobs.append(dict(key=key, title=name, items=items))
        if chapter_of[origins[items[0]["id"]]]:
            jobs[-1]["chapter"] = chapter_of[origins[items[0]["id"]]]

    repaired = set()
    failed = {}
    invalid_batches = 0

    def write(batch, message, *, partial=False, first=None, allow_retry=True):
        nonlocal invalid_batches
        payload = dict(stage="synthesis", title=title, groups=batch)
        instruction = _write_prompt(batch)
        for attempt in range(2):
            try:
                answer = (first.result() if first is not None and attempt == 0 else
                          _request(provider, stop, progress, message, instruction, payload))
                invalid_batches = 0
                break
            except RecoverableReply as err:
                if not allow_retry:
                    raise
                if attempt or len(repaired) >= MAX_REPAIRS:
                    # 偶发空回复只影响本批。连续无有效回复、限流或超时均提前停止。
                    if err.delay or invalid_batches:
                        raise
                    invalid_batches += 1
                    failed.update({job["key"]: err.message for job in batch})
                    return {}
                check(not stop.wait(err.delay), "已停止主题解读。", 409)
                repaired.add(("batch", len(repaired)))
                message = "AI 正在补读未成功返回的主题批次"
        expected = {g["key"]: g for g in batch}
        rows = {}
        for row in answer:
            key = row.get("key")
            if isinstance(key, str) and key in expected:
                # 重复编号无法可靠归属，只补正该主题。未知编号永不进入展示或草稿。
                rows[key] = None if key in rows else row
        analyzed = {}
        issues = {}

        def validate(job, row):
            key = job["key"]
            check(row is not None, "主题编号重复或遗漏，请按输入编号输出一次。", 502)
            items = job.get("items") or members[key]
            # 中间层只拿到部分摘要，原始批和最终稿才核对所对应的全部时限。
            analyzed[key] = _analysis(row, items, check_limits=not (partial and "sections" in job))

        for key, job in expected.items():
            try:
                validate(job, rows.get(key))
            except UserError as exc:
                issues[key] = exc.message
        # 先核对同批全部结果并提交，再请求补正，避免中断或断网时丢失有效主题。
        if analyzed and not partial:
            analyses.update(analyzed)
            checkpoint()
        for key, reason in issues.items():
            if not allow_retry or key in repaired or len(repaired) >= MAX_REPAIRS:
                failed[key] = reason
                continue
            repaired.add(key)
            job = expected[key]
            # 只发送本主题原始资料和校验说明，不复述错误回包。
            prompt = _write_prompt([job]) + "\n请仅按本次输入重新生成该主题的完整 JSON。重点纠正以下问题。\n" + reason
            try:
                retry = _request(provider, stop, progress, "AI 正在补正未通过校验的条款",
                                 prompt, dict(stage="synthesis", title=title, groups=[job]))
            except RecoverableReply as exc:
                # 超时和限流须停止，防止故障期间继续向服务方发起后续批次。
                if exc.delay:
                    raise
                failed[key] = exc.message
                continue
            try:
                check(len(retry) == 1 and retry[0].get("key") == key, "补正主题与原主题不一致。", 502)
                validate(job, retry[0])
            except UserError as exc:
                failed[key] = exc.message
                continue
            if not partial:
                analyses[key] = analyzed[key]
                checkpoint()
        return analyzed

    # 超长单个主题先各段归纳，再由模型整合为一个主题，不能截掉尾部条件或直接拆为多个标题。
    for job in jobs:
        if job["key"] in analyses or len(dumps(job)) <= DETAIL_SIZE:
            continue
        key, name = job["key"], job["title"]
        field, pieces = "items", job["items"]
        while len(pieces) > 1:
            chunks = list(batches(pieces, len(pieces), DETAIL_SIZE))
            if len(chunks) == 1:
                break
            if field != "items" and len(chunks) >= len(pieces):
                failed[key] = "主题内容过长，请按章节分别处理。"
                break
            condensed = []
            for n, chunk in enumerate(chunks, 1):
                partial = {"key": key, "title": name, field: chunk}
                message = f"AI 正在整合条款依据（{n}/{len(chunks)}）"
                part = write([partial], message, partial=True).get(key)
                if not part:
                    break
                # 只传入本段归纳的业务事实，最终稿重新统筹风险、操作和检查建议。
                condensed.append(
                    {k: v for k, v in part["detail"].items() if k not in ("steps", "control", "redFlags", "method")}
                )
            if key in failed:
                break
            field, pieces = "sections", condensed
        if field == "sections" and key not in failed:
            del job["items"]
            job["sections"] = pieces

    remaining = [job for job in jobs if job["key"] not in analyses and job["key"] not in failed]
    # 并行只涉及独立的模型请求。校验、补正预算和草稿保存仍由一个线程串行处理。
    parallel = getattr(provider, "fast_reading", False) and len(remaining) > 1
    size = min(PER_BATCH, ceil(len(remaining) / 3)) if parallel else PER_BATCH
    queue = list(batches(remaining, size, DETAIL_SIZE))
    if parallel:
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="catalog") as pool:
            for offset in range(0, len(queue), 3):
                check(not stop.is_set(), "已停止条款归纳。", 409)
                if progress:
                    progress(f"AI 正在生成条款五维解读，已完成 {len(analyses)} / {len(jobs)} 条")
                futures = {
                    pool.submit(_request, provider, stop, None, "", _write_prompt(batch),
                                dict(stage="synthesis", title=title, groups=batch)): batch
                    for batch in queue[offset:offset + 3]
                }
                # 一批断网或限流时不再补发，但要收齐已在途的结果，避免下次重读成功条款。
                error = None
                for future in as_completed(futures):
                    check(not stop.is_set(), "已停止条款归纳。", 409)
                    try:
                        write(futures[future], "", first=future, allow_retry=error is None)
                    except UserError as exc:
                        if stop.is_set():
                            raise
                        error = error or exc
                if error:
                    raise error
    else:
        for n, batch in enumerate(queue, 1):
            write(batch, f"AI 正在整合五维解读（{n}/{len(queue)}）")
    check(not stop.is_set(), "已停止主题解读。", 409)
    if failed:
        key, issue = next(iter(failed.items()))
        name = next(job["title"] for job in jobs if job["key"] == key)
        raise RecoverableReply(f"已保留 {len(analyses)}/{len(jobs)} 条 AI 归纳，{len(failed)} 条待补充。"
                               f"「{name}」{issue}")
    return [
        dict(
            title=job["title"],
            ids=[origins[r["id"]] for r in members[job["key"]]],
            **analyses[job["key"]],
        )
        for job in jobs
    ]
