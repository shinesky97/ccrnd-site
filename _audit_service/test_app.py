import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet
from starlette.testclient import TestClient

from admin import export_case
from app import create_app
from cases import Cases, Settings

FS = "분류,계정코드,계정명,기초잔액,기말잔액·당기금액\n자산,111,현금,100,110\n부채,200,차입금,0,0\n자본,300,자본금,100,100\n수익,400,상품매출,,10\n".encode()
JE = "전표일자,전표번호,계정코드,차변,대변,분개구분\n2026-12-31,가상01,111,10,0,일반\n2026-12-31,가상01,400,0,10,일반\n".encode()


class WebCases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Settings("https://mock.example","가상 회계법인","accountant@example.com",
                            "https://mock.example/privacy",Path(self.tmp.name)/"private",Fernet.generate_key())
        self.store = Cases(self.cfg)
        self.client = TestClient(create_app(self.cfg), base_url=self.cfg.origin)
        self.addCleanup(self.client.close)
        self.sent = []
        self.mailer = lambda row, data: self.sent.append(data.copy())
        self.case = self.store.invite("가상회사","customer@example.com","가상 수임담당")
        self.store.deliver(self.mailer)
        self.link = self.sent[-1]["url"]
        self.data = {"start":"2026-01-01","end":"2026-12-31","scope":"yes","authority":"yes","privacy":"yes",
                     "pin":"95400736","confirm":"95400736"}
        self.files = {"fs":("재무.csv",FS),"journal":("분개.csv",JE)}

    def post(self, link=None, data=None):
        return self.client.post(link or self.link,files=self.files,data=data or self.data,headers={"Origin":self.cfg.origin})

    def review(self):
        material = self.store.review_material(self.case)["review"]
        material["reviewer"] = "가상검토자"
        material["summary"] = "예시 결산 증빙 중 추가로 확인할 항목을 확인했습니다."
        for row in material["items"]:
            row.update(judgment="증빙 추가 확인 필요",basis="예시 검토 근거",next_step="예시 전표와 대조")
        return material

    def test_end_to_end_review_and_followup(self):
        intake = self.client.get(self.link)
        self.assertEqual(intake.status_code,200)
        self.assertIn("가상회사",intake.text)
        self.assertIn("no-store",intake.headers["cache-control"])
        self.assertEqual(self.client.get("/template/fs").content[:2],b"PK")
        self.assertEqual(self.post().status_code,200)
        self.assertEqual(self.post().status_code,404)
        folder = Path(self.tmp.name)/"review"
        export_case(self.store,self.case,folder)
        self.assertEqual((folder/"fs.csv").read_bytes(),FS)
        self.assertEqual((folder/"fs.csv").stat().st_mode&0o777,0o600)
        self.assertNotIn(b"customer@example.com",self.store.db.read_bytes())
        with self.assertRaises(ValueError):
            self.store.approve(self.case, self.store.review_material(self.case)["review"])
        review = self.review()
        self.store.approve(self.case,review)
        self.store.approve(self.case,review)
        with self.assertRaises(ValueError):
            self.store.source_material(self.case)
        self.assertEqual(self.store.deliver(self.mailer),0)
        link = self.sent[-1]["url"]
        self.assertNotIn("가상회사",self.client.get(link).text)
        res = self.client.post(link,data={"pin":self.data["pin"]},headers={"Origin":self.cfg.origin})
        self.assertEqual(res.status_code,200)
        self.assertIn("가상검토자",res.text)
        self.assertIn("mailto:accountant@example.com",res.text)
        self.assertIn("제16장",res.text)
        follow = self.store.invite("가상회사","customer@example.com","담당",self.case,"매출 귀속")
        self.store.deliver(self.mailer)
        follow_link = self.sent[-1]["url"]
        self.assertIn("추가 요금은 없습니다",self.client.get(follow_link).text)
        self.assertIn('value="2026-01-01" readonly',self.client.get(follow_link).text)
        self.assertEqual(self.post(follow_link,dict(self.data,start="2026-02-01")).status_code,400)
        self.files["evidence"] = ("증빙.pdf",b"%PDF-1.4\nmocked test file")
        self.assertEqual(self.post(follow_link).status_code,200)
        self.assertIn("evidence",self.store.source_material(follow))
        self.assertEqual(self.store.review_material(follow)["prior"]["case"],self.case)
        with self.assertRaises(ValueError):
            self.store.invite("가상회사","customer@example.com","담당",self.case,"추가 항목")

    def test_consent_date_and_origin_fail_without_losing_invite(self):
        self.assertEqual(self.post(data=dict(self.data,privacy="no")).status_code,400)
        self.assertEqual(self.post(data=dict(self.data,start="wrong")).status_code,400)
        self.assertEqual(self.post(data=dict(self.data,confirm="45678910")).status_code,400)
        self.assertEqual(self.client.post(self.link, data=self.data, files=self.files,headers={"Origin":"https://other.example"}).status_code,403)
        self.assertEqual(self.post().status_code,200)

    def test_report_expiration_and_mail_retries(self):
        self.post()
        self.store.approve(self.case,self.review())
        self.assertEqual(self.store.deliver(lambda *_: (_ for _ in ()).throw(OSError("test"))),1)
        self.assertEqual(len(self.sent),1)
        with self.store.transaction() as db:
            db.execute("UPDATE mail SET lease=0")
        self.store.deliver(self.mailer)
        token = self.sent[-1]["url"].split("/")[-1]
        for _ in range(5):
            self.assertIsNone(self.store.unlock(token,"00000000"))
        self.assertIsNone(self.store.unlock(token,self.data["pin"]))
        with self.store.transaction() as db:
            db.execute("UPDATE cases SET locked_until=1")
        self.assertIsNotNone(self.store.unlock(token,self.data["pin"]))
        with self.store.transaction() as db:
            db.execute("UPDATE cases SET expires=0,report_end=0")
        self.assertEqual(self.client.get(self.sent[-1]["url"]).status_code,404)
        self.assertEqual(self.store.purge(),1)
        self.assertEqual(self.store.purge(),0)

if __name__=="__main__":
    unittest.main()
