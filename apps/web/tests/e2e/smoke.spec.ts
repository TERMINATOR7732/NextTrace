import { expect, test } from '@playwright/test';

test('application shell loads and navigates without uncaught errors', async ({ page }) => {
  const pageErrors: Error[] = [];
  const initialConsoleErrors: string[] = [];
  page.on('pageerror', (error) => pageErrors.push(error));
  await page.route('**/api/v1/auth/me', (route) =>
    route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Not authenticated' }),
    }),
  );

  page.on('console', (msg) => {
    if (
      msg.type() === 'error' &&
      !page.url().includes('/system-status') &&
      !msg.text().includes('401')
    ) {
      initialConsoleErrors.push(msg.text());
    }
  });

  await page.goto('/');

  await expect(
    page.getByRole('heading', { name: 'NextTrace Support Operations Platform' }),
  ).toBeVisible();
  await expect(page.getByText('NextTrace Platform', { exact: true })).toBeVisible();
  expect(initialConsoleErrors).toHaveLength(0);

  await page.getByRole('link', { name: 'System Status', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'System Status' })).toBeVisible();
  await expect(page.getByText('GET /api/v1/health')).toBeVisible();
  await expect(page.getByText('GET /api/v1/ready')).toBeVisible();

  expect(pageErrors).toHaveLength(0);
});
