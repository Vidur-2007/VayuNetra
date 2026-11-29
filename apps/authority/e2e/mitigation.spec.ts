// C5 + C6: Mitigation Studio — editable assumptions, sliders, optimiser, compare, approval → report.
import { expect, test, type Page } from '@playwright/test';
import { enter } from './helpers';

const URL = './mitigation/inc_diwali_kkp';

/** Wait until the recorded run is waiting for approval (the approval panel asks for a portfolio). */
async function untilAwaiting(page: Page) {
  await expect(page.getByTestId('approval')).toContainText('Run the optimiser and choose a portfolio', { timeout: 40_000 });
}

test('sliders and edited assumptions drive the manual scenario', async ({ page }) => {
  await enter(page, URL, { speed: 12 });
  await expect(page.getByTestId('source-sliders')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('outputs')).toContainText('Choose actions, move a slider');
  await page.getByTestId('slider-other').fill('60');
  await expect(page.getByTestId('immediate-range')).toBeVisible();
  const first = await page.getByTestId('immediate-range').textContent();
  await page.getByTestId('slider-other').fill('100');
  await expect(page.getByTestId('immediate-range')).not.toHaveText(first ?? '');

  // Every cost and effect is an editable assumption.
  await page.getByTestId('cost-act_burning_patrol').fill('99000');
  await expect(page.getByTestId('action-act_burning_patrol')).toContainText('Edited · reset');
  await page.getByTestId('action-act_burning_patrol').getByRole('checkbox').check();
  await page.getByTestId('use-selected').click();
  await expect(page.getByTestId('immediate-range')).toBeVisible();
  await expect(page.getByTestId('observed-output')).toContainText('Not yet');
});

test('budget changes the portfolio; compare; approve resumes the run and shows the report', async ({ page }) => {
  await enter(page, URL, { speed: 12 });
  await untilAwaiting(page);

  await page.getByTestId('budget-input').fill('300000');
  await page.getByTestId('run-optimiser').click();
  const card = page.getByTestId('portfolio-card').first();
  await expect(card).toBeVisible();
  const big = await card.locator('ol li').count();

  await page.getByTestId('budget-input').fill('60000');
  await page.getByTestId('run-optimiser').click();
  await expect.poll(async () => card.locator('ol li').count()).toBeLessThan(big);

  await page.getByTestId('budget-b').fill('600000');
  await page.getByTestId('run-compare').click();
  await expect(page.getByTestId('compare-table')).toBeVisible();
  await expect(page.getByTestId('portfolio-card')).toHaveCount(2);

  await page.getByTestId('choose-portfolio').nth(1).click();
  await page.getByTestId('approve-note').fill('Approved at the evening review.');
  await page.getByTestId('approve-assign').click();

  await expect(page).toHaveURL(/incident\/inc_diwali_kkp/);
  await expect(page.getByTestId('report-panel')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('report-alerts').locator('[lang="te"]')).not.toBeEmpty();
  await expect(page.getByTestId('citations').locator('li').first()).toBeVisible();
  await expect(page.getByTestId('agent-node-reporter')).toHaveAttribute('data-state', 'done');
});

test('optimiser error is shown; picker when no incident is given', async ({ page }) => {
  await enter(page, URL, { speed: 12, fail: ['/mitigation/optimise'] });
  await untilAwaiting(page);
  await page.getByTestId('run-optimiser').click();
  await expect(page.getByTestId('optimiser-error')).toBeVisible();

  await enter(page, './mitigation', { speed: 12 });
  await expect(page.getByTestId('mitigation-incidents')).toBeVisible({ timeout: 20_000 });
});

test('edited assumptions reach the optimiser (actions_override)', async ({ page }) => {
  await enter(page, URL, { speed: 12 });
  await expect(page.getByTestId('approval')).toContainText('Run the optimiser and choose a portfolio', { timeout: 40_000 });
  await page.getByTestId('cost-act_burning_patrol').fill('5000');
  await expect(page.getByTestId('optimiser-basis')).toContainText('1 edited assumption');
  await page.getByTestId('run-optimiser').click();
  await expect(page.getByTestId('portfolio-card').first()).toContainText('uses your edited assumptions');
});
