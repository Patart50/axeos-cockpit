// axeos-cockpit — utilitaires partagés par les modules de la page.
// Licence AGPL-3.0. Créé par Arnaud (Patart50).

export const TOKEN = document.querySelector('meta[name="cockpit-token"]').content;
export const $ = (id) => document.getElementById(id);
export const nf2 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const nf0 = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
export const nf1 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

// replaceChildren transforme null en texte « null » : on filtre d'abord.
export function fill(el, ...kids) {
  el.replaceChildren(...kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false));
}

export function announce(msg) {
  const live = $('live');
  live.textContent = '';
  setTimeout(() => { live.textContent = msg; }, 30);
}

export async function api(path, { method = 'GET', body } = {}) {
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

export function fmtHashrate(ghs) {
  if (ghs === null || ghs === undefined) return '—';
  return ghs >= 1000 ? `${nf2.format(ghs / 1000)} TH/s` : `${nf0.format(ghs)} GH/s`;
}

export function fmtAgo(ts, now) {
  if (!ts) return 'jamais';
  const s = Math.max(0, Math.round(now - ts));
  if (s < 60) return `il y a ${s} s`;
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
  return `il y a ${Math.round(s / 3600)} h`;
}

export function fmtDiff(d) {
  if (!Number.isFinite(d) || d <= 0) return '—';
  for (const [v, u] of [[1e15, 'P'], [1e12, 'T'], [1e9, 'G'], [1e6, 'M'], [1e3, 'k']]) if (d >= v) return `${nf2.format(d / v)} ${u}`;
  return nf1.format(d);
}

// Montant Decimal reçu en texte (« 0.0003292 ») : affiché sans passer par un flottant.
export function fmtMoney(s, unit = '€') {
  if (s === null || s === undefined) return '—';
  const neg = s.startsWith('-');
  const [ent, dec] = (neg ? s.slice(1) : s).split('.');
  const grouped = ent.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  return `${neg ? '−' : ''}${grouped}${dec ? `,${dec}` : ''} ${unit}`.trim();
}

export function fmtDuration(sec) {
  if (!Number.isFinite(sec) || sec <= 0) return '—';
  if (sec < 3600) return `${nf0.format(sec / 60)} min`;
  if (sec < 86400) return `${nf1.format(sec / 3600)} h`;
  if (sec < 365 * 86400) return `${nf1.format(sec / 86400)} jours`;
  const y = sec / (365 * 86400);
  return y < 1e6 ? `${nf0.format(y)} ans` : `${y.toExponential(1).replace('.', ',')} ans`;
}

export function fmtProba(p) {
  if (!Number.isFinite(p)) return '—';
  if (p >= 0.995) return '≈ 100 %';
  if (p >= 0.001) return `${nf1.format(p * 100)} %`;
  return p > 0 ? `1 sur ${nf0.format(1 / p)}` : '—';
}
