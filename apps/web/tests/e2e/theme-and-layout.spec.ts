import { expect, test } from '@playwright/test';

test.describe('Theme System & Responsive Layout', () => {
  test('toggles light/dark mode and persists preference across reload', async ({ page }) => {
    await page.route('**/api/v1/auth/me', (route) =>
      route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Unauthorized' }),
      }),
    );

    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'Sign in to NextTrace' })).toBeVisible();

    const toDark = page.getByRole('button', { name: 'Switch to dark mode' });
    await toDark.click();

    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains('dark')))
      .toBe(true);
    await expect
      .poll(() => page.evaluate(() => window.localStorage.getItem('nt-theme')))
      .toBe('dark');

    await page.reload();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains('dark')))
      .toBe(true);
    await expect(page.getByRole('button', { name: 'Switch to light mode' })).toBeVisible();

    await page.getByRole('button', { name: 'Switch to light mode' }).click();
    await expect
      .poll(() => page.evaluate(() => document.documentElement.classList.contains('dark')))
      .toBe(false);
    await expect
      .poll(() => page.evaluate(() => window.localStorage.getItem('nt-theme')))
      .toBe('light');
  });

  test('opens and closes mobile navigation drawer cleanly', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.route('**/api/v1/auth/me', (route) =>
      route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Unauthorized' }),
      }),
    );

    await page.goto('/login');
    const openBtn = page.getByRole('button', { name: 'Open navigation menu' });
    await expect(openBtn).toBeVisible();
    await openBtn.click();

    const closeBtn = page.getByRole('button', { name: 'Close navigation menu' });
    await expect(closeBtn).toBeVisible();
    await closeBtn.click();
    await expect(closeBtn).toBeHidden();
  });
});
