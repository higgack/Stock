"""🔢 긴 재무 — 손익·재무상태·현금흐름을 연간 10년, 분기 12개로 한 표에(사용자 2026-12-26 TenQ 화면을 보고 "우리쪽에 좀 부족한게 숫자쪽").

원천(무료 · AI 0): 미국 = SEC EDGAR companyfacts(공시 원본, 회사당 호출 1번) · 한국 = DART 정기보고서(`dart_client`) ·
대만 = FinMind · 그 밖 = 야후(4~5년). 어느 원천으로 몇 해를 받았는지 표가 말한다.

지키는 것
  · 비율(증가율·이익률)은 저장하지 않고 볼 때마다 금액에서 만든다 — 금액과 비율이 어긋날 수 없다.
  · 공시된 값이 아니라 우리가 계산한 값에는 표시를 단다(`calc`): EBITDA·FCF·4분기(연간에서 앞 분기를 뺀 값).
  · 같은 기간을 여러 보고서가 다르게 적으면 **나중에 낸 것**을 쓴다. 단 4분기 뺄셈은 처음 낸 값끼리(고쳐 낸 연간에서 고치기 전 분기를 빼지 않게).
  · 주당 값과 주식 수는 액면분할을 소급한다. 분할 이력을 못 받으면 그 줄을 비우고 사유를 적는다.
  · 끝나면 검산한다(`audit`): 분기 넷의 합 = 연간 · 매출 − 원가 = 총이익 · 자산 = 부채 + 자본.

  cd ~/stock && .venv/bin/python -m bot.longfin NVDA 005930.KS
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.longfin")
YEARS, QUARTERS = 11, 16            # 보여 주는 것(10년 · 12분기)보다 한 해 더 — 가장 오래된 칸의 전년비가 비지 않게
G = "us-gaap"

# 줄(키, 이름, 표, 종류) — 종류: m 금액 · e 주당 · s 주식 수
ROWS = [("rev", "매출액", "is", "m"), ("cogs", "매출원가", "is", "m"), ("gp", "매출총이익", "is", "m"), ("sga", "판매관리비", "is", "m"),
        ("rd", "연구개발비", "is", "m"), ("op", "영업이익", "is", "m"), ("ebitda", "EBITDA", "is", "m"), ("int", "이자비용", "is", "m"),
        ("pbt", "세전이익", "is", "m"), ("tax", "법인세비용", "is", "m"), ("ni", "순이익", "is", "m"), ("eps", "주당순이익(희석)", "is", "e"),
        ("sh", "희석 주식 수", "is", "s"),
        ("cash", "현금·현금성자산", "bs", "m"), ("ar", "매출채권", "bs", "m"), ("inv", "재고자산", "bs", "m"), ("ca", "유동자산", "bs", "m"),
        ("assets", "자산총계", "bs", "m"), ("cl", "유동부채", "bs", "m"), ("ltd", "장기차입금", "bs", "m"), ("liab", "부채총계", "bs", "m"),
        ("eq", "자본총계", "bs", "m"),
        ("ocf", "영업활동현금흐름", "cf", "m"), ("capex", "설비투자", "cf", "m"), ("fcf", "잉여현금흐름(FCF)", "cf", "m"), ("da", "감가상각비", "cf", "m"),
        ("buy", "자사주 매입", "cf", "m"), ("div", "배당금 지급", "cf", "m")]
KIND = {k: t for k, _n, _s, t in ROWS} | {"mkt": "m", "gna": "m"}
STOCK = {k for k, _n, s, _t in ROWS if s == "bs"}          # 시점 값 — 빼지 않는다
FLOW = [k for k, _n, s, _t in ROWS if s != "bs" and k not in ("ebitda", "fcf")] + ["mkt", "gna"]

# 앞에 있는 이름이 먼저. 회사가 도중에 이름을 바꾸므로 기간마다 따로 고른다.
TAGS = {
    "rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet", "SalesRevenueGoodsNet", "RevenuesNetOfInterestExpense"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "gp": ["GrossProfit"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "mkt": ["SellingAndMarketingExpense", "MarketingExpense"], "gna": ["GeneralAndAdministrativeExpense"],
    "rd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost", "TechnologyAndInfrastructureExpense"],
    "op": ["OperatingIncomeLoss"],
    "int": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestAndDebtExpense"],
    "pbt": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "ni": ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
    "eps": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
    "sh": ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "ar": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "inv": ["InventoryNet"],
    "ca": ["AssetsCurrent"], "assets": ["Assets"], "cl": ["LiabilitiesCurrent"],
    "ltd": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebt"],
    "liab": ["Liabilities"],
    "eq": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortization", "Depreciation"],
    "buy": ["PaymentsForRepurchaseOfCommonStock"],
    "div": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
}
# 외국 회사(20-F)는 IFRS 이름으로 낸다
IFRS = {
    "rev": ["Revenue", "RevenueFromContractsWithCustomers"], "cogs": ["CostOfSales"], "gp": ["GrossProfit"], "sga": ["SellingGeneralAndAdministrativeExpense"],
    "rd": ["ResearchAndDevelopmentExpense"], "op": ["ProfitLossFromOperatingActivities"], "int": ["FinanceCosts", "InterestExpense"], "pbt": ["ProfitLossBeforeTax"],
    "tax": ["IncomeTaxExpenseContinuingOperations"], "ni": ["ProfitLossAttributableToOwnersOfParent", "ProfitLoss"], "eps": ["DilutedEarningsLossPerShare"],
    "sh": ["AdjustedWeightedAverageShares"], "cash": ["CashAndCashEquivalents"], "ar": ["TradeAndOtherCurrentReceivables", "CurrentTradeReceivables"], "inv": ["Inventories"],
    "ca": ["CurrentAssets"], "assets": ["Assets"], "cl": ["CurrentLiabilities"], "ltd": ["LongtermBorrowings", "NoncurrentPortionOfNoncurrentBorrowings"], "liab": ["Liabilities"],
    "eq": ["Equity"], "ocf": ["CashFlowsFromUsedInOperatingActivities"], "capex": ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
    "da": ["DepreciationAndAmortisationExpense", "AdjustmentsForDepreciationAndAmortisationExpense"], "buy": ["PaymentsToAcquireOrRedeemEntitysShares"], "div": ["DividendsPaidClassifiedAsFinancingActivities"],
}
ANNUAL = ("10-K", "20-F", "40-F")


def _today() -> date:
    return datetime.now(timezone(timedelta(hours=9))).date()


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _near(a: str, b: str, days: int = 10) -> bool:
    return abs((_d(a) - _d(b)).days) <= days


# ── 미국: 공시 원본 → 기간별 값 ─────────────────────────────────────────
def _unit(units: dict, kind: str) -> str | None:
    if kind == "s":
        return "shares" if "shares" in units else None
    want = [u for u in units if (u.endswith("/shares") if kind == "e" else "/" not in u and u != "shares")]
    return max(want, key=lambda u: max((f.get("end", "") for f in units[u]), default="")) if want else None


def spans(facts: dict, key: str, tags: list[str], money: str | None = None) -> dict[tuple[str, str], tuple[dict, dict]]:
    """(시작, 끝) → (처음 낸 것, 가장 나중에 낸 것). 기간마다 앞선 이름이 이긴다 — 단 매출은 더 큰 쪽(일부만 담은 이름을 피한다)."""
    out: dict[tuple[str, str], tuple[dict, dict]] = {}
    for t in tags:
        units = (facts.get(t) or {}).get("units") or {}
        u = _unit(units, KIND[key])
        if not u or money and KIND[key] == "m" and money in units and u != money and (u := money) is None:
            continue
        got = defaultdict(list)
        for f in units[u]:
            if isinstance(f.get("val"), (int, float)) and f.get("end") and f.get("filed"):
                got[(f.get("start") or "", f["end"])].append(f)
        for k, fs in got.items():
            fs.sort(key=lambda f: f["filed"])
            if k not in out or key == "rev" and abs(fs[-1]["val"]) > abs(out[k][1]["val"]) * 1.0001:
                out[k] = (fs[0], fs[-1])
    return out


def fiscal(facts: dict, tags: dict[str, list[str]]) -> dict[str, str]:
    """회계연도 마지막 날 → 'FY2026'. 회사가 보고서에 적은 회계연도를 따르고, 끝난 해와 1년 넘게 다르면 끝난 해를 쓴다."""
    by: dict[str, dict] = {}
    for key in ("ni", "rev", "ocf"):
        for (s, e), (_a, f) in spans(facts, key, tags[key]).items():
            if s and 340 <= (_d(e) - _d(s)).days <= 380:
                by.setdefault(e, f)
    first: dict[str, tuple[str, int]] = {}
    for key in ("ni", "assets", "ocf"):
        for t in tags[key]:
            for fs in ((facts.get(t) or {}).get("units") or {}).values():
                last: dict[str, str] = {}
                for f in fs:
                    if str(f.get("form", "")).startswith(ANNUAL) and f.get("accn"):
                        last[f["accn"]] = max(last.get(f["accn"], ""), f["end"])
                for f in fs:
                    if last.get(f.get("accn")) == f["end"] and f.get("fy") and f["end"] in by and (f["end"] not in first or f["filed"] < first[f["end"]][0]):
                        first[f["end"]] = (f["filed"], int(f["fy"]))
    # 연간 보고서의 마지막 날과 그 결산일에서 꼭 몇 해 전만 — 최근 열두 달 합을 회계연도로 읽지 않는다(아마존). 몇 해 전은 법인이 바뀌어
    # 이 번호로는 비교 숫자만 남은 해다(브로드컴)
    def year_end(x):
        return x in first or any(abs(d - round(d / 365.25) * 365.25) <= 8 for y in first if (d := (_d(y) - _d(x)).days) > 0)
    out = {}
    for e in sorted(x for x in by if year_end(x)):
        fy = first.get(e, ("", 0))[1]
        out[e] = f"FY{fy if abs(fy - int(e[:4])) <= 1 else int(e[:4]) - (int(e[5:7]) == 1 and int(e[8:]) <= 7)}"
    # 같은 이름이 두 번이면(결산월 변경 등) 끝난 해로 가른다
    seen: dict[str, str] = {}
    for e, n in list(out.items()):
        if n in seen:
            out[e] = f"FY{e[:4]}" if f"FY{e[:4]}" not in out.values() else f"{n}({e[:7]})"
        seen[out[e]] = e
    return out


def _factor(filed: str, splits: list) -> float:
    """그 보고서가 나온 뒤에 있었던 분할만 곱한다 — 뒤에 낸 보고서는 이미 소급돼 있다."""
    x = 1.0
    for d, r in splits or []:
        if filed < d:
            x *= r
    return x


def _val(key: str, f: dict, splits) -> float:
    k = KIND[key]
    return f["val"] / _factor(f["filed"], splits) if k == "e" else f["val"] * _factor(f["filed"], splits) if k == "s" else f["val"]


def from_sec(data: dict, splits: list | None) -> dict:
    """companyfacts JSON → 표. splits=None 이면 분할 이력을 모른다는 뜻(주당 줄을 비운다)."""
    fx = data.get("facts") or {}
    us, ifrs = fx.get(G) or {}, fx.get("ifrs-full") or {}
    end = lambda x, t: max((f["end"] for n in t["assets"] for u in ((x.get(n) or {}).get("units") or {}).values() for f in u), default="")   # noqa: E731
    facts, tags = (ifrs, IFRS) if end(ifrs, IFRS) > end(us, TAGS) else (us, TAGS)
    if not facts:
        raise LookupError("SEC 에 재무 자료가 없습니다")
    cur = next((u for n in tags["assets"] + tags["ni"] if (u := _unit((facts.get(n) or {}).get("units") or {}, "m"))), "USD")
    sp = {k: spans(facts, k, t, cur) for k, t in tags.items()}
    if splits is None:
        sp["eps"], sp["sh"] = {}, {}
    fys = fiscal(facts, tags)
    ends = sorted(fys)[-YEARS:]
    ann = {e: {} for e in ends}
    calc: dict[str, set] = defaultdict(set)
    for key, got in sp.items():
        for (s, e), (_a, f) in got.items():
            y = e if e in ann else next((x for x in ends if key in STOCK and _near(x, e, 4)), None)
            if y and (key in STOCK if not s else 340 <= (_d(e) - _d(s)).days <= 380):
                ann[y][key] = _val(key, f, splits)
    # 분기: 그대로 낸 석 달 값이 있으면 그것, 없으면 같은 날 시작한 누적끼리 뺀다
    q: dict[str, dict] = defaultdict(dict)
    for key, got in sp.items():
        if key in STOCK:
            for (s, e), (_a, f) in got.items():
                if not s:
                    q[e][key] = f["val"]
            continue
        by = defaultdict(list)
        for (s, e), ab in got.items():
            if not s:
                continue
            n = (_d(e) - _d(s)).days
            if 75 <= n <= 105:
                q[e][key] = _val(key, ab[1], splits)
            if n <= 380:
                by[s].append((e, ab))
        if key in ("eps", "sh"):                 # 주당 값은 빼서 만들 수 없다 — 아래에서 순이익 ÷ 주식 수로
            continue
        for xs in by.values():
            xs.sort(key=lambda x: x[0])
            for (e0, a), (e1, b) in zip(xs, xs[1:], strict=False):
                if key not in q[e1] and 75 <= (_d(e1) - _d(e0)).days <= 105:
                    q[e1][key] = b[0]["val"] - a[0]["val"]
                    calc[e1].add(key)
    # 넷째 분기: 누적이 없는 회사는 연간에서 앞 세 분기를 뺀다
    for y in fys:
        prev = [e for e in sorted(q) if 0 < (_d(y) - _d(e)).days <= 290 and "ni" in q[e]]
        for key in FLOW:
            s = next((x for x in sp[key] if x[1] == y and x[0] and 340 <= (_d(y) - _d(x[0])).days <= 380), None) if key in sp else None
            if key in ("eps", "sh") or not s or key in q.get(y, {}) or len(prev) < 3 or not all(key in q[e] for e in prev[-3:]):
                continue
            q[y][key] = sp[key][s][0]["val"] - sum(q[e][key] for e in prev[-3:])
            calc[y].add(key)
        if y in q and "eps" not in q[y] and "eps" in ann.get(y, {}) and len(prev) >= 3 and all("eps" in q[e] for e in prev[-3:]):
            q[y]["eps"] = ann[y]["eps"] - sum(q[e]["eps"] for e in prev[-3:])
            calc[y].add("eps")
    qs = [e for e in sorted(q) if "ni" in q[e] or "rev" in q[e]][-QUARTERS:]
    out = {"cur": cur, "src": "SEC EDGAR 공시 원본(10-K·10-Q)" if tags is TAGS else "SEC EDGAR 공시 원본(20-F)", "name": data.get("entityName") or "",
           "a": [{"p": fys[e], "end": e, "v": ann[e], "c": []} for e in ends if ann[e]],
           "q": [{"p": qname(e, fys), "end": e, "v": dict(q[e]), "c": sorted(calc[e])} for e in qs], "note": []}
    if splits is None:
        out["note"].append("액면분할 이력을 못 받아 주당순이익과 주식 수를 비웠습니다. 다시 열면 다시 묻습니다.")
    if splits:
        out["note"].append("주당순이익과 주식 수는 액면분할을 소급한 값입니다(" + ", ".join(f"{d} {r:g}:1" for d, r in splits[-3:]) + ").")
    return finish(out)


def qname(e: str, fys: dict[str, str]) -> str:
    """분기 이름 — 회계연도 끝에서 몇 달 전에 끝났나로 정한다. 아직 끝나지 않은 해는 마지막 회계연도에서 센다."""
    if not fys:
        return e[:7]
    y = next((x for x in sorted(fys) if x >= e or _near(x, e, 6)), None)
    if y:
        n = round((_d(y) - _d(e)).days / 91.3)
        return f"{fys[y]} {4 - n}분기" if 0 <= n <= 3 else e[:7]
    last = max(fys)
    n = round((_d(e) - _d(last)).days / 91.3)
    return f"FY{int(fys[last][2:6]) + (n + 3) // 4} {(n - 1) % 4 + 1}분기" if n >= 1 and fys[last][2:6].isdigit() else e[:7]


def finish(out: dict) -> dict:
    """우리가 만드는 줄과 검산. 원천이 준 값은 덮지 않는다."""
    for x in out["a"] + out["q"]:
        v, c = x["v"], set(x["c"])

        def put(k, val, v=v, c=c):
            if k not in v and val is not None:
                v[k] = val
                c.add(k)
        if "rev" in v and "cogs" in v:
            put("gp", v["rev"] - v["cogs"])
        elif "rev" in v and "gp" in v:
            put("cogs", v["rev"] - v["gp"])
        if "op" in v and "da" in v:
            put("ebitda", v["op"] + abs(v["da"]))
        if "capex" in v:
            v["capex"] = abs(v["capex"])
        if "mkt" in v and "gna" in v:                            # 판매비와 관리비를 따로 적는 회사(메타·알파벳·아마존)
            put("sga", v["mkt"] + v["gna"])
        v.pop("mkt", None), v.pop("gna", None)
        c -= {"mkt", "gna"}
        if "ocf" in v and "capex" in v:
            put("fcf", v["ocf"] - v["capex"])
        if "assets" in v and "eq" in v:
            put("liab", v["assets"] - v["eq"])
        for k in ("buy", "div", "da"):
            if k in v:
                v[k] = abs(v[k])
        x["c"] = sorted(c)
    out["chk"] = audit(out)
    return out


def audit(t: dict) -> list[dict]:
    """검산 — [{n 이름, ok 맞은 수, of 잰 수, bad 어긋난 곳}]. 잰 것이 없으면 0/0 으로 남긴다(통과가 아니다)."""
    def one(name, pairs):
        bad = [f"{p}({(a / b - 1) * 100:+.1f}%)" if b else p for p, a, b in pairs if abs(a - b) > max(abs(b) * 0.015, 1)]
        return {"n": name, "ok": len(pairs) - len(bad), "of": len(pairs), "bad": bad}
    q4 = []
    t = {"a": t["a"][-10:], "q": t["q"][-12:]}                  # 화면에 보이는 칸만
    for y in t["a"]:
        four = [x for x in t["q"] if 0 <= (_d(y["end"]) - _d(x["end"])).days <= 290]
        for k in ("rev", "ni", "ocf"):
            if len(four) == 4 and k in y["v"] and all(k in x["v"] for x in four):
                q4.append((f"{y['p']} {dict((a, b) for a, b, *_ in ROWS)[k]}", sum(x["v"][k] for x in four), y["v"][k]))
    xs = t["a"] + t["q"]
    gp = [(x["p"], x["v"]["rev"] - x["v"]["cogs"], x["v"]["gp"]) for x in xs if {"rev", "cogs", "gp"} <= set(x["v"]) and not {"gp", "cogs"} & set(x["c"])]
    bs = [(x["p"], x["v"]["liab"] + x["v"]["eq"], x["v"]["assets"]) for x in xs if {"liab", "eq", "assets"} <= set(x["v"]) and "liab" not in x["c"]]
    return [one("분기 넷의 합 = 연간", q4), one("매출 − 원가 = 총이익", gp), one("부채 + 자본 = 자산", bs)]


# ── 한국: DART ───────────────────────────────────────────────────────
KR = {"매출": "rev", "매출원가": "cogs", "매출총이익": "gp", "판관비": "sga", "영업이익": "op", "금융비용": "int", "세전이익": "pbt", "법인세비용": "tax", "EPS": "eps",
      "현금성자산": "cash", "매출채권": "ar", "재고자산": "inv", "유동자산": "ca", "자산총계": "assets", "유동부채": "cl", "장기차입금": "ltd", "부채총계": "liab", "자본총계": "eq",
      "영업활동현금흐름": "ocf", "유형자산취득": "capex", "감가상각비": "da", "배당금지급": "div"}


def from_dart(annual: list[dict], quarters: list[dict], splits: list | None) -> dict:
    """정규화된 DART 재무(연도별 · 분기별) → 표. 순이익은 모든 칸에 지배주주 몫이 있을 때만 그것을 쓴다(칸마다 급이 섞이지 않게)."""
    if not annual and not quarters:
        raise LookupError("DART 에 정기보고서 재무가 없습니다")
    own = all((x["financials"] or {}).get("지배주주순이익") is not None for x in annual + quarters)
    comp = next((n for x in reversed(annual + quarters) if (n := ((x["financials"] or {}).get("_component_accounts") or {}).get("매출"))), None)

    def col(p, end, fin, filed, c=()):
        v = {b: fin[a] for a, b in KR.items() if isinstance(fin.get(a), (int, float))}
        n = fin.get("지배주주순이익" if own else "당기순이익")
        if n is not None:
            v["ni"] = n
        if splits is None:
            v.pop("eps", None)
        elif "eps" in v:
            v["eps"] = v["eps"] / _factor(filed, splits)
        return {"p": p, "end": end, "v": v, "c": list(c)}
    a = [col(f"FY{x['year']}", f"{x['year']}-12-31", x["financials"], f"{x['year'] + 1}-03-31") for x in sorted(annual, key=lambda x: x["year"])]
    q = []
    for x in quarters:
        y, n = x["year"], x["quarter"]
        end = f"{y}-{('03-31', '06-30', '09-30', '12-31')[n - 1]}"
        c = [KR[k] for k in ("매출", "매출원가", "매출총이익", "판관비", "영업이익", "금융비용", "세전이익", "법인세비용", "EPS") if n == 4] + (["ni"] if n == 4 else []) + (["ocf", "capex", "da", "div"] if n > 1 else [])
        q.append(col(f"FY{y} {n}분기", end, x["financials"], f"{y + (n == 4)}-{('05-15', '08-14', '11-14', '03-31')[n - 1]}"))
        q[-1]["c"] = [k for k in c if k in q[-1]["v"]]
    note = ["순이익은 지배주주 몫입니다." if own else "순이익은 비지배 몫까지 더한 연결 총액입니다.", "주당순이익은 기본 주당순이익입니다.", "한국 공시에는 연구개발비와 희석 주식 수가 재무제표 본문에 없어 비어 있습니다."]
    if comp:
        note.append(f"이 회사는 총매출을 공시하지 않아 '매출액' 줄이 {comp}입니다.")
    if splits is None:
        note.append("액면분할 이력을 못 받아 주당순이익을 비웠습니다. 다시 열면 다시 묻습니다.")
    fs = {x.get("fs_div") for x in annual + quarters}
    return finish({"cur": "KRW", "src": "DART 정기보고서(" + ("연결" if fs == {"CFS"} else "별도" if fs == {"OFS"} else "연결·별도 섞임") + ")", "name": "", "a": a, "q": q, "note": note})


def _kr(tk: str, splits) -> dict:
    from bot.dart_client import dart_ready, get_dart
    from bot.dart_quarterly import get_quarterly_series
    from bot.pool import map_bounded
    dart = get_dart()
    if not dart_ready(dart):
        raise LookupError("DART 인증키가 없습니다")
    qs = get_quarterly_series(dart, tk, n=QUARTERS) or []
    div, y0 = (qs[-1]["fs_div"] if qs else "CFS"), _today().year - 1
    got = [None] * YEARS

    def one(i):
        got[i] = dart.get_normalized_financials(tk, year=y0 - i, fs_div=div)
    map_bounded(one, list(range(YEARS)))
    return from_dart([x for x in got if x and x.get("financials")], [q for q in qs if q.get("financials")], splits)


# ── 대만: FinMind ─────────────────────────────────────────────────────
TW = {"Revenue": "rev", "CostOfGoodsSold": "cogs", "GrossProfit": "gp", "OperatingIncome": "op", "PreTaxIncome": "pbt", "TAX": "tax", "EquityAttributableToOwnersOfParent": "ni", "EPS": "eps"}
TWB = {"CashAndCashEquivalents": "cash", "AccountsReceivableNet": "ar", "Inventories": "inv", "CurrentAssets": "ca", "TotalAssets": "assets", "CurrentLiabilities": "cl",
       "LongtermBorrowings": "ltd", "Liabilities": "liab", "Equity": "eq"}
TWC = {"CashFlowsFromOperatingActivities": "ocf", "PropertyAndPlantAndEquipment": "capex", "Depreciation": "da", "CashDividendsPaid": "div"}


def from_finmind(inc: list[dict], bal: list[dict], cf: list[dict]) -> dict:
    """손익은 분기 단독, 현금흐름은 연초부터 누적으로 온다(TSMC 실측 2026-12-26). 연간 = 분기 넷의 합."""
    q: dict[str, dict] = defaultdict(dict)
    for rows, m in ((inc, TW), (bal, TWB)):
        for r in rows or []:
            if r.get("type") in m and isinstance(r.get("value"), (int, float)):
                q[r["date"]][m[r["type"]]] = r["value"]
    cum: dict[str, dict] = defaultdict(dict)
    for r in cf or []:
        if r.get("type") in TWC and isinstance(r.get("value"), (int, float)):
            cum[r["date"]][TWC[r["type"]]] = r["value"]
    calc: dict[str, set] = defaultdict(set)
    before = {"06-30": "03-31", "09-30": "06-30", "12-31": "09-30"}
    for d, v in cum.items():
        for k, x in v.items():
            if d[5:] == "03-31":
                q[d][k] = x
            elif (b := cum.get(f"{d[:4]}-{before.get(d[5:], '')}")) and k in b:
                q[d][k] = x - b[k]
                calc[d].add(k)
    ds = [d for d in sorted(q) if "rev" in q[d] or "ni" in q[d]]
    if not ds:
        raise LookupError("FinMind 에 재무 자료가 없습니다")
    a = []
    for y in sorted({d[:4] for d in ds}):
        four = [q.get(f"{y}-{m}") for m in ("03-31", "06-30", "09-30", "12-31")]
        if not all(four):
            continue
        v = {k: sum(x[k] for x in four) for k in set(TW.values()) if all(k in x for x in four)}
        v |= {k: x for k, x in four[3].items() if k in STOCK} | cum.get(f"{y}-12-31", {})
        a.append({"p": f"FY{y}", "end": f"{y}-12-31", "v": v, "c": sorted(set(TW.values()) & set(v))})
    return finish({"cur": "TWD", "src": "대만 거래소 공시(FinMind)", "name": "", "a": a[-YEARS:],
                   "q": [{"p": f"FY{d[:4]} {(int(d[5:7]) + 2) // 3}분기", "end": d, "v": q[d], "c": sorted(calc[d])} for d in ds[-QUARTERS:]],
                   "note": ["대만은 분기 손익만 따로 공시되어 연간 손익은 분기 넷을 더한 값입니다.", "주당순이익은 기본 주당순이익이고 액면분할을 소급하지 않은 공시 그대로입니다."]})


def _tw(tk: str, _splits) -> dict:
    from bot import finmind_client as fm
    code, start = fm._tw_code(tk), f"{_today().year - YEARS}-01-01"
    return from_finmind(*(fm._fetch(d, code, start) for d in ("TaiwanStockFinancialStatements", "TaiwanStockBalanceSheet", "TaiwanStockCashFlowsStatement")))


# ── 그 밖의 시장: 야후 ─────────────────────────────────────────────────
YH = {"rev": ("Total Revenue", "Operating Revenue"), "cogs": ("Cost Of Revenue",), "gp": ("Gross Profit",), "sga": ("Selling General And Administration",), "rd": ("Research And Development",),
      "op": ("Operating Income",), "ebitda": ("EBITDA",), "int": ("Interest Expense",), "pbt": ("Pretax Income",), "tax": ("Tax Provision",), "ni": ("Net Income",), "eps": ("Diluted EPS",),
      "sh": ("Diluted Average Shares",), "cash": ("Cash And Cash Equivalents",), "ar": ("Accounts Receivable",), "inv": ("Inventory",), "ca": ("Current Assets",), "assets": ("Total Assets",),
      "cl": ("Current Liabilities",), "ltd": ("Long Term Debt",), "liab": ("Total Liabilities Net Minority Interest",), "eq": ("Total Equity Gross Minority Interest", "Stockholders Equity"),
      "ocf": ("Operating Cash Flow",), "capex": ("Capital Expenditure",), "fcf": ("Free Cash Flow",), "da": ("Depreciation And Amortization", "Depreciation Amortization Depletion"),
      "buy": ("Repurchase Of Capital Stock",), "div": ("Cash Dividends Paid", "Common Stock Dividend Paid")}


def from_yahoo(fins: dict, cur: str) -> dict:
    """스냅샷의 재무제표 → 표. 야후는 EBITDA·FCF 까지 준다(우리 계산이 아니다)."""
    def cols(kind):
        by: dict[str, dict] = defaultdict(dict)
        for st in ("income_statement", "balance_sheet", "cash_flow"):
            for r in ((fins or {}).get(st) or {}).get(kind) or []:
                for k, names in YH.items():
                    if (x := next((r[n] for n in names if isinstance(r.get(n), (int, float)) and r[n] == r[n]), None)) is not None:
                        by[str(r.get("period") or "")[:10]].setdefault(k, x)
        return {d: v for d, v in sorted(by.items()) if len(d) == 10 and ("rev" in v or "ni" in v)}
    a, q = cols("annual"), cols("quarterly")
    if not a and not q:
        raise LookupError("야후에 재무 자료가 없습니다")
    fys = {d: f"FY{d[:4]}" for d in a}
    return finish({"cur": cur, "src": "야후 파이낸스", "name": "", "a": [{"p": fys[d], "end": d, "v": v, "c": []} for d, v in a.items()],
                   "q": [{"p": qname(d, fys), "end": d, "v": v, "c": []} for d, v in q.items()], "note": [f"이 시장은 무료 공시 원본이 없어 야후가 주는 연간 {len(a)}년, 분기 {len(q)}개까지만 나옵니다."]})


def _yahoo(tk: str, _splits) -> dict:
    from bot.stock_snapshot import collect_stock_snapshot
    s = collect_stock_snapshot(tk) or {}
    return from_yahoo(s.get("financials") or {}, s.get("financial_currency") or s.get("currency") or "")


def _us(tk: str, splits) -> dict:
    from bot import edgar_client as ec
    cik = ec._ticker_to_cik(tk.replace(".", "-"))
    if not cik:
        raise LookupError("SEC 에 없는 종목입니다")
    out = from_sec(ec._get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", timeout=40).json(), splits)
    try:                                         # 외국 회사는 연간만, 늦게 낸다 — 빠진 해와 분기를 야후로 잇고 그 칸에 적는다
        if not out["q"]:
            y = _yahoo(tk, None)
            if y["cur"] == out["cur"]:
                last = out["a"][-1]["end"] if out["a"] else ""
                more = [dict(x, s="야후") for x in y["a"] if x["end"] > last and not _near(x["end"], last or "1900-01-01", 20)]
                out["a"], out["q"] = (out["a"] + more)[-YEARS:], [dict(x, s="야후") for x in y["q"]]
                out["note"].append("SEC 에 분기 보고서를 내지 않는 회사라 분기" + (f"와 {', '.join(x['p'] for x in more)}" if more else "") + "는 야후 값입니다.")
                out["chk"] = audit(out)
    except Exception as exc:                     # noqa: BLE001 — 곁들이가 본 표를 막지 않는다
        log.info("longfin: %s 야후로 잇지 못했습니다: %s", tk, exc)
    return out


# ── 저장 ─────────────────────────────────────────────────────────────
TTL, VER = 12 * 3600, 1


def _path(tk: str) -> Path:
    return Path(os.environ.get("TRADINGAGENTS_LONGFIN") or Path.home() / ".tradingagents" / "longfin") / f"{tk.replace('/', '_')}.json"


def _splits(tk: str) -> list | None:
    from bot.per_band import _price_history
    _px, sp, known = _price_history(tk, 12)
    return sp if known else None


def get(tk: str, *, fresh: bool = False, now: float | None = None) -> dict:
    """표 하나. 12시간 안의 저장분이면 그대로, 새로 못 받으면 옛 저장분을 사유와 함께 준다."""
    from bot.market import detect_market
    now, f = now or time.time(), _path(tk)
    old = None
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
        old = old if old.get("ver") == VER else None
    except (OSError, ValueError, AttributeError):
        pass
    if old and not fresh and now - old["at"] < (TTL if not old.get("part") else 900):
        return old
    mk = detect_market(tk)
    try:
        sp = _splits(tk) if mk in ("US", "KR") else []
        try:
            out = {"US": _us, "KR": _kr, "TW": _tw}.get(mk, _yahoo)(tk, sp)
        except Exception as exc:                 # noqa: BLE001 — 공시 원본이 막히면 야후로, 막힌 사유와 함께
            if mk not in ("US", "KR", "TW") or old:
                raise
            out = _yahoo(tk, sp)
            out["note"].insert(0, f"공시 원본을 받지 못해({exc if isinstance(exc, LookupError) else type(exc).__name__}) 야후 값으로 대신했습니다.")
            sp = None                            # 짧게만 믿고 곧 원본을 다시 묻는다
        out |= {"t": tk, "mk": mk, "at": now, "ver": VER, "part": sp is None}
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, f)
        return out
    except Exception as exc:                     # noqa: BLE001 — 사유를 화면이 말한다
        log.warning("longfin: %s 수집 실패", tk, exc_info=not isinstance(exc, LookupError))
        why = str(exc) if isinstance(exc, LookupError) else f"원천이 답하지 않습니다({type(exc).__name__})"
        if old:
            return dict(old, stale=why)
        raise LookupError(why) from exc


def recent(tk: str) -> list[tuple]:
    """분기 [(끝난 날, 이름표, 매출, 영업이익, 재고, 통화, 출처)] 오래된 것부터 — 회사 숫자를 싣는 다른 화면이 같이 쓴다. 매출이 없으면 예외."""
    t = get(tk)
    short = "SEC" if t["src"].startswith("SEC") else "FinMind" if "FinMind" in t["src"] else "DART" if "DART" in t["src"] else "Yahoo"
    out = [(x["end"], x["p"], x["v"]["rev"], x["v"].get("op"), x["v"].get("inv"), t["cur"], "Yahoo" if x.get("s") else short) for x in t["q"] if x["v"].get("rev")]
    if not out:
        raise LookupError("분기 매출 없음")
    return out


def pair(tk: str) -> tuple[tuple, tuple | None]:
    """(최근 분기, 한 해 전 같은 분기 또는 None) — `recent` 의 줄."""
    rs = recent(tk)
    return rs[-1], next((r for r in rs if 350 <= (_d(rs[-1][0]) - _d(r[0])).days <= 380), None)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="긴 재무 점검")
    ap.add_argument("ticker", nargs="+")
    bad = 0
    for tk in ap.parse_args(argv).ticker:
        try:
            t = get(tk.upper(), fresh=True)
        except LookupError as exc:
            print(f"❌ {tk} — {exc}")
            bad += 1
            continue
        print(f"{'⚠️ 옛 저장분 · ' + t['stale'] if t.get('stale') else '✅'} {t['t']} · {t['src']} · {t['cur']} · 연간 {len(t['a'])}개({t['a'][0]['p'] if t['a'] else '—'}~{t['a'][-1]['p'] if t['a'] else '—'}) · 분기 {len(t['q'])}개(~{t['q'][-1]['p'] if t['q'] else '—'})")
        for c in t["chk"]:
            print(f"   {'❓ 잰 것 없음' if not c['of'] else '✅' if c['ok'] == c['of'] else '⚠️'} {c['n']} {c['ok']}/{c['of']}" + (f" — {', '.join(c['bad'][:6])}" if c["bad"] else ""))
        for n in t["note"]:
            print("   · " + n)
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
