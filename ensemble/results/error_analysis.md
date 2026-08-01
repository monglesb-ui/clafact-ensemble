# 오분류 사례 정성 분석 (검증 99건 기준)

## LLM단독은 맞았지만 앙상블(stack)이 틀린 경우


## LLM단독은 틀렸지만 앙상블(stack)이 맞춘 경우


## 세 멤버 모두 틀린 경우 (근본적으로 어려운 케이스)

- `C_2283_24_0` gt=OUT_OF_SCOPE / rule=AUTO_VERIFIABLE / ml=AUTO_VERIFIABLE / llm=AUTO_VERIFIABLE
  > 작년 말 기준 삼성 SSAFY 수료생(9144명) 가운데 취업자는 7727명으로, 85%의 취업률을 기록했다.

- `C_2254_10_0` gt=HOLD_HUMAN / rule=AUTO_VERIFIABLE / ml=AUTO_VERIFIABLE / llm=AUTO_VERIFIABLE
  > 올 들어 지난 20일까지 무역수지 흑자는 213억1400만달러로 전년 동기(161조6400만달러) 대비 31.9% 늘었다.

- `C_1384_3_0` gt=OUT_OF_SCOPE / rule=AUTO_VERIFIABLE / ml=AUTO_VERIFIABLE / llm=AUTO_VERIFIABLE
  > 16일 중국 국가통계국은 중국의 1분기 국내총생산(GDP)이 지난해보다 5.4% 증가했다고 발표했다.

- `C_739_19_2` gt=CONDITIONAL / rule=AUTO_VERIFIABLE / ml=AUTO_VERIFIABLE / llm=AUTO_VERIFIABLE
  > 4분기 기준 이혼은 2만2494건으로 전년 동기 대비 2.8% 줄었는데, 결혼한 지 4년이 안 된 신혼 부부들의 이혼이 11.6%나 감소한 영향이 컸다.

- `C_472_3_0` gt=AUTO_VERIFIABLE / rule=CONDITIONAL / ml=HOLD_HUMAN / llm=HOLD_HUMAN
  > 5일 통계청은 지난해 고용원 없는 자영업자가 422만5000명으로 1년 전(426만9000명)보다 4만4000명 감소했다고 밝혔다.
