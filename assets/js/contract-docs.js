// 전자계약 공통 모듈 - 서류 렌더링, 숫자 입력 제한, 서명 패드
// 서명 페이지(/sign/)와 관리자 계약 관리(/admin/contracts/)가 함께 씁니다.

export const DOC_VERSION = '2026-12-v2';

export const EUL = {
  name: '회계법인 창천',
  person: '손슬기',
  personTitle: '손슬기 회계사',
  bizno: '889-87-01081',
  tel: '010-4353-2560',
  address: '서울특별시 강남구 선릉로131길 16, 우노빌딩 7층 회계법인창천'
};

export const INS_AGENT = {
  name: '노무법인한길 안산지점',
  address: '경기도 안산시 단원구 중앙대로 829 (고잔동) 106호',
  ceo: '강만석',
  tel: '031) 410-8700',
  fax: '031) 360-4333'
};

// CMS 원본 양식의 은행 체크 항목(순서·표기 그대로). name 은 고객 화면 선택지, 빈 값이면 선택지에 내지 않습니다.
export const CMS_BANKS = [
  [['□국민은행', '국민은행'], ['□농    협', '농협'], ['□우리은행', '우리은행'], ['□신한은행', '신한은행'], ['□하나은행', '하나은행'], ['□기업은행', '기업은행']],
  [['□제일은행', 'SC제일은행'], ['□외환은행', ''], ['□씨티은행', '씨티은행'], ['□광주은행', '광주은행'], ['□전북은행', '전북은행'], ['□제주은행', '제주은행']],
  [['□경남은행', '경남은행'], ['□부산은행', '부산은행'], ['□대구은행', 'iM뱅크(대구은행)'], ['□신  협', '신협'], ['□새 마 을', '새마을금고'], ['□우 체 국', '우체국'], ['□수 협', '수협']]
];
export const BANKS = CMS_BANKS.flat().map((b) => b[1]).filter(Boolean);

export const TYPE_LABEL = { bookkeeping: '기장대리', advisory: '세무고문' };

/* ───────── 표시용 포맷 ───────── */
export const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export const digits = (s) => String(s == null ? '' : s).replace(/\D/g, '');
export const won = (n) => (Number(n) || 0).toLocaleString('ko-KR');

export function fmtBiz(v) {
  const d = digits(v).slice(0, 10);
  if (d.length <= 3) return d;
  if (d.length <= 5) return d.slice(0, 3) + '-' + d.slice(3);
  return d.slice(0, 3) + '-' + d.slice(3, 5) + '-' + d.slice(5);
}
export function fmtPhone(v) {
  const d = digits(v).slice(0, 11);
  if (d.startsWith('02')) {
    if (d.length <= 2) return d;
    if (d.length <= 5) return d.slice(0, 2) + '-' + d.slice(2);
    if (d.length <= 9) return d.slice(0, 2) + '-' + d.slice(2, d.length - 4) + '-' + d.slice(-4);
    return d.slice(0, 2) + '-' + d.slice(2, 6) + '-' + d.slice(6, 10);
  }
  if (d.length <= 3) return d;
  if (d.length <= 7) return d.slice(0, 3) + '-' + d.slice(3);
  if (d.length <= 10) return d.slice(0, 3) + '-' + d.slice(3, d.length - 4) + '-' + d.slice(-4);
  return d.slice(0, 3) + '-' + d.slice(3, 7) + '-' + d.slice(7);
}
export function fmtCorp(v) {
  const d = digits(v).slice(0, 13);
  return d.length > 6 ? d.slice(0, 6) + '-' + d.slice(6) : d;
}
export function fmtMoney(v) {
  const d = digits(v).slice(0, 10);
  return d ? Number(d).toLocaleString('ko-KR') : '';
}
export function dateK(d) {
  const t = d instanceof Date ? d : new Date(d);
  if (isNaN(t)) return '';
  return `${t.getFullYear()}년 ${t.getMonth() + 1}월 ${t.getDate()}일`;
}

/* ───────── 숫자 전용 입력 ─────────
   data-num="digits|biz|phone|corp|money" 가 붙은 입력란은 숫자만 받습니다.
   (한글·영문·기호는 입력 즉시 지워지고, 모바일에서는 숫자 키패드가 뜹니다) */
const NUM_FMT = {
  digits: (v, el) => digits(v).slice(0, Number(el.dataset.max) || 30),
  biz: fmtBiz, phone: fmtPhone, corp: fmtCorp, money: fmtMoney
};
export function bindNumeric(root) {
  root.querySelectorAll('input[data-num]').forEach((el) => {
    el.setAttribute('inputmode', 'numeric');
    el.setAttribute('autocomplete', el.getAttribute('autocomplete') || 'off');
    const apply = () => {
      const f = NUM_FMT[el.dataset.num] || NUM_FMT.digits;
      const next = f(el.value, el);
      if (next !== el.value) el.value = next;
    };
    el.addEventListener('input', apply);
    el.addEventListener('blur', apply);
    apply();
  });
}

/* ───────── 서명 패드 ───────── */
export function createSignPad(canvas) {
  const ctx = canvas.getContext('2d');
  let drawing = false, dirty = false, last = null;
  const listeners = [];
  function resize() {
    const keep = dirty ? canvas.toDataURL('image/png') : null;
    const r = canvas.getBoundingClientRect();
    if (!r.width) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(r.width * dpr);
    canvas.height = Math.round(r.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.lineWidth = 2.6; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#111827';
    if (keep) { const img = new Image(); img.onload = () => ctx.drawImage(img, 0, 0, r.width, r.height); img.src = keep; }
  }
  const pos = (e) => { const r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  canvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
    drawing = true; last = pos(e);
    ctx.beginPath(); ctx.arc(last.x, last.y, 1.2, 0, Math.PI * 2); ctx.fillStyle = '#111827'; ctx.fill();
    if (!dirty) { dirty = true; listeners.forEach((f) => f(true)); }
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!drawing) return;
    e.preventDefault();
    const p = pos(e);
    ctx.beginPath(); ctx.moveTo(last.x, last.y); ctx.lineTo(p.x, p.y); ctx.stroke();
    last = p;
  });
  const end = () => { drawing = false; };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  window.addEventListener('resize', resize);
  resize();
  return {
    resize,
    isEmpty: () => !dirty,
    clear() { ctx.clearRect(0, 0, canvas.width, canvas.height); dirty = false; listeners.forEach((f) => f(false)); },
    onChange(f) { listeners.push(f); },
    // 저장용: 가로 600px 로 줄인 투명 PNG
    toDataURL() {
      const out = document.createElement('canvas');
      const w = 600, h = Math.round(600 * canvas.height / canvas.width);
      out.width = w; out.height = h;
      out.getContext('2d').drawImage(canvas, 0, 0, w, h);
      return out.toDataURL('image/png');
    }
  };
}

/* ───────── 도장 이미지 ─────────
   사진을 가로·세로 최대 420px 로 줄이고, 흰 종이 배경을 투명하게 바꿔 data URL 로 돌려줍니다. */
export function loadSealImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('image')); };
    img.onload = () => {
      URL.revokeObjectURL(url);
      const make = (max) => {
        const k = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement('canvas');
        c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
        const x = c.getContext('2d'); x.drawImage(img, 0, 0, c.width, c.height);
        const d = x.getImageData(0, 0, c.width, c.height), a = d.data;
        for (let i = 0; i < a.length; i += 4) {
          const mn = Math.min(a[i], a[i + 1], a[i + 2]), mx = Math.max(a[i], a[i + 1], a[i + 2]);
          if (mn > 185 && mx - mn < 45) a[i + 3] = 0;                 // 밝고 무채색인 부분 = 종이
          else if (mn > 150 && mx - mn < 45) a[i + 3] = Math.round(a[i + 3] * (185 - mn) / 35);
        }
        x.putImageData(d, 0, 0);
        return c.toDataURL('image/png');
      };
      let out = make(420);
      for (const m of [320, 240, 180]) { if (out.length <= 250000) break; out = make(m); }
      if (out.length > 280000) return reject(new Error('size'));
      resolve(out);
    };
    img.src = url;
  });
}

/* ───────── PDF 만들기 ─────────
   서류(.sheet)를 A4 폭으로 다시 그려 이미지로 찍은 뒤 PDF 로 묶습니다. Blob 을 돌려줍니다.
   base: 사이트 기준 경로(라이브러리 위치) */
function loadScript(src) {
  return new Promise((res, rej) => { const el = document.createElement('script'); el.src = src; el.onload = res; el.onerror = () => rej(new Error('load ' + src)); document.head.appendChild(el); });
}
export async function makePdf(html, base) {
  if (!window.html2canvas) await loadScript(base + 'assets/js/vendor/html2canvas.min.js');
  if (!window.jspdf) await loadScript(base + 'assets/js/vendor/jspdf.umd.min.js');
  const host = document.createElement('div');
  host.className = 'pdf-host';
  host.innerHTML = html;
  document.body.appendChild(host);
  try {
    await Promise.all([...host.querySelectorAll('img')].map((im) => (im.decode ? im.decode().catch(() => {}) : null)));
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    const pdf = new window.jspdf.jsPDF({ unit: 'mm', format: 'a4', compress: true });
    const M = 12, W = 210 - M * 2, H = 297 - M * 2;
    let first = true;
    for (const el of host.querySelectorAll('.sheet, .stamp')) {
      const cv = await window.html2canvas(el, { scale: 1.7, backgroundColor: '#ffffff', logging: false });
      const pageH = Math.floor(cv.width * H / W);
      const ctx = cv.getContext('2d', { willReadFrequently: true });
      let y = 0;
      while (y < cv.height - 2) {
        let h = Math.min(pageH, cv.height - y);
        if (y + h < cv.height) {                      // 글자 줄 한가운데를 자르지 않도록 빈 줄을 찾아 자릅니다
          for (let k = 0; k < 90; k++) {
            const row = ctx.getImageData(0, y + h - 1 - k, cv.width, 1).data;
            let white = true;
            for (let i = 0; i < row.length; i += 16) { if (row[i] < 245 || row[i + 1] < 245 || row[i + 2] < 245) { white = false; break; } }
            if (white) { h -= k; break; }
          }
        }
        const part = document.createElement('canvas'); part.width = cv.width; part.height = h;
        const px = part.getContext('2d'); px.fillStyle = '#fff'; px.fillRect(0, 0, part.width, h); px.drawImage(cv, 0, y, cv.width, h, 0, 0, cv.width, h);
        const isStamp = el.classList.contains('stamp');
        if (!first && !isStamp) pdf.addPage();
        const mmH = h * W / cv.width;
        pdf.addImage(part.toDataURL('image/jpeg', 0.82), 'JPEG', M, isStamp ? 297 - M - mmH : M, W, mmH);
        first = false;
        y += h;
      }
    }
    return pdf.output('blob');
  } finally { host.remove(); }
}
export function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

/* ───────── 변조 확인용 해시 ───────── */
export async function sha256(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, '0')).join('');
}
function sortKeys(v) {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === 'object') return Object.keys(v).sort().reduce((o, k) => { o[k] = sortKeys(v[k]); return o; }, {});
  return v;
}
// 계약 조건 + 입력 내용 + 조문 원문을 한 줄 문자열로 고정해 해시합니다.
export function canonical(terms, form) {
  return JSON.stringify(sortKeys({ v: DOC_VERSION, terms, form, articles: ARTICLES, cms: CMS_TERM_TEXT }));
}

/* ───────── 계약 조문 ───────── */
export const ARTICLES = [
  { t: '제1조 【업무】', p: ['갑은 을을 대리인으로 하여 세무대리업무({TYPE})를 위임하고, 을은 이를 수임한다.'] },
  { t: '제2조 【보수】', p: [
    '① 본 계약에 따른 보수는 월정액 금 {FEE}원(부가가치세 별도)으로 한다.',
    '② 본 계약 이외의 결산서 및 세무조정계산서 작성, 각종 신고대리, 조세신고서류 확인업무, 세무조사 대행에 따른 보수는 제1항의 보수와는 별도로 갑이 부담한다.'] },
  { t: '제3조 【보수의 지급방법】', p: ['보수지급은 아래의 지급방식을 선택하여 매월 {PAYDAY}일까지 지급한다.', '{PAYMETHOD}'] },
  { t: '제4조 【보수지급의 지체】', p: [
    '① 갑이 본 계약에 정한 비용 또는 보수의 지급을 지체한 때에는 을은 위임사무에 착수하지 않거나 그 위임사무의 처리를 중단 또는 사임할 수 있다.',
    '② 전항의 경우 을은 신속하게 갑에게 그 취지를 통보하여야 한다.'] },
  { t: '제5조 【기간】', p: ['본 계약의 유효기간은 계약일로부터 1년간으로 하고, 계약을 종료하고자 할 때에는 계약기간 만료 3개월 전에 서면으로 계약 종료의사를 통지하여야 한다. 다만 계약기간 종료 후 상호 통지가 없는 경우에는 본 계약은 연장되며, 계약은 계속 유효한 것으로 본다.'] },
  { t: '제6조 【의무】', p: ['갑은 본 계약의무 수행에 필요한 증빙자료 및 제반서류를 신속·정확하게 을에게 제공하여야 하며, 을은 갑이 제공한 자료에 의해 합리적이고 타당한 회계기준에 따라 성실하게 업무를 수행하여야 한다.'] },
  { t: '제7조 【비밀엄수】', p: ['을은 계약업무 수행 과정에서 지득한 갑의 비밀을 누설하지 아니한다.'] },
  { t: '제8조 【업무수행불능 및 책임】', p: [
    '① 갑이 제공한 자료의 불비 및 사실과 다른 자료의 제시 등의 사유로 본 계약업무 수행이 불가능할 경우에 발생하는 문제에 대하여 을은 그 책임을 지지 아니한다. 이러한 경우에도 월정액을 지불하여야 한다.',
    '② 을은 갑이 제공한 자료에 대하여 신뢰성이 있는 것으로 간주하여 회계처리 하는 것이므로 갑이 제공한 자료에 허위사항이 있거나 요구자료의 지연제시 또는 미제출로 인해서 장래 갑에게 불이익한 행정처분 등이 발생할 경우 갑은 을에게 그 책임을 묻지 않기로 한다.',
    '③ 천재지변 기타 이에 준하는 사유로 본 계약을 수행할 수 없을 때는 본 계약 불이행의 책임은 갑·을 쌍방에게 없는 것으로 한다.'] },
  { t: '제9조 【계약해지】', p: [
    '① 갑의 사정에 의해 본 계약이 해지될 경우 해약 이후에 야기되는 세무처리에 대하여 을은 그 책임을 지지 아니한다.',
    '② 갑이 본 계약에 정한 의무를 이행하지 아니하거나 위임사무의 내용에 관하여 제공한 자료가 불비 및 허위인 때에는, 고의가 아닌 경우라도 을은 이 계약을 해지하고 사임할 수 있다.',
    '③ 을의 사정에 의해 본 계약업무를 수행하지 못할 경우 을은 그 시점까지 모든 업무를 정리하고 갑과 을은 상호 협의하여 본 계약업무를 종결시키기로 한다.'] },
  { t: '제10조 【분쟁의 해결】', p: ['본 계약에서 발생한 분쟁은 합의에 의하여 해결함을 원칙으로 하고, 당사자 사이에 해결되지 않은 분쟁은 중재법에 의한 중재기관의 중재에 의하여 최종 해결한다.'] },
  { t: '제11조 【기타】', p: ['본 계약에 명시되지 아니한 사항은 일반 상관례에 따라 상호 협의하여 결정한다.'] }
];


const INS_ITEMS = [
  '1. 보수총액 및 근로자 고용정보 신고에 관한 사무',
  '2. 보험료 신고에 관한 사무',
  '3. 보험관계 성립, 변경, 소멸 등의 신고에 관한 사무',
  '4. 기타 관계 법령 및 규정 등에 의하여 사업주가 근로복지공단이나 지방고용노동관서에 신고 또는 보고하여야 할 보험사무',
  '5. 피보험자격의 취득·상실 및 근로내역확인 신고 등 피보험자관리에 관한 사무(고용보험에 한함)'
];

/* ───────── 서류 렌더링 ───────── */
const box = (on) => (on ? '☑' : '□');
const blank = (v, w) => (v ? esc(v) : `<span class="blank" style="min-width:${w || 5}em"></span>`);
const sigImg = (src, type) => (src ? `<img class="sig-img${type === 'seal' ? ' sig-seal' : ''}" src="${esc(src)}" alt="${type === 'seal' ? '도장' : '서명'}">` : '<span class="sig-wait">(서명 또는 인)</span>');

export function usesCms(c, f) { return !!(c.docs && c.docs.cms) && f.payMethod === 'cms'; }
export function usesIns(c) { return !!(c.docs && c.docs.insurance); }

function payMethodText(c, f) {
  const b = c.bank || {};
  const cms = f.payMethod === 'cms', tr = f.payMethod === 'transfer';
  return `${box(cms)} CMS-자동이체<br>${box(tr)} 계좌이체 - 예금주: ${blank(b.holder, 6)} 금융기관: ${blank(b.name, 6)} 계좌번호: ${blank(b.account, 10)}`;
}

function contractSheet(c, f, sigs, date, opts) {
  const blank = !!(opts && opts.blank);
  const type = `${box(c.type === 'bookkeeping')} 기장대리 ${box(c.type === 'advisory')} 세무고문`;
  const fill = (s) => esc(s)
    .replace('{TYPE}', type)
    .replace('{FEE}', `<b>${won(c.fee)}</b>`)
    .replace('{PAYDAY}', `<b>${esc(c.payDay)}</b>`);
  const arts = ARTICLES.map((a) =>
    `<h3>${esc(a.t)}</h3>` + a.p.map((p) => (p === '{PAYMETHOD}' ? `<p class="ind">${payMethodText(c, f)}</p>` : `<p>${fill(p)}</p>`)).join('')
  ).join('');
  return `<article class="sheet">
  <h2 class="sheet-title">세무대리 계약서</h2>
  <p class="sheet-type">${type}</p>
  <h4>위임인(갑)</h4>
  <table class="dt">
    <tr><th>회사명</th><td>${esc(f.company)}</td><th>대표자명</th><td>${esc(f.ceo)}</td></tr>
    <tr><th>사업자등록번호</th><td>${esc(fmtBiz(f.bizno))}</td><th>주민/법인번호</th><td>${esc(f.corpno ? fmtCorp(f.corpno) : '')}</td></tr>
    <tr><th>연락처</th><td>${esc(fmtPhone(f.phone))}</td><th>E-mail 또는 팩스</th><td>${esc(f.email)}</td></tr>
    <tr><th>주소</th><td colspan="3">${esc(f.address)}</td></tr>
  </table>
  <h4>수임인(을)</h4>
  <table class="dt">
    <tr><th>회사명</th><td>${EUL.name}</td><th>담당회계사</th><td>${EUL.personTitle}</td></tr>
    <tr><th>사업자등록번호</th><td>${EUL.bizno}</td><th>연락처</th><td>${EUL.tel}</td></tr>
    <tr><th>주소</th><td colspan="3">${EUL.address}</td></tr>
  </table>
  <p class="lead-line">위 당사자는 세무대리업무에 관한 위임계약을 다음과 같이 체결한다.</p>
  ${arts}
  <p class="closing">이 계약의 성립을 증명하기 위하여 계약서를 전자문서로 작성하여, 갑과 을이 각각 서명한 후 각자 보관한다.</p>
  <p class="sheet-date">${date ? esc(dateK(date)) : '20&nbsp;&nbsp;&nbsp;&nbsp;년&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;월&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;일'}</p>
  <table class="sign-t">
    <tr><th rowspan="2">갑</th><td>회사명 : ${esc(f.company)}</td></tr>
    <tr><td>대표자 : ${esc(f.ceo)} ${sigImg(sigs.main, sigs.mainType)}</td></tr>
    <tr><th rowspan="2">을</th><td>회계법인명 : ${EUL.name}</td></tr>
    <tr><td>담당자 : ${EUL.person} ${c.eulSign ? sigImg(c.eulSign) : `<span class="sig-wait">${blank ? '(서명 또는 인)' : '(전자서명)'}</span>`}</td></tr>
  </table>
</article>`;
}

function basicSheet(c, f, opts) {
  const secret = (v) => (v ? (opts.admin ? esc(v) : '입력함 (보안을 위해 표시하지 않습니다)') : '');
  return `<article class="sheet">
  <h2 class="sheet-title sm">거래처 기초자료</h2>
  <table class="dt">
    <tr><th>담당자</th><td colspan="3">${EUL.personTitle}</td></tr>
    <tr><th>기존 세무대리인</th><td>${esc(f.prevAgent)}</td><th>연락처</th><td>${esc(f.prevAgentTel ? fmtPhone(f.prevAgentTel) : '')}</td></tr>
    <tr><th>홈택스<br><small>(카드매입 조회용)</small></th><td>ID : ${esc(f.hometaxId)}</td><th>비밀번호</th><td>${secret(f.hometaxPw)}</td></tr>
    <tr><th>여신금융협회<br><small>(카드매출 조회용)</small></th><td>ID : ${esc(f.cardId)}</td><th>비밀번호</th><td>${secret(f.cardPw)}</td></tr>
    <tr><th>요청사항</th><td colspan="3" class="pre">${esc(f.request)}</td></tr>
  </table>
</article>`;
}

// CMS 출금이체신청서: 원본 한글 양식과 같은 표 구조(행·열·병합·칸 비율)와 같은 문구로 그립니다.
const CMS_TERM_TEXT = [
  ['CMS 출금이체 약관', [
    '1. 위의 본인(예금주)이 납부하여야 할 요금에 대하여 별도의 통지 없이 본인의 지정출금계좌에서 수납기관이 정한 지정 출금일(휴일인 경우 익영업일)에 출금대체 납부하여 주십시오.',
    '2. 출금이체를 위하여 지정출금계좌의 예금을 출금하는 경우에는 예금약관이나 약정서의 규정에 불구하고 예금청구서나 수표 없이출금이체 처리절차에 의하여 출금하여도 이의가 없습니다.',
    '3. 출금이체 지정계좌의 예금잔액(자동대출약정이 있는 경우 대출한도 포함)이 지정 출금일 현재 수납기관의 청구금액보다 부족하거나, 예금의 지급제한 또는 약정대출의 연체 등으로 대체납부가 불가능한 경우의 손해는 본인의 책임으로 하겠습니다.',
    '4. 지정출금일에 동일한 수종의 출금이체청구가 있는 경우의 출금우선순위는 출금은행이 정하는 바에 따르도록 하겠습니다.',
    '5. 출금이체 신규신청에 의한 이체개시일은 수납기관의 사정에 의하여 결정됩니다.',
    '6. 출금이체신청(신규, 해지)은 해당납기일 30일전까지 신청서를 제출하여야 합니다.',
    '7. 출금이체 신청에 의한 지정계좌에서의 출금은 수납기관의 청구대로 출금키로 하며 출금요금에 이의가 있는 경우에는 본인과 수납기관이 협의하여 조정키로 합니다.',
    '8. 출금이체금액은 해당 지정출금일 은행 영업시간 내에 입금된 예금(지정출금일에 입금된 타점권은 제외)에 한하여 출금처리 됩니다.',
    '9. 이 약관은 신청서를 수납기관에 직접 제출하여 출금이체를 신청한 경우에도 적용합니다.']],
  ['개인정보 수집 및 이용동의', [
    '1. 수집 및 이용목적 : 나이스정보통신㈜ 자동이체서비스를 통한 요금 수납, 민원처리 및 상담요청 응답',
    '2. 수집항목 : 성명, 전화번호, 휴대폰번호, 은행명, 계좌번호, 예금주명, 예금주주민번호앞6자리, 이메일',
    '3. 보유 및 이용기간 : 수집·이용 동의일부터 자동이체서비스 종료일(해지일)까지며, 보유는 해지일로부터 5년간 보존 후 파기(관계 법령에 의거)',
    '4. 신청자는 개인정보 수집 및 이용을 거부할 수 있습니다. 단, 거부시 자동이체서비스 신청이 처리되지 않습니다.']],
  ['개인정보 취급 위탁', [
    '1. 결제(자동이체)서비스를 통한 요금 수납, 관련 민원처리 및 상담요청 응답을 위하여 개인정보 취급 업무를 나이스정보통신㈜에 위탁·운영하고 있습니다.',
    '2. 위탁 계약 시 개인정보보호를 위해 위탁업무 수행 목적 외 개인정보 처리 금지, 기술적·관리적 보호조치, 위탁업무의 목적 및 범위, 재위탁 제한, 개인정보에 대한 접근 제한 등 안전성 확보 조치, 위탁업무와 관련하여 보유하고 있는 개인정보의 관리 현황 점검 등 감독에 관한 사항 등을 명확히 규정한 계약을 서면 보관하고 있습니다.',
    '3. 위탁 업체가 변경될 경우, 변경된 업체 명을 인터넷홈페이지, SMS, 전자우편, 서면, 모사전송 등의 방법으로 공개하겠습니다.']],
  ['문자(SMS)발송 동의', ['1. 자동이체 동의 및 처리결과 안내(휴대폰 문자전송)송부에 동의합니다.']]
];

function cmsSheet(c, f, sigs, date, opts) {
  const blank = !!opts.blank;
  const same = f.holderSame !== false;
  const vat = Math.round((Number(c.fee) || 0) * 1.1);
  const idno = digits(f.holderIdno);
  const v = (x) => `<span class="fv">${esc(x || '')}</span>`;
  const banks = CMS_BANKS.map((row) => row.map(([label, name]) => {
    const on = !blank && name && f.bank === name;
    return `<span class="bk">${on ? '☑' + esc(label.slice(1)) : esc(label)}</span>`;
  }).join('')).join('<br>');
  const terms = CMS_TERM_TEXT.map(([t, ps]) => `<b>${esc(t)}</b>` + ps.map((p) => `<p>${esc(p)}</p>`).join('')).join('');
  const d = date instanceof Date ? date : new Date(date);
  const dateLine = blank ? '20&nbsp;&nbsp;&nbsp;&nbsp;년&nbsp;&nbsp;&nbsp;&nbsp;월&nbsp;&nbsp;&nbsp;&nbsp;일' : `${d.getFullYear()} 년 ${d.getMonth() + 1} 월 ${d.getDate()} 일`;
  const boxes = Array.from({ length: 20 }, () => '<td class="nb"></td>').join('');
  const holderSig = blank ? '' : (same ? sigImg(sigs.main, sigs.mainType) : sigImg(sigs.holder));
  const mainSig = blank ? '' : sigImg(sigs.main, sigs.mainType);
  return `<article class="sheet cms">
  <h2 class="cms-title">CMS출금이체신청서 (${blank ? '□' : '☑'}신규, □변경, □해지)</h2>
  <p class="cms-h">◈ 수납기관 및 요금 정보 (수납기관 기재란)</p>
  <table class="ct">
    <colgroup><col style="width:29.2%"><col style="width:22.2%"><col style="width:19.4%"><col style="width:29.2%"></colgroup>
    <tr><th>수납기관명</th><th>자동이체 사유</th><th>금 액</th><th>비 고</th></tr>
    <tr class="c"><td>회계법인창천</td><td>기장료</td><td>${vat ? won(vat) + ' ' : ''}원</td><td>통장기재: 창천기장료</td></tr>
  </table>
  <p class="cms-h">◈ 납부자 정보 (수납기관 기재란)</p>
  <table class="ct">
    <colgroup>${'<col style="width:2.9%">'.repeat(20)}<col style="width:16.1%"><col style="width:25.9%"></colgroup>
    <tr><th colspan="20">납부자 번호(고객번호)</th><th>이체개시 년 월</th><th>지정 출금일</th></tr>
    <tr class="c">${boxes}<td>${d.getFullYear()}.</td><td>매월 ${esc(c.payDay)}일</td></tr>
  </table>
  <p class="cms-h">◈ 출금이체 신청 및 출금동의</p>
  <table class="ct">
    <colgroup><col style="width:3.6%"><col style="width:20.6%"><col style="width:27.3%"><col style="width:19.9%"><col style="width:28%"></colgroup>
    <tr><th colspan="2">신 청 인 명</th><td>${v(f.ceo)}</td><th>전 화 번 호</th><td></td></tr>
    <tr><th colspan="2">휴대폰 번호</th><td>${v(f.phone ? fmtPhone(f.phone) : '')}</td><th>e-mail</th><td>${v(f.email)}</td></tr>
    <tr><th colspan="2">주      소</th><td colspan="3">(        ) ${v(f.address)}</td></tr>
    <tr><th colspan="2">신청계좌 거래은행</th><td colspan="3" class="bks">${banks}</td></tr>
    <tr><th colspan="2">예금주 주민번호앞6자리</th><td colspan="3"><div class="lr">${v(f.holderType === 'corp' ? fmtBiz(idno) : idno)}<span>(법인은 사업자번호 기재)</span></div></td></tr>
    <tr><th colspan="2">지정 출금계좌번호</th><td colspan="3"><div class="lr">${v(digits(f.account))}<span>(*휴대폰번호 등으로 개설된 평생계좌번호는 이용 불가)</span></div></td></tr>
    <tr><th colspan="2">예 금 주 명</th><td>${v(f.holder)}</td><th>예금주 구분</th><td class="c">${box(!blank && f.holderType === 'corp')} 법인 ${box(!blank && f.holderType === 'person')} 개인</td></tr>
    <tr><td colspan="5" class="gap"></td></tr>
    <tr><td colspan="5" class="cms-terms">${terms}</td></tr>
    <tr><td colspan="5" class="cms-agree">
      <p class="b">상기 자동이체 신청과 관련하여 CMS 출금이체약관과 개인정보 수집 및 이용동의, 개인정보 취급 위탁 및<br>문자(SMS)발송에 동의하며, 자동출금이체서비스를 신청합니다.</p>
      <p class="b">◇ 금융거래정보의 제공동의서 ◇</p>
      <p>본 신청과 관련하여 본인은 금융거래정보를 출금이체를 신규 신청하는 때로부터 해지 신청할 때까지 상기 수납기관에 제공하는 것에 대하여 「금융실명거래 및 비밀보장에 관한 법률」의 규정에 따라 동의 합니다.</p>
      <p class="d">${dateLine}</p></td></tr>
    <tr><td class="nbr"></td><td colspan="4" class="nbl sg">
      <table class="ct in"><colgroup><col style="width:16.3%"><col style="width:33.7%"><col style="width:16.3%"><col style="width:33.7%"></colgroup>
        <tr><th>신청인</th><td><span class="fv">${esc(f.ceo || '')}</span> ${mainSig} <span class="ins">(인 또는 서명)</span></td>
            <th>예금주<br>동의란</th><td><span class="fv">${esc(blank ? '' : (f.holder || ''))}</span> ${holderSig} <span class="ins">(인 또는 서명)</span></td></tr>
      </table></td></tr>
    <tr><td class="nbr"></td><td colspan="4" class="nbl nt">*신청인과 예금주가 상이한 경우에는 예금주의 동의 필요하며, 날인 또는 서명은 출금통장의 거래날인, 서명 사용</td></tr>
  </table>
  <p class="cms-rev">&lt;개정 2012. 2. 5.&gt;</p>
</article>`;
}

function insSheet(c, f, sigs, date, opts) {
  return `<article class="sheet">
  <h2 class="sheet-title sm">보험사무대행기관 사무위탁서</h2>
  <p class="note" style="text-align:right">Tel. ${INS_AGENT.tel} / Fax. ${INS_AGENT.fax}</p>
  <table class="dt">
    <tr><th>사업장관리번호</th><td>${esc(digits(f.insMgmtNo))}</td><th>상시사용근로자수</th><td>${f.insWorkers ? esc(digits(f.insWorkers)) + ' 명' : ''}</td></tr>
    <tr><th>사업장명</th><td>${esc(f.company)}</td><th>전화번호</th><td>${esc(fmtPhone(f.phone))}</td></tr>
    <tr><th>소재지</th><td colspan="3">${esc(f.address)}</td></tr>
    <tr><th>대표자</th><td>${esc(f.ceo)}</td><th>사업의 종류</th><td>${esc(f.insBizKind)}</td></tr>
    <tr><th>위탁사항</th><td colspan="3">☑ 고용보험 및 산업재해보상보험(임금채권 및 석면피해구제 포함) 관련 사무
      ${INS_ITEMS.map((s) => `<br>&nbsp;&nbsp;${esc(s)}`).join('')}
      <br>※ 보험사무대행기관이 상기 위탁사항의 처리에 필요한 정보를 근로복지공단에서 제공받는 것에 동의함</td></tr>
    <tr><th>사무처리 시작 연월일(예정)</th><td colspan="3">${esc(f.insStart ? dateK(f.insStart) : '')}</td></tr>
  </table>
  <p class="agree-line">위와 같이 귀 보험사무대행기관에 [√]고용보험 [√]산업재해보상보험(임금채권 및 석면피해구제 포함) 사무의 처리를 위탁합니다.</p>
  <p class="sheet-date">${date ? esc(dateK(date)) : '20&nbsp;&nbsp;&nbsp;&nbsp;년&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;월&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;일'}</p>
  <table class="sign-t">
    <tr><th rowspan="2">위탁사업주</th><td>주소 : ${esc(f.address)}</td></tr>
    <tr><td>성명 : ${esc(f.ceo)} ${sigImg(sigs.main, sigs.mainType)}</td></tr>
  </table>
  <p class="closing">${INS_AGENT.name} 보험사무대행기관 대표 귀하</p>
  <p class="note">보험사무대행기관: ${INS_AGENT.name} / ${INS_AGENT.address} / 대표자 ${INS_AGENT.ceo}</p>
</article>`;
}

// c: 계약 조건(관리자 설정), f: 갑 입력값, sigs: {main, holder}, opts: {admin, date, stamp}
export function renderDocs(c, f, sigs, opts) {
  opts = opts || {}; sigs = sigs || {}; f = f || {};
  const date = opts.date || new Date();
  if (opts.blank) { f = {}; sigs = {}; }
  let html = contractSheet(c, f, sigs, opts.blank ? null : date, opts) + basicSheet(c, f, opts);
  if (opts.blank ? !!(c.docs && c.docs.cms) : usesCms(c, f)) html += cmsSheet(c, f, sigs, date, opts);
  if (usesIns(c)) html += insSheet(c, f, sigs, opts.blank ? null : date, opts);
  if (opts.stamp) html += `<p class="stamp">${esc(opts.stamp)}</p>`;
  return html;
}
