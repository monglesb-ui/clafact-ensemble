"""
Phase 5: 지표명 -> KOSIS 통계표 매핑.

claims_all.csv의 AUTO_VERIFIABLE 417건 중 상위 지표에 대해 KOSIS 통합검색
(kosis_client.search)으로 실제 후보를 조회한 뒤 도메인 지식으로 최종 (orgId, tblId)를
확정했다. itmId/objL1은 "ALL"로 요청한 뒤 코드에서 이름(C1_NM/ITM_NM) 매칭으로 필요한
행을 찾는 방식을 쓰므로 분류코드를 미리 알 필요는 없다 — 그 대신 총계/전국 행을 찾기
위한 total_filter, 값의 성격(수준/변화율)에 맞는 item_filter 키워드를 함께 정의한다.

각 항목의 note에 확정 근거(검색 결과 기반)를 남긴다. note에 "확인됨"이 없으면 코드
실행 중 실패 시 미매핑으로 강등될 수 있다는 뜻이다.
"""

INDICATOR_MAP = {
    # ---- 고용 (통계청/국가데이터처 경제활동인구조사, DT_1DA7001S 성별 경제활동인구총괄) ----
    # 이 표 하나에 경제활동인구/취업자/실업자/실업률/고용률/경제활동참가율이 모두
    # ITM_NM으로 들어있다 (검색으로 확인: "성별 경제활동인구 총괄").
    "취업자": {"org_id": "101", "tbl_id": "DT_1DA7001S", "prd_se": "M",
              "total_filter": ["계"], "rate_item": [], "level_item": ["취업자"],
              "note": "경제활동인구조사 총괄표(검색 확인됨)"},
    "고용률": {"org_id": "101", "tbl_id": "DT_1DA7001S", "prd_se": "M",
              "total_filter": ["계"], "rate_item": ["고용률"], "level_item": [],
              "note": "경제활동인구조사 총괄표(검색 확인됨)"},
    "실업률": {"org_id": "101", "tbl_id": "DT_1DA7001S", "prd_se": "M",
              "total_filter": ["계"], "rate_item": ["실업률"], "level_item": [],
              "note": "경제활동인구조사 총괄표(검색 확인됨)"},
    "경제활동인구": {"org_id": "101", "tbl_id": "DT_1DA7001S", "prd_se": "M",
                 "total_filter": ["계"], "rate_item": [], "level_item": ["경제활동인구"],
                 "note": "경제활동인구조사 총괄표(검색 확인됨)"},
    "실업자": {"org_id": "101", "tbl_id": "DT_1DA7001S", "prd_se": "M",
             "total_filter": ["계"], "rate_item": [], "level_item": ["실업자"],
             "note": "경제활동인구조사 총괄표(검색 확인됨)"},
    "자영업자": {"org_id": "101", "tbl_id": "DT_1DA7028S", "prd_se": "M",
               "total_filter": ["자영업자"], "rate_item": [], "level_item": ["취업자"],
               "note": "성/종사상지위별 취업자표에서 종사상지위='자영업자' 행(검색 확인됨, 항목 매칭 미검증)"},

    # ---- 인구동향 (통계청 인구동향조사, DT_1B8000F 인구동태건수 및 동태율 추이) ----
    "혼인": {"org_id": "101", "tbl_id": "DT_1B8000F", "prd_se": "M",
            "total_filter": ["전국"], "rate_item": [], "level_item": ["혼인"],
            "note": "인구동향조사 동태건수 추이표(검색 확인됨: 출생/사망/혼인/이혼 동일표)"},
    "이혼": {"org_id": "101", "tbl_id": "DT_1B8000F", "prd_se": "M",
            "total_filter": ["전국"], "rate_item": [], "level_item": ["이혼"],
            "note": "인구동향조사 동태건수 추이표(검색 확인됨)"},
    "출생아": {"org_id": "101", "tbl_id": "DT_1B8000F", "prd_se": "M",
             "total_filter": ["전국"], "rate_item": [], "level_item": ["출생아", "출생"],
             "note": "인구동향조사 동태건수 추이표(검색 확인됨)"},
    "사망자": {"org_id": "101", "tbl_id": "DT_1B8000F", "prd_se": "M",
             "total_filter": ["전국"], "rate_item": [], "level_item": ["사망자", "사망"],
             "note": "인구동향조사 동태건수 추이표(검색 확인됨)"},
    "다문화": {"org_id": None, "tbl_id": None, "note": "미매핑 — 별도 다문화 통계표 미확인"},
    "인구 감소": {"org_id": None, "tbl_id": None, "note": "미매핑 — '인구' 단독 키워드는 표가 너무 많아 특정 불가"},

    # ---- 물가 (통계청 소비자물가조사 / 한국은행 생산자물가조사) ----
    "소비자물가": {"org_id": "101", "tbl_id": "DT_1J22042", "prd_se": "M",
                "total_filter": ["총지수"], "rate_item": ["전년동월비", "전년비", "전월비"], "level_item": [],
                "note": "월별 소비자물가 등락률표(kosis_client.py 실제 호출로 확인됨)"},
    "소비자물가지수": {"alias_of": "소비자물가"},
    "생활물가": {"org_id": "101", "tbl_id": "DT_1J22042", "prd_se": "M",
              "total_filter": ["생활물가지수"], "rate_item": ["전년동월비", "전년비"], "level_item": [],
              "note": "소비자물가와 동일표 내 생활물가지수 계열(확인됨, kosis_client.py 테스트 출력 참고)"},
    "신선식품": {"org_id": "101", "tbl_id": "DT_1J22042", "prd_se": "M",
              "total_filter": ["신선식품지수"], "rate_item": ["전년동월비", "전년비"], "level_item": [],
              "note": "소비자물가와 동일표 내 신선식품지수 계열(확인됨)"},
    "생산자물가": {"org_id": "301", "tbl_id": "DT_404Y014", "prd_se": "M",
               "total_filter": ["총지수"], "rate_item": [], "level_item": [],
               "note": "한국은행 생산자물가지수(기본분류)(검색 확인됨, 등락률 항목 존재 여부 미검증)"},
    "외식 물가": {"org_id": None, "tbl_id": None, "note": "미매핑"},
    "수출 물가": {"org_id": None, "tbl_id": None, "note": "미매핑 — 한국은행 수출입물가조사 세부 tblId 미확인"},
    "수입 물가": {"org_id": None, "tbl_id": None, "note": "미매핑"},
    "물가 상승률": {"alias_of": "소비자물가"},

    # ---- 국민계정 (한국은행) ----
    "국내총생산": {"org_id": "301", "tbl_id": "DT_200Y101", "prd_se": "Y",
               "total_filter": [], "rate_item": ["국내총생산(실질성장률)"], "level_item": ["국내총생산(명목 원화표시)"],
               "note": "한국은행 국민계정 주요지표(연간지표) — 실제 호출로 C1_NM 전체 목록 확인 후 정확한 항목명으로 확정함"},
    "GDP": {"alias_of": "국내총생산"},
    "경제성장률": {"alias_of": "국내총생산"},
    "설비투자": {"org_id": None, "tbl_id": None, "note": "미매핑 — 국민계정 세부 항목 tblId 미확인"},

    # ---- 유통 ----
    "소매판매": {"org_id": "101", "tbl_id": "DT_1K41017", "prd_se": "M",
              "total_filter": ["계", "전체"], "rate_item": [], "level_item": [],
              "note": "음식점포함 소매판매액지수 표(검색 확인됨)"},

    # ---- 무역 (관세청 DT_134001_001 수출입총괄 — 실제 get_data 호출로 구조 확인됨) ----
    "수출액": {"org_id": "134", "tbl_id": "DT_134001_001", "prd_se": "M",
              "total_filter": ["데이터"], "rate_item": [], "level_item": ["수출금액"],
              "note": "관세청 수출입총괄표(실제 호출로 ITM_NM='수출금액' 확인됨, 단위 천불)"},
    "수출": {"alias_of": "수출액"},
    "수입액": {"org_id": "134", "tbl_id": "DT_134001_001", "prd_se": "M",
              "total_filter": ["데이터"], "rate_item": [], "level_item": ["수입금액"],
              "note": "관세청 수출입총괄표(실제 호출로 ITM_NM='수입금액' 확인됨, 단위 천불)"},
    "무역수지": {"org_id": "134", "tbl_id": "DT_134001_001", "prd_se": "M",
               "total_filter": ["데이터"], "rate_item": [], "level_item": ["무역수지"],
               "note": "관세청 수출입총괄표(실제 호출로 ITM_NM='무역수지' 확인됨, 단위 천불)"},

    # ---- 기타 미매핑 ----
    "관광객": {"org_id": None, "tbl_id": None, "note": "미매핑 — 검색결과가 농촌/해양 관광 등 무관 표 위주"},
    "기준금리": {"org_id": None, "tbl_id": None, "note": "미매핑 — OECD 집계표(DT_2OEEO032) 후보 있으나 발표시점 정합성 미검증"},
    "월세": {"org_id": None, "tbl_id": None, "note": "미매핑 — 가격지수 표만 검색되고 '거래비중' 통계는 미발견"},
    "임금": {"org_id": "118", "tbl_id": "DT_118N_MON051", "prd_se": "M",
            "total_filter": ["전산업", "전체"], "rate_item": [], "level_item": ["임금"],
            "note": "고용노동부 사업체노동력조사 산업/규모별 임금표(검색 확인됨, 총계 행 매칭 미검증)"},
    "축산": {"org_id": None, "tbl_id": None, "note": "미매핑 — 지표명이 너무 포괄적"},
}


def resolve(indicator: str, _seen=None):
    _seen = _seen or set()
    if indicator in _seen:
        return None
    m = INDICATOR_MAP.get(indicator)
    if m is None:
        return None
    if "alias_of" in m:
        return resolve(m["alias_of"], _seen | {indicator})
    if not m.get("tbl_id"):
        return None
    return m


if __name__ == "__main__":
    import pandas as pd
    import os
    HERE = os.path.dirname(os.path.abspath(__file__))
    df = pd.read_csv(os.path.join(HERE, "data", "claims_all.csv"))
    auto = df[df["decision"] == "AUTO_VERIFIABLE"]
    vc = auto["indicator"].value_counts()
    mapped_n = sum(n for ind, n in vc.items() if resolve(ind))
    print(f"매핑됨: {mapped_n}/{len(auto)}건 ({mapped_n/len(auto):.1%})")
    for ind, n in vc.head(30).items():
        r = resolve(ind)
        print(f"  {ind:10s} {n:3d}건  ->", "매핑됨" if r else "미매핑")
