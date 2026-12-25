"""Run from a private operator shell. No administrative HTTP endpoints."""
import argparse
import base64
import json
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from cases import Cases, Settings, smtp_sender


def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)


def export_case(store, case_id, directory):
    material = store.review_material(case_id)
    sources = store.source_material(case_id)
    directory.mkdir(mode=0o700)
    with ExitStack() as cleanup:
        cleanup.callback(directory.rmdir)
        for name, data in sources.items():
            if name not in ("fs","journal","evidence"):
                raise ValueError("원자료 종류를 확인해 주세요.")
            suffix = Path(data["name"]).suffix
            if suffix not in (".csv",".xlsx",".pdf"):
                raise ValueError("원자료 파일 형식을 확인해 주세요.")
            path = directory / (name + suffix)
            cleanup.callback(path.unlink, missing_ok=True)
            write_private(path,base64.b64decode(data["data"],validate=True))
        review_file = directory/"review.json"
        cleanup.callback(review_file.unlink,missing_ok=True)
        write_private(review_file,json.dumps(material,ensure_ascii=False,indent=2).encode())
        cleanup.pop_all()


def run():
    parser = argparse.ArgumentParser(description="결산 사전점검 운영자 도구")
    commands = parser.add_subparsers(dest="cmd", required=True)
    invite = commands.add_parser("invite")
    invite.add_argument("--company",required=True)
    invite.add_argument("--email",required=True)
    invite.add_argument("--operator",required=True)
    invite.add_argument("--cleared",action="store_true",required=True,help="수임·독립성·수신권한 확인을 완료함")
    invite.add_argument("--followup-of",metavar="CASE")
    invite.add_argument("--issue")
    commands.add_parser("list")
    export = commands.add_parser("export")
    export.add_argument("case")
    export.add_argument("--directory",type=Path,required=True)
    approve = commands.add_parser("approve")
    approve.add_argument("case")
    approve.add_argument("--review-file",type=Path,required=True)
    approve.add_argument("--checked-originals",action="store_true",required=True)
    commands.add_parser("deliver")
    commands.add_parser("purge")
    args = parser.parse_args()
    cfg = Settings.from_env()
    store = Cases(cfg)
    if args.cmd=="invite":
        case_id = store.invite(args.company,args.email,args.operator,args.followup_of,args.issue)
        print(case_id)
        return int(bool(store.deliver(smtp_sender(cfg),case_id)))
    if args.cmd=="list":
        with store.transaction() as db:
            for row in db.execute("""SELECT c.id,c.stage,c.parent,c.expires, m.kind,m.tries FROM cases c
                                        LEFT JOIN mail m ON m.case_id=c.id WHERE c.expires>? ORDER BY c.rowid DESC""", (int(time.time()),)):
                print(row["id"],row["stage"],"원접수="+str(row["parent"] or "—"), "발송대기="+str(row["kind"] or "—"),"시도="+str(row["tries"] or 0))
    if args.cmd=="export":
        export_case(store,args.case,args.directory)
    if args.cmd=="approve":
        package = json.loads(args.review_file.read_text(encoding="utf-8"))
        if not isinstance(package,dict) or package.get("case")!=args.case or not isinstance(package.get("review"),dict):
            raise ValueError("검토 파일의 접수번호와 review 항목을 확인해 주세요.")
        store.approve(args.case,package["review"])
        return int(bool(store.deliver(smtp_sender(cfg),args.case)))
    if args.cmd=="deliver":
        return int(bool(store.deliver(smtp_sender(cfg))))
    if args.cmd=="purge":
        print("만료 접수 삭제",store.purge())
    return 0


if __name__=="__main__":
    os.umask(0o077)
    try:
        sys.exit(run())
    except (ValueError, OSError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(2)
