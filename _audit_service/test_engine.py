import csv
import io
import json
import unittest
import zipfile

from openpyxl import load_workbook

if __package__:
    from . import engine
else:
    import engine


def csv_file(headers, rows, encoding="utf-8-sig"):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode(encoding)


def workbook(kind, rows, headers=None):
    book = load_workbook(io.BytesIO(engine.template(kind)))
    if headers is not None:
        for idx, header in enumerate(headers, 1):
            book.active.cell(1, idx, header)
    for row in rows:
        book.active.append(row)
    result = io.BytesIO()
    book.save(result)
    book.close()
    return result.getvalue()


def run_check(fs, je, *, start="2026-01-01", end="2026-12-31"):
    return engine.analyze(csv_file(engine.FS_HEADERS, fs), "재무제표.csv",
                          csv_file(engine.JOURNAL_HEADERS, je, encoding="cp949"), "분개장.csv", start, end)


def finding(result, title):
    return next(row for row in result["findings"] if row["title"] == title)


class EngineTests(unittest.TestCase):
    def setUp(self):
        # 10원 매출과 손익대체가 있는 소형 가상 결산.
        self.fs = [
            ["자산", "0101", "보통예금", 100, 110], ["부채", "0201", "차입금", 0, 0],
            ["자본", "0301", "이익잉여금", 100, 110], ["수익", "0401", "매출", "", 10],
        ]
        self.je = [
            ["2026-01-01", "0001", "0101", 100, "", "기초이월"],
            ["2026-01-01", "0001", "0301", "", 100, "기초이월"],
            ["2026-12-31", "0001", "0101", 10, "", "일반"],
            ["2026-12-31", "0001", "0401", "", 10, "일반"],
            ["2026-12-31", "0002", "0401", 10, "", "손익대체"],
            ["2026-12-31", "0002", "0301", "", 10, "손익대체"],
        ]

    def test_opening_and_income_closings(self):
        result = run_check(self.fs, self.je)
        self.assertEqual(finding(result, "재무상태표 등식")["status"], "일치")
        self.assertEqual(finding(result, "전표별 차변·대변")["status"], "일치")
        self.assertEqual(finding(result, "손익계산서 계정별 당기금액 대사")["status"], "일치")
        bs = finding(result, "재무상태표 계정별 기초·변동·기말 대사")
        self.assertIn("대사 2계정, 차이 0계정, 미점검 1계정", bs["evidence"])
        self.assertIn("차입금", bs["evidence"])
        self.assertIn("3전표", " ".join(result["coverage"]))
        self.assertTrue(json.dumps(result, ensure_ascii=False))

    def test_distinct_dates_do_not_offset_imbalances(self):
        self.je[0][3] = 90
        self.je[2][3] = 20
        self.fs[0][4] = 119
        result = run_check(self.fs, self.je)
        slips = finding(result, "전표별 차변·대변")["evidence"]
        self.assertIn("차이 2건", slips)
        self.assertIn("분개장 CSV 2행", slips)
        self.assertIn("분개장 CSV 4행", slips)
        self.assertIn("9원", finding(result, "재무상태표 등식")["evidence"])
        self.assertIn("차이(재무제표−산출) -1원", finding(result, "재무상태표 계정별 기초·변동·기말 대사")["evidence"])

    def test_gaps_and_outside_period_marked(self):
        self.fs[0][3] = ""
        self.je[3][5] = ""
        self.je.append(["2027-01-01", "100", "0401", 0, 10, "일반"])
        self.je.append(["2026-01-01", "999", "X9", 0, 0, "일반"])
        result = run_check(self.fs, self.je)
        self.assertIn("기초잔액 없음", finding(result, "재무상태표 계정별 기초·변동·기말 대사")["evidence"])
        self.assertEqual(finding(result, "손익계산서 계정별 당기금액 대사")["status"], "자료 부족")
        self.assertIn("X9", finding(result, "재무제표 계정 매핑")["evidence"])
        self.assertIn("2027-01-01", finding(result, "점검 기간 밖 분개")["evidence"])

    def test_contra_account_sign(self):
        self.fs.extend([["자산", "0199", "감가상각누계액", -10, -15], ["비용", "0610", "감가상각비", "", 5]])
        self.je.extend([["2026-12-29", "X", "0610", 5, "", "일반"], ["2026-12-29", "X", "0199", "", 5, "일반"]])
        result = run_check(self.fs, self.je)
        self.assertIn("대사 3계정, 차이 0계정", finding(result, "재무상태표 계정별 기초·변동·기말 대사")["evidence"])

    def test_template_has_no_example_data_and_round_trips(self):
        for kind in ("fs", "journal"):
            bk = load_workbook(io.BytesIO(engine.template(kind)), read_only=True)
            self.assertEqual(bk.active.max_row, 1)
            self.assertIn("작성안내", bk.sheetnames)
            bk.close()
        result = engine.analyze(workbook("fs", self.fs), "입력.XLSX", workbook("journal", self.je),
                                "분개.xlsx", "2026-01-01", "2026-12-31")
        self.assertEqual(finding(result, "전표별 차변·대변")["status"], "일치")
        with self.assertRaisesRegex(ValueError, "수식"):
            self.fs[0][4] = "=SUM(110)"
            engine.analyze(workbook("fs", self.fs), "재무.xlsx", workbook("journal", self.je), "분개.xlsx",
                           "2026-01-01", "2026-12-31")

    def test_rejects_bad_dates_unsupported_amounts_and_duplicate_codes(self):
        for val in ("", "1,00", "1.5", "1e10", "NaN", "1" * 16, "=1+1"):
            with self.subTest(val=val), self.assertRaises(ValueError):
                self.fs[0][4] = val
                run_check(self.fs, self.je)
        self.fs[0][4] = "110"
        for val in ("2026-02-30", "20260101", "2026-1-1"):
            with self.subTest(val=val), self.assertRaises(ValueError):
                run_check(self.fs, self.je, start=val)
        with self.assertRaisesRegex(ValueError, "중복"):
            run_check(self.fs + self.fs[:1], self.je)
        with self.assertRaisesRegex(ValueError, "해당하는 분개장 행"):
            run_check(self.fs, self.je, start="2026-06-01", end="2026-06-30")

    def test_reordered_aliases_for_csv_and_workbook_preserve_source_rows(self):
        fs_titles = ["계정 과목 명", "기말잔액 / 당기금액", "계정분류", "전기말 잔액", "계정과목코드"]
        fs = [[row[i] for i in [2, 4, 0, 3, 1]] for row in self.fs]
        journal_titles = ["  대변 금액", "전표 Ｎｏ．", "계정 과목 코드", "분개 유형", "차변금액", "전표 일자"]
        self.je[2][3] = 12
        je = [[row[i] for i in [4, 1, 2, 5, 3, 0]] for row in self.je]
        je.insert(1, [None] * 6)
        result = engine.analyze(csv_file(fs_titles, fs), "재무.csv", workbook("journal", je, journal_titles),
                                "전표.xlsx", "2026-01-01", "2026-12-31")
        self.assertEqual(finding(result, "재무상태표 등식")["status"], "일치")
        self.assertIn("분개장 5행", finding(result, "전표별 차변·대변")["evidence"])
        self.assertIn("기초 100원, 당기 변동 12원", finding(result, "재무상태표 계정별 기초·변동·기말 대사")["evidence"])

    def test_rejects_ambiguous_missing_duplicate_and_extra_header(self):
        header_cases = [
            [*engine.FS_HEADERS, "거래처전화번호"],
            ["분류", "계정코드", "계정과목코드", "기초잔액", "기말잔액·당기금액"],
            ["분류", "계정코드", "계정명", "전기금액", "기말잔액·당기금액"],
            ["분류", "계정코드", "계정명", "전기손익", "기말잔액·당기금액"],
            ["분류", "계정코드", "계정명", "기초금액"],
        ]
        je = csv_file(engine.JOURNAL_HEADERS, self.je)
        for headers in header_cases:
            with self.subTest(headers=headers), self.assertRaises(ValueError):
                engine.analyze(csv_file(headers, self.fs), "표.csv", je, "분개.csv", "2026-01-01", "2026-12-31")
        self.fs[3][3] = 1
        with self.assertRaisesRegex(ValueError, "당기금액"):
            engine.analyze(csv_file([*engine.FS_HEADERS[:3], "전기말잔액", engine.FS_HEADERS[-1]], self.fs),
                           "표.csv", je, "분개.csv", "2026-01-01", "2026-12-31")

    def test_oversize_journal_rejected(self):
        with self.assertRaisesRegex(ValueError, "10,000"):
            run_check(self.fs, [self.je[0]] * 10001)

    def test_rejects_hostile_or_malformed_workbooks(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("sheet.xml", "<!DOCTYPE x>")
        for data in (b"invalid zip", archive.getvalue(), b""):
            with self.subTest(data=data[:5]), self.assertRaises(ValueError):
                engine.analyze(data, "재무.xlsx", b"unused", "분개.csv", "2026-01-01", "2026-12-31")


if __name__ == "__main__":
    unittest.main()
