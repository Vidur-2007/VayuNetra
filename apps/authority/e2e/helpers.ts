import { expect, type Page } from '@playwright/test';

export interface MockFlags {
  fail?: string[];
  empty?: string[];
  slow?: number;
  speed?: number;
}

/** Set mock switches (src/mocks/flags.ts) before the app loads, then demo sign-in. */
export async function enter(page: Page, path = './', flags: MockFlags = {}) {
  await page.addInitScript((f) => {
    localStorage.setItem('vn.mock.fail', (f.fail ?? []).join(','));
    localStorage.setItem('vn.mock.empty', (f.empty ?? []).join(','));
    localStorage.setItem('vn.mock.slow', String(f.slow ?? 0));
    localStorage.setItem('vn.mock.speed', String(f.speed ?? 1));
    sessionStorage.setItem('vn.authority.session', '1');
  }, flags);
  await page.goto(path);
  await expect(page.locator('#main')).toBeVisible();
}

/** Open the layer list (always visible on desktop, behind a button on narrow screens). */
export async function layerList(page: Page) {
  // The map (and its layer panel) is a lazy chunk: wait for it before deciding desktop vs phone.
  await expect(page.getByTestId('city-map')).toBeVisible();
  const toggle = page.getByTestId('layers-toggle');
  if (await toggle.isVisible()) await toggle.click();
  return page.getByTestId('layer-list').locator('visible=true');
}

/** Leaflet on touch devices answers taps, not synthetic mouse clicks. */
export async function press(locator: import('@playwright/test').Locator, isMobile: boolean) {
  if (isMobile) await locator.tap();
  else await locator.click();
}

/** Tap/click a map marker until the drawer opens (markers can move while the map pans or the KPI strip loads). */
export async function openDrawerFrom(page: Page, marker: import('@playwright/test').Locator, isMobile: boolean) {
  await expect(page.getByTestId('kpi-strip').getByRole('button').first()).toBeVisible();
  await expect(async () => {
    await press(marker, isMobile);
    await expect(page.getByTestId('map-drawer')).toBeVisible({ timeout: 1500 });
  }).toPass({ timeout: 15_000 });
  return page.getByTestId('map-drawer');
}

/** Run the demo path up to approval: wait for the run, optimise at ₹3 lakh, choose, approve. */
export async function approveDiwali(page: Page) {
  await enter(page, './mitigation/inc_diwali_kkp', { speed: 12 });
  await expect(page.getByTestId('approval')).toContainText('Run the optimiser and choose a portfolio', { timeout: 40_000 });
  await page.getByTestId('run-optimiser').click();
  await page.getByTestId('choose-portfolio').first().click();
  await page.getByTestId('approve-assign').click();
  await expect(page).toHaveURL(/incident\/inc_diwali_kkp/);
  await expect(page.getByTestId('report-panel')).toBeVisible({ timeout: 30_000 });
}
