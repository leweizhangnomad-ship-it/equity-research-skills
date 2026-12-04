"""Build twelve monthly sector multiples using the shared classification and exchange calendar."""
import argparse
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

import history
import operating
import presentation

PEER = Path(__file__).resolve().parents[2] / "peer-valuation"
sys.path.insert(0, str(PEER / "scripts"))
from report import clean_name, lineage, scopes_for
from quotes import last_closed_session


def read(path):
    return json.loads(Path(path).read_text())


def month_offset(day, offset):
    index = day.year * 12 + day.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1)


def window(market, as_of=None, now=None):
    import exchange_calendars as xc
    cal = xc.get_calendar("XSHG" if market == "A" else "XNYS")
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(cal.tz).date()
    day = date.fromisoformat(as_of) if as_of else today
    if day > today:
        raise ValueError("观察日不可晚于市场当地今天")
    cutoff = now if day == today else datetime.combine(day, time.max, tzinfo=cal.tz)
    closed = last_closed_session(cal, cutoff).date()
    end = closed.replace(day=monthrange(closed.year, closed.month)[1])
    if closed != cal.date_to_session(end.isoformat(), direction="previous").date():
        end = month_offset(closed, 0) - timedelta(days=1)
    start = month_offset(end, -11)
    return str(day), [str(s.date()) for s in cal.sessions_in_range(str(start), str(end))]


def scopes(tree, leaves):
    nodes = tree["nodes"]
    children = defaultdict(list)
    for key, node in nodes.items():
        children[node["parent"]].append(key)
    result = {}
    for leaf in dict.fromkeys(leaves):
        if leaf not in nodes or children[leaf]:
            raise ValueError(f"请使用固定行业树中的末级行业代码：{leaf}")
        result[leaf] = {leaf}
        _, parent = scopes_for(leaf, nodes, children)
        if parent and parent not in result:
            result[parent] = {code for code in nodes if not children[code] and parent in lineage(code, nodes)}
    return result


def prepare(roster, quotes, nodes, market, ticker, leaves, as_of):
    if roster.get("market", market) != market or not roster.get("description"):
        raise ValueError("应提供同市场的名册和编制依据")
    ids, tickers, prepared, identified = set(), set(), [], set()
    for m in roster["members"]:
        identifier, symbol = m["id"], m["ticker"]
        if not identifier or identifier in ids or symbol in tickers:
            raise ValueError("请按发行人去重并选用一只代表股")
        ids.add(identifier)
        tickers.add(symbol)
        for interval in m["memberships"]:
            if interval["leaf"] not in nodes or not interval.get("url"):
                raise ValueError(f"{symbol} 行业归属或来源不完整")
            start = date.fromisoformat(interval["start"])
            if interval.get("end") and date.fromisoformat(interval["end"]) <= start:
                raise ValueError(f"{symbol} 归属日期无效")
            if symbol == ticker and interval["start"] <= as_of and (not interval.get("end") or as_of < interval["end"]):
                identified.add(interval["leaf"])
        q = quotes.get(identifier, {})
        if q.get("rows") and not q.get("url"):
            raise ValueError(f"{symbol} 缺少行情来源")
        daily = {}
        for day, pe, ps in q.get("rows", []):
            date.fromisoformat(day)
            if day in daily:
                raise ValueError(f"{symbol} 有重复日线：{day}")
            vals = []
            for v in (pe, ps):
                n = float(v) if v is not None and v != "" else None
                vals.append(n if n is not None and math.isfinite(n) else None)
            daily[day] = vals
        prepared.append((m["memberships"], daily))
    if set(leaves) - identified:
        raise ValueError("目标证券与所选子行业的归属未在名册中得到核实")
    return prepared


def calculate(sessions, group, members):
    months = defaultdict(list)
    for day in sessions:
        values = [[], []]
        losses = count = 0
        for memberships, quotes in members:
            if not any(i["leaf"] in group and i["start"] <= day and
                       (not i.get("end") or day < i["end"]) for i in memberships):
                continue
            count += 1
            pair = quotes.get(day, (None, None))
            if pair[0] is not None and pair[0] < 0:
                losses += 1
            for numbers, value in zip(values, pair):
                if value is not None and value > 0:
                    numbers.append(value)
        metrics = [(mean(v), median(v), len(v)) if len(v) >= 3 else (None, None, len(v)) for v in values]
        months[day[:7]].append((count, losses, metrics))
    result = []
    for month, days in months.items():
        row = {"month": month, "sessions": len(days), "members": mean(d[0] for d in days),
               "loss": mean(d[1] for d in days)}
        for index, key in enumerate(("pe", "ps")):
            daily = [d[2][index] for d in days]
            valid = [d for d in daily if d[0] is not None]
            full = len(valid) == len(days)
            row[key] = mean(d[0] for d in valid) if full else None
            row[key+"_median"] = mean(d[1] for d in valid) if full else None
            row[key+"_n"] = mean(d[2] for d in daily)
            row[key+"_days"] = len(valid)
        result.append(row)
    return result


def judge(rows):
    changes = []
    for key in ("pe", "ps"):
        v = [r[key] for r in rows[-6:]]
        changes.append(100 * (mean(v[3:]) / mean(v[:3]) - 1) if len(v) == 6 and None not in v else None)
    if None in changes:
        return "数据不足", changes
    directions = [1 if round(x, 10) >= 5 else -1 if round(x, 10) <= -5 else 0 for x in changes]
    return ({1: "估值扩张", -1: "估值收缩", 0: "估值平稳"}[directions[0]]
            if directions[0] == directions[1] else "指标分化"), changes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("ticker", "name", "output"):
        p.add_argument("--" + field, required=True)
    p.add_argument("--market", choices=["A", "US"], required=True)
    p.add_argument("--leaf", action="append", required=True)
    for field in ("as-of", "roster", "quotes", "financials"):
        p.add_argument("--" + field)
    a = p.parse_args()
    tree = read(PEER / "references/industries.json")[a.market]
    labels = read(PEER / "assets/industry-zh.json") if a.market == "US" else {}
    groups = scopes(tree, a.leaf)
    day, sessions = window(a.market, a.as_of)
    if a.market == "US" and not a.roster:
        p.error("美股需要有可核验 GICS 归属的 --roster，见 SKILL.md")
    roster = read(a.roster) if a.roster else history.sw_roster(tree["nodes"], set.union(*groups.values()))
    quotes = read(a.quotes) if a.quotes else history.download(a.market, roster["members"], sessions[0], sessions[-1])
    members = prepare(roster, quotes, tree["nodes"], a.market, a.ticker, a.leaf, day)
    month = sessions[-1][:7]
    accounts = read(a.financials) if a.financials else operating.collect(a.market, roster, month, sessions[-1])
    statements = operating.paired_statements(accounts, sessions[-1])
    ends = operating.quarter_ends(month)
    sections = []
    for code, group in groups.items():
        rows = calculate(sessions, group, members)
        stage, changes = judge(rows)
        latest, quarters = operating.business(roster, statements, group, ends)
        sections.append(dict(name=labels.get(code) or clean_name(tree["nodes"][code]), code=code,
                             kind="子行业" if code in a.leaf else "上层行业",
                             rows=rows, stage=stage, changes=changes, business=latest, quarters=quarters,
                             breadth=operating.breadth(sessions, group, members)))
    evidence = {"market": a.market, "ticker": a.ticker, "as_of": day, "leaf": a.leaf, "sessions": sessions,
                "classification": tree["version"], "groups": {k:sorted(v) for k,v in groups.items()},
                "roster": roster, "quotes": quotes, "financials": accounts, "financial_cutoff": sessions[-1]}
    output = Path(a.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        p.error(f"报告已存在，请选择新文件名：{output}")
    output.write_text(presentation.render(a.name, evidence, sections, tree["url"]), encoding="utf-8")
    print(output)
    for s in sections:
        print(s["name"], s["stage"], s["changes"], s["business"]["stage"])

if __name__ == "__main__":
    main()
