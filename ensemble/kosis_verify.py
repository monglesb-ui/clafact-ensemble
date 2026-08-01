"""
Phase 5 본실행: AUTO_VERIFIABLE 417건에 대해
  1) Recall@10 — 지표 키워드로 통합검색했을 때 확정된 정답 테이블이 상위 10위 안에 있는지
  2) 실측값 대조 — 매핑된 지표(348건)에 대해 실제 KOSIS 수치를 조회해 claim 값과 비교
를 수행하고 ensemble/results/kosis_verification.csv에 저장한다.
"""
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ensemble.env_utils  # noqa: E402
from ensemble.kosis_client import search, get_data, KosisError  # noqa: E402
from ensemble.kosis_mapping import INDICATOR_MAP, resolve  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
API_KEY = os.environ["KOSIS_API_KEY"]

UNIT_SCALE = {
    "천불": 1000, "천 달러": 1000, "백만원": 1_000_000, "천원": 1000,
    "십억원": 1_000_000_000, "억원": 100_000_000, "천명": 1000, "백만명": 1_000_000,
    "%": 1, "퍼센트": 1, "명": 1, "건": 1, "원": 1, "달러": 1, "지수": 1, "포인트": 1,
}


def unit_multiplier(unit_nm: str) -> float:
    if not unit_nm:
        return 1.0
    return UNIT_SCALE.get(unit_nm.strip(), 1.0)


def kosis_period(time_slot: str, prd_se: str):
    """claim의 time_slot(예: '2024', '2024-07', '2024-Q1')을 KOSIS prdDe 코드로 변환.
    변환 불가능하면 None (연간값을 월별표에서 특정 못하는 경우 등)."""
    if not isinstance(time_slot, str):
        return None
    if prd_se == "Y":
        m = re.match(r"(\d{4})", time_slot)
        return m.group(1) if m else None
    if prd_se == "M":
        m = re.match(r"(\d{4})-(\d{2})$", time_slot)
        return f"{m.group(1)}{m.group(2)}" if m else None
    if prd_se == "Q":
        m = re.match(r"(\d{4})-Q(\d)", time_slot)
        return f"{m.group(1)}{m.group(2)}" if m else None
    return None


UNSUPPORTED_ROLES = {"차이값_증감량", "차이값_퍼센트포인트"}


def find_row(rows, mapping, numeric_role, region):
    """ALL/ALL 조회 결과에서 claim에 맞는 행 하나를 찾는다.

    주의(실측 결과로 드러난 버그 수정):
    - 테이블마다 '항목 구분'이 ITM_NM에 들어있기도 하고(무역통계: 수출금액/수입금액),
      C1_NM에 들어있기도 하다(국민계정: "국내총생산(실질성장률)" 자체가 C1_NM) — 그래서
      두 필드를 모두 후보로 검사한다.
    - item_keywords가 있는데 매칭이 안 되면(=이 표가 그 개념 자체를 발행하지 않음,
      예: 무역통계표엔 변화율이 없음) 예전 코드는 name 조건만으로 완화해서 아무 행이나
      골라버렸다(예: 변화율 claim이 '수출건수'와 매칭돼 상대오차 100% 오탐 발생). 이제는
      완화하지 않고 매칭 실패로 처리한다.
    - exact match를 substring match보다 우선한다 — 예: "국내총생산(명목 원화표시)"이
      "1인당 국내총생산(명목 원화표시)"의 부분문자열이라 substring만으로는 혼동된다.
    """
    item_keywords = mapping["rate_item"] if numeric_role in ("변화율", "비율값", "변화율_또는_비율") else mapping["level_item"]
    name_filter = [region] if isinstance(region, str) and region else mapping["total_filter"]

    def fields(r):
        return [r.get("C1_NM") or "", r.get("C1_OBJ_NM") or "", r.get("ITM_NM") or ""]

    def name_ok(r):
        if not name_filter:
            return True
        return any(f in v for f in name_filter for v in fields(r))

    if not item_keywords:
        return None  # 이 표에는 해당 개념(변화율 등)이 아예 없음

    named = [r for r in rows if name_ok(r)]
    # item_keywords는 우선순위 순서(예: 전년동월비 > 전년비 > 전월비)이므로 키워드
    # 단위로 순차 탐색한다 (전체를 한꺼번에 exact->substring으로 훑으면, 실제 KOSIS
    # 값이 "전년동월비(%)"처럼 괄호가 붙어 substring만 되는 1순위 키워드보다, 정확히
    # "전월비"로 존재하는 후순위 키워드가 먼저 채택돼버리는 문제가 있었다).
    for kw in item_keywords:
        exact = [r for r in named if any(kw == v for v in fields(r))]
        if exact:
            return exact[0]
        sub = [r for r in named if any(kw in v for v in fields(r))]
        if sub:
            return sub[0]
    return None


def recall_at_10(indicator: str, mapping) -> str:
    try:
        results = search(API_KEY, indicator, result_count=10)
    except KosisError as e:
        return f"검색실패:{e}"
    hit = any(r.get("TBL_ID") == mapping["tbl_id"] for r in results)
    return "히트" if hit else "미히트"


def verify_claim(row):
    out = {
        "claim_id": row["claim_id"], "indicator": row["indicator"],
        "value": row["value"], "unit": row["unit"], "numeric_role": row["numeric_role"],
        "time_slot": row["time_slot"], "region": row["region"],
        "mapped": False, "recall10": None, "kosis_value": None, "kosis_unit": None,
        "match": None, "fail_reason": None, "sentence": row["sentence"],
    }
    mapping = resolve(row["indicator"])
    if mapping is None:
        out["fail_reason"] = "지표_미매핑"
        return out
    out["mapped"] = True
    out["recall10"] = recall_at_10(row["indicator"], mapping)

    if row["numeric_role"] in UNSUPPORTED_ROLES:
        out["fail_reason"] = "차이값_유형_미지원(KOSIS는 두 시점 차분을 직접 발행하지 않음)"
        return out

    prd_se = mapping["prd_se"]
    prd_de = kosis_period(row["time_slot"], prd_se)
    if prd_de is None:
        out["fail_reason"] = f"시점변환불가(time_slot={row['time_slot']}, prd_se={prd_se})"
        return out

    try:
        rows = get_data(API_KEY, mapping["org_id"], mapping["tbl_id"], itm_id="ALL", obj_l1="ALL",
                         prd_se=prd_se, start_prd_de=prd_de, end_prd_de=prd_de)
    except KosisError as e:
        out["fail_reason"] = f"API오류:{e}"
        return out

    if not rows:
        out["fail_reason"] = "해당시점_데이터없음"
        return out

    hit = find_row(rows, mapping, row["numeric_role"], row["region"])
    if hit is None:
        out["fail_reason"] = "행매칭실패(C1_NM/ITM_NM 불일치)"
        return out

    try:
        kosis_val = float(hit["DT"]) * unit_multiplier(hit.get("UNIT_NM"))
    except (TypeError, ValueError):
        out["fail_reason"] = "DT값_파싱실패"
        return out

    out["kosis_value"] = kosis_val
    out["kosis_unit"] = hit.get("UNIT_NM")
    out["kosis_itm_nm"] = hit.get("ITM_NM")
    out["kosis_c1_nm"] = hit.get("C1_NM")

    claim_val = row["value"]
    if claim_val is None or pd.isna(claim_val):
        out["fail_reason"] = "claim_값없음"
        return out

    denom = max(abs(kosis_val), abs(claim_val), 1e-9)
    rel_err = abs(kosis_val - claim_val) / denom
    out["rel_err"] = rel_err
    out["match"] = rel_err <= 0.02
    if not out["match"]:
        out["fail_reason"] = f"값불일치(상대오차 {rel_err:.1%})"
    return out


def main():
    df = pd.read_csv(os.path.join(HERE, "data", "claims_all.csv"))
    auto = df[df["decision"] == "AUTO_VERIFIABLE"].reset_index(drop=True)
    print(f"AUTO_VERIFIABLE {len(auto)}건 검증 시작")

    results = []
    for i, row in auto.iterrows():
        r = verify_claim(row)
        results.append(r)
        if (i + 1) % 25 == 0 or i == len(auto) - 1:
            print(f"  {i+1}/{len(auto)} 처리 완료")

    res_df = pd.DataFrame(results)
    out_path = os.path.join(HERE, "results", "kosis_verification.csv")
    res_df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\n저장: {out_path}")

    n = len(res_df)
    mapped = res_df["mapped"].sum()
    print(f"\n지표 매핑률: {mapped}/{n} ({mapped/n:.1%})")

    r10 = res_df[res_df["mapped"]]["recall10"]
    print(f"\nRecall@10 (매핑된 {len(r10)}건 기준): {(r10 == '히트').mean():.1%}")
    print(r10.value_counts())

    attempted = res_df[res_df["match"].notna()]
    print(f"\n실측값 대조 시도: {len(attempted)}건")
    if len(attempted):
        print(f"값 일치율(상대오차 2% 이내): {attempted['match'].mean():.1%}")

    print("\n실패유형 분포:")
    print(res_df["fail_reason"].value_counts())


if __name__ == "__main__":
    main()
