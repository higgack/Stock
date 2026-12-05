"""CRISPR-based Diagnostics — L4 under Pharmaceuticals & Biotechnology.

분기 GICS 점검(2026-12-05)이 식별하고 사용자가 대시보드에서 채택한 후보
(사용자 2026-12-05 '채택되면 반영'). slug 는 점검이 제안한 그대로 둔다 —
GICS 후보 페이지가 레지스트리에 이 slug 가 있으면 '반영됨' 으로 본다.

⚠️ 점검이 든 대표 종목(CRSP·BEAM·NTLA·CRBU·EDIT)은 CRISPR **치료제**
기업이라 진단 lens 에 그대로 넣지 않았다(같은 기술명, 다른 사업 — #34).
CRISPR 진단 전문 기업은 대부분 비상장이므로, 상장 노출은 ① 진단 전문 기업을
인수한 상장사 ② 분자진단 플랫폼·채널을 가진 기존 진단 대기업 ③ 시약·원료
공급망으로 잡는다.

ToC 관점:
 1) Cas12/Cas13 검출 화학 + 특허 — Mammoth(DETECTR)·Sherlock(SHERLOCK)
    계열. CVC(UC 버클리) vs Broad 특허 분쟁이 라이선스 비용을 좌우.
 2) 현장진단(POC) 기기·카트리지 — 규제 승인(FDA EUA/510(k)·De Novo)이 병목.
 3) 분자진단 incumbent 의 채널 — PCR 장비 설치 기반이 대체·보완 경쟁 상대.
 4) 효소·가이드 RNA·올리고 원료 공급 — 소수 공급사 집중.
"""

from __future__ import annotations

THEME = {
    "domain": "CRISPR-based Diagnostics (Pharmaceuticals & Biotechnology)",
    "layer": "L4_SUBINDUSTRY",
    "aliases": [
        "crispr_diagnostics",
        "crispr_dx",
        "crispr진단",
        "크리스퍼진단",
    ],
    "horizon": "12-36 months",
    "binding_layer_taxonomy": [
        "Cas12/Cas13 검출 화학 + 특허 라이선스 (Mammoth Biosciences 비상장 · Sherlock Biosciences — OraSure OSUR 인수)",
        "현장진단(POC) 기기·카트리지 + 규제 승인 (FDA EUA·510(k)·De Novo · EU IVDR)",
        "분자진단 incumbent 채널·설치 기반 (Danaher DHR(Cepheid) · Roche ROG.SW · Abbott ABT · QIAGEN QGEN)",
        "효소·가이드 RNA·올리고 원료 공급 (Thermo Fisher TMO · Danaher DHR(IDT) · Bio-Techne TECH)",
        "아시아 분자진단 (씨젠 096530.KQ · SD바이오센서 137310.KS · Sysmex 6869.T)",
    ],
    "catalyst_types": [
        "FDA EUA·510(k)·De Novo 승인 (CRISPR 기반 검사 첫 상용 라벨)",
        "CVC vs Broad CRISPR 특허 분쟁 판결 → 진단 라이선스 비용",
        "감염병 유행·신속진단 조달 (CDC·BARDA·NIH RADx 류 계약)",
        "분자진단 대기업의 CRISPR 진단 기업 인수·라이선스 계약",
        "POC 분자진단 수가·보험 급여 (CMS 코드) 결정",
        "EU IVDR 전환 일정 (기존 체외진단 재인증 병목)",
    ],
    "regional_concentration": {
        "CRISPR 진단 전문": "비상장 (Mammoth Biosciences · Sherlock Biosciences — OraSure Technologies OSUR 인수), US (OraSure OSUR)",
        "분자진단 incumbent": "US (Danaher DHR — Cepheid · Abbott ABT · Becton Dickinson BDX · Bio-Rad BIO), CH (Roche ROG.SW), NL/DE (QIAGEN QGEN)",
        "원료·시약 공급": "US (Thermo Fisher TMO · Danaher DHR — IDT · Bio-Techne TECH)",
        "아시아": "KR (씨젠 096530.KQ · SD바이오센서 137310.KS), JP (Sysmex 6869.T)",
    },
}
