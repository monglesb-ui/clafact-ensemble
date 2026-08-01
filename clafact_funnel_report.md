# CLAFACT 규칙팩 적용 결과 리포트

- 규칙 버전: `CLAFACT_RULE_V0.2.0`
- 입력: `_AI_기반_뉴스_사실검증_시스템__프로젝트_데이터.csv` (기사 2,705건, 2025-01-01 ~ 2025-12-25)
- 산출: Claim 30,928건 / 문장 94,758건

## 1. 처리 퍼널

| 단계 | 게이트 | 잔존 | 비율(문장 기준) |
|---|---|---:|---:|
| L0 | 본문 경계 추정 + 스크랩 날짜 마스킹 | 문장 94,758 | 100.0% |
| L0 | 티저·타임스탬프·광고 잔여 제거 | 74,790 | 78.9% |
| L1 | 숫자 포함 문장 | 37,985 | 40.1% |
| L2 | 숫자+단위 결합 → Claim 생성 | 30,928 claims | — |
| L3~L5 | 조건 정규화·도메인·하드제외 후 분류 | 아래 표 | — |

## 2. 5클래스 분류 결과

| 클래스 | 건수 |
|---|---:|
| OUT_OF_SCOPE | 24,200 |
| NOT_VERIFIABLE | 3,550 |
| HOLD_HUMAN | 1,933 |
| CONDITIONAL | 828 |
| AUTO_VERIFIABLE | 417 |

- 자동검증 가능(`AUTO_VERIFIABLE`) Claim은 **417건, 142개 기사**에 분포한다.
- 검증 파이프라인이 실제로 KOSIS 조회까지 시도할 대상은 `AUTO_VERIFIABLE` + `CONDITIONAL` = **1,245건**이다.
- 인간 검토 큐(`HOLD_HUMAN`)는 1,933건으로, 자동처리 대상 대비 1.6배이다.
  초기 운영에서는 이 비율을 1.0 이하로 낮추는 것이 목표가 된다.

### 라벨(검색 구분 레이블)별 분포

| search_label   |   AUTO_VERIFIABLE |   CONDITIONAL |   HOLD_HUMAN |   NOT_VERIFIABLE |   OUT_OF_SCOPE |
|:---------------|------------------:|--------------:|-------------:|-----------------:|---------------:|
| False          |                 7 |            21 |           35 |              195 |            838 |
| True           |               410 |           807 |         1898 |             3355 |          23362 |

## 3. AUTO_VERIFIABLE 구성

### 지표 도메인
| 도메인 | 건수 |
|---|---:|
| 무역 | 146 |
| 고용 | 99 |
| 인구 | 77 |
| 물가 | 31 |
| 국민계정 | 26 |
| 주택 | 14 |
| 산업 | 8 |
| 관광 | 7 |
| 가계금융 | 5 |
| 재정 | 4 |

### 상위 지표
| 지표 | 건수 |
|---|---:|
| 수출액 | 63 |
| 수출 | 60 |
| 취업자 | 43 |
| 혼인 | 29 |
| 임금 | 15 |
| 소비자물가 | 14 |
| 출생아 | 13 |
| 자영업자 | 13 |
| 고용률 | 11 |
| 국내총생산 | 10 |
| 수입액 | 9 |
| 사망자 | 9 |

### 인용 기관
| 기관 | 건수 |
|---|---:|
| (미기재) | 329 |
| 통계청 | 34 |
| 관세청 | 15 |
| 국가데이터처 | 15 |
| 한국은행 | 8 |
| 국토교통부 | 5 |
| 산업통상자원부 | 4 |
| 한은 | 3 |

### 숫자 역할 분포 (검증 대상 3클래스)
| 역할 | 건수 |
|---|---:|
| 현재값 | 1,251 |
| 변화율 | 743 |
| 변화율_또는_비율 | 399 |
| 비율값 | 302 |
| 차이값_증감량 | 266 |
| 차이값_퍼센트포인트 | 154 |
| 기준값 | 62 |
| 지수값 | 1 |

## 4. 이유 코드 상위 18

| reason_code | 건수 |
|---|---:|
| NO_KOSIS_INDICATOR | 19,855 |
| CORP_FINANCE | 6,038 |
| CORP_FINANCE_SUBJECT | 5,227 |
| KOSIS_DOMAIN | 3,846 |
| FORECAST_OR_TARGET | 3,362 |
| COMPARISON_BASE_IMPLICIT | 1,137 |
| TIME_NOT_EXPLICIT | 995 |
| APPROXIMATE_VALUE | 975 |
| POLICY_ADMIN_FIGURE | 912 |
| MULTI_NUMBER_SENTENCE | 556 |
| FOREIGN_SUBJECT | 527 |
| MULTI_TIME_REFERENCE | 452 |
| ALL_SLOTS_PRESENT | 441 |
| NON_KOSIS_OFFICIAL | 424 |
| PCT_ROLE_UNRESOLVED | 399 |
| RANK_FULL_SERIES_NEEDED | 371 |
| SENT_BOUNDARY_SUSPECT | 362 |
| IMPLAUSIBLE_AMOUNT | 144 |

## 5. 클래스별 샘플

### AUTO_VERIFIABLE
- `1.6PCT` · 변화율 · 무역수지 · 2024 · `KOSIS_DOMAIN|ALL_SLOTS_PRESENT`  
  2024년에는 에너지 수입이 감소하면서 전체 수입이 전년 대비 1.6% 감소한 덕에 무역수지가 개선됐다.
- `5PCT` · 변화율 · 수출액 · 2025-02 · `KOSIS_DOMAIN|ALL_SLOTS_PRESENT`  
  1~10일 수출 12.4% 증가, 일평균 수출액은 5% 늘어 이달 초순(1~10일) 수출이 전년 동기 대비 12.4% 늘어난 것으로 파악됐다.
- `44.6PCT` · 변화율 · 수출 · 2024 · `KOSIS_DOMAIN|ALL_SLOTS_PRESENT`  
  하이브리드차 수출은 전년 대비 44.6% 증가한 39만7200대로 전체 친환경차 수출의 56.1%를 차지했다.
- `3.9PCT` · 변화율 · 수출 · 2025-06 · `KOSIS_DOMAIN|ALL_SLOTS_PRESENT`  
  대미 수출도 3.9% 늘어 이달 1~10일 수출이 전년 동월 대비 5.4% 늘었다.
- `7.7PCT` · 변화율 · 수출 · 2022-01 · `KOSIS_DOMAIN|ALL_SLOTS_PRESENT`  
  일평균 수출은 전년 동월 대비 7.7% 증가한 25억 달러로, 2022년(25억 달러)에 이어 역대 1월 중 둘째로 높은 수준을 기록했다.
- `12만4000PERSON` · 차이값_증감량 · 취업자 · 2024-07 · `KOSIS_DOMAIN|ALL_SLOTS_PRESENT`  
  하지만 20대 고용이 많은 제조업 분야 취업자는 12만4000명 줄어 작년 7월부터 10개월 연속 감소세를 이어갔다.

### CONDITIONAL
- `10CASE` · 현재값 · 월세 · 2025-Q1 · `KOSIS_DOMAIN|MULTI_NUMBER_SENTENCE`  
  서울 연립·다세대 임대차 10건 중 6건이 '월세' 지난 1분기 서울 연립·다세대주택 임대차 거래 10건 중 6건이 월세 거래인 것으로 나타났다.
- `14.7PCT` · 변화율 · 임금 · 2025 · `KOSIS_DOMAIN|RANK_FULL_SERIES_NEEDED`  
  이는 올해 최저임금(1만30원)보다 14.7% 인상된 수치다.
- `10PERSON` · 현재값 · 일자리 · 2024 · `KOSIS_DOMAIN|RANK_FULL_SERIES_NEEDED|MULTI_NUMBER_SENTENCE`  
  작년 박사 딴 10명 중 3명은 '백수', 역대 최고 작년 박사 학위 취득자 10명 중 3명은 일자리를 구하지 못한 것으로 나타났다.
- `2.5PCT` · 변화율 · 기준금리 · 2024-10 · `KOSIS_DOMAIN|COMPARISON_BASE_IMPLICIT`  
  한국은행은 지난해 10월부터 금리 인하를 단행, 기존 연 3.5%였던 기준금리를 현재 연 2.5% 수준까지 내렸다.
- `67만9367PERSON` · 현재값 · 경제활동인구 · 2024-09 · `KOSIS_DOMAIN|APPROXIMATE_VALUE|COMPARISON_BASE_IMPLICIT`  
  3일 국가데이터처의 경제활동인구조사 마이크로데이터를 분석한 결과에 따르면, 지난 9월 기준 국내 부업자 수는 67만9367명으로 지난해 9월(65만5475명)보다 2만4000명가량 늘었다.
- `2PCT` · 변화율 · 수출 · 2025-Q1 · `KOSIS_DOMAIN|APPROXIMATE_VALUE|COMPARISON_BASE_IMPLICIT`  
  다만 트럼프 2기 행정부 출범 이후 무역 불확실성 여파로 한국의 1분기 대미 수출은 2% 줄었다.

### HOLD_HUMAN
- `62조5000억KRW` · 차이값_증감량 · 법인세 · 2022 · `KOSIS_DOMAIN|MULTI_TIME_REFERENCE|IMPLAUSIBLE_AMOUNT|COMPARISON_BASE_IMPLICIT`  
  법인세 수입은 지난 2022년 103조5700억원에서 2023년 80조4200억원으로 줄었고, 2024년에는 62조5000억원까지 감소했다.
- `34만400PERSON` · 차이값_증감량 · 취업자 · nan · `KOSIS_DOMAIN|TIME_NOT_EXPLICIT|COMPARISON_BASE_IMPLICIT`  
  상용직 취업자는 34만400명 늘어 증가세를 주도했다.
- `4926만KRW` · 차이값_증감량 · 국내총생산 · 2001 · `KOSIS_DOMAIN|INSIDE_QUOTE|MULTI_TIME_REFERENCE`  
  금융위 관계자는 “2001년 이후 1인당 GDP(국내총생산)가 1547만원에서 4926만원으로 증가한 점 등을 고려했다”고 했다.
- `92PCT` · 변화율_또는_비율 · 전세 · nan · `KOSIS_DOMAIN|TIME_NOT_EXPLICIT|PCT_ROLE_UNRESOLVED|INSIDE_QUOTE`  
  이어 "우리나라는 공공 임대가 전체의 8% 수준에 그치고 92%를 민간 영역에서 공급한다"며 "시장에 전세 임대를 제공하는 공급자인 다주택자 규제를 풀지 않으면 공급도 풀리지 않는다"고 덧붙였다.
- `9만8000PERSON` · 현재값 · 취업자 · 2013-Q3 · `KOSIS_DOMAIN|MULTI_TIME_REFERENCE|MULTI_NUMBER_SENTENCE`  
  특히 20대 후반 취업자 수는 242만명으로 전년 동기 대비 9만8000명(3.9%) 줄어, 지난 2013년 3분기(-10만3000명) 이후 12년 만에 최대 감소 폭을 보였다.
- `0.8PCT_POINT` · 차이값_퍼센트포인트 · 산업생산 · nan · `KOSIS_DOMAIN|TIME_NOT_EXPLICIT|COMPARISON_BASE_IMPLICIT`  
  셋째, 국내 산업생산이 1% 상승할 때 물가는 0.8%포인트 올랐다.

### OUT_OF_SCOPE
- `800만KRW` · 현재값 · nan · nan · `POLICY_ADMIN_FIGURE`  
  시화공단에서 대출 영업을 하는 한 은행 부지점장급 직원은 “예년 같으면 공장이 싼값에 나오면 이 기회를 잡아 돈을 빌려서라도 공장을 사들여 향후 사업을 더 키우겠다는 움직임이 나타나는데 지금은 원래 평당 1000만원 정도 하던 공장이 700만~800만원에 나와도 사겠다
- `176만VEHICLE_UNIT` · 현재값 · nan · nan · `NO_KOSIS_INDICATOR`  
  순수 전기차는 176만대에 달한다.
- `157만PERSON` · 차이값_증감량 · nan · nan · `NO_KOSIS_INDICATOR`  
  이는 하루 전인 1일의 1557만명에서 157만명 증가한 것이다.
- `3.623PCT` · 변화율 · nan · 2024-03 · `NO_KOSIS_INDICATOR`  
  다만 대출 이자율은 시중 금리 하락세에 따라 지난해 1분기(1~3월) 연 3.623%에서 2분기 연 3.563%, 3분기 연 3.543%, 4분기 연 3.302% 등으로 점차 낮아졌다.
- `1억KRW` · 현재값 · nan · nan · `NO_KOSIS_INDICATOR`  
  총 1억원 경품의 주인공은?
- `5PERSON` · 현재값 · nan · nan · `NO_KOSIS_INDICATOR`  
  이날 주총 직전까지 이사회 이사는 최 회장 측 5명, MBK·영풍 측 1명이었는데, 고려아연 측 인사들이 대거 이사회에 진입하며 이사회 구조가 11대 4로 재편됐다.

### NOT_VERIFIABLE
- `0.1PCT_POINT` · 차이값_퍼센트포인트 · nan · 2025 · `POLICY_ADMIN_FIGURE|FORECAST_OR_TARGET`  
  이창용 한은 총재, "추경 12조, 성장률 0.1%포인트 높일 것...올해 성장률 상당히 낮아질 가능성" 이창용 한국은행 총재는 17일 “추가경정예산(추경)을 12조원 규모로 집행하면 성장률을 0.1%포인트 높이는 효과가 있을 것”이라고 했다.
- `2.2PCT` · 변화율 · nan · 2024-11 · `NO_KOSIS_INDICATOR|FORECAST_OR_TARGET`  
  한은은 작년 11월 경제 전망을 발표하면서 작년 성장률 전망은 2.4%에서 2.2%로, 올해 성장률 전먕은 2.1에서 1.9%로 내렸다.
- `20만PERSON` · 현재값 · 취업자 · 2020 · `KOSIS_DOMAIN|FORECAST_OR_TARGET`  
  특히 2020년생(27만2000명)부터는 연간 출생아 수가 20만명대로 쪼그라들었기 때문에 취업자 수가 자연 감소하는 속도는 더욱 빨라질 것으로 보인다.
- `1만PERSON` · 차이값_증감량 · 출생아 · 2025 · `KOSIS_DOMAIN|FORECAST_OR_TARGET`  
  저출산위 "올해 출생아 수 작년보다 1만여명 늘어난 25만명·합계출산율은 0.79 예상" 지난해 합계출산율이 9년 만에 반등한 가운데, 대통령 직속 저출산고령사회위원회가 올해 합계출산율은 더 오를 것이라는 전망을 내놓았다.
- `4DWELLING` · 현재값 · nan · nan · `CORP_FINANCE|FORECAST_OR_TARGET`  
  신한울 3, 4호기의 진행률이 본격적으로 높아지면서 원전 부문 매출은 지탱할 것으로 보이지만, 외형 축소의 주된 원인은 체코 원전 수주가 늦어진 점이 꼽힌다.
- `92PCT` · 비율값 · 소비자물가 · 2025-06 · `KOSIS_DOMAIN|FORECAST_OR_TARGET`  
  미 연준의 금리 움직임을 예측하는 시카고상품거래소 페드워치툴은 미 소비자물가 상승률이 둔화됐다는 소식에도, 연준이 6월에도 금리를 동결할 확률을 92%로 높게 보고 있다.

## 6. 알려진 잔여 오류 (다음 버전 과제)

| 실패 유형 | 내용 | 대응 |
|---|---|---|
| `ROLE_MISASSIGN` | 괄호가 끼어든 증감량(`3만7105명(16.7%) 줄었다`)을 현재값으로 판정 | 괄호 병기 구간 스킵 후 후행 문맥 재탐색 |
| `TIME_ANCHOR` | `2022년(25억 달러)에 이어` 같은 병기 시점을 claim 시점으로 채택 | 시점-값 결합을 LLM 보조로 재확인(앙상블 2단계) |
| `INDICATOR_GENERIC` | `수출/수입`처럼 일반 명사가 지표로 매칭 | 지표 사전을 KOSIS 표준지표 노드와 연결(지식그래프 단계) |
| `SENT_SPLIT` | 제목+리드가 한 문장으로 붙는 경우 | 제목 컬럼과 본문 첫 문장 중복 제거 로직 추가 |
| `IMPLAUSIBLE_AMOUNT` | 원문 오기(`161조6400만달러`)를 그대로 파싱 | 현재는 HOLD로 격리 — 정상 동작, 원문 오류 리포트 대상 |

## 7. 다음 단계

1. `clafact_goldenset_sample.csv` 600건 라벨링 → 규칙 단독 기준선(Precision/Recall/Macro-F1) 확정
2. 전통 ML(TF-IDF + 수치 특성)과 LLM 구조화 출력 추가 → 투표형 앙상블로 `decision` 재산출
3. 제거 실험: L0 제거 / 기업재무 게이트 제거 / 기관 별칭 정규화 제거 시 성능 변화 측정
4. `AUTO_VERIFIABLE` 417건을 C1(후보 통계표 검색) 입력으로 넘겨 Recall@10 측정
