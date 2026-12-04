"""Render one point-in-time peer comparison from an evidence snapshot (standard library)."""
import argparse
from collections import defaultdict
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from html import escape
import json
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
METRICS = {"pe": "PE 便宜度", "ps": "PS 便宜度", "growth": "单季营收同比", "size": "单季营收规模"}
MARKETS = {"A": "A 股", "US": "美股"}


def esc(value):
    return escape(str(value), quote=True)


def link(url, label):
    if not isinstance(url, str) or urlsplit(url).scheme not in {"https", "http"} or not urlsplit(url).netloc:
        return ""
    return f'<a href="{esc(url)}" target="_blank" rel="noreferrer">{esc(label)}</a>'


def required(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None


def display(n, unit=""):
    return "—" if n is None else f"{n:,.2f}{unit}"


def known(stamp, cutoff):
    if not stamp:
        return False
    if len(stamp) == 10:
        return date.fromisoformat(stamp) < cutoff.date()
    t = datetime.fromisoformat(stamp)
    return t.tzinfo is not None and t <= cutoff


# Used only as a sorting key. Never present this marker as a numeric multiple.
LOSS_SORT_KEY = Decimal("Infinity")
LOSS_LABEL = "TTM 亏损"
LEGACY_LOSS_REASONS = {"TTM 亏损，PE 不适用", "TTM 每股收益为负，PE 不适用", "最近四季合计亏损，PE 不适用"}
UNIT_SCALES = {"": 1, "元": 1, "千": 1000, "千元": 1000, "万": 10000, "万元": 10000,
               "百万": 1000000, "百万元": 1000000, "亿": 100000000, "亿元": 100000000, "十亿": 1000000000}


def quarter_size(item, market, cutoff, end):
    parts = str(item.get("unit") or "").split(maxsplit=1)
    currency = parts[0] if parts else ""
    scale = UNIT_SCALES.get(parts[1] if len(parts) == 2 else "")
    amount = number(item.get("revenue"))
    home_currency = {"A": "CNY", "US": "USD"}[market]
    if amount is None or not currency or scale is None:
        return None, "缺少可核实的营收金额或单位"
    amount *= scale
    if currency != home_currency:
        fx = item.get("fx") or {}
        rate = number(fx.get("rate"))
        if (fx.get("from") != currency or fx.get("to") != home_currency or rate is None or rate <= 0
                or not link(fx.get("url"), "汇率") or not known(fx.get("published"), cutoff)
                or not fx.get("date") or fx["date"] > end.isoformat()):
            return None, "缺少可核实的财季末换算汇率"
        amount *= rate
    return amount, ""


def metric(row, key, cutoff, basis):
    item = row.get("quarter" if key in {"growth", "size"} else key) or {}
    missing = item.get("reason", "缺少可核验记录")
    if not link(item.get("url"), "来源"):
        return None, missing
    if key in {"pe", "ps"}:
        try:
            record_day = date.fromisoformat(item["date"])
        except (KeyError, TypeError, ValueError):
            return None, missing if item.get("reason") else "缺少可核验行情日期"
        if record_day > cutoff.date():
            return None, "行情晚于基准日"
        if not item.get("basis") or item["basis"] != basis.get(key):
            return None, "TTM 口径与本组不一致"
        n = number(item.get("value"))
        if key == "pe" and (n is not None and n < 0 or item.get("earnings_status") == "loss"
                            or n is None and item.get("reason") in LEGACY_LOSS_REASONS):
            return LOSS_SORT_KEY, LOSS_LABEL
        if n is None:
            return None, missing
        return (n, "") if n > 0 else (None, "倍数非正或分母不适用")
    if not known(item.get("published"), cutoff):
        return None, "缺少收盘前已公开的本季财报"
    try:
        start, end = (date.fromisoformat(item[k]) for k in ("start", "end"))
    except (KeyError, TypeError, ValueError):
        return None, "缺少可核实的单季报告期间"
    if end > date.fromisoformat(item["published"][:10]) or not 69 <= (end-start).days <= 110:
        return None, "财季日期不匹配"
    if key == "size":
        return quarter_size(item, row["market"], cutoff, end)
    if not known(item.get("prior_published"), cutoff):
        return None, "缺少收盘前已公开的同比基期"
    if not link(item.get("prior_url"), "基期") or not item.get("unit"):
        return None, "缺少基期来源或计量单位"
    now, prev = number(item.get("revenue")), number(item.get("prior"))
    if now is None or prev is None or prev <= 0:
        return None, missing if prev is None or now is None else "基期营收非正"
    try:
        old_start, old_end = (date.fromisoformat(item[k]) for k in ("prior_start", "prior_end"))
    except (KeyError, TypeError, ValueError):
        return None, "缺少同比基期日期"
    spans = ((end-start).days, (old_end-old_start).days)
    if (end > date.fromisoformat(item["published"][:10]) or old_end > date.fromisoformat(item["prior_published"][:10])
            or not all(69 <= days <= 110 for days in spans) or abs(spans[0]-spans[1]) > 14
            or not 350 <= (end-old_end).days <= 380):
        return None, "财季日期或同比期间不匹配"
    return (now/prev-1)*100, ""


def rank(value, peers, lower_is_better):
    """Return competition rank, cohort size, and the inclusive top-percent band."""
    if value is None or len(peers) < 3:
        return None
    if lower_is_better:
        ahead = sum(peer < value for peer in peers)
    else:
        ahead = sum(peer > value for peer in peers)
    size = len(peers) + 1
    place = size if value == LOSS_SORT_KEY else ahead + 1
    top_percent = (100 * place + size - 1) // size
    return place, size, top_percent


def clean_name(node):
    return re.sub(r"[ⅠⅡⅢⅣ]+$", "", node["name"].split(" · ")[0]).strip()


def lineage(code, nodes):
    path = []
    while code:
        path.append(code)
        code = nodes[code]["parent"]
    return path


def scopes_for(leaf, nodes, children):
    """One leaf, plus the nearest ancestor that has another descendant branch."""
    same = [leaf]
    for parent in lineage(leaf,nodes)[1:]:
        if len(children[parent]) > 1:
            return same, parent
        same.append(parent)
    return same, None


def scope_level(code, nodes, market):
    depth = len(lineage(code,nodes))
    return (["一级行业","二级行业","三级行业"] if market=="A" else ["板块","行业组","行业","子行业"])[depth-1]


def raw_value(value, key):
    return display(value, "%" if key == "growth" else " 倍")


def dated_value(row, key, value, anchor):
    if key == "size":
        unit = " 亿元" if row["market"] == "A" else " 亿美元"
        return display(value / 100000000, unit)
    result = "TTM 亏损 · 末位" if key == "pe" and value == LOSS_SORT_KEY else raw_value(value, key)
    if key in {"pe", "ps"} and row[key]["date"] != anchor:
        result += f'<br><small>回溯至 {esc(row[key]["date"])}</small>'
    return result


def score_cell(peer_rows, key, values, ready, target, anchor):
    cheap = key in {"pe", "ps"}
    value = values[target["id"]][key][0]
    candidates = [values[r["id"]][key][0] for r in peer_rows]
    peers = [p for p in candidates if p is not None]
    score = rank(value, peers, cheap)
    if not ready or score is None:
        reason = "上层样本未核实" if not ready else ("目标数据缺失" if value is None else f"仅 {len(peers)} 家有效同行")
        return f'<td class="score empty"><span>—</span><small>{esc(reason)}</small></td>'
    place, size, top_percent = score
    prefix = "并列第" if value in peers else "第"
    small_sample = " · 小样本" if len(peers) < 5 else ""
    older = 0
    if key in {"pe", "ps"}:
        older = sum(1 for row in [target, *peer_rows] if values[row["id"]][key][0] is not None
                    and row[key]["date"] != anchor)
    losses = peers.count(LOSS_SORT_KEY) + (value == LOSS_SORT_KEY)
    loss_note = f" · {losses} 家亏损" if losses else ""
    backfilled = f" · {older} 家回溯" if older else ""
    return (f'<td class="score"><div class="measure"><span>前</span><strong>{top_percent}</strong><span>%</span></div>'
            f'<span class="position">{prefix} <b>{place}</b> / {size} 名{small_sample}{loss_note}{backfilled}</span></td>')


def membership_for(row, code, nodes):
    return [(leaf,m) for leaf,m in row["memberships"].items() if code in lineage(leaf,nodes)]


def table_detail(code, rows, target, values, nodes, group, anchor):
    body=[]
    for r in [target]+rows:
        pairs=membership_for(r,code,nodes)
        q=r.get("quarter") or {}
        links=[link((r.get(k) or {}).get("url"),k.upper()) for k in ("pe","ps")]
        links.extend([link(q.get("url"),"本季"),link(q.get("prior_url"),"同比基期")])
        links.extend(link(m["url"],clean_name(nodes[leaf])+"归属") for leaf,m in pairs)
        links.extend(link(e.get("url"),e.get("label","推导依据")) for e in q.get("evidence",[]))
        links.append(link((q.get("fx") or {}).get("url"), "规模换算汇率"))
        cells=[]
        for key in METRICS:
            n,reason=values[r["id"]][key]
            tooltip=f' title="{esc(reason)}"' if reason else ""
            cells.append(f'<td{tooltip}>{dated_value(r,key,n,anchor) if n is not None else esc(reason)}</td>')
        period = ""
        if q.get("end"):
            period=f'{esc(q["end"])}<br><small>披露 {esc(q.get("published",""))} · 本期 / 基期 {esc(q.get("revenue","—"))} / {esc(q.get("prior","—"))} {esc(q.get("unit",""))}</small>'
        body.append(f'<tr><th>{esc(r["name"])}<small>{esc(r["ticker"])}</small></th>{"".join(cells)}<td>{period}</td><td>{" · ".join(dict.fromkeys(filter(None,links)))}</td></tr>')
    return (f'<details class="evidence"><summary>{esc(clean_name(nodes[code]))}样本与取数 <span>{len(rows)+1} 家</span></summary>'
            f'<p>{esc(group["scope"])}　{link(group["url"],"样本依据")}</p><div class="scroll"><table class="data"><thead><tr>'
            '<th>公司</th><th>PE</th><th>PS</th><th>单季同比</th><th>单季营收规模</th><th>财报</th><th>来源</th></tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div></details>')


def json_script(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")


def render(s):
    trees=json.loads((ROOT/"references/industries.json").read_text())
    labels=json.loads((ROOT/"assets/industry-zh.json").read_text())
    for code,label in labels.items():
        node=trees["US"]["nodes"][code]
        node["name"]=label+" · "+node["name"]
    market=s["market"]
    nodes=trees[market]["nodes"]
    cutoff=datetime.fromisoformat(s["close_at"])
    anchor = cutoff.date().isoformat()
    requested=date.fromisoformat(s["requested_date"])
    required(cutoff.tzinfo is not None and cutoff.date()<=requested,"估值日或收盘时区有误")
    mode = s.get("date_mode", "historical")
    required(mode in {"latest", "historical"}, "未知估值日期模式")
    date_note = f"历史查询日 {requested}"
    if mode == "latest":
        called = datetime.fromisoformat(s["called_at"])
        last_closed = date.fromisoformat(s["latest_closed_date"])
        required(called.tzinfo is not None and cutoff <= called, "行情收盘晚于调用时点")
        required(cutoff.date() <= last_closed <= requested, "实际行情日或最近收盘日有误")
        date_note = f"调用时点 {called.isoformat(timespec='minutes')} · 最近已收盘交易日 {last_closed}"
    rows=s["companies"]
    ids=[r["id"] for r in rows]
    required(len(ids)==len(set(ids)) and s["target"] in ids,"发行人重复或目标缺失")
    target=rows[ids.index(s["target"])]
    kids=defaultdict(list)
    for code,node in nodes.items():
        kids[node["parent"]].append(code)
    members=defaultdict(list)
    for r in rows:
        required(r["market"]==market,"出现跨市场同行")
        belongs=set()
        for code,m in r["memberships"].items():
            required(code in nodes and not kids[code],f"未知子行业 {code}")
            required(m["kind"] in {"主业","分部","研究主业"} and m.get("basis") and link(m.get("url"),"归属"),"缺少归属证据")
            belongs.update(lineage(code,nodes))
        for code in belongs:
            members[code].append(r)
    codes=target["memberships"]
    required(codes or s.get("gap"),"未确认归属时须记录原因")
    required(set(codes)<=set(s["groups"]),"缺少子行业样本说明")
    for g in s["groups"].values():
        required(g["coverage"] in {"完整名册","部分样本"} and g["scope"] and link(g["url"],"名册"),"缺少同行样本说明")
    values={r["id"]:{k:metric(r,k,cutoff,s["basis"]) for k in METRICS} for r in rows}
    own=values[target["id"]]
    sections=[]
    for leaf,membership in codes.items():
        same,broad=scopes_for(leaf,nodes,kids)
        compare=[leaf]+([broad] if broad else [])
        headings=[]
        details=[]
        peer_sets={}
        for code in compare:
            g=s["groups"].get(code)
            peers=[r for r in members[code] if r["id"]!=target["id"]]
            peer_sets[code]=peers
            scope=" / ".join(scope_level(k,nodes,market) for k in reversed(same)) if code==leaf else scope_level(code,nodes,market)
            count=f'{len(peers)+1} 家 · '+("部分样本" if g["coverage"]=="部分样本" else "完整名册") if g else "待补名册"
            headings.append(f'<th scope="col"><small>{esc(scope)}</small>{esc(clean_name(nodes[code]))}<span>{esc(count)}</span></th>')
            if g:
                details.append(table_detail(code,peers,target,values,nodes,g,anchor))
        metric_rows=[]
        for key,title in METRICS.items():
            v,reason=own[key]
            cells="".join(score_cell(peer_sets[c],key,values,c in s["groups"],target,anchor) for c in compare)
            metric_rows.append(f'<tr><th scope="row">{esc(title)}<small>{dated_value(target,key,v,anchor) if v is not None else esc(reason)}</small></th>{cells}</tr>')
        alias=''
        if len(same)>1:
            names='、'.join(nodes[c]['name'].split(' · ')[0] for c in reversed(same))
            alias=f'<p class="shared">{esc(names)}属于同一条单分支，成员相同，合列展示。</p>'
        sections.append(f'<section id="score-{esc(leaf)}" class="panel"><div class="section-head"><h2>{esc(clean_name(nodes[leaf]))}</h2><span>{esc(membership["kind"])}</span></div>'
                        f'<table class="matrix"><thead><tr><th scope="col">指标 / 原始值</th>{"".join(headings)}</tr></thead><tbody>{"".join(metric_rows)}</tbody></table>'
                        f'{alias}{"".join(details)}</section>')
    methods=[]
    for line in (ROOT/"references/methodology.tsv").read_text().splitlines():
        label,content=line.split("\t")
        methods.append(f'<dt>{esc(label)}</dt><dd>{esc(content)}</dd>')
    refs=" · ".join(link(t["definition_url"], t["version"]) for t in trees.values())
    return Template((ROOT/"assets/report.html").read_text()).substitute(
        title=esc(target["name"]),ticker=esc(target["ticker"]),market=MARKETS[market],date=cutoff.date(),
        scores="".join(sections) or f'<p>{esc(s["gap"])}</p>', methods="".join(methods),
        basis=esc(" · ".join(f'{k.upper()} {v}' for k,v in s["basis"].items())),
        date_label="估值基准日" if s.get("date_mode") == "latest" else "历史估值基准日",
        date_note=esc(date_note),time=esc(cutoff.isoformat()),note=esc(s.get("note","")),refs=refs,
        snapshot=json_script(s),taxonomy=json_script(trees),script=(ROOT/"assets/navigation.js").read_text())


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    content=render(json.loads(args.snapshot.read_text()))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(content)
