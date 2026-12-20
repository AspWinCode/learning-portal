import React, { useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Paper,
  Stack,
  Typography,
} from '@mui/material';
import { api } from '../../services/api/client';
import { Dashboard, Profile, download, money, errorText, dateLabel } from './model';

type Row = {
  kind: 'summary' | 'deposit' | 'allocation';
  tax: string;
  day: string;
  period: string;
  charged?: number;
  credited?: number;
  remaining?: number;
  deposit?: number;
};
export type Snapshot = {
  inn: string;
  source: 'ip' | 'ul';
  observed: number;
  balance_date?: string | null;
  balance: number | null;
  rows: Row[];
  skipped: number;
  balance_at?: number;
  rows_at?: number;
};
const stamp = (t: number) => new Date(t).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' });
const cash = (n: number) => money(n / 100);
function Summary({ s, bank }: { s: Snapshot; bank: { day: string; cents: number }[] }) {
  const when = s.balance_at || s.observed;
  const asOf = s.rows_at || s.observed;
  const old = Date.now() - when > 86400000;
  return (
    <Stack spacing={1}>
      {s.balance != null ? (
        <Alert severity={old || s.balance < 0 ? 'warning' : 'info'}>
          Сальдо {cash(s.balance)} {s.balance_date && 'на ' + s.balance_date} · прочитано {stamp(when)}{' '}
          (Иркутск).{' '}
          {s.balance < 0 ? 'Долг по снимку ' + cash(-s.balance) : 'Отрицательного сальдо не показано.'}{' '}
          {old && 'Обновите данные.'}
        </Alert>
      ) : (
        <Typography>Сальдо не распознано</Typography>
      )}
      {!!s.rows.length && (
        <Typography variant="caption">
          Видимые строки · {stamp(asOf)} (Иркутск) · пропущено {s.skipped}
        </Typography>
      )}
      <Box sx={{ maxHeight: 320, overflow: 'auto' }}>
        {s.rows.map((r, i) => {
          const iso = r.day.replace(/^(\d\d)\.(\d\d)\.(\d{4})$/, '$3-$2-$1');
          const matches = bank.filter((x) => x.day === iso && x.cents === r.deposit);
          const unique =
            matches.length === 1 &&
            s.rows.filter((x) => x.day === r.day && x.deposit === r.deposit).length === 1;
          return (
            <Box key={i} sx={{ py: 1, borderBottom: 1, borderColor: 'divider', overflowWrap: 'anywhere' }}>
              <Typography fontWeight={600}>
                {[r.tax || 'Пополнение ЕНС', r.period, r.day].filter(Boolean).join(' · ')}
              </Typography>
              <Typography variant="body2">
                {[
                  r.charged != null ? 'Начислено ' + cash(r.charged) : '',
                  r.credited != null ? 'Зачтено ' + cash(r.credited) : '',
                  r.deposit != null ? 'Поступило ' + cash(r.deposit) : '',
                  r.remaining != null
                    ? 'К уплате ' + cash(r.remaining)
                    : r.charged != null && r.credited != null && r.charged >= 0 && r.credited >= 0
                      ? 'Разница по строке (оценка) ' + cash(r.charged - r.credited)
                      : '',
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </Typography>
              {r.deposit != null && (
                <Typography variant="caption">
                  {unique
                    ? 'Совпали сумма и дата списания в Точке. Проверьте документ.'
                    : 'Нет однозначной связи с выпиской'}
                </Typography>
              )}
            </Box>
          );
        })}
      </Box>
      {s.skipped > 0 && (
        <Alert severity="warning">Есть нераспознанные строки. Проверьте детализацию в ФНС.</Alert>
      )}
    </Stack>
  );
}
export function Ens({
  data,
  selected,
  refresh,
}: {
  data: Dashboard;
  selected?: Profile;
  refresh: () => Promise<void>;
}) {
  const [pending, set] = useState<Snapshot>();
  const [err, fail] = useState('');
  const [busy, lock] = useState(false);
  const profiles = (selected ? [selected] : data.profiles).filter(
    (p, i, a) => a.findIndex((x) => x.inn === p.inn) === i,
  );
  function bank(inn: string) {
    return data.profiles.filter((p) => p.inn === inn).flatMap((p) => data.pilot?.[p.id!]?.treasury || []);
  }
  useEffect(() => {
    function receive(e: MessageEvent) {
      if (e.origin !== location.origin || e.source !== window || e.data?.type !== 'lms-ens-preview' || busy)
        return;
      const s = e.data.data;
      if (
        !s ||
        !Array.isArray(s.rows) ||
        s.rows.length > 500 ||
        !s.rows.every((r: Row) => r && [r.day, r.tax, r.period].every((x) => typeof x === 'string')) ||
        !data.profiles.some((p) => p.inn === s.inn && (p.entity === 'ip' ? 'ip' : 'ul') === s.source)
      ) {
        fail('Не найден профиль с совпадающим ИНН и типом кабинета.');
        return;
      }
      fail('');
      set((prev) => prev || s);
    }
    window.addEventListener('message', receive);
    return () => window.removeEventListener('message', receive);
  }, [data, busy]);
  async function save() {
    if (!pending || busy) return;
    lock(true);
    fail('');
    try {
      await api.post('/accounting/ens/observe', { ...pending, confirmed: true });
      set(undefined);
      await refresh();
    } catch (e) {
      fail(errorText(e));
    } finally {
      lock(false);
    }
  }
  return (
    <Paper variant="outlined" sx={{ p: 2, borderRadius: 3 }} data-ens-ready="1">
      <Typography variant="h6">Единый налоговый счёт</Typography>
      <Typography variant="body2">
        Данные открытого кабинета на момент чтения. Зачёты и долг не складываются. Для ИП сальдо включает
        личные налоги.
      </Typography>
      {profiles.map((p) => {
        const s = data.ens?.[p.inn],
          debits = bank(p.inn);
        return (
          <Box component="details" key={p.inn} sx={{ py: 1 }}>
            <Box component="summary" sx={{ cursor: 'pointer', fontWeight: 600 }}>
              {p.name} ·{' '}
              {s?.balance != null
                ? 'сальдо ' + cash(s.balance) + ' · прочитано ' + stamp(s.balance_at || s.observed)
                : s
                  ? 'есть детализация'
                  : 'нет данных ФНС'}
            </Box>
            {s && <Summary s={s} bank={debits} />}
            {!!debits.length && (
              <details>
                <summary>Списания в пользу Казначейства (ФНС) · {debits.length}</summary>Банк не подтверждает
                распределение по налогам.
                {debits.map((d, i) => (
                  <Typography key={i}>
                    {dateLabel(d.day)} · {cash(d.cents)}
                  </Typography>
                ))}
              </details>
            )}
            <Button
              href={p.entity === 'ip' ? 'https://lkip2.nalog.ru/' : 'https://lkul.nalog.ru/'}
              target="_blank"
              rel="noopener noreferrer"
            >
              Открыть кабинет ФНС
            </Button>
          </Box>
        );
      })}
      <details>
        <summary>Подключить локальную сверку · Chrome / Edge</summary>
        <Typography variant="body2">
          Скачайте и распакуйте архив. В chrome://extensions или edge://extensions включите режим разработчика
          и загрузите распакованную папку. Обновите вкладки ФНС и LMS. Оставьте одну вкладку бухгалтерии в
          этом окне. Откройте ЕНС с видимым ИНН, нажмите значок расширения и проверьте данные. Для другого
          плательщика откройте его кабинет.
        </Typography>
        <Button
          onClick={async () => {
            try {
              download(
                (await api.get('/accounting/ens/extension', { responseType: 'blob' })).data,
                'ens-local.zip',
              );
            } catch (e) {
              fail(errorText(e));
            }
          }}
        >
          Скачать расширение
        </Button>
      </details>
      {!pending && err && <Alert severity="error">{err}</Alert>}
      {pending && (
        <Dialog open maxWidth="sm" fullWidth onClose={() => !busy && set(undefined)}>
          <DialogTitle>
            Сверка ЕНС · {data.profiles.find((p) => p.inn === pending.inn)?.name} · ИНН {pending.inn}
          </DialogTitle>
          <DialogContent>
            <Summary s={pending} bank={bank(pending.inn)} />
            <Alert severity="info">
              Видимая часть страницы. Новая детализация заменит предыдущую, без сложения. Проверьте период,
              фильтры и полноту. Сохранение не закрывает задачи и не отправляет платежи.
            </Alert>
            {err && <Alert severity="error">{err}</Alert>}
          </DialogContent>
          <DialogActions>
            <Button disabled={busy} onClick={() => set(undefined)}>
              Отмена
            </Button>
            <Button disabled={busy} variant="contained" onClick={save}>
              Подтверждаю сохранение в LMS
            </Button>
          </DialogActions>
        </Dialog>
      )}
    </Paper>
  );
}
