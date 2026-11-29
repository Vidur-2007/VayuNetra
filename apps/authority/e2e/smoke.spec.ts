// Smoke (C0.7): demo sign-in, then every one of the six routes renders inside the shell in mock mode.
import { expect, test, type Page } from '@playwright/test';

const ROUTES: { path: string; heading: RegExp }[] = [
  { path: './', heading: /City Map/ },
  { path: './incident/inc_diwali_kkp', heading: /PM2\.5 spike · Kukatpally/ },
  { path: './forecast', heading: /Forecast & Early Warning/ },
  { path: './mitigation', heading: /Mitigation Studio/ },
  { path: './incidents', heading: /Incident Command/ },
  { path: './trust', heading: /Trust & Model Centre/ },
];

async function signIn(page: Page) {
  await page.goto('./');
  await expect(page).toHaveURL(/\/authority\/sign-in$/);
  await page.getByTestId('enter-authority').click();
  await expect(page).toHaveURL(/\/authority\/?$/);
}

test('sign in and visit all six screens in mock mode', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  await signIn(page);
  await expect(page.getByTestId('mock-badge')).toBeVisible();
  await expect(page.getByTestId('city-map')).toBeVisible();

  for (const r of ROUTES) {
    await page.goto(r.path);
    await expect(page.getByRole('heading', { level: 1, name: r.heading })).toBeAttached();
    await expect(page.getByTestId('error-boundary')).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

test('navigation and command palette', async ({ page, isMobile }) => {
  await signIn(page);
  // Desktop: persistent sidebar. Mobile: the same nav inside a sheet.
  let nav = page.getByTestId('sidebar');
  if (isMobile) {
    await page.getByRole('button', { name: 'Open menu' }).click();
    nav = page.getByRole('dialog');
  }
  await expect(nav).toBeVisible();
  await nav.getByTestId('nav-trust').click();
  await expect(page.getByRole('heading', { level: 1, name: /Trust & Model Centre/ })).toBeVisible();
  await expect(page.getByTestId('sources-table')).toBeVisible();

  await page.getByTestId('search-trigger').click();
  await page.getByTestId('palette-input').fill('Forecast');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: /Forecast & Early Warning/ })).toBeVisible();
});

test('recorded investigation streams agent steps', async ({ page }) => {
  await signIn(page);
  await page.goto('./incident/inc_diwali_kkp');
  const feed = page.getByTestId('step-feed');
  await expect(feed.locator('li').first()).toBeVisible({ timeout: 15_000 });
  await expect.poll(async () => feed.locator('li').count(), { timeout: 15_000 }).toBeGreaterThan(3);
});

test('the VayuNetra logo links back to the main page', async ({ page }) => {
  await page.goto('./sign-in');
  await expect(page.getByTestId('logo-home')).toHaveAttribute('href', '/');
  await page.getByTestId('enter-authority').click();
  // Sidebar logo on desktop; on phones the sidebar is inside the menu sheet.
  const logo = page.getByTestId('logo-home').locator('visible=true');
  if (await logo.count()) await expect(logo.first()).toHaveAttribute('href', '/');
});
