import React, { useState } from 'react';
import {
  Alert,
  Button,
  Checkbox,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControlLabel,
  Stack,
  Typography,
} from '@mui/material';
import { api } from '../../services/api/client';
import { Profile, Task, errorText, money } from './model';

type Preview = { token: string; order: Record<string, string> };
export function Enp({
  task,
  profile,
  amount,
  saved,
}: {
  task: Task;
  profile: Profile;
  amount: string;
  saved: () => Promise<void>;
}) {
  const [preview, set] = useState<Preview>();
  const [checked, check] = useState(false);
  const [busy, lock] = useState(false);
  const [result, finish] = useState('');
  const [error, fail] = useState('');
  const url = '/accounting/tasks/' + task.id + '/enp-';
  const status = result || task.enp;
  if (!result && !['open', 'prepared'].includes(task.state) && !['bank', 'unknown'].includes(status || ''))
    return null;
  const blocked = status === 'bank' || status === 'unknown';
  async function submit(confirm: boolean) {
    if (busy || blocked) return;
    lock(true);
    fail('');
    try {
      const r = await api.post(url + (confirm ? 'confirm' : 'preview'), {
        revision: task.revision,
        amount,
        ...(confirm ? { token: preview?.token, confirmed: checked } : {}),
      });
      if (confirm) {
        finish(r.data.status);
        set(undefined);
      } else {
        check(false);
        set(r.data);
      }
    } catch (e) {
      if (confirm) {
        set(undefined);
        finish('unknown');
      }
      fail(errorText(e));
    } finally {
      lock(false);
    }
  }
  return (
    <Stack spacing={1}>
      <Typography fontWeight={700}>Единый налоговый платёж через Точку</Typography>
      {status === 'bank' && (
        <Alert severity={task.bank_phase === 'Paid' ? 'success' : 'info'}>
          {task.bank_label || 'Статус банка ещё не получен'} · повторная передача заблокирована.
          {task.bank_checked && (
            <Typography variant="caption" display="block">
              Последняя проверка ·{' '}
              {new Date(task.bank_checked * 1000).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' })}{' '}
              (Иркутск)
            </Typography>
          )}
          {!['Paid', 'Canceled', 'Rejected'].includes(task.bank_phase || '') &&
            !task.bank_error &&
            ' Проверяем каждые 15 минут. Обновите страницу для получения результата.'}
        </Alert>
      )}
      {task.bank_error && (
        <Alert severity="warning">
          {task.bank_error === 'denied'
            ? 'Проверьте права CreatePaymentForSign и CreatePaymentOrder.'
            : task.bank_error === 'missing'
              ? 'Банк не вернул идентификатор.'
              : 'Не удалось обновить статус.'}{' '}
          Сверьте операцию в Точке. Повторять платёж нельзя.
        </Alert>
      )}
      {status === 'bank' &&
        !task.bank_error &&
        (!task.bank_phase || task.bank_phase === 'WaitingForCreate') && (
          <Alert severity="info">
            Поручение передано. Откройте «На подпись» в Точке и проверьте реквизиты и отсутствие комиссии.
            После подписания проверьте исполнение и поступление на ЕНС.
          </Alert>
        )}
      {status === 'unknown' && (
        <Alert severity="warning">
          Статус передачи неизвестен. Не повторяйте платёж. Сверьте «На подпись» и операции в банке, затем
          обновите задачу.
        </Alert>
      )}
      {status === 'denied' && (
        <Alert severity="warning">
          Банк отказал в доступе. Проверьте право CreatePaymentForSign в Точке.
        </Alert>
      )}
      {error && <Alert severity="error">{error}</Alert>}
      {result ? (
        <Button type="button" onClick={() => saved()}>
          Закрыть и обновить
        </Button>
      ) : (
        !blocked && (
          <>
            <Typography variant="caption">
              Укажите сумму пополнения после сверки ЕНС. Предпросмотр не создаёт платёжку. Подпись только в
              банке.
            </Typography>
            <Button
              type="button"
              variant="outlined"
              disabled={busy || !(Number(amount) > 0)}
              onClick={() => submit(false)}
            >
              Проверить поручение ЕНП
            </Button>
          </>
        )
      )}
      {preview && (
        <Dialog open onClose={() => !busy && set(undefined)}>
          <DialogTitle>Передать ЕНП на подпись?</DialogTitle>
          <DialogContent>
            <Stack spacing={1} sx={{ overflowWrap: 'anywhere' }}>
              <Typography>
                {profile.name} · ИНН {profile.inn} · {task.title}
              </Typography>
              <Typography variant="h5">{money(Number(preview.order.paymentAmount))}</Typography>
              <Typography>
                Счёт {preview.order.accountCode} · БИК {preview.order.bankCode} · {preview.order.paymentDate}{' '}
                (Москва)
              </Typography>
              <Typography>
                {preview.order.counterpartyName} · ИНН {preview.order.counterpartyINN} · КПП{' '}
                {preview.order.counterpartyKPP}
              </Typography>
              <Typography>
                Счёт {preview.order.counterpartyAccountNumber} · БИК {preview.order.counterpartyBankBic} · ЕКС{' '}
                {preview.order.counterpartyBankCorrAccount}
              </Typography>
              <Typography>
                КБК {preview.order.taxInfoKBK} · Статус 01 · КПП плательщика, ОКТМО, УИН и поля 106–109 — 0
              </Typography>
              <Alert severity="warning">
                ЕНП пополняет общий налоговый счёт. Проверьте автоматические списания, другие поручения,
                сальдо и действующие реквизиты ФНС. Подтверждение действует 5 минут.
              </Alert>
              <FormControlLabel
                control={<Checkbox checked={checked} disabled={busy} onChange={(_, v) => check(v)} />}
                label="Сумма и реквизиты верны, повтора нет, тариф без комиссии. Подтверждаю передачу этого поручения в Точку."
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button disabled={busy} onClick={() => set(undefined)}>
              Отмена
            </Button>
            <Button
              type="button"
              disabled={busy || !checked}
              variant="contained"
              onClick={() => submit(true)}
            >
              Передать на подпись
            </Button>
          </DialogActions>
        </Dialog>
      )}
    </Stack>
  );
}
