"""🕸️ AI 에이전트 겹침 — 여러 에이전트가 함께 쓰는 상장사를 찾는다(사용자 2026-12-27).

어느 에이전트가 이길지는 모르지만, 여러 에이전트가 같이 붙어 있는 회사는 누가 이겨도 쓰인다. 회사마다 붙어 있는 **서로 다른** 에이전트를 센다.
에이전트의 주인(구글의 제미나이처럼 자기 것)은 세지 않는다. 근거 대조·주간 조사는 `bot.chain_map` 규칙 그대로이고, 다른 것은 단계의 뜻뿐이다:
쓰는 중(이용자가 지금 쓸 수 있음) · 계약·제휴 · 시험 · 예정.

첫 목록은 2026-12-27(한국·미국 밖은 12-30) 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 대조한다. 연결됐다는 것이 매출이 난다는 뜻은 아니다.

  cd ~/stock && .venv/bin/python -m bot.agents --check
"""
from __future__ import annotations

import argparse
import logging
import re
from typing import NamedTuple

from bot.chain_map import NEW, RANK, STAGES, Chain, cid
from bot.humanoid_catalog import Claim, Co, Part, Topic
from bot.trend_catalog import land

log = logging.getLogger("bot.agents")


class Agent(NamedTuple):
    name: str
    who: str                    # 만든 곳
    owner: str                  # 상장사면 티커 — 자기 에이전트는 겹침으로 세지 않는다
    alias: str                  # 글에서 부르는 이름(정규식)


AGENTS = (
    Agent("챗GPT", "오픈AI", "", r"챗\s*GPT|chat\s*gpt|오픈\s*AI|open\s*ai|codex|코덱스"),
    Agent("클로드", "앤트로픽", "", r"클로드|claude|앤트로픽|앤스로픽|anthropic"),
    Agent("제미나이", "구글", "GOOGL", r"제미나이|제미니|gemini|구글|google"),
    Agent("코파일럿", "마이크로소프트", "MSFT", r"코파일럿|copilot|마이크로소프트|microsoft"),
    Agent("알렉사+", "아마존", "AMZN", r"알렉사|alexa|rufus|루퍼스|아마존|amazon"),
    Agent("시리", "애플", "AAPL", r"시리(?!즈)|\bsiri\b|애플|\bapple\b"),
    Agent("퍼플렉시티", "퍼플렉시티", "", r"퍼플렉시티|perplexity|comet"),
    Agent("그록", "xAI", "", r"그록|\bgrok\b|\bxai\b"),
    Agent("메타 AI", "메타", "META", r"메타|\bmeta\b|\bmuse\b|뮤즈"),
    Agent("에이전트포스", "세일즈포스", "CRM", r"에이전트\s*포스|agentforce|세일즈포스|salesforce"),
    Agent("서비스나우", "서비스나우", "NOW", r"서비스나우|service\s*now"),
    Agent("카카오 AI", "카카오", "035720.KS", r"카카오|카나나|kakao|kanana"),
    Agent("네이버 에이전트", "네이버", "035420.KS", r"네이버|naver|에이전트\s*N\b"),
    Agent("에이닷", "SK텔레콤", "017670.KS", r"에이닷|SK\s*텔레콤|\bSKT\b"),
    Agent("갤럭시 AI", "삼성전자", "005930.KS", r"갤럭시|galaxy|빅스비|bixby|삼성전자|samsung"),
    Agent("위챗 AI", "텐센트", "0700.HK", r"위챗|wechat|weixin|微信|yuanbao|元宝|텐센트|tencent"),
    Agent("큐원", "알리바바", "9988.HK", r"큐원|qwen|千问|알리바바|alibaba"),
    Agent("더우바오", "바이트댄스", "", r"더우바오|doubao|豆包|바이트댄스|bytedance"),
)
BY_NAME = {a.name: a for a in AGENTS}
_RE = [(a, re.compile(a.alias, re.I)) for a in AGENTS]


def agents_of(who: str) -> list[str]:
    """근거의 상대 이름 → 이 화면의 에이전트 이름. 모르는 이름은 그대로 하나로 두고, 비공개는 세지 않는다."""
    got = [a.name for a, rx in _RE if rx.search(who)]
    return got or ([who.strip()] if who.strip() and "비공개" not in who else [])


PARTS = tuple(Part(k, n, 0, 0, w, t, ()) for k, n, w, t in (x.split("|") for x in """
shop|쇼핑|에이전트가 상품을 찾고 사는 가게와 판매 플랫폼.|방문객이 앱 대신 에이전트로 옮겨 가면 광고 매출은 줄 수 있다.
pay|결제|에이전트가 돈을 내는 길.|거래마다 수수료가 붙어, 누가 이겨도 지나가는 길이다.
trip|여행·예약·이동·배달|숙소·식당·차량·배달을 대신 예약한다.|예약이 늘어도 수수료를 에이전트와 나누게 되는지 볼 것.
life|생활·금융|세금·집수리·부동산·건강 같은 일상 서비스.|개인 자료를 다뤄 규제가 붙기 쉽다.
media|콘텐츠·창작|음악·영상·디자인·배움.|구독을 늘리는 통로인지, 자료만 내주는지 볼 것.
work|기업 자료·업무 시스템|에이전트가 읽고 쓰는 회사 자료와 업무 도구.|사용량으로 돈을 받는 회사가 유리하다.
id|신원·보안|에이전트가 누구 대신 무엇을 해도 되는지 정한다.|에이전트 수가 늘수록 따라 느는 몫이다.
door|만나는 곳|메신저·휴대폰처럼 에이전트를 부르는 입구.|입구를 쥔 쪽이 어떤 에이전트를 쓸지 고른다.
model|두뇌(모델)|다른 회사 에이전트에 모델을 빌려준다.|쓰는 만큼 받는지, 한 번에 받는지 볼 것.
cloud|클라우드|에이전트가 돌아가는 연산.|약속 금액과 실제 매출의 시차를 볼 것.
""".strip().splitlines()))

_C = """
SHOP|쇼피파이|Shopify|shop|온라인 가게 플랫폼
WMT|월마트|Walmart|shop|유통
TGT|타깃|Target|shop|유통
ETSY|엣시|Etsy|shop|수공예 장터
W|웨이페어|Wayfair|shop|가구
CART|인스타카트|Instacart|shop|장보기
PYPL|페이팔|PayPal|pay|결제
V|비자|Visa|pay|카드 결제망
MA|마스터카드|Mastercard|pay|카드 결제망
XYZ|블록(스퀘어)|Square;Block|trip pay|가게 예약·결제
BKNG|부킹홀딩스|Booking;OpenTable|trip|숙소·식당 예약(오픈테이블 포함)
EXPE|익스피디아|Expedia|trip|숙소·항공 예약
UBER|우버|Uber|trip|차량·배달
DASH|도어대시|DoorDash|trip|배달
TRIP|트립어드바이저|Tripadvisor;Viator|trip|여행 후기·체험 예약
STUB|스텁허브|StubHub|trip|입장권
LYV|라이브네이션|Ticketmaster;Live Nation|trip|입장권(티켓마스터)
YELP|옐프|Yelp|life|동네 가게
ANGI|앤지|Angi|life|집수리
INTU|인튜이트|Intuit;TurboTax|life|세금·신용
Z|질로우|Zillow|life|부동산
PTON|펠로톤|Peloton|life|운동
SPOT|스포티파이|Spotify|media|음악
SIRI|시리우스XM|Pandora;SiriusXM|media|음악(판도라)
IHRT|아이하트미디어|iHeart|media|라디오
WIX|윅스|Wix|media|누리집 만들기
ADBE|어도비|Adobe|media|디자인
FIG|피그마|Figma|media|디자인
COUR|코세라|Coursera|media|온라인 강의
GETY|게티이미지|Getty|media|사진
SNOW|스노우플레이크|Snowflake|work|기업 자료 저장·분석
HUBS|허브스팟|HubSpot|work|고객 관리
TEAM|아틀라시안|Atlassian;Jira|work|업무·문서 협업(지라)
OKTA|옥타|Okta|id|에이전트 신원 관리
SAIL|세일포인트|SailPoint|id|에이전트 권한 관리
AMZN|아마존|Amazon;AWS|cloud|클라우드
MSFT|마이크로소프트|Microsoft;Azure|cloud|클라우드
GOOGL|알파벳|Google|cloud model|클라우드·모델
ORCL|오라클|Oracle|cloud|클라우드
CRWV|코어위브|CoreWeave|cloud|AI 전문 클라우드
035720.KS|카카오|카카오톡;Kakao|door|메신저
007070.KS|GS리테일|GS25;GS 리테일|shop|편의점
001040.KS|CJ|올리브영;올영|shop|올리브영 모회사
CPNG|쿠팡|쿠팡이츠;Coupang|trip shop|배달·쇼핑
AC.PA|아코르|Accor|trip|호텔(소피텔·이비스)
IHG.L|인터컨티넨탈호텔|IHG;InterContinental|trip|호텔(홀리데이인)
RMV.L|라이트무브|Rightmove|life|영국 1위 부동산 장터
MONY.L|머니슈퍼마켓|MoneySuperMarket;MONY|life|영국 보험·금융 비교
AUTO.L|오토트레이더|Autotrader;Auto Trader|shop|영국 1위 중고차 장터
ASC.L|에이소스|ASOS|shop|영국 온라인 패션
ZAL.DE|잘란도|Zalando|shop|유럽 온라인 패션
CA.PA|까르푸|Carrefour|shop|프랑스 대형마트
SAP.DE|SAP|SAP|work|기업용 소프트웨어
LSEG.L|런던증권거래소그룹|LSEG;London Stock Exchange|work|금융 자료
REL.L|렐엑스|LexisNexis;RELX|work|법률 자료(렉시스넥시스)
CAP.PA|캡제미니|Capgemini|work|기업 IT 구축
ADYEN.AS|아디옌|Adyen|pay|결제
PRX.AS|프로수스|Just Eat;JustEat;Prosus|trip|배달(저스트잇) 모회사
DTE.DE|도이치텔레콤|Telekom|door|통신·휴대폰
4385.T|메루카리|メルカリ;Mercari|shop|중고 장터
4689.T|LY(라인야후)|LINEヤフー;Yahoo!ショッピング;LY Corp|shop|쇼핑·메신저
4478.T|프리|freee|work|회계 소프트웨어
3994.T|머니포워드|Money Forward;マネーフォワード|life|가계부·회계
4337.T|피아|チケットぴあ;ぴあ;Pia|trip|입장권(티켓피아)
9961.HK|트립닷컴|Trip.com;Skyscanner;Trip.Biz;Ctrip|trip|여행 예약(스카이스캐너 포함)
3690.HK|메이투안|Meituan|trip|배달·동네 가게
9618.HK|징둥|JD.com;JD|shop|온라인 쇼핑
0780.HK|퉁청여행|Tongcheng|trip|여행 예약
000333.SZ|메이디|Midea|life|가전
2097.HK|미쉐|Mixue|shop|음료 가게
9987.HK|얌차이나|KFC;Yum China|shop|KFC·피자헛 중국
LKNCY|루이싱커피|Luckin|shop|중국 1위 커피
600115.SS|동방항공|China Eastern|trip|항공
000063.SZ|ZTE|ZTE;Nubia|door|휴대폰·통신장비
8454.TW|모모|momo|shop|대만 1위 온라인 쇼핑
8044.TWO|피씨홈|PChome|shop|대만 온라인 쇼핑
2618.TW|에바항공|EVA Air;長榮航空|trip|항공
WOW.AX|울워스|Woolworths|shop|호주 1위 대형마트
XRO.AX|제로|Xero|work|회계 소프트웨어
SWIGGY.NS|스위기|Swiggy|trip shop|인도 배달·장보기
"""
COS = tuple(Co(t, n, en, tuple(p.split()), w) for t, n, en, p, w in (x.split("|") for x in _C.strip().splitlines()))

_GPT = "https://openai.com/index/introducing-apps-in-chatgpt/"
_GPT2 = "https://techcrunch.com/2026/04/06/how-to-use-chatgpt-apps-doordash-spotify-uber"
_CL = "https://claude.com/blog/connectors-for-everyday-life"
_GM = "https://blog.google/products/ads-commerce/agentic-commerce-ai-tools-protocol-retailers-platforms"
_GM8 = "https://blog.google/innovation-and-ai/products/gemini-app/new-connected-apps-services-gemini-august-2026/"
_GM9 = "https://unite.ai/google-brings-adobe-airtable-and-peloton-connected-apps-to-gemini"
_AX = "https://techcrunch.com/2026/02/04/alexa-amazons-ai-assistant-is-now-available-to-everyone-in-the-u-s/"
_CP = "https://www.retailtouchpoints.com/news/etsy-shopify-among-early-partners-for-microsofts-copilot-checkout/156346/"
_DEAL = "https://fourweekmba.com/ai-compute-contracts-tracker/"

_L = f"""
BKNG|trip|챗GPT|sales|2025-10|챗GPT 앱의 첫 참여사. 대화 안에서 숙소를 찾는다.|{_GPT}
EXPE|trip|챗GPT|sales|2025-10|챗GPT 앱의 첫 참여사.|{_GPT}
SPOT|media|챗GPT|sales|2025-10|챗GPT 앱의 첫 참여사.|{_GPT}
FIG|media|챗GPT|sales|2025-10|챗GPT 앱의 첫 참여사.|{_GPT}
COUR|media|챗GPT|sales|2025-10|챗GPT 앱의 첫 참여사.|{_GPT}
Z|life|챗GPT|sales|2025-10|챗GPT 앱의 첫 참여사.|{_GPT}
DASH|trip|챗GPT|sales|2026-04|챗GPT 안에서 앱으로 쓸 수 있다.|{_GPT2}
UBER|trip|챗GPT|sales|2026-04|챗GPT 안에서 앱으로 쓸 수 있다.|{_GPT2}
SHOP|shop|챗GPT|sales|2026-03|쇼피파이 가게의 상품이 챗GPT에 나온다. 결제는 가게 누리집에서 한다.|https://www.digitalcommerce360.com/2026/03/17/shopify-integration-with-chatgpt-changes/
WMT|shop|챗GPT|sales|2026-03|챗GPT 안에 월마트 앱을 열었다.|https://www.axios.com/2026/03/24/ai-shopping-walmart-gap-chatgpt-gemini-checkout
MA|pay|챗GPT|plan|2026-01|에이전트 결제(에이전트 페이)를 오픈AI와 함께 만든다고 밝혔다.|https://www.mastercard.com/hk/en/news-and-trends/stories/2026/agentic-commerce-rules-of-the-road.html
SNOW|work|챗GPT|order|2026-02|약 2억 달러 규모 여러 해 계약. 기업 자료 위에서 오픈AI 모델로 에이전트를 만든다.|https://openai.com/index/snowflake-partnership
AMZN|cloud|챗GPT|order|2025-11|오픈AI와 380억 달러 클라우드 계약.|https://techcrunch.com/2025/11/03/openai-and-amazon-ink-38b-cloud-computing-deal/
ORCL|cloud|챗GPT|order|2026-11|오픈AI와 약 3,000억 달러(5년) 클라우드 계약(집계 자료).|{_DEAL}
MSFT|cloud|챗GPT|order|2026-11|오픈AI가 애저 2,500억 달러어치를 추가로 쓰기로 했다(집계 자료).|{_DEAL}
CRWV|cloud|챗GPT|order|2026-11|오픈AI와 224억 달러 계약(집계 자료).|{_DEAL}
035720.KS|door|챗GPT|sales|2025-10|카카오톡 채팅 화면에서 챗GPT를 바로 쓴다.|https://www.ceoscoredaily.com/page/view/2025102816124844935
SPOT|media|클로드|sales|2026-04|클로드에서 연결해 음악을 고르고 재생한다.|{_CL}
UBER|trip|클로드|sales|2026-04|클로드에 연결해 차량과 배달을 부른다.|{_CL}
CART|shop|클로드|sales|2026-04|클로드에 연결해 장을 본다.|{_CL}
BKNG|trip|클로드|sales|2026-04|클로드에 연결해 숙소를 찾는다.|{_CL}
INTU|life|클로드|sales|2026-04|세금 신고(터보택스)와 신용 관리(크레딧카르마)를 연결했다.|{_CL}
STUB|trip|클로드|sales|2026-04|클로드에 연결해 입장권을 찾는다.|{_CL}
TRIP|trip|클로드|sales|2026-04|트립어드바이저와 비아터를 연결했다.|{_CL}
SNOW|work|클로드|order|2025-12|2억 달러 규모 여러 해 계약. 스노우플레이크의 에이전트가 클로드로 돈다.|https://anthropic.com/news/snowflake-anthropic-expanded-partnership
CRWV|cloud|클로드|order|2026-04|앤트로픽과 여러 해 클라우드 계약(금액 비공개).|https://thenextweb.com/news/coreweave-has-agreed-a-multi-year-gpu-cloud-deal-with-anthropic-to-power-claude-at-production-scale-its-second-major-ai-infrastructure-announcement-in-48-hours
AMZN|cloud|클로드|order|2026-11|앤트로픽이 10년 동안 1,000억 달러 넘게 쓰기로 했다(집계 자료).|{_DEAL}#claude
GOOGL|cloud|클로드|order|2026-11|앤트로픽이 2033년까지 1,145억 달러를 약정했다(집계 자료).|{_DEAL}#claude
MSFT|cloud|클로드|order|2026-11|앤트로픽이 애저 약 449억 달러를 약정했다(집계 자료).|{_DEAL}#claude
SHOP|shop|제미나이|order|2026-01|구글과 에이전트 쇼핑 규약(UCP)을 함께 만들었다.|{_GM}
WMT|shop|제미나이|order|2026-01|구글과 에이전트 쇼핑 규약(UCP)을 함께 만들었다.|{_GM}
TGT|shop|제미나이|order|2026-01|구글과 에이전트 쇼핑 규약(UCP)을 함께 만들었다.|{_GM}
ETSY|shop|제미나이|order|2026-01|구글과 에이전트 쇼핑 규약(UCP)을 함께 만들었다.|{_GM}
W|shop|제미나이|order|2026-01|구글과 에이전트 쇼핑 규약(UCP)을 함께 만들었다.|{_GM}
CART|shop|제미나이|sales|2026-07|구글 검색의 AI 모드에서 연결해 쓴다.|https://blog.google/products-and-platforms/products/search/connected-apps/
BKNG|trip|제미나이|sales|2026-08|식당 예약(오픈테이블)을 제미나이에 연결했다.|{_GM8}
LYV|trip|제미나이|sales|2026-08|티켓마스터를 제미나이에 연결했다.|{_GM8}
ANGI|life|제미나이|sales|2026-08|집수리 예약을 제미나이에 연결했다.|{_GM8}
SIRI|media|제미나이|sales|2026-08|음악 서비스 판도라를 제미나이에 연결했다.|{_GM8}
IHRT|media|제미나이|sales|2026-08|라디오를 제미나이에 연결했다.|{_GM8}
WIX|media|제미나이|sales|2026-08|누리집 만들기를 제미나이에 연결했다.|{_GM8}
ADBE|media|제미나이|sales|2026-09|제미나이에 연결했다.|{_GM9}
PTON|life|제미나이|sales|2026-09|제미나이에 연결했다.|{_GM9}
PYPL|pay|코파일럿|sales|2026-01|코파일럿 안에서 물건값을 낼 때 쓰인다.|{_CP}
SHOP|shop|코파일럿|sales|2026-01|쇼피파이 가게가 코파일럿 결제에 자동으로 들어간다.|{_CP}
ETSY|shop|코파일럿|sales|2026-01|엣시 상품을 코파일럿 안에서 산다.|{_CP}
UBER|trip|알렉사+|sales|2026-02|말로 차량을 부른다.|{_AX}
EXPE|trip|알렉사+|sales|2026-02|말로 숙소를 찾고 예약한다.|{_AX}
BKNG|trip|알렉사+|sales|2026-02|식당 예약(오픈테이블).|{_AX}
LYV|trip|알렉사+|sales|2026-02|입장권(티켓마스터).|{_AX}
YELP|life|알렉사+|sales|2026-02|동네 가게와 수리 기사를 찾는다.|{_AX}
ANGI|life|알렉사+|sales|2026-02|집수리 견적을 받는다.|{_AX}
XYZ|trip|알렉사+|sales|2026-02|미용실 같은 가게 예약(스퀘어).|{_AX}
GOOGL|model|시리|order|2026-01|새 시리의 바탕 모델로 제미나이를 쓴다.|https://macrumors.com/2026/01/12/google-gemini-future-apple-intelligence-features/
PYPL|pay|퍼플렉시티|sales|2025-05|퍼플렉시티 안에서 물건값을 낼 때 쓰인다.|https://www.pymnts.com/partnerships/2025/perplexity-picks-paypal-to-power-agentic-commerce-purchases/
GETY|media|퍼플렉시티|order|2025-11|답변에 쓰는 사진의 사용 계약.|https://www.eweek.com/news/perplexity-ai-rewriting-rules-of-search/
OKTA|id|에이전트포스|sales|2026-09|에이전트포스로 만든 에이전트를 가져와 신원과 권한을 관리한다.|https://siliconangle.com/?p=847680
HUBS|work|클로드|sales|2026-12|클로드의 연결 목록에 있다. 고객 자료를 바로 읽는다.|https://claude.com/partners/mcp
TEAM|work|클로드|sales|2026-12|클로드에서 지라·컨플루언스를 찾고 고친다.|https://claude.com/partners/mcp
SAIL|id|에이전트포스|sales|2026-10|에이전트포스로 만든 에이전트를 찾아 권한을 관리한다.|https://campustechnology.com/articles/2026/10/12/sailpoint-rolls-out-new-capabilities-to-address-agentic-ai-identity-security-challenge.aspx
OKTA|id|서비스나우|order|2026-09|문제가 생긴 에이전트를 멈추는 기능을 함께 만든다.|https://diginomica.com/gatekeeper-okta-expands-ai-agent-controls-ambitions-beyond-security
007070.KS|shop|카카오 AI|order|2026-12|카카오의 사업자용 에이전트 연결 플랫폼에 GS25가 첫 협력사로 들어갔다.|https://www.etoday.co.kr/news/view/2661823
CPNG|trip|카카오 AI|sales|2026-08|카카오톡 AI에서 쿠팡이츠로 주문과 배달까지 이어진다.|https://www.newsis.com/view/NISX20260806_0003738743
001040.KS|shop|카카오 AI|sales|2026-03|카카오 AI의 연결 서비스에 올리브영이 들어갔다.|https://www.ddaily.co.kr/page/view/2026032410291144020
AC.PA|trip|챗GPT|sales|2026-01|챗GPT 안에서 호텔을 찾고 값을 견준다. 예약은 아코르 누리집에서 한다.|https://www.hospitalitynet.org/news/4130658/accor-leads-hospitality-innovation-with-the-launch-of-its-all-accor-app-in-chatgpt
IHG.L|trip|챗GPT|sales|2026-06|챗GPT 안에서 7,000곳 넘는 호텔의 빈방과 값을 본다. 예약은 자사 누리집에서 한다.|https://www.ihgplc.com/en/news-and-media/news-releases/2026/ihg-hotels-and-resorts-advances-conversational-ai-search-capabilities
RMV.L|life|챗GPT|sales|2026-03|영국 부동산 장터 가운데 처음으로 챗GPT에 앱을 열었다.|https://www.rightmove.co.uk/press-centre/rightmove-becomes-first-uk-property-portal-to-launch-in-chatgpt/
MONY.L|life|챗GPT|sales|2026-02|챗GPT 안에서 자동차보험 견적을 견준다. 뒤에 주택보험·카드·에너지가 더해졌다.|https://businessnewswales.com/moneysupermarket-launches-the-first-uk-financial-services-chatgpt-app/
AUTO.L|shop|챗GPT|sales|2026-05|챗GPT 안에서 말로 중고차를 찾는다.|https://www.motortrader.com/motor-trader-news/automotive-news/autotrader-app-now-available-in-chatgpt-15-05-2026
ASC.L|shop|챗GPT|sales|2026-05|챗GPT 안에서 옷차림을 추천받는다. 결제는 에이소스 누리집에서 한다.|https://www.asosplc.com/news-and-media/latest-news/asos-launches-asos-stylist-app-in-chatgpt/
CA.PA|shop|챗GPT|sales|2026-03|챗GPT 안에서 장바구니를 채운다. 결제는 까르푸 누리집에서 한다.|https://www.connexionfrance.com/news/carrefour-customers-in-france-can-now-use-ai-to-do-their-shopping/781130
CA.PA|shop|제미나이|order|2026-01|구글의 에이전트 쇼핑 규약(UCP)에 참여했다. 제미나이 쇼핑은 준비 중이다.|https://www.connexionfrance.com/news/carrefour-customers-in-france-can-now-use-ai-to-do-their-shopping/781130#gemini
ZAL.DE|shop|제미나이|order|2026-01|구글의 에이전트 쇼핑 규약(UCP)에 유럽 첫 참여사로 들어갔다.|https://retailtechinnovationhub.com/home/2026/1/12/zalando-taps-googles-universal-commerce-protocol-with-new-checkout-feature-first-up
SAP.DE|work|클로드|order|2026-05|SAP의 업무 에이전트(쥴)가 클로드로 추론한다. 기능은 나뉘어 나온다.|https://news.sap.com/2026/05/sap-anthropic-to-bring-claude-sap-business-ai-platform/
LSEG.L|work|챗GPT|sales|2025-12|챗GPT 안에서 금융 자료와 뉴스를 불러 쓴다(이용권이 있는 고객).|https://www.lseg.com/en/media-centre/press-releases/2025/lseg-announces-new-collaboration-with-openai
LSEG.L|work|클로드|sales|2026-12|클로드에서 재무·추정치 자료를 바로 불러 쓴다(이용권이 있는 고객).|https://www.lseg.com/en/data-analytics/products/workspace/updates/trusted-lseg-workspace-data-now-available-in-your-ai-platforms
LSEG.L|work|코파일럿|sales|2026-12|마이크로소프트 코파일럿에서 금융 자료를 바로 불러 쓴다(이용권이 있는 고객).|https://www.lseg.com/en/data-analytics/products/workspace/updates/trusted-lseg-workspace-data-now-available-in-your-ai-platforms#copilot
LSEG.L|work|제미나이|sales|2026-07|구글 제미나이에서 금융 자료를 불러 쓴다(회사가 밝힌 지원 목록).|https://www.lseg.com/en/solutions/ai-finance-solutions/lseg-mcp
REL.L|work|클로드|order|2026-05|법률 자료(렉시스넥시스)에 클로드 법률 기능을 붙이기로 했다.|https://www.lexisnexis.com/community/pressroom/b/news/posts/what-we-learned-from-evaluating-mcp-based-workflows-for-authoritative-legal-ai
CAP.PA|work|챗GPT|order|2026-02|오픈AI의 기업용 에이전트를 함께 구축하는 네 회사에 들었다.|https://siliconangle.com/2026/02/23/openai-allies-4-big-consulting-giants-agentic-enterprise-battle-heats/
ADYEN.AS|pay|챗GPT|order|2026-06|에이전트가 물건을 사고 돈을 내는 결제 기능을 내놓았다. 미국 큰 가게부터 제한적으로 쓴다.|https://docs.adyen.com/online-payments/agentic-commerce.md
ADYEN.AS|pay|제미나이|order|2026-06|에이전트가 물건을 사고 돈을 내는 결제 기능을 내놓았다. 미국 큰 가게부터 제한적으로 쓴다.|https://docs.adyen.com/online-payments/agentic-commerce.md#gemini
ADYEN.AS|pay|코파일럿|order|2026-06|에이전트가 물건을 사고 돈을 내는 결제 기능을 내놓았다. 미국 큰 가게부터 제한적으로 쓴다.|https://docs.adyen.com/online-payments/agentic-commerce.md#copilot
PRX.AS|trip|알렉사+|plan|2026-03|영국 알렉사+에 음식 배달(저스트잇)이 붙을 예정이다.|https://www.macrumors.com/2026/03/19/amazons-alexa-launches-uk-free-early-access/
DTE.DE|door|퍼플렉시티|sales|2025-08|퍼플렉시티 비서를 넣은 AI 휴대폰을 유럽에서 판다.|https://www.telekom.com/en/newsroom/latest-updates/media-information/2025/8/_our_-ai-phone-brings-ai-for-everyone
4385.T|shop|챗GPT|sales|2026-06|챗GPT 안에서 상품을 찾고 판매 글을 쓴다.|https://netshop.impress.co.jp/n/2026/06/24/16294
4385.T|shop|메타 AI|plan|2026-10|메타 뮤즈의 일본 연결 상대로 이름이 나왔다.|https://gori.me/facebook/facebook-news/171704
4689.T|shop|챗GPT|sales|2026-05|야후쇼핑 상품을 챗GPT 안에서 찾는다.|https://www.lycorp.co.jp/ja/news/release/020386/
4478.T|work|챗GPT|sales|2026-02|챗GPT 안에서 세금 신고를 묻고 회계 서비스로 이어진다.|https://xtrend.nikkei.com/atcl/contents/casestudy/00012/01826/
4478.T|work|클로드|sales|2026-03|클로드에서 회계·급여·청구서 자료를 읽고 쓴다.|https://gihyo.jp/article/2026/03/freee-mcp
4478.T|work|메타 AI|plan|2026-12|메타 뮤즈에 세금 신고를 붙일 예정이다.|https://www.businessinsider.jp/article/2612-meta-muse-freee-kakuteishinkoku/
3994.T|life|메타 AI|plan|2026-10|메타 뮤즈의 일본 연결 상대로 이름이 나왔다(가계부).|https://gori.me/facebook/facebook-news/171704
4337.T|trip|메타 AI|plan|2026-10|메타 뮤즈의 일본 연결 상대로 이름이 나왔다(입장권).|https://gori.me/facebook/facebook-news/171704
9961.HK|trip|챗GPT|sales|2026-02|자회사 스카이스캐너가 챗GPT 안에서 항공권을 찾아 준다.|https://globetrender.com/2026/02/27/skyscanner-launches-chatgpt-app-flight-search/
9961.HK|trip|더우바오|sales|2026-09|출장 예약 에이전트를 더우바오 업무용에 연결했다.|https://chinatravelnews.com/article/190714/
9961.HK|trip|위챗 AI|test|2026-06|위챗 에이전트의 첫 시험 참여사. 항공권과 호텔 예약.|https://www.caixinglobal.com/2026-06-09/wechat-opens-ai-agent-ecosystem-for-food-orders-and-flight-bookings-102452631.html
3690.HK|trip|위챗 AI|test|2026-06|위챗 에이전트의 첫 시험 참여사. 음식 주문.|https://www.caixinglobal.com/2026-06-09/wechat-opens-ai-agent-ecosystem-for-food-orders-and-flight-bookings-102452631.html
0780.HK|trip|위챗 AI|test|2026-06|위챗 에이전트의 첫 시험 참여사. 여행 일정과 예약.|https://www.caixinglobal.com/2026-06-09/wechat-opens-ai-agent-ecosystem-for-food-orders-and-flight-bookings-102452631.html
9618.HK|shop|위챗 AI|test|2026-06|위챗 에이전트의 첫 시험 참여사. 쇼핑과 배달.|https://global.chinadaily.com.cn/a/202606/10/WS6a28c5c8a310d6866eb4d680.html
000333.SZ|life|위챗 AI|test|2026-06|위챗 에이전트의 첫 시험 참여사.|https://crossingriver.substack.com/p/4-million-mini-programs-one-ai-agent
2097.HK|shop|큐원|test|2026-06|큐원 앱 안에서 음료 주문을 시험하는 첫 회사들에 들었다.|https://www.caixinglobal.com/2026-06-04/alibaba-opens-qwen-ai-to-third-party-services-in-push-for-agent-dominance-102450730.html
9987.HK|shop|큐원|test|2026-06|KFC가 큐원 앱 안에서 주문을 시험하는 첫 회사들에 들었다.|https://www.caixinglobal.com/2026-06-04/alibaba-opens-qwen-ai-to-third-party-services-in-push-for-agent-dominance-102450730.html
LKNCY|shop|큐원|test|2026-06|큐원에게 말해 가까운 매장을 찾고 커피를 미리 주문한다.|https://www.caixinglobal.com/2026-06-04/alibaba-opens-qwen-ai-to-third-party-services-in-push-for-agent-dominance-102450730.html
600115.SS|trip|큐원|test|2026-06|큐원 앱 안에서 항공 서비스를 시험하는 첫 회사들에 들었다.|https://www.caixinglobal.com/2026-06-04/alibaba-opens-qwen-ai-to-third-party-services-in-push-for-agent-dominance-102450730.html
000063.SZ|door|더우바오|sales|2025-12|더우바오 비서를 넣은 휴대폰(누비아)을 팔았다. 2026년 7월 다음 제품을 공개했다.|https://thenextweb.com/news/china-agentic-ai-smartphones-zte-navix-doubao-waic
8454.TW|shop|메타 AI|order|2026-12|메타 뮤즈의 대만 첫 협력사. 상품 찾기와 값 비교.|https://www.bnext.com.tw/article/93551/meta-muse-ai-agent-coupang-shopee-momo
8044.TWO|shop|메타 AI|order|2026-12|메타 뮤즈의 대만 첫 협력사. 상품 찾기와 값 비교.|https://www.bnext.com.tw/article/93551/meta-muse-ai-agent-coupang-shopee-momo
2618.TW|trip|메타 AI|order|2026-12|메타 뮤즈 대만판에 연결된 11곳 가운데 하나.|https://www.aiposthub.com/en/meta-muse-goes-live-in-taiwan-integrates-11-services-including-momo-pchome-and-eva-air-what-it-can-do-and-how-to-think-about-privacy-and-pay-en-79c7d0/
WOW.AX|shop|제미나이|order|2026-01|쇼핑 비서(올리브)를 제미나이로 움직인다. 7월부터 손님에게 열기로 했다.|https://www.itnews.com.au/news/woolworths-to-incorporate-agentic-ai-into-its-olive-chatbot-622907
XRO.AX|work|클로드|sales|2026-09|클로드가 회계 장부를 읽고 답한다.|https://blog.xero.com/product-updates/claude-for-small-business-chatgpt-ai-integrations-launch/
XRO.AX|work|챗GPT|sales|2026-09|챗GPT에서 손익과 청구서를 바로 묻는다.|https://blog.xero.com/product-updates/claude-for-small-business-chatgpt-ai-integrations-launch/#chatgpt
SWIGGY.NS|trip|챗GPT|sales|2026-01|챗GPT 안에서 음식 배달·장보기·식당 예약을 한다.|https://www.swiggy.com/corporate/press-release/swiggy-now-lets-you-order-food-dineout-and-shop-on-instamart-directly-inside-chatgpt-and-claude/
SWIGGY.NS|trip|클로드|sales|2026-01|클로드 안에서 음식 배달·장보기·식당 예약을 한다.|https://www.swiggy.com/corporate/press-release/swiggy-now-lets-you-order-food-dineout-and-shop-on-instamart-directly-inside-chatgpt-and-claude/#claude
"""
CLAIMS = tuple(Claim(*x.split("|")) for x in _L.strip().splitlines())

LIVE = re.compile(r"available|launch|提供を?開始|利用でき|に対応|\bnow\b|can (?:use|book|order|shop|buy|browse|search)|connect(?:s|ed)|integrat|rolling out|출시|연동|이용할 수|쓸 수|적용|탑재|주문|결제할", re.I)
DEAL = re.compile(r"계약|제휴|협력|협약|파트너|수주|공동|partner|agreement|contract|deal\b|team(?:s|ed|ing)? up|co-develop|sign", re.I)
TEST = re.compile(r"시범|시험|실증|베타|파일럿|pilot|beta|trial|test", re.I)


def grade(quote: str, stage: str) -> str:
    """'쓰는 중' 은 인용문이 지금 쓸 수 있다고 말할 때만."""
    for s, rx in (("sales", LIVE), ("order", DEAL), ("test", TEST)):
        if RANK[stage] >= RANK[s] and rx.search(quote):
            return s
    return "plan"


class Agents(Chain):
    LABELS = STAGES | {"sales": "쓰는 중", "order": "계약·제휴", "test": "시험", "plan": "예정", "cut": "축소·지연", "end": "중단"}
    grade = staticmethod(grade)

    def scan_prompt(self, known: list[Claim], today: str) -> str:
        cos = ", ".join(f"{c.name}={c.tk}" for c in self.COS)
        old = "\n".join(f"- [{cid(c)}] {c.tk} · {c.part.removeprefix(NEW)} · {c.who} · {self.LABELS[c.stage]} · {c.ym}" for c in known if not c.of)
        new = sorted({c.part.removeprefix(NEW) for c in known if c.part.startswith(NEW)})
        return (f"오늘은 {today} 입니다. 최근 45일 안에 나온, **AI 에이전트에 새로 연결된 상장사** 소식을 찾으십시오. 한국·미국뿐 아니라 유럽·일본·중국·홍콩·대만 상장사도 고루.\n"
                f"찾는 것: 아래 에이전트가 그 회사의 서비스·결제·자료·신원관리·클라우드·모델을 쓰기로 했거나 쓰고 있다는 사실. 한 회사가 여러 에이전트에 붙는 소식을 가장 먼저.\n"
                f"에이전트(who 에는 이 이름을 그대로. 목록에 없는 에이전트는 이름을 적음): {', '.join(f'{a.name}({a.who})' for a in AGENTS)}\n"
                "빼십시오: 자기 회사 에이전트의 출시 소식, 주식 추천 글, 블로그·커뮤니티, 회사가 직원용으로 산 소식. 회사 발표와 주요 언론만 쓰십시오.\n"
                f"**아래 목록의 연결이 중단·축소됐는지**도 확인하십시오.\n이미 아는 것(달라진 것이 있을 때만 다시):\n{old}\n티커 목록(여기 없는 회사는 야후 티커로): {cos}\n"
                f"역할(part): {', '.join(p.key + '=' + p.name for p in self.PARTS)}\n단계: sales=이용자가 지금 쓸 수 있다, order=계약·제휴를 발표했다, test=시범·베타, plan=예정, end=중단, cut=축소·지연(뒤의 둘은 of 에 위 목록의 [번호] 필수)\n"
                f"역할에 도저히 안 맞으면 part 를 \"new\" 로 하고 newpart 에 짧은 한국어 이름, newwhy 에 한 문장. 이미 있는 새 역할: {', '.join(new) or '없음'}\n"
                "한 줄에 에이전트 하나, 최대 10건. 확인된 것이 없으면 빈 배열.\n"
                '형식: [{"tk":"야후 티커","name":"회사 이름","en":"원문에 적힌 회사 이름","part":"위 목록의 key","who":"에이전트 이름","stage":"단계","ym":"원문이 나온 달 2026-12",'
                '"text":"무엇을 어떻게 쓰는지 한국어 1~2문장","quote":"그 사실을 말하는 원문 문장 그대로 한 문장(번역 금지)","url":"https://원문","of":"","newpart":"","newwhy":""}]')


_ABOUT = r"\bAI\b|인공지능|에이전트|agent|assistant|chatbot|챗봇|" + "|".join(a.alias for a in AGENTS)
MAP = Agents(Topic(
    key="agents", emoji="🕸️", title="AI 에이전트 겹침", short="에이전트", unit="역할", db="ai_stack/agents.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_ABOUT, re.I), about_word="AI 에이전트", core=re.compile(_ABOUT, re.I), strong=re.compile(r"(?!)"), weak=re.compile(r"(?!)"), kinds=(),
    what="", skip="", weak_word="", quiet_weak=True))


def overlap(d: dict) -> list[dict]:
    """회사마다 서로 다른 에이전트 — 중단된 연결과 자기 에이전트는 세지 않는다. 많은 순."""
    out = []
    for c in d["cos"]:
        by: dict[str, list[dict]] = {}
        for x in c["c"]:
            if (x.get("gone") or [""])[0] == "end" or x["s"] in ("end", "cut"):
                continue
            for a in agents_of(x["who"]):
                if a not in BY_NAME or BY_NAME[a].owner != c["t"]:
                    by.setdefault(a, []).append(x)
        live = [a for a, xs in by.items() if any(x["s"] == "sales" for x in xs)]
        out.append({"t": c["t"], "n": c["n"], "m": land(c["t"]), "w": c["w"], "p": c["p"], "num": c["num"], "live": len(live),
                    "a": [[a, max(xs, key=lambda x: (RANK[x["s"]], x["ym"]))] for a, xs in sorted(by.items(), key=lambda i: (i[0] not in live, i[0]))]})
    return sorted((x for x in out if x["a"]), key=lambda x: (-len(x["a"]), -x["live"], x["n"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI 에이전트 겹침")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not a.sync:
        return MAP.check()
    from bot.env_keys import env_key
    env_key("DART_API_KEY")
    from bot.agents_page import regenerate
    regenerate()
    MAP.sync(out=lambda s: print(s, flush=True), items=[])       # 공시는 보지 않는다 — 에이전트 연결은 공급계약 공시에 나오지 않는다
    from bot.feed_health import mark
    mark("agents")
    try:
        from bot.data_digest import deliver
        con = MAP.connect()
        try:
            deliver("ag", lambda done: MAP.digest(con, done))
        finally:
            con.close()
    except Exception:                                            # noqa: BLE001 — 알림이 막혀도 화면은 그린다
        log.exception("agents: 알림 실패")
    print("화면:", "다시 그렸습니다" if regenerate() else "바뀐 것이 없습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
