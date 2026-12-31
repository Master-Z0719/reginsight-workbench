"""Generate a small deterministic, entirely fictional RegLens-style data feed.
Run from the package root. No network or access to any RegInsight workspace.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "模拟资料库"
DB_FILE = BASE / "RegLens-模拟监管处罚.sqlite3"
CSV_FILE = BASE / "RegLens-模拟监管处罚.csv"
COLUMNS = (
    ("case_id", "案件编号"),
    ("record_id", "记录编号"),
    ("company", "公司"),
    ("branch", "分行"),
    ("individuals", "被处罚个人"),
    ("target", "处罚对象"),
    ("institution", "机构类型"),
    ("province", "地区"),
    ("document_no", "文号"),
    ("facts", "违法违规事实"),
    ("risks", "合规风险点"),
    ("causes", "处罚案由"),
    ("sanctions", "处罚类型"),
    ("fine_yuan", "罚款金额（元）"),
    ("agency", "处罚机关"),
    ("published", "发布日期"),
    ("topic", "业务主题"),
    ("source", "数据标识"),
)
LABEL = "虚构演示"
BANKS = [
    ("云岛示范银行", "明湾支行", "城市商业银行", "浙江省", "明湾"),
    ("星屿示范农商行", "溪岸支行", "农村商业银行", "江西省", "溪岸"),
    ("银池模拟银行", "澄港分行", "股份制商业银行", "江苏省", "澄港"),
    ("青屿示范银行", "星浦支行", "城市商业银行", "广东省", "星浦"),
    ("晴川模拟农商行", "", "农村商业银行", "四川省", "晴川"),
    ("山岚示范银行", "云舟分行", "大型商业银行", "浙江省", "云舟"),
    ("木棉模拟银行", "碧湾分行", "股份制商业银行", "福建省", "碧湾"),
    ("新沐示范银行", "枫湾支行", "城市商业银行", "湖北省", "枫湾"),
]
# Cases from the newest 90-day period backwards. Each event may generate multiple decisions.
KINDS = [
    (
        "贷后异常跟进",
        "信贷管理｜运营管理",
        "贷后管理不到位｜风险预警处置不到位",
        (
            "发现贷款资金用途异常后未指定跟进责任人，处置超期。",
            "贷后异常上报留痕不完整，未登记接收人和复核结论。",
            "贷款风险预警未逐笔跟进，未明确处理时限。",
        ),
        (13, 4, 5, 3, 2, 3),
        True,
    ),
    (
        "贷后检查频次",
        "信贷管理",
        "贷款管理不到位",
        ("未按规定频次开展个人贷款贷后检查。", "贷后检查周期超期，未及时补查。"),
        (4, 5, 3, 2, 2, 1),
        False,
    ),
    (
        "检查记录归档",
        "信贷管理｜档案管理",
        "档案管理不到位",
        ("检查记录未按贷款编号归档，无法对应到单笔贷款。", "贷后检查资料缺少档案编号，归档索引有误。"),
        (2, 3, 1, 2, 1, 1),
        False,
    ),
    (
        "回执保存期限",
        "运营管理｜数据管理",
        "业务记录保存不完整",
        ("业务回执在规定保存期限届满前被清理。", "归档清理策略错误，电子回执及发送记录提前删除。"),
        (7, 2, 2, 3, 2, 1),
        True,
    ),
    (
        "回执重发登记",
        "运营管理",
        "流程管理不到位",
        ("电子回执发送失败，未记录重发结果。", "回执重发记录缺少原委托编号，无法回溯。"),
        (3, 3, 3, 2, 1, 1),
        False,
    ),
    (
        "贷款资金用途",
        "信贷管理｜授信管理",
        "贷款资金流向监控不到位",
        ("个人经营贷款资金用途核查不足，借款用途偏离合同约定。", "未核实受托支付交易背景，贷款资金出现回流。"),
        (8, 6, 5, 3, 3, 2),
        True,
    ),
    (
        "客户身份识别",
        "客户管理｜反洗钱",
        "客户尽职调查不到位",
        ("客户身份识别不完整，未记录核验结果。", "高风险客户身份资料未按期更新。"),
        (6, 4, 2, 4, 2, 1),
        False,
    ),
    (
        "监管数据报送",
        "监管报送｜数据管理",
        "统计数据不准确",
        ("统计口径变更后未同步更新监管报表，数据报送有误。", "监管报送复核遗漏，报表勾稽关系不符合要求。"),
        (3, 6, 4, 4, 1, 2),
        False,
    ),
    (
        "投诉处理时限",
        "消费者权益保护",
        "投诉处理不及时",
        ("客户投诉未按时答复，延期处理未告知客户。", "消费者投诉超期处理，回访记录不全。"),
        (2, 4, 2, 1, 1, 2),
        False,
    ),
    (
        "检查表编号",
        "档案管理｜运营管理",
        "表单记录不完整",
        ("检查表编号未按内部编号规范填写，索引检索困难。",),
        (1, 2, 1, 1, 1, 1),
        False,
    ),
]


def make_rows(anchor):
    events = []
    for i, (topic, tags, causes, facts, totals, major) in enumerate(KINDS):
        for p, n in enumerate(totals):
            for j in range(n):
                days = p * 90 + (j * 89 // n + (i * 7 + p * 3) % max(1, 84 // n))
                events.append((days, i, p, j, topic, tags, causes, facts[j % len(facts)], major))
    for number, (distance, i, p, j, topic, tags, causes, fact, severe) in enumerate(sorted(events), 1):
        bank, branch, kind, region, city = BANKS[(j * 3 + i + p) % len(BANKS)]
        published = anchor - timedelta(days=distance)
        case = f"SIM-{published.year}-{number:04d}"
        fine = [300000, 450000, 500000, 600000, 200000, 350000][(i + j + p) % 6]
        if severe and j % 5 == 0:
            fine = (1200000, 2050000, 1500000)[(i + p + j) % 3]
        if number % 29 == 0:
            fine = None
        targets = [("机构", "", ("罚款｜没收违法所得" if j % 7 == 3 else "罚款"), fine)]
        if j % 3 == 0 or severe and j % 5 == 0:
            staff = f"示例人员{number:03d}甲" + (f"｜示例人员{number:03d}乙" if j % 4 == 0 else "")
            penalty, money = (
                ("禁止从业", None)
                if severe and j % 5 == 0
                else (("警告", None) if j % 2 else ("警告｜罚款", 50000))
            )
            targets.append(("个人", staff, penalty, money))
        for sequence, (target, persons, sanctions, value) in enumerate(targets, 1):
            doc = "" if number % 13 == 0 else f"{city}模拟罚决〔{published.year}〕{number:03d}-{sequence}号"
            yield (
                case,
                f"{case}-{sequence}",
                bank,
                branch,
                persons,
                target,
                kind,
                region,
                doc,
                fact,
                tags,
                causes,
                sanctions,
                value,
                f"{city}模拟金融监管分局",
                published.isoformat(),
                topic,
                LABEL,
            )


def write(anchor: date, folder=BASE):
    folder.mkdir(parents=True, exist_ok=True)
    rows = list(make_rows(anchor))
    dest = folder / DB_FILE.name
    tmp = folder / (dest.name + ".building")
    if tmp.exists():
        raise FileExistsError("上次构建的临时文件仍在，请先核对。")
    import sqlite3
    conn = sqlite3.connect(tmp)
    try:
        with conn:
            cols = ", ".join(
                k
                + (
                    " INTEGER CHECK(fine_yuan IS NULL OR fine_yuan>=0)"
                    if k == "fine_yuan"
                    else " TEXT PRIMARY KEY"
                    if k == "record_id"
                    else " TEXT NOT NULL"
                )
                for k, _ in COLUMNS
            )
            conn.execute(f"CREATE TABLE decisions ({cols})")
            conn.execute("CREATE TABLE feed(source TEXT, start TEXT, end TEXT, revision TEXT)")
            conn.execute(
                "INSERT INTO feed VALUES(?,?,?,?)",
                (
                    LABEL,
                    (anchor - timedelta(days=539)).isoformat(),
                    anchor.isoformat(),
                    "demo-v1-" + anchor.isoformat(),
                ),
            )
            conn.executemany("INSERT INTO decisions VALUES(" + ",".join("?" for _ in COLUMNS) + ")", rows)
            conn.execute("CREATE INDEX ix_topic_date ON decisions(topic,published,case_id)")
            conn.execute("CREATE INDEX ix_case ON decisions(case_id)")
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    finally:
        conn.close()
    tmp.replace(dest)
    with (folder / CSV_FILE.name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([v for _, v in COLUMNS])
        writer.writerows(rows)
    return len(rows), len({r[0] for r in rows})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="生成虚构 RegLens 样本，固定业务日可复现同一批资料。")
    p.add_argument("--day", type=date.fromisoformat, default=date.today())
    p.add_argument("--folder", type=Path, default=BASE)
    opt = p.parse_args()
    records, cases = write(opt.day, opt.folder)
    print(f"模拟资料库共 {records} 条明细，{cases} 宗案件，截至 {opt.day}。")
