"""
Phase 1: 규칙 / 전통 ML / LLM 3개 base learner 예측을 하나로 통합한다.

- 규칙: goldenset_final.csv에 이미 있는 clafact_rules.py의 decision/rule_score를
  그대로 사용 (신규 코드 없음). RULE_NOT_CAPTURED는 '규칙이 아무 claim도 만들지
  않았다'는 뜻이므로 암묵적 OUT_OF_SCOPE, 신뢰도 0으로 매핑한다.
- ML: TF-IDF(char 2~4gram) + 규칙이 뽑아낸 구조적 슬롯(지표/단위/숫자역할/시점/조건
  '판정'이 아니라 '추출 결과')을 특성으로 사용. rule_score/decision은 특성에서 제외
  해 규칙과 독립적인 신호를 유지한다. Stratified 5-Fold cross_val_predict로 전
  행에 대해 out-of-fold 예측을 생성해 데이터 누수를 방지한다.
- LLM: llm_predict_flagged.py가 만든 predictions_llm_member.csv를 그대로 조인.
"""
import os
import sys

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import clafact_rules as cr  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ["OUT_OF_SCOPE", "NOT_VERIFIABLE", "HOLD_HUMAN", "CONDITIONAL", "AUTO_VERIFIABLE"]
DOMAINS = sorted(set(cr.INDICATOR_DICT.values()))


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    feats = pd.DataFrame(index=df.index)
    feats["sentence"] = df["sentence"].fillna("")
    feats["unit"] = df["unit"].fillna("NONE")
    feats["numeric_role"] = df["numeric_role"].fillna("NONE")
    feats["has_indicator"] = df["indicator"].notna().astype(int)
    feats["has_time"] = df["time_slot"].notna().astype(int)
    feats["n_conditions"] = df["conditions"].fillna("").apply(lambda s: len(s.split("|")) if s else 0)
    feats["sent_len"] = df["sentence"].fillna("").str.len()

    for d in DOMAINS:
        feats[f"dom_{d}"] = 0
    for i, s in df["sentence"].fillna("").items():
        for pat, k, v in cr.INDICATOR_RE:
            if pat.search(s):
                feats.loc[i, f"dom_{v}"] = 1
    return feats


def rule_predictions(df: pd.DataFrame) -> pd.DataFrame:
    pred = df["decision"].where(df["decision"] != "RULE_NOT_CAPTURED", "OUT_OF_SCOPE")
    conf = df["rule_score"].fillna(0.0)
    return pd.DataFrame({"claim_id": df["claim_id"], "rule_pred": pred, "rule_conf": conf})


def ml_predictions(df: pd.DataFrame, y: pd.Series):
    X = build_features(df)
    numeric_cols = ["has_indicator", "has_time", "n_conditions", "sent_len"] + [f"dom_{d}" for d in DOMAINS]

    pre = ColumnTransformer([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), max_features=3000), "sentence"),
        ("cat", OneHotEncoder(handle_unknown="ignore"), ["unit", "numeric_role"]),
        ("num", "passthrough", numeric_cols),
    ])

    models = {
        "logreg": Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=3000, class_weight="balanced"))]),
        "rf": Pipeline([("pre", pre), ("clf", RandomForestClassifier(
            n_estimators=400, class_weight="balanced", random_state=42, n_jobs=-1))]),
    }

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    best_name, best_f1, best_proba, best_classes = None, -1, None, None
    for name, pipe in models.items():
        proba = cross_val_predict(pipe, X, y, cv=skf, method="predict_proba", n_jobs=-1)
        classes_ = pipe.fit(X, y).named_steps["clf"].classes_  # 순서 확인용 (동일 pre/클래스 순서)
        pred = classes_[np.argmax(proba, axis=1)]
        f1 = f1_score(y, pred, average="macro")
        print(f"  [{name}] 5-fold macro-F1 = {f1:.3f}")
        if f1 > best_f1:
            best_name, best_f1, best_proba, best_classes = name, f1, proba, classes_

    print(f"  -> 채택 모델: {best_name} (macro-F1={best_f1:.3f})")
    pred = best_classes[np.argmax(best_proba, axis=1)]
    conf = best_proba.max(axis=1)
    out = pd.DataFrame({"claim_id": df["claim_id"], "ml_pred": pred, "ml_conf": conf, "ml_model": best_name})
    proba_df = pd.DataFrame(best_proba, columns=[f"ml_proba_{c}" for c in best_classes])
    return pd.concat([out.reset_index(drop=True), proba_df.reset_index(drop=True)], axis=1)


def main():
    df = pd.read_csv(os.path.join(HERE, "goldenset_final.csv"))
    y = df["정답_클래스_확정"]

    print("=== 규칙 예측 ===")
    rp = rule_predictions(df)
    print(rp["rule_pred"].value_counts())

    print("\n=== ML 학습 (5-fold CV) ===")
    mp = ml_predictions(df, y)

    print("\n=== LLM 예측 로드 ===")
    llm = pd.read_csv(os.path.join(HERE, "predictions_llm_member.csv"))

    merged = (
        df[["claim_id", "sentence", "decision", "정답_클래스_확정", "라벨_출처"]]
        .merge(rp, on="claim_id")
        .merge(mp, on="claim_id")
        .merge(llm[["claim_id", "llm_pred", "llm_conf"]], on="claim_id")
    )
    merged = merged.rename(columns={"정답_클래스_확정": "gt"})

    out_path = os.path.join(HERE, "predictions_base.csv")
    merged.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\n저장: {out_path} ({len(merged)}건)")

    print("\n=== 개별 base learner 정확도(참고, 전체 602건) ===")
    for col in ["rule_pred", "ml_pred", "llm_pred"]:
        acc = (merged["gt"] == merged[col]).mean()
        f1 = f1_score(merged["gt"], merged[col], average="macro", labels=CLASSES)
        print(f"  {col}: acc={acc:.1%}  macro-F1={f1:.3f}")


if __name__ == "__main__":
    main()
