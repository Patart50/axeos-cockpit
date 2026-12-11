// axeos-cockpit — page de détail, la même pour un mineur et pour un cumul (pool, asset, parc) :
// bandeau mining.notify, visualiseur des résolutions ASIC, bloc du pool, rentabilité, blocs trouvés,
// console des logs AxeOS, menu du clic droit (SPEC § 19, D-036). Données : /api/live, /api/poolstats,
// /api/economics, /api/blocks.
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

import {
  h, fill, nf0, nf1, api, fmtDiff, fmtAgo, fmtHashrate, fmtMoney, fmtDuration, fmtProba, announce,
} from './util.js';

const WINDOW_MS = 90000;            // le visualiseur montre 90 s
const LIVE_MS = 1000;               // lecture du flux en direct
const SLOW_MS = 15000;              // stats de pool, rentabilité, blocs
const FEED = 60;                    // lignes gardées dans chaque tableau
const CONSOLE_MAX = 400;
const REDUCED = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export const MINER_COLORS = ['#00d2ff', '#a855f7', '#f59e0b', '#ec4899', '#22c55e', '#facc15', '#60a5fa', '#fb7185'];
const ASIC_COLORS = ['#00d2ff', '#a855f7', '#ec4899', '#facc15'];
// Couleurs de texte : mêmes teintes, assez contrastées pour le texte (AA) dans chaque thème.
const TEXT_DARK = ['#00d2ff', '#c084fc', '#f59e0b', '#f472b6', '#22c55e', '#facc15', '#60a5fa', '#fb7185'];
const TEXT_LIGHT = ['#0369a1', '#7e22ce', '#9a3412', '#be185d', '#15803d', '#854d0e', '#1d4ed8', '#be123c'];
const ASIC_TEXT = { dark: ['#00d2ff', '#c084fc', '#f472b6', '#facc15'], light: ['#0369a1', '#7e22ce', '#be185d', '#854d0e'] };
const isLight = () => document.documentElement.dataset.theme === 'light';
export function textColor(i) {
  const pal = isLight() ? TEXT_LIGHT : TEXT_DARK;
  return pal[i % pal.length];
}
const PERIODS = [['24h', '24 h'], ['7d', '7 jours'], ['30d', '30 jours'], ['all', 'Depuis le début']];
const tfmt = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
const dfmt = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
const dayfmt = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short' });

function badge(text, cls = '') {
  return h('span', { class: `badge ${cls}` }, text);
}

function sub(title, right, value, foot, cls = '') {
  return h('div', { class: `subcard ${cls}` },
    h('div', { class: 'metric-title' }, h('span', {}, title), right ? h('span', { class: 'metric-tag mono' }, right) : null),
    h('div', { class: 'metric-big mono' }, value),
    foot ? h('div', { class: 'metric-sub mono' }, foot) : null);
}

export class DetailPage {
  /**
   * @param {object} o
   * @param {boolean} o.withConsole  console des logs (onglet d'un mineur)
   * @param {function} o.names       id -> nom du mineur
   * @param {function} o.pools       liste des pools
   */
  constructor(o) {
    this.o = o;
    this.query = null;
    this.paused = false;
    this.timers = [];
    this.reset();
    this.build();
  }

  reset() {
    this.seq = 0;
    this.offset = 0;                 // horloge du serveur - horloge du navigateur (s)
    this.bars = [];
    this.made = [];
    this.sent = [];
    this.count = { made: 0, sent: 0, rej: 0 };
    this.vardiff = {};
    this.notify = {};
    this.hover = null;
    this.hit = [];
    this.minerIdx = new Map();
    this.logs = [];
    this.stats = null;
    this.eco = null;
    this.blocks = [];
  }

  // ---------- construction ----------
  build() {
    this.el = {};
    const e = this.el;
    // bandeau mining.notify
    e.job = h('span', { class: 'job-pill mono' }, '—');
    e.stripRight = h('span', { class: 'strip-right mono' });
    e.strip = h('section', { class: 'notify-strip panel mono', 'aria-label': 'Travail en cours' },
      h('span', { class: 'notify-tag' }, '📡 mining.notify'), h('span', { class: 'muted' }, 'Job actif :'), e.job, e.stripRight);

    // visualiseur
    e.kMade = h('span', {}, '0');
    e.kSent = h('span', {}, '0');
    e.kRate = h('span', {}, '0,0 %');
    e.kRateSub = h('span', {}, '');
    e.kLast = h('span', {}, '—');
    e.kLastSub = h('span', {}, '—');
    e.kLastBadge = badge('En attente', 'badge-muted');
    e.legend = h('div', { class: 'viz-legend' });
    e.canvas = h('canvas', { class: 'viz-canvas', role: 'img', 'aria-label': 'Résolutions ASIC des 90 dernières secondes' });
    e.tip = h('div', { class: 'viz-tip mono hidden', role: 'status' });
    e.toast = h('div', { class: 'viz-toast mono hidden', 'aria-hidden': 'true' });
    e.box = h('div', { class: 'viz-box' }, e.canvas, e.tip, e.toast);
    e.madeCount = badge('0', 'badge-cyan mono');
    e.sentCount = badge('0', 'badge-glow mono');
    e.rejChips = h('span', { class: 'rej-chips' });
    e.madeBody = h('tbody');
    e.sentBody = h('tbody');
    e.whoHead = h('th', { scope: 'col' }, 'ASIC');
    const vizTitle = h('h2', { class: 'viz-title' }, 'Visualiseur des Résolutions ASIC en Temps Réel (Diffs faites vs Diffs envoyées)');
    e.viz = h('section', { class: 'panel viz-card', 'aria-label': 'Visualiseur des résolutions ASIC' },
      vizTitle,
      h('p', { class: 'muted viz-intro' }, '90 dernières secondes de résolutions ', h('code', {}, 'asic_result'),
        ', placées à leur heure réelle (échelle logarithmique). Au-dessus du seuil Vardiff, la share est transmise via ',
        h('code', { class: 'ok-code' }, 'mining.submit'), '.'),
      e.legend,
      h('div', { class: 'viz-kpis' },
        sub('Diffs faites (locales)', 'asic_result', e.kMade, 'Total résolutions ASIC reçues', 'k-made'),
        sub('Diffs envoyées (> Vardiff)', 'mining.submit', e.kSent, 'Shares transmises à la pool', 'k-sent'),
        sub('Taux d\'envoi', 'envoyées / faites', e.kRate, e.kRateSub, 'k-rate'),
        h('div', { class: 'subcard k-last' },
          h('div', { class: 'metric-title' }, h('span', {}, 'Dernière résolution'), e.kLastBadge),
          h('div', { class: 'metric-big mono' }, e.kLast), h('div', { class: 'metric-sub mono' }, e.kLastSub))),
      e.box,
      h('div', { class: 'viz-tables' },
        h('div', { class: 'feed-box' },
          h('div', { class: 'feed-head' }, h('h3', {}, '🔍 Dernières Diffs faites (ASIC)'), e.madeCount),
          h('div', { class: 'feed-scroll', tabindex: '0', role: 'region', 'aria-label': 'Dernières résolutions ASIC' }, h('table', { class: 'compact-table' },
            h('caption', { class: 'sr-only' }, 'Dernières résolutions ASIC'),
            h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Heure'), e.whoHead, h('th', { scope: 'col' }, 'Nonce'),
              h('th', { scope: 'col' }, 'Diff'), h('th', { scope: 'col' }, 'Statut'))), e.madeBody))),
        h('div', { class: 'feed-box sent' },
          h('div', { class: 'feed-head' }, h('h3', {}, '🚀 Shares envoyées à la Pool'), h('span', {}, e.rejChips, ' ', e.sentCount)),
          h('div', { class: 'feed-scroll', tabindex: '0', role: 'region', 'aria-label': 'Shares envoyées à la pool' }, h('table', { class: 'compact-table' },
            h('caption', { class: 'sr-only' }, 'Shares envoyées à la pool'),
            h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Heure'), h('th', { scope: 'col' }, 'Nonce'),
              h('th', { scope: 'col' }, 'Diff vs Vardiff'), h('th', { scope: 'col' }, 'Statut & latence'))), e.sentBody)))));

    // bloc du pool
    e.poolTitle = h('div', { class: 'pool-title' });
    e.poolKpis = h('div', { class: 'pool-kpis' });
    e.hours = h('div', { class: 'hour-bars', role: 'img' });
    e.rejects = h('span', { class: 'rej-chips' });
    e.pool = h('section', { class: 'panel pool-block', 'aria-label': 'Pool' },
      h('div', { class: 'card-head' }, e.poolTitle,
        h('button', { class: 'btn btn-small', type: 'button', onclick: () => this.refreshSlow(true) }, '↻ Rafraîchir')),
      e.poolErr = h('p', { class: 'error hidden', role: 'status' }),
      e.offchain = h('div', { class: 'offchain-row hidden' }),
      e.poolKpis,
      e.poolExtra = h('div', { class: 'pool-extra-row hidden' }),
      h('div', { class: 'hour-row' }, h('span', { class: 'hour-label' }, h('span', { class: 'dot dot-ok', 'aria-hidden': 'true' }),
        h('strong', {}, 'Meilleure share par heure · 24h'), h('span', { class: 'muted mono' }, ' (historique local)')), e.hours),
      h('p', { class: 'muted rej-row' }, 'Rejets 24h par motif : ', e.rejects));

    // rentabilité
    e.ecoSince = h('span', { class: 'muted mono eco-since' });
    e.ecoPeriod = h('select', { 'aria-label': 'Période de la rentabilité' },
      PERIODS.map(([v, l]) => h('option', { value: v }, l)));
    e.ecoPeriod.value = 'all';
    e.ecoPeriod.addEventListener('change', () => this.loadEco());
    e.kwh = h('input', { class: 'kwh-input mono', inputmode: 'decimal', 'aria-label': 'Prix du kWh en euros', size: 7 });
    e.kwh.addEventListener('change', () => this.saveSettings({ kwh_price: e.kwh.value }));
    e.prices = h('input', { type: 'checkbox', id: `prices-${Math.random().toString(36).slice(2, 8)}` });
    e.prices.addEventListener('change', () => this.saveSettings({ prices_enabled: e.prices.checked }));
    e.ecoKpis = h('div', { class: 'eco-kpis' });
    e.ecoBody = h('tbody');
    e.ecoFirst = h('th', { scope: 'col' }, 'Asset');
    e.ecoCount = badge('', 'badge-muted mono');
    e.ecoSummary = h('summary', { class: 'eco-summary mono' }, 'Détail ', e.ecoCount,
      h('span', { class: 'muted' }, ' blocs · coins gagnés · cours · énergie · résultat · espérance'));
    e.eco = h('section', { class: 'panel eco-block', 'aria-label': 'Rentabilité et espérance' },
      h('div', { class: 'card-head' },
        h('h2', { class: 'eco-title' }, '💶 Rentabilité & espérance ', e.ecoSince),
        h('div', { class: 'eco-controls' },
          h('label', { class: 'inline' }, h('span', { class: 'ctl-label' }, 'Période'), e.ecoPeriod),
          h('label', { class: 'inline' }, h('span', { class: 'ctl-label' }, 'Électricité'), e.kwh, h('span', { class: 'ctl-label' }, '€/kWh')),
          h('label', { class: 'inline check', for: e.prices.id }, e.prices, h('span', {}, 'Cours en ligne (CoinPaprika)')))),
      e.ecoKpis,
      h('details', { class: 'eco-details' }, e.ecoSummary,
        h('div', { class: 'table-wrap', tabindex: '0', role: 'region', 'aria-label': 'Rentabilité détaillée' }, h('table', { class: 'data-table eco-table' },
          h('caption', { class: 'sr-only' }, 'Rentabilité détaillée'),
          h('thead', {}, h('tr', {}, e.ecoFirst, ...['Blocs', 'Coins gagnés', 'Cours', 'Valeur', 'Énergie', 'Coût élec.', 'Résultat',
            'Temps moyen / bloc', 'P(bloc 24 h)', 'Attendu / jour'].map((t) => h('th', { scope: 'col' }, t)))), e.ecoBody))),
      h('p', { class: 'muted foot-note' }, 'Gains valorisés au cours ', h('strong', {}, 'actuel'),
        ' (CoinPaprika, EUR, seulement si vous l\'activez), pas au cours du jour du bloc. Énergie mesurée par l\'historique du cockpit (puissance AxeOS). '
        + 'L\'espérance suppose le hashrate actuel et la difficulté réseau du moment : c\'est une moyenne, l\'écart réel peut être grand (loi exponentielle). '
        + 'Un bloc compté ici est une share au-dessus de la difficulté réseau, acceptée par la pool : le cockpit ne vérifie pas la chaîne.'));

    // blocs trouvés
    e.blkCount = badge('0', 'badge-amber mono');
    e.blkFilter = h('select', { 'aria-label': 'Filtrer les blocs par pool' });
    e.blkFilter.addEventListener('change', () => this.renderBlocks());
    e.blkBody = h('tbody');
    e.blkWho = h('th', { scope: 'col' }, 'Mineur');
    e.blocksEl = h('section', { class: 'panel blocks-block', 'aria-label': 'Blocs trouvés' },
      h('div', { class: 'card-head' }, h('h2', {}, '🏆 Blocs trouvés ', e.blkCount),
        h('label', { class: 'inline' }, h('span', { class: 'ctl-label' }, 'Pool'), e.blkFilter)),
      h('div', { class: 'table-wrap', tabindex: '0', role: 'region', 'aria-label': 'Tableau des blocs trouvés' }, h('table', { class: 'data-table' },
        h('caption', { class: 'sr-only' }, 'Blocs trouvés'),
        h('thead', {}, h('tr', {}, ...['Date', 'Pool (au moment du bloc)', 'Coin'].map((t) => h('th', { scope: 'col' }, t)), e.blkWho,
          ...['Diff share', 'Diff réseau', 'Statut', 'Récompense', 'Source'].map((t) => h('th', { scope: 'col' }, t)))),
        e.blkBody)));

    // console
    if (this.o.withConsole) {
      e.cons = h('div', { class: 'console-box mono', role: 'log', 'aria-live': 'off', tabindex: '0' });
      this.filter = 'all';
      const fbtn = (key, label) => h('button', {
        class: 'btn btn-small', type: 'button', 'data-filter': key, 'aria-pressed': String(key === 'all'),
        onclick: () => { this.filter = key; this.renderConsole(true); },
      }, label);
      e.consFilters = h('div', { class: 'period', role: 'group', 'aria-label': 'Filtre de la console' },
        fbtn('all', 'Tous'), fbtn('shares', 'Shares'), fbtn('stratum', 'Stratum'), fbtn('power', 'Power'),
        h('button', { class: 'btn btn-small', type: 'button', onclick: () => this.clearConsole() }, 'Vider'));
      e.console = h('section', { class: 'panel console-block', 'aria-label': 'Console des logs AxeOS' },
        h('div', { class: 'card-head' }, h('h2', {}, h('span', { class: 'dot dot-warm', 'aria-hidden': 'true' }),
          'Console de Logs AxeOS en Temps Réel ', h('span', { class: 'muted mono' }, '(/api/ws)')), e.consFilters),
        e.cons);
    }
    this.root = h('div', { class: 'detail' }, e.strip, e.viz, e.pool, e.eco, e.blocksEl, e.console || null);

    // canvas : taille suivie, survol
    this.ctx = e.canvas.getContext('2d');
    this.size = { w: 0, h: 0 };
    if (window.ResizeObserver) new ResizeObserver(() => this.resize()).observe(e.box);
    e.canvas.addEventListener('mousemove', (ev) => this.onHover(ev.clientX, ev.clientY));
    e.canvas.addEventListener('mouseleave', () => { this.hover = null; e.tip.classList.add('hidden'); });
  }

  // ---------- portée ----------
  /** scope : { query, kind, miners: [{id, name}], title, vardiff } */
  setScope(scope) {
    const same = this.query === scope.query;
    this.scope = scope;
    scope.miners.forEach((m, i) => { if (!this.minerIdx.has(m.id)) this.minerIdx.set(m.id, i); });
    if (same) return;
    this.query = scope.query;
    this.reset();
    scope.miners.forEach((m, i) => this.minerIdx.set(m.id, i));
    this.el.whoHead.textContent = scope.kind === 'miner' ? 'ASIC' : 'Mineur · ASIC';
    this.el.blkWho.hidden = scope.kind === 'miner';
    this.el.ecoFirst.textContent = scope.kind === 'miner' ? 'Asset' : 'Mineur';
    this.renderLegend();
    this.renderAll();
    this.start();
  }

  start() {
    this.stop();
    this.tickLive();
    this.refreshSlow();
    this.timers.push(setInterval(() => this.tickLive(), LIVE_MS));
    this.timers.push(setInterval(() => this.refreshSlow(), SLOW_MS));
    this.timers.push(setInterval(() => this.renderLastShare(), 1000));
    if (!this.raf) this.loop();
  }

  stop() {
    this.timers.forEach(clearInterval);
    this.timers = [];
  }

  setPaused(p) {
    this.paused = p;
    announce(p ? 'Suivi en direct en pause.' : 'Suivi en direct repris.');
  }

  loop() {
    const frame = () => {
      this.raf = null;
      if (!this.root.isConnected || this.root.closest('[hidden]')) return;
      this.draw();
      this.raf = REDUCED ? null : requestAnimationFrame(frame);
    };
    this.raf = requestAnimationFrame(frame);
    if (REDUCED) this.timers.push(setInterval(() => this.draw(), 1000));
  }

  resume() {
    if (!this.raf) this.loop();
  }

  nowServer() {
    return Date.now() / 1000 + this.offset;
  }

  // ---------- flux en direct ----------
  async tickLive() {
    if (this.paused || this.busy || !this.query) return;
    if (this.root.closest('[hidden]')) return;
    this.busy = true;
    const q = this.query;
    try {
      const r = await api(`/api/live?${q}&since=${this.seq}${this.o.withConsole ? '&logs=1' : ''}`);
      if (q !== this.query) return;
      this.offset = r.now - Date.now() / 1000;
      if (r.seq < this.seq) this.reset();     // le cockpit a redémarré
      this.seq = r.seq;
      this.liveState = r.miners;
      for (const ev of r.events) this.onEvent(ev);
      this.renderKpis();
      this.renderTables();
      this.renderStrip();
      if (this.o.withConsole) this.renderConsole();
      this.resume();
    } catch {
      // nouvel essai à la seconde suivante
    } finally {
      this.busy = false;
    }
  }

  minerName(id) {
    const m = this.scope.miners.find((x) => x.id === id);
    return m ? m.name : id;
  }

  colorOf(b) {
    if (this.scope.kind === 'miner') return ASIC_COLORS[b.asic % ASIC_COLORS.length];
    return MINER_COLORS[(this.minerIdx.get(b.miner) || 0) % MINER_COLORS.length];
  }

  textOf(b) {
    if (this.scope.kind === 'miner') {
      const pal = ASIC_TEXT[isLight() ? 'light' : 'dark'];
      return pal[b.asic % pal.length];
    }
    return textColor(this.minerIdx.get(b.miner) || 0);
  }

  onEvent(ev) {
    switch (ev.type) {
      case 'res': {
        const vd = ev.vardiff || this.vardiff[ev.miner] || 0;
        if (ev.vardiff) this.vardiff[ev.miner] = ev.vardiff;
        const b = { t: ev.t, miner: ev.miner, asic: ev.asic, nonce: ev.nonce, diff: ev.diff, vardiff: vd,
          sent: vd > 0 && ev.diff >= vd, accepted: false, rejected: false, reason: null, latency: null };
        this.count.made += 1;
        this.bars.push(b);
        this.made.unshift(b);
        if (this.made.length > FEED) this.made.pop();
        if (b.sent) this.markSent(b);
        break;
      }
      case 'submit': {
        let b = this.bars.find((x) => x.miner === ev.miner && x.nonce === ev.nonce);
        if (!b) {
          b = { t: ev.t, miner: ev.miner, asic: 0, nonce: ev.nonce, diff: ev.diff || 0, vardiff: this.vardiff[ev.miner] || 0,
            sent: true, accepted: false, rejected: false, reason: null, latency: null, ghost: true };
        }
        if (!this.sent.includes(b)) { b.sent = true; this.markSent(b); }
        break;
      }
      case 'result': {
        const b = this.sent.find((x) => x.miner === ev.miner && x.nonce === ev.nonce);
        if (b) {
          b.accepted = ev.accepted;
          b.rejected = !ev.accepted;
          b.reason = ev.reason;
          b.latency = ev.latency_ms;
        }
        if (!ev.accepted) this.count.rej += 1;
        if (ev.block) this.showToast(`🎉 BLOC ! share ${fmtDiff(ev.diff)} ≥ difficulté réseau`, 8000);
        break;
      }
      case 'notify':
        this.notify[ev.miner] = { job: ev.job, net: ev.net_diff, merkle: ev.merkle, at: ev.t };
        this.el.strip.classList.remove('flash');
        void this.el.strip.offsetWidth;          // relance l'animation
        if (!REDUCED) this.el.strip.classList.add('flash');
        break;
      case 'vardiff':
        this.vardiff[ev.miner] = ev.value;
        break;
      case 'log':
        this.logs.push(ev);
        if (this.logs.length > CONSOLE_MAX) this.logs.splice(0, this.logs.length - CONSOLE_MAX);
        break;
      default:
        break;
    }
  }

  markSent(b) {
    this.count.sent += 1;
    this.sent.unshift(b);
    if (this.sent.length > FEED) this.sent.pop();
    if (this.nowServer() - b.t < 5) this.showToast(`✓ Share envoyée : diff ${fmtDiff(b.diff)} (> ${nf0.format(b.vardiff)})`);
  }

  showToast(text, ms = 2400) {
    const t = this.el.toast;
    t.textContent = text;
    t.classList.remove('hidden');
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => t.classList.add('hidden'), ms);
  }

  resetCounters() {
    this.bars = [];
    this.made = [];
    this.sent = [];
    this.count = { made: 0, sent: 0, rej: 0 };
    this.renderKpis();
    this.renderTables();
    announce('Compteurs et tableaux de résolutions remis à zéro.');
  }

  clearConsole() {
    this.logs = [];
    if (this.el.cons) this.renderConsole(true);
  }

  // ---------- rendu : visualiseur ----------
  renderLegend() {
    const items = this.scope.kind === 'miner'
      ? [['ASIC #0', ASIC_COLORS[0]], ['ASIC #1', ASIC_COLORS[1]]]
      : this.scope.miners.map((m, i) => [m.name, MINER_COLORS[i % MINER_COLORS.length]]);
    const sw = (label, color, cls = '') => {
      const s = h('span', { class: `sw ${cls}`, 'aria-hidden': 'true' });
      s.style.setProperty('--sw', color);
      return h('span', { class: 'lg' }, s, label);
    };
    fill(this.el.legend, items.map(([l, c]) => sw(l, c)), sw('Share acceptée', '#10b981', 'glow'),
      sw('Share rejetée', '#ef4444'), h('span', { class: 'lg lg-vd' }, h('span', { class: 'dash', 'aria-hidden': 'true' }), 'Seuil Vardiff'));
  }

  currentVardiff() {
    const v = Object.values(this.vardiff).filter(Boolean);
    return v.length ? Math.max(...v) : 0;
  }

  renderKpis() {
    const e = this.el;
    e.kMade.textContent = nf0.format(this.count.made);
    e.kSent.textContent = nf0.format(this.count.sent);
    const rate = this.count.made ? (this.count.sent / this.count.made) * 100 : 0;
    e.kRate.textContent = `${nf1.format(rate)} %`;
    const vd = this.currentVardiff();
    e.kRateSub.textContent = vd ? `Attendu ≈ ${nf1.format((256 / vd) * 100)} % (256 / ${nf0.format(vd)})` : 'Attendu ≈ seuil puce / vardiff';
    e.madeCount.textContent = nf0.format(this.count.made);
    e.sentCount.textContent = nf0.format(this.count.sent);
    e.rejChips.textContent = `${nf0.format(this.count.rej)} rejet${this.count.rej > 1 ? 's' : ''}`;
    e.rejChips.className = `badge mono ${this.count.rej ? 'badge-red' : 'badge-muted'}`;
    const last = this.made[0];
    if (!last) {
      e.kLast.textContent = '—';
      e.kLastSub.textContent = this.scope && this.scope.kind === 'miner' ? 'ASIC #— · Nonce —' : 'Mineur — · Nonce —';
      e.kLastBadge.className = 'badge badge-muted';
      e.kLastBadge.textContent = 'En attente';
      return;
    }
    e.kLast.textContent = `${fmtDiff(last.diff)} / ${nf0.format(last.vardiff)}`;
    e.kLast.style.setProperty('color', last.sent ? (last.rejected ? 'var(--loss)' : 'var(--emerald)') : this.textOf(last));
    e.kLastSub.textContent = `${this.who(last)} · Nonce ${last.nonce}`;
    e.kLastBadge.className = `badge ${last.sent ? (last.rejected ? 'badge-red' : 'badge-glow') : 'badge-muted'}`;
    e.kLastBadge.textContent = last.sent ? (last.rejected ? 'Rejetée par la pool' : 'Envoyée à la pool') : 'Sous le Vardiff';
  }

  who(b) {
    return this.scope.kind === 'miner' ? `ASIC #${b.asic}` : `${this.minerName(b.miner)} · #${b.asic}`;
  }

  renderTables() {
    const e = this.el;
    const t = (s) => tfmt.format(new Date((s - this.offset) * 1000));
    if (!this.made.length) {
      fill(e.madeBody, h('tr', {}, h('td', { colspan: '5', class: 'empty-row' }, 'En attente de résolutions ASIC…')));
    } else {
      fill(e.madeBody, this.made.slice(0, 30).map((b) => {
        const who = h('td', { class: 'who' }, this.who(b));
        who.style.setProperty('color', this.textOf(b));
        return h('tr', { class: b.sent ? 'row-sent' : '' }, h('td', { class: 'dim' }, t(b.t)), who, h('td', {}, b.nonce),
          h('td', { class: b.sent ? 'strong ok' : 'strong' }, fmtDiff(b.diff)),
          h('td', {}, badge(b.sent ? 'Envoyée' : 'Local', b.sent ? 'badge-glow' : 'badge-muted')));
      }));
    }
    if (!this.sent.length) {
      fill(e.sentBody, h('tr', {}, h('td', { colspan: '4', class: 'empty-row' }, 'En attente d\'une share > Vardiff…')));
    } else {
      fill(e.sentBody, this.sent.slice(0, 30).map((b) => {
        const lat = b.latency ? ` · ${nf0.format(b.latency)} ms` : '';
        const st = b.rejected ? badge(`✕ rejetée${lat}`, 'badge-red') : b.accepted ? badge(`✓ acceptée${lat}`, 'badge-glow') : badge('⏳ soumise', 'badge-amber');
        return h('tr', { class: b.rejected ? 'row-rejected' : 'row-sent' }, h('td', { class: 'dim' }, t(b.t)),
          h('td', {}, this.scope.kind === 'miner' ? b.nonce : `${this.minerName(b.miner)} · ${b.nonce}`),
          h('td', {}, h('strong', { class: b.rejected ? 'ko' : 'ok' }, fmtDiff(b.diff)), h('span', { class: 'dim' }, ` / ${nf0.format(b.vardiff)}`)),
          h('td', {}, st, b.rejected && b.reason ? h('div', { class: 'reason' }, b.reason) : null));
      }));
    }
  }

  resize() {
    const r = this.el.box.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.size = { w: r.width, h: r.height };
    this.el.canvas.width = Math.max(1, Math.floor(r.width * dpr));
    this.el.canvas.height = Math.max(1, Math.floor(r.height * dpr));
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.draw();
  }

  draw() {
    const { w, h: H } = this.size;
    const c = this.ctx;
    if (w <= 0 || H <= 0) return;
    const cs = getComputedStyle(this.root);
    const grid = cs.getPropertyValue('--viz-grid').trim() || 'rgba(30,41,59,.6)';
    const ink = cs.getPropertyValue('--muted').trim() || '#64748b';
    c.clearRect(0, 0, w, H);
    const pad = { t: 24, b: 22, l: 56, r: 14 };
    const pw = Math.max(10, w - pad.l - pad.r);
    const ph = Math.max(10, H - pad.t - pad.b);
    const now = this.nowServer();
    while (this.bars.length && this.bars[0].t < now - WINDOW_MS / 1000 - 2) this.bars.shift();
    const vd = this.currentVardiff() || 1024;
    const maxDiff = this.bars.reduce((m, b) => Math.max(m, b.diff), 0);
    const minVal = 100;
    const maxVal = Math.max(vd * 8, maxDiff * 1.25, 10000);
    const lo = Math.log10(minVal);
    const hi = Math.log10(maxVal);
    const y = (d) => pad.t + ph * (1 - Math.max(0.03, Math.min(0.98, (Math.log10(Math.max(minVal, d)) - lo) / Math.max(0.001, hi - lo))));
    c.font = '600 10px ui-monospace, monospace';
    c.textAlign = 'right';
    for (const tk of [200, 1000, 5000, 20000, 100000, 1e6, 1e7, 1e8, 1e9]) {
      if (tk < minVal || tk > maxVal) continue;
      c.strokeStyle = grid;
      c.lineWidth = 1;
      c.beginPath();
      c.moveTo(pad.l, y(tk));
      c.lineTo(w - pad.r, y(tk));
      c.stroke();
      c.fillStyle = ink;
      c.fillText(fmtDiff(tk), pad.l - 7, y(tk) + 3);
    }
    const pxs = pw / (WINDOW_MS / 1000);
    c.textAlign = 'center';
    for (let s = 15; s < WINDOW_MS / 1000; s += 15) {
      const x = pad.l + pw - s * pxs;
      c.strokeStyle = grid;
      c.beginPath();
      c.moveTo(x, pad.t);
      c.lineTo(x, pad.t + ph);
      c.stroke();
      c.fillStyle = ink;
      c.fillText(`-${s}s`, x, H - 6);
    }
    const bw = Math.max(3, Math.min(8, 0.6 * pxs));
    this.hit = [];
    c.save();
    c.beginPath();
    c.rect(pad.l, 0, pw, pad.t + ph);
    c.clip();
    for (const b of this.bars) {
      const x = pad.l + pw - (now - b.t) * pxs - bw;
      if (x + bw < pad.l) continue;
      const full = Math.max(4, pad.t + ph - y(b.diff));
      const grow = REDUCED ? 1 : Math.min(1, Math.max(0, (now - b.t) / 0.22));
      const bh = Math.max(1, full * (1 - (1 - grow) ** 3));
      const top = pad.t + ph - bh;
      this.hit.push({ x, y: top, w: bw, h: bh, b });
      c.save();
      if (b.sent) {
        const col = b.rejected ? '#ef4444' : b.accepted ? '#10b981' : '#f7931a';
        c.fillStyle = col;
        c.shadowColor = col;
        c.shadowBlur = b === this.hover ? 18 : 11;
      } else {
        c.fillStyle = this.colorOf(b);
        c.globalAlpha = b === this.hover ? 1 : 0.82;
      }
      c.fillRect(x, top, bw, bh);
      if (b === this.hover) {
        c.shadowBlur = 0;
        c.strokeStyle = '#ffffff';
        c.lineWidth = 1.5;
        c.strokeRect(x - 0.5, top - 0.5, bw + 1, bh + 1);
      }
      c.restore();
    }
    c.restore();
    const vreal = this.currentVardiff();
    if (vreal) {
      const vy = y(vreal);
      c.save();
      c.strokeStyle = '#f7931a';
      c.lineWidth = 1.8;
      c.setLineDash([7, 5]);
      c.beginPath();
      c.moveTo(pad.l, vy);
      c.lineTo(w - pad.r, vy);
      c.stroke();
      c.setLineDash([]);
      const label = `VARDIFF : ${nf0.format(vreal)}`;
      c.font = '700 11px ui-monospace, monospace';
      c.textAlign = 'left';
      const tw = c.measureText(label).width + 14;
      const ly = Math.max(4, vy - 21);
      c.fillStyle = 'rgba(247,147,26,0.2)';
      c.strokeStyle = '#f7931a';
      c.lineWidth = 1;
      c.fillRect(pad.l + 6, ly, tw, 17);
      c.strokeRect(pad.l + 6, ly, tw, 17);
      c.fillStyle = '#f7931a';
      c.fillText(label, pad.l + 13, ly + 12);
      c.restore();
    }
    c.fillStyle = ink;
    c.textAlign = 'left';
    c.fillText(`-${WINDOW_MS / 1000}s`, pad.l, H - 6);
    c.textAlign = 'right';
    c.fillText('maintenant', w - pad.r, H - 6);
  }

  onHover(cx, cy) {
    const r = this.el.box.getBoundingClientRect();
    const mx = cx - r.left;
    const my = cy - r.top;
    const found = [...this.hit].reverse().find((k) => mx >= k.x - 2 && mx <= k.x + k.w + 2 && my >= 16 && my <= r.height - 16);
    const tip = this.el.tip;
    if (!found) {
      this.hover = null;
      tip.classList.add('hidden');
      return;
    }
    const b = found.b;
    this.hover = b;
    const status = b.sent ? (b.rejected ? `✕ Rejetée${b.reason ? ` : ${b.reason}` : ''}` : b.accepted ? '✓ Acceptée par la pool' : '⏳ Soumise, en attente')
      : 'Ignorée localement (< Vardiff)';
    const head = h('div', { class: 'tip-head' }, `${this.who(b)} · ${tfmt.format(new Date((b.t - this.offset) * 1000))}`);
    head.style.setProperty('color', this.textOf(b));
    fill(tip, head, h('div', {}, 'Nonce : ', h('strong', {}, b.nonce)), h('div', {}, 'Diff obtenue : ', h('strong', {}, fmtDiff(b.diff))),
      h('div', {}, 'Seuil Vardiff : ', h('strong', { class: 'amber' }, nf0.format(b.vardiff))),
      b.latency ? h('div', {}, 'Latence : ', h('strong', {}, `${nf0.format(b.latency)} ms`)) : null,
      h('div', { class: b.sent ? (b.rejected ? 'ko' : 'ok') : 'dim' }, status));
    tip.classList.remove('hidden');
    const tw = tip.offsetWidth || 210;
    const th = tip.offsetHeight || 100;
    let tx = mx + 14;
    if (tx + tw > r.width - 8) tx = mx - tw - 14;
    tip.style.setProperty('left', `${Math.max(8, tx)}px`);
    tip.style.setProperty('top', `${Math.max(8, Math.min(r.height - th - 8, my - th / 2))}px`);
  }

  // ---------- bandeau ----------
  renderStrip() {
    const ids = this.scope.miners.map((m) => m.id);
    const ls = this.liveState || {};
    const states = ids.map((id) => ls[id]).filter(Boolean);
    const first = states.find((s) => s.job) || states[0] || {};
    const jobs = new Set(states.map((s) => s.job).filter(Boolean));
    this.el.job.textContent = jobs.size > 1 ? `${jobs.size} jobs` : (first.job || '—');
    const nets = states.map((s) => s.net_diff).filter(Boolean);
    const vd = this.currentVardiff() || Math.max(0, ...states.map((s) => s.vardiff || 0));
    const lat = states.map((s) => s.latency_ms).filter(Number.isFinite);
    const connected = states.filter((s) => s.connected).length;
    fill(this.el.stripRight,
      this.scope.poolLabel ? [h('span', { class: 'muted' }, 'Pool : '), h('strong', {}, this.scope.poolLabel), ' • '] : null,
      h('span', { class: 'muted' }, 'Merkle : '), h('strong', { class: 'cyan' }, first.merkle ?? '—'), ' • ',
      h('span', { class: 'muted' }, 'Diff réseau : '), h('strong', {}, nets.length ? fmtDiff(Math.max(...nets)) : '—'), ' • ',
      h('span', { class: 'muted' }, 'Latence : '), h('strong', { class: 'cyan' }, lat.length ? `${nf0.format(lat.reduce((a, b) => a + b, 0) / lat.length)} ms` : '—'), ' • ',
      h('span', { class: 'muted' }, 'Seuil Vardiff : '), h('strong', { class: 'amber' }, vd ? nf0.format(vd) : '—'), ' • ',
      h('span', { class: connected === ids.length && ids.length ? 'ok' : 'ko' }, `● logs ${connected}/${ids.length}`));
    const err = states.find((s) => !s.connected && s.error);
    this.el.strip.title = err ? `Flux de logs : ${err.error}` : '';
  }

  // ---------- bloc du pool, rentabilité, blocs ----------
  async refreshSlow(force = false) {
    if (!this.query || this.root.closest('[hidden]')) return;
    const q = this.query;
    const [ps, blk] = await Promise.allSettled([api(`/api/poolstats?${q}${force ? '&refresh=1' : ''}`), api(`/api/blocks?${q}`)]);
    if (q !== this.query) return;
    if (ps.status === 'fulfilled') { this.stats = ps.value; this.renderPool(); }
    if (blk.status === 'fulfilled') { this.blocks = blk.value.blocks; this.renderBlocks(); }
    this.loadEco();
  }

  renderPool() {
    const s = this.stats;
    const e = this.el;
    const sc = this.scope;
    const x = s && s.external;
    const d = (x && x.data) || {};
    let srcBadge = badge('Télémétrie locale', 'badge-muted mono');
    if (x) {
      srcBadge = x.error ? badge('Erreur pool', 'badge-red mono') : badge(x.cached ? 'Cache 60s' : 'Direct', x.cached ? 'badge-muted mono' : 'badge-glow mono');
    }
    fill(e.poolTitle, h('h2', {}, sc.poolTitle || sc.title), sc.poolBadges ? sc.poolBadges.map((b) => b.cloneNode(true)) : null, srcBadge,
      x ? h('span', { class: 'muted mono src-note' }, `Stats ${x.label} · ${x.host || ''}`) : null);
    e.poolErr.textContent = x && x.error ? `${x.error} Les valeurs affichées sont celles mesurées par le cockpit.` : '';
    e.poolErr.classList.toggle('hidden', !(x && x.error));
    this.renderOffchain(d.offchain);
    const extras = [...(d.workers !== null && d.workers !== undefined ? [{ label: 'Workers', value: d.workers }] : []),
      ...(d.best_share ? [{ label: 'Meilleure share (pool)', value: fmtDiff(d.best_share) }] : []), ...(d.extra || [])];
    fill(e.poolExtra, extras.map((it) => h('span', { class: 'chip' }, h('span', { class: 'muted' }, `${it.label} : `),
      h('strong', { class: 'mono' }, typeof it.value === 'number' ? (Math.abs(it.value) >= 1e4 ? fmtDiff(it.value) : String(it.value).replace('.', ',')) : String(it.value)))));
    e.poolExtra.classList.toggle('hidden', !extras.length);
    if (!s) return;
    const pct = s.best_24h && s.net_diff ? (s.best_24h / s.net_diff) * 100 : null;
    const prog = h('span', { class: 'progress', 'aria-hidden': 'true' }, h('span', { class: 'progress-fill' }));
    prog.firstChild.style.setProperty('width', `${Math.min(100, pct || 0).toFixed(2)}%`);
    e.lastShare = h('span', {}, '—');
    e.lastShareSub = h('span', {}, '');
    fill(e.poolKpis,
      sub('Meilleure share 24h', 'historique', s.best_24h ? fmtDiff(s.best_24h) : '—',
        `${nf0.format(s.accepted_24h)} acceptée${s.accepted_24h > 1 ? 's' : ''} · ${nf0.format(s.rejected_24h)} rejetée${s.rejected_24h > 1 ? 's' : ''} · 24h`, 'glow'),
      h('div', { class: 'subcard' },
        h('div', { class: 'metric-title' }, h('span', {}, 'Difficulté réseau'), h('span', { class: 'metric-tag mono cyan' },
          pct !== null ? `${pct < 0.01 ? '< 0,01' : nf1.format(pct)} %` : '—')),
        h('div', { class: 'metric-big mono' }, s.net_diff ? fmtDiff(s.net_diff) : '—'), prog),
      sub('Best ever', 'record', s.best_ever ? fmtDiff(s.best_ever) : '—', x && !x.error ? `Record ${x.label} / local` : 'Record local (historique)', 'amber'),
      sub('Hashrate', x && d.hashrate_1h ? `1h / 24h · ${x.label}` : '1h / 24h', fmtHashrate(d.hashrate_1h || s.hashrate_1h),
        `Moy. 24h : ${fmtHashrate(d.hashrate_24h || s.hashrate_24h)}`),
      h('div', { class: 'subcard' }, h('div', { class: 'metric-title' }, h('span', {}, 'Dernière share'), h('span', { class: 'metric-tag mono' }, 'temps réel')),
        h('div', { class: 'metric-big mono glow-text' }, e.lastShare), h('div', { class: 'metric-sub mono' }, e.lastShareSub)));
    this.renderLastShare();
    const max = Math.max(0, ...s.best_per_hour.map((v) => v || 0));
    e.hours.setAttribute('aria-label', `Meilleure share par heure sur 24 h, maximum ${fmtDiff(max)}`);
    fill(e.hours, s.best_per_hour.map((v, i) => {
      const b = h('span', { class: `hb${i === 23 ? ' now' : ''}`, title: v ? `${24 - i} h : ${fmtDiff(v)}` : `${24 - i} h : aucune share` });
      b.style.setProperty('height', `${v && max ? Math.max(6, (Math.log10(v) / Math.log10(max)) * 100) : 4}%`);
      return b;
    }));
    fill(e.rejects, s.rejects.length ? s.rejects.map((r) => badge(`${r.reason} × ${r.count}`, 'badge-red mono')) : badge('aucun', 'badge-muted'));
  }

  // Pool partagé au prorata (format Offchain) : fenêtre de comptage, part réelle, sats projetés.
  renderOffchain(o) {
    const e = this.el;
    e.offchainData = o || null;
    e.offchain.classList.toggle('hidden', !o);
    if (!o) return;
    e.ocCountdown = h('div', { class: 'metric-big mono oc-count' }, '—');
    const pct = o.share !== null && o.share !== undefined ? `${(o.share * 100).toFixed(4).replace('.', ',')} %` : '—';
    const ok = o.projected_sats !== null && o.projected_sats >= o.min_sats && !o.excluded;
    fill(e.offchain,
      h('div', { class: 'subcard oc' }, h('div', { class: 'metric-title' }, h('span', { class: 'badge badge-oc' }, 'Pool partagé · prorata'),
        h('span', { class: 'metric-tag mono' }, 'fenêtre')), e.ocCountdown,
      h('div', { class: 'metric-sub mono' }, o.live_start && o.live_end ? `${dfmt.format(new Date(o.live_start * 1000))} → ${dfmt.format(new Date(o.live_end * 1000))}` : 'Fenêtre non communiquée')),
      h('div', { class: 'subcard glow' }, h('div', { class: 'metric-title' }, h('span', {}, 'Ta part si le bloc tombait maintenant'),
        badge(ok ? `≥ ${nf0.format(o.min_sats)} sats · payé dans la coinbase` : `< ${nf0.format(o.min_sats)} sats · sous le seuil`, ok ? 'badge-glow' : 'badge-amber')),
      h('div', { class: 'metric-big mono' }, o.projected_sats !== null ? `${nf0.format(o.projected_sats)} sats` : '—'),
      h('div', { class: 'metric-sub mono' }, `${pct} du travail cumulé${o.rank ? ` · rang ${o.rank}/${o.participants || '?'}` : ''}`)),
      h('div', { class: 'subcard' }, h('div', { class: 'metric-title' }, h('span', {}, 'Bloc et espérance')),
        h('div', { class: 'metric-big mono' }, o.p_block_left !== null && o.p_block_left !== undefined ? `${(o.p_block_left * 100).toFixed(2).replace('.', ',')} %` : '—'),
        h('div', { class: 'metric-sub mono' }, [
          'P(bloc d\'ici la fin)',
          o.expected_sats !== null ? ` · espérance ≈ ${nf0.format(o.expected_sats)} sats` : '',
          o.coinbase_sats ? ` · coinbase ${nf0.format(o.coinbase_sats)} sats` : '',
          o.excluded ? ` · ⚠ exclu : ${o.excluded}` : ''].join(''))));
    this.renderCountdown();
  }

  renderCountdown() {
    const o = this.el.offchainData;
    if (!o || !this.el.ocCountdown) return;
    const now = this.nowServer();
    const f = (sec) => `${Math.floor(sec / 3600)} h ${String(Math.floor((sec % 3600) / 60)).padStart(2, '0')} min ${String(Math.floor(sec % 60)).padStart(2, '0')} s`;
    let t = 'Fenêtre non communiquée';
    if (o.live_start && o.live_end) {
      if (now < o.live_start) t = `Début dans ${f(o.live_start - now)}`;
      else if (now <= o.live_end) t = `🔴 En direct — fin dans ${f(o.live_end - now)}`;
      else t = '✅ Terminé';
    }
    this.el.ocCountdown.textContent = t;
  }

  renderLastShare() {
    this.renderCountdown();
    const s = this.stats;
    if (!s || !this.el.lastShare) return;
    const now = this.nowServer();
    const last = Math.max(s.last_share || 0, ...Object.values(this.liveState || {}).map((x) => x.last_share || 0));
    this.el.lastShare.textContent = last ? fmtAgo(last, now) : 'jamais';
    const fresh = last && now - last < 30;
    this.el.lastShareSub.textContent = fresh ? 'Flux actif (< 30s)' : last ? 'Pas de share depuis 30 s' : 'Aucune share enregistrée';
  }

  async loadEco() {
    if (!this.query) return;
    const q = this.query;
    try {
      const r = await api(`/api/economics?${q}&period=${this.el.ecoPeriod.value}`);
      if (q !== this.query) return;
      this.eco = r;
      this.renderEco();
    } catch {
      // gardé tel quel
    }
  }

  async saveSettings(body) {
    try {
      await api('/api/settings', { method: 'PUT', body });
      announce('Réglage enregistré.');
      this.loadEco();
      if (this.o.onSettings) this.o.onSettings();
    } catch (err) {
      announce(err.message);
      this.showToast(`✕ ${err.message}`, 4000);
    }
  }

  renderEco() {
    const r = this.eco;
    const e = this.el;
    if (document.activeElement !== e.kwh) e.kwh.value = r.kwh_price ? r.kwh_price.replace('.', ',') : '';
    e.prices.checked = r.prices_enabled;
    e.ecoSince.textContent = r.period === 'all' ? `depuis le ${dayfmt.format(new Date(r.since * 1000))}` : '';
    const t = r.total;
    const coins = Object.entries(t.coins).map(([c, v]) => `${fmtMoney(v, c)}`).join(' + ');
    const main = r.expect[0];
    const cls = (s) => (s === null ? '' : s.startsWith('-') ? 'ko' : 'ok');
    fill(e.ecoKpis,
      sub('Gains (au cours actuel)', null, fmtMoney(t.gains),
        t.blocks ? `${t.blocks} bloc${t.blocks > 1 ? 's' : ''} · ${coins || 'récompense non renseignée'}${t.gains === null ? ' · cours manquant' : ''}`
          : 'aucun bloc sur la période'),
      sub('Coût électricité', null, fmtMoney(t.cost), `${t.kwh.replace('.', ',')} kWh${r.kwh_price ? ` × ${r.kwh_price.replace('.', ',')} €` : ' · prix du kWh non renseigné'}`, 'amber'),
      sub('Résultat', null, fmtMoney(t.result), t.result === null ? 'gains ou coût inconnus' : 'gains − électricité', cls(t.result)),
      h('div', { class: 'subcard eco-expect' },
        h('div', { class: 'metric-title' }, h('span', {}, 'Espérance de bloc'), main ? h('span', { class: 'metric-tag mono cyan' }, `${main.coin} · ${main.pool}`) : null),
        h('div', { class: 'metric-big mono cyan' }, main && main.seconds_per_block ? `1 bloc / ${fmtDuration(main.seconds_per_block)}` : '—'),
        h('div', { class: 'metric-sub mono' }, main && main.seconds_per_block
          ? `P(24 h) ${fmtProba(main.p24)} · P(30 j) ${fmtProba(main.p30)} · diff ${fmtDiff(main.net_diff)}${main.mode === 'partage' ? ' · si vous y minez en solo' : ''}`
          : 'difficulté réseau attendue (mining.notify)')),
      sub('Projection / jour', null, r.projection_day !== null ? fmtMoney(r.projection_day) : main && main.coins_per_day ? fmtMoney(main.coins_per_day, main.coin) : '—',
        r.day_cost !== null ? `attendu ${r.day_value !== null ? fmtMoney(r.day_value) : (r.expect.filter((x) => x.coins_per_day).map((x) => fmtMoney(x.coins_per_day, x.coin)).join(' + ') || '—')} − élec. ${fmtMoney(r.day_cost)}`
          : 'coût électrique / jour : prix du kWh non renseigné', cls(r.projection_day)));
    e.ecoCount.textContent = `${r.rows.length} ${this.scope.kind === 'miner' ? 'asset' : 'mineur'}${r.rows.length > 1 ? 's' : ''}`;
    fill(e.ecoBody, r.rows.length ? r.rows.map((row) => {
      const x = row.expect;
      const coinsTxt = Object.entries(row.coins).map(([c, v]) => fmtMoney(v, c)).join(' + ') || '—';
      return h('tr', {},
        h('th', { scope: 'row' }, h('strong', {}, row.label), h('div', { class: 'cell-sub' }, row.pools.join(', ') || 'non attribué')),
        h('td', { class: 'mono' }, row.blocks || '—'), h('td', { class: 'mono' }, coinsTxt),
        h('td', { class: 'mono' }, row.price ? fmtMoney(row.price) : h('span', { class: 'cell-sub' }, `⚠ ${row.price_error}`)),
        h('td', { class: 'mono' }, fmtMoney(row.gains)),
        h('td', { class: 'mono' }, `${row.kwh.replace('.', ',')} kWh`, h('div', { class: 'cell-sub' }, `${nf1.format(row.minutes / 60)} h de minage`)),
        h('td', { class: 'mono amber' }, fmtMoney(row.cost)), h('td', { class: `mono ${cls(row.result)}` }, fmtMoney(row.result)),
        h('td', { class: 'mono' }, x && x.seconds_per_block ? fmtDuration(x.seconds_per_block) : '—', x ? h('div', { class: 'cell-sub' }, 'pool actif') : null),
        h('td', { class: 'mono' }, x ? fmtProba(x.p24) : '—'),
        h('td', { class: 'mono' }, x && x.coins_per_day ? fmtMoney(x.coins_per_day, x.coin) : '—', x && x.value_per_day ? h('div', { class: 'cell-sub' }, fmtMoney(x.value_per_day)) : null));
    }) : h('tr', {}, h('td', { colspan: '11', class: 'empty-row' }, 'Pas encore de mesure sur la période.')));
  }

  renderBlocks() {
    const e = this.el;
    const names = [...new Set(this.blocks.map((b) => b.pool_name || 'Pool inconnu'))];
    const cur = e.blkFilter.value;
    fill(e.blkFilter, h('option', { value: '' }, 'Tous'), names.map((n) => h('option', { value: n }, n)));
    e.blkFilter.value = names.includes(cur) ? cur : '';
    const list = this.blocks.filter((b) => !e.blkFilter.value || (b.pool_name || 'Pool inconnu') === e.blkFilter.value);
    e.blkCount.textContent = String(this.blocks.length);
    const multi = this.scope.kind !== 'miner';
    fill(e.blkBody, list.length ? list.map((b) => h('tr', {},
      h('td', { class: 'mono' }, dfmt.format(new Date(b.ts * 1000))), h('td', {}, b.pool_name || 'Pool inconnu'), h('td', { class: 'mono' }, b.coin || '—'),
      multi ? h('td', {}, this.minerName(b.miner_id)) : null,
      h('td', { class: 'mono ok' }, fmtDiff(b.diff)), h('td', { class: 'mono' }, fmtDiff(b.net_diff)),
      h('td', {}, badge(b.accepted ? '✓ acceptée par la pool' : `✕ refusée${b.reason ? ` : ${b.reason}` : ''}`, b.accepted ? 'badge-glow' : 'badge-red')),
      h('td', { class: 'mono' }, b.reward ? fmtMoney(b.reward, b.coin || '') : '—'),
      h('td', { class: 'mono dim' }, 'share ≥ diff réseau'))) : h('tr', {}, h('td', { colspan: multi ? '9' : '8', class: 'empty-row' }, 'Aucun bloc pour l\'instant.')));
  }

  // ---------- console ----------
  renderConsole(force = false) {
    const box = this.el.cons;
    if (!box) return;
    for (const b of this.el.consFilters.querySelectorAll('[data-filter]')) b.setAttribute('aria-pressed', String(b.dataset.filter === this.filter));
    const list = this.logs.filter((l) => this.filter === 'all' || l.cat === this.filter);
    const key = `${this.filter}|${list.length ? list[list.length - 1].seq : 0}|${list.length}`;
    if (!force && key === this.consKey) return;
    this.consKey = key;
    const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
    fill(box, list.length ? list.slice(-250).map((l) => h('div', { class: `log-line cat-${l.cat}` },
      h('span', { class: 'dim' }, `[${tfmt.format(new Date((l.t - this.offset) * 1000))}] `), l.text))
      : h('div', { class: 'dim' }, this.paused ? 'En pause.' : 'En attente du flux de logs du mineur (ws://…/api/ws)…'));
    if (stick || force) box.scrollTop = box.scrollHeight;
  }

  renderAll() {
    this.renderKpis();
    this.renderTables();
    this.renderStrip();
    this.renderPool();
    if (this.eco) this.renderEco();
    this.renderBlocks();
    if (this.el.cons) this.renderConsole(true);
  }
}

// ---------- menu du clic droit ----------
// Maj + clic droit, champs, console, tableaux et fenêtres gardent le menu du navigateur.
export function installContextMenu(target, provider) {
  const menu = h('div', { class: 'ctx-menu hidden', role: 'menu', 'aria-label': 'Actions' });
  document.body.append(menu);
  const close = () => menu.classList.add('hidden');
  target.addEventListener('contextmenu', (e) => {
    if (e.shiftKey || e.target.closest('input, textarea, select, .console-box, table, dialog, a')) {
      close();
      return;
    }
    const items = provider();
    if (!items || !items.length) return;
    e.preventDefault();
    fill(menu, items.map((it) => (it.section
      ? h('div', { class: 'ctx-section', role: 'presentation' }, it.section)
      : h('button', { class: 'ctx-item', type: 'button', role: 'menuitem', disabled: it.disabled || null,
        onclick: (ev) => { ev.stopPropagation(); close(); it.action(); } },
      h('span', {}, it.label), it.hint ? h('span', { class: 'hint' }, it.hint) : null))));
    menu.classList.remove('hidden');
    const mw = menu.offsetWidth || 280;
    const mh = menu.offsetHeight || 300;
    menu.style.setProperty('left', `${Math.max(8, Math.min(window.innerWidth - mw - 8, e.clientX))}px`);
    menu.style.setProperty('top', `${Math.max(8, Math.min(window.innerHeight - mh - 8, e.clientY))}px`);
    const first = menu.querySelector('button:not([disabled])');
    if (first) first.focus();
  });
  document.addEventListener('click', close);
  document.addEventListener('scroll', close, true);
  document.addEventListener('keydown', (e) => {
    if (menu.classList.contains('hidden')) return;
    if (e.key === 'Escape') { close(); return; }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const btns = [...menu.querySelectorAll('button:not([disabled])')];
      const i = btns.indexOf(document.activeElement);
      btns[(i + (e.key === 'ArrowDown' ? 1 : -1) + btns.length) % btns.length].focus();
    }
  });
  return { close };
}
