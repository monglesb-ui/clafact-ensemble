"""
Phase 0 체크리스트: LLM 초안(goldenset_llm_draft.csv) 중 사용자가 검수할
100건 층화 샘플을 뽑는다. 무작위 균등추출이 아니라 '검증 가치가 큰 곳'에
의도적으로 가중치를 둔다:

  A) 규칙-LLM 불일치 40건 : 두 방법이 갈리는 지점이 실제로 누가 맞는지 가장
     중요하게 확인해야 할 곳. 상위 불일치 근거코드별로 고르게 뽑는다.
  B) RULE_NOT_CAPTURED(규칙이 아예 놓친 문장) 30건 : 규칙의 재현율 결손을
     LLM이 올바르게 짚었는지 확인.
  C) 규칙-LLM 일치 30건 : 일치가 '우연히 둘 다 틀림'이 아닌지 확인하는
     정밀도 대조군, 무작위 추출.
"""
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "goldenset_llm_draft.csv")
OUT = os.path.join(HERE, "review_sample.csv")

SEED = 42
COLS = ["claim_id", "article_id", "sentence", "decision", "정답_클래스",
        "정답_근거코드", "근거", "정답_시점", "정답_지표"]


def main():
    df = pd.read_csv(SRC)

    disagree = df[(df["decision"] != "RULE_NOT_CAPTURED") & (df["decision"] != df["정답_클래스"])]
    not_captured = df[df["decision"] == "RULE_NOT_CAPTURED"]
    agree = df[(df["decision"] != "RULE_NOT_CAPTURED") & (df["decision"] == df["정답_클래스"])]

    # A) 불일치 40건: 근거코드 그룹별로 비례추출 (그룹당 최소 1건)
    top_codes = disagree["정답_근거코드"].value_counts()
    a_parts = []
    remaining = 40
    for code, n in top_codes.items():
        take = max(1, round(40 * n / len(disagree)))
        take = min(take, n, remaining)
        if take <= 0:
            continue
        a_parts.append(disagree[disagree["정답_근거코드"] == code].sample(take, random_state=SEED))
        remaining -= take
        if remaining <= 0:
            break
    sample_a = pd.concat(a_parts).head(40) if a_parts else disagree.sample(min(40, len(disagree)), random_state=SEED)

    # B) RULE_NOT_CAPTURED 30건: LLM 판정(정답_클래스) 그룹별 비례추출
    # (주의: pandas groupby().apply()가 그룹키 컬럼 값을 NaN으로 날리는 문제가 있어
    #  groupby 대신 값별로 수동 반복한다)
    b_parts = []
    for cls, g in not_captured.groupby("정답_클래스"):
        take = max(1, round(30 * len(g) / len(not_captured)))
        take = min(take, len(g))
        b_parts.append(g.sample(take, random_state=SEED))
    sample_b = pd.concat(b_parts).head(30)

    # C) 일치 30건: 무작위
    sample_c = agree.sample(min(30, len(agree)), random_state=SEED)

    review = pd.concat([
        sample_a.assign(검수그룹="A_불일치"),
        sample_b.assign(검수그룹="B_규칙누락"),
        sample_c.assign(검수그룹="C_일치_대조"),
    ])[["검수그룹"] + COLS]

    review["사용자_동의여부"] = ""   # 동의 / 수정
    review["사용자_최종클래스"] = ""  # 수정 시에만 채움 (5클래스 중 하나)
    review["사용자_코멘트"] = ""

    review = review.sample(frac=1, random_state=SEED).reset_index(drop=True)  # 그룹 섞어서 제시
    review.to_csv(OUT, index=False, encoding="utf-8-sig")

    print(f"저장: {OUT} ({len(review)}건)")
    print(review["검수그룹"].value_counts())


if __name__ == "__main__":
    main()
