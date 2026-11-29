// Integration I6: cross-app demo path (master §13) against the integrated stack on ONE origin (:5173).
// `npm run dev` serves the citizen app at /, the authority app at /authority/ (proxied) and A + B at /api (proxied).
// Run: npm run test:e2e   (reuses an already running `npm run dev`)
import { existsSync } from 'node:fs';
import { defineConfig, devices } from '@playwright/test';

const BASE = 'http://localhost:5173';
const edgeMissing =
  (process.platform === 'darwin' && !existsSync('/Applications/Microsoft Edge.app')) ||
  (process.platform === 'linux' && !existsSync('/opt/microsoft/msedge/msedge'));
if (edgeMissing) console.warn('[playwright] Microsoft Edge is not installed: skipping the msedge project.');

export default defineConfig({
  testDir: './e2e',
  timeout: 240_000,                 // a real investigation runs inside the demo path
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,                       // one shared backend and one replay clock
  retries: 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'e2e/playwright-report' }]],
  outputDir: 'e2e/test-results',
  use: { baseURL: BASE, trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    ...(edgeMissing ? [] : [{ name: 'msedge', use: { ...devices['Desktop Edge'], channel: 'msedge', viewport: { width: 1440, height: 900 } } }]),
    { name: 'mobile-chrome', use: { ...devices['Pixel 7'], viewport: { width: 360, height: 780 } } },
  ],
  webServer: {
    command: 'npm run dev',
    url: `${BASE}/api/health`,
    reuseExistingServer: true,
    timeout: 240_000,
  },
});
