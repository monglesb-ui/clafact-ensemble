"""
Phase 0 준비: clafact_rules.py를 원본 뉴스 데이터에 실행해
sentences_df / claims_df를 재생성하고 ensemble/data/ 에 저장한다.
골든셋(clafact_goldenset_sample.csv)의 claim_id가 이 결과와 실제로
매칭되는지도 함께 검증한다.
"""
import os
import sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import clafact_rules as cr

NEWS_CSV = os.path.join(
    ROOT, "news_data", "[AI 기반 뉴스 사실검증 시스템] 프로젝트 데이터.csv"
)
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(OUT_DIR, exist_ok=True)


def main():
    print("규칙 버전:", cr.RULE_VERSION)
    df, sent_df, claims_df = cr.run(NEWS_CSV)
    print("기사", len(df), "문장", len(sent_df), "claim", len(claims_df))
    print(claims_df["decision"].value_counts())

    sent_df.to_csv(os.path.join(OUT_DIR, "sentences_all.csv"), index=False)
    claims_df.to_csv(os.path.join(OUT_DIR, "claims_all.csv"), index=False)

    gold = pd.read_csv(os.path.join(ROOT, "clafact_goldenset_sample.csv"))
    real_ids = set(claims_df["claim_id"])
    gold_ids = set(gold["claim_id"])
    matched = gold_ids & real_ids
    not_matched = gold_ids - real_ids
    print(f"\n골든셋 {len(gold_ids)}건 중 claims_all과 매칭: {len(matched)}건")
    print(f"매칭 안됨(=RULE_NOT_CAPTURED 등 규칙 미산출 claim_id로 추정): {len(not_matched)}건")
    print("매칭 안된 claim_id 중 decision 분포:")
    print(gold[gold["claim_id"].isin(not_matched)]["decision"].value_counts())


if __name__ == "__main__":
    main()
