"""alpha_data_inventory — 읽기 전용 데이터 지도(사용자 2026-12-14 접근 방식 a)."""
import json
import sqlite3

from bot.scripts import alpha_data_inventory as inv

SECRET = "-".join(["sk", "DO", "NOT", "PRINT", "1234"])  # 조립 — 리터럴이면 시크릿 스캐너가 문다(#407)


def _fixture(root):
    (root / "sub").mkdir(parents=True)
    con = sqlite3.connect(root / "customs.db")
    con.execute("CREATE TABLE customs_stats (hs_code TEXT, year_month TEXT, exp_dlr INT, note TEXT)")
    con.executemany("INSERT INTO customs_stats VALUES (?,?,?,?)",
                    [("8542", f"2025-{m:02d}", m * 10, SECRET) for m in range(1, 13)])
    con.commit(); con.close()
    with open(root / "sub" / "signals.jsonl", "w") as f:
        for d in ("20260105", "20260301", "20260201"):
            f.write(json.dumps({"date": d, "token": SECRET, "v": 1}) + "\n")
        f.write("not json\n")
    (root / "hist.json").write_text(json.dumps(
        {"2026-01-02": 1, "2026-03-04": 2, "meta": SECRET}))
    (root / "rows.json").write_text(json.dumps(
        {"rows": [{"as_of": "2026-04-01", "k": SECRET}, {"as_of": "2026-02-01"}]}))
    big = root / "cache"
    big.mkdir()
    for i in range(inv.DIR_DETAIL_CAP + 3):
        (big / f"T{i}.json").write_text("{}")


def test_inventory_counts_ranges_and_hides_values(tmp_path):
    _fixture(tmp_path)
    db = tmp_path / "customs.db"
    before = db.stat().st_mtime_ns
    out = "\n".join(inv.inventory([tmp_path]))
    assert SECRET not in out                                   # 값은 안 찍는다
    assert "customs_stats: 12행 · year_month: 2025-01 ~ 2025-12" in out
    assert "3줄 (파싱 실패 1) · date: 2026-01-05 ~ 2026-03-01 (3건)" in out
    assert "날짜 키 2026-01-02 ~ 2026-03-04 (2개)" in out
    assert "[rows] 2개 as_of: 2026-02-01 ~ 2026-04-01" in out
    assert f"파일 {inv.DIR_DETAIL_CAP + 3}개" in out and "파일명 패턴 1개별 최신 1개 상세" in out
    assert f"[T#.json] ×{inv.DIR_DETAIL_CAP + 3}" in out
    # 읽기 전용: DB 를 건드리지 않는다(저널 파일도 안 생긴다)
    assert db.stat().st_mtime_ns == before
    assert not list(tmp_path.glob("customs.db-*"))


def test_missing_root_and_broken_files_are_reported(tmp_path):
    (tmp_path / "bad.json").write_text("{broken")
    (tmp_path / "bad.db").write_text("not sqlite")
    out = "\n".join(inv.inventory([tmp_path, tmp_path / "nope"]))
    assert "bad.json" in out and "❓ 파싱 실패" in out
    assert "❓" in next(ln for ln in out.splitlines() if "bad.db" in ln)
    assert "(디렉터리 없음)" in out


def test_main_prints_banner_and_summary(tmp_path, capsys):
    _fixture(tmp_path)
    assert inv.main([str(tmp_path)]) == 0
    o = capsys.readouterr().out
    assert o.startswith(inv.VERSION) and "읽기 전용" in o
    assert "✅ 완료 — 상세" in o and SECRET not in o


def test_sqlite_is_opened_read_only(tmp_path, monkeypatch):
    _fixture(tmp_path)
    seen = []
    real = sqlite3.connect
    monkeypatch.setattr(inv.sqlite3, "connect",
                        lambda target, *a, **k: seen.append((target, k.get("uri"))) or real(target, *a, **k))
    inv.describe_sqlite(tmp_path / "customs.db")
    assert seen and all(t.endswith("?mode=ro") and u for t, u in seen)


def test_crowded_dir_still_details_every_db(tmp_path):
    d = tmp_path / "trade"
    d.mkdir()
    for i in range(inv.DIR_DETAIL_CAP + 3):
        (d / f"j{i}.json").write_text("{}")
    con = sqlite3.connect(d / "customs.db")
    con.execute("CREATE TABLE customs_stats (year_month TEXT)")
    con.execute("INSERT INTO customs_stats VALUES ('2025-01')")
    con.commit(); con.close()
    import os, time
    old = time.time() - 86400
    os.utime(d / "customs.db", (old, old))     # 가장 오래된 파일이어도
    out = "\n".join(inv.inventory([tmp_path]))
    assert "customs_stats: 1행" in out and "DB 1개 전부" in out


def test_crowded_cache_shows_every_series_pattern_with_name_dates(tmp_path):
    """v3(사용자 2026-12-15 "CPI, PPI 도 있고 엄청많잖아"): 최신 5개로 자르면 계열이 사라진다."""
    d = tmp_path / "cache" / "bok_ecos"
    d.mkdir(parents=True)
    import os, time
    t0 = time.time() - 30 * 86400
    for i in range(30):
        day = f"2026-11-{i + 1:02d}"
        for name in ("kr_cpi", "kr_ppi"):
            f = d / f"{name}_{day}.json"
            f.write_text(json.dumps({"총지수": [1, 2]}))
            os.utime(f, (t0 + i * 86400, t0 + i * 86400))
    # 더 최근 파일이 많은 다른 계열 — v2 였다면 이것만 보였다
    for i in range(10):
        (d / f"series_v2_m2_{i}_2026-12-14.json").write_text("[]")
    out = "\n".join(inv.inventory([tmp_path]))
    assert "[kr_cpi_#-#-#.json] ×30 · 파일명 날짜 2026-11-01 ~ 2026-11-30 (30개)" in out
    assert "[kr_ppi_#-#-#.json] ×30" in out
    assert "최신 kr_cpi_2026-11-30.json" in out


def test_data_keys_are_hidden_schema_keys_shown(tmp_path):
    """v4(2026-12-15 VM 출력): 키가 데이터(종목코드·이름)인 dict 는 이름을 찍지 않는다."""
    secret_key = "".join(["KR", ":", "999", "999"])        # 실재 코드를 쓰지 않는다(#393)
    (tmp_path / "closes.json").write_text(json.dumps({secret_key: 1, "US:ZZZZ": 2}))
    (tmp_path / "alias.json").write_text(json.dumps({"가상종목": "x"}), encoding="utf-8")
    (tmp_path / "state.json").write_text(json.dumps({"as_of": 1, "net_worth": 2}))
    o = "\n".join(inv.inventory([tmp_path]))
    assert secret_key not in o and "ZZZZ" not in o and "가상종목" not in o
    assert "데이터 키 2개 — 이름 숨김" in o
    assert "as_of,net_worth" in o
