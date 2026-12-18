import { expect, test } from '@playwright/test';

test('Бухгалтерия на телефоне сохраняет данные формы, при ошибке не показывает нулевой налог', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  const task = {
    id: 1,
    profile_id: 1,
    kind: 'report',
    title: 'Годовая декларация УСН',
    due: '2027-04-26',
    channel: 'usn',
    reason: 'Календарь',
    state: 'open',
    revision: 1,
    amount: null,
    events: [],
  };
  const profile = {
    id: 1,
    year: 2026,
    entity: 'ip',
    inn: '123456789012',
    name: 'Пример',
    regime: 'usn',
    accounts: [1],
    patents: [],
    start: '2026-01-01',
  };
  await page.route('**/api/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/turnover')) return route.fulfill({ status: 503, json: { detail: 'unavailable' } });
    if (path.endsWith('/accounting'))
      return route.fulfill({ json: { today: '2026-12-18', profiles: [profile], tasks: [task] } });
    if (path.endsWith('/auth/me'))
      return route.fulfill({
        json: {
          role: 'owner',
          id: 1,
          email: 'owner@example.com',
          full_name: 'Тест',
          effective_permissions: ['*'],
        },
      });
    if (path.includes('notes')) return route.fulfill({ json: { enabled_roles: ['owner'] } });
    return route.fulfill({ json: [] });
  });
  await page.goto('/owner/tax-calendar');
  await page.getByText(task.title, { exact: true }).click();
  await page.getByLabel('Подтверждение или причина').fill('Документ № 7');
  const sent = page.waitForRequest('**/api/v1/accounting/tasks/1/events');
  await page.getByRole('button', { name: 'Записать в LMS' }).click();
  const request = await sent;
  expect(request.headers()['content-type']).toContain('multipart/form-data');
  expect(request.postData()).toContain('Документ № 7');
  await page.getByRole('tab', { name: 'Деньги и сверка' }).click();
  await expect(page.getByText(/Не удалось получить обороты/)).toBeVisible();
  await expect(page.getByText(/К доплате/)).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
