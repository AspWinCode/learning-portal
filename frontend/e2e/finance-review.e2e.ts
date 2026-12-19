import { expect, test } from '@playwright/test';

test('Разбор платежей: подсказка не проводит оплату; человек подтверждает её отдельно', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  const settlement = {
    target_id: 1, target_code: 'academy', target_name: 'Академия',
    account_id: 5, account_code: 'tochka_ip', account_name: 'Точка',
    article_id: 6, article_name: 'Абонементы', occurred_at: '2026-12-19T10:00:00Z',
    direction: 'income', amount: 4200, status: 'new', bank_source: 'tochka',
  };
  const rows = [
    { ...settlement, id: 21, description: 'Оплата по абонементу', bank_transaction_status: 'no_match' },
    { ...settlement, id: 22, description: 'Спорный дубль', bank_transaction_status: 'no_match',
      possible_duplicate: { id: 23, by_phone: true, seconds: 40, applied: false } },
    { ...settlement, id: 23, description: 'Телефон на двоих', bank_transaction_status: 'ambiguous' },
    { ...settlement, id: 24, description: 'Чек CloudKassir', direction: 'expense', amount: -43,
      article_id: null, article_name: null, bank_transaction_status: 'expense' },
  ];
  const writes: unknown[] = [];
  let applied = false;
  await page.route('**/api/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: 1, role: 'owner', email: 'owner@example.test', full_name: 'Тест', effective_permissions: ['*'],
    } });
    if (path.endsWith('/finance/targets')) return route.fulfill({
      json: [{ id: 1, code: 'academy', name: 'Академия', is_active: true }],
    });
    if (path.endsWith('/finance/accounts')) return route.fulfill({
      json: [{ id: 5, code: 'tochka_ip', name: 'Точка', owner_scope: 'business', is_active: true }],
    });
    if (path.endsWith('/finance/transactions')) return route.fulfill({
      json: rows.filter((row) => row.id !== 21 || !applied),
    });
    if (path.endsWith('/transactions/21/review-suggestion')) return route.fulfill({ json: {
      kind: 'student', reason: 'Найден один ученик по телефону.', student: { id: 7, name: 'Иван Петров' },
    } });
    if (path.endsWith('/transactions/21/confirm-review-suggestion')) {
      writes.push(route.request().postDataJSON());
      applied = true;
      return route.fulfill({ json: { ...rows[0], student_id: 7, student_name: 'Иван Петров', status: 'applied' } });
    }
    if (path.endsWith('/transactions/24/review-suggestion')) return route.fulfill({ json: {
      kind: 'article', reason: 'В списании указан CloudKassir.', article: { id: 8, name: 'Чеки CloudKassir' },
    } });
    if (path.endsWith('/transactions/24/confirm-review-suggestion')) {
      writes.push(route.request().postDataJSON());
      return route.fulfill({ status: 409, json: { detail: 'Операция изменилась. Обновите подсказку.' } });
    }
    if (path.endsWith('/settings/pwa/my')) return route.fulfill({ json: {
      enabled_modules: ['finance_journal'], modules: [{
        key: 'finance_journal', label: 'Журнал', description: 'Финансовый журнал',
        route: '/finance/overview', required_permission: 'finance.access',
      }],
    } });
    if (path.includes('notes')) return route.fulfill({ json: { enabled_roles: ['owner'] } });
    return route.fulfill({ json: [] });
  });

  await page.goto('/mobile?pwa=1');
  await page.getByRole('button', { name: 'Открыть', exact: true }).click();
  await page.getByRole('button', { name: 'Разобрать платежи', exact: true }).click();
  const queue = page.getByRole('region', { name: 'Очередь разбора' });
  await expect(queue).toBeVisible();
  expect(writes).toEqual([]);

  const duplicate = queue.getByRole('article', { name: 'Спорный дубль' });
  await expect(duplicate.getByText('Возможный дубль', { exact: true })).toBeVisible();
  await expect(duplicate.getByRole('button', { name: 'Подсказка' })).toHaveCount(0);
  await expect(duplicate.getByRole('button', { name: 'Выбрать ученика' })).toHaveCount(0);
  const ambiguous = queue.getByRole('article', { name: 'Телефон на двоих' });
  await expect(ambiguous.getByRole('button', { name: 'Выбрать ученика' })).toBeVisible();
  await expect(ambiguous.getByRole('button', { name: 'Подсказка' })).toHaveCount(0);

  const dialog = page.getByRole('dialog', { name: 'Подсказка по операции' });
  await queue.getByRole('article', { name: 'Оплата по абонементу' }).getByRole('button', { name: 'Подсказка' }).click();
  await expect(dialog.getByText('Ученик: Иван Петров')).toBeVisible();
  expect(writes).toEqual([]);
  await dialog.getByRole('button', { name: 'Подтвердить зачисление' }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toEqual([{ kind: 'student', id: 7, amount: 4200 }]);
  await expect(queue.getByRole('article', { name: 'Оплата по абонементу' })).toHaveCount(0);

  await queue.getByRole('article', { name: 'Чек CloudKassir' }).getByRole('button', { name: 'Подсказка' }).click();
  await expect(dialog.getByText('Статья: Чеки CloudKassir')).toBeVisible();
  await dialog.getByRole('button', { name: 'Подтвердить статью' }).click();
  await expect(dialog.getByText('Операция изменилась. Обновите подсказку.')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Подтвердить статью' })).toHaveCount(0);
  expect(writes).toEqual([{ kind: 'student', id: 7, amount: 4200 }, { kind: 'article', id: 8, amount: -43 }]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
