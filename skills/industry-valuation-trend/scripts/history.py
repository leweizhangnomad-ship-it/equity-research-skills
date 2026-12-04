"""On-demand market and membership downloads for an industry observation window."""
import json
import os
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import truststore
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()
else:
    SSL_CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

SW = "https://www.swsresearch.com/institute-sw/api/index_publish/details/component_stocks/"
EM = "https://datacenter-web.eastmoney.com/api/data/v1/get"
US = "https://api.sharadar.com/v1.0/data/daily"


def request(url, params):
    req = Request(url + "?" + urlencode(params), headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=25, context=SSL_CONTEXT) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt == 2:
                # Never include a provider URL containing a key in the exception.
                raise RuntimeError(f"数据请求未完成：{url}") from None
            time.sleep(attempt + 1)


def sw_roster(nodes, leaves):
    members = {}
    for leaf in sorted(leaves):
        params = {"swindexcode": nodes[leaf]["idx"].split(".")[0], "page": 1, "page_size": 10000}
        data = request(SW, params)["data"]
        if len(data["results"]) != int(data["count"]):
            raise ValueError("申万成分名册不完整")
        for item in data["results"]:
            code = item["stockcode"]
            exchange = "SH" if code.startswith("6") else "SZ" if code.startswith(("0", "3")) else "BJ"
            ticker = f"{code}.{exchange}"
            member = members.setdefault(ticker, {"id": ticker, "ticker": ticker, "name": item["stockname"], "memberships": []})
            member["memberships"].append({"leaf": leaf, "start": item["beginningdate"][:10],
                                          "url": SW + "?" + urlencode(params)})
    return {"market": "A", "description": "按查询时申万指数成分回看，仅从各公司实际纳入日起计。期间已退出的公司可能遗漏。",
            "members": list(members.values())}


def series(market, ticker, start, end):
    if market == "A":
        code = ticker.split(".")[0]
        params = {"reportName": "RPT_VALUEANALYSIS_DET", "columns": "SECUCODE,TRADE_DATE,PE_TTM,PS_TTM",
                  "filter": f"""(SECUCODE="{ticker}")(TRADE_DATE>='{start}')(TRADE_DATE<='{end}')""",
                  "pageSize": 500, "sortColumns": "TRADE_DATE", "sortTypes": 1, "source": "WEB", "client": "WEB"}
        records = []
        page = 1
        while True:
            data = request(EM, dict(params, pageNumber=page))
            if not data.get("result"):
                if data.get("code") == 9201:  # Provider's explicit no-data result.
                    break
                raise ValueError(f"{ticker} 估值历史查询失败：{data.get('message')}")
            records.extend((r["TRADE_DATE"][:10], r["PE_TTM"], r["PS_TTM"])
                           for r in data["result"]["data"] if r["SECUCODE"] == ticker)
            if page >= int(data["result"]["pages"]):
                break
            page += 1
        return records, f"https://data.eastmoney.com/gzfx/detail/{code}.html"
    key = os.environ.get("SHARADAR_API_KEY")
    if not key and ticker != "AAPL":
        raise ValueError("多股美股历史行情需要已授权的 Sharadar 或按说明提供日期化日线 JSON。")
    params = {"api_key": key or "test-api-key", "ticker": ticker, "from": start, "to": end,
              "fields": "ticker,date,pe,ps", "sort": "date.asc", "format": "json", "limit": 1000}
    data = request(US, params)
    if not isinstance(data.get("data"), list):
        raise ValueError(f"{ticker} 未取得 Sharadar 日线")
    records = [(r["date"], r["pe"], r["ps"]) for r in data["data"] if r["ticker"] == ticker]
    return records, "https://sharadar.com/docs/daily"


def download(market, members, start, end):
    if market == "US" and not os.environ.get("SHARADAR_API_KEY") and any(m["ticker"] != "AAPL" for m in members):
        raise ValueError("未配置美股日线授权。可通过 --quotes 使用等口径历史日线。")
    def fetch(member):
        ticker = member["ticker"]
        try:
            rows, url = series(market, ticker, start, end)
        except (RuntimeError, ValueError) as exc:
            return member["id"], {"rows": [], "error": str(exc)}
        return member["id"], {"url": url, "rows": rows}

    with ThreadPoolExecutor(max_workers=4) as workers:
        return dict(workers.map(fetch, members))
