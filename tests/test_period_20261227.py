"""숫자마다 언제 것인지 적는다(사용자 2026-12-27 "시점에 대한것들이 부족한것 같아. 중요한 정보인데")."""
import json
import shutil
import subprocess

import pytest

from bot import agents_page, chain_page, consumer_growth_page, period as p

ENDS = [f"{y}-{m:02d}" for y in (2025, 2026, 2027) for m in range(1, 13)]


def test_three_months_and_the_year_before():
    assert p.span("2026-11") == "26년 9~11월" and p.span("2026-11", 1) == "25년 9~11월"
    assert p.span("2026-02") == "25년 12월~26년 2월" and p.span("2026-01", 1) == "24년 11월~25년 1월" and p.span("2026-03") == "26년 1~3월"


def test_company_quarters_keep_the_dart_name():
    assert (p.quarter("26.3Q"), p.quarter("26.3Q", 1), p.quarter("2026-10"), p.quarter("2026-10", 1), p.quarter("")) == ("26.3Q", "25.3Q", "26년 8~10월", "25년 8~10월", "")


def test_a_middle_value_says_which_quarter_most_companies_reported():
    assert p.mostly(["26.3Q", "2026-09", "2026-09", "2026-10"]) == "주로 26년 7~9월(3/4곳)"
    assert p.mostly(["26.3Q", "2026-09"]) == "26년 7~9월" and p.mostly([]) == "" == p.mostly(["", ""])


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_script_says_the_same_as_the_server():
    labels = [*ENDS, "26.3Q", "05.1Q", ""]
    js = p.JS + "const a=" + json.dumps(labels) + ";console.log(JSON.stringify([0,1].map(b=>a.map(x=>ql(x,b)))))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(r) == [[p.quarter(x, b) for x in labels] for b in (0, 1)]


def test_every_page_carries_the_same_words():
    for m in (chain_page, agents_page, consumer_growth_page):
        assert p.JS in m.JS and "//PERIOD" not in m.JS
