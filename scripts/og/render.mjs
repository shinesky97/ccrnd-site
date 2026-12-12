// 인사이트 글 OG 이미지 만들기
//   node scripts/og/render.mjs <slug> <CATEGORY> '<em>강조</em><br>둘째 줄' '칩1 <b>값</b>|칩2|칩3'
// → assets/img/og/<slug>.png
// 프로젝트에 playwright 가 없으면 전역 설치본(클라우드 세션 기본 경로)을 씁니다.
const { chromium } = await import('playwright').catch(() => import('/opt/node22/lib/node_modules/playwright/index.mjs'));
import path from 'path';
const DIR = path.dirname(new URL(import.meta.url).pathname);
const [slug, cat, t, chips] = process.argv.slice(2);
if (!slug || !t) { console.error('사용법: node render.mjs <slug> <CATEGORY> <title-html> <chips>'); process.exit(1); }
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1200, height: 630 } });
await p.goto('file://' + path.join(DIR, 'og.html') + '?' + new URLSearchParams({ cat, t, chips: chips || '' }));
await p.evaluate(() => window.READY);
await p.waitForTimeout(200);
const out = path.join(DIR, '../../assets/img/og', slug + '.png');
await p.screenshot({ path: out });
console.log('ok', out);
await b.close();
