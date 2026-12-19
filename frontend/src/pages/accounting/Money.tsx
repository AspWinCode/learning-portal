import React, { useEffect, useState } from 'react';
import { Alert, Box, Button, LinearProgress, Paper, Stack, TextField, Typography } from '@mui/material';
import { api } from '../../services/api/client';
import { BankFeed } from './BankFeed';
import { Account, money, Profile, Turnover } from './model';

function Estimate() {
  const [values, set] = useState(['', '', '', '']);
  const [base, rate, reduction, advance] = values.map(Number);
  const gross = (base * rate) / 100;
  const valid =
    values.every((x) => x !== '' && Number.isFinite(+x) && +x >= 0) &&
    rate <= 100 &&
    rate > 0 &&
    reduction <= gross;
  return (
    <Stack spacing={2}>
      <Typography variant="h6">Предварительная оценка УСН · доходы</Typography>
      <Typography variant="body2">
        Возьмите показатели из проверенного регистра за один период. Укажите допустимое уменьшение с учётом
        лимитов и совмещения. Заполните все поля, включая фактические нули.
      </Typography>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 2 }}>
        {[
          'Подтверждённая база, ₽',
          'Ставка, %',
          'Допустимое уменьшение, ₽',
          'Ранее начисленные авансы, ₽',
        ].map((l, i) => (
          <TextField
            key={l}
            type="number"
            label={l}
            value={values[i]}
            inputProps={{ min: 0, step: '0.01' }}
            onChange={(e) => set(values.map((v, j) => (j === i ? e.target.value : v)))}
          />
        ))}
      </Box>
      {valid ? (
        <Alert severity="info">
          Начислено до уменьшений — {money(gross)}. Разница после уменьшений и авансов —{' '}
          {money(gross - reduction - advance)}. Это оценка до сверки ЕНС. Введённые данные не сохраняются.
        </Alert>
      ) : (
        <Typography color="text.secondary">
          Оценка недоступна до проверки всех полей. Уменьшение не может превышать начисление.
        </Typography>
      )}
    </Stack>
  );
}
export function Money({ p, accounts, edit }: { p: Profile; accounts: Account[]; edit: () => void }) {
  const [rows, setRows] = useState<Turnover[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let live = true;
    if (!p.accounts.length) return;
    setRows(null);
    setFailed(false);
    api
      .get('/accounting/profiles/' + p.id + '/turnover')
      .then((r) => {
        if (live) setRows(r.data);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [p, reload]);
  return (
    <Paper variant="outlined" sx={{ p: 2.5, mb: 2 }}>
      <Stack spacing={2}>
        <Typography variant="h6">Сверка счетов за {p.year} год</Typography>
        {p.feed && <BankFeed feed={p.feed} />}
        {!p.accounts.length ? (
          p.feed ? (
            <Alert severity="info">
              Откройте «Учёт → Сверка», чтобы проверить назначения и провести операции.
            </Alert>
          ) : (
            <Alert severity="info" action={<Button onClick={edit}>Настроить</Button>}>
              Выберите счета для сверки.
            </Alert>
          )
        ) : failed ? (
          <Alert severity="error" action={<Button onClick={() => setReload(reload + 1)}>Повторить</Button>}>
            Не удалось получить обороты. Итоги недоступны.
          </Alert>
        ) : !rows ? (
          <LinearProgress />
        ) : (
          <>
            <Typography variant="body2" color="text.secondary">
              Все датированные операции на закреплённых счетах за календарный год по Иркутску, без внутренних
              переводов. Включены неразобранные поступления и возможные дубли, в том числе скрытые из журнала.
              Это обороты для сверки с выпиской, не налоговая база.
            </Typography>
            {p.accounts.map((id) => (
              <Box key={id} sx={{ p: 2, bgcolor: 'action.hover', borderRadius: 2 }}>
                <Typography fontWeight={650}>
                  {accounts.find((a) => a.id === id)?.name || 'Счёт №' + id}
                </Typography>
                {['income', 'expense'].map((d) => {
                  const r = rows.find((v) => v.account_id === id && v.direction === d);
                  return (
                    <Typography key={d} variant="body2">
                      {d === 'income' ? 'Поступления' : 'Расходы'} ·{' '}
                      {r ? money(r.amount) + ' (' + r.count + ' оп.)' : 'нет записей'}
                    </Typography>
                  );
                })}
              </Box>
            ))}
            {p.regime === 'usn' && rows.length > 0 && <Estimate />}
          </>
        )}
      </Stack>
    </Paper>
  );
}
