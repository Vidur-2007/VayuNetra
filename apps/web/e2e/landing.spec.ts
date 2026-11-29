// D-P3: Landing — hero, five live-stat sections, portal cards, language switch, footer.
import { expect, test } from '@playwright/test';

test('hero shows headline, subhead and primary CTA', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('h1')).toContainText('Know your air');
  await expect(page.getByText('Live pollution monitoring')).toBeVisible();
  await expect(page.getByTestId('cta-open-map')).toBeVisible();
});

test('five live sections are reachable by scrolling, one claim each', async ({ page }) => {
  await page.goto('/');
  const titles = ['What is the air like', 'Where are the hotspots', 'Why is it happening', 'What happens next', 'What should we do'];
  for (const title of titles) {
    const heading = page.getByText(title, { exact: true });
    await heading.scrollIntoViewIfNeeded();
    await expect(heading).toBeVisible();
  }
});

test('portal cards link to the citizen app and the authority placeholder', async ({ page }) => {
  await page.goto('/');
  await page.getByText('Citizen', { exact: true }).scrollIntoViewIfNeeded();
  await page.getByRole('link', { name: 'Open VayuNetra' }).click();
  await expect(page).toHaveURL(/\/app\/welcome$/);

  await page.goto('/');
  await page.getByRole('link', { name: 'Authority', exact: true }).scrollIntoViewIfNeeded();
  await page.getByRole('link', { name: 'Authority', exact: true }).click();
  await expect(page).toHaveURL(/\/authority$/);
});

test('language switch changes the headline language', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('radio', { name: 'తెలుగు' }).click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'te');
  await expect(page.locator('h1')).toContainText('మీ గాలిని');
});

test('footer names data sources and the simulated-data note', async ({ page }) => {
  await page.goto('/');
  await page.locator('footer').scrollIntoViewIfNeeded();
  await expect(page.locator('footer')).toContainText('OpenAQ');
  await expect(page.locator('footer')).toContainText('always labelled');
});
