// Integration I6: the master §13 demo path from a cold start, across both apps and the combined backend.
// Replay mode (diwali_2025, real CPCB history). Any /api call that fails would make a hybrid app fall back to its
// mocks, so every page here also asserts that no /api request returned 4xx/5xx.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

type Incident = { id: string; status: string; ward_id: string; is_replay: boolean; investigation_id?: string };

// Answers that are part of the contract, not failures: B has no verification until actions are assigned
// (C's client lets this 404 reach the screen as "not verified yet" instead of falling back to mocks).
const EXPECTED = [/^404 GET \/api\/verification\//];

function watchApi(page: Page) {
  const failures: string[] = [];
  page.on('response', (r) => {
    const u = new URL(r.url());
    const line = `${r.status()} ${r.request().method()} ${u.pathname}${u.search}`;
    if (u.pathname.startsWith('/api/') && r.status() >= 400 && !EXPECTED.some((re) => re.test(line))) failures.push(line);
  });
  return failures;
}

async function signInAuthority(page: Page) {
  await page.addInitScript(() => sessionStorage.setItem('vn.authority.session', '1'));
}

async function poll<T>(fn: () => Promise<T | undefined>, ms: number, what: string): Promise<T> {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const v = await fn();
    if (v !== undefined) return v;
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error(`timed out waiting for ${what}`);
}

/** Cold start: stop any replay, start Diwali, step until A's event has opened B's incident and B reached approval. */
async function diwaliIncident(api: APIRequestContext): Promise<Incident> {
  expect((await api.post('/api/dev/demo-reset')).ok(), 'demo reset (A replay + B demo seed)').toBeTruthy();
  expect((await api.post('/api/replay/start', { data: { episode_id: 'diwali_2025' } })).ok()).toBeTruthy();
  for (let h = 0; h < 8; h++) await api.post('/api/replay/step', { data: { hours: 1 } });
  const inc = await poll(async () => {
    const all: Incident[] = await (await api.get('/api/incidents')).json();
    return all.find((i) => i.is_replay && i.id.includes('evt-replay-'));
  }, 30_000, "B's incident for A's Diwali event");
  return poll(async () => {
    const d = await (await api.get(`/api/incidents/${inc.id}`)).json();
    return d.status === 'awaiting_approval' ? d : undefined;
  }, 180_000, 'the investigation to reach awaiting_approval');
}

test('master §13 demo path, integrated, from a cold start', async ({ page, request, isMobile }) => {
  test.skip(isMobile, 'the full path runs on desktop; mobile is covered by the citizen checks below');
  const failures = watchApi(page);
  const inc = await diwaliIncident(request);
  await signInAuthority(page);

  // 0:00 City Map: the spike, with provenance
  await page.goto('/authority/');
  await expect(page.getByTestId('city-map')).toBeVisible();
  await expect(page.getByTestId('kpi-strip')).toBeVisible();

  // 0:30 Command Center: B's live investigation of A's event
  await page.goto(`/authority/incident/${inc.id}`);
  await expect(page.getByTestId('agent-graph')).toBeVisible();
  await expect(page.getByTestId('leading-hypothesis')).toBeVisible({ timeout: 60_000 });

  // 2:00 Forecast: A's trained model during the replay
  await page.goto('/authority/forecast');
  await expect(page.getByTestId('forecast-chart')).toBeVisible();

  // 2:40 Mitigation Studio, then 3:40 approve (through the API the Approve button calls)
  await page.goto(`/authority/mitigation/${inc.id}`);
  await expect(page.locator('#main')).toBeVisible();
  const detail = await (await request.get(`/api/incidents/${inc.id}`)).json();
  const portfolio = detail.investigation?.portfolios?.[0];
  expect(portfolio, 'B proposed a portfolio').toBeTruthy();
  const approved = await request.post(`/api/incidents/${inc.id}/approve`, { data: { portfolio_id: portfolio.id, note: 'e2e demo' } });
  expect(approved.ok()).toBeTruthy();
  const inv = await approved.json();
  expect(inv.report?.alerts?.te, 'Telugu alert text').toBeTruthy();
  expect(inv.report.alerts.te).toMatch(/[ఀ-౿]/);            // Telugu script

  // 3:40 the citizen sees the alert
  await page.goto('/app/alerts');
  await expect(page.locator('main, #root').first()).toBeVisible();
  const alerts = await (await request.get(`/api/alerts?ward_id=${inc.ward_id}`)).json();
  expect(alerts.some((a: { incident_id?: string }) => a.incident_id === inc.id)).toBeTruthy();

  // 4:30 Incident Command and the Trust Centre with A's real metrics
  await page.goto('/authority/incidents');
  await expect(page.getByTestId('board')).toBeVisible();
  await page.goto('/authority/trust');
  await expect(page.getByTestId('sources-table')).toBeVisible();
  const metrics = await (await request.get('/api/trust/metrics')).json();
  expect(metrics.length).toBeGreaterThan(50);

  expect(failures, `API calls that would fall back to mocks:\n${failures.join('\n')}`).toEqual([]);
  await request.post('/api/replay/stop');
});

test('citizen app on the integrated stack: landing, My Air, authority link', async ({ page }) => {
  const failures = watchApi(page);
  await page.goto('/');
  const link = page.locator('a[href="/authority/"]').first();
  await expect(link).toBeVisible();
  await page.goto('/app');
  await expect(page.locator('body')).toContainText(/NAQI|AQI|Satisfactory|Moderate|Poor|Good|Very Poor|Severe/i, { timeout: 30_000 });
  await page.goto('/authority/');
  await expect(page).toHaveTitle(/Authority/);
  expect(failures, failures.join('\n')).toEqual([]);
});
