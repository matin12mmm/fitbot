(() => {
const tg = window.Telegram?.WebApp, $ = id => document.getElementById(id);
const fa = n => (n == null || isNaN(n)) ? '–' : Number(n).toLocaleString('fa', { maximumFractionDigits: 1 });
const h = (t, a, ...c) => {
  const e = document.createElement(t);
  for (const k in a || {}) { const v = a[k]; if (k === 'class') e.className = v; else if (k.startsWith('on')) e[k] = v; else e.setAttribute(k, v); }
  for (const x of c.flat()) if (x != null && x !== false) e.append(x.nodeType ? x : document.createTextNode(x));
  return e;
};
let ME = null, PLAN = null, TAB = 'home', DAY = 0;

async function api(path, method = 'GET', body) {
  const r = await fetch('/api/' + path, { method, headers: { 'X-Init-Data': tg?.initData || '', ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(j.detail || 'مشکلی پیش آمد.'); e.status = r.status; throw e; }
  return j;
}
function toast(m) { const t = $('toast'); t.textContent = m; t.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('on'), 2600); }
async function safe(fn) { try { return await fn(); } catch (e) { if (e.status === 402) showPaywall(e.message); else toast(e.message); return null; } }
const num = (ph, v) => h('input', { type: 'number', inputmode: 'decimal', placeholder: ph, value: v ?? '', class: 'in' });

async function showPaywall(msg) {
  if (!ME) { try { ME = await api('me'); } catch (e) {} }
  const P = ME?.pay || {}, uid = tg?.initDataUnsafe?.user?.id || '', box = $('pay');
  const link = 'https://t.me/' + P.admin;
  box.replaceChildren(h('div', { class: 'sheet' },
    h('h2', null, 'اشتراک ویژه'), h('p', { class: 'sub' }, msg || 'برای استفاده بیشتر، اشتراک ویژه را فعال کنید.'),
    P.price && h('div', { class: 'card' }, h('b', null, P.price)),
    P.card && h('div', { class: 'card' }, h('div', { class: 'mu' }, 'شماره کارت'), h('div', { class: 'cardnum' }, P.card), P.holder && h('div', { class: 'mu' }, 'به نام ' + P.holder)),
    h('div', { class: 'card mu' }, `۱. مبلغ را کارت‌به‌کارت کنید. ۲. رسید و آیدی عددی خودتان (${uid}) را برای ادمین بفرستید. ۳. بعد از تایید، اشتراک فعال می‌شود.`),
    P.admin && h('button', { class: 'btn', onclick: () => tg ? tg.openTelegramLink(link) : open(link) }, 'ارسال رسید به ادمین'),
    h('button', { class: 'btn ghost', style: 'margin-top:8px', onclick: () => box.classList.add('hide') }, 'بستن')));
  box.classList.remove('hide');
}
window.showPaywall = showPaywall;

const bars = (e, t) => h('div', null, [['kcal', 'کالری', 'var(--cobalt)'], ['protein', 'پروتئین', '#2E9E6B'], ['carbs', 'کربوهیدرات', 'var(--sun)'], ['fat', 'چربی', 'var(--coral)']].map(([k, l, c]) => {
  const tv = t?.[k], pct = tv ? Math.min(100, e[k] / tv * 100) : 0;
  return h('div', { class: 'brow' }, h('div', { class: 'row' }, h('span', null, l), h('span', { class: 'mu' }, `${fa(e[k])} / ${fa(tv)}`)), h('div', { class: 'track' }, h('i', { style: `width:${pct}%;background:${c}` })));
}));

function chart(ws) {
  if (ws.length < 2) return h('p', { class: 'mu' }, 'برای دیدن نمودار، حداقل دو بار وزن ثبت کنید.');
  const W = 320, H = 140, p = 14, v = ws.map(x => x.weight), mn = Math.min(...v) - 1, mx = Math.max(...v) + 1, ns = 'http://www.w3.org/2000/svg';
  const pts = v.map((y, i) => [p + i * (W - 2 * p) / (v.length - 1), H - p - (y - mn) / (mx - mn) * (H - 2 * p)]);
  const s = document.createElementNS(ns, 'svg'); s.setAttribute('viewBox', `0 0 ${W} ${H}`); s.setAttribute('class', 'chart');
  const set = (el, o) => { for (const k in o) el.setAttribute(k, o[k]); return el; };
  s.append(set(document.createElementNS(ns, 'polyline'), { points: pts.map(a => a.join(',')).join(' '), fill: 'none', stroke: 'var(--cobalt)', 'stroke-width': 3, 'stroke-linejoin': 'round' }));
  pts.forEach(([x, y]) => s.append(set(document.createElementNS(ns, 'circle'), { cx: x, cy: y, r: 4, fill: 'var(--cobalt)' })));
  return h('div', null, s, h('div', { class: 'row mu' }, h('span', null, ws[0].day), h('span', null, ws[ws.length - 1].day)));
}

async function vHome(p) {
  const [n, pr] = await Promise.all([api('nutrition'), api('progress')]);
  const w = pr.weights, now = w[w.length - 1]?.weight, tw = ME.profile?.target_weight;
  const sub = ME.premium ? `اشتراک ویژه تا ${new Date(ME.until * 1000).toLocaleDateString('fa-IR')}` : `رایگان · ${fa(ME.free_left)} برنامه باقی‌مانده`;
  p.append(h('h2', null, `سلام ${tg?.initDataUnsafe?.user?.first_name || ''}`), h('p', { class: 'sub' }, sub),
    h('div', { class: 'grid2' },
      h('div', { class: 'card' }, h('div', { class: 'mu' }, 'وزن فعلی'), h('div', { class: 'big' }, fa(now)), h('div', { class: 'mu' }, 'هدف ' + fa(tw))),
      h('div', { class: 'card' }, h('div', { class: 'mu' }, 'تمرین این هفته'), h('div', { class: 'big' }, fa(pr.sessions_7d)), h('div', { class: 'mu' }, 'از ' + fa(pr.planned_days) + ' جلسه'))),
    h('div', { class: 'card' }, h('b', null, 'تغذیه امروز'), bars(n.eaten, n.target)),
    !ME.premium && h('button', { class: 'btn', onclick: () => showPaywall() }, 'دریافت اشتراک ویژه'));
}

async function vPlan(p) {
  const ov = await api('overload'); const days = PLAN.workout, d = days[DAY] || days[0];
  p.append(h('div', { class: 'card' }, h('div', { class: 'mu' }, 'کالری روزانه (تخمینی)'), h('div', { class: 'big' }, fa(PLAN.calories)),
    PLAN.warnings?.map(w => h('p', { class: 'warn' }, w)), PLAN.intensity && h('p', { class: 'mu' }, 'شدت پیشنهادی: ' + PLAN.intensity)),
    h('div', { class: 'chips' }, days.map((x, i) => h('button', { class: 'chip' + (i === DAY ? ' on' : ''), onclick: () => { DAY = i; go('plan'); } }, x.day))),
    h('p', { class: 'sub' }, d.focus));
  d.exercises.forEach((e, i) => {
    const o = ov[e.name_fa], wi = num('وزنه (kg)'), ri = num('تکرار'), card = h('div', { class: 'card' });
    card.append(h('div', { class: 'row' }, h('b', null, e.name_fa), h('button', { class: 'ghostbtn', onclick: () => safe(async () => { PLAN = (await api('swap', 'POST', { day: DAY, index: i })).plan; go('plan'); }) }, 'جایگزین')),
      h('div', { class: 'mu' }, `${e.name_en} · ${e.muscles}`), h('div', null, `${fa(e.sets)} ست × ${e.reps} · استراحت ${e.rest}`),
      o && h('div', { class: 'tip' }, `آخرین: ${fa(o.last_weight)}kg × ${fa(o.last_reps)} ← پیشنهاد: ${fa(o.suggest_weight)}kg. ${o.note}`),
      h('details', null, h('summary', null, 'نحوه اجرا و ایمنی'), h('p', null, e.how_to), h('p', { class: 'mu' }, e.safety)),
      h('div', { class: 'row gap' }, wi, ri, h('button', { class: 'btn small', onclick: () => safe(async () => {
        if (!ri.value) return toast('تعداد تکرار را وارد کنید.');
        await api('workout-log', 'POST', { plan_day: d.day, exercise: e.name_fa, weight: +wi.value || 0, reps: +ri.value });
        card.classList.add('done'); toast('ثبت شد');
      }) }, 'ثبت')));
    p.append(card);
  });
  const ta = h('textarea', { class: 'in', rows: 2, placeholder: 'مثلا: این هفته فقط ۳۰ دقیقه وقت دارم' });
  p.append(h('div', { class: 'card' }, h('b', null, 'اصلاح برنامه با مربی'), ta, h('button', { class: 'btn', onclick: () => safe(async () => {
    toast('در حال اصلاح برنامه…'); const r = await api('adjust', 'POST', { request: ta.value.trim() }); PLAN = r.plan; toast(r.plan.changes || 'برنامه اصلاح شد'); go('plan');
  }) }, 'اعمال تغییر')), h('p', { class: 'note' }, 'مقادیر کالری و درشت‌مغذی‌ها تخمینی‌اند و جایگزین مشورت پزشک یا مربی نیستند.'));
}

async function vFood(p) {
  const n = await api('nutrition'), list = h('div'), q = h('input', { class: 'in', placeholder: 'جستجوی غذا، مثلا برنج' });
  const search = async () => {
    const r = await safe(() => api('foods?q=' + encodeURIComponent(q.value))); if (!r) return; list.replaceChildren();
    r.forEach(f => { const g = num('گرم', 100), m = h('select', { class: 'in' }, ['صبحانه', 'ناهار', 'شام', 'میان‌وعده'].map(x => h('option', null, x)));
      const box = h('div', { class: 'hide row gap' }, g, m, h('button', { class: 'btn small', onclick: () => safe(async () => { await api('meal', 'POST', { meal: m.value, food_id: f.id, grams: +g.value || 100 }); go('food'); }) }, 'افزودن'));
      list.append(h('div', { class: 'card tap', onclick: () => box.classList.toggle('hide') }, h('div', { class: 'row' }, h('b', null, f.name), h('span', { class: 'mu' }, `${fa(f.kcal)} کیلوکالری در ۱۰۰ گرم`)), box)); });
  };
  let t; q.oninput = () => { clearTimeout(t); t = setTimeout(search, 250); };
  p.append(h('h2', null, 'تغذیه امروز'), h('div', { class: 'card' }, bars(n.eaten, n.target)), q, list,
    h('h3', null, 'ثبت‌شده‌ها'), n.entries.length ? n.entries.map(e => h('div', { class: 'card row' }, h('div', null, h('b', null, e.name), h('div', { class: 'mu' }, `${e.meal}${e.grams ? ' · ' + fa(e.grams) + 'g' : ''} · ${fa(e.kcal)} کیلوکالری`)),
      h('button', { class: 'ghostbtn', onclick: () => safe(async () => { await api('meal/' + e.id, 'DELETE'); go('food'); }) }, 'حذف'))) : h('p', { class: 'mu' }, 'هنوز چیزی ثبت نکرده‌اید. یک غذا جستجو و اضافه کنید.'),
    h('p', { class: 'note' }, 'ارزش غذایی از جدول تقریبی سرور محاسبه می‌شود و عدد قطعی نیست.'));
  search();
}

async function vCoach(p) {
  const hist = await api('chat-history'), box = h('div', { class: 'chat' }), inp = h('input', { class: 'in', placeholder: 'از مربی بپرس…' });
  const bub = (r, t) => { const b = h('div', { class: 'b ' + (r === 'user' ? 'me' : 'ai') }, t); box.append(b); b.scrollIntoView(); return b; };
  hist.forEach(m => bub(m.role, m.text)); if (!hist.length) box.append(h('p', { class: 'mu' }, 'مثلا بپرس: امروز وقت ندارم، تمرینم را کوتاه کن.'));
  const send = () => { const m = inp.value.trim(); if (!m) return; inp.value = ''; bub('user', m); const w = bub('coach', '…');
    api('chat', 'POST', { message: m }).then(r => { w.textContent = r.reply; }).catch(e => { w.remove(); if (e.status === 402) showPaywall(e.message); else toast(e.message); }); };
  inp.onkeydown = e => e.key === 'Enter' && send();
  p.append(h('h2', null, 'مربی هوشمند'), box, h('div', { class: 'composer' }, inp, h('button', { class: 'btn small', onclick: send }, 'ارسال')));
}

async function vProg(p) {
  const [pr, rp] = await Promise.all([api('progress'), api('report')]), wi = num('وزن (kg)'), ci = num('دور کمر (cm)'), out = h('div');
  p.append(h('h2', null, 'پیشرفت'), h('div', { class: 'card' }, chart(pr.weights)),
    h('div', { class: 'card' }, h('b', null, 'ثبت وزن'), h('div', { class: 'row gap' }, wi, ci, h('button', { class: 'btn small', onclick: () => safe(async () => {
      if (!wi.value) return toast('وزن را وارد کنید.'); await api('weight', 'POST', { weight: +wi.value, waist: ci.value ? +ci.value : null }); go('prog'); }) }, 'ثبت'))),
    h('div', { class: 'card' }, h('b', null, 'گزارش هفته'), h('p', null, `تغییر وزن: ${fa(rp.weight_change)} kg · پایبندی: ${fa(rp.adherence_pct)}٪`), h('p', null, `میانگین کالری ثبت‌شده: ${fa(rp.avg_kcal_7d)} از هدف ${fa(rp.target_kcal)}`),
      h('button', { class: 'btn', onclick: () => safe(async () => { out.replaceChildren(h('p', { class: 'mu' }, 'در حال تحلیل…'));
        const r = await api('report/ai', 'POST'); out.replaceChildren(h('p', null, r.summary), ...[['موفقیت‌ها', r.wins], ['مشکلات', r.issues], ['پیشنهادها', r.suggestions]].map(([t, l]) => h('div', null, h('b', null, t), h('ul', null, l.map(x => h('li', null, x))))));
      }) }, 'تحلیل مربی (ویژه)'), out));
}

async function vAdmin(p) {
  const [s, users] = await Promise.all([api('admin/stats'), api('admin/users')]), list = h('div'), q = h('input', { class: 'in', placeholder: 'جستجوی نام، یوزرنیم یا آیدی' });
  const gid = num('آیدی عددی'), gd = num('روز', 30), ga = num('مبلغ (اختیاری)');
  const act = (id, days, amount = 0) => safe(async () => { await api('admin/grant', 'POST', { user_id: +id, days: +days, amount: +amount || 0 }); toast(days ? 'اشتراک فعال شد' : 'اشتراک لغو شد'); fill(); });
  const fill = async () => { const u = await safe(() => api('admin/users?q=' + encodeURIComponent(q.value))); if (!u) return; list.replaceChildren(...u.map(x => {
    const on = x.premium_until * 1000 > Date.now();
    return h('div', { class: 'card' }, h('div', { class: 'row' }, h('b', null, x.name || '—'), h('span', { class: 'tag' + (on ? ' on' : '') }, on ? 'ویژه' : 'رایگان')),
      h('div', { class: 'mu' }, `${x.user_id}${x.username ? ' · @' + x.username : ''}`), h('div', { class: 'row gap' }, h('button', { class: 'btn small', onclick: () => act(x.user_id, 30) }, '+۳۰ روز'), on && h('button', { class: 'ghostbtn', onclick: () => act(x.user_id, 0) }, 'لغو')));
  })); };
  let t; q.oninput = () => { clearTimeout(t); t = setTimeout(fill, 300); };
  const st = (l, v) => h('div', { class: 'card' }, h('div', { class: 'mu' }, l), h('div', { class: 'big' }, fa(v)));
  p.append(h('h2', null, 'پنل مدیریت'), h('div', { class: 'grid2' }, st('کاربران', s.users), st('جدید ۷ روز', s.new_7d), st('فعال ۷ روز', s.active_7d), st('اشتراک فعال', s.active_subscriptions),
    st('درخواست Gemini (۲۴ ساعت)', s.gemini_calls_24h), st('خطا (۲۴ ساعت)', s.gemini_failed_24h), st('توکن ۷ روز', s.tokens_7d)),
    h('div', { class: 'card' }, h('b', null, 'فعال‌سازی با آیدی'), h('div', { class: 'row gap' }, gid, gd, ga), h('button', { class: 'btn', onclick: () => gid.value && act(gid.value, gd.value || 30, ga.value) }, 'فعال‌سازی')),
    q, list, h('h3', null, 'خطاهای اخیر'), s.recent_errors.length ? s.recent_errors.map(e => h('div', { class: 'card mu' }, `${e.source}: ${e.msg}`)) : h('p', { class: 'mu' }, 'خطایی ثبت نشده.'));
  fill();
}

const VIEWS = { home: vHome, plan: vPlan, food: vFood, coach: vCoach, prog: vProg, admin: vAdmin };
async function go(tab) {
  TAB = tab; const p = $('pane'); p.replaceChildren(h('p', { class: 'mu center' }, 'در حال بارگذاری…'));
  document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.t === tab));
  const box = h('div'); try { await VIEWS[tab](box); p.replaceChildren(box); scrollTo(0, 0); } catch (e) { p.replaceChildren(h('p', { class: 'warn center' }, e.message)); }
}
function enterApp(me) {
  ME = me; PLAN = me.plan;
  ['wizard', 'loading', 'paywall', 'error', 'result', 'nav'].forEach(i => $(i).classList.add('hide'));
  document.querySelector('header').classList.add('hide'); $('app').classList.remove('hide');
  const tabs = [['home', '🏠', 'خانه'], ['plan', '🏋️', 'برنامه'], ['food', '🍽', 'تغذیه'], ['coach', '💬', 'مربی'], ['prog', '📈', 'پیشرفت']];
  if (me.is_admin) tabs.push(['admin', '⚙️', 'مدیریت']);
  $('tabs').replaceChildren(...tabs.map(([t, i, l]) => h('button', { 'data-t': t, onclick: () => go(t) }, h('span', null, i), l)));
  go(TAB);
}
window.bootApp = async () => { try { const me = await api('me'); ME = me; if (me.profile?.age && me.plan) enterApp(me); } catch (e) {} };
window.addEventListener('load', () => window.bootApp());
})();
