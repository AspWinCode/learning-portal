const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const path = require('node:path');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME, headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const origin = 'http://localhost:5173';
    let itemRequired = true;
    const writes = [];
    const course = { id: 1, title: 'Курс проверки архива', slug: 'test', status: 'published', is_archived: false };
    const archived = () => ({ id: 11, parent_id: null, title: 'Архив ответов', type: 'theory', children: [], position: 0, is_archived: true, is_required: itemRequired, description: '' });
    const other = { id: 12, parent_id: null, title: 'Активный материал', type: 'theory', children: [], position: 1, is_archived: false, is_required: true, description: '' };
    await page.addInitScript(() => localStorage.setItem('token', 'mock'));
    await page.route('**/*', route => {
      const req = route.request(), url = new URL(req.url()), p = url.pathname;
      if (url.origin !== origin) return route.abort();
      if (p === '/codelab' || p === '/' || p.startsWith('/assets/')) return route.fulfill({ path: path.join(__dirname, 'build', p.startsWith('/assets/') ? p : 'index.html') });
      const reply = json => route.fulfill({ json });
      if (p.endsWith('/auth/me')) return reply({ id: 1, email: 'test@example.invalid', full_name: 'Тест', role: 'owner', effective_permissions: ['*'], is_active: true });
      if (p.endsWith('/settings/notes-roles')) return reply({ enabled_roles: ['owner'] });
      if (p.endsWith('/codelab/admin/courses')) return reply([course]);
      if (p.endsWith('/courses/1/tree')) return reply([archived(), other]);
      if (p.endsWith('/courses/1/draft-status')) return reply({ course_id: 1, active_version_number: 1, draft_version_number: 2, has_unpublished_changes: true });
      if (p.endsWith('/courses/1/validation')) return reply({ valid: !itemRequired, errors: itemRequired ? [{ item_id: 11, code: 'ARCHIVED_REQUIRED_ITEM', message: 'Архив ответов: обязательный элемент архивирован' }] : [], warnings: [] });
      if (req.method() === 'PUT' || req.method() === 'POST' || req.method() === 'DELETE') {
        writes.push({ p, publish: url.searchParams.get('publish'), data: req.postDataJSON() });
        if (p.endsWith('/items/11') && req.method() === 'PUT') { itemRequired = req.postDataJSON().is_required; return reply(archived()); }
      }
      if (p.includes('unread')) return reply({ count: 0 });
      return reply([]);
    });
    await page.goto(origin + '/codelab');
    await page.getByText(course.title, { exact: true }).click();
    const resolve = page.getByRole('button', { name: 'Снять обязательность (оставить в архиве)', exact: true });
    await resolve.waitFor();
    await resolve.click();
    await resolve.waitFor({ state: 'hidden' });
    assert.deepEqual(writes, [{ p: '/api/v1/codelab/admin/items/11', publish: 'false', data: { is_required: false } }]);
    assert.equal(itemRequired, false);
    await page.getByText('в архиве', { exact: true }).waitFor();
    await page.getByText('Активный материал', { exact: true }).waitFor();
    await page.getByText('Есть неопубликованные изменения.', { exact: false }).waitFor();
    assert.equal(await page.getByText('Публикация заблокирована', { exact: false }).count(), 0);
    console.log('Archived required item fixed in draft only; archive and unrelated item preserved');
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
