import { expect, test } from '@playwright/test';

test('Регулярный расход создаётся один раз; пропуск месяца не отменяет серию', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.clock.setFixedTime(new Date('2026-12-19T12:00:00Z'));
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  const target = { id: 1, code: 'academy', name: 'Академия', is_active: true };
  const writes: Array<{ action: string; period?: string | null; data?: unknown }> = [];
  let active = false;
  let stopBefore = '';
  const skip = new Set<string | null>();
  const occurrence = (period: string) => ({
    id: -10, target_id: 1, article_id: 21, article_name: 'Хостинг', title: 'Сервер',
    amount: 300, due_date: `${period}-${period.endsWith('-02') ? '28' : '31'}`,
    status: 'pending', transaction_id: null, recurrence_id: 10,
    recurrence_ends_before: stopBefore ? `${stopBefore}-01` : null,
  });
  await page.route('**/api/**', (route) => {
    const url = new URL(route.request().url()), path = url.pathname, method = route.request().method();
    const period = url.searchParams.get('period');
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: 7, role: 'owner', email: 'owner@example.test', full_name: 'Тест', effective_permissions: ['*'],
    } });
    if (path.endsWith('/finance/targets')) return route.fulfill({ json: [target] });
    if (path.endsWith('/finance/models')) return route.fulfill({ json: [{
      id: 101, target_id: 1, target_name: target.name, currency: 'RUB',
      name: target.name, template_key: 'education_center', period_type: 'month',
    }] });
    if (path.endsWith('/finance/articles') || path.endsWith('/finance/articles/tree')) return route.fulfill({
      json: [{ id: 21, target_id: 1, name: 'Хостинг', direction: 'expense', is_active: true, children: [] }],
    });
    if (path.endsWith('/finance/budget')) return route.fulfill({ json: [{
      id: 101, target_id: 1, article_id: 21, period, amount_plan: 1000, amount_fact: 100,
    }] });
    if (path.endsWith('/finance/budget/commitments') && method === 'POST') {
      const data = route.request().postDataJSON();
      writes.push({ action: 'create', data });
      active = true;
      return route.fulfill({ status: 201, json: occurrence('2027-01') });
    }
    if (path.endsWith('/finance/budget/commitments')) return route.fulfill({
      json: active && period && period >= '2027-01' && (!stopBefore || period < stopBefore) && !skip.has(period)
        ? [occurrence(period)] : [],
    });
    if (path.endsWith('/finance/budget/commitments/-10') && method === 'DELETE') {
      writes.push({ action: 'skip', period });
      skip.add(period);
      return route.fulfill({ status: 204 });
    }
    if (path.endsWith('/recurring/10/stop') && method === 'PUT') {
      const data = route.request().postDataJSON();
      writes.push({ action: 'stop', data });
      stopBefore = data.from_period;
      return route.fulfill({ status: 204 });
    }
    if (path.includes('notes')) return route.fulfill({ json: { enabled_roles: ['owner'] } });
    if (method !== 'GET') writes.push({ action: 'unexpected write ' + path });
    return route.fulfill({ json: [] });
  });

  await page.goto('/finance/overview');
  await page.getByRole('tab', { name: 'Бюджет', exact: true }).click();
  const month = page.getByLabel('Месяц бюджета', { exact: true });
  const panel = page.getByRole('region', { name: 'Предстоящие расходы' });
  await month.fill('2027-01');
  await panel.getByRole('button', { name: 'Добавить расход' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Название расхода').fill('Сервер');
  await dialog.getByRole('combobox', { name: 'Статья расхода' }).click();
  await page.getByRole('option', { name: 'Хостинг' }).click();
  await dialog.getByLabel('Оплатить до').fill('2027-01-31');
  await dialog.getByLabel('Сумма, ₽').fill('300');
  await dialog.getByRole('checkbox', { name: 'Повторять каждый месяц' }).check();
  await dialog.getByRole('button', { name: 'Сохранить расход' }).click();
  await expect(panel.getByText('Каждый месяц', { exact: true })).toBeVisible();

  await month.fill('2027-02');
  await expect(panel.getByText(/28\.02\.2027/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await panel.getByRole('button', { name: 'Пропустить месяц' }).click();
  await dialog.getByRole('button', { name: 'Пропустить месяц' }).click();
  await expect(panel.getByText('На этот месяц пока ничего не запланировано.')).toBeVisible();

  await month.fill('2027-03');
  await expect(panel.getByText(/31\.03\.2027/)).toBeVisible();
  await panel.getByRole('button', { name: 'Остановить повтор' }).click();
  await expect(dialog.getByText(/с 04\.2027/)).toBeVisible();
  await dialog.getByRole('button', { name: 'Остановить повтор' }).click();
  await expect(panel.getByText(/Не повторяется с 04\.2027/)).toBeVisible();
  await month.fill('2027-04');
  await expect(panel.getByText('На этот месяц пока ничего не запланировано.')).toBeVisible();
  await month.fill('2027-01');
  await expect(panel.getByText(/31\.01\.2027/)).toBeVisible();
  expect(writes).toEqual([
    { action: 'create', data: { title: 'Сервер', article_id: 21, due_date: '2027-01-31', amount: 300, target_id: 1, repeat_monthly: true } },
    { action: 'skip', period: '2027-02' },
    { action: 'stop', data: { from_period: '2027-04' } },
  ]);
});
