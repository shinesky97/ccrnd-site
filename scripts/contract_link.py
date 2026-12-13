#!/usr/bin/env python3
"""전자계약 서명 링크 만들기 / 동작 점검 (Firestore REST, 로그인 불필요)

링크 만들기:
    python3 scripts/contract_link.py --fee 150000 --name "테스트상사"
    python3 scripts/contract_link.py --fee 300000 --type advisory --payday 25 --no-cms --insurance

사업자등록증 내용을 미리 넣기(고객 화면에 채워진 상태로 열림):
    python3 scripts/contract_link.py --fee 150000 --name "주식회사 테스트상사" --ceo 홍길동 \
        --bizno 1238112345 --corpno 1101111234567 --address "서울특별시 ..." --bizkind "도소매업 / 전자상거래"

동작 점검(월간 점검용. 점검용 계약 1건을 만들고 서명까지 저장해 본 뒤 결과를 출력):
    python3 scripts/contract_link.py --selftest

이렇게 만든 링크는 을 서명이 없는 상태(origin=claude)로 저장됩니다.
고객이 서명하면 관리자 화면(/admin/contracts/)에 "확정 필요"로 뜨고,
회계사가 조건을 확인한 뒤 을 서명을 넣어 확정합니다.
"""
import argparse, json, re, secrets, sys, urllib.request, urllib.error, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def config():
    text = (ROOT / "_config.yml").read_text(encoding="utf-8")
    get = lambda k: re.search(r'^\s*%s:\s*"([^"]+)"' % k, text, re.M).group(1)
    return get("projectId"), get("apiKey"), get("url")


PROJECT, KEY, SITE = config()
DOCS = f"projects/{PROJECT}/databases/(default)/documents"
BASE = f"https://firestore.googleapis.com/v1/{DOCS}"


def call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + "key=" + KEY, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def fv(v):
    if v is None: return {"nullValue": None}
    if isinstance(v, bool): return {"booleanValue": v}
    if isinstance(v, int): return {"integerValue": str(v)}
    if isinstance(v, dict): return {"mapValue": {"fields": {k: fv(x) for k, x in v.items()}}}
    return {"stringValue": str(v)}


def create(fee, type_="bookkeeping", payday=26, name="", cms=True, insurance=False, prefill=None):
    token = secrets.token_urlsafe(24)
    doc = {"status": "sent", "signedAt": None, "type": type_, "fee": int(fee), "payDay": int(payday),
           "docs": {"cms": bool(cms), "insurance": bool(insurance)}, "clientName": name[:60],
           "bank": {"holder": "", "name": "", "account": ""}, "eulSign": "", "origin": "claude"}
    prefill = {k: v for k, v in (prefill or {}).items() if v}
    if prefill:
        doc["prefill"] = prefill
    write = {"update": {"name": f"{DOCS}/contracts/{token}", "fields": {k: fv(v) for k, v in doc.items()}},
             "currentDocument": {"exists": False},
             "updateTransforms": [{"fieldPath": "created", "setToServerValue": "REQUEST_TIME"}]}
    code, res = call("POST", BASE + ":commit", {"writes": [write]})
    return code, res, token


def explain(code, res):
    msg = (res.get("error") or {}).get("message", "")
    if code == 403:
        return ("Firestore 보안 규칙이 최신이 아닙니다. Firebase 콘솔 > Firestore > 규칙 탭에 "
                "저장소의 firestore.rules 전체를 붙여넣고 게시해야 합니다. (" + msg + ")")
    return f"HTTP {code}: {msg}"


def selftest():
    ok = True
    def step(label, passed, detail=""):
        nonlocal ok
        ok = ok and passed
        print(("통과 " if passed else "실패 ") + label + (" - " + detail if detail and not passed else ""))

    code, res, token = create(110000, name="[자동점검] 삭제하셔도 됩니다")
    step("1. 링크 생성", code == 200, explain(code, res))
    if code != 200:
        return False
    code, res = call("GET", f"{BASE}/contracts/{token}")
    step("2. 링크로 계약 조건 읽기", code == 200 and res["fields"]["status"]["stringValue"] == "sent", explain(code, res))
    code, res = call("GET", f"{BASE}/contracts?pageSize=1")
    step("3. 계약 목록은 외부에서 볼 수 없음", code == 403, f"HTTP {code}")

    sub = {"v": "selftest", "signedAtClient": "selftest", "terms": {"fee": 110000},
           "form": {"company": "[자동점검] 삭제하셔도 됩니다", "ceo": "점검"}, "sigs": {"main": "selftest"},
           "agree": {"contract": True}, "hash": "0" * 64, "ua": "contract_link.py selftest"}
    writes = [
        {"update": {"name": f"{DOCS}/contract_submissions/{token}", "fields": {k: fv(v) for k, v in sub.items()}},
         "currentDocument": {"exists": False},
         "updateTransforms": [{"fieldPath": "created", "setToServerValue": "REQUEST_TIME"}]},
        {"update": {"name": f"{DOCS}/contracts/{token}",
                    "fields": {"status": fv("signed"), "clientName": fv("[자동점검] 삭제하셔도 됩니다")}},
         "updateMask": {"fieldPaths": ["status", "clientName"]},
         "updateTransforms": [{"fieldPath": "signedAt", "setToServerValue": "REQUEST_TIME"}]},
    ]
    code, res = call("POST", BASE + ":commit", {"writes": writes})
    step("4. 서명 저장", code == 200, explain(code, res))
    code, res = call("GET", f"{BASE}/contracts/{token}")
    step("5. 상태가 서명 완료로 바뀜", code == 200 and res["fields"]["status"]["stringValue"] == "signed", explain(code, res))
    code, res = call("GET", f"{BASE}/contract_submissions/{token}")
    step("6. 서명본은 외부에서 읽을 수 없음", code == 403, f"HTTP {code}")
    code, res = call("POST", BASE + ":commit", {"writes": writes})
    step("7. 같은 계약에 다시 서명할 수 없음", code != 200, f"HTTP {code}")
    code, res = call("POST", BASE + ":commit", {"writes": [
        {"update": {"name": f"{DOCS}/contracts/{token}", "fields": {"fee": fv(1)}}, "updateMask": {"fieldPaths": ["fee"]}}]})
    step("8. 외부에서 계약 조건을 바꿀 수 없음", code == 403, f"HTTP {code}")
    print("점검용 계약: 관리자 화면 목록의 '[자동점검] 삭제하셔도 됩니다' 항목 (삭제 가능)")
    return ok


def main():
    ap = argparse.ArgumentParser(description="전자계약 서명 링크 만들기")
    ap.add_argument("--fee", type=int, help="월 보수 (부가세 별도, 원)")
    ap.add_argument("--type", choices=["bookkeeping", "advisory"], default="bookkeeping", help="기장대리 / 세무고문")
    ap.add_argument("--payday", type=int, default=26, help="매월 지급일")
    ap.add_argument("--name", default="", help="거래처명 (미리 채움, 선택)")
    ap.add_argument("--ceo", default="", help="대표자명")
    ap.add_argument("--bizno", default="", help="사업자등록번호 (숫자 10자리)")
    ap.add_argument("--corpno", default="", help="법인등록번호 (숫자 13자리, 법인만)")
    ap.add_argument("--address", default="", help="사업장 주소")
    ap.add_argument("--phone", default="", help="휴대폰 번호")
    ap.add_argument("--email", default="", help="이메일")
    ap.add_argument("--bizkind", default="", help="업태·종목 (보험 위탁서의 사업의 종류)")
    ap.add_argument("--no-cms", action="store_true", help="CMS 출금이체신청서 제외")
    ap.add_argument("--insurance", action="store_true", help="보험사무대행기관 사무위탁서 포함")
    ap.add_argument("--selftest", action="store_true", help="동작 점검")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if not a.fee or not (10000 <= a.fee <= 10000000) or not (1 <= a.payday <= 31):
        ap.error("--fee 는 10,000-10,000,000 사이, --payday 는 1-31 사이여야 합니다.")
    num = lambda v: re.sub(r"\D", "", v)
    pre = {"ceo": a.ceo.strip()[:30], "bizno": num(a.bizno), "corpno": num(a.corpno), "address": a.address.strip()[:150],
           "phone": num(a.phone), "email": a.email.strip()[:80], "insBizKind": a.bizkind.strip()[:40]}
    if pre["bizno"] and len(pre["bizno"]) != 10:
        ap.error("--bizno 는 숫자 10자리여야 합니다.")
    if pre["corpno"] and len(pre["corpno"]) != 13:
        ap.error("--corpno 는 숫자 13자리여야 합니다.")
    if len(pre["phone"]) > 11:
        ap.error("--phone 은 숫자 11자리 이하여야 합니다.")
    code, res, token = create(a.fee, a.type, a.payday, a.name, not a.no_cms, a.insurance, pre)
    if code != 200:
        sys.exit("링크를 만들지 못했습니다. " + explain(code, res))
    print(f"{SITE}/sign/?c={token}")


if __name__ == "__main__":
    main()
