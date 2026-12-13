# ccrnd-site 작업 규칙

공인회계사 손슬기의 홈페이지(Jekyll, www.ccrnd.com)입니다.

## 글쓰기 표기 규칙
- 긴 줄표(—, –)는 쓰지 않습니다. 제목·요약·본문·표·코드 안 문구 모두 하이픈 하나(`-`)를 씁니다.
  - 예: `공익법인 외부회계감사 대상 - 100억·50억·20억 기준`
  - 시간·기간 범위도 하이픈 하나: `09:00-18:00`
- 인사이트 글은 seo_title·description·keywords·faq·image(OG) 를 갖추고, 조문 수치는 현행 법령 원문으로 확인합니다.

## 전자계약 링크 요청 처리
- "계약서 링크 만들어줘" 요청을 받으면 `python3 scripts/contract_link.py --fee <월 보수(부가세 별도)> [--name 거래처명] [--type advisory] [--payday 26] [--no-cms] [--insurance]` 를 실행하고, 출력된 링크를 그대로 전달합니다. 월 보수를 모르면 먼저 물어봅니다.
- 기본값: 기장대리, 매월 26일, CMS 출금이체신청서 포함, 보험사무 위탁서 제외.
- 이렇게 만든 링크는 을 서명이 없는 상태입니다. 고객 서명 후 `/admin/contracts/` 에서 "확정 필요"로 표시되며, 회계사가 조건을 확인하고 을 서명을 넣어 확정해야 한다는 점을 함께 안내합니다.
- 동작 점검은 `python3 scripts/contract_link.py --selftest` (점검용 계약 1건이 관리자 목록에 남습니다). 자세한 내용은 `docs/CONTRACT_SETUP.md`.
