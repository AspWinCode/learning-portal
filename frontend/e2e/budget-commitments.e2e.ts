import { expect, test } from '@playwright/test';

test('Предстоящий расход уменьшает свободный бюджет отдельно от журнала', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  const targets = [
    { id: 1, code: 'academy', name: 'Академия', is_active: true },
    { id: 2, code: 'personal', name: 'Личные', is_active: true, is_personal: true },
  ];
  let item: Record<string, unknown> | null = null;
  let actual = 100;
  const writes: Array<{ path: string; method: string; data: unknown }> = [];
  await page.route('**/api/**', (route) => {
    const url = new URL(route.request().url()), path = url.pathname, method = route.request().method();
    const target = Number(url.searchParams.get('target_id')), period = url.searchParams.get('period');
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: 7, role: 'owner', email: 'owner@example.test', full_name: 'Тест', effective_permissions: ['*'],
    } });
    if (path.endsWith('/finance/targets')) return route.fulfill({ json: targets });
    if (path.endsWith('/finance/models')) return route.fulfill({ json: targets.map((t) => ({
      id: t.id + 100, target_id: t.id, target_name: t.name, currency: 'RUB',
      name: t.name, template_key: 'education_center', period_type: 'month',
    })) });
    if (path.endsWith('/finance/articles') || path.endsWith('/finance/articles/tree')) return route.fulfill({
      json: [{ id: target === 2 ? 31 : 21, target_id: target, name: target === 2 ? 'Продукты' : 'Хостинг',
        direction: 'expense', is_active: true, children: [] }],
    });
    if (path.endsWith('/finance/budget')) return route.fulfill({
      json: target === 1 && period === '2026-12'
        ? [{ id: 101, target_id: 1, article_id: 21, period, amount_plan: 1000, amount_fact: actual }] : [],
    });
    if (path.endsWith('/commitments') && method === 'POST') {
      const data = route.request().postDataJSON();
      writes.push({ path, method, data });
      item = { ...data, id: 42, article_name: 'Хостинг', transaction_id: null, status: 'pending' };
      return route.fulfill({ status: 201, json: item });
    }
    if (path.endsWith('/commitments')) return route.fulfill({
      json: target === 1 && period === '2026-12' && item ? [item] : [],
    });
    if (path.endsWith('/42/candidates')) return route.fulfill({
      json: [{ id: 73, occurred_on: '2026-12-10', description: 'Хостер', amount: 300 }],
    });
    if (path.endsWith('/42/payment')) {
      const data = route.request().postDataJSON();
      writes.push({ path, method, data });
      item = { ...item, transaction_id: data.transaction_id, status: data.transaction_id ? 'paid' : 'pending' };
      return route.fulfill({ json: item });
    }
    if (path.endsWith('/42') && method === 'DELETE') {
      writes.push({ path, method, data: null });
      item = null;
      return route.fulfill({ status: 204 });
    }
    if (path.includes('notes')) return route.fulfill({ json: { enabled_roles: ['owner'] } });
    return route.fulfill({ json: [] });
  });

  await page.goto('/finance/overview');
  await page.getByRole('tab', { name: 'Бюджет', exact: true }).click();
  await page.getByLabel('Месяц бюджета', { exact: true }).fill('2026-12');
  const section = page.getByRole('region', { name: 'Предстоящие расходы' });
  await expect(section.getByLabel('Остаток с учётом платежей').getByText(/900,00\s*₽/)).toBeVisible();
  await section.getByRole('button', { name: 'Добавить расход' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Название расхода').fill('Сервер');
  await dialog.getByRole('combobox', { name: 'Статья расхода' }).click();
  await page.getByRole('option', { name: 'Хостинг' }).click();
  await dialog.getByLabel('Оплатить до').fill('2026-12-28');
  await dialog.getByLabel('Сумма, ₽').fill('300,00');
  expect(writes).toEqual([]);
  await dialog.getByRole('button', { name: 'Сохранить расход' }).click();
  await expect(section.getByText('Сервер', { exact: true })).toBeVisible();
  await expect(section.getByLabel('Остаток с учётом платежей').getByText(/600,00\s*₽/)).toBeVisible();
  expect(writes).toEqual([{
    path: '/api/v1/finance/budget/commitments', method: 'POST',
    data: { title: 'Сервер', article_id: 21, due_date: '2026-12-28', amount: 300, target_id: 1 },
  }]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  const project = page.getByRole('combobox', { name: 'Проект бюджета' });
  await project.click();
  await page.getByRole('option', { name: 'Личные' }).click();
  await expect(section.getByText('На этот месяц пока ничего не запланировано.')).toBeVisible();
  await expect(section.getByText('Задайте лимит')).toBeVisible();

  actual = 400; // Payment now exists in the journal; no ledger writes come from this tab.
  await project.click();
  await page.getByRole('option', { name: 'Академия' }).click();
  await section.getByRole('button', { name: 'Связать с журналом' }).click();
  await dialog.getByRole('combobox', { name: 'Операция журнала' }).click();
  await page.getByRole('option', { name: /Хостер/ }).click();
  await dialog.getByRole('button', { name: 'Связать', exact: true }).click();
  await expect(section.getByText('В журнале №73')).toBeVisible();
  await expect(section.getByLabel('Остаток с учётом платежей').getByText(/600,00\s*₽/)).toBeVisible();
  expect(writes[1].data).toEqual({ transaction_id: 73 });

  await section.getByRole('button', { name: 'Снять связь' }).click();
  await dialog.getByRole('button', { name: 'Снять связь' }).click();
  await expect(section.getByLabel('Остаток с учётом платежей').getByText(/300,00\s*₽/).last()).toBeVisible();
  await section.getByRole('button', { name: 'Удалить', exact: true }).click();
  await dialog.getByRole('button', { name: 'Удалить из плана' }).click();
  await expect(section.getByText('На этот месяц пока ничего не запланировано.')).toBeVisible();
  expect(writes).toHaveLength(4);
  expect(writes.every((write) => write.path.includes('/budget/commitments'))).toBe(true);
});
