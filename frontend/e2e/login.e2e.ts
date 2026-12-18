import { expect, test } from '@playwright/test';

test('Журнал без авторизации направляет на вход', async ({ page }) => {
  await page.goto('/finance/overview');
  await expect(page).toHaveURL(/\/login(?:[?#].*)?$/);
  await expect(page.getByRole('button', { name: 'Войти', exact: true })).toBeVisible();
});

test('API отклоняет неизвестного пользователя, форма показывает причину', async ({ page }) => {
  await page.goto('/login');
  await page.locator('input[type=email]').fill('missing@example.com');
  await page.locator('input[type=password]').fill('invalid-test-password');
  const response = page.waitForResponse('**/api/v1/auth/login');
  await page.getByRole('button', { name: 'Войти', exact: true }).click();
  expect((await response).status()).toBe(401);
  await expect(page.getByText('Неверный email или пароль')).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('token'))).toBeNull();
});
