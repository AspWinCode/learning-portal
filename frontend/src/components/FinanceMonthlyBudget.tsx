import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert, Box, Button, Chip, LinearProgress, MenuItem, Paper, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { financeApi } from '../services/api';
import FinanceBudgetCommitments from './FinanceBudgetCommitments';
import type { BudgetEntry, FinanceArticleTreeItem } from '../types';
import { extractApiError } from '../utils/extractApiError';

type Project = { id: number; name: string };
type Draft = Record<number, string>;
type Loaded = { key: string; entries: BudgetEntry[]; articles: Array<FinanceArticleTreeItem & { depth: number }> };
interface Props {
  active: boolean;
  canEdit: boolean;
  projects: Project[];
  projectId: number | '';
  month: string;
  onProject: (id: number | '') => void;
  onMonth: (month: string) => void;
}
const formatMoney = new Intl.NumberFormat('ru-RU', {
  style: 'currency', currency: 'RUB', maximumFractionDigits: 2,
});
const rub = (amount: number) => formatMoney.format(amount);
const EMPTY: Draft = {};
const prevMonth = (month: string) => {
  const [year, value] = month.split('-').map(Number);
  return value === 1 ? `${year - 1}-12` : `${year}-${String(value - 1).padStart(2, '0')}`;
};
const flatten = (articles: FinanceArticleTreeItem[], depth = 0): Loaded['articles'] =>
  articles.flatMap((article) => [{ ...article, depth }, ...flatten(article.children || [], depth + 1)]);
const validAmount = (value: string) => /^\d+(?:\.\d{0,2})?$/.test(value) && Number.isSafeInteger(Math.round(Number(value) * 100));
const cent = (value: number) => Math.round(value * 100);
const scopeLabel = { all: 'Все статьи', expense: 'Расходы', income: 'Доходы' };

export default function FinanceMonthlyBudget({ active, canEdit, projects, projectId, month, onProject, onMonth }: Props) {
  const key = projectId && month ? `${projectId}:${month}` : '';
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [scope, setScope] = useState<keyof typeof scopeLabel>('all');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState<'copy' | 'save' | null>(null);
  const requestBusy = useRef(false);
  const [retry, setRetry] = useState(0);
  const current = loaded?.key === key ? loaded : null;
  const draft = drafts[key] || EMPTY;
  const changed = Object.entries(draft);
  const invalid = changed.some(([, value]) => !validAmount(value));

  useEffect(() => {
    if (!active || !projectId || !month) return;
    let live = true;
    setLoaded(null);
    setError('');
    setNotice('');
    void Promise.all([
      financeApi.getArticleTree(projectId),
      financeApi.listBudget({ target_id: projectId, period: month }),
    ]).then(([tree, entries]) => {
      if (live) setLoaded({
        key, entries,
        articles: flatten(tree).filter((article) => article.direction === 'income' || article.direction === 'expense'),
      });
    }).catch((failure) => {
      if (live) setError(extractApiError(failure, 'Не удалось загрузить бюджет.'));
    });
    return () => { live = false; };
  }, [active, key, month, projectId, retry]);

  const byArticle = useMemo(() => new Map((current?.entries || []).map((row) => [row.article_id, row])), [current]);
  const rows = (current?.articles || []).map((article) => {
    const saved = byArticle.get(article.id);
    const savedPlan = saved && saved.has_plan !== false ? saved.amount_plan : null;
    const value = draft[article.id] ?? (savedPlan === null ? '' : String(savedPlan));
    const plan = draft[article.id] !== undefined && validAmount(value) ? Number(value) : savedPlan;
    return { article, savedPlan, value, plan, fact: Number(saved?.amount_fact ?? 0) };
  });
  const expenses = rows.filter((row) => row.article.direction === 'expense');
  const incomes = rows.filter((row) => row.article.direction === 'income');
  const hasLimit = expenses.some((row) => row.plan !== null);
  const sum = (items: typeof rows, field: 'plan' | 'fact') => items.reduce((total, row) => total + cent(row[field] ?? 0), 0);
  const limit = sum(expenses, 'plan');
  const spent = sum(expenses, 'fact');
  const unplanned = sum(expenses.filter((row) => row.plan === null), 'fact');
  const left = limit - spent;

  const changeDraft = (articleId: number, value: string, savedPlan: number | null) => {
    setNotice('');
    setDrafts((existing) => {
      const updated = { ...existing[key], [articleId]: value };
      if ((value === '' && savedPlan === null) || (validAmount(value) && Number(value) === savedPlan)) delete updated[articleId];
      return { ...existing, [key]: updated };
    });
  };

  const copyPrevious = async () => {
    if (!canEdit || !projectId || !current || requestBusy.current) return;
    requestBusy.current = true;
    setBusy('copy');
    setError('');
    setNotice('');
    try {
      const source = await financeApi.listBudget({ target_id: projectId, period: prevMonth(month) });
      const missing = new Set(rows.filter((row) => row.savedPlan === null && draft[row.article.id] === undefined)
        .map((row) => row.article.id));
      const values = source.filter((entry) => entry.has_plan !== false && missing.has(entry.article_id)
        && validAmount(String(entry.amount_plan)));
      if (!values.length) {
        setNotice('Нет пустых статей, для которых в прошлом месяце был план.');
        return;
      }
      setDrafts((existing) => ({
        ...existing,
        [key]: { ...existing[key], ...Object.fromEntries(values.map((entry) => [entry.article_id, String(entry.amount_plan)])) },
      }));
      setNotice(`Добавлено в черновик: ${values.length}. Сохранённые планы не изменились.`);
    } catch (failure) {
      setError(extractApiError(failure, 'Не удалось загрузить план прошлого месяца.'));
    } finally {
      requestBusy.current = false;
      setBusy(null);
    }
  };

  const save = async () => {
    if (!canEdit || !projectId || !current || !changed.length || invalid || requestBusy.current) return;
    const validIds = new Set(current.articles.map((article) => article.id));
    if (changed.some(([id]) => !validIds.has(Number(id)))) {
      setError('Список статей изменился. Сбросьте черновик и проверьте бюджет заново.');
      return;
    }
    requestBusy.current = true;
    setBusy('save');
    setError('');
    setNotice('');
    try {
      const entries = await financeApi.saveBudget({
        target_id: projectId, period: month,
        entries: changed.map(([id, value]) => ({ article_id: Number(id), amount_plan: Number(value) })),
      });
      setLoaded((previous) => previous?.key === key ? { ...previous, entries } : previous);
      setDrafts((existing) => ({ ...existing, [key]: {} }));
      setNotice('Бюджет сохранён.');
    } catch (failure) {
      setError(extractApiError(failure, 'Не удалось сохранить бюджет.'));
    } finally {
      requestBusy.current = false;
      setBusy(null);
    }
  };

  const moneyCard = (label: string, value: string, color = 'text.primary') => (
    <Paper variant="outlined" sx={{ p: 1.5, flex: '1 1 158px', minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="h6" component="p" color={color} fontWeight={700}>{value}</Typography>
    </Paper>
  );

  return (
    <Stack spacing={2} component="section" aria-label="Бюджет проекта">
      <Paper variant="outlined" sx={{ p: 2 }}>
        <Stack spacing={1.5}>
          <Box>
            <Typography variant="h6" component="h2">Бюджет на месяц</Typography>
            <Typography variant="body2" color="text.secondary">План по статьям и фактические операции выбранного проекта.</Typography>
          </Box>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
            <TextField select size="small" label="Проект бюджета" value={projectId} disabled={!!busy}
              onChange={(event) => onProject(event.target.value ? Number(event.target.value) : '')} sx={{ minWidth: { sm: 220 } }}>
              {!projectId && <MenuItem value="">Выберите проект</MenuItem>}
              {projects.map((project) => <MenuItem key={project.id} value={project.id}>{project.name}</MenuItem>)}
            </TextField>
            <TextField size="small" label="Месяц бюджета" type="month" value={month} disabled={!!busy}
              onChange={(event) => { if (event.target.value) onMonth(event.target.value); }} InputLabelProps={{ shrink: true }} />
          </Stack>
        </Stack>
      </Paper>
      {error && <Alert severity="error"
        action={!current && key ? <Button color="inherit" size="small" onClick={() => setRetry((value) => value + 1)}>Повторить</Button> : undefined}>
        {error}
      </Alert>}
      {!projectId && <Alert severity="info">
        {projects.length ? 'Выберите проект на этом экране.' : 'Сначала создайте финансовую модель проекта на вкладке «Модели».'}
      </Alert>}
      {key && !current && !error && <LinearProgress aria-label="Загрузка бюджета" />}
      {current && (
        <>
          <Stack direction="row" flexWrap="wrap" spacing={1.25} useFlexGap aria-label="Итоги бюджета">
            {moneyCard('Лимит расходов', hasLimit ? rub(limit / 100) : 'Не задан')}
            {moneyCard('Потрачено', rub(spent / 100))}
            {moneyCard(left < 0 && hasLimit ? 'Превышение лимита' : 'Остаток бюджета',
              hasLimit ? rub(Math.abs(left) / 100) : '—', hasLimit && left < 0 ? 'error.main' : 'text.primary')}
            {moneyCard('Расходы без плана', rub(unplanned / 100))}
          </Stack>
          <Typography variant="caption" color="text.secondary">
            Остаток = план расходов минус факт по всем статьям проекта. Это не остаток на счёте; предстоящие расходы показаны отдельно, операции без статьи не учтены.
          </Typography>
          {projectId && <FinanceBudgetCommitments
            key={key} projectId={projectId} month={month} canEdit={canEdit}
            articles={expenses.map(({ article }) => article).filter((article) => article.is_active)}
            remainingCents={hasLimit ? left : null} isDraft={changed.length > 0}
          />}
          {incomes.length > 0 && <Typography variant="body2">
            Поступления: факт {rub(sum(incomes, 'fact') / 100)}
            {' · '}{incomes.some((row) => row.plan !== null) ? `план ${rub(sum(incomes, 'plan') / 100)}` : 'план не задан'}
          </Typography>}
          {notice && <Alert severity="info">{notice}</Alert>}
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center">
            {Object.entries(scopeLabel).map(([value, name]) => (
              <Chip key={value} clickable label={name} onClick={() => setScope(value as typeof scope)}
                color={scope === value ? 'primary' : 'default'} variant={scope === value ? 'filled' : 'outlined'}
                aria-pressed={scope === value} />
            ))}
            {canEdit && <>
              <Button variant="outlined" disabled={!!busy || !rows.length} onClick={() => void copyPrevious()}>
                {busy === 'copy' ? 'Загружаю план…' : 'Взять план прошлого месяца'}
              </Button>
              <Button variant="contained" disabled={!!busy || changed.length === 0 || invalid} onClick={() => void save()}>
                {busy === 'save' ? 'Сохраняю…' : 'Сохранить бюджет'}
              </Button>
              {changed.length > 0 && <>
                <Chip size="small" label={`Черновик: ${changed.length}`} color="warning" />
                <Button disabled={!!busy} onClick={() => { setDrafts((existing) => ({ ...existing, [key]: {} })); setNotice(''); setError(''); }}>
                  Сбросить черновик
                </Button>
              </>}
            </>}
          </Stack>
          {canEdit && <Typography variant="caption" color="text.secondary">
            Прошлый план заполняет только пустые статьи. Черновик не меняет бюджет до нажатия «Сохранить бюджет».
          </Typography>}
          <TableContainer component={Paper} variant="outlined">
            <Table size="small" sx={{ minWidth: { xs: 360, sm: 540 } }}>
              <TableHead>
                <TableRow>
                  <TableCell>Статья</TableCell>
                  <TableCell align="right">План</TableCell>
                  <TableCell align="right">Факт</TableCell>
                  <TableCell align="right">Отклонение</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {rows.filter((row) => scope === 'all' || row.article.direction === scope).map(({ article, fact, plan, savedPlan, value }) => {
                  const delta = plan === null ? 0 : cent(plan) - cent(fact);
                  const expense = article.direction === 'expense';
                  const label = plan === null ? '—' :
                    delta === 0 ? (expense ? 'Лимит исчерпан' : 'План выполнен') :
                      expense ? (delta > 0 ? 'Осталось ' : 'Сверх лимита ') : (delta > 0 ? 'До плана ' : 'Сверх плана ');
                  return (
                    <TableRow key={article.id}>
                      <TableCell sx={{ pl: 1.25 + article.depth * 1.5 }}>
                        <Typography variant="body2">{article.name}</Typography>
                        <Typography variant="caption" color="text.secondary">{expense ? 'Расход' : 'Доход'}</Typography>
                      </TableCell>
                      <TableCell align="right">
                        {canEdit ? <TextField size="small" type="number" placeholder="Нет плана" value={value}
                          disabled={!!busy} error={draft[article.id] !== undefined && !validAmount(value)}
                          onChange={(event) => changeDraft(article.id, event.target.value, savedPlan)}
                          inputProps={{ min: 0, step: 0.01, 'aria-label': `План: ${article.name}`, style: { textAlign: 'right' } }}
                          sx={{ width: { xs: 88, sm: 130 } }} />
                          : (plan === null ? 'Нет плана' : rub(plan))}
                      </TableCell>
                      <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>{rub(fact)}</TableCell>
                      <TableCell align="right">
                        <Typography variant="body2" color={plan !== null && (expense ? delta < 0 : delta > 0) ? 'error.main' : 'text.secondary'}>
                          {label}{plan !== null && delta !== 0 && rub(Math.abs(delta) / 100)}
                        </Typography>
                      </TableCell>
                    </TableRow>
                  );
                })}
                {!rows.some((row) => scope === 'all' || row.article.direction === scope) &&
                  <TableRow><TableCell colSpan={4}>Нет статей для выбранного фильтра.</TableCell></TableRow>}
              </TableBody>
            </Table>
          </TableContainer>
        </>
      )}
    </Stack>
  );
}
