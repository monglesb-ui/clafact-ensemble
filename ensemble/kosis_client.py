"""
Phase 5: KOSIS(국가통계포털) Open API 얇은 래퍼.

KOSIS 응답은 키가 따옴표 없이 오는 비표준 JSON이라 (예: {ORG_ID:"142",...}) 별도
파서가 필요하다. 같은 요청을 반복하지 않도록 디스크 캐시를 둔다 (ensemble/kosis_cache/).
"""
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "kosis_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

BASE = "https://kosis.kr/openapi"
_UNQUOTED_KEY = re.compile(r'([{,])\s*([A-Za-z0-9_]+)\s*:')


class KosisError(Exception):
    pass


def _fix_json(text: str) -> str:
    return _UNQUOTED_KEY.sub(r'\1"\2":', text)


def _cache_path(params: dict) -> str:
    key = hashlib.sha1(json.dumps(params, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, f"{key}.json")


def _fetch(url: str, attempts: int = 5) -> str:
    """kosis.kr가 TLS 핸드셰이크를 간헐적으로 타임아웃/리셋시켜서 재시도가 필요하다
    (관찰상 3회 중 1회꼴로 실패, 재시도하면 대부분 성공)."""
    last_err = None
    for i in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.0 + i)
    raise KosisError(f"{attempts}회 재시도 후에도 요청 실패: {last_err}")


def _call(path: str, params: dict, use_cache: bool = True):
    cpath = _cache_path({"path": path, **params})
    if use_cache and os.path.exists(cpath):
        with open(cpath, "r", encoding="utf-8") as f:
            return json.load(f)

    url = f"{BASE}/{path}?" + urllib.parse.urlencode(params)
    text = _fetch(url).strip()
    try:
        data = json.loads(_fix_json(text))
    except json.JSONDecodeError as e:
        raise KosisError(f"JSON 파싱 실패: {e}\n원문 앞부분: {text[:300]}")

    if isinstance(data, dict) and ("err" in data or "errMsg" in data):
        raise KosisError(f"KOSIS API 오류: {data}")

    with open(cpath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    time.sleep(0.15)  # 레이트리밋 배려
    return data


def search(api_key: str, keyword: str, org_id: str = None, result_count: int = 10, use_cache: bool = True):
    """통합검색: 키워드로 후보 통계표(ORG_ID/TBL_ID) 목록을 반환."""
    params = {
        "method": "getList",
        "apiKey": api_key,
        "searchNm": keyword,
        "format": "json",
        "resultCount": str(result_count),
    }
    if org_id:
        params["orgId"] = org_id
    data = _call("statisticsSearch.do", params, use_cache=use_cache)
    if isinstance(data, dict):
        return []  # 빈 결과 등
    return data


def get_data(api_key: str, org_id: str, tbl_id: str, itm_id: str = "ALL", obj_l1: str = "ALL",
             prd_se: str = "Y", start_prd_de: str = None, end_prd_de: str = None,
             obj_l2: str = None, use_cache: bool = True):
    """통계자료 조회: 실제 수치값 반환."""
    params = {
        "method": "getList",
        "apiKey": api_key,
        "orgId": org_id,
        "tblId": tbl_id,
        "itmId": itm_id,
        "objL1": obj_l1,
        "format": "json",
        "jsonVD": "Y",
        "prdSe": prd_se,
    }
    if obj_l2:
        params["objL2"] = obj_l2
    if start_prd_de:
        params["startPrdDe"] = start_prd_de
    if end_prd_de:
        params["endPrdDe"] = end_prd_de
    data = _call("Param/statisticsParameterData.do", params, use_cache=use_cache)
    if isinstance(data, dict):
        return []
    return data


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(HERE))
    import ensemble.env_utils  # noqa
    key = os.environ["KOSIS_API_KEY"]

    print("=== search('소비자물가') ===")
    for r in search(key, "소비자물가", result_count=5):
        print(r.get("ORG_ID"), r.get("TBL_ID"), r.get("TBL_NM"), r.get("STRT_PRD_DE"), r.get("END_PRD_DE"))

    print("\n=== search('실업률') ===")
    for r in search(key, "실업률", result_count=5):
        print(r.get("ORG_ID"), r.get("TBL_ID"), r.get("TBL_NM"), r.get("STRT_PRD_DE"), r.get("END_PRD_DE"))

    print("\n=== get_data(연도별 소비자물가 등락률, 2023~2024) ===")
    rows = get_data(key, "101", "DT_1J22041", itm_id="ALL", obj_l1="ALL",
                     prd_se="Y", start_prd_de="2023", end_prd_de="2024")
    for r in rows[:6]:
        print(r.get("PRD_DE"), r.get("C1_NM"), r.get("ITM_NM"), r.get("DT"), r.get("UNIT_NM"))
