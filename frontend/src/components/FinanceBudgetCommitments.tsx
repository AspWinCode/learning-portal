import { useEffect, useRef, useState } from 'react';
import {
  Alert, Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, LinearProgress,
  MenuItem, Paper, Stack, TextField, Typography,
} from '@mui/material';
import { financeApi } from '../services/api';
import type { BudgetCommitment, BudgetCommitmentCandidate, BudgetCommitmentData } from '../types';
import { extractApiError } from '../utils/extractApiError';

type Article = { id: number; name: string };
type Form = { id?: number; title: string; article: string; due: string; amount: string; recurring?: boolean };
type DialogState = { mode: 'form'; form: Form } | { mode: 'link' | 'delete' | 'unlink' | 'stop'; row: BudgetCommitment };
interface Props {
  projectId: number;
  month: string;
  canEdit: boolean;
  articles: Article[];
  remainingCents: number | null;
  isDraft: boolean;
}

const money = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB' });
const rub = (amount: number) => money.format(amount);
const showDate = (date: string) => date.slice(0, 10).split('-').reverse().join('.');
const localToday = () => {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((part) => String(part).padStart(2, '0')).join('-');
};
const nextPeriod = (period: string) => {
  const [year, month] = period.split('-').map(Number);
  return month === 12 ? `${year + 1}-01` : `${year}-${String(month + 1).padStart(2, '0')}`;
};
const formatPeriod = (period: string) => period.split('-').reverse().join('.');
const validAmount = (value: string) => /^\d{1,12}(?:[.,]\d{1,2})?$/.test(value) && Number(value.replace(',', '.')) > 0;

export default function FinanceBudgetCommitments({
  projectId, month, canEdit, articles, remainingCents, isDraft,
}: Props) {
  const [rows, setRows] = useState<BudgetCommitment[] | null>(null);
  const [loadError, setLoadError] = useState('');
  const [actionError, setActionError] = useState('');
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const [candidates, setCandidates] = useState<BudgetCommitmentCandidate[] | null>(null);
  const [selection, setSelection] = useState('');
  const linkId = dialog?.mode === 'link' ? dialog.row.id : null;

  useEffect(() => {
    let active = true;
    setLoadError('');
    void financeApi.listBudgetCommitments(projectId, month).then((result) => {
      if (active) setRows(result);
    }).catch((failure) => {
      if (active) setLoadError(extractApiError(failure, 'Не удалось загрузить предстоящие расходы.'));
    });
    return () => { active = false; };
  }, [projectId, month, reload]);

  useEffect(() => {
    if (linkId === null) return;
    let active = true;
    void financeApi.listBudgetCommitmentCandidates(linkId, linkId < 0 ? month : undefined).then((result) => {
      if (active) setCandidates(result);
    }).catch((failure) => {
      if (active) setActionError(extractApiError(failure, 'Не удалось найти операции журнала.'));
    });
    return () => { active = false; };
  }, [linkId, month]);

  const open = (next: DialogState) => {
    setNotice('');
    setActionError('');
    setCandidates(null);
    setSelection('');
    setDialog(next);
  };
  const form = dialog?.mode === 'form' ? dialog.form : null;
  const updateForm = (values: Partial<Form>) => {
    setDialog((previous) => previous?.mode === 'form' ? { mode: 'form', form: { ...previous.form, ...values } } : previous);
  };
  const canSave = form && form.title.trim() && articles.some((article) => String(article.id) === form.article)
    && /^\d{4}-\d{2}-\d{2}$/.test(form.due) && validAmount(form.amount);
  const today = localToday();
  const thisPeriod = today.slice(0, 7);
  const stopPeriod = nextPeriod(month > thisPeriod ? month : thisPeriod);
  const pending = rows?.filter((row) => row.status !== 'paid')
    .reduce((sum, row) => sum + Math.round(row.amount * 100), 0) ?? 0;
  const free = remainingCents === null ? null : remainingCents - pending;

  const submit = async () => {
    if (!dialog || locked.current || !canEdit) return;
    if (dialog.mode === 'form' && !canSave) return;
    if (dialog.mode === 'link' && !selection) return;
    locked.current = true;
    setBusy(true);
    setActionError('');
    try {
      if (dialog.mode === 'stop' && dialog.row.recurrence_id) {
        await financeApi.stopBudgetRecurrence(dialog.row.recurrence_id, stopPeriod);
        setNotice(`Повтор остановлен с ${formatPeriod(stopPeriod)}. Ранее запланированные месяцы и журнал не изменились.`);
        setReload((value) => value + 1);
        setDialog(null);
        return;
      }
      let result: BudgetCommitment | null = null;
      if (dialog.mode === 'form') {
        const { id, title, article, due, amount, recurring } = dialog.form;
        const payload: BudgetCommitmentData = {
          title: title.trim(), article_id: Number(article), due_date: due, amount: Number(amount.replace(',', '.')),
        };
        result = id
          ? await financeApi.editBudgetCommitment(id, payload)
          : await financeApi.createBudgetCommitment({ target_id: projectId, ...payload, ...(recurring ? { repeat_monthly: true } : {}) });
        setNotice(recurring ? 'Регулярный расход сохранён.' : result.due_date.startsWith(month + '-') ? 'Предстоящий расход сохранён.' : 'Расход сохранён в другом месяце.');
      } else if (dialog.mode === 'delete') {
        await financeApi.deleteBudgetCommitment(dialog.row.id, dialog.row.id < 0 ? month : undefined);
        setNotice(dialog.row.recurrence_id ? 'Этот месяц пропущен. Повтор и журнал не изменились.' : 'Предстоящий расход удалён. Журнал не изменился.');
      } else {
        const isLink = dialog.mode === 'link';
        result = await financeApi.linkBudgetCommitmentPayment(dialog.row.id, isLink ? Number(selection) : null, dialog.row.id < 0 ? month : undefined);
        setNotice(isLink ? 'Расход связан с записью журнала.' : 'Связь снята. Операция осталась в журнале.');
      }
      const editedId = dialog.mode === 'form' ? dialog.form.id : dialog.row.id;
      const updated = result;
      setRows((current) => [
        ...(current ?? []).filter((row) => row.id !== editedId),
        ...(updated?.due_date.startsWith(month + '-') && (!updated.recurrence_ends_before ||
          updated.due_date < updated.recurrence_ends_before || updated.transaction_id !== null) ? [updated] : []),
      ].sort((a, b) => a.due_date.localeCompare(b.due_date) || a.id - b.id));
      setDialog(null);
    } catch (failure) {
      setActionError(extractApiError(failure, 'Не удалось обновить предстоящий расход.'));
    } finally {
      locked.current = false;
      setBusy(false);
    }
  };

  return <Paper variant="outlined" component="section" aria-label="Предстоящие расходы" sx={{ p: 2, minWidth: 0 }}>
    <Stack spacing={1.5}>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} alignItems={{ sm: 'center' }} justifyContent="space-between">
        <Box>
          <Typography variant="h6" component="h3">Предстоящие расходы</Typography>
          <Typography variant="body2" color="text.secondary">
            Хостинг, сервисы и выплаты, которые ещё нужно оплатить.
          </Typography>
        </Box>
        {canEdit && <Button variant="outlined" disabled={!rows || !articles.length}
          onClick={() => open({ mode: 'form', form: { title: '', article: '', amount: '', due: today.startsWith(month + '-') ? today : `${month}-01` } })}>
          Добавить расход
        </Button>}
      </Stack>
      {canEdit && !articles.length && <Typography variant="caption" color="text.secondary">
        Чтобы добавить расход, нужна действующая статья расходов проекта.
      </Typography>}
      {loadError && <Alert severity="error"
        action={<Button color="inherit" size="small" onClick={() => setReload((value) => value + 1)}>Повторить</Button>}>{loadError}</Alert>}
      {!rows && !loadError && <LinearProgress aria-label="Загрузка предстоящих расходов" />}
      {rows && <>
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5} aria-label="Остаток с учётом платежей">
          <Box sx={{ flex: 1 }}>
            <Typography variant="caption" color="text.secondary">К оплате в этом месяце</Typography>
            <Typography variant="h6" component="p">{rub(pending / 100)}</Typography>
          </Box>
          <Box sx={{ flex: 1 }}>
            <Typography variant="caption" color="text.secondary">{free !== null && free < 0 ? 'Не хватает по плану' : 'Свободно после платежей'}</Typography>
            <Typography variant="h6" component="p" color={free !== null && free < 0 ? 'error.main' : 'text.primary'}>
              {free === null ? 'Задайте лимит' : rub(Math.abs(free / 100))}
            </Typography>
          </Box>
        </Stack>
        <Typography variant="caption" color="text.secondary">
          Лимит минус факт и предстоящие расходы выбранного месяца. После оплаты свяжи запись с журналом, чтобы не вычитать сумму дважды. Это не остаток на счёте.{isDraft ? ' Учтён черновик лимита.' : ''}
        </Typography>
        {notice && <Alert severity="info">{notice}</Alert>}
        {!rows.length && <Typography variant="body2" color="text.secondary">На этот месяц пока ничего не запланировано.</Typography>}
        {rows.map((row) => <Stack key={row.id} direction={{ xs: 'column', sm: 'row' }} spacing={1}
          alignItems={{ sm: 'center' }} justifyContent="space-between" sx={{ borderTop: 1, borderColor: 'divider', pt: 1.25 }}>
          <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
            <Typography fontWeight={650}>{row.title}</Typography>
            <Typography variant="body2" color="text.secondary">
              {showDate(row.due_date)} · {row.article_name} · {rub(row.amount)}
            </Typography>
          </Box>
          <Stack direction="row" flexWrap="wrap" spacing={0.75} alignItems="center" useFlexGap>
            <Chip size="small" color={row.status === 'paid' ? 'success' : row.status === 'review' || row.due_date < today ? 'warning' : 'default'}
              label={row.status === 'paid' ? `В журнале №${row.transaction_id}` : row.status === 'review' ? 'Связь нужно проверить' : row.due_date < today ? 'Просрочено' : 'К оплате'} />
            {row.recurrence_id && <Chip size="small" variant="outlined" label={row.recurrence_ends_before
              ? `Не повторяется с ${formatPeriod(row.recurrence_ends_before.slice(0, 7))}`
              : 'Каждый месяц'} />}
            {canEdit && (row.transaction_id === null ? <>
              <Button size="small" onClick={() => open({ mode: 'link', row })}>Связать с журналом</Button>
              {!row.recurrence_id && <Button size="small" onClick={() => open({ mode: 'form', form: {
                id: row.id, title: row.title, article: String(row.article_id), amount: String(row.amount), due: row.due_date,
              } })}>Изменить</Button>}
              <Button size="small" onClick={() => open({ mode: 'delete', row })}>{row.recurrence_id ? 'Пропустить месяц' : 'Удалить'}</Button>
            </> : <Button size="small" onClick={() => open({ mode: 'unlink', row })}>Снять связь</Button>)}
            {canEdit && row.recurrence_id && !row.recurrence_ends_before &&
              <Button size="small" onClick={() => open({ mode: 'stop', row })}>Остановить повтор</Button>}
          </Stack>
        </Stack>)}
      </>}
    </Stack>
    <Dialog open={dialog !== null} onClose={() => { if (!busy) setDialog(null); }} fullWidth maxWidth="xs">
      <DialogTitle>{dialog?.mode === 'link' ? 'Связать с оплаченным расходом' :
        dialog?.mode === 'delete' ? (dialog.row.recurrence_id ? 'Пропустить расход в этом месяце?' : 'Удалить предстоящий расход?') :
          dialog?.mode === 'stop' ? 'Остановить ежемесячный повтор?' :
          dialog?.mode === 'unlink' ? 'Снять связь с журналом?' :
            form?.id ? 'Изменить предстоящий расход' : 'Новый предстоящий расход'}</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ pt: 0.75 }}>
          {actionError && <Alert severity="error">{actionError}</Alert>}
          {form && <>
            <TextField autoFocus size="small" label="Название расхода" value={form.title} disabled={busy}
              onChange={(e) => updateForm({ title: e.target.value })} inputProps={{ maxLength: 120 }} />
            <TextField select size="small" label="Статья расхода" value={form.article} disabled={busy}
              onChange={(e) => updateForm({ article: e.target.value })}>
              <MenuItem value="" disabled>Выберите статью</MenuItem>
              {articles.map((article) => <MenuItem key={article.id} value={String(article.id)}>{article.name}</MenuItem>)}
            </TextField>
            <TextField size="small" type="date" label="Оплатить до" value={form.due} disabled={busy}
              InputLabelProps={{ shrink: true }} onChange={(e) => updateForm({ due: e.target.value })} />
            <TextField size="small" label="Сумма, ₽" value={form.amount} disabled={busy}
              inputProps={{ inputMode: 'decimal', maxLength: 15 }} onChange={(e) => updateForm({ amount: e.target.value })} />
            {!form.id && <FormControlLabel
              control={<Checkbox checked={!!form.recurring} onChange={(e) => updateForm({ recurring: e.target.checked })} disabled={busy} />}
              label="Повторять каждый месяц"
            />}
            <Typography variant="caption" color="text.secondary">{form.recurring
              ? 'Если в месяце нет выбранного числа, расход появится на последний день. Оплата не создаётся.'
              : 'Это план, запись об оплате не создаётся.'}</Typography>
          </>}
          {dialog?.mode === 'link' && <>
            <Typography variant="body2">Выбери уже внесённую оплату с той же суммой и статьёй за этот месяц.</Typography>
            {!candidates && !actionError && <LinearProgress aria-label="Поиск операций" />}
            {candidates?.length === 0 && <Alert severity="info">Подходящих расходов в журнале пока нет.</Alert>}
            {!!candidates?.length && <TextField select size="small" label="Операция журнала" value={selection}
              disabled={busy} onChange={(e) => setSelection(e.target.value)}>
              {candidates.map((tx) => <MenuItem key={tx.id} value={String(tx.id)} sx={{ whiteSpace: 'normal' }}>
                {showDate(tx.occurred_on)} · {rub(tx.amount)} · {tx.description} (№{tx.id})
              </MenuItem>)}
            </TextField>}
          </>}
          {dialog?.mode === 'delete' && <Typography variant="body2">
            «{dialog.row.title}» исчезнет из плана этого месяца. {dialog.row.recurrence_id
              ? 'В следующих месяцах повторится как обычно. ' : ''}Журнал не изменится.
          </Typography>}
          {dialog?.mode === 'stop' && <Typography variant="body2">
            «{dialog.row.title}» перестанет появляться с {formatPeriod(stopPeriod)}. Предыдущие месяцы и записи журнала сохранятся.
          </Typography>}
          {dialog?.mode === 'unlink' && <Typography variant="body2">
            «{dialog.row.title}» снова будет учитываться в сумме к оплате. Запись журнала не удалится.
          </Typography>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setDialog(null)} disabled={busy}>Отмена</Button>
        <Button variant="contained" disabled={busy || (dialog?.mode === 'form' && !canSave) || (dialog?.mode === 'link' && !selection)}
          onClick={() => void submit()}>
          {dialog?.mode === 'link' ? 'Связать' : dialog?.mode === 'delete' ? (dialog.row.recurrence_id ? 'Пропустить месяц' : 'Удалить из плана') :
            dialog?.mode === 'stop' ? 'Остановить повтор' :
            dialog?.mode === 'unlink' ? 'Снять связь' : 'Сохранить расход'}
        </Button>
      </DialogActions>
    </Dialog>
  </Paper>;
}
