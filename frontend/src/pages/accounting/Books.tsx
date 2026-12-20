import React, { useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  LinearProgress,
  MenuItem,
  Paper,
  Stack,
  Tab,
  Tabs,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material';
import { api } from '../../services/api/client';
import { Profile, dateLabel, download, errorText, label, money } from './model';
import { Action, Book, Editor, months, Values } from './bookTypes';
import { Monthly, Tax } from './Calculations';
import { BankFeed, Batch, categories } from './BankFeed';
import { Regime } from './Regime';
import { VoucherForm } from './VoucherForm';

const cash = (v: number) => money(v / 100);
const row = { direction: 'row' as const, alignItems: 'center', flexWrap: 'wrap' as const, gap: 1 };
const cols = ['Дт начало', 'Кт начало', 'Дт оборот', 'Кт оборот', 'Дт конец', 'Кт конец'];
const tabs = [
  'Документы',
  'Сверка',
  'ОСВ',
  'Аналитика',
  'Доходы и расходы',
  'Целевые средства',
  'Закрытие',
  'Зарплата',
  'Амортизация',
  'УСН и XML',
  'Налоги и льготы',
];
function Grid({ columns, rows, sums }: { columns: string[]; rows: Values; sums: number[] }) {
  if (!rows.length) return <Alert severity="info">В выбранном периоде нет данных для этого регистра.</Alert>;
  return (
    <TableContainer sx={{ maxHeight: 560 }}>
      <Table size="small" stickyHeader>
        <TableHead>
          <TableRow>
            {columns.map((n, i) => (
              <TableCell key={i} align={sums.includes(i) ? 'right' : 'left'} sx={{ whiteSpace: 'nowrap' }}>
                {n}
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((r, j) => (
            <TableRow key={j} hover>
              {r.map((v, i) => (
                <TableCell
                  key={i}
                  align={sums.includes(i) ? 'right' : 'left'}
                  sx={{
                    whiteSpace: sums.includes(i) ? 'nowrap' : 'normal',
                    minWidth: i === 1 ? 150 : 70,
                    overflowWrap: 'anywhere',
                    fontVariantNumeric: 'tabular-nums',
                  }}
                >
                  {sums.includes(i) ? cash(Number(v)) : v}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export function Books({ profile: p, today, xml }: { profile: Profile; today: string; xml?: boolean }) {
  const url = '/accounting/profiles/' + p.id;
  const [book, setBook] = useState<Book>();
  const [category, setCategory] = useState('');
  const [filter, setFilter] = useState('');
  const [tab, setTab] = useState(xml ? 9 : 0);
  const [first, setFirst] = useState(1);
  const [last, setLast] = useState(12);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [editor, setEditor] = useState<Editor>();
  const [action, setAction] = useState<Action & { key: string }>();
  const [reason, setReason] = useState('');
  const [actionError, setActionError] = useState('');
  const [limit, setLimit] = useState(40);
  function ask(v: Action) {
    setReason('');
    setActionError('');
    setAction({ ...v, key: crypto.randomUUID() });
  }
  function reload() {
    setRefresh((v) => v + 1);
    setLimit(40);
    setFilter('');
  }
  useEffect(() => {
    let active = true;
    setBook(undefined);
    setError('');
    setBusy(true);
    api
      .get<Book>(url + '/book', { params: { first, last } })
      .then((r) => {
        if (active) setBook(r.data);
      })
      .catch((e) => {
        if (active) setError(errorText(e));
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [p, url, first, last, refresh]);
  async function file(path: string, name: string) {
    try {
      const r = await api.get(path, { responseType: 'blob', params: { first, last } });
      download(r.data, name);
    } catch (e) {
      setError(errorText(e));
    }
  }
  async function confirmAction() {
    if (!action || !book || busy) return;
    setBusy(true);
    setActionError('');
    try {
      await api.post(url + '/period', {
        action: action.kind,
        key: action.key,
        version: book.version,
        target: action.target,
        reason,
      });
      setAction(undefined);
      reload();
    } catch (e) {
      setActionError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const matches = (a: unknown[]) => a.join(' ').toLowerCase().includes(filter.toLowerCase().trim());
  const docs =
    book?.documents.filter((d) =>
      matches([
        d.number,
        d.memo,
        d.party,
        d.project,
        d.id,
        ...d.lines.flatMap((l) => [l.debit, l.credit, l.analytic]),
      ]),
    ) || [];
  const issues =
    book?.issues.filter(
      (s) =>
        (!category || s.category === category || s.label === category) &&
        matches([s.id, s.label || '', s.description, s.party, s.account, s.reference, s.day]),
    ) || [];
  const detail = book?.detail.filter((v) => matches(v)) || [];
  const tax = book?.tax.filter((v) => matches(v)) || [];
  const total = book?.trial.length
    ? ['', 'Итого', ...[2, 3, 4, 5, 6, 7].map((i) => book.trial.reduce((acc, r) => acc + Number(r[i]), 0))]
    : null;
  const closed = book?.closed || 0;
  const closedThrough = closed ? 'Закрыто по ' + months[closed - 1].toLowerCase() : 'Все месяцы открыты';
  const remaining = book?.issues.some((s) => Number(s.day.slice(5, 7)) <= closed + 1);
  return (
    <Stack spacing={2} sx={{ minWidth: 0 }}>
      <Paper variant="outlined" sx={{ p: 2.25, borderRadius: 3 }}>
        <Stack {...row} justifyContent="space-between">
          <Box sx={{ overflowWrap: 'anywhere' }}>
            <Typography variant="h6">{label(p)}</Typography>
            <Typography variant="body2" color="text.secondary">
              ИНН {p.inn} · {book ? closedThrough : 'Двойная запись'}
            </Typography>
          </Box>
          <Stack {...row}>
            <Button onClick={reload}>Обновить учёт</Button>
            <Button
              variant="outlined"
              disabled={!book}
              onClick={() =>
                file(url + '/registers', 'registers-' + p.year + '-' + first + '-' + last + '.xlsx')
              }
            >
              Регистры Excel
            </Button>
            <Button
              variant="contained"
              disabled={!book || closed === 12}
              onClick={() => setEditor({ kind: 'entry' })}
            >
              Новый документ
            </Button>
          </Stack>
        </Stack>
        <Stack {...row} mt={1}>
          {(p.regime === 'usn' || p.regime === 'net' ? [10, 9, 7, 8] : [10, 7, 8]).map((n) => (
            <Button
              key={n}
              size="small"
              variant={tab === n ? 'contained' : 'outlined'}
              onClick={() => setTab(n)}
            >
              {tabs[n]}
            </Button>
          ))}
        </Stack>
        {tab < 7 && ![1, 6].includes(tab) && (
          <Stack {...row} mt={2}>
            <TextField
              select
              size="small"
              label="С месяца"
              value={first}
              sx={{ minWidth: 150 }}
              onChange={(e) => {
                setFirst(+e.target.value);
                setLast(Math.max(last, +e.target.value));
                setLimit(40);
              }}
            >
              {months.map((m, i) => (
                <MenuItem key={m} value={i + 1}>
                  {m}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              select
              size="small"
              label="По месяц"
              value={last}
              sx={{ minWidth: 150 }}
              onChange={(e) => {
                setLast(+e.target.value);
                setFirst(Math.min(first, +e.target.value));
                setLimit(40);
              }}
            >
              {months.map((m, i) => (
                <MenuItem key={m} value={i + 1}>
                  {m}
                </MenuItem>
              ))}
            </TextField>
            <Button
              onClick={() => {
                setFirst(1);
                setLast(12);
              }}
            >
              Весь год
            </Button>
          </Stack>
        )}
        {book && (
          <Box
            sx={{
              mt: 2,
              display: 'grid',
              gridTemplateColumns: { xs: '1fr', sm: 'repeat(3,minmax(0,1fr))' },
              gap: 1,
            }}
          >
            {[
              ['Изменение денег · 50, 51, 52, 55', book.journal.length ? cash(book.cash) : 'Нет записей'],
              ['Результат 90 и 91 до закрытия', book.journal.length ? cash(book.result) : 'Нет записей'],
              ['К сверке за год', book.feed || p.accounts.length ? book.issues.length : 'Счета не выбраны'],
            ].map(([n, v]) => (
              <Box
                key={n}
                sx={{ p: 1.75, bgcolor: 'action.hover', borderRadius: 2, overflowWrap: 'anywhere' }}
              >
                <Typography variant="caption" color="text.secondary">
                  {n}
                </Typography>
                <Typography fontWeight={700}>{v}</Typography>
              </Box>
            ))}
          </Box>
        )}
      </Paper>
      {busy && <LinearProgress />}
      {error && <Alert severity="error">{error}</Alert>}
      {book && (
        <>
          {!!book.feed?.rules?.length && (
            <Paper variant="outlined" sx={{ p: 2 }}>
              <Typography fontWeight={700}>Правила для новых операций</Typography>
              {book.feed.rules.map((r) => (
                <Typography key={r.sample} sx={{ overflowWrap: 'anywhere' }}>
                  {r.match.slice(0, 2).join(' · ')} · до {cash(r.limit)} · образец №{Math.abs(r.sample)}{' '}
                  {r.revision !== p.revision ? '· приостановлено после изменения профиля' : ''}
                </Typography>
              ))}
              <Typography variant="caption">
                После сторно образца или при ручных проводках операция остаётся на сверке.
              </Typography>
              <Button
                onClick={async () => {
                  try {
                    await api.post(url + '/disable-rules', null, {
                      params: { revision: book.feed?.revision },
                    });
                    reload();
                  } catch (e) {
                    setError(errorText(e));
                  }
                }}
              >
                Отключить все правила
              </Button>
            </Paper>
          )}
          {tab === 0 && !!book.drafts?.length && (
            <Paper variant="outlined" sx={{ p: 2 }}>
              <Typography variant="h6">Готовность отчётов · {p.year}</Typography>
              <Typography variant="body2" color="text.secondary">
                Черновики по регистрам. До сверки нули не подтверждают отсутствие обязательств. Подпись и
                отправка в кабинете ведомства.
              </Typography>
              {book.drafts.map((d) => (
                <Box component="details" key={d.id} sx={{ py: 1, borderBottom: 1, borderColor: 'divider' }}>
                  <Box component="summary" sx={{ cursor: 'pointer', fontWeight: 600 }}>
                    {d.title} · {d.period} ·{' '}
                    {d.blocks.length ? 'Требует действий (' + d.blocks.length + ')' : 'К ручной проверке'}
                  </Box>
                  <Stack spacing={1} sx={{ pt: 1 }}>
                    {d.blocks.length > 0 && <Alert severity="warning">{d.blocks.join(' · ')}</Alert>}
                    {Object.entries(d.values).map(([k, v]) => (
                      <Typography key={k}>
                        {k} · <b>{cash(v)}</b>
                      </Typography>
                    ))}
                    <Typography>{d.check}</Typography>
                    <Button
                      onClick={async () => {
                        try {
                          const result = await api.post('/accounting/tasks/' + d.id + '/packages');
                          const file = await api.get('/accounting/packages/' + result.data.id, {
                            responseType: 'blob',
                          });
                          download(file.data, 'draft-' + d.id + '.xlsx');
                        } catch (e) {
                          setError(errorText(e));
                        }
                      }}
                    >
                      Скачать черновик XLSX
                    </Button>
                  </Stack>
                </Box>
              ))}
            </Paper>
          )}
          {book.feed && [0, 1, 10].includes(tab) && (
            <BankFeed
              feed={book.feed}
              category={tab === 1 ? category : ''}
              onPick={(k) => {
                setCategory(k);
                setTab(1);
                setFilter('');
                setFirst(1);
                setLast(12);
                setLimit(40);
              }}
            />
          )}
          {book.unbalanced !== 0 && (
            <Alert severity="error">
              Входящие остатки не сходятся на {cash(Math.abs(book.unbalanced))}. Сверьте счёт 00 перед
              закрытием.
            </Alert>
          )}
          {!!book.issues.length && tab !== 1 && (
            <Alert
              severity="warning"
              action={
                <Button
                  onClick={() => {
                    setCategory('');
                    setTab(1);
                    setFilter('');
                    setFirst(1);
                    setLast(12);
                  }}
                >
                  Разобрать
                </Button>
              }
            >
              Не сверены движения за год. Обороты могут быть неполными.
            </Alert>
          )}
          <Tabs
            value={tab}
            variant="scrollable"
            scrollButtons="auto"
            allowScrollButtonsMobile
            onChange={(_, v) => {
              setCategory('');
              setTab(v);
              setLimit(40);
              setFilter('');
              if ([1, 6].includes(v)) {
                setFirst(1);
                setLast(12);
              }
            }}
          >
            {tabs.map((n, i) => (
              <Tab key={n} label={n} value={i} />
            ))}
          </Tabs>
          {(tab === 7 || tab === 8) && book && (
            <Monthly
              key={p.id + '-' + tab + '-' + book.version}
              p={p}
              book={book}
              pay={tab === 7}
              reload={reload}
            />
          )}
          {tab === 10 && book && <Regime key={p.id + '-' + book.version} p={p} book={book} />}
          {tab === 9 && book && <Tax key={p.id + '-' + book.version} p={p} book={book} />}
          {[0, 1, 3, 4].includes(tab) && (
            <TextField
              size="small"
              label="Поиск по регистру"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
                setLimit(40);
              }}
            />
          )}
          {tab === 0 && (
            <>
              <Stack {...row}>
                <Button disabled={closed > 0} onClick={() => setEditor({ kind: 'opening' })}>
                  Ввести остатки
                </Button>
                <Button
                  disabled={closed > 0}
                  onClick={() =>
                    ask({
                      kind: 'carry',
                      target: 0,
                      title: 'Перенести остатки за ' + (p.year - 1) + ' год',
                      description:
                        'Будут созданы входящие записи на 1 января. Нужен закрытый год по тому же ИНН без расхождений.',
                    })
                  }
                >
                  Перенести прошлый год
                </Button>
              </Stack>
              {!docs.length && (
                <Alert severity="info">
                  Нет документов по выбранным условиям. Для начала внесите остатки, затем добавляйте документы
                  и разбирайте строки журнала на вкладке «Сверка».
                </Alert>
              )}
              {docs.slice(0, limit).map((d) => (
                <Paper variant="outlined" key={d.id} sx={{ p: 2, borderRadius: 3, overflowWrap: 'anywhere' }}>
                  <Stack {...row}>
                    <Chip label={book.roles[d.kind]} size="small" />
                    <Typography variant="body2">
                      {dateLabel(d.day)} · № {d.id}{' '}
                      {d.source_id
                        ? d.source_id < 0
                          ? '· Точка № ' + -d.source_id
                          : '· Журнал № ' + d.source_id
                        : ''}
                      {d.reverses_id ? ' · к № ' + d.reverses_id : ''}
                    </Typography>
                    {!book.active.includes(d.id) && !d.reverses_id && (
                      <Chip label="Сторнировано" size="small" />
                    )}
                  </Stack>
                  <Typography fontWeight={700} mt={1}>
                    {d.number} · {d.memo}
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    {[d.party, d.project].filter(Boolean).join(' · ')}
                  </Typography>
                  {d.lines.map((l, i) => (
                    <Box key={i} sx={{ borderTop: 1, borderColor: 'divider', mt: 1, pt: 1 }}>
                      <Stack {...row} justifyContent="space-between">
                        <b>
                          Дт {l.debit} → Кт {l.credit}
                        </b>
                        <b>{cash(l.cents)}</b>
                      </Stack>
                      <Typography variant="caption">
                        {[
                          book.tax_codes[l.tax],
                          l.patent,
                          l.analytic,
                          l.quantity ? l.quantity + ' ' + l.unit : '',
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </Typography>
                    </Box>
                  ))}
                  <Stack {...row} mt={1}>
                    <Typography variant="caption" color="text.secondary">
                      Автор № {d.author} ·{' '}
                      {new Date(d.created_at).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' })}
                    </Typography>
                    {d.file && (
                      <Button
                        onClick={() =>
                          file('/accounting/vouchers/' + d.id + '/file', 'document-' + d.id + '.' + d.file)
                        }
                      >
                        Первичный документ
                      </Button>
                    )}
                    {book.active.includes(d.id) && Number(d.day.slice(5, 7)) > closed && (
                      <Button
                        color="warning"
                        onClick={() =>
                          ask({
                            kind: 'reverse',
                            target: d.id,
                            title: 'Сторнировать документ № ' + d.id,
                            description:
                              'Сохраним исходную запись и добавим обратную с отрицательными суммами на дату исходного документа. Связанный платёж снова попадёт в сверку.',
                          })
                        }
                      >
                        Сторно
                      </Button>
                    )}
                  </Stack>
                </Paper>
              ))}
              {docs.length > limit && <Button onClick={() => setLimit(limit + 40)}>Показать ещё</Button>}
            </>
          )}
          {tab === 1 && (
            <>
              <Alert severity="info">
                Все датированные операции на закреплённых счетах за год, включая неразобранные поступления.
                Сверяйте с выпиской и первичкой. Исключайте только с основанием. Зачисления учеников не
                меняются.
              </Alert>
              {book.feed && (
                <Stack spacing={1}>
                  <Typography fontWeight={600}>Автокатегории по контрагенту и назначению</Typography>
                  <Typography variant="body2">
                    Подсказки по несверенным операциям за год. Выбор категории меняет только фильтр, проводки
                    и налоги остаются без изменений.
                  </Typography>
                  <Stack direction="row" flexWrap="wrap" gap={1}>
                    <Chip
                      label="Все"
                      variant={category ? 'outlined' : 'filled'}
                      onClick={() => setCategory('')}
                    />
                    {Array.from(new Set(book.issues.map((x) => x.label).filter(Boolean)))
                      .sort()
                      .map((label) => (
                        <Chip
                          key={label}
                          sx={{ maxWidth: '100%' }}
                          color={category === label ? 'primary' : 'default'}
                          label={label + ' · ' + book.issues.filter((x) => x.label === label).length}
                          onClick={() => setCategory(category === label ? '' : label || '')}
                        />
                      ))}
                  </Stack>
                </Stack>
              )}
              <Batch key={category} items={issues} p={p} book={book} category={category} done={reload} />
              {!issues.length && (
                <Typography>
                  {!p.accounts.length && !book.feed
                    ? 'Закрепите счета за профилем в настройках.'
                    : 'По фильтру нет расхождений. Отдельно проверьте полноту выписки.'}
                </Typography>
              )}
              {issues.slice(0, limit).map((s) => (
                <Paper key={s.id} variant="outlined" sx={{ p: 2, borderRadius: 3, overflowWrap: 'anywhere' }}>
                  <Stack {...row} justifyContent="space-between">
                    <Typography variant="body2">
                      {dateLabel(s.day)} · № {Math.abs(s.id)} · счёт {s.account}{' '}
                      {s.reference && ' · операция …' + s.reference}
                    </Typography>
                    <b>
                      {s.direction === 'income' ? 'Приход' : s.direction === 'expense' ? 'Расход' : 'Перевод'}{' '}
                      · {cash(s.cents)}
                    </b>
                  </Stack>
                  <Typography fontWeight={700}>{s.party || 'Контрагент не указан'}</Typography>
                  <Typography variant="body2">{s.description}</Typography>
                  {s.label && (
                    <Typography variant="body2" color="text.secondary">
                      <b>{s.label}</b> · {s.reason}
                    </Typography>
                  )}
                  {s.category && (
                    <Chip
                      size="small"
                      color={s.category === 'ambiguous' ? 'warning' : 'default'}
                      label={categories[s.category]}
                    />
                  )}
                  {s.duplicate && (
                    <Chip color="warning" size="small" label={'Похожая запись № ' + s.duplicate} />
                  )}
                  {s.issue !== 'new' ? (
                    <Alert severity="warning">
                      {s.issue === 'changed' ? 'Изменена исходная запись' : 'Источник не найден'}. Проверьте
                      документ № {s.voucher}. Для замены используйте сторно.
                    </Alert>
                  ) : Number(s.day.slice(5, 7)) <= closed ? (
                    <Alert severity="warning">
                      Операция в закрытом периоде. Проверьте дату и основание для корректировки.
                    </Alert>
                  ) : (
                    <Stack {...row} mt={1}>
                      <Button variant="outlined" onClick={() => setEditor({ kind: 'entry', source: s })}>
                        Создать проводки
                      </Button>
                      <Button onClick={() => setEditor({ kind: 'exclude', source: s })}>
                        Исключить из сверки
                      </Button>
                    </Stack>
                  )}
                </Paper>
              ))}
              {issues.length > limit && <Button onClick={() => setLimit(limit + 40)}>Показать ещё</Button>}
            </>
          )}
          {tab === 2 && (
            <>
              <Typography variant="h6">Оборотно-сальдовая ведомость</Typography>
              <Grid
                rows={total ? [...book.trial, total] : []}
                columns={['Счёт', 'Статья', ...cols]}
                sums={[2, 3, 4, 5, 6, 7]}
              />
            </>
          )}
          {tab === 3 && (
            <>
              <Typography variant="body2">
                Остатки и обороты по счетам, контрагентам, сотрудникам, объектам и программам. Количество
                приведено на конец периода.
              </Typography>
              <Grid
                columns={['Счёт', 'Контрагент', 'Объект', 'Программа', ...cols, 'Количество', 'Единица']}
                rows={detail}
                sums={[4, 5, 6, 7, 8, 9]}
              />
            </>
          )}
          {tab === 4 && (
            <>
              <Typography variant="body2">
                В регистр попадают только отмеченные строки. Разница не учитывает вычеты, ставку и ограничения
                по режиму. Итог по всему периоду показан независимо от поиска.
              </Typography>
              <Grid
                columns={['Режим / патент', 'Доходы', 'Расходы', 'Разница']}
                rows={book.tax_summary.map(([k, a, b]) => [
                  k || 'Основной режим',
                  a,
                  b,
                  Number(a) - Number(b),
                ])}
                sums={[1, 2, 3]}
              />
              <Grid
                columns={['Дата', 'Документ', 'Содержание', 'Контрагент', 'Патент', 'Доход', 'Расход', '№']}
                rows={tax}
                sums={[5, 6]}
              />
            </>
          )}
          {tab === 5 && (
            <>
              <Typography variant="body2">
                Счёт 86 по программам и источникам. Начисление финансирования и фактическое движение денег
                могут отличаться.
              </Typography>
              <Grid
                columns={['Программа', 'Начало', 'Поступило Кт 86', 'Списано Дт 86', 'Остаток']}
                sums={[1, 2, 3, 4]}
                rows={book.funds}
              />
            </>
          )}
          {tab === 6 && (
            <>
              <Alert severity="info">
                До закрытия проверьте первичные документы, начисления, налоги, инвентаризацию, амортизацию,
                себестоимость и сверку банка. Эти операции проводятся вручную. Закрытие переносит результат
                счетов 90 и 91 на 99. В декабре также закрываются субсчета и итог 99 переносится на 84.
                Проверьте соответствие вашей учётной политике.
              </Alert>
              {!p.accounts.length && !book.feed && (
                <Alert severity="warning">
                  Нет закреплённых счетов. Сверка банковских движений не выполнялась.
                </Alert>
              )}
              {remaining && (
                <Alert severity="warning">Завершите сверку текущего и предыдущих периодов.</Alert>
              )}
              {months.map((n, i) => {
                const id = book.documents.find(
                  (d) => d.kind === 'close' && book.active.includes(d.id) && +d.day.slice(5, 7) === i + 1,
                )?.id;
                const ended = new Date(Date.UTC(p.year, i + 1, 0)).toISOString().slice(0, 10) <= today;
                return (
                  <Paper variant="outlined" sx={{ p: 1.75, borderRadius: 2 }} key={n}>
                    <Stack {...row} justifyContent="space-between">
                      <b>{n}</b>
                      {closed > i ? (
                        <Chip label="Закрыто" color="success" size="small" />
                      ) : (
                        <Typography variant="body2">{ended ? 'Открыто' : 'Не завершён'}</Typography>
                      )}
                      {id && closed === i + 1 && (
                        <Button
                          color="warning"
                          onClick={() =>
                            ask({
                              kind: 'reverse',
                              target: id,
                              title: 'Открыть период · ' + n,
                              description:
                                'Автоматические записи закрытия будут сторнированы. После исправления проверьте отчёты и закройте период заново.',
                            })
                          }
                        >
                          Открыть заново
                        </Button>
                      )}
                      {closed === i && ended && (
                        <Button
                          disabled={!!remaining || !!book.unbalanced}
                          variant="contained"
                          onClick={() =>
                            ask({
                              kind: 'close',
                              target: i + 1,
                              title: 'Закрыть месяц · ' + n,
                              description:
                                'Подтвердите проверку всех начислений и оснований. Будут созданы записи закрытия и заблокирован ввод за месяц. Отчётность в ведомства не отправляется.',
                            })
                          }
                        >
                          Закрыть месяц
                        </Button>
                      )}
                    </Stack>
                  </Paper>
                );
              })}
            </>
          )}
          {editor && (
            <VoucherForm
              profile={p}
              book={book}
              today={today}
              editor={editor}
              close={() => setEditor(undefined)}
              finish={() => {
                setEditor(undefined);
                reload();
              }}
            />
          )}
          {action && (
            <Dialog open maxWidth="sm" fullWidth onClose={() => !busy && setAction(undefined)}>
              <DialogTitle>{action.title}</DialogTitle>
              <DialogContent>
                <Stack spacing={2}>
                  <b>{label(p)}</b>
                  <Typography>{action.description}</Typography>
                  <TextField
                    label="Основание и результат проверки"
                    required
                    multiline
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                  />
                  {actionError && <Alert severity="error">{actionError}</Alert>}
                </Stack>
              </DialogContent>
              <DialogActions>
                <Button disabled={busy} onClick={() => setAction(undefined)}>
                  Отмена
                </Button>
                <Button
                  disabled={busy || reason.trim().length < 3}
                  variant="contained"
                  onClick={confirmAction}
                >
                  Подтвердить
                </Button>
              </DialogActions>
            </Dialog>
          )}
        </>
      )}
    </Stack>
  );
}
