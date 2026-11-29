// D5 exit check: landing LCP under 2.5s on a throttled mobile profile. Run against a production
// preview build: `npm run build && npm run preview -- --port 4173 &` then `node scripts/measure-lcp.mjs`.
import { chromium } from 'playwright';

const url = process.argv[2] ?? 'http://localhost:4173/';

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true });
const client = await page.context().newCDPSession(page);

// Approximates a throttled mid-range mobile profile (Lighthouse's "Slow 4G" + 4x CPU slowdown).
await client.send('Network.enable');
await client.send('Network.emulateNetworkConditions', {
  offline: false,
  downloadThroughput: (1.6 * 1024 * 1024) / 8,
  uploadThroughput: (750 * 1024) / 8,
  latency: 150,
});
await client.send('Emulation.setCPUThrottlingRate', { rate: 4 });

await page.goto(url, { waitUntil: 'load' });
await page.waitForTimeout(500);

const lcp = await page.evaluate(
  () =>
    new Promise((resolve) => {
      let latest = 0;
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) latest = entry.startTime;
      }).observe({ type: 'largest-contentful-paint', buffered: true });
      // LCP can still update after load under throttling; give it a beat before reading the final value.
      setTimeout(() => resolve(latest), 1500);
    }),
);

console.log(`LCP: ${Math.round(lcp)} ms (${lcp < 2500 ? 'PASS' : 'FAIL'}, budget 2500 ms)`);
await browser.close();
process.exit(lcp < 2500 ? 0 : 1);
