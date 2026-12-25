"""대만 ↔ 한국·미국 연결표(`bot.tw_links`) 점검 — 근거 글과 종목명. 읽기만 한다.

화면이 읽는 표와 나눠 둔 까닭: 원문을 받는 코드까지 화면 서버가 물고 들어가지 않게.

  cd ~/stock && .venv/bin/python -m bot.tw_links_check
"""
from __future__ import annotations

from bot import chain_map, dart_client
from bot import tw_links as tl


def check(out=print) -> int:
    """근거 글이 열리고 그 회사 이름이 있는지, 한국 종목명이 DART 와 맞는지. 화면은 바꾸지 않는다."""
    bad, dart = 0, dart_client.get_dart()
    en = {"NVDA": "nvidia", "000660.KS": "hynix", "AMZN": "aws", "GOOGL": "google", "MU": "micron", "SNDK": "sandisk", "NKE": "nike", "LULU": "lululemon", "000150.KS": "doosan"}
    for x in dict.fromkeys((i.tk, i.name, i.url) for i in tl.LINKS if i.url):
        try:
            text = chain_map.squash(chain_map.fetch(x[2]))
            hit = en[x[0]] in text or x[0] == "AMZN" and "amazon" in text
            out(f"{'✅' if hit else '❌ 원문에 그 회사 이름이 없습니다'} {x[1]} {x[2]}")
            bad += not hit
        except Exception as exc:                                # noqa: BLE001 — 막힌 언론사는 판정 불가
            out(f"❓ 원문을 열지 못했습니다({type(exc).__name__}) {x[1]} {x[2]}")
    for tk, name in dict.fromkeys((i.tk, i.name) for i in tl.LINKS if i.tk.endswith((".KS", ".KQ"))):
        real = dart.stock_code_to_name(tk[:6]) if dart else None
        if real and chain_map.squash(name) not in chain_map.squash(real) and chain_map.squash(real) not in chain_map.squash(name):
            bad += 1
            out(f"❌ {tk} 목록 {name} ↔ DART {real}")
    out(f"연결 {len(tl.LINKS)}줄 · 한국·미국 종목 {len(tl.table())}곳 · 어긋남 {bad}")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(check())
