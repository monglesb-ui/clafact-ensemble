"""
CLAFACT 수치 Claim 규칙팩 (L0~L5) — 앙상블의 '규칙 기반' 구성요소
=================================================================
역할: 앙상블 파이프라인의 1단계(결정적 게이트 + 후보 생성 + 역할 분해).
      ML/LLM 구성요소는 votes 슬롯을 비워 둔 채로 결합 인터페이스만 제공한다.

레이어
  L0  문서 정제      : 스크랩 보일러플레이트 / 관련기사 티저 / 스크랩 날짜 제거
  L1  숫자 후보 탐지 : 정수·소수·콤마·한자수사(조억만천)·범위·지수 기준연도
  L2  단위·역할 판정 : 단위 정규화, 현재값/비교값/차이값 역할 분해, 주장유형
  L3  조건 정규화    : 전년동월대비 → YOY_SAME_MONTH 등 표준 조건코드
  L4  데이터원 적합성: KOSIS 도메인 / 기업재무 / 해외공식통계 / 범위밖
  L5  하드 제외      : 법조항·주소·전화·시각·스코어·티저절단·전망·인용의견

출력: Claim 단위 레코드(문장 1:N) + 5클래스 판정 + reason_codes
버전: CLAFACT_RULE_V0.1.0
"""

import re
import pandas as pd

RULE_VERSION = "CLAFACT_RULE_V0.2.0"

# ============================================================
# L0 : 문서 정제
# ============================================================

BYLINE = re.compile(r"입력\s*20\d\d[.\-/]\s?\d{1,2}[.\-/]\s?\d{1,2}[.\s]*\d{0,2}:?\d{0,2}")
TAIL = re.compile(r"(많이\s*본\s*뉴스|관련\s*기사|Copyright|ⓒ|무단\s*전재|핫뉴스|추천기사|100자평|기사를\s*추천)")
SCRAPE_DATE = re.compile(r"20\d\d년\s*\d{1,2}월\s*\d{1,2}일\([월화수목금토일]\)")
TEASER = re.compile(r"(…|\.\.\.)\s*$")
TS_PREFIX = re.compile(r"^\s*\d{1,2}:\d{2}")
MULTI_WS = re.compile(r"\s+")


def clean_body(raw: str) -> str:
    """L0: 기사 본문 경계 추정 + 스크랩 날짜 마스킹."""
    t = MULTI_WS.sub(" ", str(raw))
    t = SCRAPE_DATE.sub(" ", t)            # 스크랩 시점 날짜 → 시간 해석 금지
    m = list(BYLINE.finditer(t))
    if m:
        t = t[m[-1].end():]
    m2 = TAIL.search(t)
    if m2:
        t = t[: m2.start()]
    return t.strip()


SENT_SPLIT = re.compile(r"(?<=다\.)\s|(?<=[.?!])\s(?=[가-힣“\"‘A-Z0-9])")


def split_sentences(body: str):
    return [p.strip() for p in SENT_SPLIT.split(body) if 10 < len(p.strip()) < 400]


AD_JUNK = re.compile(r"(돌아가기|인터넷가입|AD\s*\[|무료체험|앱\s*다운|구독\s*신청|이벤트\s*응모|배너|광고)")
MID_ELLIPSIS = re.compile(r"(…|\.\.\.)")


def is_noise_sentence(s: str) -> bool:
    """티저 절단문 / 타임스탬프 접두 / 광고·메뉴 잔여."""
    if TEASER.search(s) or TS_PREFIX.search(s):
        return True
    if s.count("|") >= 2:
        return True
    if AD_JUNK.search(s):
        return True
    return False


# ============================================================
# L1 : 숫자 후보 탐지
# ============================================================

KOR_SCALE = {"조": 1e12, "억": 1e8, "만": 1e4, "천": 1e3}

NUM_CORE = r"\d[\d,]*(?:\.\d+)?"
NUM_TOKEN = re.compile(
    rf"(?:{NUM_CORE}\s*(?:조|억|만|천)\s*)+(?:{NUM_CORE})?|{NUM_CORE}"
)

# 값 단위 (시간 단위는 제외 — 시간은 슬롯으로 별도 처리)
UNIT_PATTERNS = [
    (r"%포인트|퍼센트포인트|%p|%P", "PCT_POINT"),
    (r"%|퍼센트", "PCT"),
    (r"배", "TIMES"),
    (r"조\s*원|억\s*원|만\s*원|원", "KRW"),
    (r"달러", "USD"),
    (r"엔|위안|유로", "FX_OTHER"),
    (r"명", "PERSON"),
    (r"가구|세대", "HOUSEHOLD"),
    (r"건", "CASE"),
    (r"대", "VEHICLE_UNIT"),
    (r"톤|t\b", "TON"),
    (r"㎡|평", "AREA"),
    (r"척", "SHIP"),
    (r"채|호", "DWELLING"),
    (r"일자리|개", "COUNT"),
    (r"포인트|지수", "INDEX"),
]
UNIT_RE = re.compile("|".join(f"(?P<{code}>{pat})" for pat, code in
                             [(p, c) for p, c in UNIT_PATTERNS]))

INDEX_BASE = re.compile(r"\(\s*(20\d\d|19\d\d)\s*년?\s*=\s*100\s*\)")
RANGE_NUM = re.compile(rf"{NUM_CORE}\s*[~∼-]\s*{NUM_CORE}\s*(%|퍼센트|배|만|억|원|명|세)")
APPROX = re.compile(r"(약|여|가량|안팎|남짓|내외|정도|이상|이하|초과|미만|넘|육박)")


def parse_number(text: str):
    """'4조5322억', '22만2422', '1,784', '117.42' → float"""
    s = text.replace(",", "").strip()
    total = 0.0
    matched = False
    pos = 0
    pat = re.compile(r"(\d+(?:\.\d+)?)\s*(조|억|만|천)?")
    while pos < len(s):
        m = pat.match(s, pos)
        if not m:
            break
        val = float(m.group(1))
        scale = KOR_SCALE.get(m.group(2), 1.0) if m.group(2) else 1.0
        total += val * scale
        matched = True
        pos = m.end()
    if not matched:
        return None
    return total


def find_numeric_mentions(s: str):
    """L1+L2: 숫자와 바로 뒤 단위를 묶어 mention 리스트 반환."""
    mentions = []
    for m in NUM_TOKEN.finditer(s):
        raw = m.group(0).strip()
        if not raw or not re.search(r"\d", raw):
            continue
        tail = s[m.end(): m.end() + 10]
        tail_norm = re.sub(r"^\s*(여|여개|가량|정도|남짓|안팎|내외)\s*", "", tail)
        um = UNIT_RE.match(tail_norm)
        unit = None
        if um:
            unit = um.lastgroup
        # '40대', '60대' 등은 차량 대수가 아니라 연령대 → 값 mention 제외
        if unit == "VEHICLE_UNIT" and re.fullmatch(r"[1-9]0", raw):
            continue
        # 시간 표현(년/월/일/분기)은 값 mention에서 제외
        if re.match(r"\s*(년|월|일|분기|시|분|초|주|개월|년생|세)", tail):
            continue
        mentions.append({
            "raw": raw,
            "value": parse_number(raw),
            "unit": unit,
            "start": m.start(),
            "end": m.end(),
        })
    return mentions


# ============================================================
# L2 : 주장유형 · 숫자 역할
# ============================================================

CHG_UP = re.compile(r"(증가|상승|늘어|늘었|올랐|올랐다|급증|확대|뛰|증가율|상승률|넘어섰|경신)")
CHG_DOWN = re.compile(r"(감소|하락|줄어|줄었|내렸|급감|축소|떨어|둔화|하락률|감소율)")
CMP_MARK = re.compile(r"(전년|전월|전분기|지난해|지난달|작년|같은\s*기간|같은\s*달|대비|보다|비해|연속|만에)")
RATIO_MARK = re.compile(r"(비율|비중|점유율|증가율|상승률|성장률|실업률|고용률|출산율|출생률|사망률|물가상승|가동률|매칭\s*비율)")
RANK_MARK = re.compile(r"(\d+\s*위|역대\s*최대|역대\s*최고|역대\s*최저|사상\s*최대|사상\s*처음|가장\s*(높|많|낮|적)|최다|최저|최고치|최대치)")


def claim_types(s: str):
    t = []
    if CHG_UP.search(s) or CHG_DOWN.search(s):
        t.append("증감")
    if RATIO_MARK.search(s):
        t.append("비율")
    if re.search(r"(대비|보다|비해|배)", s):
        t.append("비교")
    if RANK_MARK.search(s):
        t.append("순위")
    if not t:
        t.append("단순수치")
    return t


UNIT_STRIP = re.compile(
    r"^\s*(?:여|가량|정도|남짓|안팎)?\s*"
    r"(?:%포인트|퍼센트포인트|%p|%|퍼센트|배|조\s*원|억\s*원|만\s*원|원|달러|명|가구|세대|"
    r"건|대|톤|㎡|평|척|채|호|개|일자리|포인트|지수)\s*"
)
RATE_NAME = re.compile(r"(률|율|지수|비중|점유율)\s*(?:은|는|이|가|을|를|도)?\s*[(（]?\s*$")


def assign_role(s: str, mention: dict) -> str:
    """숫자 역할: 비율값 / 변화율 / 차이값 / 현재값 / 기준값 / 지수값"""
    unit = mention["unit"]
    left = s[max(0, mention["start"] - 30): mention["start"]]
    right_raw = s[mention["end"]: mention["end"] + 26]
    right = UNIT_STRIP.sub("", right_raw)        # 단위 토큰 제거 후의 후행 문맥
    near = right[:8]                              # 값 직후 8자 = 역할 결정 구간

    if unit == "PCT_POINT":
        return "차이값_퍼센트포인트"
    if unit == "INDEX":
        return "지수값"

    # 1) '실업률(5.8%)' 처럼 지표명이 값 바로 앞이면 수준값
    if RATE_NAME.search(left):
        return "비율값" if unit == "PCT" else "현재값"

    # 2) 값 직후에 증감어가 붙으면 차이값 / 변화율
    if CHG_UP.search(near) or CHG_DOWN.search(near):
        if unit == "PCT":
            return "변화율"
        if unit in ("PERSON", "KRW", "USD", "CASE", "HOUSEHOLD", "COUNT", "VEHICLE_UNIT", "TON"):
            return "차이값_증감량"

    if unit == "PCT":
        if CMP_MARK.search(left):
            return "변화율"
        if RATIO_MARK.search(left + " " + right):
            return "비율값"
        return "변화율_또는_비율"

    # 3) 괄호 안 과거 시점 병기값은 기준값
    if re.search(r"(전년|작년|지난해|지난달|전월|같은\s*기간|당시|기존)\s*[(（]\s*$", left):
        return "기준값"
    if re.search(r"[(（][^)]*$", left) and re.search(r"(전년|작년|지난해|전월|당시|기존)", left[-24:]):
        return "기준값"
    return "현재값"


# ============================================================
# L3 : 조건 정규화
# ============================================================

CONDITION_MAP = [
    (r"전년\s*동월\s*대비|1년\s*전과\s*비교|작년\s*같은\s*달", "YOY_SAME_MONTH"),
    (r"전년\s*동기\s*대비|전년\s*동기간|작년\s*같은\s*기간|전년\s*같은\s*기간", "YOY_SAME_PERIOD"),
    (r"전년\s*대비|1년\s*전보다|작년보다|지난해보다|전년보다", "YOY"),
    (r"전월\s*대비|지난달보다|한\s*달\s*전보다", "MOM"),
    (r"전분기\s*대비", "QOQ"),
    (r"계절조정", "SEASONALLY_ADJUSTED"),
    (r"명목", "NOMINAL"),
    (r"실질", "REAL"),
    (r"누적|누계|들어\s*.*까지", "CUMULATIVE"),
    (r"\d+\s*개?월\s*연속|\d+\s*년\s*연속|\d+년\d+개월째|\d+개월째", "CONSECUTIVE"),
    (r"\d+\s*(개월|년)\s*만에", "STREAK_BREAK"),
    (r"인구\s*10만\s*명당|10만\s*명당", "PER_100K_POPULATION"),
    (r"1인당", "PER_CAPITA"),
    (r"평균\s*대비", "VS_AVERAGE"),
]
CONDITION_MAP = [(re.compile(p), c) for p, c in CONDITION_MAP]


def normalize_conditions(s: str):
    out = []
    for pat, code in CONDITION_MAP:
        if pat.search(s):
            out.append(code)
    return out


# ============================================================
# L4 : 데이터원 적합성 (지표 · 기관 · 지역 · 대상)
# ============================================================

INDICATOR_DICT = {
    # 물가
    "소비자물가지수": "물가", "소비자물가": "물가", "생활물가": "물가", "신선식품": "물가",
    "물가 상승률": "물가", "물가상승률": "물가", "생산자물가": "물가", "외식 물가": "물가",
    "농축수산물": "물가", "축산물 물가": "물가",
    # 고용
    "실업률": "고용", "고용률": "고용", "취업자": "고용", "실업자": "고용",
    "경제활동인구": "고용", "경제활동참가율": "고용", "자영업자": "고용",
    "임금": "고용", "근로시간": "고용", "일자리": "고용", "구직급여": "고용",
    "청년실업": "고용", "고용보험": "고용",
    # 인구
    "출생아": "인구", "사망자": "인구", "합계출산율": "인구", "혼인": "인구", "이혼": "인구",
    "주민등록 인구": "인구", "총인구": "인구", "고령 인구": "인구", "65세 이상": "인구",
    "인구 이동": "인구", "다문화": "인구", "외국인 주민": "인구", "인구 감소": "인구",
    # 주택·건설
    "주택 가격": "주택", "아파트 가격": "주택", "전세": "주택", "월세": "주택",
    "주택 매매": "주택", "미분양": "주택", "건설수주": "주택", "착공": "주택",
    "주택 공급": "주택", "입주 물량": "주택",
    # 무역·국민계정
    "수출액": "무역", "수출은": "무역", "수출이": "무역", "수출도": "무역", "수출액은": "무역",
    "수출 증가": "무역", "수출 감소": "무역", "수출 물가": "무역", "수입액": "무역",
    "수입 물가": "무역", "무역수지": "무역", "경상수지": "무역", "통관": "무역",
    "국내총생산": "국민계정", "GDP": "국민계정", "경제성장률": "국민계정",
    "산업생산": "국민계정", "소매판매": "국민계정", "설비투자": "국민계정",
    "노동생산성": "국민계정",
    # 소득·가계·금융
    "가계부채": "가계금융", "가계대출": "가계금융", "가처분소득": "가계금융",
    "가계소득": "가계금융", "순자금 운용": "가계금융", "기준금리": "가계금융",
    "국세 수입": "재정", "총수입": "재정", "법인세": "재정", "세수": "재정",
    "국가채무": "재정", "관리재정수지": "재정",
    # 보건·복지·교육
    "병상": "보건", "진료비": "보건", "의료기관": "보건", "사망률": "보건",
    "기초생활수급": "복지", "국민연금 가입": "복지", "보육시설": "복지",
    "학생 수": "교육", "교원": "교육", "사교육비": "교육", "대학 진학": "교육",
    # 산업·에너지·환경
    "사업체": "산업", "제조업 가동률": "산업", "중고차 판매": "산업",
    "전력 수요": "에너지", "온실가스": "환경", "미세먼지": "환경", "재생에너지": "에너지",
    "농림어업": "산업", "어업 생산": "산업", "축산": "산업",
    # 관광·교통
    "관광객": "관광", "방한 외국인": "관광", "여객": "교통", "교통사고": "교통",
    "자동차 등록": "교통",
}
INDICATOR_RE = [(re.compile(re.escape(k)), k, v) for k, v in INDICATOR_DICT.items()]

ORG_ALIAS = {
    "국가데이터처": "STAT_KR", "통계청": "STAT_KR", "국가통계포털": "STAT_KR", "KOSIS": "STAT_KR",
    "한국은행": "BOK", "한은": "BOK",
    "기획재정부": "MOEF", "기재부": "MOEF",
    "고용노동부": "MOEL", "보건복지부": "MOHW", "질병관리청": "KDCA",
    "국토교통부": "MOLIT", "국토부": "MOLIT", "한국부동산원": "REB",
    "산업통상자원부": "MOTIE", "산업부": "MOTIE",
    "관세청": "KCS", "국세청": "NTS", "금융감독원": "FSS", "금감원": "FSS",
    "행정안전부": "MOIS", "교육부": "MOE", "환경부": "ME", "여성가족부": "MOGEF",
    "중소벤처기업부": "MSS", "농림축산식품부": "MAFRA", "국민연금": "NPS",
}
ORG_RE = [(re.compile(re.escape(k)), k, v) for k, v in ORG_ALIAS.items()]

CORP_FIN = re.compile(
    r"(매출|영업이익|영업손실|순이익|당기순|주가|시가총액|시총|수주|공모가|배당|주당|"
    r"상장|코스피|코스닥|나스닥|증시|목표주가|영업익|실적|가동률만|점유율\s*1위)"
)
CORP_ENTITY = re.compile(
    r"(삼성|LG|현대차|현대자동차|SK|한화|포스코|기아|네이버|카카오|셀트리온|셀|㈜|"
    r"테슬라|엔비디아|애플|아마존|구글|메타|도요타|비야디|BYD|보잉|인텔|TSMC|"
    r"주식회사|그룹|전자|증권|보험사|리츠|배달의민족|배민|쿠팡)"
)
FOREIGN = re.compile(
    r"(미국|중국|일본|유럽|EU|독일|프랑스|영국|인도|베트남|대만|필리핀|인도네시아|태국|"
    r"싱가포르|말레이시아|홍콩|사우디|UAE|호주|뉴질랜드|스페인|이탈리아|네덜란드|스웨덴|"
    r"폴란드|튀르키예|이스라엘|이란|우크라이나|러시아|브라질|멕시코|캐나다|아르헨티나|"
    r"아세안|OECD|IMF|WTO|세계은행|유엔|UN|ADB|세계|글로벌|전\s*세계|美|中|日|LA항|뉴욕)"
)
KR_SCOPE = re.compile(
    r"(전국|국내|우리나라|한국|대한민국|서울|부산|대구|인천|광주|대전|울산|세종|"
    r"경기|강원|충북|충남|전북|전남|경북|경남|제주|수도권|지방)"
)

SIDO = ["전국", "수도권", "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종",
        "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
TARGET_AMBIG = re.compile(r"(청년|고령층|서민|중산층|취약계층|저소득층|고소득층|중장년|신중년|영세)")
TARGET_CLEAR = re.compile(r"(\d+\s*세\s*이상|\d+\s*[~∼-]\s*\d+\s*세|\d+대|남성|남자|여성|여자|대졸|고졸|"
                          r"제조업|건설업|서비스업|농림어업|자영업자|임금근로자|1인\s*가구)")

POLICY_FIGURE = re.compile(
    r"(지급한다|지급하기로|지원금|보조금|소비쿠폰|소비\s*쿠폰|추경|추가경정|편성|투입한다|"
    r"들여|예산안|공약|과태료|벌금|보험료율|세액공제|지원한다|배정)"
)
PROVISIONAL = re.compile(r"(잠정|속보치|추계|확정치|수정|개편|기준\s*변경|나우캐스트)")
AGG_NEEDED = re.compile(r"(수도권|합산|합쳐|모두 더하면|등\s*\d+개|\d+개\s*(시도|지역|업종|품목))")
UNIT_CONV = re.compile(r"(천\s*명|백만\s*원|천\s*원|천\s*톤|천\s*건|만\s*㎡)")


INDICATOR_CANON = {
    "수출은": "수출", "수출이": "수출", "수출도": "수출", "수출액은": "수출액",
    "수출 증가": "수출", "수출 감소": "수출", "학생 수": "학생 수",
}


def canon_indicator(name):
    return INDICATOR_CANON.get(name, name) if name else None


def domain_classify(s: str, indicators):
    """반환: (domain_code, reason_codes)"""
    rc = []
    if CORP_FIN.search(s) or CORP_ENTITY.search(s):
        rc.append("CORP_FINANCE")
        # 기업 재무 신호가 있고 KOSIS 지표가 없으면 범위 밖 확정
        if not indicators:
            return "OUT_OF_SCOPE_CORP", rc
        # 지표가 있어도 기업 주체 문장이면 보류성 범위밖
        if CORP_ENTITY.search(s) and CORP_FIN.search(s):
            return "OUT_OF_SCOPE_CORP", rc
    if POLICY_FIGURE.search(s):
        rc.append("POLICY_ADMIN_FIGURE")
        return "OUT_OF_SCOPE_POLICY", rc
    if not indicators:
        rc.append("NO_KOSIS_INDICATOR")
        return "OUT_OF_SCOPE_NO_INDICATOR", rc
    if FOREIGN.search(s) and not KR_SCOPE.search(s):
        rc.append("FOREIGN_SUBJECT")
        return "OTHER_OFFICIAL_SOURCE", rc
    rc.append("KOSIS_DOMAIN")
    return "KOSIS_CANDIDATE", rc


# ============================================================
# L5 : 하드 제외 · 전망 · 인용
# ============================================================

HARD_EXCLUDE = [
    (re.compile(r"제\s*\d+\s*조(\s*\d+\s*항)?"), "LAW_ARTICLE"),
    (re.compile(r"\d+\s*번지|\d+\s*동\s*\d+\s*호"), "ADDRESS"),
    (re.compile(r"0\d{1,2}-\d{3,4}-\d{4}"), "PHONE"),
    (re.compile(r"\d{1,2}\s*시\s*\d{1,2}\s*분"), "CLOCK_TIME"),
    (re.compile(r"\d+\s*-\s*\d+\s*(으?로)?\s*(승|패|이겼|졌)|\d+\s*대\s*\d+\s*(으?로)?\s*(승|패|이겼|졌)"), "SPORTS_SCORE"),
    (re.compile(r"(제\s*\d+\s*회|\d+\s*쪽|\d+\s*페이지)"), "REF_NUMBER"),
]

FORECAST = re.compile(
    r"(전망|예상|추정|추산|목표|계획|예측|관측|내다봤|내다보|할\s*것으로|될\s*것으로|"
    r"보인다|보일|것이라는|가능성|추진|검토|공약|방침)"
)
OPINION = re.compile(r"(우려|비판|주장|지적|강조|호소|평가했|비난|논란)")
QUOTE_SPAN = re.compile(r"[“\"]([^”\"]{5,})[”\"]")


def hard_exclusions(s: str):
    return [code for pat, code in HARD_EXCLUDE if pat.search(s)]


def in_quote(s: str, pos: int) -> bool:
    return any(m.start() < pos < m.end() for m in QUOTE_SPAN.finditer(s))


# ============================================================
# 시점 · 지역 · 대상 슬롯
# ============================================================

YEAR = re.compile(r"(20\d\d)\s*년")
MONTH = re.compile(r"(\d{1,2})\s*월")
QUARTER_CHOSUN = re.compile(r"([1-4])\s*[·/]\s*4\s*분기")
QUARTER = re.compile(r"(\d)\s*분기")
HALF = re.compile(r"(상반기|하반기)")
REL_TIME = re.compile(r"(지난달|지난해|작년|올해|금년|이달|지난\s*분기|전년|전월|올\s*1분기|어제|오늘)")


def resolve_time(s: str, pub_date: pd.Timestamp):
    """작성일 기준으로 시점 슬롯 해석. 반환 (time_str, explicit_bool)"""
    y = YEAR.search(s)
    q = QUARTER_CHOSUN.search(s) or QUARTER.search(s)
    mo = MONTH.search(s)
    if y and mo:
        return f"{y.group(1)}-{int(mo.group(1)):02d}", True
    if y and q:
        return f"{y.group(1)}-Q{q.group(1)}", True
    if y:
        return y.group(1), True
    if pub_date is None or pd.isna(pub_date):
        return None, False
    py = pub_date.year
    if mo and REL_TIME.search(s):
        rel = REL_TIME.search(s).group(1)
        base_y = py - 1 if rel in ("지난해", "작년", "전년") else py
        return f"{base_y}-{int(mo.group(1)):02d}", True
    if mo:
        return f"{py}-{int(mo.group(1)):02d}", True
    if q:
        return f"{py}-Q{q.group(1)}", True
    if REL_TIME.search(s):
        rel = REL_TIME.search(s).group(1)
        if rel == "지난달":
            d = pub_date - pd.DateOffset(months=1)
            return f"{d.year}-{d.month:02d}", True
        if rel in ("지난해", "작년", "전년"):
            return str(py - 1), True
        if rel in ("올해", "금년"):
            return str(py), True
        if rel == "이달":
            return f"{py}-{pub_date.month:02d}", True
        return None, False
    return None, False


MONTH_ALL = re.compile(r"(\d{1,2})\s*월")
YEAR_ALL = re.compile(r"(20\d\d)\s*년")


PAST_ANCHOR = re.compile(r"(이후|만에|이래|처음으로)")


def multi_time_reference(s: str) -> bool:
    """한 문장에 서로 다른 시점이 2개 이상 → 값-시점 결합이 모호."""
    months = {int(x) for x in MONTH_ALL.findall(s) if 1 <= int(x) <= 12}
    years = set(YEAR_ALL.findall(s))
    if len(months) >= 2 or len(years) >= 2:
        return True
    if PAST_ANCHOR.search(s) and (years or months):
        return True
    return False


def extract_region(s: str):
    for r in SIDO:
        if r in s:
            return r
    return None


# ============================================================
# 통합: 문장 → Claim 레코드
# ============================================================

VERIFIABLE_UNITS = {"PCT", "PCT_POINT", "TIMES", "KRW", "USD", "PERSON", "HOUSEHOLD",
                    "CASE", "VEHICLE_UNIT", "TON", "AREA", "SHIP", "DWELLING",
                    "COUNT", "INDEX"}


def analyze_sentence(article_id, sent_id, s, pub_date, label):
    """문장 1건 → Claim 레코드 리스트"""
    recs = []
    noise = is_noise_sentence(s)
    mentions = find_numeric_mentions(s)
    excl = hard_exclusions(s)
    inds = [(k, cat) for pat, k, cat in INDICATOR_RE if pat.search(s)]
    orgs = sorted({code for pat, k, code in ORG_RE if pat.search(s)})
    org_names = sorted({k for pat, k, code in ORG_RE if pat.search(s)})
    domain, dom_rc = domain_classify(s, inds)
    conds = normalize_conditions(s)
    ctypes = claim_types(s)
    time_str, time_explicit = resolve_time(s, pub_date)
    region = extract_region(s)
    is_fcst = bool(FORECAST.search(s))
    is_opinion = bool(OPINION.search(s))

    value_mentions = [m for m in mentions if m["unit"] in VERIFIABLE_UNITS]
    if not value_mentions:
        return recs

    for k, m in enumerate(value_mentions):
        rc = list(dom_rc)
        role = assign_role(s, m)
        quoted = in_quote(s, m["start"])

        # ---- 판정 순서: L0/L5 → 전망 → 도메인 → 조건부/보류 → 자동
        if noise:
            decision, rc = "NOT_VERIFIABLE", rc + ["TEASER_TRUNCATED"]
        elif excl:
            decision, rc = "NOT_VERIFIABLE", rc + excl
        elif is_fcst:
            decision, rc = "NOT_VERIFIABLE", rc + ["FORECAST_OR_TARGET"]
        elif quoted and (is_opinion or is_fcst):
            decision, rc = "NOT_VERIFIABLE", rc + ["QUOTED_OPINION"]
        elif domain == "OUT_OF_SCOPE_CORP":
            decision, rc = "OUT_OF_SCOPE", rc + ["CORP_FINANCE_SUBJECT"]
        elif domain == "OUT_OF_SCOPE_NO_INDICATOR":
            decision, rc = "OUT_OF_SCOPE", rc
        elif domain == "OUT_OF_SCOPE_POLICY":
            decision, rc = "OUT_OF_SCOPE", rc + ["POLICY_ADMIN_FIGURE"]
        elif domain == "OTHER_OFFICIAL_SOURCE":
            decision, rc = "OUT_OF_SCOPE", rc + ["NON_KOSIS_OFFICIAL"]
        else:
            hold, cond = [], []
            if not time_explicit:
                hold.append("TIME_NOT_EXPLICIT")
            if len({c for _, c in inds}) > 1:
                hold.append("MULTI_INDICATOR_CANDIDATE")
            if TARGET_AMBIG.search(s) and not TARGET_CLEAR.search(s):
                hold.append("TARGET_SCOPE_AMBIGUOUS")
            if PROVISIONAL.search(s):
                hold.append("PROVISIONAL_OR_REVISED")
            if m["unit"] == "PCT" and role == "변화율_또는_비율":
                hold.append("PCT_ROLE_UNRESOLVED")
            if quoted:
                hold.append("INSIDE_QUOTE")
            if multi_time_reference(s):
                hold.append("MULTI_TIME_REFERENCE")
            if MID_ELLIPSIS.search(s):
                hold.append("SENT_BOUNDARY_SUSPECT")
            if m["unit"] == "PCT" and m["value"] is not None and m["value"] > 1000:
                hold.append("IMPLAUSIBLE_PCT_VALUE")
            if m["unit"] in ("KRW", "USD") and m["value"] is not None and m["value"] > 1e13:
                hold.append("IMPLAUSIBLE_AMOUNT")

            if RANGE_NUM.search(s):
                cond.append("RANGE_VALUE")
            if APPROX.search(s):
                cond.append("APPROXIMATE_VALUE")
            if AGG_NEEDED.search(s):
                cond.append("AGGREGATION_NEEDED")
            if UNIT_CONV.search(s):
                cond.append("UNIT_CONVERSION_NEEDED")
            if "순위" in ctypes:
                cond.append("RANK_FULL_SERIES_NEEDED")
            if not conds and "증감" in ctypes:
                cond.append("COMPARISON_BASE_IMPLICIT")
            if len(value_mentions) >= 4:
                cond.append("MULTI_NUMBER_SENTENCE")

            if hold:
                decision, rc = "HOLD_HUMAN", rc + hold + cond
            elif cond:
                decision, rc = "CONDITIONAL", rc + cond
            else:
                decision, rc = "AUTO_VERIFIABLE", rc + ["ALL_SLOTS_PRESENT"]

        # ---- 규칙 신뢰도 점수
        score = 0.0
        score += 0.25 if m["unit"] in ("PCT", "PCT_POINT", "INDEX", "PERSON", "KRW", "CASE") else 0.15
        score += 0.20 if time_explicit else 0.0
        score += 0.15 if conds else 0.0
        score += 0.15 if inds else 0.0
        score += 0.10 if orgs else 0.0
        score += 0.10 if region else 0.0
        score += 0.05 if INDEX_BASE.search(s) else 0.0
        score = round(min(score, 1.0), 3)

        # 규칙 신뢰도가 낮으면 자동통과를 허용하지 않는다 (앙상블 자동통과 임계값)
        if decision == "AUTO_VERIFIABLE" and score < 0.55:
            decision = "CONDITIONAL"
            rc = rc + ["LOW_RULE_CONFIDENCE"]

        recs.append({
            "article_id": article_id, "sent_id": sent_id,
            "claim_id": f"C_{article_id}_{sent_id}_{k}",
            "search_label": label,
            "decision": decision,
            "rule_score": score,
            "claim_types": "|".join(ctypes),
            "value_raw": m["raw"], "value": m["value"], "unit": m["unit"],
            "numeric_role": role,
            "indicator": canon_indicator(inds[0][0]) if inds else None,
            "indicator_domain": inds[0][1] if inds else None,
            "n_indicator_domains": len({c for _, c in inds}),
            "region": region,
            "time_slot": time_str, "time_explicit": time_explicit,
            "conditions": "|".join(conds),
            "source_org": "|".join(org_names) if org_names else None,
            "source_org_code": "|".join(orgs) if orgs else None,
            "index_base": bool(INDEX_BASE.search(s)),
            "n_values_in_sent": len(value_mentions),
            "in_quote": quoted,
            "domain_class": domain,
            "reason_codes": "|".join(dict.fromkeys(rc)),
            "rule_version": RULE_VERSION,
            "sentence": s,
        })
    return recs


def run(csv_path: str):
    df = pd.read_csv(csv_path).dropna(subset=["기사 본문 전체"]).reset_index(drop=True)
    df["pub"] = pd.to_datetime(df["작성일"], errors="coerce")

    claims, sent_rows = [], []
    for aid, row in df.iterrows():
        body = clean_body(row["기사 본문 전체"])
        for sid, s in enumerate(split_sentences(body)):
            has_num = bool(re.search(r"\d", s))
            noise = is_noise_sentence(s)
            sent_rows.append({"article_id": aid, "sent_id": sid, "label": row["검색 구분 레이블"],
                              "noise": noise, "has_num": has_num, "len": len(s), "sentence": s})
            if noise or not has_num:
                continue
            claims.extend(analyze_sentence(aid, sid, s, row["pub"], row["검색 구분 레이블"]))
    return df, pd.DataFrame(sent_rows), pd.DataFrame(claims)


if __name__ == "__main__":
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else \
        "/mnt/user-data/uploads/_AI_기반_뉴스_사실검증_시스템__프로젝트_데이터.csv"
    _, S, C = run(p)
    print("문장", len(S), "클레임", len(C))
    print(C.decision.value_counts())
