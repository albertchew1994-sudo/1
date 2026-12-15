// Usage:
//   node render.mjs stills  W H outdir t1 t2 ...      → PNG per time (review)
//   node render.mjs frames  W H outdir FPS [workers]  → every frame as PNG
//   node render.mjs meta                              → print snap times for the score
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const [mode, Ws, Hs, out, ...rest] = process.argv.slice(2);
const W = +Ws || 1920, H = +Hs || 1080;
const url = `file://${here}/film.html?w=${W}&h=${H}`;

async function open(browser) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.on('pageerror', e => console.error('PAGE ERROR', e.message));
  await page.goto(url);
  await page.waitForFunction(() => window.filmReady === true, null, { timeout: 60000 });
  return page;
}
async function shot(page, t, file) {
  await page.evaluate(t => window.renderAt(t), t);
  await page.screenshot({ path: file, type: 'png', clip: { x: 0, y: 0, width: W, height: H } });
}

const browser = await chromium.launch({ args: ['--force-color-profile=srgb', '--disable-lcd-text'] });
if (mode === 'meta') {
  const page = await open(browser);
  console.log(JSON.stringify(await page.evaluate(() => ({ snaps: window.SNAP_TIMES, dur: window.DUR }))));
} else if (mode === 'stills') {
  mkdirSync(out, { recursive: true });
  const page = await open(browser);
  for (const ts of rest) await shot(page, +ts, path.join(out, `t${(+ts).toFixed(2).padStart(6, '0')}.png`));
} else if (mode === 'frames') {
  mkdirSync(out, { recursive: true });
  const fps = +rest[0] || 30, workers = +rest[1] || 4;
  const dur = 80, N = Math.round(dur * fps);
  const t0 = Date.now(); let done = 0;
  await Promise.all(Array.from({ length: workers }, async (_, w) => {
    const page = await open(browser);
    for (let f = w; f < N; f += workers) {
      await shot(page, f / fps, path.join(out, `f${String(f).padStart(5, '0')}.png`));
      if (++done % 150 === 0) console.log(`${done}/${N}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
  }));
  console.log(`done ${N} frames in ${((Date.now() - t0) / 1000).toFixed(0)}s`);
}
await browser.close();
