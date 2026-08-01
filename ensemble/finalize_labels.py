"""
Phase 0 마무리: 사용자가 검수한 99건(review_sample_user_reviewed.csv)을 반영해
골든셋 602건의 최종 정답 라벨(goldenset_final.csv)을 확정한다.

- 검수 대상 99건: 사용자_동의여부="동의"면 LLM 초안(정답_클래스) 채택,
  "수정"이면 사용자_최종클래스로 교체.
  (주의: review_sample.csv의 B_규칙누락 그룹은 생성 스크립트 버그로 정답_클래스가
   화면에 공란으로 보였다. 사용자는 그 상태에서 sentence/근거만 보고 독립적으로
   최종 클래스를 판단했다 — 오히려 더 편향 없는 검수가 되었다. 최종 집계 시
   LLM 초안 값은 goldenset_llm_draft.csv에서 claim_id로 다시 조인해 가져온다.)
- 검수 대상이 아닌 나머지 503건: LLM 초안을 그대로 최종 라벨로 채택.
"""
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DRAFT = os.path.join(HERE, "goldenset_llm_draft.csv")
REVIEWED = os.path.join(HERE, "review_sample_user_reviewed.csv")
OUT = os.path.join(HERE, "goldenset_final.csv")

CLASSES = ["OUT_OF_SCOPE", "NOT_VERIFIABLE", "HOLD_HUMAN", "CONDITIONAL", "AUTO_VERIFIABLE"]


def main():
    draft = pd.read_csv(DRAFT)
    rev = pd.read_csv(REVIEWED)

    # review 파일의 정답_클래스는 그룹B 버그로 신뢰할 수 없으니 draft에서 재조인
    rev = rev.drop(columns=["정답_클래스"]).merge(
        draft[["claim_id", "정답_클래스"]], on="claim_id", how="left"
    )

    rev["최종_사용자클래스"] = rev.apply(
        lambda r: r["사용자_최종클래스"] if r["사용자_동의여부"] == "수정" else r["정답_클래스"],
        axis=1,
    )

    bad = rev[~rev["최종_사용자클래스"].isin(CLASSES)]
    if len(bad):
        print("경고: 알 수 없는 클래스 값 발견 —")
        print(bad[["claim_id", "사용자_동의여부", "사용자_최종클래스", "최종_사용자클래스"]])

    # ---- QA: LLM 초안 대비 사용자 검수 일치율 ----
    print("=== 검수 그룹별 LLM 초안 vs 사용자 최종판단 일치율 ===")
    for grp, g in rev.groupby("검수그룹"):
        agree = (g["정답_클래스"] == g["최종_사용자클래스"]).mean()
        print(f"  {grp}: {agree:.1%}  (n={len(g)})")
    overall = (rev["정답_클래스"] == rev["최종_사용자클래스"]).mean()
    print(f"  전체: {overall:.1%}  (n={len(rev)})")

    try:
        from sklearn.metrics import cohen_kappa_score
        kappa = cohen_kappa_score(rev["정답_클래스"], rev["최종_사용자클래스"], labels=CLASSES)
        print(f"  Cohen's Kappa (LLM 초안 vs 사용자): {kappa:.3f}")
    except ImportError:
        pass

    print("\n=== 사용자가 수정한 케이스 (LLM 초안 -> 최종) ===")
    changed = rev[rev["사용자_동의여부"] == "수정"]
    print(changed.groupby(["정답_클래스", "최종_사용자클래스"]).size().sort_values(ascending=False))

    # ---- 최종 골든 라벨 조립 ----
    final = draft.copy()
    override_map = dict(zip(rev["claim_id"], rev["최종_사용자클래스"]))
    source_map = {cid: ("사용자_동의" if a == "동의" else "사용자_수정")
                  for cid, a in zip(rev["claim_id"], rev["사용자_동의여부"])}

    final["정답_클래스_확정"] = final.apply(
        lambda r: override_map.get(r["claim_id"], r["정답_클래스"]), axis=1
    )
    final["라벨_출처"] = final["claim_id"].map(lambda c: source_map.get(c, "LLM_초안"))

    final.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\n저장: {OUT} ({len(final)}건)")
    print("\n라벨_출처 분포:")
    print(final["라벨_출처"].value_counts())
    print("\n확정 정답_클래스_확정 분포:")
    print(final["정답_클래스_확정"].value_counts())

    print("\n=== (참고) 규칙 decision vs 확정 정답_클래스_확정 일치율 (RULE_NOT_CAPTURED 제외) ===")
    sub = final[final["decision"] != "RULE_NOT_CAPTURED"]
    agree = (sub["decision"] == sub["정답_클래스_확정"]).mean()
    print(f"  {agree:.1%}  (n={len(sub)})")


if __name__ == "__main__":
    main()
