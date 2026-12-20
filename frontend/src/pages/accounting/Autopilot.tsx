import React, { useState } from 'react';
import { Alert, Box, Button, Checkbox, FormControlLabel, Paper, Stack, Typography } from '@mui/material';
import { Dashboard, Task, Profile, isDone, offset, dateLabel, money, errorText, regimes } from './model';
import { api } from '../../services/api/client';

export function Autopilot({
  data,
  selected,
  open,
  books,
  refresh,
}: {
  data: Dashboard;
  selected?: Profile;
  open: (task: Task) => void;
  books: (p: Profile) => void;
  refresh: () => Promise<void>;
}) {
  const [accept, setAccept] = useState<number | null>(null);
  const [busy, lock] = useState(false);
  const [error, fail] = useState('');
  const today = data.today;
  async function change(p: Profile, confirmed: boolean) {
    lock(true);
    fail('');
    try {
      await api.post('/accounting/profiles/' + p.id + '/ausn-transition', {
        revision: p.revision,
        start: '2027-01-01',
        confirmed,
      });
      setAccept(null);
      await refresh();
    } catch (e) {
      fail(errorText(e));
    } finally {
      lock(false);
    }
  }
  return (
    <Paper variant="outlined" sx={{ p: 2, borderRadius: 3 }}>
      <Typography variant="h6">Бухгалтерия на автопилоте</Typography>
      <Typography variant="body2" color="text.secondary">
        Контроль сроков и выписок · ближайшие 14 дней и просрочки. Подписание и оплата остаются у вас.
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      <Box
        sx={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,290px),1fr))',
          gap: 2,
          mt: 2,
        }}
      >
        {(selected ? [selected] : data.profiles).map((p) => {
          const pilot = data.pilot?.[p.id!];
          const tasks = data.tasks.filter((t) => t.profile_id === p.id && !isDone(t));
          const soon = tasks
            .filter((t) => t.due <= offset(today, 14) || t.state === 'rejected')
            .sort(
              (a, b) =>
                Number(b.state === 'rejected') - Number(a.state === 'rejected') || a.due.localeCompare(b.due),
            );
          const pay = tasks.filter(
            (t) =>
              t.kind === 'payment' &&
              t.due <= offset(today, 30) &&
              t.state !== 'sent' &&
              !['bank', 'unknown'].includes(t.enp || ''),
          );
          const next = data.profiles.find((n) => n.inn === p.inn && n.year === p.year + 1);
          const pending = p.feed?.pending;
          const due = pay.filter((t) => t.amount == null);
          return (
            <Stack
              key={p.id}
              spacing={1}
              sx={{
                p: 1.75,
                borderRadius: 2,
                bgcolor: 'action.hover',
                minWidth: 0,
                overflowWrap: 'anywhere',
              }}
            >
              <Typography fontWeight={700}>
                {p.name} · {p.year}
              </Typography>
              <Typography variant="body2">
                {regimes[p.regime]} · просрочено{' '}
                {soon.filter((t) => t.due < today && t.state !== 'sent').length} · на контроле {soon.length}
              </Typography>
              {tasks
                .filter((t) => ['bank', 'unknown'].includes(t.enp || ''))
                .map((t) => (
                  <Button
                    key={t.id}
                    onClick={() => open(t)}
                    color={t.bank_phase === 'Paid' ? 'success' : 'warning'}
                  >
                    {t.title} · {t.bank_error ? 'Сверить с Точкой' : t.bank_label || 'Ожидает сверки'} ·
                    повтор закрыт
                  </Button>
                ))}
              {pay.length > 0 && (
                <Typography variant="body2">
                  Платежи по {dateLabel(offset(today, 30))} ·{' '}
                  {pay.length === due.length
                    ? 'уточнить суммы'
                    : 'известно ' + money(pay.reduce((a, t) => a + Number(t.amount || 0), 0))}
                  {due.length > 0 ? ' · без суммы ' + due.length : ''}
                </Typography>
              )}
              {pilot?.periods &&
                pay
                  .filter((t) => t.amount == null && /^(accident-|ausn-pay-)/.test(t.code || ''))
                  .map((t) => {
                    const period = Number(t.code?.split('-').pop());
                    const amount = t.code?.startsWith('accident-')
                      ? pilot.injury! / 12
                      : pilot.periods?.find((row) => row[0] === period)?.[3];
                    return (
                      <Button key={t.id} onClick={() => open(t)}>
                        {t.title} · {dateLabel(t.due)} ·{' '}
                        {amount === undefined ? 'уточнить' : 'оценка ' + money(amount)}
                      </Button>
                    );
                  })}
              {soon.slice(0, 2).map((t) => (
                <Button
                  key={t.id}
                  size="small"
                  sx={{ justifyContent: 'start', textAlign: 'left' }}
                  onClick={() => open(t)}
                >
                  {dateLabel(t.due)} · {t.state === 'sent' ? 'Проверить приём · ' : ''}
                  {t.title} {t.bank_label && ' · ' + t.bank_label}
                </Button>
              ))}
              {soon.length > 2 && (
                <details>
                  <summary>Остальные задачи · {soon.length - 2}</summary>
                  <Stack>
                    {soon.slice(2).map((t) => (
                      <Button key={t.id} onClick={() => open(t)}>
                        {dateLabel(t.due)} · {t.title}
                      </Button>
                    ))}
                  </Stack>
                </details>
              )}
              <Button variant="outlined" onClick={() => books(p)}>
                Отчёты и сверка · {p.feed?.ready ? pending + ' операций' : 'проверить счета'}
              </Button>
              {pilot?.periods && (
                <>
                  <Typography variant="body2">
                    Единый тариф взносов 0% · травматизм {money(pilot.injury!)} за полный год, ежемесячно
                    1/12. Сверьте округление с СФР.
                  </Typography>
                  <details>
                    <summary>АУСН 8% по регистру · оценка</summary>
                    {pilot.periods
                      .filter((r) => p.year + '-' + String(r[0]).padStart(2, '0') <= today.slice(0, 7))
                      .map((r) => (
                        <Typography key={r[0]} variant="body2">
                          {r[0]}.{p.year} · база {money(r[2])} · налог {money(r[3])}
                        </Typography>
                      ))}
                    <Typography variant="caption">
                      Окончательный расчёт в ФНС. Нули при неполном учёте не подтверждают отсутствие налога.
                    </Typography>
                  </details>
                </>
              )}
              {next && p.plan === 'ausn' && (
                <Alert severity={next.regime === 'ausn' ? 'info' : 'warning'}>
                  Профиль {next.year} · {regimes[next.regime]}. Обязанности {p.year} года сохранены.
                </Alert>
              )}
              {p.entity === 'ooo' && p.year === 2026 && p.plan === 'ausn' && !next && (
                <>
                  <Typography fontWeight={600}>Переход на АУСН 8%</Typography>
                  {pilot?.approved ? (
                    <>
                      <Alert severity="success">
                        С 01.01.2027 откроется отдельный год. Обязанности УСН за 2026 год сохранятся.
                      </Alert>
                      <Button disabled={busy} onClick={() => change(p, false)}>
                        Отменить автопереход в LMS
                      </Button>
                    </>
                  ) : (
                    <>
                      <Typography variant="body2">
                        {p.plan_date ? 'План · ' + dateLabel(p.plan_date) : 'Дата ещё не задана'}.{' '}
                        {p.plan_sent ? 'Проверьте ответ ФНС.' : 'Подайте уведомление через ФНС или банк.'} До
                        подтверждения действует УСН.
                      </Typography>
                      <Button href="https://ausn.nalog.gov.ru/" target="_blank" rel="noopener noreferrer">
                        Проверить условия ФНС
                      </Button>
                      {!p.plan_date && (
                        <Button disabled={busy} onClick={() => change(p, false)}>
                          Запланировать на 01.01.2027
                        </Button>
                      )}
                      {p.plan_date === '2027-01-01' && (
                        <>
                          <FormControlLabel
                            control={
                              <Checkbox
                                checked={accept === p.id}
                                onChange={(_, v) => setAccept(v ? p.id! : null)}
                              />
                            }
                            label="ФНС подтвердила АУСН «Доходы» 8% с 01.01.2027"
                          />
                          <Button
                            variant="contained"
                            disabled={accept !== p.id || busy}
                            onClick={() => change(p, true)}
                          >
                            Включить автопереход в LMS
                          </Button>
                        </>
                      )}
                    </>
                  )}
                </>
              )}
            </Stack>
          );
        })}
      </Box>
    </Paper>
  );
}
