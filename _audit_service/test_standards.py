import unittest
from datetime import date

from standards import standard_checks


class StandardChecksTest(unittest.TestCase):
    def test_evidence_requests_are_traced_and_do_not_flag_violations(self):
        end = date(2026, 3, 31)
        accounts = [
            dict(name=name, code=str(i), closing=300, source=f"계정 {i+2}행", group=group)
            for i, (name, group) in enumerate(
                [("외상매출금", "자산"), ("제 품", "자산"), ("상품매출", "수익"), ("용역매출", "수익")])]
        rows = [
            dict(code=code, date=date(2026, 3, day), voucher=str(i), kind=kind,
                 debit=0, credit=amount, source=f"분개 {i+2}행")
            for i, (code, day, kind, amount) in enumerate(
                [("2", 25, "일반", 50), ("2", 24, "일반", 300), ("2", 30, "손익대체", 400),
                 ("2", 30, "일반", 200), ("3", 31, "일반", 1000), ("2", 31, "일반", 150),
                 ("2", 31, "일반", 100)])]
        found = standard_checks(accounts, rows, end)
        self.assertEqual([f["status"] for f in found], ["증빙 확인 필요"] * 3)
        self.assertTrue(all(f["standard"] in f["next_step"] for f in found))
        cutoff = found[-1]["evidence"]
        self.assertIn("4행. 금액순 상위 3행", cutoff)
        self.assertIn("분개 5행", cutoff)
        self.assertNotIn("분개 2행", cutoff)
        self.assertNotIn("분개 4행", cutoff)

    def test_unmapped_or_zero_accounts_generate_no_standard_conclusion(self):
        accounts = [dict(code="1", name="상품", group="자산", closing=0, source="재무제표 2행"),
                    dict(code="2", name="상품매출원가", group="비용", closing=5, source="재무제표 3행")]
        self.assertEqual(standard_checks(accounts, [], date(2026, 12, 31)), [])
