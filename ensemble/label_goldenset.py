"""
Phase 0: 골든셋(clafact_goldenset_sample.csv) 602건에 대해
OpenAI 구조화 출력으로 '정답' 초안을 생성한다.

설계 원칙(중요, v2로 개정):
  - 규칙(clafact_rules.py)의 최종 decision / reason_codes는 프롬프트에 넣지 않는다
    (그대로 베끼는 순환논리 방지). 대신 규칙이 뽑아낸 구조적 슬롯(indicator/unit/
    numeric_role/time_slot/conditions)만 '힌트'로 제공한다.
  - v1 시도에서 gpt-4o-mini가 "5클래스 중 하나를 한 번에 종합 판단"하는 태스크를
    맡았을 때, 체크리스트를 줘도 자체 모순된 근거로 대부분 CONDITIONAL로 과다
    분류하는 현상이 관찰됐다 (예: "0.03%의 증가는 근사값이 아니므로 조건부로
    판별됨"처럼 논리가 뒤집힘). 즉 여러 조건을 종합해 하나의 최종 등급을 산출하는
    복합 추론 안정성이 낮다.
  - 그래서 LLM에게는 원자적(atomic) 사실 판단만 시킨다: "이 문장에 근사값 어휘가
    있는가?", "시점을 특정할 수 있는가?" 같은 단순 예/아니오·분류 질문. 최종
    5클래스는 clafact_rules.py의 analyze_sentence()와 동일한 결정 순서(cascade)를
    본 스크립트의 derive_class()가 '결정론적으로' 적용해 계산한다.
    → LLM은 "규칙이 보는 것과 같은 텍스트 신호를 사람처럼 다시 읽어서 확인",
      결합 로직은 코드가 담당 → 재현 가능하고 규칙과 1:1 비교 가능한 골든라벨.
"""
import os
import sys
import json
import time
import concurrent.futures as cf

import pandas as pd
from openai import OpenAI

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ensemble.env_utils  # noqa: F401  (사이드이펙트: .env 로드)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD_CSV = os.path.join(ROOT, "clafact_goldenset_sample.csv")
NEWS_CSV = os.path.join(ROOT, "news_data", "[AI 기반 뉴스 사실검증 시스템] 프로젝트 데이터.csv")
OUT_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "goldenset_llm_draft.csv")
MODEL = "gpt-4o-mini"

client = OpenAI()

SYSTEM_PROMPT = """당신은 한국어 뉴스 문장 하나를 읽고, 그 문장 속 '수치 주장'에 대해
아래 항목들을 사실 그대로(예/아니오, 분류, 짧은 텍스트) 판단하는 주석자입니다.
최종 등급을 스스로 정하지 마세요 — 각 항목을 독립적으로, 있는 그대로 판단하는 것이
당신의 역할입니다. 각 항목의 정의는 다음과 같습니다.

[범위 판정]
- out_of_scope_reason: 이 수치 주장이 애초에 "한국 국가 공식 통계(KOSIS/국가통계포털/한국은행/
  통계청 등)로 조회 가능한 지표"가 아니라면 그 이유를 고르세요.
    "기업재무" = 특정 기업의 매출/영업이익/주가/시가총액 등 기업 실적·주식 관련 수치
    "정책집행금액" = 정부의 지원금/보조금/예산 편성액 등 정책 집행 관련 수치
    "해외공식통계" = 한국이 아닌 해외 국가·기관의 통계 수치
    "수치주장없음" = 문장에 아예 검증할 만한 수치 주장이 없음(단순 사실 서술, 목록, 인명 등)
    "비지표성수치" = 법조항 번호/주소/전화번호/시각/스포츠 스코어/순번 등 통계 지표가 아닌 숫자
    "없음" = 위에 해당하지 않고, 한국 국가 공식 통계로 조회 가능한 지표로 보임
- is_forecast_or_target: 전망/예측/추정/목표/계획/공약/전망치처럼 아직 실현되지 않은 미래
  또는 의도를 나타내는 수치인가 (실적 발표는 해당 안 됨)
- is_quoted_subjective: 따옴표(" ") 안에서 화자가 자신의 의견·전망·평가로 말한 수치인가
  (기자가 객관적으로 서술한 팩트는 해당 안 됨, 화자의 발언 인용만 해당)

[검증 난이도 신호 — 아래는 모두 "문장에 명시적으로 그 표현/상황이 있는지"를 묻는 것이지,
 수치의 진위 여부를 묻는 게 아닙니다]
- time_resolvable: 이 수치가 어느 시점(연도/월/분기)의 것인지 문장 자체 또는 '기사 작성일'을
  기준으로 상대시점("지난달","작년" 등)을 환산해서 특정할 수 있는가
- resolved_time: 특정 가능하면 절대 시점으로 표기 (예: 2024, 2024-07, 2025-Q1), 불가능하면 null
- multiple_times_present: 문장 안에 서로 다른 시점(연도/월)이 2개 이상 나와서 어느 값이 어느
  시점 것인지 헷갈릴 수 있는가
- value_inside_quote: 이 수치 값 자체가 따옴표 안 발언 속에 있는가
- provisional_or_revised: "잠정치/속보치/추계/확정치 아님/수정치/개편" 같은 표현이 있는가
- implausible_value: 값이 문맥상 비현실적으로 크거나 이상해 보이는가 (예: 명백한 오탈자로 보이는 값)
- target_scope_ambiguous: 대상이 '청년/서민/중산층/취약계층'처럼 명확한 기준 없이 모호하게
  지칭되는가 (반대로 "30대","제조업","서울" 처럼 구체적이면 아니오)
- approx_marker_present: 값 주변에 '약/여/가량/정도/안팎/남짓/내외/이상/이하/초과/미만' 같은
  근사·범위 어휘가 실제로 있는가 (단순 증감 동사인 '늘었다/줄었다/급증/급감'은 해당 안 됨)
- range_value_present: "10~20%"처럼 범위값 표현인가
- unit_conversion_needed: '천 명/백만 원/천 톤'처럼 표준 단위가 아니라 환산이 필요한가
- rank_or_record_claim: "역대 최대/최고/3위/사상 처음"처럼 순위·기록 주장이라 전체 통계 계열을
  조회해야 확인되는가
- comparison_base_explicit: '전년 대비/전년 동월 대비/전월 대비' 처럼 비교 기준이 문장에
  명시적으로 있는가 (이건 감점 요소가 아니라 오히려 명확성의 신호입니다)
- is_change_claim: 이 수치 주장이 증가/감소 같은 '변화'를 말하는 것인가 (단순 현재값이면 아니오)
- num_values_in_sentence: 이 문장 안에 등장하는 핵심 숫자(연도/단순 열거 제외, 실질적 수치
  주장)의 대략적 개수

[부가 정보]
- indicator_name: 이 수치가 속하는 지표명 (예: 소비자물가, 취업자, 수출액). 모르면 null.
- target_scope: 대상 범위 (지역/연령대/산업 등, 예: "서울", "20대", "제조업"). 없으면 null.
- claim_type: 증감|비율|비교|순위|단순수치 중 해당하는 것을 |로 연결.
- condition_summary: 조건을 표준코드로 요약 (예: YOY_SAME_MONTH, MOM, QOQ, CUMULATIVE,
  PER_CAPITA 등). 없으면 null.
- reasoning: 위 판단들을 사람이 검수할 때 참고할 1~2문장 요약.

'기사 작성일'은 실제 메타데이터이니 신뢰하세요. 참고 슬롯(지표/단위/숫자역할/시점/조건 후보)은
규칙 기반 파서가 뽑은 것으로 틀렸거나 비어 있을 수 있으니 참고만 하고 문장 원문을 우선하세요.
"""

JSON_SCHEMA = {
    "name": "claim_flags",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "out_of_scope_reason": {
                "type": "string",
                "enum": ["없음", "기업재무", "정책집행금액", "해외공식통계", "수치주장없음", "비지표성수치"],
            },
            "is_forecast_or_target": {"type": "boolean"},
            "is_quoted_subjective": {"type": "boolean"},
            "time_resolvable": {"type": "boolean"},
            "resolved_time": {"type": ["string", "null"]},
            "multiple_times_present": {"type": "boolean"},
            "value_inside_quote": {"type": "boolean"},
            "provisional_or_revised": {"type": "boolean"},
            "implausible_value": {"type": "boolean"},
            "target_scope_ambiguous": {"type": "boolean"},
            "approx_marker_present": {"type": "boolean"},
            "range_value_present": {"type": "boolean"},
            "unit_conversion_needed": {"type": "boolean"},
            "rank_or_record_claim": {"type": "boolean"},
            "comparison_base_explicit": {"type": "boolean"},
            "is_change_claim": {"type": "boolean"},
            "num_values_in_sentence": {"type": "integer"},
            "indicator_name": {"type": ["string", "null"]},
            "target_scope": {"type": ["string", "null"]},
            "claim_type": {"type": ["string", "null"]},
            "condition_summary": {"type": ["string", "null"]},
            "reasoning": {"type": "string"},
        },
        "required": [
            "out_of_scope_reason", "is_forecast_or_target", "is_quoted_subjective",
            "time_resolvable", "resolved_time", "multiple_times_present",
            "value_inside_quote", "provisional_or_revised", "implausible_value",
            "target_scope_ambiguous", "approx_marker_present", "range_value_present",
            "unit_conversion_needed", "rank_or_record_claim", "comparison_base_explicit",
            "is_change_claim", "num_values_in_sentence", "indicator_name",
            "target_scope", "claim_type", "condition_summary", "reasoning",
        ],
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


def derive_class(f: dict):
    """clafact_rules.analyze_sentence()와 동일한 우선순위 cascade를 LLM 플래그에 적용.
    반환: (정답_클래스, 근거코드_리스트)
    """
    codes = []

    if f["is_quoted_subjective"] or f["is_forecast_or_target"]:
        codes.append("FORECAST_OR_QUOTED_OPINION")
        return "NOT_VERIFIABLE", codes

    reason = f["out_of_scope_reason"]
    if reason != "없음":
        codes.append(f"OUT_OF_SCOPE:{reason}")
        return "OUT_OF_SCOPE", codes

    hold = []
    if not f["time_resolvable"]:
        hold.append("TIME_NOT_EXPLICIT")
    if f["multiple_times_present"]:
        hold.append("MULTI_TIME_REFERENCE")
    if f["value_inside_quote"]:
        hold.append("INSIDE_QUOTE")
    if f["provisional_or_revised"]:
        hold.append("PROVISIONAL_OR_REVISED")
    if f["implausible_value"]:
        hold.append("IMPLAUSIBLE_VALUE")
    if f["target_scope_ambiguous"]:
        hold.append("TARGET_SCOPE_AMBIGUOUS")

    cond = []
    if f["approx_marker_present"]:
        cond.append("APPROXIMATE_VALUE")
    if f["range_value_present"]:
        cond.append("RANGE_VALUE")
    if f["unit_conversion_needed"]:
        cond.append("UNIT_CONVERSION_NEEDED")
    if f["rank_or_record_claim"]:
        cond.append("RANK_FULL_SERIES_NEEDED")
    if f["num_values_in_sentence"] >= 4:
        cond.append("MULTI_NUMBER_SENTENCE")
    if f["is_change_claim"] and not f["comparison_base_explicit"]:
        cond.append("COMPARISON_BASE_IMPLICIT")

    if hold:
        codes += hold
        return "HOLD_HUMAN", codes
    if cond:
        codes += cond
        return "CONDITIONAL", codes
    codes.append("ALL_SLOTS_PRESENT")
    return "AUTO_VERIFIABLE", codes


VERIFIABILITY_MAP = {
    "AUTO_VERIFIABLE": "가능",
    "CONDITIONAL": "조건부",
    "HOLD_HUMAN": "불가",
    "NOT_VERIFIABLE": "불가",
    "OUT_OF_SCOPE": "불가",
}


def label_one(row, pub_date):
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
            flags = json.loads(resp.choices[0].message.content)
            cls, codes = derive_class(flags)
            out = {
                "정답_검증가능성": VERIFIABILITY_MAP[cls],
                "정답_주장유형": flags.get("claim_type"),
                "정답_지표": flags.get("indicator_name"),
                "정답_시점": flags.get("resolved_time"),
                "정답_대상": flags.get("target_scope"),
                "정답_조건": flags.get("condition_summary"),
                "정답_클래스": cls,
                "근거": flags.get("reasoning"),
                "정답_근거코드": "|".join(codes),
                "_flags_json": json.dumps(flags, ensure_ascii=False),
            }
            return row["claim_id"], out, None
        except Exception as e:  # noqa: BLE001
            if attempt == 3:
                return row["claim_id"], None, str(e)
            time.sleep(2 ** attempt)


def main():
    df = pd.read_csv(GOLD_CSV)
    print(f"골든셋 {len(df)}건 로드, 모델={MODEL}")

    news = pd.read_csv(NEWS_CSV).dropna(subset=["기사 본문 전체"]).reset_index(drop=True)
    pub_map = news["작성일"].to_dict()  # article_id(=행 인덱스) -> 작성일

    results = {}
    errors = {}
    rows = df.to_dict("records")

    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            ex.submit(label_one, r, pub_map.get(r["article_id"])): r["claim_id"]
            for r in rows
        }
        done = 0
        for fut in cf.as_completed(futs):
            cid, data, err = fut.result()
            done += 1
            if err:
                errors[cid] = err
            else:
                results[cid] = data
            if done % 50 == 0 or done == len(rows):
                print(f"  {done}/{len(rows)} 완료 (오류 {len(errors)}건)")

    out_cols = ["정답_검증가능성", "정답_주장유형", "정답_지표", "정답_시점",
                "정답_대상", "정답_조건", "정답_클래스", "근거", "정답_근거코드", "_flags_json"]
    for col in out_cols:
        df[col] = df["claim_id"].map(lambda c: results.get(c, {}).get(col))
    df["라벨_오류"] = df["claim_id"].map(lambda c: errors.get(c))

    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"\n저장: {OUT_CSV}")
    print(f"성공 {len(results)}건 / 오류 {len(errors)}건")
    print("\n정답_클래스 분포:")
    print(df["정답_클래스"].value_counts(dropna=False))
    print("\n(참고) 규칙 decision 분포:")
    print(df["decision"].value_counts(dropna=False))
    print("\n규칙 decision vs LLM 정답_클래스 일치율(RULE_NOT_CAPTURED 제외):")
    sub = df[df["decision"] != "RULE_NOT_CAPTURED"]
    agree = (sub["decision"] == sub["정답_클래스"]).mean()
    print(f"  {agree:.1%}  (n={len(sub)})")


if __name__ == "__main__":
    main()
