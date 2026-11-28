// C1 + C2: City Map layers, drawer with provenance, live incident, and every screen state.
import { expect, test } from '@playwright/test';
import { enter, layerList, openDrawerFrom } from './helpers';

const OFF_LAYERS = ['heat', 'industrial', 'construction', 'school', 'hospital'];

test('every layer renders from mocks', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await enter(page);
  await expect(page.getByTestId('city-map')).toBeVisible();
  const list = await layerList(page);
  for (const id of OFF_LAYERS) await list.getByTestId(`layer-${id}`).check();
  // Every switched-on layer reports a count (not an error and not still loading).
  for (const id of ['wards', 'hotspots', 'fires', 'stations', ...OFF_LAYERS]) {
    const row = list.locator('li', { has: page.getByTestId(`layer-${id}`) });
    await expect(row).toContainText(/\d+|None/, { timeout: 15_000 });
    await expect(row).not.toContainText('Failed');
  }
  await expect(page.locator('.leaflet-heatmap-layer, canvas.leaflet-heatmap-layer')).toHaveCount(1);
  await expect(page.locator('.vn-st').first()).toBeVisible();
  await expect(page.locator('.vn-cluster').first()).toBeVisible();
  expect(errors).toEqual([]);
});

test('drawer shows provenance for a station and a ward', async ({ page, isMobile }) => {
  await enter(page);
  const drawer = await openDrawerFrom(page, page.locator('.vn-st').nth(6), isMobile);
  await expect(drawer.getByTestId('provenance-chip').first()).toBeVisible();
  await expect(drawer.getByTestId('station-health')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(drawer).toHaveCount(0);

  await page.getByRole('button', { name: 'Moosapet' }).click();
  await expect(drawer).toContainText('Readings');
  await expect(drawer.getByTestId('origin-badge').first()).toBeVisible();
  await expect(page).toHaveURL(/ward=W-KKP-03/);
});

test('a new incident appears without refresh and opens from the drawer', async ({ page, isMobile }) => {
  await enter(page, './', { speed: 8 });
  await expect(page.locator('.vn-inc')).toHaveCount(1, { timeout: 15_000 });
  await expect(page.getByTestId('kpi-strip')).toContainText('Open the latest');
  const drawer = await openDrawerFrom(page, page.locator('.vn-inc'), isMobile);
  await drawer.getByTestId('open-incident').click();
  await expect(page).toHaveURL(/incident\/inc_diwali_kkp/);
});

test('error with retry, empty and loading states', async ({ page }) => {
  await enter(page, './', { fail: ['/hotspots'], empty: ['/fires'], slow: 1500 });
  await expect(page.getByTestId('kpi-tile').first().locator('[aria-hidden]').first()).toBeVisible();
  const list = await layerList(page);
  const hot = list.locator('li', { has: page.getByTestId('layer-hotspots') });
  await expect(hot).toContainText('Failed · Retry', { timeout: 15_000 });
  await expect(list.locator('li', { has: page.getByTestId('layer-fires') })).toContainText('None', { timeout: 15_000 });
  await expect(page.getByTestId('state-stale')).toBeVisible();
});

test('whole-map error state', async ({ page }) => {
  await enter(page, './', { fail: ['/meta/wards', '/air/wards'] });
  await expect(page.getByTestId('state-error')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId('state-error').getByRole('button', { name: 'Retry' })).toBeVisible();
});
