import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  LinearProgress,
  MenuItem,
  Paper,
  Stack,
  Tab,
  Tabs,
  TextField,
  Typography,
} from '@mui/material';
import {
  Add,
  CalendarTodayOutlined,
  ChevronRight,
  DownloadOutlined,
  Refresh,
  SettingsOutlined,
} from '@mui/icons-material';
import Layout from '../components/Layout';
import { financeApi } from '../services/api';
import { api } from '../services/api/client';
import { nextProfile, ProfileForm, TaskDetails, TaskForm } from './accounting/Forms';
import { Ens } from './accounting/Ens';
import { Autopilot } from './accounting/Autopilot';
import { Books } from './accounting/Books';
import { Money } from './accounting/Money';
import {
  Account,
  Dashboard,
  Profile,
  Task,
  dateLabel,
  emptyProfile,
  errorText,
  exportCalendar,
  fetchFile,
  guides,
  isDone,
  kinds,
  label,
  money,
  offset,
  regimes,
  states,
} from './accounting/model';

const tabs = [
  'Сегодня',
  'Календарь',
  'Отчёты и требования',
  'Деньги и сверка',
  'Документы',
  'Настройки',
  'Учёт',
];
const row = { direction: 'row' as const, alignItems: 'center', flexWrap: 'wrap' as const, gap: 1 };
const panel = { p: { xs: 2, sm: 2.5 }, borderRadius: 3 };
const legacy = () => {
  const results: string[] = [];
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i) || '';
      if (!/^tax-(calendar-items|checklist):\d{4}:(usn|psn|osno)$/.test(key)) continue;
      const [, year, regime] = key.split(':');
      const list = JSON.parse(localStorage.getItem(key) || '[]');
      if (Array.isArray(list))
        for (const item of list) results.push(year + ' · ' + regimes[regime] + ' · ' + String(item));
    }
  } catch {
    return ['Нет доступа к локальному хранилищу.'];
  }
  return results;
};

function Reference({ today }: { today: string }) {
  return (
    <Paper variant="outlined" sx={panel}>
      <Typography variant="h6">Как сдавать через государственные сервисы</Typography>
      <Typography variant="body2" color="text.secondary" mb={1}>
        Выберите ведомство или документ. Перед отправкой проверьте период, полномочия и наличие средств
        подписи без доплат. Доступность бесплатного сервиса НБО подтверждена до 1 июля 2027 года.
      </Typography>
      {Object.entries(guides)
        .filter(([id]) => id !== 'internal')
        .map(([id, g]) => (
          <Box
            key={id}
            component="details"
            sx={{
              borderTop: 1,
              borderColor: 'divider',
              py: 1.5,
              '& summary': { cursor: 'pointer', fontWeight: 600 },
              '& li': { mt: 1 },
            }}
          >
            <summary>{id === 'ens' ? 'ЕНС · ИП' : g.title}</summary>
            <ol>
              {g.steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
            <Typography variant="body2" sx={{ mb: 1 }}>
              {g.proof}
            </Typography>
            {g.url === 'https://service.nalog.ru/nbo/' && today >= '2027-07-01' ? (
              <Alert severity="warning">Уточните, продлено ли действие сервиса.</Alert>
            ) : (
              <Button href={g.url} target="_blank" rel="noopener noreferrer">
                {g.action} ↗
              </Button>
            )}
            {id === 'stat' && (
              <Button href="https://websbor.rosstat.gov.ru/online/" target="_blank" rel="noopener noreferrer">
                Кабинет респондента ↗
              </Button>
            )}
            {g.source && (
              <Button href={g.source} target="_blank" rel="noopener noreferrer">
                Основание ↗
              </Button>
            )}
          </Box>
        ))}
    </Paper>
  );
}

export default function TaxCalendarPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountError, setAccountError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [tab, setTab] = useState(0);
  const [filter, setFilter] = useState(0);
  const [status, setStatus] = useState('open');
  const [month, setMonth] = useState('');
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<Profile>();
  const [draft, setDraft] = useState(false);
  const [xmlProfile, showXml] = useState<number>();
  const [detail, setDetail] = useState<Task>();
  const old = useMemo(legacy, []);
  const close = () => {
    setDraft(false);
    setDetail(undefined);
    setEditing(undefined);
  };
  const navigate = (v: number) => {
    showXml(undefined);
    setTab(v);
    setMonth('');
    setStatus(v === 4 ? 'all' : 'open');
    setSearch('');
  };
  const load = useCallback(async () => {
    setError('');
    setBusy(true);
    try {
      const result = await api.get<Dashboard>('/accounting');
      setData(result.data);
      setFilter((id) => (result.data.profiles.some((p) => p.id === id) ? id : 0));
      try {
        setAccounts(await financeApi.listAccounts());
        setAccountError(false);
      } catch {
        setAccountError(true);
        setAccounts([]);
      }
    } catch (err) {
      setData(null);
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    if (!data || draft || editing || detail) return;
    const timer = window.setInterval(() => {
      const now = new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
      if (now !== data.today) void load();
    }, 60000);
    return () => window.clearInterval(timer);
  }, [data, draft, editing, detail, load]);
  const saved = async (id?: number) => {
    close();
    if (id) {
      setFilter(id);
      navigate(0);
    }
    await load();
  };
  const profiles = data?.profiles || [];
  const byId = (id: number) => profiles.find((p) => p.id === id)!;
  const selected = filter ? byId(filter) : profiles.length === 1 ? profiles[0] : undefined;
  const today = data?.today || '';
  const tasks = (data?.tasks || []).filter((t) => !filter || t.profile_id === filter);
  const active = tasks.filter((t) => !isDone(t));
  const overdue = active.filter((t) => t.due < today);
  const urgent = active.filter((t) => t.state === 'rejected' || t.due <= today);
  const week = active.filter((t) => t.due > today && t.due <= offset(today, 7));
  const pending = active.filter((t) => t.state === 'sent');
  const payments = active.filter(
    (t) => t.kind === 'payment' && t.due <= offset(today, 30) && t.state !== 'sent',
  );
  const documents = tasks.flatMap((t) => t.events.map((e) => ({ t, e }))).sort((a, b) => b.e.id - a.e.id);
  const match = (t: Task) =>
    [t.title, t.reason, label(byId(t.profile_id)), String(t.id)]
      .join(' ')
      .toLowerCase()
      .includes(search.toLowerCase().trim());
  const filtered = tasks.filter(
    (t) =>
      match(t) &&
      (!month || t.due.startsWith(month)) &&
      (status === 'all' ||
        (status === 'open' && !isDone(t)) ||
        (status === 'closed' && isDone(t)) ||
        (status === 'today' && t.due === today && !isDone(t)) ||
        (status === 'week' && week.includes(t)) ||
        (status === 'late' && t.due < today && !isDone(t)) ||
        status === t.state) &&
      (tab !== 2 || ['report', 'request'].includes(t.kind)) &&
      (tab !== 3 || t.kind === 'payment'),
  );
  function taskRow(t: Task) {
    const late = !isDone(t) && t.due < today;
    const short =
      late && t.state !== 'sent'
        ? 'Срок прошёл'
        : t.due === today
          ? 'Сегодня'
          : t.due === offset(today, 1)
            ? 'Завтра'
            : 'К выполнению';
    const color =
      t.state === 'rejected' || late
        ? 'error'
        : isDone(t)
          ? 'success'
          : t.state === 'sent'
            ? 'info'
            : t.due <= offset(today, 3)
              ? 'warning'
              : 'default';
    return (
      <Box
        key={t.id}
        component="button"
        type="button"
        onClick={() => setDetail(t)}
        sx={{
          border: 0,
          borderBottom: 1,
          borderColor: 'divider',
          cursor: 'pointer',
          textAlign: 'left',
          width: '100%',
          background: 'transparent',
          color: 'text.primary',
          py: 1.75,
          px: 0.5,
          display: 'grid',
          gridTemplateColumns: { xs: '1fr auto', sm: '1fr auto auto' },
          alignItems: 'center',
          gap: 1,
          '&:hover': { bgcolor: 'action.hover' },
          '&:last-child': { borderBottom: 0 },
        }}
      >
        <Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>
          <Typography variant="caption" color="text.secondary">
            {label(byId(t.profile_id))} · {kinds[t.kind]}
          </Typography>
          <Typography fontWeight={650}>{t.title}</Typography>
          <Typography variant="body2" color={late ? 'error.main' : 'text.secondary'}>
            {dateLabel(t.due)}
            {t.amount !== null ? ' · ' + money(t.amount) : ''}
          </Typography>
        </Box>
        <Chip
          sx={{ justifySelf: 'start', gridRow: { xs: 2, sm: 1 }, gridColumn: { xs: 1, sm: 2 } }}
          size="small"
          variant="outlined"
          color={color}
          label={t.state === 'open' ? short : states[t.state]}
        />
        <ChevronRight color="action" sx={{ gridColumn: { xs: 2, sm: 3 }, gridRow: 1 }} />
      </Box>
    );
  }
  function block(title: string, list: Task[]) {
    return list.length ? (
      <Paper variant="outlined" sx={panel}>
        <Typography variant="h6">
          {title} · {list.length}
        </Typography>
        {list.map(taskRow)}
      </Paper>
    ) : null;
  }
  const add = () => setEditing(emptyProfile(today));
  return (
    <Layout>
      <Stack
        spacing={2.25}
        sx={{ width: '100%', maxWidth: 1160, mx: 'auto', px: { xs: 1, sm: 2.5 }, py: 2, pb: 10, minWidth: 0 }}
      >
        <Stack {...row} justifyContent="space-between">
          <Box>
            <Typography variant="h5" fontWeight={750}>
              {profiles.length ? 'Сроки и отчётность' : 'Настройка учёта'}
            </Typography>
            <Typography variant="body2" color="text.secondary">
              {today && dateLabel(today) + ' · Иркутск · '}Календарь владельца
            </Typography>
          </Box>
          <Stack {...row}>
            <Button size="small" disabled={busy} onClick={load} startIcon={<Refresh />}>
              Обновить
            </Button>
            {!!profiles.length && (
              <Button variant="contained" disabled={busy} startIcon={<Add />} onClick={() => setDraft(true)}>
                Добавить задачу
              </Button>
            )}
          </Stack>
        </Stack>
        {busy && <LinearProgress />}
        {error && <Alert severity="error">{error}</Alert>}
        {accountError && (
          <Alert severity="warning">Список счетов недоступен. Повторите загрузку перед сверкой.</Alert>
        )}
        {data &&
          (!profiles.length ? (
            <Stack spacing={2}>
              <Paper
                variant="outlined"
                sx={{
                  ...panel,
                  background: 'linear-gradient(115deg,#231637,#4e236a)',
                  color: '#fff',
                  py: { xs: 3, md: 5 },
                  px: { xs: 2, sm: 4 },
                }}
              >
                <Typography variant="overline" sx={{ color: '#e4cef6' }}>
                  Первый шаг · 1 профиль на каждый ИНН и год
                </Typography>
                <Typography variant="h5" fontWeight={700} mt={1}>
                  Чьи сроки будем отслеживать?
                </Typography>
                <Typography maxWidth={650} mt={1} mb={3}>
                  Укажите форму, режим и дату начала контроля. LMS подготовит список задач, выделит
                  неизвестные условия и покажет, где отчитаться.
                </Typography>
                <Button
                  variant="contained"
                  onClick={add}
                  sx={{ bgcolor: 'white', color: '#451663', '&:hover': { bgcolor: '#eee3fb' } }}
                  startIcon={<Add />}
                >
                  Добавить плательщика
                </Button>
              </Paper>
              <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'repeat(3,1fr)' }, gap: 2 }}>
                {[
                  ['ip', 'ИП', 'УСН, патенты, взносы за себя и НДФЛ на ОСНО'],
                  ['ooo', 'ООО', 'Налоги, годовая отчётность и контроль кадровых событий'],
                  ['ano', 'АНО', 'Отчёт Минюста, целевые средства и задачи по грантам'],
                ].map(([entity, title, text]) => (
                  <Paper key={entity} variant="outlined" sx={panel}>
                    <Typography variant="h6">{title}</Typography>
                    <Typography variant="body2" color="text.secondary" my={1}>
                      {text}
                    </Typography>
                    <Button onClick={() => setEditing({ ...emptyProfile(today), entity })}>
                      Настроить {title} →
                    </Button>
                  </Paper>
                ))}
              </Box>
              <Alert severity="info">
                Сервис работает без подписки. Отправка и подпись проходят в государственных кабинетах. Не все
                формы можно сдать бесплатно. Для каждого плательщика сверьте обязательства с ведомствами.
              </Alert>
            </Stack>
          ) : (
            <>
              <Stack {...row}>
                <TextField
                  select
                  size="small"
                  label="Плательщик и год"
                  value={filter}
                  onChange={(e) => {
                    setFilter(+e.target.value);
                    setMonth('');
                  }}
                  sx={{ minWidth: 0, maxWidth: '100%', width: { xs: '100%', sm: 375 } }}
                >
                  <MenuItem value={0}>Все плательщики и годы</MenuItem>
                  {profiles.map((p) => (
                    <MenuItem key={p.id} value={p.id}>
                      {label(p)} · …{p.inn.slice(-4)}
                    </MenuItem>
                  ))}
                </TextField>
                <Button startIcon={<Add />} onClick={add}>
                  Новый профиль
                </Button>
                {selected && (
                  <Button startIcon={<SettingsOutlined />} onClick={() => setEditing(selected)}>
                    Настроить
                  </Button>
                )}
              </Stack>
              <Ens data={data} selected={selected} refresh={load} />
              {tab === 0 && (
                <Autopilot
                  key={filter}
                  data={data}
                  selected={selected}
                  open={setDetail}
                  books={(p) => {
                    setFilter(p.id!);
                    navigate(6);
                  }}
                  refresh={load}
                />
              )}
              <Tabs
                variant="scrollable"
                scrollButtons="auto"
                allowScrollButtonsMobile
                value={tab}
                onChange={(_, v) => navigate(v)}
                sx={{ borderBottom: 1, borderColor: 'divider', minWidth: 0 }}
              >
                {[0, 6, 1, 2, 3, 4, 5].map((n) => (
                  <Tab key={n} value={n} label={tabs[n]} />
                ))}
              </Tabs>
              {tab === 6 &&
                (selected ? (
                  <Books
                    key={selected.id + ':' + xmlProfile}
                    profile={selected}
                    today={today}
                    xml={selected.id === xmlProfile}
                  />
                ) : (
                  <Alert severity="info">
                    Для ведения учёта выберите одного плательщика и год выше. Данные разных ИНН не
                    объединяются.
                  </Alert>
                ))}
              {tab === 0 && (
                <>
                  <Box
                    sx={{
                      display: 'grid',
                      gridTemplateColumns: { xs: '1fr 1fr', md: 'repeat(4,1fr)' },
                      gap: 1.25,
                    }}
                  >
                    {[
                      ['Срок прошёл', overdue.length, 'late'],
                      ['На сегодня', active.filter((t) => t.due === today).length, 'today'],
                      ['В ближайшие 7 дней', week.length, 'week'],
                      ['Ждём ответ', pending.length, 'sent'],
                    ].map(([n, v, k]) => (
                      <Paper
                        key={k}
                        component="button"
                        variant="outlined"
                        onClick={() => {
                          navigate(1);
                          setStatus(String(k));
                        }}
                        sx={{
                          textAlign: 'left',
                          p: 1.75,
                          cursor: 'pointer',
                          borderRadius: 3,
                          '&:hover': { borderColor: 'primary.main' },
                        }}
                      >
                        <Typography color="text.secondary" variant="body2">
                          {n}
                        </Typography>
                        <Typography
                          variant="h5"
                          fontWeight={700}
                          color={k === 'late' && v ? 'error.main' : 'text.primary'}
                        >
                          {v}
                        </Typography>
                      </Paper>
                    ))}
                  </Box>
                  {profiles.some(
                    (p) => (!filter || filter === p.id) && p.last_check && p.last_check < offset(today, -1),
                  ) && (
                    <Alert severity="warning">
                      Проверка напоминаний давно не выполнялась. Сверьте сроки вручную и проверьте
                      планировщик.
                    </Alert>
                  )}
                  {!!urgent.length && block('В первую очередь', urgent)}
                  {block(
                    'Ближайшие 7 дней',
                    week.filter((t) => t.state !== 'rejected'),
                  )}
                  {!urgent.length && !week.length && (
                    <Alert severity="info">
                      В календаре нет срочных задач. Проверьте входящие требования в кабинетах и актуальность
                      настроек.
                    </Alert>
                  )}
                  {block(
                    'Дальше по плану',
                    active.filter((t) => t.due > offset(today, 7) && t.state !== 'rejected').slice(0, 4),
                  )}
                  <Button startIcon={<CalendarTodayOutlined />} onClick={() => navigate(1)}>
                    Весь календарь
                  </Button>
                  <Alert severity="info">
                    Входящие ведомств и статусы приёма не загружаются автоматически. Проверяйте кабинеты
                    ежедневно. Сроки для кадровых событий, договоров, имущества и специальных условий вносите
                    отдельно.
                  </Alert>
                </>
              )}
              {tab === 3 && (
                <>
                  <Paper variant="outlined" sx={panel}>
                    <Typography variant="h6">План платежей на 30 дней</Typography>
                    <Typography variant="body2" color="text.secondary">
                      Включены незакрытые прошлые сроки. Отправленные платежи ожидают сверки отдельно. Суммы
                      задаёт владелец.
                    </Typography>
                    {(selected ? [selected] : profiles).map((p) => {
                      const pay = payments.filter((t) => t.profile_id === p.id);
                      const unknown = pay.filter((t) => t.amount === null).length;
                      return (
                        <Box key={p.id} mt={2}>
                          <b>{label(p)}</b>
                          <Typography>
                            {!pay.length
                              ? 'Нет запланированных платежей'
                              : unknown
                                ? 'Итог не определён · без суммы: ' + unknown
                                : money(pay.reduce((s, t) => s + (t.amount || 0), 0))}
                          </Typography>
                        </Box>
                      );
                    })}
                  </Paper>
                  {selected ? (
                    <Money
                      key={selected.id}
                      p={selected}
                      accounts={accounts}
                      edit={() => setEditing(selected)}
                    />
                  ) : (
                    <Alert severity="info">Для сверки счетов выберите одного плательщика и год.</Alert>
                  )}
                </>
              )}
              {[1, 2, 3, 4].includes(tab) && (
                <Stack {...row}>
                  <TextField
                    size="small"
                    label="Поиск"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    sx={{ maxWidth: '100%' }}
                  />
                  {tab !== 4 && (
                    <>
                      <TextField
                        size="small"
                        type="month"
                        label="Месяц срока"
                        InputLabelProps={{ shrink: true }}
                        value={month}
                        onChange={(e) => setMonth(e.target.value)}
                      />
                      <TextField
                        size="small"
                        select
                        label="Показывать"
                        value={status}
                        onChange={(e) => setStatus(e.target.value)}
                        sx={{ minWidth: 175 }}
                      >
                        {[
                          ['open', 'Незакрытые'],
                          ['all', 'Все'],
                          ['late', 'Срок прошёл'],
                          ['today', 'На сегодня'],
                          ['week', 'Ближайшие 7 дней'],
                          ['sent', 'Ждём ответ'],
                          ['rejected', 'Отказы'],
                          ['closed', 'Закрытые'],
                        ].map(([k, n]) => (
                          <MenuItem key={k} value={k}>
                            {n}
                          </MenuItem>
                        ))}
                      </TextField>
                    </>
                  )}
                  <Button onClick={() => navigate(tab)}>Сбросить</Button>
                </Stack>
              )}
              {[1, 2, 3].includes(tab) && (
                <>
                  {tab === 1 && (
                    <Stack {...row}>
                      <Button
                        variant="outlined"
                        disabled={!filtered.some((t) => !isDone(t))}
                        startIcon={<DownloadOutlined />}
                        onClick={() => exportCalendar(filtered.filter((t) => !isDone(t)))}
                      >
                        Скачать сроки (.ics)
                      </Button>
                      <Typography variant="caption">
                        Открытые задачи по фильтру, без сумм и ИНН. Файл не обновляется сам.
                      </Typography>
                    </Stack>
                  )}
                  {filtered.length ? (
                    Array.from(new Set(filtered.map((t) => t.due.slice(0, 7)))).map((m) => (
                      <React.Fragment key={m}>
                        {block(
                          new Date(m + '-01T12:00:00').toLocaleDateString('ru-RU', {
                            year: 'numeric',
                            month: 'long',
                          }),
                          filtered.filter((t) => t.due.startsWith(m)),
                        )}
                      </React.Fragment>
                    ))
                  ) : (
                    <Alert severity="info">По выбранным условиям задач нет.</Alert>
                  )}
                </>
              )}
              {tab === 4 && (
                <Paper variant="outlined" sx={panel}>
                  <Typography variant="h6">Документы и история</Typography>
                  <Typography variant="body2" color="text.secondary">
                    Квитанции, протоколы и записи владельца. Чтобы приложить файл, откройте нужную задачу.
                  </Typography>
                  {!documents.some(({ t }) => match(t)) && (
                    <Typography mt={2}>Пока нет записей по выбранным условиям.</Typography>
                  )}
                  {documents
                    .filter(({ t }) => match(t))
                    .map(({ t, e }) => (
                      <Box
                        key={e.id}
                        sx={{ borderTop: 1, borderColor: 'divider', py: 2, mt: 1, overflowWrap: 'anywhere' }}
                      >
                        <Typography variant="caption">
                          {label(byId(t.profile_id))} ·{' '}
                          {new Date(e.created_at).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' })}
                        </Typography>
                        <Typography fontWeight={650}>
                          {t.title} · {states[e.state]}
                        </Typography>
                        <Typography>{e.note}</Typography>
                        <Button onClick={() => setDetail(t)}>К задаче</Button>
                        {e.file_type && (
                          <Button onClick={() => fetchFile(e).catch((err) => setError(errorText(err)))}>
                            Скачать {e.file_type.toUpperCase()}
                          </Button>
                        )}
                      </Box>
                    ))}
                </Paper>
              )}
              {tab === 5 && (
                <>
                  <Alert severity="info">
                    Планировщик проверяет сроки с 09:00 по Иркутску. В дни за 14, 7, 3, 1 день, в день срока и
                    при просрочке создаётся сводка в уведомлениях рабочего пространства. Доставка вне LMS
                    зависит от настроек. Ответственный указан для справки, уведомление получает владелец.
                  </Alert>
                  {profiles
                    .filter((p) => !filter || filter === p.id)
                    .map((p) => (
                      <Paper key={p.id} variant="outlined" sx={panel}>
                        <Typography variant="h6">{label(p)}</Typography>
                        {p.plan && (
                          <Alert severity="warning">
                            План · {regimes[p.plan]} · {p.plan_date || 'дату уточнить'} ·{' '}
                            {p.plan_sent ? 'уведомление подано' : 'проверить подачу'}. До подтверждения
                            действует прежний режим.
                          </Alert>
                        )}
                        {p.planned_patent && !p.patents.length && (
                          <Alert severity="info">Патент пока не зарегистрирован в LMS</Alert>
                        )}
                        <Typography>
                          ИНН {p.inn} · {regimes[p.regime]} · контроль с {dateLabel(p.start)}
                        </Typography>
                        <Typography variant="body2" color="text.secondary">
                          Ответственный — {p.responsible || 'владелец'}. Счетов —{' '}
                          {p.accounts.length + (p.feed ? 1 : 0)}. Проверка планировщика —{' '}
                          {p.last_check ? dateLabel(p.last_check) : 'ожидается'}.
                        </Typography>
                        <Divider sx={{ my: 1.5 }} />
                        <Stack {...row}>
                          <Button onClick={() => setEditing(p)}>Изменить профиль</Button>
                          {p.year < 2027 &&
                            !profiles.some((v) => v.year === p.year + 1 && v.inn === p.inn) && (
                              <Button onClick={() => setEditing(nextProfile(p))}>
                                Настроить {p.year + 1} год
                              </Button>
                            )}
                        </Stack>
                      </Paper>
                    ))}
                </>
              )}
            </>
          ))}
        {data && (!profiles.length || tab === 2 || tab === 5) && <Reference today={today} />}
        {!!old.length && (!profiles.length || tab === 5) && (
          <Paper variant="outlined" sx={panel}>
            <details>
              <summary>Прежние отметки на этом устройстве · {old.length}</summary>
              <Typography variant="body2" my={1}>
                Старый календарь не сохранял ИНН. Сверьте отметки вручную перед закрытием задач.
              </Typography>
              {old.map((s, i) => (
                <Typography variant="body2" key={i}>
                  {s}
                </Typography>
              ))}
            </details>
          </Paper>
        )}
        {data && (
          <Typography variant="caption" color="text.secondary">
            Плановые сроки для стандартных условий. Проверьте переносы, льготы и применимость форм. Задачи не
            подтверждают отсутствие задолженности. Подпись и отправка — в официальных кабинетах.
          </Typography>
        )}
      </Stack>
      {editing && <ProfileForm initial={editing} accounts={accounts} close={close} saved={saved} />}
      {draft && data && <TaskForm data={data} profileId={filter} close={close} saved={saved} />}
      {detail && data && (
        <TaskDetails
          task={detail}
          prepareXml={() => {
            close();
            setFilter(detail.profile_id);
            navigate(6);
            showXml(detail.profile_id);
          }}
          profile={byId(detail.profile_id)}
          today={today}
          close={close}
          saved={saved}
        />
      )}
    </Layout>
  );
}
