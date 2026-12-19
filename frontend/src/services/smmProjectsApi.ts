import { api } from './api/client';

// ─── SMM-проекты (автопостинг) ──────────────────────────────────────────────
// Отдельный модуль от AI Studio: Project — независимая сущность. Поток:
// создать проект → загрузить контекст → настроить каналы → контент-план с
// периодичностью → система генерирует и публикует материалы автоматически.

const BASE = '/smm-projects';

export interface ProjectListItem {
  id: number;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface Project extends ProjectListItem {
  system_prompt: string | null;
  tone_of_voice: string | null;
  audience_description: string | null;
  brand_context: Record<string, string> | null;
  content_scope: 'project_only' | 'all_projects';
  default_language: string;
}

export interface ProjectUpdate {
  name?: string;
  description?: string;
  system_prompt?: string;
  tone_of_voice?: string;
  audience_description?: string;
  brand_context?: Record<string, string>;
  content_scope?: 'project_only' | 'all_projects';
  default_language?: string;
  is_active?: boolean;
}

export interface BrandContextField {
  key: string;
  label: string;
  hint?: string;
}

export const listProjects = (): Promise<ProjectListItem[]> => api.get(`${BASE}/projects`).then((r) => r.data);

export const createProject = (payload: { name: string; description?: string }): Promise<Project> =>
  api.post(`${BASE}/projects`, payload).then((r) => r.data);

export const deleteProject = (code: string): Promise<void> => api.delete(`${BASE}/projects/${code}`);

export const getProject = (code: string): Promise<Project> => api.get(`${BASE}/projects/${code}`).then((r) => r.data);

export const updateProject = (code: string, payload: ProjectUpdate): Promise<Project> =>
  api.patch(`${BASE}/projects/${code}`, payload).then((r) => r.data);

export const getBrandContextFields = (): Promise<BrandContextField[]> =>
  api.get(`${BASE}/brand-context-fields`).then((r) => r.data);

// ─── Knowledge (фактура проекта) ─────────────────────────────────────────────

export interface KnowledgeItem {
  id: number;
  project_id: number;
  title: string;
  content: string;
  source_type: string;
  source_url: string | null;
  storage_key: string | null;
  original_filename: string | null;
  content_type: string | null;
  visual_role: 'style' | 'character' | 'composition' | 'example' | 'other' | null;
  is_active: boolean;
  created_by_id: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface KnowledgeItemList {
  items: KnowledgeItem[];
  total: number;
}

export interface VisualReferenceOption {
  key: string;
  title: string;
  role: string;
  role_label: string;
  preview_url: string;
  source: 'project_reference' | 'published_archive';
}

export interface VisualReferenceOptions {
  options: VisualReferenceOption[];
  suggested_keys: string[];
}

export const listVisualReferenceOptions = (projectCode: string, contentId: number): Promise<VisualReferenceOptions> =>
  api.get(`${BASE}/projects/${projectCode}/content/${contentId}/visual-references`).then((r) => r.data);

export const loadVisualReferencePreview = (url: string): Promise<Blob> =>
  api.get(url, { responseType: 'blob' }).then((r) => r.data);

export const listKnowledge = (code: string): Promise<KnowledgeItemList> =>
  api.get(`${BASE}/projects/${code}/knowledge`).then((r) => r.data);

export const createKnowledge = (
  code: string,
  payload: { title: string; content: string; source_type?: string; source_url?: string }
): Promise<KnowledgeItem> => api.post(`${BASE}/projects/${code}/knowledge`, payload).then((r) => r.data);

export const uploadKnowledgeFile = (code: string, file: File, title?: string): Promise<KnowledgeItem> => {
  const form = new FormData();
  form.append('file', file);
  if (title?.trim()) form.append('title', title.trim());
  return api.post(`${BASE}/projects/${code}/knowledge/upload`, form, { headers: { 'Content-Type': 'multipart/form-data' } }).then((r) => r.data);
};

export interface KnowledgeUploadBatchResult {
  items: KnowledgeItem[];
  uploaded: number;
  skipped: number;
  errors: string[];
}

export const uploadKnowledgeBatch = (code: string, files: File[]): Promise<KnowledgeUploadBatchResult> => {
  return files.reduce<Promise<KnowledgeUploadBatchResult>>(async (promise, file) => {
    const result = await promise;
    const form = new FormData();
    form.append('files', file);
    try {
      const response = await api.post(`${BASE}/projects/${code}/knowledge/upload-batch`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 600000,
      });
      result.items.push(...(response.data.items || []));
      result.uploaded += response.data.uploaded || 0;
      result.skipped += response.data.skipped || 0;
      result.errors.push(...(response.data.errors || []));
    } catch (error: any) {
      const detail = error?.response?.data?.detail;
      result.errors.push(`${file.name}: ${typeof detail === 'string' ? detail : error?.message || 'ошибка загрузки'}`);
    }
    return result;
  }, Promise.resolve({ items: [], uploaded: 0, skipped: 0, errors: [] }));
};

export const updateKnowledge = (
  code: string,
  id: number,
  payload: Partial<{ title: string; content: string; source_type: string; source_url: string; is_active: boolean; visual_role: 'style' | 'character' | 'composition' | 'example' | 'other' }>
): Promise<KnowledgeItem> => api.patch(`${BASE}/projects/${code}/knowledge/${id}`, payload).then((r) => r.data);

export const deleteKnowledge = (code: string, id: number): Promise<void> =>
  api.delete(`${BASE}/projects/${code}/knowledge/${id}`);

export const reindexKnowledge = (code: string): Promise<{ indexed: number; backend: string; reason?: string }> =>
  api.post(`${BASE}/projects/${code}/knowledge/reindex`).then((r) => r.data);

// ─── Channels (куда постить) ─────────────────────────────────────────────────

export interface ChannelStatus {
  channel: string;
  configured: boolean;
  verified: boolean;
  verification_error: string | null;
  verified_at: string | null;
}

export interface ChannelVerifyResult {
  channel: string;
  configured: boolean;
  verified: boolean;
  error?: string | null;
  chat_id?: string | null;
  chat_title?: string | null;
  feed_url?: string | null;
}

export const CHANNEL_FIELD_SPECS: Record<string, { key: string; label: string }[]> = {
  vk: [
    { key: 'token', label: 'Access token (сообщество)' },
    { key: 'group_id', label: 'ID сообщества' },
  ],
  telegram: [
    { key: 'token', label: 'Bot token' },
    { key: 'chat_id', label: 'Chat ID (канал/группа)' },
    { key: 'username', label: 'Username канала (необязательно, для ссылки)' },
  ],
  instagram: [
    { key: 'token', label: 'Access token' },
    { key: 'account_id', label: 'Instagram Business Account ID' },
  ],
  max: [
    { key: 'token', label: 'Access token' },
    { key: 'chat_id', label: 'Chat ID' },
  ],
  // У Дзена нет API — полей для заполнения нет, см. publishers/zen.py.
  zen: [],
};

export const ALL_CHANNELS = ['vk', 'telegram', 'instagram', 'max', 'zen'];

export const listChannels = (code: string): Promise<ChannelStatus[]> =>
  api.get(`${BASE}/projects/${code}/channels`).then((r) => r.data);

export const setChannelConfig = (code: string, channel: string, config: Record<string, string>): Promise<ChannelStatus> =>
  api.put(`${BASE}/projects/${code}/channels/${channel}`, { config }).then((r) => r.data);

export const removeChannel = (code: string, channel: string): Promise<void> =>
  api.delete(`${BASE}/projects/${code}/channels/${channel}`);

export const verifyChannel = (code: string, channel: string): Promise<ChannelVerifyResult> =>
  api.post(`${BASE}/projects/${code}/channels/${channel}/verify`).then((r) => r.data);

// ─── Контент-планы ─────────────────────────────────────────────────────────

export interface ContentPlanItem {
  id: number;
  plan_id: number;
  publish_date: string;
  position: number;
  rubric: string | null;
  title: string;
  brief: string | null;
  retention_mechanic: string | null;
  genre: string | null;
  content_format: string;
  channel: string | null;
  status: string;
  generated_content_id: number | null;
  created_at: string | null;
}

export interface ContentPlan {
  id: number;
  project_id: number;
  name: string;
  date_from: string;
  date_to: string;
  objective: string | null;
  audience: string | null;
  channels: string[] | null;
  formats: string[] | null;
  genres: string[] | null;
  news_items: string[] | null;
  posts_per_week: number;
  status: string;
  created_by_id: number | null;
  created_at: string | null;
  updated_at: string | null;
  items: ContentPlanItem[];
}

export const listContentPlans = (code: string): Promise<{ items: ContentPlan[]; total: number }> =>
  api.get(`${BASE}/projects/${code}/content-plans`).then((r) => r.data);

export const deleteContentPlan = (code: string, planId: number): Promise<void> =>
  api.delete(`${BASE}/projects/${code}/content-plans/${planId}`);

export interface ContentPlanReadiness {
  ai: { configured: boolean; provider: string | null; model: string | null; purpose: string };
  context: { active_items: number; indexed_items: number; total_chars: number; source_projects: Array<{ code: string; name: string }>; items: Array<{ id: number; title: string; source_type: string; filename: string | null }> };
  publication_stats: {
    total: number; successful: number; failed: number; scheduled: number; by_channel: Record<string, number>; by_format: Record<string, number>;
    last_published_at: string | null; engagement_metrics_available: boolean; metrics_publications: number; metrics_totals: Record<string, number>; metrics_counts: Record<string, number>;
    performance_insights: {
      by_channel_format: Array<{ channel: string; format: string; sample_size: number; views: number; reach: number; interactions: number; exposure_basis: 'views' | 'reach'; engagement_rate: number; enough_data: boolean }>;
      by_channel_genre: Array<{ channel: string; genre: string; sample_size: number; views: number; reach: number; interactions: number; exposure_basis: 'views' | 'reach'; engagement_rate: number; enough_data: boolean }>;
      by_channel_topic: Array<{ channel: string; topic: string; sample_size: number; views: number; reach: number; interactions: number; exposure_basis: 'views' | 'reach'; engagement_rate: number; enough_data: boolean }>;
    };
    performance_recommendations: Array<{ channel: string; dimension: string; value: string; sample_size: number; engagement_rate: number; baseline_rate: number; exposure_basis: 'views' | 'reach'; action: string }>;
  };
}

export const getContentPlanReadiness = (code: string): Promise<ContentPlanReadiness> =>
  api.get(`${BASE}/projects/${code}/content-plans/readiness`).then((r) => r.data);

export const generateContentPlan = (
  code: string,
  payload: { date_from: string; date_to: string; objective?: string; audience?: string; channels: string[]; formats: string[]; genres: string[]; news_items?: string[]; posts_per_week: number; extra_context?: string },
): Promise<ContentPlan> =>
  api.post(`${BASE}/projects/${code}/content-plans/generate`, payload, { timeout: 180000 }).then((r) => r.data);

// ─── Templates ────────────────────────────────────────────────────────────

export interface TemplateField {
  key: string;
  label: string;
  type: 'text' | 'select';
  required?: boolean;
  options?: string[];
}

export interface ContentTemplate {
  id: number;
  project_id: number;
  code: string;
  name: string;
  description: string | null;
  input_schema_json: { fields: TemplateField[] } | null;
  output_format: 'json' | 'text';
  sort_order: number;
  is_active: boolean;
}

export const listTemplates = (code: string): Promise<ContentTemplate[]> =>
  api.get(`${BASE}/projects/${code}/templates`).then((r) => r.data);

// ─── Generate / Content ──────────────────────────────────────────────────

export interface GeneratedContent {
  id: number;
  project_id: number;
  template_id: number | null;
  plan_item_id: number | null;
  parent_content_id: number | null;
  created_by_id: number | null;
  title: string | null;
  input_json: Record<string, unknown> | null;
  output_text: string | null;
  output_json: Record<string, unknown> | null;
  provider: string | null;
  model: string | null;
  status: 'draft' | 'approved' | 'archived';
  is_favorite: boolean;
  tags: string[] | null;
  channel: string | null;
  group_key: string | null;
  selected_asset_id: number | null;
  auto_generated: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface ContentTextReview {
  status: 'ok' | 'needs_review';
  summary: string;
  issues: string[];
  suggestions: string[];
}

export interface ContentList {
  items: GeneratedContent[];
  total: number;
}

export type TransformAction =
  | 'shorter'
  | 'livelier'
  | 'more_emotional'
  | 'more_official'
  | 'for_parents'
  | 'for_teens'
  | 'for_vk'
  | 'for_telegram'
  | 'add_cta'
  | 'remove_ad_tone'
  | 'three_variants';

export const TRANSFORM_ACTION_LABELS: Record<TransformAction, string> = {
  shorter: 'Сделать короче',
  livelier: 'Сделать живее',
  more_emotional: 'Больше эмоций',
  more_official: 'Более официально',
  for_parents: 'Для родителей',
  for_teens: 'Для подростков',
  for_vk: 'Для VK',
  for_telegram: 'Для Telegram',
  add_cta: 'Добавить CTA',
  remove_ad_tone: 'Убрать рекламность',
  three_variants: 'Сделать 3 варианта',
};

export const VARIANT_CHANNELS = ['vk', 'telegram', 'instagram', 'max'];

export const generateContent = (
  code: string,
  templateCode: string,
  inputData: Record<string, unknown>
): Promise<GeneratedContent> =>
  api.post(`${BASE}/projects/${code}/generate`, { template_code: templateCode, input_data: inputData }).then((r) => r.data);

export const listContent = (code: string, status?: string): Promise<ContentList> =>
  api.get(`${BASE}/content`, { params: { project: code, status } }).then((r) => r.data);

export const getContent = (id: number): Promise<GeneratedContent> => api.get(`${BASE}/content/${id}`).then((r) => r.data);

export const updateContent = (
  id: number,
  payload: Partial<{
    status: 'draft' | 'approved' | 'archived';
    is_favorite: boolean;
    tags: string[];
    channel: string;
    title: string;
    output_text: string;
    selected_asset_id: number;
  }>
): Promise<GeneratedContent> => api.patch(`${BASE}/content/${id}`, payload).then((r) => r.data);

export const deleteContent = (id: number): Promise<void> => api.delete(`${BASE}/content/${id}`);

export const approveContent = (id: number): Promise<GeneratedContent> =>
  api.post(`${BASE}/content/${id}/approve`).then((r) => r.data);

export const transformContent = (id: number, action: TransformAction, channel?: string): Promise<GeneratedContent> =>
  api.post(`${BASE}/content/${id}/transform`, { action, channel }).then((r) => r.data);

export const reviewContentText = (id: number): Promise<ContentTextReview> =>
  api.post(`${BASE}/content/${id}/review-text`, {}, { timeout: 60000 }).then((r) => r.data);

export const improveContentFromReview = (id: number, review: ContentTextReview): Promise<GeneratedContent> =>
  api.post(`${BASE}/content/${id}/improve-from-review`, review, { timeout: 60000 }).then((r) => r.data);

export const createContentVariant = (id: number, channel: string): Promise<GeneratedContent> =>
  api.post(`${BASE}/content/${id}/variant`, { channel }).then((r) => r.data);

export const listRelatedContent = (id: number): Promise<GeneratedContent[]> =>
  api.get(`${BASE}/content/${id}/related`).then((r) => r.data);

// ─── Event pack ─────────────────────────────────────────────────────────

export interface EventPackResult {
  group_key: string;
  items: GeneratedContent[];
}

export const createEventPack = (code: string, eventData: Record<string, unknown>): Promise<EventPackResult> =>
  api.post(`${BASE}/projects/${code}/event-pack`, { event_data: eventData }).then((r) => r.data);

// ─── Compose (вставил текст → выбрал каналы/проект → опубликовал) ──────────

export interface PublicationWithProject {
  id: number;
  content_id: number;
  project_id: number;
  project_code: string;
  channel: string;
  asset_id: number | null;
  asset_url: string | null;
  asset_urls: string[];
  text_snapshot: string;
  status: string;
  scheduled_at: string | null;
  approved_by_id: number | null;
  approved_at: string | null;
  started_at: string | null;
  published_at: string | null;
  external_id: string | null;
  external_url: string | null;
  metrics_json: Record<string, number> | null;
  metrics_updated_at: string | null;
  attempt_count: number;
  last_error: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export const composeAndPublish = (payload: {
  projectCode: string;
  text: string;
  channels: string[];
  publishAt?: string | null;
  image?: File | Blob | null;
}): Promise<PublicationWithProject[]> => {
  const form = new FormData();
  form.append('project_code', payload.projectCode);
  form.append('text', payload.text);
  form.append('channels', payload.channels.join(','));
  if (payload.publishAt) form.append('publish_at', payload.publishAt);
  if (payload.image) form.append('image', payload.image, (payload.image as File).name || 'image.png');
  return api.post(`${BASE}/compose`, form, { headers: { 'Content-Type': 'multipart/form-data' } }).then((r) => r.data);
};

export const listMyPublications = (state: 'scheduled' | 'sent', projectCode?: string): Promise<PublicationWithProject[]> =>
  api.get(`${BASE}/publications`, { params: { state, project_code: projectCode || undefined } }).then((r) => r.data);

// ─── Assets / image generation ────────────────────────────────────────────

export interface GeneratedAsset {
  id: number;
  content_id: number;
  asset_type: string;
  prompt: string | null;
  provider: string | null;
  model: string | null;
  url: string | null;
  storage_key: string | null;
  is_selected: boolean;
  meta?: Record<string, unknown> | null;
  created_at: string | null;
}

export const renderContentImage = (contentId: number, prompt?: string, visualReferenceKeys?: string[], targetChannels?: string[]): Promise<GeneratedAsset[]> =>
  // Генерация изображения у Gemini может занимать больше общего API-таймаута.
  api.post(`${BASE}/content/${contentId}/render-image`, {
    prompt,
    ...(visualReferenceKeys === undefined ? {} : { visual_reference_keys: visualReferenceKeys }),
    ...(targetChannels === undefined ? {} : { target_channels: targetChannels }),
  }, { timeout: 180000 }).then((r) => r.data);

export const selectContentAsset = (contentId: number, assetId: number): Promise<GeneratedAsset> =>
  api.post(`${BASE}/content/${contentId}/select-asset`, { asset_id: assetId }).then((r) => r.data);

export const listContentAssets = (contentId: number): Promise<GeneratedAsset[]> =>
  api.get(`${BASE}/content/${contentId}/assets`).then((r) => r.data);

export const deleteContentAsset = (contentId: number, assetId: number): Promise<void> =>
  api.delete(`${BASE}/content/${contentId}/assets/${assetId}`);

export const downloadVkPack = (contentId: number): Promise<Blob> =>
  api.get(`${BASE}/content/${contentId}/vk-pack`, { responseType: 'blob' }).then((r) => r.data);

export const downloadContentAsset = (assetId: number): Promise<Blob> =>
  api.get(`${BASE}/assets/${assetId}/file`, { responseType: 'blob' }).then((r) => r.data);

// ─── Publishing ───────────────────────────────────────────────────────────

export interface PublishLog {
  id: number;
  content_id: number;
  project_id: number;
  channel: string;
  status: 'success' | 'error';
  external_id: string | null;
  external_url: string | null;
  error: string | null;
  created_at: string | null;
}

export const publishContent = (contentId: number, channel: string): Promise<PublishLog> =>
  api.post(`${BASE}/content/${contentId}/publish`, { channel }).then((r) => r.data);

export interface Publication {
  id: number;
  content_id: number;
  project_id: number;
  channel: string;
  asset_id: number | null;
  text_snapshot: string;
  status: string;
  scheduled_at: string | null;
  approved_by_id: number | null;
  approved_at: string | null;
  started_at: string | null;
  published_at: string | null;
  external_id: string | null;
  external_url: string | null;
  metrics_json: Record<string, number> | null;
  metrics_updated_at: string | null;
  attempt_count: number;
  last_error: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export const publishBundle = (
  contentId: number,
  publications: Array<{ channel: string; content_id: number; asset_id?: number | null }>,
  publish_at?: string | null
): Promise<Publication[]> =>
  api.post(`${BASE}/content/${contentId}/publish-bundle`, { publications, publish_at }).then((r) => r.data);

export const listPublications = (contentId: number): Promise<Publication[]> =>
  api.get(`${BASE}/content/${contentId}/publications`).then((r) => r.data);

export const retryPublication = (publicationId: number): Promise<Publication> =>
  api.post(`${BASE}/publications/${publicationId}/retry`).then((r) => r.data);

export const cancelPublication = (publicationId: number): Promise<Publication> =>
  api.post(`${BASE}/publications/${publicationId}/cancel`).then((r) => r.data);

export const deletePublicationRecord = (publicationId: number): Promise<void> =>
  api.delete(`${BASE}/publications/${publicationId}`);

export const listContentPublishLogs = (contentId: number): Promise<PublishLog[]> =>
  api.get(`${BASE}/content/${contentId}/publish-logs`).then((r) => r.data);

export interface AnalyticsSlice {
  dimension: 'rubric' | 'format' | 'genre';
  label: string;
  posts: number;
  measured_posts: number;
  median: number | null;
}

export interface ChannelAnalytics {
  channel: string;
  posts: number;
  metrics_posts: number;
  updated_at: string | null;
  totals: Record<string, { total: number; posts: number }>;
  primary_metric: string;
  slices: AnalyticsSlice[];
  suggestions: Array<AnalyticsSlice & { baseline: number }>;
}

export interface ProjectAnalytics {
  days: number;
  since: string;
  until: string;
  limited: boolean;
  channels: ChannelAnalytics[];
}

export const getProjectAnalytics = (code: string, days: number, metric: string): Promise<ProjectAnalytics> =>
  api.get(`${BASE}/projects/${encodeURIComponent(code)}/analytics`, { params: { days, metric } }).then((r) => r.data);
