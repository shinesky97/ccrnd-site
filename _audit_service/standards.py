"""Prepare evidence requests for the CPA using mapped Korean GAAP accounts.

The reporting period's standards and the company's facts are confirmed by the
reviewer. Account names and a closing-window selection can only identify
candidates. Their absence is not evidence about compliance.
"""
from datetime import timedelta

RECEIVABLES = {"매출채권", "외상매출금", "받을어음", "단기매출채권", "장기매출채권"}
INVENTORIES = {"재고자산", "상품", "제품", "반제품", "재공품", "원재료", "부재료", "저장품"}
GOODS_REVENUE = {"상품매출", "제품매출", "상품매출액", "제품매출액", "상품판매수익", "제품판매수익"}
STANDARDS = "https://kasb.kifrs.com/"


def evidence_request(title, basis, evidence, next_step):
    return {
        "title": title,
        "status": "증빙 확인 필요",
        "evidence": evidence,
        "next_step": next_step,
        "standard": basis,
        "standard_url": STANDARDS,
    }


def standard_checks(accounts, journal_entries, end):
    accounts = list(accounts)
    findings = []
    goods = {}
    for account in accounts:
        name = "".join(account["name"].split())
        if account["group"] == "수익" and name in GOODS_REVENUE:
            goods[account["code"]] = name
        if account["group"] != "자산" or account["closing"] <= 0:
            continue
        balance = f"{account['source']} · {account['name']}({account['code']}) 기말 {account['closing']:,}원"
        if name in RECEIVABLES:
            basis = "일반기업회계기준 제6장 문단 6.17의2"
            findings.append(evidence_request("매출채권의 회수 가능성", basis, balance,
                f"{basis}. 거래처 코드별 연령표, 결산 후 입금액, 대손충당금 산정 근거를 대조해 회수가 불확실한 채권의 대손추산액을 확인합니다."))
        if name in INVENTORIES:
            basis = "일반기업회계기준 제7장 문단 7.16-7.17"
            findings.append(evidence_request("재고자산의 기말 평가", basis, balance,
                f"{basis}. 품목별 원가, 장기체화 목록, 후속 판매가격, 완성·판매에 필요한 비용을 확인해 장부금액의 감액 필요성을 검토합니다."))

    first_day = end - timedelta(days=6)
    cutoff = [row for row in journal_entries if row["code"] in goods and row["kind"] == "일반"
              and first_day <= row["date"] <= end and row["credit"] > 0]
    if cutoff:
        ranked = sorted(cutoff, key=lambda row: row["credit"], reverse=True)
        refs = [f"{row['source']} · {row['date'].isoformat()} 전표 {row['voucher']} · "
                f"{goods[row['code']]} 대변 {row['credit']:,}원" for row in ranked[:3]]
        basis = "일반기업회계기준 제16장 문단 16.10"
        findings.append(evidence_request("기말 재화 매출의 귀속 시점", basis,
            f"결산일 포함 마지막 7일의 일반 분개 중 재화 매출 대변 {len(cutoff)}행. "
            f"금액순 상위 {len(refs)}행을 표시합니다. " + " / ".join(refs),
            f"{basis}. 해당 전표의 계약 조건과 출고·인도·검수 자료를 대조해 재화의 위험과 보상이 이전된 시점을 판단합니다. "
            "필요하면 다음 기간의 반품·취소 자료를 요청합니다. 표시된 행 이외의 거래까지 결론을 확대하지 않습니다."))
    return findings
