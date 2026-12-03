import { expect, test } from '@playwright/test';

test('application shell loads and navigates without uncaught errors', async ({ page }) => {
  const pageErrors: Error[] = [];
  const initialConsoleErrors: string[] = [];
  page.on('pageerror', (error) => pageErrors.push(error));
  page.on('console', (msg) => {
    if (msg.type() === 'error' && !page.url().includes('/system-status')) {
      initialConsoleErrors.push(msg.text());
    }
  });

  await page.goto('/');

  await expect(page.getByRole('heading', { name: 'NextTrace Platform Foundation' })).toBeVisible();
  await expect(page.getByText('M00 · Foundation')).toBeVisible();
  expect(initialConsoleErrors).toHaveLength(0);

  await page.getByRole('link', { name: 'System Status', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'System Status' })).toBeVisible();
  await expect(page.getByText('GET /api/v1/health')).toBeVisible();
  await expect(page.getByText('GET /api/v1/ready')).toBeVisible();

  expect(pageErrors).toHaveLength(0);
});
