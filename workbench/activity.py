"""Read-only questions about the local catalog. Never infer an upload from a document date."""

from __future__ import annotations

import calendar
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta

from .util import UserError, check

CATEGORIES = {
    "external": "外规", "internal": "内规", "penalty": "处罚材料",
    "tasks": "任务附件", "gaps": "差异资料", "outputs": "交付资料",
}
TYPES = {
    "external": r"外规|监管(?:规章|文件|办法|制度)|外部(?:制度|法规)",
    "internal": r"内规|内部制度|行内制度|规章制度|本行制度",
    "penalty": r"处罚(?:资料|文件|决定书|材料)|罚单",
    "tasks": r"任务附件|整改证明|补充材料|证明材料",
    "gaps": r"差异(?:资料|文件|材料)",
    "outputs": r"交付(?:资料|文件|件|物)",
}
UPLOAD = re.compile(r"上传|上傳|传上|传入|传过|传了|传的|传没|传啥|传给|传完|传进|给你发|给了?你.{0,5}(?:啥|什么|哪些|文件|资料)|放了.{0,5}进来|丢[进到给了]|导了|导的(?:东西|资料|文件|文档)|导入|导进|入库|存入|录入|添加|新增|收录|发给你|放进|上载|提交了|(?:我的|本机|工作区)资料库")
DOC = re.compile(r"资料|材料|文件|文档|附件|原件|内规|外规|规章|制度|PDF|DOCX|WORD|清单|文献", re.I)
LIST = re.compile(r"哪[些个几一份天]|都[有是]|什么|啥|多少|几[份个条天项点]|有没|是否|一共|总共|清单|目录|最近|最后|最新|列表|列[出下举个]|列一|记录|查[找看下询]|盘点|统计|数量|名称|名字|时间|哪天|日期|明细|显示|找出|给我看|一览|看一看|看看|找下|找一下|找找|有.*吗|^有|发了|传了|给我列|哪儿|那些|那份|了吗|呢$")
# Content questions and writing requests still go to the normal retrieval/model path.
CONTENT = re.compile(r"内容|讲[的了]|写[的了过]|说[的了]|讲什么|写什么|说什么|概括|摘要|总结(?!.*(?:上传记录|文件清单|数量))|提炼|解读|要求|义务|要点|分析|整改建议|风险|差距|对照|比较|比对|对比|起草|改写|翻译|根据|解释|归纳|生成|做成|做个|转成|写成|帮我写|编写|冲突|合规|覆盖率|修订建议|适用|有效期|生效|失效|发布日期|保存多久|包括|包含|提到|涉及|提及|说到|重点|区别|不同|分组|分成|分类|说明|做成|描述|整理成|形成|判断|算一下|需要修改|哪些要|优先|保留几|留存几|需要的|有没有写|查阅|解决|怎么|如何|流程|步骤|为什么|为何|失败|无法|报错|不支持")
DAY_WORD = r"(?:大前天|前天|昨天|昨[日晚上]|今[天日早晚上]|明[天日]|刚刚|刚才|当日|当天|本周|这周|上[一]?周|本月|这个月|上个?月|本年|今年|去年|近[零〇一两二三四五六七八九十百\d]+[日天周月年])"
MONTH_DAY = re.compile(r"(?<![A-Za-z0-9.])(?:(\d{4})[年./-])?(\d{1,2})[月./-](\d{1,2})(?:日|号)?(?![\d.])")
SMALL = "零一二三四五六七八九"
ARTICLE = re.compile(r"第\s*([一二三四五六七八九十百千万零〇两\d]+)\s*条(?!记录|资料|文件|文档)")


def number(s):
    if s.isdecimal():
        return int(s)
    s = s.replace("两", "二").replace("〇", "零")
    if not s or len(s)>12:
        return -1
    if all(c in SMALL for c in s):
        return int("".join(str(SMALL.index(c)) for c in s))
    total = 0
    digit = None
    for char in s:
        if char in SMALL:
            digit = SMALL.index(char)
        elif char in "十百千万":
            total += (1 if digit is None else digit)*(10**("十百千万".index(char)+1))
            digit = None
        else:
            return -1
    return total+(digit or 0)


def article_number(text):
    match=ARTICLE.search(text)
    return number(match[1]) if match else None


def article_matches(part, requested):
    head=ARTICLE.match(part.lstrip())
    return bool(head and number(head[1])==requested)


def iso_local(value):
    if not isinstance(value, str) or not value:
        return ""
    try:
        # Older imports without an offset are already local wall time.
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().isoformat(timespec="seconds")
    except (ValueError, OSError, OverflowError):
        return ""


def time_window(q, today):
    """Inclusive local-calendar window. An absent window means all available dates."""
    def day(year, month, day):
        try:
            return date(year, month, day)
        except ValueError:
            raise UserError("日期不存在，请核对年月日。") from None

    def pair(start, end):
        check(start <= end, "起始日期不能晚于结束日期。")
        return start.isoformat(), end.isoformat()

    normalized = re.sub(r"[零〇一二两三四五六七八九十]{1,3}(?=月|号|日|天|周)", lambda m: str(number(m[0])), q)
    dates = []
    for match in MONTH_DAY.finditer(normalized):
        y, m, d = match.groups()
        dates.append(day(int(y or today.year), int(m), int(d)))
    if not dates:
        for match in re.finditer(r"(?<!\d)(\d{1,2})(?:日|号)(?![内前后])", normalized):
            if re.search(r"(?:近|过去|最近)$", normalized[:match.start()]):
                continue
            dates.append(day(today.year, today.month, int(match[1])))
    if dates:
        if len(dates)==1 and re.search("以来|至今|至今日|到今天", q):
            return pair(dates[0], today)
        return pair(dates[0], dates[-1])
    for label, delta in (("大前天",3),("前天",2),("昨天",1),("昨日",1),("昨晚",1),("昨早",1),
                         ("今天",0),("今日",0),("今早",0),("今晚",0),("刚才",0),("刚刚",0),("明天",-1)):
        if label in q and not (label=="前天" and "前天" not in q.replace("大前天","")):
            dates.append(today-timedelta(days=delta))
    if dates:
        return pair(min(dates), max(dates))
    if m := re.search(r"(?:近|过去|最近|这)([一两二三四五六七八九十\d]{1,4})个?(日|天|周|月|年)", q):
        n = number(m[1])
        check(1 <= n <= 3660, "请给出有效的时间范围。")
        if m[2] in ("日","天","周"):
            return pair(today-timedelta(days=n*(7 if m[2]=="周" else 1)-1), today)
        y, mo = divmod(today.year*12+today.month-1-n*(12 if m[2]=="年" else 1), 12)
        check(y >= 1, "请缩短时间范围。")
        return pair(day(y, mo+1, min(today.day,calendar.monthrange(y,mo+1)[1]))+timedelta(days=1), today)
    if m := re.search(r"(这|本|上一?)(?:周|星期|礼拜)",q):
        start = today-timedelta(days=today.weekday()+(7 if m[1].startswith("上") else 0))
        return pair(start, min(today,start+timedelta(days=6)))
    if m := re.search(r"(上个?|本|这个?)月|(?:(\d{4})年)?(\d{1,2})月",normalized):
        if m[1]:
            y, month = divmod(today.year*12 + today.month - 1 - int(m[1].startswith("上")),12)
            month += 1
        else:
            y, month = int(m[2] or today.year), int(m[3])
        start = day(y, month, 1)
        return pair(start,day(y,month,calendar.monthrange(y,month)[1]))
    if m := re.search(r"(今年|去年|本年|\d{4}年)",q):
        y = int(m[1][:-1]) if m[1][0].isdigit() else today.year-int(m[1]=="去年")
        return pair(day(y,1,1),day(y,12,31))
    return "", ""


_POSITION = re.compile(r"第\s*([零一二三四五六七八九十百两\d]+)\s*(?:份|篇|条(?:记录|资料|文件|文档)|个(?:文件|文档|资料|材料|办法|制度|外规|内规))")
_CATALOG_FIELD = re.compile(
    r"(?:入库|上传|导入|录入|添加)(?:的)?(?:时间|日期|时刻|顺序)|(?:什么时候|哪天|几号|何时|几点|哪一天).{0,6}(?:上传|入库|导入|添加|传的|录入)|"
    r"哪个板块|属于.{0,3}(?:板块|模块|类别|类型)|名字|文件名|原文件名|标题|分别叫什么|是内规还是外规|下一页|上一页|翻页|继续列")
_NEW_TOPIC = re.compile(
    r"(?:T|TASK|G|R)[\-－]?\d+|当前任务|待办|任务清单|任务进度|哪些任务|未完成任务|待核对|优先级|"
    r"换[个一]话题|另外一个问题|换个问题|不看(?:这份|资料|文件|原文)|先放下|回到(?:项目|任务|本页)|"
    r"不谈(?:这个|这个文件|刚才)|先不谈|与.{0,5}无关|^你好|^你能做什么|^你是谁", re.I)


def reading_plan(text, prior, reading):
    """A displayed document remains active without requiring keyword templates.

    A follow-up about its meaning may contain dates, quoted terms or words
    such as '公司账户' that are not filename or upload filters.
    """
    refs = list(prior.get("refs", []))
    if not (refs or reading) or _NEW_TOPIC.search(text):
        return None
    describes_text = ARTICLE.search(text) or re.search(
        r"总结|提炼|比较|差异|解读|适用|为什么|翻译|原文|原句|逐字|更正|改写|"
        r"(?:不用|不要|别|不必|删掉|去掉|省略|不).{0,5}(?:标题|文件名|名字|名称)", text)
    if _CATALOG_FIELD.search(text) and not describes_text:
        return None
    mentions = list(_POSITION.finditer(text))
    plural = bool(re.search(r"[这那](?:几|些|两|多)(?:份|篇|文件|材料|资料|外规|制度|办法)|以上各份|这批资料|两份(?:都|分别|一起|对比|相比)|上述文件|上面(?:的|列出的)(?:文件|材料|两份|几份)|两份.{0,5}(?:区别|比较|差异|相同|不同)", text)
                  or not reading and "它们" in text)
    other = re.search(r"另(?:外一|一)份|前者|后者|最后一份|首份|头一份|上一份|下一份", text)
    doc = bool(mentions or other or plural or re.search(r"(?:这一?|那一?)份|该文件|该办法|这篇|那篇", text))
    if (UPLOAD.search(text) or re.search(r"什么叫上传|怎么上传|入库记录|文件清单|上传清单|(?:再|重新)列|今天有哪些|昨天有哪些", text)) and not (doc and CONTENT.search(text)):
        return None
    if re.fullmatch(r"(?:那|换成|再查|看看|只看)?(?:"+DAY_WORD+r"|内规|外规|处罚材料|全部资料|所有文件|PDF|WORD|DOCX)[呢吗啊呀的?？!！。]*", text, re.I):
        return None
    if not reading and not doc:
        return None
    if not reading and not mentions and not other:
        if not CONTENT.search(text) and not ARTICLE.search(text) and not re.search(
                r"能否|能不能|行不行|对不对|可以吗|吗[?？。]*$|介绍|说说|看一下|规定|依据|哪一条|啥意思|讲讲", text):
            return None
    if re.search(r"几份|多少份|清单|数量|哪几份|只看(?:外规|内规)|按(?:照)?(?:类型|板块|时间)", text) and not CONTENT.search(text) and not describes_text:
        return None
    # A first ordinal can refer only to a list that was actually shown. Do not
    # silently renumber a single file if the original list is no longer available.
    check(refs or not (mentions or other), "原清单已过期，请先重新列出资料再按序号选择。")
    positions = list(dict.fromkeys(number(m[1]) for m in mentions))
    if other and not positions:
        name = other[0]
        if name in ("上一份", "下一份"):
            check(len(reading) == 1 and reading[0] in refs, "请先指定清单中的一份资料。")
            positions = [refs.index(reading[0]) + (2 if name == "下一份" else 0)]
        elif name in ("另一份", "另外一份"):
            check(len(refs) == 2 and len(reading) == 1 and reading[0] in refs, "请指出要看清单里的第几份。")
            positions = [2 - refs.index(reading[0])]
        elif name in ("前者", "后者"):
            check(len(refs) == 2, "请指定要看清单的第几份。")
            positions = [1 if name == "前者" else 2]
        else:
            positions = [len(refs) if name == "最后一份" else 1]
    if not positions and reading and not plural:
        refs = list(reading)
    if not refs:
        return None
    return dict(start="", end="", kinds=[], period="", content=True, latest=False, term="", suffix="",
                countOnly=False, ordinal=positions[0] if positions else None, previous=refs,
                ordinals=positions, limit=0, byType=False, ascending=False, usePrevious=True,
                filenames=False, recent=False, offset=0, reading=True)


def plan(question, previous=None):
    """Identify a catalog operation from its subject, dates and requested fields."""
    q = re.sub(r"\s+", "", unicodedata.normalize("NFKC", question))
    today = date.today()
    # The same filters handle natural variants, with no list of required question templates.
    if re.search(r"\b(?:upload(?:ed|s)?|import(?:ed|s)?)\b",question,re.I):
        if re.search(r"\b(?:how do|how can|where can|can i|why|error|failed|fail|should|need to)\b",question,re.I):
            return None
        if not re.search(r"\b(?:what|list|show|how many|which|when)\b",question,re.I):
            return None
        q="上传了什么"+q
        for word,term in (("today","今天"),("yesterday","昨天"),("this week","本周"),("last week","上周"),
                          ("this month","本月"),("last month","上月"),("latest","最新")):
            if word in question.casefold():
                q += term
        if re.search(r"\b(?:content|analy[sz]e|summari[sz]e|about|contain|mention|explain|findings|compare)\b",question,re.I):
            q += "内容"
    prior = (previous or {}).get("inventory") or {}
    previous_q = (previous or {}).get("question","")
    reading = (previous or {}).get("readRefs") or []
    if re.fullmatch(r"(?:请|问|你知道|告诉我|帮我查下|一下)*(?:现在|此刻|北京|本地|当前|本机)(?:时间|是|的)*(?:几点(?:几分)?|时间)[吗呢了啊?？!！。]*",q):
        return dict(clock=True,time=True)
    if re.fullmatch(r"(?:请|帮我|告诉我|你知道|你知不知道|请问|问一下)*(?:今天|今日|现在|当前|本机|系统)(?:是|的)?(?:哪一天|哪天|几号|几月几[日号]|几几年几月几[日号]|星期几|周几|什么日子|日期|什么日期|多少号|哪年哪月哪天)(?:[,，、]?(?:星期|周)几)?[吗呢呀啊?？!！。]*",q):
        return dict(clock=True)
    # The two sample files are seeded at start-up, not uploaded by the visitor.
    # Derive origin from stored metadata. A filename containing “示例” proves nothing.
    subject = re.sub(r'[《“「"]([^》”」"]{1,140})[》”」"]', "", q)
    sample = re.search(r"(?:内置|自带|示例|演示|样例)(?:的|资料|文档|文件|外规|内规|材料|呢|有哪些|有几|清单|$)", subject)
    hide_samples = re.search(r"(?:不含|不算|去掉|排除|别算|不要|不包括).{0,4}(?:内置|自带|示例|演示|样例)", subject)
    include_samples = re.search(r"(?:加上|包含|包括|算上|连同).{0,4}(?:内置|自带|示例|演示|样例)", subject)
    if sample and (LIST.search(subject) or subject.startswith(("只看", "那", "看看"))):
        q += "资料库清单"
    if focused := reading_plan(q, prior, reading):
        return focused
    if _NEW_TOPIC.search(q) and not UPLOAD.search(q):
        return None
    if re.search("什么叫|什么是|什么意思|能不能|上传了没成功|写作|提醒.*(?:上传|导入)|写(?:一|个|封)|通知.*(?:上传|导入)|上传(?:格式|限制|上限|方式|大小|入口|不了|按钮)|能上传|可以上传|上传到哪|去哪.*上传|我该上传|要上传|需要上传|应该上传|上传前|将要上传|支持.*格式|怎么.*上传|删除|移除|发邮件",q):
        return None
    kinds = [k for k, pattern in TYPES.items() if re.search(pattern,q)]
    touched = bool(UPLOAD.search(q))
    dates = bool(re.search(DAY_WORD,q) or MONTH_DAY.search(q) or re.search(r"\d+(?:号|日|月|年)|(?:星期|礼拜)|[一二三四五六七八九十]+月",q))
    list_like = bool(LIST.search(q) or re.search("有没有|没传|传没传|传过.*吗|传了.*没|传的.*有哪些|有几|了没|哪一批|盘一盘|整理一下|^一共|看下|最近|刚[才刚]",q))
    content = bool(CONTENT.search(q))
    pointer = re.search(r"(?:第([零一二三四五六七八九十两\d]+)|最[后近新](?:的)?(?:那)?(?:一)?|这|那)(?:个|份|条|篇|[几两二三四五六七八九十0-9]份|些)|其中|它们|上面(?:的|列)|上述|刚列|刚才那[几两]份",q)
    # A short follow-up after viewing a document may refer to it, or to
    # a different item in the preceding list. Never use a page-wide search
    # for an explicit “它” or “第二份” in this situation.
    field_lookup=bool(re.search(
        r"(?:上传|入库|导入|添加|录入)(?:的)?(?:时间|日期|时刻)|(?:什么时候|哪天|几号|何时|几点|哪一天).{0,6}(?:上传|入库|导入|添加|传的|录入)|"
        r"(?:什么|哪个|哪一|哪种|属于)(?:个)?(?:板块|模块|类别|类型)|文件名|原文件名|是内规还是外规",q))
    reading_follow = bool(reading and (not touched or field_lookup) and not dates and not re.search(r"(?:T|TASK|G|R)[\-－]?\d+|当前任务|待办|任务清单",q,re.I) and (
        pointer or re.search(r"^(?:那|请|所以|那么|请问|再|还有|说说|解释下|帮我|总结下)*(?:它|其\b|该文|该制度|该办法|这条规定|原文|适用范围|适用对象|重点|例外|具体要求|生效日期|主要内容|哪一条|第[一二三四五六七八九十\d]+条)",q)))
    if (reading_follow or (prior or touched) and ARTICLE.search(q)) and not re.search(
            "上传时间|什么时候传|哪个板块|文件名|名称|名字|标题|清单|哪天传|是内规还是外规",q):
        content = True
    continued = bool(reading_follow or prior and (pointer or (len(q) <= 36 and (
        dates or kinds or re.search("哪[些个几一份天]|多少份|几份|何时|文件名|分别叫什么|文件清单|PDF|DOCX|WORD|TXT|MD",q,re.I) or
        re.search(r"^(?:其中|那|再列|还有吗|具体|都|分别|列|换成|按|展开|只看|全部|显示|剩下|上一页|下一页|继续列)",q)))))
    # A complete new question supplies its own filters. Carry filters only in an
    # elliptical follow-up or a reference to a displayed result.
    if touched and not pointer and not reading_follow and not re.search(r"^(?:其中|它们|同样条件|按刚才|还是按|其他条件不变|接着查)",q):
        continued = False
    if not touched and not pointer and not reading_follow and re.search("^(?:请问|那|你知道)?(?:什么是|为什么|怎么|如何|能不能|你会|你是|我想|帮我写)",q):
        return None
    if not continued and previous_q and UPLOAD.search(previous_q) and re.fullmatch(r"(?:那|换成|再查|看看)?"+DAY_WORD+r"[呢吗啊呀的?？!！。]*",q):
        continued = True
    if not (touched or continued or (DOC.search(q) and list_like and
            (dates or re.search("我|本机|项目|系统|库里|工作区|共有|一共|最近|最后|最新|在库|现有|多少份|几份|都有哪些|清单|文件列表|资料列表",q)))):
        return None
    if not (continued or list_like or (touched and (dates or re.fullmatch(r"(?:我的|本机)?(?:已)?(?:上传|导入|入库)(?:的|过的)?(?:文件|文档|资料|材料|附件)(?:清单|列表|记录)?[呢?？]?",q)))) or len(q)>240:
        return None
    if re.search(r"(?:T|TASK|G|R)[\-－]\d+",q,re.I) and not touched:
        return None
    if re.search("哪些任务|任务进度|什么任务|几个项目|多少项目|提问|什么问题|问过|处罚趋势|谁负责|几条差异",q) and not (touched or pointer):
        return None
    if re.search(r"(?:叫|名称|名[称字]|标题|文件名).{0,3}(?:包含|含有|带有|含)",q):
        content = False
    if re.search("只(?:要|给|说|报|回答|显示|告诉我)(?:总数|数字|数量|份数)|不用列|不要列|别列|不列文件名",q):
        count_only = True
    else:
        count_only = False
    if content and re.search("上传(?:失败|不了)|失败|报错|不支持|怎么上传|如何上传|为什么.*上传",q):
        return None
    if continued and pointer and re.search("概况|什么意思|是什么|介绍|细节|解释|看一下|给我看看|说说|用途",q) and not re.search("最近|最新|名字|名称|标题|文件名|哪[些份个]",q):
        content = True
    if field_lookup and not re.search(r"对比|比较|总结|哪些包含|解读|提炼|差异|解释|翻译|按照.+写",q):
        content=False
    if content and not (touched or reading_follow or continued and pointer or (dates and DOC.search(q))):
        return None
    no_titles=re.sub(r'[《“「"]([^》”」"]{1,140})[》”」"]',"",q)
    lo, hi = time_window(no_titles,today)
    if continued and not lo and not re.search("全部日期|所有日期|不分时间|不限制日期|从来|历史|总共|所有时间|全部上传",q):
        lo,hi = prior.get("start",""),prior.get("end","")
    if not kinds and continued and not re.search("全部类型|所有类型|所有资料|所有文件",q):
        kinds = prior.get("kinds",[])
    if "制度" in q and "外规" not in q and "内规" not in q and "内部制度" not in q and not kinds:
        if re.search("几份制度|什么制度|哪些制度|制度文件",q):
            kinds = ["internal"]
    target = re.search(r"[《“「\"]([^》”」\"]{2,140})[》”」\"]",q)
    period = ("am" if re.search("上午|(?<!最)早上|今早|昨早",q) else
              "evening" if re.search("晚上|昨晚|今晚",q) else "pm" if "下午" in q else "")
    term=target[1] if target else ""
    if not term:
        m = re.search(r"(?:文件名|名称|标题|名字)(?:中|里)?(?:包含|含有|里有|带有|含|带|是|叫)([^?？,，。]+?)(?:的(?:文件|材料|资料|有|那)|吗|[?？。]|$)",q)
        if not m:
            m = re.search(r"(?:有关|关于|与|跟|和)([^?？。]{2,24}?)(?:相关|有关|方面)?的(?:内规|外规|制度|文件|材料|资料|[?？]|$)",q)
        if not m:
            m = re.search(r"(?:传过|上传过|导入过|那份|那一份|几份含|资料里有)([^?？。]{2,20}?)的?(?:内规|外规|制度|文件|材料|资料)",q)
            if m and re.search(r"什么|啥|哪些|哪[一个几]|多少|几份|几个|新[的]?|所有|今天|昨天|刚[才刚]|^的|过的|监管|[年月日号]|[a-zA-Z]{2,5}$",m[1]):
                m=None
        if m and not (continued and pointer and re.match("第.{1,4}(?:份|个|条|篇)",m[1])):
            term=m[1]
    ext = re.search(r"(?<![A-Za-z])(?:pdf|docx?|txt|md|word)(?![A-Za-z])",no_titles,re.I)
    suffix=(ext[0].lower() if ext else "")
    if suffix in ("word","doc"):
        suffix="docx"
    if continued and not re.search("所有文件|全部标题|全部文件|全部类型|全部资料|不限格式",q):
        term=term or prior.get("term","")
        suffix=suffix or prior.get("suffix","")
        if not dates:
            period=period or prior.get("period","")
    refs = prior.get("refs",[]) if continued else []
    ordinals = []
    if pointer and prior:
        # 文件的序号与正文条号分开。“第一份的第二条”只选一份文件。
        ordinals = list(dict.fromkeys(number(v) for v in re.findall(
            r"第([零一二三四五六七八九十百两\d]+)(?:个|份|篇|条(?:记录|资料|文件|文档))",q)))
    if not ordinals and prior and not touched and re.search("最后一(?:个|份|条记录|篇)",q):
        ordinals = [len(refs)]
    ordinal = ordinals[0] if ordinals else None
    if reading_follow and not ordinals and not re.search("这[几两些]|它们|这两|上述|上面|清单|都有哪些|第一份",q):
        refs = reading
    by_type=bool(re.search(r"按(?:照)?(?:类型|类别|板块|种类|内外规)|分(?:类型|类别|板块|内外规)",q))
    ascending=bool(re.search("最早|从早到晚|由早到晚|正序|升序|从旧到新",q))
    limit=0
    if bound:=re.search(r"(?:最近|最新|最早|最后|前|只(?:要|列|看|显示))(?:一共)?[我你]?(?:上传|入库|导入|收到|录入|添加|传|放进来)?(?:了|的|过|过的|那|前|第)?([一二三四五六七八九十两\d]{1,3})(?:份|个|篇|条)",q):
        limit=number(bound[1])
    latest = bool(not ordinal and re.search(r"(?:最后|最新|刚刚|最近)(?:的)?(?:一次|一份|一个|那份|那一份)|上次|上回|刚刚的文件|刚才那份|最新上传的是什么",q))
    origin = prior.get("origin", "") if continued else ""
    if hide_samples or (not sample and re.search(
            r"上传|上傳|上载|传[了过给进的上入]|导入|导了|导进|给你发|发给你|我.{0,5}(?:入库|添加|录入|放进|提交)|我自己", subject)):
        origin = "uploads"
    elif include_samples or re.search("所有资料|全部资料|所有文件|全库", subject):
        origin = ""
    elif sample:
        origin = "demo"
    return dict(start=lo,end=hi,kinds=kinds,period=period,content=content,latest=latest,origin=origin,
                term=term, suffix=suffix, countOnly=count_only, ordinal=ordinal,
                previous=refs, ordinals=ordinals, limit=limit, byType=by_type, ascending=ascending,
                usePrevious=bool(reading_follow or continued and pointer and not dates and prior), filenames=bool(re.search("文件名|原名|源文件",q)),
                recent=not lo and not latest and bool(re.search("最近|最新|近期",q)),
                offset=prior.get("offset",0)+30 if continued and re.search("下[一]?页|剩下的|接着列|继续列",q) else 0)


def match(files, query, question):
    entries = []
    if query.get("clock"):
        return entries
    refs = query["previous"]
    if indices := query.get("ordinals"):
        check(all(1 <= i <= len(refs) for i in indices), "上一份清单里没有这个序号，请按列出的编号选择。")
        refs = [refs[i-1] for i in indices]
    for doc in files:
        if doc.get("format") or (doc.get("verification") or {}).get("fromVersion"):
            continue
        if (query["usePrevious"] and doc["id"] not in refs or
            query["kinds"] and doc["module"] not in query["kinds"]):
            continue
        title = doc.get("title","")
        name = doc.get("filename","")
        if query.get("suffix") and not name.casefold().endswith("."+query["suffix"]):
            continue
        if query["term"] and query["term"].casefold() not in (title+" "+name).casefold():
            continue
        stamp = iso_local(doc.get("created"))
        d = stamp[:10]
        if query["start"] and not query["start"] <= d <= query["end"]:
            continue
        if query["period"]:
            if not stamp:
                continue
            hour = int(stamp[11:13])
            if ("am" if hour < 12 else "pm" if hour < 18 else "evening") != query["period"]:
                continue
        entries.append((stamp, doc))
    exact = [(stamp,doc) for stamp,doc in entries if any(v and len(v)>2 and v in question
             for v in (doc.get("title",""),doc.get("filename","")))]
    entries = sorted(exact or entries,key=lambda pair:pair[0],reverse=not query.get("ascending"))
    if query["latest"] and entries:
        entries = [v for v in entries if v[0]==entries[0][0]] if "次" in question else entries[:1]
    if query.get("usePrevious") and (indices or query.get("reading")):
        entries.sort(key=lambda item:refs.index(item[1]["id"]))
    if query.get("limit"):
        entries=entries[:query["limit"]]
    if query.get("byType"):
        entries.sort(key=lambda item:list(CATEGORIES).index(item[1]["module"]))
    return entries


def response(q, query, items, scope):
    """Return a catalog answer with clickable metadata, without sending any text to a model."""
    today = date.today()
    if query.get("clock"):
        answer = f"今天是 {today.isoformat()}，星期{'一二三四五六日'[today.weekday()]}。"
        if query.get("time"):
            answer += "本机时间 "+datetime.now().strftime("%H:%M")+"。"
        return dict(q,mode="local",model="本机日期",answer=answer,
                    action="none",citations=[],notice="按本机日历计算，未调用模型。")
    start, end = query["start"],query["end"]
    label = "、".join(CATEGORIES[k] for k in query["kinds"]) or "资料"
    if query.get("suffix"):
        label=query["suffix"].upper()+" "+label
    if query["term"]:
        label = "标题或文件名含“"+query["term"]+"”的"+label
    when = ("最近一次" if query["latest"] else "目前") if not start else (
        ("今天（"+start+"）" if start==today.isoformat() else
         "昨天（"+start+"）" if start==(today-timedelta(days=1)).isoformat() else start)
        if start==end else f"{start} 至 {end}")
    when += {"am":"上午","pm":"下午","evening":"晚上"}.get(query["period"],"")
    count = len(items)
    counts = Counter(doc["module"] for _,doc in items)
    detail = "、".join(f"{name} {counts[k]} 份" for k,name in CATEGORIES.items() if counts[k])
    if count:
        lead = f"{when}共收录 {count} 份{label}。"
        if start and start!=end and (date.fromisoformat(end)-date.fromisoformat(start)).days<=6:
            by_day = Counter(stamp[:10] for stamp,doc in items)
            first = date.fromisoformat(start)
            lead += "\n" + "、".join(f"{d[5:]} 有 {by_day[d]} 份" for d in
                        ((first+timedelta(days=i)).isoformat() for i in range((date.fromisoformat(end)-first).days+1))) + "。"
        if query["latest"]:
            lead = f"最近一次入库时间为 {items[0][0][:16].replace('T',' ')}，共 {count} 份{label}。"
        elif query.get("limit"):
            order="最早" if query.get("ascending") else "最新"
            lead=f"{when}的入库记录，列出{order}的 {count} 份{label}。"
        if len(counts)>1:
            lead += "\n"+detail+"。"
    else:
        lead = f"{when}没有{('新入库的' if start else '符合条件的')}{label}（0 份）。"
    offset = min(query["offset"], max(0,(count-1)//30*30))
    shown = [] if query.get("countOnly") else items[offset:offset+30]
    if query.get("countOnly"):
        lead = str(count) if re.search("只.{0,4}数字|光给数字",q["question"]) else f"{when}共 {count} 份{label}。"
    lines, quotes = [], []
    for n,(stamp,doc) in enumerate(shown,offset+1):
        time = (stamp[11:16] if start==end and start else stamp[:16].replace("T"," ")) or "入库时间未记录"
        title = doc.get("filename") if query["filenames"] else doc.get("title")
        name = title or doc.get("title") or doc.get("filename") or "未命名资料"
        module = CATEGORIES[doc["module"]]
        lines.append(f"{n}. {name}　{module} · {time}")
        text = f"{module}《{doc.get('title') or name}》　入库时间 {stamp[:19].replace('T',' ') or '未记录'}"
        quotes.append(dict(ref=doc["id"],loc="入库记录",title=name,center=module,eid="S"+str(n),text=text,quote=text))
    if not query.get("countOnly") and query.get("excludedDemo"):
        lead += f"\n另有 {query['excludedDemo']} 份内置示例，未计入你的上传记录。"
    if count>30 and not query.get("countOnly"):
        lead += f"\n显示第 {offset+1}–{offset+len(shown)} 份。" + ("说「下一页」可继续查看。" if count>offset+30 else "")
    if start and end and start!=end:
        lead=lead.replace(end+"共", end+" 共")
    if not count and query.get("last") and not query.get("countOnly") and not query["usePrevious"]:
        last, number, breakdown = query["last"]
        lead += f"\n最近一次有资料入库是 {last}，当天共 {number} 份（{breakdown}）。"
    if query.get("origin") and query.get("demoPresent"):
        scope += " · " + ("自行上传" if query["origin"] == "uploads" else "内置示例")
    inventory = dict(start=start,end=end,kinds=query["kinds"],offset=offset,scope=scope,origin=query.get("origin",""),
                     term=query["term"],suffix=query.get("suffix",""),period=query["period"],
                     countOnly=query.get("countOnly",False),lastDay=query.get("last",[None])[0],
                     confirmScope=query.get("confirmScope",False),
                     refs=[doc["id"] for _,doc in items[:offset+30]], count=count, summary=lead)
    if query.get("confirmScope"):
        inventory["summary"] += "\n其中有资料在当前板块以外。要阅读全文，可选择清单里的文件继续问。"
        lines.insert(0,"以下为入库清单，尚未发送正文。")
    return dict(q,mode="local",model="本机记录",action="none",answer="\n".join([lead,*lines]),
                inventory=inventory,citations=quotes,
                notice=f"{scope} · 按入库时间统计当前保留的资料，未调用模型。")

def catalog(store, question, b, records, query):
    """Unscoped catalog questions may use local metadata across modules, never for AI retrieval."""
    if query.get("clock"):
        return [], "本机日期"
    by_page = bool(re.search("本页|当前板块|本板块|此模块|这个页面|本模块", question))
    if b.get("ids"):
        files = [r["data"] for r in records if r["type"]=="file"]
        scope = "已选资料"
    elif b.get("project"):
        project = next((r["data"] for r in records if r["type"]=="project"), None)
        linked = set(project["linked"]) if project else set()
        files = [d for d in store.state["files"].values()
                 if d.get("project")==b["project"] or d["id"] in linked]
        scope = "本项目"
    elif query.get("usePrevious") and query.get("previous") and query.get("content"):
        # A direct reference like “第二份” addresses the visible results, not unrelated page text.
        ids=set(query["previous"])
        files=[d for d in store.state["files"].values() if d["id"] in ids]
        scope="上轮清单"
    elif by_page or (query["content"] and b.get("quickLookup") is not True):
        files = [r["data"] for r in records if r["type"]=="file"]
        scope = "本板块" if b.get("module","home")!="home" else "全工作区"
    else:
        files = list(store.state["files"].values())
        scope = "全工作区"
    query["demoPresent"] = any(d.get("demo") for d in files)
    if query.get("origin") == "uploads":
        if not query.get("usePrevious") and not query.get("content"):
            query["excludedDemo"] = len(match(
                [d for d in files if d.get("demo")], dict(query, limit=0, latest=False), question))
        files = [d for d in files if not d.get("demo")]
    elif query.get("origin") == "demo":
        files = [d for d in files if d.get("demo")]
    entries = match(files,query,question)
    if query["content"] and scope!="上轮清单" and not query["usePrevious"] and b.get("mode")=="ai":
        allowed = {r["id"] for r in records if r["type"]=="file"}
        # An initial question from another page can discover metadata only.
        # The user sees the specific documents before asking to send their contents.
        if any(d["id"] not in allowed for _,d in entries):
            query["confirmScope"] = True
    if not entries and query["start"] and not query["usePrevious"]:
        other = match(files,dict(query,start="",end="",period="",ascending=False,limit=0,byType=False,latest=False),question)
        if other and other[0][0]:
            day = other[0][0][:10]
            kinds = Counter(d["module"] for stamp,d in other if stamp[:10]==day)
            split = "、".join(f"{label} {kinds[k]} 份" for k,label in CATEGORIES.items() if kinds[k])
            query["last"] = [day,sum(kinds.values()),split]
    return entries, scope

def literal_request(question):
    """Conservative, extractive-only requests. Explanations still go to the model."""
    if re.search(r"总结|概括|判断|为什么|哪[些个]区别|怎么理解|举例|怎么做|翻译|比[较对]|解释|什么意思|适用吗|条件是|如何|改写|白话|解读|分析|先.{0,3}再|并.{0,4}(?:说|写|讲|列)", question):
        return None
    literal = re.search(r'[“「『"]([^”」』"\n]{3,180})[”」』"]', question)
    if literal and re.search(r"逐字|哪一?条|第几条|原[文句话]|原封不动|搜一?下|写过|哪里.{0,3}写|有没有这句|能找到|一字不差", question):
        return dict(quote=literal[1])
    if len(ARTICLE.findall(question)) != 1 or re.search(r"第.{1,4}款|条(?:到|至)第|分别|第.{1,3}项|有没|能否|是否|会不会|哪[些个]|多少|几天|谁|给出建议", question):
        return None
    if re.search(r"原文|原句|原话|逐字|照抄|全文|^再来|^再看|^只[看给]|一字不差", question):
        return dict(article=article_number(question))
    return None


def literal_parts(parts, request):
    if "quote" in request:
        target = re.sub(r"\s+", "", request["quote"])
        if not target:
            return []
        values = [re.sub(r"\s+", "", p["text"]) for p in parts]
        start = "".join(values).find(target)
        if start < 0:
            return []
        found, next_pos = [], 0
        for part, text in zip(parts, values):
            cursor = next_pos
            next_pos += len(text)
            if next_pos > start and cursor < start + len(target):
                found.append(part)
        return found
    start = next((i for i,p in enumerate(parts) if article_matches(p["text"],request["article"])), None)
    if start is None:
        return []
    end = start + 1
    while end < len(parts):
        body = parts[end]["text"].lstrip()
        if ARTICLE.match(body) or re.match(r"第.{1,6}[章节编]|附录|附件", body):
            break
        end += 1
    return parts[start:end]


def literal_reply(q, record, request, turns):
    """All matches and absence claims are confined to the selected local text."""
    doc = record["data"]
    parts = doc["segments"]
    quote = request.get("quote")
    matches = literal_parts(parts,request)
    citations = []
    if not matches:
        term = f"连续原句“{quote}”" if quote else f"第{request['article']}条的原文"
        answer = f"《{doc['title']}》的已入库全文中没有找到{term}。"
        if quote:
            answer += "不能把这句话当作条文原话。"
            if re.search("你说的|你刚才|更正|你之前|你提到",q["question"]):
                claim = re.sub(r"\s+","",quote)
                if any(doc["id"] in t.get("readRefs",[]) and claim in re.sub(r"[\s*_~]", "", t["answer"])
                       for t in turns[-5:]):
                    answer += "我收回此前把这句话说成明文要求的表述。"
    else:
        answer = "\n".join(p["text"] for p in matches)
        if quote and not re.search(r"只(?:给|要|引)|仅(?:给|要)|原句即可",q["question"]):
            answer = matches[0]["loc"] + "\n" + answer
        for i,p in enumerate(matches,1):
            citations.append(dict(ref=doc["id"],sid=p.get("key"),eid=f"S{i}",title=doc["title"],
                                  center=CATEGORIES[doc["module"]],loc=p["loc"],text=p["text"],quote=p["text"]))
    if len(answer)>60000:
        answer = answer[:60000] + "\n\n原文较长，已展示前 6 万字。请打开资料核对完整条文。"
        citations = citations[:10]
    q["scope"].update(basis="本机全文核对",count=len(parts),total=len(parts),used=1,files=1)
    q.pop("contextNote",None)
    return dict(q,mode="local",model="本机全文核对",answer=answer,citations=citations,
                action="none",notice=f"已核对《{doc['title']}》全部 {len(parts)} 段。未调用模型。")
