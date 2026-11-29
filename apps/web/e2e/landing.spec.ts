// D5: Landing — sensor track hero (live worst ward), five-step story, "your street" forecast tool, portals, report box, language switch, footer.
import { expect, test } from '@playwright/test';

test('hero shows headline, the live worst ward and both calls to action', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('h1')).toContainText('The air,');
  await expect(page.locator('h1')).toContainText('made visible.');
  const card = page.getByTestId('featured-ward');
  await expect(card).toBeVisible();
  await expect(card).toContainText(/\d{2,3}/, { timeout: 10_000 });
  await expect(page.getByTestId('cta-open-map')).toHaveAttribute('href', '/authority/');
  // desktop: in the nav; phones: in the hero (no room in the nav)
  await expect(page.getByRole('link', { name: 'Open the app' }).locator('visible=true').first()).toHaveAttribute('href', '/app/welcome');
});

test('story steps change as you scroll, and the step buttons jump to them', async ({ page }) => {
  await page.goto('/');
  const steps = page.getByRole('group', { name: 'Steps' });
  for (const name of ['Monitor', 'Trace', 'Forecast', 'Act', 'Verify']) await expect(steps.getByRole('button', { name })).toBeAttached();
  await steps.scrollIntoViewIfNeeded();
  await steps.getByRole('button', { name: 'Verify' }).click();
  await expect(steps.getByRole('button', { name: 'Verify' })).toHaveAttribute('aria-current', 'step', { timeout: 10_000 });
});

test('your street: picking a ward and an hour gives forecast-based advice', async ({ page }) => {
  await page.goto('/');
  const street = page.locator('#street');
  await street.scrollIntoViewIfNeeded();
  await street.getByRole('button', { name: 'Charminar' }).click();
  await street.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(page.getByTestId('street-naqi')).toHaveText(/^\d+$/, { timeout: 10_000 });
  await expect(page.getByTestId('street-advice')).toContainText(/Charminar|run/i);
});

test('portal cards link to the citizen app and the authority app', async ({ page }) => {
  await page.goto('/');
  const portals = page.locator('.vnl-portals');
  await portals.scrollIntoViewIfNeeded();
  await portals.getByRole('link', { name: 'Open VayuNetra' }).click();
  await expect(page).toHaveURL(/\/app\/welcome$/);

  // The authority app is a separate app proxied on /authority/ (not running in this citizen-only run);
  // the root e2e follows the link against the integrated stack.
  await page.goto('/');
  const authority = page.locator('.vnl-portals').getByRole('link', { name: 'Authority', exact: true });
  await authority.scrollIntoViewIfNeeded();
  await expect(authority).toHaveAttribute('href', '/authority/');
});

test('report box hands the text to the report form', async ({ page }) => {
  await page.goto('/');
  const box = page.getByLabel('Street or landmark');
  await box.scrollIntoViewIfNeeded();
  await box.fill('behind Ameerpet metro, garbage burning');
  await page.locator('footer').getByRole('button', { name: 'Send' }).click();
  await expect(page).toHaveURL(/\/app\/report\?text=/);
  await expect(page.locator('textarea').first()).toHaveValue('behind Ameerpet metro, garbage burning');
});

test('language switch changes the headline language', async ({ page }) => {
  await page.goto('/');
  await page.locator('header').getByRole('radio', { name: 'తెలుగు' }).click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'te');
  await expect(page.locator('h1')).toContainText('గాలి,');
});

test('footer names data sources and the simulated-data note', async ({ page }) => {
  await page.goto('/');
  await page.locator('footer').scrollIntoViewIfNeeded();
  await expect(page.locator('footer')).toContainText('OpenAQ');
  await expect(page.locator('footer')).toContainText('always labelled');
});
