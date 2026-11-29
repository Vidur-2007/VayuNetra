// D0.6 smoke test (mock mode): landing loads, every citizen route renders without hitting the error boundary.
import { expect, test, type Page } from '@playwright/test';

async function expectRendered(page: Page) {
  await expect(page.locator('#root')).not.toBeEmpty();
  await expect(page.getByTestId('error-boundary')).toHaveCount(0);
  const width = page.viewportSize()!.width;
  const docWidth = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, window.innerWidth));
  expect(docWidth, 'no horizontal scroll').toBeLessThanOrEqual(width + 1);
}

test('landing loads with hero and CTA', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('/');
  await expect(page.getByTestId('cta-open-map')).toBeVisible();
  await expectRendered(page);
  expect(errors).toEqual([]);
});

test('onboarding route renders', async ({ page }) => {
  await page.goto('/app/welcome');
  await expect(page.getByTestId('onboarding-continue')).toBeVisible();
  await expectRendered(page);
});

test('My Air renders with mock data', async ({ page }) => {
  await page.goto('/app');
  await expect(page.getByTestId('turn-on-alerts')).toBeVisible();
  await expectRendered(page);
});

test('Alerts renders', async ({ page }) => {
  await page.goto('/app/alerts');
  await expectRendered(page);
});

test('Report & Ask renders', async ({ page }) => {
  await page.goto('/app/report');
  await expect(page.getByTestId('submit-report')).toBeVisible();
  await expectRendered(page);
});

// /authority/ is the authority app itself since integration v1 (proxied on one origin), not a citizen-app
// placeholder; the root e2e (e2e/demo.spec.ts) covers it against the integrated stack.
test('ward card renders', async ({ page }) => {
  await page.goto('/app/ward/W078');
  await expectRendered(page);
});

test('unknown route shows 404', async ({ page }) => {
  await page.goto('/definitely-not-a-page');
  await expect(page.getByTestId('not-found')).toBeVisible();
});

test('citizen app pages link back to the main page', async ({ page }) => {
  await page.goto('/app');
  await page.getByTestId('app-home').click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator('h1')).toContainText('The air,');
});
