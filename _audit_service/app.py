"""Starlette application factory. Run uvicorn app:create_app --factory --no-access-log."""
import base64
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route

from cases import AUTHORITY, CASE_DAYS, CHECKS, REPORT_DAYS, SCOPE, Cases, Settings
from urllib.parse import urlsplit

MAX_FILE = 8 * 1024 * 1024
MAX_BODY = MAX_FILE * 3 + 65536
KST = timezone(timedelta(hours=9))
CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f6f6;color:#183039;font:16px/1.65 system-ui,'Noto Sans KR',sans-serif}main{max-width:760px;margin:auto;padding:35px 20px 68px}header{border-top:4px solid #176366;padding:15px 0;color:#176366;font-weight:700}h1,h2,h3{line-height:1.36;letter-spacing:-.035em}h1{font-size:clamp(27px,5vw,39px);margin:25px 0 18px}h2{font-size:22px;margin:0 0 14px}p{margin:8px 0 14px}section,fieldset{margin:18px 0;padding:22px;background:white;border:1px solid #ccdadb;border-radius:7px}fieldset legend{font-weight:700}label{display:block;margin:12px 0;font-weight:600}label span,small{font-weight:400;color:#435c62}input[type=file],input[type=date],input[type=password]{min-height:45px;padding:9px;border:1px solid #849b9f;border-radius:4px;display:block;max-width:100%;margin-top:4px}input[type=file]{width:100%}input[type=checkbox]{width:18px;height:18px;vertical-align:middle}button,.action{display:inline-block;background:#155d5e;color:#fff;border:0;border-radius:4px;padding:11px 20px;font-size:16px;cursor:pointer}a{color:#125c66;text-underline-offset:3px}article{border-top:1px solid #d5e0df;margin:17px 0;padding-top:10px}dl{margin:10px 0}dt{font-weight:650;color:#305661}dd{margin:2px 0 12px;white-space:pre-wrap;overflow-wrap:anywhere}.warning{background:#fff7e8;border-color:#dab872}ul{padding-left:20px}li{margin:5px 0}@media print{body{background:white}main{max-width:none}section{break-inside:auto}a[href^='mailto']{display:none}}"""


def esc(value):
    return html.escape(str(value),quote=True)


def fmt(value):
    if isinstance(value, (dict,list)):
        return json.dumps(value,ensure_ascii=False,indent=2)
    return str(value)


def datestr(epoch):
    return datetime.fromtimestamp(epoch,KST).strftime("%Y년 %m월 %d일 %H시 %M분")


def screen(cfg, title, inner, status=200):
    return HTMLResponse(f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} | {esc(cfg.org)}</title>
<style>{CSS}</style></head><body><main><header>{esc(cfg.org)}</header><h1>{esc(title)}</h1>{inner}</main></body></html>""",status_code=status)


def intake_page(cfg, token, details, case_id):
    company = details['company']
    prior = details.get("prior")
    dates = prior["period"] if prior else ["",""]
    ro = " readonly" if prior else ""
    if prior:
        price = f"최초 보고서 {esc(prior['case'])} 지적 항목의 보완자료 서면 재확인 1회입니다. 추가 요금은 없습니다."
        additional = '<label>관련 증빙 1개 (선택, PDF)<input type="file" name="evidence" accept=".pdf"></label>'
        issue = f"<p>다시 확인할 사항 · {esc(prior['issue'])}</p>"
    else:
        price = "1법인 · 1회계기간 · 분개장 10,000행까지 · 550,000원(부가세 포함). 발송 후 14일 이내 담당 회계사와의 30분 상담 1회, 보고서 지적 항목의 보완자료 서면 재확인 1회를 요청할 수 있습니다."
        additional = '<label>검토 참고 증빙 1개 (선택, PDF, 8 MiB 이하)<input type="file" name="evidence" accept=".pdf"></label>'
        issue = ""
    checks = ''.join(f'<label><input type="checkbox" name="{key}" value="yes" required> {label}</label><p>{esc(cfg.notices[key])}</p>'
                     for key,label in zip(CHECKS,["서비스 범위 확인","회사 자료 제출 권한 및 개인정보 제거 확인","신청인 개인정보 수집·이용 동의"]))
    return screen(cfg, "결산 사전점검 자료 접수", f"""
<p>{esc(company)} · 접수번호 {esc(case_id)}</p>
<p>재무제표와 분개장을 대조하고 담당 공인회계사가 원자료를 확인한 뒤 지정된 이메일로 결과보고서를 보내드립니다.</p>
<section><h2>신청 범위</h2><p>{price}</p>{issue}
<p>통화 가능 시간을 결과 메일에 회신해 주세요. 추가 증빙 제출 방법은 담당 회계사가 안내합니다.</p></section>
<form action="/intake/{esc(token)}" method="post" enctype="multipart/form-data">
<fieldset><legend>제출 자료</legend>
<p>양식 첫 데이터 시트에 한 회사의 원 단위 계정별 잔액과 분개를 입력해 주세요. 각 파일은 XLSX 또는 CSV 형식, 최대 8 MiB입니다.</p>
<p><a href="/template/fs">재무제표 양식 다운로드</a>　<a href="/template/journal">분개장 양식 다운로드</a></p>
<label>회계기간 시작일<input type="date" name="start" value="{esc(dates[0])}"{ro} required></label>
<label>회계기간 종료일<input type="date" name="end" value="{esc(dates[1])}"{ro} required></label>
<label>재무제표<input type="file" name="fs" accept=".csv,.xlsx" required></label>
<label>분개장<input type="file" name="journal" accept=".csv,.xlsx" required></label>
{additional}</fieldset><fieldset><legend>결과보고서 열람 비밀번호</legend>
<p>이메일로 받은 보고서 링크를 열 때 사용합니다. 숫자 8~16자리를 설정하고 안전한 곳에 보관해 주세요.</p>
<label>비밀번호<input type="password" name="pin" inputmode="numeric" pattern="[0-9]{{8,16}}" autocomplete="new-password" required></label>
<label>비밀번호 다시 입력<input type="password" name="confirm" inputmode="numeric" pattern="[0-9]{{8,16}}" autocomplete="new-password" required></label>
</fieldset><fieldset><legend>제출 전 확인 및 동의</legend>{checks}
<p><a href="{esc(cfg.policy)}" target="_blank" rel="noopener noreferrer">개인정보 처리방침</a></p></fieldset>
<button type="submit">자료를 제출하고 점검 신청</button></form>""")


class InMemoryMultipart(MultiPartParser):
    spool_max_size = MAX_BODY + 1


async def limited_form(request, max_size, multipart):
    expected = request.headers.get("content-type","").split(";")[0].strip().lower()
    if expected != ("multipart/form-data" if multipart else "application/x-www-form-urlencoded"):
        raise ValueError("제출 양식 형식이 올바르지 않습니다.")
    length = request.headers.get("content-length","")
    if not length.isdecimal() or int(length)>max_size:
        raise ValueError("요청 크기를 확인해 주세요.")
    async def chunks():
        seen = 0
        async for chunk in request.stream():
            seen += len(chunk)
            if seen>max_size:
                raise MultiPartException("요청이 너무 큽니다.")
            yield chunk
    if multipart:
        try:
            return await InMemoryMultipart(request.headers, chunks(), max_files=3, max_fields=9, max_part_size=8192).parse()
        except (MultiPartException, ValueError) as exc:
            raise ValueError("파일과 입력 항목을 확인해 주세요.") from exc
    from urllib.parse import parse_qs
    data = bytearray()
    async for chunk in chunks():
        data.extend(chunk)
    return parse_qs(data.decode("ascii"),max_num_fields=2)


def validate_period(start, end):
    if not all(isinstance(v,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",v) for v in (start,end)):
        raise ValueError("회계기간 시작일과 종료일을 확인해 주세요.")
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise ValueError("회계기간 일자가 올바르지 않습니다.") from None
    if last<first or (last-first).days>365:
        raise ValueError("회계기간은 시작일부터 한 회계연도 이내로 지정해 주세요.")


def report_page(cfg, record):
    raw = record["diagnostics"]
    review = record["assessment"]["review"]
    sender = cfg.support
    case_id = record["case"]
    def contact(label, subject):
        return f'<a href="mailto:{esc(sender)}?{esc(urlencode({"subject": f"[결산 사전점검 {case_id}] {subject}"}))}">{esc(label)}</a>'
    sections = []
    for finding, item in zip(raw["findings"],review["items"]):
        fields = [(title,finding.get(key,"")) for title,key in (
            ("자동 점검 상태","status"),("근거 자료","evidence"),("자동 점검 제안","next_step"))]
        if finding.get("standard"):
            fields.append(("검토 대상 기준서", finding["standard"]))
        fields.extend([("담당 회계사 판단",item["judgment"]),("적용 기준 및 근거",item["basis"]),("후속 조치",item["next_step"])])
        body = ''.join(f"<dt>{esc(title)}</dt><dd>{esc(fmt(value))}</dd>" for title,value in fields)
        sections.append(f"<article><h3>{item['id']}. {esc(finding['title'])}</h3><dl>{body}</dl>"
                        + contact("이 항목을 회계사에게 질문",f"{item['id']}번 항목 문의") + "</article>")
    coverage = "".join(f"<li>{esc(fmt(x))}</li>" for x in raw.get("coverage",[]))
    start, end = record["consent"]["period"]
    follow_text = ("최초 보고서 " + esc(record["parent"]) + "의 보완자료를 검토한 결과입니다. 문의 시 해당 항목을 알려 주세요."
                   if record["parent"] else "메일에 접수번호와 궁금한 항목, 통화 가능 시간을 적어 주세요. 담당 공인회계사가 직접 답변합니다. 30분 상담 1회와 지적 항목 보완자료 서면 재확인 1회가 포함됩니다.")
    return screen(cfg,"결산 사전점검 결과보고서",f"""
<p>{esc(record['company'])} · {esc(case_id)}<br>{esc(start)} ~ {esc(end)} · 일반기업회계기준</p>
<section><h2>담당 공인회계사 종합 판단</h2><p>{esc(review['reviewer'])} 공인회계사 · {datestr(record['assessment']['at'])} 확인</p><p>{esc(review['summary'])}</p></section>
<section><h2>점검 범위와 한계</h2><p>{esc(SCOPE)}</p><ul>{coverage}</ul></section>
<section><h2>항목별 결과</h2>{''.join(sections) or '<p>자동 점검 항목에서 확인 사항이 발견되지 않았습니다. 평가 범위와 회계사 종합 판단을 함께 확인해 주세요.</p>'}</section>
<section><h2>담당 공인회계사 후속 상담</h2><p>{follow_text}</p>
<p>{contact("후속 상담 요청","후속 상담 요청")}　{esc(sender)}</p><small>열람·상담 신청 기한 {datestr(record['expires'])} (한국시간)</small></section>""")


def create_app(settings=None, analyze_fn=None, template_fn=None):
    cfg = settings or Settings.from_env()
    store = Cases(cfg)
    if not analyze_fn or not template_fn:
        from engine import analyze, template
        analyze_fn, template_fn = analyze, template

    def unavailable():
        return screen(cfg,"이 링크를 사용할 수 없습니다",f"<p>이용 기한이 지났거나 이미 접수된 요청일 수 있습니다. 초대 메일에 회신하거나 {esc(cfg.support)}로 문의해 주세요.</p>",404)

    async def intake(request: Request):
        token = request.path_params["token"]
        row = await run_in_threadpool(store.invitation,token)
        if not row:
            return unavailable()
        if request.method=="GET":
            return intake_page(cfg,token,store.read(row["details"]),row["id"])
        if request.headers.get("origin")!=cfg.origin:
            return screen(cfg,"요청 출처를 확인할 수 없습니다","<p>초대 링크를 열고 다시 제출해 주세요.</p>",403)
        form = None
        try:
            form = await limited_form(request,MAX_BODY,True)
            if any(form.getlist(key)!=["yes"] for key in CHECKS):
                raise ValueError("세 가지 확인·동의 항목을 각각 확인해 주세요.")
            start,end = form.get("start"),form.get("end")
            validate_period(start,end)
            prior = store.read(row["details"]).get("prior")
            if prior and [start,end] != prior["period"]:
                raise ValueError("최초 보고서와 같은 회계기간으로 제출해 주세요.")
            pin = form.get("pin")
            if not isinstance(pin,str) or not re.fullmatch(r"[0-9]{8,16}",pin) or pin!=form.get("confirm"):
                raise ValueError("두 칸에 동일한 숫자 8~16자리 비밀번호를 입력해 주세요.")
            files = []
            sources = {}
            for key in ("fs","journal"):
                file = form.get(key)
                if not isinstance(file,UploadFile) or not file.filename or file.size is None or not 0<file.size<=MAX_FILE:
                    raise ValueError("재무제표와 분개장 파일을 각각 8 MiB 이하로 선택해 주세요.")
                suffix = Path(file.filename).suffix.lower()
                if suffix not in (".csv",".xlsx"):
                    raise ValueError("CSV 또는 XLSX 형식의 파일만 접수할 수 있습니다.")
                blob = await file.read()
                safe_name = key+suffix
                files.extend([blob,safe_name])
                sources[key] = {"name": safe_name,"data":base64.b64encode(blob).decode()}
            evidence = form.get("evidence")
            if isinstance(evidence,UploadFile) and evidence.filename:
                if not evidence.size or evidence.size>MAX_FILE or Path(evidence.filename).suffix.lower()!=".pdf":
                    raise ValueError("참고 증빙은 8 MiB 이하 PDF 한 개를 제출해 주세요.")
                blob = await evidence.read()
                if not blob.startswith(b"%PDF-"):
                    raise ValueError("증빙 PDF 파일을 확인해 주세요.")
                sources["evidence"] = {"name": "evidence.pdf", "data":base64.b64encode(blob).decode()}
            result = await run_in_threadpool(analyze_fn,*files,start,end)
            identifier = await run_in_threadpool(store.submit,token,result,[start,end],pin,sources)
        except (ValueError,MultiPartException) as err:
            return screen(cfg,"자료를 접수할 수 없습니다",f"<p>{esc(err)}</p><p><a href='/intake/{esc(token)}'>입력 화면으로 돌아가기</a></p>",400)
        finally:
            if form is not None:
                await form.close()
        return screen(cfg,"자료가 접수되었습니다",f"<p>접수번호 <strong>{esc(identifier)}</strong></p><p>담당 공인회계사가 확인한 뒤 초대받은 이메일로 보고서 열람 링크를 보내드립니다.</p>")

    async def report(request):
        token = request.path_params["token"]
        if not await run_in_threadpool(store.report_exists,token):
            return unavailable()
        if request.method=="GET":
            return screen(cfg,"결산 사전점검 보고서 열람",f"""<p>자료 접수 때 설정한 비밀번호를 입력해 주세요.</p>
<form action="/report/{esc(token)}" method="post"><label>열람 비밀번호<input type="password" name="pin" autocomplete="current-password" pattern="[0-9]{{8,16}}" inputmode="numeric" required></label><button>보고서 열기</button></form>""")
        if request.headers.get("origin")!=cfg.origin:
            return screen(cfg,"요청 출처를 확인할 수 없습니다","<p>이메일의 보고서 링크를 다시 열어 주세요.</p>",403)
        try:
            form = await limited_form(request,1024,False)
            record = await run_in_threadpool(store.unlock,token,form.get("pin",[""])[0])
        except (ValueError,MultiPartException):
            record = None
        if not record:
            return screen(cfg,"보고서를 열 수 없습니다","<p>비밀번호를 확인해 주세요. 5회 틀린 경우 15분 후 다시 시도할 수 있습니다.</p>",403)
        return report_page(cfg,record)

    async def template_view(request):
        kind = request.path_params["kind"]
        if kind not in ("fs","journal"):
            return unavailable()
        return Response(await run_in_threadpool(template_fn,kind),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition":f'attachment; filename="{kind}-template.xlsx"'})

    app = Starlette(routes=[Route("/intake/{token}",intake,methods=["GET","POST"]),
                            Route("/report/{token}",report,methods=["GET","POST"]),
                            Route("/template/{kind}",template_view)])
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=[urlsplit(cfg.origin).hostname],www_redirect=False)

    async def safeguards(request, call_next):
        result=await call_next(request)
        result.headers.update({"Cache-Control":"no-store, private","Referrer-Policy":"no-referrer",
                               "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
                               "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
                               "Strict-Transport-Security":"max-age=31536000","X-Robots-Tag":"noindex, nofollow, noarchive"})
        return result
    app.add_middleware(BaseHTTPMiddleware,dispatch=safeguards)
    return app
