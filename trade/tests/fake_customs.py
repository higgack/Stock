"""관세청 세 서비스를 흉내 내는 가짜 원천 — 응답 모양은 2026-12-25 VM 실측 그대로(총계 행·천 달러·쉼표·'-0')."""
from __future__ import annotations

import hashlib
from functools import lru_cache
import urllib.parse as up

from trade.export_flow import months

LATEST = "2026-11"
CC = {"US": ("미국", .30), "CN": ("중국", .25), "JP": ("일본", .15), "VN": ("베트남", .1), "NL": ("네덜란드", .08), "TW": ("대만", .07), "ZA": ("남아프리카공화국", .05)}
SGG = {"48": [("경상남도 밀양시", .3), ("경상남도 거제시", 0)], "51": [("강원특별자치도 원주시", .25)], "26": [("부산광역시 사상구", .12)],
       "52": [("전북특별자치도 익산시", .08)], "41": [("경기도 평택시", .04), ("경기도 수원시 영통구", .02), ("경기도 수원시 권선구", .01)],
       "11": [("서울특별시 성북구", .03)], "28": [("인천광역시 제물포구", .02)], "29": [("광주광역시 광산구", .03)], "12": [("전남광주통합특별시 광산구", .03)]}


@lru_cache(maxsize=None)
def value(leaf: str, ym: str) -> int:
    """잎(HS10) 하나의 그 달 전국 수출 — 정해진 식이라 어느 서비스로 물어도 같다."""
    seed = int(hashlib.sha1(leaf.encode()).hexdigest()[:4], 16) % 90 + 10
    n = len(months("2015-01", ym))
    return int(seed * 1e6 * (1 + n / 40) * (1.25 if ym >= "2025-12" else 1))


@lru_cache(maxsize=None)
def leaves(hs: str) -> tuple[str, ...]:
    from trade.hs_names import load_hs_names
    return tuple(k for k in load_hs_names() if len(k) == 10 and k.startswith(hs))


class Fake:
    """`customs._http_get` 자리에 놓는다. `calls` 로 무엇을 물었는지 센다."""

    def __init__(self, latest: str = LATEST):
        self.latest, self.calls, self.fail, self.truncate = latest, [], None, None

    def __call__(self, url: str) -> str:
        kind = "country" if "nitemtrade" in url else "region" if "sigungu" in url else "item"
        q = dict(up.parse_qsl(up.urlsplit(url).query))
        self.calls.append((kind, q))
        if self.fail and self.fail(kind, q):
            return "<response><header><resultCode>01</resultCode><resultMsg>서비스 시스템에 오류가 발생했습니다.</resultMsg></header></response>"
        a, b = (f"{q[k][:4]}-{q[k][4:]}" for k in ("strtYymm", "endYymm"))
        assert len(months(a, b)) <= 12, "조회 기간은 1년 이내"
        ms = [m for m in months(a, b) if m <= self.latest]
        return getattr(self, "_" + kind)(q, ms)

    @staticmethod
    def _wrap(items: list[dict]) -> str:
        return ("<response><header><resultCode>00</resultCode><resultMsg>정상서비스.</resultMsg></header><body><items>"
                + "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in i.items()) + "</item>" for i in items) + "</items></body></response>")

    def _item(self, q, ms):
        rows = [{"expDlr": value(h, m), "expWgt": value(h, m) // 4, "hsCode": h, "statKor": "이름", "year": m.replace("-", ".")}
                for h in leaves(q["hsSgn"]) for m in ms]
        tot = {"expDlr": sum(r["expDlr"] for r in rows), "expWgt": 0, "hsCode": "-", "statKor": "-", "year": "총계"}
        if self.truncate and len(rows) > self.truncate:
            rows = rows[:self.truncate]
        return self._wrap(rows + [tot] if rows else [])

    def _country(self, q, ms):
        rows = [{"expDlr": int(value(h, m) * w * (1.6 if c == "US" and m >= "2025-12" else 1)), "expWgt": int(value(h, m) * w / 4), "hsCd": h, "statCd": c, "statCdCntnKor1": n,
                 "year": m.replace("-", ".")} for h in leaves(q["hsSgn"]) for m in ms for c, (n, w) in CC.items()]
        return self._wrap([{"expDlr": sum(r["expDlr"] for r in rows), "expWgt": 0, "hsCd": "-", "statCd": "-", "statCdCntnKor1": "-", "year": "총계"}] + rows if rows else [])

    def _region(self, q, ms):
        s = q["sidoCd"]
        ms = [m for m in ms if not (s in ("29", "46") and m >= "2026-07") and not (s == "12" and m < "2026-07")]
        rows = []
        for name, w in SGG.get(s, []):
            for m in ms:
                k = sum(value(h, m) for h in leaves(q["HsSgn"])) * w * (1.4 if "밀양" in name and m >= "2025-12" else 1)
                rows.append({"cmtrBlncAmt": "-0", "expCnt": 3 if w else 0, "expUsdAmt": f"{int(k / 1000):,}", "hsSgn": q["HsSgn"], "priodTitle": m.replace("-", "."), "sggNm": name})
        return self._wrap(rows)
