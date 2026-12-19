import React, { useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  Paper,
  Stack,
  Typography,
} from '@mui/material';
import { Feed, Book, BankItem } from './bookTypes';
import { money, Profile, errorText, dateLabel } from './model';
import { api } from '../../services/api/client';

export const categories: Record<string, string> = {
  ambiguous: 'Проверить связь',
  receipt: 'Прочие поступления',
  linked: 'Связаны с зачислением',
  fee: 'Возможные комиссии',
  debit: 'Прочие списания',
  own: 'Свой ИНН',
};
const cash = (n: number) => money((n || 0) / 100);
const grid = { display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 1.5 };
export function BankFeed({
  feed: f,
  onPick,
  category,
}: {
  feed: Feed;
  onPick?: (v: string) => void;
  category?: string;
}) {
  return (
    <Paper sx={{ p: 2.5, borderRadius: 3 }} variant="outlined">
      <Stack spacing={1.5}>
        <Stack direction="row" gap={1} alignItems="center" flexWrap="wrap">
          <Typography fontWeight={700}>Точка · •••• {f.mask}</Typography>
          <Chip
            size="small"
            color={f.ready ? 'success' : 'warning'}
            label={f.ready ? 'Выписка сверена по остатку' : 'Проверьте загрузку'}
          />
        </Stack>
        <Typography variant="body2" color="text.secondary">
          Обновление каждый час ·{' '}
          {f.checked
            ? new Date(f.checked).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' }) + ' (Иркутск)'
            : 'первая загрузка'}
          {f.through ? ' · с января по ' + dateLabel(f.through) : ''}
        </Typography>
        {!f.ready && (
          <Alert severity="warning">
            Свежая выписка не подтверждена.{' '}
            {f.error === 'missing' || f.error === 'conflict'
              ? 'Состав операций изменился. Предыдущие записи сохранены.'
              : 'Проверьте доступ банка и полноту выписки.'}{' '}
            До сверки данные предварительные.
          </Alert>
        )}
        {f.checked && (
          <>
            <Box sx={grid}>
              {[
                ['income', 'Поступило'],
                ['expense', 'Списано'],
              ].map(([key, title]) => (
                <Box key={key} sx={{ p: 1.5, bgcolor: 'action.hover', borderRadius: 2 }}>
                  <Typography color="text.secondary" variant="body2">
                    {title} · {f.counts[key] || 0} операций
                  </Typography>
                  <Typography variant="h6">{cash(f.amounts[key])}</Typography>
                </Box>
              ))}
            </Box>
            <Typography fontWeight={600}>К разбору по выписке · {f.pending}</Typography>
            <Stack direction="row" flexWrap="wrap" gap={1}>
              {Object.entries(categories)
                .filter(([k]) => f.counts[k])
                .map(([k, label]) => (
                  <Chip
                    key={k}
                    sx={{ maxWidth: '100%' }}
                    color={category === k ? 'primary' : k === 'ambiguous' ? 'warning' : 'default'}
                    variant={category === k ? 'filled' : 'outlined'}
                    onClick={onPick ? () => onPick(k) : undefined}
                    label={label + ' · ' + f.counts[k] + ' · ' + cash(f.amounts[k])}
                  />
                ))}
              {onPick && (
                <Button size="small" onClick={() => onPick('')}>
                  Все движения
                </Button>
              )}
            </Stack>
            {f.ready && Object.keys(f.estimates).length > 0 && (
              <>
                <Typography fontWeight={600}>Предварительная оценка за год</Typography>
                <Box sx={grid}>
                  {Object.entries(f.estimates).map(([k, n]) => (
                    <Box key={k}>
                      <Typography variant="body2">{k}</Typography>
                      <Typography fontWeight={700}>{money(Number(n))}</Typography>
                    </Box>
                  ))}
                </Box>
                <Typography variant="body2" color="text.secondary">
                  Доход в оценке · {money(Number(f.projected_income))}.{' '}
                  {f.include_linked
                    ? 'К регистру добавлены только ещё не проведённые поступления с однозначным зачислением.'
                    : 'Использован только налоговый регистр.'}{' '}
                  {f.manual &&
                    'Есть ручные записи, автоматическое добавление поступлений в оценку отключено.'}{' '}
                  Неучтённые поступления могут увеличить налог. Для вычета нужны документы. Оценка не меняет
                  декларацию и не учитывает уплаченные авансы.
                </Typography>
              </>
            )}
            {!f.counts.income && !f.counts.expense && (
              <Typography variant="body2">
                Банк подтвердил отсутствие движений за период. Проверьте остальные счета и обязательства.
              </Typography>
            )}
          </>
        )}
      </Stack>
    </Paper>
  );
}
export function Batch({
  items,
  p,
  book,
  category,
  done,
}: {
  items: BankItem[];
  p: Profile;
  book: Book;
  category: string;
  done: () => void;
}) {
  const [open, show] = useState(false),
    [busy, lock] = useState(false),
    [error, fail] = useState(''),
    [ok, check] = useState(false);
  const [remember, saveRule] = useState(false);
  const income = category === 'linked';
  const [single, onlyFirst] = useState(false);
  const available = items
    .filter(
      (s) =>
        s.id < 0 &&
        s.issue === 'new' &&
        s.category === category &&
        s.label !== 'Возвраты и отмены' &&
        Number(s.day.slice(5, 7)) > book.closed &&
        (!income || s.party),
    )
    .slice(0, single && open ? 1 : 40);
  if (!book.feed?.ready || p.patents.length || !['linked', 'fee'].includes(category) || !available.length)
    return null;
  async function post() {
    lock(true);
    fail('');
    try {
      await api.post('/accounting/profiles/' + p.id + '/bank-batch', {
        ids: available.map((i) => i.id),
        confirmed: ok,
        remember,
        profile_revision: p.revision,
        version: book.version,
        revision: book.feed?.revision,
        category,
      });
      show(false);
      done();
    } catch (e) {
      fail(errorText(e));
    } finally {
      lock(false);
    }
  }
  return (
    <>
      <Button
        variant="outlined"
        onClick={() => {
          check(false);
          saveRule(false);
          onlyFirst(false);
          fail('');
          show(true);
        }}
      >
        Проверить группу · {available.length} операций
      </Button>
      <Dialog open={open} onClose={() => !busy && show(false)} fullWidth maxWidth="md">
        <DialogTitle>
          {income ? 'Расчёты с клиентами · Дт 51 Кт 62' : 'Банковские комиссии · Дт 91.02 Кт 51'} ·{' '}
          {cash(available.reduce((s, i) => s + i.cents, 0))}
        </DialogTitle>
        <DialogContent dividers>
          <Stack spacing={1.5}>
            <Alert severity="warning">
              Проверяйте каждую строку. Подтверждение создаст отдельные проводки по всем показанным операциям.{' '}
              {income
                ? 'Суммы будут учтены как доход. Исключите целевые поступления, авансы с другим порядком учёта, возвраты и суммы с НДС.'
                : p.regime === 'osno' || p.regime === 'net'
                  ? 'Суммы будут признаны налоговыми расходами.'
                  : 'Операции останутся вне налогового регистра.'}{' '}
              Если есть сомнения, закройте окно и проведите строки по отдельности.
            </Alert>
            <FormControlLabel
              control={
                <Checkbox
                  checked={single}
                  disabled={busy}
                  onChange={(_, v) => {
                    onlyFirst(v);
                    check(false);
                  }}
                />
              }
              label="Провести только первую строку"
            />
            {available[0].party &&
              available[0].description &&
              (income || ['Комиссии за чеки', 'Комиссии за переводы'].includes(available[0].label || '')) && (
                <FormControlLabel
                  control={<Checkbox checked={remember} disabled={busy} onChange={(_, v) => saveRule(v)} />}
                  label={`Запомнить первую строку как правило до конца года. Проводить новые операции автоматически с тем же налоговым учётом для «${available[0].party}» до ${cash(available[0].cents)} включительно · ${income ? 'только при однозначном зачислении и совпадении назначения' : available[0].label}. Подтверждаю условия для будущих операций.`}
                />
              )}
            {available.map((s) => (
              <Box key={s.id} sx={{ overflowWrap: 'anywhere' }}>
                <b>
                  {dateLabel(s.day)} · {cash(s.cents)} · {s.party} · …{s.reference}
                </b>
                <Typography variant="body2">{s.description}</Typography>
              </Box>
            ))}
            <FormControlLabel
              control={<Checkbox checked={ok} disabled={busy} onChange={(_, v) => check(v)} />}
              label="Проверены документы, деловая цель, налоговый учёт и отсутствие ручных дублей"
            />
            {error && <Alert severity="error">{error}</Alert>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button disabled={busy} onClick={() => show(false)}>
            Отмена
          </Button>
          <Button disabled={!ok || busy} variant="contained" onClick={post}>
            Провести {available.length}
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
