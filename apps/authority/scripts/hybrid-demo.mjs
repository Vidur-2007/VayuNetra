// Hybrid demo path (C9): drives the authority app against real A and B servers and reports any mock fallback.
// Usage: start A and B, run `VITE_API_MODE=hybrid VITE_DATA_API=… VITE_INTEL_API=… npm run dev`, then
//   INTEL_API=http://127.0.0.1:8001/api node scripts/hybrid-demo.mjs <screenshot-dir>
import { chromium } from 'playwright';
const out = process.argv[2] ?? 'hybrid-shots';
await import('node:fs').then((fs) => fs.mkdirSync(out, { recursive: true }));
const APP = 'http://localhost:5174/authority';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
const fallbacks = [];
p.on('console', (m) => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); if (m.text().includes('[mock-fallback]')) fallbacks.push(m.text()); });
p.on('pageerror', (e) => errors.push('PAGEERROR ' + e.message));
await p.addInitScript(() => sessionStorage.setItem('vn.authority.session', '1'));
const step = async (name, fn) => { const t = Date.now(); try { await fn(); console.log('✓', name, `${Date.now() - t} ms`); } catch (e) { console.log('✘', name, e.message.split('\n')[0]); } await p.screenshot({ path: `${out}/${name}.png` }); };

await step('1-map', async () => {
  await p.goto(`${APP}/`);
  await p.getByTestId('city-map').waitFor();
  await p.locator('.vn-st').first().waitFor({ timeout: 15000 });
  await p.getByTestId('kpi-strip').getByRole('button').first().waitFor();
});
let incId;
await step('2-inject-event', async () => {
  const r = await fetch(`${process.env.INTEL_API ?? 'http://127.0.0.1:8001/api'}/intel/dev/inject-event`, { method: 'POST' });
  incId = (await r.json()).id;
  await p.locator('.vn-inc').first().waitFor({ timeout: 15000 });
  console.log('   incident', incId, 'toast:', await p.locator('[data-sonner-toast]').first().textContent().catch(() => 'none'));
});
await step('3-command-center', async () => {
  await p.goto(`${APP}/incident/${incId}`);
  await p.getByTestId('agent-node-human_approval').and(p.locator('[data-state="waiting"]')).waitFor({ timeout: 60000 });
  await p.getByTestId('leading-hypothesis').waitFor({ timeout: 15000 });
  console.log('   steps', await p.getByTestId('step-feed').getAttribute('data-count'), '| lead:', (await p.getByTestId('leading-hypothesis').locator('h3').textContent()), '|', await p.getByTestId('leading-hypothesis').getByTestId('range-bar').textContent());
});
await step('4-mitigation-optimise', async () => {
  await p.getByTestId('approve-findings').click();
  await p.getByTestId('run-optimiser').click();
  await p.getByTestId('portfolio-card').first().waitFor({ timeout: 20000 });
  console.log('   portfolio:', (await p.getByTestId('portfolio-card').first().textContent()).slice(0, 160));
});
await step('5-approve-report', async () => {
  await p.getByTestId('choose-portfolio').first().click();
  await p.getByTestId('approve-assign').click();
  await p.waitForURL(/incident\//);
  await p.getByTestId('report-panel').waitFor({ timeout: 30000 });
  console.log('   te alert:', (await p.getByTestId('report-alerts').locator('[lang="te"]').textContent()).slice(0, 80));
});
await step('6-incident-command', async () => {
  await p.goto(`${APP}/incidents?id=${incId}`);
  const d = p.getByTestId('incident-drawer');
  await d.getByTestId('assignments').waitFor({ timeout: 15000 });
  console.log('   assignments', await d.getByTestId('assignments').locator('li').count(), '| reports', await d.getByTestId('citizen-reports').locator('li').count().catch(() => 0));
  await d.getByTestId('close-incident').click();
  await d.getByTestId('reopen-incident').waitFor({ timeout: 15000 });
  console.log('   after close:', (await d.getByTestId('verification-card').count()) ? 'verification card' : (await d.getByTestId('verification-pending').textContent()));
});
await step('7-bhogi-verification', async () => {
  await p.goto(`${APP}/incidents?id=inc_bhogi_mkg`);
  await p.getByTestId('verification-card').waitFor({ timeout: 15000 });
  console.log('   verified:', await p.getByTestId('verification-card').getAttribute('data-verified'), await p.getByTestId('verification-effect').textContent());
});
await step('8-trust', async () => {
  await p.goto(`${APP}/trust`);
  await p.getByTestId('error-bars').waitFor({ timeout: 15000 });
  console.log('   attr top1:', (await p.getByTestId('attr-top1').textContent()).slice(0, 80));
});
await step('9-forecast', async () => {
  await p.goto(`${APP}/forecast`);
  await p.getByTestId('forecast-chart').or(p.getByTestId('state-error')).or(p.getByText('No forecast for this place yet')).first().waitFor({ timeout: 15000 });
  console.log('   forecast:', (await p.getByTestId('forecast-summary').textContent().catch(() => 'no summary')).slice(0, 120));
});
console.log('mock badge:', await p.getByTestId('mock-badge').count() ? await p.getByTestId('mock-badge').textContent() : 'not shown (no fallbacks)');
console.log('fallbacks:', fallbacks.length, fallbacks.slice(0, 5));
console.log('console errors:', errors.length, errors.slice(0, 8));
await b.close();
