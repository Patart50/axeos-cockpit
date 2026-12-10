// axeos-cockpit — page du cockpit (module natif, sans build).
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

import { lineChart } from './charts.js';

const TOKEN = document.querySelector('meta[name="cockpit-token"]').content;
const REFRESH_MS = 5000;
const THEMES = ['auto', 'light', 'dark'];
const THEME_LABELS = { auto: 'auto', light: 'clair', dark: 'sombre' };
const THEME_KEY = 'axeos-cockpit:theme';
const MODE_LABELS = { solo: 'Solo', partage: 'Partagé' };
const MODE_HELP = {
  solo: 'Solo : si un de vos mineurs trouve un bloc, la récompense entière va à votre adresse ; sinon, rien. '
    + 'Pour un petit mineur, l\'attente moyenne d\'un bloc se compte en années, voire en siècles.',
  partage: 'Partagé : le pool répartit ses gains entre les mineurs, au prorata du travail fourni. '
    + 'Gains petits mais réguliers ; vérifiez le seuil de paiement et les frais du pool.',
};

const $ = (id) => document.getElementById(id);
const nf2 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const nf0 = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const PERIOD_LABELS = { '1h': '1 heure', '24h': '24 heures', '7d': '7 jours', '30d': '30 jours', '1y': '1 an' };

const state = {
  data: null,
  tab: 'tab-overview',
  editingId: null,      // mineur en cours de modification (Paramétrage)
  editingPoolId: null,  // pool en cours de modification
  lastTest: null,
  firstLoad: true,
  period: '24h',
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

// replaceChildren transforme null en texte « null » : on filtre d'abord.
function fill(el, ...kids) {
  el.replaceChildren(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
}

function announce(msg) {
  const live = $('live');
  live.textContent = '';
  setTimeout(() => { live.textContent = msg; }, 30);
}

function showError(id, msg) {
  $(id).textContent = msg || '';
  $(id).classList.toggle('hidden', !msg);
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

function fmtDiff(d) {
  if (!Number.isFinite(d) || d <= 0) return '—';
  for (const [v, u] of [[1e15, 'P'], [1e12, 'T'], [1e9, 'G'], [1e6, 'M'], [1e3, 'k']]) if (d >= v) return `${nf2.format(d / v)} ${u}`;
  return nf0.format(d);
}

function fmtMinutes(sec) {
  return sec < 3600 ? `${Math.round(sec / 60)} min` : `${nf1.format(sec / 3600)} h`;
}

// ---------- historique ----------
const historyCache = new Map();

async function getHistory(query, maxAge = 55000) {
  const c = historyCache.get(query);
  if (c && Date.now() - c.at < maxAge) return c.data;
  const data = await api(`/api/history?${query}`);
  historyCache.set(query, { at: Date.now(), data });
  return data;
}

function poolMarkers(points) {
  const out = [];
  for (let i = 1; i < points.length; i += 1) {
    if (points[i].pool !== points[i - 1].pool) {
      const p = poolById(points[i].pool);
      out.push({ t: points[i].t, label: `Pool : ${p ? p.name : 'inconnu'}` });
    }
  }
  return out;
}

function stratumLabel(p) {
  if (!p || !p.url) return null;
  return p.port ? `${p.url}:${p.port}` : p.url;
}

const pools = () => (state.data ? state.data.pools : []);
const poolById = (id) => pools().find((p) => p.id === id) || null;
const minerById = (id) => (state.data ? state.data.miners.find((m) => m.id === id) : null) || null;
const stratumUser = (pool, worker) => (pool.add_worker ? `${pool.account}.${worker}` : pool.account);

function modeBadge(mode) {
  return h('span', { class: `badge badge-${mode}` }, MODE_LABELS[mode] || mode);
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
// Vue d'ensemble, un onglet par mineur, Pools, Paramétrage. Les onglets des mineurs
// partagent le panneau #panel-miner, rempli selon le mineur choisi.
let tabsKey = null;

function tabDefs() {
  const miners = state.data ? state.data.miners : [];
  return [
    { id: 'tab-overview', label: 'Vue d\'ensemble', panel: 'panel-overview' },
    ...miners.map((m) => ({ id: `tab-m-${m.id}`, label: m.name, panel: 'panel-miner', miner: m.id })),
    { id: 'tab-pools', label: 'Pools', panel: 'panel-pools' },
    { id: 'tab-setup', label: 'Paramétrage', panel: 'panel-setup' },
  ];
}

function buildTabs() {
  const defs = tabDefs();
  const key = JSON.stringify(defs.map((d) => [d.id, d.label]));
  if (key === tabsKey) return;
  const hadFocus = document.activeElement && document.activeElement.getAttribute('role') === 'tab';
  tabsKey = key;
  if (!defs.some((d) => d.id === state.tab)) state.tab = 'tab-overview';
  fill($('tablist'), ...defs.map((d) => h('button', {
    role: 'tab', id: d.id, type: 'button', 'aria-controls': d.panel, 'data-miner': d.miner || null,
  }, d.label)));
  selectTab(state.tab, hadFocus);
}

function selectTab(id, focus = false) {
  state.tab = id;
  const defs = tabDefs();
  const current = defs.find((d) => d.id === id) || defs[0];
  for (const t of document.querySelectorAll('[role="tab"]')) {
    const on = t.id === current.id;
    t.setAttribute('aria-selected', String(on));
    t.tabIndex = on ? 0 : -1;
    if (on && focus) t.focus();
  }
  for (const p of ['panel-overview', 'panel-miner', 'panel-pools', 'panel-setup']) $(p).hidden = p !== current.panel;
  if (current.miner) {
    $('panel-miner').setAttribute('aria-labelledby', current.id);
    renderMinerPanel(true);
  }
}

$('tablist').addEventListener('click', (e) => {
  const t = e.target.closest('[role="tab"]');
  if (t) selectTab(t.id);
});
$('tablist').addEventListener('keydown', (e) => {
  const list = [...document.querySelectorAll('[role="tab"]')];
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

// ---------- affichage d'un pool en cours ----------
function statusPill(st) {
  if (!st) return h('span', { class: 'pill pill-wait' }, 'En attente');
  return st.online ? h('span', { class: 'pill pill-ok' }, 'En ligne') : h('span', { class: 'pill pill-off' }, 'Hors ligne');
}

function poolLine(label, cur, poolId, extra) {
  const lab = stratumLabel(cur);
  if (!lab) return h('div', {}, h('dt', {}, label), h('dd', { class: 'muted' }, 'non configuré'));
  const pool = poolById(poolId);
  return h('div', {},
    h('dt', {}, label),
    h('dd', {},
      pool ? [h('strong', {}, pool.name), ' ', modeBadge(pool.mode), ' ', h('span', { class: 'badge' }, pool.coin)] : lab,
      extra,
      h('span', { class: 'user' }, pool ? `${lab} · ${cur.user || '—'}` : (cur.user || '—'))));
}

function currentLines(m) {
  const info = m.status && m.status.info;
  if (!info) return [];
  const det = m.detected || {};
  const used = (yes) => (yes ? h('span', { class: 'pill pill-ok' }, 'utilisé') : null);
  return [
    poolLine('Principal', info.primary, det.primary, used(info.using_fallback === false)),
    info.fallback === null
      ? h('div', {}, h('dt', {}, 'Secours'), h('dd', { class: 'muted' }, 'firmware sans pool de secours'))
      : poolLine('Secours', info.fallback, det.fallback, info.using_fallback ? h('span', { class: 'pill pill-warn' }, 'utilisé') : null),
  ];
}

// ---------- vue d'ensemble ----------
function renderCard(m, now) {
  const st = m.status;
  const info = st && st.info;
  const model = info ? [info.model, info.asic_model].filter(Boolean).join(' · ') : '';
  return h('article', { class: 'panel card', 'aria-labelledby': `card-${m.id}` },
    h('div', { class: 'card-head' },
      h('div', {},
        h('h3', { id: `card-${m.id}` }, h('button', { class: 'linklike', type: 'button', onclick: () => selectTab(`tab-m-${m.id}`, true) }, m.name)),
        h('p', { class: 'muted' }, [m.host, model].filter(Boolean).join(' — '))),
      statusPill(st)),
    info ? h('dl', { class: 'metrics' },
      h('div', { class: 'metric' }, h('dt', {}, 'Hashrate'), h('dd', {}, fmtHashrate(info.hashrate_ghs))),
      h('div', { class: 'metric' }, h('dt', {}, 'Shares OK / rej.'),
        h('dd', {}, `${info.shares_accepted ?? '—'} / ${info.shares_rejected ?? '—'}`)),
      h('div', { class: 'metric' }, h('dt', {}, 'Allumé depuis'), h('dd', {}, fmtUptime(info.uptime_s)))) : null,
    info ? h('dl', { class: 'pool-lines' }, currentLines(m)) : null,
    switchLine(m.switch),
    st && !st.online ? h('p', { class: 'error' }, `${st.error} — dernière réponse : ${fmtAgo(st.last_ok_at, now)}.`) : null);
}

function switchLine(sw) {
  if (!sw) return null;
  if (sw.state === 'restarting') return h('p', { class: 'switch restarting' }, `Bascule vers « ${sw.primary_name} » : redémarrage du mineur…`);
  if (sw.state === 'confirmed') return h('p', { class: 'switch ok' }, `Bascule confirmée : le mineur est sur « ${sw.primary_name} ».`);
  return h('p', { class: 'switch ko' }, `Bascule vers « ${sw.primary_name} » non confirmée après 2 minutes : vérifiez dans l'interface AxeOS du mineur.`);
}

// Vue d'ensemble regroupée par pool réellement utilisé, avec cumul (SPEC § 15, axeos D-028).
const groupCharts = new Map();   // clé du groupe -> { node, at }

function groupsOf(miners) {
  const map = new Map();
  for (const p of pools()) map.set(p.id, { key: p.id, pool: p, miners: [] });
  map.set('inconnu', { key: 'inconnu', pool: null, miners: [] });
  for (const m of miners) map.get(m.pool_used && map.has(m.pool_used) ? m.pool_used : 'inconnu').miners.push(m);
  return [...map.values()].filter((g) => g.miners.length);
}

function groupTotals(g) {
  const t = { online: 0, ghs: 0, watts: 0, acc: 0, rej: 0, best: 0 };
  for (const m of g.miners) {
    const st = m.status;
    if (!st || !st.online || !st.info) continue;
    const i = st.info;
    t.online += 1;
    t.ghs += i.hashrate_ghs || 0;
    t.watts += i.power_w || 0;
    t.acc += i.shares_accepted || 0;
    t.rej += i.shares_rejected || 0;
    t.best = Math.max(t.best, i.best_session_diff || 0);
  }
  return t;
}

function groupChart(g) {
  let entry = groupCharts.get(g.key);
  if (!entry) {
    entry = { node: h('div', { class: 'group-chart' }), at: 0 };
    groupCharts.set(g.key, entry);
  }
  if (Date.now() - entry.at > 60000) {
    entry.at = Date.now();
    getHistory(`pool=${g.key}&period=24h`).then((hist) => {
      const pts = hist.points;
      fill(entry.node, lineChart({
        title: 'Hashrate cumulé sur 24 h', unit: 'TH/s', times: pts.map((p) => p.t), range: [hist.start, hist.end],
        series: [{ label: 'Hashrate', values: pts.map((p) => (p.hashrate === null ? null : p.hashrate / 1000)) }],
        fmt: (v) => nf2.format(v), zero: true, gap: hist.bucket * 3, width: 1100, height: 170,
      }));
    }).catch(() => { entry.at = 0; });
  }
  return entry.node;
}

function renderGroup(g, now) {
  const t = groupTotals(g);
  const th = t.ghs / 1000;
  const id = `group-${g.key}`;
  return h('section', { class: 'group', 'aria-labelledby': id },
    h('div', { class: 'panel group-head' },
      h('div', { class: 'group-title' },
        h('h2', { id }, g.pool ? g.pool.name : 'Pool inconnu'),
        g.pool ? [' ', modeBadge(g.pool.mode), ' ', h('span', { class: 'badge' }, g.pool.coin)] : null,
        h('p', { class: 'muted' }, g.pool ? `${g.pool.host}:${g.pool.port}` : 'Mineurs dont le pool n\'est pas dans la liste (onglet Pools).')),
      h('dl', { class: 'metrics group-metrics' },
        h('div', { class: 'metric' }, h('dt', {}, 'Mineurs en ligne'), h('dd', {}, `${t.online} / ${g.miners.length}`)),
        h('div', { class: 'metric' }, h('dt', {}, 'Hashrate total'), h('dd', {}, fmtHashrate(t.ghs))),
        h('div', { class: 'metric' }, h('dt', {}, 'Puissance'), h('dd', {}, t.watts ? `${nf1.format(t.watts)} W` : '—')),
        h('div', { class: 'metric' }, h('dt', {}, 'Efficacité'), h('dd', {}, t.watts && th ? `${nf1.format(t.watts / th)} J/TH` : '—')),
        h('div', { class: 'metric' }, h('dt', {}, 'Shares OK / rej.'), h('dd', {}, `${nf0.format(t.acc)} / ${nf0.format(t.rej)}`)),
        h('div', { class: 'metric' }, h('dt', {}, 'Meilleure share'), h('dd', {}, fmtDiff(t.best)))),
      groupChart(g)),
    h('div', { class: 'cards' }, g.miners.map((m) => renderCard(m, now))));
}

function renderOverview() {
  const { miners, now } = state.data;
  $('overview-empty').classList.toggle('hidden', miners.length > 0);
  fill($('cards'), groupsOf(miners).map((g) => renderGroup(g, now)));
}

// ---------- onglet d'un mineur ----------
let minerFormKey = null;

function currentMinerId() {
  const t = document.getElementById(state.tab);
  return t ? t.dataset.miner : null;
}

function renderMinerPanel(force = false) {
  const m = minerById(currentMinerId());
  if (!m) return;
  const info = m.status && m.status.info;
  const model = info ? [info.model, info.asic_model, info.version && `firmware ${info.version}`].filter(Boolean).join(' · ') : '';
  fill($('miner-head'), 
    h('div', {}, h('h2', {}, m.name), h('p', { class: 'muted' }, [m.host, `worker ${m.worker}`, model].filter(Boolean).join(' — '))),
    h('div', { class: 'head-right' }, statusPill(m.status), info ? h('span', { class: 'muted' }, fmtHashrate(info.hashrate_ghs)) : null));
  fill($('miner-current'), ...(info ? currentLines(m) : [h('p', { class: 'muted' }, 'En attente de la première lecture du mineur…')]));
  renderImport(m);
  renderSwitchStatus(m);

  // Le formulaire n'est reconstruit que si le mineur ou la liste des pools change :
  // les choix en cours et le focus ne sautent pas toutes les 5 s.
  const key = JSON.stringify([m.id, m.worker, info ? info.fallback === null : 'x', pools().map((p) => [p.id, p.name, p.coin, p.mode])]);
  if (force || key !== minerFormKey) {
    minerFormKey = key;
    buildApplyForm(m);
  }
  renderMinerCharts(force);
}

let chartsKey = null;
let chartsAt = 0;

async function renderMinerCharts(force = false) {
  const m = minerById(currentMinerId());
  if (!m) return;
  const query = `miner=${m.id}&period=${state.period}`;
  if (!force && query === chartsKey && Date.now() - chartsAt < 60000) return;
  chartsKey = query;
  chartsAt = Date.now();
  for (const b of document.querySelectorAll('#period-buttons [data-period]')) {
    b.setAttribute('aria-pressed', String(b.dataset.period === state.period));
  }
  let hist;
  try {
    hist = await getHistory(query, force ? 0 : 55000);
  } catch (err) {
    $('charts-note').textContent = `Historique indisponible : ${err.message}`;
    return;
  }
  if (currentMinerId() !== m.id || chartsKey !== query) return;
  const pts = hist.points;
  const times = pts.map((p) => p.t);
  const common = { times, range: [hist.start, hist.end], markers: poolMarkers(pts), gap: hist.bucket * 3 };
  const col = (k, div = 1) => pts.map((p) => (p[k] === null || p[k] === undefined ? null : p[k] / div));
  const best = Math.max(0, ...pts.map((p) => p.best || 0));
  $('charts-note').textContent = pts.length
    ? `${PERIOD_LABELS[state.period]} · un point = ${fmtMinutes(hist.bucket)} · meilleure share de la période : ${fmtDiff(best)}.`
    : `Aucune donnée sur ${PERIOD_LABELS[state.period]} : le cockpit enregistre un point par minute tant qu'il tourne.`;
  fill($('charts'),
    lineChart({ ...common, title: 'Hashrate', unit: 'TH/s', series: [{ label: 'Hashrate', values: col('hashrate', 1000) }], fmt: (v) => nf2.format(v), zero: true }),
    lineChart({ ...common, title: 'Températures', unit: '°C', series: [{ label: 'Puce', values: col('temp') }, { label: 'Régulateur (VR)', values: col('vr_temp') }], fmt: (v) => nf1.format(v) }),
    lineChart({ ...common, title: 'Puissance', unit: 'W', series: [{ label: 'Puissance', values: col('power') }], fmt: (v) => nf1.format(v), zero: true }),
    lineChart({ ...common, title: 'Efficacité', unit: 'J/TH', series: [{ label: 'Efficacité', values: col('efficiency') }], fmt: (v) => nf1.format(v) }),
    lineChart({ ...common, title: 'Shares par intervalle', unit: 'shares', series: [{ label: 'Acceptées', values: col('acc') }, { label: 'Rejetées', values: col('rej') }], fmt: (v) => nf0.format(v), zero: true }));
}

$('period-buttons').addEventListener('click', (e) => {
  const b = e.target.closest('[data-period]');
  if (!b) return;
  state.period = b.dataset.period;
  renderMinerCharts(true);
});

function buildApplyForm(m) {
  const info = m.status && m.status.info;
  const list = pools();
  const option = (p) => h('option', { value: p.id }, `${p.name} — ${p.coin} · ${MODE_LABELS[p.mode]}`);
  showError('apply-error', '');
  $('apply-nopool').classList.toggle('hidden', list.length > 0);
  fill($('apply-nopool'), ...(list.length ? [] : [
    'Aucun pool enregistré. ',
    h('button', { class: 'linklike', type: 'button', onclick: () => selectTab('tab-pools', true) }, 'Ajouter un pool'),
    ' d\'abord (ou importez le pool actuel du mineur à gauche).']));
  const primary = $('apply-primary');
  fill(primary, ...list.map(option));
  const det = m.detected || {};
  if (det.primary) primary.value = det.primary;
  primary.disabled = !list.length;

  const fb = $('apply-fallback');
  const noFallback = info && info.fallback === null;
  fill(fb, h('option', { value: '' }, noFallback ? 'Non pris en charge par ce firmware' : 'Ne pas changer'), ...(noFallback ? [] : list.map(option)));
  fb.disabled = noFallback || !list.length;
  fb.value = '';
  $('btn-apply').disabled = !list.length;
  updatePreview();
}

function updatePreview() {
  const m = minerById(currentMinerId());
  const p = poolById($('apply-primary').value);
  const f = poolById($('apply-fallback').value);
  if (!m || !p) {
    fill($('apply-preview'), );
    return;
  }
  const line = (label, pool) => h('p', {}, h('span', { class: 'muted' }, `${label} : `),
    h('code', {}, `stratum+tcp://${pool.host}:${pool.port}`), ' · utilisateur ', h('code', {}, stratumUser(pool, m.worker)));
  fill($('apply-preview'), 
    h('p', { class: 'preview-title' }, 'Le mineur recevra :'),
    line('Principal', p),
    f ? line('Secours', f) : null,
    h('p', { class: 'mode-help' }, MODE_HELP[p.mode]));
}

$('apply-primary').addEventListener('change', updatePreview);
$('apply-fallback').addEventListener('change', updatePreview);

function renderImport(m) {
  const box = $('miner-import');
  const info = m.status && m.status.info;
  const det = m.detected || {};
  const missing = [];
  if (info && info.primary && info.primary.url && !det.primary) missing.push(['principal', info.primary]);
  if (info && info.fallback && info.fallback.url && !det.fallback) missing.push(['de secours', info.fallback]);
  box.classList.toggle('hidden', !missing.length);
  fill(box, ...missing.map(([label, cur]) => h('p', {},
    `Le pool ${label} actuel (${stratumLabel(cur)}) n'est pas dans votre liste. `,
    h('button', { class: 'btn btn-small', type: 'button', onclick: () => importPool(m, cur) }, 'L\'ajouter aux pools'))));
}

function importPool(m, cur) {
  // Le mot de passe n'est jamais relu sur un mineur (axeos D-014) : « x » par défaut.
  const user = cur.user || '';
  const dot = user.lastIndexOf('.');
  const hasWorker = dot > 0;
  resetPoolForm();
  pf('name').value = cur.url;
  pf('host').value = cur.url;
  pf('port').value = cur.port || '';
  pf('account').value = hasWorker ? user.slice(0, dot) : user;
  pf('add_worker').checked = hasWorker;
  pf('password').value = 'x';
  updateModeFields();
  $('pool-form-title').textContent = 'Ajouter le pool actuel du mineur';
  showWarning(`Repris de « ${m.name} ». Complétez l'asset et le type, vérifiez le compte. `
    + 'Le mot de passe n\'est pas lisible sur le mineur : « x » par défaut, à corriger si votre pool en demande un autre.');
  selectTab('tab-pools');
  pf('coin').focus();
}

function renderSwitchStatus(m) {
  const box = $('switch-status');
  const sw = m.switch;
  box.classList.toggle('hidden', !sw);
  box.className = `switch-status${sw ? ` ${sw.state}` : ' hidden'}`;
  if (!sw) return fill(box, );
  fill(box, switchLine(sw), sw.state === 'restarting' && sw.restart_error
    ? h('p', { class: 'muted' }, `Redémarrage : ${sw.restart_error} (souvent normal, le mineur coupe la connexion en redémarrant).`) : null);
}

$('apply-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  showError('apply-error', '');
  const m = minerById(currentMinerId());
  const p = poolById($('apply-primary').value);
  const f = poolById($('apply-fallback').value);
  if (!m || !p) return;
  const lines = [`Envoyer à « ${m.name} » :`, `• principal : ${p.name} (${p.host}:${p.port}, ${stratumUser(p, m.worker)})`];
  if (f) lines.push(`• secours : ${f.name} (${f.host}:${f.port}, ${stratumUser(f, m.worker)})`);
  lines.push('', 'Le mineur va redémarrer : environ 30 s sans miner.');
  if (!window.confirm(lines.join('\n'))) return;
  $('btn-apply').disabled = true;
  try {
    await api(`/api/miners/${m.id}/apply`, { method: 'POST', body: { primary: p.id, fallback: f ? f.id : null } });
    announce(`Configuration envoyée à ${m.name}, redémarrage en cours.`);
    await refresh();
  } catch (err) {
    showError('apply-error', err.message);
  } finally {
    $('btn-apply').disabled = !pools().length;
  }
});

// ---------- pools ----------
const poolForm = $('pool-form');
const pf = (n) => poolForm.elements.namedItem(n);
const poolMode = () => (poolForm.querySelector('input[name="mode"]:checked') || {}).value || 'solo';

function showWarning(msg) {
  $('pool-form-warning').textContent = msg || '';
  $('pool-form-warning').classList.toggle('hidden', !msg);
}

function updateModeFields() {
  const solo = poolMode() === 'solo';
  $('mode-help').textContent = MODE_HELP[poolMode()];
  $('account-label').textContent = solo ? 'Adresse de paiement' : 'Compte sur le pool';
  $('hint-account').textContent = solo
    ? 'Votre adresse sur la chaîne minée (vérifiée pour Bitcoin). Une erreur ici ferait perdre un bloc trouvé.'
    : 'Identifiant de votre compte chez le pool, ou votre adresse selon le pool.';
}

function resetPoolForm() {
  state.editingPoolId = null;
  poolForm.reset();
  pf('password').value = 'x';
  $('pool-form-title').textContent = 'Ajouter un pool';
  showError('pool-form-error', '');
  showWarning('');
  updateModeFields();
}

function editPool(p) {
  resetPoolForm();
  state.editingPoolId = p.id;
  pf('name').value = p.name;
  poolForm.querySelector(`input[name="mode"][value="${p.mode}"]`).checked = true;
  pf('coin').value = p.coin;
  pf('host').value = p.host;
  pf('port').value = p.port;
  pf('account').value = p.account;
  pf('add_worker').checked = p.add_worker;
  pf('password').value = p.password;
  updateModeFields();
  $('pool-form-title').textContent = `Modifier « ${p.name} »`;
  pf('name').focus();
}

async function deletePool(p) {
  if (!window.confirm(`Supprimer le pool « ${p.name} » de la liste ?\nLes mineurs ne sont pas modifiés.`)) return;
  try {
    await api(`/api/pools/${p.id}`, { method: 'DELETE' });
    if (state.editingPoolId === p.id) resetPoolForm();
    announce(`Pool « ${p.name} » supprimé.`);
    await refresh();
  } catch (err) {
    showError('pool-form-error', err.message);
  }
}

poolForm.addEventListener('change', (e) => {
  if (e.target.name === 'mode') updateModeFields();
});
poolForm.querySelector('input[name="host"]').addEventListener('blur', () => {
  // « stratum+tcp://hôte:port » collé : le port passe dans son champ.
  const m = /^(?:[a-z0-9+.-]+:\/\/)?([^/:\s]+):(\d{1,5})/i.exec(pf('host').value.trim());
  if (m) {
    pf('host').value = m[1];
    if (!pf('port').value) pf('port').value = m[2];
  }
});
$('btn-pool-cancel').addEventListener('click', resetPoolForm);

poolForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  showError('pool-form-error', '');
  showWarning('');
  const body = {
    name: pf('name').value.trim(),
    mode: poolMode(),
    coin: pf('coin').value.trim(),
    host: pf('host').value.trim(),
    port: parseInt(pf('port').value, 10) || null,
    account: pf('account').value.trim(),
    add_worker: pf('add_worker').checked,
    password: pf('password').value.trim() || 'x',
  };
  try {
    const r = state.editingPoolId
      ? await api(`/api/pools/${state.editingPoolId}`, { method: 'PUT', body })
      : await api('/api/pools', { method: 'POST', body });
    announce(state.editingPoolId ? `Pool « ${r.pool.name} » modifié.` : `Pool « ${r.pool.name} » ajouté.`);
    resetPoolForm();
    if (r.warnings && r.warnings.length) showWarning(r.warnings.join(' '));
    await refresh();
  } catch (err) {
    showError('pool-form-error', err.message);
  }
});

let poolListKey = null;

function renderPoolList() {
  const list = pools();
  const usage = {};
  for (const m of state.data.miners) {
    for (const [k, label] of [['primary', 'principal'], ['fallback', 'secours']]) {
      const id = m.detected && m.detected[k];
      if (id) (usage[id] = usage[id] || []).push(`${m.name} (${label})`);
    }
  }
  const key = JSON.stringify([list, usage]);
  if (key === poolListKey) return;
  poolListKey = key;
  if (!list.length) {
    fill($('pool-list'), h('li', { class: 'muted' }, 'Aucun pool. Remplissez le formulaire, ou importez le pool actuel depuis l\'onglet d\'un mineur.'));
    return;
  }
  fill($('pool-list'), ...list.map((p) => h('li', {},
    h('div', { class: 'who' },
      h('strong', {}, p.name, ' ', modeBadge(p.mode), ' ', h('span', { class: 'badge' }, p.coin)),
      h('span', {}, `${p.host}:${p.port} · ${p.account}${p.add_worker ? '.‹worker›' : ''}`),
      h('span', {}, usage[p.id] ? `Utilisé par : ${usage[p.id].join(', ')}` : 'Utilisé par aucun mineur')),
    h('div', { class: 'row-actions' },
      h('button', { class: 'btn btn-small', type: 'button', onclick: () => editPool(p), 'aria-label': `Modifier ${p.name}` }, 'Modifier'),
      h('button', { class: 'btn btn-small btn-danger', type: 'button', onclick: () => deletePool(p), 'aria-label': `Supprimer ${p.name}` }, 'Supprimer')))));
}

// ---------- paramétrage des mineurs ----------
const form = $('miner-form');
const field = (n) => form.elements.namedItem(n);

function resetForm() {
  state.editingId = null;
  state.lastTest = null;
  form.reset();
  $('miner-form-title').textContent = 'Ajouter un mineur';
  $('test-result').classList.add('hidden');
  showError('miner-form-error', '');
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
    fill(box, h('p', { class: 'ko' }, `Échec : ${payload}`));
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
  fill(box, 
    h('p', { class: 'ok' }, `Mineur trouvé${i.hostname ? ` : ${i.hostname}` : ''}`),
    ...rows.map(([k, v]) => h('p', {}, h('span', { class: 'muted' }, `${k} : `), v)));
}

async function testMiner() {
  showError('miner-form-error', '');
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
  showError('miner-form-error', '');
  const body = { name: field('name').value.trim(), host: field('host').value.trim(), worker: field('worker').value.trim() };
  const tested = state.lastTest && state.lastTest.ok
    && state.lastTest.host === body.host.toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, '');
  const unchangedHost = state.editingId && minerById(state.editingId)?.host === body.host;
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
    showError('miner-form-error', err.message);
  }
}

async function deleteMiner(m) {
  if (!window.confirm(`Retirer « ${m.name} » du cockpit ?\nLe mineur lui-même n'est pas modifié.`)) return;
  const purge = window.confirm(`Effacer aussi l'historique de « ${m.name} » ?\n(OK : effacer ; Annuler : le garder jusqu'à la purge d'un an.)`);
  try {
    await api(`/api/miners/${m.id}${purge ? '?history=1' : ''}`, { method: 'DELETE' });
    if (state.editingId === m.id) resetForm();
    announce(`Mineur « ${m.name} » retiré.`);
    await refresh();
  } catch (err) {
    showError('miner-form-error', err.message);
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
    showError('miner-form-error', err.message);
  }
}

let lastListKey = null;

function renderMinerList() {
  const { miners } = state.data;
  const key = JSON.stringify(miners.map(({ id, name, host, worker }) => [id, name, host, worker]));
  if (key === lastListKey) return;
  lastListKey = key;
  const list = $('miner-list');
  if (!miners.length) {
    fill(list, h('li', { class: 'muted' }, 'Aucun mineur. Remplissez le formulaire puis « Tester ».'));
    return;
  }
  fill(list, ...miners.map((m, i) => h('li', {},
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
    showError('global-error', `Arrêt impossible : ${err.message}`);
    return;
  }
  clearInterval(refreshTimer);
  for (const id of ['panel-overview', 'panel-miner', 'panel-pools', 'panel-setup', 'global-error']) $(id).hidden = true;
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
  showError('global-error', msg);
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
  if (state.firstLoad && !state.data.miners.length) state.tab = 'tab-setup';
  state.firstLoad = false;
  buildTabs();
  renderOverview();
  renderPoolList();
  renderMinerList();
  if (currentMinerId()) renderMinerPanel();
}

applyTheme(readTheme());
resetPoolForm();
refresh();
refreshTimer = setInterval(refresh, REFRESH_MS);
