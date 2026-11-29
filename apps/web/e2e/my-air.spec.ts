// D-P3: My Air — big NAQI with band name, forecast strip, precautions, hotspots, turn on alerts.
import { expect, test, type Page } from '@playwright/test';

async function withPrefs(page: Page, wardId: string) {
  await page.addInitScript(
    (ward) => localStorage.setItem('vn.prefs', JSON.stringify({ ward_id: ward, lang: 'en', alerts_opt_in: false, onboarded: true })),
    wardId,
  );
}

test('big NAQI shows a value and a band name, with an origin badge', async ({ page }) => {
  await withPrefs(page, 'w-abids');
  await page.goto('/app');
  await expect(page.getByText(/^(Good|Satisfactory|Moderate|Poor|Very Poor|Severe)$/).first()).toBeVisible();
  await expect(page.getByText('Observed')).toBeVisible();
  await expect(page.getByText(/Dominant pollutant: PM2\.5/)).toBeVisible();
});

test('forecast strip renders a chart with a best-time-outside line', async ({ page }) => {
  await withPrefs(page, 'w-abids');
  await page.goto('/app');
  await expect(page.locator('svg').first()).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText('Best time to be outside')).toBeVisible();
});

test('precautions show a labelled cigarette-equivalent and official advisory link', async ({ page }) => {
  await withPrefs(page, 'w-abids');
  await page.goto('/app');
  await expect(page.getByText(/Roughly like smoking .* cigarettes today \(approximate\)/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Official advisory' })).toHaveAttribute('href', /cpcb\.nic\.in/);
});

test('hotspots section shows the empty state (mock has no active hotspots)', async ({ page }) => {
  await withPrefs(page, 'w-abids');
  await page.goto('/app');
  await expect(page.getByText('No active hotspots nearby')).toBeVisible();
});

test('turn on alerts persists the preference', async ({ page }) => {
  await withPrefs(page, 'w-abids');
  await page.goto('/app');
  await page.getByTestId('turn-on-alerts').click();
  const prefs = await page.evaluate(() => JSON.parse(localStorage.getItem('vn.prefs') ?? '{}'));
  expect(prefs.alerts_opt_in).toBe(true);
});
