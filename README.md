# CLAFACT-Ensemble

한국어 뉴스 기사 속 **수치 주장(Claim)**이 국가 공식 통계(KOSIS)로 **자동 사실검증
가능한지**를 5클래스로 분류하는 파이프라인. 규칙 기반 파서(L0~L5) → 앙상블(규칙 + 전통
ML + LLM) → KOSIS 실측 검증까지 전 과정을 실험하고 정직하게(잘 된 것과 안 된 것 모두)
기록한 프로젝트입니다.

## 무엇을 하는 프로젝트인가

뉴스 문장 하나("지난달 수출은 전년 동월 대비 6.6% 늘어난 613억 달러를 기록했다")를 보고
다음 5클래스 중 하나로 판정합니다.

| 클래스 | 의미 |
|---|---|
| `AUTO_VERIFIABLE` | 지표·시점·값·비교조건이 전부 명확해 통계DB 조회로 즉시 자동 대조 가능 |
| `CONDITIONAL` | 검증은 가능하나 근사값/단위환산/순위전체계열조회 등 추가 처리가 필요 |
| `HOLD_HUMAN` | 시점 불명, 복수 시점 혼재, 인용문 안의 수치 등으로 사람 확인이 필요 |
| `NOT_VERIFIABLE` | 전망·예측·목표치이거나 화자의 주관적 의견 인용이라 통계로 검증할 대상이 아님 |
| `OUT_OF_SCOPE` | 기업재무·정책집행금액·해외통계 등 애초에 국가 공식 통계 범위가 아님 |

이 분류를 **(1) 정규식/사전 기반 규칙, (2) TF-IDF+RandomForest, (3) LLM 구조화 출력**
세 가지 방법으로 각각 수행하고, 이를 4가지 방식(Hard/Soft Voting, Stacking,
Rule-Priority Cascade)으로 앙상블했을 때 실제로 성능이 개선되는지 검증합니다. 나아가
"자동검증 가능"으로 분류된 문장들이 **실제로 KOSIS API 조회까지 성공하는지**도 끝까지
실험했습니다.

## 폴더 구조

```
clafact-ensemble/
├── clafact_rules.py                 # L0~L5 규칙 기반 파이프라인 (5클래스 판정 엔진)
├── clafact_funnel_report.md         # 1차 리포트: 규칙팩 단독 적용 결과 (퍼널/도메인 분포)
├── clafact_ensemble_report.md       # 2차 리포트: 앙상블 실험 + KOSIS 실측 검증 결과
├── clafact_goldenset_sample.csv     # 평가용 골든셋 원본 602건 (정답 라벨 비어있는 원본)
├── news_data/                       # 원본 뉴스 데이터 (.gitignore 처리, 저작권으로 미포함)
└── ensemble/                        # 앙상블 실험 전체 (Phase 0~5)
    ├── env_utils.py                 # .env 로더 (API 키)
    ├── build_claims.py              # Phase 0 준비: 규칙을 원본 데이터에 재실행
    ├── label_goldenset.py           # Phase 0: LLM 초안 라벨링 (플래그 분해 → 결정론적 cascade)
    ├── build_review_sample.py       # Phase 0: 사람 검수용 층화 샘플 추출
    ├── finalize_labels.py           # Phase 0: 검수 결과 반영해 정답 확정
    ├── base_learners.py             # Phase 1: 규칙/ML/LLM 3개 base learner
    ├── llm_predict.py                # Phase 1: LLM 단발(naive) 예측 (비교 실험용)
    ├── llm_predict_flagged.py       # Phase 1: LLM 앙상블 멤버 (플래그 분해 방식, 채택)
    ├── combine.py                    # Phase 2: 앙상블 결합 4종
    ├── evaluate.py                   # Phase 3: 평가지표·혼동행렬·오류분석
    ├── kosis_client.py               # Phase 5: KOSIS Open API 래퍼
    ├── kosis_mapping.py              # Phase 5: 지표명 → KOSIS 통계표 매핑
    ├── kosis_verify.py               # Phase 5: Recall@10 + 실측값 대조
    ├── goldenset_final.csv           # 확정된 골든셋(602건, 정답_클래스_확정 포함)
    ├── predictions_ensemble.csv      # 7개 파이프라인(규칙/ML/LLM/앙상블4종) 예측 전체
    ├── review_sample_user_reviewed.csv  # 사람이 실제로 검수한 99건
    └── results/                      # 평가 산출물 (지표표, 혼동행렬 이미지, 오류분석, KOSIS 검증)
```

## 환경 설정

Python 3.11+, 필요 패키지: `pandas`, `numpy`, `scikit-learn`, `scipy`, `matplotlib`,
`openai`, `python-dotenv`, `requests`.

```bash
pip install pandas numpy scikit-learn scipy matplotlib openai python-dotenv requests
```

루트에 `.env` 파일을 만들고 아래 키를 채웁니다 (저장소에는 `.env`가 포함되어 있지 않음
— `.gitignore` 처리됨, 반드시 직접 발급받아 채워야 합니다).

```
OPENAI_API_KEY=sk-...          # https://platform.openai.com
KOSIS_API_KEY=...              # https://kosis.kr/openapi (회원가입 → 활용신청)
```

원본 뉴스 데이터(`news_data/[AI 기반 뉴스 사실검증 시스템] 프로젝트 데이터.csv`, 기사
2,705건)는 저작권 있는 기사 전문을 포함하고 있어 이 저장소에 포함하지 않았습니다. 컬럼
구성(`기사제목,작성일,URL,기사 본문 전체,검색 구분 레이블`)만 맞으면 같은 경로에 두고
`ensemble/build_claims.py`부터 재현할 수 있습니다.

## 실행 순서 (Phase 0 ~ 5)

```bash
# Phase 0: 규칙 재실행 + 골든셋 정답 라벨 확정
python ensemble/build_claims.py
python ensemble/label_goldenset.py          # LLM 초안 라벨링 (602건, gpt-4o-mini)
python ensemble/build_review_sample.py      # 사람 검수용 99건 층화 샘플 추출
# (사람이 review_sample.csv를 검수 → review_sample_user_reviewed.csv로 저장)
python ensemble/finalize_labels.py          # 검수 반영해 최종 정답 확정 (goldenset_final.csv)

# Phase 1~2: 3개 base learner 학습/예측 + 4가지 앙상블 결합
python ensemble/llm_predict_flagged.py      # LLM 앙상블 멤버 예측
python ensemble/base_learners.py            # 규칙 + ML(5-fold CV) + LLM 통합 (predictions_base.csv)
python ensemble/combine.py                  # Hard/Soft Voting, Stacking, Cascade (predictions_ensemble.csv)

# Phase 3: 평가
python ensemble/evaluate.py                 # 지표표/혼동행렬/부트스트랩CI/오류분석 -> results/

# Phase 5: KOSIS 실측 검증 (AUTO_VERIFIABLE 417건)
python ensemble/kosis_mapping.py            # 지표-통계표 매핑 커버리지 확인
python ensemble/kosis_verify.py             # Recall@10 + 실측값 대조 -> results/kosis_verification.csv
```

## 핵심 결과 요약

### 1) 규칙 단독 성능 (`clafact_funnel_report.md`)

기사 2,705건 → 문장 94,758건 → Claim 30,928건. 5클래스 분포: `OUT_OF_SCOPE` 24,200 /
`NOT_VERIFIABLE` 3,550 / `HOLD_HUMAN` 1,933 / `CONDITIONAL` 828 / `AUTO_VERIFIABLE` 417.

### 2) 앙상블 실험 (`clafact_ensemble_report.md` §1~4)

사람이 직접 검수한 99건 기준(신뢰 가능한 벤치마크):

| 파이프라인 | Accuracy | Macro-F1 |
|---|---:|---:|
| 규칙단독 | 55.6% | 0.440 |
| ML단독 (RandomForest) | 65.7% | 0.611 |
| **LLM단독** | **76.8%** | **0.755** |
| Hard Voting | 73.7% | 0.716 |
| Soft Voting | 75.8% | 0.744 |
| Rule-Priority Cascade | 57.6% | 0.592 |
| **Stacking** | **76.8%** | **0.755** |

**결론**: 앙상블(Stacking/Soft Voting)이 규칙 단독보다는 크게 낫지만, 최선의 단일 멤버인
LLM보다 더 나아지지는 않았다. 부트스트랩 신뢰구간이 크게 겹쳐 통계적으로도 유의한 차이가
없었고, 성능 개선의 실질적 원인은 "앙상블 결합 로직"이 아니라 "멤버 중 하나(LLM)의
절대적 우위"였다.

### 3) KOSIS 실측 검증 (`clafact_ensemble_report.md` §7)

규칙이 `AUTO_VERIFIABLE`로 분류한 417건을 실제 KOSIS(국가통계포털) API로 대조:

| 지표 | 값 |
|---|---:|
| 지표-통계표 매핑 성공률 | 348/417 (83.5%) |
| Recall@10 (검색 상위 10위 안에 정답 테이블 존재?) | 86/348 (24.7%) |
| 실측값 일치율 (상대오차 2% 이내) | 19/80 (23.8%) |

**결론**: "분류가 맞았다"와 "실제로 자동 조회·대조까지 성공한다"는 전혀 다른 문제다.
세 지표를 곱하면 417건 중 사람 개입 없이 끝까지 자동검증에 성공하는 비율은 **5% 안팎**으로
추정된다. 병목은 지표명 → 정확한 KOSIS 통계표 특정 단계였다.

## 방법론상 중요한 한계 (정직하게 기록)

- **골든셋 오염**: 602건 중 503건의 정답이 LLM 초안 그대로 채택됐다. 전체셋 기준 지표는
  참고용이며, 모든 핵심 결론은 사람이 직접 검수한 99건 부분집합 기준으로 냈다.
- **LLM-LLM 상관**: 정답 라벨링과 앙상블 멤버 예측이 같은 모델(`gpt-4o-mini`)과 유사한
  방법론(플래그 분해)을 쓴다 — 완전히 독립적인 신호는 아니다.
- **표본 크기**: 검증 99건 중 `NOT_VERIFIABLE`은 5건뿐이라 소수 클래스 지표의 신뢰구간이
  넓다.
- **KOSIS 매핑은 수동 확정**: 도메인 지식 기반으로 확정했고 100% 정확을 보장하지 않는다.
- 자세한 한계는 각 리포트의 "한계" 절을 참고.

## 라이선스 / 데이터 출처

- 코드: 별도 명시 없는 한 이 저장소 소유자에게 귀속.
- 원본 뉴스 데이터: 각 언론사 저작권. 이 저장소에는 포함하지 않음.
- KOSIS(국가통계포털) 수치: 통계청·한국은행·관세청 등 각 작성기관 공공데이터.
