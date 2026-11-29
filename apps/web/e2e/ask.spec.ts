// D-P3: Ask — text question -> streamed SSE answer with citations, read aloud. Telugu covered
// explicitly per the Phase 2 exit check (a Telugu question gets a streamed, cited answer).
import { expect, test } from '@playwright/test';

test('a text question gets a streamed answer with citations', async ({ page }) => {
  await page.goto('/app/report');
  await page.getByPlaceholder('Ask about your air quality…').fill('Why does the air smell smoky today?');
  await page.getByTestId('ask-submit').click();
  const answer = page.getByTestId('ask-answer');
  await expect(answer).toBeVisible({ timeout: 10_000 });
  await expect(answer).toContainText('PM2.5', { timeout: 10_000 });
  await expect(answer.locator('li').first()).toBeVisible();
});

test('read aloud appears once an answer streams in and can be toggled', async ({ page }) => {
  await page.goto('/app/report');
  await page.getByPlaceholder('Ask about your air quality…').fill('What should I do today?');
  await page.getByTestId('ask-submit').click();
  await expect(page.getByTestId('ask-answer')).toBeVisible({ timeout: 10_000 });

  const readAloud = page.getByTestId('read-aloud');
  await expect(readAloud).toBeVisible();
  await readAloud.click();
  await expect(readAloud).toContainText('Stop');
  await readAloud.click();
  await expect(readAloud).toContainText('Read aloud');
});

test('a Telugu question gets a streamed Telugu answer with citations', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('vn.prefs', JSON.stringify({ ward_id: 'w-abids', lang: 'te', alerts_opt_in: false, onboarded: true })));
  await page.goto('/app/report');
  await page.locator('input[placeholder*="వాయు"]').fill('ఈ రోజు గాలి ఎందుకు ఇలా ఉంది?');
  await page.getByTestId('ask-submit').click();
  const answer = page.getByTestId('ask-answer');
  await expect(answer).toBeVisible({ timeout: 10_000 });
  await expect(answer).toHaveAttribute('lang', 'te');
  await expect(answer.locator('li').first()).toBeVisible();
});
