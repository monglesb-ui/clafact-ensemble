"""
Phase 1: 앙상블 3번째 멤버 — LLM 단발(single-shot) 구조화 출력 분류기.

Phase 0(label_goldenset.py)과의 차이(중요, 순환논리 방지용):
  - Phase 0은 '정답 라벨'을 만들기 위해 원자적 플래그를 추출한 뒤 코드로 결정론적
    cascade를 적용했다. 골든셋 602건 중 503건은 이 결과가 사람 검수 없이 그대로
    '정답'이 됐다 — 즉 그 503건에 한해서는 "LLM 단독 성능"을 같은 방식으로 다시
    재는 것이 자기 자신과 비교하는 순환이 된다.
  - 그래서 앙상블 멤버로서의 LLM 예측은 (a) 별도의 fresh API 호출로, (b) 플래그
    분해 없이 '한 번에 최종 클래스 하나를 직접 고르는' 방식으로 만든다. 이는
    실무에서 흔히 쓰는 방식(단발 구조화 출력 분류)이라 대표성도 있고, 메커니즘이
    Phase 0과 달라 상관을 줄인다.
  - 평가 단계(evaluate.py)에서는 이 한계를 감안해 '사람이 직접 검수한 99건'
    부분집합 기준 성능을 LLM/앙상블의 신뢰 가능한 벤치마크로 별도 보고한다.
"""
import os
import sys
import json
import time
import concurrent.futures as cf

import pandas as pd
from openai import OpenAI

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ensemble.env_utils  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEWS_CSV = os.path.join(ROOT, "news_data", "[AI 기반 뉴스 사실검증 시스템] 프로젝트 데이터.csv")
MODEL = "gpt-4o-mini"

client = OpenAI()

SYSTEM_PROMPT = """당신은 한국어 뉴스 문장 속 '수치 주장'이 한국 국가 공식 통계(KOSIS/국가통계포털/
한국은행/통계청 등)로 자동 사실검증 가능한지 5클래스 중 하나로 즉시 판정하는 분류기입니다.

- AUTO_VERIFIABLE: 지표·시점·값·비교조건이 전부 명확해 바로 통계DB 조회로 대조 가능.
- CONDITIONAL: 검증 가능하나 근사값/범위값/단위환산/순위전체계열조회/4개 이상 숫자 혼재 등
  추가 처리가 필요.
- HOLD_HUMAN: 시점 불명, 복수 시점 혼재, 인용문 안의 값, 잠정치, 비현실적 값, 모호한 대상
  범위 등으로 사람 확인이 필요.
- NOT_VERIFIABLE: 전망/예측/목표/계획/공약이거나 화자의 주관적 의견 인용이라 통계 대조 대상이
  아님.
- OUT_OF_SCOPE: 기업재무, 정책집행금액, 해외(비한국) 통계, 비지표성 수치, 또는애초에 검증할
  수치 주장이 없음.

**핵심**: '비교 기준값을 DB에서 찾아 대조해야 확인된다'는 사실 자체는 감점 요인이 아닙니다.
'전년 대비/전년 동월 대비' 같은 표준 비교 문구는 오히려 명확성의 신호입니다. '늘었다/줄었다/
급증/급감' 같은 일반 증감 동사는 근사값이 아닙니다 — 근사값은 '약/여/가량/정도/안팎/남짓/
내외' 같은 명시적 어휘가 있을 때만 인정하세요.

기사 작성일이 주어지면 '지난달/작년' 같은 상대 시점을 절대 시점으로 환산해 판단에 활용하세요.
참고 슬롯(지표/단위/숫자역할/시점/조건 후보)은 규칙 파서의 결과로 틀리거나 비어 있을 수 있으니
참고만 하세요."""

JSON_SCHEMA = {
    "name": "llm_member_prediction",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "predicted_class": {
                "type": "string",
                "enum": ["OUT_OF_SCOPE", "NOT_VERIFIABLE", "HOLD_HUMAN", "CONDITIONAL", "AUTO_VERIFIABLE"],
            },
            "confidence": {"type": "number", "description": "0~1, 본인 판정에 대한 확신도"},
        },
        "required": ["predicted_class", "confidence"],
    },
}


def build_user_message(row, pub_date) -> str:
    return (
        f"기사 작성일: {pub_date if pub_date else '알 수 없음'}\n"
        f"문장: {row['sentence']}\n\n"
        f"[참고 슬롯 — 규칙 파서 추출, 정답 아님]\n"
        f"지표 후보: {row.get('indicator')}\n"
        f"단위: {row.get('unit')}\n"
        f"숫자역할: {row.get('numeric_role')}\n"
        f"시점 후보: {row.get('time_slot')}\n"
        f"조건 후보: {row.get('conditions')}\n"
    )


def predict_one(row, pub_date):
    msg = build_user_message(row, pub_date)
    for attempt in range(4):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                temperature=0,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": msg},
                ],
                response_format={"type": "json_schema", "json_schema": JSON_SCHEMA},
            )
            data = json.loads(resp.choices[0].message.content)
            return row["claim_id"], data["predicted_class"], data["confidence"], None
        except Exception as e:  # noqa: BLE001
            if attempt == 3:
                return row["claim_id"], None, None, str(e)
            time.sleep(2 ** attempt)


def predict_all(df: pd.DataFrame) -> pd.DataFrame:
    news = pd.read_csv(NEWS_CSV).dropna(subset=["기사 본문 전체"]).reset_index(drop=True)
    pub_map = news["작성일"].to_dict()

    rows = df.to_dict("records")
    out = {}
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            ex.submit(predict_one, r, pub_map.get(r["article_id"])): r["claim_id"]
            for r in rows
        }
        done = 0
        for fut in cf.as_completed(futs):
            cid, pred, conf, err = fut.result()
            out[cid] = {"llm_pred": pred, "llm_conf": conf, "llm_error": err}
            done += 1
            if done % 100 == 0 or done == len(rows):
                print(f"  LLM 예측 {done}/{len(rows)} 완료")

    res = df[["claim_id"]].copy()
    res["llm_pred"] = res["claim_id"].map(lambda c: out[c]["llm_pred"])
    res["llm_conf"] = res["claim_id"].map(lambda c: out[c]["llm_conf"])
    res["llm_error"] = res["claim_id"].map(lambda c: out[c]["llm_error"])
    return res


if __name__ == "__main__":
    HERE = os.path.dirname(os.path.abspath(__file__))
    df = pd.read_csv(os.path.join(HERE, "goldenset_final.csv"))
    res = predict_all(df)
    out_path = os.path.join(HERE, "predictions_llm.csv")
    res.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"저장: {out_path}")
    print(res["llm_pred"].value_counts(dropna=False))
    merged = df.merge(res, on="claim_id")
    agree = (merged["정답_클래스_확정"] == merged["llm_pred"]).mean()
    print(f"\nLLM 단발 예측 vs 확정 정답 전체 일치율(참고용, 일부 순환): {agree:.1%}")
