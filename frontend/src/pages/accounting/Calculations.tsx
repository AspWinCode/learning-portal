import React, { useState } from 'react';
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
import { Profile, errorText, money, download } from './model';
import { Book, Calculation, months } from './bookTypes';

const grid = {
  display: 'grid',
  gridTemplateColumns: { xs: '1fr', sm: 'repeat(2,minmax(0,1fr))', lg: 'repeat(3,minmax(0,1fr))' },
  gap: 2,
};
type Dict = Record<string, string | number | boolean>;
type Props = { p: Profile; book: Book };
function fields(data: Dict, set: (d: Dict) => void, busy: boolean) {
  return (key: string, title: string, type = 'number', options?: string[]) => {
    const change = (v: string | boolean) => set({ ...data, [key]: v });
    return type === 'checkbox' ? (
      <FormControlLabel
        key={key}
        control={<Checkbox disabled={busy} checked={!!data[key]} onChange={(_, v) => change(v)} />}
        label={title}
      />
    ) : (
      <TextField
        key={key}
        disabled={busy}
        size="small"
        label={title}
        value={data[key] ?? ''}
        type={type}
        select={!!options}
        onChange={(e) => change(e.target.value)}
        inputProps={type === 'number' ? { min: 0, step: 'any' } : {}}
      >
        {options?.map((t, i) => (
          <MenuItem key={t} value={key === 'month' ? i + 1 : t}>
            {t}
          </MenuItem>
        ))}
      </TextField>
    );
  };
}
function Results({ values }: { values: Record<string, string> }) {
  return (
    <Box sx={grid}>
      {Object.entries(values).map(([k, v]) => (
        <Box key={k}>
          <Typography variant="caption" color="text.secondary">
            {k}
          </Typography>
          <Typography fontWeight={700}>{money(Number(v))}</Typography>
        </Box>
      ))}
    </Box>
  );
}
type Preview = {
  results: Record<string, string>;
  lines: { debit: string; credit: string; amount: string }[];
};
export function Monthly({ p, book, pay, reload }: Props & { pay: boolean; reload: () => void }) {
  const kind = pay ? 'pay' : 'asset';
  const [d, set] = useState<Dict>({
    kind,
    month: Math.min(book.closed + 1, 12),
    expense: '26',
    ...(pay
      ? {
          tariff: 'general',
          injury: p.regime === 'ausn' ? 0 : '',
          leave_days: 0,
          full: 12,
          sick_days: 0,
          share: 1,
          bonus: 0,
          regional: 0,
          advance: 0,
          deduction: 0,
          opening: 0,
          north: 0,
          contributions: 0,
        }
      : { residual: 0 }),
  });
  const [busy, lock] = useState(false),
    [err, error] = useState(''),
    [preview, show] = useState<Preview>();
  const [key, newKey] = useState(() => crypto.randomUUID());
  const change = (v: Dict) => {
    set(v);
    show(undefined);
    error('');
    newKey(crypto.randomUUID());
  };
  const f = fields(d, change, busy);
  const records = book.calculations.filter((r) => r.inputs.kind === kind);
  const prior = records.find(
    (r) =>
      r.ref ===
      kind +
        ':' +
        String(d.code || '')
          .trim()
          .toLowerCase(),
  );
  function next(r: Calculation) {
    const values: Dict = { ...r.inputs, month: Math.min(12, r.month + 1) };
    if (pay)
      Object.assign(values, {
        opening: 0,
        north: 0,
        contributions: 0,
        days: '',
        worked: '',
        leave_days: 0,
        leave_pay: 0,
        partial: '',
        full: 12,
        minimum: false,
        sick_days: 0,
        sick_start: undefined,
        earn1: undefined,
        earn2: undefined,
        seniority: undefined,
        factor: undefined,
        eligible: false,
        advance: 0,
        bonus: 0,
        deduction: 0,
        regional: 0,
      });
    else values.months = Math.max(0, Number(values.months) - 1);
    change(values);
  }
  async function run(confirm: boolean) {
    lock(true);
    error('');
    try {
      const payload: Record<string, unknown> = { ...d, key, version: book.version, confirm };
      if (!Number(d.sick_days))
        for (const k of ['sick_start', 'earn1', 'earn2', 'factor', 'seniority', 'share']) delete payload[k];
      if (!Number(d.leave_days))
        for (const k of ['leave_pay', 'full', 'partial', 'minimum']) delete payload[k];
      const res = await api.post('/accounting/profiles/' + p.id + '/calculate', payload);
      if (confirm) reload();
      else show(res.data);
    } catch (e) {
      error(errorText(e));
    } finally {
      lock(false);
    }
  }
  if (pay && p.year < 2026)
    return <Alert severity="warning">Тарифы зарплаты поддержаны для 2026–2027 годов.</Alert>;
  return (
    <Stack spacing={2}>
      <Typography variant="h6">{pay ? 'Расчёт зарплаты за месяц' : 'Линейная амортизация ОС'}</Typography>
      <Alert severity="info">
        {pay
          ? 'Для резидента РФ с выплатой всей зарплаты в месяце начисления. Введите фактические надбавки в рублях. Аванс укажите на руки. Исключите дни отсутствия из отработанных. Начисляйте только выплаты, ещё не проведённые вручную.'
          : 'Укажите инвентарный номер и проект точно как в проводках 01 и 02. Расчёт берёт балансовую стоимость на конец месяца и вычитает ликвидационную стоимость. Укажите оставшийся срок, включая этот месяц.'}
      </Alert>
      {records.length > 0 && (
        <TextField
          size="small"
          select
          disabled={busy}
          label="Взять за основу прошлое начисление"
          value=""
          onChange={(e) => next(records.find((r) => r.id === Number(e.target.value))!)}
        >
          {records
            .filter((r, i) => records.findIndex((x) => x.ref === r.ref) === i && r.month < 12)
            .map((r) => (
              <MenuItem key={r.id} value={r.id}>
                {r.inputs.code} · {r.inputs.name || r.inputs.project} · {months[r.month - 1]}
              </MenuItem>
            ))}
        </TextField>
      )}
      <Box sx={grid}>
        {f('month', 'Месяц', 'text', months)}
        {f('code', pay ? 'Табельный номер' : 'Инвентарный номер', 'text')}
        {pay && f('name', 'ФИО сотрудника', 'text')}
        {f('expense', 'Счёт затрат', 'text', ['20', '23', '25', '26', '44'])}
        {f('project', 'Программа / проект', 'text')}
        {pay ? (
          <>
            {f('salary', 'Оклад, ₽')}
            {f('days', 'Рабочих дней по графику')}
            {f('worked', 'Отработано дней')}
            {f('bonus', 'Премии, ₽')}
            {f('regional', 'Районные и северные выплаты, ₽')}
            {f('deduction', 'Применимый вычет, ₽')}
            {f('advance', 'Выдано на руки, ₽')}
            {p.regime !== 'ausn' ? (
              f('injury', 'Травматизм, %')
            ) : (
              <Alert severity="info">
                АУСН · единые взносы 0 ₽. Фиксированный травматизм проверяется отдельно по ООО.
              </Alert>
            )}
            {p.regime !== 'ausn' && (
              <TextField
                select
                size="small"
                disabled={busy}
                label="Тариф взносов"
                value={d.tariff}
                onChange={(e) => change({ ...d, tariff: e.target.value, eligible: false })}
              >
                <MenuItem value="general">Общий</MenuItem>
                {p.entity === 'ano' ? (
                  <MenuItem value="nko">Социально ориентированная НКО на УСН</MenuItem>
                ) : (
                  <MenuItem value="sme">Приоритетное МСП · 15% сверх 1,5 МРОТ</MenuItem>
                )}
              </TextField>
            )}
            {d.tariff !== 'general' &&
              f(
                'eligible',
                'Подтверждаю право на льготу, вид деятельности и долю дохода за период',
                'checkbox',
              )}
            {p.entity === 'ooo' &&
              f('director', 'Директор ООО полный месяц · база взносов от МРОТ', 'checkbox')}
          </>
        ) : (
          <>
            {f('months', 'Осталось месяцев')}
            {f('residual', 'Ликвидационная стоимость, ₽')}
          </>
        )}
      </Box>
      {pay && (
        <>
          <Typography fontWeight={700}>Отпуск и болезнь · включаются в расчёт месяца</Typography>
          <Box sx={grid}>
            {f('leave_days', 'Дней отпуска без праздников')}
            {f('sick_days', 'Дней болезни по листку')}
          </Box>
          {Number(d.leave_days) > 0 && (
            <>
              <Alert severity="info">
                Обычный отпуск в календарных днях. Возьмите выплаты за предшествующие 12 месяцев без
                исключаемых периодов. Для неполных месяцев внесите учтённые календарные дни и длину месяца.
              </Alert>
              <Box sx={grid}>
                {f('leave_pay', 'Учитываемые выплаты, ₽')}
                {f('full', 'Полных месяцев')}
                {f('partial', 'Неполные месяцы · 15/31, 20/30', 'text')}
                {f('minimum', 'Применить гарантию МРОТ при полной норме', 'checkbox')}
              </Box>
            </>
          )}
          {Number(d.sick_days) > 0 && (
            <>
              <Alert severity="info">
                Первичный листок при болезни самого сотрудника, без замены лет и исключаемых дней. Первые три
                дня оплачивает работодатель, далее показана оценка СФР. Укажите полный период один раз.
              </Alert>
              <Box sx={grid}>
                <TextField
                  type="date"
                  disabled={busy}
                  label="Начало болезни"
                  size="small"
                  InputLabelProps={{ shrink: true }}
                  value={d.sick_start || ''}
                  onChange={(e) => change({ ...d, sick_start: e.target.value })}
                />
                {f('seniority', 'Страховой стаж, полных месяцев')}
                {f('earn1', 'Заработок за ' + (p.year - 2))}
                {f('earn2', 'Заработок за ' + (p.year - 1))}
                {f('factor', 'Районный коэффициент, например 1.2')}
                {f('share', 'Доля ставки')}
              </Box>
            </>
          )}
        </>
      )}
      {pay &&
        (prior ? (
          <Alert severity="info">
            Базы взяты из расчёта за {months[prior.month - 1]}. Проверьте отсутствие пропусков и ручных
            начислений.
          </Alert>
        ) : (
          <>
            <Typography variant="body2">
              Базы с начала года до этого месяца, ₽. Заполните при первом расчёте сотрудника.
            </Typography>
            <Box sx={grid}>
              {f('opening', 'НДФЛ после вычетов')}
              {f('north', 'Районная база НДФЛ')}
              {f('contributions', 'База страховых взносов')}
            </Box>
          </>
        ))}
      <Button disabled={busy} variant="outlined" onClick={() => run(false)}>
        Рассчитать
      </Button>
      {preview && (
        <>
          <Results values={preview.results} />
          {preview.lines.map((l, i) => (
            <Typography key={i}>
              Дт {l.debit} → Кт {l.credit} · {money(Number(l.amount))}
            </Typography>
          ))}
          <Alert severity="warning">
            Сверьте с ручными записями. Будут созданы только бухгалтерские проводки за месяц. Выплаты и
            признание расходов для УСН учитываются отдельно.
          </Alert>
          <Button
            variant="contained"
            disabled={busy || !preview.lines.length || Number(d.month) <= book.closed}
            onClick={() => run(true)}
          >
            Подтвердить и провести
          </Button>
        </>
      )}
      {err && <Alert severity="error">{err}</Alert>}
      {records.length > 0 && (
        <Typography fontWeight={700}>Проведено за год · исправление через сторно в документах</Typography>
      )}
      {records.map((r) => (
        <Box key={r.id} component="details">
          <summary>
            {months[r.month - 1]} · {r.inputs.code} {r.inputs.name} · № {r.id}
          </summary>
          <Results values={r.results} />
        </Box>
      ))}
    </Stack>
  );
}

const labels = ['I квартал', 'Полугодие', '9 месяцев', 'Год'];
type Figures = { periods: Record<string, number>[]; additional: number | null };
export function Tax({ p, book }: Props) {
  const net = p.regime === 'net',
    ip = p.entity === 'ip';
  const [d, set] = useState<Dict>({
    rate: net ? 15 : 6,
    payroll: !ip || p.employees !== 'no' || p.contracts !== 'no',
    loss: 0,
    fixed: 0,
    extra: 0,
    past: 0,
    a0: 0,
    a1: 0,
    a2: 0,
    a3: 0,
  });
  const [handoff, ready] = useState<{ name: string; draft: boolean }>();
  const [info, update] = useState<Dict>({
    checked: false,
    organization: p.legal_name || '',
    kpp: p.kpp || '',
  });
  const [busy, lock] = useState(false),
    [err, error] = useState(''),
    [figures, show] = useState<Figures>();
  const f = fields(
    d,
    (v) => {
      set(v);
      show(undefined);
      error('');
      update({ ...info, checked: false });
    },
    busy,
  );
  const g = fields(
    info,
    (v) => update({ ...v, checked: v.checked !== info.checked ? v.checked : false }),
    busy,
  );
  const projects = book.funds.filter((r) => r.slice(1).some((x) => Number(x) !== 0));
  const [funds, setFunds] = useState<Dict>({});
  const h = fields(
    funds,
    (v) => {
      setFunds(v);
      update({ ...info, checked: false });
    },
    busy,
  );
  if (!['net', 'usn'].includes(p.regime))
    return (
      <Alert severity="info">
        В профиле выберите УСН за 2025–2027 годы. Для других режимов доступны регистры Excel.
      </Alert>
    );
  async function run(xml: boolean) {
    ready(undefined);
    lock(true);
    error('');
    const { a0, a1, a2, a3, ...rest } = d;
    try {
      const { data } = await api.post('/accounting/profiles/' + p.id + (xml ? '/usn' : '/tax'), {
        ...rest,
        reductions: [a0, a1, a2, a3],
        version: book.version,
        ...(xml
          ? {
              ...info,
              programs: projects.map((r, i) => ({
                project: r[0],
                code: funds['code' + i] || '',
                received: funds['got' + i] || null,
                deadline: funds['end' + i] || null,
                misuse: funds['bad' + i] || 0,
              })),
            }
          : {}),
      });
      if (xml) {
        ready({ name: data.name, draft: data.draft });
        download(
          new Blob([Uint8Array.from(atob(data.content), (c) => c.charCodeAt(0))], {
            type: 'application/xml',
          }),
          data.name,
        );
      } else show(data);
    } catch (e) {
      error(errorText(e));
    } finally {
      lock(false);
    }
  }
  const columns: Record<string, string> = {
    income: 'Доход',
    ...(net ? { expense: 'Расход', base: 'База / убыток' } : {}),
    computed: 'Исчислено',
    ...(net ? { minimum: 'Минимум' } : { deduction: 'Уменьшение' }),
    total: 'Итого с января',
    change: 'К начислению (+) или уменьшению (−)',
  };
  return (
    <Stack spacing={2}>
      <Typography variant="h6">
        УСН · {net ? 'доходы минус расходы' : 'доходы'} · {p.year}
      </Typography>
      <Alert severity="info">
        Источник — строки налогового регистра за год без ПСН. Все суммы в полных рублях. Расчёт показывает
        начисления до зачёта фактических платежей. Проверьте ставку региона.
      </Alert>
      {(book.closed < 12 ||
        book.issues.length > 0 ||
        (!p.accounts.length && !book.feed) ||
        book.feed?.ready === false) && (
        <Alert severity="warning">
          Предварительные данные. Закрыто месяцев {book.closed} из 12. Расхождений за год {book.issues.length}
          . {!p.accounts.length && !book.feed && 'Счета журнала не привязаны.'}
          {book.feed?.ready === false && 'Выписку нужно обновить.'} Перед подачей сверьте полноту года.
        </Alert>
      )}
      <Box sx={grid}>
        {f('rate', 'Ставка за весь год, %')}
        {ip && f('payroll', 'Были выплаты физлицам', 'checkbox')}
        {net && f('loss', 'Применяемый прошлый убыток')}
      </Box>
      {!net && (
        <>
          <Typography variant="body2">
            Взносы и иные разрешённые уменьшения с января, включая взносы ИП. При выплатах физлицам
            применяется предел 50%.
          </Typography>
          <Box sx={grid}>{labels.map((v, i) => f('a' + i, v))}</Box>
        </>
      )}
      {ip && (
        <>
          <Typography variant="body2">
            Расшифровка личных взносов за год, уже включённых {net ? 'в расходы' : 'в уменьшение'}. Повторно
            не вычитаются.
          </Typography>
          <Box sx={grid}>
            {f('fixed', 'Фиксированная часть')}
            {f('extra', '1% за текущий год')}
            {f('past', '1% за предыдущий год')}
          </Box>
        </>
      )}
      <Button variant="outlined" disabled={busy} onClick={() => run(false)}>
        Рассчитать УСН
      </Button>
      {figures && (
        <>
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Период</TableCell>
                  {Object.values(columns).map((t) => (
                    <TableCell align="right" key={t}>
                      {t}
                    </TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {figures.periods.map((v, i) => (
                  <TableRow key={i}>
                    <TableCell>{labels[i]}</TableCell>
                    {Object.keys(columns).map((k) => (
                      <TableCell key={k} align="right" sx={{ whiteSpace: 'nowrap' }}>
                        {money(v[k])}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          {figures.additional !== null && (
            <Typography>
              Ориентир для ИП за полный {p.year} год без освобождений · фиксированные взносы{' '}
              {p.year === 2026 ? '57 390' : '61 154'} ₽ и дополнительный взнос{' '}
              {money(Number(figures.additional))}. Не вычитаются автоматически.
            </Typography>
          )}
          {p.year > 2026 ? (
            <Alert severity="info">
              Предварительный расчёт. Для XML за 2027 год потребуется проверить актуальность формы.
            </Alert>
          ) : (
            <>
              {projects.length > 0 && (
                <>
                  <Typography variant="h6">Раздел 3 · целевые средства АНО</Typography>
                  <Alert severity="warning">
                    Одна программа должна соответствовать одному коду и сроку. Для разных договоров разделите
                    аналитику счёта 86. Укажите даты только если заполняются графы 2 и 5 по порядку ФНС.
                    Просроченный остаток и нецелевые суммы проверьте отдельно в налоговых доходах.
                  </Alert>
                  {projects.map((v, i) => (
                    <Box key={i}>
                      <Typography mb={2}>
                        {v[0]} · получено с остатком {money((Number(v[1]) + Number(v[2])) / 100)} · списано{' '}
                        {money(Number(v[3]) / 100)} · осталось {money(Number(v[4]) / 100)}
                      </Typography>
                      <Box sx={grid}>
                        {h('code' + i, 'Код по приложению 6 · 010, 140…', 'text')}
                        {h('bad' + i, 'Из списанного не по цели, руб.')}
                        {['got', 'end'].map((k) => (
                          <TextField
                            key={k}
                            type="date"
                            disabled={busy}
                            label={k === 'got' ? 'Дата поступления' : 'Срок использования'}
                            InputLabelProps={{ shrink: true }}
                            size="small"
                            value={funds[k + i] || ''}
                            onChange={(e) => {
                              setFunds({ ...funds, [k + i]: e.target.value });
                              update({ ...info, checked: false });
                            }}
                          />
                        ))}
                      </Box>
                    </Box>
                  ))}
                </>
              )}
              <Typography variant="h6">Первичная декларация · КНД 1152017 · XML 5.09</Typography>
              <Alert severity="warning">
                {book.closed < 12 ? 'Черновик за незакрытый год. Не подавайте его. ' : ''}Проверка XSD
                контролирует структуру. Проверьте суммы и актуальность формата в ФНС. Файл без подписи,
                отправка из LMS не выполняется.
              </Alert>
              <Box sx={grid}>
                {g('office', 'Код ИФНС', 'text')}
                {g('oktmo', 'ОКТМО', 'text')}
                {!ip && (
                  <>
                    {g('organization', 'Полное наименование', 'text')}
                    {g('kpp', 'КПП', 'text')}
                  </>
                )}
                {g('surname', ip ? 'Фамилия ИП' : 'Фамилия руководителя', 'text')}
                {g('name', 'Имя', 'text')}
                {g('middle', 'Отчество при наличии', 'text')}
              </Box>
              {g(
                'checked',
                'Проверены ИНН ' +
                  p.inn +
                  ', суммы и выплаты. Один ОКТМО, обычная ставка, без реорганизации, льгот, торгового сбора и ККТ-вычета. Проверены раздел 3, исключение доходов ПСН и распределение взносов без повторного вычета. Подписывает сам ИП или руководитель.',
                'checkbox',
              )}
              <Button
                disabled={!info.checked || busy || !!book.issues.length}
                variant="contained"
                onClick={() => run(true)}
              >
                Проверить и скачать {book.closed < 12 ? 'черновик ' : ''}XML
              </Button>
              {handoff && (
                <Alert severity={handoff.draft ? 'warning' : 'info'} sx={{ overflowWrap: 'anywhere' }}>
                  {handoff.name} · ИНН {p.inn} · {p.year}
                  {handoff.draft ? (
                    ' · Черновик. Закройте год и повторите выгрузку до подачи.'
                  ) : (
                    <>
                      <Typography>
                        Сверьте скачанный файл. После изменений выгрузите его заново. Ничего не отправлено.
                      </Typography>
                      <Typography>
                        {ip
                          ? 'В кабинете ИП проверьте доступность загрузки XML, подпишите и подтвердите отправку.'
                          : 'Импортируйте XML в «Налогоплательщик ЮЛ», сформируйте транспортный контейнер с КЭП. В сервисе ФНС загрузите его и подтвердите отправку.'}{' '}
                        Сохраните идентификатор отправки и прикрепите квитанцию в задаче УСН.
                      </Typography>
                      <Button
                        href={
                          ip ? 'https://lkip2.nalog.ru/' : 'https://www.nalog.gov.ru/rn77/service/pred_elv/'
                        }
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Перейти в ФНС для подписи и подачи
                      </Button>
                    </>
                  )}
                </Alert>
              )}
            </>
          )}
        </>
      )}
      {err && <Alert severity="error">{err}</Alert>}
    </Stack>
  );
}
