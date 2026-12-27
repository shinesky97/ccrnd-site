---
layout: page
title: 자료실
permalink: /downloads/
seo_title: "자료실 - 급여대장, 원천징수영수증, 부가가치세 신고서, 법인세 신고서 서식 다운로드"
description: 급여대장·급여명세서 엑셀 양식, 근로소득 원천징수영수증, 근로소득 원천징수부, 원천징수이행상황신고서, 부가가치세 신고서, 법인세 신고서 등 주요 법정 서식 최신판을 PDF와 한글 파일로 내려받을 수 있습니다.
keywords: [급여대장 양식, 급여명세서 양식, 근로소득 원천징수영수증 서식, 근로소득 원천징수부, 원천징수이행상황신고서, 부가가치세 신고서 서식, 법인세 신고서 서식, 임금명세서 기재사항, 세금계산서합계표, 법정 서식 다운로드]
lead: 주요 서식을 내려받고, 필요한 자료와 견적을 요청하세요.
---

## 서식 내려받기

법정 서식은 국가법령정보센터 원본 파일입니다. 매월 말 개정 여부를 확인해 최신판으로 바꿉니다.
(최근 확인일: {{ site.data.forms.checked_on }})

### 급여대장·급여명세서

<ul class="dl-list">
  <li>
    <span class="badge bg-accounting">엑셀</span>
    <span class="dl-name">급여대장·급여명세서 양식
      <small>급여대장에 입력하면 직원별 급여명세서가 채워집니다. 임금명세서 법정 기재사항(근로기준법 시행령 제27조의2) 반영</small></span>
    <a class="dl-get" href="/assets/files/payroll-ledger-payslip.xlsx" download>내려받기 →</a>
  </li>
</ul>

임금명세서는 법정 서식이 없고 기재사항만 법으로 정해져 있습니다.
임금대장(별지 제17호서식)과 근로자 명부(별지 제16호서식)의 법정 서식은 [근로기준법 시행규칙](https://www.law.go.kr/법령/근로기준법시행규칙)에서 받을 수 있습니다.

{% assign groups = "payroll|인건비·원천징수,vat|부가가치세,corporate|법인세" | split: "," %}
{%- for g in groups -%}
{%- assign gp = g | split: "|" -%}
{%- assign items = site.data.forms.forms | where: "group", gp[0] | where_exp: "f", "f.file" %}

### {{ gp[1] }}

<div class="table-wrap">
<table class="forms-table">
<thead><tr><th>서식</th><th>근거</th><th>최종 개정</th><th>받기</th></tr></thead>
<tbody>
{%- for f in items %}
<tr>
<td>{{ f.name }}</td>
<td>{{ f.law }} {{ f.form_no }}</td>
<td>{{ f.revised | replace: "-", "." }}</td>
<td><a href="/assets/files/forms/{{ f.file }}.pdf" download>PDF</a> · <a href="/assets/files/forms/{{ f.file }}.hwp" download>한글</a></td>
</tr>
{%- endfor %}
</tbody>
</table>
</div>
{% endfor %}

같은 호의 가지 서식은 한 파일에 함께 들어 있습니다. 예를 들어 근로소득 원천징수영수증 파일에는 퇴직소득 원천징수영수증과 일용근로소득 지급명세서가 함께 있습니다.
신고는 홈택스에서 전자로 하는 것이 일반적이며, 서식은 작성 항목을 미리 확인하는 데 쓰입니다.

## 자료·견적 요청

필요한 항목을 눌러 요청하시면 자료나 견적을 회신합니다. 목록에 없는 자료는
[이메일로 문의](mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20자료%20요청)하세요.

<ul class="dl-list">
  <li>
    <span class="badge bg-accounting">견적</span>
    <span class="dl-name">회계감사 견적서 요청
      <small>외부감사, 공익법인·공동주택·조합 회계감사 견적</small></span>
    <a class="dl-get" href="mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20회계감사%20견적서%20요청&body=기관명/사업명%3A%20%0A감사%20종류%3A%20%0A대상%20기간%3A%20%0A연락처%3A%20">견적 요청 →</a>
  </li>
  <li>
    <span class="badge bg-tax">체크리스트</span>
    <span class="dl-name">법인사업자 법인세 신고 체크리스트
      <small>법인세 신고 전 확인할 항목과 필요 서류</small></span>
    <a class="dl-get" href="mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20법인세%20신고%20체크리스트%20요청">자료 요청 →</a>
  </li>
  <li>
    <span class="badge bg-tax">가이드</span>
    <span class="dl-name">개인사업자 종합소득세 준비 가이드
      <small>업종·규모별 준비 자료와 절세 항목</small></span>
    <a class="dl-get" href="mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20종합소득세%20준비%20가이드%20요청">자료 요청 →</a>
  </li>
  <li>
    <span class="badge bg-tax">체크리스트</span>
    <span class="dl-name">부가가치세 신고 준비 체크리스트
      <small>매입·매출 증빙, 공제·불공제 항목 점검표</small></span>
    <a class="dl-get" href="mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20부가세%20신고%20체크리스트%20요청">자료 요청 →</a>
  </li>
  <li>
    <span class="badge bg-settlement">견적</span>
    <span class="dl-name">사업비 정산 견적서 요청
      <small>국고보조금·지방보조금·연구개발비 정산검증 견적</small></span>
    <a class="dl-get" href="mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20사업비%20정산%20견적서%20요청&body=사업명%3A%20%0A사업%20규모%2F기간%3A%20%0A수행기관%3A%20%0A연락처%3A%20">견적 요청 →</a>
  </li>
  <li>
    <span class="badge bg-settlement">서식</span>
    <span class="dl-name">사업비 관리 샘플 서식 (엑셀)
      <small>집행기준 요약표, 집행내역 대장, 인건비 참여율표, 정산 전 자가점검표 등 9종</small></span>
    <a class="dl-get" href="/claude-subsidy-management/">서식 보기 →</a>
  </li>
  <li>
    <span class="badge bg-accounting">상담</span>
    <span class="dl-name">결산·기장 대행 상담 요청
      <small>월 기장과 결산 대행 방식, 비용 상담</small></span>
    <a class="dl-get" href="mailto:seulgison@atcc.co.kr?subject=[ccrnd.com]%20결산·기장%20상담%20요청">상담 요청 →</a>
  </li>
</ul>

<div class="callout" markdown="1">
요청할 때 **기관명(상호), 사업 내용, 대상 기간, 연락처**를 함께 적어 주세요.
급한 문의는 [문의하기](/contact/)로 보내 주세요.
</div>
