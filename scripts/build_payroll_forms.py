#!/usr/bin/env python3
"""급여대장·급여명세서 엑셀 양식 생성 (assets/files/payroll-ledger-payslip.xlsx).

임금명세서는 법정 서식이 없어 근로기준법 시행령 제27조의2의 기재사항을 담은 자체 양식으로 만든다.
급여대장은 근로기준법 제48조 제1항, 시행령 제27조 제1항의 임금대장 기재사항을 열로 둔다.
세액·보험료는 계산하지 않고 입력란으로 둔다(요율은 해마다 바뀐다).
"""
import pathlib
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter as L

OUT = pathlib.Path(__file__).resolve().parent.parent / "assets" / "files" / "payroll-ledger-payslip.xlsx"
thin = Side(style="thin", color="999999")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
HEAD = PatternFill("solid", fgColor="E8EEF5")
SUM = PatternFill("solid", fgColor="F5F0E6")
C = Alignment(horizontal="center", vertical="center", wrap_text=True)
NUM = "#,##0"


def cell(ws, ref, v=None, bold=False, fill=None, align=C, fmt=None):
    c = ws[ref]
    if v is not None:
        c.value = v
    c.font = Font(name="맑은 고딕", size=10, bold=bold)
    c.border = BOX
    c.alignment = align
    if fill:
        c.fill = fill
    if fmt:
        c.number_format = fmt
    return c


wb = Workbook()

# 안내
ws = wb.active
ws.title = "안내"
lines = [
    ("급여대장·급여명세서 양식", True),
    ("", False),
    ("1. '급여대장' 시트에 직원별 지급·공제 내역을 한 줄씩 적습니다. 합계와 차인지급액은 자동 계산됩니다.", False),
    ("2. '급여명세서' 시트의 '대장 행 번호'에 급여대장의 번호를 넣으면 그 직원의 명세서가 채워집니다.", False),
    ("3. 소득세는 근로소득 간이세액표(소득세법 시행령 별표 2), 4대 보험료는 그해 요율로 계산해 직접 입력합니다.", False),
    ("4. 계산방법 칸에는 연장·야간·휴일근로 시간 수와 산식을 적습니다(예: 연장 10시간 x 통상시급 x 1.5).", False),
    ("", False),
    ("근거", True),
    ("- 임금대장: 근로기준법 제48조 제1항, 같은 법 시행령 제27조 제1항", False),
    ("- 임금명세서 기재사항: 근로기준법 제48조 제2항, 같은 법 시행령 제27조의2", False),
    ("- 임금명세서는 법정 서식이 없습니다. 이 양식은 법정 기재사항을 담은 예시입니다.", False),
    ("- 임금대장 법정 서식(근로기준법 시행규칙 별지 제17호서식)은 국가법령정보센터에서 받을 수 있습니다.", False),
    ("", False),
    ("www.ccrnd.com 자료실", False),
]
for i, (t, b) in enumerate(lines, 1):
    ws.cell(row=i, column=1, value=t).font = Font(name="맑은 고딕", size=14 if i == 1 else 10, bold=b)
ws.column_dimensions["A"].width = 110

# 급여대장
ws = wb.create_sheet("급여대장")
ws["A1"] = "급여대장 (임금대장)"
ws["A1"].font = Font(name="맑은 고딕", size=14, bold=True)
ws["A2"] = "귀속:        년    월      지급일:        년    월    일      사업장명:"
ws["A2"].font = Font(name="맑은 고딕", size=10)
cols = [
    ("번호", 5), ("성명", 9), ("생년월일", 11), ("사원번호", 9), ("입사일", 11), ("종사 업무", 11),
    ("근로일수", 7), ("근로시간", 7), ("연장근로\n시간", 7), ("야간근로\n시간", 7), ("휴일근로\n시간", 7),
    ("기본급", 11), ("연장근로\n수당", 10), ("야간근로\n수당", 10), ("휴일근로\n수당", 10), ("식대", 9), ("가족수당", 9),
    ("그 밖의\n수당", 10), ("상여금", 10), ("지급 합계", 12),
    ("소득세", 10), ("지방소득세", 9), ("국민연금", 10), ("건강보험", 10), ("장기요양\n보험", 9), ("고용보험", 9),
    ("그 밖의\n공제", 9), ("공제 합계", 12), ("차인지급액", 12),
]
HR, FIRST, N = 4, 5, 20
for i, (name, w) in enumerate(cols, 1):
    cell(ws, "%s%d" % (L(i), HR), name, bold=True, fill=HEAD)
    ws.column_dimensions[L(i)].width = w
ws.row_dimensions[HR].height = 32
pay0, pay1, tot, ded0, ded1, dtot, net = 12, 19, 20, 21, 27, 28, 29
for r in range(FIRST, FIRST + N):
    for i in range(1, len(cols) + 1):
        cell(ws, "%s%d" % (L(i), r), fmt=NUM if i >= 7 else None)
    ws.cell(row=r, column=1, value=r - FIRST + 1)
    cell(ws, "%s%d" % (L(tot), r), "=SUM(%s%d:%s%d)" % (L(pay0), r, L(pay1), r), fill=SUM, fmt=NUM)
    cell(ws, "%s%d" % (L(dtot), r), "=SUM(%s%d:%s%d)" % (L(ded0), r, L(ded1), r), fill=SUM, fmt=NUM)
    cell(ws, "%s%d" % (L(net), r), "=%s%d-%s%d" % (L(tot), r, L(dtot), r), fill=SUM, fmt=NUM)
TR = FIRST + N
for i in range(1, len(cols) + 1):
    v = "합계" if i == 1 else ("=SUM(%s%d:%s%d)" % (L(i), FIRST, L(i), TR - 1) if i >= 7 else None)
    cell(ws, "%s%d" % (L(i), TR), v, bold=True, fill=SUM, fmt=NUM if i >= 7 else None)
ws.freeze_panes = "C5"
ws.page_setup.orientation = "landscape"
ws.page_setup.fitToWidth = 1
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_setup.fitToHeight = 0

# 급여명세서
ws = wb.create_sheet("급여명세서")
for col, w in zip("ABCDEF", (16, 16, 22, 16, 16, 22)):
    ws.column_dimensions[col].width = w
ws.merge_cells("A1:F1")
ws["A1"] = "급여명세서 (임금명세서)"
ws["A1"].font = Font(name="맑은 고딕", size=14, bold=True)
ws["A1"].alignment = C
ws["A2"] = "대장 행 번호"
ws["B2"] = 1
ws["C2"] = "<- 급여대장의 번호를 입력"
for ref in ("A2", "B2", "C2"):
    ws[ref].font = Font(name="맑은 고딕", size=9, color="666666")


def look(col):  # 급여대장에서 번호로 찾기
    return '=IFERROR(INDEX(급여대장!$%s$%d:$%s$%d,MATCH($B$2,급여대장!$A$%d:$A$%d,0)),"")' % (L(col), FIRST, L(col), TR - 1, FIRST, TR - 1)


info = [("성명", look(2), "생년월일", look(3)), ("사원번호", look(4), "임금지급일", None), ("사업장명", None, "귀속 연월", None)]
r = 4
for a, av, b, bv in info:
    cell(ws, "A%d" % r, a, bold=True, fill=HEAD)
    ws.merge_cells("B%d:C%d" % (r, r)); cell(ws, "B%d" % r, av); cell(ws, "C%d" % r)
    cell(ws, "D%d" % r, b, bold=True, fill=HEAD)
    ws.merge_cells("E%d:F%d" % (r, r)); cell(ws, "E%d" % r, bv); cell(ws, "F%d" % r)
    r += 1
r += 1
for i, h in enumerate(["지급 항목", "금액", "계산방법", "공제 항목", "금액", "비고"]):
    cell(ws, "%s%d" % ("ABCDEF"[i], r), h, bold=True, fill=HEAD)
r += 1
pays = [("기본급", 12), ("연장근로수당", 13), ("야간근로수당", 14), ("휴일근로수당", 15), ("식대", 16), ("가족수당", 17), ("그 밖의 수당", 18), ("상여금", 19)]
deds = [("소득세", 21), ("지방소득세", 22), ("국민연금", 23), ("건강보험", 24), ("장기요양보험", 25), ("고용보험", 26), ("그 밖의 공제", 27), (None, None)]
start = r
for (pn, pc), (dn, dc) in zip(pays, deds):
    cell(ws, "A%d" % r, pn); cell(ws, "B%d" % r, look(pc), fmt=NUM); cell(ws, "C%d" % r)
    cell(ws, "D%d" % r, dn); cell(ws, "E%d" % r, look(dc) if dc else None, fmt=NUM); cell(ws, "F%d" % r)
    r += 1
cell(ws, "A%d" % r, "지급 합계 (임금 총액)", bold=True, fill=SUM); cell(ws, "B%d" % r, "=SUM(B%d:B%d)" % (start, r - 1), bold=True, fill=SUM, fmt=NUM); cell(ws, "C%d" % r, fill=SUM)
cell(ws, "D%d" % r, "공제 합계", bold=True, fill=SUM); cell(ws, "E%d" % r, "=SUM(E%d:E%d)" % (start, r - 1), bold=True, fill=SUM, fmt=NUM); cell(ws, "F%d" % r, fill=SUM)
tr = r
r += 1
ws.merge_cells("A%d:D%d" % (r, r))
cell(ws, "A%d" % r, "실지급액 (지급 합계 - 공제 합계)", bold=True, fill=SUM)
for c_ in "BCD":
    cell(ws, "%s%d" % (c_, r), fill=SUM)
ws.merge_cells("E%d:F%d" % (r, r))
cell(ws, "E%d" % r, "=B%d-E%d" % (tr, tr), bold=True, fill=SUM, fmt=NUM); cell(ws, "F%d" % r, fill=SUM)
r += 2
for a, col in (("근로일수", 7), ("총 근로시간", 8), ("연장근로시간", 9), ("야간근로시간", 10), ("휴일근로시간", 11)):
    cell(ws, "A%d" % r, a, bold=True, fill=HEAD); cell(ws, "B%d" % r, look(col), fmt=NUM)
    r += 1
r += 1
ws["A%d" % r] = "근로기준법 제48조 제2항, 같은 법 시행령 제27조의2에 따른 임금명세서입니다."
ws["A%d" % r].font = Font(name="맑은 고딕", size=9, color="666666")
ws.page_setup.fitToWidth = 1
ws.sheet_properties.pageSetUpPr.fitToPage = True

wb.save(OUT)
print("saved", OUT)
