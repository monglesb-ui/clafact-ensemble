"""
Phase 1: 실제 앙상블 3번째 멤버 예측 (플래그 분해 방식, Phase 0와 동일 메커니즘이지만
'새로 호출한' 독립적인 예측). llm_predict.py(단발 직접판정)는 캘리브레이션이 불안정함이
확인돼(HOLD_HUMAN 과다, 전체 일치율 61.3%) 참고자료로만 남기고, 실제 앙상블 입력은
이 스크립트의 출력을 사용한다.

순환성에 대한 정직한 한계: 골든셋 602건 중 503건은 Phase 0의 LLM 초안이 검수 없이
그대로 '정답'이 됐다. 이 스크립트는 같은 방법론(플래그→cascade)을 쓰지만 완전히 새로
API를 호출하므로 캐시 재사용은 아니지만, temperature=0이라 같은 문장에 대해 Phase 0과
사실상 같은 결과가 나올 가능성이 높다 — 즉 그 503건에 대한 'LLM 멤버 정확도'는 여전히
낙관적으로 해석될 수 있다. 따라서 evaluate.py에서는 사용자가 직접 검수한 99건 부분집합
기준 성능을 LLM/앙상블의 신뢰 가능한 벤치마크로 별도 보고한다.
"""
import os
import sys
import concurrent.futures as cf

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ensemble.label_goldenset import label_one, NEWS_CSV  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# 근거코드 성격에 따른 대략적 확신도 (가중치 앙상블용 휴리스틱)
HIGH_CONF_CODES = {"ALL_SLOTS_PRESENT", "FORECAST_OR_QUOTED_OPINION"}


def confidence_from_codes(codes: list) -> float:
    if not codes:
        return 0.5
    if codes[0] in HIGH_CONF_CODES or codes[0].startswith("OUT_OF_SCOPE:"):
        return 0.9
    # HOLD_HUMAN/CONDITIONAL 유발 플래그가 많을수록 확신도 소폭 하락
    return max(0.5, 0.75 - 0.05 * (len(codes) - 1))


def main():
    df = pd.read_csv(os.path.join(HERE, "goldenset_final.csv"))
    news = pd.read_csv(NEWS_CSV).dropna(subset=["기사 본문 전체"]).reset_index(drop=True)
    pub_map = news["작성일"].to_dict()

    rows = df.to_dict("records")
    out = {}
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            ex.submit(label_one, r, pub_map.get(r["article_id"])): r["claim_id"]
            for r in rows
        }
        done = 0
        for fut in cf.as_completed(futs):
            cid, data, err = fut.result()
            if err:
                out[cid] = {"llm_pred": None, "llm_conf": None, "llm_codes": None, "llm_error": err}
            else:
                codes = data["정답_근거코드"].split("|") if data["정답_근거코드"] else []
                out[cid] = {
                    "llm_pred": data["정답_클래스"],
                    "llm_conf": confidence_from_codes(codes),
                    "llm_codes": data["정답_근거코드"],
                    "llm_error": None,
                }
            done += 1
            if done % 100 == 0 or done == len(rows):
                print(f"  LLM(flagged) 예측 {done}/{len(rows)} 완료")

    res = df[["claim_id"]].copy()
    for col in ["llm_pred", "llm_conf", "llm_codes", "llm_error"]:
        res[col] = res["claim_id"].map(lambda c: out[c][col])

    out_path = os.path.join(HERE, "predictions_llm_member.csv")
    res.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"저장: {out_path}")
    print(res["llm_pred"].value_counts(dropna=False))

    merged = df.merge(res, on="claim_id")
    agree = (merged["정답_클래스_확정"] == merged["llm_pred"]).mean()
    print(f"\nLLM(flagged) 예측 vs 확정 정답 전체 일치율(일부 순환 주의): {agree:.1%}")


if __name__ == "__main__":
    main()
