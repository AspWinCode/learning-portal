import { expect, Page, test } from '@playwright/test';

const targets = [
  { id: 1, code: 'academy', name: 'Академия', is_active: true },
  { id: 2, code: 'arena', name: 'КодАрена', is_active: true },
  { id: 3, code: 'personal', name: 'Личные', is_active: true, is_personal: true },
];
const accounts = [
  { id: 10, code: 'academy-bank', name: 'Счёт академии', owner_scope: 'business', is_active: true },
  { id: 11, code: 'personal-card', name: 'Личная карта', owner_scope: 'personal', is_active: true },
  { id: 12, code: 'arena-bank', name: 'Счёт проекта', owner_scope: 'business', is_active: true },
];
const articles = [
  { id: 21, target_id: 1, name: 'Комиссии', direction: 'expense', is_active: true, children: [] },
  { id: 22, target_id: 2, name: 'Хостинг', direction: 'expense', is_active: true, children: [] },
  { id: 23, target_id: 3, name: 'Продукты', direction: 'expense', is_active: true, children: [] },
];
const models = targets.map((target) => ({
  id: 100 + target.id, name: 'Модель ' + target.name, target_id: target.id,
  target_name: target.name, template_key: 'education_center', currency: 'RUB', period_type: 'month',
}));

const fixtureRow = (id: number, targetId: number | null, articleId: number | null, amount: number, description: string) => ({
  id, target_id: targetId, target_name: targets.find((t) => t.id === targetId)?.name,
  article_id: articleId, article_name: articles.find((a) => a.id === articleId)?.name,
  account_id: 12, account_name: 'Счёт проекта', direction: 'expense', amount, description,
  status: 'classified', occurred_at: '2026-12-17T10:00:00Z',
});
const rows = [
  fixtureRow(30, 2, 22, 1200, 'Плановый хостинг'),
  fixtureRow(31, null, null, 950, 'Неразнесённый расход'),
  fixtureRow(32, 1, 21, 200, 'Комиссия академии'),
  fixtureRow(33, 3, 23, 600, 'Продукты из магазина'),
];

async function prepare(page: Page) {
  const submitted: Array<Record<string, unknown>> = [];
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  await page.route('**/api/**', (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const targetParam = url.searchParams.get('target_id');
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      role: 'owner', id: 9, email: 'owner@example.test', full_name: 'Тест', effective_permissions: ['*'],
    } });
    if (path.endsWith('/finance/targets')) return route.fulfill({ json: targets });
    if (path.endsWith('/finance/accounts')) return route.fulfill({ json: accounts });
    if (path.endsWith('/finance/models')) return route.fulfill({ json: models });
    if (path.endsWith('/finance/articles') || path.endsWith('/finance/articles/tree')) return route.fulfill({
      json: articles.filter((article) => !targetParam || article.target_id === Number(targetParam)),
    });
    if (path.endsWith('/finance/budget') && targetParam === '1') return route.fulfill({ json: [{
      id: -21, target_id: 1, article_id: 21, period: url.searchParams.get('period'),
      amount_plan: 0, amount_fact: 990, has_plan: false,
    }] });
    if (path.endsWith('/finance/transactions')) {
      const ids = [...url.searchParams].filter(([key]) => key.startsWith('target_ids')).map(([, value]) => Number(value));
      const includeUnassigned = url.searchParams.get('include_unassigned_targets') === 'true';
      return route.fulfill({ json: rows.filter((row) =>
        ids.length === 0 || (row.target_id != null && ids.includes(row.target_id)) || (includeUnassigned && row.target_id == null),
      ) });
    }
    if (path.endsWith('/finance/manual-transaction') && route.request().method() === 'POST') {
      const payload = route.request().postDataJSON();
      submitted.push(payload);
      return route.fulfill({ json: { id: 700 + submitted.length, ...payload } });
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
  return submitted;
}

async function pick(page: Page, field: string, value: string) {
  await page.getByRole('combobox', { name: field, exact: true }).click();
  await page.getByRole('option', { name: value, exact: true }).click();
}

test('Журнал: быстрый шаблон использует выбранный проект, а итог исключает чужие расходы', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const submitted = await prepare(page);
  await page.goto('/finance/overview');
  await expect(page.getByRole('tab', { name: 'Журнал', exact: true })).toHaveAttribute('aria-selected', 'true');
  await pick(page, 'Проект журнала', 'КодАрена');
  await expect(page.getByText('Плановый хостинг', { exact: true })).toBeVisible();
  await expect(page.getByText('Неразнесённый расход', { exact: true })).toHaveCount(0);
  await expect(page.getByText('Комиссия академии', { exact: true })).toHaveCount(0);
  await expect(page.getByLabel('Итого за период').getByText(/Расходы: 1\s200,00/)).toBeVisible();

  await page.getByRole('button', { name: 'Расход', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Новый расход' });
  await expect(dialog.getByRole('combobox', { name: 'Проект', exact: true })).toContainText('КодАрена');
  const account = dialog.getByRole('combobox', { name: 'Счёт', exact: true });
  await expect(account).not.toContainText('Счёт академии');
  await account.click();
  await page.getByRole('option', { name: /Счёт проекта/ }).click();
  await pick(page, 'Статья', 'Хостинг');
  await dialog.getByLabel('Сумма', { exact: true }).fill('1200');
  await dialog.getByRole('checkbox', { name: 'Сохранить как быстрый шаблон' }).check();
  await dialog.getByLabel('Название шаблона').fill('Хостинг КодАрены');
  await dialog.getByRole('button', { name: 'Сохранить', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(submitted).toHaveLength(1);
  expect(submitted[0]).toMatchObject({ account_id: 12, target_id: 2, article_id: 22, direction: 'expense', amount: 1200 });

  await page.getByRole('button', { name: 'Хостинг КодАрены', exact: true }).click();
  await expect(dialog.getByLabel('Сумма', { exact: true })).toHaveValue('');
  await expect(dialog.getByRole('combobox', { name: 'Счёт', exact: true })).toContainText('Счёт проекта');
  await dialog.getByLabel('Сумма', { exact: true }).fill('1250');
  await dialog.getByRole('button', { name: 'Сохранить', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  expect(submitted).toHaveLength(2);
  expect(submitted[1]).toMatchObject({ account_id: 12, target_id: 2, article_id: 22, direction: 'expense', amount: 1250 });

  await pick(page, 'Проект журнала', 'Личные');
  await expect(page.getByText('Продукты из магазина', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Хостинг КодАрены', exact: true })).toHaveCount(0);
  await pick(page, 'Проект журнала', 'Без проекта');
  await expect(page.getByText('Неразнесённый расход', { exact: true })).toBeVisible();
  await expect(page.getByText('Плановый хостинг', { exact: true })).toHaveCount(0);
  await page.reload();
  await pick(page, 'Проект журнала', 'КодАрена');
  await expect(page.getByRole('button', { name: 'Хостинг КодАрены', exact: true })).toBeVisible();
});

test('Мобильный журнал: быстрый ввод виден до раскрытия дополнительных фильтров', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await prepare(page);
  await page.goto('/mobile?pwa=1');
  await page.getByRole('button', { name: 'Открыть', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Расход', exact: true })).toBeInViewport();
  await expect(page.getByRole('button', { name: 'Фильтры', exact: true })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Счёт журнала', exact: true })).not.toBeVisible();
  await page.getByRole('button', { name: 'Фильтры', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Счёт журнала', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});


test('Бюджет: расход без плана виден, пустой план не отображается как ноль', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepare(page);
  await page.goto('/finance/overview');
  await page.getByRole('tab', { name: 'Бюджет', exact: true }).click();
  const row = page.getByRole('row').filter({ hasText: 'Комиссии' });
  await expect(row.getByPlaceholder('Нет плана')).toHaveValue('');
  await expect(row.getByText('990,00', { exact: true })).toBeVisible();
});
