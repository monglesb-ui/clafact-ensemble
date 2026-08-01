"""
Phase 3: 규칙/ML/LLM 3개 base learner + 4개 앙상블 결합 방식, 총 7개 파이프라인을
평가한다. 두 개 스코프로 나눠 보고한다.

  - "전체(602건, 참고)": 골든셋 전체. 단 503건의 정답이 LLM 초안 그대로이므로
    LLM 및 LLM을 많이 참조하는 파이프라인(stack/vote_soft)의 점수가 낙관적이다.
  - "검증(99건)": 사용자가 직접 확인/수정한 부분집합. 정답이 LLM으로부터 독립적으로
    확정됐으므로 이게 신뢰 가능한 벤치마크다. 모든 핵심 결론은 이 스코프를 기준으로
    내린다.
"""
import os

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score, cohen_kappa_score, confusion_matrix,
    f1_score, precision_score, recall_score,
)

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)

CLASSES = ["OUT_OF_SCOPE", "NOT_VERIFIABLE", "HOLD_HUMAN", "CONDITIONAL", "AUTO_VERIFIABLE"]
PIPELINES = ["rule_pred", "ml_pred", "llm_pred", "vote_hard", "vote_soft", "cascade", "stack"]
PIPE_LABEL = {
    "rule_pred": "규칙단독", "ml_pred": "ML단독", "llm_pred": "LLM단독",
    "vote_hard": "Hard Voting", "vote_soft": "Soft Voting",
    "cascade": "Rule-Priority Cascade", "stack": "Stacking",
}


def summary_table(df: pd.DataFrame, scope: str) -> pd.DataFrame:
    rows = []
    for col in PIPELINES:
        y_true, y_pred = df["gt"], df[col]
        rows.append({
            "scope": scope,
            "pipeline": PIPE_LABEL[col],
            "n": len(df),
            "accuracy": accuracy_score(y_true, y_pred),
            "macro_f1": f1_score(y_true, y_pred, average="macro", labels=CLASSES),
            "macro_precision": precision_score(y_true, y_pred, average="macro", labels=CLASSES, zero_division=0),
            "macro_recall": recall_score(y_true, y_pred, average="macro", labels=CLASSES, zero_division=0),
            "cohen_kappa": cohen_kappa_score(y_true, y_pred, labels=CLASSES),
            "auto_verifiable_precision": precision_score(
                y_true, y_pred, labels=["AUTO_VERIFIABLE"], average="macro", zero_division=0
            ),
            "auto_verifiable_recall": recall_score(
                y_true, y_pred, labels=["AUTO_VERIFIABLE"], average="macro", zero_division=0
            ),
        })
    return pd.DataFrame(rows)


def rule_not_captured_rescue(df: pd.DataFrame, scope: str) -> pd.DataFrame:
    """규칙이 아예 못 잡은(RULE_NOT_CAPTURED) 문장들에 대해, 각 파이프라인이
    실제 검증대상(AUTO/CONDITIONAL/HOLD)을 얼마나 되살리는지(재현 구제) vs
    진짜 범위밖(OUT_OF_SCOPE/NOT_VERIFIABLE)을 얼마나 정확히 유지하는지."""
    sub = df[df["decision"] == "RULE_NOT_CAPTURED"]
    real_claims = sub[sub["gt"].isin(["AUTO_VERIFIABLE", "CONDITIONAL", "HOLD_HUMAN"])]
    real_negatives = sub[sub["gt"].isin(["OUT_OF_SCOPE", "NOT_VERIFIABLE"])]
    rows = []
    for col in PIPELINES:
        rescue = (real_claims[col] != "OUT_OF_SCOPE") & (real_claims[col] != "NOT_VERIFIABLE") if len(real_claims) else pd.Series(dtype=bool)
        exact = real_claims[col] == real_claims["gt"] if len(real_claims) else pd.Series(dtype=bool)
        reject_ok = real_negatives[col].isin(["OUT_OF_SCOPE", "NOT_VERIFIABLE"]) if len(real_negatives) else pd.Series(dtype=bool)
        rows.append({
            "scope": scope,
            "pipeline": PIPE_LABEL[col],
            "n_real_claims": len(real_claims),
            "재현구제율(클래스인지)": rescue.mean() if len(real_claims) else np.nan,
            "재현구제율(정확일치)": exact.mean() if len(real_claims) else np.nan,
            "n_real_negatives": len(real_negatives),
            "정확기각률": reject_ok.mean() if len(real_negatives) else np.nan,
        })
    return pd.DataFrame(rows)


def bootstrap_ci(df: pd.DataFrame, cols, n_boot=2000, seed=42):
    rng = np.random.default_rng(seed)
    idx = df.index.to_numpy()
    stats = {c: [] for c in cols}
    for _ in range(n_boot):
        samp = rng.choice(idx, size=len(idx), replace=True)
        d = df.loc[samp]
        for c in cols:
            stats[c].append(f1_score(d["gt"], d[c], average="macro", labels=CLASSES))
    out = []
    for c in cols:
        arr = np.array(stats[c])
        out.append({
            "pipeline": PIPE_LABEL[c],
            "macro_f1_mean": arr.mean(),
            "ci_low": np.percentile(arr, 2.5),
            "ci_high": np.percentile(arr, 97.5),
        })
    return pd.DataFrame(out)


def plot_confusion(df: pd.DataFrame, cols, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "Malgun Gothic"  # Windows 한글 폰트
    plt.rcParams["axes.unicode_minus"] = False

    fig, axes = plt.subplots(1, len(cols), figsize=(5 * len(cols), 4.5))
    if len(cols) == 1:
        axes = [axes]
    short = [c.replace("_", "\n") for c in CLASSES]
    for ax, col in zip(axes, cols):
        cm = confusion_matrix(df["gt"], df[col], labels=CLASSES)
        im = ax.imshow(cm, cmap="Blues")
        ax.set_title(PIPE_LABEL[col], fontsize=11)
        ax.set_xticks(range(len(CLASSES)))
        ax.set_yticks(range(len(CLASSES)))
        ax.set_xticklabels(short, fontsize=7, rotation=45, ha="right")
        ax.set_yticklabels(short, fontsize=7)
        for i in range(len(CLASSES)):
            for j in range(len(CLASSES)):
                ax.text(j, i, cm[i, j], ha="center", va="center",
                        color="white" if cm[i, j] > cm.max() / 2 else "black", fontsize=8)
        ax.set_xlabel("예측", fontsize=9)
        ax.set_ylabel("정답", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def error_examples(df: pd.DataFrame, path):
    lines = ["# 오분류 사례 정성 분석 (검증 99건 기준)\n"]

    lines.append("## LLM단독은 맞았지만 앙상블(stack)이 틀린 경우\n")
    m = df[(df["llm_pred"] == df["gt"]) & (df["stack"] != df["gt"])]
    for _, r in m.head(5).iterrows():
        lines.append(f"- `{r['claim_id']}` gt={r['gt']} / stack={r['stack']} / rule={r['rule_pred']} / ml={r['ml_pred']}\n"
                      f"  > {r['sentence']}\n")

    lines.append("\n## LLM단독은 틀렸지만 앙상블(stack)이 맞춘 경우\n")
    m = df[(df["llm_pred"] != df["gt"]) & (df["stack"] == df["gt"])]
    for _, r in m.head(5).iterrows():
        lines.append(f"- `{r['claim_id']}` gt={r['gt']} / llm={r['llm_pred']} / rule={r['rule_pred']} / ml={r['ml_pred']}\n"
                      f"  > {r['sentence']}\n")

    lines.append("\n## 세 멤버 모두 틀린 경우 (근본적으로 어려운 케이스)\n")
    m = df[(df["rule_pred"] != df["gt"]) & (df["ml_pred"] != df["gt"]) & (df["llm_pred"] != df["gt"])]
    for _, r in m.head(5).iterrows():
        lines.append(f"- `{r['claim_id']}` gt={r['gt']} / rule={r['rule_pred']} / ml={r['ml_pred']} / llm={r['llm_pred']}\n"
                      f"  > {r['sentence']}\n")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    df = pd.read_csv(os.path.join(HERE, "predictions_ensemble.csv"))
    rev = pd.read_csv(os.path.join(HERE, "review_sample_user_reviewed.csv"))
    honest = df[df["claim_id"].isin(rev["claim_id"])].reset_index(drop=True)

    print(f"전체 {len(df)}건 / 검증 subset {len(honest)}건\n")

    full_tbl = summary_table(df, "전체(602,참고)")
    honest_tbl = summary_table(honest, "검증(99건)")
    metrics = pd.concat([full_tbl, honest_tbl], ignore_index=True)
    metrics.to_csv(os.path.join(RESULTS, "metrics_table.csv"), index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 160)
    print("=== 요약 지표 (검증 99건 기준, 신뢰 가능) ===")
    print(honest_tbl[["pipeline", "accuracy", "macro_f1", "cohen_kappa",
                       "auto_verifiable_precision", "auto_verifiable_recall"]].to_string(index=False))

    print("\n=== 요약 지표 (전체 602건, 참고용) ===")
    print(full_tbl[["pipeline", "accuracy", "macro_f1", "cohen_kappa"]].to_string(index=False))

    rescue_full = rule_not_captured_rescue(df, "전체(200건,참고)")
    rescue_honest = rule_not_captured_rescue(honest, "검증(29건)")
    rescue = pd.concat([rescue_full, rescue_honest], ignore_index=True)
    rescue.to_csv(os.path.join(RESULTS, "rule_not_captured_rescue.csv"), index=False, encoding="utf-8-sig")
    print("\n=== RULE_NOT_CAPTURED 구제 분석 (검증 29건) ===")
    print(rescue_honest.to_string(index=False))

    boot = bootstrap_ci(honest, ["rule_pred", "ml_pred", "llm_pred", "vote_soft", "stack"])
    boot.to_csv(os.path.join(RESULTS, "bootstrap_ci.csv"), index=False, encoding="utf-8-sig")
    print("\n=== 부트스트랩 95% CI (macro-F1, 검증 99건, n_boot=2000) ===")
    print(boot.to_string(index=False))

    plot_confusion(honest, ["rule_pred", "ml_pred", "llm_pred", "stack"],
                   os.path.join(RESULTS, "confusion_matrices.png"))
    print(f"\n혼동행렬 저장: {os.path.join(RESULTS, 'confusion_matrices.png')}")

    error_examples(honest, os.path.join(RESULTS, "error_analysis.md"))
    print(f"오류분석 저장: {os.path.join(RESULTS, 'error_analysis.md')}")


if __name__ == "__main__":
    main()
