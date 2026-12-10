// axeos-cockpit — page du cockpit (module natif, sans build).
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

const TOKEN = document.querySelector('meta[name="cockpit-token"]').content;
const REFRESH_MS = 5000;
const THEMES = ['auto', 'light', 'dark'];
const THEME_LABELS = { auto: 'auto', light: 'clair', dark: 'sombre' };
const THEME_KEY = 'axeos-cockpit:theme';

const $ = (id) => document.getElementById(id);
const nf2 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const nf0 = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });

const state = {
  data: null,
  editingId: null,
  lastTest: null, // { host, ok }
  firstLoad: true,
};

// ---------- utilitaires ----------
function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

function announce(msg) {
  const live = $('live');
  live.textContent = '';
  setTimeout(() => { live.textContent = msg; }, 30);
}

async function api(path, { method = 'GET', body } = {}) {
  const opts = { method, headers: { 'X-Cockpit-Token': TOKEN }, cache: 'no-store' };
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Erreur HTTP ${res.status}`);
  return data;
}

function fmtHashrate(ghs) {
  if (ghs === null || ghs === undefined) return '—';
  return ghs >= 1000 ? `${nf2.format(ghs / 1000)} TH/s` : `${nf0.format(ghs)} GH/s`;
}

function fmtUptime(s) {
  if (!Number.isFinite(s)) return '—';
  const d = Math.floor(s / 86400);
  const hh = Math.floor((s % 86400) / 3600);
  const mm = Math.floor((s % 3600) / 60);
  return d > 0 ? `${d} j ${hh} h` : `${hh} h ${String(mm).padStart(2, '0')}`;
}

function fmtAgo(ts, now) {
  if (!ts) return 'jamais';
  const s = Math.max(0, Math.round(now - ts));
  if (s < 60) return `il y a ${s} s`;
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
  return `il y a ${Math.round(s / 3600)} h`;
}

function stratumLabel(p) {
  if (!p || !p.url) return null;
  return p.port ? `${p.url}:${p.port}` : p.url;
}

// ---------- thème ----------
function readTheme() {
  try {
    const t = localStorage.getItem(THEME_KEY);
    return THEMES.includes(t) ? t : 'auto';
  } catch {
    return 'auto';
  }
}

function applyTheme(t) {
  if (t === 'auto') document.documentElement.removeAttribute('data-theme');
  else document.documentElement.setAttribute('data-theme', t);
  $('theme-toggle').textContent = `Thème : ${THEME_LABELS[t]}`;
  $('theme-toggle').setAttribute('aria-label', `Thème : ${THEME_LABELS[t]}. Changer de thème`);
}

$('theme-toggle').addEventListener('click', () => {
  const next = THEMES[(THEMES.indexOf(readTheme()) + 1) % THEMES.length];
  try { localStorage.setItem(THEME_KEY, next); } catch { /* stockage indisponible */ }
  applyTheme(next);
});

// ---------- onglets ----------
const tabs = () => [...document.querySelectorAll('[role="tab"]')];

function selectTab(id, focus = false) {
  for (const t of tabs()) {
    const on = t.id === id;
    t.setAttribute('aria-selected', String(on));
    t.tabIndex = on ? 0 : -1;
    $(t.getAttribute('aria-controls')).hidden = !on;
    if (on && focus) t.focus();
  }
}

$('tablist').addEventListener('click', (e) => {
  const t = e.target.closest('[role="tab"]');
  if (t) selectTab(t.id);
});
$('tablist').addEventListener('keydown', (e) => {
  const list = tabs();
  const i = list.indexOf(document.activeElement);
  if (i < 0) return;
  let j = null;
  if (e.key === 'ArrowRight') j = (i + 1) % list.length;
  else if (e.key === 'ArrowLeft') j = (i - 1 + list.length) % list.length;
  else if (e.key === 'Home') j = 0;
  else if (e.key === 'End') j = list.length - 1;
  if (j !== null) {
    e.preventDefault();
    selectTab(list[j].id, true);
  }
});
$('goto-setup').addEventListener('click', () => selectTab('tab-setup', true));
$('skip-link').addEventListener('click', (e) => {
  e.preventDefault();
  $('contenu').focus();
});

// ---------- vue d'ensemble ----------
function statusPill(st) {
  if (!st) return h('span', { class: 'pill pill-wait' }, 'En attente');
  return st.online ? h('span', { class: 'pill pill-ok' }, 'En ligne') : h('span', { class: 'pill pill-off' }, 'Hors ligne');
}

function poolLine(label, p, extra) {
  const lab = stratumLabel(p);
  return h('div', {},
    h('dt', {}, label),
    h('dd', {}, lab ? [lab, extra, h('span', { class: 'user' }, p.user || '—')] : h('span', { class: 'muted' }, 'non configuré')));
}

function renderCard(m, now) {
  const st = m.status;
  const info = st && st.info;
  const model = info ? [info.model, info.asic_model].filter(Boolean).join(' · ') : '';
  const fallbackLine = !info
    ? null
    : info.fallback === null
      ? h('div', {}, h('dt', {}, 'Secours'), h('dd', { class: 'muted' }, 'firmware sans pool de secours'))
      : poolLine('Secours', info.fallback, info.using_fallback ? h('span', { class: 'pill pill-warn' }, 'utilisé') : null);
  return h('article', { class: 'panel card', 'aria-labelledby': `card-${m.id}` },
    h('div', { class: 'card-head' },
      h('div', {},
        h('h3', { id: `card-${m.id}` }, m.name),
        h('p', { class: 'muted' }, [m.host, model].filter(Boolean).join(' — '))),
      statusPill(st)),
    info ? h('dl', { class: 'metrics' },
      h('div', { class: 'metric' }, h('dt', {}, 'Hashrate'), h('dd', {}, fmtHashrate(info.hashrate_ghs))),
      h('div', { class: 'metric' }, h('dt', {}, 'Shares OK / rej.'),
        h('dd', {}, `${info.shares_accepted ?? '—'} / ${info.shares_rejected ?? '—'}`)),
      h('div', { class: 'metric' }, h('dt', {}, 'Allumé depuis'), h('dd', {}, fmtUptime(info.uptime_s)))) : null,
    info ? h('dl', { class: 'pool-lines' },
      poolLine('Principal', info.primary, info.using_fallback === false ? h('span', { class: 'pill pill-ok' }, 'utilisé') : null),
      fallbackLine) : null,
    st && !st.online ? h('p', { class: 'error' }, `${st.error} — dernière réponse : ${fmtAgo(st.last_ok_at, now)}.`) : null);
}

function renderOverview() {
  const { miners, now } = state.data;
  $('overview-empty').classList.toggle('hidden', miners.length > 0);
  $('cards').replaceChildren(...miners.map((m) => renderCard(m, now)));
}

// ---------- paramétrage ----------
const form = $('miner-form');
const field = (n) => form.elements.namedItem(n);

function formError(msg) {
  $('miner-form-error').textContent = msg || '';
  $('miner-form-error').classList.toggle('hidden', !msg);
}

function resetForm() {
  state.editingId = null;
  state.lastTest = null;
  form.reset();
  $('miner-form-title').textContent = 'Ajouter un mineur';
  $('test-result').classList.add('hidden');
  formError('');
}

function editMiner(m) {
  resetForm();
  state.editingId = m.id;
  field('name').value = m.name;
  field('host').value = m.host;
  field('worker').value = m.worker;
  $('miner-form-title').textContent = `Modifier « ${m.name} »`;
  field('name').focus();
}

function showTestResult(ok, payload) {
  const box = $('test-result');
  box.classList.remove('hidden');
  if (!ok) {
    box.replaceChildren(h('p', { class: 'ko' }, `Échec : ${payload}`));
    return;
  }
  const i = payload.info;
  const rows = [
    ['Modèle', [i.model, i.asic_model, i.board && `carte ${i.board}`].filter(Boolean).join(' · ') || '—'],
    ['Firmware', i.version || '—'],
    ['Hashrate', fmtHashrate(i.hashrate_ghs)],
    ['Pool actuel', stratumLabel(i.primary) || '—'],
    ['Compte', i.primary.user || '—'],
    ['Secours', i.fallback ? stratumLabel(i.fallback) || 'non configuré' : 'firmware sans pool de secours'],
  ];
  box.replaceChildren(
    h('p', { class: 'ok' }, `Mineur trouvé${i.hostname ? ` : ${i.hostname}` : ''}`),
    ...rows.map(([k, v]) => h('p', {}, h('span', { class: 'muted' }, `${k} : `), v)));
}

async function testMiner() {
  formError('');
  const host = field('host').value.trim();
  const btn = $('btn-test');
  btn.disabled = true;
  btn.textContent = 'Test…';
  try {
    const r = await api('/api/miners/test', { method: 'POST', body: { host } });
    state.lastTest = { host: r.host, ok: true };
    if (!field('name').value.trim() && r.info.hostname) field('name').value = r.info.hostname;
    showTestResult(true, r);
    announce('Mineur trouvé.');
  } catch (err) {
    state.lastTest = { host, ok: false };
    showTestResult(false, err.message);
    announce(`Échec du test : ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = 'Tester';
  }
}

async function saveMiner(e) {
  e.preventDefault();
  formError('');
  const body = {
    name: field('name').value.trim(),
    host: field('host').value.trim(),
    worker: field('worker').value.trim(),
  };
  const tested = state.lastTest && state.lastTest.ok
    && state.lastTest.host === body.host.toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, '');
  const unchangedHost = state.editingId && state.data.miners.find((m) => m.id === state.editingId)?.host === body.host;
  if (!tested && !unchangedHost
    && !window.confirm('Ce mineur n\'a pas répondu au test (ou n\'a pas été testé).\nL\'enregistrer quand même ?')) {
    return;
  }
  try {
    if (state.editingId) await api(`/api/miners/${state.editingId}`, { method: 'PUT', body });
    else await api('/api/miners', { method: 'POST', body });
    announce(state.editingId ? `Mineur « ${body.name} » modifié.` : `Mineur « ${body.name} » ajouté.`);
    resetForm();
    await refresh();
  } catch (err) {
    formError(err.message);
  }
}

async function deleteMiner(m) {
  if (!window.confirm(`Retirer « ${m.name} » du cockpit ?\nLe mineur lui-même n'est pas modifié.`)) return;
  try {
    await api(`/api/miners/${m.id}`, { method: 'DELETE' });
    if (state.editingId === m.id) resetForm();
    announce(`Mineur « ${m.name} » retiré.`);
    await refresh();
  } catch (err) {
    formError(err.message);
  }
}

async function moveMiner(idx, delta) {
  const ids = state.data.miners.map((m) => m.id);
  const j = idx + delta;
  if (j < 0 || j >= ids.length) return;
  [ids[idx], ids[j]] = [ids[j], ids[idx]];
  try {
    await api('/api/miners/order', { method: 'POST', body: { ids } });
    await refresh();
    document.querySelector(`[data-move="${ids[j]}:${delta}"]`)?.focus();
  } catch (err) {
    formError(err.message);
  }
}

let lastListKey = null;

function renderMinerList() {
  const { miners } = state.data;
  // Ne reconstruit la liste que si elle change : le focus clavier n'est pas perdu toutes les 5 s.
  const key = JSON.stringify(miners.map(({ id, name, host, worker }) => [id, name, host, worker]));
  if (key === lastListKey) return;
  lastListKey = key;
  const list = $('miner-list');
  if (!miners.length) {
    list.replaceChildren(h('li', { class: 'muted' }, 'Aucun mineur. Remplissez le formulaire puis « Tester ».'));
    return;
  }
  list.replaceChildren(...miners.map((m, i) => h('li', {},
    h('div', { class: 'who' }, h('strong', {}, m.name), h('span', {}, `${m.host} · worker ${m.worker}`)),
    h('div', { class: 'row-actions' },
      h('button', { class: 'btn btn-small', type: 'button', onclick: () => editMiner(m), 'aria-label': `Modifier ${m.name}` }, 'Modifier'),
      h('button', { class: 'btn btn-small', type: 'button', disabled: i === 0, 'data-move': `${m.id}:-1`,
        onclick: () => moveMiner(i, -1), 'aria-label': `Monter ${m.name}` }, '↑'),
      h('button', { class: 'btn btn-small', type: 'button', disabled: i === miners.length - 1, 'data-move': `${m.id}:1`,
        onclick: () => moveMiner(i, 1), 'aria-label': `Descendre ${m.name}` }, '↓'),
      h('button', { class: 'btn btn-small btn-danger', type: 'button', onclick: () => deleteMiner(m),
        'aria-label': `Retirer ${m.name}` }, 'Retirer')))));
}

form.addEventListener('submit', saveMiner);
$('btn-test').addEventListener('click', testMiner);
$('btn-cancel').addEventListener('click', resetForm);

// ---------- arrêt du serveur ----------
let refreshTimer = null;

async function stopCockpit() {
  if (!window.confirm('Arrêter le cockpit ?\nVos mineurs continuent de miner ; seul le cockpit s\'arrête.')) return;
  try {
    await api('/api/shutdown', { method: 'POST', body: {} });
  } catch (err) {
    $('global-error').textContent = `Arrêt impossible : ${err.message}`;
    $('global-error').classList.remove('hidden');
    return;
  }
  clearInterval(refreshTimer);
  for (const id of ['panel-overview', 'panel-setup', 'global-error']) $(id).hidden = true;
  document.querySelector('.tabs').hidden = true;
  $('btn-stop').classList.add('hidden');
  const c = $('conn');
  c.className = 'pill pill-wait';
  c.textContent = 'Cockpit arrêté';
  $('stopped').classList.remove('hidden');
  $('stopped-title').focus();
}

$('btn-stop').addEventListener('click', stopCockpit);

// ---------- rafraîchissement ----------
function setConn(ok, msg) {
  const c = $('conn');
  c.className = `pill ${ok ? 'pill-ok' : 'pill-off'}`;
  c.textContent = ok ? 'Cockpit connecté' : 'Cockpit injoignable';
  $('global-error').textContent = msg || '';
  $('global-error').classList.toggle('hidden', !msg);
}

async function refresh() {
  try {
    state.data = await api('/api/state');
    setConn(true);
  } catch (err) {
    setConn(false, `Le serveur du cockpit ne répond pas (${err.message}). Est-il toujours lancé ?`);
    return;
  }
  $('app-version').textContent = `v${state.data.version}`;
  $('btn-stop').classList.toggle('hidden', !state.data.can_shutdown);
  renderOverview();
  renderMinerList();
  if (state.firstLoad) {
    state.firstLoad = false;
    if (!state.data.miners.length) selectTab('tab-setup');
  }
}

applyTheme(readTheme());
refresh();
refreshTimer = setInterval(refresh, REFRESH_MS);
