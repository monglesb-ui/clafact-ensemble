"""
Phase 2: 3개 base learner(rule/ml/llm) 예측을 4가지 방식으로 결합한다.

입력: predictions_base.csv (rule_pred/rule_conf, ml_pred/ml_conf/ml_proba_*,
      llm_pred/llm_conf, gt)
출력: predictions_ensemble.csv (원본 + vote_hard/vote_soft/stack/cascade 4개 컬럼)

멤버 신뢰 가중치(soft voting용)는 사람이 직접 검수한 99건 부분집합에서 측정한
개별 macro-F1(규칙 0.440 / ML 0.611 / LLM 0.755, base_learners.py 참고 실행 결과)을
사용한다 — 전체 602건 기준 macro-F1은 LLM이 라벨 소스 자체라 낙관 편향이 있어
가중치 산정에는 부적절하기 때문이다.
"""
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.preprocessing import OneHotEncoder

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ["OUT_OF_SCOPE", "NOT_VERIFIABLE", "HOLD_HUMAN", "CONDITIONAL", "AUTO_VERIFIABLE"]

# 99건 사람검수 subset 기준 macro-F1 (base_learners.py 실행 로그) → soft voting 가중치
MEMBER_WEIGHT = {"rule": 0.440, "ml": 0.611, "llm": 0.755}
RULE_AUTO_THRESHOLD = 0.55  # clafact_rules.py의 자동통과 임계값과 동일


def scalar_conf_to_dist(pred: str, conf: float) -> dict:
    """단일 confidence 값만 있는 멤버(규칙/LLM)를 클래스별 분포로 근사 변환.
    예측 클래스에 conf를, 나머지 4클래스에 (1-conf)/4씩 분배."""
    conf = 0.5 if pd.isna(conf) else conf
    rest = (1 - conf) / (len(CLASSES) - 1)
    return {c: (conf if c == pred else rest) for c in CLASSES}


def hard_vote(row):
    votes = [row["rule_pred"], row["ml_pred"], row["llm_pred"]]
    counts = pd.Series(votes).value_counts()
    top = counts[counts == counts.max()].index.tolist()
    if len(top) == 1:
        return top[0]
    # 동점 시 우선순위: LLM(99건 subset 최고 성능) > ML > 규칙
    for pref in [row["llm_pred"], row["ml_pred"], row["rule_pred"]]:
        if pref in top:
            return pref
    return top[0]


def soft_vote(row):
    score = {c: 0.0 for c in CLASSES}
    rule_dist = scalar_conf_to_dist(row["rule_pred"], row["rule_conf"])
    llm_dist = scalar_conf_to_dist(row["llm_pred"], row["llm_conf"])
    for c in CLASSES:
        score[c] += MEMBER_WEIGHT["rule"] * rule_dist[c]
        score[c] += MEMBER_WEIGHT["ml"] * row.get(f"ml_proba_{c}", 0.0)
        score[c] += MEMBER_WEIGHT["llm"] * llm_dist[c]
    return max(score, key=score.get)


def cascade(row):
    """규칙이 고신뢰(rule_conf>=0.55)면 규칙 채택(LLM 호출 불필요) — 비용 절감형.
    저신뢰거나 규칙이 아예 못 잡은 경우(RULE_NOT_CAPTURED->OUT_OF_SCOPE, conf=0)만
    가장 성능이 좋은 LLM 예측으로 대체."""
    if row["rule_conf"] >= RULE_AUTO_THRESHOLD:
        return row["rule_pred"]
    return row["llm_pred"]


def stacking(df: pd.DataFrame) -> np.ndarray:
    ohe = OneHotEncoder(handle_unknown="ignore")
    cat = ohe.fit_transform(df[["rule_pred", "llm_pred"]]).toarray()
    proba_cols = [f"ml_proba_{c}" for c in CLASSES]
    X = np.hstack([
        cat,
        df[proba_cols].values,
        df[["rule_conf", "llm_conf"]].fillna(0.5).values,
    ])
    y = df["gt"].values

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    meta = LogisticRegression(max_iter=3000, class_weight="balanced")
    proba = cross_val_predict(meta, X, y, cv=skf, method="predict_proba", n_jobs=-1)
    classes_ = meta.fit(X, y).classes_
    return classes_[np.argmax(proba, axis=1)]


def main():
    df = pd.read_csv(os.path.join(HERE, "predictions_base.csv"))

    df["vote_hard"] = df.apply(hard_vote, axis=1)
    df["vote_soft"] = df.apply(soft_vote, axis=1)
    df["cascade"] = df.apply(cascade, axis=1)
    df["stack"] = stacking(df)

    out_path = os.path.join(HERE, "predictions_ensemble.csv")
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"저장: {out_path}")

    print("\n=== 전체 602건 기준 (참고, LLM 라벨 순환 주의) ===")
    for col in ["rule_pred", "ml_pred", "llm_pred", "vote_hard", "vote_soft", "cascade", "stack"]:
        acc = (df["gt"] == df[col]).mean()
        f1 = f1_score(df["gt"], df[col], average="macro", labels=CLASSES)
        print(f"  {col:10s}: acc={acc:.1%}  macro-F1={f1:.3f}")


if __name__ == "__main__":
    main()
