// C12: Hindi and Telugu labels for key authority strings; the choice persists and sets <html lang>.
import { expect, test, type Page } from '@playwright/test';
import { enter } from './helpers';

async function pick(page: Page, isMobile: boolean, lang: 'en' | 'hi' | 'te') {
  let scope = page.getByTestId('sidebar');
  if (isMobile) {
    await page.getByRole('button', { name: /Open menu|मेनू खोलें|మెనూ తెరవండి/ }).click();
    scope = page.getByRole('dialog');
  }
  await scope.getByTestId(`lang-${lang}`).click();
  if (isMobile) await page.keyboard.press('Escape');
}

test('switch to Telugu and Hindi, persists across reload, back to English', async ({ page, isMobile }) => {
  await enter(page, './forecast');
  await pick(page, isMobile, 'te');
  await expect(page.locator('html')).toHaveAttribute('lang', 'te');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('అంచనా మరియు ముందస్తు హెచ్చరిక');
  await expect(page.getByTestId('issue-advisory')).toHaveText('సలహా జారీ చేయండి');

  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('lang', 'te');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('అంచనా మరియు ముందస్తు హెచ్చరిక');

  await pick(page, isMobile, 'hi');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('पूर्वानुमान और पूर्व चेतावनी');
  await pick(page, isMobile, 'en');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Forecast & Early Warning');
});
