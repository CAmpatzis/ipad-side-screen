/* iPad Side Screen — web app. Plain JS, no build step, Safari 17+. */
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const app = $('app');
  const view = $('view');
  const VIEWS = [['now', 'Now'], ['make', 'Make'], ['home', 'Home'], ['deck', 'Deck'], ['mac', 'Mac']];
  const NS = 'http://www.w3.org/2000/svg';
  const APPS = {
    'brave browser': ['globe', 'oklch(0.64 0.2 38)'], safari: ['globe', 'oklch(0.6 0.15 240)'],
    obsidian: ['gem', 'oklch(0.5 0.18 295)'], claude: ['sparkle', 'oklch(0.68 0.13 45)'],
    spotify: ['music', 'oklch(0.66 0.18 150)'], music: ['music', 'oklch(0.62 0.2 15)'],
    discord: ['chat', 'oklch(0.56 0.18 275)'], messages: ['chat', 'oklch(0.7 0.18 145)'],
    'github desktop': ['branch', 'oklch(0.3 0.02 265)'], finder: ['folder', 'oklch(0.62 0.14 240)'],
    terminal: ['terminal', 'oklch(0.22 0.02 260)'], notes: ['note', 'oklch(0.8 0.14 90)'],
    calendar: ['calendar', 'oklch(0.62 0.2 25)'], 'davinci resolve': ['film', 'oklch(0.32 0.03 260)'],
    whatsapp: ['chat', 'oklch(0.68 0.17 150)'], 'visual studio code': ['terminal', 'oklch(0.58 0.15 245)'],
    'adobe photoshop 2026': ['brush', 'oklch(0.35 0.08 250)'], steam: ['grid', 'oklch(0.28 0.04 255)'],
  };

  let S = null;
  let current = load('view') || 'now';
  let deckPage = load('deck');
  let busy = 0;
  let lastOk = 0;
  let timer = 0;
  let idleTimer = 0;

  function load(key) { try { return localStorage.getItem('ss.' + key); } catch (e) { return null; } }
  function save(key, value) { try { localStorage.setItem('ss.' + key, value); } catch (e) { /* private mode */ } }

  // --- tiny DOM helpers ---------------------------------------------------
  function h(sel, props, ...kids) {
    const [tag, ...cls] = sel.split('.');
    const el = document.createElement(tag || 'div');
    if (cls.length) el.className = cls.join(' ');
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v == null || v === false) continue;
        if (k === 'on') for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
        else if (k === 'css') {
          for (const [p, val] of Object.entries(v)) {
            if (p.startsWith('--')) el.style.setProperty(p, String(val));
            else el.style[p] = String(val);
          }
        }
        else if (k === 'cls') el.classList.add(...String(v).split(' ').filter(Boolean));
        else if (k === 'text') el.textContent = String(v);
        else el.setAttribute(k, v === true ? '' : String(v));
      }
    }
    for (const kid of kids.flat(3)) {
      if (kid == null || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }

  function ic(name, size = 24, stroke = 2) {
    const def = window.ICONS[name] || window.ICONS.grid;
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('width', size);
    svg.setAttribute('height', size);
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    if (typeof def === 'object') {
      svg.setAttribute('fill', 'currentColor');
      svg.innerHTML = def.fill; // static icon markup from icons.js
    } else {
      svg.setAttribute('fill', 'none');
      svg.setAttribute('stroke', 'currentColor');
      svg.setAttribute('stroke-width', stroke);
      svg.setAttribute('stroke-linecap', 'round');
      svg.setAttribute('stroke-linejoin', 'round');
      svg.innerHTML = def;
    }
    return svg;
  }

  const safeColor = (c) => (/^(#[0-9a-f]{3,8}|(rgb|hsl|oklch)a?\([\d\s.,%/]+\))$/i.test(c || '') ? c : 'rgb(255 255 255 / 0.75)');
  const colorDot = (c) => h('i.dot.c', { css: { '--c': safeColor(c) } });
  const dot = (state) => h('i.dot' + (state ? '.' + state : ''));
  const hue = (s) => [...String(s)].reduce((a, ch) => (a * 31 + ch.charCodeAt(0)) % 360, 7);

  function ring(value, size, inner, content, color) {
    return h('span.ring', { css: { '--v': Math.max(0, Math.min(100, value || 0)), '--c': color || 'var(--ok)', width: size + 'px', height: size + 'px' } },
      h('span', { css: { width: inner + 'px', height: inner + 'px' } }, content));
  }

  const pad = (n) => String(n).padStart(2, '0');
  const hm = (d) => pad(d.getHours()) + ':' + pad(d.getMinutes());
  function relDay(d) {
    const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
    if (days === 0) return 'Today';
    if (days === 1) return 'Tomorrow';
    return d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
  }
  function ago(seconds) {
    const s = Date.now() / 1000 - seconds;
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + 'm';
    if (s < 86400) return Math.round(s / 3600) + 'h';
    if (s < 86400 * 14) return Math.round(s / 86400) + 'd';
    return Math.round(s / 604800) + 'w';
  }
  const gb = (bytes) => (bytes / 1e9).toFixed(bytes > 1e11 ? 0 : 1) + ' GB';

  function toast(text) {
    const t = h('div.toast', { role: 'status', text });
    document.body.append(t);
    setTimeout(() => t.remove(), 2500);
  }

  // --- server -------------------------------------------------------------
  async function api(path, body) {
    const opts = body
      ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Side-Screen': '1' }, body: JSON.stringify(body) }
      : { credentials: 'same-origin', cache: 'no-store' };
    const res = await fetch(path, opts);
    if (res.status === 401) { showPair(); throw new Error('not paired'); }
    return res.json().catch(() => ({}));
  }

  function act(body, el) {
    if (el) { el.classList.remove('pulse'); void el.offsetWidth; el.classList.add('pulse'); }
    return api('/api/action', body)
      .then((r) => { if (r && r.error) toast(r.error); else if (r && r.ok === false) toast('That didn’t work on the Mac'); setTimeout(refresh, 500); return r; })
      .catch(() => toast('Mac not reachable'));
  }

  async function refresh() {
    try {
      S = await api('/api/state');
      lastOk = Date.now();
      if (!busy) render();
    } catch (e) {
      renderStatus();
    }
  }

  function schedule() {
    clearTimeout(timer);
    const idle = document.body.classList.contains('idle');
    timer = setTimeout(async () => { await refresh(); schedule(); }, document.hidden ? 15000 : idle ? 10000 : 4000);
  }

  // --- pairing ------------------------------------------------------------
  function showPair() {
    $('pair').hidden = false;
    app.hidden = true;
    setTimeout(() => $('code').focus(), 50);
  }

  $('pair').addEventListener('submit', async (e) => {
    e.preventDefault();
    const code = $('code').value.replace(/\D/g, '');
    const res = await fetch('/api/pair', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Side-Screen': '1' },
      body: JSON.stringify({ code }),
    }).catch(() => null);
    if (res && res.ok) { location.reload(); return; }
    $('pair-error').textContent = res && res.status === 429 ? 'Too many tries. Wait 15 minutes.' : 'Wrong or expired code.';
  });

  // --- controls -------------------------------------------------------------
  function slider(kind, value, orient) {
    const v0 = value == null ? 0 : value;
    const el = h('div.slider.' + orient, {
      role: 'slider', tabindex: 0, 'aria-label': kind === 'volume' ? 'Volume' : 'Brightness',
      'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': v0, css: { '--v': v0 },
    }, h('i.fill'), ic(kind === 'volume' ? 'volume' : 'sun', orient === 'v' ? 32 : 24, 2.2), orient === 'v' ? h('span.val', { text: value == null ? '–' : value }) : null);
    let last = 0;
    let pending = null;
    let rect = null;
    const send = () => {
      if (pending == null) return;
      const v = pending;
      pending = null;
      if (S && S.system) S.system[kind] = v;
      api('/api/action', { type: kind, value: v }).catch(() => {});
    };
    const set = (v) => {
      v = Math.max(0, Math.min(100, Math.round(v)));
      el.style.setProperty('--v', v);
      el.setAttribute('aria-valuenow', v);
      const label = el.querySelector('.val');
      if (label) label.textContent = v;
      pending = v;
      if (Date.now() - last > 120) { last = Date.now(); send(); }
    };
    const fromPointer = (e) => set(100 * (orient === 'h' ? (e.clientX - rect.left) / rect.width : 1 - (e.clientY - rect.top) / rect.height));
    el.addEventListener('pointerdown', (e) => { busy++; rect = el.getBoundingClientRect(); el.setPointerCapture(e.pointerId); fromPointer(e); });
    el.addEventListener('pointermove', (e) => { if (el.hasPointerCapture(e.pointerId)) fromPointer(e); });
    const end = (e) => { if (!rect) return; rect = null; send(); busy = Math.max(0, busy - 1); try { el.releasePointerCapture(e.pointerId); } catch (x) { /* already released */ } };
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
    el.addEventListener('keydown', (e) => {
      const step = { ArrowUp: 5, ArrowRight: 5, ArrowDown: -5, ArrowLeft: -5 }[e.key];
      if (step) { e.preventDefault(); set(Number(el.getAttribute('aria-valuenow')) + step); send(); }
    });
    return el;
  }

  function hold(icon, label, command, danger) {
    const b = h('button.round.ic.hold' + (danger ? '.danger' : ''), { 'aria-label': label, title: label }, h('span.ic', null, ic(icon, 26, 2.2)));
    let start = 0;
    let raf = 0;
    const drain = () => {
      let p = parseFloat(b.style.getPropertyValue('--p')) || 0;
      const step = () => { p = Math.max(0, p - 6); b.style.setProperty('--p', p); if (p > 0) requestAnimationFrame(step); };
      step();
    };
    const stop = (fired) => {
      if (!start) return;
      start = 0;
      cancelAnimationFrame(raf);
      busy = Math.max(0, busy - 1);
      if (!fired) drain();
    };
    const tick = () => {
      const p = Math.min(100, (Date.now() - start) / 15);
      b.style.setProperty('--p', p);
      if (p >= 100) { stop(true); act({ type: 'power', command }, b); setTimeout(drain, 600); } else raf = requestAnimationFrame(tick);
    };
    b.addEventListener('pointerdown', (e) => { busy++; start = Date.now(); b.setPointerCapture(e.pointerId); raf = requestAnimationFrame(tick); });
    b.addEventListener('pointerup', () => stop(false));
    b.addEventListener('pointercancel', () => stop(false));
    return b;
  }

  const round = (icon, label, body, extraCls) =>
    h('button.t.ic.round' + (extraCls || ''), { 'aria-label': label, title: label, on: { click: (e) => act(body, e.currentTarget) } }, ic(icon, 26));

  function appIcon(name, size) {
    const [glyph, color] = APPS[name.toLowerCase()] || ['grid', 'oklch(0.4 0.05 265)'];
    const box = h('span.sq', { css: { background: color, width: size + 'px', height: size + 'px' } }, ic(glyph, Math.round(size * 0.52), 2));
    const img = h('img', { src: '/icon/' + encodeURIComponent(name), alt: '', width: size, height: size });
    img.addEventListener('load', () => { box.replaceChildren(img); box.style.background = 'none'; box.style.boxShadow = 'none'; });
    return box;
  }

  // --- shared panels ------------------------------------------------------------
  function projectOpen(p, el) {
    if (p.id && !String(p.id).startsWith('extra-')) act({ type: 'project', id: p.id }, el);
  }

  function projectRight(p, big) {
    if (p.progress) return ring(p.progress, big ? 44 : 40, big ? 36 : 32, h('span.cap', { text: Math.round(p.progress) }), 'var(--accent, oklch(0.8 0.09 260))');
    if (p.badge) return h('span.pill', { text: p.badge });
    if (p.open_count) return h('span.badge', { text: p.open_count });
    return null;
  }

  function upNext() {
    const ev = (S.agenda || [])[0];
    if (ev) {
      const d = new Date(ev.start);
      return h('section.g.nextup', null,
        h('div.t.day', null, h('span', { text: d.toLocaleDateString('en-GB', { weekday: 'short' }).toUpperCase() }), h('b', { text: d.getDate() })),
        h('div.txt', null, h('div.h.ell', { text: ev.title }), h('div.f', { text: (ev.all_day ? 'All day' : hm(d)) + ' · ' + relDay(d) })));
    }
    const r = (S.reminders || [])[0];
    if (r) return h('section.g.nextup', null, h('span.ic', { css: { width: '48px', height: '48px' } }, ic('check', 24)), h('div.txt', null, h('div.h.ell', { text: r.title }), h('div.f', { text: r.list })));
    return h('section.g.nextup', null, h('span.ic', { css: { width: '48px', height: '48px' } }, ic('calendar', 24)), h('div.f', { text: 'Nothing coming up' }));
  }

  function feedPanel(f, full) {
    const st = f.status;
    return h('section.g.col.grow.feed', null,
      h('div.head', null, h('span.h', { text: f.title }),
        st ? h('span.row.st-' + st.state, null, st.state === 'ok' ? ic('check', 18, 2.6) : dot(st.state), h('span.cap', { text: st.label })) : null),
      h('div.feedmain', null,
        f.metric ? ring(100 * f.metric.value / f.metric.max, 92, 76, h('span', null, h('b', { text: f.metric.value + (f.metric.unit || '') }), h('small', { text: f.metric.label })), 'oklch(0.78 0.13 45)') : null,
        h('div.col.grow', { css: { gap: '9px' } }, f.items.slice(0, full ? 10 : 4).map((i) => h('div.row', null, dot(i.state), h('span.ell', { text: i.label }), i.value ? h('span.f', { text: i.value }) : null)))),
      f.people.length ? h('div.people', null, f.people.slice(0, 6).map((p) => h('span.person.' + p.state, null, h('i', { css: { '--hue': hue(p.name) }, text: p.name[0] }), p.name))) : null,
      f.stale ? h('div.f', { text: 'Not updated for a while' }) : null);
  }

  function remindersPanel() {
    const list = S.reminders || [];
    return h('section.g.col.grow', null, h('div.head', null, h('span.h', { text: 'Reminders' })),
      list.length ? list.slice(0, 6).map((r) => h('div.row', null, dot(r.due && new Date(r.due) < new Date() ? 'alert' : null), h('span.ell', { text: r.title }), r.due ? h('span.f', { text: relDay(new Date(r.due)) }) : null))
        : h('div.empty', { text: 'All clear' }));
  }

  function mediaPanel(big) {
    const m = S.media;
    const on = m && m.state !== 'stopped';
    const playing = m && m.state === 'playing';
    const art = h('div.art', { css: big ? { width: '100%', flex: '1', minHeight: '0' } : { width: '118px', height: '118px' } },
      on && m.artwork ? h('img', { src: m.artwork, alt: '' }) : ic('music', big ? 64 : 40, 1.6));
    const progress = on && m.duration ? (100 * m.position) / m.duration : 0;
    const controls = h('div.ctl', null,
      h('button.round', { 'aria-label': 'Previous', on: { click: (e) => act({ type: 'media', command: 'previous' }, e.currentTarget) } }, ic('prev', 28)),
      h('button.round.play', { 'aria-label': playing ? 'Pause' : 'Play', on: { click: (e) => { if (S.media) S.media.state = playing ? 'paused' : 'playing'; render(); act({ type: 'media', command: 'playpause' }, e.currentTarget); } } }, ic(playing ? 'pause' : 'play', 26)),
      h('button.round', { 'aria-label': 'Next', on: { click: (e) => act({ type: 'media', command: 'next' }, e.currentTarget) } }, ic('next', 28)));
    const text = h('div.txt', null, h('div.h.ell', { text: on ? m.title : 'Nothing playing' }), h('div.f.ell', { text: on ? m.artist : 'Spotify' }));
    if (big) return h('section.g.col.grow.media', null, art, h('div.row', null, text, playing ? h('span.row.live', null, dot('ok'), h('span.cap', { text: 'Spotify' })) : null), h('div.bar', null, h('i', { css: { '--v': progress } })), controls);
    return h('section.g.media.small', null, art, h('div.col.grow', { css: { justifyContent: 'space-between' } }, text, h('div.bar', null, h('i', { css: { '--v': progress } })), controls));
  }

  function deviceTile(d, tall) {
    const ready = d.ready !== false;
    const tile = h('button.t.dev' + (tall ? '.tall' : '') + (d.on ? '.lit' : '') + (ready ? '' : '.unready'), {
      'aria-label': d.name + (d.on == null ? '' : d.on ? ', on' : ', off'), 'aria-pressed': d.on == null ? null : String(!!d.on),
      on: { click: (e) => {
        if (!ready) { toast('Make the shortcut “' + d.needs + '”'); return; }
        const want = !d.on; d.on = want; render(); act({ type: 'device', id: d.id, on: want }, e.currentTarget);
      } },
    }, h('span.ic', { css: { width: (tall ? 46 : 44) + 'px', height: (tall ? 46 : 44) + 'px' } }, ic(d.icon || 'bulb', 26)),
    h('span.txt', null, h('span.nm.ell', { text: d.name }), d.on && d.level ? h('span.bar', { css: { marginTop: '7px', '--v': d.level } }, h('i')) : null));
    return tile;
  }

  function batteryPanel(limit) {
    const list = (S.batteries || []).slice(0, limit);
    if (!list.length) return h('section.g.grow', null, h('div.empty', { text: 'No batteries found' }));
    return h('section.g.grow.batt', null, list.map((b) => {
      const color = b.level < 20 ? 'var(--alert)' : b.level < 40 ? 'var(--wait)' : 'var(--ok)';
      const glyph = { phone: 'phone', tablet: 'tablet', earbuds: 'earbuds', trackpad: 'trackpad', keyboard: 'keyboard', mouse: 'mouse' }[b.kind] || 'device';
      return h('span.row', { 'aria-label': b.name + ' ' + b.level + '%' }, ring(b.level, 54, 44, ic(glyph, 22), color), h('b', { text: b.level }));
    }));
  }

  function hint(title, text) {
    return h('section.g.col.grow', null, h('span.h', { text: title }), h('div.f', { text }));
  }

  // --- views ------------------------------------------------------------------
  const R = {};

  R.now = () => {
    const projects = (S.projects || []).slice(0, 6);
    const feed = (S.feeds || [])[0];
    const all = [].concat(...S.home.rooms.map((r) => r.devices));
    const devices = all.filter((d) => d.favorite).concat(all.filter((d) => !d.favorite)).slice(0, 4);
    return [
      h('section.g.col', { css: { gap: '8px' } },
        h('div.head', null, h('span.h', { text: 'Projects' }), S.vault ? h('span.f', { text: S.vault.notes + ' notes' }) : null),
        projects.length ? projects.map((p) => h('button.t.proj', { on: { click: (e) => projectOpen(p, e.currentTarget) } },
          colorDot(p.color), h('span.txt', null, h('span.h.ell', { text: p.name }), h('span.f.ell', { text: p.subtitle || (p.open_count ? p.open_count + ' open' : '') })), projectRight(p)))
          : h('div.empty', { text: 'Set vault.path in config.json' })),
      h('div.col', null, upNext(), feed ? feedPanel(feed) : remindersPanel(), mediaPanel(false)),
      h('div.col', null,
        h('section.g.col', { css: { gap: '10px' } },
          slider('volume', S.system.volume, 'h'), slider('brightness', S.system.brightness, 'h'),
          h('div.row', { css: { justifyContent: 'space-between', padding: '0 4px' } },
            round('lock', 'Lock', { type: 'power', command: 'lock' }),
            round('moon', 'Sleep', { type: 'power', command: 'sleep' }),
            round('display', 'Display off', { type: 'power', command: 'display_off' }),
            round(S.system.muted ? 'mute' : 'volume', S.system.muted ? 'Unmute' : 'Mute', { type: 'mute' }, S.system.muted ? '.lit' : ''))),
        devices.length ? h('section.g.devs', null, devices.map((d) => deviceTile(d))) : null,
        batteryPanel(4)),
    ];
  };

  R.make = () => {
    const projects = (S.projects || []).slice(0, 6);
    const cards = projects.map((p, i) => h('button.g.card', { on: { click: (e) => projectOpen(p, e.currentTarget) } },
      h('div.row', null, colorDot(p.color), h('span.h.ell', { css: { flex: '1' }, text: p.name }), projectRight(p, true)),
      p.subtitle ? h('div.f.ell', { text: p.subtitle }) : null,
      (p.open || []).slice(0, i < 3 ? 7 : 3).map((t) => h('div.todo', { text: t })),
      p.notes ? h('div.f', { css: { marginTop: 'auto' }, text: p.notes + ' notes' }) : null));
    while (cards.length < 6) cards.push(h('div.g.card', { css: { opacity: '0.4' } }));
    const repos = S.repos || [];
    return [
      h('section.cards', null, cards),
      h('div.col', null,
        h('section.g.col', { css: { gap: '11px' } },
          h('div.head', { css: { justifyContent: 'flex-start' } }, ic('branch', 22), h('span.h', { text: 'Repos' })),
          repos.length ? repos.slice(0, 5).map((r) => h('div.row', { css: { padding: '0 4px' } },
            dot(Date.now() / 1000 - r.last_commit < 7 * 86400 ? 'ok' : null), h('span.ell', { css: { fontWeight: '600' }, text: r.name }),
            r.changes ? h('span.badge', { css: { marginLeft: 'auto', height: '24px', minWidth: '24px', fontSize: '13px' }, text: r.changes }) : h('span.f', { text: ago(r.last_commit) })))
            : h('div.empty', { text: 'Add repo folders to config.json' })),
        (S.feeds || []).length ? S.feeds.slice(0, 2).map((f) => feedPanel(f, true)) : remindersPanel()),
    ];
  };

  R.home = () => {
    const home = S.home;
    const scenes = home.scenes.map((s) => h('button.g.scene' + (s.active ? '.on' : '') + (s.ready === false ? '.unready' : ''), {
      'aria-pressed': String(!!s.active),
      on: { click: (e) => {
        if (s.ready === false) { toast('Make the shortcut “Side ' + s.name + '”'); return; }
        home.scenes.forEach((x) => { x.active = x.id === s.id; }); render(); act({ type: 'scene', id: s.id }, e.currentTarget);
      } },
    }, h('span.ic', { css: { width: '48px', height: '48px' } }, ic(s.icon, 26)), h('span.ell', { text: s.name })));
    const rooms = home.rooms.length
      ? h('section.g.rooms', null, home.rooms.map((room) => h('div.room', null, h('span', { text: room.name }), h('div.devs', null, room.devices.map((d) => deviceTile(d, true))))))
      : hint('Add your HomeKit', 'Make a shortcut for each scene and light, then list them in config.json. See docs/homekit.md.');
    const w = S.weather;
    return [
      scenes.length ? h('section.scenes', null, scenes) : h('div'),
      h('div', { css: { display: 'grid', gridTemplateColumns: 'minmax(0, 2fr) minmax(0, 1fr)', gap: 'var(--gap)', minHeight: '0' } },
        rooms,
        h('div.col', null,
          w ? h('section.g.col.weather', null,
            h('div.row', { css: { gap: '12px' } }, ic(w.icon, 54, 1.6), h('div', null, h('div', { cls: 'temp', text: w.temp + '°' }), h('div.f', { text: w.high + '° / ' + w.low + '°' }))),
            h('div.hours', null, (w.hours || []).slice(0, 4).map((x) => h('div.t', null, h('span.f', { text: x.hour }), ic(x.icon, 22), h('b', { text: x.temp + '°' })))))
            : hint('Weather', 'Set weather.latitude and longitude in config.json.'),
          h('section.g.col.grow', null, h('div.head', null, h('span.h', { text: 'Coming up' })),
            (S.agenda || []).length ? S.agenda.slice(0, 4).map((ev) => { const d = new Date(ev.start); return h('div.row', null, dot(null), h('span.ell', { text: ev.title }), h('span.f', { text: relDay(d) + (ev.all_day ? '' : ' ' + hm(d)) })); })
              : h('div.empty', { text: 'Nothing planned' })))),
    ];
  };

  R.deck = () => {
    const pages = S.deck || [];
    const page = pages.find((p) => p.id === deckPage) || pages[0];
    const keys = page ? page.keys.map((k) => h('button.g.key' + (k.accent === 'on' ? '.on' : k.accent === 'green' ? '.green' : ''), {
      'aria-label': k.label || k.icon, on: { click: (e) => act({ type: 'key', id: k.id }, e.currentTarget) },
    }, ic(k.icon, 44, 1.7), h('span', { text: k.label }), k.led ? h('i.dot.led.' + k.led) : null)) : [];
    while (keys.length < 18) keys.push(h('div.key.ghost'));
    const m = S.media;
    const on = m && m.state !== 'stopped';
    return [
      h('section.keys', null, keys.slice(0, 18)),
      h('section.g.mediabar', null,
        h('div.art', { css: { width: '56px', height: '56px', borderRadius: '18px' } }, on && m.artwork ? h('img', { src: m.artwork, alt: '' }) : ic('music', 26)),
        h('div', { css: { width: '220px' } }, h('div.h.ell', { text: on ? m.title : 'Nothing playing' }), h('div.f.ell', { text: on ? m.artist : 'Spotify' })),
        h('div.bar', { css: { flex: '1' } }, h('i', { css: { '--v': on && m.duration ? (100 * m.position) / m.duration : 0 } })),
        ic('volume', 24), h('div.bar', { css: { width: '120px' } }, h('i', { css: { '--v': S.system.volume || 0 } }))),
    ];
  };

  R.mac = () => {
    const sys = S.system;
    const out = S.outputs;
    const outputs = out && out.devices.length
      ? h('section.g.outs', null, out.devices.slice(0, 3).map((name) => {
        const glyph = /airpods|beats|headphone/i.test(name) ? 'earbuds' : /speaker|homepod|living/i.test(name) && !/mac/i.test(name) ? 'speaker' : 'macmini';
        const sel = name === out.current;
        return h('button.t.out' + (sel ? '.sel' : ''), { 'aria-pressed': String(sel), on: { click: (e) => { out.current = name; render(); act({ type: 'output', name }, e.currentTarget); } } },
          h('span.ic', { cls: sel ? 'on' : '', css: { width: '52px', height: '52px' } }, ic(glyph, 28)), h('span.cap.ell', { text: name }));
      }))
      : null;
    const memPct = sys.mem_total ? (100 * sys.mem_used) / sys.mem_total : 0;
    const diskPct = sys.disk_total ? 100 - (100 * sys.disk_free) / sys.disk_total : 0;
    const apps = (S.apps || []).filter((a) => a !== 'Finder').slice(0, 9);
    return [
      h('section.g.vsliders', null, slider('volume', sys.volume, 'v'), slider('brightness', sys.brightness, 'v')),
      h('div.col', null,
        outputs,
        mediaPanel(true),
        h('section.g.row.power', null,
          round('lock', 'Lock', { type: 'power', command: 'lock' }),
          round('moon', 'Sleep', { type: 'power', command: 'sleep' }),
          round('display', 'Display off', { type: 'power', command: 'display_off' }),
          S.power.restart ? hold('restart', 'Hold to restart', 'restart') : null,
          S.power.shutdown ? hold('power', 'Hold to shut down', 'shutdown', true) : null)),
      h('div.col', null,
        h('section.g.rings', null,
          h('span.stat', null, ring(sys.cpu, 76, 64, ic('cpu', 26)), h('b', { text: (sys.cpu == null ? '–' : sys.cpu) + '%' })),
          h('span.stat', null, ring(memPct, 76, 64, ic('memory', 26), 'oklch(0.78 0.13 250)'), h('b', { text: sys.mem_used ? gb(sys.mem_used) : '–' })),
          h('span.stat', null, ring(diskPct, 76, 64, ic('disk', 26), 'var(--wait)'), h('b', { text: sys.disk_free ? gb(sys.disk_free) : '–' }))),
        h('section.g.apps.grow', null, apps.length ? apps.map((name) => h('span.app', null,
          h('button.quit', { 'aria-label': 'Quit ' + name, on: { click: (e) => act({ type: 'app', command: 'quit', name }, e.currentTarget.parentNode) } }, ic('x', 14, 2.6)),
          h('button', { 'aria-label': 'Open ' + name, on: { click: (e) => act({ type: 'app', name }, e.currentTarget) } }, appIcon(name, 58)),
          h('span.ell', { css: { maxWidth: '90px' }, text: name })))
          : h('div.empty', { text: 'No open apps' }))),
    ];
  };

  // --- chrome --------------------------------------------------------------------
  function renderTabs() {
    $('tabs').replaceChildren(...VIEWS.map(([id, label]) => h('button', {
      'aria-current': id === current ? 'page' : null,
      on: { click: () => { current = id; save('view', id); render(); } },
    }, label)));
  }

  function renderStatus() {
    const st = $('status');
    if (current === 'deck' && S && S.deck && S.deck.length > 1) {
      st.className = 'g status pages';
      st.replaceChildren(...S.deck.map((p, i) => h('button', {
        'aria-label': p.name, title: p.name,
        'aria-current': (deckPage ? p.id === deckPage : i === 0) ? 'page' : null,
        on: { click: () => { deckPage = p.id; save('deck', p.id); render(); } },
      }, ic(p.icon, 20))));
      return;
    }
    st.className = 'g status';
    const online = Date.now() - lastOk < 15000;
    const w = S && S.weather;
    st.replaceChildren(
      w ? ic(w.icon, 26) : null, w ? h('b', { text: w.temp + '°' }) : null, w ? h('span.sep') : null,
      h('span.row', { 'aria-label': online ? 'Mac online' : 'Mac offline', css: { gap: '7px' } }, ic('macmini', 22), dot(online ? 'ok' : 'alert')));
  }

  function renderDock() {
    const old = document.querySelector('.dock');
    if (old) old.remove();
    const items = current === 'now' && S ? S.dock || [] : [];
    app.classList.toggle('has-dock', items.length > 0);
    if (!items.length) return;
    app.append(h('footer.g.dock', null, items.map((a) => h('button' + (a.running ? '.run' : ''), {
      'aria-label': a.name, title: a.name, on: { click: (e) => act({ type: 'app', name: a.name }, e.currentTarget) },
    }, appIcon(a.name, 52)))));
  }

  function render() {
    if (!S) return;
    renderTabs();
    renderStatus();
    renderDock();
    const fn = R[current] || R.now;
    view.className = 'v-' + current;
    view.replaceChildren(...fn());
  }

  // --- clock, fit, idle ------------------------------------------------------------
  function tick() {
    const d = new Date();
    $('time').textContent = hm(d);
    $('date').textContent = d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
  }

  function fit() {
    const s = Math.min(window.innerWidth / 1024, window.innerHeight / 680);
    app.style.transform = 'scale(' + s + ')';
    app.style.width = window.innerWidth / s + 'px';
    app.style.height = window.innerHeight / s + 'px';
  }

  function wake() {
    document.body.classList.remove('idle');
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => document.body.classList.add('idle'), 120000);
  }

  // Tap the clock to pause or resume the moving wallpaper (saves power on older iPads).
  if (load('still') === '1') document.body.classList.add('still');
  document.querySelector('.clock').addEventListener('click', () => {
    const still = document.body.classList.toggle('still');
    save('still', still ? '1' : '0');
    toast(still ? 'Wallpaper paused' : 'Wallpaper moving');
  });

  window.addEventListener('resize', fit);
  window.addEventListener('pointerdown', wake, { passive: true });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });

  fit();
  tick();
  wake();
  setInterval(tick, 10000);
  api('/api/me').then((me) => {
    if (!me.paired) { showPair(); return; }
    refresh().then(schedule);
  }).catch(() => toast('Mac not reachable'));
})();
