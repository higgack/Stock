"""Alpha-lab 적용분 — 결정적 성적표(Playbook) · 빈 교훈 거르기 현황 · 워크포워드 검증.

사용자 2026-12-14: morganstanley/MSML `projects/alpha-lab`(커밋 1b349ff) 검토 뒤
"빈 교훈 거르기 + 숫자 블록을 PM 프롬프트에 + Strategist 규칙 두 가지 + 연구도구
+ 메인대시보드에 'Alpha-lab'". alpha-lab 의 Playbook 은 LLM 이 쓴 서술형 교훈인데,
우리 5거래일 섹터 대비 알파는 잡음이 커서 적은 표본에서 LLM 이 교훈을 지으면 잡음을
규칙으로 굳힌다 — 그래서 **결정적으로 센 숫자**만 싣는다.

  · 채점 규약은 `bot.outcome_verdict` 하나(정확도 카드와 같은 함수, #38).
  · Strategist 규칙 ① "원시 순위표보다 감사된 보고" — 채점 건수가 `MIN_GRADED` 미만인
    칸은 비율을 내지 않고 '표본 부족' 으로만 적는다(PM 에게도, 화면에도).
  · Strategist 규칙 ② "취소 사유를 실험 번호로" — 비율을 낸 칸은 최근 '틀림' 근거를
    티커·날짜로 단다(숫자만 있으면 무엇이 틀렸는지 되짚을 수 없다, #202).
  · 미래정보 차단(alpha-lab Critic 체크리스트) — 기준일보다 `SETTLE_DAYS` 이상 앞선
    기록만 센다. 라이브 분석도 워크포워드 검증도 **같은 규칙**이라 검증이 화면과 같은
    숫자를 잰다(#35).

⚠️ `MIN_GRADED`=30 은 `bot.backtest_review.score_sample_size` 의 '30 건 미만 0점'
경계를 따른 것이지 우리 데이터로 잰 값이 아니다(#12). 90일 창도 같다.
US+KR+JP(+TW/CN_A/HK) 공통 — 시장은 티커 접미로만 가른다.
"""
from __future__ import annotations

import html as _h
import logging
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))
WINDOW_DAYS = 90          # 성적표 창(달력일)
SETTLE_DAYS = 8           # 5거래일 채점이 끝났다고 볼 수 있는 최소 경과(달력일, 연휴 여유)
MIN_GRADED = 30           # 비율을 낼 최소 채점 건수(맞음+틀림)
EVIDENCE_N = 3            # 근거로 다는 최근 '틀림' 수
PAGE = "alpha_lab.html"

_BUY = ("buy", "overweight")
_SELL = ("sell", "underweight")
_DIRS = (("buy", "매수·비중확대"), ("sell", "매도·비중축소"), ("hold", "보유"))
_MARKETS = ("US", "KR", "JP", "TW", "CN_A", "HK", "EU")
_MKT_KR = {"US": "미국", "KR": "한국", "JP": "일본", "TW": "대만", "CN_A": "중국 A주",
           "HK": "홍콩", "EU": "유럽", "ALL": "전 시장"}


def _direction(rating: str | None) -> str | None:
    r = (rating or "").strip().lower()
    if r in _BUY:
        return "buy"
    if r in _SELL:
        return "sell"
    if r == "hold":
        return "hold"
    return None


def _day(s: str | None) -> date | None:
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def graded(entries: list[dict]) -> list[dict]:
    """해소된 기록 → [{date, ticker, market, dir, alpha, verdict}]. 알파가 없거나 채점
    불가면 뺀다(정확도 카드와 같은 규칙). 순수."""
    from bot.dashboard import _parse_pct
    from bot.live_pct import market_of as detect_market   # 접미 없는 6자리 = 국내(#399)
    from bot.outcome_verdict import verdict
    out = []
    for e in entries:
        if e.get("pending"):
            continue
        d, dr = _day(e.get("date")), _direction(e.get("rating"))
        a = _parse_pct(e.get("alpha") or "")
        if d is None or dr is None or a is None:
            continue
        v = verdict(e.get("rating"), a)
        if v is None:
            continue
        out.append({"date": d, "ticker": e.get("ticker") or "", "dir": dr, "alpha": a,
                    "market": detect_market(e.get("ticker") or ""), "verdict": v})
    return out


def in_window(rows: list[dict], as_of: date, days: int = WINDOW_DAYS) -> list[dict]:
    """기준일 기준 [as_of−days, as_of−SETTLE_DAYS] — 기준일에 이미 채점이 끝났을 기록만
    (미래정보 차단). 순수."""
    lo, hi = as_of - timedelta(days=days), as_of - timedelta(days=SETTLE_DAYS)
    return [r for r in rows if lo <= r["date"] <= hi]


def bucket(rows: list[dict], market: str, direction: str) -> dict:
    """한 칸(시장 × 방향)의 집계. market='ALL' 이면 전 시장. rate 는 표본이 충분할 때만."""
    sel = [r for r in rows if r["dir"] == direction
           and (market == "ALL" or r["market"] == market)]
    hit = sum(r["verdict"] == "hit" for r in sel)
    miss = sum(r["verdict"] == "miss" for r in sel)
    neutral = sum(r["verdict"] == "neutral" for r in sel)
    n = hit + miss
    misses = sorted((r for r in sel if r["verdict"] == "miss"),
                    key=lambda r: (r["date"], r["ticker"]), reverse=True)[:EVIDENCE_N]
    return {"market": market, "dir": direction, "hit": hit, "miss": miss,
            "neutral": neutral, "graded": n,
            "rate": (hit / n) if n >= MIN_GRADED else None,
            "evidence": misses}


def _ev_str(r: dict) -> str:
    return f"{r['ticker']} {r['date'].isoformat()} alpha {r['alpha']:+.1f}%p"


def pm_block(entries: list[dict], ticker: str, as_of: date) -> str:
    """PM 프롬프트에 붙일 성적표 블록(영문 — 주변 past_context 와 같은 언어). 기록이
    없으면 빈 문자열. 표본이 부족한 칸은 비율 대신 그 사실만 적는다(규칙 ①)."""
    from bot.live_pct import market_of as detect_market
    rows = in_window(graded(entries), as_of)
    if not rows:
        return ""
    mkt = detect_market(ticker)
    lines = [f"Scorecard of past calls (deterministic count, last {WINDOW_DAYS} days to "
             f"{as_of.isoformat()}, 5-trading-day alpha vs sector ETF, "
             f"neutral band ±2%p excluded):"]
    for m in (mkt, "ALL"):
        for d, _ in _DIRS:
            b = bucket(rows, m, d)
            if b["graded"] + b["neutral"] == 0:
                continue
            label = f"{'all markets' if m == 'ALL' else m} {d}"
            if b["rate"] is None:
                lines.append(f"- {label}: insufficient sample ({b['graded']} graded < "
                             f"{MIN_GRADED}) — do not use as evidence")
                continue
            ev = "; ".join(_ev_str(r) for r in b["evidence"])
            lines.append(f"- {label}: hit {b['hit']} / miss {b['miss']} "
                         f"(hit rate {b['rate']:.0%}, neutral {b['neutral']})"
                         + (f"; recent misses: {ev}" if ev else ""))
    if len(lines) == 1:
        return ""
    lines.append("Use these counts only as a calibration check on your own conviction; "
                 "rows marked insufficient sample carry no information.")
    return "\n".join(lines)


def walk_forward(entries: list[dict], today: date) -> list[dict]:
    """워크포워드 검증 — 매달 1일을 기준일로, 그 앞 90일 성적표(학습)로 그달 실제
    적중률(시험)을 맞혔나. 학습 창은 기준일 전에 채점이 끝난 기록만(미래정보 차단).
    방향성(매수·매도) 판정만 센다. 순수."""
    rows = [r for r in graded(entries) if r["dir"] in ("buy", "sell")]
    if not rows:
        return []
    first = min(r["date"] for r in rows)
    m = date(first.year, first.month, 1)
    out = []
    while m <= today:
        nxt = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
        if nxt > today - timedelta(days=SETTLE_DAYS):      # 시험 달이 아직 채점 중
            break
        train = in_window(rows, m)
        test = [r for r in rows if m <= r["date"] < nxt]
        th = sum(r["verdict"] == "hit" for r in train)
        tn = sum(r["verdict"] in ("hit", "miss") for r in train)
        sh = sum(r["verdict"] == "hit" for r in test)
        sn = sum(r["verdict"] in ("hit", "miss") for r in test)
        out.append({"month": m.strftime("%Y-%m"), "train_n": tn,
                    "train_rate": th / tn if tn else None,
                    "test_n": sn, "test_rate": sh / sn if sn else None,
                    "qualified": tn >= MIN_GRADED and sn > 0})
        m = nxt
    return out


def wf_verdict(wf: list[dict]) -> tuple[str, str]:
    """→ (kind, 문장). kind = ok · undecided. 학습 성적표가 시험 달 적중률을 '항상 50%'
    보다 잘 맞혔나(평균 절대오차). 자격 있는 달이 없으면 판정 불가."""
    q = [w for w in wf if w["qualified"]]
    if not q:
        n_tr = max((w["train_n"] for w in wf), default=0)
        return ("undecided",
                f"❓ 판정 불가 — 학습 창 채점 건수가 {MIN_GRADED}건을 넘은 달이 없습니다"
                f"(가장 많은 달 {n_tr}건). 기록이 쌓이면 자동으로 잽니다.")
    mae = sum(abs(w["train_rate"] - w["test_rate"]) for w in q) / len(q)
    base = sum(abs(0.5 - w["test_rate"]) for w in q) / len(q)
    better = mae < base
    return ("ok",
            f"{'✅' if better else 'ℹ️'} 자격 있는 {len(q)}개월: 성적표 오차 {mae:.1%} · "
            f"'늘 50%' 기준선 오차 {base:.1%} — "
            + ("성적표가 다음 달 적중률을 기준선보다 잘 맞혔습니다."
               if better else "성적표가 기준선보다 낫지 않습니다(PM 블록은 참고용으로만)."))


def reflection_stats(entries: list[dict]) -> dict:
    """빈 교훈 거르기 현황 — 해소된 기록 중 교훈이 있는 수 · 자동 해소 고정 문구 수."""
    from tradingagents.agents.utils.memory import is_auto_reflection
    resolved = [e for e in entries if not e.get("pending")]
    with_ref = [e for e in resolved if (e.get("reflection") or "").strip()]
    auto = [e for e in with_ref if is_auto_reflection(e.get("reflection"))]
    return {"resolved": len(resolved), "with_reflection": len(with_ref),
            "auto": len(auto), "real": len(with_ref) - len(auto),
            "pending": sum(bool(e.get("pending")) for e in entries)}


# ── 페이지 ──────────────────────────────────────────────────────────────────

_CSS = """<style>
.al-tbl{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0 14px}
.al-tbl th,.al-tbl td{border-bottom:1px solid var(--border);padding:5px 8px;text-align:right}
.al-tbl th:first-child,.al-tbl td:first-child{text-align:left}
.al-tbl th{color:var(--muted);font-weight:600}
.al-dim{color:var(--muted)}
.al-ev{color:var(--muted);font-size:12px;text-align:left!important}
.al-pre{white-space:pre-wrap;font-size:12px;background:var(--surface2);
 border:1px solid var(--border);border-radius:6px;padding:10px;overflow-x:auto}
.al-h2{font-size:16px;margin:22px 0 6px}
</style>"""


def _rate_cell(b: dict) -> str:
    if b["graded"] + b["neutral"] == 0:
        return "<td class='al-dim'>—</td>"
    if b["rate"] is None:
        return f"<td class='al-dim'>표본 부족({b['graded']}건)</td>"
    return f"<td>{b['rate']:.0%}</td>"


def render_page(entries: list[dict], today: date, gen: str) -> str:
    from bot.fred_boards import _BOARD_CSS, _theme_head
    rows = in_window(graded(entries), today)
    rs = reflection_stats(entries)
    # ① 성적표 표
    trs = []
    for m in ("ALL",) + _MARKETS:
        cells, ev = [], []
        tot = 0
        for d, _ in _DIRS:
            b = bucket(rows, m, d)
            tot += b["graded"] + b["neutral"]
            cells.append(f"<td>{b['hit']}/{b['miss']}/{b['neutral']}</td>" + _rate_cell(b))
            if b["rate"] is not None and b["evidence"]:
                ev.append(f"{dict(_DIRS)[d]}: " + ", ".join(
                    _h.escape(_ev_str(r)) for r in b["evidence"]))
        if m != "ALL" and tot == 0:
            continue
        trs.append(f"<tr><td>{_MKT_KR[m]}</td>{''.join(cells)}"
                   f"<td class='al-ev'>{'<br>'.join(ev) or '—'}</td></tr>")
    head = "".join(f"<th>{lbl}<br><span class='al-dim'>맞음/틀림/보류</span></th><th>적중률</th>"
                   for _, lbl in _DIRS)
    score_tbl = (f"<table class='al-tbl'><tr><th>시장</th>{head}<th>근거(최근 틀림)</th></tr>"
                 f"{''.join(trs)}</table>" if rows else
                 "<p class='sub'>창 안에 채점된 기록이 없습니다.</p>")
    # PM 블록 예시 — 실제 프롬프트에 붙는 문자열 그대로(미국 종목 기준)
    sample = pm_block(entries, "AAPL", today) or "(블록 없음 — 창 안 기록 0건)"
    # ② 워크포워드
    wf = walk_forward(entries, today)
    _kind, wf_line = wf_verdict(wf)

    def _pct(v):
        return "—" if v is None else f"{v:.0%}"
    wf_rows = "".join(
        f"<tr><td>{w['month']}</td><td>{w['train_n']}</td><td>{_pct(w['train_rate'])}</td>"
        f"<td>{w['test_n']}</td><td>{_pct(w['test_rate'])}</td>"
        f"<td>{'예' if w['qualified'] else '<span class=al-dim>표본 부족</span>'}</td></tr>"
        for w in reversed(wf[-12:]))
    wf_tbl = (f"<table class='al-tbl'><tr><th>시험 달</th><th>학습 채점</th><th>학습 적중률</th>"
              f"<th>시험 채점</th><th>시험 적중률</th><th>판정에 씀</th></tr>{wf_rows}</table>"
              if wf else "<p class='sub'>방향성 판정 기록이 아직 없습니다.</p>")
    lo = (today - timedelta(days=WINDOW_DAYS)).isoformat()
    hi = (today - timedelta(days=SETTLE_DAYS)).isoformat()
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Alpha-lab</title>{_BOARD_CSS}{_CSS}
{_theme_head()}
</head><body><div class="wrap">
<div class="nav"><a href="market.html">🌍 홈</a> · <a href="index.html">🦉 종목분석</a></div>
<h1>🧪 Alpha-lab</h1>
<div class="sub">종목분석 PM 이 받는 '지난 판정 성적표' · 빈 교훈 거르기 · 워크포워드 검증 ·
기준일 {today.isoformat()} · 창 {lo} ~ {hi} · 내용이 바뀐 시각 {_h.escape(gen)}</div>
<details class="guide"><summary>ℹ️ 이 보드 읽는 법</summary>
<b>무엇인가</b> — Morgan Stanley ML 연구팀의 alpha-lab(자율 연구 에이전트)에서 가져온
두 가지를 우리 종목분석에 적용한 화면입니다. ① <b>Playbook</b>: 지난 결과에서 배운 것을
다음 판단에 넣는 고리 ② <b>Critic</b>: 미래 정보가 섞이지 않게 검증하는 규칙.<br>
<b>성적표</b> — 지난 {WINDOW_DAYS}일 종목분석 판정을 5거래일 뒤 섹터 ETF 대비 수익률(알파)로
채점합니다(정확도 카드와 같은 규칙 — 매수·매도는 ±2%p 안이면 '보류'로 분모에서 빼고,
보유는 ±2%p 안이면 맞음). 기준일보다 {SETTLE_DAYS}일 이상 앞선 기록만 셉니다 — 그 뒤
기록은 기준일에 아직 채점이 안 끝났을 수 있어서입니다.<br>
<b>표본 부족</b> — 맞음+틀림이 {MIN_GRADED}건 미만인 칸은 적중률을 내지 않습니다. 적은
표본의 비율은 잡음이라 PM 에게도 '근거로 쓰지 말 것' 으로만 전합니다. {MIN_GRADED}건은
백테스트 평가(backtest_review)의 표본 경계를 따른 값이지 우리 데이터로 잰 값이 아닙니다.<br>
<b>근거</b> — 적중률을 낸 칸은 최근 '틀림' 판정을 티커·날짜·알파로 답니다.<br>
<b>PM 블록</b> — 종목분석 때 PM 프롬프트에 그 종목의 시장 칸과 전 시장 칸이 아래 예시와
같은 모양으로 붙습니다(분석 언어는 영어라 영문). 숫자만 싣고 해석은 싣지 않습니다.<br>
<b>워크포워드 검증</b> — 매달 1일을 기준일로 그 앞 {WINDOW_DAYS}일 성적표(학습)가 그달 실제
적중률(시험)을 얼마나 맞혔는지 잽니다. 비교 대상은 '늘 50%' 라고 찍는 기준선입니다.
성적표가 기준선보다 못하면 PM 블록은 의미가 약하다는 뜻입니다.<br>
<b>갱신</b> — 종목분석이 끝날 때와 12시간마다 채점(auto_resolve)이 돌 때 다시 만듭니다.
투자 권유가 아닌 판정 품질 관찰입니다.
</details>
<h2 class="al-h2">① 빈 교훈 거르기</h2>
<table class="al-tbl"><tr><th>항목</th><th>건수</th></tr>
<tr><td>채점이 끝난 판정</td><td>{rs['resolved']}</td></tr>
<tr><td>그중 '교훈' 칸이 있는 것</td><td>{rs['with_reflection']}</td></tr>
<tr><td>그중 자동 채점 고정 문구(PM 에게 안 보냄)</td><td>{rs['auto']}</td></tr>
<tr><td>실제 LLM 교훈(PM 에게 보냄)</td><td>{rs['real']}</td></tr>
<tr><td>아직 채점 전</td><td>{rs['pending']}</td></tr></table>
<p class="sub">자동 채점(12시간마다)은 수익률만 적고 교훈 칸에 고정 문구를 넣습니다. 그 문구는
정보가 없어 PM 프롬프트의 '다른 종목 교훈'·'같은 종목 과거 분석'에서 뺍니다(수익률 숫자는 남깁니다).</p>
<h2 class="al-h2">② 성적표(Playbook)</h2>
{score_tbl}
<p class="sub">PM 프롬프트에 붙는 블록 예시(미국 종목 기준):</p>
<div class="al-pre">{_h.escape(sample)}</div>
<h2 class="al-h2">③ 워크포워드 검증</h2>
<p class="sub">{_h.escape(wf_line)}</p>
{wf_tbl}
<h2 class="al-h2">④ alpha-lab 에이전트 실행</h2>
<p class="sub">미실행. alpha-lab 은 OpenAI 또는 Anthropic API 키로 돌고, 사용자 계정 권한으로
셸을 자유롭게 쓰는 자율 에이전트라 운영 VM 에서는 돌리지 않습니다. 격리된 머신과 키가 정해지면
연구 결과(실험 순위표)를 이 칸에 싣습니다.</p>
<div class="footer">Alpha-lab — 종목분석 판정 품질 관찰(교육·정보), 투자 권유 아님 · NOAH ·
출처 아이디어: github.com/morganstanley/MSML (projects/alpha-lab, Apache 2.0)</div>
</div></body></html>"""


_GEN = "\x00GEN\x00"


def _load_entries() -> list[dict]:
    from tradingagents.agents.utils.memory import TradingMemoryLog
    from tradingagents.dataflows.config import get_config
    return TradingMemoryLog(get_config()).load_entries()


def regenerate(*, entries: list[dict] | None = None) -> bool:
    """alpha_lab.html 재생성(기억 파일만 읽는다 — 네트워크 0). 내용이 바뀔 때만 쓴다
    (생성 시각만 바뀐 페이지를 쓰면 '새 업데이트' 배너가 상시 뜬다, #442). 썼으면 True."""
    try:
        from bot.dashboard import ARCHIVE_ROOT, _inject_update_banner
        if entries is None:
            entries = _load_entries()
        now = datetime.now(KST)
        body = _inject_update_banner(render_page(entries, now.date(), _GEN))
        import hashlib
        sig = hashlib.sha1(body.encode("utf-8")).hexdigest()
        out, sig_path = ARCHIVE_ROOT / PAGE, ARCHIVE_ROOT / (PAGE + ".sig")
        try:
            if out.exists() and sig_path.read_text(encoding="utf-8").strip() == sig:
                return False
        except OSError:
            pass
        ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = ARCHIVE_ROOT / f"{PAGE}.tmp{os.getpid()}"
        tmp.write_text(body.replace(_GEN, now.strftime("%Y-%m-%d %H:%M KST")), encoding="utf-8")
        os.replace(tmp, out)
        sig_path.write_text(sig, encoding="utf-8")
        return True
    except Exception as exc:                                   # noqa: BLE001
        log.warning("alpha_lab: regenerate failed: %s", exc)
        return False


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    from bot.dashboard import ARCHIVE_ROOT
    regenerate()
    sys.exit(0 if (ARCHIVE_ROOT / PAGE).exists() else 1)
