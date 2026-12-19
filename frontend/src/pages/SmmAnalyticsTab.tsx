import { useEffect, useState } from 'react';
import { Alert, Box, Chip, CircularProgress, MenuItem, Paper, Stack, TextField, Typography } from '@mui/material';
import { extractApiError } from '../utils/extractApiError';
import { ChannelAnalytics, getProjectAnalytics, listProjects, ProjectAnalytics, ProjectListItem } from '../services/smmProjectsApi';

const channelNames: Record<string, string> = {
  instagram: 'Instagram', telegram: 'Telegram', max: 'MAX', vk: 'ВКонтакте', zen: 'Дзен',
};
const metricNames: Record<string, string> = {
  views: 'Просмотры', reach: 'Охват', likes: 'Лайки', comments: 'Комментарии',
  saved: 'Сохранения', shares: 'Пересылки', reposts: 'Репосты',
};
const dimensions = { rubric: 'Рубрика', format: 'Формат', genre: 'Жанр' };
const number = (value: number) => value.toLocaleString('ru-RU', { maximumFractionDigits: 1 });
const dateTime = new Intl.DateTimeFormat('ru-RU', {
  timeZone: 'Asia/Irkutsk', dateStyle: 'short', timeStyle: 'short',
});

function ChannelReport({ report }: { report: ChannelAnalytics }) {
  const title = channelNames[report.channel] ?? report.channel;
  return (
    <Paper component="section" aria-label={title} variant="outlined" sx={{ p: 2 }}>
      <Stack spacing={1.5}>
        <Stack direction="row" flexWrap="wrap" alignItems="center" gap={1}>
          <Typography component="h3" variant="h6">{title}</Typography>
          <Chip size="small" label={`Постов: ${number(report.posts)}`} />
          {report.posts > 0 && (
            <Chip size="small" label={`С метриками: ${number(report.metrics_posts)} из ${number(report.posts)}`} />
          )}
        </Stack>
        {report.posts === 0 ? (
          <Typography color="text.secondary">Нет подтверждённых публикаций из LMS за выбранный период.</Typography>
        ) : report.metrics_posts === 0 ? (
          <Alert severity="info">
            {report.channel === 'telegram' || report.channel === 'zen'
              ? 'LMS пока не собирает статистику этой площадки.'
              : 'Статистика по этим публикациям ещё не получена.'}
          </Alert>
        ) : (
          <>
            {report.updated_at && <Typography variant="caption" color="text.secondary">
              Последнее обновление: {dateTime.format(new Date(report.updated_at))} (Иркутск)
            </Typography>}
            <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(150px, 100%), 1fr))', gap: 1 }}>
              {Object.entries(report.totals).map(([metric, values]) => (
                <Box key={metric} sx={{ p: 1, bgcolor: 'action.hover', borderRadius: 1 }}>
                  <Typography variant="body2">{metricNames[metric] ?? metric}</Typography>
                  <Typography variant="h6">{number(values.total)}</Typography>
                  <Typography variant="caption" color="text.secondary">По постам: {values.posts} из {report.posts}</Typography>
                </Box>
              ))}
            </Box>
            {report.suggestions.length > 0 && (
              <Stack spacing={1}>
                <Typography component="h4" variant="subtitle2">Что попробовать дальше</Typography>
                {report.suggestions.map((row) => (
                  <Alert key={row.dimension} severity="success">
                    Попробуйте ещё один пост: {dimensions[row.dimension].toLowerCase()} «{row.label}».
                    Типичный результат: {number(row.median!)} против {number(row.baseline)} в других группах этой площадки.
                    Измерено постов в группе: {row.measured_posts}.
                  </Alert>
                ))}
              </Stack>
            )}
            {!report.totals[report.primary_metric] && (
              <Typography variant="body2" color="text.secondary">Выбранная метрика недоступна на этой площадке.</Typography>
            )}
            {report.totals[report.primary_metric] && report.slices.length > 0 && (
              <Stack spacing={1}>
                <Typography component="h4" variant="subtitle2">
                  Жанры, рубрики и форматы · {metricNames[report.primary_metric]}
                </Typography>
                {report.slices.map((row) => (
                  <Stack key={`${row.dimension}:${row.label}`} direction={{ xs: 'column', sm: 'row' }}
                    justifyContent="space-between" sx={{ borderBottom: 1, borderColor: 'divider', pb: 0.5 }}>
                    <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
                      {dimensions[row.dimension]}: {row.label}
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      {row.median === null ? 'Нет замеров спустя 7 дней' : `Медиана: ${number(row.median)}`}
                      {' · '}замеры: {row.measured_posts} из {row.posts}
                    </Typography>
                  </Stack>
                ))}
              </Stack>
            )}
            {report.totals[report.primary_metric] && report.suggestions.length === 0 && (
              <Typography variant="body2" color="text.secondary">
                Пока нет уверенной подсказки: нужны хотя бы две сопоставимые группы на этой площадке, по три измеренных поста в каждой.
              </Typography>
            )}
          </>
        )}
      </Stack>
    </Paper>
  );
}

export default function SmmAnalyticsTab() {
  const [projects, setProjects] = useState<ProjectListItem[] | null>(null);
  const [projectCode, setProjectCode] = useState('');
  const [days, setDays] = useState(30);
  const [channel, setChannel] = useState('');
  const [metric, setMetric] = useState('auto');
  const [report, setReport] = useState<ProjectAnalytics | null>(null);
  const [projectsError, setProjectsError] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    listProjects().then((items) => {
      if (!active) return;
      setProjects(items);
      setProjectCode(items[0]?.code ?? '');
    }).catch((failure) => {
      if (active) setProjectsError(extractApiError(failure, 'Не удалось загрузить список проектов'));
    });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (!projectCode) return;
    let active = true;
    setReport(null);
    setError('');
    getProjectAnalytics(projectCode, days, metric).then((value) => {
      if (active) setReport(value);
    }).catch((failure) => {
      if (active) setError(extractApiError(failure, 'Не удалось загрузить аналитику'));
    });
    return () => { active = false; };
  }, [projectCode, days, metric]);

  return (
    <Stack spacing={2}>
      <Typography component="h2" variant="h6">Аналитика соцсетей</Typography>
      <Typography variant="body2" color="text.secondary">
        Сравнивайте рубрики и форматы внутри площадки. Период отбирает публикации из LMS;
        цифры относятся ко всему времени с момента выхода поста. Сумма охватов не равна числу уникальных людей.
      </Typography>
      {projectsError && <Alert severity="error">{projectsError}</Alert>}
      {!projects && !projectsError && <CircularProgress size={24} aria-label="Загрузка проектов" />}
      {projects?.length === 0 && <Alert severity="info">Нет доступных SMM-проектов.</Alert>}
      {!!projects?.length && (
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
          <TextField select size="small" label="Проект" value={projectCode} sx={{ minWidth: { sm: 180 } }}
            onChange={(e) => { setReport(null); setChannel(''); setProjectCode(e.target.value); }}>
            {projects.map((project) => <MenuItem key={project.code} value={project.code}>{project.name}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Период" value={days}
            onChange={(e) => { setReport(null); setDays(Number(e.target.value)); }}>
            {[7, 30, 90].map((period) => <MenuItem key={period} value={period}>{period} дней</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Площадка" value={channel} sx={{ minWidth: { sm: 155 } }}
            onChange={(e) => setChannel(e.target.value)}>
            <MenuItem value="">Все площадки</MenuItem>
            {Object.entries(channelNames).map(([key, name]) => <MenuItem key={key} value={key}>{name}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Метрика" value={metric} sx={{ minWidth: { sm: 145 } }}
            onChange={(e) => { setReport(null); setMetric(e.target.value); }}>
            <MenuItem value="auto">По умолчанию</MenuItem>
            {Object.entries(metricNames).map(([key, name]) => <MenuItem key={key} value={key}>{name}</MenuItem>)}
          </TextField>
        </Stack>
      )}
      {error && <Alert severity="error">{error}</Alert>}
      {projectCode && !report && !error && <CircularProgress size={24} aria-label="Загрузка статистики" />}
      {report?.limited && <Alert severity="warning">Показаны только 4 000 последних записей. Сократите период для полного отчёта.</Alert>}
      {report?.channels.filter((data) => !channel || data.channel === channel)
        .map((data) => <ChannelReport key={data.channel} report={data} />)}
      {report && <Typography variant="caption" color="text.secondary">
        Отчёт группирует историю по проекту и площадке. Если аккаунт менялся, старые записи не выделяются в отдельный аккаунт.
        Заявки и переходы по ссылкам в этот отчёт не входят.
      </Typography>}
    </Stack>
  );
}
