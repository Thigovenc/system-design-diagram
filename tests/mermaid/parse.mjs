// Parses Mermaid files with the Mermaid version installed next to this file and exits 1 on
// the first file that doesn't parse. Used by CI against Mermaid 11 and 13:
//   npm install --no-save mermaid@11 jsdom && node parse.mjs ../../system-design-diagram/assets/*.mmd
import fs from 'fs';
import { JSDOM } from 'jsdom';

const dom = new JSDOM('<!doctype html><body></body>');
globalThis.window = dom.window;
globalThis.document = dom.window.document;
try { globalThis.navigator = dom.window.navigator; } catch { /* read-only in newer Node */ }
globalThis.DOMParser = dom.window.DOMParser;
globalThis.Element = dom.window.Element;
globalThis.HTMLElement = dom.window.HTMLElement;

const mermaid = (await import('mermaid')).default;
const version = JSON.parse(fs.readFileSync(new URL('./node_modules/mermaid/package.json', import.meta.url))).version;
let failed = 0;
for (const f of process.argv.slice(2)) {
  try {
    const r = await mermaid.parse(fs.readFileSync(f, 'utf8'));
    console.log(`ok   ${r.diagramType.padEnd(14)} ${f}`);
  } catch (e) {
    failed++;
    console.log(`FAIL ${f}: ${String(e.message).split('\n').slice(0, 3).join(' | ')}`);
  }
}
console.log(`Mermaid ${version}: ${process.argv.length - 2 - failed} ok, ${failed} failed`);
process.exit(failed ? 1 : 0);
