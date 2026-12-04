"""Retrieve the latest reported PE and PS at or before a valuation date."""
import argparse
from contextlib import redirect_stdout
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta, timezone
import json
import os
import re
import sys
from urllib.parse import urlencode
from urllib.request import urlopen


FIELDS = ("pe", "ps")


def quote(day, source):
    return {"anchor_date": day, "source": source, "date": None, "pe": None,
            "ps": None, "pe_date": None, "ps_date": None}


def accept(row, history):
    """Keep the most recent numeric observation independently for each field."""
    for item in history:
        day = item["date"]
        if day > row["anchor_date"]:
            continue
        for field in FIELDS:
            previous = row[field + "_date"]
            if previous and previous >= day:
                continue
            value = item.get(field)
            try:
                valid = Decimal(str(value)).is_finite()
            except InvalidOperation:
                valid = False
            if valid:
                row[field], row[field + "_date"] = value, day
    dates = {row[k + "_date"] for k in FIELDS if row[k + "_date"]}
    row["date"] = dates.pop() if len(dates) == 1 else None


def incomplete(row):
    return any(row[k] is None for k in FIELDS)


def cn_history(bs, ticker, start, end):
    code, exchange = ticker.split(".")
    symbol = f"{exchange.lower()}.{code}"
    query = bs.query_history_k_data_plus(symbol, "date,code,tradestatus,peTTM,psTTM",
                                          str(start), str(end), frequency="d", adjustflag="3")
    if query.error_code != "0":
        raise RuntimeError(f"BaoStock 行情查询返回 {query.error_code}")
    while query.next():
        day, returned, status, pe, ps = query.get_row_data()
        if status == "1" and returned == symbol and str(start) <= day <= str(end):
            yield {"date": day, "pe": pe, "ps": ps}
    if query.error_code != "0":
        raise RuntimeError(f"BaoStock 历史分页返回 {query.error_code}")


def china(day, tickers):
    import baostock as bs
    results = {}
    first = date(2000, 1, 4)
    with redirect_stdout(sys.stderr):
        if bs.login().error_code != "0":
            raise RuntimeError("BaoStock 登录失败")
        try:
            for ticker in tickers:
                if not re.fullmatch(r"(\d{6})\.(SH|SZ|BJ)", ticker):
                    raise ValueError("A 股代码应含交易所后缀，例如 600519.SH")
                row = results[ticker] = quote(day, "BaoStock peTTM / psTTM")
                end = date.fromisoformat(day)
                width = 1
                while incomplete(row) and end >= first:
                    start = max(first, end - timedelta(days=width-1))
                    try:
                        accept(row, cn_history(bs, ticker, start, end))
                    except RuntimeError as exc:
                        row["error"] = str(exc)
                        break
                    end = start - timedelta(days=1)
                    width = min(3650, width * 7)
        finally:
            bs.logout()
    return results


def us_rows(tickers, start, end, limit, skip=0):
    key = os.environ.get("SHARADAR_API_KEY")
    if not key and set(tickers) != {"AAPL"}:
        raise ValueError("美股通用接口需要已授权的 SHARADAR_API_KEY；公开测试权限可查 AAPL")
    params = {"api_key": key or "test-api-key", "from": start, "to": end,
              "ticker": ",".join(tickers), "fields": "ticker,date,pe,ps",
              "format": "json", "sort": "date.desc", "limit": limit, "skip": skip}
    with urlopen("https://api.sharadar.com/v1.0/data/daily?"+urlencode(params),timeout=30) as response:
        data = json.load(response)
    if not isinstance(data.get("data"),list):
        raise RuntimeError("Sharadar 未返回数据列表，请检查账号权限")
    return data["data"]


def usa(day, tickers):
    results = {ticker: quote(day, "Sharadar DAILY pe / ps") for ticker in tickers}
    for item in us_rows(tickers, day, day, len(tickers)):
        if item["ticker"] in results and item["date"] == day:
            accept(results[item["ticker"]], [item])
    end = str(date.fromisoformat(day) - timedelta(days=1))
    for ticker, row in results.items():
        row["ticker"] = ticker
        skip = 0
        page_size = 128
        while incomplete(row):
            history = us_rows([ticker], "1900-01-01", end, page_size, skip)
            accept(row, (item for item in history if item["ticker"] == ticker and item["date"] <= end))
            if len(history) < page_size:
                break
            skip += len(history)
    return results


def cn_latest(end):
    """Use liquid reference shares to check publication of daily valuation fields."""
    import baostock as bs
    with redirect_stdout(sys.stderr):
        if bs.login().error_code != "0":
            raise RuntimeError("BaoStock 登录失败")
        try:
            days = 14
            first = date(2000, 1, 4)  # Start of BaoStock daily stock history
            while end >= first:
                start = max(first, end - timedelta(days=days))
                dates = []
                for code in ("sh.600519", "sz.000001"):
                    q = bs.query_history_k_data_plus(
                        code, "date,code,tradestatus,peTTM,psTTM", str(start), str(end),
                        frequency="d", adjustflag="3")
                    if q.error_code != "0":
                        raise RuntimeError(f"BaoStock 行情查询返回 {q.error_code}")
                    while q.next():
                        day, returned, status, pe, ps = q.get_row_data()
                        if returned == code and status == "1" and (pe or ps):
                            dates.append(date.fromisoformat(day))
                if dates:
                    return max(dates)
                end = start - timedelta(days=1)
                days *= 2
        finally:
            bs.logout()
    raise ValueError("BaoStock 未返回可核验的行情日")


def last_closed_session(calendar, now):
    local_day = now.astimezone(calendar.tz).date()
    session = calendar.date_to_session(local_day.isoformat(), direction="previous")
    if calendar.session_close(session) > now:
        session = calendar.previous_session(session)
    return session


def latest(market, tickers, now):
    import exchange_calendars as xc
    calendar = xc.get_calendar("XSHG" if market == "A" else "XNYS")
    last_close = last_closed_session(calendar, now)
    if market == "A":
        day = cn_latest(last_close.date())
    else:
        # The market reference prevents a suspended target moving the cohort back.
        symbols = list(dict.fromkeys(["AAPL", *tickers]))
        rows = us_rows(symbols, "1980-01-01", str(last_close.date()), 1)
        if not rows:
            raise ValueError("Sharadar 未返回可核验的行情日")
        day = date.fromisoformat(rows[0]["date"])
    if day > last_close.date() or not calendar.is_session(day.isoformat()):
        raise ValueError("来源日期不属于已收盘的交易日")
    close = calendar.session_close(day.isoformat()).astimezone(calendar.tz)
    quotes = (china if market == "A" else usa)(str(day), tickers)
    return {"date_mode": "latest", "requested_date": str(now.astimezone(calendar.tz).date()),
            "called_at": now.isoformat(), "close_at": close.isoformat(),
            "latest_closed_date": str(last_close.date()), "quotes": quotes}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("market",choices=("A","US"))
    ap.add_argument("date", help="latest 或历史交易日 YYYY-MM-DD")
    ap.add_argument("tickers",nargs="+")
    args = ap.parse_args()
    try:
        tickers = list(dict.fromkeys(ticker.upper() for ticker in args.tickers))
        if args.date == "latest":
            result = latest(args.market, tickers, datetime.now(timezone.utc))
        else:
            day = date.fromisoformat(args.date).isoformat()
            result = (china if args.market == "A" else usa)(day, tickers)
    except (OSError,ValueError,RuntimeError,ImportError) as exc:
        # HTTP exception URLs can contain a private API key.
        sys.exit(f"取数失败：{type(exc).__name__}" if isinstance(exc,OSError) else str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))
