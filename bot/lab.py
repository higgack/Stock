"""🧪 실험실 — 공정과 부품을 3D로 돌려 보고, 부품을 누르면 누가 만드는지 본다(사용자 2026-12-27 "공정과 부품을 3D로 보는 '실험실'").

모형은 상자·원통·공의 목록이고(그림 파일이 없다 · 산업 모형은 `bot.lab_models`), 회사와 매출은 산업분석·AI 5단·휴머노이드가 이미 근거를 대조해 둔 자료다 —
새로 부르는 원천도 AI 도 없다. 모형의 크기 비율은 보기 좋게 바꾼 것이라 화면이 그렇게 밝힌다. 개수·순서·온도처럼 사실을 말하는 문장은 `src` 의 공개 자료로 확인했다.

물체: g 모양(box 상자·cyl 원통·ball 공·cone 원뿔·frus 위가 좁은 원통·ring 굵은 고리·hoop 얇은 고리·wedge +x 로 뾰족한 판·trap 위가 좁은 상자) · p 자리 · s 크기 · c 색 · e 펼칠 때 옮기는 만큼 · rep 바둑판 반복(가로 수, 세로 수, 간격, 간격) · r 회전 · o 투명도 · a {단계: 바뀌는 값} · st 보이는 단계(처음, 끝)
"""
from __future__ import annotations

from statistics import median

from bot.lab_models import MODELS
from bot.lab_more import MORE
from bot.lab_shape import CU, DARK, DIE, GLASS, GOLD, GREEN, HOT, MEM, PURPLE, SI, STEEL, WHITE, o
from bot.period import quarter


def chip() -> dict:
    x = [o("sub", "box", (0, 0, 0), (13, .8, 11), GREEN, e=(0, 0, 0)),
         o("ball", "ball", (0, -.65, 0), (.5, .5, .5), STEEL, rep=(13, 11, .92, .92), e=(0, -2, 0)),
         o("c4", "ball", (0, .52, 0), (.28, .28, .28), STEEL, rep=(17, 13, .55, .55), e=(0, 1.2, 0)),
         o("inter", "box", (0, .85, 0), (10.4, .35, 8), SI, e=(0, 2.4, 0)),
         o("bump", "ball", (0, 1.1, 0), (.16, .16, .16), CU, rep=(30, 22, .33, .33), e=(0, 3.5, 0))]
    x += [o("gpu", "box", (dx, 1.45, 0), (2.5, .5, 6.6), DIE, e=(0, 4.8, 0)) for dx in (-1.35, 1.35)]
    for dx in (-4.05, 4.05):
        for dz in (-2.55, 0, 2.55):
            x += [o("hbm", "box", (dx, 1.3 + .13 * i, dz), (1.9, .11, 2.1), DARK if not i else MEM, e=(0, 4.8 + .16 * i, 0)) for i in range(5)]
    x.append(o("lid", "box", (0, 2.25, 0), (12, .35, 10), STEEL, o=.28, e=(0, 8.6, 0)))
    return {"id": "chip", "grp": "AI·반도체", "n": "AI 칩 속", "lead": "연산칩과 HBM이 실리콘 판 위에 나란히 앉아 한 덩어리가 됩니다. 막대를 밀면 층이 펼쳐집니다.", "cam": (18, 13, 20), "lift": 3.4, "obj": x, "parts": {
        "gpu": ("연산칩", "계산을 맡는 칩. 파운드리가 만든 다이를 뒤집어 붙인다.", ("2:gpu", "2:asic", "2:fab")),
        "hbm": ("HBM", "맨 아래 베이스 다이 위에 D램을 여러 장 쌓은 고속 메모리.", ("2:hbm=SK하이닉스,삼성전자,마이크론",)),
        "bump": ("마이크로범프", "칩과 실리콘 판을 잇는 아주 작은 구리 기둥과 땜납. 다음 세대는 이것을 없애는 하이브리드 본딩으로 간다.", ("2:bond=한미반도체,한화비전,쿨리케앤소파,베시,피에스케이홀딩스",)),
        "inter": ("실리콘 인터포저", "연산칩과 HBM 사이의 촘촘한 배선이 지나는 판. 구멍(TSV)으로 위아래를 잇는다.", ("2:pkg=TSMC,ASE,앰코",)),
        "c4": ("C4 범프", "인터포저와 기판을 잇는 조금 더 큰 범프.", ("2:pkg",)),
        "sub": ("반도체 기판", "여러 층의 배선으로 칩의 신호를 메인보드 크기로 넓힌다.", ("2:sub=이비덴,유니마이크론,삼성전기,대덕전자,난야PCB,킨서스",)),
        "ball": ("솔더볼", "기판을 메인보드에 붙이는 땜납 공. 공을 만드는 회사는 이 명부에 없어 기판과 조립 회사를 보인다.", ("2:pkg=ASE,앰코,TSMC", "2:sub=이비덴,유니마이크론,삼성전기,대덕전자,난야PCB,킨서스")),
        "lid": ("덮개·냉각판", "칩의 열을 받아 냉각수로 넘긴다.", ("3:cool=AVC,오라스,버티브,델타일렉트로닉스",))},
        "src": [("TSMC CoWoS", "https://3dfabric.tsmc.com/english/dedicatedFoundry/technology/cowos.htm"), ("SemiAnalysis 첨단 패키징", "https://newsletter.semianalysis.com/p/advanced-packaging-part-2-review")]}


def hbm() -> dict:
    n, x = 12, []
    x.append(o("base", "box", (0, .2, 0), (8, .5, 6), DARK, st=(3, 5)))
    for i in range(n):
        y = .75 + .52 * i
        if not i:                                                                          # 첫 장은 구멍 뚫기·갈기부터 보여 준다
            x.append(o("die", "box", (0, .8, 0), (8, 1.6, 6), MEM, a={2: {"p": (0, .2, 0), "s": (8, .36, 6)}, 3: {"p": (0, y, 0)}}))
        else:
            x.append(o("die", "box", (0, y + 9 + i, 0), (8, .36, 6), MEM, a={3: {"p": (0, y, 0)}}, st=(3, 5)))
            x.append(o("joint", "ball", (0, y - .26 + 9 + i, 0), (.17, .17, .17), CU, rep=(9, 1, .8, 1), a={3: {"p": (0, y - .26, 3.02)}}, st=(3, 5)))
    x.append(o("tsv", "cyl", (0, .8, 2.6), (.22, 1.62, .22), CU, rep=(9, 3, .8, .6), a={2: {"p": (0, .2, 2.6), "s": (.22, .4, .22)}, 3: {"p": (0, 3.65, 2.6), "s": (.2, 6.3, .2)}}))
    x.append(o("grind", "cyl", (0, 5, 0), (9, .5, 9), STEEL, o=.55, a={2: {"p": (0, .75, 0)}}, st=(2, 2)))
    x.append(o("mold", "box", (0, 3.5, 0), (9.2, 7.4, 7.2), "#5b616c", o=.35, st=(4, 5)))
    x.append(o("probe", "box", (0, 10.4, 0), (8, .4, 6), GOLD, a={5: {"p": (0, 8.4, 0)}}, st=(5, 5)))
    x.append(o("probe", "cyl", (0, 9.8, 0), (.12, 1.1, .12), GOLD, rep=(9, 5, .8, .9), a={5: {"p": (0, 7.75, 0)}}, st=(5, 5)))
    return {"id": "hbm", "grp": "AI·반도체", "n": "HBM 만들기", "lead": "D램에 구멍을 뚫고, 얇게 갈고, 쌓아 붙입니다. 단계를 넘겨 보십시오.", "cam": (13, 11, 17), "aim": 3.4, "obj": x, "parts": {
        "die": ("D램 다이", "메모리 칩 한 장. 12장짜리도 8장짜리와 높이를 맞추려고 더 얇게 간다.", ("2:hbm=SK하이닉스,삼성전자,마이크론",)),
        "tsv": ("관통 구멍(TSV)", "칩을 뚫고 구리를 채운 세로 배선. 구멍을 파고 구리를 채우는 장비, 구멍 안을 씻는 장비가 필요하다.", ("semi:dep=램리서치,어플라이드 머티리얼즈", "semi:bond=피에스케이홀딩스"), "구멍이 깊고 가늘수록 파고 채우기가 어렵다. HBM 증설 때 식각·구리 도금 장비 주문이 함께 느는지 볼 것."),
        "grind": ("얇게 갈기", "뒷면을 갈아 구리가 드러날 때까지 얇게 만든다.", ("2:bond=디스코",)),
        "joint": ("층 사이 접합", "층마다 필름을 깔고 열로 눌러 붙이거나(TC-NCF), 한꺼번에 녹여 붙이고 틈을 채운다(MR-MUF).", ("2:bond=한미반도체,한화비전,쿨리케앤소파,베시,피에스케이홀딩스",)),
        "base": ("베이스 다이", "맨 아래에서 연산칩과 신호를 주고받는 칩.", ("2:hbm=SK하이닉스,삼성전자,마이크론", "2:fab=TSMC")),
        "mold": ("몰딩", "수지로 감싸 틈을 메우고 열을 내보낸다. 대표 소재 회사 나믹스는 비상장이다.", ("semi:bond=토와", "semi:mat=레조낙"), "층이 높아질수록 좁은 틈을 빈틈없이 채우기 어렵다. 새 몰딩 장비 주문과 소재 회사가 늘어나는지 볼 것."),
        "probe": ("검사", "완성된 묶음을 걸러 낸다. 한 장만 나빠도 전체를 버린다.", ("2:test=테크윙,와이씨,디아이,테라다인,어드반테스트,폼팩터,온토 이노베이션",))},
        "steps": [("구멍을 뚫고 구리를 채운다", "D램 웨이퍼에 세로 구멍을 파고 구리를 채웁니다.", "tsv"), ("뒷면을 갈아 얇게 한다", "구리 끝이 드러날 때까지 갑니다.", "grind"),
                  ("베이스 다이 위에 쌓아 붙인다", "삼성전자·마이크론은 층마다 눌러 붙이고(TC-NCF), SK하이닉스는 한꺼번에 녹여 붙입니다(MR-MUF).", "joint"), ("수지로 감싼다", "틈을 메워 충격을 막고 열을 내보냅니다.", "mold"), ("걸러 낸다", "쌓기 전과 쌓은 뒤에 모두 검사합니다.", "probe")],
        "src": [("Semiconductor Engineering", "https://semiengineering.com/hbm-options-increase-as-ai-demand-soars"), ("삼성전자 HBM3E", "https://semiconductor.samsung.com/dram/hbm/hbm3e.html"), ("ECTC 2023 MR-MUF", "https://conferences.computer.org/ectc/pdfs/ECTC2023-1NkkviSxgDnmPjptC1ysqm/349800a878/349800a878.pdf")]}


def bond() -> dict:
    x, xs = [], [-6 + 3 * i for i in range(5)]
    # 1단계: 지금 방식 — 땜납이 틈을 만든다
    for y in (-1.6, 3.4):
        x.append(o("si", "box", (0, y, 0), (15, 1.8, 5), SI, st=(1, 1)))
    for v in xs[::2]:
        x += [o("solder", "cyl", (v, -.35, 0), (1.5, .7, 1.5), CU, st=(1, 1)), o("solder", "ball", (v, .9, 0), (1.9, 2, 1.9), STEEL, st=(1, 1)), o("solder", "cyl", (v, 2.15, 0), (1.5, .7, 1.5), CU, st=(1, 1))]
    # 2단계부터: 아래판·위판 — 절연막 사이에 구리가 몇 nm 낮게 앉아 있다
    x.append(o("si", "box", (0, -1.9, 0), (15, 1.8, 5), SI, st=(2, 6)))
    top = {4: {"p": (0, 4.9, 0)}, 5: {"p": (0, 2.9, 0)}}
    x.append(o("si", "box", (0, 9, 0), (15, 1.8, 5), SI, a=top, st=(4, 6)))
    for v in [-7.13] + [q + 1.5 for q in xs[:-1]] + [7.13]:
        w = .75 if abs(v) > 7 else 1.6
        x.append(o("oxide", "box", (v, -.25, 0), (w, 1.5, 5), GLASS, st=(2, 6)))
        x.append(o("oxide", "box", (v, 7.35, 0), (w, 1.5, 5), GLASS, a={4: {"p": (v, 3.25, 0)}, 5: {"p": (v, 1.25, 0)}}, st=(4, 6)))
    for v in xs:
        x.append(o("cu", "box", (v, -.05, 0), (1.4, 1.9, 5), CU, a={2: {"p": (v, -.4, 0), "s": (1.4, 1.2, 5)}, 6: {"p": (v, -.25, 0), "s": (1.4, 1.5, 5)}}, st=(2, 6)))
        x.append(o("cu", "box", (v, 7.5, 0), (1.4, 1.2, 5), CU, a={4: {"p": (v, 3.4, 0)}, 5: {"p": (v, 1.4, 0)}, 6: {"p": (v, 1.25, 0), "s": (1.4, 1.5, 5)}}, st=(4, 6)))
    x.append(o("cmp", "cyl", (0, 4, 0), (13, .7, 13), DARK, o=.6, a={2: {"p": (0, .95, 0)}}, st=(2, 2)))
    x.append(o("plasma", "ball", (0, 1.4, 0), (.3, .3, .3), PURPLE, o=.8, rep=(16, 6, .92, .85), st=(3, 3)))
    x.append(o("plasma", "ball", (.4, 2.3, .4), (.22, .22, .22), PURPLE, o=.6, rep=(16, 6, .92, .85), st=(3, 3)))
    x.append(o("heat", "box", (0, .5, 0), (15.6, 7.2, 5.6), HOT, o=.13, st=(6, 6)))
    return {"id": "bond", "grp": "AI·반도체", "n": "하이브리드 본딩", "lead": "땜납 없이 구리와 구리를 바로 붙입니다. 칩을 더 촘촘히, 더 얇게 쌓는 다음 방식입니다.", "cam": (10, 9, 21), "aim": .8, "obj": x, "parts": {
        "solder": ("마이크로범프", "지금 쓰는 방식. 땜납 때문에 층 사이에 틈이 남고, 더 촘촘히 놓으면 옆 땜납과 붙는다.", ("2:bond=한미반도체,한화비전,쿨리케앤소파,베시,피에스케이홀딩스",)),
        "si": ("실리콘 칩", "회로가 있는 몸통.", ("2:hbm=SK하이닉스,삼성전자,마이크론", "2:fab=TSMC")),
        "oxide": ("절연막", "먼저 붙는 면. 원자가 맞닿을 만큼 평평해야 해서 먼지 하나가 불량이 된다.", ("semi:dep=어플라이드 머티리얼즈,램리서치",), "낮은 온도에서 쌓은 막으로도 단단히 붙는지. 온도가 낮아야 메모리에 쓸 수 있다."),
        "cu": ("구리 패드", "절연막보다 몇 나노미터 낮게 깎아 두었다가, 열로 부풀려 서로 붙인다.", ("semi:hyb",)),
        "cmp": ("연마(CMP)", "표면을 거의 완전히 평평하게 갈아 낸다. 구리를 얼마나 낮게 남기느냐가 수율을 정한다.", ("semi:cln=케이씨텍,어플라이드 머티리얼즈", "semi:mat=케이씨텍,솔브레인,동진쎄미켐"), "장비와 연마액이 하이브리드 본딩용으로 고객 인증을 받았는지. 다른 연마 매출과 가를 것."),
        "plasma": ("플라스마 처리", "절연막 표면을 깨워 서로 잘 붙게 만들고 물로 헹군다.", ("semi:hyb=쥐스마이크로텍,도쿄일렉트론,어플라이드 머티리얼즈",), "표면을 깨운 뒤 붙이기까지의 시간을 얼마나 줄이는지. 본딩 장비 안에 함께 넣는 쪽으로 간다."),
        "heat": ("열처리", "150~300℃ 안팎. 온도가 낮을수록 메모리에 좋다.", ("semi:cln=HPSP",), "하이브리드 본딩용 열처리 장비가 시험을 넘어 양산 주문으로 이어지는지.")},
        "steps": [("견주기: 지금은 땜납으로 붙인다", "마이크로범프 방식입니다. 층마다 땜납 높이만큼 틈이 생깁니다.", "solder"), ("평평하게 갈고, 구리를 조금 낮춘다", "구리를 절연막보다 몇 nm 낮게 남깁니다(그림은 크게 과장했습니다).", "cmp"),
                  ("플라스마로 표면을 깨운다", "헹구고 나면 절연막끼리 닿기만 해도 붙을 준비가 됩니다.", "plasma"), ("뒤집어 맞춘다", "위 칩을 뒤집어 구리와 구리의 자리를 맞춥니다. 장비의 정밀도가 갈리는 곳입니다.", "si"),
                  ("상온에서 붙인다", "절연막끼리 먼저 붙습니다. 구리 사이에는 아직 작은 틈이 있습니다.", "oxide"), ("열로 구리를 잇는다", "구리가 절연막보다 더 부풀어 틈을 메우고 하나가 됩니다.", "cu")],
        "src": [("Semiconductor Engineering", "https://semiengineering.com/gearing-up-for-hybrid-bonding"), ("공정 개선", "https://semiengineering.com/making-hybrid-bonding-better/"), ("A*STAR 논문", "https://oar.a-star.edu.sg/storage/m/m6qk1gdg52/571-full-manuscript-v2.pdf")]}


def rack() -> dict:
    x, y = [], -8.6
    order = ["psu"] * 4 + ["cpu"] * 8 + ["sw"] * 9 + ["cpu"] * 10 + ["psu"] * 4
    col = {"psu": GOLD, "cpu": DIE, "sw": MEM}
    for i, k in enumerate(order):
        pull = i == 24                                                                     # 한 단은 앞으로 빼서 속을 보여 준다
        x.append(o(k, "box", (0, y, 0), (6, .4, 8), col[k], e=(0, 0, 9) if pull else (0, 0, 0)))
        if pull:
            up = lambda *p: (p[0], y + p[1], p[2])                                         # noqa: E731
            E9 = (0, 0, 9)
            x += [o("pcb", "box", up(0, .23, .4), (5.7, .06, 6.6), GREEN, e=E9)]
            x += [o("acc", "box", up(dx, .38, dz), (1.2, .22, 1.4), DARK, e=E9) for dx in (-1.6, 1.6) for dz in (-1.2, .8)]
            x += [o("nic", "box", up(dx, .36, 3.1), (.8, .2, 1), CU, e=E9) for dx in (-2, -.7)]
            x += [o("ssd", "box", up(dx, .36, 3.1), (.5, .2, 1), WHITE, e=E9) for dx in (.7, 1.4, 2.1)]
        y += .5
    x += [o("frame", "box", (dx, 0, dz), (.3, 18.4, .3), STEEL) for dx in (-3.3, 3.3) for dz in (-4.2, 4.2)]
    x += [o("frame", "box", (0, dy, 0), (6.9, .3, 8.8), STEEL) for dy in (-9.1, 9.1)]
    x.append(o("bus", "box", (0, 0, -4.35), (.7, 17.6, .25), CU, e=(0, 0, -3)))
    x += [o("cool", "cyl", (dx, 0, -4.4), (.5, 17.6, .5), HOT if dx > 0 else "#4a90d9", e=(0, 0, -3)) for dx in (-2.4, 2.4)]
    x += [o("cable", "cyl", (dx, .2, -4.3), (.14, 13, .14), DARK, rep=(4, 1, .2, 1), e=(0, 0, -4.6)) for dx in (-1.2, 1.2)]
    return {"id": "rack", "grp": "AI·반도체", "n": "AI 서버 랙", "lead": "연산칩 72개가 한 대처럼 움직이는 랙입니다. 막대를 밀면 한 단을 빼 속을 보여 줍니다.", "cam": (17, 9, 25), "obj": x, "parts": {
        "cpu": ("컴퓨트 단", "연산칩과 CPU가 든 서버 18단.", ("3:server", "2:gpu")), "acc": ("연산칩", "단마다 4개, 랙 하나에 72개.", ("2:gpu=엔비디아,AMD", "2:hbm=SK하이닉스,삼성전자,마이크론")),
        "sw": ("NVLink 스위치 단", "72개 칩을 하나로 묶는 스위치 9단.", ("2:gpu=엔비디아", "3:server=폭스콘(훙하이),콴타,위윈,위스트론"), "스위치 칩은 엔비디아가 만들고 서버 회사가 단으로 조립한다. 랙 출하 대수와 함께 는다."), "cable": ("구리 케이블 다발", "뒷면에서 칩과 스위치를 잇는다. 빛으로 바꾸려는 움직임이 있다.", ("3:conn=암페놀,TE 커넥티비티,비즈링크",)),
        "nic": ("네트워크 카드·광모듈", "랙 밖의 다른 랙과 빛으로 잇는다.", ("3:opt=이노라이트,코히런트,루멘텀,어플라이드 옵토,오이솔루션", "2:gpu=엔비디아", "2:asic=브로드컴")), "pcb": ("서버 기판", "여러 층의 회로기판과 콘덴서.", ("3:pcb",)),
        "ssd": ("저장장치(SSD)", "학습 자료를 담는다.", ("3:stor=SK하이닉스,삼성전자,샌디스크", "2:hbm=마이크론")), "psu": ("전원 단", "들어온 전기를 직류로 바꾼다. 구성에 따라 6단 또는 8단.", ("3:power=델타일렉트로닉스,라이트온,플렉스,버티브",)),
        "bus": ("버스바", "전기를 모든 단에 나르는 굵은 구리 막대.", ("3:conn=암페놀,TE 커넥티비티", "3:power=버티브,델타일렉트로닉스")), "cool": ("냉각수 배관", "찬물이 들어가 데워져 나온다.", ("3:cool=버티브,AVC,오라스,델타일렉트로닉스,엔벤트",)), "frame": ("랙", "모든 것을 담는 틀. 조립 회사가 완성해 납품한다.", ("3:server", "3:conn=킹슬라이드"))},
        "src": [("NVIDIA NVL72 구성", "https://docs.nvidia.com/enterprise-reference-architectures/nvl72-ai-factory/latest/components.html"), ("Lenovo GB300 NVL72", "https://lenovopress.lenovo.com/lp2357-lenovo-nvidia-gb300-nvl72-rack-scale-ai")]}


def robot() -> dict:
    B, x = "#cfd5dd", []
    x += [o("maker", "box", (0, 5, 0), (3.4, 4.2, 1.9), B, o=.5, e=(0, 0, 0)), o("maker", "ball", (0, 8.6, 0), (1.9, 2.2, 2), B, o=.55, e=(0, 1.8, 0)), o("maker", "box", (0, 2.2, 0), (2.8, 1, 1.7), B, o=.7, e=(0, -.8, 0))]
    x += [o("eye", "ball", (dx, 8.8, .85), (.42, .42, .42), DARK, e=(0, 1.8, 1.2)) for dx in (-.4, .4)]
    x += [o("ai", "box", (0, 6, .3), (1.5, .9, .3), DIE, e=(0, .6, 3.4)), o("batt", "box", (0, 4.2, .1), (2.2, 1.5, 1.1), GREEN, e=(0, -.4, 3.4))]
    for s in (-1, 1):
        x += [o("act", "cyl", (s * 2.2, 6.5, 0), (1.3, 1, 1.3), DIE, r=(0, 0, 90), e=(s * 1.3, 0, 0)), o("maker", "cyl", (s * 2.6, 5, 0), (.75, 1.9, .75), B, e=(s * 2.2, 0, 0)),
              o("red", "cyl", (s * 2.6, 3.7, 0), (.95, .8, .95), GOLD, r=(0, 0, 90), e=(s * 2.8, 0, 0)), o("maker", "cyl", (s * 2.6, 2.5, 0), (.65, 1.7, .65), B, e=(s * 3.2, -.3, 0)),
              o("sense", "cyl", (s * 2.6, 1.45, 0), (.7, .25, .7), PURPLE, e=(s * 3.6, -.6, 0)), o("hand", "box", (s * 2.6, .9, 0), (.7, .8, .4), CU, e=(s * 4, -1, 0))]
        x += [o("hand", "cyl", (s * 2.6 + d, .25, 0), (.13, .6, .13), CU, e=(s * 4, -1.4, 0)) for d in (-.25, 0, .25)]
        x += [o("motor", "cyl", (s * .85, 1.5, 0), (1.25, .9, 1.25), HOT, r=(0, 0, 90), e=(s * .8, -1.2, 0)), o("maker", "cyl", (s * .85, -.3, 0), (1, 2.6, 1), B, o=.45, e=(s * 1.4, -1.8, 0)),
              o("screw", "cyl", (s * .85, -.3, 0), (.3, 2.5, .3), STEEL, e=(s * 1.4, -1.8, 1.8)), o("brg", "cyl", (s * .85, -1.9, 0), (1.05, .5, 1.05), WHITE, r=(0, 0, 90), e=(s * 1.6, -2.4, 0)),
              o("maker", "cyl", (s * .85, -3.5, 0), (.85, 2.5, .85), B, o=.45, e=(s * 1.8, -3, 0)), o("screw", "cyl", (s * .85, -3.5, 0), (.26, 2.4, .26), STEEL, e=(s * 1.8, -3, 1.8)), o("maker", "box", (s * .85, -5, .35), (1, .5, 2), B, e=(s * 2, -3.6, 0))]
    p = {"maker": "몸체", "eye": "눈", "ai": "두뇌", "batt": "배터리", "act": "관절 구동기", "red": "감속기", "motor": "모터·자석", "sense": "힘·촉각 센서", "hand": "로봇 손", "screw": "볼·롤러 스크류", "brg": "베어링"}
    return {"id": "robot", "grp": "AI·반도체", "n": "휴머노이드", "lead": "관절마다 모터·감속기·베어링이, 다리에는 스크류가 들어갑니다. 막대를 밀면 부품이 떨어져 나옵니다.", "cam": (11, 7, 25), "aim": 2.2, "obj": x, "parts": {k: (n, "", (f"h:{k}",)) for k, n in p.items()}, "src": []}


def grouped(fs) -> tuple:
    """같은 묶음끼리 붙인다 — 묶음은 처음 나온 차례, 그 안은 적은 차례."""
    g: dict[str, list] = {}
    for f in fs:
        g.setdefault(f()["grp"], []).append(f)
    return tuple(f for xs in g.values() for f in xs)


SCENES = grouped((chip, hbm, bond, *MODELS[:1], rack, robot, *MODELS[1:], *MORE))
TOP, ADD, NEWS = 10, 5, 3          # 부품마다 보여 주는 회사 · 새로 들어온 회사 · 최근 소식 수


def split(ref: str) -> tuple[str, str, tuple[str, ...]]:
    """`"auto:pow=LG전자,SNT모티브"` → (자료, 분야, 그 분야에서 보일 회사 이름들 — 비면 전부)."""
    mk, _, rest = ref.partition(":")
    pk, _, names = rest.partition("=")
    return mk, pk, tuple(n for n in names.split(",") if n)


def sources() -> dict[str, tuple]:
    """자료 이름 → (공급망 지도, 화면 파일). 1~5 = AI 5단, h = 휴머노이드, 나머지 = 산업분석."""
    from bot.ai_stack import CHAINS
    from bot.humanoid import MAP
    from bot.industry import ALL, refresh
    refresh()
    return {**{str(n): (c, f"ai_layer{n}.html") for n, c in CHAINS.items()}, "h": (MAP, "humanoid.html"), **{k: (c, c.Y.page) for k, c in ALL.items()}}


def firms(d: dict, key: str, stage, only: tuple[str, ...] = ()) -> list[dict]:
    """한 자료(`payload`)에서 그 부품의 회사들 — 매출·주문 근거가 있는 곳부터(자료의 순서 그대로)."""
    return [_row(c, stage) for c in d["cos"] if key in c["p"] and (not only or c["n"] in only)]


def _row(c: dict, stage) -> dict:
    return {"n": c["n"], "t": c["t"], "m": c["m"], "s": stage(c["s"]) if c["s"] else "", "y": c["num"][3] if c.get("num") else None, "q": quarter(c["num"][0]) if c.get("num") else ""}


def joined(d: dict, key: str, cos) -> dict[str, str]:
    """처음 명부에는 이 분야로 없었는데 조사나 공시로 들어온 회사 → 근거의 달. 오래된 근거·취소된 근거·용도 미상 계약만 있으면 뺀다."""
    home = {c.tk for c in cos if key in c.parts}
    out = {}
    for c in d["cos"]:
        ym = [x["ym"] for x in c.get("c") or () if x["p"] == key and x["at"] and not x["old"] and x["s"] not in ("", "rb") and (x.get("gone") or [""])[0] != "end"]
        if ym and c["t"] not in home:
            out[c["t"]] = max(ym)
    return out


def news(d: dict, key: str, stage, page: str, who: set[str]) -> list[dict]:
    """그 분야의 최근 근거(1년 안) — 취소·축소된 것은 그 소식으로 바꿔 적는다. `ok` 1 = 원문과 맞음, 2 = 원문을 못 읽음, 0 = 아직 대조 전."""
    out = []
    for c in d["cos"]:
        for x in c.get("c") or ():
            if c["t"] in who and x["p"] == key and not x["old"]:
                s, ym, text, url = x.get("gone") or (x["s"], x["ym"], x["x"], x["u"])
                out.append({"n": c["n"], "h": f"{page}#c={c['t']}", "s": {"end": "취소", "cut": "축소·지연"}.get(s) or (stage(s) if s else ""), "ym": ym, "x": text, "u": url, "ok": x["ok"] or 0})
    return out


def maps_of(src: dict[str, tuple]) -> dict[str, tuple]:
    return {k: (m.payload(), m.stage, page, m.T) for k, (m, page) in src.items()}


def load() -> dict[str, tuple]:
    """모형이 쓰는 자료만 저장된 데서 읽는다 — {"2": (payload, 단계 이름 함수, 화면 파일, 명부), …}."""
    from bot import lab_custom
    use = {split(r)[0] for s in (*(f() for f in SCENES), *lab_custom.scenes()) for p in s["parts"].values() for r in p[2]}
    return maps_of({k: v for k, v in sources().items() if k in use})


def find_new(mk: str, k: str) -> dict | None:
    """새 분야 하나(`unseen` 의 꼴) — 화면이 보낸 이름을 그대로 믿지 않고 자료에서 찾는다."""
    if mk == "idea":
        return next((x for x in _ideas() if x["k"] == k), None)
    src = sources()
    return next((x for x in unseen(maps_of({mk: src[mk]}), made=()) if x["k"] == k), None) if mk in src else None


def _ideas() -> list[dict]:
    """새로 만들자고 제안된 모형(`bot.ideas`) — `unseen` 의 꼴."""
    from bot import ideas
    return [{"mk": "idea", "k": r["id"], "n": r["n"], "w": r["w"], "in": "새 제안", "u": r["url"], "cos": [c["n"] for c in r["cos"]]} for r in ideas.models()]


def unseen(maps: dict[str, tuple], made=None) -> list[dict]:
    """조사가 찾았지만 어느 모형에도 없는 새 분야 — 회사가 많은 것부터. `made` = 화면에서 만든 모형이 이미 쓰는 분야."""
    out = []
    if made is None:
        from bot import ideas, lab_custom
        done = lab_custom.scenes()
        made = {r.partition("=")[0] for s in done for p in s["parts"].values() for r in p[2]} | ideas.lab_no()
        out = [x for x in _ideas() if lab_custom.ident("idea", x["k"]) not in {s["id"] for s in done}]
    for mk, (d, _s, page, T) in maps.items():
        for p in (*(d.get("new") or ()), *(p for p in d["parts"] if p["k"].startswith("new:"))):       # 정식 분야로 넣은 것도 모형은 아직 없다
            if f"{mk}:{p['k']}" in made:
                continue
            cs = [c for c in d["cos"] if p["k"] in c["p"]]
            out.append({"mk": mk, "k": p["k"], "n": p["n"], "w": p["w"], "in": T.short, "u": page + (f"#c={cs[0]['t']}" if cs else ""), "cos": [c["n"] for c in cs]})
    return sorted(out, key=lambda x: -len(x["cos"]))


def payload(maps: dict[str, tuple] | None = None) -> list[dict]:
    """화면에 넣을 장면들. `maps` 는 `load()` 의 꼴."""
    from bot import ideas, lab_custom
    maps, fx = load() if maps is None else maps, ideas.fixes()
    out, mine_ai = [], []
    for s in lab_custom.scenes():      # 화면에서 만든 모형 — 조사 자료가 바뀌어 사라진 분야는 빼고 그린다
        mine_ai.append(s | {"parts": {k: (p[0], p[1], [r for r in (lab_custom.ref_ok(q, maps) for q in p[2]) if r], *p[3:]) for k, p in s["parts"].items()}})
    for s in (f() for f in (grouped((*SCENES, *((lambda s=s: s) for s in mine_ai))) if mine_ai else SCENES)):
        parts, uid = [], f"lab:{s['id']}"
        s = s | {"lead": ideas.fix(fx, uid, "lead", s["lead"])} | ({"steps": [(x[0], ideas.fix(fx, uid, f"step{i}", x[1]), *x[2:]) for i, x in enumerate(s["steps"])]} if s.get("steps") else {})
        for k, (name, what, refs, *own) in s["parts"].items():
            what, own = ideas.fix(fx, uid, f"{k}.w", what), [ideas.fix(fx, uid, f"{k}.t", x) for x in own]
            cos, info, add, home, nw = {}, [], {}, set(), []
            for ref in refs:
                mk, pk, only = split(ref)
                d, stage, page, T = maps[mk]
                info.append((next(p for p in (*d["parts"], *(d.get("new") or ())) if p["k"] == pk), page))
                mine = firms(d, pk, stage, only)
                late = joined(d, pk, T.cos)
                for c in mine:
                    cos.setdefault(c["t"], c | {"u": f"{page}#c={c['t']}"})
                home |= {c["t"] for c in mine} - set(late)
                for c in d["cos"]:
                    if c["t"] in late:
                        add.setdefault(c["t"], _row(c, stage) | {"u": f"{page}#c={c['t']}", "ym": late[c["t"]], "in": info[-1][0]["n"]})
                nw += news(d, pk, stage, page, {c["t"] for c in mine} | set(late))
            ys = [c["y"] for c in cos.values() if c["y"] is not None]
            add = {t: c | ({"in": ""} if t in cos else {}) for t, c in add.items() if t not in home}      # 분야 전체를 보이는 부품이면 분야 이름을 따로 적지 않는다
            old = [c for t, c in cos.items() if t not in add]
            seen: set[str] = set()
            nw = [x for x in sorted(nw, key=lambda x: x["ym"], reverse=True) if not (x["u"] in seen or seen.add(x["u"]))]
            parts.append({"k": k, "n": name, "w": what or info[0][0]["w"], "watch": own[0] if own else info[0][0]["t"], "cos": old[:TOP], "of": len(cos), "med": round(median(ys), 1) if len(ys) >= 2 else None, "ny": len(ys),
                          "add": sorted(add.values(), key=lambda c: c["ym"], reverse=True)[:ADD], "na": len(add), "news": nw[:NEWS], "more": [[page, p["n"]] for p, page in info]})
        out.append({**s, "parts": parts})
    return out
