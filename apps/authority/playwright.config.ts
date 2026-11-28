// Playwright — master §12.10: chromium, msedge, mobile-chrome. The dev server runs in mock mode.
import { existsSync } from 'node:fs';
import { defineConfig, devices } from '@playwright/test';

const PORT = 5174;
const BASE = `http://localhost:${PORT}/authority/`;

// Edge must be installed on the machine (`sudo npx playwright install msedge`, or install Microsoft Edge).
// On macOS without it, the msedge project is left out with a warning instead of failing every run.
const edgeMissing = process.platform === 'darwin' && !existsSync('/Applications/Microsoft Edge.app');
if (edgeMissing) console.warn('[playwright] Microsoft Edge is not installed: skipping the msedge project.');

export default defineConfig({
  testDir: './e2e',
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: BASE,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    ...(edgeMissing ? [] : [{ name: 'msedge', use: { ...devices['Desktop Edge'], channel: 'msedge', viewport: { width: 1440, height: 900 } } }]),
    { name: 'mobile-chrome', use: { ...devices['Pixel 7'], viewport: { width: 360, height: 780 } } },
  ],
  webServer: {
    command: 'npm run dev',
    url: BASE,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    env: { VITE_API_MODE: 'mock' },
  },
});
