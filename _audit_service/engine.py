"""Deterministic tie-outs for one entity, one reporting period, and KRW amounts."""
import csv
import datetime as dt
import io
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

if __package__:
    from .standards import standard_checks
else:
    from standards import standard_checks

FS_HEADERS = ("분류", "계정코드", "계정명", "기초잔액", "기말잔액·당기금액")
JOURNAL_HEADERS = ("전표일자", "전표번호", "계정코드", "차변", "대변", "분개구분")
SHEETS = {"fs": ("재무제표", FS_HEADERS), "journal": ("분개장", JOURNAL_HEADERS)}
# Only equivalents whose meaning is unambiguous in these input tables are listed.
HEADER_ALIASES = {
    "분류": ("계정분류", "계정구분"),
    "계정코드": ("계정과목코드",),
    "계정명": ("계정과목명", "계정과목"),
    "기초잔액": ("전기말잔액", "기초금액"),
    "기말잔액·당기금액": ("기말잔액/당기금액", "기말잔액(당기금액)", "기말잔액또는당기금액"),
    "전표일자": ("전표일", "분개일자"),
    "전표번호": ("전표No.", "전표No", "전표일련번호"),
    "차변": ("차변금액",),
    "대변": ("대변금액",),
    "분개구분": ("분개유형",),
}
CATEGORIES = {"자산", "부채", "자본", "수익", "비용"}
BS = {"자산", "부채", "자본"}
DEBIT_CATEGORIES = {"자산", "비용"}
ENTRY_TYPES = {"일반", "손익대체", "기초이월", "미확인"}
MAX_FILE_SIZE = 8 * 1024 * 1024
MAX_UNPACKED = 32 * 1024 * 1024
MAX_ROWS = {"fs": 5_000, "journal": 10_000}
MAX_EXAMPLES = 15
INTEGER = re.compile(r"[+-]?(?:[0-9]{1,15}|[0-9]{1,3}(?:,[0-9]{3}){1,4})")


@dataclass(frozen=True)
class Account:
    group: str
    name: str
    opening: int | None
    reported: int
    ref: str


@dataclass(frozen=True)
class Entry:
    date: dt.date
    voucher: str
    code: str
    debit: int
    credit: int
    entry_type: str
    ref: str


def _date(value, location):
    if isinstance(value, dt.datetime) and value.time() == dt.time():
        return value.date()
    if type(value) is dt.date:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value.strip()):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise ValueError(f"{location}: 실제 날짜를 YYYY-MM-DD 형식으로 입력해 주세요.")


def _empty(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _amount(value, location, *, missing=None):
    if _empty(value):
        return missing
    if type(value) is float and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if not INTEGER.fullmatch(text):
        raise ValueError(f"{location}: 금액은 15자리 이내의 원 단위 정수로 입력해 주세요.")
    return int(text.replace(",", ""))


def _label(value, location, maximum=100):
    if _empty(value) or not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError(f"{location}: 문자나 숫자로 값을 입력해 주세요.")
    text = str(value).strip()
    if len(text) > maximum or any(ord(char) < 32 for char in text):
        raise ValueError(f"{location}: 한 줄에 {maximum}자 이내로 입력해 주세요.")
    return text


def _validate_zip(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        if (len(members) > 200 or sum(item.file_size for item in members) > MAX_UNPACKED
                or len({item.filename for item in members}) != len(members)):
            raise ValueError("통합문서 구조 또는 압축 해제 크기가 허용 범위를 초과합니다.")
        for item in members:
            name = item.filename.lower()
            if (item.flag_bits & 1 or name.endswith(".bin") or "/externallinks/" in name
                    or item.file_size > 500 * max(1, item.compress_size)):
                raise ValueError("암호화·매크로·외부 연결 또는 고압축 통합문서는 처리할 수 없습니다.")
            if name.endswith((".xml", ".rels")):
                # Only UTF-8 compatible XML is supported. Never parse DTDs.
                with archive.open(item) as stream:
                    tail = b""
                    while chunk := stream.read(65536):
                        part = tail + chunk.upper()
                        if b"\x00" in part or b"<!DOCTYPE" in part or b"<!ENTITY" in part:
                            raise ValueError("이 통합문서의 XML 형식은 지원되지 않습니다.")
                        tail = part[-12:]


def _workbook_rows(data, kind):
    title, headers = SHEETS[kind]
    _validate_zip(data)
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        usable = [name for name in book.sheetnames if name != "작성안내"]
        if len(usable) != 1:
            raise ValueError(f"입력 시트 하나만 포함해 주세요. '{title}' 표준 양식을 사용할 수 있습니다.")
        sheet = book[usable[0]]
        if sheet.sheet_state != "visible":
            raise ValueError("입력 시트는 표시 상태여야 합니다.")
        if (sheet.max_column and sheet.max_column > len(headers)) or (
                sheet.max_row and sheet.max_row > MAX_ROWS[kind] + 1):
            raise ValueError(f"표준 입력 열과 데이터 최대 {MAX_ROWS[kind]:,}행을 확인해 주세요.")
        sheet.reset_dimensions()  # Do not trust an artificially small declared used range.
        for row in sheet.iter_rows():
            if len(row) > len(headers):
                raise ValueError("입력 시트의 열 수가 표준 양식과 다릅니다.")
            if any(cell.data_type in {"f", "e"} for cell in row):
                raise ValueError("입력 시트에 수식 또는 셀 오류가 있습니다. 계산된 값을 붙여 넣어 주세요.")
            yield sheet.title, [cell.value for cell in row]
    finally:
        book.close()


def _csv_rows(data, title):
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            decoded = data.decode("cp949")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV는 UTF-8 또는 CP949 인코딩으로 저장해 주세요.") from exc
    if "\x00" in decoded:
        raise ValueError("CSV에 처리할 수 없는 문자가 있습니다.")
    for row in csv.reader(io.StringIO(decoded, newline=""), strict=True):
        yield f"{title} CSV", row


def _header_key(text):
    if not isinstance(text, str) or len(text) > 128:
        return ""
    return "".join(unicodedata.normalize("NFKC", text).split()).casefold()


def _column_positions(first_row, headers, title):
    aliases = {_header_key(label): canonical for canonical in headers
               for label in (canonical, *HEADER_ALIASES[canonical])}
    order = []
    for raw_title in first_row:
        canonical = aliases.get(_header_key(raw_title))
        if canonical is None:
            raise ValueError(f"{title} 1행에 지원하지 않는 제목이 있습니다. 표준 입력 열: {', '.join(headers)}")
        if canonical in order:
            raise ValueError(f"{title} 1행에 같은 의미의 '{canonical}' 열이 중복됩니다.")
        order.append(canonical)
    missing = [name for name in headers if name not in order]
    if missing:
        raise ValueError(f"{title} 1행에 필요한 열이 없습니다: {', '.join(missing)}")
    return [order.index(name) for name in headers]


def _input_rows(data, filename, kind):
    if not data or len(data) > MAX_FILE_SIZE:
        raise ValueError("각 파일은 0바이트보다 크고 8MB 이하여야 합니다.")
    extension = Path(filename).suffix.lower()
    title, headers = SHEETS[kind]
    if extension not in {".xlsx", ".csv"}:
        raise ValueError(f"{title}: XLSX 또는 CSV 파일을 제출해 주세요.")
    rows = _workbook_rows(data, kind) if extension == ".xlsx" else _csv_rows(data, title)
    try:
        first = next(rows, None)
        if first is None:
            raise ValueError(f"{title}의 1행에 표준 양식의 열 제목을 입력해 주세요.")
        positions = _column_positions(first[1], headers, title)
        count = 0
        for number, (sheet, row) in enumerate(rows, 2):
            if number > MAX_ROWS[kind] + 1:
                raise ValueError(f"{title}는 최대 {MAX_ROWS[kind]:,}행까지 처리할 수 있습니다.")
            if all(_empty(value) for value in row):
                continue
            if len(row) > len(headers):
                raise ValueError(f"{sheet} {number}행에 표준 양식 이외의 열이 있습니다.")
            count += 1
            padded = row + [None] * (len(headers) - len(row))
            yield f"{sheet} {number}행", [padded[index] for index in positions]
        if not count:
            raise ValueError(f"{title}의 입력 시트에 데이터 행을 추가해 주세요.")
    except ValueError:
        raise
    except Exception as exc:
        # openpyxl can also raise low-level archive, XML, codec and indexing errors.
        raise ValueError(f"{title} 파일을 읽을 수 없습니다. 표준 XLSX 또는 CSV로 다시 저장해 주세요.") from exc
    finally:
        rows.close()


def _accounts(data, filename):
    accounts = {}
    for ref, (group, raw_code, name, opening, reported) in _input_rows(data, filename, "fs"):
        group = _label(group, ref)
        if group not in CATEGORIES:
            raise ValueError(f"{ref}: 분류는 자산·부채·자본·수익·비용 중 하나여야 합니다.")
        code = _label(raw_code, ref, 64)
        if code in accounts:
            raise ValueError(f"{ref}: {code} 계정코드가 중복됩니다. 합계행을 제외하고 계정별 한 행을 제출해 주세요.")
        amount = _amount(reported, ref)
        if amount is None:
            raise ValueError(f"{ref}: 기말잔액 또는 당기금액이 비어 있습니다.")
        opening = _amount(opening, ref)
        if group not in BS and opening not in {None, 0}:
            raise ValueError(f"{ref}: 수익·비용에는 당기금액을 입력하고 기초는 비워 주세요.")
        accounts[code] = Account(group, _label(name, ref), opening, amount, ref)
    return accounts


def _entries(data, filename):
    for ref, (date, voucher, code, raw_debit, raw_credit, entry_type) in _input_rows(data, filename, "journal"):
        if _empty(raw_debit) and _empty(raw_credit):
            raise ValueError(f"{ref}: 차변과 대변이 모두 비어 있습니다.")
        debit = _amount(raw_debit, ref, missing=0)
        credit = _amount(raw_credit, ref, missing=0)
        entry_type = "미확인" if _empty(entry_type) else _label(entry_type, ref)
        if entry_type not in ENTRY_TYPES:
            raise ValueError(f"{ref}: 분개구분은 일반·손익대체·기초이월·미확인 중 하나여야 합니다.")
        yield Entry(_date(date, ref), _label(voucher, ref, 64), _label(code, ref, 64), debit, credit, entry_type, ref)


def _finding(title, status, evidence, next_step):
    return dict(title=title, status=status, evidence=evidence, next_step=next_step)


def _show(items):
    displayed = " / ".join(items[:MAX_EXAMPLES])
    if len(items) > MAX_EXAMPLES:
        displayed += f" / 이외 {len(items) - MAX_EXAMPLES:,}건"
    return displayed


def _balance_sheet(accounts):
    totals = Counter()
    references = defaultdict(list)
    for account in accounts.values():
        totals[account.group] += account.reported
        references[account.group].append(account.ref)
    missing = sorted(BS - totals.keys())
    if missing:
        return _finding("재무상태표 등식", "자료 부족", f"누락 분류: {', '.join(missing)}.",
                        "재무상태표 계정별 기말잔액과 분류를 확인해 주세요.")
    gap = totals["자산"] - totals["부채"] - totals["자본"]
    sources = " / ".join(f"{group} {len(references[group])}계정 (첫 행: {references[group][0]})"
                         for group in ("자산", "부채", "자본"))
    return _finding("재무상태표 등식", "차이 발견" if gap else "일치",
                    f"자산 {totals['자산']:,}원 − 부채 {totals['부채']:,}원 − 자본 {totals['자본']:,}원 = {gap:,}원. {sources}.",
                    "계정 누락, 차감계정 부호, 자본의 당기손익 반영 여부를 확인해 주세요." if gap
                    else "제출한 계정의 분류별 합계와 결산 재무제표를 함께 보관해 주세요.")


def analyze(fs: bytes, fs_name: str, journal: bytes, journal_name: str, start: str, end: str) -> dict:
    begin, finish = _date(start, "시작일"), _date(end, "종료일")
    if begin > finish:
        raise ValueError("시작일이 종료일보다 늦습니다.")
    accounts = _accounts(fs, fs_name)
    vouchers = defaultdict(lambda: [0, 0, ""])
    by_code = defaultdict(list)
    outside = []
    total_entries = 0
    for entry in _entries(journal, journal_name):
        total_entries += 1
        if not begin <= entry.date <= finish:
            outside.append(f"{entry.ref} ({entry.date}, 전표 {entry.voucher})")
            continue
        debit_credit = vouchers[(entry.date, entry.voucher)]
        debit_credit[0] += entry.debit
        debit_credit[1] += entry.credit
        if not debit_credit[2]:
            debit_credit[2] = entry.ref
        by_code[entry.code].append(entry)
    if not vouchers:
        raise ValueError("점검 기간에 해당하는 분개장 행이 없습니다. 기간과 파일을 확인해 주세요.")
    findings = [_balance_sheet(accounts)]
    differences = [f"{date} 전표 {voucher} ({ref} 등): 차변 {dr:,}원, 대변 {cr:,}원, 차이 {dr-cr:,}원"
                   for (date, voucher), (dr, cr, ref) in vouchers.items() if dr != cr]
    findings.append(_finding(
        "전표별 차변·대변", "차이 발견" if differences else "일치",
        f"기간 내 전표 {len(vouchers):,}건 중 차이 {len(differences):,}건. " + _show(differences),
        "표시된 전표의 모든 분개행을 원장과 대조해 누락이나 금액 차이를 확인해 주세요."
        if differences else "전표 번호가 같은 별도 장부나 사업장이 섞여 있지 않은지 확인해 주세요."))
    if outside:
        findings.append(_finding("점검 기간 밖 분개", "확인 필요",
                                 f"총 {len(outside):,}행을 금액 검사에서 제외했습니다. " + _show(outside),
                                 "분개장의 조회 기간과 신청 기간을 확인해 주세요."))
    unmapped = [f"{code} ({rows[0].ref} 등 {len(rows):,}행)" for code, rows in by_code.items() if code not in accounts]
    if unmapped:
        findings.append(_finding("재무제표 계정 매핑", "자료 부족",
                                 f"재무제표에 연결되지 않은 분개장 계정 {len(unmapped):,}개. " + _show(unmapped),
                                 "기말 0원 계정을 포함하여 재무제표 계정코드와 분개장 계정코드를 맞춰 주세요."))

    for bs, title in [(True, "재무상태표 계정별 기초·변동·기말 대사"), (False, "손익계산서 계정별 당기금액 대사")]:
        unequal, limited = [], []
        tested = 0
        for code, account in accounts.items():
            if (account.group in BS) != bs:
                continue
            rows = by_code.get(code, [])
            label = f"{account.name}({code}, {account.ref})"
            if bs and account.opening is None:
                limited.append(f"{label} 기초잔액 없음")
                continue
            if not rows:
                limited.append(f"{label} 대응 분개 없음")
                continue
            unclassified = next((row for row in rows if row.entry_type == "미확인"), None)
            if unclassified:
                limited.append(f"{label} {unclassified.ref} 분개구분 미확인")
                continue
            relevant = [row for row in rows if row.entry_type != "기초이월" and (bs or row.entry_type != "손익대체")]
            movement = sum(row.debit - row.credit for row in relevant)
            if account.group not in DEBIT_CATEGORIES:
                movement = -movement
            expected = (account.opening if bs else 0) + movement
            tested += 1
            if expected != account.reported:
                src = relevant[0].ref + f" 등 {len(relevant)}행" if relevant else "집계 대상 전표 0행"
                calc = f"기초 {account.opening:,}원, 당기 변동 {movement:,}원" if bs else f"당기 순액 {movement:,}원"
                unequal.append(f"{label} {src}: {calc}, 산출 {expected:,}원, 재무제표 {account.reported:,}원, "
                               f"차이(재무제표−산출) {account.reported-expected:,}원")
        status = "차이 발견" if unequal else ("일부 점검" if tested and limited else ("일치" if tested else "자료 부족"))
        findings.append(_finding(title, status, f"대사 {tested:,}계정, 차이 {len(unequal):,}계정, "
                                 f"미점검 {len(limited):,}계정. " + _show(unequal + limited),
                                 "차이·미점검 계정은 계정별 원장, 기초잔액 및 결산대체 내역으로 확인해 주세요."
                                 if unequal or limited or not tested else "제출한 계정과 기간 내 분개 기준으로 대사됐습니다."))
    account_facts = [
        {"code": code, "name": account.name, "closing": account.reported, "source": account.ref, "group": account.group}
        for code, account in accounts.items()
    ]
    journal_facts = [
        {"date": entry.date, "voucher": entry.voucher, "code": entry.code, "debit": entry.debit,
         "credit": entry.credit, "kind": entry.entry_type, "source": entry.ref}
        for rows in by_code.values() for entry in rows
    ]
    findings.extend(standard_checks(account_facts, journal_facts, finish))
    coverage = [
        "일반기업회계기준 관련 증빙 요청은 계정의 분류와 명칭으로 대상을 식별합니다. "
        "누락되거나 다르게 표시된 계정에는 적용이 제한되며 계약서·채권명세서·재고명세서 등 추가 자료가 필요합니다.",
        f"신청 기간 {begin} ~ {finish}. 재무제표 계정 {len(accounts):,}개, 분개장 {total_entries:,}행 중 "
        f"{total_entries-len(outside):,}행·{len(vouchers):,}전표를 기간 내 전수 집계했습니다.",
        "전표 키는 전표일자와 전표번호입니다. 한 회사·동일 연결범위·단일 장부의 원 단위 자료를 전제로 합니다.",
        "재무상태표는 기초+부호를 적용한 당기 변동과 기말을 비교합니다. 손익은 당기 발생 순액과 비교합니다. "
        "기초이월은 집계에서 제외하고, 손익계정은 손익대체도 제외합니다. 전표 차대 검사는 이월·대체 전표도 포함합니다.",
        "계정별 대사에 필요한 기초잔액·분개유형·대응 분개가 부족하면 미점검으로 표시합니다. "
        f"차이·제외 근거는 점검 항목별 최대 {MAX_EXAMPLES}건을 원본 위치와 함께 표시합니다.",
        "자료의 완전성, 회계정책 선택, 거래 실재성, 매출 귀속, 자산 평가 및 주석 공시는 별도 증빙과 "
        "공인회계사의 판단이 필요합니다. 이 계산 결과는 감사의견이나 검토결론을 제공하지 않습니다."
    ]
    return {"findings": findings, "coverage": coverage}


def template(kind: str) -> bytes:
    if kind not in SHEETS:
        raise ValueError("지원하는 서식은 fs와 journal입니다.")
    name, headers = SHEETS[kind]
    book = Workbook()
    sheet = book.active
    sheet.title = name
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    notes = book.create_sheet("작성안내")
    notes.append([f"{name} 입력 안내"])
    notes.append(["한 회사·같은 회계기간·같은 연결범위 자료를 원 단위로 준비하세요."])
    notes.append(["이 안내의 가상 예시는 계산에서 제외됩니다. 첫 시트 2행부터 값을 붙여 넣으세요."])
    notes.append(["합계·소계·빈 제목행을 제외하고 수식은 값으로 변환하세요. 코드와 전표번호의 앞자리 0은 문자로 보존하세요."])
    notes.append(["열 순서·공백과 일부 동의어(예: 계정과목코드)는 허용됩니다. 개인정보 열·합계 열은 추가하지 마세요."])
    if kind == "fs":
        notes.append(["분류는 자산/부채/자본/수익/비용입니다. 고유 계정코드별 한 줄로 입력하세요."])
        notes.append(["자산·비용은 차변 잔액, 부채·자본·수익은 대변 잔액을 양수로 표시합니다. 차감계정은 음수입니다."])
        notes.append(["재무상태표 계정은 기초잔액과 기말잔액, 손익 계정은 당기금액을 입력하세요. 미확인 기초잔액은 비워 두세요."])
        notes.append(["가상 예시(금액 작성법)"])
        notes.append(headers)
        notes.append(["자산", "0101", "보통예금", 1000000, 1120000])
        notes.append(["수익", "0401", "용역매출", None, 120000])
        col, options = "A", "자산,부채,자본,수익,비용"
    else:
        notes.append(["전표일자와 전표번호의 조합으로 하나의 전표를 식별합니다. 사업장별 번호가 겹치면 접두어를 추가하세요."])
        notes.append(["분개구분은 일반/손익대체/기초이월/미확인입니다. 수익·비용 잔액의 자본 대체만 손익대체로 표시하세요."])
        notes.append(["감가상각 등 결산 수정분개는 일반입니다. 구분이 빈 행은 미확인으로 처리해 해당 계정 대사를 보류합니다."])
        notes.append(["전표 차대는 부호가 있는 원 단위 금액으로 집계합니다. 사용하지 않는 한쪽 금액은 0 또는 빈칸으로 두세요."])
        notes.append(["가상 예시(전표 한 건, 두 행)"])
        notes.append(headers)
        notes.append(["2026-11-30", "0001", "0101", 120000, 0, "일반"])
        notes.append(["2026-11-30", "0001", "0401", 0, 120000, "일반"])
        col, options = "F", "일반,손익대체,기초이월,미확인"
    validation = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True,
                                showErrorMessage=True, error="목록의 값을 선택해 주세요.")
    sheet.add_data_validation(validation)
    validation.add(f"{col}2:{col}{MAX_ROWS[kind]+1}")
    for column in ("B",) if kind == "fs" else ("B", "C"):
        sheet.column_dimensions[column].number_format = "@"
    for idx in range(1, len(headers) + 1):
        sheet.column_dimensions[get_column_letter(idx)].width = 26
    for ws in [sheet, notes]:
        for cell in ws[1]:
            cell.fill = PatternFill("solid", fgColor="163C38")
            cell.font = Font(bold=True, color="FFFFFF")
            cell.alignment = Alignment(vertical="center")
        ws.row_dimensions[1].height = 28
    notes.column_dimensions["A"].width = 112
    for idx in range(2, len(headers) + 1):
        notes.column_dimensions[get_column_letter(idx)].width = 22
    output = io.BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()
