// D-P3: Report — camera-first capture, compression, location, consent gate, status tracking.
import path from 'node:path';
import { expect, test } from '@playwright/test';

const FIXTURE_PHOTO = path.resolve(import.meta.dirname, '../public/hero-fallback.jpg');

test('submit is disabled until consent is given', async ({ page }) => {
  await page.goto('/app/report');
  await expect(page.getByTestId('submit-report')).toBeDisabled();
  await page.locator('input[type=checkbox]').check();
  await expect(page.getByTestId('submit-report')).toBeEnabled();
});

test('location is found or falls back to the saved ward', async ({ page, context }) => {
  await context.grantPermissions(['geolocation']);
  await context.setGeolocation({ latitude: 17.39, longitude: 78.48 });
  await page.goto('/app/report');
  await expect(page.getByTestId('location-status')).toHaveText(/Location found|Using your selected ward's location/, { timeout: 10_000 });
});

test('taking a photo shows a compressed preview and a retake option', async ({ page }) => {
  await page.goto('/app/report');
  await page.setInputFiles('[data-testid=photo-input]', FIXTURE_PHOTO);
  await expect(page.getByRole('button', { name: 'Retake photo' })).toBeVisible({ timeout: 10_000 });
  await expect(page.locator('main img[alt=""]')).toBeVisible();
});

test('submitting a report progresses from received to linked to an incident', async ({ page }) => {
  await page.goto('/app/report');
  await page.locator('textarea').fill('Smoke smell near the market.');
  await page.locator('input[type=checkbox]').check();
  await page.getByTestId('submit-report').click();

  const status = page.getByTestId('report-status');
  await expect(status).toBeVisible({ timeout: 5_000 });
  await expect(status).toHaveText('Linked to incident', { timeout: 10_000 });
});
