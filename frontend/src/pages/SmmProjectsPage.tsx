import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Placeholder from '@tiptap/extension-placeholder';
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  Checkbox,
  Chip,
  CircularProgress,
  Divider,
  Dialog,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  Switch,
  Tab,
  Tabs,
  TextField,
  Typography,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import Layout from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { hasPermission } from '../utils/permissions';
import { extractApiError } from '../utils/extractApiError';
import * as smm from '../services/smmProjectsApi';
import SmmAnalyticsTab from './SmmAnalyticsTab';

const VisualReferencePicker: React.FC<{
  projectCode: string;
  contentId: number;
  disabled: boolean;
  availableChannels: string[];
  onGenerate: (keys: string[], channels: string[]) => void;
}> = ({ projectCode, contentId, disabled, availableChannels, onGenerate }) => {
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [options, setOptions] = useState<smm.VisualReferenceOption[] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [targetChannels, setTargetChannels] = useState<string[]>(['instagram']);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ title: string; url: string } | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const previewUrl = useRef<string | null>(null);

  useEffect(() => {
    if (!expanded) return;
    let active = true;
    setLoading(true);
    setError(null);
    smm.listVisualReferenceOptions(projectCode, contentId)
      .then((result) => {
        if (!active) return;
        setOptions(result.options);
        setSelected(result.suggested_keys);
      })
      .catch((e) => {
        if (active) setError(extractApiError(e, 'Не удалось загрузить визуальные референсы'));
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [expanded, projectCode, contentId]);

  useEffect(() => () => {
    if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
  }, []);

  const showPreview = async (option: smm.VisualReferenceOption) => {
    setPreviewLoading(true);
    setError(null);
    try {
      const blob = await smm.loadVisualReferencePreview(option.preview_url);
      if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
      const url = URL.createObjectURL(blob);
      previewUrl.current = url;
      setPreview({ title: option.title, url });
    } catch (e) {
      setError(extractApiError(e, 'Не удалось открыть референс'));
    } finally {
      setPreviewLoading(false);
    }
  };

  const closePreview = () => {
    if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
    previewUrl.current = null;
    setPreview(null);
  };

  const toggle = (key: string) => setSelected((current) => (
    current.includes(key) ? current.filter((value) => value !== key) : [...current, key]
  ));
  const toggleTargetChannel = (channel: string) => setTargetChannels((current) => (
    current.includes(channel) ? current.filter((value) => value !== channel) : [...current, channel]
  ));

  const visualChannelOptions = [
    { key: 'instagram', label: 'Instagram · 4:5' },
    { key: 'vk', label: 'VK · 1:1' },
    { key: 'telegram', label: 'Telegram · 1:1' },
    { key: 'max', label: 'MAX · 1:1' },
  ].filter((channel) => availableChannels.includes(channel.key));

  return (
    <>
      <Accordion expanded={expanded} onChange={(_, value) => setExpanded(value)} disableGutters elevation={0} sx={{ mt: 1, border: '1px solid', borderColor: 'divider', borderRadius: '8px !important', '&:before': { display: 'none' } }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="body2">Референсы для визуала · {options === null ? 'автоматический набор' : `выбрано ${selected.length}`}</Typography>
        </AccordionSummary>
        <AccordionDetails>
          {loading && <CircularProgress size={20} />}
          {error && <Alert severity="error" sx={{ mb: 1 }}>{error}</Alert>}
          {!loading && options?.length === 0 && !error && (
            <Typography variant="body2" color="text.secondary">В проекте и архиве пока нет доступных изображений. Визуал будет создан без референсов.</Typography>
          )}
          <Stack spacing={0.5} sx={{ maxHeight: 360, overflowY: 'auto' }}>
            {(options || []).map((option) => (
              <Stack key={option.key} direction="row" alignItems="center" spacing={1}>
                <FormControlLabel
                  sx={{ flex: 1, m: 0 }}
                  control={<Checkbox size="small" checked={selected.includes(option.key)} onChange={() => toggle(option.key)} />}
                  label={<Box><Typography variant="body2">{option.title}</Typography><Typography variant="caption" color="text.secondary">{option.role_label} · {option.source === 'project_reference' ? 'этот проект' : 'архив публикаций'}</Typography></Box>}
                />
                <Button size="small" onClick={() => void showPreview(option)} disabled={previewLoading}>Предпросмотр</Button>
              </Stack>
            ))}
          </Stack>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
            Персонажи включаются только при явном выборе. Пустой набор отключает передачу изображений-референсов.
          </Typography>
          <Typography variant="body2" sx={{ mt: 2, mb: 0.5 }}>Площадки и формат изображения</Typography>
          <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
            {visualChannelOptions.map((channel) => (
              <Chip
                key={channel.key} size="small" clickable
                color={targetChannels.includes(channel.key) ? 'secondary' : 'default'}
                variant={targetChannels.includes(channel.key) ? 'filled' : 'outlined'}
                label={channel.label} onClick={() => toggleTargetChannel(channel.key)}
              />
            ))}
          </Stack>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5 }}>
            Создаётся отдельное изображение для каждой выбранной площадки. Квадрат — наш универсальный шаблон для VK, Telegram и MAX; это рекомендация оформления, не обязательное ограничение API.
          </Typography>
          <Button
            sx={{ mt: 1 }} size="small" variant="contained" disabled={disabled || loading || !targetChannels.length}
            startIcon={disabled ? <CircularProgress size={14} /> : undefined}
            onClick={() => onGenerate(selected, targetChannels)}
          >
            {disabled ? 'Генерация визуалов…' : `Создать визуалы · ${targetChannels.length} площадки`}
          </Button>
        </AccordionDetails>
      </Accordion>
      <Dialog open={Boolean(preview)} onClose={closePreview} maxWidth="md">
        <DialogTitle>{preview?.title || 'Предпросмотр референса'}</DialogTitle>
        <DialogContent>
          {preview && <Box component="img" src={preview.url} alt={preview.title} sx={{ display: 'block', maxWidth: 'min(80vw, 720px)', maxHeight: '75vh', objectFit: 'contain' }} />}
        </DialogContent>
      </Dialog>
    </>
  );
};

const readableSmmText = (raw: string | null | undefined, structured?: Record<string, unknown> | null): string => {
  const fallback = raw || '';
  let value: Record<string, any> | null = structured || null;
  if (!value && fallback.trim()) {
    try {
      const candidate = fallback.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '');
      const parsed = JSON.parse(candidate);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) value = parsed;
    } catch {
      return fallback;
    }
  }
  if (!value) return fallback;
  const content = value.content && typeof value.content === 'object' ? value.content : value;
  const parts: string[] = [];
  for (const key of ['title', 'hook', 'text', 'body', 'caption', 'description', 'content']) {
    const candidate = content[key];
    if (typeof candidate === 'string' && candidate.trim() && !parts.includes(candidate.trim())) parts.push(candidate.trim());
  }
  const cta = value.cta;
  if (typeof cta === 'string' && cta.trim() && !parts.includes(cta.trim())) parts.push(cta.trim());
  const hashtags = content.hashtags || value.hashtags;
  if (Array.isArray(hashtags) && hashtags.length) parts.push(hashtags.map((tag: unknown) => String(tag).startsWith('#') ? String(tag) : `#${tag}`).join(' '));
  return parts.join('\n\n') || fallback;
};

// ─── Новый материал ─────────────────────────────────────────────────────────

const NewContentTab: React.FC<{ projectCode: string; canGenerate: boolean; onGenerated: () => void }> = ({
  projectCode,
  canGenerate,
  onGenerated,
}) => {
  const [templates, setTemplates] = useState<smm.ContentTemplate[] | null>(null);
  const [selected, setSelected] = useState<smm.ContentTemplate | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<smm.GeneratedContent | null>(null);

  useEffect(() => {
    setSelected(null);
    setResult(null);
    smm.listTemplates(projectCode).then(setTemplates).catch(() => setTemplates([]));
  }, [projectCode]);

  const openTemplate = (tpl: smm.ContentTemplate) => {
    setSelected(tpl);
    setValues({});
    setResult(null);
    setError(null);
  };

  const submit = async () => {
    if (!selected) return;
    setLoading(true);
    setError(null);
    try {
      const content = await smm.generateContent(projectCode, selected.code, values);
      setResult(content);
      onGenerated();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    } finally {
      setLoading(false);
    }
  };

  if (!templates) return <CircularProgress size={24} />;

  if (!selected) {
    return (
      <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap>
        {templates.map((tpl) => (
          <Card key={tpl.code} sx={{ width: 220 }}>
            <CardActionArea onClick={() => openTemplate(tpl)} disabled={!canGenerate}>
              <CardContent>
                <Typography variant="subtitle1">{tpl.name}</Typography>
                {tpl.description && (
                  <Typography variant="body2" color="text.secondary">
                    {tpl.description}
                  </Typography>
                )}
              </CardContent>
            </CardActionArea>
          </Card>
        ))}
        {templates.length === 0 && <Alert severity="info">В проекте пока нет шаблонов.</Alert>}
      </Stack>
    );
  }

  return (
    <Stack spacing={2} sx={{ maxWidth: 560 }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between">
        <Typography variant="h6">{selected.name}</Typography>
        <Button size="small" onClick={() => setSelected(null)}>
          ← к шаблонам
        </Button>
      </Stack>
      {(selected.input_schema_json?.fields || []).map((field) => (
        <Box key={field.key}>
          {field.type === 'select' ? (
            <FormControl fullWidth size="small">
              <InputLabel id={`field-${field.key}`}>{field.label}</InputLabel>
              <Select
                labelId={`field-${field.key}`}
                label={field.label}
                value={values[field.key] || ''}
                onChange={(e) => setValues((v) => ({ ...v, [field.key]: e.target.value }))}
              >
                {(field.options || []).map((opt) => (
                  <MenuItem key={opt} value={opt}>
                    {opt}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          ) : (
            <TextField
              fullWidth
              size="small"
              label={field.label + (field.required ? ' *' : '')}
              value={values[field.key] || ''}
              onChange={(e) => setValues((v) => ({ ...v, [field.key]: e.target.value }))}
              multiline={field.key === 'topic' || field.key === 'facts'}
              minRows={field.key === 'topic' || field.key === 'facts' ? 2 : 1}
            />
          )}
        </Box>
      ))}
      {error && <Alert severity="error">{error}</Alert>}
      <Button variant="contained" onClick={submit} disabled={loading || !canGenerate}>
        {loading ? 'Генерация…' : 'Сгенерировать'}
      </Button>
      {result && (
        <Paper variant="outlined" sx={{ p: 2, whiteSpace: 'pre-wrap' }}>
          {readableSmmText(result.output_text, result.output_json)}
        </Paper>
      )}
    </Stack>
  );
};

// ─── Месячный контент-план ──────────────────────────────────────────────────

const PLAN_FORMATS = ['Пост-картинка', 'Карусель', 'Инфографика'];
const PLAN_GENRES = [
  'Экспертный', 'Образовательный', 'Интерактивный', 'Юмористический', 'История / закулисье',
  'Анонс / продающий', 'Размышления организаторов', 'Новости программирования и геймдева',
];
const PLAN_OBJECTIVES = [
  'Повысить вовлечённость и привести аудиторию к следующему действию',
  'Повысить узнаваемость проекта',
  'Привлечь участников к регистрации',
  'Объяснить проект и его механику новичкам',
  'Сформировать доверие у родителей и преподавателей',
  'Поддерживать активность и развитие сообщества',
  'Другая цель',
];
const PLAN_CHANNELS = ['vk', 'telegram', 'instagram', 'max'];

function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

const ContentPlanTab: React.FC<{ projectCode: string; canGenerate: boolean }> = ({ projectCode, canGenerate }) => {
  const today = new Date();
  const [dateFrom, setDateFrom] = useState(isoDate(new Date(today.getFullYear(), today.getMonth(), 1)));
  const [dateTo, setDateTo] = useState(isoDate(new Date(today.getFullYear(), today.getMonth() + 1, 0)));
  const [objective, setObjective] = useState(PLAN_OBJECTIVES[0]);
  const [customObjective, setCustomObjective] = useState('');
  const [audience, setAudience] = useState('');
  const [extraContext, setExtraContext] = useState('');
  const [newsItemsText, setNewsItemsText] = useState('');
  const [postsPerWeek, setPostsPerWeek] = useState(3);
  const [channels, setChannels] = useState<string[]>(['vk', 'telegram']);
  const [formats, setFormats] = useState<string[]>(PLAN_FORMATS);
  const [genres, setGenres] = useState<string[]>(PLAN_GENRES);
  const [plans, setPlans] = useState<smm.ContentPlan[]>([]);
  const [readiness, setReadiness] = useState<smm.ContentPlanReadiness | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reload = () => smm.listContentPlans(projectCode).then((r) => setPlans(r.items)).catch(() => setPlans([]));
  useEffect(() => {
    reload();
    smm.getContentPlanReadiness(projectCode).then(setReadiness).catch(() => setReadiness(null));
  }, [projectCode]);

  const toggle = (value: string, setter: React.Dispatch<React.SetStateAction<string[]>>) =>
    setter((current) => (current.includes(value) ? current.filter((v) => v !== value) : [...current, value]));

  const generate = async () => {
    if (!dateFrom || !dateTo || !formats.length) return;
    setBusy(true);
    setError(null);
    try {
      await smm.generateContentPlan(projectCode, {
        date_from: dateFrom,
        date_to: dateTo,
        objective: objective === 'Другая цель' ? customObjective.trim() : objective,
        audience,
        extra_context: extraContext,
        channels,
        formats,
        genres,
        news_items: newsItemsText.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean),
        posts_per_week: postsPerWeek,
      });
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Не удалось создать контент-план'));
    } finally {
      setBusy(false);
    }
  };

  const removePlan = async (id: number) => {
    if (!window.confirm('Удалить контент-план и связанные авто-черновики?')) return;
    setBusy(true);
    setError(null);
    try {
      await smm.deleteContentPlan(projectCode, id);
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Не удалось удалить контент-план'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={2}>
      <Paper variant="outlined" sx={{ p: 2 }}>
        <Stack spacing={1.5}>
          <Typography variant="subtitle1">Создать контент-план на период</Typography>
          <Typography variant="body2" color="text.secondary">
            Планировщик использует настройки проекта и активные записи из «Базы знаний», поэтому сначала добавьте туда факты, даты и ограничения.
          </Typography>
          {readiness && (
            <Alert severity={readiness.ai.configured ? 'success' : 'warning'}>
              <Stack spacing={0.5}>
                <Typography variant="body2" fontWeight={600}>
                  AI-модель: {readiness.ai.configured ? `${readiness.ai.provider} · ${readiness.ai.model}` : 'не настроена — будет использован резервный шаблон'}
                </Typography>
                <Typography variant="body2">
                  Контекст: {readiness.context.active_items} активных источников · {readiness.context.total_chars.toLocaleString('ru-RU')} знаков
                  {' · '}проекты-источники: {readiness.context.source_projects?.map((source) => source.name).join(', ') || 'текущий проект'}
                  {' · '}прошлые публикации: {readiness.publication_stats.total} (успешно {readiness.publication_stats.successful}, ошибок {readiness.publication_stats.failed})
                </Typography>
                {readiness.publication_stats.engagement_metrics_available ? (
                  <>
                    <Typography variant="caption">
                      Метрики ({readiness.publication_stats.metrics_publications} постов): {Object.entries(readiness.publication_stats.metrics_totals).filter(([key]) => (readiness.publication_stats.metrics_counts[key] || 0) > 0).map(([key, value]) => `${({ views: 'просмотры', reach: 'охват', likes: 'лайки', comments: 'комментарии', reposts: 'репосты', shares: 'пересылки', saved: 'сохранения' } as Record<string, string>)[key] || key} ${value.toLocaleString('ru-RU')} · доступно для ${readiness.publication_stats.metrics_counts[key]} пост.`).join(' · ')}
                    </Typography>
                    {readiness.publication_stats.performance_insights.by_channel_format.filter((row) => row.enough_data).sort((a, b) => b.engagement_rate - a.engagement_rate).slice(0, 3).map((row) => (
                      <Typography key={`${row.channel}-${row.format}`} variant="caption">
                        Срез: {row.channel} · {row.format} — {row.engagement_rate.toLocaleString('ru-RU')}% от {row.exposure_basis === 'reach' ? 'охвата' : 'просмотров'} ({row.sample_size} поста(ов)).
                      </Typography>
                    ))}
                    {readiness.publication_stats.performance_insights.by_channel_topic.filter((row) => row.enough_data).sort((a, b) => b.engagement_rate - a.engagement_rate).slice(0, 3).map((row) => (
                      <Typography key={`${row.channel}-${row.topic}`} variant="caption">
                        Тема/рубрика: {row.channel} · {row.topic} — {row.engagement_rate.toLocaleString('ru-RU')}% от {row.exposure_basis === 'reach' ? 'охвата' : 'просмотров'} ({row.sample_size} поста(ов)).
                      </Typography>
                    ))}
                    {readiness.publication_stats.performance_recommendations.length ? (
                      <Box sx={{ mt: 0.5 }}>
                        <Typography variant="caption" fontWeight={600}>Что попробовать в следующем плане</Typography>
                        {readiness.publication_stats.performance_recommendations.map((recommendation) => (
                          <Typography key={`${recommendation.channel}-${recommendation.dimension}-${recommendation.value}`} variant="caption" display="block">
                            {recommendation.action} Вовлечённость {recommendation.engagement_rate.toLocaleString('ru-RU')}% против медианы {recommendation.baseline_rate.toLocaleString('ru-RU')}% ({recommendation.sample_size} поста(ов); от {recommendation.exposure_basis === 'reach' ? 'охвата' : 'просмотров'}).
                          </Typography>
                        ))}
                        <Typography variant="caption" color="text.secondary" display="block">Это направление для небольшого теста, а не гарантия результата.</Typography>
                      </Box>
                    ) : readiness.publication_stats.performance_insights.by_channel_format.some((row) => row.enough_data) || readiness.publication_stats.performance_insights.by_channel_genre.some((row) => row.enough_data) || readiness.publication_stats.performance_insights.by_channel_topic.some((row) => row.enough_data) ? (
                      <Typography variant="caption" color="text.secondary">Пока нет заметного устойчивого преимущества одной темы, рубрики, формата или жанра. Сохраняйте разнообразие и продолжайте собирать данные.</Typography>
                    ) : null}
                  </>
                ) : readiness.publication_stats.total > 0 ? (
                  <Typography variant="caption">Показатели VK, MAX и Instagram обновляются раз в 6 часов, если их отдаёт API канала. Для сравнения форматов нужны просмотры или охват и хотя бы один показатель взаимодействий; уверенные срезы строятся от трёх постов.</Typography>
                ) : null}
              </Stack>
            </Alert>
          )}
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
            <TextField size="small" type="date" label="С" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} InputLabelProps={{ shrink: true }} fullWidth />
            <TextField size="small" type="date" label="По" value={dateTo} onChange={(e) => setDateTo(e.target.value)} InputLabelProps={{ shrink: true }} fullWidth />
            <TextField size="small" type="number" label="Постов в неделю" value={postsPerWeek} onChange={(e) => setPostsPerWeek(Math.max(1, Math.min(14, Number(e.target.value) || 1)))} sx={{ minWidth: 150 }} />
          </Stack>
          <FormControl size="small" fullWidth>
            <InputLabel id="content-plan-objective-label">Цель плана</InputLabel>
            <Select
              labelId="content-plan-objective-label"
              label="Цель плана"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
            >
              {PLAN_OBJECTIVES.map((item) => <MenuItem key={item} value={item}>{item}</MenuItem>)}
            </Select>
          </FormControl>
          {objective === 'Другая цель' && (
            <TextField
              size="small"
              label="Опишите цель"
              value={customObjective}
              onChange={(e) => setCustomObjective(e.target.value)}
              fullWidth
            />
          )}
          <TextField size="small" label="Аудитория" value={audience} onChange={(e) => setAudience(e.target.value)} placeholder="Например: подростки, родители, преподаватели" fullWidth />
          <TextField size="small" label="Разовый контекст для этого плана" helperText="Не сохраняется в базе проекта. Постоянные документы и референсы добавляются во вкладке «Контекст проекта»." value={extraContext} onChange={(e) => setExtraContext(e.target.value)} multiline minRows={2} fullWidth />
          <Box>
            <Typography variant="caption" color="text.secondary">Каналы</Typography>
            <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ mt: 0.5 }}>
              {PLAN_CHANNELS.map((channel) => <Chip key={channel} label={channel} clickable onClick={() => toggle(channel, setChannels)} color={channels.includes(channel) ? 'secondary' : 'default'} variant={channels.includes(channel) ? 'filled' : 'outlined'} />)}
            </Stack>
          </Box>
          <Box>
            <Typography variant="caption" color="text.secondary">Форматы</Typography>
            <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ mt: 0.5 }}>
              {PLAN_FORMATS.map((formatName) => <Chip key={formatName} label={formatName} clickable onClick={() => toggle(formatName, setFormats)} color={formats.includes(formatName) ? 'secondary' : 'default'} variant={formats.includes(formatName) ? 'filled' : 'outlined'} />)}
            </Stack>
          </Box>
          <Box>
            <Typography variant="caption" color="text.secondary">Жанры публикаций</Typography>
            <Typography variant="caption" display="block" color="text.secondary">
              Планировщик будет чередовать подачу: от юмористической до экспертной.
            </Typography>
            <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap sx={{ mt: 0.5 }}>
              {PLAN_GENRES.map((genre) => <Chip key={genre} label={genre} clickable onClick={() => toggle(genre, setGenres)} color={genres.includes(genre) ? 'secondary' : 'default'} variant={genres.includes(genre) ? 'filled' : 'outlined'} />)}
            </Stack>
          </Box>
          {genres.includes('Новости программирования и геймдева') && (
            <TextField
              size="small"
              label="Новости для жанра «Новости программирования и геймдева»"
              helperText="Вставьте реальные новости по одной, разделяя пустой строкой — планировщик не ищет новости сам и не придумывает их. Сколько новостей вставите, столько публикаций этого жанра и создастся."
              value={newsItemsText}
              onChange={(e) => setNewsItemsText(e.target.value)}
              multiline
              minRows={3}
              fullWidth
            />
          )}
          {error && <Alert severity="error">{error}</Alert>}
          <Button variant="contained" onClick={generate} disabled={busy || !canGenerate || !dateFrom || !dateTo || !formats.length || !genres.length || (objective === 'Другая цель' && !customObjective.trim())}>
            {busy ? 'Планируем…' : 'Создать контент-план'}
          </Button>
        </Stack>
      </Paper>
      {plans.map((plan) => (
        <Paper key={plan.id} variant="outlined" sx={{ p: 2, overflowX: 'auto' }}>
          <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1} sx={{ mb: 1 }}>
            <Box>
              <Typography variant="subtitle1">{plan.name}</Typography>
              <Typography variant="caption" color="text.secondary">{plan.items.length} публикаций · {plan.posts_per_week} в неделю</Typography>
              {plan.genres?.length ? <Typography variant="caption" display="block" color="text.secondary">Жанры: {plan.genres.join(' · ')}</Typography> : null}
            </Box>
            <Stack direction="row" spacing={1} alignItems="center">
              <Button size="small" color="error" onClick={() => removePlan(plan.id)} disabled={busy}>Удалить</Button>
            </Stack>
          </Stack>
          <Stack spacing={1} sx={{ minWidth: 860 }}>
            {plan.items.map((item) => (
              <Box key={item.id} sx={{ display: 'grid', gridTemplateColumns: '100px 180px minmax(240px, 1fr) minmax(220px, 1fr) 170px', gap: 1, alignItems: 'start', borderTop: '1px solid', borderColor: 'divider', pt: 1 }}>
                <Typography variant="body2" fontWeight={600}>{new Date(`${item.publish_date}T12:00:00`).toLocaleDateString('ru-RU', { day: '2-digit', month: 'short' })}</Typography>
                <Typography variant="body2"><b>{item.rubric || 'Без рубрики'}</b><br />{item.title}</Typography>
                <Typography variant="body2" color="text.secondary">{item.brief || '—'}</Typography>
                <Typography variant="body2" color="text.secondary">{item.retention_mechanic || '—'}</Typography>
                <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
                  <Chip size="small" label={item.content_format} />
                  {item.genre && <Chip size="small" color="secondary" variant="outlined" label={item.genre} />}
                  {item.channel && <Chip size="small" variant="outlined" label={item.channel} />}
                </Stack>
              </Box>
            ))}
          </Stack>
        </Paper>
      ))}
      {!plans.length && <Alert severity="info">Контент-планов пока нет. Создайте первый на 4 недели.</Alert>}
    </Stack>
  );
};

// ─── Черновики ──────────────────────────────────────────────────────────────

const DraftsTab: React.FC<{ projectCode: string; canGenerate: boolean; canManage: boolean; canPublish: boolean; reloadKey: number }> = ({
  projectCode,
  canGenerate,
  canManage,
  canPublish,
  reloadKey,
}) => {
  const [items, setItems] = useState<smm.GeneratedContent[] | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [imageErrors, setImageErrors] = useState<Record<number, string>>({});
  const [publishChannels, setPublishChannels] = useState<smm.ChannelStatus[]>([]);
  const [selectedChannels, setSelectedChannels] = useState<Record<number, string[]>>({});
  const [scheduleAt, setScheduleAt] = useState<Record<number, string>>({});
  const [assetsByContent, setAssetsByContent] = useState<Record<number, smm.GeneratedAsset[]>>({});
  const [publications, setPublications] = useState<Record<number, smm.Publication[]>>({});
  const [hiddenScheduledCount, setHiddenScheduledCount] = useState(0);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editText, setEditText] = useState('');
  const [textReviews, setTextReviews] = useState<Record<number, smm.ContentTextReview>>({});

  const stageLabel = (item: smm.GeneratedContent) => {
    const mediaStatus = item.input_json?.media_status;
    if (mediaStatus === 'error') return 'Медиа требует внимания';
    if (item.status === 'approved') return 'Одобрен';
    if (item.status === 'archived') return 'Архивирован';
    if (mediaStatus === 'ready' || mediaStatus === 'generated') return 'Готов к проверке';
    return 'Черновик создан';
  };

  const reload = () =>
    Promise.all([smm.listContent(projectCode), smm.listContentPlans(projectCode)])
      .then(async ([contentResponse, plansResponse]) => {
        // Build the queue order from the plan itself. This also fixes older
        // drafts where plan_item_id/input_json was not populated correctly.
        const planOrder = new Map<number, { date: string; position: number }>();
        plansResponse.items.forEach((plan) => {
          plan.items.forEach((planItem) => {
            if (planItem.generated_content_id != null) {
              planOrder.set(planItem.generated_content_id, {
                date: planItem.publish_date,
                position: planItem.position,
              });
            }
          });
        });

        const orderedItems = [...contentResponse.items].sort((a, b) => {
          const aPlan = planOrder.get(a.id);
          const bPlan = planOrder.get(b.id);
          if (aPlan && bPlan) return aPlan.date.localeCompare(bPlan.date) || aPlan.position - bPlan.position || a.id - b.id;
          if (aPlan && !bPlan) return -1;
          if (!aPlan && bPlan) return 1;

          // Fallback for standalone/legacy drafts.
          const aDate = typeof a.input_json?.publish_date === 'string' ? a.input_json.publish_date : null;
          const bDate = typeof b.input_json?.publish_date === 'string' ? b.input_json.publish_date : null;
          if (aDate && bDate && aDate !== bDate) return aDate.localeCompare(bDate);
          if (aDate && !bDate) return -1;
          if (!aDate && bDate) return 1;
          return a.id - b.id;
        });
        const publicationEntries = await Promise.all(
          orderedItems.map(async (item) => [item.id, await smm.listPublications(item.id)] as const)
        );
        const activePublicationIds = new Set(
          publicationEntries
            // A content item must leave the drafts queue as soon as it is
            // approved, scheduled, being published, or already published.
            // Keep error/cancelled publications visible so they can be retried
            // or edited by the content manager.
            .filter(([, rows]) => rows.some((row) => ['approved', 'scheduled', 'publishing', 'success', 'feed_ready'].includes(row.status)))
            .map(([id]) => id)
        );
        const visibleItems = orderedItems.filter((item) => !activePublicationIds.has(item.id));
        setHiddenScheduledCount(orderedItems.length - visibleItems.length);
        setItems(visibleItems);
        setPublications(Object.fromEntries(publicationEntries));
        const generated = await Promise.all(visibleItems.map(async (item) => [item.id, await smm.listContentAssets(item.id)] as const));
        setAssetsByContent(Object.fromEntries(generated));
      })
      .catch(() => setItems([]));

  useEffect(() => {
    reload();
    smm.listChannels(projectCode).then(setPublishChannels).catch(() => setPublishChannels([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectCode, reloadKey]);

  const renderImage = async (id: number, visualReferenceKeys: string[], targetChannels: string[]) => {
    setBusyId(id);
    setError(null);
    setImageErrors((current) => ({ ...current, [id]: '' }));
    try {
      await smm.renderContentImage(id, undefined, visualReferenceKeys, targetChannels);
      const assets = await smm.listContentAssets(id);
      setAssetsByContent((a) => ({ ...a, [id]: assets }));
    } catch (e) {
      const message = extractApiError(e, 'Ошибка генерации визуала');
      setImageErrors((current) => ({ ...current, [id]: message }));
      setError(message);
    } finally {
      setBusyId(null);
    }
  };

  const runTransform = async (id: number, action: smm.TransformAction) => {
    setBusyId(id);
    setError(null);
    try {
      await smm.transformContent(id, action);
      setTextReviews((current) => {
        const next = { ...current };
        delete next[id];
        return next;
      });
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    } finally {
      setBusyId(null);
    }
  };

  const createChannelVariant = async (id: number, channel: string) => {
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      const variant = await smm.createContentVariant(id, channel);
      setNotice(`Создан отдельный черновик для ${channel}: «${variant.title || `#${variant.id}`}».`);
      await reload();
    } catch (e) {
      setError(extractApiError(e, `Не удалось подготовить вариант для ${channel}`));
    } finally {
      setBusyId(null);
    }
  };

  const reviewText = async (id: number) => {
    setBusyId(id);
    setError(null);
    try {
      const review = await smm.reviewContentText(id);
      setTextReviews((current) => ({ ...current, [id]: review }));
    } catch (e) {
      setError(extractApiError(e, 'Не удалось проверить текст'));
    } finally {
      setBusyId(null);
    }
  };

  const improveFromReview = async (id: number) => {
    const review = textReviews[id];
    if (!review) return;
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      const revised = await smm.improveContentFromReview(id, review);
      setTextReviews((current) => {
        const next = { ...current };
        delete next[id];
        return next;
      });
      let reviewNotice = '';
      try {
        const revisedReview = await smm.reviewContentText(revised.id);
        setTextReviews((current) => ({ ...current, [revised.id]: revisedReview }));
        reviewNotice = revisedReview.status === 'ok'
          ? ' Автопроверка новой версии не нашла замечаний.'
          : ' Новая версия автоматически проверена — посмотрите замечания в её карточке.';
      } catch {
        reviewNotice = ' Автоматическая проверка новой версии не завершилась; её можно проверить вручную.';
      }
      setNotice(`Создана новая версия черновика${revised.title ? ` «${revised.title}»` : ''}. Исходный текст сохранён.${reviewNotice}`);
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Не удалось создать улучшенную версию'));
    } finally {
      setBusyId(null);
    }
  };

  const setStatus = async (id: number, status: 'approved' | 'archived') => {
    if (status === 'approved') await smm.approveContent(id);
    else await smm.updateContent(id, { status });
    await reload();
  };

  const startEditing = (item: smm.GeneratedContent) => {
    setEditingId(item.id);
    setEditText(item.output_text || '');
    setTextReviews((current) => {
      const next = { ...current };
      delete next[item.id];
      return next;
    });
    setError(null);
  };

  const cancelEditing = () => {
    setEditingId(null);
    setEditText('');
  };

  const saveEditing = async (id: number) => {
    if (!editText.trim()) {
      setError('Текст публикации не может быть пустым');
      return;
    }
    setBusyId(id);
    setError(null);
    try {
      await smm.updateContent(id, { output_text: editText, status: 'draft' });
      setTextReviews((current) => {
        const next = { ...current };
        delete next[id];
        return next;
      });
      cancelEditing();
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Не удалось сохранить текст'));
    } finally {
      setBusyId(null);
    }
  };

  const removeDraft = async (id: number) => {
    if (!window.confirm('Удалить этот черновик и его визуалы?')) return;
    setBusyId(id);
    setError(null);
    try {
      await smm.deleteContent(id);
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Не удалось удалить черновик'));
    } finally {
      setBusyId(null);
    }
  };

  const removeDraftImage = async (contentId: number, assetId: number) => {
    if (!window.confirm('Удалить это изображение? Черновик и его текст останутся.')) return;
    setBusyId(contentId);
    setError(null);
    try {
      await smm.deleteContentAsset(contentId, assetId);
      const assets = await smm.listContentAssets(contentId);
      setAssetsByContent((current) => ({ ...current, [contentId]: assets }));
    } catch (e) {
      setError(extractApiError(e, 'Не удалось удалить изображение'));
    } finally {
      setBusyId(null);
    }
  };

  const downloadVkPack = async (id: number) => {
    setBusyId(id);
    setError(null);
    try {
      const blob = await smm.downloadVkPack(id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `vk_pack_${id}.zip`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(extractApiError(e, 'Не удалось скачать пакет VK'));
    } finally {
      setBusyId(null);
    }
  };

  const downloadAsset = async (asset: smm.GeneratedAsset) => {
    setBusyId(asset.content_id);
    setError(null);
    try {
      const blob = asset.storage_key ? await smm.downloadContentAsset(asset.id) : null;
      const url = blob ? URL.createObjectURL(blob) : asset.url;
      if (!url) throw new Error('Файл изображения недоступен');
      const link = document.createElement('a');
      link.href = url;
      link.download = `smm_${asset.content_id}_${asset.id}.png`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      if (blob) URL.revokeObjectURL(url);
    } catch (e) {
      setError(extractApiError(e, 'Не удалось скачать изображение'));
    } finally {
      setBusyId(null);
    }
  };

  // Немедленная публикация исполняется фоновой задачей (dramatiq), поэтому
  // ответ publish-bundle приходит со status=approved, когда работа ещё не
  // началась — опрашиваем публикации, пока они не дойдут до success/error,
  // иначе UI выглядит так, будто "ничего не произошло".
  const pollUntilSettled = async (id: number, pendingIds: number[]) => {
    for (let attempt = 0; attempt < 15 && pendingIds.length; attempt += 1) {
      await new Promise((r) => setTimeout(r, 1500));
      const rows = await smm.listPublications(id);
      setPublications((r) => ({ ...r, [id]: rows }));
      pendingIds = rows.filter((row) => !['success', 'error', 'cancelled'].includes(row.status)).map((row) => row.id);
    }
  };

  const runPublish = async (id: number) => {
    const channels = selectedChannels[id] || [];
    if (!channels.length) return;
    setBusyId(id);
    setError(null);
    try {
      const assets = assetsByContent[id] || [];
      const channelAsset = (channel: string) => {
        const targeted = assets.find((asset) => {
          const format = asset.meta?.visual_format as { target_channel?: string } | undefined;
          return format?.target_channel === channel;
        });
        if (targeted) return targeted.id;
        const generic = assets.filter((asset) => {
          const format = asset.meta?.visual_format as { target_channel?: string | null } | undefined;
          return !format?.target_channel;
        });
        if (generic.length) return generic.find((asset) => asset.is_selected)?.id || generic[0].id;
        return null;
      };
      const rows = await smm.publishBundle(
        id,
        channels.map((channel) => ({
          channel,
          content_id: id,
          // VK remains text-only in the direct pipeline; other channels use
          // their channel-specific visual, then fall back to a generic one.
          asset_id: channel === 'vk' ? null : channelAsset(channel),
        })),
        scheduleAt[id] ? new Date(scheduleAt[id]).toISOString() : null
      );
      setPublications((r) => ({ ...r, [id]: rows }));
      const pendingIds = rows.filter((row) => !['success', 'error', 'cancelled'].includes(row.status)).map((row) => row.id);
      if (pendingIds.length) await pollUntilSettled(id, pendingIds);
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    } finally {
      setBusyId(null);
    }
  };

  if (!items) return <CircularProgress size={24} />;
  if (items.length === 0) {
    return (
      <Alert severity="info">
        {hiddenScheduledCount
          ? 'Все одобренные материалы уже запланированы и находятся во вкладке «Запланированные».'
          : 'Пока нет черновиков — создайте материал на вкладке «Новый материал».'}
      </Alert>
    );
  }

  return (
    <Stack spacing={2}>
      {error && <Alert severity="error">{error}</Alert>}
      {notice && <Alert severity="success">{notice}</Alert>}
      {items.map((item) => (
        <Paper key={item.id} variant="outlined" sx={{ p: 2 }}>
          {/** Карусель и инфографика публикуются изображениями; текст ниже нужен только для обычных постов. */}
          {(() => {
            const contentFormat = String(item.input_json?.content_format || '').toLowerCase();
            const isImageOnly = ['карусел', 'carousel', 'инфограф', 'infographic'].some((marker) => contentFormat.includes(marker));
            const isCarousel = contentFormat.includes('карусел') || contentFormat.includes('carousel');
            const assetCount = assetsByContent[item.id]?.length || 0;
            return (
              <>
          <Stack direction="row" justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" gap={1}>
            <Stack direction="row" spacing={1} alignItems="center">
              <Typography variant="subtitle1">{item.title || `#${item.id}`}</Typography>
              {item.channel && <Chip size="small" variant="outlined" label={item.channel} />}
              {item.auto_generated && <Chip size="small" color="info" label="авто" />}
            </Stack>
            <Chip
              size="small"
              label={stageLabel(item)}
              color={item.status === 'approved' ? 'success' : item.status === 'archived' ? 'default' : item.input_json?.media_status === 'error' ? 'error' : 'warning'}
            />
          </Stack>
          {!isImageOnly && editingId === item.id && (
            <TextField
              fullWidth
              multiline
              minRows={8}
              value={editText}
              onChange={(e) => setEditText(e.target.value)}
              sx={{ mt: 1 }}
              label="Текст публикации"
            />
          )}
          {!isImageOnly && editingId !== item.id && (
            <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', mt: 1 }}>
              {readableSmmText(item.output_text, item.output_json)}
            </Typography>
          )}
          {!isImageOnly && editingId !== item.id && (
            <Accordion disableGutters elevation={0} sx={{ mt: 1, border: '1px solid', borderColor: 'divider', borderRadius: '8px !important', '&:before': { display: 'none' } }}>
              <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                <Typography variant="body2">Предпросмотр и текст по площадкам</Typography>
              </AccordionSummary>
              <AccordionDetails>
                <Stack direction="row" spacing={1.5} flexWrap="wrap" useFlexGap>
                  {smm.VARIANT_CHANNELS.map((channel) => {
                    const variant = items.find((candidate) => candidate.parent_content_id === item.id && candidate.channel === channel);
                    const assets = assetsByContent[item.id] || [];
                    const channelAsset = assets.find((asset) => {
                      const format = asset.meta?.visual_format as { target_channel?: string } | undefined;
                      return format?.target_channel === channel;
                    }) || assets.find((asset) => {
                      const format = asset.meta?.visual_format as { target_channel?: string | null } | undefined;
                      return !format?.target_channel && asset.is_selected;
                    }) || assets.find((asset) => {
                      const format = asset.meta?.visual_format as { target_channel?: string | null } | undefined;
                      return !format?.target_channel;
                    });
                    return (
                      <Paper key={channel} variant="outlined" sx={{ p: 1.5, width: { xs: '100%', sm: 300 }, alignSelf: 'flex-start' }}>
                        <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1}>
                          <Chip size="small" label={channel} />
                          {variant && <Chip size="small" color="success" variant="outlined" label="Отдельный текст" />}
                        </Stack>
                        <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
                          {variant ? 'Вариант для этой площадки' : 'Пока используется исходный текст'}
                        </Typography>
                        {channelAsset?.url && (
                          <Box component="img" src={channelAsset.url} alt={`Визуал ${channel}`} sx={{ display: 'block', mt: 1, width: '100%', maxHeight: 220, objectFit: 'contain', bgcolor: 'action.hover', borderRadius: 1 }} />
                        )}
                        <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', mt: 0.75, maxHeight: 260, overflow: 'auto' }}>
                          {readableSmmText(variant?.output_text || item.output_text, variant?.output_json || item.output_json)}
                        </Typography>
                        {channel === 'vk' && (
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
                            Во VK текст публикуется автоматически; изображение прикрепляется вручную.
                          </Typography>
                        )}
                        {canGenerate && !variant && !item.parent_content_id && (
                          <Button size="small" sx={{ mt: 1 }} variant="outlined" onClick={() => void createChannelVariant(item.id, channel)} disabled={busyId === item.id}>
                            {busyId === item.id ? 'Готовлю…' : `Создать текст для ${channel}`}
                          </Button>
                        )}
                      </Paper>
                    );
                  })}
                </Stack>
              </AccordionDetails>
            </Accordion>
          )}
          {textReviews[item.id] && (
            <Alert severity={textReviews[item.id].status === 'ok' ? 'success' : 'warning'} sx={{ mt: 1 }}>
              <Typography variant="body2" fontWeight={600}>{textReviews[item.id].summary}</Typography>
              {!!textReviews[item.id].issues.length && (
                <Box component="ul" sx={{ my: 0.5, pl: 2.5 }}>
                  {textReviews[item.id].issues.map((issue, index) => <li key={`issue-${index}`}><Typography variant="body2">{issue}</Typography></li>)}
                </Box>
              )}
              {!!textReviews[item.id].suggestions.length && (
                <Box component="ul" sx={{ my: 0.5, pl: 2.5 }}>
                  {textReviews[item.id].suggestions.map((suggestion, index) => <li key={`suggestion-${index}`}><Typography variant="body2">{suggestion}</Typography></li>)}
                </Box>
              )}
              <Typography variant="caption">Проверка справочная: текст не изменён.</Typography>
              {textReviews[item.id].status === 'needs_review' && canGenerate && (
                <Button size="small" sx={{ mt: 0.75 }} variant="outlined" onClick={() => void improveFromReview(item.id)} disabled={busyId === item.id}>
                  {busyId === item.id ? 'Создаю новую версию…' : 'Создать улучшенную версию'}
                </Button>
              )}
            </Alert>
          )}
          {item.input_json?.media_error && (
            <Alert severity="warning" sx={{ mt: 1 }}>
              Текст создан, но медиа не готово: {String(item.input_json.media_error)}. Можно повторить генерацию визуала ниже.
            </Alert>
          )}
          {isCarousel && assetCount < 5 && (
            <Alert severity="warning" sx={{ mt: 1 }}>
              Для карусели нужно минимум 5 изображений. Сейчас готово: {assetCount}.
            </Alert>
          )}
          {canGenerate && (
            <Box sx={{ mt: 1, p: 1, border: '1px solid', borderColor: 'divider', borderRadius: 1.5, bgcolor: 'action.hover' }}>
              <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 0.75 }}>
                Редактирование текста
              </Typography>
              <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                {(Object.keys(smm.TRANSFORM_ACTION_LABELS) as smm.TransformAction[]).map((action) => (
                  <Chip
                    key={action}
                    size="small"
                    variant="outlined"
                    clickable
                    disabled={busyId === item.id}
                    sx={{ bgcolor: 'background.paper' }}
                    label={smm.TRANSFORM_ACTION_LABELS[action]}
                    onClick={() => runTransform(item.id, action)}
                  />
                ))}
              </Stack>
              <Button size="small" sx={{ mt: 1 }} variant="outlined" onClick={() => void reviewText(item.id)} disabled={busyId === item.id || editingId === item.id}>
                {busyId === item.id ? 'Проверяю текст…' : 'Проверить голос и факты'}
              </Button>
            </Box>
          )}
          {canGenerate && (
            <VisualReferencePicker
              projectCode={projectCode}
              contentId={item.id}
              disabled={busyId === item.id}
              availableChannels={smm.ALL_CHANNELS.filter((channel) => channel !== 'zen')}
              onGenerate={(keys, channels) => void renderImage(item.id, keys, channels)}
            />
          )}
          {imageErrors[item.id] && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {imageErrors[item.id]}
            </Alert>
          )}
          {assetsByContent[item.id]?.map((asset) => (
            <Box key={asset.id} sx={{ mt: 1 }}>
              {asset.url ? (
                <img src={asset.url} alt={asset.prompt || 'визуал'} style={{ maxWidth: '100%', maxHeight: 240, borderRadius: 4 }} />
              ) : (
                <Typography variant="caption" color="text.secondary">
                  Визуал сохранён (storage_key: {asset.storage_key})
                </Typography>
              )}
              {(() => {
                const format = asset.meta?.visual_format as { label?: string; aspect_ratio?: string; dimensions?: string } | undefined;
                if (!format) return null;
                return <Chip size="small" sx={{ mt: 0.5 }} label={`${format.label || format.aspect_ratio || 'Универсальный'} · целевой размер ${format.dimensions || 'по профилю'}`} />;
              })()}
              {(() => {
                const quality = asset.meta?.visual_quality_check as { review?: string; review_status?: string; ratio_ok?: boolean; ratio?: number; width?: number; height?: number; source_width?: number; source_height?: number; crop_policy?: string } | undefined;
                const format = asset.meta?.visual_format as { aspect_ratio?: string } | undefined;
                if (!quality) return null;
                return (
                  <Typography variant="caption" color={quality.review_status === 'reviewed' && quality.review && !/согласованно/i.test(quality.review) ? 'warning.main' : 'text.secondary'} sx={{ display: 'block', mt: 0.5 }}>
                    Проверка визуала: {quality.ratio_ok ? `формат ${format?.aspect_ratio || 'по профилю'}` : 'проверьте пропорции'}{quality.width && quality.height ? ` · файл ${quality.width}×${quality.height}` : ''}{quality.crop_policy === 'preserve_full_frame_with_blurred_fill' ? ` · исходный кадр сохранён целиком${quality.source_width && quality.source_height ? ` (${quality.source_width}×${quality.source_height})` : ''}` : ''}{quality.review ? ` · ${quality.review}` : ''}
                  </Typography>
                );
              })()}
              {!isCarousel && (asset.meta?.visual_format as { target_channel?: string } | undefined)?.target_channel === 'vk' && (
                <Button size="small" sx={{ mt: 0.5 }} onClick={() => void downloadAsset(asset)} disabled={busyId === item.id}>
                  Скачать изображение для ручной загрузки в VK
                </Button>
              )}
              {(() => {
                const usage = asset.meta?.visual_references as {
                  references?: Array<{ title?: string; role_label?: string }>;
                  retried_with_one_reference?: boolean;
                } | undefined;
                if (!usage) return null;
                const references = usage.references || [];
                return (
                  <Box sx={{ mt: 0.5 }}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                      {references.length
                        ? `Референсы генерации: ${references.length}`
                        : 'Генерация без визуальных референсов'}
                      {usage.retried_with_one_reference ? ' · повтор с одним референсом' : ''}
                    </Typography>
                    {references.map((reference, index) => (
                      <Typography key={`${reference.title || 'reference'}-${index}`} variant="caption" color="text.secondary" sx={{ display: 'block', ml: 1 }}>
                        · {reference.role_label || 'Визуальный ориентир'}: {reference.title || 'Без названия'}
                      </Typography>
                    ))}
                  </Box>
                );
              })()}
              {canManage && item.status === 'draft' && (
                <Button size="small" color="error" onClick={() => void removeDraftImage(item.id, asset.id)} disabled={busyId === item.id}>
                  Удалить картинку
                </Button>
              )}
            </Box>
          ))}
          {canManage && (
            <Box sx={{ mt: 1, p: 1, borderTop: '1px solid', borderColor: 'divider' }}>
              <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 0.5 }}>
                Статус и файлы
              </Typography>
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
              <>
                {!isImageOnly && editingId !== item.id && (
                  <Button size="small" variant="outlined" onClick={() => startEditing(item)} disabled={busyId === item.id}>
                    Редактировать текст
                  </Button>
                )}
                {!isImageOnly && editingId === item.id && (
                  <>
                    <Button size="small" variant="contained" onClick={() => void saveEditing(item.id)} disabled={busyId === item.id}>
                      Сохранить текст
                    </Button>
                    <Button size="small" onClick={cancelEditing} disabled={busyId === item.id}>
                      Отмена
                    </Button>
                  </>
                )}
                <Button size="small" onClick={() => setStatus(item.id, 'approved')} disabled={item.status === 'approved' || editingId === item.id}>
                  Одобрить
                </Button>
                <Button size="small" onClick={() => setStatus(item.id, 'archived')} disabled={item.status === 'archived'}>
                  Архивировать
                </Button>
                <Button size="small" color="error" onClick={() => removeDraft(item.id)} disabled={busyId === item.id}>
                  Удалить
                </Button>
                {isCarousel && (
                  <Button size="small" variant="outlined" onClick={() => downloadVkPack(item.id)} disabled={busyId === item.id}>
                    Скачать ZIP для VK
                  </Button>
                )}
              </>
              </Stack>
            </Box>
          )}
          {canPublish && (
            <Stack direction="row" spacing={1} sx={{ mt: 1 }} alignItems="center" flexWrap="wrap" useFlexGap>
              <Select
                multiple
                size="small"
                displayEmpty
                value={selectedChannels[item.id] || []}
                onChange={(e) =>
                  setSelectedChannels((v) => ({
                    ...v,
                    [item.id]: typeof e.target.value === 'string' ? e.target.value.split(',') : e.target.value,
                  }))
                }
                renderValue={(selected) => ((selected as string[]).length ? (selected as string[]).join(', ') : 'Куда опубликовать')}
                sx={{ minWidth: 210 }}
              >
                {publishChannels.map((ch) => (
                  <MenuItem key={ch.channel} value={ch.channel} disabled={!ch.verified}>
                    {ch.channel}
                    {!ch.configured ? ' (не настроен)' : !ch.verified ? ' (не проверен)' : ''}
                  </MenuItem>
                ))}
              </Select>
              {(selectedChannels[item.id] || []).includes('vk') && (
                <Typography variant="caption" color="text.secondary">
                  Во VK автоматически отправится текст. Скачайте визуал выше и добавьте его к записи вручную.
                </Typography>
              )}
              <TextField
                size="small"
                type="datetime-local"
                label="Запланировать на"
                value={scheduleAt[item.id] || ''}
                onChange={(e) => setScheduleAt((v) => ({ ...v, [item.id]: e.target.value }))}
                InputLabelProps={{ shrink: true }}
              />
              <Button
                size="small"
                color="secondary"
                variant="contained"
                disabled={!(selectedChannels[item.id] || []).length || item.status !== 'approved' || busyId === item.id || (isCarousel && assetCount < 5)}
                onClick={() => runPublish(item.id)}
              >
                {scheduleAt[item.id] ? 'Запланировать' : 'Опубликовать сейчас'}
              </Button>
            </Stack>
          )}
          {publications[item.id]?.length > 0 && (
            <Stack spacing={0.5} sx={{ mt: 1 }}>
              {publications[item.id].map((p) => {
                const label =
                  p.status === 'feed_ready'
                    ? `${p.channel}: Добавлено в RSS — ожидает импорта Дзена`
                    : p.status === 'success'
                    ? `${p.channel}: Опубликовано ✓`
                    : p.status === 'error'
                    ? `${p.channel}: Ошибка — ${p.last_error || 'см. детали'}`
                    : p.status === 'scheduled'
                    ? `${p.channel}: Запланировано`
                    : `${p.channel}: Публикация…`;
                return (
                  <Alert key={p.id} severity={p.status === 'success' ? 'success' : p.status === 'error' ? 'error' : 'info'}>
                    {label}
                    {p.external_url ? ` — ${p.external_url}` : ''}
                  </Alert>
                );
              })}
            </Stack>
          )}
              </>
            );
          })()}
        </Paper>
      ))}
    </Stack>
  );
};

// ─── База знаний ────────────────────────────────────────────────────────────

const KnowledgeTab: React.FC<{ projectCode: string; canManage: boolean }> = ({ projectCode, canManage }) => {
  const [items, setItems] = useState<smm.KnowledgeItem[] | null>(null);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [reindexResult, setReindexResult] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const reload = () => smm.listKnowledge(projectCode).then((r) => setItems(r.items)).catch(() => setItems([]));

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectCode]);

  const add = async () => {
    if (!title.trim() || !content.trim()) return;
    setError(null);
    try {
      await smm.createKnowledge(projectCode, { title, content });
      setTitle('');
      setContent('');
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    }
  };

  const remove = async (id: number) => {
    await smm.deleteKnowledge(projectCode, id);
    await reload();
  };

  const setVisualRole = async (item: smm.KnowledgeItem, role: 'style' | 'character' | 'composition' | 'example' | 'other') => {
    setError(null);
    try {
      await smm.updateKnowledge(projectCode, item.id, { visual_role: role });
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Не удалось изменить назначение референса'));
    }
  };

  const reindex = async () => {
    setReindexResult(null);
    try {
      const r = await smm.reindexKnowledge(projectCode);
      setReindexResult(`Переиндексировано: ${r.indexed} (${r.backend}${r.reason ? ', ' + r.reason : ''})`);
    } catch (e) {
      setReindexResult(extractApiError(e, 'Ошибка'));
    }
  };

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setUploading(true);
    setError(null);
    setUploadResult(null);
    try {
      const result = await smm.uploadKnowledgeBatch(projectCode, files);
      await reload();
      const details = result.errors.length ? ` Ошибки: ${result.errors.join(' | ')}` : '';
      setUploadResult(`Загружено: ${result.uploaded}${result.skipped ? `, пропущено: ${result.skipped}` : ''}.${details}`);
    } catch (e) {
      setError(extractApiError(e, 'Не удалось загрузить файл'));
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  return (
    <Stack spacing={2}>
      {canManage && (
        <Paper variant="outlined" sx={{ p: 2 }}>
          <Stack spacing={1}>
            <Stack direction="row" alignItems="center" justifyContent="space-between">
              <Typography variant="subtitle2">Добавить факт о проекте</Typography>
              <Button size="small" onClick={reindex}>
                Переиндексировать эмбеддинги
              </Button>
              <Button size="small" variant="outlined" onClick={() => fileInputRef.current?.click()} disabled={uploading}>
                {uploading ? 'Читаем файлы…' : 'Загрузить файлы / ZIP'}
              </Button>
              <input
                ref={fileInputRef}
                type="file"
                hidden
                multiple
                accept=".zip,.pdf,.docx,.txt,.md,.markdown,.rst,.html,.htm,.jpg,.jpeg,.png,.webp"
                onChange={(e) => { const files = Array.from(e.target.files || []); if (files.length) upload(files); }}
              />
            </Stack>
            {reindexResult && <Alert severity="info">{reindexResult}</Alert>}
            <Typography variant="caption" color="text.secondary">
              Можно выбрать несколько файлов сразу или ZIP-архив. Из ZIP будут распакованы и обработаны поддерживаемые документы и изображения.
            </Typography>
            <Typography variant="caption" color="text.secondary">
              Для каждого изображения проверьте роль: стиль и композиция задают визуальные ориентиры, а персонаж или маскот добавляется только когда он явно указан в теме или промпте.
            </Typography>
            {uploadResult && <Alert severity="info">{uploadResult}</Alert>}
            <TextField size="small" label="Заголовок" value={title} onChange={(e) => setTitle(e.target.value)} />
            <TextField size="small" label="Содержание" multiline minRows={3} value={content} onChange={(e) => setContent(e.target.value)} />
            {error && <Alert severity="error">{error}</Alert>}
            <Button variant="contained" onClick={add} disabled={!title.trim() || !content.trim()}>
              Добавить
            </Button>
          </Stack>
        </Paper>
      )}
      {!items && <CircularProgress size={24} />}
      {items && items.length === 0 && <Alert severity="info">База знаний проекта пока пуста.</Alert>}
      {items?.map((item) => (
        <Paper key={item.id} variant="outlined" sx={{ p: 2 }}>
          <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
              <Stack direction="row" spacing={1} alignItems="center">
                <Typography variant="subtitle2">{item.title}</Typography>
                {item.original_filename && <Chip size="small" variant="outlined" label={item.original_filename} />}
                {(item.source_type === 'image_reference' || Boolean(item.content_type?.startsWith('image/'))) && (
                  <FormControl size="small" sx={{ minWidth: 210 }}>
                    <InputLabel id={`visual-role-${item.id}`}>Роль референса</InputLabel>
                    <Select
                      labelId={`visual-role-${item.id}`}
                      label="Роль референса"
                      value={item.visual_role || 'other'}
                      disabled={!canManage}
                      onChange={(event) => void setVisualRole(item, event.target.value as 'style' | 'character' | 'composition' | 'example' | 'other')}
                    >
                      <MenuItem value="style">Стиль и палитра</MenuItem>
                      <MenuItem value="character">Персонаж / маскот</MenuItem>
                      <MenuItem value="composition">Композиция / макет</MenuItem>
                      <MenuItem value="example">Пример публикации</MenuItem>
                      <MenuItem value="other">Другое</MenuItem>
                    </Select>
                  </FormControl>
                )}
              </Stack>
            {canManage && (
              <Button size="small" color="error" onClick={() => remove(item.id)}>
                Удалить
              </Button>
            )}
          </Stack>
          <Typography variant="body2" color="text.secondary">
            {item.content}
          </Typography>
        </Paper>
      ))}
    </Stack>
  );
};

// ─── Каналы публикации (куда постить) ──────────────────────────────────────

const ALL_CHANNELS = smm.ALL_CHANNELS;

const ChannelsTab: React.FC<{ projectCode: string; canManage: boolean }> = ({ projectCode, canManage }) => {
  const [statuses, setStatuses] = useState<smm.ChannelStatus[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [fieldValues, setFieldValues] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [verifying, setVerifying] = useState<string | null>(null);

  const reload = () => smm.listChannels(projectCode).then(setStatuses).catch(() => setStatuses([]));

  const verify = async (channel: string) => {
    setVerifying(channel);
    setError(null);
    setSaved(null);
    try {
      const result = await smm.verifyChannel(projectCode, channel);
      if (result.verified) {
        const detail = result.chat_title || result.chat_id || result.feed_url || '';
        setSaved(`«${channel}» проверен и подключён${detail ? `: ${detail}` : ''}`);
      }
      if (!result.verified) setError(result.error || 'Ошибка подключения');
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка проверки'));
    } finally {
      setVerifying(null);
    }
  };

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectCode]);

  const startEdit = (channel: string) => {
    setEditing(channel);
    setFieldValues({});
    setError(null);
    setSaved(null);
  };

  const save = async () => {
    if (!editing) return;
    setError(null);
    try {
      await smm.setChannelConfig(projectCode, editing, fieldValues);
      setSaved(`Канал «${editing}» настроен`);
      setEditing(null);
      await reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    }
  };

  const disable = async (channel: string) => {
    await smm.removeChannel(projectCode, channel);
    await reload();
  };

  if (!statuses) return <CircularProgress size={24} />;

  return (
    <Stack spacing={2} sx={{ maxWidth: 560 }}>
      <Typography variant="body2" color="text.secondary">
        Токены хранятся зашифрованными и никогда не возвращаются обратно — только статус «настроен / не настроен».
      </Typography>
      {saved && <Alert severity="success">{saved}</Alert>}
      {ALL_CHANNELS.map((channel) => {
        const status = statuses.find((s) => s.channel === channel);
        const badge = !status?.configured
          ? { color: 'default' as const, label: 'не настроен' }
          : status.verified
          ? { color: 'success' as const, label: '✓ Подключён и проверен' }
          : { color: 'warning' as const, label: '⚠ Настроен, но не проверен' };
        return (
          <Paper key={channel} variant="outlined" sx={{ p: 2 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center">
              <Typography variant="subtitle1">{channel}</Typography>
              <Chip size="small" color={badge.color} label={badge.label} />
            </Stack>
            {status?.configured && status.verification_error && (
              <Alert severity="error" sx={{ mt: 1 }}>
                ✕ Ошибка подключения: {status.verification_error}
              </Alert>
            )}
            {canManage && editing !== channel && (
              <Button size="small" sx={{ mt: 1 }} onClick={() => startEdit(channel)}>
                {status?.configured ? 'Изменить' : 'Настроить'}
              </Button>
            )}
            {canManage && status?.configured && editing !== channel && (
              <Button size="small" sx={{ mt: 1, ml: 1 }} disabled={verifying === channel} onClick={() => verify(channel)}>
                {verifying === channel ? 'Проверяем…' : 'Проверить подключение'}
              </Button>
            )}
            {canManage && status?.configured && editing !== channel && (
              <Button size="small" color="error" sx={{ mt: 1, ml: 1 }} onClick={() => disable(channel)}>
                Отключить
              </Button>
            )}
            {editing === channel && (
              <Stack spacing={1} sx={{ mt: 1 }}>
                {(smm.CHANNEL_FIELD_SPECS[channel] || []).map((f) => (
                  <TextField
                    key={f.key}
                    size="small"
                    label={f.label}
                    value={fieldValues[f.key] || ''}
                    onChange={(e) => setFieldValues((v) => ({ ...v, [f.key]: e.target.value }))}
                  />
                ))}
                {error && <Alert severity="error">{error}</Alert>}
                <Stack direction="row" spacing={1}>
                  <Button size="small" variant="contained" onClick={save}>
                    Сохранить
                  </Button>
                  <Button size="small" onClick={() => setEditing(null)}>
                    Отмена
                  </Button>
                </Stack>
              </Stack>
            )}
          </Paper>
        );
      })}
    </Stack>
  );
};

// ─── Настройки проекта: бренд-профиль ──────────────────────────────────────

const LegacyBrandSettingsTab: React.FC<{ projectCode: string; canManage: boolean }> = ({ projectCode, canManage }) => {
  const [project, setProject] = useState<smm.Project | null>(null);
  const [fields, setFields] = useState<smm.BrandContextField[]>([]);
  const [brand, setBrand] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    smm
      .getProject(projectCode)
      .then((p) => {
        setProject(p);
        setBrand(p.brand_context || {});
      })
      .catch(() => undefined);
    smm.getBrandContextFields().then(setFields).catch(() => setFields([]));
  }, [projectCode]);

  const save = async () => {
    setError(null);
    setSaved(false);
    if (!project) return;
    try {
      await smm.updateProject(projectCode, { brand_context: brand, content_scope: project.content_scope });
      setSaved(true);
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    }
  };

  if (!project) return <CircularProgress size={24} />;

  if (!canManage) {
    return <Alert severity="info">Редактирование бренд-профиля доступно с правом smm_projects.manage_project.</Alert>;
  }

  return (
    <Stack spacing={2} sx={{ maxWidth: 640 }}>
      <Typography variant="body2" color="text.secondary">
        AI учитывает позиционирование, голос и тон проекта, примеры подачи и правила площадок, а также отдельные визуальные настройки. Заполненный профиль применяется только к этому проекту.
      </Typography>
      {project.code === 'lichny_brand' ? (
        <FormControl size="small" fullWidth>
          <InputLabel id="smm-content-scope-label">Источники материалов</InputLabel>
          <Select
            labelId="smm-content-scope-label"
            label="Источники материалов"
            value={project.content_scope}
            onChange={(event) => setProject((current) => current ? { ...current, content_scope: event.target.value as smm.Project['content_scope'] } : current)}
          >
            <MenuItem value="all_projects">Все активные проекты</MenuItem>
            <MenuItem value="project_only">Только личный бренд</MenuItem>
          </Select>
        </FormControl>
      ) : (
        <Alert severity="info">Этот проект использует только собственные материалы. Общие источники доступны личному бренду.</Alert>
      )}
      {fields.map((f) => (
        <TextField
          key={f.key}
          size="small"
          label={f.label}
          value={brand[f.key] || ''}
          onChange={(e) => setBrand((b) => ({ ...b, [f.key]: e.target.value }))}
          helperText={f.hint}
          multiline
          minRows={f.key.startsWith('voice_') ? 2 : 1}
        />
      ))}
      {error && <Alert severity="error">{error}</Alert>}
      {saved && <Alert severity="success">Сохранено</Alert>}
      <Button variant="contained" onClick={save}>
        Сохранить
      </Button>
    </Stack>
  );
};

// ─── Пакет по событию ───────────────────────────────────────────────────────

const EVENT_PACK_FIELDS: { key: string; label: string; multiline?: boolean }[] = [
  { key: 'event_name', label: 'Название события' },
  { key: 'date', label: 'Дата' },
  { key: 'location', label: 'Место' },
  { key: 'participants_count', label: 'Количество участников' },
  { key: 'results', label: 'Результаты', multiline: true },
  { key: 'winners', label: 'Победители' },
  { key: 'key_facts', label: 'Важные факты', multiline: true },
  { key: 'partners', label: 'Партнёры' },
  { key: 'links_photo_description', label: 'Ссылки / описание фото', multiline: true },
];

const EventPackTab: React.FC<{ projectCode: string; canGenerate: boolean; onGenerated: () => void }> = ({
  projectCode,
  canGenerate,
  onGenerated,
}) => {
  const [values, setValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<smm.EventPackResult | null>(null);

  const submit = async () => {
    setLoading(true);
    setError(null);
    try {
      const pack = await smm.createEventPack(projectCode, values);
      setResult(pack);
      onGenerated();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Stack spacing={2} sx={{ maxWidth: 640 }}>
      <Typography variant="body2" color="text.secondary">
        Один запуск создаёт сразу пакет материалов — все факты берутся только из того, что вы укажете ниже.
      </Typography>
      {EVENT_PACK_FIELDS.map((f) => (
        <TextField
          key={f.key}
          size="small"
          label={f.label}
          value={values[f.key] || ''}
          onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
          multiline={f.multiline}
          minRows={f.multiline ? 2 : 1}
        />
      ))}
      {error && <Alert severity="error">{error}</Alert>}
      <Button variant="contained" onClick={submit} disabled={loading || !canGenerate || !values.event_name}>
        {loading ? 'Генерация…' : 'Создать пакет материалов'}
      </Button>
      {result && (
        <Stack spacing={1}>
          <Alert severity="success">Создано материалов: {result.items.length}</Alert>
          {result.items.map((item) => (
            <Paper key={item.id} variant="outlined" sx={{ p: 2 }}>
              <Stack direction="row" spacing={1} alignItems="center">
                <Typography variant="subtitle2">{item.title}</Typography>
                {item.channel && <Chip size="small" variant="outlined" label={item.channel} />}
              </Stack>
              <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', mt: 0.5 }}>
                {readableSmmText(item.output_text, item.output_json)}
              </Typography>
            </Paper>
          ))}
        </Stack>
      )}
    </Stack>
  );
};

// ─── Проект: вкладки ─────────────────────────────────────────────────────

const ProjectWorkspaceView: React.FC<{ projectCode: string }> = ({ projectCode }) => {
  const { user } = useAuth();
  const [tab, setTab] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);

  const canGenerate = hasPermission(user, 'smm_projects.generate');
  const canManageKnowledge = hasPermission(user, 'smm_projects.manage_knowledge');
  const canManageContent = hasPermission(user, 'smm_projects.manage_content');
  const canManageProject = hasPermission(user, 'smm_projects.manage_project');
  const canManageChannels = hasPermission(user, 'smm_projects.manage_channels');
  const canPublish = hasPermission(user, 'smm_projects.publish');

  const tabs = useMemo(
    () => [
      { label: 'Новый материал', node: <NewContentTab projectCode={projectCode} canGenerate={canGenerate} onGenerated={() => setReloadKey((k) => k + 1)} /> },
      { label: 'Контент-план', node: <ContentPlanTab projectCode={projectCode} canGenerate={canGenerate} /> },
      { label: 'Черновики', node: <DraftsTab projectCode={projectCode} canGenerate={canGenerate} canManage={canManageContent} canPublish={canPublish} reloadKey={reloadKey} /> },
      { label: 'Пакет по событию', node: <EventPackTab projectCode={projectCode} canGenerate={canGenerate} onGenerated={() => setReloadKey((k) => k + 1)} /> },
      { label: 'База знаний', node: <KnowledgeTab projectCode={projectCode} canManage={canManageKnowledge} /> },
      { label: 'Каналы', node: <ChannelsTab projectCode={projectCode} canManage={canManageChannels} /> },
      { label: 'Настройки', node: <LegacyBrandSettingsTab projectCode={projectCode} canManage={canManageProject} /> },
    ],
    [projectCode, canGenerate, canManageContent, canManageKnowledge, canManageProject, canManageChannels, canPublish, reloadKey]
  );

  return (
    <Paper variant="outlined">
      <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto">
        {tabs.map((t) => (
          <Tab key={t.label} label={t.label} />
        ))}
      </Tabs>
      <Divider />
      <Box sx={{ p: 2 }}>{tabs[tab].node}</Box>
    </Paper>
  );
};

// ─── Список проектов (старый UI, скрыт — см. ComposeTab/ProjectSettingsTab) ─

const LegacyProjectsListPage: React.FC = () => {
  const { user } = useAuth();
  const [projects, setProjects] = useState<smm.ProjectListItem[] | null>(null);
  const [activeCode, setActiveCode] = useState<string | null>(null);
  const [newName, setNewName] = useState('');
  const [error, setError] = useState<string | null>(null);

  const canManageProject = hasPermission(user, 'smm_projects.manage_project');

  const reload = () => smm.listProjects().then(setProjects).catch(() => setProjects([]));

  useEffect(() => {
    reload();
  }, []);

  const create = async () => {
    if (!newName.trim()) return;
    setError(null);
    try {
      const project = await smm.createProject({ name: newName.trim() });
      setNewName('');
      await reload();
      setActiveCode(project.code);
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    }
  };

  return (
    <Layout>
      <Box sx={{ p: 3, maxWidth: 1100, mx: 'auto' }}>
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 2 }} flexWrap="wrap" gap={1}>
          <Typography variant="h5">SMM-проекты</Typography>
          {activeCode && (
            <Button size="small" onClick={() => setActiveCode(null)}>
              ← к списку проектов
            </Button>
          )}
        </Stack>
        {!activeCode && (
          <Stack spacing={2}>
            {canManageProject && (
              <Paper variant="outlined" sx={{ p: 2 }}>
                <Stack direction="row" spacing={1}>
                  <TextField size="small" label="Название проекта" value={newName} onChange={(e) => setNewName(e.target.value)} fullWidth />
                  <Button variant="contained" onClick={create} disabled={!newName.trim()}>
                    Создать проект
                  </Button>
                </Stack>
                {error && <Alert severity="error" sx={{ mt: 1 }}>{error}</Alert>}
              </Paper>
            )}
            {!projects && <CircularProgress size={24} />}
            {projects && projects.length === 0 && <Alert severity="info">Пока нет ни одного проекта.</Alert>}
            <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap>
              {projects?.map((p) => (
                <Card key={p.code} sx={{ width: 240 }}>
                  <CardActionArea onClick={() => setActiveCode(p.code)}>
                    <CardContent>
                      <Typography variant="subtitle1">{p.name}</Typography>
                      {p.description && (
                        <Typography variant="body2" color="text.secondary">
                          {p.description}
                        </Typography>
                      )}
                    </CardContent>
                  </CardActionArea>
                </Card>
              ))}
            </Stack>
          </Stack>
        )}
        {activeCode && <ProjectWorkspaceView projectCode={activeCode} />}
      </Box>
    </Layout>
  );
};

// ─── Новые: вставил текст (+картинку) → выбрал каналы/проект → опубликовал ──

function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// Вставленный из AI-чата/заметок текст часто уже содержит markdown
// (**жирный**, *курсив*) — без этого он ложился бы в редактор сырыми
// звёздочками. Конвертируем в HTML, чтобы Tiptap распознал реальные marks.
function markdownToHtml(text: string): string {
  return text
    .split(/\n{2,}/)
    .map((block) => {
      let html = escapeHtml(block)
        .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/__(.+?)__/g, '<strong>$1</strong>')
        .replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, '<em>$1</em>')
        .replace(/(?<!_)_([^_\n]+)_(?!_)/g, '<em>$1</em>')
        .replace(/\n/g, '<br>');
      return `<p>${html || '<br>'}</p>`;
    })
    .join('');
}

// Обратная сериализация: реальная жирность/курсив из ProseMirror-документа
// обратно в markdown-текст — именно это уходит в публикацию (площадки сами
// текст, а не rich-doc).
function serializeInline(node: any): string {
  if (node.type === 'text') {
    let value: string = node.text || '';
    const marks = new Set((node.marks || []).map((m: any) => m.type));
    if (marks.has('bold') && marks.has('italic')) value = `***${value}***`;
    else if (marks.has('bold')) value = `**${value}**`;
    else if (marks.has('italic')) value = `*${value}*`;
    return value;
  }
  if (node.type === 'hardBreak') return '\n';
  return (node.content || []).map(serializeInline).join('');
}

function editorDocToText(doc: any): string {
  if (!doc?.content) return '';
  const blocks = doc.content.map((node: any) => {
    if (node.type === 'bulletList' || node.type === 'orderedList') {
      return (node.content || [])
        .map((li: any) => `• ${(li.content || []).map(serializeInline).join('')}`)
        .join('\n');
    }
    return serializeInline(node);
  });
  return blocks.join('\n\n').trim();
}

const ComposeTab: React.FC<{ onPublished: () => void }> = ({ onPublished }) => {
  const [projects, setProjects] = useState<smm.ProjectListItem[]>([]);
  const [projectCode, setProjectCode] = useState('');
  const [isEmpty, setIsEmpty] = useState(true);
  const [image, setImage] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [channelStatuses, setChannelStatuses] = useState<smm.ChannelStatus[]>([]);
  const [selectedChannels, setSelectedChannels] = useState<string[]>([]);
  const [scheduled, setScheduled] = useState(false);
  const [scheduleAt, setScheduleAt] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<smm.PublicationWithProject[] | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    smm
      .listProjects()
      .then((list) => {
        setProjects(list);
        setProjectCode((prev) => prev || list[0]?.code || '');
      })
      .catch(() => setProjects([]));
  }, []);

  useEffect(() => {
    if (!projectCode) {
      setChannelStatuses([]);
      return;
    }
    smm.listChannels(projectCode).then(setChannelStatuses).catch(() => setChannelStatuses([]));
    setSelectedChannels([]);
  }, [projectCode]);

  useEffect(() => {
    if (!image) {
      setImagePreview(null);
      return undefined;
    }
    const url = URL.createObjectURL(image);
    setImagePreview(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  const editor = useEditor({
    immediatelyRender: false,
    extensions: [
      StarterKit.configure({ heading: false, blockquote: false, codeBlock: false, horizontalRule: false }),
      Placeholder.configure({ placeholder: 'Вставьте текст поста (Ctrl+V) — картинку можно вставить сюда же' }),
    ],
    onUpdate: ({ editor: ed }) => setIsEmpty(ed.isEmpty),
    editorProps: {
      attributes: { class: 'compose-editor' },
      // Вставка по Ctrl+V прямо в то же окно, что и текст: если в буфере
      // есть image/* — перехватываем как картинку поста; если текст — сами
      // прогоняем через markdownToHtml, чтобы **жирный** лёг жирным, а не
      // сырыми звёздочками (дефолтная вставка Tiptap кладёт голый текст).
      handlePaste: (_view, event) => {
        const items = event.clipboardData?.items;
        if (items) {
          for (let i = 0; i < items.length; i += 1) {
            const item = items[i];
            if (item.type.startsWith('image/')) {
              const file = item.getAsFile();
              if (file) {
                setImage(file);
                event.preventDefault();
                return true;
              }
            }
          }
        }
        const pasted = event.clipboardData?.getData('text/plain');
        if (pasted) {
          editor?.chain().focus().insertContent(markdownToHtml(pasted)).run();
          event.preventDefault();
          return true;
        }
        return false;
      },
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toggleChannel = (channel: string) => {
    setSelectedChannels((prev) => (prev.includes(channel) ? prev.filter((c) => c !== channel) : [...prev, channel]));
  };

  const submit = async () => {
    const text = editor ? editorDocToText(editor.getJSON()) : '';
    if (!text || !projectCode || !selectedChannels.length) return;
    if (scheduled && !scheduleAt) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const rows = await smm.composeAndPublish({
        projectCode,
        text,
        channels: selectedChannels,
        publishAt: scheduled && scheduleAt ? new Date(scheduleAt).toISOString() : null,
        image,
      });
      setResult(rows);
      editor?.commands.clearContent(true);
      setIsEmpty(true);
      setImage(null);
      setSelectedChannels([]);
      setScheduled(false);
      setScheduleAt('');
      onPublished();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка публикации'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={2} sx={{ maxWidth: 720 }}>
      <Box
        sx={{
          border: '1px dashed',
          borderColor: 'divider',
          borderRadius: 1,
          p: 1.5,
          '& .compose-editor': { minHeight: 160, outline: 'none' },
          '& .compose-editor p': { margin: 0, marginBottom: '0.5em' },
          '& .ProseMirror p.is-editor-empty:first-of-type::before': {
            content: 'attr(data-placeholder)',
            color: 'text.disabled',
            float: 'left',
            height: 0,
            pointerEvents: 'none',
          },
        }}
      >
        <EditorContent editor={editor} />
      </Box>

      <Stack direction="row" spacing={1} alignItems="center">
        <Button size="small" onClick={() => fileInputRef.current?.click()}>
          + картинка
        </Button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          hidden
          onChange={(e) => setImage(e.target.files?.[0] || null)}
        />
        {image && (
          <Button size="small" color="error" onClick={() => setImage(null)}>
            Убрать картинку
          </Button>
        )}
      </Stack>
      {imagePreview && <Box component="img" src={imagePreview} alt="превью" sx={{ maxWidth: 280, maxHeight: 280, borderRadius: 1 }} />}

      <FormControl size="small" fullWidth>
        <InputLabel id="compose-project">Проект</InputLabel>
        <Select labelId="compose-project" label="Проект" value={projectCode} onChange={(e) => setProjectCode(e.target.value)}>
          {projects.map((p) => (
            <MenuItem key={p.code} value={p.code}>
              {p.name}
            </MenuItem>
          ))}
        </Select>
      </FormControl>

      <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center">
        <Typography variant="body2" color="text.secondary">
          Каналы:
        </Typography>
        {channelStatuses.map((ch) => (
          <Chip
            key={ch.channel}
            label={ch.channel + (!ch.verified ? ' (не проверен)' : '')}
            clickable={ch.verified}
            disabled={!ch.verified}
            color={selectedChannels.includes(ch.channel) ? 'secondary' : 'default'}
            variant={selectedChannels.includes(ch.channel) ? 'filled' : 'outlined'}
            onClick={() => ch.verified && toggleChannel(ch.channel)}
          />
        ))}
        {!channelStatuses.length && projectCode && (
          <Typography variant="body2" color="text.secondary">
            Нет настроенных каналов — настройте их во вкладке «Настройки».
          </Typography>
        )}
      </Stack>

      <FormControlLabel
        control={<Switch checked={scheduled} onChange={(e) => setScheduled(e.target.checked)} />}
        label="Отложенная публикация"
      />
      {scheduled && (
        <TextField
          size="small"
          type="datetime-local"
          label="Дата и время"
          value={scheduleAt}
          onChange={(e) => setScheduleAt(e.target.value)}
          InputLabelProps={{ shrink: true }}
          sx={{ maxWidth: 260 }}
        />
      )}

      {error && <Alert severity="error">{error}</Alert>}
      {result && (
        <Alert severity={result.some((row) => row.status === 'feed_ready') ? 'info' : 'success'}>
          {result.some((row) => row.status === 'feed_ready')
            ? 'Запись добавлена в RSS-фид. Импорт и публикация Дзена пока не подтверждены; сервис заберёт запись при следующем опросе фида.'
            : `Отправлено в ${result.length} канал(ов) — см. вкладку «${scheduled ? 'Запланированные' : 'Отправленные'}».`}
        </Alert>
      )}

      <Button
        variant="contained"
        color="secondary"
        disabled={busy || isEmpty || !projectCode || !selectedChannels.length || (scheduled && !scheduleAt)}
        onClick={submit}
      >
        {busy ? 'Публикуем…' : 'Запустить в работу'}
      </Button>
    </Stack>
  );
};

// ─── Запланированные / Отправленные ─────────────────────────────────────────

const PUBLICATION_STATUS_LABEL: Record<string, string> = {
  approved: 'Готовится к публикации',
  scheduled: 'Запланировано',
  publishing: 'Публикуется…',
  success: 'Опубликовано',
  feed_ready: 'В RSS — ожидает импорта Дзена',
  error: 'Ошибка',
  cancelled: 'Отменено',
};

const PUBLICATION_STATUS_COLOR: Record<string, 'default' | 'warning' | 'info' | 'success' | 'error'> = {
  approved: 'info',
  scheduled: 'info',
  publishing: 'warning',
  success: 'success',
  feed_ready: 'info',
  error: 'error',
  cancelled: 'default',
};

const PublicationsListTab: React.FC<{ state: 'scheduled' | 'sent'; reloadKey: number }> = ({ state, reloadKey }) => {
  const [projects, setProjects] = useState<smm.ProjectListItem[]>([]);
  const [projectFilter, setProjectFilter] = useState('');
  const [items, setItems] = useState<smm.PublicationWithProject[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  useEffect(() => {
    smm.listProjects().then(setProjects).catch(() => setProjects([]));
  }, []);

  const reload = () => {
    smm
      .listMyPublications(state, projectFilter || undefined)
      .then(setItems)
      .catch((e) => setError(extractApiError(e, 'Ошибка')));
  };

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state, projectFilter, reloadKey]);

  const cancel = async (id: number) => {
    setBusyId(id);
    try {
      await smm.cancelPublication(id);
      reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    } finally {
      setBusyId(null);
    }
  };

  const retry = async (id: number) => {
    setBusyId(id);
    try {
      await smm.retryPublication(id);
      reload();
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    } finally {
      setBusyId(null);
    }
  };

  const removeRecord = async (id: number) => {
    if (!window.confirm('Удалить эту запись из истории?')) return;
    setBusyId(id);
    try {
      await smm.deletePublicationRecord(id);
      setItems((rows) => rows ? rows.filter((row) => row.id !== id) : rows);
    } catch (e) {
      setError(extractApiError(e, 'Не удалось удалить запись'));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <Stack spacing={2}>
      <FormControl size="small" sx={{ maxWidth: 260 }}>
        <InputLabel id="pub-project-filter">Проект</InputLabel>
        <Select
          labelId="pub-project-filter"
          label="Проект"
          value={projectFilter}
          onChange={(e) => setProjectFilter(e.target.value)}
          displayEmpty
        >
          <MenuItem value="">Все проекты</MenuItem>
          {projects.map((p) => (
            <MenuItem key={p.code} value={p.code}>
              {p.name}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
      {error && <Alert severity="error">{error}</Alert>}
      {!items && <CircularProgress size={24} />}
      {items && items.length === 0 && (
        <Alert severity="info">{state === 'scheduled' ? 'Нет запланированных публикаций.' : 'Пока ничего не отправлено.'}</Alert>
      )}
      <Stack spacing={1.5}>
        {items?.map((p) => (
          <Paper key={p.id} variant="outlined" sx={{ p: 2 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" gap={1}>
              <Stack direction="row" spacing={1} alignItems="center">
                <Chip size="small" label={p.project_code} />
                <Chip size="small" variant="outlined" label={p.channel} />
                <Chip size="small" color={PUBLICATION_STATUS_COLOR[p.status] || 'default'} label={PUBLICATION_STATUS_LABEL[p.status] || p.status} />
              </Stack>
              <Typography variant="caption" color="text.secondary">
                {p.scheduled_at
                  ? new Date(p.scheduled_at).toLocaleString('ru-RU')
                  : p.published_at
                  ? new Date(p.published_at).toLocaleString('ru-RU')
                  : ''}
              </Typography>
            </Stack>
            {(p.asset_urls?.length ? p.asset_urls : p.asset_url ? [p.asset_url] : []).length > 0 && (
              <Stack direction="row" spacing={1} sx={{ mt: 1, overflowX: 'auto' }}>
                {(p.asset_urls?.length ? p.asset_urls : p.asset_url ? [p.asset_url] : []).map((url, index) => (
                  <Box key={`${p.id}-asset-${index}`} component="img" src={url} alt="" sx={{ width: 160, height: 160, objectFit: 'cover', borderRadius: 1, flex: '0 0 auto' }} />
                ))}
              </Stack>
            )}
            <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', mt: 1 }}>
                  {readableSmmText(p.text_snapshot)}
            </Typography>
            {p.status === 'error' && p.last_error && (
              <Alert severity="error" sx={{ mt: 1 }}>
                {p.last_error}
              </Alert>
            )}
            {p.external_url && (
              <Typography variant="body2" sx={{ mt: 1 }}>
                {p.status === 'feed_ready' ? 'RSS-фид Дзена: ' : ''}
                <a href={p.external_url} target="_blank" rel="noreferrer">
                  {p.external_url}
                </a>
              </Typography>
            )}
            {p.metrics_json && Object.keys(p.metrics_json).length > 0 && (
              <Stack direction="row" spacing={1} flexWrap="wrap" sx={{ mt: 1 }}>
                {[
                  ['Просмотры', p.metrics_json.views],
                  ['Лайки', p.metrics_json.likes],
                  ['Комментарии', p.metrics_json.comments],
                  ['Репосты', p.metrics_json.reposts],
                ].filter(([, value]) => typeof value === 'number').map(([label, value]) => (
                  <Chip key={label} size="small" variant="outlined" label={`${label}: ${(value as number).toLocaleString('ru-RU')}`} />
                ))}
                {p.metrics_updated_at && (
                  <Typography variant="caption" color="text.secondary" sx={{ alignSelf: 'center' }}>
                    Обновлено {new Date(p.metrics_updated_at).toLocaleString('ru-RU')}
                  </Typography>
                )}
              </Stack>
            )}
            <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
              {['approved', 'scheduled'].includes(p.status) && (
                <Button size="small" color="error" disabled={busyId === p.id} onClick={() => cancel(p.id)}>
                  Отменить
                </Button>
              )}
              {p.status === 'error' && (
                <Button size="small" disabled={busyId === p.id} onClick={() => retry(p.id)}>
                  Повторить
                </Button>
              )}
              {['error', 'cancelled'].includes(p.status) && (
                <Button size="small" color="error" disabled={busyId === p.id} onClick={() => removeRecord(p.id)}>
                  Удалить запись
                </Button>
              )}
            </Stack>
          </Paper>
        ))}
      </Stack>
    </Stack>
  );
};

// ─── Настройки: проекты + подключение каналов ──────────────────────────────

const ProjectSettingsTab: React.FC = () => {
  const { user } = useAuth();
  const canManageProject = hasPermission(user, 'smm_projects.manage_project');
  const canManageChannels = hasPermission(user, 'smm_projects.manage_channels');
  const [projects, setProjects] = useState<smm.ProjectListItem[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [newName, setNewName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [deletingCode, setDeletingCode] = useState<string | null>(null);

  const reload = () =>
    smm
      .listProjects()
      .then((list) => {
        setProjects(list);
        setSelected((prev) => prev || list[0]?.code || null);
      })
      .catch(() => setProjects([]));

  useEffect(() => {
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const create = async () => {
    if (!newName.trim()) return;
    setError(null);
    try {
      const project = await smm.createProject({ name: newName.trim() });
      setNewName('');
      await reload();
      setSelected(project.code);
    } catch (e) {
      setError(extractApiError(e, 'Ошибка'));
    }
  };

  const removeProject = async (project: smm.ProjectListItem) => {
    const confirmation = window.prompt(
      `Проект «${project.name}» будет удалён вместе с черновиками, архивом, настройками и материалами базы знаний. Это действие необратимо. Чтобы продолжить, введите название проекта:`,
    );
    if (confirmation !== project.name) return;
    setDeletingCode(project.code);
    setError(null);
    try {
      await smm.deleteProject(project.code);
      await reload();
      setSelected((current) => (current === project.code ? null : current));
    } catch (e) {
      setError(extractApiError(e, 'Не удалось удалить проект'));
    } finally {
      setDeletingCode(null);
    }
  };

  return (
    <Stack spacing={2}>
      {canManageProject && (
        <Paper variant="outlined" sx={{ p: 2 }}>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>
            Новый проект
          </Typography>
          <Stack direction="row" spacing={1}>
            <TextField size="small" label="Название проекта" value={newName} onChange={(e) => setNewName(e.target.value)} fullWidth />
            <Button variant="contained" onClick={create} disabled={!newName.trim()}>
              Создать
            </Button>
          </Stack>
          {error && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {error}
            </Alert>
          )}
        </Paper>
      )}

      {!projects && <CircularProgress size={24} />}
      {projects && projects.length === 0 && <Alert severity="info">Пока нет ни одного проекта.</Alert>}

      {projects && projects.length > 0 && (
        <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
          {projects.map((p) => (
            <Chip
              key={p.code}
              label={p.name}
              color={selected === p.code ? 'secondary' : 'default'}
              variant={selected === p.code ? 'filled' : 'outlined'}
              onClick={() => setSelected(p.code)}
              onDelete={canManageProject ? () => void removeProject(p) : undefined}
              disabled={deletingCode === p.code}
            />
          ))}
        </Stack>
      )}

      {selected && (
        <Paper variant="outlined" sx={{ p: 2 }}>
          <Typography variant="subtitle2" sx={{ mb: 1 }}>
            Каналы проекта «{projects?.find((p) => p.code === selected)?.name}»
          </Typography>
          <ChannelsTab projectCode={selected} canManage={canManageChannels} />
        </Paper>
      )}
    </Stack>
  );
};

const ContentPlanWorkspaceTab: React.FC = () => {
  const { user } = useAuth();
  const [projects, setProjects] = useState<smm.ProjectListItem[]>([]);
  const [selected, setSelected] = useState('');
  const canGenerate = hasPermission(user, 'smm_projects.generate');

  useEffect(() => {
    smm.listProjects().then((list) => {
      setProjects(list);
      setSelected((current) => current || list[0]?.code || '');
    }).catch(() => setProjects([]));
  }, []);

  return (
    <Stack spacing={2}>
      <FormControl size="small" sx={{ maxWidth: 420 }}>
        <InputLabel id="content-plan-project">Проект</InputLabel>
        <Select
          labelId="content-plan-project"
          label="Проект"
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
        >
          {projects.map((project) => (
            <MenuItem key={project.code} value={project.code}>{project.name}</MenuItem>
          ))}
        </Select>
      </FormControl>
      {!projects.length && <Alert severity="info">Сначала создайте SMM-проект.</Alert>}
      {selected && <ContentPlanTab projectCode={selected} canGenerate={canGenerate} />}
    </Stack>
  );
};

const KnowledgeWorkspaceTab: React.FC = () => {
  const { user } = useAuth();
  const [projects, setProjects] = useState<smm.ProjectListItem[]>([]);
  const [selected, setSelected] = useState('');
  const canManageKnowledge = hasPermission(user, 'smm_projects.manage_knowledge');

  useEffect(() => {
    smm.listProjects().then((list) => {
      setProjects(list);
      setSelected((current) => current || list[0]?.code || '');
    }).catch(() => setProjects([]));
  }, []);

  return (
    <Stack spacing={2}>
      <Alert severity="info">
        Этот контекст сохраняется за проектом и автоматически передаётся планировщику при создании каждого контент-плана.
        Текстовые документы индексируются, а изображения сохраняются как визуальные референсы с описанием для AI.
      </Alert>
      <FormControl size="small" sx={{ maxWidth: 420 }}>
        <InputLabel id="knowledge-project">Проект</InputLabel>
        <Select
          labelId="knowledge-project"
          label="Проект"
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
        >
          {projects.map((project) => (
            <MenuItem key={project.code} value={project.code}>{project.name}</MenuItem>
          ))}
        </Select>
      </FormControl>
      {!projects.length && <Alert severity="info">Сначала создайте SMM-проект.</Alert>}
      {selected && <KnowledgeTab projectCode={selected} canManage={canManageKnowledge} />}
    </Stack>
  );
};

const DraftsWorkspaceTab: React.FC = () => {
  const { user } = useAuth();
  const [projects, setProjects] = useState<smm.ProjectListItem[]>([]);
  const [selected, setSelected] = useState('');
  const canGenerate = hasPermission(user, 'smm_projects.generate');
  const canManageContent = hasPermission(user, 'smm_projects.manage_content');
  const canPublish = hasPermission(user, 'smm_projects.publish');

  useEffect(() => {
    smm.listProjects().then((list) => {
      setProjects(list);
      setSelected((current) => current || list[0]?.code || '');
    }).catch(() => setProjects([]));
  }, []);

  return (
    <Stack spacing={2}>
      <FormControl size="small" sx={{ maxWidth: 420 }}>
        <InputLabel id="drafts-project">Проект</InputLabel>
        <Select labelId="drafts-project" label="Проект" value={selected} onChange={(e) => setSelected(e.target.value)}>
          {projects.map((project) => <MenuItem key={project.code} value={project.code}>{project.name}</MenuItem>)}
        </Select>
      </FormControl>
      {!projects.length && <Alert severity="info">Сначала создайте SMM-проект.</Alert>}
      {selected && <DraftsTab projectCode={selected} canGenerate={canGenerate} canManage={canManageContent} canPublish={canPublish} reloadKey={0} />}
    </Stack>
  );
};

// ─── Главная страница: 4 вкладки ────────────────────────────────────────────

const SmmProjectsPage: React.FC = () => {
  const [tab, setTab] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);

  const tabs = [
    { label: 'Контент-план', node: <ContentPlanWorkspaceTab /> },
    { label: 'Черновики', node: <DraftsWorkspaceTab /> },
    { label: 'Запланированные', node: <PublicationsListTab state="scheduled" reloadKey={reloadKey} /> },
    { label: 'Отправленные', node: <PublicationsListTab state="sent" reloadKey={reloadKey} /> },
    { label: 'Аналитика', node: <SmmAnalyticsTab /> },
    { label: 'Контекст проекта', node: <KnowledgeWorkspaceTab /> },
    { label: 'Настройки', node: <ProjectSettingsTab /> },
    { label: 'Создание', node: <ComposeTab onPublished={() => setReloadKey((k) => k + 1)} /> },
  ];

  return (
    <Layout>
      <Box sx={{ p: 3, maxWidth: 1100, mx: 'auto' }}>
        <Typography variant="h5" sx={{ mb: 2 }}>
          SMM-проекты
        </Typography>
        <Paper variant="outlined">
          <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto">
            {tabs.map((t) => (
              <Tab key={t.label} label={t.label} />
            ))}
          </Tabs>
          <Divider />
          <Box sx={{ p: 2 }}>{tabs[tab].node}</Box>
        </Paper>
      </Box>
    </Layout>
  );
};

export default SmmProjectsPage;
