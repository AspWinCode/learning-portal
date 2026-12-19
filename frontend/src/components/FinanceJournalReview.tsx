import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, LinearProgress,
  Paper, Stack, Typography,
} from '@mui/material';
import { financeApi } from '../services/api';
import type { FinanceLedgerBankRow, FinanceReviewSuggestion } from '../types';
import { extractApiError } from '../utils/extractApiError';

type Row = FinanceLedgerBankRow;
type ReviewKind = 'duplicate' | 'ambiguous' | 'incoming' | 'expense' | 'unclassified';

const PAGE_SIZE = 30;
const amountFormatter = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB' });

export const reviewKind = (row: Row, academyPayment: boolean): ReviewKind | null => {
  if (row.possible_duplicate) return 'duplicate';
  if (row.direction === 'transfer' || row.transfer_group_id || row.status === 'ignored' ||
      row.bank_transaction_status === 'ignored') return null;
  if (academyPayment && row.direction === 'income' && !row.student_id && row.status !== 'applied') {
    if (row.bank_transaction_status === 'ambiguous') return 'ambiguous';
    if (row.bank_transaction_status === 'new' || row.bank_transaction_status === 'no_match') return 'incoming';
  }
  if (row.target_id == null || row.article_id == null) {
    return row.direction === 'expense' ? 'expense' : 'unclassified';
  }
  return null;
};

const reasons: Record<ReviewKind, string> = {
  duplicate: 'Сверьте с выпиской. Похожие записи могут быть разными платежами.',
  ambiguous: 'Есть несколько вариантов. Проверьте назначение и выберите ученика вручную.',
  incoming: 'Поступление ещё не зачислено ученику. Откройте подсказку или выберите вручную.',
  expense: 'Укажите проект и статью, чтобы расход попал в нужный бюджет.',
  unclassified: 'Не хватает проекта или статьи. Проверьте назначение операции.',
};

const labels: Record<ReviewKind, string> = {
  duplicate: 'Возможный дубль',
  ambiguous: 'Несколько учеников',
  incoming: 'Не зачислено',
  expense: 'Неразобранный расход',
  unclassified: 'Не разнесено',
};

interface Props {
  rows: Row[];
  loading: boolean;
  canManage: boolean;
  scope: string;
  isAcademyPayment: (row: Row) => boolean;
  onAssign: (row: Row) => void;
  onSplit: (row: Row) => void;
  onEdit: (row: Row) => void;
  onConfirmed: (row: Row, kind: 'student' | 'article') => void;
  renderDuplicate: (row: Row) => ReactNode;
}

export default function FinanceJournalReview({
  rows, loading, canManage, scope, isAcademyPayment, onAssign, onSplit, onEdit, onConfirmed, renderDuplicate,
}: Props) {
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [activeRow, setActiveRow] = useState<Row | null>(null);
  const [suggestion, setSuggestion] = useState<FinanceReviewSuggestion | null>(null);
  const [fetching, setFetching] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const pendingRequest = useRef<AbortController | null>(null);
  const confirmationPending = useRef(false);

  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [scope]);
  useEffect(() => () => pendingRequest.current?.abort(), []);

  const currentRow = rows.find((row) => row.id === activeRow?.id);
  const reviewStillCurrent = Boolean(activeRow && currentRow &&
    currentRow.amount === activeRow.amount && !currentRow.possible_duplicate);

  const closeSuggestion = () => {
    if (confirmationPending.current) return;
    pendingRequest.current?.abort();
    pendingRequest.current = null;
    setActiveRow(null);
    setSuggestion(null);
    setError('');
  };

  const openSuggestion = async (row: Row) => {
    if (!canManage || row.possible_duplicate || confirmationPending.current) return;
    pendingRequest.current?.abort();
    const controller = new AbortController();
    pendingRequest.current = controller;
    setActiveRow(row);
    setSuggestion(null);
    setError('');
    setFetching(true);
    try {
      const result = await financeApi.getReviewSuggestion(row.id, controller.signal);
      if (!controller.signal.aborted) setSuggestion(result);
    } catch (reason) {
      if (!controller.signal.aborted) setError(extractApiError(reason, 'Не удалось получить подсказку.'));
    } finally {
      if (!controller.signal.aborted) setFetching(false);
    }
  };

  const confirmSuggestion = async () => {
    if (!activeRow || !reviewStillCurrent || !canManage || confirmationPending.current || !suggestion) return;
    const plan = suggestion.kind === 'student' && suggestion.student
      ? { kind: suggestion.kind, id: suggestion.student.id }
      : suggestion.kind === 'article' && suggestion.article
        ? { kind: suggestion.kind, id: suggestion.article.id } : null;
    if (!plan) return;
    confirmationPending.current = true;
    setSaving(true);
    setError('');
    try {
      const updated = await financeApi.confirmReviewSuggestion(activeRow.id, { ...plan, amount: activeRow.amount });
      setActiveRow(null);
      setSuggestion(null);
      onConfirmed(updated, plan.kind);
    } catch (reason) {
      setError(extractApiError(reason, 'Не удалось подтвердить действие. Проверьте операцию и откройте подсказку заново.'));
    } finally {
      confirmationPending.current = false;
      setSaving(false);
    }
  };

  const remaining = rows.length - visibleCount;
  return (
    <Stack component="section" aria-label="Очередь разбора" spacing={1.5}>
      <Box>
        <Typography variant="h6" component="h2">Очередь разбора</Typography>
        <Typography variant="body2" color="text.secondary">{scope}</Typography>
        <Typography variant="body2" color="text.secondary">
          Здесь только операции, уже загруженные в журнал. Открытие очереди не зачисляет и не удаляет платежи.
        </Typography>
      </Box>
      {loading && <LinearProgress aria-label="Загружаю операции для разбора" />}
      {!loading && rows.length === 0 && <Alert severity="info">В выбранных операциях нет записей для разбора.</Alert>}
      {!loading && rows.length > 0 && (
        <Typography variant="caption" color="text.secondary">К разбору в выбранных операциях: {rows.length}</Typography>
      )}
      {!loading && rows.slice(0, visibleCount).map((row) => {
        const kind = reviewKind(row, isAcademyPayment(row));
        if (!kind) return null;
        const possibleStudent = kind === 'incoming' || kind === 'ambiguous';
        const canClassify = !row.article_id || !row.target_id;
        const amount = amountFormatter.format(Math.abs(row.amount));
        const name = row.description?.trim() || row.counterparty_name?.trim() || `Операция №${row.id}`;
        return (
          <Paper key={row.id} component="article" aria-label={name} variant="outlined" sx={{ p: 1.5 }}>
            <Stack spacing={0.75}>
              <Stack direction="row" spacing={1} alignItems="baseline" justifyContent="space-between">
                <Typography variant="subtitle2" sx={{ overflowWrap: 'anywhere' }}>{name}</Typography>
                <Typography fontWeight={700} sx={{ whiteSpace: 'nowrap' }}>{amount}</Typography>
              </Stack>
              <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                {kind === 'duplicate' ? renderDuplicate(row) : (
                  <Chip size="small" variant="outlined" color={kind === 'ambiguous' ? 'warning' : 'default'} label={labels[kind]} />
                )}
                <Typography variant="caption" color="text.secondary">
                  {row.occurred_at ? new Date(row.occurred_at).toLocaleDateString('ru-RU') : 'Без даты'}
                  {' · '}{row.direction === 'expense' ? 'Расход' : 'Поступление'}
                  {' · '}{row.account_name || 'Счёт не указан'}
                  {' · '}{row.target_name || 'Без проекта'}
                  {' · '}{row.article_name || 'Без статьи'}
                </Typography>
              </Stack>
              <Typography variant="body2" color="text.secondary">{reasons[kind]}</Typography>
              {canManage && kind !== 'duplicate' && (
                <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                  {kind !== 'ambiguous' && (
                    <Button size="small" variant="outlined" onClick={() => void openSuggestion(row)}>Подсказка</Button>
                  )}
                  {possibleStudent && (
                    <>
                      <Button size="small" onClick={() => onAssign(row)}>Выбрать ученика</Button>
                      <Button size="small" onClick={() => onSplit(row)}>Разделить</Button>
                    </>
                  )}
                  {canClassify && <Button size="small" onClick={() => onEdit(row)}>Проект и статья</Button>}
                </Stack>
              )}
            </Stack>
          </Paper>
        );
      })}
      {!loading && remaining > 0 && (
        <Button onClick={() => setVisibleCount((count) => count + PAGE_SIZE)}>Показать ещё ({remaining})</Button>
      )}

      <Dialog
        open={activeRow !== null}
        onClose={closeSuggestion}
        aria-labelledby="finance-review-suggestion-title"
        fullWidth
        maxWidth="xs"
      >
        <DialogTitle id="finance-review-suggestion-title">Подсказка по операции</DialogTitle>
        <DialogContent>
          <Stack spacing={1.25}>
            {activeRow && (
              <Typography variant="body2" color="text.secondary">
                Операция №{activeRow.id} · {amountFormatter.format(Math.abs(activeRow.amount))}
              </Typography>
            )}
            {fetching && <LinearProgress aria-label="Проверяю операцию" />}
            {error && <Alert severity="error">{error}</Alert>}
            {!loading && !reviewStillCurrent && <Alert severity="warning">Операция изменилась. Откройте подсказку заново.</Alert>}
            {suggestion && (
              <>
                <Typography>{suggestion.reason}</Typography>
                {suggestion.kind === 'student' && suggestion.student && (
                  <Typography fontWeight={700}>Ученик: {suggestion.student.name}</Typography>
                )}
                {suggestion.kind === 'article' && suggestion.article && (
                  <Typography fontWeight={700}>Статья: {suggestion.article.name}</Typography>
                )}
              </>
            )}
          </Stack>
        </DialogContent>
        <DialogActions sx={{ flexWrap: 'wrap' }}>
          <Button onClick={closeSuggestion} disabled={saving}>Закрыть</Button>
          {!error && suggestion && reviewStillCurrent && (
            suggestion.kind === 'student' && suggestion.student ? (
              <Button variant="contained" disabled={saving} onClick={() => void confirmSuggestion()}>
                Подтвердить зачисление
              </Button>
            ) : suggestion.kind === 'article' && suggestion.article ? (
              <Button variant="contained" disabled={saving} onClick={() => void confirmSuggestion()}>
                Подтвердить статью
              </Button>
            ) : null
          )}
        </DialogActions>
      </Dialog>
    </Stack>
  );
}
