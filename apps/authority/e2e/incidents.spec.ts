// C7: Incident Command — board, drawer, verification card, close/reopen, exports, states.
import { expect, test } from '@playwright/test';
import { approveDiwali, enter } from './helpers';

test('board by status; closed incident shows its verified improvement; exports download', async ({ page }) => {
  await enter(page, './incidents');
  await expect(page.getByTestId('column-closed')).toContainText('Malkajgiri', { timeout: 15_000 });
  await expect(page.getByTestId('column-dismissed').locator('li')).toHaveCount(1);

  await page.getByTestId('incident-card-inc_bhogi_mkg').click();
  const drawer = page.getByTestId('incident-drawer');
  await expect(drawer.getByTestId('verification-card')).toHaveAttribute('data-verified', 'true');
  await expect(drawer.getByTestId('verification-effect')).toHaveText('-27.6');
  await expect(drawer.getByTestId('timeline').locator('li').first()).toContainText('Spike detected');
  await expect(drawer.getByTestId('assignments').locator('li')).toHaveCount(2);

  const pdf = page.waitForEvent('download');
  await drawer.getByTestId('export-pdf').click();
  expect((await pdf).suggestedFilename()).toBe('vayunetra-inc_bhogi_mkg.pdf');
  await page.keyboard.press('Escape');

  const xlsx = page.waitForEvent('download');
  await page.getByTestId('export-xlsx').click();
  expect((await xlsx).suggestedFilename()).toMatch(/^vayunetra-incidents-.*\.xlsx$/);
});

test('demo loop: approve → Incident Command → close → verification → reopen', async ({ page }) => {
  test.setTimeout(90_000);
  await approveDiwali(page);
  await page.getByRole('link', { name: 'Open in Incident Command' }).click();
  await expect(page.getByTestId('column-acting')).toContainText('Kukatpally', { timeout: 15_000 });
  await page.getByTestId('incident-card-inc_diwali_kkp').click();
  const drawer = page.getByTestId('incident-drawer');
  await expect(drawer.getByTestId('verification-pending')).toBeVisible();
  await expect(drawer.getByTestId('assignments').locator('li').first()).toBeVisible();
  await expect(drawer.getByTestId('citizen-reports').locator('li')).toHaveCount(2);
  await expect(drawer.getByTestId('timeline')).toContainText('Portfolio approved');

  await drawer.getByTestId('close-incident').click();
  await expect(drawer.getByTestId('verification-card')).toBeVisible({ timeout: 15_000 });
  await expect(drawer.getByTestId('progress-rail')).toHaveAttribute('data-stage', '4');
  await expect(page.getByTestId('column-closed')).toContainText('Kukatpally');

  await drawer.getByTestId('reopen-incident').click();
  await expect(page.getByTestId('column-acting')).toContainText('Kukatpally', { timeout: 15_000 });
});

test('error, empty and loading states', async ({ page }) => {
  await enter(page, './incidents', { slow: 2000 });
  await expect(page.getByTestId('state-loading')).toBeVisible();
  await enter(page, './incidents', { fail: ['/incidents'] });
  await expect(page.getByTestId('state-error')).toBeVisible({ timeout: 15_000 });
  await enter(page, './incidents', { empty: ['/incidents'] });
  await expect(page.getByText('No incidents')).toBeVisible({ timeout: 15_000 });
});
