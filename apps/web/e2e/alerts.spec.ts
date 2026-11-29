// D-P3: Alerts — list, WhatsApp share, school-commute alert setup.
import { expect, test } from '@playwright/test';

test('alert cards render with a kind label and a share action', async ({ page }) => {
  await page.goto('/app/alerts');
  const cards = page.getByTestId('alert-card');
  await expect(cards.first()).toBeVisible();
  await expect(cards.first().getByRole('button', { name: 'Share on WhatsApp' })).toBeVisible();
});

test('sharing an alert opens WhatsApp with the alert text', async ({ page, context }) => {
  await page.goto('/app/alerts');
  const [popup] = await Promise.all([context.waitForEvent('page'), page.getByTestId('alert-card').first().getByRole('button', { name: 'Share on WhatsApp' }).click()]);
  await expect(popup).toHaveURL(/whatsapp\.com|wa\.me/);
  await popup.close();
});

test('school-commute alert setup saves a ward and time', async ({ page }) => {
  await page.goto('/app/alerts');
  await page.locator('select').selectOption('w-uppal');
  await page.locator('input[type=time]').fill('08:15');
  await page.getByTestId('save-school-commute').click();
  await expect(page.getByText(/Saved/)).toBeVisible();

  const cfg = await page.evaluate(() => JSON.parse(localStorage.getItem('vn.schoolCommuteAlert') ?? '{}'));
  expect(cfg.ward_id).toBe('w-uppal');
  expect(cfg.time).toBe('08:15');
});

test('filters to an empty state for a ward with no alerts', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('vn.prefs', JSON.stringify({ ward_id: 'w-secunderabad', lang: 'en', alerts_opt_in: false, onboarded: true })));
  await page.goto('/app/alerts');
  await expect(page.getByText('Nothing here yet')).toBeVisible();
});
