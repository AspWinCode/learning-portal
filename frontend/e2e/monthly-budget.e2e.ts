import { expect, test } from '@playwright/test';

test('Бюджет: прошлый план заполняет только пустые статьи и сохраняется отдельно для проекта и месяца', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem('token', 'fixture'));
  const targets = [
    { id: 1, code: 'academy', name: 'Академия', is_active: true },
    { id: 2, code: 'personal', name: 'Личные', is_active: true, is_personal: true },
  ];
  const articles = [
    { id: 21, target_id: 1, name: 'Комиссии', direction: 'expense', is_active: true, children: [] },
    { id: 22, target_id: 1, name: 'Хостинг', direction: 'expense', is_active: true, children: [] },
    { id: 23, target_id: 1, name: 'Абонементы', direction: 'income', is_active: true, children: [] },
    { id: 31, target_id: 2, name: 'Продукты', direction: 'expense', is_active: true, children: [] },
  ];
  const entry = (id: number, plan: number, fact: number, hasPlan = true) => ({
    id: hasPlan ? id + 100 : -id, article_id: id, amount_plan: plan, amount_fact: fact, has_plan: hasPlan,
    target_id: id === 31 ? 2 : 1,
  });
  const current = [entry(21, 1000, 250), entry(22, 0, 350, false), entry(23, 0, 4200, false)];
  const previous = [entry(21, 3000, 100), entry(22, 2000, 300), entry(23, 0, 4000, false)];
  const writes: unknown[] = [];
  await page.route('**/api/**', (route) => {
    const url = new URL(route.request().url()), path = url.pathname;
    const target = Number(url.searchParams.get('target_id'));
    const month = url.searchParams.get('period');
    if (path.endsWith('/auth/me')) return route.fulfill({ json: {
      id: 7, role: 'owner', email: 'owner@example.test', full_name: 'Тест', effective_permissions: ['*'],
    } });
    if (path.endsWith('/finance/targets')) return route.fulfill({ json: targets });
    if (path.endsWith('/finance/models')) return route.fulfill({ json: targets.map((item) => ({
      id: item.id + 100, target_id: item.id, target_name: item.name, currency: 'RUB',
      name: item.name, template_key: 'education_center', period_type: 'month',
    })) });
    if (path.endsWith('/finance/articles') || path.endsWith('/finance/articles/tree')) return route.fulfill({
      json: articles.filter((article) => !target || article.target_id === target),
    });
    if (path.endsWith('/finance/budget') && route.request().method() === 'PUT') {
      const payload = route.request().postDataJSON();
      writes.push(payload);
      for (const edit of payload.entries) {
        const at = current.findIndex((row) => row.article_id === edit.article_id);
        current[at] = entry(edit.article_id, edit.amount_plan, current[at].amount_fact);
      }
      return route.fulfill({ json: current });
    }
    if (path.endsWith('/finance/budget')) return route.fulfill({
      json: target === 2 ? [entry(31, 100, 160)] : month === '2026-11' ? previous : month === '2026-12' ? current : [],
    });
    if (path.includes('notes')) return route.fulfill({ json: { enabled_roles: ['owner'] } });
    return route.fulfill({ json: [] });
  });

  await page.goto('/finance/overview');
  await page.getByRole('tab', { name: 'Бюджет', exact: true }).click();
  await page.getByLabel('Месяц бюджета', { exact: true }).fill('2026-12');
  const panel = page.getByRole('region', { name: 'Бюджет проекта' });
  await expect(panel.getByLabel('План: Хостинг')).toHaveValue('');
  await expect(panel.getByLabel('Итоги бюджета').getByText(/400,00\s*₽/)).toBeVisible();
  await expect(panel.getByLabel('Итоги бюджета').getByText(/350,00\s*₽/)).toBeVisible();

  await panel.getByRole('button', { name: 'Взять план прошлого месяца' }).click();
  await expect(panel.getByLabel('План: Комиссии')).toHaveValue('1000');
  await expect(panel.getByLabel('План: Хостинг')).toHaveValue('2000');
  await expect(panel.getByLabel('План: Абонементы')).toHaveValue('');
  expect(writes).toEqual([]);

  const project = panel.getByRole('combobox', { name: 'Проект бюджета' });
  await project.click();
  await page.getByRole('option', { name: 'Личные', exact: true }).click();
  await expect(panel.getByLabel('План: Продукты')).toHaveValue('100');
  await expect(panel.getByText('Превышение лимита', { exact: true })).toBeVisible();
  await expect(panel.getByLabel('План: Хостинг')).toHaveCount(0);
  await project.click();
  await page.getByRole('option', { name: 'Академия', exact: true }).click();
  await expect(panel.getByLabel('План: Хостинг')).toHaveValue('2000');

  await panel.getByRole('button', { name: 'Сохранить бюджет' }).click();
  await expect(panel.getByText('Бюджет сохранён.')).toBeVisible();
  expect(writes).toEqual([{ target_id: 1, period: '2026-12', entries: [{ article_id: 22, amount_plan: 2000 }] }]);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
