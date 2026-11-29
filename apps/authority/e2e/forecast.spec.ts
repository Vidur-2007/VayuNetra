// C4: Forecast & Early Warning — Diwali episode, threshold crossing, advisory, and every state.
import { expect, test } from '@playwright/test';
import { enter } from './helpers';

test('Diwali episode, crossing marker and band strip', async ({ page }) => {
  await enter(page, './forecast');
  await expect(page.getByTestId('forecast-chart')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId('episode-card')).toBeVisible();
  await expect(page.getByTestId('episode-probability')).toHaveText('82');
  await expect(page.getByTestId('episode-card')).toContainText('Stage II');
  await expect(page.getByTestId('crossing-text')).toContainText('Above the NAQI 200 line until 02:00');
  await expect(page.getByTestId('band-strip').locator('span')).toHaveCount(24);
  await expect(page.getByTestId('forecast-chart').locator('.recharts-reference-dot')).toHaveCount(1);
  await expect(page.getByTestId('mae-table')).toContainText('CAMS');
  await expect(page.getByTestId('ward-risk-list').locator('li').first()).toContainText('Kukatpally');
});

test('switch pollutant and target', async ({ page }) => {
  await enter(page, './forecast');
  await page.getByRole('radio', { name: 'NAQI' }).click();
  await expect(page).toHaveURL(/pollutant=naqi/);
  await expect(page.getByTestId('forecast-summary')).toContainText('Peak');
  await expect(page.getByTestId('forecast-summary')).not.toContainText('µg/m³');
  await page.getByRole('radio', { name: 'Station' }).click();
  await expect(page.getByTestId('target-picker')).toHaveValue('st-sanathnagar');
  await expect(page.getByTestId('forecast-chart')).toBeVisible();
});

test('issue advisory: a person sends it, B translates it', async ({ page }) => {
  await enter(page, './forecast');
  await expect(page.getByTestId('episode-card')).toBeVisible({ timeout: 15_000 });
  await page.getByTestId('issue-advisory').click();
  const dlg = page.getByTestId('advisory-dialog');
  await expect(dlg.getByTestId('advisory-message')).toHaveValue(/Kukatpally/);
  await dlg.getByTestId('advisory-send').click();
  await expect(dlg.getByTestId('advisory-sent')).toBeVisible();
  await expect(dlg.locator('[lang="te"]')).not.toBeEmpty();
  await expect(dlg.locator('[lang="hi"]')).not.toBeEmpty();
});

test('advisory send error stays in the dialog', async ({ page }) => {
  await enter(page, './forecast', { fail: ['/alerts'] });
  await page.getByTestId('issue-advisory').click();
  await page.getByTestId('advisory-send').click();
  await expect(page.getByTestId('advisory-dialog').getByRole('alert')).toContainText('Not sent');
  await expect(page.getByTestId('advisory-send')).toHaveText('Retry send');
});

test('error, empty and stale states', async ({ page }) => {
  await enter(page, './forecast', { fail: ['/forecast'] });
  await expect(page.getByTestId('state-error')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId('state-error').getByRole('button', { name: 'Retry' })).toBeVisible();

  await enter(page, './forecast', { empty: ['/forecast', '/episodes'] });
  await expect(page.getByText('No forecast for this place yet')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/No episode expected/)).toBeVisible();

  // A's template forecast for another ward was issued long before "now": stale banner.
  await enter(page, './forecast?kind=ward&id=W-KKP-03&pollutant=pm25');
  await expect(page.getByTestId('state-stale')).toBeVisible({ timeout: 15_000 });
});

test('loading skeleton while the forecast is on its way', async ({ page }) => {
  await enter(page, './forecast', { slow: 2500 });
  await expect(page.getByTestId('state-loading').first()).toBeVisible();
});
