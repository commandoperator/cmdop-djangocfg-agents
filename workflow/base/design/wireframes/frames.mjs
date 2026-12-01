#!/usr/bin/env node
// L2 page frames for a site shell (header, full-width bands, a closing band, no rail) as editable SVG.
// Low fidelity on purpose: structure, widths, hierarchy and the one primary action, not colour or craft.
// Everything product-specific comes from a JSON file (brand, nav, sizes, pages as lists of bands), so the frames show
// what the product's own CSS gives at each width. Deterministic: same input, same bytes.
//
//   node frames.mjs --config <frames.json> [--out <dir>]      (default out: <config dir>/l2-page-frames)
//
// Input shape: `frames.example.json` beside this file. Render and parse-check the result with `render.mjs`.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { parseArgs } from 'node:util';

const { values } = parseArgs({ options: { config: { type: 'string' }, out: { type: 'string' } } });
if (!values.config) throw new Error('usage: frames.mjs --config <frames.json> [--out <dir>]');
const CONFIG = resolve(values.config);
const cfg = JSON.parse(await readFile(CONFIG, 'utf8'));
const OUT = values.out ? resolve(values.out) : join(dirname(CONFIG), 'l2-page-frames');

// --- the product's numbers ----------------------------------------------------------------------------------------
const C = {
  page: '#F9F9F9', panel: '#EBEBEB', line: '#A1A1A1', ink: '#171717', soft: '#262626', muted: '#8A8A8A',
  bar: '#D4D4D4', accent: '#2563EB', note: '#2F6FED', dark: '#171717', ...(cfg.colors ?? {}),
};
const BRAND = cfg.brand ?? 'Product';
const NAV = cfg.nav ?? [];
const CTA = cfg.cta ?? null;
const S = {
  wrap: 1180, gutter: { wide: 40, mobile: 16 }, reading: 680, standard: 768, sectionY: { wide: 96, mobile: 64 },
  type: { title: { wide: 52, mobile: 32 }, section: { wide: 34, mobile: 26 }, lead: { wide: 22, mobile: 19 } },
  ...(cfg.sizes ?? {}),
};
const VIEWPORTS = cfg.viewports ?? { wide: 1440, mobile: 390 };
const pick = (pair, kind) => (typeof pair === 'number' ? pair : pair[kind]);

/** Viewport context: `wrap` (max width, gutter), the three widths, type sizes and section padding at this width. */
function viewport(kind) {
  const vw = VIEWPORTS[kind];
  const wide = vw >= 1024;
  const outer = Math.min(S.wrap, vw);
  const gutter = pick(S.gutter, kind);
  const content = outer - 2 * gutter;
  return {
    kind, wide, vw, x0: (vw - outer) / 2 + gutter, content,
    width: { reading: Math.min(S.reading, content), standard: Math.min(S.standard, content), wide: content },
    type: { title: pick(S.type.title, kind), section: pick(S.type.section, kind), lead: pick(S.type.lead, kind) },
    secY: pick(S.sectionY, kind),
  };
}

// --- primitives --------------------------------------------------------------------------------------------------
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const rect = (x, y, w, h, { fill = 'none', stroke = 'none', r = 0, dash } = {}) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}"${dash ? ` stroke-dasharray="${dash}"` : ''}/>`;
const text = (x, y, s, { size = 14, weight = 400, fill = C.ink, anchor = 'start', mono = false } = {}) =>
  `<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}" font-family="${mono ? 'ui-monospace, Menlo, monospace' : "-apple-system, 'Helvetica Neue', Arial, sans-serif"}">${esc(s)}</text>`;
/** Paragraph placeholder: `lines` bars, the last one shorter; centred when `center`. Returns [svg, height]. */
function bars(x, y, w, lines, { size = 16, center = false, fill = C.bar } = {}) {
  const lh = Math.round(size * 1.45);
  let s = '';
  for (let i = 0; i < lines; i++) {
    const bw = i === lines - 1 && lines > 1 ? Math.round(w * 0.62) : w;
    s += rect(center ? x + (w - bw) / 2 : x, y + i * lh + lh * 0.25, bw, Math.round(size * 0.62), { fill, r: 3 });
  }
  return [s, lines * lh];
}
/** Heading text wrapped to `w` (about 0.55 em per character); returns [svg, height]. */
function wrapped(x, y, str, w, { size, weight = 600, fill = C.ink, anchor = 'start', lh = 1.15 } = {}) {
  const per = Math.max(4, Math.floor(w / (size * 0.55)));
  const lines = [];
  for (const word of String(str).split(' ')) {
    const last = lines.at(-1);
    if (last !== undefined && (last + ' ' + word).length <= per) lines[lines.length - 1] = last + ' ' + word;
    else lines.push(word);
  }
  const svg = lines.map((line, i) => text(x, y + size * 0.85 + i * size * lh, line, { size, weight, fill, anchor })).join('');
  return [svg, lines.length * size * lh];
}
/** A review note: a tag above an element, naming the component and the rule. */
const note = (x, y, label) => {
  const w = Math.round(label.length * 6.3) + 12;
  return rect(x, y - 15, w, 16, { fill: '#EAF1FE', stroke: C.note, r: 3 }) + text(x + 6, y - 3.5, label, { size: 10.5, fill: C.note, mono: true });
};
/** A button; `invert` is the light button on a dark plate. Returns [svg, width]. */
const button = (label, { primary = true, size = 44, invert = false } = {}) => {
  const w = Math.round(label.length * 8.4) + 36;
  const fill = primary ? (invert ? '#FFFFFF' : C.ink) : 'none';
  const ink = primary ? (invert ? C.ink : '#FFFFFF') : invert ? '#FFFFFF' : C.ink;
  return [
    rect(0, 0, w, size, { fill, stroke: primary ? 'none' : invert ? '#6A6A6A' : C.line, r: 10 }) +
      text(w / 2, size / 2 + 5, label, { size: 15, weight: 600, fill: ink, anchor: 'middle' }),
    w,
  ];
};
const at = (x, y, svg) => `<g transform="translate(${x} ${y})">${svg}</g>`;
/** A full-width phone button. */
const block = (v, y, label, { primary = true, invert = false, x = v.x0, w = v.content } = {}) => {
  const fill = primary ? (invert ? '#FFFFFF' : C.ink) : 'none';
  const ink = primary ? (invert ? C.ink : '#FFFFFF') : invert ? '#FFFFFF' : C.ink;
  return rect(x, y, w, 44, { fill, stroke: primary ? 'none' : invert ? '#6A6A6A' : C.line, r: 10 }) +
    text(x + w / 2, y + 27, label, { size: 15, weight: 600, fill: ink, anchor: 'middle' });
};
const picture = (x, y, w, h, label) =>
  rect(x, y, w, h, { fill: '#DCDCDC', stroke: C.line, r: 16, dash: '6 5' }) +
  `<path d="M${x} ${y} L${x + w} ${y + h} M${x + w} ${y} L${x} ${y + h}" stroke="${C.line}" stroke-width="1"/>` +
  text(x + w / 2, y + h / 2 + 4, label, { size: 12, fill: C.soft, anchor: 'middle', mono: true });

// --- shell ----------------------------------------------------------------------------------------------------------
function header(v) {
  const h = 64;
  let s = rect(0, 0, v.vw, h, { fill: C.page }) + `<line x1="0" y1="${h}" x2="${v.vw}" y2="${h}" stroke="${C.bar}"/>`;
  s += rect(v.x0, 20, 24, 24, { fill: C.ink, r: 6 }) + text(v.x0 + 34, 38, BRAND, { size: 17, weight: 700 });
  if (v.wide) {
    let x = v.x0 + v.content;
    if (CTA) {
      const [cta, cw] = button(CTA, { size: 36 });
      x -= cw;
      s += at(x, 14, cta);
      x -= 24;
    }
    for (const label of [...NAV].reverse()) {
      s += text(x, 38, label, { size: 14, fill: C.soft, anchor: 'end' });
      x -= label.length * 7.9 + 26;
    }
  } else {
    const r = v.x0 + v.content;
    s += `<path d="M${r - 22} 25 h22 M${r - 22} 32 h22 M${r - 22} 39 h22" stroke="${C.ink}" stroke-width="2"/>`;
  }
  s += note(v.x0 + BRAND.length * 10 + 50, 30, cfg.headerNote ?? 'L1 shell');
  return { h, svg: s };
}

function footer(v, y) {
  const cols = cfg.footer ?? [['Product', 4], ['Company', 3], ['Legal', 3]];
  const per = v.wide ? cols.length : 2;
  const colW = v.content / per;
  const rowH = 170;
  const rows = Math.ceil(cols.length / per);
  const h = 48 + rows * rowH + 56;
  let s = rect(0, y, v.vw, h, { fill: C.panel });
  cols.forEach(([title, n], i) => {
    const cx = v.x0 + (i % per) * colW;
    const cy = y + 48 + Math.floor(i / per) * rowH;
    s += text(cx, cy + 14, title, { size: 13, weight: 600 }) + bars(cx, cy + 28, Math.min(120, colW - 24), n, { size: 13 })[0];
  });
  s += text(v.x0, y + h - 24, `© ${BRAND}`, { size: 12, fill: C.muted }) + note(v.x0 + BRAND.length * 7 + 40, y + h - 20, cfg.footerNote ?? 'L1 footer');
  return { h, svg: s };
}

// --- bands: each takes (v, y, band, surface) and returns { h, svg } ---------------------------------------------------
/** Product header: centred title (a statement), lead, up to two actions, optional meta line. */
function headerProduct(v, y, { title, lead = 2, actions = [], meta, label = 'PageHeader · product · centred' }) {
  const cx = v.vw / 2;
  let yy = y + v.secY * 0.8;
  let s = note(v.x0, yy - 18, label);
  const [ts, th] = wrapped(cx, yy, title, v.content, { size: v.type.title, anchor: 'middle', lh: 1.1 });
  s += ts;
  yy += th + 18;
  const inset = v.wide ? 60 : 0;
  const [ls, lh] = bars(cx - v.width.standard / 2 + inset, yy, v.width.standard - 2 * inset, lead, { size: v.type.lead, center: true });
  s += ls;
  yy += lh + 28;
  if (actions.length) {
    if (v.wide || actions.length === 1) {
      const built = actions.slice(0, 2).map((a, i) => button(a, { primary: i === 0 }));
      const total = built.reduce((sum, [, w]) => sum + w, 0) + 12 * (built.length - 1);
      let x = cx - total / 2;
      for (const [svg, w] of built) {
        s += at(x, yy, svg);
        x += w + 12;
      }
      yy += 44;
    } else {
      s += block(v, yy, actions[0]) + block(v, yy + 56, actions[1], { primary: false });
      yy += 100;
    }
    yy += 20;
  }
  if (meta) {
    s += text(cx, yy + 12, meta, { size: 13, fill: C.muted, anchor: 'middle' });
    yy += 24;
  }
  return { h: yy - y + v.secY * 0.5, svg: s };
}

/** Article header: breadcrumb, eyebrow, left title (a name), lead in the reading width, author line. */
function headerArticle(v, y, { crumbs = [], eyebrow, title, author = true, label = 'PageHeader · article · left · reading width' }) {
  let yy = y + v.secY * 0.6;
  let s = note(v.x0, yy - 8, label);
  yy += 10;
  if (crumbs.length) {
    s += text(v.x0, yy + 12, crumbs.join('  /  '), { size: 13, fill: C.muted });
    yy += 34;
  }
  if (eyebrow) {
    s += text(v.x0, yy + 12, eyebrow.toUpperCase(), { size: 12, weight: 600, fill: C.accent });
    yy += 24;
  }
  const [ts, th] = wrapped(v.x0, yy, title, v.width.reading + (v.wide ? 120 : 0), { size: v.type.title, lh: 1.12 });
  s += ts;
  yy += th + 14;
  const [ls, lh] = bars(v.x0, yy, v.width.reading, v.wide ? 2 : 3, { size: v.type.lead });
  s += ls;
  yy += lh + 24;
  if (author) {
    s += `<circle cx="${v.x0 + 18}" cy="${yy + 18}" r="18" fill="${C.bar}"/>` + text(v.x0 + 46, yy + 15, 'Author name', { size: 14, weight: 600 }) +
      text(v.x0 + 46, yy + 33, 'Updated date · reading time', { size: 13, fill: C.muted });
    yy += 36;
  }
  return { h: yy - y + v.secY * 0.5, svg: s };
}

/** Plate header: a dark plate with the art slot, light title and lead, two actions. */
function headerPlate(v, y, { title, actions = [], art = 'art', label = 'PageHeader · plate · art plate' }) {
  const top = y + (v.wide ? 32 : 16);
  const ph = v.wide ? 460 : 640;
  let s = rect(v.x0, top, v.content, ph, { fill: C.dark, r: v.wide ? 28 : 20 }) + note(v.x0, top - 4, label);
  if (v.wide) {
    s += picture(v.x0 + v.content * 0.52, top + 40, v.content * 0.44, ph - 80, art);
    const tx = v.x0 + 56;
    s += wrapped(tx, top + 110, title, v.content * 0.44, { size: v.type.title, fill: '#FFFFFF' })[0];
    s += bars(tx, top + 186, v.content * 0.40, 3, { size: v.type.lead, fill: '#4A4A4A' })[0];
    let x = tx;
    actions.slice(0, 2).forEach((a, i) => {
      const [svg, w] = button(a, { primary: i === 0, invert: true });
      s += at(x, top + 310, svg);
      x += w + 12;
    });
  } else {
    s += picture(v.x0 + 20, top + 20, v.content - 40, 260, art);
    const tx = v.x0 + 24;
    s += wrapped(tx, top + 300, title, v.content - 48, { size: v.type.title, fill: '#FFFFFF' })[0];
    s += bars(tx, top + 356, v.content - 48, 4, { size: v.type.lead, fill: '#4A4A4A' })[0];
    actions.slice(0, 2).forEach((a, i) => {
      s += block(v, top + 500 + i * 56, a, { primary: i === 0, invert: true, x: tx, w: v.content - 48 });
    });
  }
  return { h: top - y + ph + v.secY * 0.6, svg: s };
}

/** One card anatomy: badge, title, body, labelled facts, action last. `feature` = larger, with a price slot. */
function card(v, x, y, w, { title, density = 'compact', badge, action = 'Open →', body = 2, facts = 0, primary, minH = 0 }) {
  const pad = density === 'feature' ? 32 : 24;
  let yy = y + pad;
  let s = '';
  if (badge) {
    s += rect(x + pad, yy, badge.length * 7.5 + 18, 22, { fill: '#E3F7EF', r: 11 }) + text(x + pad + 9, yy + 15, badge, { size: 12, weight: 600, fill: '#047857' });
    yy += 34;
  }
  const [tsvg, th] = wrapped(x + pad, yy, title, w - 2 * pad, { size: density === 'feature' ? 22 : 18, lh: 1.25 });
  s += tsvg;
  yy += th + 8;
  if (density === 'feature') {
    s += rect(x + pad, yy + 8, 96, 30, { fill: C.bar, r: 4 }) + text(x + pad + 108, yy + 30, 'price · real data', { size: 12, fill: C.muted, mono: true });
    yy += 56;
  }
  const [bs, bh] = bars(x + pad, yy, w - 2 * pad, body, { size: 15 });
  s += bs;
  yy += bh + 10;
  for (let i = 0; i < facts; i++) {
    s += text(x + pad, yy + 14, 'Label', { size: 13, fill: C.muted }) + rect(x + pad + 70, yy + 4, Math.min(140, w - 2 * pad - 80), 10, { fill: C.bar, r: 3 });
    yy += 24;
  }
  yy += 10;
  yy += Math.max(0, minH - (yy - y + (primary ? 44 : 20) + pad));
  if (primary) {
    s += block(v, yy, primary, { x: x + pad, w: w - 2 * pad });
    yy += 44;
  } else {
    s += text(x + pad, yy + 14, action, { size: 14, weight: 600 }) + `<line x1="${x + pad}" y1="${yy + 18}" x2="${x + pad + action.length * 7.6}" y2="${yy + 18}" stroke="${C.ink}"/>`;
    yy += 20;
  }
  const h = yy - y + pad;
  return { h, svg: rect(x, y, w, h, { fill: '#FFFFFF', stroke: C.bar, r: 16 }) + s };
}

/** A grid band in `wrap`: section heading, then cards; side by side on wide (equal heights), stacked on a phone. */
function gridBand(v, y, { heading, align = 'center', cards = [], density = 'compact', label = 'Band · wide · grid' }) {
  let yy = y + v.secY;
  let s = note(v.x0, yy - 10, label);
  s += text(align === 'center' ? v.vw / 2 : v.x0, yy + v.type.section * 0.9, heading, { size: v.type.section, weight: 600, anchor: align === 'center' ? 'middle' : 'start' });
  yy += v.type.section * 1.2 + 32;
  const gap = 24;
  if (v.wide) {
    const w = (v.content - gap * (cards.length - 1)) / cards.length;
    const cx = (i) => v.x0 + i * (w + gap);
    const hmax = Math.max(...cards.map((c, i) => card(v, cx(i), yy, w, { density, ...c }).h));
    s += cards.map((c, i) => card(v, cx(i), yy, w, { density, ...c, minH: hmax }).svg).join('');
    yy += hmax;
  } else {
    for (const c of cards) {
      const b = card(v, v.x0, yy, v.content, { density, ...c });
      s += b.svg;
      yy += b.h + 16;
    }
    yy -= 16;
  }
  return { h: yy - y + v.secY, svg: s };
}

/** Numbered steps in the standard width, centred. */
function stepsBand(v, y, { heading, steps = 3, label = 'Band · standard width · one column' }) {
  const w = v.width.standard;
  const x = (v.vw - w) / 2;
  let yy = y + v.secY;
  let s = note(x, yy - 10, label);
  s += text(v.vw / 2, yy + v.type.section * 0.9, heading, { size: v.type.section, weight: 600, anchor: 'middle' });
  yy += v.type.section * 1.2 + 32;
  for (let i = 1; i <= steps; i++) {
    s += rect(x, yy, w, 92, { fill: '#FFFFFF', stroke: C.bar, r: 16 });
    s += `<circle cx="${x + 40}" cy="${yy + 46}" r="16" fill="${C.panel}"/>` + text(x + 40, yy + 51, String(i), { size: 14, weight: 600, anchor: 'middle' });
    s += text(x + 72, yy + 38, `Step ${i} title`, { size: 17, weight: 600 }) + bars(x + 72, yy + 48, w - 104, 1, { size: 15 })[0];
    yy += 108;
  }
  return { h: yy - y + v.secY - 16, svg: s };
}

/** Prose in the reading width, left: paragraphs, a heading, a code block; on wide an optional sticky aside list. */
function proseBand(v, y, { code, aside, label = 'Body · reading width · left' }) {
  const w = v.width.reading;
  let yy = y + v.secY * 0.5;
  let s = note(v.x0, yy - 8, label);
  yy += 8;
  s += bars(v.x0, yy, w, 4, { size: 17 })[0];
  yy += 4 * 25 + 24;
  s += text(v.x0, yy + v.type.section * 0.9, 'Section heading', { size: v.type.section, weight: 600 });
  yy += v.type.section * 1.3 + 12;
  s += bars(v.x0, yy, w, 3, { size: 17 })[0];
  yy += 3 * 25 + 20;
  if (code) {
    s += rect(v.x0, yy, w, 88, { fill: C.dark, r: 12 }) + text(v.x0 + 20, yy + 50, code, { size: 14, fill: '#E5E5E5', mono: true });
    yy += 88 + 24;
  }
  s += bars(v.x0, yy, w, 3, { size: 17 })[0];
  yy += 3 * 25;
  if (v.wide && aside) {
    const ax = v.x0 + w + 64;
    const aw = v.content - w - 64;
    const top = y + v.secY * 0.5;
    const rows = aside.rows ?? 4;
    s += rect(ax, top, aw, 32 + rows * 52, { fill: '#FFFFFF', stroke: C.bar, r: 16 }) + note(ax, top - 8, aside.label ?? 'Aside (sticky)');
    for (let i = 0; i < rows; i++) {
      const ry = top + 24 + i * 52;
      if (i === 0) s += rect(ax + 10, ry - 4, aw - 20, 40, { fill: C.panel, r: 8 });
      s += text(ax + 22, ry + 20, `${i + 1}`, { size: 13, weight: 600, fill: i === 0 ? C.ink : C.muted }) + rect(ax + 46, ry + 10, aw - 80, 12, { fill: i === 0 ? C.line : C.bar, r: 3 });
    }
  }
  return { h: yy - y + v.secY, svg: s };
}

/** The shared closing band: one framed ask on the other surface, a two-line close, one primary action, an art slot. */
function closingBand(v, y, band, surface) {
  const c = { ...(cfg.closing ?? {}), ...band };
  const [first = 'One line that closes.', second = 'A second, quieter line.'] = c.lines ?? [];
  const action = c.action ?? 'Primary action';
  const frame = surface === 'page' ? C.panel : C.page;
  const yy = y + v.secY;
  const fh = v.wide ? 300 : 440;
  let s = rect(v.x0, yy, v.content, fh, { fill: frame, stroke: v.wide ? C.bar : 'none', r: v.wide ? 24 : 0 });
  s += note(v.x0, yy - 6, c.label ?? 'ClosingBand · shared · one next step');
  if (v.wide) {
    const tx = v.x0 + 56;
    s += text(tx, yy + 100, first, { size: v.type.title, weight: 600 }) + text(tx, yy + 158, second, { size: v.type.title, weight: 600, fill: C.muted });
    const [b, bw] = button(action);
    s += at(tx, yy + 196, b);
    if (c.secondary) s += text(tx + bw + 24, yy + 223, c.secondary, { size: 14, weight: 600 });
    s += picture(v.x0 + v.content - 48 - 260, yy + 30, 260, fh - 60, c.art ?? 'art · closing');
  } else {
    s += picture(v.x0 + 40, yy + 16, v.content - 80, 200, c.art ?? 'art · closing');
    s += text(v.vw / 2, yy + 268, first, { size: 26, weight: 600, anchor: 'middle' }) + text(v.vw / 2, yy + 302, second, { size: 26, weight: 600, fill: C.muted, anchor: 'middle' });
    s += block(v, yy + 340, action);
    if (c.secondary) s += text(v.vw / 2, yy + 420, c.secondary, { size: 14, weight: 600, anchor: 'middle' });
  }
  return { h: v.secY + fh + v.secY, svg: s };
}

const BANDS = {
  'header-product': (v, y, b) => headerProduct(v, y, b),
  'header-article': (v, y, b) => headerArticle(v, y, b),
  'header-plate': (v, y, b) => headerPlate(v, y, b),
  grid: (v, y, b) => gridBand(v, y, b),
  steps: (v, y, b) => stepsBand(v, y, b),
  prose: (v, y, b) => proseBand(v, y, b),
  closing: (v, y, b, surface) => closingBand(v, y, b, surface),
};
/** A band or a list of bands drawn on one surface (an article header and its body read as one sheet). */
function drawBand(v, y, band, surface) {
  if (Array.isArray(band)) {
    let h = 0;
    let svg = '';
    for (const part of band) {
      const b = drawBand(v, y + h, part, surface);
      h += b.h;
      svg += b.svg;
    }
    return { h, svg };
  }
  const draw = BANDS[band.type];
  if (!draw) throw new Error(`unknown band type "${band.type}" (known: ${Object.keys(BANDS).join(', ')})`);
  return draw(v, y, band, surface);
}

// --- pages ---------------------------------------------------------------------------------------------------------
/** Stack bands with alternating surfaces (page, panel, …) between the shell's header and footer. */
function page(v, title, bands) {
  const hd = header(v);
  let y = hd.h;
  let body = '';
  bands.forEach((band, i) => {
    const surface = i % 2 === 0 ? 'page' : 'panel';
    const b = drawBand(v, y, band, surface);
    body += rect(0, y, v.vw, b.h, { fill: surface === 'page' ? C.page : C.panel }) + b.svg;
    y += b.h;
  });
  const ft = footer(v, y);
  y += ft.h;
  const h = Math.round(y);
  const caption = `${title} · ${v.kind} ${v.vw}px · L2 frame`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${v.vw}" height="${h}" viewBox="0 0 ${v.vw} ${h}">\n<title>${esc(caption)}</title>\n${body}\n${hd.svg}\n${ft.svg}\n</svg>\n`;
}

/** The component sheet: the three widths at this viewport, the card anatomy in both densities, the headline rules. */
function sheet(v) {
  let y = 40;
  let s = text(v.x0, y, `Widths at ${v.vw}px`, { size: 20, weight: 600 });
  y += 24;
  for (const [name, w, use] of [['reading', v.width.reading, 'prose, long leads'], ['standard', v.width.standard, 'one column of cards or steps'], ['wide', v.width.wide, 'grids, bands, mockups']]) {
    s += rect(v.x0, y, w, 36, { fill: C.panel, stroke: C.line, r: 6 }) + text(v.x0 + 12, y + 23, `${name} · ${w}px`, { size: 13, weight: 600, mono: true });
    s += text(v.x0, y + 54, use, { size: 12, fill: C.muted });
    y += 78;
  }
  y += 16;
  s += text(v.x0, y, 'Card anatomy: title · body · meta · action (last)', { size: 20, weight: 600 });
  y += 24;
  const w = v.wide ? 340 : v.content;
  const bx = v.wide ? v.x0 + w + 32 : v.x0;
  const a = card(v, v.x0, y, w, { title: 'Compact card', badge: 'Badge', body: 2, facts: 1 });
  const by = v.wide ? y : y + a.h + 24;
  const b = card(v, bx, by, v.wide ? 380 : v.content, { title: 'Feature card', density: 'feature', badge: 'Badge', body: 2, facts: 2, primary: cfg.closing?.action ?? 'Primary action' });
  s += note(v.x0, y + 2, 'compact · lists, grids of 3+') + a.svg + note(bx, by + 2, 'feature · pricing, primary card') + b.svg;
  y += v.wide ? Math.max(a.h, b.h) : a.h + 24 + b.h;
  const rows = cfg.headlines ?? [];
  if (rows.length) {
    y += 40;
    s += text(v.x0, y, 'Headlines', { size: 20, weight: 600 });
    y += 16;
    for (const [example, rule] of rows) {
      y += 40;
      s += text(v.x0, y, example, { size: v.wide ? 28 : 22, weight: 600 }) + text(v.x0, y + 20, rule, { size: 12, fill: C.muted });
      y += 20;
    }
  }
  y += 40;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${v.vw}" height="${y}" viewBox="0 0 ${v.vw} ${y}">\n<title>Component sheet · ${v.kind} ${v.vw}px · L2</title>\n${rect(0, 0, v.vw, y, { fill: C.page })}\n${s}\n</svg>\n`;
}

await mkdir(OUT, { recursive: true });
const written = [];
for (const kind of Object.keys(VIEWPORTS)) {
  const v = viewport(kind);
  for (const [name, p] of Object.entries(cfg.pages ?? {})) {
    const file = `page-frame--${name}--${kind}.svg`;
    await writeFile(join(OUT, file), page(v, p.title ?? name, p.bands ?? []));
    written.push(file);
  }
  const file = `components--sheet--${kind}.svg`;
  await writeFile(join(OUT, file), sheet(v));
  written.push(file);
}
console.log(written.join('\n'));
