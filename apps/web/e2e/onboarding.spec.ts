// D-P3: Onboarding — one question per step, choices persist to localStorage.
import { expect, test } from '@playwright/test';

test('location -> language -> alerts, then lands on My Air', async ({ page }) => {
  await page.goto('/app/welcome');

  await expect(page.getByText('Where are you?')).toBeVisible();
  await page.getByRole('button', { name: 'Kukatpally' }).click();
  await page.getByTestId('onboarding-continue').click();

  await expect(page.getByText('Choose your language')).toBeVisible();
  await page.getByRole('button', { name: 'English' }).click(); // keep English so later steps stay assertable
  await page.getByTestId('onboarding-continue').click();

  await expect(page.getByText('Get air quality alerts?')).toBeVisible();
  await page.getByRole('button', { name: 'Yes, alert me' }).click();
  await page.getByTestId('onboarding-continue').click();

  await expect(page).toHaveURL(/\/app$/);
});

test('choices persist to localStorage across a reload', async ({ page }) => {
  await page.goto('/app/welcome');
  await page.getByRole('button', { name: 'Madhapur' }).click();
  await page.getByTestId('onboarding-continue').click();
  await page.getByTestId('onboarding-continue').click(); // keep default language
  await page.getByRole('button', { name: 'Not now' }).click();
  await page.getByTestId('onboarding-continue').click();

  const prefs = await page.evaluate(() => JSON.parse(localStorage.getItem('vn.prefs') ?? '{}'));
  expect(prefs.ward_id).toBe('w-madhapur');
  expect(prefs.alerts_opt_in).toBe(false);
  expect(prefs.onboarded).toBe(true);

  await page.reload();
  const prefsAfterReload = await page.evaluate(() => JSON.parse(localStorage.getItem('vn.prefs') ?? '{}'));
  expect(prefsAfterReload.ward_id).toBe('w-madhapur');
});
