// axeos-cockpit — page du cockpit (module natif, sans build).
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

import { lineChart } from './charts.js';
import { gauge, ring, bar, fan, num } from './live.js';
import {
  $, h, fill, nf0, nf1, nf2, api, announce, fmtHashrate, fmtAgo, fmtDiff,
} from './util.js';
import { DetailPage, installContextMenu, textColor } from './detail.js';
import { renderSupport } from './apropos.js';

const REFRESH_MS = 5000;
const THEMES = ['dark', 'light'];
const THEME_LABELS = { light: 'clair', dark: 'cockpit' };
const THEME_KEY = 'axeos-cockpit:theme';
const MODE_LABELS = { solo: 'Solo', partage: 'Partagé' };
const MODE_HELP = {
  solo: 'Solo : si un de vos mineurs trouve un bloc, la récompense entière va à votre adresse ; sinon, rien. '
    + 'Pour un petit mineur, l\'attente moyenne d\'un bloc se compte en années, voire en siècles.',
  partage: 'Partagé : le pool répartit ses gains entre les mineurs, au prorata du travail fourni. '
    + 'Gains petits mais réguliers ; vérifiez le seuil de paiement et les frais du pool.',
};

const PERIOD_LABELS = { '1h': '1 heure', '24h': '24 heures', '7d': '7 jours', '30d': '30 jours', '1y': '1 an' };

const state = {
  data: null,
  tab: 'tab-overview',
  editingId: null,      // mineur en cours de modification (Paramétrage)
  editingPoolId: null,  // pool en cours de modification
  lastTest: null,
  firstLoad: true,
  period: '24h',
  cumulPeriod: '24h',
  cumulKey: 'all',
  globalPeriod: '24h',
  settingsDirty: false,
};

// ---------- utilitaires ----------
function showError(id, msg) {
  $(id).textContent = msg || '';
  $(id).classList.toggle('hidden', !msg);
}

function fmtUptime(s) {
  if (!Number.isFinite(s)) return '—';
  const d = Math.floor(s / 86400);
  const hh = Math.floor((s % 86400) / 3600);
  const mm = Math.floor((s % 3600) / 60);
  return d > 0 ? `${d} j ${hh} h` : `${hh} h ${String(mm).padStart(2, '0')}`;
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
    return THEMES.includes(t) ? t : 'dark';
  } catch {
    return 'dark';
  }
}

function applyTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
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
const PANELS = ['panel-overview', 'panel-cumul', 'panel-miner', 'panel-pools', 'panel-setup', 'panel-about'];

function tabDefs() {
  const miners = state.data ? state.data.miners : [];
  return [
    { id: 'tab-overview', label: 'Vue d\'ensemble', panel: 'panel-overview' },
    { id: 'tab-cumul', label: 'Cumul', panel: 'panel-cumul' },
    ...miners.map((m) => ({ id: `tab-m-${m.id}`, label: m.name, panel: 'panel-miner', miner: m.id })),
    { id: 'tab-pools', label: 'Pools', panel: 'panel-pools' },
    { id: 'tab-setup', label: 'Paramétrage', panel: 'panel-setup' },
    { id: 'tab-about', label: 'À propos', panel: 'panel-about' },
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
  for (const p of PANELS) $(p).hidden = p !== current.panel;
  if (current.id === 'tab-cumul') renderCumul(true);
  if (current.id === 'tab-overview') renderGlobalHist();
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
renderSupport($('support-box'));
$('footer-support').addEventListener('click', (e) => {
  e.preventDefault();
  selectTab('tab-about');
  $('soutien').focus();
  $('soutien').scrollIntoView({ block: 'start' });
});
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

// ---------- carte vivante d'un mineur (Vue d'ensemble et en-tête de son onglet) ----------
// Créée une fois par mineur, puis mise à jour sur place : aiguille, anneaux et chiffres glissent.
// En grand (onglet du mineur) : les quatre cartes du cockpit d'origine — hashrate, températures,
// énergie et refroidissement, compteurs clés. En petit (Vue d'ensemble) : les trois premières.
let clockOffset = 0;   // écart entre l'horloge du serveur et celle du navigateur
const SAFE_TEMP = 68;  // °C : au-delà, l'anneau passe au rouge

const hrFmt = (ghs, scale = ghs) => (scale >= 1000 ? [nf2.format(ghs / 1000), 'TH/s'] : [nf0.format(ghs), 'GH/s']);

function kcard(big, cls, label, right, ...body) {
  return h('section', { class: `kcard ${cls}` },
    h('div', { class: 'card-head' }, h(big ? 'h3' : 'p', { class: 'card-label' }, label), right),
    ...body);
}

function tile(label, value, sub) {
  return h('div', { class: 'tile' }, h('span', { class: 'tile-label' }, label), h('span', { class: 'tile-value mono' }, value),
    sub ? h('span', { class: 'tile-sub mono' }, sub) : null);
}

function liveCard(m, big = false) {
  const g = gauge(hrFmt);
  const rings = [ring('Puce', 'c1'), ring('Puce 2', 'c2'), ring('Régulateur', 'c3')];
  const power = bar((v, max) => `${nf1.format(v)} W / ${nf0.format(max)} W`);
  const fn = fan();
  const eff = h('span', { class: 'badge badge-glow mono' }, '— J/TH');
  const acc = num((v) => nf0.format(v));
  const rej = num((v) => nf0.format(v));
  const n = {
    best: h('span', {}, '—'), record: h('span', {}, ''), uptime: h('span', { class: 'mono' }, '—'),
    freq: h('span', { class: 'mono' }, '— MHz'), avg: h('strong', { class: 'mono' }, '—'),
    success: h('span', {}, ''), core: h('span', {}, '—'), asics: h('span', {}, '—'), asicSub: h('span', {}, ''),
    vin: h('span', {}, '—'), iin: h('span', {}, '—'), maxw: h('span', { class: 'mono head-note' }, ''),
    lat: h('span', { class: 'cyan' }, '—'), vd: h('span', {}, '—'), rejPct: h('span', {}, ''),
  };
  const age = h('span', { class: 'age mono' }, '');
  const pill = h('span', { class: 'pill pill-wait' }, 'En attente');
  const meta = h('p', { class: 'muted card-meta mono' });
  const title = h(big ? 'h2' : 'h3', { id: `${big ? 'head' : 'card'}-${m.id}` });
  const pools = h('dl', { class: 'pool-lines' });
  const extra = h('div', { class: 'card-extra' });
  const legend = h('div', { class: 'card-foot legend' },
    h('span', { class: 'lg-ok' }, '● < 62 °C'), h('span', { class: 'lg-warm' }, '● 62–68 °C'), h('span', { class: 'lg-hot' }, `● > ${SAFE_TEMP} °C`));

  const kHash = kcard(big, 'k-hash', 'Hashrate temps réel', eff, g.el,
    h('div', { class: 'card-foot' }, h('span', {}, 'Moyenne : ', n.avg), n.freq));
  const kTemp = kcard(big, 'k-temp', 'Températures matériel',
    h('span', { class: 'head-note' }, 'Max sûr : ', h('strong', {}, `${SAFE_TEMP} °C`)),
    h('div', { class: 'rings' }, rings.map((r) => r.el)), legend);
  const kEnergy = kcard(big, 'k-energy', big ? 'Énergie & refroidissement' : 'Énergie', n.maxw,
    power.el,
    big ? h('div', { class: 'tiles two' }, tile('Tension entrée', n.vin), tile('Courant', n.iin)) : null,
    h('div', { class: 'fan-row' }, h('span', { class: 'muted' }, 'Ventilateur'), fn.el));
  const kCount = big
    ? kcard(big, 'k-count', 'Compteurs clés', h('span', { class: 'head-note mono uptime' }, n.uptime),
      h('div', { class: 'tiles two' },
        tile('Shares OK / Rej.', h('span', {}, acc.el, ' / ', h('span', { class: 'rej' }, rej.el)), h('span', {}, n.success, h('br'), n.rejPct)),
        tile('Best Diff Session', h('span', { class: 'amber' }, n.best), 'Depuis démarrage'),
        tile('Latence Stratum', n.lat, 'submit → réponse'),
        tile('Cible Vardiff', n.vd, 'Fixée par la pool')))
    : null;
  const stats = big ? null : h('div', { class: 'stats' },
    tile('Shares OK / rej.', h('span', {}, acc.el, ' / ', h('span', { class: 'rej' }, rej.el))),
    tile('Meilleure share', n.best), tile('Allumé depuis', n.uptime));

  // En grand, le bandeau du mineur porte le nom : la carte ne garde que ses instruments.
  const root = h('article', { class: `panel card live${big ? ' big' : ''}`, 'aria-labelledby': big ? null : title.id,
    'aria-label': big ? 'Instruments du mineur' : null },
    big ? null : h('div', { class: 'card-head' }, h('div', {}, title, meta), h('div', { class: 'head-right' }, age, pill,
      h('button', { class: 'btn btn-small btn-open', type: 'button', 'aria-label': `Ouvrir l'onglet de ${m.name}`,
        onclick: () => selectTab(`tab-m-${m.id}`, true) }, 'Ouvrir ↗'))),
    h('div', { class: big ? 'grid-4' : 'grid-3' }, kHash, kTemp, kEnergy, kCount),
    stats, pools, extra);
  let checkedAt = null;

  return {
    root,
    update(miner) {
      const st = miner.status;
      const info = st && st.info;
      const online = Boolean(st && st.online);
      fill(title, big ? miner.name : h('button', { class: 'linklike', type: 'button', onclick: () => selectTab(`tab-m-${miner.id}`, true) }, miner.name));
      meta.textContent = [miner.host, `worker ${miner.worker}`,
        info && [info.model, info.asic_model].filter(Boolean).join(' · '), big && info && info.version && `firmware ${info.version}`]
        .filter(Boolean).join(' — ');
      pill.className = `pill ${!st ? 'pill-wait' : online ? 'pill-ok live-dot' : 'pill-off'}`;
      pill.textContent = !st ? 'En attente' : online ? 'En ligne' : 'Hors ligne';
      root.classList.toggle('offline', Boolean(st) && !online);
      checkedAt = online ? st.checked_at : null;
      const hr = online && info ? info.hashrate_ghs : null;
      g.set(hr, info ? info.avg_hashrate_ghs : null);
      eff.textContent = hr && info.power_w ? `${nf1.format(info.power_w / (hr / 1000))} J/TH` : '— J/TH';
      n.avg.textContent = info && info.avg_hashrate_ghs ? fmtHashrate(info.avg_hashrate_ghs) : '—';
      n.freq.textContent = info && info.freq_mhz ? `${nf0.format(info.freq_mhz)} MHz` : '— MHz';
      rings[0].set(online && info ? info.temp_c : null);
      rings[1].set(online && info && info.temp2_c ? info.temp2_c : null);
      rings[2].set(online && info ? info.vr_temp_c : null);
      rings[0].el.hidden = false;
      power.set(online && info ? info.power_w : null, info ? info.max_power_w : null);
      n.maxw.textContent = info && info.max_power_w ? `Alim ${nf0.format(info.max_power_w)} W` : '';
      n.vin.textContent = info && info.vin_v ? `${nf2.format(info.vin_v)} V` : '—';
      n.iin.textContent = info && info.iin_a ? `${nf2.format(info.iin_a)} A` : '—';
      fn.set(info ? info.fan_pct : null, info ? info.fan_rpm : null, online);
      acc.set(info ? info.shares_accepted : null);
      rej.set(info ? info.shares_rejected : null);
      const tot = info ? (info.shares_accepted || 0) + (info.shares_rejected || 0) : 0;
      n.success.textContent = tot ? `${nf2.format(((info.shares_accepted || 0) / tot) * 100)} % succès` : '';
      n.rejPct.textContent = tot ? `${nf2.format(((info.shares_rejected || 0) / tot) * 100)} % rejet` : '';
      n.best.textContent = info ? fmtDiff(info.best_session_diff) : '—';
      n.record.textContent = info && info.best_diff ? `record ${fmtDiff(info.best_diff)}` : '';
      n.uptime.textContent = info ? fmtUptime(info.uptime_s) : '—';
      n.core.textContent = info && info.core_mv ? `${nf0.format(info.core_mv)} mV` : '—';
      n.asics.textContent = info && info.asic_count ? `${info.asic_count} ×` : '—';
      n.asicSub.textContent = info && info.asic_model ? info.asic_model : '';
      if (!big) fill(pools, info ? currentLines(miner) : []);   // en grand, le bloc « Pools actuels » s'en charge
      fill(extra, switchLine(miner.switch),
        st && !online ? h('p', { class: 'error' }, `${st.error} — dernière réponse : ${fmtAgo(st.last_ok_at, Date.now() / 1000 - clockOffset)}.`) : null);
      this.tick();
    },
    setLive(ls) {
      n.lat.textContent = ls && ls.latency_ms ? `${nf0.format(ls.latency_ms)} ms` : '—';
      n.vd.textContent = ls && ls.vardiff ? nf0.format(ls.vardiff) : '—';
    },
    tick() {
      age.textContent = checkedAt ? `lu il y a ${Math.max(0, Math.round(Date.now() / 1000 - clockOffset - checkedAt))} s` : '';
    },
  };
}

const overviewCards = new Map();   // mineur -> carte vivante

function cardFor(m) {
  let c = overviewCards.get(m.id);
  if (!c) {
    c = liveCard(m);
    overviewCards.set(m.id, c);
  }
  c.update(m);
  return c.root;
}

function switchLine(sw) {
  if (!sw) return null;
  if (sw.state === 'restarting') return h('p', { class: 'switch restarting' }, `Bascule vers « ${sw.primary_name} » : redémarrage du mineur…`);
  if (sw.state === 'confirmed') return h('p', { class: 'switch ok' }, `Bascule confirmée : le mineur est sur « ${sw.primary_name} ».`);
  return h('p', { class: 'switch ko' }, `Bascule vers « ${sw.primary_name} » non confirmée après 2 minutes : vérifiez dans l'interface AxeOS du mineur.`);
}

// ---------- cumuls ----------
// Regroupement par pool réellement utilisé (axeos D-028) ; un mineur hors ligne compte pour 0.
function groupsOf(miners) {
  const map = new Map();
  for (const p of pools()) map.set(p.id, { key: p.id, pool: p, miners: [] });
  map.set('inconnu', { key: 'inconnu', pool: null, miners: [] });
  for (const m of miners) map.get(m.pool_used && map.has(m.pool_used) ? m.pool_used : 'inconnu').miners.push(m);
  return [...map.values()].filter((g) => g.miners.length);
}

// Regroupement par asset : plusieurs pools d'un même coin s'additionnent (D-035).
function coinsOf(miners) {
  const map = new Map();
  for (const g of groupsOf(miners)) {
    const coin = g.pool ? g.pool.coin : '?';
    if (!map.has(coin)) map.set(coin, { key: coin, coin, groups: [], miners: [] });
    const c = map.get(coin);
    c.groups.push(g);
    c.miners.push(...g.miners);
  }
  return [...map.values()];
}

function totalsOf(miners) {
  const t = { online: 0, count: miners.length, ghs: 0, watts: 0, acc: 0, rej: 0, best: 0 };
  for (const m of miners) {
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

// Couleur d'accent d'un groupe selon l'asset, comme les thèmes de pool du cockpit d'origine.
function coinColor(coin) {
  return ({ BTC: 'var(--amber)', BCH: 'var(--emerald)', DGB: 'var(--cyan)' })[coin] || 'var(--purple)';
}

const fmtMoney = (s) => (s === null || s === undefined ? '—' : `${s.replace('.', ',')} €`);
const fmtKwh = (s) => (s === null || s === undefined ? '—' : `${s.replace('.', ',')} kWh`);
const fmtW = (w) => (Number.isFinite(w) ? `${nf1.format(w)} W` : '—');
const fmtEff = (w, ghs) => (w && ghs ? `${nf1.format(w / (ghs / 1000))} J/TH` : '—');

// ---------- consommation électrique (Vue d'ensemble) ----------
const energy = { data: {}, at: {} };

async function loadEnergy(period, maxAge = 30000) {
  if (energy.data[period] && Date.now() - (energy.at[period] || 0) < maxAge) return energy.data[period];
  try {
    energy.data[period] = await api(`/api/energy?period=${period}`);
    energy.at[period] = Date.now();
  } catch {
    energy.at[period] = Date.now() - maxAge + 5000;   // nouvel essai dans 5 s
  }
  return energy.data[period] || null;
}

let energyKpis = null;
const energyRows = new Map();

function renderEnergy() {
  const { miners } = state.data;
  $('energy').classList.toggle('hidden', !miners.length);
  if (!miners.length) return;
  const e = energy.data['24h'];
  const t = totalsOf(miners);
  const price = state.data.settings && state.data.settings.kwh_price;
  fill($('energy-price'), price
    ? [h('span', {}, 'Prix : '), h('strong', { class: 'mono' }, `${price.replace('.', ',')} €/kWh`)]
    : [h('span', {}, 'Prix du kWh non renseigné · '), h('button', { class: 'linklike', type: 'button', onclick: () => selectTab('tab-setup', true) }, 'le régler')]);
  if (!energyKpis) {
    energyKpis = {
      watts: num((v) => `${nf1.format(v)} W`), now: h('span', {}, ''),
      kwh: h('span', {}, '—'), cost: h('span', {}, '—'), day: h('span', {}, '—'), daySub: h('span', {}, ''),
      month: h('span', {}, '—'), monthSub: h('span', {}, ''),
    };
    const k = energyKpis;
    fill($('energy-kpis'),
      tile('Puissance totale', k.watts.el, k.now),
      tile('Énergie 24 h', k.kwh),
      tile('Coût 24 h', k.cost),
      tile('Projection / jour', k.day, k.daySub),
      tile('Projection / 30 j', k.month, k.monthSub));
    $('energy-kpis').children[0].classList.add('hot');
  }
  const k = energyKpis;
  k.watts.set(t.watts);
  k.now.textContent = `${t.online} / ${t.count} mineur${t.count > 1 ? 's' : ''} en ligne`;
  k.kwh.textContent = e ? fmtKwh(e.total.kwh) : '—';
  k.cost.textContent = e ? fmtMoney(e.total.cost) : '—';
  k.day.textContent = e ? (e.total.day_cost ? fmtMoney(e.total.day_cost) : fmtKwh(e.total.day_kwh)) : '—';
  k.daySub.textContent = e && e.total.day_cost ? fmtKwh(e.total.day_kwh) : '';
  k.month.textContent = e ? (e.total.month_cost ? fmtMoney(e.total.month_cost) : fmtKwh(e.total.month_kwh)) : '—';
  k.monthSub.textContent = e && e.total.month_cost ? fmtKwh(e.total.month_kwh) : '';

  const body = $('energy-table').tBodies[0];
  for (const id of [...energyRows.keys()]) if (!miners.some((m) => m.id === id)) energyRows.delete(id);
  const rows = miners.map((m) => {
    let r = energyRows.get(m.id);
    if (!r) {
      r = { name: h('th', { scope: 'row' }), w: h('td', { class: 'mono' }), share: h('td'), eff: h('td', { class: 'mono' }),
        kwh: h('td', { class: 'mono' }), cost: h('td', { class: 'mono' }), day: h('td', { class: 'mono' }),
        meter: h('span', { class: 'meter-fill' }), pct: h('span', { class: 'mono' }), key: null };
      r.share.append(h('span', { class: 'meter', 'aria-hidden': 'true' }, r.meter), r.pct);
      r.tr = h('tr', {}, r.name, r.w, r.share, r.eff, r.kwh, r.cost, r.day);
      energyRows.set(m.id, r);
    }
    const st = m.status;
    const online = Boolean(st && st.online && st.info);
    const w = online ? st.info.power_w : null;
    const key = `${m.name}|${online}`;
    if (key !== r.key) {
      r.key = key;
      fill(r.name, h('span', { class: `dot ${online ? 'dot-ok' : 'dot-off'}`, 'aria-hidden': 'true' }),
        h('button', { class: 'linklike', type: 'button', onclick: () => selectTab(`tab-m-${m.id}`, true) }, m.name),
        online ? null : h('span', { class: 'sr-only' }, ' (hors ligne)'));
    }
    r.w.textContent = fmtW(w);
    const pct = t.watts && w ? (w / t.watts) * 100 : 0;
    r.meter.style.width = `${pct.toFixed(1)}%`;
    r.pct.textContent = `${nf1.format(pct)} %`;
    r.eff.textContent = online ? fmtEff(w, st.info.hashrate_ghs) : '—';
    const me = e && e.miners[m.id];
    r.kwh.textContent = me ? fmtKwh(me.kwh) : '—';
    r.cost.textContent = me ? fmtMoney(me.cost) : '—';
    r.day.textContent = me && me.day_cost ? fmtMoney(me.day_cost) : '—';
    return r.tr;
  });
  if (rows.length !== body.rows.length || rows.some((tr, i) => body.rows[i] !== tr)) fill(body, rows);
}

// ---------- Vue d'ensemble : cartes regroupées par pool ----------
const groupHeads = new Map();   // pool -> en-tête du groupe

function groupHead(g) {
  let gh = groupHeads.get(g.key);
  if (!gh) {
    const id = `group-${g.key}`;
    const title = h('div', { class: 'group-title' });
    const sum = h('p', { class: 'group-sum mono' });
    const root = h('section', { class: 'group', 'aria-labelledby': id },
      h('div', { class: 'panel group-bar' }, title, h('div', { class: 'group-right' }, sum,
        h('button', { class: 'btn btn-small', type: 'button', onclick: () => { state.cumulKey = `pool:${g.key}`; selectTab('tab-cumul', true); } }, 'Cumul →'))),
      h('div', { class: 'cards' }));
    gh = { root, title, sum, id, cards: root.lastChild };
    groupHeads.set(g.key, gh);
  }
  const t = totalsOf(g.miners);
  fill(gh.title,
    h('h2', { id: gh.id }, g.pool ? g.pool.name : 'Pool inconnu'),
    g.pool ? [' ', modeBadge(g.pool.mode), ' ', h('span', { class: 'badge' }, g.pool.coin)] : null,
    h('p', { class: 'muted mono' }, g.pool ? `${g.pool.host}:${g.pool.port}` : 'Mineurs dont le pool n\'est pas dans la liste (onglet Pools).'));
  gh.root.style.setProperty('--group', coinColor(g.pool && g.pool.coin));
  gh.sum.textContent = `${t.online} / ${t.count} en ligne · ${fmtHashrate(t.ghs)} · ${fmtW(t.watts)}`;
  fill(gh.cards, g.miners.map((m) => cardFor(m)));
  return gh.root;
}

function renderHeader() {
  const { miners } = state.data;
  const t = totalsOf(miners);
  $('fleet-meta').textContent = miners.length
    ? `${t.count} mineur${t.count > 1 ? 's' : ''} · ${t.online} en ligne · ${fmtHashrate(t.ghs)} · ${fmtW(t.watts)} · ${fmtEff(t.watts, t.ghs)}`
    : 'Les pools de vos mineurs AxeOS, sur cette machine.';
}

function renderOverview() {
  const { miners } = state.data;
  $('overview-empty').classList.toggle('hidden', miners.length > 0);
  for (const id of [...overviewCards.keys()]) if (!miners.some((m) => m.id === id)) overviewCards.delete(id);
  renderEnergy();
  fill($('cards'), groupsOf(miners).map((g) => groupHead(g)));
}

// ---------- historiques cumulés (Vue d'ensemble et Cumul) ----------
function cumulCharts(target, note, query, period, force) {
  const key = `${query}&period=${period}`;
  if (!force && target.dataset.key === key && Date.now() - Number(target.dataset.at || 0) < 60000) return;
  target.dataset.key = key;
  target.dataset.at = String(Date.now());
  getHistory(key, force ? 0 : 55000).then((hist) => {
    if (target.dataset.key !== key) return;
    const pts = hist.points;
    const common = { times: pts.map((p) => p.t), range: [hist.start, hist.end], gap: hist.bucket * 3, zero: true };
    note.textContent = pts.length
      ? `${PERIOD_LABELS[period]} · additionné sur les mineurs déclarés · un point = ${fmtMinutes(hist.bucket)}.`
      : `Aucune donnée sur ${PERIOD_LABELS[period]} : le cockpit enregistre un point par minute tant qu'il tourne.`;
    fill(target,
      lineChart({ ...common, title: 'Hashrate cumulé', unit: 'TH/s', fmt: (v) => nf2.format(v),
        series: [{ label: 'Hashrate', values: pts.map((p) => (p.hashrate === null ? null : p.hashrate / 1000)) }] }),
      lineChart({ ...common, title: 'Puissance cumulée', unit: 'W', fmt: (v) => nf1.format(v),
        series: [{ label: 'Puissance', values: pts.map((p) => p.power) }] }));
  }).catch((err) => { note.textContent = `Historique indisponible : ${err.message}`; target.dataset.at = '0'; });
}

function periodButtons(groupId, current) {
  for (const b of document.querySelectorAll(`#${groupId} [data-period]`)) b.setAttribute('aria-pressed', String(b.dataset.period === current));
}

function renderGlobalHist(force = false) {
  const has = state.data && state.data.miners.length > 0;
  $('global-hist').classList.toggle('hidden', !has);
  if (!has || state.tab !== 'tab-overview') return;
  periodButtons('global-period', state.globalPeriod);
  cumulCharts($('global-charts'), $('global-note'), 'all=1', state.globalPeriod, force);
}

$('global-period').addEventListener('click', (e) => {
  const b = e.target.closest('[data-period]');
  if (!b) return;
  state.globalPeriod = b.dataset.period;
  renderGlobalHist(true);
});

// ---------- onglet Cumul : la page d'un mineur, additionnée (D-036) ----------
const cumulDetail = new DetailPage({ withConsole: false, onSettings: () => refresh() });
$('cumul-detail').append(cumulDetail.root);
let aggHero = null;

// Une carte d'instruments pour plusieurs mineurs : somme du hashrate et de la puissance,
// un anneau par mineur (sa puce la plus chaude), compteurs additionnés.
function aggCard() {
  const g = gauge(hrFmt);
  const power = bar((v, max) => `${nf1.format(v)} W / ${nf0.format(max)} W`);
  const eff = h('span', { class: 'badge badge-glow mono' }, '— J/TH');
  const acc = num((v) => nf0.format(v));
  const rej = num((v) => nf0.format(v));
  const n = { foot: h('span', {}, ''), freq: h('span', { class: 'mono' }, ''), rings: h('div', { class: 'rings' }),
    online: h('span', {}, '—'), eff: h('span', {}, '—'), fan: h('span', { class: 'mono' }, '—'), maxw: h('span', { class: 'mono head-note' }, ''),
    best: h('span', { class: 'amber' }, '—'), bestWho: h('span', {}, ''), lat: h('span', { class: 'cyan' }, '—'), vd: h('span', {}, '—'),
    success: h('span', {}, ''), uptime: h('span', { class: 'head-note mono uptime' }, '') };
  const ringMap = new Map();
  const legend = h('div', { class: 'card-foot legend' },
    h('span', { class: 'lg-ok' }, '● < 62 °C'), h('span', { class: 'lg-warm' }, '● 62–68 °C'), h('span', { class: 'lg-hot' }, `● > ${SAFE_TEMP} °C`));
  const root = h('article', { class: 'panel card live big', 'aria-label': 'Instruments cumulés' },
    h('div', { class: 'grid-4' },
      kcard(true, 'k-hash', 'Hashrate cumulé', eff, g.el, h('div', { class: 'card-foot' }, n.foot, n.freq)),
      kcard(true, 'k-temp', 'Températures (max par mineur)', h('span', { class: 'head-note' }, 'Max sûr : ', h('strong', {}, `${SAFE_TEMP} °C`)), n.rings, legend),
      kcard(true, 'k-energy', 'Énergie & refroidissement', n.maxw, power.el,
        h('div', { class: 'tiles two' }, tile('Mineurs en ligne', n.online), tile('Efficacité', n.eff)),
        h('div', { class: 'fan-row' }, h('span', { class: 'muted' }, 'Ventilateurs (moyenne)'), n.fan)),
      kcard(true, 'k-count', 'Compteurs clés', n.uptime,
        h('div', { class: 'tiles two' },
          tile('Shares OK / Rej.', h('span', {}, acc.el, ' / ', h('span', { class: 'rej' }, rej.el)), n.success),
          tile('Best Diff Session', n.best, n.bestWho),
          tile('Latence Stratum', n.lat, 'moyenne · submit → réponse'),
          tile('Cible Vardiff', n.vd, 'Fixée par la pool')))));
  return {
    root,
    update(miners, live) {
      const t = totalsOf(miners);
      const avg = miners.reduce((a, m) => a + ((m.status && m.status.online && m.status.info && m.status.info.avg_hashrate_ghs) || 0), 0);
      g.set(t.online ? t.ghs : null, avg || null);
      eff.textContent = fmtEff(t.watts, t.ghs);
      n.foot.textContent = `Somme de ${t.online} / ${t.count} mineur${t.count > 1 ? 's' : ''}${avg ? ` · moyenne ${fmtHashrate(avg)}` : ''}`;
      const maxw = miners.reduce((a, m) => a + ((m.status && m.status.info && m.status.info.max_power_w) || 0), 0);
      power.set(t.watts, maxw || null);
      n.maxw.textContent = maxw ? `Alims ${nf0.format(maxw)} W` : '';
      n.online.textContent = `${t.online} / ${t.count}`;
      n.eff.textContent = fmtEff(t.watts, t.ghs);
      const fans = miners.map((m) => m.status && m.status.online && m.status.info && m.status.info.fan_pct).filter(Number.isFinite);
      n.fan.textContent = fans.length ? `${nf0.format(fans.reduce((a, b) => a + b, 0) / fans.length)} % · ${fans.length} ventilateur${fans.length > 1 ? 's' : ''}` : '—';
      acc.set(t.acc);
      rej.set(t.rej);
      n.success.textContent = t.acc + t.rej ? `${nf2.format((t.acc / (t.acc + t.rej)) * 100)} % succès` : '';
      let best = 0;
      let who = '';
      for (const m of miners) {
        const b = m.status && m.status.info && m.status.info.best_session_diff;
        if (b > best) { best = b; who = m.name; }
      }
      n.best.textContent = fmtDiff(best);
      n.bestWho.textContent = who ? `(${who})` : '';
      const lats = miners.map((m) => live && live[m.id] && live[m.id].latency_ms).filter(Number.isFinite);
      n.lat.textContent = lats.length ? `${nf0.format(lats.reduce((a, b) => a + b, 0) / lats.length)} ms` : '—';
      const vds = [...new Set(miners.map((m) => live && live[m.id] && live[m.id].vardiff).filter(Boolean))];
      n.vd.textContent = !vds.length ? '—' : vds.length === 1 ? nf0.format(vds[0]) : `${nf0.format(Math.min(...vds))} – ${nf0.format(Math.max(...vds))}`;
      // un anneau par mineur, dans sa couleur du visualiseur
      for (const id of [...ringMap.keys()]) if (!miners.some((m) => m.id === id)) ringMap.delete(id);
      const rs = miners.slice(0, 6).map((m, i) => {
        let r = ringMap.get(m.id);
        if (!r) { r = ring(m.name, ''); ringMap.set(m.id, r); }
        r.el.querySelector('.ring-label').style.setProperty('color', textColor(i));
        const info = m.status && m.status.online && m.status.info;
        r.set(info ? Math.max(info.temp_c || 0, info.temp2_c || 0) || null : null);
        return r.el;
      });
      if (rs.length !== n.rings.children.length || rs.some((x, i) => n.rings.children[i] !== x)) fill(n.rings, rs);
    },
  };
}

function cumulScopes() {
  const miners = state.data ? state.data.miners : [];
  const out = [{ key: 'all', query: 'all=1', kind: 'all', label: 'Σ Parc', group: 'Tout', miners, title: 'Tout le parc' }];
  for (const c of coinsOf(miners)) {
    out.push({ key: `coin:${c.coin}`, query: `coin=${encodeURIComponent(c.coin)}`, kind: 'coin', label: c.coin === '?' ? 'Asset inconnu' : c.coin,
      group: 'Par asset', miners: c.miners, title: c.coin === '?' ? 'Asset inconnu' : `Asset ${c.coin}`, groups: c.groups });
  }
  for (const g of groupsOf(miners)) {
    out.push({ key: `pool:${g.key}`, query: `pool=${g.key}`, kind: 'pool', label: g.pool ? g.pool.name : 'Pool inconnu', group: 'Par pool',
      miners: g.miners, title: g.pool ? g.pool.name : 'Pool inconnu', pool: g.pool });
  }
  return out;
}

function renderCumul(force = false) {
  if (state.tab !== 'tab-cumul' || !state.data) return;
  const scopes = cumulScopes();
  let sc = scopes.find((x) => x.key === state.cumulKey);
  if (!sc) { sc = scopes[0]; state.cumulKey = sc.key; }
  const t = totalsOf(sc.miners);
  let best = 0;
  let bestWho = '';
  for (const m of sc.miners) {
    const b = m.status && m.status.info && m.status.info.best_diff;
    if (b > best) { best = b; bestWho = m.name; }
  }
  const groups = [];
  for (const x of scopes) {
    if (!groups.length || groups[groups.length - 1].name !== x.group) groups.push({ name: x.group, items: [] });
    groups[groups.length - 1].items.push(x);
  }
  const badgeNodes = sc.pool ? [modeBadge(sc.pool.mode), h('span', { class: 'badge' }, sc.pool.coin)] : [];
  const live = cumulDetail.liveState || {};
  fill($('cumul-banner'), h('header', { class: 'panel banner' },
    h('div', { class: 'banner-row' },
      h('div', { class: 'brand' }, h('div', { class: 'coin-badge', 'aria-hidden': 'true' }, 'Σ'),
        h('div', {},
          h('div', { class: 'brand-row' }, h('h2', {}, sc.title), badgeNodes,
            best ? h('span', { class: 'badge badge-best mono' }, `🏆 Best ever ${fmtDiff(best)}`, h('span', { class: 'muted' }, ` (${bestWho})`)) : null),
          h('p', { class: 'top-meta mono' }, sc.pool ? `stratum+tcp://${sc.pool.host}:${sc.pool.port} · ` : '',
            h('span', { class: 'ok' }, `${t.online} / ${t.count} mineur${t.count > 1 ? 's' : ''} en ligne`), ' : ',
            sc.miners.map((m, i) => {
              const s = h('span', { class: 'who' }, m.name);
              s.style.setProperty('color', textColor(i));
              const info = m.status && m.status.online && m.status.info;
              return [i ? ' · ' : '', s, ` ${info ? fmtHashrate(info.hashrate_ghs) : 'hors ligne'}`];
            })))),
      h('div', { class: 'head-right' }, h('span', { class: 'mono muted' }, `cumul de ${t.count} mineur${t.count > 1 ? 's' : ''}`),
        h('button', { class: 'btn btn-small', type: 'button', 'aria-pressed': String(cumulDetail.paused), onclick: () => { cumulDetail.setPaused(!cumulDetail.paused); renderCumul(); } },
          cumulDetail.paused ? '▶ Reprendre' : '❚❚ Pause'))),
    h('nav', { class: 'subtabs', 'aria-label': 'Cumul affiché' }, groups.map((g) => h('div', { class: 'subtab-group', role: 'group', 'aria-label': g.name },
      h('span', { class: 'subtab-label mono' }, g.name),
      g.items.map((x) => h('button', { class: 'subtab', type: 'button', 'aria-pressed': String(x.key === sc.key),
        onclick: () => { state.cumulKey = x.key; renderCumul(true); } }, x.label, h('span', { class: 'count mono' }, ` ${x.miners.length}`))))))));
  if (!aggHero) {
    aggHero = aggCard();
    fill($('cumul-hero'), aggHero.root);
  }
  aggHero.update(sc.miners, live);
  cumulDetail.setScope({
    query: sc.query, kind: sc.kind, miners: sc.miners.map((m) => ({ id: m.id, name: m.name })), title: sc.title,
    poolTitle: sc.title, poolBadges: badgeNodes.map((b) => b.cloneNode(true)),
    poolLabel: sc.pool ? `${sc.pool.host}:${sc.pool.port}` : null,
  });
  periodButtons('cumul-period', state.cumulPeriod);
  cumulCharts($('cumul-charts'), $('cumul-charts-note'), sc.query, state.cumulPeriod, force);
}

$('cumul-period').addEventListener('click', (e) => {
  const b = e.target.closest('[data-period]');
  if (!b) return;
  state.cumulPeriod = b.dataset.period;
  renderCumul(true);
});

// ---------- onglet d'un mineur ----------
let minerFormKey = null;
let headCard = null;

function currentMinerId() {
  const t = document.getElementById(state.tab);
  return t ? t.dataset.miner : null;
}

const minerDetail = new DetailPage({ withConsole: true, onSettings: () => refresh() });
$('miner-detail').append(minerDetail.root);

// Bandeau du mineur : nom, best ever, pool en cours, ⚙ Configurer (fenêtre) et Pause.
function minerBanner(m) {
  const st = m.status;
  const info = st && st.info;
  const online = Boolean(st && st.online);
  const poolId = m.pool_used;
  const pool = poolId ? poolById(poolId) : null;
  const cur = info && (info.using_fallback ? info.fallback : info.primary);
  const ls = (minerDetail.liveState || {})[m.id];
  const badgeEl = h('div', { class: 'coin-badge', 'aria-hidden': 'true' }, pool ? pool.coin.slice(0, 3) : '⛏');
  badgeEl.style.setProperty('--coin', coinColor(pool && pool.coin));
  fill($('miner-banner'), h('header', { class: 'panel banner' },
    h('div', { class: 'banner-row' },
      h('div', { class: 'brand' }, badgeEl,
        h('div', {},
          h('div', { class: 'brand-row' },
            h('h2', { id: 'miner-title' }, m.name),
            h('span', { class: `pill ${!st ? 'pill-wait' : online ? 'pill-ok live-dot' : 'pill-off'}` }, !st ? 'En attente' : online ? 'En ligne' : 'Hors ligne'),
            info && info.best_diff ? h('span', { class: 'badge badge-best mono' }, '🏆 Best ever ', h('strong', {}, fmtDiff(info.best_diff))) : null,
            info && info.best_session_diff ? h('span', { class: 'badge badge-muted mono' }, `Best session ${fmtDiff(info.best_session_diff)}`) : null),
          h('p', { class: 'top-meta mono' },
            cur && cur.url ? h('span', { class: 'cyan' }, `stratum+tcp://${cur.url}:${cur.port || ''}`) : 'pool : —',
            pool ? [' · ', h('strong', {}, pool.name), ' ', modeBadge(pool.mode)] : ' · pool hors liste',
            info ? ` · ${[info.model, info.asic_model && `${info.asic_model}${info.asic_count ? ` × ${info.asic_count}` : ''}`, info.version && `firmware ${info.version}`].filter(Boolean).join(' · ')}` : '',
            ' · worker ', h('span', { class: 'ok' }, m.worker),
            ` · secours : ${info && info.fallback && info.fallback.url ? `${info.fallback.url}:${info.fallback.port}` : 'aucun'}`))),
      h('div', { class: 'head-right' },
        h('span', { class: 'age mono' }, online && st.checked_at ? `lu il y a ${Math.max(0, Math.round(Date.now() / 1000 - clockOffset - st.checked_at))} s` : ''),
        h('span', { class: `badge mono ${ls && ls.connected ? 'badge-glow' : 'badge-muted'}`, title: ls && ls.error ? ls.error : '' },
          `● Logs : ${ls && ls.connected ? 'connecté' : 'déconnecté'}`),
        h('button', { class: 'btn btn-cfg', type: 'button', onclick: () => openConfig() }, '⚙ Configurer'),
        h('button', { class: 'btn', type: 'button', 'aria-pressed': String(minerDetail.paused),
          onclick: () => { minerDetail.setPaused(!minerDetail.paused); renderMinerPanel(); } }, minerDetail.paused ? '▶ Reprendre' : '❚❚ Pause')))));
  $('panel-miner').setAttribute('aria-describedby', 'miner-title');
}

function openConfig(tab = 'pool') {
  const m = minerById(currentMinerId());
  if (!m) return;
  $('cfg-title').textContent = `⚙ Configuration — ${m.name}`;
  fill($('cfg-miner-info'), h('dt', {}, 'Nom'), h('dd', {}, m.name), h('dt', {}, 'Adresse'), h('dd', { class: 'mono' }, m.host),
    h('dt', {}, 'Worker'), h('dd', { class: 'mono' }, m.worker));
  selectCfgTab(tab);
  if (!$('cfg-dialog').open) $('cfg-dialog').showModal();
}

function selectCfgTab(tab) {
  for (const [t, p] of [['cfg-tab-pool', 'cfg-pool'], ['cfg-tab-miner', 'cfg-miner']]) {
    const on = p === `cfg-${tab}`;
    $(t).setAttribute('aria-selected', String(on));
    $(t).tabIndex = on ? 0 : -1;
    $(p).hidden = !on;
  }
}

$('cfg-close').addEventListener('click', () => $('cfg-dialog').close());
$('cfg-tab-pool').addEventListener('click', () => selectCfgTab('pool'));
$('cfg-tab-miner').addEventListener('click', () => selectCfgTab('miner'));
$('cfg-dialog').addEventListener('keydown', (e) => {
  if (!e.target.closest('[role="tab"]') || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  const next = e.target.id === 'cfg-tab-pool' ? 'miner' : 'pool';
  selectCfgTab(next);
  $(`cfg-tab-${next}`).focus();
});
$('cfg-dialog').addEventListener('click', (e) => { if (e.target === $('cfg-dialog')) $('cfg-dialog').close(); });
$('cfg-edit-miner').addEventListener('click', () => {
  const m = minerById(currentMinerId());
  $('cfg-dialog').close();
  if (!m) return;
  selectTab('tab-setup', true);
  editMiner(m);
});

async function switchFromMenu(m, p) {
  const fb = m.detected && m.detected.fallback && m.detected.fallback !== p.id ? poolById(m.detected.fallback) : null;
  const ok = window.confirm(`Basculer « ${m.name} » sur « ${p.name} » (${p.coin}) ?\n\n`
    + `Stratum : ${p.host}:${p.port}\nUtilisateur : ${stratumUser(p, m.worker)}\n\nLe mineur va être reconfiguré puis redémarré.`);
  if (!ok) return;
  try {
    await api(`/api/miners/${m.id}/apply`, { method: 'POST', body: { primary: p.id, fallback: fb ? fb.id : null } });
    announce(`Bascule de « ${m.name} » vers « ${p.name} » envoyée.`);
    await refresh();
  } catch (err) {
    window.alert(`Bascule impossible : ${err.message}`);
  }
}

function copyStratum(m) {
  const info = m.status && m.status.info;
  const cur = info && info.primary;
  if (!cur || !cur.url) return;
  const txt = `stratum+tcp://${cur.url}:${cur.port}\nUtilisateur : ${cur.user}`;
  if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => announce('Configuration stratum copiée.'), () => {});
}

installContextMenu($('panel-miner'), () => {
  const m = minerById(currentMinerId());
  if (!m) return null;
  const list = pools();
  return [
    { section: `Basculer « ${m.name} » sur…` },
    ...(list.length ? list.map((p) => ({ label: `${p.name}`, hint: p.id === m.pool_used ? '● actif' : p.coin,
      disabled: p.id === m.pool_used, action: () => switchFromMenu(m, p) })) : [{ section: 'Aucun pool enregistré' }]),
    { section: 'Actions' },
    { label: '⚙ Configurer…', action: () => openConfig() },
    { label: '📋 Copier la config stratum', action: () => copyStratum(m) },
    { label: '↻ Rafraîchir les stats du pool', action: () => minerDetail.refreshSlow() },
    { label: '↺ Réinitialiser les résolutions', action: () => minerDetail.resetCounters() },
    { label: '🧹 Vider la console', action: () => minerDetail.clearConsole() },
    { label: minerDetail.paused ? '▶ Reprendre le direct' : '❚❚ Mettre en pause', action: () => { minerDetail.setPaused(!minerDetail.paused); renderMinerPanel(); } },
  ];
});

installContextMenu($('panel-cumul'), () => [
  { section: 'Cumul' },
  ...cumulScopes().map((x) => ({ label: `${x.group === 'Tout' ? '' : `${x.group} · `}${x.label}`, hint: `${x.miners.length}`,
    disabled: x.key === state.cumulKey, action: () => { state.cumulKey = x.key; renderCumul(true); } })),
  { section: 'Actions' },
  { label: '↻ Rafraîchir les stats', action: () => cumulDetail.refreshSlow() },
  { label: '↺ Réinitialiser les résolutions', action: () => cumulDetail.resetCounters() },
  { label: cumulDetail.paused ? '▶ Reprendre le direct' : '❚❚ Mettre en pause', action: () => { cumulDetail.setPaused(!cumulDetail.paused); renderCumul(); } },
]);

function renderMinerPanel(force = false) {
  const m = minerById(currentMinerId());
  if (!m) return;
  const info = m.status && m.status.info;
  if (!headCard || headCard.id !== m.id) {
    headCard = { id: m.id, card: liveCard(m, true) };
    fill($('miner-head'), headCard.card.root);
  }
  headCard.card.update(m);
  const pool = m.pool_used ? poolById(m.pool_used) : null;
  minerDetail.setScope({
    query: `miner=${m.id}`, kind: 'miner', miners: [{ id: m.id, name: m.name }], title: pool ? pool.name : 'Pool non reconnu',
    poolTitle: pool ? pool.name : 'Pool non reconnu',
    poolBadges: pool ? [modeBadge(pool.mode), h('span', { class: 'badge' }, pool.coin)] : null,
    poolLabel: info && info.primary && info.primary.url ? `${info.primary.url}:${info.primary.port}` : null,
  });
  headCard.card.setLive((minerDetail.liveState || {})[m.id]);
  minerBanner(m);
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

function updateStatsField() {
  const on = pf('stats').value !== 'none';
  $('stats-url-field').hidden = !on;
  pf('stats_url').required = on;
}

function resetPoolForm() {
  state.editingPoolId = null;
  poolForm.reset();
  updateStatsField();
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
  pf('stats').value = p.stats || 'none';
  pf('stats_url').value = p.stats_url || '';
  $('pool-stats-box').open = Boolean(p.stats && p.stats !== 'none');
  updateStatsField();
  pf('block_reward').value = p.block_reward ? p.block_reward.replace('.', ',') : '';
  pf('price_id').value = p.price_id || '';
  poolForm.querySelector('.pool-extra').open = Boolean(p.block_reward || p.price_id);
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
  if (e.target.name === 'stats') updateStatsField();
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
    block_reward: pf('block_reward').value.trim(),
    stats: pf('stats').value,
    stats_url: pf('stats_url').value.trim(),
    price_id: pf('price_id').value.trim(),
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
  for (const id of [...PANELS, 'global-error']) $(id).hidden = true;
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
  clockOffset = Date.now() / 1000 - state.data.now;
  $('app-version').textContent = `v${state.data.version}`;
  $('btn-stop').classList.toggle('hidden', !state.data.can_shutdown);
  if (state.firstLoad && !state.data.miners.length) state.tab = 'tab-setup';
  state.firstLoad = false;
  buildTabs();
  renderHeader();
  renderOverview();
  renderPoolList();
  renderMinerList();
  renderSettings();
  renderGroupSwitch();
  if (currentMinerId()) renderMinerPanel();
  renderCumul();
  renderGlobalHist();
  // Énergie : relue toutes les 30 s (historique minute), pas à chaque rafraîchissement.
  if (state.data.miners.length) {
    const before = energy.at['24h'];
    loadEnergy('24h').then(() => { if (energy.at['24h'] !== before) renderEnergy(); });
  }
}

// ---------- réglages : prix du kWh ----------
const settingsForm = $('settings-form');
const kwhInput = settingsForm.elements.namedItem('kwh_price');

function renderSettings() {
  if (state.settingsDirty || document.activeElement === kwhInput) return;
  const p = state.data.settings && state.data.settings.kwh_price;
  kwhInput.value = p ? p.replace('.', ',') : '';
}

kwhInput.addEventListener('input', () => { state.settingsDirty = true; });
settingsForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  showError('settings-error', '');
  $('settings-ok').classList.add('hidden');
  try {
    const out = await api('/api/settings', { method: 'PUT', body: { kwh_price: kwhInput.value } });
    state.settingsDirty = false;
    if (state.data) state.data.settings = out.settings;
    energy.at = {};
    const msg = out.settings.kwh_price ? `Prix enregistré : ${out.settings.kwh_price.replace('.', ',')} €/kWh.` : 'Prix effacé : énergie seule, sans coût.';
    $('settings-ok').textContent = msg;
    $('settings-ok').classList.remove('hidden');
    announce(msg);
    await refresh();
  } catch (err) {
    showError('settings-error', err.message);
  }
});

applyTheme(readTheme());
resetPoolForm();
refresh();
refreshTimer = setInterval(refresh, REFRESH_MS);
// « lu il y a N s » avance chaque seconde : on voit que le cockpit suit les mineurs en direct.
setInterval(() => {
  for (const c of overviewCards.values()) c.tick();
  if (headCard) headCard.card.tick();
}, 1000);

// ---------- bascule groupée (J7) ----------
// Reconstruit seulement quand les mineurs ou les pools changent : les cases cochées restent.
let groupKey = null;

function renderGroupSwitch() {
  const { miners } = state.data;
  const list = pools();
  $('group-switch').classList.toggle('hidden', miners.length < 2 || !list.length);
  const key = JSON.stringify([miners.map((m) => [m.id, m.name, m.pool_used, Boolean(m.status && m.status.online)]),
    list.map((p) => [p.id, p.name, p.coin, p.mode])]);
  if (key === groupKey) return;
  const checked = new Set([...document.querySelectorAll('#group-miners input:checked')].map((i) => i.value));
  const primary = $('group-primary').value;
  const fallback = $('group-fallback').value;
  groupKey = key;
  fill($('group-miners'), miners.map((m) => {
    const online = Boolean(m.status && m.status.online);
    const p = poolById(m.pool_used);
    return h('label', { class: `check${online ? '' : ' off'}` },
      h('input', { type: 'checkbox', value: m.id, checked: checked.has(m.id) || null, disabled: online ? null : true }),
      h('span', {}, h('strong', {}, m.name), ' ', h('span', { class: 'muted' },
        online ? `— ${p ? p.name : 'pool inconnu'}` : '— hors ligne')));
  }));
  const option = (p) => h('option', { value: p.id }, `${p.name} — ${p.coin} · ${p.mode === 'solo' ? 'Solo' : 'Partagé'}`);
  fill($('group-primary'), list.map(option));
  fill($('group-fallback'), h('option', { value: '' }, 'Ne pas changer'), list.map(option));
  if (list.some((p) => p.id === primary)) $('group-primary').value = primary;
  if (list.some((p) => p.id === fallback)) $('group-fallback').value = fallback;
}

$('group-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  showError('group-error', '');
  const ids = [...document.querySelectorAll('#group-miners input:checked')].map((i) => i.value);
  const p = poolById($('group-primary').value);
  const f = poolById($('group-fallback').value);
  if (!ids.length) return showError('group-error', 'Cochez au moins un mineur.');
  if (!p) return showError('group-error', 'Choisissez le pool principal.');
  const names = ids.map((id) => (minerById(id) || {}).name).join(', ');
  if (!window.confirm(`Basculer ${ids.length} mineur(s) sur « ${p.name} »${f ? `, secours « ${f.name} »` : ''} ?\n\n${names}\n\nChacun redémarre : environ 30 s sans miner.`)) return;
  $('btn-group-apply').disabled = true;
  fill($('group-results'), h('li', { class: 'muted' }, 'Envoi en cours…'));
  try {
    const r = await api('/api/apply-group', { method: 'POST', body: { miners: ids, primary: p.id, fallback: f ? f.id : null } });
    fill($('group-results'), r.results.map((x) => h('li', { class: x.ok ? 'ok' : 'ko' },
      x.ok ? `✓ ${x.name} : configuration envoyée, redémarrage en cours.` : `✕ ${x.name} : ${x.error}`)));
    announce(`Bascule groupée : ${r.ok} mineur(s) sur ${r.total} reconfiguré(s).`);
    await refresh();
  } catch (err) {
    fill($('group-results'));
    showError('group-error', err.message);
  } finally {
    $('btn-group-apply').disabled = false;
  }
});

// ---------- import / export des pools (J7) ----------
$('btn-pools-export').addEventListener('click', async () => {
  try {
    const data = await api('/api/pools/export');
    const blob = new Blob([`${JSON.stringify(data, null, 2)}\n`], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = h('a', { href: url, download: `axeos-cockpit-pools-${new Date().toISOString().slice(0, 10)}.json` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    fill($('pools-transfer-result'), h('p', { class: 'ok' }, `${data.pools.length} pool(s) exporté(s).`));
  } catch (err) {
    fill($('pools-transfer-result'), h('p', { class: 'error' }, `Export impossible : ${err.message}`));
  }
});

$('btn-pools-import').addEventListener('click', () => $('pools-file').click());
$('pools-file').addEventListener('change', async () => {
  const file = $('pools-file').files[0];
  $('pools-file').value = '';
  if (!file) return;
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch {
    fill($('pools-transfer-result'), h('p', { class: 'error' }, 'Fichier illisible : ce n’est pas un JSON valide.'));
    return;
  }
  try {
    const r = await api('/api/pools/import', { method: 'POST', body: data });
    fill($('pools-transfer-result'),
      h('p', { class: r.added.length ? 'ok' : 'muted' }, `${r.added.length} pool(s) ajouté(s)${r.added.length ? ` : ${r.added.join(', ')}` : ''}.`),
      r.skipped.length ? h('ul', { class: 'small' }, r.skipped.map((x) => h('li', {}, `Ignoré — ${x.name} : ${x.reason}`))) : null,
      r.warnings.length ? h('ul', { class: 'small warn' }, r.warnings.map((w) => h('li', {}, w))) : null);
    announce(`${r.added.length} pool(s) importé(s).`);
    await refresh();
  } catch (err) {
    fill($('pools-transfer-result'), h('p', { class: 'error' }, `Import impossible : ${err.message}`));
  }
});
