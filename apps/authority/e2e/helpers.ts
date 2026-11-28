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
