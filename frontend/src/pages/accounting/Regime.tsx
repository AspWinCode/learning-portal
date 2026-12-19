import React, { useState, useEffect } from 'react';
import {
  Alert,
  Box,
  Button,
  Checkbox,
  FormControlLabel,
  MenuItem,
  Stack,
  TextField,
  Typography,
  TableContainer,
  Table,
  TableRow,
  TableBody,
  TableHead,
  TableCell,
} from '@mui/material';
import { api } from '../../services/api/client';
import { Profile, errorText, money, regimes } from './model';
import { Book, months } from './bookTypes';
type Info = {
  comparison: Record<string, number>;
  results: Record<string, number>;
  warnings: string[];
  periods: number[][];
  invoice: number[];
  vat: number[];
};
const grid = {
  display: 'grid',
  gridTemplateColumns: { xs: '1fr', sm: 'repeat(2,minmax(0,1fr))', lg: 'repeat(3,minmax(0,1fr))' },
  gap: 2,
};
function rows(head: string[], values: number[][], monthly = false) {
  return (
    <TableContainer>
      <Table size="small">
        <TableHead>
          <TableRow>
            {head.map((t) => (
              <TableCell key={t}>{t}</TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {values.map((row, i) => (
            <TableRow key={i}>
              {row.map((v, k) => (
                <TableCell sx={{ whiteSpace: 'nowrap' }} key={k}>
                  {k === 0 ? (monthly ? months[v - 1] : v) : money(Number(v))}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}
export function Regime({ p, book }: { p: Profile; book: Book }) {
  const ip = p.entity === 'ip',
    ausn = p.regime === 'ausn',
    osno = p.regime === 'osno',
    usn = p.regime === 'usn';
  const [form, set] = useState<Record<string, string | number | boolean>>({
    quarter: 1,
    rate: 22,
    included: true,
    amount: 0,
    loss: 0,
    contributions: 0,
    used_usn: 0,
    used_psn: 0,
  });
  const [info, show] = useState<Info>(),
    [err, error] = useState('');
  useEffect(() => {
    let active = true;
    show(undefined);
    error('');
    const t = setTimeout(
      () =>
        api
          .post('/accounting/profiles/' + p.id + '/regimes', {
            ...form,
            forecast: form.forecast === '' ? null : form.forecast,
            psn: form.psn || null,
            price: form.price || null,
            potential: form.potential || null,
            rate: Number(form.rate),
            version: book.version,
          })
          .then((r) => {
            if (active) show(r.data);
          })
          .catch((e) => {
            if (active) error(errorText(e));
          }),
      300,
    );
    return () => {
      active = false;
      clearTimeout(t);
    };
  }, [form, p.id, book.version]);
  function field(k: string, label: string, values?: number[]) {
    return (
      <TextField
        size="small"
        type={values ? 'text' : 'number'}
        label={label}
        select={!!values}
        value={form[k] ?? ''}
        onChange={(e) => set({ ...form, [k]: e.target.value })}
        inputProps={{ min: 0 }}
      >
        {values?.map((v) => (
          <MenuItem key={v} value={v}>
            {v}
          </MenuItem>
        ))}
      </TextField>
    );
  }
  function flag(k: string, label: string) {
    return (
      <FormControlLabel
        label={label}
        control={<Checkbox checked={!!form[k]} onChange={(_, v) => set({ ...form, [k]: v })} />}
      />
    );
  }
  return (
    <Stack spacing={2}>
      <Typography variant="h6">
        {regimes[p.regime]} · {p.year} · {p.region}
      </Typography>
      {p.plan && (
        <Alert severity="warning">
          Планируется {regimes[p.plan]} · {p.plan_date || 'дату уточнить'}.{' '}
          {p.plan_sent ? 'Проверьте подтверждение ФНС.' : 'Проверьте срок и отправку уведомления.'} Доходы
          считаются по действующему режиму.
        </Alert>
      )}
      <Alert severity={book.issues.length || (!p.accounts.length && !book.feed) ? 'warning' : 'info'}>
        Расчёт по налоговым отметкам проводок за весь год.{' '}
        {!p.accounts.length && !book.feed && 'Нет привязанных счетов. '}
        Расхождений по журналу {book.issues.length}. Проверьте полноту данных. Сценарий ниже не меняет
        проводки и не переносится в декларацию.
      </Alert>
      {osno && (
        <>
          <Typography fontWeight={700}>
            {ip ? 'НДФЛ ИП · резидент, основная база' : 'Налог на прибыль · общий тариф'} · нарастающим итогом
          </Typography>
          {ip ? (
            <>
              {flag('pro20', 'Норматив 20% при невозможности подтвердить расходы')}
              <Typography variant="body2">
                Доходы без НДС и документированные расходы отмечайте в налоговом регистре. Норматив заменяет
                фактические расходы. Проверьте другие доходы, вычеты и удержания отдельно. Разница — изменение
                начисления, без зачёта фактических платежей.
              </Typography>
            </>
          ) : (
            field('loss', 'Доступные убытки прошлых лет, ₽')
          )}
          {info && rows(['Квартал', 'Доход', 'Вычет / затраты', 'База', 'Налог', 'Разница'], info.periods)}
        </>
      )}
      {ausn && (
        <>
          <Typography fontWeight={700}>АУСН 8% · помесячная сверка</Typography>
          <Alert severity="info">
            Сумму определяет ФНС. Проверьте лимиты по численности и доходам, разметку банка и данные ККТ.
            Расходы не вычитаются. Годовая декларация УСН не создаётся.
          </Alert>
          {info && rows(['Месяц', 'Доход с возвратами', 'База', 'Оценка налога'], info.periods, true)}
        </>
      )}
      {usn && (
        <>
          <Typography fontWeight={700}>Уменьшение налога за год · стандартные 6%</Typography>
          <Typography variant="body2">
            Введите всю допустимую сумму взносов за год, включая уже использованное. При выплатах физлицам
            применяется предельное уменьшение 50%. Проверьте льготы региона, вычеты и обязательства прошлых
            периодов.
          </Typography>
          {ip && p.patents.length > 0 && (
            <Alert severity="info">
              Для ИП без работников личные взносы распределяются пропорционально выручке. При работниках
              распределите их взносы отдельно по фактической занятости. Для снижения ПСН нужно уведомление в
              ФНС. Не учитывайте эти суммы второй раз в УСН.
            </Alert>
          )}
          <Box sx={grid}>
            {field('contributions', ip ? 'Доступные взносы ИП, ₽' : 'Допустимые взносы, ₽')}
            {field('used_usn', 'Уже зачтено на УСН, ₽')}
            {ip && !!p.patents.length && (
              <>
                {field('used_psn', 'Уже зачтено на ПСН, ₽')}
                {field('potential', 'Потенциальный доход за сроки патентов')}
              </>
            )}
          </Box>
          <Typography variant="body2">
            Контрольный порог {p.year === 2026 ? 20 : 15} млн ₽. Отдельно сверьте выручку прошлого года,
            правила НДС и допустимость патента.
          </Typography>
        </>
      )}
      {p.year === 2026 && p.plan && p.contracts === 'no' && p.employees === 'no' && (
        <>
          <Typography variant="h6">Сравнение на 2027 год · {ip ? 'УСН и патент' : 'УСН или АУСН'}</Typography>
          <Typography variant="body2">
            Оценка на полный год без НДС, сотрудников, ГПХ и региональных льгот. Укажите общую выручку,
            включая патентную. Проверьте право на режим и лимиты за оба года. Положительная разница показывает
            возможную экономию, отрицательная — дополнительные затраты.
          </Typography>
          <Box sx={grid}>
            {field('forecast', 'Прогноз выручки за год, ₽')}
            {ip && (
              <>
                {field('psn', 'Из неё под патентом, ₽')}
                {field('price', 'Цена патента до уменьшения, ₽')}
                {field('potential', 'Потенциальный доход за срок, ₽')}
              </>
            )}
          </Box>
          <Alert severity="info">
            {ip
              ? 'Для расчёта с патентом нужны все четыре суммы. Личные взносы распределены по долям выручки. Предполагается полное право учесть взносы текущего года без повторного использования.'
              : 'Сравнение для директора без зарплаты за 12 полных месяцев. На УСН взносы по общему тарифу и уменьшение налога до 50% при уплате взносов в течение года. На АУСН учтён фиксированный травматизм. Оценка до помесячных округлений.'}
          </Alert>
          <Box sx={grid}>
            {Object.entries(info?.comparison || {}).map(([k, v]) => (
              <Box key={k} sx={{ p: 1.75, borderRadius: 2, bgcolor: 'action.hover' }}>
                <Typography variant="body2">{k}</Typography>
                <Typography variant="h6">{money(Number(v))}</Typography>
              </Box>
            ))}
          </Box>
        </>
      )}
      {err && <Alert severity="error">{err}</Alert>}
      {info?.warnings.map((v) => (
        <Alert severity="warning" key={v}>
          {v}
        </Alert>
      ))}
      {info && (
        <Box sx={grid}>
          {Object.entries(info.results).map(([k, v]) => (
            <Box key={k} sx={{ p: 1.75, borderRadius: 2, bgcolor: 'action.hover' }}>
              <Typography variant="body2" color="text.secondary">
                {k}
              </Typography>
              <Typography variant="h6">{money(Number(v))}</Typography>
            </Box>
          ))}
        </Box>
      )}
      {p.entity === 'ooo' && !ausn && (
        <Alert severity="warning">
          Даже без выручки проверьте взносы директора и РСВ. В разделе зарплаты есть минимальная база за
          полный месяц полномочий.
        </Alert>
      )}
      {p.entity === 'ano' && (
        <Alert severity="info">
          Сверьте условия целевых поступлений, договоры и отдельную аналитику счёта 86. Вкладка «УСН и XML»
          формирует раздел 3. Для Минюста используйте вкладку «Регистры Excel» и портал НКО. Платное обучение
          проверяйте отдельно от целевых поступлений.
        </Alert>
      )}
      {(!ausn || p.vat === 'yes') && (
        <>
          <Typography variant="h6">НДС · проверка документа и квартала</Typography>
          <Typography variant="body2">
            Применяйте только при наличии обязанности. Расчёт суммы документа не создаёт проводку. 5% и 7%
            предназначены для специальных условий УСН.
          </Typography>
          <Box sx={grid}>
            {field('amount', 'Сумма документа, ₽')}
            {field('rate', 'Ставка, %', usn || p.regime === 'net' ? [0, 5, 7, 10, 22] : [0, 10, 22])}
            {flag('included', 'НДС включён в сумму')}
          </Box>
          {info && (
            <Typography>
              Без НДС {money(+info.invoice[0])} · НДС {money(+info.invoice[1])} · всего{' '}
              {money(+info.invoice[2])}
            </Typography>
          )}
          {field('quarter', 'Квартал', [1, 2, 3, 4])}
          <Typography variant="body2">
            Из проводок Дт 90.03 или 91.02 Кт 68.02 и Дт 68.02 Кт 19. Сверьте счета-фактуры, авансы,
            восстановления и вычеты. Отрицательный итог требует проверки. Доли для обычного порядка уплаты.
          </Typography>
          {info &&
            rows(
              ['Квартал', 'Начислено', 'Вычеты', 'Итог', '1-я доля', '2-я доля', '3-я доля'],
              [[info.vat[0], info.vat[1] / 100, info.vat[2] / 100, ...info.vat.slice(3, 7)]],
            )}
        </>
      )}
      <Stack direction="row" flexWrap="wrap">
        <Button href="https://www.nalog.gov.ru/rn38/taxation/taxes/usn/" target="_blank" rel="noopener">
          Ставки Иркутской области
        </Button>
        {ip && (
          <Button href="https://patent.nalog.ru/" target="_blank" rel="noopener">
            Стоимость патента ФНС
          </Button>
        )}
        {p.entity === 'ooo' && (
          <Button href="https://ausn.nalog.gov.ru/" target="_blank" rel="noopener">
            Условия АУСН
          </Button>
        )}
      </Stack>
    </Stack>
  );
}
