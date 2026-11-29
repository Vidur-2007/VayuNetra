// C10 + C11: plume/scenario layer, exposure overlays, replay controls and hotspot movement.
import { expect, test } from '@playwright/test';
import { enter, layerList } from './helpers';

test('plume cone: baseline, then with actions once a portfolio exists', async ({ page }) => {
  test.setTimeout(90_000);
  await enter(page, './', { speed: 12 });
  await expect(page.locator('.vn-inc')).toHaveCount(1, { timeout: 15_000 });
  let list = await layerList(page);
  await list.getByTestId('layer-scenario').check();
  await expect(page.locator('path.vn-plume')).toHaveCount(1);
  const toggle = page.getByTestId('scenario-toggle');
  await expect(toggle.getByRole('radio', { name: 'With actions' })).toBeDisabled();

  // Build a portfolio in the Studio, come back: "With actions" draws the smaller cone on top.
  await page.goto('./mitigation/inc_diwali_kkp');
  await expect(page.getByTestId('approval')).toContainText('Run the optimiser and choose a portfolio', { timeout: 40_000 });
  await page.getByTestId('run-optimiser').click();
  await expect(page.getByTestId('portfolio-card').first()).toBeVisible();
  await page.goto('./');
  list = await layerList(page);
  await list.getByTestId('layer-scenario').check();
  await toggle.getByRole('radio', { name: 'With actions' }).click();
  await expect(page.locator('path.vn-plume')).toHaveCount(2);
});

test('population and school/hospital buffers', async ({ page }) => {
  await enter(page);
  const list = await layerList(page);
  await list.getByTestId('layer-population').check();
  await expect(list.locator('li', { has: page.getByTestId('layer-population') })).toContainText('30');
  await list.getByTestId('layer-buffers').check();
  await expect(list.locator('li', { has: page.getByTestId('layer-buffers') })).toContainText(/\d{3,}/, { timeout: 20_000 });
});

test('replay controls step the clock; hotspots move and the slider scrubs their path', async ({ page }) => {
  await enter(page);
  await expect(page.locator('.vn-st').first()).toBeVisible();
  await page.getByTestId('replay-indicator').click();
  const controls = page.getByTestId('replay-controls');
  const before = await controls.getByTestId('replay-clock').textContent();
  await controls.getByTestId('replay-step').click();
  await expect(controls.getByTestId('replay-clock')).not.toHaveText(before ?? '');
  await controls.getByTestId('replay-step').click();
  await page.keyboard.press('Escape');
  const slider = page.getByTestId('hotspot-slider');
  await expect(slider).toBeVisible({ timeout: 15_000 });
  await slider.getByRole('slider').fill('0');
  await expect(slider).not.toContainText('now');

  await page.getByTestId('replay-indicator').click();
  await controls.getByTestId('replay-play').click();
  await expect(controls.getByTestId('replay-play')).toHaveAttribute('aria-pressed', 'true');
  await controls.getByTestId('replay-stop').click();
  await expect(controls.getByTestId('replay-clock')).toContainText('Replay is off');
});
