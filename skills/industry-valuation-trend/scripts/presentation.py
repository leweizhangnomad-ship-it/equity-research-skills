"""Offline Chinese sector trend report."""
from base64 import b64encode
from html import escape
import json
import math
from urllib.parse import urlsplit


def e(v):
    return escape(str(v), quote=True)


def source(url, text):
    if not url or urlsplit(url).scheme not in ("http","https"):
        return e(text)
    return f'<a href="{e(url)}" target="_blank" rel="noreferrer">{e(text)}</a>'


def number(value):
    return f"{value:,.1f}" if value is not None else "—"


def percent(value):
    return f"{value:+.1f}%" if value is not None else "—"


def chart(rows, key):
    fmt = key.upper()
    curve = [r[key] for r in rows]
    mids = [r[key+"_median"] for r in rows]
    data = [v for v in curve+mids if v is not None]
    ceiling = max(data, default=1)
    quantum = 10**math.floor(math.log10(ceiling))
    ceiling = math.ceil(ceiling/quantum*2)*quantum/2
    x = lambda i: 60 + i * 420 / max(1, len(rows)-1)
    y = lambda v: 148 - 126 * v / ceiling
    graph = []
    for k in range(4):
        v=ceiling*k/3
        graph.append(f'<path class="grid" d="M60 {y(v):.2f}h420"/><text x="52" y="{y(v)+4:.2f}" text-anchor="end">{number(v)}</text>')
    for i in (0,3,6,9,11):
        graph.append(f'<text x="{x(i):.1f}" y="170" text-anchor="middle">{rows[i]["month"][2:].replace("-","/")}</text>')
    for values, css in ((mids,"median"),(curve,"avg")):
        line = []
        dots = []
        move = True
        for i, v in enumerate(values):
            if v is None:
                move = True
                continue
            line.append(f'{"M" if move else "L"}{x(i):.2f} {y(v):.2f}')
            move = False
            label = "均值" if css == "avg" else "中位数"
            dots.append(f'<circle class="{css}" cx="{x(i):.2f}" cy="{y(v):.2f}" r="2.8"><title>{rows[i]["month"]} {fmt} {label} {number(v)} 倍</title></circle>')
        graph.append(f'<path class="line {css}" d="{" ".join(line)}"/>')
        graph.extend(dots)
    return f'''<article class="chart {key}"><div class="chart-head"><h3>平均 {fmt}</h3><strong>{number(curve[-1])}<small> 倍</small></strong></div><svg role="img" aria-label="{fmt} 十二个月走势，逐月数值见下表" viewBox="0 0 510 182">{"".join(graph)}</svg></article>'''


def table(rows):
    body = []
    for r in rows:
        body.append(f'<tr><th scope="row">{r["month"]}</th>' + ''.join(f'<td>{number(r[k])}</td>' for k in
            ("pe","pe_median","ps","ps_median","members","pe_n","ps_n","loss")) +
            f'<td>{r["pe_days"]} / {r["ps_days"]} / {r["sessions"]}</td></tr>')
    heads = ("月份","平均 PE","PE 中位","平均 PS","PS 中位","日均成员","PE 有效","PS 有效","负 PE","有效交易日<br>PE / PS / 全月")
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{h}</th>' for h in heads)+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>'


def quarter(end):
    return f"{end[:4]} Q{(int(end[5:7])+2)//3}"


def points(v):
    return f"{v:+.2f} 个百分点" if v is not None else "—"


def share(n, total):
    return f"{n} / {total} 家（{n/total:.0%}）" if total else "—"


def operating_panel(s):
    r = s["business"]
    n = r["n"]
    lines = []
    for record in s["quarters"]:
        cells = [quarter(record["end"]), f'{record["n"]} / {record["total"]}',
                 percent(record["sales"]), points(record["margin"]), percent(record["weighted"]),
                 share(record["up"], record["n"]), share(record["down"], record["n"]), record["stage"]]
        lines.append("<tr>"+"".join(f"<td>{e(v)}</td>" for v in cells)+"</tr>")
    columns = ["财季","可比 / 成员","营收同比中位数","净利率同比中位数","合计营收同比","两项均改善","两项均走弱","经营判断"]
    head = "".join(f"<th>{v}</th>" for v in columns)
    stats = [("营收同比中位数",percent(r["sales"])), ("净利率同比中位数",points(r["margin"])),
             ("合计营收同比",percent(r["weighted"]))]
    cards = "".join(f"<div><small>{label}</small><strong>{value}</strong></div>" for label,value in stats)
    lag = " · 最新季度覆盖不足，采用上一季" if r["end"] != s["quarters"][0]["end"] else ""
    support = (f'收入与净利率同时同比改善 {share(r["up"],n)}，同时走弱 {share(r["down"],n)}。'
               if r["sales"] is not None else '可比财报覆盖不足，暂缓经营判断。')
    return f'''<div class="operations"><div class="intro"><h3>季度经营表现</h3></div>
    <p class="meta">{quarter(r['end'])} · 同比可比 {n} / {r['total']} 家{lag}</p>
    <div class="metrics">{cards}</div><p>{support}</p>
    <details><summary>各季度经营数据</summary><p>对比同一公司的上年同期。合计营收同比按规模体现大公司的贡献；中位数和改善家数体现典型公司及改善范围。</p>
    <div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{''.join(lines)}</tbody></table></div></details></div>'''


def breadth_panel(s):
    b = s["breadth"]
    data = []
    summaries = []
    for key, change in zip(("pe","ps"),s["changes"]):
        up, flat, down = b[key]
        n = up+flat+down
        raw = [key.upper(), f'{n} / {b["eligible"]} 家', share(up,n),share(flat,n),share(down,n)]
        data.append("<tr>"+"".join(f"<td>{e(v)}</td>" for v in raw)+"</tr>")
        if change is None or n<3 or n<.6*b["eligible"]:
            summaries.append(f"{key.upper()} 同样本覆盖不足")
        else:
            direction = 0 if round(change,10)>=5 else 2 if round(change,10)<=-5 else 1
            label = ("扩张","平稳","收缩")[direction]
            summaries.append(f'{key.upper()} {label} {share(b[key][direction],n)}')
    return f'''<details class="breadth"><summary>同一批公司的估值变动</summary>
    <p>连续六个月在组 {b["eligible"]} 家。每项分别筛选有效行情，按各公司的三个月均值变化分组。</p>
    <div class="scroll"><table><thead><tr><th>倍数</th><th>有效 / 连续在组</th><th>扩张 ≥5%</th><th>平稳</th><th>收缩 ≥5%</th></tr></thead><tbody>{''.join(data)}</tbody></table></div></details>''', "；".join(summaries)


def section(s):
    rows = s["rows"]
    deltas = s["changes"]
    panel, support = breadth_panel(s)
    cls = {"估值扩张":"up","估值收缩":"down"}.get(s["stage"], "")
    return f'''<section id="s{e(s['code'])}"><div class="intro"><div><small>{s['kind']}</small><h2>{e(s['name'])}</h2></div><b class="stage {cls}">{s['stage']}</b></div>
    <p class="reading">{quarter(s['business']['end'])} 财报 <strong>{s['business']['stage']}</strong></p>
    <p class="change">近三个月相较前三个月 <span>平均 PE <b>{percent(deltas[0])}</b></span><span>平均 PS <b>{percent(deltas[1])}</b></span></p>
    <p class="support">可比公司中，{support}。</p>
    <div class="legend"><span>━ 行业均值</span><span>┄ 同行中位数</span><span>图中大字为末月均值</span></div>
    <div class="charts">{chart(rows,'pe')}{chart(rows,'ps')}</div>
    <details><summary>逐月数值与样本覆盖</summary><p>家数为交易日平均值。中位数取每日同行中位数的月均值。负 PE 仅统计有明确负值的公司。</p>{table(rows)}</details>{panel}{operating_panel(s)}</section>'''


STYLE = """
.reading{font-size:15px;margin:6px 0}.reading strong{color:#245f54;margin-left:5px}.operations{background:#eff4f1;border-radius:8px;padding:16px 18px;margin-top:14px}.operations .intro b{color:#25574e}.operations p,.support{font-size:14px}.metrics{display:flex;flex-wrap:wrap;gap:10px 42px;margin:12px 0}.metrics strong,.metrics small{display:block}.metrics strong{font-size:19px;font-variant-numeric:tabular-nums}.support{margin:-6px 0 12px;color:#375962}.breadth{border-top:1px solid var(--rule)}
:root{color-scheme:light;--ink:#192e39;--hint:#495f6a;--paper:#faf9f6;--rule:#d6ddd9}*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.56 "PingFang SC","Microsoft Yahei",system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:42px 4vw 64px}header{border-top:4px solid #164e4e;padding:24px 0 18px}small,.meta,.legend,summary+p{color:var(--hint)}header small,.intro small{font-weight:650;letter-spacing:.08em}h1,h2,h3,p{margin:0}h1{font-size:clamp(29px,4.2vw,50px);margin:7px 0;line-height:1.2}h2{font-size:clamp(22px,3vw,32px);line-height:1.35}h3{font-size:17px}.meta,nav,.legend,.change{display:flex;flex-wrap:wrap;align-items:center;gap:6px 20px}.meta,.legend,details p{font-size:13px}nav{margin:20px 0 8px}a{color:#0c6061;text-underline-offset:3px}section{padding:26px 0 20px;border-top:1px solid var(--rule)}.intro,.chart-head{display:flex;justify-content:space-between;align-items:center;gap:12px}.stage{font-size:17px;background:#ede9e0;color:#544b3e;border-radius:5px;padding:5px 12px;white-space:nowrap}.up{background:#ddefe5;color:#175141}.down{background:#f5e1d6;color:#853e28}.change{margin:10px 0 17px;font-size:14px}.change b{font-variant-numeric:tabular-nums}.charts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:7px 0 12px}.chart{background:white;border:1px solid var(--rule);border-radius:8px;padding:13px 14px 4px;--c:#126e70}.ps{--c:#90502f}.chart-head strong{color:var(--c);font-size:24px;font-variant-numeric:tabular-nums}.chart-head small{font-size:12px;font-weight:400}svg{width:100%;display:block;overflow:visible}svg text{font:12px system-ui,sans-serif;fill:#536670}.grid{stroke:#dce2e0;fill:none}.line{fill:none;stroke-width:2.8}.line.avg{stroke:var(--c)}circle.avg{fill:var(--c)}.line.median{stroke:#839297;stroke-dasharray:5 4;stroke-width:1.8}circle.median{fill:#839297}.scroll{overflow:auto}details{padding:10px 0}summary{color:#224e53;font-weight:650;cursor:pointer}details p{margin:7px 0}table{font-size:13px;width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{padding:6px 8px;text-align:right;white-space:nowrap;border-bottom:1px solid #e5e7e4}th:first-child,td:first-child{text-align:left}thead{background:#edf1ef}footer{border-top:2px solid var(--rule);margin-top:8px;padding-top:15px;font-size:14px}footer p{margin:5px 0}footer li{margin:5px 0}a:focus-visible,summary:focus-visible{outline:2px solid #00666d}@media(max-width:720px){main{padding:24px 4vw}.charts{grid-template-columns:1fr}.chart-head strong{font-size:22px}.change{gap:4px 12px}.intro{align-items:end}}@media print{body{background:white}main{max-width:none}nav{display:none}.chart{break-inside:avoid}}
"""


def render(name, evidence, sections, tree_url):
    months = [r["month"] for r in sections[0]["rows"]]
    market = "A 股" if evidence["market"] == "A" else "美股"
    nav = "".join(f'<a href="#s{e(s["code"])}">{e(s["name"])}</a>' for s in sections)
    data = b64encode(json.dumps(evidence, ensure_ascii=False, separators=(",",":"),allow_nan=False).encode()).decode()
    download = f'<a download="industry-valuation-input.json" href="data:application/json;base64,{data}">下载计算底稿（JSON）</a>'
    rows=[]
    for m in evidence["roster"]["members"]:
        q=evidence["quotes"].get(m["id"],{})
        sources="、".join(source(i["url"],i["leaf"]) for i in m["memberships"])
        f = evidence["financials"].get(m["id"],{})
        filings = " · ".join(source(u, f"财报 {j}") for j,u in enumerate(f.get("sources",[]),1)) or "缺数"
        rows.append(f'<tr><th>{e(m["ticker"])}</th><td>{e(m["name"])}</td><td>{sources}</td><td>{source(q.get("url"), "日线") if q.get("rows") else "缺数"}</td><td>{filings}</td></tr>')
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(name)} · 行业估值趋势</title><style>{STYLE}</style><main>
    <header><small>{market} · 行业估值景气度</small><h1>{e(name)}所在行业的估值与经营景气</h1>
    <p class="meta"><span>{e(evidence['ticker'])}</span><span>{months[0]} 至 {months[-1]} · 12 个完整交易月</span><span>观察日 {e(evidence['as_of'])}</span></p><nav aria-label="行业范围">{nav}</nav></header>
    {''.join(section(s) for s in sections)}
    <footer><strong>样本与口径</strong><p>{e(evidence["roster"]["description"])}</p>
    <p>阶段比较 {months[-3]} 至 {months[-1]} 与 {months[-6]} 至 {months[-4]} 的均值。PE、PS 同升至少 5% 为扩张，同降至少 5% 为收缩，均在阈值内为平稳，其余为分化。指标反映估值倍数，盈利与收入的变化也会影响倍数。</p>
    <details><summary>计算方法与来源</summary><p>每个交易日按发行人等权，独立计算正 PE-TTM、正 PS-TTM 的算术均值，再对全月交易日等权。亏损公司可参与 PS。倍数保留原值，极端值可能拉动均值。每个指标每天至少需要 3 家有效同行，任一交易日不足则该月该项留空，最近两组三个月中有缺值则阶段显示数据不足。</p>
    <p>财报截点取最后交易日 {evidence['financial_cutoff']}。仅有公告日期时采用此前已公开的单季数，美股按标准日历季对齐。净利率取归母或归普通股东净利润除以营收，含亏损。每季按季末成员配对上年同期；至少 3 家且覆盖达到 60% 才判断。营收同比中位数至少 +3%、净利率同比中位数至少 +0.5 个百分点，且两项同向改善的公司达到 60%，判为普遍改善；对称阈值判普遍走弱。方向相反时标出背离，营收变化达到阈值而净利率变动小于 0.5 个百分点时单列利润率基本持平，两项均在阈值内为大致平稳，其余为分化。最近两季均不足时显示经营数据不足。</p>
    <p>估值广度仅比较同一批连续六个月在组的公司；每项每月须有至少 80% 交易日的正倍数。阶段阈值及覆盖门槛均为描述性规则。可下载底稿复核样本及缺口。</p><p>行业树采用 {source(tree_url,evidence['classification'])}。{download}</p>
    <div class="scroll"><table><thead><tr><th>证券代码</th><th>公司</th><th>归属依据</th><th>估值来源</th><th>财报来源</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></details></footer>
    </main></html>'''
