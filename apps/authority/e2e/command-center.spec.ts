// C3: Agent Command Center against the recorded Diwali stream (src/mocks/streams/inv_diwali_kkp.jsonl).
// The key rule: a node or edge changes state only when its SSE event has arrived.
import { expect, test, type Page } from '@playwright/test';
import { enter } from './helpers';

const URL = './incident/inc_diwali_kkp';

/** Snapshot of the graph: steps received (feed count), graph seq, and every node's state + since. */
async function graphSnapshot(page: Page) {
  return page.evaluate(() => {
    const feed = document.querySelector('[data-testid="step-feed"]');
    const svg = document.querySelector('[data-testid="agent-graph"]');
    const nodes = [...document.querySelectorAll('[data-testid^="agent-node-"]')].map((n) => ({
      id: n.getAttribute('data-testid')!.replace('agent-node-', ''),
      state: n.getAttribute('data-state'),
      since: Number(n.getAttribute('data-since')),
    }));
    const edges = [...document.querySelectorAll('[data-testid^="agent-edge-"][data-lit]')].map((e) => Number(e.getAttribute('data-lit')));
    const kinds = [...document.querySelectorAll('[data-testid="step-feed"] li')].map((li) => li.getAttribute('data-kind'));
    return {
      received: Number(feed?.getAttribute('data-count') ?? 0),
      seq: Number(svg?.getAttribute('data-seq') ?? 0),
      nodes,
      edges,
      kinds,
      hypotheses: !!document.querySelector('[data-testid="leading-hypothesis"]'),
    };
  });
}

test('recorded stream plays end to end; nothing changes before its event', async ({ page }) => {
  await enter(page, URL, { speed: 6 });
  await expect(page.getByTestId('agent-graph')).toBeVisible();

  const deadline = Date.now() + 40_000;
  let last = await graphSnapshot(page);
  let samples = 0;
  while (Date.now() < deadline) {
    const s = await graphSnapshot(page);
    samples++;
    // The graph never runs ahead of the steps that have arrived.
    expect(s.seq).toBeLessThanOrEqual(s.received);
    for (const n of s.nodes) if (n.state !== 'idle') expect(n.since, `${n.id} changed at seq ${n.since}`).toBeLessThanOrEqual(s.received);
    for (const lit of s.edges) expect(lit).toBeLessThanOrEqual(s.received);
    // Before any step every node is idle.
    if (s.received === 0) expect(s.nodes.every((n) => n.state === 'idle')).toBe(true);
    // Hypotheses only after the ranking event.
    if (s.hypotheses) expect(s.kinds).toContain('hypothesis_ranked');
    last = s;
    if (s.kinds.includes('awaiting_approval') && s.hypotheses) break;
    await page.waitForTimeout(150);
  }
  expect(samples).toBeGreaterThan(5);
  expect(last.received).toBe(36);

  // End state of the recorded run.
  await expect(page.getByTestId('agent-node-human_approval')).toHaveAttribute('data-state', 'waiting');
  await expect(page.getByTestId('agent-node-verifier')).toHaveAttribute('data-state', 'done');
  await expect(page.getByTestId('agent-node-reporter')).toHaveAttribute('data-state', 'idle');
  await expect(page.getByTestId('leading-hypothesis')).toContainText('Other sources');
  await expect(page.getByTestId('leading-hypothesis').getByTestId('range-bar')).toContainText('45–65 %');
  await expect(page.getByTestId('alternatives').locator('li')).toHaveCount(3);
  await expect(page.getByTestId('approve-findings')).toBeEnabled();
});

test('evidence with coordinates focuses the mini-map; agent filter narrows the feed', async ({ page }) => {
  await enter(page, URL, { speed: 12 });
  await expect(page.getByTestId('leading-hypothesis')).toBeVisible({ timeout: 30_000 });
  await page.getByTestId('evidence-ev_9').click();
  await expect(page.getByTestId('focused-evidence')).toContainText('ev_9');
  await expect(page.locator('.vn-ev.is-focused')).toHaveCount(1);

  await page.getByTestId('agent-node-forecast_agent').click();
  await expect(page.getByTestId('agent-node-forecast_agent')).toHaveAttribute('aria-pressed', 'true');
  const rows = page.getByTestId('step-feed').locator('li');
  // The filtered list re-renders after the click: wait for it rather than counting once.
  await expect.poll(async () => rows.count()).toBeLessThan(36);
  expect(await rows.count()).toBeGreaterThan(0);
});

test('dismissed sensor fault shows the reason', async ({ page }) => {
  await enter(page, './incident/inc_fault_snt');
  await expect(page.getByText(/Dismissed: flatlined/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId('agent-node-sensor_validation')).toHaveAttribute('data-state', 'done');
  await expect(page.getByTestId('agent-node-source_attribution')).toHaveAttribute('data-state', 'idle');
});

test('error with retry and unknown incident', async ({ page }) => {
  await enter(page, URL, { fail: ['/incidents/'] });
  await expect(page.getByTestId('state-error')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId('state-error').getByRole('button', { name: 'Retry' })).toBeVisible();
});
