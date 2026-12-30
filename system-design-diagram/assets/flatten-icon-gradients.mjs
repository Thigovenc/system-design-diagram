// Keeps Iconify icons in colour under Mermaid 13's @mermaid-js/plugin-icons.
//
// The plugin rebuilds icons as plain shapes and drops gradients: every `url(#...)` paint
// becomes `currentColor`, so icons painted with gradients (most AWS ones in the `logos`
// pack, Kotlin, Next.js...) come out black. This replaces each gradient paint with the
// average colour of its stops before the pack reaches Mermaid. Mermaid 11 doesn't need it,
// but it does no harm there.
//
//   import { icons } from '@mermaid-js/plugin-icons';
//   import { flattenGradients } from './flatten-icon-gradients.mjs';
//   await mermaid.registerPlugins([icons]);
//   mermaid.registerIconPacks([{
//     name: 'logos',
//     loader: () => import('@iconify-json/logos').then((m) => flattenGradients(m.icons)),
//   }]);
//
// MIT, part of system-design-diagram. No icons are included: it only rewrites the pack
// you load.

const GRADIENT = /<(linearGradient|radialGradient)\b([^>]*?)(\/>|>([\s\S]*?)<\/\1>)/g;
const STOP = /<stop\b([^>]*)\/?>/g;

function attr(tag, name) {
  const m = new RegExp(`(?:^|\\s)${name}\\s*=\\s*"([^"]*)"`).exec(tag);
  return m ? m[1] : undefined;
}

function styleProp(tag, name) {
  const style = attr(tag, 'style') || '';
  const m = new RegExp(`${name}\\s*:\\s*([^;]+)`).exec(style);
  return m ? m[1].trim() : undefined;
}

function rgb(colour) {
  let c = (colour || '').trim().toLowerCase();
  if (/^#[0-9a-f]{3}$/.test(c)) c = '#' + [...c.slice(1)].map((x) => x + x).join('');
  if (/^#[0-9a-f]{6}$/.test(c)) return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const m = /^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/.exec(c);
  if (m) return m.slice(1, 4).map(Number);
  if (c === 'white' || c === '#fff') return [255, 255, 255];
  if (c === 'black') return [0, 0, 0];
  return undefined;
}

const hex = (v) => '#' + v.map((x) => Math.round(x).toString(16).padStart(2, '0')).join('');

/** The average colour of each gradient in an SVG body: { id: '#rrggbb' }. */
function gradientColours(body) {
  const stops = {};
  const parent = {};
  for (const m of body.matchAll(GRADIENT)) {
    const id = attr(m[2], 'id');
    if (!id) continue;
    const href = attr(m[2], 'href') || attr(m[2], 'xlink:href');
    if (href && href.startsWith('#')) parent[id] = href.slice(1);
    const colours = [];
    for (const s of (m[4] || '').matchAll(STOP)) {
      const c = rgb(attr(s[1], 'stop-color') || styleProp(s[1], 'stop-color') || '#000');
      if (c) colours.push(c);
    }
    stops[id] = colours;
  }
  const out = {};
  for (const id of Object.keys(stops)) {
    let own = id;
    for (let hops = 0; stops[own] && !stops[own].length && parent[own] && hops < 8; hops++)
      own = parent[own];                     // a gradient that only borrows another's stops
    const list = stops[own] || [];
    if (!list.length) continue;
    const avg = [0, 1, 2].map((k) => list.reduce((a, c) => a + c[k], 0) / list.length);
    out[id] = hex(avg);
  }
  return out;
}

/** One icon body with its gradient paints replaced by solid colours. */
export function flattenBody(body) {
  const colours = gradientColours(body);
  if (!Object.keys(colours).length) return body;
  return body
    .replace(/url\(\s*['"]?#([^)'"\s]+)['"]?\s*\)/g, (whole, id) => colours[id] || whole)
    .replace(GRADIENT, '');
}

/** A copy of an Iconify JSON pack with every icon's gradients flattened. */
export function flattenGradients(pack) {
  const icons = {};
  for (const [name, icon] of Object.entries(pack.icons || {}))
    icons[name] = { ...icon, body: flattenBody(icon.body) };
  return { ...pack, icons };
}
