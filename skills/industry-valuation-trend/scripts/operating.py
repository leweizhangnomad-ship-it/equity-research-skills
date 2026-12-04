"""Paired single-quarter accounts and breadth diagnostics for a sector's cycle."""
import calendar
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import math
import os
from statistics import mean, median
from urllib.parse import urlencode

import history

A_STATEMENT = "https://emweb.securities.eastmoney.com/PC_HSF10/NewFinanceAnalysis/lrbAjaxNew"
US_STATEMENT = "https://api.sharadar.com/v1.0/data/fundamentals"


def quarter_ends(month):
    year, month = map(int, month.split("-"))
    idx = year * 4 + month // 3 - 1
    dates = []
    for n in range(9):
        y, q = divmod(idx - n, 4)
        m = (q + 1) * 3
        dates.append(str(date(y, m, calendar.monthrange(y, m)[1])))
    return dates


def collect(market, roster, month, cutoff):
    ends = quarter_ends(month)
    def fetch(m):
        rows, links = [], []
        ticker = m["ticker"]
        try:
            if market == "A":
                code, exchange = ticker.split(".")
                for i in range(0, len(ends), 5):
                    params = dict(companyType=4, reportDateType=0, reportType=2,
                                  dates=",".join(ends[i:i+5]), code=exchange+code)
                    links.append(A_STATEMENT+"?"+urlencode(params))
                    records = history.request(A_STATEMENT, params).get("data") or []
                    for r in records:
                        end = r["REPORT_DATE"][:10]
                        if (end not in ends or r["SECUCODE"] != ticker or
                                r["REPORT_TYPE"] not in ("一季度","二季度","三季度","四季度") or not r.get("NOTICE_DATE")):
                            continue
                        published = max(r["NOTICE_DATE"], r.get("UPDATE_DATE") or r["NOTICE_DATE"])[:10]
                        if published < cutoff:
                            rows.append(dict(end=end, period=end, published=published, currency=r["CURRENCY"],
                                             revenue=r.get("TOTAL_OPERATE_INCOME"), profit=r.get("PARENT_NETPROFIT")))
            else:
                links.append("https://sharadar.com/docs/fundamentals")
                key = os.getenv("SHARADAR_API_KEY")
                if not key and ticker != "AAPL":
                    return m["id"], dict(rows=[],sources=links,error="缺少美股财报授权或外部单季财报")
                params = dict(api_key=key or "test-api-key", ticker=ticker, dimension="ARQ", format="json",
                              fields="ticker,dimension,reportperiod,calendardate,date,revenueusd,netinccmnusd",
                              limit=1000, **{"from":ends[-1][:7]+"-01","to":cutoff})
                for r in history.request(US_STATEMENT, params)["data"]:
                    if (r["ticker"] == ticker and r["dimension"] == "ARQ" and
                            r["calendardate"] in ends and r["date"] < cutoff):
                        rows.append(dict(end=r["calendardate"],period=r["reportperiod"],published=r["date"],
                                         currency="USD",revenue=r.get("revenueusd"),profit=r.get("netinccmnusd")))
        except (ValueError, RuntimeError, KeyError, TypeError) as exc:
            return m["id"], dict(rows=rows, sources=links, error=str(exc))
        return m["id"], dict(rows=rows,sources=links)
    with ThreadPoolExecutor(max_workers=4) as workers:
        return dict(workers.map(fetch, roster["members"]))


def active(intervals, leaves, day):
    return any(i["leaf"] in leaves and i["start"] <= day and
               (not i.get("end") or day < i["end"]) for i in intervals)


def paired_statements(data, cutoff):
    result = {}
    for issuer, entry in data.items():
        reports = {}
        if entry.get("rows") and not entry.get("sources"):
            raise ValueError(f"{issuer} 缺少单季财报来源")
        for r in entry.get("rows", []):
            published = date.fromisoformat(r["published"])
            period = date.fromisoformat(r["period"])
            end = r["end"]
            date.fromisoformat(end)
            if r["published"] >= cutoff or published < period:
                continue
            if end not in reports or r["published"] > reports[end]["published"]:
                reports[end] = r
            elif r["published"] == reports[end]["published"] and r != reports[end]:
                raise ValueError(f"{issuer} 同期同日有冲突的季度数据")
        result[issuer] = reports
    return result


def pair(current, prior):
    if not current or not prior or not current.get("currency") or current["currency"] != prior["currency"]:
        return None
    span = (date.fromisoformat(current["period"]) - date.fromisoformat(prior["period"])).days
    if not 350 <= span <= 380:
        return None
    values = [r.get(k) for r in (current,prior) for k in ("revenue","profit")]
    if any(v is None or v == "" for v in values):
        return None
    sales, profit, base, base_profit = map(float, values)
    if not all(map(math.isfinite,(sales,profit,base,base_profit))) or min(sales,base) <= 0:
        return None
    return ((sales/base-1)*100, (profit/sales-base_profit/base)*100, sales, base, current["currency"])


def business(roster, reports, leaves, ends):
    results = []
    for end, prior in zip(ends[:5],ends[4:]):
        cohort = [m for m in roster["members"] if active(m["memberships"], leaves, end)]
        pairs = []
        for m in cohort:
            records = reports.get(m["id"], {})
            observation = pair(records.get(end), records.get(prior))
            if observation:
                pairs.append(observation)
        n = len(pairs)
        row = dict(end=end,n=n,total=len(cohort),stage="经营数据不足",sales=None,margin=None,
                   weighted=None,up=0,down=0)
        results.append(row)
        if not n:
            continue
        row["up"] = sum(s>0 and p>0 for s,p,*_ in pairs)
        row["down"] = sum(s<0 and p<0 for s,p,*_ in pairs)
        if n < 3 or n < .6*len(cohort):
            continue
        sales = row["sales"] = median(v[0] for v in pairs)
        margin = row["margin"] = median(v[1] for v in pairs)
        if len({v[4] for v in pairs}) == 1:
            row["weighted"] = 100*(sum(v[2] for v in pairs)/sum(v[3] for v in pairs)-1)
        if sales >= 3 and margin >= .5 and row["up"] / n >= .6:
            row["stage"]="经营普遍改善"
        elif sales <= -3 and margin <= -.5 and row["down"] / n >= .6:
            row["stage"]="经营普遍走弱"
        elif sales >= 3 and margin <= -.5:
            row["stage"]="增收、利润率下行"
        elif sales <= -3 and margin >= .5:
            row["stage"]="收入下降、利润率修复"
        elif abs(margin) < .5 and abs(sales) >= 3:
            row["stage"] = "增收、利润率基本持平" if sales > 0 else "收入下降、利润率基本持平"
        elif abs(sales) < 3 and abs(margin) < .5:
            row["stage"]="经营大致平稳"
        else:
            row["stage"]="经营信号分化"
    current = next((r for r in results[:2] if r["sales"] is not None), results[0])
    return current, results


def breadth(sessions, group, members):
    by_month = defaultdict(list)
    for day in sessions:
        by_month[day[:7]].append(day)
    months = list(by_month.values())[-6:]
    result = {"eligible":0, "pe":[0,0,0], "ps":[0,0,0]}
    for intervals, daily in members:
        if not all(active(intervals,group,d) for days in months for d in days):
            continue
        result["eligible"] += 1
        for index,key in enumerate(("pe","ps")):
            series = []
            for days in months:
                vals = [daily[d][index] for d in days if d in daily and daily[d][index] is not None and daily[d][index]>0]
                if len(vals) < .8*len(days):
                    break
                series.append(mean(vals))
            if len(series) == 6:
                change = round(100*(mean(series[3:])/mean(series[:3])-1),10)
                bucket = 0 if change >= 5 else 2 if change <= -5 else 1
                result[key][bucket] += 1
    return result
