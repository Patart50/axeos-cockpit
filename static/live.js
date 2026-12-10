// axeos-cockpit — instruments vivants : jauge à aiguille, anneaux de température, ventilateur,
// barre de puissance, chiffres qui glissent vers leur nouvelle valeur (design du cockpit d'origine).
// Les instruments sont créés une fois puis mis à jour sur place : les mouvements restent fluides.
// prefers-reduced-motion : valeurs posées directement, ventilateur immobile.

const SVG = 'http://www.w3.org/2000/svg';
export const REDUCED = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const RING_C = 2 * Math.PI * 32;   // circonférence d'un anneau (r = 32)
let uid = 0;

// ---------- moteur d'animation : une seule boucle requestAnimationFrame ----------
const movers = new Set();
let running = false;
let last = 0;

function loop(now) {
  const dt = Math.min(100, now - last);
  last = now;
  const k = 1 - Math.exp(-dt / 380);
  for (const m of movers) {
    const d = m.target - m.value;
    if (Math.abs(d) <= m.eps) {
      m.value = m.target;
      m.draw(m.value);
      movers.delete(m);
    } else {
      m.value += d * k;
      m.draw(m.value);
    }
  }
  if (movers.size) requestAnimationFrame(loop);
  else running = false;
}

function mover(draw, eps = 0.001) {
  const m = { value: null, target: null, eps, draw };
  return (v) => {
    if (v === null || v === undefined || !Number.isFinite(v)) {
      m.value = m.target = null;
      movers.delete(m);
      draw(null);
      return;
    }
    m.target = v;
    if (m.value === null || REDUCED || document.hidden) {
      m.value = v;
      draw(v);
      return;
    }
    movers.add(m);
    if (!running) {
      running = true;
      last = performance.now();
      requestAnimationFrame(loop);
    }
  };
}

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) n.setAttribute(k, v);
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) n.append(c instanceof Node ? c : String(c));
  return n;
}

function svg(tag, attrs = {}, ...kids) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  for (const c of kids) n.append(c);
  return n;
}

// ---------- jauge de hashrate (demi-cercle + aiguille) ----------
function niceMax(v) {
  if (!(v > 0)) return 1;
  const mag = 10 ** Math.floor(Math.log10(v));
  return [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((m) => m * mag).find((s) => s >= v);
}

export function gauge(fmt) {
  const id = `g${++uid}`;
  const grad = svg('linearGradient', { id, x1: '0%', y1: '0%', x2: '100%', y2: '0%' },
    svg('stop', { offset: '0%', 'stop-color': 'var(--cyan)' }),
    svg('stop', { offset: '70%', 'stop-color': 'var(--emerald)' }),
    svg('stop', { offset: '100%', 'stop-color': 'var(--amber)' }));
  const arc = 'M 20 118 A 100 100 0 0 1 220 118';
  const fillArc = svg('path', { d: arc, fill: 'none', stroke: `url(#${id})`, 'stroke-width': 14, 'stroke-linecap': 'round', pathLength: 100, 'stroke-dasharray': '0 100', class: 'gauge-fill' });
  const labels = [0, 1, 2].map((i) => svg('text', { class: 'gauge-tick', x: [14, 120, 226][i], y: [132, 12, 132][i], 'text-anchor': ['start', 'middle', 'end'][i] }));
  const needle = svg('g', { class: 'gauge-needle' },
    svg('polygon', { points: '120,114 34,118 120,122' }),
    svg('circle', { cx: 120, cy: 118, r: 7 }));
  const s = svg('svg', { viewBox: '0 0 240 136', class: 'gauge-svg', 'aria-hidden': 'true', focusable: 'false' },
    svg('defs', {}, grad),
    svg('path', { d: arc, fill: 'none', class: 'gauge-track', 'stroke-width': 14, 'stroke-linecap': 'round' }),
    fillArc, ...labels, needle);
  const big = el('span', { class: 'gauge-big mono' }, '—');
  const unit = el('span', { class: 'gauge-unit' }, '');
  const root = el('div', { class: 'gauge' }, s, el('div', { class: 'gauge-val' }, big, unit));
  let scale = 1;
  const draw = mover((v) => {
    if (v === null) {
      needle.style.transform = 'rotate(0deg)';
      fillArc.setAttribute('stroke-dasharray', '0 100');
      big.textContent = '—';
      return;
    }
    const r = Math.max(0, Math.min(1, v / scale));
    needle.style.transform = `rotate(${(r * 180).toFixed(2)}deg)`;
    fillArc.setAttribute('stroke-dasharray', `${(r * 100).toFixed(2)} 100`);
    const [txt, u] = fmt(v, scale);
    big.textContent = txt;
    unit.textContent = u;
  });
  return {
    el: root,
    set(v, ref) {
      // L'échelle suit le mineur : un Bitaxe à 0,5 TH/s et un LV07 à 3 TH/s ont chacun une aiguille lisible.
      const next = niceMax(Math.max(v || 0, ref || 0) * 1.25);
      if (next !== scale) {
        scale = next;
        labels[0].textContent = '0';
        labels[1].textContent = fmt(scale / 2, scale)[0];
        labels[2].textContent = fmt(scale, scale)[0];
      }
      draw(v);
    },
  };
}

// ---------- anneau de température ----------
export function ring(label, hue) {
  const arc = svg('circle', { cx: 40, cy: 40, r: 32, class: 'ring-arc', 'stroke-dasharray': RING_C.toFixed(2), 'stroke-dashoffset': RING_C.toFixed(2) });
  const val = el('span', { class: 'ring-val mono' }, '—');
  const root = el('div', { class: 'ring' },
    el('div', { class: 'ring-box' },
      svg('svg', { viewBox: '0 0 80 80', 'aria-hidden': 'true', focusable: 'false' },
        svg('circle', { cx: 40, cy: 40, r: 32, class: 'ring-track' }), arc), val),
    el('span', { class: `ring-label ${hue || ''}` }, label));
  const draw = mover((t) => {
    if (t === null) {
      arc.setAttribute('stroke-dashoffset', RING_C.toFixed(2));
      val.textContent = '—';
      return;
    }
    arc.setAttribute('stroke-dashoffset', (RING_C * (1 - Math.max(0, Math.min(1, t / 85)))).toFixed(1));
    val.textContent = `${t.toFixed(1)}°`;
  }, 0.05);
  return {
    el: root,
    set(t) {
      arc.classList.toggle('hot', t >= 68);
      arc.classList.toggle('warm', t >= 62 && t < 68);
      root.hidden = t === null || t === undefined;
      draw(t);
    },
  };
}

// ---------- barre (puissance) ----------
export function bar(fmt) {
  const fill = el('div', { class: 'bar-fill' });
  const val = el('strong', { class: 'mono' }, '—');
  const pct = el('span', { class: 'bar-pct mono' }, '');
  const root = el('div', { class: 'bar' }, el('div', { class: 'bar-top' }, val, pct), el('div', { class: 'bar-track' }, fill));
  let max = 1;
  const draw = mover((v) => {
    if (v === null) {
      fill.style.width = '0%';
      val.textContent = '—';
      pct.textContent = '';
      return;
    }
    const r = Math.max(0, Math.min(1, v / max));
    fill.style.width = `${(r * 100).toFixed(1)}%`;
    val.textContent = fmt(v, max);
    pct.textContent = `${Math.round(r * 100)} %`;
  }, 0.02);
  return { el: root, set(v, m) { max = m > 0 ? m : Math.max(1, (v || 0) * 1.5); draw(v); } };
}

// ---------- ventilateur ----------
export function fan() {
  const icon = svg('svg', { viewBox: '0 0 24 24', class: 'fan-svg', 'aria-hidden': 'true', focusable: 'false' },
    svg('path', { d: 'M12 11a1 1 0 1 0 0 2 1 1 0 0 0 0-2zm0-9c2.5 0 4.5 1.8 4.5 4 0 1.7-1.1 3.1-2.7 3.7.4.3.7.8.9 1.3 1.7-.3 3.5.5 4.3 2.1 1.1 2.2.2 4.8-2 5.9-1.5.7-3.3.5-4.5-.5-.4.2-.8.4-1.3.4.3 1.7-.5 3.5-2.1 4.3-2.2 1.1-4.8.2-5.9-2-.7-1.5-.5-3.3.5-4.5-.2-.4-.4-.8-.4-1.3-1.7.3-3.5-.5-4.3-2.1-1.1-2.2-.2-4.8 2-5.9 1.5-.7 3.3-.5 4.5.5.4-.2.8-.4 1.3-.4C7.2 5.8 8 4 9.6 3.2c.8-.4 1.6-.2 2.4-.2z' }));
  const txt = el('span', { class: 'mono' }, '—');
  const root = el('div', { class: 'fan' }, icon, txt);
  return {
    el: root,
    set(pct, rpm, online) {
      const spin = online && pct > 0 && !REDUCED;
      icon.classList.toggle('spinning', spin);
      if (spin) icon.style.animationDuration = `${Math.max(0.35, 2.2 - (pct / 100) * 1.6).toFixed(2)}s`;
      txt.textContent = pct === null || pct === undefined ? '—' : `${Math.round(pct)} %${rpm ? ` · ${rpm} tr/min` : ''}`;
    },
  };
}

// ---------- nombre qui glisse ----------
export function num(fmt) {
  const node = el('span', { class: 'mono' }, '—');
  const draw = mover((v) => { node.textContent = v === null ? '—' : fmt(v); }, 0.5);
  return { el: node, set: draw };
}
