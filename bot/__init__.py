# 야후(yfinance) 호출 계측 — 모든 bot 프로세스에서 yfinance 가 처음 import 될 때 감싼다
# (bot/yf_meter.py · 사용자 2026-12-07 "야후호출시간도 조사해줘"). 실패해도 import 는 막지 않는다.
try:
    from bot import yf_meter as _yf_meter
    _yf_meter.install()
except Exception:  # noqa: BLE001
    pass
