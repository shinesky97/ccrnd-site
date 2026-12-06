"""Private storage and delivery for the 결산 사전점검 service."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

DAY = 86400
INVITE_DAYS = 3
CASE_DAYS = 30
REPORT_DAYS = 14
NOTICE = "2026-12-06.1"
CHECKS = ("scope", "authority", "privacy")
SCOPE = "일반기업회계기준을 적용하는 단일 회사의 개별 원화 재무제표와 분개장을 대상으로 하는 내부 결산 사전점검입니다. 감사의견이나 재무제표 검토결론을 표명하지 않습니다."
AUTHORITY = "회사 자료를 제출할 권한이 있으며 점검에 필요한 전표 및 계정 정보만 제출합니다. 주민등록번호·개인 계좌번호·성명·연락처를 포함한 불필요한 개인정보를 제거했습니다."
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\Z")


def address(value):
    if not EMAIL.fullmatch(value) or len(value) > 254:
        raise ValueError("이메일 주소를 확인해 주세요.")
    return value


def https_url(value, origin_only=False):
    parts = urlsplit(value)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment or (origin_only and parts.path not in ("", "/"))):
        raise ValueError("외부 공개 주소는 정확한 HTTPS 주소여야 합니다.")
    return value.rstrip("/") if origin_only else value


@dataclass(frozen=True)
class Settings:
    origin: str
    org: str
    support: str
    policy: str
    storage: Path
    key: bytes

    @classmethod
    def from_env(cls):
        def setting(name):
            value = os.environ.get(name, "").strip()
            if not value:
                raise ValueError(f"서비스 설정 {name}이 필요합니다.")
            return value

        return cls(https_url(setting("AUDIT_ORIGIN"), True), setting("AUDIT_ORG"),
                   address(setting("AUDIT_SUPPORT")), https_url(setting("AUDIT_POLICY")),
                   Path(setting("AUDIT_DATA_DIR")), setting("AUDIT_KEY").encode())

    @property
    def privacy(self):
        return (f"{self.org}은(는) 신청인 업무 이메일과 소속 회사, 점검 결과·문의 내역을 "
                f"자료 접수, 보고서 발송, 담당 공인회계사의 후속 응대에 이용합니다. "
                f"원본 파일은 암호화하여 담당 회계사 확인 때까지 보관하고 보고서 승인 시 삭제합니다. 미접수 초대 정보는 발급 후 {INVITE_DAYS}일, "
                f"접수 후 미발송 자료는 접수일부터 최대 {CASE_DAYS}일, 발송한 보고서 및 관련 기록은 발송일부터 {REPORT_DAYS}일 동안 보관합니다. "
                "보완자료 서면 재확인을 신청하면 필요한 최초 보고서와 검토 기록을 새 접수 건에 연결하여 같은 기간 기준으로 처리합니다. "
                "동의를 거부할 수 있으며 거부 시 이 경로를 통한 자료 접수 및 보고서 제공이 어렵습니다. "
                "처리위탁 및 권리 행사 방법은 개인정보 처리방침에서 확인할 수 있습니다.")

    @property
    def notices(self):
        return {"scope": SCOPE, "authority": AUTHORITY, "privacy": self.privacy}


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def hash_pin(pin, salt):
    if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{8,16}", pin):
        raise ValueError("열람 비밀번호는 숫자 8~16자리로 입력해 주세요.")
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


class Cases:
    def __init__(self, settings):
        self.cfg = settings
        self.cipher = Fernet(settings.key)
        path = settings.storage
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
        if path.stat().st_mode & 0o077:
            raise ValueError("자료 디렉터리는 서비스 계정 전용 권한(0700)이어야 합니다.")
        self.db = path / "cases.db"
        self.db.touch(mode=0o600, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cases (
                  id TEXT PRIMARY KEY, lookup TEXT NOT NULL, stage TEXT NOT NULL, expires INTEGER NOT NULL,
                  parent TEXT UNIQUE, invite TEXT UNIQUE, report TEXT UNIQUE, report_end INTEGER, details BLOB NOT NULL,
                  sources BLOB, raw_result BLOB, consent BLOB, assessment BLOB, salt TEXT, secret TEXT,
                  failures INTEGER DEFAULT 0, locked_until INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS mail (
                  id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases ON DELETE CASCADE,
                  kind TEXT NOT NULL, payload BLOB NOT NULL, expires INTEGER NOT NULL,
                  lease INTEGER DEFAULT 0, tries INTEGER DEFAULT 0, UNIQUE(case_id,kind));
            """)

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.db, timeout=12)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA secure_delete = ON")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    def seal(self, data):
        return self.cipher.encrypt(json.dumps(data, ensure_ascii=False).encode())

    def read(self, blob):
        return json.loads(self.cipher.decrypt(blob))

    def enqueue(self, db, case_id, kind, details, route, expiry):
        msg = {"to": details["email"], "url": self.cfg.origin + route, "followup": bool(details.get("prior"))}
        db.execute("INSERT INTO mail(id,case_id,kind,payload,expires) VALUES(?,?,?,?,?)",
                   (secrets.token_hex(16), case_id, kind, self.seal(msg), expiry))

    def invite(self, company, email, operator, parent=None, issue=None):
        email = address(email.strip())
        if not company.strip() or not operator.strip():
            raise ValueError("회사와 수임·독립성 확인자를 입력해 주세요.")
        now = int(time.time())
        key = hmac.digest(base64.urlsafe_b64decode(self.cfg.key), (company.strip() + "\0" + email).encode(), "sha256").hex()
        with self.transaction() as db:
            prior = None
            if parent:
                if not isinstance(issue,str) or not issue.strip() or len(issue)>1200:
                    raise ValueError("재확인할 최초 보고서 항목이나 문의를 입력해 주세요.")
                source = db.execute("SELECT * FROM cases WHERE id=? AND parent IS NULL AND lookup=? AND stage='approved' AND report_end>?", (parent,key,now)).fetchone()
                if not source or db.execute("SELECT 1 FROM mail WHERE case_id=? AND kind='report'", (parent,)).fetchone():
                    raise ValueError("같은 회사·이메일로 발송된 최초 보고서의 재확인 기간을 확인해 주세요.")
                db.execute("DELETE FROM cases WHERE parent=? AND stage='invited' AND expires<=?", (parent, now))
                existing = db.execute("SELECT id,stage FROM cases WHERE parent=?", (parent,)).fetchone()
                if existing and existing['stage'] != 'invited':
                    raise ValueError("이 보고서에서 이미 서면 재확인을 접수했습니다.")
                prior = {"case":parent,"issue":issue.strip(),"assessment":self.read(source["assessment"]),
                         "diagnostics":self.read(source["raw_result"]),"period":self.read(source["consent"])["period"]}
            else:
                existing = db.execute("SELECT id FROM cases WHERE lookup=? AND parent IS NULL AND stage='invited' AND expires>?", (key,now)).fetchone()
            if existing:
                return existing["id"]
            case_id = "C-" + secrets.token_hex(6).upper()
            token = secrets.token_urlsafe(32)
            end = now + INVITE_DAYS * DAY
            details = {"company": company.strip(), "email": email, "operator": operator.strip(), "invited_at": now, "prior": prior}
            db.execute("INSERT INTO cases(id,lookup,stage,expires,invite,details,parent) VALUES(?,?,?,?,?,?,?)",
                       (case_id,key,"invited",end,token_hash(token),self.seal(details),parent))
            self.enqueue(db, case_id, "invite", details, "/intake/" + token, end)
            return case_id

    def invitation(self, token):
        with self.transaction() as db:
            return db.execute("SELECT id,details FROM cases WHERE invite=? AND stage='invited' AND expires>?",
                              (token_hash(token), int(time.time()))).fetchone()

    def submit(self, token, result, dates, pin, sources):
        salt = secrets.token_hex(16)
        secret = hash_pin(pin, salt)
        now = int(time.time())
        consent = {"at": now, "version": NOTICE, "items": self.cfg.notices, "confirmed": list(CHECKS),
                   "policy": self.cfg.policy, "basis": "일반기업회계기준", "period": dates}
        with self.transaction() as db:
            row = db.execute("SELECT id,details FROM cases WHERE invite=? AND stage='invited' AND expires>?",
                             (token_hash(token),now)).fetchone()
            if not row:
                raise ValueError("만료되었거나 이미 접수된 초대입니다.")
            details = self.read(row["details"])
            prior = details.get("prior")
            if prior and dates != prior["period"]:
                raise ValueError("재확인 접수는 최초 보고서와 같은 회계기간으로 제출해 주세요.")
            consent["service"] = {"parent": prior["case"] if prior else None, "price_vat_included_krw": 0 if prior else 550000,
                                  "entity": details["company"], "max_journal_rows": 10000,
                                  "included": "최초 보고서 발송 후 14일 내 30분 상담 1회, 지적 항목의 서면 재확인 1회" if not prior else "지적 항목 서면 재확인"}
            db.execute("""UPDATE cases SET stage='submitted',expires=?,invite=NULL,raw_result=?,consent=?,
                          salt=?,secret=?,sources=? WHERE id=?""", (now + CASE_DAYS*DAY, self.seal(result),
                          self.seal(consent), salt, secret, self.seal(sources), row["id"]))
            db.execute("DELETE FROM mail WHERE case_id=? AND kind='invite'", (row["id"],))
            return row["id"]

    def review_material(self, case_id):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM cases WHERE id=? AND stage='submitted' AND expires>?",
                             (case_id,int(time.time()))).fetchone()
            if not row:
                raise ValueError("검토 대기 중인 접수번호를 확인해 주세요.")
        raw = self.read(row["raw_result"])
        prior = self.read(row["details"]).get("prior")
        answers = [{"id": i, "judgment": "", "basis": "", "next_step": ""} for i in range(1,len(raw["findings"])+1)]
        return {"case": case_id, "company": self.read(row["details"])["company"],
                "period": self.read(row["consent"])["period"], "diagnostics": raw, "prior": prior,
                "review": {"reviewer": "", "summary": "", "items": answers}}

    def source_material(self, case_id):
        with self.transaction() as db:
            row = db.execute("SELECT sources FROM cases WHERE id=? AND stage='submitted' AND expires>?", (case_id,int(time.time()))).fetchone()
            if not row:
                raise ValueError("원자료를 열 수 있는 접수 건을 확인해 주세요.")
            return self.read(row["sources"])

    def approve(self, case_id, review):
        now = int(time.time())
        def required(obj, field):
            value = obj.get(field) if isinstance(obj, dict) else None
            if not isinstance(value,str) or not value.strip() or len(value) > 5000:
                raise ValueError("회계사 작성 항목을 확인해 주세요: " + field)
            return value.strip()

        with self.transaction() as db:
            row = db.execute("SELECT * FROM cases WHERE id=? AND expires>?", (case_id, now)).fetchone()
            if not row:
                raise ValueError("유효한 검토 대상이 없습니다.")
            if row["stage"] == "approved":
                if self.read(row["assessment"])["review"] == review:
                    return
                raise ValueError("이미 승인된 보고서입니다.")
            if row["stage"] != "submitted":
                raise ValueError("접수 완료 후 승인할 수 있습니다.")
            required(review,"reviewer")
            required(review,"summary")
            items = review.get("items")
            count = len(self.read(row["raw_result"])["findings"])
            if not isinstance(items,list) or len(items)!=count:
                raise ValueError("모든 점검 항목에 회계사 판단을 입력해 주세요.")
            for index,item in enumerate(items,1):
                if not isinstance(item,dict) or type(item.get("id")) is not int or item["id"]!=index:
                    raise ValueError("검토 항목 번호를 확인해 주세요.")
                for field in ("judgment","basis","next_step"):
                    required(item,field)
            token = secrets.token_urlsafe(32)
            end = row["expires"]
            db.execute("UPDATE cases SET stage='approved',sources=NULL,assessment=?,report=?,report_end=? WHERE id=?",
                       (self.seal({"at": now, "review": review}),token_hash(token),end,case_id))
            self.enqueue(db,case_id,"report",self.read(row["details"]),"/report/"+token,end)

    def report_exists(self, token):
        with self.transaction() as db:
            return bool(db.execute("SELECT 1 FROM cases WHERE report=? AND report_end>?",
                                   (token_hash(token),int(time.time()))).fetchone())

    def unlock(self, token, pin):
        now = int(time.time())
        with self.transaction() as db:
            row = db.execute("SELECT * FROM cases WHERE report=? AND report_end>?", (token_hash(token),now)).fetchone()
            if not row or row["locked_until"] > now:
                return None
            try:
                match = hmac.compare_digest(hash_pin(pin,row["salt"]), row["secret"])
            except ValueError:
                match = False
            if not match:
                count = row["failures"]+1 if not row["locked_until"] else 1
                lock = now+900 if count>=5 else 0
                db.execute("UPDATE cases SET failures=?,locked_until=? WHERE id=?", (count,lock,row["id"]))
                return None
            db.execute("UPDATE cases SET failures=0,locked_until=0 WHERE id=?", (row["id"],))
            return {"case":row["id"],"parent":row["parent"],"company":self.read(row["details"])["company"],"consent":self.read(row["consent"]),
                    "diagnostics":self.read(row["raw_result"]),"assessment":self.read(row["assessment"]),"expires":row["report_end"]}

    def purge(self):
        now = int(time.time())
        with self.transaction() as db:
            db.execute("DELETE FROM mail WHERE expires<=?", (now,))
            return db.execute("DELETE FROM cases WHERE expires<=?", (now,)).rowcount

    def deliver(self, send, case_id=None):
        """Lease one job at a time. Keep the message ID on SMTP retry."""
        failures = 0
        while True:
            now = int(time.time())
            with self.transaction() as db:
                sql = "SELECT * FROM mail WHERE expires>? AND lease<=?"
                args = [now,now]
                if case_id:
                    sql += " AND case_id=?"
                    args.append(case_id)
                row = db.execute(sql+" ORDER BY rowid LIMIT 1",args).fetchone()
                if not row:
                    return failures
                db.execute("UPDATE mail SET lease=?,tries=tries+1 WHERE id=?", (now+300,row["id"]))
            data = self.read(row["payload"])
            try:
                send(row, data)
            except (OSError, ValueError, smtplib.SMTPException):
                failures += 1
                continue
            with self.transaction() as db:
                if row["kind"] == "report":
                    end = now + REPORT_DAYS*DAY
                    db.execute("UPDATE cases SET report_end=?,expires=? WHERE id=?", (end, end, row["case_id"]))
                db.execute("DELETE FROM mail WHERE id=?", (row["id"],))


def smtp_sender(cfg):
    def send(row, data):
        sender = address(os.environ.get("AUDIT_SMTP_FROM", ""))
        host = os.environ.get("AUDIT_SMTP_HOST", "")
        if not host:
            raise ValueError("메일 호스트를 설정해 주세요.")
        message = EmailMessage()
        message["From"],message["To"],message["Reply-To"] = sender,data["to"],cfg.support
        message["Message-ID"] = "<" + row["id"] + "@" + sender.split("@")[1] + ">"
        if row["kind"]=="invite":
            message["Subject"] = "결산 사전점검 자료 제출 안내"
            body = f"회사에서 지정한 이 메일함으로 결산 사전점검 자료 제출 링크를 보내드립니다. 링크는 발급 후 {INVITE_DAYS}일간 1회 접수할 수 있습니다."
        else:
            message["Subject"] = "결산 사전점검 결과보고서 도착"
            body = ("담당 공인회계사가 확인한 결과보고서입니다. 자료 접수 때 설정한 비밀번호로 열람해 주세요. "
                    "항목별 질문은 이 메일에 접수번호와 항목 번호를 적어 회신해 주세요. 담당 공인회계사가 직접 답변합니다. 30분 상담 한 번과 지적 항목의 보완자료 서면 재확인 한 번을 발송 후 14일 이내 요청하실 수 있습니다. 통화 가능 시간을 회신해 주세요. 추가 증빙은 담당자가 제출 경로를 안내합니다.")
        if data["followup"]:
            if row["kind"]=="invite":
                body = "최초 보고서 지적사항의 서면 재확인 자료를 제출할 수 있는 1회 링크입니다. 수정 재무제표와 분개장, 필요한 증빙 한 개를 제출해 주세요."
            else:
                body = "담당 공인회계사가 보완자료를 확인한 결과입니다. 이번 자료 접수 때 설정한 비밀번호로 열람해 주세요. 문의하실 때 이 메일에 접수번호를 적어 회신해 주세요."
        from datetime import datetime, timezone, timedelta
        latest = datetime.fromtimestamp(int(time.time()) + REPORT_DAYS*DAY if row["kind"] == "report" else row["expires"], timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
        message.set_content(f"{body}\n\n접수번호 {row['case_id']}\n{data['url']}\n이용 기한 {latest} (한국시간)\n\n{cfg.org}")
        port = int(os.environ.get("AUDIT_SMTP_PORT", "465"))
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20) as server:
            if os.environ.get("AUDIT_SMTP_USER"):
                server.login(os.environ["AUDIT_SMTP_USER"],os.environ.get("AUDIT_SMTP_PASSWORD",""))
            server.send_message(message)
    return send
