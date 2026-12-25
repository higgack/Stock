"""시군구 지도 도형 만들기 — `trade/data/kr_regions.json` (한 번 만들어 커밋하는 참조 파일).

원본: https://github.com/southkorea/southkorea-maps 의 kostat/2018 topojson(통계청, "Free to share or remix").
특별·광역시는 구·군 단위, 그 밖의 도는 **시·군 단위**로 합친다(수원시 영통구 → 수원시) — 관세청 시군구 자료를 화면이
합치는 단위(`trade.export_flow.region_id`)와 같은 이름을 쓴다. 군위군은 2023-07 부터 대구다. 인천은 2026-07 개편으로
경계가 바뀌어(중구·동구 → 제물포구·영종구, 서구 → 서구·검단구) 전후를 비교할 수 있는 큰 덩어리 둘로 묶는다.

  python -m trade.scripts.build_kr_regions <topojson 경로>
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from trade import export_regions as er

OUT = Path(__file__).resolve().parent.parent / "data" / "kr_regions.json"
W = 520                       # viewBox 폭
TOL = 0.45                    # 단순화 허용 오차(viewBox 단위)
GAP = 0.3                     # 끝점이 이 거리 안이면 같은 점으로 본다
MIN_RING = 1.2                # 이보다 작은 섬은 뺀다(지역마다 가장 큰 조각은 남긴다)
SIDO18 = {"11": "서울", "21": "부산", "22": "대구", "23": "인천", "24": "광주", "25": "대전", "26": "울산", "29": "세종",
          "31": "경기", "32": "강원", "33": "충북", "34": "충남", "35": "전북", "36": "전남", "37": "경북", "38": "경남",
          "39": "제주"}


def region_of(code: str, name: str) -> str:
    sido = "대구" if name == "군위군" else SIDO18[code[:2]]
    m = re.match(r"^(.+?시)(.+구)$", name)
    return er.region_id(f"{er.SIDO_FULL[sido]} {m.group(1) if m else name}")


def _simplify(pts: list, tol: float) -> list:
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy)
    best, at = 0.0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * (x - x1) - dx * (y - y1)) / n if n else math.hypot(x - x1, y - y1)
        if d > best:
            best, at = d, i
    if best <= tol:
        return [pts[0], pts[-1]]
    return _simplify(pts[:at + 1], tol)[:-1] + _simplify(pts[at:], tol)


def _area(r: list) -> float:
    return sum(r[i - 1][0] * r[i][1] - r[i][0] * r[i - 1][1] for i in range(len(r))) / 2


def build(topo: dict) -> dict:
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    lon0, lat1, kx = 125.8, 38.65, math.cos(math.radians(36))
    px = W / ((129.65 - lon0) * kx)
    arcs = []
    for a in topo["arcs"]:
        x = y = 0
        out = []
        for ax, ay in a:
            x, y = x + ax, y + ay
            out.append((((x * sx + tx) - lon0) * kx * px, (lat1 - (y * sy + ty)) * px))
        arcs.append(out)
    groups: dict[str, list[int]] = defaultdict(list)
    for g in next(iter(topo["objects"].values()))["geometries"]:
        polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        rid = region_of(g["properties"]["code"], g["properties"]["name"])
        groups[rid] += [i for p in polys for ring in p for i in ring]
    out: dict[str, dict] = {}
    ymax = 0.0
    for rid, idx in groups.items():
        use = Counter(i if i >= 0 else ~i for i in idx)      # 같은 지역 안에서 두 번 쓰인 선 = 안쪽 경계 → 지운다
        left = [i for i in idx if use[i if i >= 0 else ~i] == 1]
        seg = [arcs[i] if i >= 0 else arcs[~i][::-1] for i in left]
        rings = []
        while seg:
            r = list(seg.pop())
            while math.dist(r[0], r[-1]) > GAP:               # 원본에 점이 살짝 어긋난 곳이 있다(성남) — 아주 가까우면 잇는다
                k = min(range(len(seg)), key=lambda k: math.dist(seg[k][0], r[-1]), default=None)
                if k is None or math.dist(seg[k][0], r[-1]) > GAP:
                    raise SystemExit(f"{rid}: 경계가 닫히지 않습니다")
                r += seg.pop(k)[1:]
            rings.append(r)
        if rid == "경북 울릉군":                              # 동해 먼 섬 — 화면 안으로 당겨 그린다
            rings = [[(x - 185, y - 20) for x, y in r] for r in rings]
        if rid.startswith("제주"):                             # 빈 바다를 줄여 지도를 크게 쓴다
            rings = [[(x, y - 110) for x, y in r] for r in rings]
        rings.sort(key=lambda r: -abs(_area(r)))
        keep = [r for k, r in enumerate(rings) if k == 0 or abs(_area(r)) >= MIN_RING]
        big = keep[0]
        a = _area(big) or 1.0
        cx = sum((big[i - 1][0] + big[i][0]) * (big[i - 1][0] * big[i][1] - big[i][0] * big[i - 1][1]) for i in range(len(big))) / (6 * a)
        cy = sum((big[i - 1][1] + big[i][1]) * (big[i - 1][0] * big[i][1] - big[i][0] * big[i - 1][1]) for i in range(len(big))) / (6 * a)
        d = ""
        for r in keep:
            h = len(r) // 2                                   # 닫힌 고리는 반으로 나눠 단순화한다(시작=끝이면 한 점이 된다)
            s = _simplify(r[:h + 1], TOL)[:-1] + _simplify(r[h:], TOL)[:-1]
            if len(s) >= 3:
                d += "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in s) + "Z"
                ymax = max(ymax, max(y for _x, y in s))
        out[rid] = {"d": d, "x": round(cx, 1), "y": round(cy, 1)}
    return {"w": W, "h": math.ceil(ymax) + 6, "regions": dict(sorted(out.items())),
            "source": "통계청 행정구역 경계(2018) · github.com/southkorea/southkorea-maps"}


def main() -> int:
    d = build(json.loads(Path(sys.argv[1]).read_text("utf-8")))
    OUT.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    print(len(d["regions"]), "지역", d["w"], "x", d["h"], OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
