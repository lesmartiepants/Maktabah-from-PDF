/* Maktaba reader: prefs, progress bar, reading position, index search. Vanilla, no deps. */
(() => {
  const D = document, R = D.documentElement;
  const ls = {
    g: k => { try { return localStorage.getItem(k); } catch (e) { return null; } },
    s: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  let P = {};
  try { P = JSON.parse(ls.g('maktaba:prefs') || '{}') || {}; } catch (e) {}
  const save = () => ls.s('maktaba:prefs', JSON.stringify(P));
  const $$ = s => [...D.querySelectorAll(s)];

  // theme + font size
  const theme = () => P.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'night' : 'chalk');
  const paint = () => $$('.sw').forEach(b => b.setAttribute('aria-pressed', b.dataset.theme === theme()));
  paint();
  $$('.sw').forEach(b => b.addEventListener('click', () => {
    P.theme = b.dataset.theme; R.dataset.theme = P.theme; save(); paint();
  }));
  $$('[data-act]').forEach(b => b.addEventListener('click', () => {
    const cur = P.size || parseFloat(getComputedStyle(R).getPropertyValue('--read-size')) || 1.25;
    P.size = Math.min(1.75, Math.max(1, cur + (b.dataset.act === 'larger' ? .125 : -.125)));
    R.style.setProperty('--read-size', P.size + 'rem'); save();
  }));

  // home: filter the index
  const q = D.getElementById('q');
  if (q) {
    const items = $$('.entry'), none = D.getElementById('none');
    q.addEventListener('input', () => {
      const v = q.value.trim().toLowerCase();
      let n = 0;
      items.forEach(e => { const hit = !v || e.dataset.q.includes(v); e.hidden = !hit; n += hit; });
      if (none) none.hidden = n > 0;
    });
  }

  // book: progress hairline + reading position
  const bar = D.querySelector('.progress i'), slug = D.body.dataset.slug;
  if (!bar) return;
  const marks = $$('.pg'), key = 'maktaba:pos:' + slug;
  let tick = 0, saved = ls.g(key);
  const here = () => {
    let c = null;
    for (const m of marks) { if (m.getBoundingClientRect().top < innerHeight * .4) c = m; else break; }
    return c;
  };
  const onScroll = () => {
    if (tick) return;
    tick = setTimeout(() => {
      tick = 0;
      const h = R.scrollHeight - innerHeight;
      bar.style.width = (h > 0 ? scrollY / h * 100 : 0) + '%';
      const c = here();
      if (c && c.id !== saved) { saved = c.id; ls.s(key, saved); }
    }, 250);
  };
  addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  const tgt = saved && D.getElementById(saved);
  if (tgt && !location.hash && scrollY < 50 && saved !== 'p1') {
    const b = D.createElement('button');
    b.className = 'resume'; b.type = 'button'; b.textContent = 'تابع من ' + tgt.textContent;
    b.onclick = () => { tgt.scrollIntoView({ block: 'start' }); b.remove(); };
    D.body.appendChild(b);
  }
})();
