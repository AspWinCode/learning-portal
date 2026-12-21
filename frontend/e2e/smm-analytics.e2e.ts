import { expect, test } from '@playwright/test';

test('SMM: отдельная аналитика, фильтры и отсутствие данных на телефоне', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  await page.route('**/api/**', (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/auth/me')) return route.fulfill({ json: {
      role: 'owner', id: 1, email: 'owner@example.test', full_name: 'Тест', effective_permissions: ['*'],
    } });
    if (url.pathname.endsWith('/smm-projects/projects')) return route.fulfill({
      json: [{ id: 1, code: 'academy', name: 'Академия', is_active: true }],
    });
    if (url.pathname.endsWith('/content-plans')) return route.fulfill({ json: { items: [], total: 0 } });
    if (url.pathname.endsWith('/content-plans/readiness')) return route.fulfill({ status: 503, json: { detail: 'unavailable' } });
    if (url.pathname.endsWith('/projects/academy/analytics')) {
      const row = { dimension: 'rubric', label: 'Советы родителям', posts: 4, measured_posts: 3, median: 210 };
      return route.fulfill({ json: { channels: [
        { channel: 'telegram', posts: 2, metrics_posts: 0, totals: {}, slices: [], suggestions: [] },
        { channel: 'zen', posts: 1, metrics_posts: 0, totals: {}, slices: [], suggestions: [] },
        { channel: 'max', posts: 7, metrics_posts: 6, updated_at: '2026-12-19T04:00:00Z',
          primary_metric: url.searchParams.get('metric') === 'saved' ? 'saved' : 'views',
          totals: { views: { total: 1300, posts: 6 }, likes: { total: 0, posts: 1 } },
          slices: [row], suggestions: url.searchParams.get('metric') === 'saved' ? [] : [{ ...row, baseline: 120 }] },
      ] } });
    }
    if (url.pathname.includes('notes')) return route.fulfill({ json: { enabled_roles: ['owner'] } });
    return route.fulfill({ json: [] });
  });
  await page.goto('/smm-projects');
  await page.getByRole('tab', { name: 'Аналитика', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Аналитика соцсетей' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Telegram' })
    .getByText('Статистика по этим публикациям ещё не получена.')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Дзен' })
    .getByText('LMS пока не собирает статистику этой площадки.')).toBeVisible();
  await expect(page.getByText(/Попробуйте ещё один пост.*Советы родителям/)).toBeVisible();
  await expect(page.getByRole('region', { name: 'MAX' }).getByText('0', { exact: true })).toBeVisible();
  await page.getByRole('combobox', { name: 'Период' }).click();
  const request = page.waitForRequest(/\/projects\/academy\/analytics\?days=90&metric=auto/);
  await page.getByRole('option', { name: '90 дней' }).click();
  await request;
  await page.getByRole('combobox', { name: 'Площадка' }).click();
  await page.getByRole('option', { name: 'MAX' }).click();
  await expect(page.getByRole('heading', { name: 'Telegram' })).toHaveCount(0);
  await page.getByRole('combobox', { name: 'Метрика' }).click();
  await page.getByRole('option', { name: 'Сохранения' }).click();
  await expect(page.getByText('Выбранная метрика недоступна на этой площадке.')).toBeVisible();
  await expect(page.getByText('Что попробовать дальше')).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
