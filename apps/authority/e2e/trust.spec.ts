// C8: Trust & Model Centre — every number from /api/trust/* and /api/intel/metrics; placeholders labelled.
import { expect, test } from '@playwright/test';
import { enter } from './helpers';

test('sources, models, evaluation vs CAMS, limitations', async ({ page }) => {
  await enter(page, './trust');
  await expect(page.getByTestId('sources-table').locator('tbody tr')).toHaveCount(6, { timeout: 15_000 });
  await expect(page.getByTestId('sources-table')).toContainText('◇ Simulated');
  await expect(page.getByTestId('models-table')).toContainText('Forecast PM2.5');
  await expect(page.getByTestId('placeholder-note')).toBeVisible();
  await expect(page.getByTestId('error-bars').locator('.recharts-bar-rectangle')).toHaveCount(12);
  await expect(page.getByTestId('beats-cams')).toContainText('3 of 4 horizons');
  await expect(page.getByTestId('coverage')).toContainText('83');
  await expect(page.getByTestId('detection')).toContainText('86');
  await expect(page.getByTestId('attr-top1')).toContainText('placeholder');
  await expect(page.getByTestId('limitations').locator('li')).toHaveCount(7);
});

test('error, empty and stale states', async ({ page }) => {
  await enter(page, './trust', { fail: ['/trust/metrics', '/intel/metrics', '/trust/sources'] });
  await expect(page.getByTestId('state-error').first()).toBeVisible({ timeout: 15_000 });
  await enter(page, './trust', { empty: ['/trust/metrics', '/intel/metrics'] });
  await expect(page.getByText('No model has reported metrics yet')).toBeVisible({ timeout: 15_000 });
});
