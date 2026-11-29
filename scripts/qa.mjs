// Visual QA for the built site (BUILD_BRIEF.md section 6.8).
//   NODE_PATH=$(npm root -g) node scripts/qa.mjs [--site _site] [--out design/qa]
// Build the site for QA with --base-url / (it is served from the root of a local server).
// Serves the site, screenshots (JPEG) home / book / about on desktop + phone in chalk + night, runs the mechanical
// checks (console errors, fonts, overflow, tap targets, palette, radius, size budget) and writes
// <out>/report.json plus <out>/compare-home*.jpg. It exits 1 on any failure.
// It does NOT fill in design/qa/CHECKLIST.md: a human (or agent) must look at the images for that.
import { createRequire } from 'module';
import { execFileSync, execSync, spawn } from 'child_process';
import fs from 'fs';
import path from 'path';

const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i > 0 ? process.argv[i + 1] : d; };
const SITE = path.resolve(arg('site', '_site'));
const OUT = path.resolve(arg('out', 'design/qa'));
const PORT = Number(arg('port', '8765'));
const REF = path.resolve('design/png/05-cultural-index.jpg');
fs.mkdirSync(OUT, { recursive: true });

function loadPlaywright() {
  const req = createRequire(import.meta.url);
  try { return req('playwright'); } catch { /* fall through to the global install */ }
  const root = execSync('npm root -g').toString().trim();
  return createRequire(path.join(root, '/'))('playwright');
}
const { chromium, devices } = loadPlaywright();

// ---- palette (BUILD_BRIEF 6.1) ------------------------------------------------------------
const TOKENS = ['#DDE3D6', '#2A3A33', '#F4F3EE', '#B7ACCF', '#3E9068', '#2F7A57', '#E9ECE4', '#C9CFC2', '#4B5A52',
  '#D3DACB', '#18211D', '#1F2B26', '#E6EAE2', '#A9B5AC', '#33443C', '#8CC5A5', '#A7D6BB'];
const toRgb = h => `rgb(${[1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)).join(', ')})`;
const ALLOWED = new Set(TOKENS.map(toRgb));

// ---- static server ---------------------------------------------------------------------------
const server = spawn('python3', ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1', '--directory', SITE],
  { stdio: 'ignore' });
const stop = () => { try { server.kill(); } catch { /* already gone */ } };
process.on('exit', stop);
const base = `http://127.0.0.1:${PORT}`;
for (let i = 0; i < 50; i++) {
  try { if ((await fetch(base + '/')).ok) break; } catch { /* not up yet */ }
  await new Promise(r => setTimeout(r, 100));
}

const lib = JSON.parse(fs.readFileSync(path.join(SITE, 'library.json'), 'utf8'));
const book = lib.length ? lib[lib.length - 1] : null;
const pages = [{ name: 'home', url: '/' }, { name: 'about', url: '/about.html' }];
if (book) pages.push({ name: 'book', url: book.url });

const proxy = process.env.HTTPS_PROXY || process.env.https_proxy;
// Sandboxes route outbound traffic (Google Fonts) through a proxy; the local test server must bypass it.
const browser = await chromium.launch(proxy ? { proxy: { server: proxy, bypass: '127.0.0.1,localhost' } } : {});
const failures = [];
const report = { runs: [] };
const fail = (run, msg) => { failures.push(`${run}: ${msg}`); };

const VIEWPORTS = {
  '1440': { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 },
  '390': { ...devices['iPhone 13'], viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 },
};
const THEMES = ['chalk', 'night'];
const JPG = { type: 'jpeg', quality: 80 };   // JPEG keeps design/qa small: every QA run is committed

// Runs in the page: audits colours, radii and tap targets of everything visible.
function audit({ allowed, phone }) {
  const okRgba = /^rgba\(42, 58, 51, [\d.]+\)$/;
  const bad = new Map(), radii = new Set(), taps = [];
  const sel = el => el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : '');
  const okColour = c => !c || c === 'rgba(0, 0, 0, 0)' || c === 'transparent' || allowed.includes(c) || okRgba.test(c);
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    if (['SCRIPT', 'STYLE', 'IMG', 'SVG', 'CIRCLE', 'PATH'].includes(el.tagName.toUpperCase())) continue;
    const props = [['color', cs.color], ['background-color', cs.backgroundColor]];
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
      if (parseFloat(cs['border' + side + 'Width']) > 0 && cs['border' + side + 'Style'] !== 'none') props.push(['border-' + side.toLowerCase(), cs['border' + side + 'Color']]);
    }
    if (el.tagName.toLowerCase() === 'i' || el.tagName.toLowerCase() === 'b') { /* fall through: still audited */ }
    for (const [p, v] of props) {
      if (!okColour(v)) { const k = `${sel(el)} ${p} ${v}`; bad.set(k, (bad.get(k) || 0) + 1); }
    }
    const r = ['TopLeft', 'TopRight', 'BottomLeft', 'BottomRight'].map(c => cs['border' + c + 'Radius']);
    if (r.some(x => x !== '0px')) radii.add(sel(el) + ' ' + r.join('/'));
  }
  if (phone) {
    const q = 'a.entry,.btn,.bar button,.bar-link,.mast-nav a,.mast-name,.toc a,.b-meta a,input[type=search],.sw,.resume';
    for (const el of document.querySelectorAll(q)) {
      const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
      if (cs.display === 'none' || r.width === 0) continue;
      if (r.height < 43.5 || r.width < 43.5) taps.push(`${sel(el)} ${Math.round(r.width)}x${Math.round(r.height)}`);
    }
  }
  // thumbnail labels: text on its solid band must keep a high contrast ratio, whatever image is behind
  const lum = c => { const m = c.match(/[\d.]+/g).map(Number); const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
    return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); };
  const ratio = (x, y) => { const [h, l] = [lum(x), lum(y)].sort((u, v) => v - u); return (h + .05) / (l + .05); };
  const labels = [];
  for (const el of document.querySelectorAll('.tlabel')) {
    const bg = getComputedStyle(el).backgroundColor;
    for (const [q, min] of [['.etitle', 7], ['.emeta', 4.5]]) {
      const t = el.querySelector(q); if (!t) continue;
      const r = ratio(getComputedStyle(t).color, bg);
      if (r < min) labels.push(`${q} contrast ${r.toFixed(1)} < ${min}`);
    }
    const th = el.parentElement.getBoundingClientRect(), lb = el.getBoundingClientRect();
    if (lb.height > th.height * 0.6) labels.push(`label covers ${(100 * lb.height / th.height).toFixed(0)}% of its thumbnail`);
  }
  const fonts = [...new Set([...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/"/g, '')))];
  return { bad: [...bad.entries()], radii: [...radii], taps, labels, fonts, scrollW: document.documentElement.scrollWidth };
}

for (const [vpName, vp] of Object.entries(VIEWPORTS)) {
  for (const theme of THEMES) {
    const ctx = await browser.newContext(vp);
    await ctx.addInitScript(t => { try { localStorage.setItem('maktaba:prefs', JSON.stringify({ theme: t })); } catch { /* blocked */ } }, theme);
    for (const pg of pages) {
      const run = `${pg.name}-${vpName}-${theme}`;
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', e => errors.push('pageerror: ' + e.message));
      page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
      page.on('requestfailed', r => { if (r.url().startsWith(base)) errors.push('request failed: ' + r.url()); });
      await page.goto(base + pg.url, { waitUntil: 'networkidle' });
      await page.evaluate(() => document.fonts.ready);
      const a = await page.evaluate(audit, { allowed: [...ALLOWED], phone: vpName === '390' });
      for (const e of errors) fail(run, e);
      for (const need of ['Noto Naskh Arabic', 'Inter Tight']) {
        if (!a.fonts.includes(need)) fail(run, `font not loaded: ${need} (loaded: ${a.fonts.join(', ') || 'none'})`);
      }
      if (vpName === '390' && a.scrollW > 390) fail(run, `horizontal scroll: scrollWidth ${a.scrollW} > 390`);
      for (const [k, n] of a.bad) fail(run, `colour outside the palette: ${k} (x${n})`);
      for (const r of a.radii) fail(run, `rounded corners: ${r}`);
      for (const t of a.taps) fail(run, `tap target under 44px: ${t}`);
      for (const l of a.labels) fail(run, `thumbnail label: ${l}`);
      const file = path.join(OUT, `${run}.jpg`);
      if (pg.name === 'book') {
        const h = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.screenshot({ path: file, fullPage: true, ...JPG, clip: { x: 0, y: 0, width: vp.viewport.width, height: Math.min(h, 3200) } });
        if (vpName === '1440' || theme === 'chalk') {
          const has = await page.evaluate(() => !!document.getElementById('p5'));
          const anchor = has ? '#p5' : '';
          await page.goto(base + pg.url + anchor, { waitUntil: 'networkidle' });
          await page.evaluate(() => document.fonts.ready);
          await page.screenshot({ path: path.join(OUT, `book-p5-${vpName}-${theme}.jpg`), ...JPG });
        }
      } else {
        await page.screenshot({ path: file, fullPage: true, ...JPG });
      }
      report.runs.push({ run, fonts: a.fonts, scrollW: a.scrollW });
      await page.close();
    }
    await ctx.close();
  }
}

// ---- size budget: book HTML minus the text, plus CSS + JS, must stay under 60 KB --------------
if (book) {
  const dir = path.join(SITE, 'books', book.slug);
  const html = fs.statSync(path.join(dir, 'index.html')).size;
  const text = fs.statSync(path.join(dir, 'book.md')).size;
  const css = fs.statSync(path.join(SITE, 'assets/style.css')).size;
  const js = fs.statSync(path.join(SITE, 'assets/reader.js')).size;
  const overhead = html - text + css + js;
  report.sizeBudget = { html, text, css, js, overhead };
  if (overhead >= 60 * 1024) fail('size', `book page overhead ${overhead} B >= 60 KB`);
}

// ---- side-by-side with the reference (Pillow) ---------------------------------------------------
const py = `
import sys
from PIL import Image
ref, mine, out, w = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
a, b = Image.open(ref).convert('RGB'), Image.open(mine).convert('RGB')
H = 1460
b = b.crop((0, 0, b.width, min(H, b.height)))
a = a.resize((w, round(a.height * w / a.width)))
b = b.resize((w, round(b.height * w / b.width)))
h = max(a.height, b.height)
sheet = Image.new('RGB', (w * 2 + 24, h), (255, 255, 255))
sheet.paste(a, (0, 0)); sheet.paste(b, (w + 24, 0))
sheet.save(out, quality=88)
`;
const mine = path.join(OUT, 'home-1440-chalk.jpg');
if (fs.existsSync(REF) && fs.existsSync(mine)) {
  execFileSync('python3', ['-I', '-c', py, REF, mine, path.join(OUT, 'compare-home.jpg'), '1000']);
}

await browser.close();
stop();
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify({ ...report, failures }, null, 2));
if (failures.length) {
  console.error(`QA FAILED (${failures.length}):\n - ` + failures.join('\n - '));
  process.exit(1);
}
console.log(`QA mechanical checks passed (${report.runs.length} runs). Now look at the images in ${OUT} and fill in CHECKLIST.md.`);
process.exit(0);
